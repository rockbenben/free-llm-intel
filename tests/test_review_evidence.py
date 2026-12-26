"""Evidence validation across remote and local review."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_review
import crawler_llm_intel as crawler


PRICING = "https://example.org/pricing"
TERMS = "https://example.org/terms"
QUOTE = "Free accounts receive 100 monthly tokens."


def response(url=PRICING, quote=QUOTE, **extra):
    return {
        "changed": True,
        "fields": {"free_quota": "每月 100 tokens"},
        "evidence": [{"url": url, "quote": quote}],
        **extra,
    }


class TestReviewEvidence(unittest.TestCase):
    def test_observed_html_noise_does_not_change_review_material(self):
        urls = ("https://mancer.tech/models", "https://claude.com/pricing",
                "https://azure.microsoft.com/en-us/pricing/purchase-options/azure-account")
        def fixture(speed, trace, nav, price="0.100", condition="Free accounts"):
            return (
                f'<table class="model_list"><tr><td>Model A</td><td><x-intag data-tls="0">32768</x-intag></td>'
                f'<td><x-intag><span class="price_discount">{price}</span></x-intag></td>'
                f'<td><x-intag data-tls="1">{speed}</x-intag><x-outtag data-tls="1">{speed}</x-outtag></td></tr></table>'
                f'<div><x-val class="m-input_tps">{speed} tokens/sec</x-val>'
                f'<x-val class="m-output_tps">{speed} tokens/sec</x-val></div>'
                f'<p>Data fetched 2026-12-26 22:30:{speed % 60:02d} UTC. Click to refresh.</p>'
                f'<main>{condition} receive 100 monthly tokens.</main>',
                f'<header class="NavBar-module-scss-module__abc__header theme-main"><nav>{nav}</nav></header>'
                f'<main><header>{condition}</header><p>100 monthly tokens</p></main>',
                f'<div>This is the Trace Id: {trace}</div><main>{condition} receive 100 monthly tokens.</main>',
            )
        def vendor(speed, trace, nav, price="0.100", condition="Free accounts"):
            pages = []
            for url, html in zip(urls, fixture(speed, trace, nav, price, condition)):
                text, *_ = crawler.parse_html(html, url)
                pages.append(crawler.PageResult(url, "pricing", ok=True, text=text,
                                               snapshot_text=text, snapshot_ok=True))
            return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=pages)
        first = vendor(23, "a" * 32, "Featured product")
        same = vendor(32, "b" * 32, "Different navigation")
        self.assertEqual(crawler.build_review_prompt(first), crawler.build_review_prompt(same))
        self.assertIn("32768", crawler.build_review_prompt(first))
        self.assertIn("0.100", crawler.build_review_prompt(first))
        self.assertNotEqual(crawler.build_review_prompt(first),
                            crawler.build_review_prompt(vendor(32, "b" * 32, "Other", "0.200")))
        self.assertNotEqual(crawler.build_review_prompt(first),
                            crawler.build_review_prompt(vendor(32, "b" * 32, "Other", condition="Paid accounts only")))
        self.assertIn("Featured product", crawler.parse_html(fixture(23, "a" * 32, "Featured product")[1],
                                                            "https://claude.com/other")[0])
        self.assertIn("23", crawler.parse_html(fixture(23, "a" * 32, "Other")[0],
                                              "https://example.org/models")[0])

    def test_policy_model_change_alone_queues_review(self):
        for rate in ("23 RPM", "23 TPM", "23 requests/min", "23 tokens/sec", "23 requests per minute"):
            with self.subTest(rate=rate), tempfile.TemporaryDirectory() as tmp:
                def vendor(model):
                    text = f"Rate limit per account\nModel\n{model}\n{rate}\nLive metrics\n42 tokens/sec"
                    page = crawler.PageResult(PRICING, "pricing", ok=True, text=text,
                                              snapshot_text=text, snapshot_ok=True)
                    return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
                state = crawler.SnapshotState(Path(tmp))
                state.stage_vendor("demo", vendor("alpha-1"))
                state.save({"demo"}, full_run=True)
                state = crawler.SnapshotState(Path(tmp))
                self.assertFalse(state.stage_vendor("demo", vendor("alpha-1")))
                current = vendor("beta-2")
                self.assertTrue(state.stage_vendor("demo", current, ai_enabled=True))
                prompt = crawler.build_review_prompt(current, state.focus["demo"])
                self.assertIn("beta-2", prompt)
                self.assertIn(rate, prompt)
                self.assertNotIn("42 tokens/sec", prompt)

    def test_policy_values_and_eligibility_survive_prompt_windows(self):
        prefix = "Overview of the service.\n" * 460
        for template, initial, updated in [
            ("Rate limit per account\n{}\nApplies to all endpoints", "23 requests/sec", "32 requests/sec"),
            ("每账户限速\n{}\n正式限额", "20 tokens/sec", "40 tokens/sec"),
            ("Rate limits\n10 tokens/sec\n{}\nPer account", "25 tokens/sec", "45 tokens/sec"),
            ("Rate limit per account\nModel A\n{}\nModel B\n16 tokens/sec", "23 tokens/sec", "32 tokens/sec"),
            ("Rate limit per account\nModel A\n{}", "Throughput: 23 tokens/sec", "Throughput: 32 tokens/sec"),
            ("每账户限速\n模型 A\n{}", "吞吐量：20 tokens/sec", "吞吐量：40 tokens/sec"),
            ("每账户限速\n模型名称\n基础模型\n{}", "20 tokens/sec", "30 tokens/sec"),
            ("{}\n" + "Background.\n" * 200, "All customers", "Enterprise customers only"),
            ("{}\nMaximum allocation\nFor text inference", "全体客户", "企业用户专享"),
            ("{}", "Anyone can apply", "Invite-only"),
            ("{}", "No subscription needed", "Pro subscription required"),
            ("{}\nMaximum allocation\nFor text inference", "Available to everyone", "Students only"),
            ("{}\n" + "Background.\n" * 200, "Students only", "Paid accounts only"),
        ]:
            with self.subTest(initial=initial), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                def vendor(amount, condition):
                    text = prefix + "Free tier policy\n" + template.format(condition) + f"\nFree monthly limit: {amount} tokens"
                    page = crawler.PageResult(PRICING, "pricing", ok=True, text=text,
                                              snapshot_text=text, snapshot_ok=True)
                    return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
                state = crawler.SnapshotState(root)
                state.stage_vendor("demo", vendor(100, initial))
                state.save({"demo"}, full_run=True)
                state = crawler.SnapshotState(root)
                current = vendor(200, initial)
                state.stage_vendor("demo", current)
                evidence = {}
                prompt = crawler.build_review_prompt(current, state.focus["demo"], evidence_by_url=evidence)
                self.assertIn(initial, prompt)
                self.assertIn(initial, "\n".join(evidence[PRICING]))
                with patch.object(ai_review, "call_llm", return_value='{"changed":false}') as model:
                    ai_review.review_vendor("demo", "Demo", {}, {}, [
                        dict(url=PRICING, stype="pricing", text=current.intel_pages[0].text)],
                        backend="gemini", focus=state.focus["demo"])
                    self.assertIn(initial, model.call_args.args[0])
                crawler.export_review_packets(root, {"demo": prompt}, state)
                rev = crawler.read_packet_manifest(root)["demo"]["packet_revision"]
                packet = root / crawler.REVIEW_PACKET_DIR / "packets/demo.json"
                packet.write_text(json.dumps(dict(changed=False, packet_revision=rev)), encoding="utf-8")
                after = vendor(200, updated)
                self.assertEqual(crawler.apply_review_packets(root, crawler.SnapshotState(root),
                                 [{"id": "demo"}], {}, lambda *_: after), set())
                self.assertTrue(crawler.SnapshotState(root).stage_vendor("demo", after))
                self.assertNotEqual(crawler._snapshot_hash(current.intel_pages[0].text),
                                    crawler._snapshot_hash(after.intel_pages[0].text))

    def test_unseen_material_is_bound_even_when_no_policy_keyword_matches(self):
        def intel(term):
            text = ("Overview.\n" * 2500) + term + ("\nBackground." * 200) + "\nFree allowance 200 tokens"
            page = crawler.PageResult(PRICING, "pricing", ok=True, text=text, snapshot_text=text, snapshot_ok=True)
            return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
        self.assertNotEqual(crawler.build_review_prompt(intel("Tier A accounts")),
                            crawler.build_review_prompt(intel("Tier B accounts")))
        prefix = "Free monthly allowance: 200 tokens\n" * 2000
        self.assertNotEqual(crawler._snapshot_hash(prefix + "Students only"),
                            crawler._snapshot_hash(prefix + "Available to everyone"))
        self.assertEqual(crawler._snapshot_hash("Live throughput\n23 requests/sec"),
                         crawler._snapshot_hash("Live throughput\n32 requests/sec"))
        def price(speed):
            return f"Rate limits\nModel A\n10 tokens/sec\nLive throughput\nModel A\n{speed} tokens/sec"
        self.assertEqual(crawler._snapshot_hash(price(23)), crawler._snapshot_hash(price(32)))
        self.assertIn("10 tokens/sec", crawler._snapshot_fact_text(price(23)))

    def test_live_section_ends_policy_even_after_a_quota_heading(self):
        for heading in ("Live metrics\nCurrent throughput (live)", "Current throughput (live)", "实时指标\n实时吞吐"):
            def vendor(speed):
                text = f"Free monthly quota: 200 tokens\n\n{heading}\n{speed} tokens/sec\n{speed} requests/sec"
                page = crawler.PageResult(PRICING, "pricing", ok=True, text=text, snapshot_text=text, snapshot_ok=True)
                return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
            with self.subTest(heading=heading):
                a, b = vendor(23), vendor(32)
                self.assertNotIn("23 tokens/sec", crawler.build_review_prompt(a))
                self.assertEqual(crawler.build_review_prompt(a), crawler.build_review_prompt(b))
                self.assertEqual(crawler._snapshot_hash(a.intel_pages[0].text), crawler._snapshot_hash(b.intel_pages[0].text))

    def test_plain_tier_resumes_policy_after_live_metrics(self):
        for unit in ("RPM", "requests/sec"):
            for label in ("", "Model A\n", "Model A\n\nModel B\n"):
                self.assertEqual(crawler._snapshot_hash(f"Live metrics\n\n{label}23 {unit}"),
                                 crawler._snapshot_hash(f"Live metrics\n\n{label}42 {unit}"))
        for heading in ("Free tier", "免费档", "Pro plan", "## Free tier", "Usage caps", "固定配额", "Students only",
                        "Free tier quotas", "API quotas by model", "Free plan allowances", "免费档调用配额说明"):
            with self.subTest(heading=heading), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                def vendor(speed, rate):
                    text = (f"Live metrics\n\nModel A\n{speed} RPM\nCurrent throughput (live)\n{speed} tokens/sec\n\n"
                            f"{heading}\nModel A\n{rate} RPM\nModel B\n50 TPM")
                    page = crawler.PageResult(PRICING, "pricing", ok=True, text=text,
                                              snapshot_text=text, snapshot_ok=True)
                    return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
                state = crawler.SnapshotState(root)
                state.stage_vendor("demo", vendor(10, 50))
                state.save({"demo"}, full_run=True)
                state = crawler.SnapshotState(root)
                current = vendor(23, 100)
                self.assertTrue(state.stage_vendor("demo", current))
                prompt = crawler.build_review_prompt(current, state.focus["demo"])
                self.assertIn("100 RPM", prompt)
                self.assertIn("Model A", prompt)
                self.assertNotIn("23 RPM", prompt)
                self.assertNotIn("23 tokens/sec", prompt)
                crawler.export_review_packets(root, {"demo": prompt}, state)
                rev = crawler.read_packet_manifest(root)["demo"]["packet_revision"]
                packet = root / crawler.REVIEW_PACKET_DIR / "packets/demo.json"
                packet.write_text(json.dumps(dict(changed=False, packet_revision=rev)), encoding="utf-8")
                def apply(rate):
                    return crawler.apply_review_packets(root, crawler.SnapshotState(root), [{"id": "demo"}],
                                                        {}, lambda *_: vendor(32, rate))
                self.assertEqual(apply(200), set())
                self.assertTrue(crawler.SnapshotState(root).stage_vendor("demo", vendor(32, 200)))
                self.assertEqual(apply(100), {"demo"})
                self.assertFalse(crawler.SnapshotState(root).stage_vendor("demo", vendor(33, 100)))

    def test_recheck_ignores_live_metrics_but_rejects_changed_eligibility(self):
        def vendor(model, counter, condition):
            text = (f"{counter} tokens/sec\n" + "Model retirement schedule\n" * 510
                    + f"2026-12-25\n{model}\n{counter} tokens/sec\n{condition}\nrelay-v1")
            page = crawler.PageResult(TERMS, "lifecycle", text=text, snapshot_text=text,
                                      ok=True, snapshot_ok=True)
            return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state = crawler.SnapshotState(root)
            state.stage_vendor("demo", vendor("old-id", 22, "Public access"))
            state.save({"demo"}, full_run=True)
            state = crawler.SnapshotState(root)
            current = vendor("new-id", 23, "Public access")
            state.stage_vendor("demo", current)
            evidence = {}
            prompt = crawler.build_review_prompt(current, state.focus["demo"], evidence_by_url=evidence)
            self.assertIn("Public access", prompt)
            self.assertNotIn("23 tokens/sec", prompt)
            self.assertFalse(any("new-id\nPublic access" in part for part in evidence[TERMS]))
            crawler.export_review_packets(root, {"demo": prompt}, state)
            rev = crawler.read_packet_manifest(root)["demo"]["packet_revision"]
            packet = root / crawler.REVIEW_PACKET_DIR / "packets/demo.json"
            packet.write_text(json.dumps(dict(changed=False, packet_revision=rev)), encoding="utf-8")
            def apply(condition):
                return crawler.apply_review_packets(root, crawler.SnapshotState(root), [{"id": "demo"}],
                                                    {}, lambda *_: vendor("new-id", 32, condition))
            self.assertEqual(apply("Paid accounts only"), set())
            self.assertEqual(apply("Public access"), {"demo"})

    def test_sparse_pricing_changes_do_not_copy_unrelated_page_sections(self):
        def vendor(amount):
            gap = "Introduction to our services.\n" * 2600 + "Long single line. " * 4300 + "\n"
            text = f"Free tier policy\n{gap}Students only\nFree monthly limit: {amount} tokens\nNo card required."
            page = crawler.PageResult(PRICING, "pricing", ok=True, text=text, snapshot_ok=True, snapshot_text=text)
            return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state = crawler.SnapshotState(root)
            state.stage_vendor("demo", vendor(100))
            state.save({"demo"}, full_run=True)
            state = crawler.SnapshotState(root)
            current = vendor(200)
            state.stage_vendor("demo", current)
            focus = state.focus["demo"]
            prompt = crawler.build_review_prompt(current, focus)
            self.assertLess(len(prompt), ai_review.TOTAL_CHAR_BUDGET)
            quote = "Students only\nFree monthly limit: 200 tokens"
            with patch.object(ai_review, "call_llm", return_value=json.dumps(response(quote=quote))) as model:
                result = ai_review.review_vendor("demo", "Demo", {}, {}, [
                    dict(url=PRICING, stype="pricing", text=current.intel_pages[0].text)],
                    backend="gemini", focus=focus)
            self.assertTrue(result["changed"])
            self.assertIn(quote, model.call_args.args[0])
            self.assertIn("No card required.", model.call_args.args[0])

    def test_lifecycle_tail_and_reordering_reach_both_reviewers(self):
        def vendor(body):
            page = crawler.PageResult(TERMS, "lifecycle", text=body, snapshot_text=body,
                                      ok=True, snapshot_ok=True)
            return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
        for size in (1, 950, 2200):
            with self.subTest(size=size), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                head = "".join(f"model-{i:04d} retired on 2026-12-24\n" for i in range(size))
                old = vendor(head + "2026-12-25\nlegacy-old-id\n2026-12-26\nrelay-v1")
                new = vendor(head + "2026-12-25\nlegacy-new-id\n2026-12-26\nrelay-v1")
                state = crawler.SnapshotState(root)
                state.stage_vendor("demo", old)
                state.save({"demo"}, full_run=True)
                state = crawler.SnapshotState(root)
                self.assertTrue(state.stage_vendor("demo", new, ai_enabled=True))
                evidence = {}
                focus = state.focus.get("demo")
                prompt = crawler.build_review_prompt(new, focus, evidence_by_url=evidence)
                self.assertIn("legacy-new-id", prompt.split("【官方页面原文】")[-1])
                self.assertIn("2026-12-25", prompt)
                self.assertIn("legacy-new-id", "\n".join(evidence[TERMS]))
                self.assertNotIn("legacy-old-id", "\n".join(evidence[TERMS]))
                with patch.object(ai_review, "call_llm", return_value='{"changed":false}') as model:
                    ai_review.review_vendor("demo", "Demo", {}, {}, [
                        dict(url=TERMS, stype="lifecycle", text=new.intel_pages[0].text)],
                        backend="gemini", focus=focus)
                    self.assertIn("legacy-new-id", model.call_args.args[0])
                crawler.export_review_packets(root, {"demo": prompt}, state)
                revision = crawler.read_packet_manifest(root)["demo"]["packet_revision"]
                packet = root / crawler.REVIEW_PACKET_DIR / "packets/demo.json"
                packet.write_text(json.dumps(dict(changed=False, packet_revision=revision)), encoding="utf-8")
                self.assertEqual(crawler.apply_review_packets(root, crawler.SnapshotState(root),
                                 [{"id": "demo"}], {}, lambda *_: new), {"demo"})
                reordered = vendor(head + "2026-12-25\nrelay-v1\n2026-12-26\nlegacy-new-id")
                state = crawler.SnapshotState(root)
                self.assertTrue(state.stage_vendor("demo", reordered))
                self.assertIn("2026-12-25\nrelay-v1", crawler.build_review_prompt(reordered, state.focus.get("demo")))

    def test_excessive_diff_never_silently_truncates_remote_review(self):
        focus = [dict(url=TERMS, stype="lifecycle", removed=[], added=["changed"] * 100)]
        with patch.object(ai_review, "TOTAL_CHAR_BUDGET", 100), \
                patch.object(ai_review, "call_llm", return_value='{"changed":false}') as call:
            with self.assertRaises(ai_review.AiReviewError):
                ai_review.review_vendor("demo", "Demo", {}, {}, [
                    dict(url=TERMS, stype="lifecycle", text="changed")], backend="gemini", focus=focus)
            call.assert_not_called()

    def test_legacy_partial_snapshot_can_be_reviewed_locally_without_losing_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = "".join(f"Retirement of model-{i:04d}\n" for i in range(3500))
            body = prefix + "2026-12-26\nnew-final-id"
            page = crawler.PageResult(TERMS, "lifecycle", text=body, snapshot_text=body,
                                      ok=True, snapshot_ok=True)
            vendor = crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
            state = crawler.SnapshotState(root)
            key = crawler._snapshot_key("demo", page)
            state.entries[key] = {"fact": prefix[:20000], "sha256": crawler._snapshot_hash(prefix + "old-id", True)}
            state.save({"demo"}, full_run=False)
            state = crawler.SnapshotState(root)
            self.assertTrue(state.stage_vendor("demo", vendor))
            evidence = {}
            packet = crawler.build_review_prompt(vendor, state.focus["demo"], evidence_by_url=evidence)
            self.assertIn("2026-12-26\nnew-final-id", packet)
            self.assertIn("2026-12-26\nnew-final-id", "\n".join(evidence[TERMS]))
            state.rollback_vendor("demo")
            self.assertTrue(crawler.SnapshotState(root).stage_vendor("demo", vendor))

    def test_independent_changed_patch_cannot_certify_unreviewed_billing_page(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def vendor(billing):
                return crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[
                    crawler.PageResult(url, kind, text=text, ok=True, snapshot_text=text, snapshot_ok=True)
                    for url, kind, text in [(PRICING, "pricing", QUOTE), (TERMS, "billing", billing)]])
            before = vendor("Free tier available to everyone.")
            after = vendor("Free tier now requires a paid subscription.")
            state = crawler.SnapshotState(root)
            state.stage_vendor("demo", before)
            state.commit_vendor("demo")
            state.save({"demo"}, full_run=True)
            path = root / crawler.SNAPSHOT_STATE
            baseline = path.read_bytes()
            packet = root / crawler.REVIEW_PACKET_DIR / "packets/demo.json"
            def export(intel):
                snapshots = crawler.SnapshotState(root)
                snapshots.stage_vendor("demo", intel)
                prompt = crawler.build_review_prompt(intel, snapshots.focus.get("demo"))
                crawler.export_review_packets(root, {"demo": prompt}, snapshots)
                revision = crawler.read_packet_manifest(root)["demo"]["packet_revision"]
                packet.write_text(json.dumps(response(packet_revision=revision)), encoding="utf-8")
            def apply():
                return crawler.apply_review_packets(root, crawler.SnapshotState(root),
                                                    [{"id": "demo"}], {}, lambda *_: after)
            export(before)
            self.assertEqual(apply(), set())
            self.assertEqual(path.read_bytes(), baseline)
            self.assertTrue(packet.is_file())
            self.assertFalse(packet.with_suffix(".json.applied").exists())
            self.assertFalse((root / "profile_overrides.json").exists())
            self.assertEqual([p.stype for p in crawler.SnapshotState(root).stage_vendor("demo", after)], ["billing"])
            export(after)
            self.assertEqual(apply(), {"demo"})
            self.assertFalse(crawler.SnapshotState(root).stage_vendor("demo", after))

    def review(self, data):
        pages = [{"url": PRICING, "stype": "pricing", "text": QUOTE},
                 {"url": TERMS, "stype": "terms", "text": "Noncommercial use only."}]
        with patch.object(ai_review, "call_llm", return_value=json.dumps(data)):
            return ai_review.review_vendor("demo", "Demo", {}, {}, pages, backend="gemini")

    def test_remote_requires_explicit_boolean(self):
        for data in ({}, {"changed": 0}, {"changed": "false"}, {"changed": None}):
            with self.subTest(data=data), self.assertRaises(ai_review.AiReviewError):
                self.review(data)
        self.assertEqual(self.review({"changed": False}), {"changed": False})

    def test_remote_checks_quote_against_its_own_page(self):
        for data in (response(TERMS), response(""), response(quote="      "),
                     response(quote=100), response(quote=PRICING)):
            with self.subTest(data=data), self.assertRaises(ai_review.AiReviewError):
                self.review(data)
        self.assertTrue(self.review(response())["changed"])

    def test_rejected_local_patch_preserves_snapshot_and_review_date(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            vendor = crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[
                crawler.PageResult(PRICING, "pricing", text=QUOTE, ok=True,
                                   snapshot_text=QUOTE, snapshot_ok=True),
                crawler.PageResult(TERMS, "terms", text="Noncommercial use only.", ok=True),
            ])
            packet = root / crawler.REVIEW_PACKET_DIR / "packets" / "demo.json"
            packet.parent.mkdir(parents=True)
            old = {"sha256": "old"}
            key = f"demo|pricing|{PRICING}"
            for data in (response(TERMS), {}):
                with self.subTest(data=data):
                    snapshots = crawler.SnapshotState(root)
                    snapshots.entries[key] = old.copy()
                    snapshots.reviews["demo"] = "2026-01-01"
                    snapshots.stage_vendor("demo", vendor)
                    crawler.export_review_packets(root, {"demo": crawler.build_review_prompt(vendor)}, snapshots)
                    revision = crawler.read_packet_manifest(root)["demo"]["packet_revision"]
                    packet.write_text(json.dumps({**data, "packet_revision": revision}), encoding="utf-8")
                    self.assertEqual(crawler.run_local_review(root, {"demo": []},
                                                               {"demo": vendor}, snapshots), {})
                    self.assertEqual(snapshots.entries[key], old)
                    self.assertEqual(snapshots.reviews["demo"], "2026-01-01")
                    self.assertTrue(packet.is_file())
                    self.assertFalse(packet.with_suffix(".json.applied").exists())

    def test_partial_guide_updates_preserve_other_overrides(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "profile_overrides.json"
            for guide in ({"tiers": ["recurring"], "signup": "card"}, {"short": "新文案"}):
                ai_review.apply_patches(path, {"demo": self.review(response(guide_meta=guide))})
            saved = json.loads(path.read_text(encoding="utf-8"))["demo"]
            self.assertEqual(saved["guide_meta"],
                             {"tiers": ["recurring"], "signup": "card", "short": "新文案"})

    def test_local_adoption_failure_leaves_packet_and_review_pending(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            vendor = crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[
                crawler.PageResult(PRICING, "pricing", text=QUOTE, ok=True,
                                   snapshot_text=QUOTE, snapshot_ok=True),
            ])
            snapshots = crawler.SnapshotState(root)
            key = f"demo|pricing|{PRICING}"
            snapshots.entries[key] = {"sha256": "old"}
            snapshots.stage_vendor("demo", vendor)
            packet = root / crawler.REVIEW_PACKET_DIR / "packets" / "demo.json"
            packet.parent.mkdir(parents=True)
            crawler.export_review_packets(root, {"demo": crawler.build_review_prompt(vendor)}, snapshots)
            revision = crawler.read_packet_manifest(root)["demo"]["packet_revision"]
            packet.write_text(json.dumps({**response(), "packet_revision": revision}), encoding="utf-8")
            with patch.object(crawler, "adopt_patches", side_effect=OSError("write failed")):
                with self.assertRaises(OSError):
                    crawler.run_local_review(root, {"demo": []}, {"demo": vendor}, snapshots)
            self.assertEqual(snapshots.entries[key], {"sha256": "old"})
            self.assertEqual(snapshots.reviews, {})
            self.assertTrue(packet.is_file())
            self.assertFalse(packet.with_suffix(".json.applied").exists())

    def test_remote_rejection_preserves_saved_snapshot_and_review_date(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "llm-intel.yaml").write_text(
                "vendors: [{id: demo}]\nsources: []\n", encoding="utf-8")
            key = f"demo|pricing|{PRICING}"
            old = {"sha256": "old"}
            state = crawler.SnapshotState(root)
            state.entries[key] = old.copy()
            state.reviews["demo"] = "2026-01-01"
            state.save({"demo"}, full_run=False)
            vendor = crawler.VendorIntel("demo", "Demo", "", [], intel_pages=[
                crawler.PageResult(PRICING, "pricing", ok=True, text=QUOTE,
                                   snapshot_ok=True, snapshot_text=QUOTE),
            ])
            with patch.object(crawler, "_repo_root", return_value=root), \
                 patch.object(crawler, "crawl_vendor", return_value=vendor), \
                 patch.object(ai_review, "backend_api_key", return_value="fixture-key"), \
                 patch.object(ai_review, "backend_config_error", return_value=""), \
                 patch.object(ai_review, "resolve_backend", return_value="gemini"), \
                 patch.object(ai_review, "call_llm", return_value="{}") as model:
                self.assertEqual(crawler.main(["--ai-review", "--no-news", "--no-browser", "--only", "demo"]), 0)
            model.assert_called_once()
            saved = crawler.SnapshotState(root)
            self.assertEqual(saved.entries[key]["sha256"], "old")
            self.assertEqual(saved.reviews["demo"], "2026-01-01")
            self.assertFalse((root / "profile_overrides.json").exists())
