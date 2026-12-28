"""AI 核查通道：补丁校验、证据闸门、LLM 后端回退与本地核查包。"""

import contextlib
import io
import json
import os
import re
import tempfile
import types
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import ai_review
import atomic_io
import crawler_llm_intel
import provider_profiles

ROOT = Path(__file__).resolve().parent.parent


class TestAiReviewApplyPatches(unittest.TestCase):
    """测试 ai_review.apply_patches 补丁叠加与证据保留"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.overlay_path = Path(self.temp_dir.name) / "profile_overrides.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_apply_patches_accumulates_vendors(self):
        # 第一次给 vendor_a 打补丁
        patch_a = {
            "changed": True,
            "summary": "更新 vendor_a 免费额度",
            "fields": {"free_quota": "每月 100 万 tokens"},
            "evidence": ["每月 100 万 tokens 免费"],
        }
        ai_review.apply_patches(self.overlay_path, {"vendor_a": patch_a})

        saved_1 = json.loads(self.overlay_path.read_text(encoding="utf-8"))
        self.assertIn("vendor_a", saved_1)
        self.assertEqual(saved_1["vendor_a"]["free_quota"], "每月 100 万 tokens")
        self.assertEqual(saved_1["vendor_a"]["_evidence"], ["每月 100 万 tokens 免费"])

        # 第二次给 vendor_b 打补丁，不能覆盖掉 vendor_a
        patch_b = {
            "changed": True,
            "summary": "更新 vendor_b 免费额度",
            "fields": {"free_quota": "注册赠送 $5"},
            "evidence": ["注册赠送 $5 代金券"],
        }
        ai_review.apply_patches(self.overlay_path, {"vendor_b": patch_b})

        saved_2 = json.loads(self.overlay_path.read_text(encoding="utf-8"))
        self.assertIn("vendor_a", saved_2, "vendor_a 必须被保留，不能丢失")
        self.assertIn("vendor_b", saved_2, "vendor_b 必须被追加")
        self.assertEqual(saved_2["vendor_a"]["free_quota"], "每月 100 万 tokens")
        self.assertEqual(saved_2["vendor_b"]["free_quota"], "注册赠送 $5")

    def test_apply_patches_evidence_cap(self):
        evidences = [f"证据第 {i} 条" for i in range(25)]
        patch = {
            "changed": True,
            "summary": "批量证据",
            "fields": {"free_quota": "test"},
            "evidence": evidences,
        }
        ai_review.apply_patches(self.overlay_path, {"vendor_c": patch})
        saved = json.loads(self.overlay_path.read_text(encoding="utf-8"))
        stored_ev = saved["vendor_c"]["_evidence"]
        self.assertEqual(len(stored_ev), 20)
        self.assertEqual(stored_ev[-1], "证据第 24 条")


class TestAiReviewValidatePatch(unittest.TestCase):
    """测试 ai_review.validate_patch 的防幻觉逐字证据闸门与字段校验"""

    def setUp(self):
        self.corpus = {"https://bigmodel.cn": ["智谱 AI 开放平台面向新用户赠送 2000 万 tokens 资源包，Flash 全家桶永久 0 元免费。"]}

    def test_valid_patch_passes(self):
        patch = {
            "changed": True,
            "summary": "更新智谱额度",
            "fields": {"free_quota": "2000 万 tokens 资源包"},
            "evidence": [{"quote": "新用户赠送 2000 万 tokens 资源包", "url": "https://bigmodel.cn"}],
            "guide_meta": {"tiers": ["permanent"], "signup": "email", "scenarios": ["code"]},
        }
        res = ai_review.validate_patch(patch, self.corpus)
        self.assertTrue(res["changed"])
        self.assertEqual(res["summary"], "更新智谱额度")
        self.assertEqual(res["fields"]["free_quota"], "2000 万 tokens 资源包")

    def test_explicit_tier_deadlines_are_validated_and_clearable(self):
        patch = {"changed": True, "summary": "活动截止日期",
                 "fields": {"free_quota": "活动期内领取额度"},
                 "evidence": [{"quote": "新用户赠送 2000 万 tokens 资源包", "url": "https://bigmodel.cn"}],
                 "guide_meta": {"tiers": ["permanent", "limited"], "tier_deadlines": {"limited": "2026-12-31"}}}
        self.assertEqual(ai_review.validate_patch(patch, self.corpus)["guide_meta"]["tier_deadlines"],
                         {"limited": "2026-12-31"})
        patch["guide_meta"]["tier_deadlines"] = {"limited": "2027-01-04T10:00:00+08:00"}
        self.assertEqual(ai_review.validate_patch(patch, self.corpus)["guide_meta"]["tier_deadlines"],
                         {"limited": "2027-01-04T10:00:00+08:00"})
        patch["guide_meta"]["tier_deadlines"] = {}
        self.assertEqual(ai_review.validate_patch(patch, self.corpus)["guide_meta"]["tier_deadlines"], {})
        for deadlines in ({"limited": "2026-02-30"}, {"permanent": "2026-12-31"}, {"limited": "年底"}, []):
            patch["guide_meta"]["tier_deadlines"] = deadlines
            with self.assertRaises(ai_review.AiReviewError):
                ai_review.validate_patch(patch, self.corpus)

    def test_unchanged_patch_returns_unchanged(self):
        res = ai_review.validate_patch({"changed": False}, self.corpus)
        self.assertFalse(res["changed"])

    def test_hallucinated_evidence_rejected(self):
        fake_patch = {
            "changed": True,
            "summary": "虚假免费",
            "fields": {"free_quota": "1 亿 tokens"},
            "evidence": [{"quote": "完全由 AI 捏造不存在于页面的证据句子", "url": "https://fake.com"}],
        }
        with self.assertRaises(ai_review.AiReviewError) as ctx:
            ai_review.validate_patch(fake_patch, self.corpus)
        self.assertIn("逐字定位", str(ctx.exception))

    def test_invalid_field_name_rejected(self):
        invalid_field_patch = {
            "changed": True,
            "summary": "非法字段",
            "fields": {"invalid_random_field": "test"},
            "evidence": [{"quote": "Flash 全家桶永久 0 元免费", "url": "https://bigmodel.cn"}],
        }
        with self.assertRaises(ai_review.AiReviewError) as ctx:
            ai_review.validate_patch(invalid_field_patch, self.corpus)
        self.assertIn("非法字段", str(ctx.exception))


class TestDiffFocusedReviewAndSourceCooldown(unittest.TestCase):
    """diff 导向核查（快照存事实行 + prompt 聚焦变化行）与连续失败源冷却。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _page(self, text):
        return crawler_llm_intel.PageResult(
            url="https://example.com/pricing", stype="pricing",
            ok=True, snapshot_ok=True, snapshot_text=text,
            title="", text=text)

    def _vendor(self, page):
        v = crawler_llm_intel.VendorIntel(
            vendor_id="fv1", brand="FocusV", homepage="https://example.com",
            products=[])
        v.intel_pages = [page]
        return v

    def test_stage_records_fact_and_focus_diff(self):
        s1 = crawler_llm_intel.SnapshotState(self.root)
        s1.stage_vendor("fv1", self._vendor(self._page(
            "每月 100 万 tokens\n长期有效\n旧限速说明")))
        s1.commit_vendor("fv1")
        s1.save({"fv1"}, full_run=True)

        s2 = crawler_llm_intel.SnapshotState(self.root)
        key = crawler_llm_intel._snapshot_key("fv1", self._page(""))
        self.assertIn("每月 100 万 tokens",
                      s2.entries[key]["fact"], "条目应携带事实文本")

        changed = s2.stage_vendor("fv1", self._vendor(
            self._page("每月 100 万 tokens\n长期有效\n新限速说明")))
        self.assertEqual(len(changed), 1)
        focus = s2.focus.get("fv1")
        self.assertTrue(focus)
        self.assertEqual(focus[0]["removed"], ["旧限速说明"])
        self.assertEqual(focus[0]["added"], ["新限速说明"])

    def test_focus_prompt_section_and_halved_budget(self):
        page = self._page("Free tier: 100k tokens monthly. " * 4000)
        it = self._vendor(page)
        focus = [{"url": page.url, "stype": "pricing",
                  "removed": ["old rate 10 RPM"], "added": ["new rate 30 RPM"]}]
        p_focus = crawler_llm_intel.build_review_prompt(it, focus)
        p_plain = crawler_llm_intel.build_review_prompt(it)
        self.assertIn("【本次页面变化行】", p_focus)
        self.assertIn("- old rate 10 RPM", p_focus)
        self.assertIn("+ new rate 30 RPM", p_focus)
        self.assertNotIn("【本次页面变化行】", p_plain)
        self.assertLess(len(p_focus), len(p_plain),
                        "focus 时整页预算应减半（证据引文仍在原文区内即不伤闸门）")
        self.assertIn("Free tier: 100k tokens monthly.", p_focus,
                      "变化行证据必须仍能在语料中逐字定位")

    def test_source_failure_cooldown_persist_and_reopen(self):
        today = date.today()
        key = "fv1|pricing|https://example.com/pricing"
        s = crawler_llm_intel.SnapshotState(self.root)
        for _ in range(crawler_llm_intel.SOURCE_SKIP_FAILS - 1):
            s.record_failure(key, today.isoformat())
        self.assertFalse(s.should_skip_source(key, today.isoformat()),
                         "未达阈值不跳过")
        s.record_failure(key, today.isoformat())
        self.assertTrue(s.should_skip_source(key, today.isoformat()))
        s.save({"fv1"}, full_run=True)

        s2 = crawler_llm_intel.SnapshotState(self.root)
        self.assertTrue(s2.should_skip_source(key, today.isoformat()),
                        "冷却状态应随 llm-intel-state.json 持久化")
        reopen = (today + timedelta(days=crawler_llm_intel.SOURCE_RETRY_DAYS))
        self.assertFalse(s2.should_skip_source(key, reopen.isoformat()),
                         "冷却到期自动放行重试")
        s2.clear_failure(key)
        self.assertFalse(s2.should_skip_source(key, today.isoformat()),
                         "抓取成功清零后不再跳过")


