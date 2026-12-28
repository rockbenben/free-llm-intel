import json
import tempfile
import unittest
from pathlib import Path

import ai_review
import crawler_llm_intel as crawler
from ops import intel_events as ev

ROOT = Path(__file__).resolve().parents[1]
DAY = "2026-12-27"
EVIDENCE = [{"url": "https://official.test/limits", "quote": "Audio Transcriptions Trial 20 req/min, from 2026-12-30 12:00 UTC"}]
EVENT = {"type": "usage_terms", "scope": {"capabilities": ["audio_transcription"], "plan": "Trial"},
         "free_access": "affected", "status": "announced", "summary": "Voice only",
         "effective": {"date": "2026-12-30", "time": "12:00", "timezone": "UTC"}, "evidence_refs": [0]}


def entry(summary="Changed", before="5", after="20", **kwargs):
    return {"brand": "Demo", "vendor_id": "demo", "summary": summary,
            "diffs": [("free_models", before, after)], **kwargs}


class TestIntelEvents(unittest.TestCase):
    def test_valid_event_and_unknowns(self):
        self.assertEqual(len(ev.validate_events([EVENT], EVIDENCE)), 1)
        for invalid in [{"type": "fake"}, {"evidence_refs": [2]}, {"evidence_refs": [True]},
                        {"scope": {"models": ["invented-model"]}}, {"scope": {"plan": "Pro"}},
                        {"effective": {"date": "2026-12-27"}}, {"effective": {"date": "2026-12-30", "timezone": "+08:00"}},
                        {"status": "uncertain"}, {"scope": {"capabilities": ["invented"]}}]:
            self.assertEqual(ev.validate_events([{**EVENT, **invalid}], EVIDENCE), [], invalid)
        self.assertEqual(ev.validate_events([EVENT], [{**EVIDENCE[0], "url": "file:///test"}]), [])
        self.assertEqual(ev.validate_events([EVENT], [{**EVIDENCE[0], "quote": "December 30 12:00"}]), [])
        self.assertEqual(ev.TYPES, {"usage_terms", "service_access"})
        different = [{**EVIDENCE[0], "quote": "model gpt-5-mini; 2026-12-30 12:00 UTC+08:00"}]
        self.assertEqual(ev.validate_events([{**EVENT, "scope": {"models": ["gpt-5"]}, "effective": {}}], different), [])
        self.assertEqual(ev.validate_events([{**EVENT, "scope": {}}], different), [])

    def test_explicit_historical_date_formats_and_ambiguous_dates(self):
        self.assertTrue(ev._date_supported("2026-11-19", "November19,2026at10:00"))
        self.assertTrue(ev._date_supported("2026-10-18", "Promotionvaliduntil10/18/2026"))
        self.assertTrue(ev._date_supported("2026-09-09", "2026.09.09"))
        self.assertFalse(ev._date_supported("2026-09-10", "9/10/2026"))
        self.assertFalse(ev._date_supported("2026-11-19", "November19at10:00"))

    def test_historical_records_all_classified_with_specific_original_evidence(self):
        ledger = (ROOT / crawler.CHANGELOG_MD).read_text(encoding="utf-8")
        rows = [r for r in crawler.parse_intel_changelog(ledger) if r["date"] < "2026-12-28"]
        self.assertGreaterEqual(len(rows), 157)
        data = ev.event_index(rows)
        self.assertTrue(all(r["status"] == "reviewed" for r in data["event_records"]))
        self.assertEqual({e["type"] for e in data["events"]}, {"usage_terms", "service_access"})
        self.assertTrue(all(e["evidence"] and all(q["url"].startswith("https://") and q["quote"] for q in e["evidence"]) for e in data["events"]))
        restored = [e for e in data["events"] if e["vendor"] == "inference_net" and e["observed_on"] == "2026-12-17"]
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored[0]["free_access"], "paid_only")
        self.assertTrue(any("Starter resets automatically every month" in q["quote"] for q in restored[0]["evidence"]))
        restored = [e for e in data["events"] if e["vendor"] == "deepseek" and e["observed_on"] == "2026-11-04"]
        self.assertEqual(restored[0]["effective"]["date"], "2026-11-01")
        self.assertTrue(any("Server 端工具调用" in q["quote"] for q in restored[0]["evidence"]))

    def test_same_day_distinct_record_ids_and_legacy_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); log = root / "log.md"
            crawler.append_intel_changelog(log, DAY, [entry(events=[EVENT], evidence=EVIDENCE), entry("Second", "20", "30")])
            # Replay same facts with no annotation; never duplicate a human record.
            crawler.append_intel_changelog(log, DAY, [entry()])
            text = log.read_text(encoding="utf-8")
            entries = crawler.parse_intel_changelog(text)
            self.assertEqual(len(entries), 2)
            self.assertEqual(len(set(ev.record_id(e) for e in entries)), 2)
            crawler.write_intel_changes_feed(root, text)
            payload = json.loads((root / "intel-changes.json").read_text(encoding="utf-8"))
            xml = (root / crawler.INTEL_CHANGES_FEED).read_bytes()
            no_meta = "\n".join(line for line in text.splitlines() if not line.startswith(ev.PREFIX))
            crawler.write_intel_changes_feed(root, no_meta)
            legacy = json.loads((root / "intel-changes.json").read_text(encoding="utf-8"))
            self.assertEqual(xml, (root / crawler.INTEL_CHANGES_FEED).read_bytes())
            for key in ("fields", "items", "count"):
                self.assertEqual(payload[key], legacy[key])
            self.assertEqual([r["status"] for r in payload["event_records"]], ["reviewed", "unclassified"])
            self.assertEqual(len(payload["events"]), 1)
            self.assertEqual(payload["events"][0]["parent_guid"], "changelog-2026-12-27-demo")
            self.assertEqual(payload["events"][0]["evidence"], EVIDENCE)
            self.assertEqual(legacy["events"], [])
            changed = text.replace("摘要：Changed", "摘要：Corrected")
            self.assertEqual(ev.event_index(crawler.parse_intel_changelog(changed))["events"], [])

    def test_exact_structured_migration_not_model_or_correction(self):
        old = {"base_url": "https://old.test/v1", "models": "x"}
        new = {"base_url": "https://new.test/v1", "models": "x"}
        source = [{"url": "https://official.test/doc", "quote": "API migrated to https://new.test/v1 from https://old.test/v1"}]
        result = ev.exact_base_url_event(old, new, source)
        self.assertTrue(ev.validate_events([result], source))
        self.assertIsNone(ev.exact_base_url_event(old, {**old, "models": "y"}, source))
        self.assertIsNone(ev.exact_base_url_event(old, new, [{**source[0], "quote": "https://new.test/v1"}]))

    def test_shared_patch_metadata_uses_vetted_evidence(self):
        data = {"changed": True, "summary": "Voice only", "fields": {"notes": "Trial audio limit updated"},
                "evidence": EVIDENCE, "events": [EVENT]}
        corpus = {EVIDENCE[0]["url"]: [EVIDENCE[0]["quote"]]}
        valid = ai_review.validate_patch(data, corpus)
        self.assertEqual(len(valid["events"]), 1)
        invalid = ai_review.validate_patch({**data, "events": [{**EVENT, "evidence_refs": [1]}]}, corpus)
        self.assertTrue(invalid["changed"])
        self.assertNotIn("events", invalid)
        held = ai_review.EvidenceCorpus()
        held.update(corpus); held.held_offer_urls.add(EVIDENCE[0]["url"])
        self.assertNotIn("events", ai_review.validate_patch(data, held))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "profile_overrides.json").write_text("{}", encoding="utf-8")
            intel = crawler.VendorIntel(vendor_id="demo", brand="Demo", homepage="https://official.test", products=[], intel_pages=[])
            crawler.adopt_patches(root, {"demo": valid}, {"demo": intel})
            parsed = crawler.parse_intel_changelog((root / crawler.CHANGELOG_MD).read_text(encoding="utf-8"))
            self.assertEqual(ev.event_index(parsed)["events"][0]["type"], "usage_terms")

    def test_local_packet_has_same_semantic_rules(self):
        prompt = ai_review.build_user_prompt("demo", "Demo", {}, {}, [], local_packet=True)
        self.assertIn(ev.REVIEW_RULES, ai_review.SYSTEM_PROMPT)
        self.assertIn(ev.REVIEW_RULES, prompt)
        self.assertIn("原厂模型首发只归模型发布雷达", ev.REVIEW_RULES)

    def test_real_dec_27_records_and_current_feed(self):
        ledger = (ROOT / crawler.CHANGELOG_MD).read_text(encoding="utf-8")
        rows = crawler.parse_intel_changelog(ledger)
        focus = [r for r in rows if r["date"] == DAY]
        self.assertEqual(len(focus), 10)
        data = ev.event_index(focus)
        self.assertTrue(all(r["status"] == "reviewed" for r in data["event_records"]))
        events = data["events"]
        by = lambda vendor: [e for e in events if e["vendor"] == vendor]
        self.assertEqual(by("cohere")[0]["scope"]["capabilities"], ["audio_transcription"])
        self.assertEqual(by("google_gemini")[0]["free_access"], "paid_only")
        self.assertEqual({e["type"] for e in by("siliconflow")}, {"service_access", "usage_terms"})
        self.assertEqual({e["effective"].get("date") for e in by("siliconflow")}, {"2027-01-01", "2027-01-08", None})
        self.assertEqual([e["type"] for e in by("siliconflow")], ["service_access", "service_access", "usage_terms"])
        self.assertEqual(by("cohere")[0]["type"], "usage_terms")
        self.assertEqual(by("google_gemini")[0]["type"], "usage_terms")
        self.assertEqual(by("jina_ai")[0]["scope"]["capabilities"], ["embeddings"])
        self.assertFalse(any("chat" in e["scope"].get("capabilities", []) and e["free_access"] == "affected" for e in events))
        self.assertEqual(len({e["id"] for e in events}), len(events))
        feed = json.loads((ROOT / "docs/feeds/intel-changes.json").read_text(encoding="utf-8"))
        expected = ev.event_index(sorted(rows, key=lambda r: r["date"], reverse=True)[:crawler.INTEL_CHANGES_LIMIT])
        for k, v in expected.items():
            self.assertEqual(feed[k], v, f"{k} stale; run --render-only")
        self.assertEqual(len(feed["items"]), len(feed["event_records"]))
        self.assertEqual(len(feed["fields"]), 7)
        for annotation in feed["event_records"]:
            self.assertEqual(feed["items"][annotation["item_index"]][3], next(r["brand"] for r in rows if ev.record_id(r) == annotation["record_id"]))
