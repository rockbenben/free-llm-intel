"""Official scoped offer discovery and exact expiry regressions."""
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import crawler_llm_intel as c
import provider_profiles as profiles
from ops.offer_conditions import deadline_active, parse_deadline
from ops.offer_discovery import doc_urls, claim_urls, offer_excerpt, claim_review_state, html_index_urls, dated_table_windows


class TestOfferDiscovery(unittest.TestCase):
    index = "https://ppio.com/docs/llms.txt"
    guide = "https://ppio.com/docs/third-party/nod-use.md"
    ordinary = "https://ppio.com/docs/third-party/normal.md"
    claim = "https://ppio.com/activity/nod"
    landing = "https://ppio.com/user/register?utm_campaign=nod"
    prefix = "https://ppio.com/docs/third-party/"
    claim_prefix = "https://ppio.com/activity/"
    guide_body = "使用指南\n先创建 API Key。\n通过专属链接注册可获得 ¥50 代金券。\n[领取](https://ppio.com/activity/nod)\n其它配置"

    def test_index_is_scoped_deduplicated_and_not_title_based(self):
        text = "\n".join(f"- [普通接入教程]({u})" for u in [
            self.guide, self.guide, self.ordinary,
            "https://ppio.com/docs/third-party-other/fake.md",
            "https://evil.test/docs/third-party/nod-use.md",
            "https://ppio.com/docs/third-party/../evil.md",
            "https://ppio.com/docs/third-party/%2e%2e/evil.md",
            "https://ppio.com/docs/third-party/fake.md?evil=1",
        ])
        self.assertEqual(doc_urls(text, self.prefix), sorted([self.guide, self.ordinary]))
        self.assertEqual(claim_urls(offer_excerpt(self.guide_body), self.claim_prefix), [self.claim])

    def test_generic_register_amount_does_not_confirm_channel_coupon(self):
        self.assertEqual(claim_review_state(self.guide_body, "新用户受邀注册，立得 ¥5 免费额度"), "hold")
        self.assertEqual(claim_review_state(self.guide_body, ""), "hold")
        # Even matching money is not claim terms, expiry or actual receipt.
        self.assertEqual(claim_review_state(self.guide_body, "领取 50 元代金券"), "review")

    def test_index_fetch_first_seen_review_and_no_repeat(self):
        src = {"type": "activities", "url": self.index, "offer_index_prefix": self.prefix,
               "offer_claim_prefix": self.claim_prefix}
        def page(url, role, **kw):
            if url == self.index:
                # The actual index is 93 KB; entries beyond the legacy 20 KB limit count.
                raw = "x" * 21000 + f"\n- [Nod]({self.guide})\n- [Normal]({self.ordinary})"
                return c.PageResult(url, role, ok=True, raw=raw)
            if url == self.guide:
                return c.PageResult(url, role, ok=True, text=self.guide_body,
                                    snapshot_text=self.guide_body, snapshot_ok=True)
            if url == self.ordinary:
                return c.PageResult(url, role, ok=True, text="普通接入说明",
                                    snapshot_text="普通接入说明", snapshot_ok=True)
            if url == self.claim:
                return c.PageResult(url, role, ok=True, final_url=self.landing,
                                    text="新用户受邀注册，立得 ¥5 免费额度", sparse=True)
            self.fail(url)
        with mock.patch.object(c, "fetch_url", side_effect=lambda session, url, role, **kw: page(url, role, **kw)):
            pages = c.discover_index_offers(src, object(), timeout=(1, 1))
        self.assertEqual([p.url for p in pages], [self.index, self.guide, self.claim])
        self.assertIn("hold", pages[-1].title)
        self.assertTrue(pages[1].offer_hold)
        self.assertTrue(pages[-1].offer_hold)
        self.assertEqual(pages[-1].final_url, self.landing)
        self.assertTrue(pages[-1].snapshot_ok)
        self.assertEqual(pages[1].snapshot_text, self.guide_body)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / c.SNAPSHOT_STATE).write_text(json.dumps({"sources": {}}), encoding="utf-8")
            snap = c.SnapshotState(root)
            intel = c.VendorIntel("ppio", "PPIO", "", [])
            intel.intel_pages = pages
            self.assertEqual(len(snap.stage_vendor("ppio", intel, ai_enabled=True)), 2)
            snap.commit_vendor("ppio")
            self.assertEqual(snap.stage_vendor("ppio", intel, ai_enabled=True), [])
            pages[1].offer_hold = False
            self.assertEqual(snap.stage_vendor("ppio", intel, ai_enabled=True), [pages[1]])

    def test_held_quote_cannot_promote_free_entitlement(self):
        import ai_review
        corpus = ai_review.EvidenceCorpus()
        quote = "通过专属链接注册可获得 ¥50 代金券。"
        ai_review.build_user_prompt("ppio", "PPIO", {}, {},
            [{"url": self.guide, "stype": "activities", "title": "Nod", "text": quote,
              "offer_hold": True}], evidence_by_url=corpus)
        patch = {"changed": True, "summary": "注册送券",
                 "fields": {"free_quota": "新用户可领 50 元"},
                 "guide_meta": {"tiers": ["onetime"]},
                 "evidence": [{"url": self.guide, "quote": quote}]}
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(patch, corpus)
        patch["fields"] = {"promotions": "指南声称 50 元，领取条款待核"}
        patch.pop("guide_meta")
        self.assertTrue(ai_review.validate_patch(patch, corpus)["changed"])

    def test_html_directory_excludes_navigation_and_history(self):
        raw = ('<nav><a href="/docs/ark/old">历史旧活动</a></nav>'
               '<div class="title-abc">活动及公告</div><ul class="list-buildhash">'
               '<li><a href="/docs/ark/model-discount"><span>模型折扣</span></a></li>'
               '<li><a href="/docs/ark/history"><span>历史活动及公告</span></a></li>'
               '<li><a href="https://evil.test/docs/ark/fake">活动</a></li></ul>')
        self.assertEqual(html_index_urls(raw, "https://docs.volcengine.com/docs/ark/index",
                         "https://docs.volcengine.com/docs/ark/", "活动及公告", ["历史活动及公告"]),
                         ["https://docs.volcengine.com/docs/ark/model-discount"])

    def test_explicit_table_dates_override_active_heading(self):
        raw = """### 进行中的活动
| Agent/Coding Plan | minimax-m4 | 开始：2026年12月8日00:00:00 | 8 折 |
|  |  | 结束：2026年12月21日23:59:59 |  |
| ^^ | glm-5.4 | 开始：2026年11月23日00:00:00 | 8 折 |
|  |  | 结束：2027年1月31日23:59:59 |  |
| ^^ | unknown | 开始：2026年11月23日00:00:00 | 8 折 |
"""
        self.assertEqual(dated_table_windows(raw, date(2026,12,28)),
            [("minimax-m4","expired","2026-12-08","2026-12-21"),
             ("glm-5.4","active","2026-11-23","2027-01-31")])

    def test_index_failure_does_not_report_expiry(self):
        src = {"type": "activities", "url": self.index, "offer_index_prefix": self.prefix}
        with mock.patch.object(c, "fetch_url", return_value=c.PageResult(self.index, "offer_index", error="403")):
            pages = c.discover_index_offers(src, object(), timeout=(1, 1))
        self.assertEqual(len(pages), 1)
        self.assertFalse(pages[0].ok)
        self.assertFalse(pages[0].snapshot_ok)

    def test_offer_snapshot_ignores_unrelated_tutorial_changes(self):
        text = self.guide_body + "\n" * 5 + "unrelated sample version 1"
        first = c._snapshot_fact_text(text, offer_discovered=True)
        self.assertEqual(first, c._snapshot_fact_text(text.replace("version 1", "version 2"), offer_discovered=True))
        self.assertNotEqual(first, c._snapshot_fact_text(text.replace("¥50", "¥30"), offer_discovered=True))
        self.assertIn(self.claim, first)