class TestIntelChangelogAndStaleReview(unittest.TestCase):
    """情报变更日志的追加/置顶/裁剪，与例行复查的超期判定。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _entry(self, vid="vendor_a", brand="Vendor A", summary="额度翻倍",
               diffs=(("free_quota", "旧额度", "新额度"),)):
        return {"vendor_id": vid, "brand": brand, "summary": summary,
                "diffs": list(diffs)}

    def test_fmt_compacts_without_losing_differences_after_legacy_limit(self):
        self.assertEqual(crawler_llm_intel._changelog_fmt(None), "（原无此项）")
        self.assertEqual(crawler_llm_intel._changelog_fmt(["a", "b"]), "a、b")
        shared = "字" * 400
        before = crawler_llm_intel._changelog_fmt(shared + "\n5 折")
        after = crawler_llm_intel._changelog_fmt(shared + "\n7 折")
        self.assertEqual(before, shared + " 5 折")
        self.assertEqual(after, shared + " 7 折")

    def test_append_keeps_field_arrows_distinct_from_the_diff_separator(self):
        path = self.root / crawler_llm_intel.CHANGELOG_MD
        entry = self._entry(diffs=(("free_models", "文字 → 图片", "文字 → 视频"),))
        crawler_llm_intel.append_intel_changelog(path, "2026-09-25", [entry])
        stored = crawler_llm_intel.parse_intel_changelog(path.read_text(encoding="utf-8"))
        self.assertEqual(stored[0]["diffs"],
                         [("free_models", "文字\u00a0→\u00a0图片 → 文字\u00a0→\u00a0视频")])

    def test_append_creates_then_merges_same_day_and_prepends_new_day(self):
        p = self.root / crawler_llm_intel.CHANGELOG_MD
        crawler_llm_intel.append_intel_changelog(p, "2026-09-25", [self._entry()])
        crawler_llm_intel.append_intel_changelog(p, "2026-09-25", [
            self._entry(vid="vendor_b", brand="Vendor B", summary="下线旧模型",
                        diffs=[("free_models", "a、b", "a")])])
        content = p.read_text(encoding="utf-8")
        self.assertEqual(content.count("## 2026-09-25"), 1, "同日必须并入一个日块")
        self.assertIn("`free_models`：a、b → a", content)
        crawler_llm_intel.append_intel_changelog(p, "2026-09-26", [
            self._entry(vid="vendor_c", brand="Vendor C", summary="新活动")])
        content = p.read_text(encoding="utf-8")
        self.assertLess(content.find("## 2026-09-26"), content.find("## 2026-09-25"),
                        "新日块置顶（最新在前）")

    def test_append_preserves_oldest_days_over_feed_budget(self):
        p = self.root / crawler_llm_intel.CHANGELOG_MD
        for d in range(1, 15):
            crawler_llm_intel.append_intel_changelog(
                p, f"2026-08-{d:02d}",
                [self._entry(vid=f"v{i}", brand=f"V{i}") for i in range(20)])
        content = p.read_text(encoding="utf-8")
        n_vendors = content.count("### ")
        self.assertEqual(n_vendors, 280)
        self.assertIn("## 2026-08-01", content, "旧策展引用的日块必须保留")
        self.assertIn("## 2026-08-14", content)
        self.assertEqual(len(crawler_llm_intel.parse_intel_changelog(content)), 280)
        out = self.root / "feeds"
        out.mkdir()
        self.assertEqual(crawler_llm_intel.write_intel_changes_feed(out, content),
                         crawler_llm_intel.INTEL_CHANGES_LIMIT)

    def test_stale_vendors_orders_oldest_first_and_covers_never_reviewed(self):
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.reviews = {"a": "2026-08-01", "b": "2026-09-20", "c": "2026-09-01"}
        stale = snaps.stale_vendors(["a", "b", "c", "d"], days=45, today="2026-09-25")
        # cutoff = 2026-08-11：b/c 未超期；a 超期；d 从未核查（视为最久）
        self.assertEqual(stale, ["d", "a"])

    def test_mark_reviewed_persists_in_save(self):
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.mark_reviewed("a", when="2026-09-25")
        snaps.save({"a"}, full_run=True)
        reloaded = crawler_llm_intel.SnapshotState(self.root)
        self.assertEqual(reloaded.reviews.get("a"), "2026-09-25")

    def test_legacy_state_without_reviews_loads(self):
        (self.root / crawler_llm_intel.SNAPSHOT_STATE).write_text(
            json.dumps({"sources": {"a|x|u": {"sha256": "h"}}}), encoding="utf-8")
        snaps = crawler_llm_intel.SnapshotState(self.root)
        self.assertEqual(snaps.reviews, {})
        self.assertIn("a|x|u", snaps.entries)


class TestEvidenceQuoteLinks(unittest.TestCase):
    """巡检证据引文的链接落地口径：相对地址按出处补全 + 截断不切链接。

    厂商发布的 .md 把站内链接写成 `[Active project](/docs/api-key#google-cloud-projects)`；
    这样的引文原样进 README 既过不了「README 本地链接必须存在」的守卫，读者点了也是 404。
    """

    BASE = "https://aistudio.google.com/docs/billing.md"

    def test_root_relative_href_becomes_absolute(self):
        out = provider_profiles.absolutize_md_links(
            "See [Active project](/docs/api-key#google-cloud-projects) for details.",
            self.BASE)
        self.assertEqual(
            out,
            "See [Active project](https://aistudio.google.com/docs/api-key"
            "#google-cloud-projects) for details.")

    def test_relative_forms_all_absolutized(self):
        cases = {
            "[a](./pricing)": "https://aistudio.google.com/docs/pricing",
            "[a](../free)": "https://aistudio.google.com/free",
            "[a](guide/quickstart)": "https://aistudio.google.com/docs/guide/quickstart",
            "[a](//cdn.x.io/p.png)": "https://cdn.x.io/p.png",
            "![a](/img/x.png)": "https://aistudio.google.com/img/x.png",
        }
        for md, want in cases.items():
            got = provider_profiles.absolutize_md_links(f"引文 {md} 结尾", self.BASE)
            self.assertIn(f"]({want})", got, f"{md} 未按 {self.BASE} 补全: {got}")

    def test_absolute_and_anchor_hrefs_untouched(self):
        for md in ("[a](https://x.io/p)", "[a](http://x.io/p)",
                   "[a](mailto:x@y.z)", "[a](#section)"):
            text = f"前 {md} 后"
            self.assertEqual(provider_profiles.absolutize_md_links(text, self.BASE),
                             text, f"{md} 本就不是相对地址，不该被改写")
        self.assertIn("](https://aistudio.google.com/docs/x)",
                      provider_profiles.absolutize_md_links("前 [a](/docs/x) 后",
                                                             self.BASE))

    def test_no_base_or_no_link_is_a_noop(self):
        text = "[a](/docs/x)"
        self.assertEqual(provider_profiles.absolutize_md_links(text, ""), text)
        plain = "免费额度 100 万 tokens"
        self.assertEqual(provider_profiles.absolutize_md_links(plain, self.BASE), plain)

    def test_trim_never_leaves_split_link_markup(self):
        quote = ("For the free tier, choose a project and read "
                 "[Active project](https://aistudio.google.com/docs/api-key"
                 "#google-cloud-projects) before you claim credits at all.")
        out = provider_profiles._trim_quote(quote, 120)
        self.assertLessEqual(len(out), 120)
        self.assertTrue(out.endswith("…"))
        # 不许漏出没闭合的链接记号
        self.assertNotIn("](", out)
        self.assertEqual(out.count("["), out.count("]"))
        # 被摘掉 URL 的链接保留文字，事实本体不丢
        self.assertIn("Active project", out)

    def test_trim_keeps_short_text_intact(self):
        text = "免费额度 [100 万](https://x.io/p) tokens"
        self.assertEqual(provider_profiles._trim_quote(text, 120), text)

    def test_rendered_evidence_row_has_no_relative_link(self):
        """落进 README 的那一行必须只剩可点的绝对地址。"""
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="google_gemini", brand="Gemini", homepage="", products=[])
        intel.evidence = {"free_tier": [crawler_llm_intel.Snippet(
            text="See [Active project](/docs/api-key#google-cloud-projects) "
                 "for the free tier rules.",
            url=self.BASE, stype="free_quota")]}
        prof = provider_profiles.get_provider_profile("google_gemini")
        # 机翻走真网络且会把结果写进缓存；这里只关心链接口径，原文照抄即可
        with mock.patch.object(provider_profiles, "translate_to_zh",
                               side_effect=lambda t, **k: t):
            row = [ln for ln in provider_profiles.render_freellm_table(intel, prof, 1)
                   if "实时巡检证据" in ln]
        self.assertEqual(len(row), 1, f"证据行没渲染出来: {row}")
        self.assertIn("](https://aistudio.google.com/docs/api-key#google-cloud-projects)",
                      row[0], f"相对地址没补全: {row[0]}")
        for text, target in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", row[0]):
            self.assertTrue(target.startswith("http"),
                            f"证据行漏出非绝对地址: [{text}]({target})")

    def test_evidence_row_translates_body_with_model_numbers(self):
        """证据行必须汉化整句英文，含型号串不能退回原文。

        这是「证据行中文占比过低」的渲染层门禁：全库扫 README 会被存量脏行
        一起挡红，故在渲染入口钉住行为，存量由后续巡检逐步刷成中文。
        """
        sentences = (
            "Sign up today and unlock AI compute, storage, and managed K8s, built for your business.",
            "Example: Let's say your RPM = 50 and your TPM = 200K for the free tier.",
            "Don't panic! Every new API key comes with 10M free tokens!",
        )
        saved_cache = dict(provider_profiles._TRANS_CACHE)
        try:
            for sentence in sentences:
                provider_profiles._TRANS_CACHE.pop(sentence, None)
                intel = crawler_llm_intel.VendorIntel(
                    vendor_id="akamai_cloud", brand="Akamai Cloud",
                    homepage="", products=[])
                intel.evidence = {"signup_bonus": [crawler_llm_intel.Snippet(
                    text=sentence, url=self.BASE, stype="free_quota")]}
                prof = provider_profiles.get_provider_profile("akamai_cloud")
                with mock.patch.object(provider_profiles, "_gtx_translate",
                                       return_value="已译成中文的证据句。"):
                    rows = [ln for ln in provider_profiles.render_freellm_table(
                        intel, prof, 70) if "实时巡检证据" in ln]
                self.assertEqual(len(rows), 1, sentence)
                self.assertIn("已译成中文的证据句", rows[0], sentence)
                self.assertNotIn(sentence[:25], rows[0], sentence)
        finally:
            provider_profiles._TRANS_CACHE.clear()
            provider_profiles._TRANS_CACHE.update(saved_cache)


class TestEvidenceKeyContract(unittest.TestCase):
    """巡检证据分组键契约：展示顺序里的键必须真实存在于 KEYWORD_GROUPS。

    历史 bug：render_freellm_table 曾读取 trial_bonus / monthly_sub / promotions /
    constraints 四个不存在的分组名，导致免费额度表只剩 free_tier 一类证据。
    """

    def test_display_order_keys_exist_in_keyword_groups(self):
        group_keys = {key for key, _label, _kw in crawler_llm_intel.KEYWORD_GROUPS}
        missing = [k for k in provider_profiles.EVIDENCE_DISPLAY_ORDER
                   if k not in group_keys]
        self.assertEqual(missing, [], f"证据展示键在 KEYWORD_GROUPS 中不存在: {missing}")

    def test_render_reads_evidence_keys_via_order_constant(self):
        """证据分组只能经 EVIDENCE_DISPLAY_ORDER 读取，禁止再硬编码分组名列表。"""
        src = Path(provider_profiles.__file__).read_text(encoding="utf-8")
        self.assertIn("for key in EVIDENCE_DISPLAY_ORDER:", src)
        # 旧写法是 for key in ["free_tier", "trial_bonus", ...] 这样的字面量列表
        self.assertNotIn('for key in [', src)


def _gemini_resp(status, message="", details=None):
    """构造 Gemini generateContent 的假响应：200 带候选文本，其余带 error 体。"""
    if status == 200:
        payload = {"candidates": [{"content": {"parts": [{"text": "{}"}]},
                                   "finishReason": "STOP"}]}
    else:
        payload = {"error": {"code": status, "message": message,
                             "details": details or []}}
    # 429/5xx 附带 Retry-After，保证退避等待被封顶在 1s（配合 setUp 里的 sleep 打桩）
    headers = {} if status == 200 else {"retry-after": "1"}
    return types.SimpleNamespace(status_code=status, text=json.dumps(payload),
                                 json=lambda: payload, headers=headers)


class TestGeminiFallbackChain(unittest.TestCase):
    """ai_review 免费层备选链：模型可用性、限流分流、故障判定与墙钟预算"""

    def setUp(self):
        self.orig_sleep = ai_review.time.sleep
        self.orig_fallback = ai_review.GEMINI_FALLBACK_MODELS
        ai_review.time.sleep = lambda seconds: None
        self.requests = []      # 实际请求到的模型（按序）
        self.script = []        # 预置响应序列，用尽后默认返回 200

    def tearDown(self):
        ai_review.time.sleep = self.orig_sleep
        ai_review.GEMINI_FALLBACK_MODELS = self.orig_fallback

    def _fake_post(self, url, headers=None, json=None, timeout=None):
        self.requests.append(url.rsplit("/", 1)[1].replace(":generateContent", ""))
        if self.script:
            status, message = self.script.pop(0)
            return _gemini_resp(status, message)
        return _gemini_resp(200)

    def _run(self, fallback=None, preferred=""):
        """跑一次 call_llm_gemini；fallback 用于把备选链收窄以聚焦断言。"""
        if fallback is not None:
            ai_review.GEMINI_FALLBACK_MODELS = list(fallback)
        patcher = mock.patch.object(ai_review.requests, "post", self._fake_post)
        patcher.start()
        self.addCleanup(patcher.stop)
        return ai_review.call_llm_gemini("prompt", api_key="test-key", model=preferred)

    # -- 备选链结构 -------------------------------------------------------

    def test_fallback_chain_is_stable_free_tier_models_only(self):
        """不纳入 preview 模型；首选 3.1 Flash-Lite，其余备选按系列排序。"""
        chain = ai_review.gemini_candidate_models("")
        self.assertEqual(chain[0], ai_review.GEMINI_DEFAULT_MODEL)
        for m in chain:
            self.assertNotIn("preview", m, "preview 模型仅约两周弃用通知，不适合长期兜底")
            self.assertTrue(m.startswith("gemini-"), m)

        self.assertEqual(chain[0], "gemini-3.1-flash-lite")
        full = [m for m in chain[1:] if not m.endswith("-lite")]
        lite = [m for m in chain[1:] if m.endswith("-lite")]
        self.assertGreater(len(lite), 0, "备选链应包含 Lite 模型作为最后兜底")
        self.assertLess(max(chain.index(m) for m in full),
                        min(chain.index(m) for m in lite),
                        "完整 Flash 系应排在 Lite 系之前")

        def version(m):
            num = m[len("gemini-"):].split("-")[0]
            return tuple(int(x) for x in num.split("."))

        self.assertEqual(full, sorted(full, key=version, reverse=True),
                         "完整 Flash 系应按版本新到旧排列")
        self.assertEqual(lite, sorted(lite, key=version, reverse=True),
                         "Lite 系应按版本新到旧排列")

    def test_candidate_models_pins_preferred_first_and_dedups(self):
        self.assertEqual(ai_review.gemini_candidate_models(""),
                         [ai_review.GEMINI_DEFAULT_MODEL,
                          *ai_review.GEMINI_FALLBACK_MODELS])
        cands = ai_review.gemini_candidate_models("gemini-3.6-flash")
        self.assertEqual(cands[0], "gemini-3.6-flash", "AI_REVIEW_MODEL 应钉死首选")
        self.assertEqual(len(cands), len(set(cands)), "备选链不应重复请求同一模型")

    def test_fallback_chain_documented_in_readme_and_contributing(self):
        """备选链改动必须同步 README / CONTRIBUTING，防止文档与代码漂移。"""
        root = ROOT
        chain = ai_review.gemini_candidate_models("")
        for name in ("README.md", "CONTRIBUTING.md"):
            text = (root / name).read_text(encoding="utf-8")
            for m in chain:
                self.assertIn(m, text, f"{name} 未列出备选模型 {m}")

    # -- 限流分流 ---------------------------------------------------------

    def test_sustained_rpm_limit_falls_through_to_next_model(self):
        """RPM/TPM 按模型独立计量：退避不缓解应换模型，而不是放弃整批。"""
        self.script = [(429, "Too many requests per minute")] * (
            ai_review.MAX_RATE_RETRIES + 1) + [(200, "")]
        out = self._run(fallback=["gemini-2.5-flash"])
        self.assertEqual(json.loads(out), {})
        self.assertEqual(self.requests[0], ai_review.GEMINI_DEFAULT_MODEL)
        self.assertEqual(self.requests[-1], "gemini-2.5-flash")
        self.assertEqual(len(self.requests), ai_review.MAX_RATE_RETRIES + 2,
                         "首选退避耗尽后应切到备选，而非直接终止")

    def test_daily_rpd_limit_aborts_without_fallback(self):
        """RPD 按项目共享：换模型无意义，必须立即终止且不消耗其他模型调用。"""
        self.script = [(429, "Resource has been exhausted (quota) per day for requests.")]
        with self.assertRaises(ai_review.AiQuotaExhausted):
            self._run(fallback=["gemini-2.5-flash"])
        self.assertEqual(self.requests, [ai_review.GEMINI_DEFAULT_MODEL])

    def test_all_models_rate_limited_is_reported_as_quota(self):
        """备选链全部限流 → 按额度耗尽整批终止（不是笼统的模型不可用）。"""
        self.script = [(429, "Too many requests per minute")] * 20
        with self.assertRaises(ai_review.AiQuotaExhausted):
            self._run(fallback=["gemini-3.7-flash", "gemini-2.5-flash-lite"])
        self.assertEqual(len(self.requests),
                         (ai_review.MAX_RATE_RETRIES + 1) * 3,
                         "3 个候选 × 每个退避耗尽")

    def test_model_missing_falls_through_but_config_error_is_fatal(self):
        self.script = [(404, "models/gemini-3.1-flash-lite was not found or not valid"),
                       (401, "API key not valid. Please pass a valid API key.")]
        with self.assertRaises(ai_review.AiReviewError) as ctx:
            self._run(fallback=["gemini-2.5-flash"])
        self.assertEqual(self.requests, [ai_review.GEMINI_DEFAULT_MODEL, "gemini-2.5-flash"])
        self.assertIn("401", str(ctx.exception), "401 应立即报错，不应继续换模型")

    # -- 故障判定与预算 ---------------------------------------------------

    def test_two_consecutive_5xx_is_reported_as_outage(self):
        """连续两个模型都 5xx：疑似 Google 侧整体故障，换厂商也会失败。"""
        self.script = [(503, "upstream unavailable")] * 6
        with self.assertRaises(ai_review.AiServiceOutage):
            self._run(fallback=["gemini-3.7-flash", "gemini-2.5-flash"])
        self.assertEqual(len(self.requests), ai_review.MAX_TRANSIENT_RETRIES + 2)

    def test_wall_clock_budget_stops_a_slow_review(self):
        """备选链变长后，超时重试叠加不能拖垮整轮巡检。"""
        ai_review.MAX_REVIEW_WALL_SECONDS = 30
        orig_monotonic = ai_review.time.monotonic
        ticks = iter([1000, 1200, 5000])
        ai_review.time.monotonic = lambda: next(ticks)
        self.addCleanup(setattr, ai_review.time, "monotonic", orig_monotonic)
        with self.assertRaises(ai_review.AiReviewError) as ctx:
            self._run(fallback=["gemini-2.5-flash"])
        self.assertIn("墙钟预算", str(ctx.exception))
        self.assertEqual(self.requests, [], "超预算不应发出任何请求")


class TestCallLlmTextChannel(unittest.TestCase):
    """正文翻译的纯文本通路：与 call_llm 共用后端，但不套 JSON 模式、换 system、放宽 max_tokens。"""

    def _capture_post(self, text_out="正文译文"):
        """打桩 requests.post，记录请求体并返回带纯文本的 Gemini 响应。"""
        import json as _json
        captured = {}

        def fake_post(url, headers=None, json=None, timeout=None):
            captured["url"] = url
            captured["body"] = json
            payload = {"candidates": [{"content": {"parts": [{"text": text_out}]},
                                       "finishReason": "STOP"}]}
            return types.SimpleNamespace(status_code=200, text=_json.dumps(payload),
                                         json=lambda: payload, headers={})
        patcher = mock.patch.object(ai_review.requests, "post", fake_post)
        patcher.start()
        self.addCleanup(patcher.stop)
        return captured

    def test_text_mode_uses_plain_mime_custom_system_and_bigger_tokens(self):
        captured = self._capture_post()
        out = ai_review.call_llm_text("原文", system="你是译者", api_key="k",
                                      backend="gemini")
        self.assertEqual(out, "正文译文")
        gen = captured["body"]["generationConfig"]
        self.assertEqual(gen["responseMimeType"], "text/plain",
                         "正文要原样 markdown，不能被强制成 JSON")
        self.assertEqual(gen["maxOutputTokens"], ai_review.BODY_MAX_TOKENS)
        self.assertEqual(captured["body"]["systemInstruction"]["parts"][0]["text"],
                         "你是译者", "system 必须是调用方给的译者提示，而非情报核查员")

    def test_json_channel_still_forces_json_and_reviewer_system(self):
        """档案核查仍走带核查 system 的 JSON 通路。"""
        captured = self._capture_post(text_out='{"ok": true}')
        ai_review.call_llm("prompt", api_key="k", backend="gemini")
        gen = captured["body"]["generationConfig"]
        self.assertEqual(gen["responseMimeType"], "application/json")
        self.assertEqual(gen["maxOutputTokens"], ai_review.MAX_TOKENS)
        self.assertEqual(captured["body"]["systemInstruction"]["parts"][0]["text"],
                         ai_review.SYSTEM_PROMPT)


class TestEvidenceQualityGuards(unittest.TestCase):
    """证据提取的反污染：链接发现排除营销页，事实行过滤样板 / 示例提示词文本"""

    def test_discovery_blocks_singular_case_study_path(self):
        # 回归：HARD_BAD_PATH 曾写作 case-studies?，只匹配复数，
        # /resources/case-study/<slug>（含 cost 字样）漏网后营销文案被当成证据
        bad = [
            "https://www.anyscale.com/resources/case-study/slug-with-cost",
            "https://example.com/case-studies/a",
            "https://example.com/events/ai-night",
            "https://example.com/whitepaper/gpu",
            "https://example.com/careers/engineer",
        ]
        good = [
            "https://example.com/pricing",
            "https://example.com/free-tier",
            "https://docs.example.com/billing/pricing",
        ]
        for url in bad:
            self.assertEqual(crawler_llm_intel.score_links(
                [(url, "x")], "https://example.com/"), [], url)
        scored = {u for _, u, _ in crawler_llm_intel.score_links(
            list((u, "x") for u in good), "https://example.com/")}
        self.assertEqual(scored, set(good))

    def test_fact_line_rejects_boilerplate_and_demo_prompts(self):
        reject = [
            "-上下文：我想推广公司的新产品。我的公司名为：智谱，"
            "新产品名为：ChatGLM 大模型，是一款面向大众的 AI 产品。",
            "此 cookie 对于在网站上进行信用卡交易是必需的。该服务由 Stripe.com 提供。",
            "你是一个专业的文案助手，请帮我写一段推广语。",
        ]
        accept = [
            "开始使用 25 个免费积分。在您的帐户页面上检查您的积分余额并购买额外的积分。",
            "免费套餐的运行有速率限制，大多数型号每分钟最多 40 个请求 (RPM)。",
            "停止新用户注册及充值服务，保留账号登录、账单查询和调用明细查询。",
            "邀请好友注册认证，狂得 2 亿最新模型 Tokens！",
        ]
        for line in reject:
            self.assertFalse(crawler_llm_intel._is_fact_line(line), line[:30])
        for line in accept:
            self.assertTrue(crawler_llm_intel._is_fact_line(line), line[:30])

    def test_cta_without_free_semantics_is_not_evidence(self):
        """型号里的数字不能顶替免费语义：纯营销 CTA 不进证据行。"""
        self.assertFalse(crawler_llm_intel._is_fact_line(
            "Sign up today and unlock AI compute, storage, and managed K8s, "
            "built for your business."))
        self.assertTrue(crawler_llm_intel._is_fact_line(
            "Get started with 25 free credits and check your balance on the account page."))


class TestLocalReviewChannel(unittest.TestCase):
    """本地 AI 核查通道（--review-export / --review-apply）：与远端共用证据闸门。"""

    PAGE = "免费额度政策：注册即送 每月 100 万 tokens，长期有效，仅限非商用。"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        page = crawler_llm_intel.PageResult(
            url="https://p.example/pricing", stype="pricing", ok=True,
            final_url="https://p.example/pricing", text=self.PAGE,
            title="Pricing")
        self.intel = crawler_llm_intel.VendorIntel(
            vendor_id="demo_vid", brand="Demo", homepage="https://p.example",
            products=[], intel_pages=[page])
        self.intel_by_id = {"demo_vid": self.intel}
        self.snaps = crawler_llm_intel.SnapshotState(self.root)
        self.snaps.changed_pages = {"demo_vid": []}

    def tearDown(self):
        self.tmp.cleanup()

    def _packet_dir(self):
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def test_atomic_packet_failure_preserves_prompt_and_manifest(self):
        c = crawler_llm_intel
        snapshots = c.SnapshotState(self.root)
        c.export_review_packets(self.root, {"demo_vid": "old"}, snapshots)
        prompt = self._packet_dir() / "demo_vid.prompt.md"
        manifest = self.root / c.REVIEW_PACKET_DIR / c.REVIEW_MANIFEST
        original = prompt.read_bytes(), manifest.read_bytes()
        replace = atomic_io.replace_with_retry

        def fail_prompt(src, dst):
            if dst == prompt:
                raise PermissionError
            replace(src, dst)

        with mock.patch.object(atomic_io, "replace_with_retry", side_effect=fail_prompt) as publish, \
                self.assertRaises(PermissionError):
            c.export_review_packets(self.root, {"demo_vid": "new"}, snapshots)
        self.assertEqual(publish.call_args.args[1], prompt)
        self.assertEqual((prompt.read_bytes(), manifest.read_bytes()), original)
        self.assertFalse(list(self.root.rglob("*.tmp")))

    def test_export_replays_missing_manifest_without_reexport(self):
        import state_transaction as tx
        c = crawler_llm_intel
        publish = tx.atomic_write_bytes

        def fail_manifest(target, data):
            if target.name == c.REVIEW_MANIFEST:
                raise PermissionError
            publish(target, data)

        with mock.patch.object(tx, "atomic_write_bytes", fail_manifest), self.assertRaises(PermissionError):
            c.export_review_packets(self.root, {"demo_vid": "材料"}, self.snaps)
        tx.recover(self.root)
        self.assertIn("demo_vid", c.read_packet_manifest(self.root))
        self.assertTrue((self._packet_dir() / "demo_vid.prompt.md").read_text(
            encoding="utf-8").endswith("材料\n"))

    def test_atomic_changelog_failure_preserves_history(self):
        path = self.root / crawler_llm_intel.CHANGELOG_MD
        path.write_bytes(b"# history\n\n## 2026-01-01\n### Demo\n")
        original = path.read_bytes()
        entry = dict(brand="Demo", vendor_id="demo", summary="更新", diffs=[])
        with mock.patch.object(atomic_io, "replace_with_retry", side_effect=PermissionError), \
                self.assertRaises(PermissionError):
            crawler_llm_intel.append_intel_changelog(path, "2026-01-02", [entry])
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(list(self.root.glob("*.tmp")))

    def test_export_writes_prompt_packet(self):
        prompt = crawler_llm_intel.build_review_prompt(self.intel)
        self.assertIn("每月 100 万 tokens", prompt)
        n = crawler_llm_intel.export_review_packets(self.root, {"demo_vid": prompt})
        self.assertEqual(n, 1)
        self.assertTrue((self._packet_dir() / "demo_vid.prompt.md").exists())

    def test_apply_validates_good_and_fabricated(self):
        import json as _json
        d = self._packet_dir()
        # 缺补丁：继续排队（changed_pages 保留）
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.changed_pages = {"demo_vid": []}
        out = crawler_llm_intel.run_local_review(
            self.root, {"demo_vid": []}, self.intel_by_id, snaps)
        self.assertEqual(out, {})
        self.assertEqual(snaps.changed_pages, {},
                         "缺包：哈希不前进（排队靠下次重抓，本地不 commit 即保留旧哈希）")
        crawler_llm_intel.export_review_packets(self.root, {"demo_vid": crawler_llm_intel.build_review_prompt(self.intel)}, snaps)
        # 臆造证据：拒绝并保持排队
        (d / "demo_vid.json").write_text(_json.dumps({
            "packet_revision": crawler_llm_intel.read_packet_manifest(self.root)["demo_vid"]["packet_revision"],
            "changed": True, "summary": "s",
            "fields": {"free_quota": "每月 200 万 tokens"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "每月 200 万 tokens 永久免费"}],
            }, ensure_ascii=False), encoding="utf-8", newline="\n")
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.changed_pages = {"demo_vid": []}
        out = crawler_llm_intel.run_local_review(
            self.root, {"demo_vid": []}, self.intel_by_id, snaps)
        self.assertEqual(out, {}, "证据无法逐字命中必须被闸门拒绝")
        # 逐字真证据：通过并改名 .applied
        (d / "demo_vid.json").write_text(_json.dumps({
            "packet_revision": crawler_llm_intel.read_packet_manifest(self.root)["demo_vid"]["packet_revision"],
            "changed": True, "summary": "补充限速说明",
            "fields": {"free_quota": "每月 100 万 tokens，仅限非商用"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "长期有效，仅限非商用"}],
            }, ensure_ascii=False), encoding="utf-8", newline="\n")
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.changed_pages = {"demo_vid": []}
        out = crawler_llm_intel.run_local_review(
            self.root, {"demo_vid": []}, self.intel_by_id, snaps)
        self.assertIn("free_quota", out["demo_vid"]["fields"])
        self.assertTrue((d / "demo_vid.json.applied").exists(),
                        "已应用的补丁必须改名，防止重复入库")

    def test_automatic_review_recovery_at_each_target(self):
        import state_transaction as tx
        c = crawler_llm_intel
        patch = dict(changed=True, summary="额度更新", fields={"free_quota": "更新"},
                     evidence=[{"url": "https://p.example", "quote": "更新"}])
        publish = tx.atomic_write_bytes
        for name in ("profile_overrides.json", c.CHANGELOG_MD, ".ai-changed", c.SNAPSHOT_STATE):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                batch = tx.Batch(root, "review-auto")
                c.adopt_patches(root, {"demo_vid": patch}, self.intel_by_id, batch=batch)
                snaps = c.SnapshotState(root)
                snaps.mark_reviewed("demo_vid")
                snaps.save({"demo_vid"}, full_run=True, batch=batch)

                def fail(target, data):
                    if target.name == name:
                        raise PermissionError
                    publish(target, data)

                with mock.patch.object(tx, "atomic_write_bytes", fail), self.assertRaises(PermissionError):
                    batch.commit()
                tx.recover(root)
                tx.recover(root)
                self.assertIn("demo_vid", c.SnapshotState(root).reviews)
                overlay = json.loads((root / "profile_overrides.json").read_bytes())
                self.assertEqual(overlay["demo_vid"]["_evidence"], patch["evidence"])
                self.assertEqual((root / c.CHANGELOG_MD).read_text(encoding="utf-8").count("### Demo"), 1)
                self.assertTrue((root / ".ai-changed").exists())
                tx.check_clean(root)

    def test_adopt_writes_overlay_and_changelog(self):
        import ai_review
        (self.root / "profile_overrides.json").write_text("{}", encoding="utf-8")
        patch = ai_review.validate_patch(
            {"changed": True, "summary": "额度调整",
             "fields": {"free_quota": "每月 100 万 tokens"},
             "evidence": [{"url": "https://p.example/pricing",
                           "quote": "长期有效，仅限非商用"}]},
            {"https://p.example/pricing": [self.PAGE]})
        n = crawler_llm_intel.adopt_patches(
            self.root, {"demo_vid": patch}, self.intel_by_id)
        self.assertGreaterEqual(n, 1)
        overlay = json.loads((self.root / "profile_overrides.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(overlay["demo_vid"]["free_quota"], "每月 100 万 tokens")
        self.assertTrue((self.root / crawler_llm_intel.CHANGELOG_MD).exists())
        self.assertTrue((self.root / ".ai-changed").exists())


class TestPacketRevalidation(unittest.TestCase):
    """本地核查使用当次来源页，导包和应用保持各自的写入范围。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "profile_overrides.json").write_text("{}", encoding="utf-8")
        page = crawler_llm_intel.PageResult(
            url="https://p.example/pricing", stype="pricing", ok=True,
            final_url="https://p.example/pricing",
            text=TestLocalReviewChannel.PAGE, title="",
            # 快照资格只认 requests 阶段的这两个字段：不填的话厂商压根没有
            # 快照条目，指纹退化成恒定的空摘要，「一致」证明不了任何事。
            snapshot_text=TestLocalReviewChannel.PAGE, snapshot_ok=True)
        self.snaps = crawler_llm_intel.SnapshotState(self.root)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="demo_vid", brand="Demo", homepage="",
            products=[], intel_pages=[page])
        self.snaps.stage_vendor("demo_vid", intel)
        self.snaps.commit_vendor("demo_vid")
        self.digest = crawler_llm_intel.vendor_snapshot_digest(
            self.snaps.entries, "demo_vid")
        self.vendors = [{"id": "demo_vid", "name": "Demo",
                         "homepage": "https://p.example"}]
        self.grouped = {"demo_vid": [
            {"vendor": "demo_vid", "type": "pricing",
             "url": "https://p.example/pricing"}]}
        # 包与 manifest 一律由 export 产出 —— 页头必须由代码写。
        # 早先的 fixture 自己补了页头，把「真实包没有页头 → 快进永不生效」
        # 这个断裂盖掉了，测试全绿而通道在真实数据上 100% 被拒。
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        d.mkdir(parents=True)
        self.snaps.stage_vendor("demo_vid", intel)
        crawler_llm_intel.export_review_packets(
            self.root, {"demo_vid": crawler_llm_intel.build_review_prompt(intel)}, self.snaps)
        (d / "demo_vid.json").write_text(json.dumps({
            "packet_revision": crawler_llm_intel.read_packet_manifest(self.root)["demo_vid"]["packet_revision"],
            "changed": True, "summary": "补充限速说明",
            "fields": {"free_quota": "每月 100 万 tokens，仅限非商用"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "长期有效，仅限非商用"}],
        }, ensure_ascii=False), encoding="utf-8", newline="\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_reexport_even_identical_material_requires_new_changed_answer(self):
        c = crawler_llm_intel
        directory = self.root / c.REVIEW_PACKET_DIR / "packets"
        packet = directory / "demo_vid.json"
        old = packet.read_bytes()
        prompt = packet.with_suffix(".prompt.md").read_text(encoding="utf-8").split("\n\n", 1)[1].rstrip("\n")
        c.export_review_packets(self.root, {"demo_vid": prompt}, self.snaps)
        page = c.PageResult(url=self.grouped["demo_vid"][0]["url"], stype="pricing", ok=True,
                            text=TestLocalReviewChannel.PAGE, snapshot_text=TestLocalReviewChannel.PAGE,
                            snapshot_ok=True)
        def apply():
            return c.apply_review_packets(self.root, self.snaps, self.vendors, self.grouped,
                                          lambda *_: c.VendorIntel("demo_vid", "Demo", "", [], intel_pages=[page]))
        self.assertEqual(apply(), set())
        self.assertEqual(packet.read_bytes(), old)
        self.assertFalse(packet.with_suffix(".json.applied").exists())
        self.assertFalse(self.snaps.reviews)
        revision = c.read_packet_manifest(self.root)["demo_vid"]["packet_revision"]
        packet.write_text(json.dumps({**json.loads(old), "packet_revision": revision}), encoding="utf-8")
        self.assertEqual(apply(), {"demo_vid"})

    def test_review_replay_does_not_duplicate_evidence_or_lose_pending_patch(self):
        import state_transaction as tx
        c = crawler_llm_intel
        path = self.root / c.REVIEW_PACKET_DIR / "packets/demo_vid.json"
        original = path.read_bytes()
        publish = tx.atomic_write_bytes
        pricing = self.grouped["demo_vid"][0]
        page = c.PageResult(url=pricing["url"], stype="pricing", ok=True,
                            text=TestLocalReviewChannel.PAGE, snapshot_text=TestLocalReviewChannel.PAGE,
                            snapshot_ok=True)
        refresh = mock.Mock(return_value=c.VendorIntel("demo_vid", "Demo", "", [], intel_pages=[page]))

        def fail_snapshot(target, data):
            if target.name == c.SNAPSHOT_STATE:
                raise PermissionError
            publish(target, data)

        with mock.patch.object(tx, "atomic_write_bytes", fail_snapshot), self.assertRaises(PermissionError):
            c.apply_review_packets(self.root, self.snaps, self.vendors, self.grouped, refresh)
        self.assertEqual(path.read_bytes(), original)
        tx.recover(self.root)
        tx.recover(self.root)
        refresh.assert_called_once()
        self.assertFalse(path.exists())
        self.assertEqual(path.with_suffix(".json.applied").read_bytes(), original)
        self.assertEqual(c.read_packet_manifest(self.root), {})
        self.assertIn("demo_vid", c.SnapshotState(self.root).reviews)
        overlay = json.loads((self.root / "profile_overrides.json").read_bytes())
        self.assertEqual(len(overlay["demo_vid"]["_evidence"]), 1)
        self.assertEqual((self.root / c.CHANGELOG_MD).read_text(encoding="utf-8").count("### Demo"), 1)
        tx.check_clean(self.root)

    def test_apply_refreshes_only_pending_vendors_and_keeps_other_snapshots(self):
        key = "other_vid|pricing|https://o.example/p"
        self.snaps.entries[key] = {"sha256": "other"}
        pricing = self.grouped["demo_vid"][0]
        self.grouped["demo_vid"].append({"type": "blog", "url": "https://p.example/blog"})
        self.vendors.append({"id": "other_vid"})
        page = crawler_llm_intel.PageResult(
            url=pricing["url"], stype="pricing", ok=True,
            text=TestLocalReviewChannel.PAGE, snapshot_text=TestLocalReviewChannel.PAGE,
            snapshot_ok=True)
        refresh = mock.Mock(return_value=crawler_llm_intel.VendorIntel(
            "demo_vid", "Demo", "", [], intel_pages=[page]))
        applied = crawler_llm_intel.apply_review_packets(
            self.root, self.snaps, self.vendors, self.grouped, refresh)
        refresh.assert_called_once_with(self.vendors[0], [pricing])
        self.assertEqual(applied, {"demo_vid"})
        self.snaps.save(applied, full_run=False)
        self.assertEqual(crawler_llm_intel.SnapshotState(self.root).entries[key], {"sha256": "other"})
        overlay = json.loads((self.root / "profile_overrides.json").read_text(encoding="utf-8"))
        self.assertIn("demo_vid", overlay)
        self.assertEqual(crawler_llm_intel.read_packet_manifest(self.root), {})
        packet_dir = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        self.assertTrue((packet_dir / "demo_vid.json.applied").is_file())

    def test_stale_evidence_rejected_even_when_local_digest_matches(self):
        page = crawler_llm_intel.PageResult(
            url="https://p.example/pricing", stype="pricing", ok=True,
            text="当前额度需要登录查看。", snapshot_text="当前额度需要登录查看。",
            snapshot_ok=True)
        intel = crawler_llm_intel.VendorIntel("demo_vid", "Demo", "", [], intel_pages=[page])
        entries = self.snaps.entries.copy()
        applied = crawler_llm_intel.apply_review_packets(
            self.root, self.snaps, self.vendors, self.grouped, lambda *_: intel)
        self.assertEqual(applied, set())
        self.assertEqual(self.snaps.entries, entries)
        self.assertEqual(self.snaps.reviews, {})
        self.assertEqual((self.root / "profile_overrides.json").read_text(encoding="utf-8"), "{}")
        packet_dir = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        self.assertTrue((packet_dir / "demo_vid.json").is_file())

    def test_export_registers_manifest(self):
        m = crawler_llm_intel.read_packet_manifest(self.root)
        self.assertEqual(m["demo_vid"]["digest"], self.digest,
                         "登记指纹必须与当前情报页快照一致（新闻页不进指纹）")

    def test_export_writes_packet_header(self):
        """导出产物包含核查包页头及原文。"""
        pkt = (self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
               / "demo_vid.prompt.md").read_text(encoding="utf-8")
        self.assertTrue(pkt.startswith(crawler_llm_intel.PACKET_HEADER),
                        "导出的包必须以核查包页头开头")
        self.assertIn("【官方页面原文】", pkt)