# Dated MOSS scenarios are fixtures, not assertions about today's mutable overlay.
# The missing-rate case must remain testable after official pricing is confirmed.
_MOSS_UNVERIFIED = {
    "free_quota": "未见账户级注册赠金；当前免费额度未核实。",
    "validity": "MOSS-MOVA-1.1 限免已结束，模型页仍标 0 积分，新费率待官方明确。",
    "free_models": ["未核实当前可用的免费模型。"],
    "promotions": "",
    "guide_meta": {
        "tiers": [], "model_api": False, "no_card": False, "signup": "email",
        "short": "未核实当前免费额度；MOSS-MOVA-1.1 新费率待核实",
        "tip": "限免已结束，不要按旧 0 积分推断可免费调用。",
    },
}
_MOSS_CONFIRMED_RATE = {
    **_MOSS_UNVERIFIED,
    "validity": "MOSS-MOVA-1.1 已明确计费：480p ¥0.50/秒、768p ¥0.90/秒。",
    "free_models": [
        "未核实当前可用的免费模型。",
        "MOSS-MOVA-1.1 已付费：480p ¥0.50/秒、768p ¥0.90/秒。",
    ],
    "guide_meta": {
        **_MOSS_UNVERIFIED["guide_meta"],
        "short": "未核实当前免费额度；MOSS-MOVA-1.1 已明确计费",
        "tip": "MOSS-MOVA-1.1 已付费。",
    },
}


class TestOfferExpiry(unittest.TestCase):
    def test_exact_offset_deadline(self):
        self.assertTrue(deadline_active("2027-01-04T10:00:00+08:00",
                                       datetime(2027, 1, 4, 1, 59, tzinfo=timezone.utc)))
        self.assertFalse(deadline_active("2027-01-04T10:00:00+08:00",
                                        datetime(2027, 1, 4, 2, 0, tzinfo=timezone.utc)))
        self.assertTrue(deadline_active("2026-12-31", date(2026, 12, 31)))
        self.assertFalse(deadline_active("2026-12-31", date(2027, 1, 1)))
        for malformed in ("2026-02-30", "2026-12-31T12:00", "2026-12-31T25:00+08:00"):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                parse_deadline(malformed)

    def test_actual_expiring_offers(self):
        volc = profiles.get_provider_profile("volcengine_doubao")
        self.assertIn("5%", c.sanitize_profile_view(volc, date(2026, 12, 31))["invite_reward"])
        expired = c.sanitize_profile_view(volc, date(2027, 1, 1))
        self.assertEqual(expired["invite_reward"], "")
        self.assertIn("2027-03-31", expired["notes"])
        self.assertIn("onetime", profiles.get_guide_meta("volcengine_doubao", date(2027, 1, 1))["tiers"])
        self.assertIn("limited", profiles.get_guide_meta("fireworks_ai", date(2027, 1, 7))["tiers"])
        self.assertNotIn("limited", profiles.get_guide_meta("fireworks_ai", date(2027, 1, 8))["tiers"])
        self.assertEqual(c.sanitize_profile_view(profiles.get_provider_profile("fireworks_ai"),
                                                date(2027, 1, 8))["free_models"], [])
        self.assertEqual(profiles.get_guide_meta("ant_dtmaas", datetime(2027, 1, 4, 2, 0,
                         tzinfo=timezone.utc))["tiers"], ["onetime"])

    def test_expiry_withdraws_all_current_views_and_keeps_earned_credits(self):
        now = datetime(2026,12,28,7,0,tzinfo=timezone.utc)
        with mock.patch.dict(profiles._PROFILE_OVERRIDES, {"moss": _MOSS_UNVERIFIED}):
            moss = c.sanitize_profile_view(profiles.get_provider_profile("moss"), now)
            self.assertNotIn("MOSS-MOVA-1.1", str(moss["free_models"]))
            self.assertNotIn("限免", profiles.get_guide_meta("moss", now)["short"])
            self.assertEqual(moss["promotions"], "")
        ant_day = datetime(2027,1,4,2,0,tzinfo=timezone.utc)
        ant = c.sanitize_profile_view(profiles.get_provider_profile("ant_dtmaas"), ant_day)
        self.assertNotIn("lingsante-3.1-flash", str(ant["free_models"]).lower())
        self.assertIn("1,000 Credits", profiles.get_guide_meta("ant_dtmaas", ant_day)["short"])
        self.assertNotIn("LingSante", profiles.get_guide_meta("ant_dtmaas", ant_day)["short"])
        # Conatus has a vendor-defined end date which can be extended.
        # Exercise both sides of the actual configured expiry, independently
        # of the fixed Tencent acquisition cutoff below.
        end = parse_deadline(profiles.get_guide_meta("qiniu")["tier_deadlines"]["limited"])
        active_day = end.date() if isinstance(end, datetime) else end
        expired_day = active_day + timedelta(days=1)
        active = c.sanitize_profile_view(profiles.get_provider_profile("qiniu"), active_day)
        self.assertIn("qiniu/conatus-free", str(active["free_models"]))
        self.assertIn("每日 1 亿", active["free_quota"])
        self.assertIn("limited", profiles.get_guide_meta("qiniu", active_day)["tiers"])
        qiniu = c.sanitize_profile_view(profiles.get_provider_profile("qiniu"), expired_day)
        self.assertEqual(len(qiniu["free_models"]), 1)
        self.assertIn("nemotron-3-ultra", qiniu["free_models"][0])
        self.assertNotIn("每日 1 亿", qiniu["free_quota"])
        self.assertIn("evaluation", profiles.get_guide_meta("qiniu", expired_day)["tiers"])
        self.assertNotIn("limited", profiles.get_guide_meta("qiniu", expired_day)["tiers"])
        day = date(2027,1,1)
        tencent = c.sanitize_profile_view(profiles.get_provider_profile("tencent_hunyuan"), day)
        self.assertEqual(tencent["free_quota"], "")
        self.assertIn("1 年", tencent["validity"])
        self.assertTrue(tencent["free_models"])
        inception = c.sanitize_profile_view(profiles.get_provider_profile("inception_labs"), date(2026,12,29))
        self.assertEqual(inception["free_models"], [])
        self.assertEqual(inception["free_quota"], "")
        self.assertNotIn("Hy4 preview", str(c.sanitize_profile_view(
            profiles.get_provider_profile("codebuddy_workbuddy"), date(2026,12,28))["free_models"]))

    def test_moss_missing_and_confirmed_paid_rates_both_exclude_free_tiers(self):
        now = datetime(2026, 12, 28, 7, 21, tzinfo=timezone.utc)
        scenarios = [
            (_MOSS_UNVERIFIED, "Current free quota is unverified; MOSS-MOVA-1.1 billing remains unverified.",
             ("新费率待官方明确", "0 积分")),
            (_MOSS_CONFIRMED_RATE, "No verified current free allowance; confirmed pricing for MOSS-MOVA-1.1.",
             ("¥0.50/秒", "¥0.90/秒")),
        ]
        vendor = {"id": "moss", "brand": "MOSS", "homepage": "https://platform.moss.cn/"}
        for overlay, english, expected in scenarios:
            with self.subTest(summary=overlay["guide_meta"]["short"]), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "free_api_summaries_en.json").write_text(json.dumps({
                    "moss": {"source": overlay["guide_meta"]["short"], "en": english},
                }, ensure_ascii=False), encoding="utf-8")
                with mock.patch.dict(profiles._PROFILE_OVERRIDES, {"moss": overlay}), \
                        mock.patch.object(c, "__file__", str(root / "crawler_llm_intel.py")):
                    moss = c.sanitize_profile_view(profiles.get_provider_profile("moss"), now)
                    meta = profiles.get_guide_meta("moss", now)
                    self.assertEqual(meta["tiers"], [])
                    self.assertFalse(meta.get("model_api"))
                    self.assertEqual(moss["promotions"], "")
                    for value in expected:
                        self.assertIn(value, moss["validity"])
                    self.assertNotIn("当前 0 积分限时免费", str(moss["free_models"]))
                    row = c.build_quotas_payload([vendor], {})["vendors"][0]
                    self.assertFalse(row["in_guide"])
                    self.assertFalse(row["model_api"])
                    self.assertEqual(row["tiers"], [])
                    self.assertEqual(row["summary_en"], english)

    def test_paid_and_unverified_entitlements_do_not_become_free_tiers(self):
        for vid in ("ppio", "moonshot_kimi", "morph_labs"):
            self.assertFalse(profiles.get_guide_meta(vid).get("tiers", []), vid)