class TestReviewChannelHardening(unittest.TestCase):
    """本地核查通道加固的回归护栏：哈希前进 / 状态原子性与损坏处理 / 闸门语料 / 字段集对齐。"""

    OLD_TEXT = "免费额度政策：注册即送 每月 100 万 tokens，长期有效，仅限非商用。"
    NEW_TEXT = "免费额度政策：注册即送 每月 200 万 tokens，长期有效，仅限非商用。"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "profile_overrides.json").write_text("{}", encoding="utf-8")
        self.vendors = [{"id": "demo_vid", "brand": "Demo",
                         "homepage": "https://p.example"}]
        self.grouped = {"demo_vid": [
            {"vendor": "demo_vid", "type": "pricing",
             "url": "https://p.example/pricing"}]}

    def tearDown(self):
        self.tmp.cleanup()

    def _intel(self, text):
        page = crawler_llm_intel.PageResult(
            url="https://p.example/pricing", stype="pricing", ok=True,
            final_url="https://p.example/pricing", text=text, title="Pricing",
            snapshot_text=text, snapshot_ok=True)
        return crawler_llm_intel.VendorIntel(
            vendor_id="demo_vid", brand="Demo", homepage="https://p.example",
            products=[], intel_pages=[page])

    def test_fresh_apply_advances_snapshot_hash(self):
        """完整本地周期：export→填包→apply 实抓重验后哈希必须前进，不再每轮重复排队。"""
        vid = "demo_vid"
        # 第一轮：基线建档（旧页面）
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor(vid, self._intel(self.OLD_TEXT))
        snaps.save({vid}, full_run=True)
        # 第二轮：页面变化 → 导包 → rollback（与 main 的 export 分支一致）
        snaps = crawler_llm_intel.SnapshotState(self.root)
        changed = snaps.stage_vendor(vid, self._intel(self.NEW_TEXT))
        self.assertTrue(changed, "页面文本变化必须被检出")
        prompt = crawler_llm_intel.build_review_prompt(self._intel(self.NEW_TEXT), snaps.focus.get(vid))
        crawler_llm_intel.export_review_packets(self.root, {vid: prompt}, snaps)
        snaps.rollback_vendor(vid)
        snaps.save({vid}, full_run=True)
        self.assertEqual(snaps.changed_pages, {}, "rollback 后变化队列应清空")
        # 填包：证据逐字出自新页面原文
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        (d / f"{vid}.json").write_text(json.dumps({
            "packet_revision": crawler_llm_intel.read_packet_manifest(self.root)[vid]["packet_revision"],
            "changed": True, "summary": "额度翻倍",
            "fields": {"free_quota": "每月 200 万 tokens"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "每月 200 万 tokens，长期有效"}],
        }, ensure_ascii=False), encoding="utf-8", newline="\n")
        snaps = crawler_llm_intel.SnapshotState(self.root)
        applied = crawler_llm_intel.apply_review_packets(
            self.root, snaps, self.vendors, self.grouped,
            lambda *_: self._intel(self.NEW_TEXT))
        self.assertEqual(applied, {vid})
        self.assertNotIn(vid, snaps.changed_pages)
        snaps.save(applied, full_run=False)
        # 关键断言：快照已前进到新页面哈希 —— 再抓同一页面不再报变化
        snaps = crawler_llm_intel.SnapshotState(self.root)
        self.assertEqual(snaps.stage_vendor(vid, self._intel(self.NEW_TEXT)), [],
                         "采纳后哈希不前进 → 同一变化每轮重新检出（死循环回归）")
        overlay = json.loads((self.root / "profile_overrides.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(overlay[vid]["free_quota"], "每月 200 万 tokens")

    def test_second_apply_over_existing_applied_file(self):
        """Windows 上 rename 撞已存在的 .applied 会崩；replace 必须静默覆盖。"""
        vid = "demo_vid"
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor(vid, self._intel(self.OLD_TEXT))
        snaps.save({vid}, full_run=True)
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor(vid, self._intel(self.NEW_TEXT))
        prompt = crawler_llm_intel.build_review_prompt(self._intel(self.NEW_TEXT), snaps.focus.get(vid))
        crawler_llm_intel.export_review_packets(self.root, {vid: prompt}, snaps)
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        # 上一轮采纳的残留：第二次过闸时目标文件已存在
        (d / f"{vid}.json.applied").write_text('{"changed": false}',
                                               encoding="utf-8")
        (d / f"{vid}.json").write_text(json.dumps({
            "packet_revision": crawler_llm_intel.read_packet_manifest(self.root)[vid]["packet_revision"],
            "changed": True, "summary": "额度翻倍",
            "fields": {"free_quota": "每月 200 万 tokens"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "每月 200 万 tokens，长期有效"}],
        }, ensure_ascii=False), encoding="utf-8", newline="\n")
        intel_by_id = {vid: self._intel(self.NEW_TEXT)}
        busy = PermissionError("busy")
        busy.winerror = 5
        failures = [busy]

        def replace(src, dst):
            if dst.suffix == ".applied" and failures:
                raise failures.pop()
            os.replace(src, dst)

        with mock.patch.object(atomic_io, "_WINDOWS", True), \
                mock.patch.object(atomic_io, "os") as system, \
                mock.patch.object(crawler_llm_intel, "adopt_patches",
                                  wraps=crawler_llm_intel.adopt_patches) as adopt:
            system.replace.side_effect = replace
            out = crawler_llm_intel.run_local_review(
                self.root, {vid: []}, intel_by_id, snaps)
        self.assertFalse(failures)
        adopt.assert_called_once()
        self.assertTrue(json.loads((d / f"{vid}.json.applied").read_text(encoding="utf-8"))["changed"])
        self.assertIn(vid, out, "已有 .applied 残留时二次采纳必须成功")

    def test_state_with_utf8_bom_is_read_not_treated_as_corrupt(self):
        """带 BOM 的 state 必须照常读出来，不能判损坏。

        磁盘模式遇到损坏 state 会 exit 2 卡住当天巡检，所以「什么算损坏」要收紧：
        BOM 不是损坏，是编码前缀。实测本仓库 Windows PowerShell 5.1 的
        `Set-Content -Encoding UTF8` 默认就写 BOM（审计时踩到过），手改/坏合并也常见。
        读用 `utf-8-sig`：带不带 BOM 是同一份 JSON，两边都收。

        夹具先让 `save()` 落一份**规范格式**的 state（BOM 那个 bug 发生在规范文件被
        人重新写了一遍之后，不是随手拼个 JSON），再补上 BOM 前缀。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            st0 = crawler_llm_intel.SnapshotState(root)
            st0.entries = {"v|https://x|1": {"hash": "abc"}}
            st0.reviews = {"v": "2026-10-01"}
            st0.save(set(), full_run=False)
            path = root / crawler_llm_intel.SNAPSHOT_STATE
            path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())

            st = crawler_llm_intel.SnapshotState(root)
            self.assertFalse(st.corrupt, "BOM 是编码前缀，不是损坏")
            self.assertFalse(st.baseline, "有 state 就不该按基线建档")
            self.assertEqual(st.entries, {"v|https://x|1": {"hash": "abc"}}, "条目必须原样读出")
            self.assertEqual(st.reviews, {"v": "2026-10-01"})
            # 内容没变时不得改写（否则每轮都无意义刷一次 diff，且 BOM 会一直传下去）
            self.assertFalse(st.save(set(), full_run=False), "内容相同不该改写 state")
            self.assertFalse([p for p in root.iterdir() if ".corrupt" in p.name],
                             "读得动就不该产生存档")

    def test_failed_backup_blocks_state_and_overlay_replacement(self):
        state = self.root / crawler_llm_intel.SNAPSHOT_STATE
        overlay = self.root / "profile_overrides.json"
        broken = b'{"bad":\r\n'
        for path in (state, overlay):
            path.write_bytes(broken)
        snaps = crawler_llm_intel.SnapshotState(self.root)
        with mock.patch.object(atomic_io, "replace_with_retry", side_effect=PermissionError("busy")) as replace:
            with self.assertRaises(PermissionError):
                snaps.save(set(), full_run=False)
            with self.assertRaises(PermissionError):
                ai_review.apply_patches(overlay, {})
        self.assertEqual(replace.call_count, 2)
        self.assertTrue(all(".corrupt-" in call.args[1].name for call in replace.call_args_list))
        self.assertTrue(snaps.corrupt)
        self.assertEqual(list(self.root.glob("*.tmp")), [])
        for path in (state, overlay):
            self.assertEqual(path.read_bytes(), broken)
        snaps.save(set(), full_run=False)
        self.assertFalse(snaps.corrupt)
        self.assertEqual(next(self.root.glob("*.corrupt-*")).read_bytes(), broken)

    def test_corrupt_state_backs_up_and_rebaselines(self):
        """损坏的 state 不得静默清空成「全厂商变化」：备份 + 按基线重建。

        存档与重建必须**成对**。过去改名发生在 `__init__`，而 `--render-only` /
        `--rebuild-only` 根本不调 `save()` —— 只改名不写新文件等于把源文件删掉：实测
        那条路径 exit 0、state 被改名后永不重建、`quotas.json` 的核查日期被抹成 0/70，
        CI 照常提交。所以构造期只读不写，留证归 `save()`。
        """
        path = self.root / crawler_llm_intel.SNAPSHOT_STATE
        path.write_text('{"sources": {{{ 半截 JSON', encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            snaps = crawler_llm_intel.SnapshotState(self.root)
        self.assertTrue(snaps.baseline, "损坏后必须按基线建档，不报变化")
        self.assertEqual(snaps.entries, {})
        self.assertIn("基线", err.getvalue())
        self.assertTrue(path.exists(), "构造期只读：损坏的原件不许在这一步就消失")
        self.assertEqual(list(self.root.glob("*.corrupt-*")), [],
                         "构造期不许改名（这一模式可能根本不落盘）")
        # 真落盘时才留证，且必须紧跟一份可用的新 state
        snaps.save(set(), full_run=False)
        backups = list(self.root.glob("*.corrupt-*"))
        self.assertEqual(len(backups), 1, "落盘时损坏文件必须存档留证")
        self.assertTrue(path.exists(), "存档与重建成对：改名后必须写回新 state")
        json.loads(path.read_text(encoding="utf-8"))

    def test_digest_ignores_backoff_bookkeeping(self):
        """ai_attempts 等退避字段不进指纹：bump 一次不得被误判「页面又变」。"""
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor("demo_vid", self._intel(self.OLD_TEXT))
        snaps.commit_vendor("demo_vid")
        before = crawler_llm_intel.vendor_snapshot_digest(
            snaps.entries, "demo_vid")
        for entry in snaps.entries.values():
            entry["ai_attempts"] = 3
            entry["ai_retry_after"] = "2026-10-01"
            entry["ai_last_error"] = "quota"
        after = crawler_llm_intel.vendor_snapshot_digest(
            snaps.entries, "demo_vid")
        self.assertEqual(before, after)

    def test_no_change_keeps_patch_until_snapshot_and_replays_acknowledgement(self):
        import state_transaction as tx
        c = crawler_llm_intel
        vid = "demo_vid"
        intel = self._intel(self.OLD_TEXT)
        snaps = c.SnapshotState(self.root)
        snaps.stage_vendor(vid, intel)
        c.export_review_packets(self.root, {vid: c.build_review_prompt(intel)}, snaps)
        packet = self.root / c.REVIEW_PACKET_DIR / "packets/demo_vid.json"
        reply = json.dumps({"changed": False, "packet_revision": c.read_packet_manifest(self.root)[vid]["packet_revision"]}).encode()
        packet.write_bytes(reply)
        publish = tx.atomic_write_bytes

        def fail(target, data):
            if target.name == c.SNAPSHOT_STATE:
                raise PermissionError
            publish(target, data)

        with mock.patch.object(tx, "atomic_write_bytes", fail), self.assertRaises(PermissionError):
            c.apply_review_packets(self.root, snaps, self.vendors, self.grouped, lambda *_: intel)
        self.assertTrue(packet.exists())
        tx.recover(self.root)
        self.assertIn(vid, c.SnapshotState(self.root).reviews)
        self.assertFalse(packet.exists())
        self.assertEqual(packet.with_suffix(".json.applied").read_bytes(), reply)
        tx.check_clean(self.root)

    def test_local_no_change_requires_matching_current_material(self):
        vid = "demo_vid"
        intel = self._intel(self.OLD_TEXT)
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor(vid, intel)
        crawler_llm_intel.export_review_packets(
            self.root, {vid: crawler_llm_intel.build_review_prompt(intel)}, snaps)
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        packet = d / f"{vid}.json"
        revision = crawler_llm_intel.read_packet_manifest(self.root)[vid]["packet_revision"]
        packet.write_text(json.dumps({"changed": False, "packet_revision": revision}), encoding="utf-8")
        # 本轮仍可抓到页面，但「无变化」判断来自较旧的材料。
        self.assertEqual(crawler_llm_intel.apply_review_packets(
            self.root, snaps, self.vendors, self.grouped,
            lambda *_: self._intel(self.NEW_TEXT)), set())
        self.assertTrue(packet.is_file())
        self.assertEqual(snaps.reviews, {})
        self.assertEqual(crawler_llm_intel.apply_review_packets(
            self.root, snaps, self.vendors, self.grouped, lambda *_: intel), {vid})
        self.assertFalse(packet.is_file())
        self.assertIn(vid, snaps.reviews)

    def test_evidence_corpus_excludes_profile_and_removed_lines(self):
        profile = {"free_quota": "旧额度 OLDQUOTA 每月 1 分"}
        pages = [{"url": "u", "stype": "pricing", "title": "t",
                  "text": "页面原文包含 全新事实 NEWFACT，足够长的正文内容。"}]
        focus = [{"url": "u", "stype": "pricing",
                  "removed": ["旧文本 OLDQUOTA 已删除"],
                  "added": ["全新事实 NEWFACT 已上线"]}]
        corpus = {}
        ai_review.build_user_prompt("v", "B", profile, {}, pages, focus=focus,
                                    evidence_by_url=corpus)
        self.assertEqual(corpus["u"], [focus[0]["added"][0], pages[0]["text"]])
        base = {"changed": True, "summary": "s",
                "fields": {"free_quota": "每月 2 分"}}
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(
                {**base, "evidence": [{"url": "u", "quote": "旧额度 OLDQUOTA"}]}, corpus)
        ok = ai_review.validate_patch(
            {**base, "evidence": [{"url": "u", "quote": "全新事实 NEWFACT 已上线"}]}, corpus)
        self.assertTrue(ok["changed"])

    def test_field_types_align_with_overlay_fields(self):
        """FIELD_TYPES 与 _OVERLAY_FIELDS 必须同集：漂移会让合法补丁整个被拒。"""
        self.assertEqual(set(ai_review.FIELD_TYPES),
                         provider_profiles._OVERLAY_FIELDS)

    def test_openai_compat_dict_patch_validation(self):
        base = {"changed": True, "summary": "s",
                "evidence": [{"url": "u", "quote": "base_url 见页面原文"}]}
        ok = ai_review.validate_patch(
            {**base, "fields": {"openai_compat": {
                "base_url": "https://api.example/v1",
                "api_key_url": "https://example/key",
                "models": "m1"}}},
            {"u": ["base_url 见页面原文"]})
        self.assertEqual(ok["fields"]["openai_compat"]["base_url"],
                         "https://api.example/v1")
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(
                {**base, "fields": {"openai_compat": {"base_url": 42}}},
                {"u": ["base_url 见页面原文"]})
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(
                {**base, "fields": {"openai_compat": {}}},
                {"u": ["base_url 见页面原文"]})

    def test_apply_patches_backs_up_corrupt_overlay(self):
        p = self.root / "profile_overrides.json"
        p.write_text("{ 损坏的 JSON", encoding="utf-8")
        patch = ai_review.validate_patch(
            {"changed": True, "summary": "s",
             "fields": {"free_quota": "每月 100 万 tokens"},
             "evidence": [{"url": "u", "quote": "长期有效，仅限非商用"}]},
            {"u": [TestLocalReviewChannel.PAGE]})
        err = io.StringIO()
        original = p.read_bytes()
        with contextlib.redirect_stderr(err), self.assertRaises(ValueError):
            ai_review.apply_patches(p, {"demo_vid": patch})
        self.assertEqual(p.read_bytes(), original)
        backups = [q for q in self.root.glob("profile_overrides.json.corrupt-*")]
        self.assertEqual(len(backups), 1, "损坏覆写必须存档留证，不得无痕覆盖")
        self.assertEqual(backups[0].read_bytes(), original)

    def test_atomic_overlay_backup_warns_and_keeps_first_copy(self):
        path = self.root / "profile_overrides.json"
        path.write_bytes(b"{broken\r\n")
        err = io.StringIO()
        with mock.patch.object(provider_profiles, "_OVERLAY_PATH", path), contextlib.redirect_stderr(err):
            with mock.patch.object(atomic_io, "replace_with_retry", side_effect=PermissionError("busy")):
                self.assertEqual(provider_profiles._load_overrides(), {})
            self.assertIn("busy", err.getvalue())
            self.assertEqual(path.read_bytes(), b"{broken\r\n")
            self.assertFalse(list(self.root.glob("*.tmp")))
            self.assertFalse(list(self.root.glob("*.corrupt-*")))
            provider_profiles._load_overrides()
            backup, = self.root.glob("*.corrupt-*")
            path.write_bytes(b"{second")
            provider_profiles._load_overrides()
            self.assertEqual(backup.read_bytes(), b"{broken\r\n")

    def test_load_overrides_corrupt_keeps_file_and_warns(self):
        p = self.root / "profile_overrides.json"
        p.write_text("{ 损坏的 JSON", encoding="utf-8")
        err = io.StringIO()
        with mock.patch.object(provider_profiles, "_OVERLAY_PATH", p), \
                contextlib.redirect_stderr(err):
            out = provider_profiles._load_overrides()
        self.assertEqual(out, {})
        self.assertIn("解析失败", err.getvalue())
        self.assertEqual(p.read_text(encoding="utf-8"), "{ 损坏的 JSON",
                         "加载器不得改动原文件（备份是副本）")
        self.assertTrue(list(self.root.glob("profile_overrides.json.corrupt-*")))

    def test_state_save_is_atomic_no_tmp_leftover(self):
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor("demo_vid", self._intel(self.OLD_TEXT))
        snaps.save({"demo_vid"}, full_run=True)
        self.assertEqual(list(self.root.glob("*.tmp")), [],
                         "原子写不得残留 .tmp 半成品")
        data = json.loads((self.root / crawler_llm_intel.SNAPSHOT_STATE)
                          .read_text(encoding="utf-8"))
        self.assertIn("sources", data)



if __name__ == "__main__":
    unittest.main()
