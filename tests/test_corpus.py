"""正文语料：抓取、抽取、台账、翻译通道与正文 RSS。"""

import contextlib
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import ai_review
import atomic_io
import crawler_llm_intel
import provider_profiles
import fulltext as ft

ROOT = Path(__file__).resolve().parent.parent


class TestAiBodiesCli(unittest.TestCase):
    """crawler main(["--ai-bodies"]) 维护子命令：LLM 通道接线、缺 key 不崩、译量有界。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.root
        self.failures = self.root / "luna-failures.json"
        env = mock.patch.dict(os.environ, OPENAI_API_KEY="test-openai", GEMINI_API_KEY="test-gemini",
                              MT_FALLBACK_PATH=str(self.failures))
        env.start()
        self.addCleanup(env.stop)
        disabled = mock.patch.object(ai_review, "_luna_disabled", False)
        disabled.start()
        self.addCleanup(disabled.stop)
        self.slug = "ab12cd34ef56"
        (self.root / "docs/feeds").mkdir(parents=True)
        (self.root / "docs/articles/openai").mkdir(parents=True)
        en_rel = f"docs/articles/openai/{self.slug}.en.md"
        ft.write_body_doc(self.root / en_rel,
                          {"status": "ok", "url": "https://a/p", "title": "Eng",
                           "original_title": "Original: AI & APIs"},
                          "This is an English article body with enough words.")
        bodies = {f"openai\thttps://a/p": {"slug": self.slug, "en_path": en_rel,
                  "en_status": "ok", "zh_path": "", "zh_status": "", "translator": "",
                  "title": "中文标题", "date": "", "captured": ""}}
        ft.save_bodies(self.root / "docs/feeds/bodies.json", bodies)

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        self.temp.cleanup()

    def _run(self):
        return crawler_llm_intel.main(["--ai-bodies"])

    def test_incomplete_or_unavailable_model_leaves_whole_article_for_mt(self):
        response = mock.Mock()
        response.status_code = 200
        response.json.return_value = {"choices": [{
            "message": {"content": "这是一篇看似完整实际被截断的中文正文。"},
            "finish_reason": "length"}]}
        missing = mock.Mock(status_code=404, text="missing")
        missing.json.return_value = {"error": {"message": "missing"}}
        for reply in (response, missing):
            with mock.patch.object(ai_review.requests, "post", return_value=reply) as post:
                self.assertEqual(self._run(), 0)
                self.assertEqual(post.call_count, 2 if reply is response else 1)
                if reply is response:
                    first, second = (call.kwargs["json"] for call in post.call_args_list)
                    self.assertEqual(first["messages"], second["messages"])
                    self.assertEqual(second["max_completion_tokens"], ai_review.LUNA_MAX_OUTPUT_TOKENS)
                self.assertEqual(post.call_args.args[0], ai_review.LUNA_URL)
                self.assertNotIn("response_format", post.call_args.kwargs["json"])
            saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
            self.assertEqual(len(ft.pending_translation_keys(saved)), 1)
            self.assertEqual(json.loads(self.failures.read_text()), ft.pending_translation_keys(saved))
        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               return_value="这是回退后获得的完整中文正文。") as mt:
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
            mt.assert_called_once()
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(saved["openai\thttps://a/p"]["translator"], "mt")

    def test_translates_pending_and_marks_llm(self):
        with mock.patch.object(ai_review, "call_luna",
                               return_value="这是一篇中文正文的完整翻译内容。\n收藏\n42"):
            rc = self._run()
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        e = saved[f"openai\thttps://a/p"]
        self.assertEqual(e["zh_status"], "translated")
        self.assertEqual(e["translator"], "llm")
        fm, zh = ft.read_body_doc(self.root / e["zh_path"])
        self.assertEqual(zh, "这是一篇中文正文的完整翻译内容。")
        self.assertEqual(fm["original_title"], "Original: AI & APIs")
        with mock.patch.object(provider_profiles, "translate_body_to_zh") as mt:
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
            mt.assert_not_called()

    def test_long_article_is_translated_as_one_complete_request(self):
        path = self.root / "docs/articles/openai" / f"{self.slug}.en.md"
        fm, _ = ft.read_body_doc(path)
        source = "# Beginning\n\n" + ("English explanatory paragraph.\n\n" * 700) + "## End\n\nFinal [link](https://example.com/end)."
        translated = "# 开始\n\n" + ("完整的中文说明段落。\n\n" * 700) + "## 结束\n\n最后的[链接](https://example.com/end)。"
        self.assertGreater(len(source), 12000)
        ft.write_body_doc(path, fm, source)
        with mock.patch.object(ai_review, "call_luna", return_value=translated) as call:
            self.assertEqual(self._run(), 0)
            call.assert_called_once()
            self.assertTrue(call.call_args.args[0].endswith(source))
            self.assertGreater(call.call_args.kwargs["max_tokens"], ai_review.BODY_MAX_TOKENS)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(ft.pending_translation_keys(saved), [])
        _, output = ft.read_body_doc(self.root / saved["openai\thttps://a/p"]["zh_path"])
        self.assertIn("## 结束", output)
        self.assertIn("https://example.com/end", output)

    def test_very_large_article_uses_documented_max_output_and_full_source(self):
        source = "A technical analysis with complete evidence. " * 5000
        with mock.patch.object(ai_review, "call_luna", return_value="完整翻译") as call:
            self.assertEqual(crawler_llm_intel.translate_luna_body("Long", source), "完整翻译")
            call.assert_called_once()
            self.assertTrue(call.call_args.args[0].endswith(source))
            self.assertEqual(call.call_args.kwargs["max_tokens"], ai_review.LUNA_MAX_OUTPUT_TOKENS)

    def test_length_retry_uses_same_whole_document_and_never_publishes_partial(self):
        first = mock.Mock(status_code=200)
        first.json.return_value = {"choices": [{"message": {"content": "部分翻译"}, "finish_reason": "length"}]}
        second = mock.Mock(status_code=200)
        second.json.return_value = {"choices": [{"message": {"content": "这是一篇完整的中文翻译。"}, "finish_reason": "stop"}]}
        with mock.patch.object(ai_review.requests, "post", side_effect=[first, second]) as post:
            self.assertEqual(self._run(), 0)
            self.assertEqual(post.call_count, 2)
            a, b = (c.kwargs["json"] for c in post.call_args_list)
            self.assertEqual(a["messages"], b["messages"])
            self.assertEqual(b["max_completion_tokens"], ai_review.LUNA_MAX_OUTPUT_TOKENS)
        self.assertFalse(ft.pending_translation_keys(ft.load_bodies(self.root / "docs/feeds/bodies.json")))

    def test_whole_article_rejects_missing_final_heading(self):
        path = self.root / "docs/articles/openai" / f"{self.slug}.en.md"
        fm, _ = ft.read_body_doc(path)
        source = "# First\n\n" + "English prose. " * 50 + "\n\n## Final\n\nLast paragraph."
        ft.write_body_doc(path, fm, source)
        with mock.patch.object(ai_review, "call_luna", return_value="# 第一部分\n\n" + "充分长的中文段落。" * 50):
            self.assertEqual(self._run(), 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(len(ft.pending_translation_keys(saved)), 1)
        self.assertFalse((path.with_suffix("").with_suffix(".md")).exists())

    def test_stop_cannot_hide_partial_or_shifted_prose(self):
        path = self.root / "docs/articles/openai" / f"{self.slug}.en.md"
        fm, _ = ft.read_body_doc(path)
        src = [f"Region {i} will stop accepting requests on December 30. Please migrate now." for i in range(360)]
        zh = [f"请立即迁移。12 月 30 日起区域 {i} 将停止接受请求。" for i in range(360)]
        ft.write_body_doc(path, fm, "\n\n".join(src))
        response = mock.Mock(status_code=200)
        for output in (zh[:180], zh[1:] + zh[:1], zh[:180] + zh[:180], zh[:-1] + ["最后的区域将停止接受请求。"], zh):
            response.json.return_value = {"choices": [{"finish_reason": "stop",
                                                        "message": {"content": "\n\n".join(output)}}]}
            with mock.patch.object(ai_review.requests, "post", return_value=response) as post:
                self.assertEqual(self._run(), 0)
                post.assert_called_once()
            ledger = ft.load_bodies(self.root / "docs/feeds/bodies.json")
            self.assertEqual(len(ft.pending_translation_keys(ledger)), int(output != zh))
            self.assertEqual((path.parent / (self.slug + ".md")).exists(), output == zh)

    def test_whole_translation_checks_unnumbered_prose_and_duplicate_figures(self):
        en = "The old endpoint will stop accepting requests. "
        zh = "旧端点将不再接受请求。"
        self.assertTrue(ft._whole_translation_complete(en * 20, zh * 20))
        self.assertFalse(ft._whole_translation_complete(en * 20, zh * 10))
        self.assertFalse(ft._whole_translation_complete((en + "\n\n") * 20, (zh + "\n\n") * 10))
        self.assertFalse(ft._whole_translation_complete("Costs: 20, 20, 30.", "费用为 20、30。"))

    def test_agent_rejects_swaps_on_registration_and_after_manual_edits(self):
        path = self.root / "docs/articles/openai" / f"{self.slug}.en.md"
        fm, _ = ft.read_body_doc(path)
        src = ("The default model `alpha-1` includes 200 free requests every month. No credit card is needed.\n\n"
               "The premium model `beta-2` requires a paid subscription. Every request is billed to your account.")
        ft.write_body_doc(path, fm, src)
        draft = self.root / "draft.md"
        def register(text):
            draft.write_text(text, encoding="utf-8")
            return crawler_llm_intel.main(["--mark-translated", "openai\thttps://a/p", "--zh-file", str(draft)])
        swapped = "默认模型 `beta-2` 每月提供 200 次免费请求，无需绑卡。\n\n高级模型 `alpha-1` 需要付费订阅。"
        valid = "默认模型 `alpha-1` 每月提供 200 次免费请求。\n\n无需绑卡。\n\n高级模型 `beta-2` 需要付费订阅。"
        ledger = self.root / "docs/feeds/bodies.json"
        rel = f"docs/articles/openai/{self.slug}.md"
        before = ledger.read_bytes()
        duplicate = valid.replace("alpha-1", "beta-2")
        replacement = valid.replace("alpha-1", "gamma-3")
        for invalid in (duplicate, replacement):
            with self.subTest(invalid=invalid):
                self.assertNotEqual(register(invalid), 0)
                self.assertEqual(ledger.read_bytes(), before)
                self.assertFalse((self.root / rel).exists())
        self.assertNotEqual(register(swapped), 0)
        self.assertEqual(ledger.read_bytes(), before)
        self.assertFalse((self.root / rel).exists())
        self.assertEqual(register(valid), 0)
        self.assertEqual(crawler_llm_intel.main(["--translation-qc", "--qc-all"]), 0)
        zh_fm, _ = ft.read_body_doc(self.root / rel)
        for invalid in (duplicate, replacement):
            ft.write_body_doc(self.root / rel, zh_fm, invalid)
            self.assertNotEqual(crawler_llm_intel.main(["--translation-qc", "--qc-all"]), 0)
        intro = "两款模型分别是 `alpha-1` 和 `beta-2`。\n\n"
        ft.write_body_doc(path, fm, "We offer `alpha-1` and `beta-2`.\n\n" + src)
        self.assertEqual(register(intro + valid), 0)
        # The introduction splits and the two usage paragraphs merge.
        split_intro = intro.replace(" 和 ", "。\n\n第二款是 ")
        self.assertEqual(register(split_intro + valid.replace("\n\n", "")), 0)
        self.assertEqual(crawler_llm_intel.main(["--translation-qc", "--qc-all"]), 0)
        self.assertNotEqual(register(intro + swapped), 0)
        ft.write_body_doc(self.root / rel, zh_fm, intro + swapped)
        self.assertNotEqual(crawler_llm_intel.main(["--translation-qc", "--qc-all"]), 0)
        ft.write_body_doc(path, fm, src)
        ft.write_body_doc(self.root / rel, zh_fm, swapped)
        self.assertNotEqual(crawler_llm_intel.main(["--translation-qc", "--qc-all"]), 0)
        ft.write_body_doc(path, fm, "- [Free](https://a.org/free)\n- [Paid](https://a.org/paid)")
        self.assertNotEqual(register("- [免费](https://a.org/paid)\n- [付费](https://a.org/free)"), 0)

    def test_offer_facts_follow_models_within_a_paragraph(self):
        path = self.root / "docs/articles/openai" / f"{self.slug}.en.md"
        fm, _ = ft.read_body_doc(path)
        source = ("The default model alpha-1 includes 200 free requests every month. No credit card is needed. "
                  "The premium model beta-2 requires a paid subscription. Every request is billed to your account.")
        ft.write_body_doc(path, fm, source)
        good = "默认模型 alpha-1 每月提供 200 次免费请求。无需绑定信用卡。高级模型 beta-2 需要付费订阅。每次请求均会从您的账户扣费。"
        swapped = good.replace("alpha-1", "beta-2").replace("高级模型 beta-2", "高级模型 alpha-1")
        changed = good.replace("200", "500")
        translated = path.parent / (self.slug + ".md")
        draft = self.root / "draft.md"
        ledger = self.root / "docs/feeds/bodies.json"
        for bad in (swapped, changed):
            with self.subTest(bad=bad), mock.patch.object(ai_review, "call_luna", return_value=bad):
                self.assertEqual(self._run(), 0)
                self.assertFalse(translated.exists())
                self.assertEqual(len(ft.pending_translation_keys(ft.load_bodies(ledger))), 1)
                draft.write_text(bad, encoding="utf-8")
                self.assertNotEqual(crawler_llm_intel.main(
                    ["--mark-translated", "openai\thttps://a/p", "--zh-file", str(draft)]), 0)
                self.assertFalse(translated.exists())
        with mock.patch.object(ai_review, "call_luna", return_value=good):
            self.assertEqual(self._run(), 0)
        zh_fm, _ = ft.read_body_doc(translated)
        for method in ("agent", "llm"):
            for text in (good, swapped, changed):
                ft.write_body_doc(translated, dict(zh_fm, translator=method), text)
                self.assertEqual(crawler_llm_intel.main(["--translation-qc", "--qc-all"]) == 0, text == good)

    def test_model_offer_alignment_allows_rewording_and_rejects_swapped_facts(self):
        for check in (ft._agent_anchors_aligned, ft._whole_translation_complete):
            with self.subTest(check=check):
                en = "Alpha-1 is free, while Beta-2 is paid."
                self.assertTrue(check(en, "Beta-2 付费，Alpha-1 免费。"))
                self.assertFalse(check(en, "Alpha-1 付费，Beta-2 免费。"))
                rates = "Alpha-1 offers 200 requests and Beta-2 offers 500 requests."
                self.assertTrue(check(rates, "Alpha-1 提供 200 次请求，Beta-2 提供 500 次请求。"))
                self.assertFalse(check(rates, "Alpha-1 提供 500 次请求，Beta-2 提供 200 次请求。"))
        self.assertTrue(ft._agent_anchors_aligned("Alpha-1 includes 10,000 free requests.", "Alpha-1 免费提供 1 万次请求。"))
        self.assertTrue(ft._agent_anchors_aligned("Alpha-1 costs $10 for 200 calls.", "200 次调用，Alpha-1 价格为 $10。"))
        self.assertTrue(ft._agent_anchors_aligned(
            "Paid plan. [Free account](https://example.org/?model=alpha-1)",
            "付费套餐[注册](https://example.org/?model=alpha-1)。免费账户。"))
        self.assertFalse(ft._agent_anchors_aligned(
            "Alpha-1 costs $10 for 200 calls.", "Alpha-1 价格为 $10 提供 500 次调用。"))
        # An unchanged session total cannot hide a mistranslated line item.
        row = "| Alpha-1 | $0.0798 | $0.0952 | $0.0918 | $0.2668 |"
        self.assertTrue(ft._agent_anchors_aligned(row, row))
        self.assertFalse(ft._agent_anchors_aligned(row, row.replace("$0.0798", "$0.0648")))

    def test_agent_allows_reflow_and_tracks_distinct_models(self):
        source = "Models alpha-1 and beta-2.\n\nFree alpha-1.\n\nPaid beta-2."
        self.assertTrue(ft._agent_anchors_aligned(source, "模型 beta-2 和 alpha-1。\n\n免费 alpha-1。\n\n付费 beta-2。"))
        self.assertFalse(ft._agent_anchors_aligned(source, "模型 alpha-1 和 beta-2。\n\n免费 beta-2。\n\n付费 alpha-1。"))
        self.assertTrue(ft._agent_anchors_aligned("GPT-4-based tools use GPT-4.", "基于 GPT-4 的工具使用 GPT-4。"))
        self.assertFalse(ft._agent_anchors_aligned(
            "Free alpha-1.\n\nPaid beta-2.", "免费 beta-2。\n\n付费 beta-2。"))
        self.assertFalse(ft._agent_anchors_aligned(
            "Free alpha-1, paid alpha-10.", "免费 alpha-10，付费 alpha-10。"))
        self.assertFalse(ft._agent_anchors_aligned(
            "Free alpha-7B.\n\nPaid alpha-13B.", "免费 alpha-13B。\n\n付费 alpha-13B。"))
        self.assertTrue(ft._agent_anchors_aligned(
            "See alpha-1 and beta-2.\n\nSee alpha-1 again.", "参阅 beta-2 和 alpha-1。"))
        self.assertTrue(ft._agent_anchors_aligned(
            "See alpha-1.\n\nSee beta-2.\n\nMore on alpha-1.", "参阅 alpha-1。\n\n参阅 beta-2。"))
        self.assertTrue(ft._agent_anchors_aligned(
            "See alpha-1.\n\nSee beta-2.", "参阅 beta-2 和 alpha-1。"))
        self.assertTrue(ft._agent_anchors_aligned(
            "[Watch](https://example.org/a.mp4)\n\nModel alpha-1.\n\n[Try](https://example.org/try)",
            "[试用](https://example.org/try)\n\n模型 alpha-1。\n\n[播放](https://example.org/a.mp4)"))
        self.assertFalse(ft._agent_anchors_aligned(
            "Free alpha-1.\n\nPaid beta-2.", "免费 beta-2。\n\n付费 alpha-1。"))
        self.assertFalse(ft._agent_anchors_aligned(
            "Free alpha-1.\n\nMore on alpha-1.\n\nPaid beta-2.",
            "免费 beta-2。\n\n详见 beta-2。\n\n付费 alpha-1。"))

    def test_ranking_metric_spacing_is_not_a_model_change(self):
        src = "Our new classifier improves top-1 accuracy from 70% to 80% on the same benchmark."
        zh = "在相同的基准测试中，新分类器的 Top 1 准确率从 70% 提高到 80%。"
        self.assertTrue(ft._whole_translation_complete(src, zh))
        self.assertFalse(ft._whole_translation_complete(src, zh.replace("Top 1", "Top 5")))
        self.assertFalse(ft._whole_translation_complete("Test alpha-1 and beta-2.", "测试 alpha-2 和 beta-1。"))

    def test_model_ids_and_links_stay_in_their_translation_units(self):
        path = self.root / "docs/articles/openai" / f"{self.slug}.en.md"
        fm, _ = ft.read_body_doc(path)
        source = ("The default model `alpha-1` includes 200 free requests every month. No credit card is needed.\n\n"
                  "The premium model `beta-2` requires a paid subscription. Every request is billed to your account.")
        ft.write_body_doc(path, fm, source)
        def translation(first, second):
            return (f"默认模型 `{first}` 每月提供 200 次免费请求，无需绑定信用卡。\n\n"
                    f"高级模型 `{second}` 需要付费订阅，每次请求都会产生费用并计入你的账户。")
        swapped = translation("beta-2", "alpha-1")
        valid = translation("alpha-1", "beta-2")
        for output, pending in [(swapped, True), (valid, False)]:
            with mock.patch.object(ai_review, "call_luna", return_value=output):
                self.assertEqual(self._run(), 0)
            ledger = ft.load_bodies(self.root / "docs/feeds/bodies.json")
            self.assertEqual(bool(ft.pending_translation_keys(ledger)), pending)
            self.assertEqual((path.parent / f"{self.slug}.md").exists(), not pending)
        rel = next(iter(ledger.values()))["zh_path"]
        self.assertFalse(ft.translation_qc_pair(self.root, rel)["hard"])
        zh_fm, _ = ft.read_body_doc(self.root / rel)
        ft.write_body_doc(self.root / rel, zh_fm, swapped)
        self.assertTrue(ft.translation_qc_pair(self.root, rel)["hard"])
        self.assertTrue(ft._whole_translation_complete("Use `foo` and `bar`.", "请使用 `bar` 和 `foo`。"))
        self.assertFalse(ft._whole_translation_complete(
            "Model alpha-1 is free.\n\nModel beta-1 is paid.",
            "beta-1 模型免费。\n\nalpha-1 模型需要付费。"))
        self.assertFalse(ft._whole_translation_complete(
            "- [Free](https://a.org/free)\n- [Paid](https://a.org/paid)",
            "- [免费](https://a.org/paid)\n- [付费](https://a.org/free)"))
        self.assertFalse(ft._whole_translation_complete(
            "| `alpha-1` | Free |\n| `beta-2` | Paid |", "| `beta-2` | 免费 |\n| `alpha-1` | 付费 |"))

    def test_short_list_translation_and_day_first_dates(self):
        path = self.root / "docs/articles/openai" / f"{self.slug}.en.md"
        fm, _ = ft.read_body_doc(path)
        src = "This API offers 100 requests per month.\n\n- Sync mode supports batch deployment.\n- Streaming requires a new key."
        first = "这项接口服务每月为所有用户提供 100 次请求的额度。\n\n- 同步模式支持批量部署。\n- "
        for last in ("同步模式支持批量部署。", "Streaming requires a new key."):
            with self.subTest(last=last):
                ft.write_body_doc(path, fm, src)
                with mock.patch.object(ai_review, "call_luna", return_value=first + last):
                    self.assertEqual(self._run(), 0)
                self.assertTrue(ft.pending_translation_keys(ft.load_bodies(self.root / "docs/feeds/bodies.json")))
                self.assertFalse((path.parent / (self.slug + ".md")).exists())
        ft.write_body_doc(path, fm, src + "\n\nAvailable on 30 December 2026 in all regions.")
        output = first + "流式传输需要新密钥。\n\n所有地区将在 2026 年 12 月 30 日开放使用。"
        with mock.patch.object(ai_review, "call_luna", return_value=output):
            self.assertEqual(self._run(), 0)
        ledger = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertFalse(ft.pending_translation_keys(ledger))
        self.assertFalse(ft.translation_qc_pair(self.root, next(iter(ledger.values()))["zh_path"])["hard"])
        self.assertTrue(ft._whole_translation_complete("OpenAI API\n\n- Use a new key.\n- Use a new key.",
                                                       "OpenAI API\n\n- 请使用新密钥。\n- 请使用新密钥。"))
        self.assertFalse(ft._whole_translation_complete("30 Dec 2026", "2026 年 11 月 30 日"))

    def test_missing_luna_never_uses_gemini(self):
        with mock.patch.object(ai_review.requests, "post") as post:
            os.environ.pop("OPENAI_API_KEY")
            self.assertEqual(self._run(), 0)
            self.assertEqual(json.loads(self.failures.read_text()), ["openai\thttps://a/p"])
            post.assert_not_called()
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(saved[f"openai\thttps://a/p"]["zh_status"], "")

    def test_limit_bounds_translation(self):
        # 再塞 4 篇 pending，limit=1 只译一篇
        bodies = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        for i in range(4):
            slug = f"l{i:011d}"
            rel = f"docs/articles/openai/{slug}.en.md"
            ft.write_body_doc(self.root / rel, {"status": "ok", "url": f"https://a/{i}"},
                              "English body words here plenty.")
            bodies[f"openai\thttps://a/{i}"] = {"slug": slug, "en_path": rel,
                "en_status": "ok", "zh_path": "", "zh_status": "", "translator": "",
                "title": "T", "date": "", "captured": ""}
        ft.save_bodies(self.root / "docs/feeds/bodies.json", bodies)
        with mock.patch.object(ai_review, "call_luna",
                               return_value="这是一段足够长的中文翻译正文内容。"):
            rc = crawler_llm_intel.main(["--ai-bodies", "--ai-bodies-limit", "1"])
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        translated = [k for k, e in saved.items() if e["zh_status"] == "translated"]
        self.assertEqual(len(translated), 1, "--ai-bodies-limit 必须封顶单日译量")
        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               return_value="这是回退后获得的完整中文正文。") as mt:
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
            mt.assert_not_called()
            with mock.patch.object(ai_review, "call_luna", side_effect=ai_review.AiReviewError("失败")):
                self.assertEqual(crawler_llm_intel.main(["--ai-bodies", "--ai-bodies-limit", "1"]), 0)
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
            mt.assert_called_once()
            saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
            self.assertEqual(len(ft.pending_translation_keys(saved)), 3)
            with mock.patch.object(ai_review.requests, "post", return_value=mock.Mock(status_code=429)) as post:
                self.assertEqual(self._run(), 0)
                post.assert_called_once()
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
            self.assertEqual(mt.call_count, 4)
            saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
            self.assertEqual(ft.pending_translation_keys(saved), [])


class TestCorpusTitles(unittest.TestCase):
    """语料 frontmatter 的 `title` 必须来自索引行，不能是抽出来的页面标题。

    实测事故（2026-11-21）：腾讯混元 research 页的 `<title>` 是「腾讯混元」，readability
    抓到小标题时又变成「复杂推理」「新一代旗舰模型」，于是 14 篇语料里 10 篇的 title 是
    站点名/小标题 —— 文章真正的标题（「Hy3 正式发布」）只在 articles.json 那一行里。
    中文文件用展示标题，英文文件用原文标题。
    """

    ZH_HTML = ("<html><head><title>腾讯混元</title></head><body><article>"
               "<h1>新一代旗舰模型</h1><p>" + "这是一段中文正文内容。" * 40 + "</p></article></body></html>")
    EN_HTML = ("<html><head><title>Changelog</title></head><body><article>"
               "<p>" + "This is English body text. " * 40 + "</p></article></body></html>")

    def test_zh_body_title_comes_from_the_index_row(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "tencent_hunyuan", "url": "https://x/hy3",
                     "title": "Hy3 正式发布", "date": "2026-07-06", "original_title": ""}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u: (self.ZH_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("tencent_hunyuan", "https://x/hy3")]
            fm, _ = ft.read_body_doc(Path(d) / e["zh_path"])
            self.assertEqual(fm.get("title"), "Hy3 正式发布",
                             "页面 <title>/<h1> 不是文章标题，索引行才是")

    def test_en_body_title_prefers_the_original_title(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "groq", "url": "https://x/chg",
                     "title": "提示词缓存", "date": "", "original_title": "Prompt Caching"}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u: (self.EN_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("groq", "https://x/chg")]
            fm, _ = ft.read_body_doc(Path(d) / e["en_path"])
            self.assertEqual(fm.get("title"), "Prompt Caching",
                             "英文侧要写原文标题，不是页面 <title>（Changelog）也不是译文")

    def test_en_body_falls_back_to_the_page_title_without_an_original(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "groq", "url": "https://x/chg2",
                     "title": "提示词缓存", "date": "", "original_title": ""}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u: (self.EN_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("groq", "https://x/chg2")]
            fm, _ = ft.read_body_doc(Path(d) / e["en_path"])
            self.assertEqual(fm.get("title"), "Changelog",
                             "没有原文标题时退回页面标题，绝不把中文展示标题写进英文文件")
            key = ft.bodies_key("groq", rows[0]["url"])
            ft.mark_translated(Path(d), bodies, key=key, zh_body_md="正文。", translator="agent",
                               today="2026-11-21")
            zh_fm, _ = ft.read_body_doc(Path(d) / e["zh_path"])
            self.assertEqual(zh_fm["original_title"], "")
            self.assertEqual(ft.translation_qc(Path(d), [e["zh_path"]])["hard"], 0)

    def test_raw_archive_title_survives_initial_capture_and_translation(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            url = "https://x/articles/trusted-title"
            title = "Fast models for well-specified work"
            html = self.EN_HTML.replace("<p>", f"<h1>{title}</h1><p>", 1)
            row = {"vendor": "demo", "url": url, "title": title, "original_title": ""}
            key = ft.bodies_key("demo", url)
            bodies = {}
            ft.fetch_bodies(root, [row], bodies, fetch=lambda u: (html, True, 200, u), today="2026-12-12")
            entry = bodies[key]
            source, _ = ft.read_body_doc(root / entry["en_path"])
            self.assertEqual(source["original_title"], title)
            renamed = dict(row, title="面向明确任务的快速模型")
            ft.fetch_bodies(root, [renamed], bodies, fetch=lambda u: (self.EN_HTML, True, 200, u),
                            only_missing=False, today="2026-12-13")
            entry = bodies[key]
            self.assertEqual(ft.read_body_doc(root / entry["en_path"])[0]["original_title"], title)
            ft.mark_translated(root, bodies, key=key, zh_body_md="这是一篇完整的中文译文。" * 20,
                               translator="agent", today="2026-12-13")
            target, _ = ft.read_body_doc(root / entry["zh_path"])
            self.assertEqual(target["original_title"], title)
            self.assertEqual(target["title"], entry["title"])

    def test_translation_uses_backfilled_original_for_its_anchor_and_keeps_agent_correction(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            url = "https://x/changelog#one"
            key = ft.bodies_key("demo", url)
            slug = ft.url_hash(url)
            en_rel = f"docs/articles/demo/{slug}.en.md"
            ft.write_body_doc(root / en_rel, {"title": "Changelog"}, "English body.")
            bodies = {key: {"slug": slug, "en_path": en_rel, "title": "发布说明"}}
            index = root / "docs/feeds/articles.json"
            index.parent.mkdir(parents=True)
            index.write_text(json.dumps({
                "fields": ["vendor", "url", "title", "original_title"],
                "articles": [["demo", url, "发布说明", "Release one"],
                             ["demo", "https://x/changelog#two", "另一条", "Release two"]],
            }), encoding="utf-8")
            ft.mark_translated(root, bodies, key=key, zh_body_md="正文。", translator="agent",
                               today="2026-12-06")
            zh_path = root / bodies[key]["zh_path"]
            fm, body = ft.read_body_doc(zh_path)
            self.assertEqual(fm["original_title"], "Release one")
            ft.write_body_doc(zh_path, dict(fm, original_title=""), body)
            self.assertEqual(ft.translation_qc(root, [bodies[key]["zh_path"]])["hard"], 1)

            fm["original_title"] = "Manually verified title"
            ft.write_body_doc(zh_path, fm, body)
            ft.mark_translated(root, bodies, key=key, zh_body_md="新译文。", translator="agent",
                               today="2026-12-06")
            self.assertEqual(ft.read_body_doc(zh_path)[0]["original_title"], "Manually verified title")

    def test_late_original_evidence_fails_full_corpus_validation_until_reconciled(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            direct = "https://x/canonical/"
            anchor = "https://x/changelog#one"
            synthetic_page_title = "Product change history"
            bodies = {}
            for url, title in [(direct, "Real original article"), (anchor, synthetic_page_title)]:
                slug = ft.url_hash(url)
                key = ft.bodies_key("demo", url)
                stem = f"docs/articles/demo/{slug}"
                entry = {"slug": slug, "en_path": stem + ".en.md", "en_status": "ok",
                         "zh_path": stem + ".md", "zh_status": "translated", "translator": "agent"}
                bodies[key] = entry
                ft.write_body_doc(root / entry["en_path"], {"title": title, "status": "ok", "url": url}, "English body.")
                fm = {"title": "译文标题", "translator": "agent", "status": "translated", "date": "2026-12-10",
                      "body_sha": ft.body_sha_of("正文。")}
                ft.write_body_doc(root / entry["zh_path"], fm, "正文。")
            index = root / "docs/feeds/articles.json"
            index.parent.mkdir(parents=True)
            index.write_text(json.dumps({
                "fields": ["vendor", "url", "title", "original_title"],
                "articles": [["demo", direct, "译文标题", "Real original article"],
                             ["demo", anchor, synthetic_page_title, ""],
                             ["demo", "https://x/changelog#two", "另一节", "Different section"]],
            }), encoding="utf-8")
            path = root / bodies[ft.bodies_key("demo", direct)]["zh_path"]
            old = path.read_bytes().replace(b"\n", b"\r\n")
            path.write_bytes(old)
            anchor_path = root / bodies[ft.bodies_key("demo", anchor)]["zh_path"]
            anchor_before = anchor_path.read_bytes()
            errors = ft.validate_bodies(root, bodies)
            self.assertEqual(len(errors), 1)
            self.assertIn(path.name, errors[0])
            self.assertIn("original_title", errors[0])
            self.assertEqual(ft.repair_original_titles(root, bodies), 1)
            self.assertEqual(ft.repair_original_titles(root, bodies), 0)
            self.assertEqual(ft.validate_bodies(root, bodies), [])
            self.assertEqual(anchor_path.read_bytes(), anchor_before)
            self.assertEqual(path.read_bytes().replace(b"original_title: Real original article\r\n", b""), old)
            self.assertEqual(ft.translation_qc(root, [str(path.relative_to(root))])["hard"], 0)

    def test_reconcile_manual_draft_from_source_staged_in_body_transaction(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            url = "https://x/story"
            slug = ft.url_hash(url)
            entry = {"slug": slug, "en_path": f"docs/articles/demo/{slug}.en.md", "en_status": "ok",
                     "zh_status": "pending"}
            bodies = {ft.bodies_key("demo", url): entry}
            zh_path = root / f"docs/articles/demo/{slug}.md"
            ft.write_body_doc(zh_path, {"status": "translated", "translator": "agent", "url": url}, "正文。")
            before = zh_path.read_bytes()
            with ft.body_batches(root):
                ft.write_body_doc(root / entry["en_path"], {"status": "ok", "original_title": "True title"}, "English body.")
                self.assertEqual(ft.reconcile_translations(root, bodies), 1)
                self.assertEqual(zh_path.read_bytes(), before)
                ft.save_bodies(root / "docs/feeds/bodies.json", bodies)
            self.assertEqual(ft.read_body_doc(zh_path)[0]["original_title"], "True title")
            self.assertEqual(ft.validate_bodies(root, bodies), [])

    def test_repair_titles_fixes_corpus_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [{"vendor": "tencent_hunyuan", "url": "https://x/hy3", "title": "Hy3 正式发布",
                     "date": "2026-07-06", "original_title": "Introducing Hy3"}]
            bodies = {}
            ft.fetch_bodies(root, rows, bodies,
                            fetch=lambda u: (self.ZH_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("tencent_hunyuan", "https://x/hy3")]
            zh_path = root / e["zh_path"]
            # 模拟历史脏数据：把 title 改回页面标题（正文与 body_sha 不动）
            text = zh_path.read_text(encoding="utf-8")
            bad = text.replace("title: Hy3 正式发布", "title: 新一代旗舰模型")
            self.assertNotEqual(bad, text, "夹具前提：要能改到 title 行")
            zh_path.write_text(bad, encoding="utf-8", newline="\n")
            before_fm, before_body = ft.read_body_doc(zh_path)
            self.assertEqual(before_fm.get("title"), "新一代旗舰模型")

            with mock.patch.object(atomic_io, "replace_with_retry", side_effect=PermissionError), \
                    self.assertRaises(PermissionError):
                ft.repair_body_titles(root, rows)
            self.assertEqual(zh_path.read_bytes(), bad.encode())
            self.assertFalse(list(zh_path.parent.glob("*.tmp")))
            stats = ft.repair_body_titles(root, rows)
            self.assertEqual(stats["fixed"], 1)
            after_fm, after_body = ft.read_body_doc(zh_path)
            self.assertEqual(after_fm.get("title"), "Hy3 正式发布")
            self.assertEqual(after_body, before_body, "正文逐字不动")
            self.assertEqual(after_fm.get("body_sha"), before_fm.get("body_sha"),
                             "body_sha 跟着正文，不该被标题修复改掉")

            again = ft.repair_body_titles(root, rows)
            self.assertEqual(again["fixed"], 0, "幂等：第二遍零改写")

    def test_repair_titles_never_overwrites_english_with_a_chinese_title(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [{"vendor": "groq", "url": "https://x/chg", "title": "提示词缓存",
                     "date": "", "original_title": ""}]
            bodies = {}
            ft.fetch_bodies(root, rows, bodies,
                            fetch=lambda u: (self.EN_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("groq", "https://x/chg")]
            en_path = root / e["en_path"]
            before, _ = ft.read_body_doc(en_path)
            stats = ft.repair_body_titles(root, rows)
            after, _ = ft.read_body_doc(en_path)
            self.assertEqual(stats["fixed"], 0, "没有原文标题时不许拿中文展示标题去覆盖英文文件")
            self.assertEqual(after.get("title"), before.get("title"))


class TestBackfillOriginalEncoding(unittest.TestCase):
    """`--backfill-orig` 的字符编码：乱码绝不能被当成「英文原文」写进归档。

    实测事故（2026-09-30）：DeepSeek 文章页发 `Content-Type: text/html` 不带 charset，
    requests 按 RFC 回落 ISO-8859-1，UTF-8 中文标题被解成
    `DeepSeek-V4-Pro æ\xad£å¼\x8fç\x99\x88...` 这类拉丁扩展乱码；它既含真拉丁（模型名）
    又不含 CJK，于是过了 resolve_article_original 的判据，26 条乱码进了归档注释。
    """

    # 事故里的真实乱码原文（UTF-8 字节被按 latin-1 解出来的形态）
    MOJI = "DeepSeek-V4-Pro æ\xad£å¼\x8fç\x99\x88ä¸\x8açº¿ | DeepSeek"

    def _html(self, title: str) -> str:
        return f"<html><head><title>{title}</title></head><body>正文</body></html>"

    def test_mojibake_title_is_rejected(self):
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                self._html(self.MOJI), "https://api.deepseek.com/news/"),
            "", "乱码不是英文原文：写进归档就是永久污染，产出层 original_title 会跟着坏")

    def test_chinese_native_page_is_rejected(self):
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                self._html("DeepSeek-V4-Pro 正式版上线 | DeepSeek"),
                "https://api.deepseek.com/news/"),
            "", "中文原生页本就没有英文原文")

    def test_english_title_still_recovers(self):
        """守卫不能误伤正常回填（那才是这条命令的用途）。"""
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                self._html("Introducing Grok 4.7 - xAI"), "https://x.ai/news/grok-4-7"),
            "Introducing Grok 4.7")

    def test_accented_legitimate_title_survives(self):
        """真带重音的英文标题（人名、西语品牌）不能被当成乱码打掉。"""
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                self._html("Tino Cuéllar joins as Chief Global Affairs Officer | Anthropic"),
                "https://www.anthropic.com/news/tino-cuellar"),
            "Tino Cuéllar joins as Chief Global Affairs Officer")

    def test_response_text_applies_charset_fallback(self):
        """根因修复：无 charset 的响应要按 apparent_encoding 重解。

        抓取主路径 `_fetch_with_requests` 一直有这个兜底，独立入口（回填）以前没有。
        """
        raw = self._html("DeepSeek-V4-Pro 正式版上线 | DeepSeek").encode("utf-8")

        class Resp:
            encoding = "ISO-8859-1"      # requests 对无 charset 的默认回落
            apparent_encoding = "utf-8"

            @property
            def text(self):
                return raw.decode(self.encoding or "latin-1")

        resp = Resp()
        out = crawler_llm_intel.response_text(resp)
        self.assertEqual(resp.encoding, "utf-8")
        self.assertIn("正式版上线", out, "兜底后应拿到正常中文，而不是拉丁扩展乱码")
        self.assertNotIn("æ", out)


class TestFulltextUrlIdentity(unittest.TestCase):
    """全文语料层：URL 规范化 + 稳定 slug（`fulltext` 模块）。"""

    def test_normalize_strips_fragment_and_tracking_lowercases_host(self):
        self.assertEqual(
            ft.normalize_url("https://OpenAI.com/Blog/Post/?utm_source=x&ref=1#sec"),
            "https://openai.com/Blog/Post?ref=1",
        )

    def test_normalize_removes_trailing_slash_but_keeps_root(self):
        self.assertEqual(ft.normalize_url("https://a.com/x/"), "https://a.com/x")
        self.assertEqual(ft.normalize_url("https://a.com/"), "https://a.com/")
        self.assertEqual(ft.normalize_url("https://a.com"), "https://a.com/")

    def test_path_locale_stripped_only_on_the_whitelisted_host(self):
        """openai 的中文新闻页混着两种链接写法，同一篇文章必须只有一个身份。

        白名单之外不许剥：deepseek 的 `/zh-cn/updates/` 就是它中文版页面本身，
        剥掉会跟不存在的英文版撞成一个身份，也把源声明的语言骗成英文。
        """
        self.assertEqual(ft.normalize_url("https://openai.com/zh-Hans-CN/index/gpt-6/"),
                         "https://openai.com/index/gpt-6")
        self.assertEqual(ft.normalize_url("https://openai.com/index/gpt-6/"),
                         "https://openai.com/index/gpt-6")
        self.assertEqual(ft.url_hash("https://openai.com/zh-Hans-CN/index/gpt-6"),
                         ft.url_hash("https://openai.com/index/gpt-6"),
                         "两种写法必须归一到同一个语料文件名")
        self.assertEqual(ft.normalize_url("https://openai.com/zh-Hans-CN/news/"),
                         "https://openai.com/news",
                         "源自身的 locale 段也剥（canonical 与列表页同一身份）")
        kept = ft.normalize_url("https://api-docs.deepseek.com/zh-cn/updates/")
        self.assertEqual(kept, "https://api-docs.deepseek.com/zh-cn/updates")
        self.assertEqual(ft.normalize_url("https://mimo.mi.com/docs/zh-CN/updates/model"),
                         "https://mimo.mi.com/docs/zh-CN/updates/model")

    def test_url_hash_deterministic_and_fragment_sensitive(self):
        """slug 必须**认** fragment —— 这条口径 2026-10-08 从「忽略」翻了过来。

        单页变更日志的每条条目都是「同页不同 #锚点」（MiniMax 发布说明、Kimi 发布记录、
        poolside / inference.net 的博客卡片）。fragment 不参与身份时，N 条条目会塌成
        一个 slug、共用一份「整页」正文：实测 MiniMax 35 条条目只有 2 个正文文件，
        21 条挤在同一个文件里，点开任一条看到的都是整页目录。
        """
        h = ft.url_hash("https://a.com/post")
        self.assertEqual(h, ft.url_hash("https://a.com/post"), "无 fragment 必须稳定")
        self.assertEqual(len(h), 12)
        self.assertTrue(all(c in "0123456789abcdef" for c in h))
        # 同一个页面的不同锚点 = 不同条目 = 不同 slug
        self.assertNotEqual(ft.url_hash("https://a.com/post#one"),
                            ft.url_hash("https://a.com/post#two"))
        self.assertNotEqual(h, ft.url_hash("https://a.com/post#frag"))
        # 跟踪参数照旧不参与身份
        self.assertEqual(ft.url_hash("https://a.com/post?utm_source=n"),
                         ft.url_hash("https://a.com/post"))

    def test_bodies_key_uses_normalized_url(self):
        """ledger 键同样认 fragment，且仍剥跟踪参数。

        fragment 不进键时，同页第二条锚点条目会被判成「已有正文」直接跳过，
        正文也就永远只有整页那一份。
        """
        self.assertEqual(
            ft.bodies_key("openai", "https://a.com/p?utm_source=n"),
            ft.bodies_key("openai", "https://a.com/p"))
        self.assertEqual(ft.bodies_key("openai", "https://a.com/p"),
                         "openai\thttps://a.com/p")
        self.assertNotEqual(ft.bodies_key("openai", "https://a.com/p#x"),
                            ft.bodies_key("openai", "https://a.com/p#y"))
        # fragment 大小写不敏感（避免 #Sec 与 #sec 各算一条）
        self.assertEqual(ft.bodies_key("openai", "https://a.com/p#Sec"),
                         ft.bodies_key("openai", "https://a.com/p#sec"))

    def test_anchor_fragment_is_decoded(self):
        self.assertEqual(ft.anchor_fragment(
            "https://a.com/p#2026-%E5%B9%B4-7-%E6%9C%88"), "2026-年-7-月")
        self.assertEqual(ft.anchor_fragment("https://a.com/p"), "")


class TestSiliconFlowReleaseCards(unittest.TestCase):
    def test_article_publication_day_matches_china_display(self):
        url = "https://www.siliconflow.cn/developer-talk/abc"
        day, aliases = ft._publication_evidence({"2026-03-04T18:00:00Z"}, url)
        self.assertEqual(day, "2026-03-05")
        self.assertEqual(set(aliases), {"2026-03-04", "2026-03-05"})
        self.assertEqual(ft._publication_evidence({"2026-03-04T18:00:00Z"}, "https://example.com/blog/abc")[0],
                         "2026-03-04")

    def test_article_related_widget_is_not_authored_content(self):
        url = "https://www.siliconflow.cn/developer-talk/abc"
        html = """<html><head><title>推荐官活动</title></head><body><main>
        <div class="ArticlePage_backRow__abc"><a href="/developer-talk">返回</a></div>
        <article><h1>推荐官活动</h1><p>官方规则与相关资讯的说明。""" + "有效的活动资格及领取规则。" * 30 + """</p>
        <div class="markdown_codeBlock__abc"><div class="markdown_codeHeader__abc">bash 复制代码</div>
        <div><div class="markdown_codeGutter__abc" aria-hidden="true"><div>1</div><div>2</div></div>
        <pre><code>npm install
pnpm dev</code></pre></div></div>
        <div class="ArticlePage_related__abc"><h2>相关资讯</h2><p>无关推荐文本</p></div>
        </article></main></body></html>"""
        article = ft.extract_article_markdown(html, url)
        self.assertFalse(article["reason"])
        self.assertIn("官方规则与相关资讯的说明", article["markdown"])
        self.assertNotIn("无关推荐文本", article["markdown"])
        self.assertNotIn("返回", article["markdown"])
        self.assertNotIn("复制代码", article["markdown"])
        self.assertNotRegex(article["markdown"], r"(?m)^\d+$")
        self.assertIn("npm install\npnpm dev", article["markdown"])

    def test_exact_card_nested_list_and_single_digit_date(self):
        url = "https://docs.siliconflow.cn/docs/release-notes/overview"
        html = """<article><div class="prose">
          <div class="flex gap-4"><div>2024.12.5</div><div>
            <h3 id="first">First title</h3><p>Exact notice.</p>
            <ol><li>Limits<ul><li>RPH</li><li>RPD</li></ul></li></ol>
            <p>Discount: <s>¥2</s>¥1; price**.</p>
          </div></div>
          <div class="flex gap-4"><div>2024.12.6</div><div>
            <h3 id="next">Next title</h3><p>Unrelated notice.</p>
          </div></div><p>Footer</p>
        </div></article>"""
        expected = "Exact notice.\n\n1. Limits\n    - RPH\n    - RPD\n\nDiscount: （原价 ¥2）¥1; price."
        self.assertEqual(expected, ft._siliconflow_release_section(
            html, url, "first", "2024-12-05", "First title"))
        self.assertEqual("", ft._siliconflow_release_section(html, url, "missing"))
        self.assertEqual("", ft._siliconflow_release_section(html, url, "first", "2024-12-06"))
        self.assertEqual("", ft._siliconflow_release_section(html, url, "first", title="Next title"))
        self.assertIsNone(ft._siliconflow_release_section(html, "https://example.test", "first"))


class TestExactHeadingReleaseCards(unittest.TestCase):
    def test_month_anchor_is_not_a_prefix_of_another_model_release(self):
        url = "https://platform.minimax.cn/docs/release-notes/models"
        html = """<div id="content" data-page-href="/release-notes/models">
        <h2 id="2026-年-3-月-18-日">2026 年 3 月 18 日</h2>
        <div><h2 data-component-part="card-title">M2.7</h2>
        <div data-component-part="card-content">Wrong model.</div></div>
        <h2 id="2026-年-3-月">2026 年 3 月</h2>
        <div><h2 data-component-part="card-title">Music-2.5+</h2>
        <div data-component-part="card-content"><p>Correct model.</p></div></div>
        </div>"""
        self.assertEqual("Correct model.", ft._exact_heading_release_section(
            html, url, "2026-年-3-月", "2026-03-04", "Music-2.5+"))
        self.assertEqual("", ft._exact_heading_release_section(
            html, url, "2026-年-3-月", "2026-03-04", "M2.7"))

    def test_mimo_exact_heading_preserves_mdx_wrapped_table_cells(self):
        url = "https://mimo.mi.com/docs/zh-CN/updates/model"
        html = """<div class="mdx-content-body"><h2 id="model-pro">2026-04-23 Pro</h2>
        <p>Pro only.</p><h2 id="model">2026-04-23 Base</h2><p>Base only.</p>
        <table><tr><th></th><p><th>Model A</th><th>Model B</th></p></tr>
        <tr><p><td>Benchmark</td><td>78.6</td><td>74.2</td></p></tr></table>
        </div><p>Footer</p>"""
        body = ft._exact_heading_release_section(html, url, "model", "2026-04-23", "2026-04-23 Base")
        self.assertIn("Base only.", body)
        self.assertIn("|  | Model A | Model B |", body)
        self.assertIn("| Benchmark | 78.6 | 74.2 |", body)
        self.assertNotIn("Pro only.", body)
        self.assertNotIn("Footer", body)
        self.assertEqual("", ft._exact_heading_release_section(html, url, "model", "2026-04-24"))


class TestBigModelUpdateCards(unittest.TestCase):
    def test_same_day_insert_does_not_reassign_existing_article(self):
        url = "https://docs.bigmodel.cn/cn/update/new-releases"
        html = """<div class="update-container" id="2026-11-23"><div>
        <a class="anchor-link" href="#2026-11-23" aria-label="Navigate to changelog: 2026-11-23"></a>
        <div data-component-part="update-description">New item</div></div>
        <div data-toc-measure="true"><p>Wrong notice.</p></div></div>
        <div class="update-container" id="2026-11-23-2"><div>
        <a class="anchor-link" href="#2026-11-23-2" aria-label="Navigate to changelog: 2026-11-23"></a>
        <div data-component-part="update-description">Old model</div></div>
        <div data-toc-measure="true"><p>Correct notice.</p></div></div>"""
        body = ft._bigmodel_update_section(html, url, "2026-11-23", "2026-11-23", "Old model")
        self.assertIn("Correct notice.", body)
        self.assertNotIn("Wrong notice.", body)
        self.assertIn("#2026-11-23-2)", body)
        self.assertEqual("", ft._bigmodel_update_section(
            html, url, "2026-11-23", "2026-11-24", "Old model"))
        self.assertEqual("", ft._bigmodel_update_section(
            html, url, "2026-11-23", "2026-11-23", "Missing model"))


class TestSenseTimeNewsBody(unittest.TestCase):
    def test_article_body_and_native_video_not_related_news(self):
        url = "https://www.sensetime.com/cn/news/example"
        html = """<article class="NewsDetail_page__abc"><section>
        <div class="NewsDetail_content__xyz"><p>官方发布正文。</p>
        <video src="https://oss.sensetime.com/a.mp4"></video>
        <div><video><source src="https://oss.sensetime.com/b.mov"></video></div>
        <p>正文结束。</p></div></section><section><h2>更多资讯</h2>
        <a href="/cn/news/unrelated">Unrelated card</a></section></article>"""
        tree = ft._TreeBuilder(); tree.feed(html)
        content = ft._sensetime_article_content(tree.root, url)
        blocks = []; ft._blocks(content, blocks)
        result = "\n\n".join(blocks)
        self.assertIn("[观看原文视频 1](https://oss.sensetime.com/a.mp4)", result)
        self.assertIn("[观看原文视频 2](https://oss.sensetime.com/b.mov)", result)
        self.assertIn("正文结束。", result)
        self.assertNotIn("更多资讯", result)
        self.assertNotIn("Unrelated card", result)
        self.assertIsNone(ft._sensetime_article_content(tree.root, "https://example.test/cn/news/example"))


class TestMimoNewsMedia(unittest.TestCase):
    def test_signed_announcement_date_is_not_billing_date(self):
        url = "https://mimo.mi.com/docs/zh-CN/news/previous-news/billing"
        body = "平台即将开始计费，正式计费时间为2026年1月26日。" * 15
        html = ('<html><body><main><h1>平台计费即将启动</h1>'
                '<div class="mdx-content-body"><p>' + body + '</p>'
                '<p><strong>—— Xiaomi MiMo API 开放平台团队</strong></p>'
                '<p><strong>2026 年 1 月 23 日</strong></p></div></main></body></html>')
        self.assertEqual(ft.extract_article_markdown(html, url)["date"], "2026-01-23")
        self.assertEqual(ft.extract_article_markdown(html.replace("—— Xiaomi MiMo API 开放平台团队", "活动结束"), url)["date"], "")
        self.assertEqual(ft.extract_article_markdown(html.replace("2026 年 1 月 23 日", "活动截至 2026 年 1 月 23 日"), url)["date"], "")

    def test_media_quotes_and_navigation(self):
        url = "https://mimo.mi.com/docs/zh-CN/news/latest/example"
        html = """<main><h1>公告标题</h1><div class="mdx-content-body">
        <p>原创正文及示例。</p><blockquote><p>套餐说明。</p>
          <img src="https://aistudio-cdn.xiaomimimo.com/pricing.png" alt="价格表"></blockquote>
        <video src="https://aistudio-cdn.xiaomimimo.com/clip.quicktime"></video>
        <div><audio src="https://aistudio-cdn.xiaomimimo.com/voice.mp3"></audio>
          <div class="mimo-audio-bar">0:00 / 0:00</div></div>
        <p>正文结束。</p></div><a href="/other">上一篇</a></main>"""
        tree = ft._TreeBuilder(); tree.feed(html)
        content = ft._mimo_news_content(tree.root, url)
        blocks = []; ft._blocks(content, blocks, block_render=ft._mimo_news_block)
        body = "\n\n".join(blocks)
        self.assertIn("![价格表](https://aistudio-cdn.xiaomimimo.com/pricing.png)", body)
        self.assertIn("[观看原文视频 1](https://aistudio-cdn.xiaomimimo.com/clip.quicktime)", body)
        self.assertIn("[试听原文音频 1](https://aistudio-cdn.xiaomimimo.com/voice.mp3)", body)
        self.assertNotIn("0:00", body)
        self.assertNotIn("上一篇", body)


class TestNativeImageAnnouncement(unittest.TestCase):
    def test_mimo_poster_is_not_empty(self):
        url = "https://mimo.mi.com/docs/zh-CN/news/latest/poster"
        html = """<html><head><title>合作伙伴名单</title></head><body><main>
        <h1>合作伙伴名单</h1><div class="mdx-content-body">
        <img src="https://aistudio-cdn.xiaomimimo.com/poster.png" alt="公告"></div>
        </main></body></html>"""
        ex = ft.extract_article_markdown(html, url)
        self.assertEqual("", ex["reason"])
        self.assertIn("![公告](https://aistudio-cdn.xiaomimimo.com/poster.png)", ex["markdown"])

    def test_minimax_uses_visible_h1_and_same_canonical_header_day(self):
        url = "https://www.minimax.cn/blog/minimax-01-%E7%B3%BB%E5%88%97"
        html = """<html><head><title>SEO label | MiniMax</title>
        <link rel="canonical" href="https://www.minimax.cn/blog/minimax-01-系列">
        </head><body><header><h1>MiniMax-01 开源</h1><time>2025-01-15</time></header>
        <article><div class="ArticleBlocks_body__abc prose"><p>Official body. """ + ("内容完整。" * 35) + """</p></div></article></body></html>"""
        ex = ft.extract_article_markdown(html, url)
        self.assertEqual("MiniMax-01 开源", ex["title"])
        self.assertEqual("2025-01-15", ex["date"])


class TestAnchorSectionSlicing(unittest.TestCase):
    """单页变更日志的正文切片（`fulltext._slice_anchor_section`）。

    回归：MiniMax 发布说明是一个页面装 21 条条目，抓回来的正文永远是整页，
    21 条条目共用一份 3461 字符的整页正文 —— 点「MiniMax M3」看到的是从 H3 到
    01-系列的全表。切片后每条只拿到自己那节。
    """

    PAGE = (
        "## [\u21a9](https://x.cn/docs#2026-\u5e74-7-\u6708-31-\u65e5)2026 \u5e74 7 \u6708 31 \u65e5\n"
        "\n"
        "## MiniMax H3\n"
        "\n"
        "\u65b0\u4e00\u4ee3\u5f00\u653e\u901a\u7528\u591a\u6a21\u6001\u89c6\u9891\u6a21\u578b\uff0c\u9762\u5411\u6587\u672c\u3002\n"
        "\n"
        "## [\u21a9](https://x.cn/docs#2026-\u5e74-7-\u6708-16-\u65e5)2026 \u5e74 7 \u6708 16 \u65e5\n"
        "\n"
        "## Music-3.0\n"
        "\n"
        "\u5c1a\u672a\u63a8\u51fa\uff0c\u4ec5\u4fdd\u7559\u7a0b\u5e8f\u516c\u544a\u3002\n"
    )

    def test_slices_only_the_anchored_entry(self):
        sec = ft._slice_anchor_section(self.PAGE, "2026-年7-月16-日")
        self.assertIn("Music-3.0", sec)
        self.assertIn("尚未推出", sec)
        self.assertNotIn("MiniMax H3", sec,
                         "切片不得带上相邻条目的内容")
        self.assertNotIn("新一代开放通用多模态", sec)

    def test_keeps_the_entries_own_title_heading(self):
        """条目标题（`## MiniMax H3`）与日期标题**同级**，按同级切会把正文整段丢掉。"""
        sec = ft._slice_anchor_section(self.PAGE, "2026-年7-月31-日")
        self.assertIn("MiniMax H3", sec)
        self.assertIn("新一代开放通用多模态", sec)
        self.assertNotIn("Music-3.0", sec)

    def test_slug_style_fragment_matches_page_anchor_style(self):
        """URL 里的锚点与标题回链是两种写法，必须归一后仍能匹配上。

        真实 URL 是 `#2026-年7-月31-日`，页面回链是 `#2026-年7-31-日`；
        原样比对匹配不上就会静默退回整页 —— 也就是「切片看着没生效」。
        """
        sec = ft._slice_anchor_section(self.PAGE, "2026-年7-月31-日")
        self.assertIn("MiniMax H3", sec)
        self.assertLess(len(sec), len(self.PAGE))

    def test_unknown_anchor_returns_whole_page_never_empty(self):
        """宁可给整页也不给空 —— 空正文会被 detect_index_page 判掉，正文直接留空。"""
        out = ft._slice_anchor_section(self.PAGE, "2099-年1-月1-日")
        self.assertTrue(out.strip())
        self.assertGreaterEqual(len(out), len(self.PAGE) - 2)

    def test_no_fragment_is_a_no_op(self):
        self.assertEqual(ft._slice_anchor_section(self.PAGE, ""), self.PAGE)

    #: siliconflow 形状：条目是 `### [标题](同页#锚点)`，而页面 DOM **末尾**挂着
    #: 「On this page」目录标题 + 一整行目录链接（真实页面是 51 个链接 6,333 字符）。
    TOC_TAIL = (
        "### [【模型服务调整】Wan2.2 系列下线，MiniMax-H3 上线]"
        "(https://docs.sf.cn/docs/release-notes/overview#模型服务调整wan22)\n"
        "\n"
        "平台将于 2026-11-10 下线 Wan2.2 系列模型，同日上线 MiniMax-H3。\n"
        "\n"
        "### [【价格调整】Vendor-A/Qwen2-72B 模型开始计费]"
        "(https://docs.sf.cn/docs/release-notes/overview#价格调整vendor-aqwen2-72b)\n"
        "\n"
        "为了提供更加稳定、优质、可持续的服务，Vendor-A/Qwen/Qwen2-72B-Instruct 限时免费"
        "模型将于 2024 年 10 月 17 日开始计费。计费价格如下：\n"
        "\n"
        "- 限时折扣价：¥ 1.00 / M tokens\n"
        "- 原价：¥ 4.13 / M tokens（恢复原价时间另行通知）\n"
        "\n"
        "### On this page\n"
        "\n"
        "[【模型服务调整】Wan2.2 系列下线，MiniMax-H3 上线]"
        "(https://docs.sf.cn/docs/release-notes/overview#模型服务调整wan22)"
        "[【价格调整】Vendor-A/Qwen2-72B 模型开始计费]"
        "(https://docs.sf.cn/docs/release-notes/overview#价格调整vendor-aqwen2-72b)\n"
    )

    def test_last_entry_does_not_swallow_the_page_toc(self):
        """页面**最后一条**的切片要止于「本页目录」，不许把目录链接块吞进正文。

        真实代价：链接密度一起来 `detect_index_page` 就把这条判成目录页，正文留空 ——
        实测 siliconflow 最后一条切出 6,673 字符（其中 6,333 是一行 51 个目录链接），
        读者点开什么都没有。
        """
        title = "【价格调整】Vendor-A/Qwen2-72B 模型开始计费"
        sec = ft._slice_anchor_section(self.TOC_TAIL, "价格调整vendor-aqwen2-72b", title)
        self.assertIn("2024 年 10 月 17 日开始计费", sec, "本条正文一个字不许少")
        self.assertIn("限时折扣价", sec)
        self.assertNotIn("On this page", sec, "页面级目录标题不属于条目正文")
        self.assertNotIn("系列下线，MiniMax-H3 上线](https://docs.sf.cn/docs", sec,
                         "目录链接块被吞进来，这条就被判成目录页")
        self.assertFalse(ft.detect_index_page(sec),
                         "带目录链接的切片被判 index_page → 正文永久留空，且没有回访路径")
        # 上一条（非页尾）不受影响：仍按下一个条目起点收尾
        prev = ft._slice_anchor_section(
            self.TOC_TAIL, "模型服务调整wan22",
            "【模型服务调整】Wan2.2 系列下线，MiniMax-H3 上线")
        self.assertIn("2026-11-10 下线", prev)
        self.assertNotIn("On this page", prev)

    #: groq changelog 形状：条目标题自带指向本页锚点的链接，正文里有粗体小标题与 bullet。
    GROQ = (
        "### Added[MCP Connectors (Beta)](#mcp-connectors-beta)\n"
        "\n"
        "MCP Connectors give you Gmail, Calendar and Drive without custom servers.\n"
        "\n"
        "**Key Changes:**\n"
        "\n"
        "* Gmail reads your inbox\n"
        "* Drive returns files\n"
        "\n"
        "Key changes shipped this week\n"
        "\n"
        "**Docs:** more here\n"
        "\n"
        "### Changed[Python SDK v0.30.0](#python-sdk-v0300)\n"
        "\n"
        "The Python SDK has been updated to v0.30.0, adding these models:\n"
        "\n"
        "* DeepSeek V4 supports tool calling\n"
        "* Qwen3.6 supports vision inputs\n"
        "\n"
        "---\n"
        "\n"
        "Jul 15, 2025\n"
        "\n"
        "### Added[Third Entry](#third-entry)\n"
        "\n"
        "Third entry body.\n"
    )

    def test_heading_with_inline_anchor_link_slices_exact(self):
        """行内 `](#锚点)` 精确命中 —— 英文 slug 过日期键会退化成纯数字，必须走这一档。

        回归：判据只留「数字+汉字」时，`mcp-connectors-beta` 的键是空串，切片静默
        退回整页（实测 7 条 groq 条目共用 42208 字符的整页目录）。
        """
        sec = ft._slice_anchor_section(self.GROQ, "mcp-connectors-beta")
        self.assertIn("without custom servers", sec)
        self.assertIn("Gmail reads your inbox", sec)
        # 「紧跟的行是粗体标签（`**Docs:**`）而不是真 bullet」不能把这里判成下一条起点
        self.assertIn("more here", sec)
        self.assertNotIn("Python SDK", sec)

    def test_body_sentence_is_not_an_entry_start(self):
        """正文首句不得被当成下一条的开头 —— 否则切片在第一句处就收口。

        这一条专门给「句末标点」守卫当证人：这里的正文以 `:` 收尾、后面**就是真
        bullet**，「bullet 要带空格」那条拦不住它。回归实测：少了标点守卫时
        `Python SDK v0.30.0` 那条只剩 95 字符的标题行，正文整段被切丢。
        """
        sec = ft._slice_anchor_section(self.GROQ, "python-sdk-v0300")
        self.assertIn("DeepSeek V4 supports tool calling", sec)
        self.assertIn("adding these models", sec)
        self.assertNotIn("MCP Connectors give you", sec)

    def test_next_entry_date_label_is_not_left_in_tail(self):
        """切片尾部不许挂着**下一条**的日期标签 —— groq 页用 `---` + 日期分隔条目。

        回归：不剥收尾时实测 13 条 groq 切片末尾带着 `---` 和下一条的 `Oct 29, 2025`，
        读者会误认这条就是那个日期。
        """
        sec = ft._slice_anchor_section(self.GROQ, "python-sdk-v0300")
        self.assertNotIn("Jul 15, 2025", sec)
        self.assertNotIn("Third entry body", sec)
        self.assertIn("Qwen3.6 supports vision inputs", sec)

    #: Cloudflare Workers AI changelog 形状：日期标题下没有条目小标题，
    #: 条目就是一行裸标题 + 紧跟的 bullet 清单，同一日期下可并列多条。
    CF = (
        "## 2026-06-16\n"
        "\n"
        "GLM-5.2 now available on Workers AI\n"
        "\n"
        "- `@cf/zai-org/glm-5.2` is now available with a 262,144 token context window.\n"
        "- Read the changelog to get started.\n"
        "\n"
        "Moonshot AI Kimi K2.6 now available on Workers AI\n"
        "\n"
        "- `@cf/moonshotai/kimi-k2.6` supports tool calling and vision inputs.\n"
    )

    def test_plain_title_entry_headings_slice_per_entry(self):
        """条目没有标题行时，按「裸标题 + bullet 清单」定位，同日期下两条各归各。"""
        a = ft._slice_anchor_section(self.CF, "glm-52-now-available-on-workers-ai")
        b = ft._slice_anchor_section(self.CF, "moonshot-ai-kimi-k26-now-available-on-workers-ai")
        self.assertIn("262,144 token", a)
        self.assertNotIn("kimi-k2.6", a)
        self.assertIn("tool calling and vision", b)
        self.assertNotIn("GLM-5.2", b)

    def test_fence_interior_lines_are_not_starts(self):
        """代码栅栏内的短行不是条目标题 —— 且屏蔽判定本身要有证人。

        回归：本模块的栅栏正则一度与「剥译文包裹」的同名常量撞车，被静默覆盖，
        于是块内 `curl` 这类行重新参与定位。断言 `_visible_lines` 的形状就是那道证人。
        """
        self.assertEqual(ft._visible_lines(["a", "```", "b", "```", "c"]),
                         [True, False, False, False, True])
        page = ("## 2026-06-16\n\nReal entry title\n\n- a bullet\n\n"
                "```\ncurl\n\nnot a title\n```\n\nnext line of the same entry\n")
        sec = ft._slice_anchor_section(page, "real-entry-title")
        self.assertIn("not a title", sec)
        self.assertIn("next line of the same entry", sec)
        self.assertLess(len(sec), len(page))


    #: 腾讯混元更新日志形状：`## 2025年6月` 小节下面是一张四列表，
    #: **一条更新就是表格里的一行**；锚点 `t<日期>-<序号>` 是抽取时合成的，
    #: 页面上没有任何标题与它对得上 —— 实测 80 行因此只有整页可读。
    TX = (
        "## 2025年6月\n"
        "\n"
        "| **动态名称** | **动态描述** | **发布时间** | **相关文档** |\n"
        "| --- | --- | --- | --- |\n"
        "| hunyuan-t1-vision-20250619 上线 | 特性A：图生文快思考 | 2025-06-19 | [文档](https://t.cn/a) |\n"
        "| hunyuan-turbos-vision-20250619 上线 | 特性B：加速版图生文 | 2025-06-19 | [文档](https://t.cn/b) |\n"
        "\n"
        "## 2025年5月\n"
        "\n"
        "| **动态名称** | **动态描述** | **发布时间** | **相关文档** |\n"
        "| --- | --- | --- | --- |\n"
        "| hunyuan-lite 下线 | 特性C：旧版本停止服务 | 2025-05-09 | [文档](https://t.cn/c) |\n"
    )

    def test_table_row_entry_slices_by_date_and_title(self):
        """条目在表格行里：合成锚点给日期，标题选中那一行，切片带上表头与所属小节。"""
        sec = ft._slice_anchor_section(self.TX, "t2025-06-19-12", "hunyuan-t1-vision-20250619 上线")
        self.assertIn("特性A", sec)
        self.assertNotIn("特性B", sec, "同日期另一行不得混进来")
        self.assertNotIn("特性C", sec)
        self.assertIn("**动态名称**", sec, "没有表头，读者看不懂这一行各列是什么")
        self.assertIn("## 2025年6月", sec)
        self.assertRegex(sec, r"(?m)^\|[- :|]+\|\n\|[^\n]*特性A", "Markdown 分隔行后必须紧接数据行")
        self.assertLess(len(sec), len(self.TX))

    def test_ambiguous_or_unmatched_title_refuses_table_slice(self):
        """标题选不中、或同日期几行都合它 —— 一律退回整页，宁缺不错。"""
        whole = ft._slice_anchor_section(self.TX, "t2025-06-19-12", "上线")
        self.assertEqual(whole.strip(), self.TX.strip(), "两行都含「上线」时不许猜一行")
        none = ft._slice_anchor_section(self.TX, "t2025-06-19-12", "根本不存在的一条")
        self.assertEqual(none.strip(), self.TX.strip())

    def test_synthetic_anchor_only_parses_unambiguous_iso_dates(self):
        """合成锚点只认 ISO 日期；月日顺序有歧义的写法一律不认。

        Gemini 版本说明的锚点 `04-09-2025-2` 实测是**美式 MM-DD-YYYY**（该行 date 列
        是 2025-04-09，页面标题是「2025 年 4 月 9 日」）。按 DD-MM 读会指到另一天，
        日期错则正文错 —— 所以这里钉的是「返回 None」，不是某个猜出来的日期。
        """
        self.assertEqual(ft._syn_date_ordinal("t2025-06-19-12"), ("2025-06-19", 12))
        self.assertEqual(ft._syn_date_ordinal("d-2026-06-25-46"), ("2026-06-25", 46))
        self.assertIsNone(ft._syn_date_ordinal("04-09-2025-2"))

    # 智谱更新日志形状：条目名是**普通一行**，下面紧跟 emoji、型号名，再是 bullet。
    # 页面里没有标题语法，也没有能对上锚点的链接 —— 前三种判据全落空。
    ZP = (
        "GLM-5.3-Flash 原生多模态模型上线\n"
        "\n"
        "\U0001f440\n"
        "\n"
        "GLM-5.3-Flash\n"
        "\n"
        "- 原生融入视觉能力，实现代码、浏览器与图形界面的协同闭环。\n"
        "- 极致高效混合架构：总参 320B，激活 18B。\n"
        "\n"
        "GLM-5.3 新一代旗舰模型上线\n"
        "\n"
        "\U0001f4ac\n"
        "\n"
        "GLM-5.3\n"
        "\n"
        "- 更强的编程能力：内部基准较 GLM-5.2 提升 50%。\n"
    )
    ZP_TITLES = ["GLM-5.3-Flash 原生多模态模型上线", "GLM-5.3 新一代旗舰模型上线"]

    def test_sibling_titles_slice_entries_that_are_not_headings(self):
        """分界只认「同页其他条目的标题」，不猜哪行像标题。"""
        a = ft._slice_anchor_section(self.ZP, "2026-08-26", self.ZP_TITLES[0], self.ZP_TITLES)
        b = ft._slice_anchor_section(self.ZP, "2026-08-19", self.ZP_TITLES[1], self.ZP_TITLES)
        self.assertIn("协同闭环", a, "第一条要拿到自己的正文")
        self.assertNotIn("新一代旗舰", a, "第一条不许带上第二条的标题")
        self.assertNotIn("提升 50%", a, "第一条不许带上第二条的正文")
        self.assertIn("提升 50%", b, "第二条（末条）拿到页尾")
        self.assertNotIn("协同闭环", b)
        self.assertLess(len(a), len(self.ZP.strip()), "切完必须比整页短")

    def test_sibling_titles_refuse_ambiguous_or_unmatched(self):
        """标题命中 0 行 / 多行 / 切不出正文，都维持整页，不猜。"""
        dup = self.ZP + "\nGLM-5.3 新一代旗舰模型上线\n\n再来一次。\n"
        got = ft._slice_anchor_section(dup, "x", self.ZP_TITLES[1], self.ZP_TITLES)
        self.assertEqual(got.strip(), dup.strip(), "同一标题命中两行时不许任选一行")
        miss = ft._slice_anchor_section(self.ZP, "x", "页面里根本没有的一条", self.ZP_TITLES)
        self.assertEqual(miss.strip(), self.ZP.strip())
        # 只有标题一行、后面紧跟另一条标题：切出来是空的，维持整页
        tight = "甲上线\n\n乙上线\n\n乙的正文。\n"
        self.assertEqual(ft._slice_anchor_section(tight, "x", "甲上线", ["甲上线", "乙上线"]).strip(),
                         tight.strip(), "切完只剩标题本身就不算切出「这一条」")

    def test_real_anchor_wins_over_sibling_titles(self):
        """页面自己有锚点标题时仍走锚点判据，新判据只兜底。"""
        page = ("## [跳](https://x.cn/docs#a)2026 年 7 月 31 日\n\n"
                "## MiniMax H3\n\n新一代开放通用多模态视频模型，面向文本与视频的统一生成。\n\n"
                "- 支持 1080p 输出与更长的片段时长。\n"
                "- 定价与上一代持平，不额外收费。\n\n"
                "## [跳](https://x.cn/docs#b)2026 年 7 月 16 日\n\nMusic-3.0\n\n尚未推出，仅保留程序公告。\n")
        got = ft._slice_anchor_section(page, "a", "MiniMax H3", ["MiniMax H3", "Music-3.0"])
        self.assertIn("统一生成", got)
        self.assertNotIn("尚未推出", got, "锚点起点切到下一条锚点标题为止")
        self.assertLess(len(got), len(page.strip()))

        self.assertIsNone(ft._syn_date_ordinal("04-09-2025-2"))
        self.assertIsNone(ft._syn_date_ordinal("mcp-connectors-beta"))

    # Gemini API 版本说明形状：`## <日期>` 分节之下是一组 `- **条目名**：说明…`。
    # 条目不是标题行、行内也没有锚点（`#10-08-2026-3` 那个 id 在 HTML 上，readability
    # 抽完就没了）—— 前三种判据全落空，整页 44,439 字符被 42 条共用，正文全部留空。
    GEM = (
        "# 版本说明\n\n本页面记录了 Gemini API 的更新。\n\n"
        "## 2026 年 10 月 8 日\n\n"
        "- **Gemini 3.7 Flash 弃用**：`gemini-3.7-flash` 已弃用，并已由 "
        "`gemini-3.8-flash` 取代。所有请求会自动路由到新模型。\n\n"
        "- **Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用**："
        "该智能体已弃用，并将于 2026 年 10 月 23 日关停。请将 `interactions.create` "
        "请求中的 `agent` 参数迁移到 `deep-research-preview-04-2026`。\n\n"
        "## 2026 年 10 月 6 日\n\n"
        "- **Gemini Omni Flash 正式版 (GA)**：现已发布于 `gemini-omni-1.1-flash`，"
        "并新增 **视频扩展** 与 **分辨率控制** 两项能力。\n"
    )
    GEM_TITLES = ["Gemini 3.7 Flash 弃用",
                  "Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用",
                  "Gemini Omni Flash 正式版 (GA)"]

    def test_dated_bullet_entries_slice_by_date_and_title(self):
        """日期分节 + 列表项：日期圈分节、标题选中那一项，切出真正文。"""
        got = ft._slice_anchor_section(
            self.GEM, "10-08-2026-2", self.GEM_TITLES[1], self.GEM_TITLES, "2026-10-08")
        self.assertIn("关停", got)
        self.assertIn("deep-research-preview-04-2026", got)
        self.assertNotIn("已弃用，并已由", got, "同分节的另一条不得混进来")
        self.assertNotIn("视频扩展", got, "别的日期分节也不得混进来")
        self.assertLess(len(got), len(self.GEM.strip()), "切完必须比整页短")

    def test_same_day_entries_never_share_one_body(self):
        """同一天的多条各归各：共用日期标题可以，正文绝不合并。

        分界是「下一个**同级或更浅**的列表项」，所以同一天相邻的两条各自只拿自己那条
        bullet（更深缩进的子要点留在父条目里）。反过来，同名撞车时一律不切 ——
        宁可退回整页被 index_page 拒收，也不让两条共用一份正文。
        """
        first = ft._slice_anchor_section(
            self.GEM, "10-08-2026-1", self.GEM_TITLES[0], self.GEM_TITLES, "2026-10-08")
        second = ft._slice_anchor_section(
            self.GEM, "10-08-2026-2", self.GEM_TITLES[1], self.GEM_TITLES, "2026-10-08")
        self.assertIn("gemini-3.8-flash", first)
        self.assertNotIn("关停", first, "第一条不许带上第二条的正文")
        self.assertIn("关停", second)
        self.assertNotIn("gemini-3.8-flash", second, "第二条不许带上第一条的正文")
        self.assertNotEqual(first, second, "同一天两条不得切出同一份正文")
        # 两份可以共用日期标题行（那是分节抬头，不是正文），但正文部分必须不同
        self.assertEqual(first.splitlines()[0], second.splitlines()[0])
        dup = ("## 2026 年 5 月 19 日\n\n- **弃用公告**：甲的正文在这里。\n\n"
               "- **弃用公告**：乙的正文在这里。\n")
        got = ft._slice_anchor_section(dup, "05-19-2026-1", "弃用公告", ["弃用公告"], "2026-05-19")
        self.assertEqual(got.strip(), dup.strip(), "同分节重名时退回整页，不许任选一条")

    def test_short_entry_below_the_length_floor_is_not_sliced(self):
        """只剩一行条目名、没有说明的 bullet 不算切出「这一条」，返回空串。

        直接测 `_slice_dated_bullets`（而不是 `_slice_anchor_section`）：这种形状会被更早的
        `_slice_by_sibling_titles` 兜住，测上层就测不到这道长度闸门了。
        """
        page = ("## 2026 年 5 月 19 日\n\n- **弃用公告**\n\n"
                "- **别的条目**：有说明的正文，长度要过那道下限，否则两条都会被挡掉、测不出差别。\n")
        self.assertEqual(ft._slice_dated_bullets(page, "弃用公告", "2026-05-19"), "")
        self.assertIn("有说明的正文",
                      ft._slice_dated_bullets(page, "别的条目", "2026-05-19"))

    # Gemini 2025-04-09 的真实形状：`<ul>` 里套 `<ul>`，子条目是**独立的 <li>**。
    # readability 把嵌套压平成父条目里的一串行内粗体，markdown 路径认不出子条目。
    GEM_HTML = (
        '<h2 id="04-09-2025">2025 年 4 月 9 日</h2>\n'
        '<ul>\n'
        '<li>发布了 <code>veo-2.0-generate-001</code>，一款正式版 (GA) 的文本到视频模型。</li>\n'
        '<li><p>发布了 <code>gemini-2.0-flash-live-001</code>，这是启用结算功能的模型。</p>\n'
        '<ul>\n'
        '<li><p><strong>增强的会话管理和可靠性</strong></p>\n'
        '<ul>\n'
        '<li><strong>会话恢复</strong>：在临时网络中断期间保持会话有效。</li>\n'
        '</ul></li>\n'
        '<li><p><strong>可配置的中断处理</strong>：决定用户输入是否应中断模型的回答。</p></li>\n'
        '</ul></li>\n'
        '</ul>\n')

    def test_html_tree_recovers_entries_nested_lists_destroyed(self):
        """嵌套 `<li>` 是独立条目，markdown 丢了层级就回 HTML 取。

        回归：`分辨率控制`、`Gemini 3.8 Live 扩展思考` 在页面里都是独立 `<li>`，只看
        markdown 会把它们当成别的条目的行内子项而丢弃 —— 那不是「子项冒名」，是真条目。
        """
        got = ft._slice_changelog_html(self.GEM_HTML, "可配置的中断处理", "2025-04-09")
        self.assertIn("决定用户输入是否应中断模型的回答", got)
        self.assertNotIn("veo-2.0-generate-001", got, "同分节的别的条目不得混进来")
        self.assertNotIn("会话恢复", got, "更深的孙条目也不该混进来")
        deep = ft._slice_changelog_html(self.GEM_HTML, "会话恢复", "2025-04-09")
        self.assertIn("保持会话有效", deep)
        self.assertNotIn("中断处理", deep, "孙条目不许带上父条目的标题")

    def test_html_tree_refuses_bare_labels_and_unknown_titles(self):
        """只有条目名没有说明的（页面本来就没有正文）、或标题对不上 → 不切。"""
        self.assertEqual(ft._slice_changelog_html(self.GEM_HTML, "增强的会话管理和可靠性",
                                                  "2025-04-09"), "",
                         "只有条目名、下面挂的是子条目 → 本条自己没有正文")
        self.assertEqual(ft._slice_changelog_html(self.GEM_HTML, "页面上根本没有的一条",
                                                  "2025-04-09"), "")
        self.assertEqual(ft._slice_changelog_html(self.GEM_HTML, "可配置的中断处理",
                                                  "2025-01-01"), "",
                         "日期圈错分节就不给，不跨节乱取")
        self.assertEqual(ft._slice_changelog_html(self.GEM_HTML, "可配置的中断处理", ""), "")

    def test_html_tree_keeps_links_and_code_as_markdown(self):
        """切片是给读者看的正文，链接与 `<code>` 要转成 markdown，不能剩裸标签。"""
        html = ('<h2 id="05-19-2026">2026 年 5 月 19 日</h2><ul>'
                '<li><p><strong>文件搜索</strong>：请参阅 '
                '<a href="https://x.cn/fs">文件搜索文档</a>，并使用 '
                '<code>gemini-embedding-2</code> 模型。</p></li></ul>')
        got = ft._slice_changelog_html(html, "文件搜索", "2026-05-19")
        self.assertIn("[文件搜索文档](https://x.cn/fs)", got)
        self.assertIn("`gemini-embedding-2`", got)
        self.assertNotIn("<a ", got)
        self.assertNotIn("<code>", got)

    def test_html_tree_never_leaks_script_or_style(self):
        """`<script>` / `<style>` 的内容一个字都不许进正文。

        回归：HTMLParser 会把脚本正文当普通 data 回调，不挡的话 `var x=1` 和整段 CSS
        会跟着条目一起落进 `docs/articles/` 给读者看。
        """
        for junk, tag in (('var leak="SCRIPTLEAK";', "script"), ('.x{color:red}', "style")):
            html = ('<h2 id="05-19-2026">2026 年 5 月 19 日</h2><ul>'
                    '<li><p><strong>文件搜索</strong>：更新了文件搜索以支持多模态搜索。'
                    '<{t}>{j}</{t}></li></ul>').format(t=tag, j=junk)
            got = ft._slice_changelog_html(html, "文件搜索", "2026-05-19")
            self.assertIn("支持多模态搜索", got)
            self.assertNotIn(junk, got, "<%s> 内容漏进正文了" % tag)

    def test_html_tree_handles_b_tags_and_unclosed_li(self):
        """`<b>` 与 `<strong>` 同等；漏写 `</li>` 不许让整页条目消失。

        回归：开始标签只认 `strong` 而结束标签认 `("strong","b")`，`<b>条目名</b>` 的
        条目名取不到（该条永远匹配不上），还会在正文里留下一对没配平的 `**`。而
        HTMLParser 不做隐式闭合，`<li>a<li>b</ul>` 会让**后面每一条**都压在栈里、
        一个都不收。
        """
        h2 = '<h2 id="05-19-2026">2026 年 5 月 19 日</h2><ul>'
        got = ft._slice_changelog_html(
            h2 + '<li><b>文件搜索</b>：更新了文件搜索以支持多模态搜索。</li></ul>',
            "文件搜索", "2026-05-19")
        self.assertIn("支持多模态搜索", got)
        self.assertTrue(got.startswith("**文件搜索**："), "``<b>`` 应转成配平的 **，实际 %r" % got[:30])

        second = ft._slice_changelog_html(
            h2 + '<li><strong>甲号条目上线</strong>：甲的正文内容在这里有足够长的一段说明文字。'
                 '<li><strong>乙号条目上线</strong>：乙的正文内容也在这里有足够长的一段说明文字。</ul>',
            "乙号条目上线", "2026-05-19")
        self.assertIn("乙的正文内容", second, "漏写 </li> 不该把后面的条目全丢掉")
        self.assertNotIn("甲的正文内容", second)

    def test_dated_bullets_ignore_fenced_code_samples(self):
        """代码块里的 `- xxx` 是 YAML/JSON 示例行，不是条目。

        回归：`_slice_dated_bullets` 原来不查 `_visible_lines()`（同族的
        `_slice_anchor_section` 却一路传着 `visible` 掩码），于是文档站示例代码里的
        一行会当条目名被切出来，读者点开看到的是一段配置片段。
        """
        page = ("## 2026 年 5 月 19 日\n\n```yaml\n"
                "- 假条目名：这段文字在代码块里，是示例配置不是条目。\n```\n")
        self.assertEqual(ft._slice_dated_bullets(page, "假条目名", "2026-05-19"), "")

    def test_native_translation_must_actually_contain_chinese(self):
        """`translator: native` ⟹ 正文里真的有汉字。

        回归：中文页上整条是**纯英文**公告时，判中文的兜底（整页是中文）会把它登记成
        已完成的汉化；而 `zh_status=translated` 让它此后被 `fetch_bodies` 永久跳过、
        `reclassify_bodies` 又只查 `en_status == "ok"` 的行 —— 没有这道闸就再也回不来。
        """
        with tempfile.TemporaryDirectory() as d:
            slug = "cccc0000dddd"
            rel = "docs/articles/google_gemini/%s.md" % slug
            p = Path(d) / rel
            p.parent.mkdir(parents=True)
            ft.write_body_doc(p, {"vendor": "google_gemini", "title": "T",
                                  "status": "translated", "translator": "native"},
                             "This announcement is entirely in English, no CJK at all.")
            bodies = {"google_gemini\thttps://x/p": {
                "slug": slug, "en_path": "", "en_status": "", "zh_path": rel,
                "zh_status": "translated", "translator": "native", "title": "T",
                "date": "", "captured": "", "body_sha": "x", "src_lang": "zh"}}
            errs = ft.validate_bodies(Path(d), bodies)
            self.assertTrue(any("没有汉字" in e for e in errs),
                            "纯英文正文登记成 native 必须报错，实际：%r" % errs)

    def test_html_tree_dates_sections_by_heading_text_not_by_ambiguous_id(self):
        """分节靠**标题文字**认日期，不靠 `id`。

        回归：`id="10-08-2026"` 是月日顺序有歧义的写法，按两种顺序都认会把
        **另一天**的分节当成本条 —— 实测 ledger date=2026-10-08 会切到 `08-10-2026`
        那节去，「唯一命中」这道守卫救不了（错的那节恰好只有它匹配）。
        标题文字 `2026 年 8 月 10 日` 年月在前、无歧义，且 ledger 的 date 本就从它解析。
        """
        html = ('<h2 id="08-10-2026">2026 年 8 月 10 日</h2><ul>'
                '<li><strong>八月条目</strong>：这是八月那条的正文内容，足够长了吧。</li></ul>'
                '<h2 id="10-08-2026">2026 年 10 月 8 日</h2><ul>'
                '<li><strong>十月条目</strong>：这是十月那条的正文内容，也足够长。</li></ul>')
        self.assertEqual(ft._slice_changelog_html(html, "八月条目", "2026-10-08"), "",
                         "date=2026-10-08 不许取到 8 月 10 日那节的内容")
        self.assertIn("十月那条", ft._slice_changelog_html(html, "十月条目", "2026-10-08"))
        self.assertIn("八月那条", ft._slice_changelog_html(html, "八月条目", "2026-08-10"))

    def test_dated_bullets_refuse_subitem_and_lookalike_titles(self):
        """子项与形近标题一律不切：宁缺不错，不给张冠李戴的正文。

        「分辨率控制」是 Gemini Omni Flash 那条的**说明里的子项**，不是独立条目；
        「Antigravity 09-2026」与条目名「Antigravity Agent 09-2026」只差中间一个词。
        两者都不得命中那条的正文。
        """
        for title in ("分辨率控制", "视频扩展"):
            got = ft._slice_anchor_section(self.GEM, "10-06-2026-1", title, self.GEM_TITLES, "2026-10-06")
            self.assertEqual(got.strip(), self.GEM.strip(), "子项 %r 不得冒名顶替整个条目" % title)
        lookalike = self.GEM + "\n## 2026 年 5 月 19 日\n\n- **Antigravity Agent**：受管代理已发布。\n"
        got = ft._slice_anchor_section(lookalike, "05-19-2026-1", "Antigravity",
                                      self.GEM_TITLES + ["Antigravity"], "2026-05-19")
        self.assertIn("受管代理", got, "条目名以标题开头时应当命中")
        got2 = ft._slice_anchor_section(lookalike, "05-19-2026-1", "Antigravity 09-2026",
                                       self.GEM_TITLES + ["Antigravity 09-2026"], "2026-05-19")
        self.assertEqual(got2.strip(), lookalike.strip(), "词中间不同的标题不得命中")

    def test_dated_bullets_ignore_the_anchor_ordinal(self):
        """锚点里的序号会位移，**只认标题**。

        Gemini 2026-10-08 分节昨天只有 1 条（Deep Research = `-1`），今天有 3 条，
        `-1` 已经变成「Gemini 3.7 Flash 弃用」。若按序号取，这条标题会被挂上别的条目正文。
        """
        stale = ft._slice_anchor_section(
            self.GEM, "10-08-2026-1", self.GEM_TITLES[1], self.GEM_TITLES, "2026-10-08")
        self.assertIn("deep-research-preview-04-2026", stale, "序号过期时仍按标题取到自己的正文")
        self.assertNotIn("已弃用，并已由", stale, "不许按序号取到 Gemini 3.7 Flash 那条")

    def test_dated_bullets_need_a_date_and_a_real_title(self):
        """没有 date（调用方没给）或标题太短，都维持整页。"""
        got = ft._slice_anchor_section(self.GEM, "10-08-2026-2", self.GEM_TITLES[1], self.GEM_TITLES)
        self.assertEqual(got.strip(), self.GEM.strip(), "没有 date 就不猜")
        for bad in ("弃用", "", "   "):
            out = ft._slice_anchor_section(self.GEM, "10-08-2026-2", bad, self.GEM_TITLES, "2026-10-08")
            self.assertEqual(out.strip(), self.GEM.strip(), "标题 %r 不够定位，维持整页" % bad)

    def test_heading_date_keys_accept_the_writings_changelogs_use(self):
        """分节标题的日期写法各页不同，都要收敛到同一个 ISO。"""
        self.assertEqual(ft._heading_date_keys("2026 年 10 月 8 日"), {"2026-10-08"})
        self.assertEqual(ft._heading_date_keys("2026年10月8日"), {"2026-10-08"})
        self.assertEqual(ft._heading_date_keys("October 8, 2026"), {"2026-10-08"})
        self.assertEqual(ft._heading_date_keys("Oct 8, 2026"), {"2026-10-08"})
        self.assertEqual(ft._heading_date_keys("版本说明"), set(), "非日期标题认不出就返回空集")
        self.assertEqual(ft._heading_date_keys("model-2025-rc1"), set(), "版本号不当日期")


class TestIdentityAndLinkAreSeparate(unittest.TestCase):
    """**身份（url）与展示链接（link）必须是两个东西**。

    起因：单页变更日志里 `<li>` 没有自己的锚点，索引侧用「分节 id + 序号」合成
    `#10-06-2026-1` 当身份 —— 但页面上根本没有这个 id，点开停在版本说明页顶（实测
    Gemini 158 行 / 5 个厂商全是这种假锚点）。修法是链接改用实读的分节锚点
    `#10-06-2026`，身份原样保留。

    身份不能改：`--rebuild-only` 从归档 markdown 的链接反推 url 与 slug，一旦把
    可见链接换成真锚点，同一分节的十几条会塌成同一个 slug，正文互相覆盖。
    """

    SECTIONS = (
        '<h2 id="10-06-2026">2026 年 10 月 6 日</h2><ul>'
        '<li><strong>甲条目正式发布了</strong>：甲条目的正文说明，足够长的一段文字。</li>'
        '<li><strong>乙条目弃用公告发布</strong>：乙条目的正文说明，也足够长的一段文字。</li>'
        '</ul>'
        '<h2 id="10-07-2026">2026 年 10 月 7 日</h2><ul>'
        '<li><strong>丙条目更新说明上线</strong>：丙条目的正文说明，同样足够长的一段。</li>'
        '</ul>')

    def _arts(self):
        page = crawler_llm_intel.PageResult(
            url="https://x.test/changelog?hl=zh-cn",
            final_url="https://x.test/changelog?hl=zh-cn",
            text="", raw=self.SECTIONS, stype="changelog")
        return crawler_llm_intel.extract_changelog_sections(page, max_items=50)

    def test_synthesised_ordinal_is_identity_and_section_anchor_is_link(self):
        arts = self._arts()
        self.assertEqual(len(arts), 3)
        by_title = {a.title: a for a in arts}
        deep = by_title["甲条目正式发布了"]
        self.assertTrue(deep.url.endswith("#10-06-2026-1"),
                        "身份仍是合成分节 id + 序号，实得 %r" % deep.url)
        self.assertEqual(deep.link, "https://x.test/changelog?hl=zh-cn#10-06-2026",
                         "展示链接必须是页面上真有的分节锚点")
        second = by_title["乙条目弃用公告发布"]
        self.assertTrue(second.url.endswith("#10-06-2026-2"))
        self.assertEqual(second.link, deep.link, "同一分节的两条共用展示链接")
        self.assertNotEqual(deep.url, second.url, "身份必须各不相同")

    def test_archive_round_trip_keeps_identity_and_link_apart(self):
        """归档写出真链接 + `<!--url:身份-->`，读回来必须还原成同一对值。"""
        arts = self._arts()
        ident = {a.title: a.url for a in arts}
        link = {a.title: a.link for a in arts}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "google_gemini.md"
            lines = ["# 归档", ""]
            for i, a in enumerate(arts, 1):
                lines.append(f"{i}. [{a.title}]({a.link})（{a.date}） <!--url:{a.url}-->")
            p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            back = crawler_llm_intel.parse_archived_articles(p)
            self.assertEqual(len(back), len(arts))
            for a in back:
                self.assertEqual(a.url, ident[a.title], "身份没还原")
                self.assertEqual(a.link, link[a.title], "展示链接没还原")
            slugs = {ft.url_hash(a.url) for a in back}
            self.assertEqual(len(slugs), len(arts),
                             "身份塌成同一个 slug 会让同一分节的正文互相覆盖")

    def test_legacy_archive_line_without_comment_is_its_own_identity(self):
        """旧归档行没有 `<!--url:-->` 注释：可见链接就是身份，两者相同。"""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v.md"
            p.write_text("1. [旧条目标题](https://x.test/c#10-06-2026-1)（2026-10-06）\n",
                         encoding="utf-8", newline="\n")
            a = crawler_llm_intel.parse_archived_articles(p)[0]
            self.assertEqual(a.url, "https://x.test/c#10-06-2026-1")
            self.assertEqual(a.link, a.url)

    def test_rss_link_is_displayable_but_guid_stays_identity(self):
        """阅读器点 `<link>` 要能跳；`<guid>` 必须是身份，否则同分节十几条会被当新条目重推。"""
        art = crawler_llm_intel.Article(
            title="Gemini 3.7 Flash deprecation", url="https://x.test/c#10-06-2026-1",
            link="https://x.test/c#10-06-2026", date="2026-10-06")
        item = crawler_llm_intel._rss_item(art, "Gemini 3.7 Flash 弃用")
        self.assertIn("<link>https://x.test/c#10-06-2026</link>", item)
        self.assertIn("https://x.test/c#10-06-2026-1</guid>", item)
        self.assertNotIn("<link>https://x.test/c#10-06-2026-1</link>", item)

    def test_rss_read_links_point_to_standalone_read_page(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            art = crawler_llm_intel.Article(title="T", url="https://x.test/post-1", date="2026-12-10")
            slug = ft.url_hash(art.url)
            art_dir = root / "docs" / "articles" / "demo"
            art_dir.mkdir(parents=True)
            (art_dir / f"{slug}.md").write_text("---\ntitle: 中文\n---\n\n正文", encoding="utf-8")
            (art_dir / f"{slug}.en.md").write_text("---\ntitle: En\n---\n\nBody", encoding="utf-8")
            html = crawler_llm_intel._rss_read_links(art, "demo", root, "https://site.test")
            self.assertIn(f'href="https://site.test/read.html?read=demo/{slug}&amp;lang=zh"', html)
            self.assertIn(f'href="https://site.test/read.html?read=demo/{slug}&amp;lang=en"', html)

    def test_index_column_and_page_prefer_link(self):
        with tempfile.TemporaryDirectory() as d:
            v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
            v.all_news_articles = [
                crawler_llm_intel.Article(title="T", url="https://v.test/c#10-06-2026-1",
                                          link="https://v.test/c#10-06-2026", date="2026-10-06")]
            feeds = Path(d) / "feeds"
            crawler_llm_intel.write_rss_feeds(feeds, [v], "")
            data = json.loads((feeds / "articles.json").read_text(encoding="utf-8"))
            row = data["articles"][0]
            self.assertEqual(row[1], "https://v.test/c#10-06-2026-1", "url 列仍是身份")
            self.assertEqual(row[data["fields"].index("link")], "https://v.test/c#10-06-2026")
            self.assertEqual(row[5], ft.url_hash(row[1]), "slug 仍由身份算出")
        page = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("link: r[8] || r[1] || ''", page,
                      "页面必须优先用 link 列，老索引（无第 9 列）退回 url")


    def test_backfill_links_only_repairs_rows_whose_section_anchor_really_exists(self):
            """回填只修「去掉序号确实是页面上真锚点」的行，其余原样不动。

            B 类源站（腾讯混元 `t-…`、streamlake、siliconflow、poolside）压根没给锚点 ——
            连去掉序号的前缀在页面上都不存在。给它们编一个「看起来能跳」的链接是**造假**，
            必须原样留着。
            """
            html = '<h2 id="10-06-2026">2026 年 10 月 6 日</h2>'   # 只有这一个真 id
            page = ("<h2 id=\"10-08-2026\">2026 年 10 月 8 日</h2>"
                    "<h2 id=\"10-06-2026\">2026 年 10 月 6 日</h2>")
            with tempfile.TemporaryDirectory() as d:
                nd = Path(d)
                (nd / "google_gemini.md").write_text(
                    "1. [甲条目正式发布了](https://x.test/c#10-06-2026-1)（2026-10-06）\n"
                    "2. [乙条目弃用公告发布](https://x.test/c#10-09-2026-1)（2026-10-09）\n"
                    "3. [丙条目更新说明上线](https://x.test/c#t2026-08-14-0)（2026-08-14）\n"
                    "4. [丁条目已是真链接](https://x.test/c#10-06-2026)（2026-10-06）\n",
                    encoding="utf-8", newline="\n")
                calls = []

                def fetch(u):
                    calls.append(u)
                    return page

                visited, fixed = crawler_llm_intel.backfill_archive_links(
                    nd, fetch, delay=0)
                self.assertEqual(visited, 1, "同一个分节页只该抓一次，实得 %d 次" % visited)
                self.assertEqual(fixed, 1, "只有甲那条能修")
                text = (nd / "google_gemini.md").read_text(encoding="utf-8")
                lines = text.splitlines()
                self.assertIn("(https://x.test/c#10-06-2026)（2026-10-06） "
                              "<!--url:https://x.test/c#10-06-2026-1-->", lines[0],
                              "甲：可见链接换成真锚点、身份进注释")
                self.assertIn("#10-09-2026-1", lines[1], "乙：页面没这个 id，原样不动")
                self.assertIn("#t2026-08-14-0", lines[2], "丙：源站无锚点，原样不动")
                self.assertIn("#10-06-2026)", lines[3], "丁：本来就是真链接，不动")
                self.assertNotIn("<!--url:", lines[1] + lines[2] + lines[3])
                # 回填后再跑一次不应再改任何行（幂等）。可能仍会为「已经是真链接」的
                # 那行抓一次页去核对 —— 每个分节页只抓一次，代价有界。
                again = crawler_llm_intel.backfill_archive_links(nd, fetch, delay=0)
                self.assertEqual(again[1], 0, "已修过的行不该被重复改写")
                self.assertEqual((nd / "google_gemini.md").read_text(encoding="utf-8"), text,
                                 "第二次跑不应产生任何 diff")


class TestListedMeansReadable(unittest.TestCase):
    """不变量：进了 articles.json 的每一行，要么磁盘上有正文文件，要么台账写明读不到。

    回归的是读者报的那个现象：「标题在列表里，点开却说没进语料」。根因链是单页变更日志
    的 N 条条目共用一份整页正文（旧身份不认 fragment）→ 整页被判目录页 → 正文留空，
    可 N 行标题照样发布；`readable` 的 '' 态（「还没轮到正文抓取」）于是变成「按钮亮着、
    点进去 404」。'' 一旦进了提交产物就是骗点击，所以这里要求它为 0。
    """

    def _payload(self, rows):
        return {"fields": ["title", "url", "vendor", "date", "original_title", "slug", "readable"],
                "count": len(rows), "articles": rows}

    def _row(self, vendor, slug, url, title="t"):
        return [title, url, vendor, "2026-01-02", "", slug, ""]

    def test_committed_artifacts_have_no_undocumented_rows(self):
        repo = ROOT
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        entries = json.loads((repo / "docs/feeds/bodies.json").read_text(encoding="utf-8"))["bodies"]
        gaps = crawler_llm_intel.corpus_gaps(idx, entries, repo)
        self.assertEqual(
            gaps, [],
            "这些行既没有 docs/articles 下的正文文件，台账也没记不可读原因："
            "%s —— 读者点开只会看到「还没落到语料里」" % gaps[:5])

    def test_gap_detection_needs_file_or_documented_reason(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            v = "demo"
            (root / "docs/articles" / v).mkdir(parents=True)
            (root / "docs/articles" / v / "havefile01.en.md").write_text("x", encoding="utf-8")
            url_ok = "https://demo.test/blog/a#1"
            url_doc = "https://demo.test/blog/b#2"
            url_bad = "https://demo.test/blog/c#3"
            rows = [self._row(v, "havefile01", url_ok),
                    self._row(v, "docreason1", url_doc),
                    self._row(v, "nothing001", url_bad)]
            entries = {
                ft.bodies_key(v, url_doc): {"slug": "docreason1", "en_status": "index_page"},
                ft.bodies_key(v, url_bad): {"slug": "nothing001", "en_status": "ok"},
            }
            gaps = crawler_llm_intel.corpus_gaps(self._payload(rows), entries, root)
            self.assertEqual([g[1] for g in gaps], ["nothing001"],
                             "有文件 / 记了 index_page 的都算有说法；只标 ok 却没文件才是缺口")

    def test_unreadable_status_list_is_the_whole_vocabulary(self):
        """台账里能算「有说法」的状态是封闭集合，别让人新造一个混过守卫。

        `unreachable` 是**核实过取不到正文**（反爬 / 客户端渲染 / 已下线 / 非文章页面）：
        它必须算「有说法」，否则那 31 条会被当成「还没轮到正文抓取」的缺口天天报警；
        但它和 `index_page`（「这不是文章」）是两件事，别合并。
        """
        self.assertEqual(set(crawler_llm_intel.UNREADABLE_STATUSES),
                         {"fetch_failed", "index_page", "paywall", "unreachable"})

    def test_empty_body_file_is_not_readable(self):
        """文件在但正文空 ≠ 有可读的东西。

        回归：`reclassify_bodies` 判成目录页时清空正文**却留着文件**，只看文件在不在
        的话，29 行空正文会一边报 `readable=1`（读者点开是空的）一边让缺口检查报绿。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            v = "demo"
            (root / "docs/articles" / v).mkdir(parents=True)
            ft.write_body_doc(root / "docs/articles" / v / "emptbody01.en.md",
                              {"status": "index_page", "url": "https://demo.test/x"}, "")
            ft.write_body_doc(root / "docs/articles" / v / "hasbod001.md",
                              {"status": "translated", "url": "https://demo.test/y"}, "有正文")
            ft.write_body_doc(root / "docs/articles" / v / "blankline.en.md",
                              {"status": "ok", "url": "https://demo.test/z"}, "   \n\n  ")
            self.assertFalse(crawler_llm_intel.has_readable_body(root, v, "emptbody01"),
                             "frontmatter 之后没字 = 读不出东西")
            self.assertTrue(crawler_llm_intel.has_readable_body(root, v, "hasbod001"))
            self.assertFalse(crawler_llm_intel.has_readable_body(root, v, "blankline"),
                             "只有一堆空白行也算读不出")
            self.assertFalse(crawler_llm_intel.has_readable_body(root, v, "nosuchslug"),
                             "厂商目录都没有 = 读不出")
            # 缺口侧：台账只标 ok 却没有真正文 → 仍然是缺口（不能因为空文件躺在盘上就放过）
            url = "https://demo.test/x#9"
            rows = [self._row(v, "emptbody01", url)]
            gaps = crawler_llm_intel.corpus_gaps(
                self._payload(rows), {ft.bodies_key(v, url): {"slug": "emptbody01",
                                                              "en_status": "ok"}}, root)
            self.assertEqual([g[1] for g in gaps], ["emptbody01"],
                             "空正文文件不许冒充「已经有正文」")
            # 但记了不可读原因时空文件只是占位，不该算缺口
            gaps2 = crawler_llm_intel.corpus_gaps(
                self._payload(rows), {ft.bodies_key(v, url): {"slug": "emptbody01",
                                                              "en_status": "index_page"}}, root)
            self.assertEqual(gaps2, [], "标了 index_page 的行按钮本就不亮，占位文件无害")

    def test_body_langs_names_which_languages_are_on_disk(self):
        """langs 列分清「有哪门正文」，页面据此决定 EN 页签亮不亮、要不要发探测请求。

        回归：页面原先只能靠**先发一个注定 404 的请求**去猜另一种语言在不在，而那个
        404 会在语言回退里抢赢正文请求，只有单语正文的行点开是空白或假报错。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            v = "demo"
            (root / "docs/articles" / v).mkdir(parents=True)
            cases = {
                "bothlang01": ("both", "中文", "English"),
                "zhonly0001": ("zh", "只有中文", None),        # 中文原生页
                "enonly0001": ("en", None, "English only"),    # 还没译的英文页
                "nonehere001": ("", None, None),
            }
            for slug, (want, zh, en) in cases.items():
                if zh is not None:
                    ft.write_body_doc(root / "docs/articles" / v / f"{slug}.md",
                                      {"url": f"https://demo.test/{slug}"}, zh)
                if en is not None:
                    ft.write_body_doc(root / "docs/articles" / v / f"{slug}.en.md",
                                      {"url": f"https://demo.test/{slug}"}, en)
                self.assertEqual(crawler_llm_intel.body_langs(root, v, slug), want,
                                 f"{slug} 应该是 {want}")
            # 空正文的 .en.md 不算「有英文」——否则 EN 页签亮着，点进去是空的
            ft.write_body_doc(root / "docs/articles" / v / "emptzh001.md",
                              {"url": "https://demo.test/w"}, "有正文")
            ft.write_body_doc(root / "docs/articles" / v / "emptzh001.en.md",
                              {"url": "https://demo.test/w"}, "")
            self.assertEqual(crawler_llm_intel.body_langs(root, v, "emptzh001"), "zh")

    def test_committed_artifacts_have_no_empty_body_claiming_readable(self):
        """已提交索引里不许有 `readable=1` 却读不出正文的行——判据得在真产物上成立。

        这条是上一条在**产物**上的落地：把「文件在」换成「正文在」之前，盘上有 29 行
        满足「文件在、正文空、readable=1」。
        """
        repo = ROOT
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        f = {k: i for i, k in enumerate(idx["fields"])}
        empty = [r[f["vendor"]] + "/" + r[f["slug"]]
                 for r in idx["articles"]
                 if r[f["slug"]] and r[f["readable"]] == "1"
                 and not crawler_llm_intel.has_readable_body(repo, r[f["vendor"]], r[f["slug"]])]
        self.assertEqual(empty, [], "这些行声明可读却读不出东西：%s" % empty[:10])

    def test_committed_bodies_are_all_ledgered(self):
        """盘上有正文文件的索引行，台账里必须有对应键。

        回归：3 行在身份改认 fragment 后文件落了新名、台账键没跟上，于是对所有
        「按台账扫正文」的检查隐身——它们一直把整页变更日志当正文发给读者。
        """
        repo = ROOT
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        entries = json.loads((repo / "docs/feeds/bodies.json").read_text(encoding="utf-8"))["bodies"]
        ghost = crawler_llm_intel.unledgered_body_files(idx, entries, repo)
        self.assertEqual(ghost, [], "这些行有正文却不在台账里，任何台账扫描都看不见它们：%s" % ghost[:8])

    def test_unledgered_detection_needs_a_real_body(self):
        """判据本身：只有「真读得出正文」的行才算，缺口行由 corpus_gaps 管。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/demo").mkdir(parents=True)
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000009.md",
                              {"status": "translated"}, "正文" * 40)
            rows = [self._row("demo", "aaaa00000009", "https://demo.test/log#9"),
                    self._row("demo", "bbbb00000001", "https://demo.test/log#8")]
            self.assertEqual(crawler_llm_intel.unledgered_body_files(self._payload(rows), {}, root),
                             ["demo/aaaa00000009"],
                             "有文件没台账键的才算；什么都没的交给缺口检查")
            self.assertEqual(crawler_llm_intel.unledgered_body_files(
                self._payload(rows), {ft.bodies_key("demo", rows[0][1]): {"slug": "aaaa00000009"}},
                root), [], "台账里有键就不算幽灵行")

    def test_no_two_rows_share_one_whole_page_body(self):
        """已提交语料里不许有两行条目共用同一份正文。

        回归：单页变更日志重键后，N 条条目各自存了一份**整页**副本（实测 12 组
        129 行、约 2.5 MB），读者点任何一条都是同一张全表。
        """
        repo = ROOT
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        groups = crawler_llm_intel.duplicate_body_groups(idx, repo)
        self.assertEqual(groups, [],
                         "这些行共用同一份正文（整页被复制成 N 篇）：%s" % groups[:5])

    def test_duplicate_body_group_detection_shape(self):
        """判据本身：跨行同正文要抓到；同一行原文=中文不算；短正文不算。

        文件按 `vendor/slug` 直取，**不看台账有没有这一行**：实测有 3 行丢了台账键、
        盘上却还装着整页正文，只查台账的写法对它们完全隐身。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/demo").mkdir(parents=True)
            long = "长正文" * 120
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000001.en.md",
                              {"status": "ok"}, long)
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000002.en.md",
                              {"status": "ok"}, long)          # 另一行，同一份
            own = "另一份长正文" * 100
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000003.en.md",
                              {"status": "ok"}, own)
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000003.md",
                              {"status": "translated"}, own)   # 同一行的中文侧
            short = "短句" * 20
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000004.en.md",
                              {"status": "ok"}, short)
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000005.en.md",
                              {"status": "ok"}, short)
            rows = []
            for slug, url in (("aaaa00000001", "https://demo.test/log#1"),
                              ("aaaa00000002", "https://demo.test/log#2"),
                              ("aaaa00000003", "https://demo.test/log#3"),
                              ("aaaa00000004", "https://demo.test/log#4"),
                              ("aaaa00000005", "https://demo.test/log#5")):
                rows.append(self._row("demo", slug, url))
            got = crawler_llm_intel.duplicate_body_groups(self._payload(rows), root)
            self.assertEqual(got, [["demo/aaaa00000001", "demo/aaaa00000002"]],
                             "只该报跨行的整页复制；同一行两侧相同与短正文撞车都不算")

    def test_missing_slug_column_does_not_panic(self):
        self.assertEqual(crawler_llm_intel.corpus_gaps({"fields": ["title"], "articles": [["t"]]}, {}, ROOT), [])

    def test_fetch_vendor_selects_all_listed_vendors(self):
        """`--fetch-vendor` 可重复，多家一起跑。

        回归：这个参数曾是单值，`--fetch-vendor a --fetch-vendor b` 只有最后一个生效，
        实测一整轮只跑了最后一家还以为都跑完了。
        """
        rows = [{"vendor": v, "url": "https://%s.test/x" % v} for v in ("groq", "anyscale", "groq")]
        got = crawler_llm_intel.select_body_rows(rows, ["groq", "anyscale"])
        self.assertEqual([r["vendor"] for r in got], ["groq", "anyscale", "groq"],
                         "传两家就得两家的行都留下")
        self.assertEqual(len(crawler_llm_intel.select_body_rows(rows, [])), 3, "空 = 不限厂商")
        self.assertEqual([r["vendor"] for r in crawler_llm_intel.select_body_rows(rows, ["anyscale"], 1)],
                         ["anyscale"], "limit 必须在厂商筛选之后生效（先截后筛就会漏掉目标厂商）")
        with tempfile.TemporaryDirectory() as d:
            argv = ["--fetch-bodies", "--fetch-vendor", "groq", "--fetch-vendor", "anyscale"]
            ns = crawler_llm_intel.build_arg_parser().parse_args(argv)
            self.assertEqual(ns.fetch_vendor, ["groq", "anyscale"],
                             "argparse 必须是 action=append，否则只剩最后一家")
        # 逃生阀要从命令行真的传到 fetch_bodies 的闸门参数上
        ns = crawler_llm_intel.build_arg_parser().parse_args(
            ["--fetch-bodies", "--retry-unreadable"])
        self.assertTrue(ns.retry_unreadable, "--retry-unreadable 必须存在并落到 args")
        self.assertFalse(crawler_llm_intel.build_arg_parser().parse_args(
            ["--fetch-bodies"]).retry_unreadable, "默认不重抓已判定读不到的行（CI 每日走默认）")


class TestReadFullButtonHonesty(unittest.TestCase):
    """「读全文」按钮不许给读者一个已知点不开的入口。

    回归：按钮只看「有没有 slug」，而 slug 在文章**刚被收录**时就发下来了，于是每篇
    都亮。正文要等 CI 后续的 --fetch-bodies / --mt-bodies 才落盘，中间必然有一段
    点了报「这篇正文还没落到语料里」的窗口；另有 27 条 `fetch_failed`、15 条
    `index_page` 则是**永远**读不出来。读者最爱点的恰好是最新那批。

    三态判据（articles.json 的 readable 列）：'0' 已判定抓不到 → 不亮；
    '1' 磁盘已有正文 → 亮；'' 还没轮到正文步骤 → 照旧亮（不提前藏掉新文章）。
    """

    @classmethod
    def setUpClass(cls):
        cls.page = (ROOT / "docs" / "index.html").read_text(
            encoding="utf-8")

    def test_index_carries_the_readable_column(self):
        import json
        idx = json.loads((ROOT
                          / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        self.assertIn("readable", idx["fields"],
                      "articles.json 少一列 readable，按钮就退回「只看 slug」")
        width = len(idx["fields"])
        self.assertTrue(all(len(r) == width for r in idx["articles"]),
                        "有行宽度对不上 readable 列，页面按位置取列会整体错位")

    def test_button_is_hidden_only_when_known_unreadable(self):
        row = self.page[self.page.index("function isReadable"):
                        self.page.index("function renderNews")]
        self.assertIn("it.slug && it.readable !== '0'", row,
                      "按钮判据必须是 slug 且非「已判定抓不到」")
        self.assertNotIn("if (it.slug) {", row,
                         "只看 slug 的旧判据会让每篇都亮按钮")

    def test_reader_falls_back_to_the_other_language(self):
        """中文原生页只有 .md、英文页可能中文还没译 —— 都不该把读者挡在门外。

        决议本身是 `FLI.loadBody`（docs/app.test.mjs 有时序行为用例），页面只负责调用；
        这里钉的是**不许退回旧的 Promise.race**：两个请求赛跑时，另一语言那个注定 404
        的响应常常先落地，「没有另一种语言」就被当成「这篇没有正文」，抽屉渲染成空白。
        """
        load = re.search(r"function readerLoad\([^)]*\)\s*\{(.*?)\n  \}",
                         self.page, re.S)
        self.assertIsNotNone(load)
        body = load.group(1)
        self.assertIn("FLI.loadBody(", body, "正文语言决议要走 FLI.loadBody")
        self.assertNotIn("Promise.race", self.page,
                         "reader 不许再用 Promise.race 让 404 与正文赛跑")
        self.assertIn("readerMdPath(vendor, slug, lang)", body)


class TestFulltextBodyDoc(unittest.TestCase):
    """frontmatter 扁平读写 + 原子落盘。"""

    def test_body_doc_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.md"
            fm = {"vendor": "openai", "title": "GPT: 发布: 新版", "url": "https://a.com/p"}
            ft.write_body_doc(p, fm, "正文\n第二行")
            got_fm, got_body = ft.read_body_doc(p)
            self.assertEqual(got_fm, fm)
            self.assertEqual(got_body, "正文\n第二行")

    def test_body_doc_atomic_write_leaves_no_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "y.md"
            ft.write_body_doc(p, {"a": "1"}, "body")
            self.assertEqual(list(Path(d).glob("*.tmp")), [])

    def test_body_and_ledger_recover_from_transient_access_denied(self):
        attempts = {}

        def replace(src, dst):
            if dst not in attempts:
                attempts[dst] = src
                error = PermissionError("busy")
                error.winerror = 5
                raise error
            self.assertEqual(src, attempts[dst])
            os.replace(src, dst)

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(atomic_io, "_WINDOWS", True), \
                mock.patch.object(atomic_io, "os") as system:
            system.replace.side_effect = replace
            doc = Path(d) / "post.md"
            ledger = Path(d) / "bodies.json"
            ft.write_body_doc(doc, {"status": "ok"}, "正文")
            ft.save_bodies(ledger, {"v\tu": {"en_status": "ok"}})
            self.assertEqual(set(attempts), {doc, ledger})
            self.assertEqual(ft.read_body_doc(doc), ({"status": "ok"}, "正文"))
            self.assertEqual(ft.load_bodies(ledger)["v\tu"]["en_status"], "ok")
            self.assertEqual(list(Path(d).glob("*.tmp")), [])

    def test_read_body_doc_without_frontmatter_raises(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "z.md"
            p.write_text("no frontmatter here", encoding="utf-8")
            self.assertRaises(ValueError, ft.read_body_doc, p)


class TestFetchFailedExtractionFixes(unittest.TestCase):
    """2026-11-14 fetch_failed 逐篇验证后的两处修复守卫。

    证人按「该绿的绿在该处」验：空壳 article 要回退、正常 article 不能被改坏、
    `.md` 重写只碰正文抓取的那一个 URL 且保住 fragment。
    """

    def test_empty_article_falls_back_to_content_div(self):
        body = "<h1>Introducing Mercury 2.5</h1><p>" + ("模型正文段落 " * 60) + "</p>"
        html = ("<html><body><article><div class='framer-shell'></div></article>"
                f"<div class='framer-content'>{body}</div></body></html>")
        r = ft.extract_article_markdown(html, "https://www.inceptionlabs.ai/blog/x")
        self.assertEqual(r["reason"], "")
        self.assertIn("Introducing Mercury 2.5", r["markdown"])
        self.assertGreater(len(r["markdown"]), 200)

    def test_nonempty_article_still_wins(self):
        # 反向夹具：修复不能变成「一律忽略 article」，正常文章仍要选中 article
        normal = ("<html><body><article><h1>正常文章标题</h1><p>" + ("正文 " * 200)
                  + "</p></article><div>侧栏导航脚注</div></body></html>")
        r = ft.extract_article_markdown(normal, "https://x.example/p")
        self.assertEqual(r["reason"], "")
        self.assertIn("正常文章标题", r["markdown"])

    def test_markdown_body_url_rewrites_only_changelog_and_keeps_fragment(self):
        self.assertEqual(
            crawler_llm_intel.markdown_body_url(
                "https://aistudio.google.com/docs/changelog#01-08-2026"),
            "https://aistudio.google.com/docs/changelog.md#01-08-2026")
        self.assertEqual(
            crawler_llm_intel.markdown_body_url("https://aistudio.google.com/docs/changelog"),
            "https://aistudio.google.com/docs/changelog.md")
        # 情报源、已是 .md 的 URL、别家页面：身份一律不动
        for u in ("https://aistudio.google.com/docs/pricing.md",
                  "https://aistudio.google.com/docs/changelog.md#x",
                  "https://example.com/docs/changelog#01-08-2026",
                  "https://openai.com/index/gpt-5-first-look"):
            self.assertEqual(crawler_llm_intel.markdown_body_url(u), u)

    def test_mintlify_md_id_slice_picks_exact_section(self):
        md = ("> ## AI Agent Context\n\n"
              '## January 8, 2026  {% id="01-08-2026" %}\n\n'
              "*   Launched support for Cloud Storage buckets.\n"
              "*   File size limit increased from 20MB to 100MB.\n\n"
              '## January 12, 2026  {% id="01-12-2026" %}\n\n'
              "*   Launched model lifecycle feature.\n")
        got = ft._slice_anchor_section(md, "01-08-2026", "Cloud Storage", (), "2026-01-08")
        self.assertIn("Cloud Storage", got)
        self.assertIn("## January 8, 2026", got)
        self.assertNotIn("{% id=", got)          # 模板属性不留进正文
        self.assertNotIn("model lifecycle", got)  # 下一节不能串进来

    def test_aistudio_current_markdown_anchor_and_relative_links(self):
        url = "https://aistudio.google.com/docs/changelog#10-07-2025"
        final = "https://aistudio.google.com/docs/changelog.md"
        raw = ("# Release notes\n\n## October 7, 2025 {#10-07-2025}\n\n"
               "*   Launched [Gemini 2.5 Computer Use Preview](/docs/computer-use)\n"
               "    -   Child item\n\n"
               "*   See [AI Studio\n    dashboard](/logs).\n\n"
               "*   Set `defer_loading:\n    true`.\n\n"
               "*   **[Voice design](/docs/voice-design),\n    [Voice replication](/docs/voice-replication)**: Details.\n\n"
               "    *   **First** (`first`): Text continues\n        on the next line.\n"
               "    *   **Second** (`second`): More text.\n\n"
               "    | Name | Value |\n    | --- | --- |\n    | First | `one` |\n    | Second | `two` |\n\n"
               "`[literal](/docs/example)`\n\n"
               "```md\n## fake {#10-07-2025}\n[code](/docs/example)\n```\n\n"
               "## October 2, 2025 {#10-02-2025}\n\n*   Other update")
        out = ft._aistudio_release_section(raw, url, final, "10-07-2025", "2025-10-07")
        self.assertIn("## October 7, 2025\n", out)
        self.assertIn("https://aistudio.google.com/docs/computer-use", out)
        self.assertIn("    -   Child item", out)
        self.assertIn("[AI Studio dashboard](https://aistudio.google.com/logs)", out)
        self.assertIn("`defer_loading: true`", out)
        self.assertIn("**[Voice design](https://aistudio.google.com/docs/voice-design), [Voice replication](https://aistudio.google.com/docs/voice-replication)**", out)
        self.assertIn("    *   **First** (`first`): Text continues\n        on the next line.\n    *   **Second** (`second`): More text.", out)
        self.assertIn("    | First | `one` |\n    | Second | `two` |", out)
        self.assertIn("`[literal](/docs/example)`", out)
        self.assertIn("[code](/docs/example)", out)
        self.assertNotIn("Other update", out)
        self.assertEqual(ft._aistudio_release_section(raw, url, final, "10-07-2025", "2025-10-02"), "")
        self.assertEqual(ft._aistudio_release_section(raw, url, final, "10-07-2025-1", "2025-10-07"), "")
        self.assertIsNone(ft._aistudio_release_section(raw, url, final.replace("aistudio.google.com", "other.test"), "10-07-2025", "2025-10-07"))
        self.assertEqual(ft._slice_mintlify_id_section(raw + "\n## duplicate {#10-07-2025}\nOther", "10-07-2025"), "")

    def test_mintlify_md_id_slice_no_match_keeps_old_behavior(self):
        md = "## Plain heading\n\n" + ("正文 " * 200)
        self.assertEqual(ft._slice_mintlify_id_section(md, "no-such-id"), "")
        # 没有 {% id %} 时仍走原来的启发式，返回整页而不是空串
        self.assertEqual(ft._slice_anchor_section(md, "no-such-id", "", (), ""), md)

    def test_markdown_endpoint_escapes_angles_so_inline_code_keeps_line_breaks(self):
        """md 端点进 HTML 解析器前必须转义小于号，否则一篇条目切出整页历史。

        实测 aistudio changelog.md：行内代码 `<text>` 被当成标签，其后 72KB 全挂进
        一个「纯行内容器」，整页塌成一行、{% id=... %} 标题断点失效 —— 「12 月 8 日」这一条
        切出来是 2024 年以来的全部更新（74,680 字）。转义后 convert_charrefs 还原原字符，
        文本逐字不变，只是不再当标签解析。
        """
        md = ("> ## AI Agent Context\n\n"
              '## December 8, 2026  {% id="12-08-2026" %}\n\n'
              "*   **Layered SVG generation**: generate self-contained, editable\n"
              "    `image/svg+xml` files (with `<text>` and `<g>` groups) alongside a\n"
              "    flattened PNG preview.\n"
              "*   **Lyria RealTime deprecation**: `lyria-realtime-exp` shuts down on\n"
              "    December 15, 2026; API requests will not be rerouted automatically.\n\n"
              '## December 4, 2026  {% id="12-04-2026" %}\n\n'
              "*   **Durable implicit caching (SSD)**: Gemini 4 models can store evicted\n"
              "    implicit cache prefixes in encrypted durable storage.\n")
        escaped = crawler_llm_intel._markdown_body_text(md)
        got_md = ft.extract_article_markdown(
            escaped, "https://aistudio.google.com/docs/changelog.md")["markdown"]
        self.assertGreater(len(got_md.splitlines()), 5,
                           "行内代码里的尖括号不该把整页塌成一行")
        got = ft._slice_anchor_section(got_md, "12-08-2026", "Layered SVG generation", (), "2026-12-08")
        self.assertIn("Layered SVG generation", got)
        self.assertIn("<text>", got)                    # 行内代码逐字保留
        self.assertNotIn("Durable implicit caching", got)   # 下一节不能串进来


class TestFulltextExtractor(unittest.TestCase):
    def test_anthropic_history_uses_authored_chapters_not_decorative_hero(self):
        import json
        import fulltext
        def block(value, style="normal"):
            return {"_type": "block", "style": style, "children": [{"text": value, "marks": []}]}
        data = {"_id": "featureClaudeCodeHistory", "_type": "featureClaudeCodeHistory",
                "hero": {"title": "The Making of Claude Code"}, "chapters": [
                    {"title": "Origins", "content": [block("BEN MANN\nResearcher", "h4"), block("Our "),
                    {"_type": "historyPhotoBlock", "photoLinkText": "early assistant", "caption": "Original photo",
                     "image": {"url": "https://assets.claude.com/photo.jpg"}}, block(" was useful."), block("Another paragraph.")]},
                    {"title": "Launch", "content": [block("The release.")]}], "footer": {"bodyText": "Interviews were edited."}}
        def html():
            return "<h1>██████</h1><script>self.__next_f.push(" + json.dumps([1, json.dumps(data, separators=(",", ":"))], separators=(",", ":")) + ")</script>"
        url = "https://www.anthropic.com/features/making-of-claude-code"
        result = fulltext.extract_article_markdown(html(), url)
        self.assertEqual(result["reason"], "")
        self.assertIn("Our early assistant was useful.\n\n![Original photo](https://assets.claude.com/photo.jpg)", result["markdown"])
        self.assertIn("### BEN MANN\n\nResearcher", result["markdown"])
        self.assertIn("## Launch\n\nThe release.", result["markdown"])
        self.assertNotIn("████", result["markdown"])
        self.assertEqual(result["date"], "")
        data["chapters"][0]["content"].append({"_type": "unrecognizedWidget"})
        self.assertEqual(fulltext.extract_article_markdown(html(), url)["reason"], "scaffold")
        self.assertEqual(fulltext.extract_article_markdown("<h1>████</h1>", url)["reason"], "scaffold")

    def test_kimi_chart_reuses_exact_matrix_only_when_every_score_matches(self):
        def node(kind, obj, line):
            return {"node": {"type": "element", "tagName": "code", "properties": {"className": ["language-" + kind]},
                             "children": [{"type": "text", "value": json.dumps(obj)}], "position": {"start": {"line": line}}}}
        matrix = {"data": [{"benchmark": "Accuracy", "scores": [{"model": "Model A", "value": "46.3"}]}]}
        chart = {"Overall": [{"name": "Accuracy (%)", "data": [{"name": "Model-A", "value": 46.3}]}]}
        flight = json.dumps(node("benchmarkTable", matrix, 1), separators=(",", ":")) + json.dumps(node("chartCompare", chart, 2), separators=(",", ":"))
        self.assertEqual(ft._kimi_chart_sections(flight), [])
        chart["Overall"][0]["data"].append({"name": "Model B", "value": 50.0})
        flight = json.dumps(node("benchmarkTable", matrix, 1), separators=(",", ":")) + json.dumps(node("chartCompare", chart, 2), separators=(",", ":"))
        self.assertIn("| Accuracy (%) | Model B | 50.0 |", "\n".join(ft._kimi_chart_sections(flight)))

    def test_kimi_testimonial_credits_and_identical_theme_images(self):
        from unittest.mock import patch
        import fulltext as ft
        logo = "https://statics.kimi.ai/logo.webp"
        url = "https://example.com/"
        data = {"items": [{"logo": logo, "url": url, "quote": "A genuine quote.",
                          "author": "Actual author", "role": "Engineer"}]}
        text = f"[![logo]({logo})]({url})\n\nA **genuine** quote.\n\n01 / 07\n\n## Next"
        with patch.object(ft, "_kimi_structured_code_blocks", return_value=[(1, "testimonialCarousel", data)]):
            result = ft._kimi_testimonial_attributions(text, "source")
            self.assertNotIn("01 / 07", result)
            self.assertIn("Actual author, Engineer", result)
            self.assertNotIn("Actual author", ft._kimi_testimonial_attributions(text.replace("genuine", "unrelated"), "source"))
        self.assertEqual(ft._kimi_dedup_identical_images(f"![important]({logo})![]({logo})"), f"![important]({logo})")
        self.assertEqual(ft._kimi_dedup_identical_images(f"![important]({logo})![different caption]({logo})"), f"![important]({logo})![different caption]({logo})")

    def test_kimi_iframe_tabs_preserve_only_typed_original_panels(self):
        from unittest.mock import patch
        import fulltext as ft
        demo = "https://case.ok.kimi.link/"
        video = "https://statics.kimi.ai/kimi-blogs/demo.mp4"
        pdf = "https://statics.kimi.ai/kimi-blogs/report.pdf"
        data = {"tabs": [{"captionTitle": "A real case", "captionDescription": "Original attribution.",
                          "panels": [{"type": "iframe", "src": demo}, {"type": "video", "src": video},
                                     {"type": "pdf", "src": pdf},
                                     {"type": "video", "src": "https://evil.example/demo.mp4"},
                                     {"type": "iframe", "src": "https://case.ok.kimi.link.evil.example/"},
                                     {"type": "video", "src": video}],
                          "cta": {"url": pdf}}]}
        with patch.object(ft, "_kimi_structured_code_blocks", return_value=[(1, "blogIframeTabs", data)]):
            md = ft._kimi_iframe_tabs_markdown("source", video)
        self.assertIn("Original attribution.", md)
        self.assertIn(demo, md)
        self.assertEqual(md.count(pdf), 1)
        self.assertNotIn(video, md)
        self.assertNotIn("evil.example", md)
        self.assertNotIn("<iframe", md)

    def test_kimi_structured_benchmark_preserves_settings_and_missing_scores(self):
        rows = [{"benchmark": "Bench", "type": "Coding", "metric": "Pass@1", "shot": 0,
                 "scores": [{"model": "A", "value": "0.0", "footnote": "[1]"},
                            {"model": "B", "value": None}]}]
        node = {"type": "element", "tagName": "code", "properties": {"className": ["language-benchmarkTable"]},
                "children": [{"type": "text", "value": json.dumps({"data": rows})}],
                "position": {"start": {"line": 1}}}
        flight = json.dumps({"node": node}, separators=(",", ":"))
        en = ft._kimi_benchmark_sections(flight)
        self.assertEqual(len(en), 1)
        self.assertIn("| Coding | Bench | Pass@1 · 0-shot | 0.0 [1] | — |", en[0])
        zh = ft._kimi_benchmark_sections(flight, chinese=True)
        self.assertIn("| 编程 | Bench | Pass@1 · 0-shot | 0.0 [1] | — |", zh[0])
        self.assertEqual(ft._kimi_score_table([{"benchmark": "Ambiguous", "scores": [{"model": "A", "value": 1}, {"model": "A", "value": 2}]}]), "")

    def test_kimi_article_structured_media_keeps_only_typed_official_urls(self):
        data = {"title": "Experiment", "caption": "Measured result", "list": [
            {"type": "video", "url": "https://statics.kimi.ai/blogs/demo.mp4", "caption": "A demo"},
            {"type": "pdf", "url": "https://kimi-img.kimi.ai/pub/demo.pdf"},
            {"type": "video", "url": "https://example.com/unrelated.mp4"}]}
        node = {"type": "element", "tagName": "code", "properties": {"className": ["language-videoList"]},
                "children": [{"type": "text", "value": json.dumps(data)}],
                "position": {"start": {"line": 5}}}
        flight = json.dumps({"node": node}, separators=(",", ":"))
        groups = ft._kimi_article_media_groups(flight)
        self.assertEqual(len(groups), 1)
        md = ft._kimi_media_markdown(groups, "")
        for part in ("demo.mp4", "demo.pdf", "Experiment", "Measured result", "A demo"):
            self.assertIn(part, md)
        self.assertNotIn("unrelated.mp4", md)

    def test_kimi_kvv_hidden_tab_requires_matching_visible_table(self):
        row = {"benchmark": "OCRBench", "metric": "acc", "temperature": "1.0",
               "top_p": "0.95", "max_tokens": 8192,
               "scores": [{"model": "Kimi API", "value": "91.0"}]}
        hidden = dict(row, scores=[{"model": "Kimi API", "value": "92.0"}])
        flight = '\n'.join('::: tab "' + label + '"\n```kvvTable\n' +
                           json.dumps({"data": [item]}) + '\n```' for label, item in
                           (("Think", row), ("Non-Think", hidden)))
        visible = ("Think\n\nNon-Think\n\n| Benchmark | Metric | Temperature | TopP | MaxTokens | Kimi API |\n"
                   "| --- | --- | --- | --- | --- | --- |\n|  |  |  |  |  |  |\n"
                   "| OCRBench | acc | 1.0 | 0.95 | 8192 | 91.0 |")
        restored = ft._kimi_kvv_tabs(visible, flight)
        self.assertIn("### Non-Think", restored)
        self.assertIn("| OCRBench | acc | 1.0 | 0.95 | 8192 | 92.0 |", restored)
        mismatch = visible.replace("91.0", "90.0")
        self.assertEqual(ft._kimi_kvv_tabs(mismatch, flight), mismatch)

    def test_redundant_inline_bold_and_code_styling(self):
        html = '<main><h1>Demo</h1><p>' + 'Authored paragraph. ' * 30 + '</p><p><b><strong>67.0</strong></b> <code><strong>model-id</strong></code></p></main>'
        md = ft.extract_article_markdown(html, "https://jina.ai/news/demo/")["markdown"]
        self.assertIn("**67.0** `model-id`", md)
        self.assertNotIn("****67.0****", md)
        self.assertNotIn("`**model-id**`", md)

    def test_jina_ghost_article_keeps_link_video_and_excludes_page_chrome(self):
        card = ('<figure class="kg-card kg-bookmark-card"><a class="kg-bookmark-container" href="https://arxiv.org/abs/123">'
                '<div class="kg-bookmark-title">Paper</div><div class="kg-bookmark-description">Abstract</div>'
                '<img src="https://cms.jina.ai/icon.png"></a><figcaption><a href="https://example.com/extra">Additional resource</a></figcaption></figure>')
        video = ('<figure class="kg-card kg-video-card"><video src="https://cms.jina.ai/content/media/demo.mp4"></video>'
                 '<div>0:00 /0:14</div><figcaption>Experiment</figcaption></figure>')
        html = '<main><h1>Actual title</h1><article class="article"><section class="gh-content"><p>' + 'Authored paragraph. ' * 30 + '</p>' + card + video + '</section></article><h2>Read more</h2><p>Next article</p></main>'
        md = ft.extract_article_markdown(html, "https://jina.ai/news/demo/")["markdown"]
        for text in ("[Paper](https://arxiv.org/abs/123)", "Abstract", "[Additional resource](https://example.com/extra)", "[Watch the original video](https://cms.jina.ai/content/media/demo.mp4)", "Experiment"):
            self.assertIn(text, md)
        for text in ("icon.png", "0:00", "Read more", "Next article"):
            self.assertNotIn(text, md)

    def test_poolside_svg_uses_accessible_data_not_geometry(self):
        points = ('<figure class="article-visual"><svg role="img" aria-label="Score versus tokens">'
                  '<g role="img" aria-label="Test: 79 at 101k, thinking" x="0" y="0"></g>'
                  '<g role="img" aria-label="Test: 71 at 23k, no-thinking" x="0" y="0"></g>'
                  '</svg><figcaption>Mean completion tokens.</figcaption></figure>')
        html = '<main><h1>Demo</h1><p>' + 'Authored paragraph. ' * 30 + '</p>' + points + '</main>'
        md = ft.extract_article_markdown(html, "https://poolside.ai/blog/demo")["markdown"]
        self.assertIn("| Test | 79 | 101k | thinking |", md)
        self.assertIn("| Test | 71 | 23k | no-thinking |", md)
        self.assertIn("Mean completion tokens.", md)
        bad = html.replace("Test: 79 at 101k, thinking", "Unknown value")
        self.assertNotIn("Value (source label)", ft.extract_article_markdown(bad, "https://poolside.ai/blog/demo")["markdown"])

    def test_poolside_theme_images_only_collapse_explicit_complementary_pair(self):
        pair = ('<figure><div class="images"><img src="/dark.png" class="img not-dark:hidden">'
                '<img src="/light.png" class="img dark:hidden"></div><figcaption>Caption</figcaption></figure>')
        distinct = ('<figure><div class="images"><img src="/first.png" class="img">'
                    '<img src="/second.png" class="img"></div></figure>')
        unpaired = '<figure><div class="images"><img src="/only.png" class="img not-dark:hidden"></div></figure>'
        html = '<main><h1>Demo</h1><p>' + 'Authored paragraph. ' * 30 + '</p>' + pair + distinct + unpaired + '</main>'
        md = ft.extract_article_markdown(html, "https://poolside.ai/blog/demo")["markdown"]
        self.assertNotIn("/dark.png", md)
        for part in ("/light.png", "Caption", "/first.png", "/second.png", "/only.png"):
            self.assertIn(part, md)

    def test_poolside_native_video_keeps_exact_source_and_label(self):
        video = '<figure><video aria-label="Agent handoff"><source src="https://cdn.sanity.io/files/demo.mp4" type="video/mp4"></video></figure>'
        html = '<main><h1>Demo</h1><p>' + 'Authored paragraph. ' * 30 + '</p>' + video + '</main>'
        base = "https://poolside.ai/blog/demo"
        self.assertIn("[Agent handoff](https://cdn.sanity.io/files/demo.mp4)", ft.extract_article_markdown(html, base)["markdown"])
        bad = ft.extract_article_markdown(html.replace("cdn.sanity.io", "example.test"), base)["markdown"]
        self.assertNotIn("[Agent handoff]", bad)

    def test_poolside_chart_uses_matching_accessible_and_print_values(self):
        chart = ('<section class="evals-item"><h3>Benchmark</h3><div role="figure" class="pooleval">'
                 '<button class="pooleval__col" aria-label="Model A (1B): 74.6, highlighted" data-tip="Model A (1B)">'
                 '<span data-print-value="74.6">0.0</span></button></div></section>')
        html = '<main><h1>Demo</h1><p>' + 'Authored paragraph. ' * 30 + '</p>' + chart + '</main>'
        base = "https://poolside.ai/blog/demo"
        result = ft.extract_article_markdown(html, base)["markdown"]
        self.assertIn("| Model A (1B) | 74.6 |", result)
        self.assertNotIn("0.0", result)
        self.assertNotIn("| Model A", ft.extract_article_markdown(html.replace('data-print-value="74.6"', 'data-print-value="7"'), base)["markdown"])
        self.assertNotIn("| Model A", ft.extract_article_markdown(html, "https://example.test/blog/demo")["markdown"])

    def test_poolside_footnotes_are_joined_only_by_exact_marker(self):
        html = ('<main><h1>Demo</h1><p>' + 'Authored paragraph. ' * 30 +
                '<a id="mark-abc" aria-label="view footnote" href="#abc">[<span></span>]</a></p>'
                '<footer><section><ol><li class="footnote"><a id="abc" href="#mark-abc">[1]</a>'
                '<p>Official source <a href="https://example.test/paper">paper</a></p></li>'
                '<li class="footnote"><a id="xyz" href="#mark-xyz">[2]</a><p>Unrelated note</p></li></ol></section></footer></main>')
        base = "https://poolside.ai/blog/demo"
        result = ft.extract_article_markdown(html, base)["markdown"]
        self.assertIn("[1](https://poolside.ai/blog/demo#abc)", result)
        self.assertIn("1. Official source [paper](https://example.test/paper)", result)
        self.assertNotIn("Unrelated note", result)
        bad = ft.extract_article_markdown(html.replace('href="#mark-abc"', 'href="#mark-other"'), base)["markdown"]
        self.assertNotIn("1. Official source", bad)

    def test_body_doc_empty_date_does_not_add_trailing_whitespace(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "body.md"
            fm = {"date": "", "title": "A: B"}
            ft.write_body_doc(path, fm, "Body")
            self.assertIn("\ndate:\n", path.read_text(encoding="utf-8"))
            self.assertEqual(ft.read_body_doc(path), (fm, "Body"))

    def test_framer_only_dedupes_identical_adjacent_responsive_code(self):
        def variant(code, hidden):
            return f'<div class="ssr-variant hidden-{hidden}"><div class="framer-cb"><pre>{code}</pre></div></div>'
        prefix = '<main><h1>Demo</h1><p>' + 'Authored paragraph. ' * 30 + '</p>'
        html = prefix + variant("same_code()", "a") + variant("same_code()", "b") + variant("different_code()", "c") + '<p>Second example</p>' + variant("same_code()", "d") + '</main>'
        md = ft.extract_article_markdown(html, "https://www.inceptionlabs.ai/blog/demo")["markdown"]
        self.assertEqual(md.count("same_code()"), 2)
        self.assertEqual(md.count("different_code()"), 1)
        md = ft.extract_article_markdown(html, "https://example.test/blog/demo")["markdown"]
        self.assertEqual(md.count("same_code()"), 3)

    def test_framer_video_requires_same_poster_and_embed_id(self):
        body = '<main><h1>Demo</h1><p>' + 'Authored paragraph. ' * 30 + '</p>'
        poster = '<img src="https://i.ytimg.com/vi_webp/AbCdEf12345/sddefault.webp">'
        frame = '<iframe src="https://www.youtube.com/embed/AbCdEf12345?autoplay=0"></iframe>'
        article = body + '<article>' + poster + frame + '</article></main>'
        base = "https://www.inceptionlabs.ai/blog/demo"
        link = "[Watch the original video](https://www.youtube.com/watch?v=AbCdEf12345)"
        self.assertIn(link, ft.extract_article_markdown(article, base)["markdown"])
        self.assertNotIn(link, ft.extract_article_markdown(article.replace(frame, ""), base)["markdown"])
        self.assertNotIn(link, ft.extract_article_markdown(article.replace(frame, frame.replace("AbCdEf12345", "aBcDeF54321")), base)["markdown"])
        self.assertNotIn(link, ft.extract_article_markdown(article, "https://example.test/blog/demo")["markdown"])

    def test_openai_academy_resource_cards_retain_their_own_targets(self):
        card = ('<a target="_blank" href="{href}"><div><span><h3>{title}</h3></span>'
                '<span>Detailed resource description.</span></div><div>{cta}</div>'
                '<span>(opens in a new window)</span></a>')
        first = card.format(href="https://cdn.openai.com/one.pdf", title="First", cta="Read whitepaper")
        second = card.format(href="https://webinar.openai.com/two", title="Second", cta="Watch now")
        html = '<main><article><h1>Resources</h1><p>' + 'Body content. ' * 40 + '</p>' + first + second + '</article></main>'
        result = ft.extract_article_markdown(html, "https://openai.com/academy/resources/")["markdown"]
        self.assertIn("### First\n\nDetailed resource description.\n\n[Read whitepaper](https://cdn.openai.com/one.pdf)", result)
        self.assertIn("### Second\n\nDetailed resource description.\n\n[Watch now](https://webinar.openai.com/two)", result)
        self.assertNotIn("(opens in a new window)", result)
        other = ft.extract_article_markdown(html, "https://example.test/academy/resources/")["markdown"]
        self.assertNotIn("[Read whitepaper]", other)
        nested = first.replace("Detailed resource description.", '<a href="https://example.test/independent">Independent reference</a>')
        result = ft.extract_article_markdown(html.replace(first, nested), "https://openai.com/academy/resources/")["markdown"]
        self.assertNotIn("[Read whitepaper](https://cdn.openai.com/one.pdf)", result)
        self.assertIn("Independent reference", result)

    def test_openai_deferred_examples_and_site_recommendations_are_distinct_from_prose(self):
        base = "https://openai.com/index/demo/"
        tabs = ('<div class="group col-span-full"><div class="group/component-group" data-layout="1-column-grid">'
                '<button role="tab" aria-controls="a">Option A</button><button role="tab" aria-controls="b">Option B</button>'
                '<template id="B:1"></template></div></div>')
        iframe = ('<div class="group col-span-full"><div class="group/component-group" data-layout="1-column-grid">'
                  '<figure id="play"><iframe title="Game" loading="lazy" src="https://cdn.openai.com/ctf-cdn/id/demo.html">'
                  '</iframe></figure></div></div>')
        cards = "".join(
            f'<div class="snap-start"><img data-nosnippet="true" src="https://images.ctfassets.net/test/{n}.webp">'
            f'<a aria-label="Card {n}" href="/index/card-{n}/">Recommendation {n}<time datetime="2026-12-21">Dec 21</time></a></div>'
            for n in range(2))
        footer = ('<div class="@container w-full"><div class="max-w-container mb-8 justify-between">'
                  '<div><h2>Keep reading</h2></div><a href="/news/">View all</a></div>'
                  '<div><div class="snap-x snap-mandatory overflow-x-auto">' + cards + '</div></div></div>')
        video = ('<div class="group col-span-full"><figure><div data-figure-content="true">'
                 '<div data-video-container="true"><template data-dgst=""></template></div></div></figure></div>')
        article = ('<main><article><h1>Example</h1><p>' + 'A real body paragraph. ' * 24 + '</p>'
                   '<div class="multi-column">' + video + '<div><div id="characters"><h3>Characters</h3></div></div>'
                   '<p>Article explanation</p>' + tabs + iframe
                   + '<div><div id="actual"><h3>Keep reading</h3></div></div>'
                   '<p>Author-curated prose and an <a href="/index/related/">actual reference</a>.</p>'
                   + tabs.replace('<template', '<p>Authored widget text.</p><template') + '</div>'
                   '<section data-testid="citations"></section>' + footer + '</article></main>')
        result = ft.extract_article_markdown(article, base)["markdown"]
        self.assertIn(f"[View the video on the original page]({base})", result)
        self.assertIn(f"[View the interactive example on the original page]({base}#characters)", result)
        self.assertIn(f"[View the interactive example on the original page]({base}#play)", result)
        self.assertIn("Author-curated prose", result)
        self.assertIn("Authored widget text", result)
        self.assertNotIn(f"{base}#actual", result)
        self.assertNotIn("Recommendation 0", result)
        self.assertNotIn("demo.html", result)
        research = ft.extract_article_markdown(article.replace("<h2>Keep reading</h2>", "<h2>Related research</h2>"), base)["markdown"]
        self.assertNotIn("Recommendation 0", research)
        authored_research = ft.extract_article_markdown(article.replace("<h3>Keep reading</h3>", "<h3>Related research</h3>"), base)["markdown"]
        self.assertIn("### Related research", authored_research)
        self.assertIn("Author-curated prose", authored_research)
        academy = ft.extract_article_markdown(article.replace('href="/index/card-', 'href="/academy/card-'), "https://openai.com/academy/demo/")["markdown"]
        self.assertNotIn("Recommendation 0", academy)
        self.assertIn("Author-curated prose", academy)
        variant = ft.extract_article_markdown(article.replace('class="multi-column"', 'data-toc-content=""'), base)["markdown"]
        self.assertIn(f"{base}#characters)", variant)
        # Wrong host or unrelated non-terminal cards cannot trigger deletion.
        other = ft.extract_article_markdown(article, "https://example.test/index/demo/")["markdown"]
        self.assertIn("Recommendation 0", other)
        self.assertNotIn("#characters)", other)
        ambiguous = ft.extract_article_markdown(article.replace('data-nosnippet="true"', ''), base)["markdown"]
        self.assertIn("Recommendation 0", ambiguous)
        with_prose = ft.extract_article_markdown(article.replace(cards, cards + "<p>Author conclusion.</p>"), base)["markdown"]
        self.assertIn("Author conclusion.", with_prose)
        self.assertIn("Recommendation 0", with_prose)
        customer = article.replace("<h2>Keep reading</h2>", "<h4>Related customer stories</h4>")
        result = ft.extract_article_markdown(customer, base)["markdown"]
        self.assertNotIn("Recommendation 0", result)
        self.assertIn("Author-curated prose", result)
        result = ft.extract_article_markdown(customer.replace(cards, cards + "<p>Author conclusion.</p>"), base)["markdown"]
        self.assertIn("Recommendation 0", result)
        self.assertIn("Author conclusion.", result)

    def test_openai_chinese_accordion_decodes_only_ordered_static_content(self):
        import json
        base = "https://openai.com/zh-Hans-CN/index/demo/"
        def item(heading, content, **extra):
            return {"heading": heading, "content": content, **extra}
        def para(text):
            return ["$", "p", "0", {"children": [[text]]}]
        items = [item("问题一", [para("原始答案。")]),
                 item("问题二", "$Labc", mediaItem={"videoEmbedUrl":
                          "https://player.vimeo.com/video/123?h=abc&autoplay=1"})]
        payload = "1:" + json.dumps({"accordionItems": items}, ensure_ascii=False)
        payload += "\nabc:" + json.dumps([para("第二个原始答案。")], ensure_ascii=False) + "\n"
        script = "<script>self.__next_f.push(" + json.dumps([1, payload], ensure_ascii=False) + ")</script>"
        cards = "".join(f'<div class="snap-start"><img src="https://example.test/{i}.png" data-nosnippet="true">'
                        f'<a aria-label="推荐 {i}" href="/index/other-{i}/">推荐 {i}'
                        '<time datetime="2026-12-01">2026年12月1日</time></a></div>' for i in range(3))
        footer = ('<div class="spacing"><div class="@container w-full">'
                  '<div class="max-w-container mb-8 justify-between"><h2>相关文章</h2></div>'
                  '<div><div class="snap-x snap-mandatory overflow-x-auto">' + cards + '</div></div></div></div>')
        html = ('<main><article><h1>原文</h1><p>' + "正文上下文。" * 40 + '</p>'
                '<h2>常见问题</h2><div><template id="B:0"></template></div>'
                + footer + '</article></main>' + script)
        result = ft.extract_article_markdown(html, base)["markdown"]
        self.assertIn("### 问题一", result)
        self.assertIn("第二个原始答案", result)
        self.assertIn("https://player.vimeo.com/video/123?h=abc", result)
        self.assertNotIn("autoplay", result)
        self.assertNotIn("推荐 0", result)
        self.assertNotIn("第二个原始答案", ft.extract_article_markdown(
            html.replace('id="B:0"', 'id="B:1"'), base)["markdown"])
        self.assertIn("推荐 0", ft.extract_article_markdown(
            html.replace(cards, cards + "<p>作者原文结论</p>"), base)["markdown"])

    def test_openai_static_modal_cases_and_citations_preserve_content(self):
        import json
        base = "https://openai.com/zh-Hans-CN/index/demo/"
        def case(name):
            return {"modalTitle": name, "mediaBackground": {"altText": name + " logo"},
                    "modalCopy": {"nodeType": "document", "content": [
                        {"nodeType": "paragraph", "content": [{"nodeType": "text", "value": name + "案例正文。", "marks": []}]}]},
                    "modalBodyMedia": {"videoEmbedUrl": "https://player.vimeo.com/video/123?h=abc&loop=1"}}
        payload = "1:" + json.dumps({"componentCardsWithModal": [case("甲"), case("乙")]}, ensure_ascii=False)
        script = "<script>self.__next_f.push(" + json.dumps([1, payload], ensure_ascii=False) + ")</script>"
        html = ('<main><article><h1>原文</h1><p>' + "真实正文。" * 50 + '</p>'
                '<section data-layout="1-column-grid">'
                '<div class="group relative isolate"><img alt="甲 logo" src="https://example.test/a.png"></div>'
                '<div class="group relative isolate"><img alt="乙 logo" src="https://example.test/b.png"></div>'
                '</section><section data-testid="citations">'
                '<section class="w-full"><ul><li><a href="/news/?tags=research">研究</a></li></ul></section>'
                '<div><h2>作者</h2><div>OpenAI</div></div>'
                '<div><h2>脚注</h2><p>正文脚注保留。</p></div></section>'
                '</article></main>' + script)
        output = ft.extract_article_markdown(html, base)["markdown"]
        self.assertIn("乙案例正文。", output)
        self.assertIn("https://player.vimeo.com/video/123?h=abc", output)
        self.assertNotIn("loop=1", output)
        self.assertNotIn("甲 logo", output)
        self.assertNotIn("tags=research", output)
        self.assertNotIn("## 作者", output)
        self.assertIn("正文脚注保留", output)
        wrong_logo = ft.extract_article_markdown(html.replace('alt="乙 logo"', 'alt="丙 logo"'), base)["markdown"]
        self.assertNotIn("乙案例正文。", wrong_logo)
        self.assertIn("丙 logo", wrong_logo)
        named = ft.extract_article_markdown(html.replace('<div>OpenAI</div>', '<div>具名作者</div>'), base)["markdown"]
        self.assertIn("具名作者", named)

    def test_openai_story_carousel_variants_and_static_testimonial_tabs(self):
        import json
        base = "https://openai.com/zh-Hans-CN/index/example/"
        def tab(name):
            return ["$", "div", None, {"children": [
                ["$", "p", None, {"children": name}],
                ["$", "h3", None, {"children": "学生观点 " + name}],
                ["$", "p", None, {"children": [["$", "$1", "0", {"children": [["$", "span", "0", {"children": ["实际体验。"]}]]}]]}],
                ["$", "$L174", None, {"asset": {"file": {"url": "//images.ctfassets.net/demo/" + name + ".png", "contentType": "image/png"}}, "altText": "示例图片"}]
            ]}]
        payload = '1:' + json.dumps({"tabs": [{"id":"tab-a","label":"甲", "content":"$Labc"}, {"id":"tab-b","label":"乙", "content":"$Labd"}]}, ensure_ascii=False)
        payload += "\n9:T6,示例abc:" + json.dumps(tab("A"),ensure_ascii=False) + "\nabd:" + json.dumps(tab("B"),ensure_ascii=False)
        script = "<script>self.__next_f.push(" + json.dumps([1,payload],ensure_ascii=False) + ")</script>"
        footer = ('<div class="@container w-full"><div class="col-span-full min-w-0">'
                  '<div class="max-w-container mb-8 justify-between"><h3>继续阅读</h3><a href="/stories/">查看全部</a></div>'
                  '<div><div class="snap-x snap-mandatory overflow-x-auto">'
                  '<div class="snap-start"><img data-nosnippet="true" src="https://example.test/p.png"><a aria-label="无日期" href="/index/other/">无日期</a></div>'
                  '<div class="snap-start"><div data-video-container="true"><button aria-label="播放视频"></button></div><a aria-label="录像推荐" href="/index/video/">录像推荐<time datetime="2026-12-01">日期</time></a></div>'
                  '</div></div></div></div>')
        html = ('<main><article><h1>原文</h1><p>' + "真实正文。" * 50 + '</p>'
                '<div id="student-examples"><h3>学生用例</h3></div><button id="tab-a"></button><button id="tab-b"></button><div class="flow-root min-w-0"><template id="B:0"></template></div>'
                + footer + '</article></main>' + script)
        output=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn("#### 学生观点 A",output)
        self.assertIn("#### 学生观点 B",output)
        self.assertIn("https://images.ctfassets.net/demo/A.png",output)
        self.assertNotIn("录像推荐",output)
        self.assertNotIn("无日期",output)
        uncertain=ft.extract_article_markdown(html.replace('class="flow-root min-w-0"', 'class="unrelated"'),base)["markdown"]
        self.assertNotIn("学生观点 A",uncertain)
        mismatch=ft.extract_article_markdown(html.replace('id="tab-b"','id="unrelated"'),base)["markdown"]
        self.assertNotIn("学生观点 A",mismatch)
        unrelated=ft.extract_article_markdown(html.replace('href="/stories/"','href="/other/"'),base)["markdown"]
        self.assertIn("录像推荐",unrelated)

    def test_openai_video_production_placeholder_is_clickable(self):
        import json
        payload = json.dumps({"altText": "[FPO] 发布视频——素材待定。", "videoEmbedUrl": "https://player.vimeo.com/video/123?h=x&autoplay=1"}, ensure_ascii=False)
        html = ("<main><article><h1>原文</h1><p>" + "实际正文。" * 50 + "</p>"
                '<div data-video-container="true"></div></article></main>'
                "<script>self.__next_f.push(" + json.dumps([1,payload],ensure_ascii=False) + ")</script>")
        body = ft.extract_article_markdown(html,"https://openai.com/zh-Hans-CN/index/demo/")["markdown"]
        self.assertIn("[观看原文视频 1](https://player.vimeo.com/video/123?h=x)",body)
        self.assertNotIn("[[FPO]",body)
        self.assertNotIn("autoplay",body)

    def test_openai_duplicate_callout_and_update_emphasis(self):
        box = ('<div class="toc-collision-target relative z-10 rounded-md bg-primary-4 backdrop-blur-sm">'
               '<h2>历史公告</h2><p>现有功能请参阅</p><a href="https://example.test/current">当前功能</a></div>')
        html = ('<main><article><h1>文章标题</h1><p>' + "文章内容。" * 50 + '</p>'
                + box + box + box.replace('/current','/different') +
                '<p><b><i>2026 年 9 月 1 日更新：</i></b><i>官方更新内容</i>'
                '<a href="https://example.test/update"><i>原文</i></a><i>。 </i></p>'
                '<p>这是一段<b><b>实际加粗文字</b></b><b>。</b></p></article></main>')
        out = ft.extract_article_markdown(html,"https://openai.com/zh-Hans-CN/index/demo/")["markdown"]
        self.assertEqual(out.count("## 历史公告"),2)
        self.assertIn("https://example.test/different",out)
        self.assertIn("**2026 年 9 月 1 日更新：**",out)
        self.assertIn("[原文](https://example.test/update)",out)
        self.assertIn("**实际加粗文字。**",out)
        self.assertNotIn("****",out)

    def test_openai_signals_chart_uses_exact_monthly_source_values(self):
        import json
        spec={"title":{"text":"官方月度图表"},"data":{"values":[
            {"month":"2026-01-01","share_of_messages":0.12345,"group":"a"},
            {"month":"2026-01-01","share_of_messages":0.87655,"group":"b"},
            {"month":"2026-02-01","share_of_messages":0.3,"group":"a"},
            {"month":"2026-02-01","share_of_messages":0.7,"group":"b"}]}}
        data={"vegaLiteSpec":spec,"dotcomConfig":{"filters":[{"options":[{"value":"a","label":"甲"},{"value":"b","label":"乙"}]}]}}
        payload="1:"+json.dumps({"id":"real","reactComponent":"VegaChart","data":data},ensure_ascii=False)
        script="<script>self.__next_f.push("+json.dumps([1,payload],ensure_ascii=False)+")</script>"
        html=('<main><article><h1>原文</h1><p>'+"内容。"*50+'</p><figure><div id="chart-real"></div></figure>'
              '<pre><span class="text-end text-primary-44 select-none">1\n2</span><code>line a\nline b</code></pre></article></main>'+script)
        base="https://openai.com/zh-Hans-CN/signals/research/demo/"
        body=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn("| 月份 | 甲 | 乙 |",body)
        self.assertIn("| 2026-01 | 12.345 | 87.655 |",body)
        self.assertIn(base+"#chart-real",body)
        self.assertIn("line a\nline b",body)
        self.assertNotIn("1\n2line a",body)
        wrong=ft.extract_article_markdown(html.replace('id="chart-real"','id="chart-other"'),base)["markdown"]
        self.assertNotIn("| 2026-01 |",wrong)

    def test_openai_static_conversation_omits_hidden_metadata(self):
        import json
        def turn(variant, text):
            return {"variant":variant,"body":[["$", "p", "0", {"children":[[text],False]}]], "context":"hidden context"}
        tabs=[{"id":"a","label":"对话","content":["$", "$L12", None, {
            "messages":[turn("input","实际问题"),turn("response","实际答案")],
            "cotSidebarMessages":["hidden reasoning"],"animated":True}]},
              {"id":"b","label":"交互","content":["$", "$L13", None, {"reactComponent":"Unknown","data":{"private":"not displayed"}}]}]
        payload="1:"+json.dumps({"tabs":tabs},ensure_ascii=False)
        # Two independently bound groups: one static and one unrenderable.
        payload="1:"+json.dumps({"tabs":[tabs[0],dict(tabs[0],id="c",label="第二个对话")]},ensure_ascii=False)+"\n2:"+json.dumps({"tabs":[tabs[1],dict(tabs[1],id="d",label="另一个交互")]},ensure_ascii=False)
        script="<script>self.__next_f.push("+json.dumps([1,payload],ensure_ascii=False)+")</script>"
        html=('<main><article><h1>真实文章</h1><p>'+"正文。"*50+'</p><div id="examples"><h2>对话示例</h2></div>'
              '<section><button id="a"></button><button id="c"></button><div class="flow-root min-w-0"><template id="B:0"></template></div></section>'
              '<div id="interactive"><h2>交互示例</h2></div><section><button id="b"></button><button id="d"></button><div class="flow-root min-w-0"><template id="B:1"></template></div></section></article></main>'+script)
        base="https://openai.com/zh-Hans-CN/index/demo/"
        body=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn("**用户**",body)
        self.assertIn("实际答案",body)
        self.assertNotIn("hidden reasoning",body)
        self.assertNotIn("hidden context",body)
        self.assertNotIn("not displayed",body)
        self.assertIn("在原文中查看交互示例",body)
        self.assertIn(base+"#interactive",body)

    def test_openai_unrenderable_versioned_chart_links_to_its_unique_container(self):
        import json
        tabs=[{"id":"metric-versions:"+version+":tab","label":label,
               "content":["$","$L13",None,{"reactComponent":"Unknown","data":{"layout":"not data"}}]}
              for version,label in (("updated","Update"),("original","Original"))]
        script="<script>self.__next_f.push("+json.dumps([1,"1:"+json.dumps({"tabs":tabs})])+")</script>"
        html=('<main><article><h1>Example</h1><p>'+"Real context. "*40+'</p>'
              '<div id="section"><h2>Research metrics</h2></div>'
              '<div id="metric-versions"><button id="metric-versions:updated:tab"></button>'
              '<button id="metric-versions:original:tab"></button>'
              '<div class="flow-root min-w-0"><template id="B:0"></template></div></div>'
              '</article></main>'+script)
        base="https://openai.com/index/example/"
        out=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn(base+"#metric-versions",out)
        wrong=html.replace('id="metric-versions"','id="other"')
        self.assertNotIn(base+"#other",ft.extract_article_markdown(wrong,base)["markdown"])
        duplicate=html.replace('</article>','<div id="metric-versions"></div></article>')
        self.assertNotIn(base+"#metric-versions",ft.extract_article_markdown(duplicate,base)["markdown"])

    def test_openai_tab_link_resolves_exact_long_flight_text_not_reference(self):
        import json
        url = "https://chatgpt.com/?q=Example%20prompt(test)"
        def render(target):
            content = ["$", "$L4", None, {"variant":"inline", "href":target, "children":"Original prompt"}]
            tabs = {"tabs":[{"id":"a","label":"A","content":content},{"id":"b","label":"B","content":["$","p",None,{"children":"Other tab"}]}]}
            payload = "1:" + json.dumps(tabs) + "\n2:T" + format(len(url.encode("utf8")), "x") + "," + url
            script = "<script>self.__next_f.push(" + json.dumps([1,payload]) + ")</script>"
            html = ('<article><h1>Example</h1><p>' + "Article content. " * 35 + '</p>'
                    '<section><button id="a"></button><button id="b"></button><div class="flow-root min-w-0"><template id="B:0"></template></div></section></article>' + script)
            return ft.extract_article_markdown(html,"https://openai.com/index/example/")["markdown"]
        self.assertIn("[Original prompt](" + url.replace("(", "%28").replace(")", "%29") + ")", render("$2"))
        self.assertNotIn("/$2", render("$2"))
        self.assertNotIn("/$9", render("$9"))
        self.assertNotIn("javascript:", render("javascript:alert(1)"))

    def test_openai_tab_groups_bind_to_dom_even_if_flight_order_differs(self):
        import json
        def tab(identity, label):
            return {"id":identity,"label":label,"content":["$","p",None,{"children":label+" 内容"}]}
        first={"tabs":[tab("a","甲"),tab("b","乙")]}
        second={"tabs":[tab("c","丙"),tab("d","丁")]}
        payload="1:"+json.dumps(second,ensure_ascii=False)+"\n2:"+json.dumps(first,ensure_ascii=False)
        script="<script>self.__next_f.push("+json.dumps([1,payload],ensure_ascii=False)+")</script>"
        html=('<main><article><h1>原文</h1><p>'+"正文。"*50+'</p>'
              '<section><button id="a"></button><button id="b"></button><div class="flow-root min-w-0"><template id="B:0"></template></div></section>'
              '<section><button id="c"></button><button id="d"></button><div class="flow-root min-w-0"><template id="B:1"></template></div></section>'
              '</article></main>'+script)
        body=ft.extract_article_markdown(html,"https://openai.com/zh-Hans-CN/index/example/")["markdown"]
        self.assertLess(body.index("甲 内容"),body.index("丙 内容"))

    def test_openai_audio_sample_and_unavailable_chart_are_accessible(self):
        audio="https://assets.ctfassets.net/kftzwdyauwt9/demo/sample.mp3"
        html=('<main><article><h1>原文</h1><p>'+"正文。"*50+'</p>'
              '<div class="col-span-full max-w-none"><div class="flex flex-col"><p>示例音色</p></div><audio><source src="'+audio+'"></audio></div>'
              '<div class="max-w-container aspect-16/9"><div><h2 class="text-chart-title" aria-label="图表: 实际图表">实际图表</h2>'
              '<h3 class="text-caption ms-1">A</h3><h3 class="text-caption ms-1">B</h3></div><div></div></div></article></main>')
        base="https://openai.com/zh-Hans-CN/index/example/"
        body=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn("[播放原文音频]("+audio+")",body)
        self.assertIn("实际图表",body)
        self.assertIn("[查看原文交互图表]("+base+")",body)
        self.assertNotIn("### A",body)
        self.assertNotIn("evil.test",ft.extract_article_markdown(html.replace("assets.ctfassets.net","evil.test"),base)["markdown"])

    def test_openai_comparison_retains_model_headline_and_author_caption(self):
        def textnode(text):
            return ["$","p",None,{"children":text}]
        conv={"headline":"Model A","messages":[{"variant":"response","body":[textnode("模型示例")]}],
              "caption":textnode("作者说明：此答案是反例。"),"cotSidebarMessages":["hidden reasoning"]}
        def tab(identity, model):
            return {"id":identity,"label":identity,"content":["$","$L12",None,{"conversations":[dict(conv,headline=model)]}]}
        payload="1:"+json.dumps({"tabs":[tab("a","Model A"),tab("b","Model B")]},ensure_ascii=False)
        script="<script>self.__next_f.push("+json.dumps([1,payload],ensure_ascii=False)+")</script>"
        html=('<main><article><h1>原文</h1><p>'+"正文。"*50+'</p><section>'
              '<button id="a"></button><button id="b"></button><div class="flow-root min-w-0"><template id="B:0"></template></div></section></article></main>'+script)
        b=ft.extract_article_markdown(html,"https://openai.com/zh-Hans-CN/index/demo/")["markdown"]
        self.assertIn("**Model A**",b)
        self.assertIn("**Model B**",b)
        self.assertIn("作者说明：此答案是反例。",b)
        self.assertNotIn("hidden reasoning",b)

    def test_openai_tab_media_encodes_unicode_cdn_filename(self):
        src="https://images.ctfassets.net/demo/图â.png"
        def tab(ident):
            return {"id":ident,"label":ident,"content":["$","$L12",None,{"src":src,"alt":"图片"}]}
        payload="1:"+json.dumps({"tabs":[tab("a"),tab("b")]},ensure_ascii=False)
        script="<script>self.__next_f.push("+json.dumps([1,payload],ensure_ascii=False)+")</script>"
        html=('<main><article><h1>原文</h1><p>'+"正文。"*50+'</p><section>'
              '<button id="a"></button><button id="b"></button><div class="flow-root min-w-0"><template id="B:0"></template></div></section></article></main>'+script)
        body=ft.extract_article_markdown(html,"https://openai.com/zh-Hans-CN/index/demo/")["markdown"]
        self.assertIn("https://images.ctfassets.net/demo/%E5%9B%BE%C3%A2.png",body)
        self.assertNotIn(src,body)

    def test_openai_single_primary_youtube_is_not_confused_with_related_video_thumbnail(self):
        payload=json.dumps({"altText":"原文视频","videoEmbedUrl":"https://www.youtube.com/embed/NS220dAaRMo?autoplay=1"},ensure_ascii=False)
        script="<script>self.__next_f.push("+json.dumps([1,payload],ensure_ascii=False)+")</script>"
        html=('<main><article><h1>原文</h1><p>'+"正文。"*50+'</p>'
              '<div class="max-w-container-desktop relative min-h-0 w-full"><div data-video-container="true"></div></div>'
              '<div class="max-w-container-desktop relative min-h-0 w-full overflow-hidden"><div data-video-container="true"></div></div>'
              '</article></main>'+script)
        base="https://openai.com/zh-Hans-CN/index/demo/"
        body=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn("https://www.youtube.com/watch?v=NS220dAaRMo",body)
        self.assertNotIn("autoplay",body)

    def test_cookie_preference_shell_is_not_article_content(self):
        cookie='<h2>隐私偏好中心</h2><p>'+"隐私说明。"*60+'</p><h3>绝对必要的 Cookie</h3><h3>定向 Cookie</h3><h3>功能 Cookie</h3>'
        result=ft.extract_article_markdown("<main>"+cookie+"</main>","https://x.ai/news/abc")
        self.assertEqual(result["reason"],"blocked")
        genuine="<main><article><h1>关于浏览器隐私的正式说明</h1><p>"+"正式正文。"*60+"</p>"+cookie+"</article></main>"
        self.assertEqual(ft.extract_article_markdown(genuine,"https://x.ai/news/abc")["reason"],"")

    def test_spacexsi_short_official_update_excludes_recommendations(self):
        html=('<html><head><title>xAI joins SpaceX</title><script type="application/ld+json">{"@type":"NewsArticle","headline":"xAI joins SpaceX","url":"https://spacexsi.com/news/xai-joins-spacex","datePublished":"2026-02-02T00:00:00Z"}</script></head>'
              '<main><section><p>SpaceX announced today that it has acquired xAI.</p><p>Read the full update <a href="https://spacex.com/updates#xai-joins-spacex">here</a>.</p>'
              '<section aria-labelledby="article-more-title" class="print:hidden"><h2>Keep reading.</h2><p>'+"Recommendation text. "*30+
              '</p></section></section></main></html>')
        r=ft.extract_article_markdown(html,"https://spacexsi.com/news/xai-joins-spacex")
        self.assertEqual(r["reason"],"")
        self.assertIn("https://spacex.com/updates#xai-joins-spacex",r["markdown"])
        self.assertNotIn("Recommendation text",r["markdown"])

    def test_japanese_kanji_and_kana_are_not_chinese_native(self):
        japanese="日本文化を真に理解する人工知能を構築するためには高品質で多様な訓練データが必要です。" * 3
        chinese="这是一篇讨论训练数据和日本文化的中文文章。"*10+"日文名称：ソブリン AI。"
        self.assertEqual(ft.detect_source_lang(japanese),"en")
        self.assertEqual(ft.detect_source_lang(chinese),"zh")

    def test_translation_coverage_excludes_only_exact_numbered_bibliography(self):
        citation = '1. Radford, Alec, et al. (2019). Language models are unsupervised multitask learners. Research report.'
        copied = '2. This unrelated paragraph contains a number from 2019, but it is not an author citation.'
        en = '## References\n\n' + citation + '\n' + copied + '\n\n## Discussion\n\n' + citation
        zh = '## 参考文献\n\n' + citation + '\n' + copied + '\n\n## 讨论\n\n' + citation
        a, b = ft._qc_shared_bibliography_prose(en, zh)
        self.assertEqual(a.count(citation), 1)
        self.assertEqual(b.count(citation), 1)
        self.assertIn(copied, a)
        self.assertIn(copied, b)
        changed = zh.replace('(2019)', '(2020)', 1)
        self.assertEqual(ft._qc_shared_bibliography_prose(en, changed), (en, changed))

    def test_translation_coverage_excludes_only_matching_author_lists(self):
        en="English abstract\n\n## Authors\n\nChristopher Berner, Greg Brockman"
        zh="中文摘要\n\n## 作者\n\nChristopher Berner、Greg Brockman"
        self.assertEqual(tuple(v.strip() for v in ft._qc_shared_author_prose(en,zh)),("English abstract","中文摘要"))
        incomplete=zh.replace("、Greg Brockman","")
        self.assertEqual(ft._qc_shared_author_prose(en,incomplete),(en,incomplete))

    def test_openai_explicit_author_list_preserves_individual_entries(self):
        html=('<article><p>'+"Article context. "*35+'</p>'
              '<div data-testid="author-list"><h2>Authors</h2><p><span>Alice (Lab One)</span><span>Bob (Lab Two)</span></p></div>'
              '<div data-testid="author-list"><h2>Coauthors</h2><p><a href="mailto:a@example.org">Alice</a><span> (Lab One)</span>'
              '<a href="mailto:b@example.org">Bob</a><span> (Lab Two)</span></p></div>'
              '<p><span>Other (normal)</span><span>prose (normal)</span></p></article>')
        out=ft.extract_article_markdown(html,"https://openai.com/index/example/")["markdown"]
        self.assertIn("- Alice (Lab One)\n- Bob (Lab Two)",out)
        self.assertIn("- [Alice](mailto:a@example.org) (Lab One)",out)
        self.assertIn("- [Bob](mailto:b@example.org) (Lab Two)",out)
        self.assertIn("Other (normal)prose (normal)",out)

    def test_openai_legacy_comparison_chart_restores_original_rows_only_with_matching_components(self):
        import json
        spinner = '<div role="status" class="max-w-container animate-pulse"><span>Loading...</span></div>'
        records = [{"__typename":"componentLegacySnippet","id":"a","type":{"vueComponent":"Unsupported"},"data":None},
                   {"__typename":"componentLegacySnippet","id":"b","type":{"vueComponent":"ComparisonBarChart"},
                    "data":{"title":"Benchmark","data":[{"label":"<code>model-a</code>","value":0.95},
                    {"label":"Previous (<a href='https://arxiv.org/abs/1234.5678' target='_blank'>Paper</a>)","value":0.73}]}}]
        def render(count):
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(records)]) + ")</script>"
            html = '<article><p>' + "Article context. " * 35 + '</p>' + spinner * count + '</article>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        result = render(2)
        self.assertIn("#### Benchmark",result)
        self.assertIn("| `model-a` | 0.95 |",result)
        self.assertIn("[Paper](https://arxiv.org/abs/1234.5678)",result)
        self.assertIn("View this component on the original page",result)
        self.assertNotIn("| `model-a`",render(3))
        records[1]["data"]["data"][0]["label"] = "<script>alert(1)</script>"
        self.assertNotIn("0.95",render(2))

    def test_openai_formal_math_proofs_require_complete_matching_cards(self):
        import json
        spinner = '<div role="status" class="max-w-container animate-pulse"><span>Loading...</span></div>'
        formal = '<pre><code class="nohighlight"><span class="keyword">theorem</span> test : 1 &lt; 2 :=\nbegin\n  trivial,\nend\n</code></pre>'
        cards = [{"__typename": "componentLegacySnippet", "id": "card-1",
                  "type": {"vueComponent": "FormalMathProblemCard"},
                  "data": [{"id": 1, "note": "Example source", "prompt": "Prove $$1 < 2$$.",
                            "formal": "$3", "informal": "We have $$1 < 2$$."}]}]
        def render(count, code=formal):
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(cards) + "\n3:" + json.dumps(code)]) + ")</script>"
            html = '<main><article><h1>Example</h1><p>' + "Article content. " * 35 + '</p>' + spinner * count + '</article></main>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/example/")["markdown"]
        result = render(1)
        self.assertIn("#### Problem 1", result)
        self.assertIn("Prove $1 < 2$.", result)
        self.assertIn("theorem test : 1 < 2 :=\nbegin\n  trivial,", result)
        self.assertIn("We have $1 < 2$.", result)
        self.assertNotIn("theorem test", render(2))
        self.assertNotIn("theorem test", render(1, formal.replace("</pre>", "<script>bad</script></pre>")))
        cards[0]["data"][0]["id"] = 2
        self.assertNotIn("theorem test", render(1))

    def test_qc_image_targets_require_valid_reader_labels(self):
        url = "https://example.test/figure.png"
        en = "![Original](" + url + ")"
        bad = "![网站 wapa[.]pe](" + url + ")"
        good = r"![网站 wapa\[.\]pe](" + url + ")"
        self.assertEqual(ft._qc_image_targets(en), ft._qc_image_targets(good))
        self.assertEqual(sum((ft._qc_image_targets(en) - ft._qc_image_targets(bad)).values()), 1)
        self.assertFalse(ft._qc_image_targets("~~~md\n" + en + "\n~~~"))
        self.assertEqual(ft._qc_image_targets("[Figure](" + url + ")"), {})

    def test_qc_numeric_tables_excludes_only_identical_data_not_headers_or_prose(self):
        en = "English prose.\n\n| Model | Score | Cost |\n| --- | --- | --- |\n| GPT-6 Astra | 0.9 | 2.4 |\n| GPT-6 Sol | 0.8 | 1.3 |"
        zh = "中文正文。\n\n| 模型 | 分数 | 成本 |\n| --- | --- | --- |\n| GPT-6 Astra | 0.9 | 2.4 |\n| GPT-6 Sol | 0.8 | 1.3 |"
        a, b = ft._qc_shared_numeric_table_prose(en, zh)
        self.assertIn("| Model | Score | Cost |", a)
        self.assertIn("| 模型 | 分数 | 成本 |", b)
        self.assertNotIn("GPT-6 Astra", a)
        self.assertNotIn("GPT-6 Sol", b)
        changed = zh.replace("0.8", "0.7")
        self.assertEqual(ft._qc_shared_numeric_table_prose(en, changed), (en, changed))
        paragraph = en.replace("GPT-6 Astra", "This is a full sentence describing the result")
        self.assertEqual(ft._qc_shared_numeric_table_prose(paragraph, paragraph), (paragraph, paragraph))

    def test_openai_academy_exact_prompt_carousel_retains_each_example_once(self):
        from urllib.parse import urlencode
        def card(title, prompt):
            href="https://chatgpt.com/?"+urlencode({"prompt":prompt})
            return ('<div class="mx-1 flex items-start transition-opacity"><a class="group/prompt-card" href="'+href+'" '
                    'aria-label="Send prompt (opens in a new window)"><div><p class="font-semibold text-pretty">'+title+'</p>'
                    '<p class="whitespace-pre-line">'+prompt+'</p></div></a></div>')
        def group(second):
            return '<div class="flex w-max shrink-0 transition-opacity">'+card("First", "First prompt")+card("Second", second)+'</div>'
        def render(second):
            html='<main><article><h1>Example</h1><p>'+"Real article prose. "*35+'</p><div class="flex w-max will-change-transform">'+group("Second prompt")+group(second)+'</div></article></main>'
            return ft.extract_article_markdown(html,"https://openai.com/academy/example/")["markdown"]
        same=render("Second prompt")
        self.assertEqual(same.count("First prompt"),1)
        self.assertEqual(same.count("Second prompt"),1)
        self.assertIn("### First",same)
        distinct=render("Different prompt")
        self.assertIn("Different prompt",distinct)
        self.assertIn("Second prompt",distinct)
        self.assertNotIn("## Example prompts",distinct)

    def test_openai_waveform_placeholders_do_not_block_real_video_links(self):
        import json
        url="https://player.vimeo.com/video/123456789?h=abc123"
        data={"altText":"Product demo", "videoEmbedUrl":url}
        script="<script>self.__next_f.push("+json.dumps([1,"1:"+json.dumps(data)])+")</script>"
        shape=('<article class="min-w-0 pt-6"><div class="h-4 w-24 rounded-sm bg-primary-12"></div>'
               '<span class="w-0.75 rounded-full bg-primary-12" style="height:17px"></span>'
               '<span class="w-0.75 rounded-full bg-primary-12" style="height:21px"></span></article>')
        html=('<main><article><h1>Example</h1><p>'+"Real article prose. "*35+'</p>'
              '<div data-video-container="true"></div>'+shape+shape+'</article></main>'+script)
        base="https://openai.com/index/example/"
        self.assertIn(url,ft.extract_article_markdown(html,base)["markdown"])
        nonempty=html.replace(shape,shape.replace('</article>','<p>Actual independent article text.</p></article>'),1)
        self.assertNotIn(url,ft.extract_article_markdown(nonempty,base)["markdown"])
        image=html.replace(shape,shape.replace('</article>','<img src="https://example.test/image.png" alt="An authored image"></article>'),1)
        self.assertNotIn(url,ft.extract_article_markdown(image,base)["markdown"])

    def test_openai_video_label_with_empty_mobile_asset(self):
        import json
        record = {"altText": "Partnership demonstration", "assetMobile": None,
                  "videoEmbedUrl": "https://player.vimeo.com/video/123456?h=abc"}
        player = '<div data-video-container="true"><template data-dgst="error"></template></div>'
        def render(count):
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(record)]) + ")</script>"
            html = '<article><p>' + "Real article prose. " * 35 + '</p>' + player * count + '</article>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        self.assertIn("[Partnership demonstration](https://player.vimeo.com/video/123456?h=abc)", render(1))
        self.assertNotIn("https://player.vimeo.com/video/123456", render(2))
        record["assetMobile"] = {"url": "https://example.org/unrelated"}
        self.assertNotIn("https://player.vimeo.com/video/123456", render(1))

    def test_openai_contentful_video_asset_requires_visible_matching_player(self):
        import json
        raw = "//videos.ctfassets.net/kftzwdyauwt9/asset/hash/example.mp4"
        rec = {"__typename": "mediaItem", "id": "v", "isVisible": True,
               "asset": {"file": {"url": raw, "contentType": "video/mp4"}},
               "altText": "Source demonstration"}
        player = '<div data-video-container="true"><button aria-label="Play video"></button></div>'
        def render(count):
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps([rec])]) + ")</script>"
            html = '<main><article><h1>Example</h1><p>' + "Real article prose. " * 35 + '</p>' + player * count + '</article></main>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        self.assertIn("[Source demonstration](https:" + raw + ")", render(1))
        self.assertNotIn(raw, render(2))
        rec["asset"]["file"]["contentType"] = "audio/mp4"
        self.assertNotIn(raw, render(1))
        rec["asset"]["file"]["contentType"] = "video/mp4"
        rec["asset"]["file"]["url"] = "//example.org/clip.mp4"
        self.assertNotIn("example.org/clip.mp4", render(1))

    def test_openai_contentful_video_posters_match_real_players_without_visibility_flag(self):
        import json
        poster = "//images.ctfassets.net/kftzwdyauwt9/asset/hash/preview.png"
        video = "//videos.ctfassets.net/kftzwdyauwt9/asset/hash/example.mp4"
        rec = {"__typename": "mediaItem", "id": "one",
               "posterImage": {"file": {"url": poster, "contentType": "image/png"}},
               "asset": {"file": {"url": video, "contentType": "video/mp4"}}}
        player = ('<div data-video-container="true"><img alt="Preview" src="https:'
                  + poster + '?w=3840&amp;q=90"><button aria-label="Play video"></button><p>00:00</p></div>')
        def render(markup):
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps([rec])]) + ")</script>"
            html = '<main><article><h1>Example</h1><p>' + "Real article prose. " * 35 + '</p>' + markup + '</article></main>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        out = render(player)
        self.assertIn("[View original video](https:" + video + ")", out)
        self.assertIn("![Preview](https:" + poster, out)
        self.assertNotIn("00:00", out)
        self.assertNotIn(video, render(player.replace("preview.png", "other.png")))
        self.assertNotIn(video, render(player + player))
        self.assertNotIn(video, render(player.replace("00:00", "Author prose")))
        rec["isVisible"] = False
        self.assertNotIn(video, render(player))

    def test_openai_visible_unlabeled_videos_require_matching_article_players(self):
        import json
        urls = ["https://player.vimeo.com/video/123456?h=abc", "https://player.vimeo.com/video/456789?h=def"]
        records = [{"__typename": "mediaItem", "id": "a", "isVisible": True, "videoEmbedUrl": urls[0]},
                   {"__typename": "mediaItem", "id": "b", "isVisible": True, "altText": "Second video", "videoEmbedUrl": urls[1]}]
        player = '<div data-video-container="true"><template data-dgst="error"></template></div>'
        def render(count):
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(records)]) + ")</script>"
            html = '<main><article><h1>Example</h1><p>' + "Real article prose. " * 35 + '</p>' + player * count + '</article></main>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        out = render(2)
        self.assertIn("[View original video 1](" + urls[0] + ")", out)
        self.assertIn("[Second video](" + urls[1] + ")", out)
        self.assertNotIn(urls[0], render(3))
        records[0]["isVisible"] = False
        self.assertNotIn(urls[0], render(2))

    def test_openai_legacy_spinner_and_flex_code_numbers_are_not_content(self):
        html=('<main><article><h1>Example</h1><p>'+"Real article prose. "*35+'</p>'
              '<div id="projects"><h2>Final projects</h2></div>'
              '<div role="status" class="max-w-container animate-pulse"><span>Loading...</span></div>'
              '<pre class="flex flex-col pe-5"><div class="flex flex-row gap-4">'
              '<span class="ms-5 min-w-5 text-end text-primary-44">1</span><div class="flex-1">$ python demo.py</div></div>'
              '<div class="flex flex-row gap-4"><span class="ms-5 min-w-5 text-end text-primary-44">2</span>'
              '<div class="flex-1">$ echo ok</div></div></pre></article></main>')
        base="https://openai.com/index/test/"
        b=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn(base+"#projects",b)
        self.assertNotIn("Loading...",b)
        self.assertIn("$ python demo.py\n$ echo ok",b)
        self.assertNotIn("1$ python",b)

    def test_openai_code_comparison_preserves_lines_and_omits_highlight_label(self):
        example = ('<div class="code-block word-break text-code-snippet">'
                   '<pre>import os </pre><br/><pre>def example():</pre>'
                   '<pre class="highlight rounded-none" aria-label="Highlighted portion of the function">'
                   '<span class="sr-only">Highlighted:</span>    return 1</pre></div>')
        other = '<div class="code-block"><pre>first</pre><pre>second</pre></div>'
        html = ('<main><article><h1>Example</h1><p>' + "Real article prose. " * 35
                + '</p>' + example + other + '</article></main>')
        body = ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        self.assertIn("import os \n\ndef example():\n    return 1", body)
        self.assertNotIn("Highlighted:", body)
        self.assertEqual(len(ft._qc_code_blocks(body)), 3)
        changed = example.replace('aria-label="Highlighted portion of the function"', 'aria-label="Other label"')
        body = ft.extract_article_markdown(html.replace(example, changed), "https://openai.com/index/test/")["markdown"]
        self.assertNotIn("import os \n\ndef example():", body)

    def test_openai_code_tab_copy_control_does_not_duplicate_authored_code(self):
        import json
        def tab(identity, source, copied):
            def el(tag, props): return ["$", tag, None, props]
            header = el("div", {"className": "relative z-1 flex justify-between p-5", "children": [
                el("h4", {"children": "Bash"}), el("$L144", {"code": copied})]})
            snippet = el("$L145", {"code": source, "language": "bash", "className": "pt-2"})
            return {"id": identity, "label": identity, "content": el("div", {
                "className": "flex flex-col overflow-hidden rounded-md bg-tertiary-100", "children": [header, snippet]})}
        def render(copied):
            repeated = tab("repeat", "echo ok", "echo ok")
            header, snippet = repeated["content"][3]["children"]
            copy = header[3]["children"][1]
            header[3]["children"][1] = "$L12"
            repeated["content"][3]["children"][1] = "$L13"
            payload = ("12:" + json.dumps(copy) + "\n13:" + json.dumps(snippet) + "\n1:"
                       + json.dumps({"tabs": [tab("request", "echo ok", copied), repeated]}))
            script = "<script>self.__next_f.push(" + json.dumps([1,payload]) + ")</script>"
            html = ('<main><article><h1>Example</h1><p>' + "Real article prose. "*35 + '</p><section>'
                    '<button id="request"></button><button id="repeat"></button>'
                    '<div class="flow-root min-w-0"><template id="B:0"></template></div></section></article></main>' + script)
            return ft.extract_article_markdown(html, "https://openai.com/index/example/")["markdown"]
        valid = render("echo ok")
        self.assertEqual(len(ft._qc_code_blocks(valid)), 2)  # distinct tabs remain
        self.assertEqual(valid.count("echo ok"), 2)
        different = render("echo other")
        self.assertEqual(len(ft._qc_code_blocks(different)), 3)
        self.assertIn("echo other", different)

    def test_openai_video_clock_is_not_article_prose(self):
        html = ('<article><h1>Example</h1><p>' + "Article context. "*30 + '</p>'
                '<div data-video-container="true"><img src="/poster.png" alt="Poster">'
                '<p class="cursor-default tabular-nums select-none">00:00</p></div>'
                '<p>At 00:00 the experiment begins.</p></article>')
        result = ft.extract_article_markdown(html, "https://openai.com/index/example/")["markdown"]
        self.assertEqual(result.count("00:00"), 1)
        self.assertIn("At 00:00 the experiment begins.", result)
        self.assertIn("![Poster]", result)

    def test_openai_interactive_replay_retains_authored_copy_not_controls(self):
        html = ('<main><article><h1>Example</h1><p>' + "Article context. "*30 + '</p>'
                '<div id="visual"><h2>Visual intelligence</h2></div>'
                '<figure aria-label="Replay title" aria-describedby="desc"><h3>Replay title</h3>'
                '<p>Authored explanation of the replay.</p><input type="range" aria-label="Point playback position">'
                '<button aria-label="Replay ball at 1.2s"></button><button aria-label="Replay bounce at 3s"></button>'
                '<div>Audio timeline</div><div>Jump to</div><figcaption id="desc"></figcaption></figure>'
                '<p>Genuine article footer.</p></article></main>')
        base = "https://openai.com/index/example/"
        md = ft.extract_article_markdown(html, base)["markdown"]
        self.assertIn("Authored explanation of the replay.", md)
        self.assertIn(base+"#visual", md)
        self.assertNotIn("Audio timeline", md)
        self.assertNotIn("Jump to", md)
        direct_heading = html.replace('<div id="visual"><h2>Visual intelligence</h2></div>', '<h2 id="visual">Visual intelligence</h2>')
        self.assertIn(base+"#visual", ft.extract_article_markdown(direct_heading, base)["markdown"])
        unrelated = html.replace('Point playback position', 'Amount')
        self.assertIn("Audio timeline", ft.extract_article_markdown(unrelated, base)["markdown"])

    def test_openai_code_tab_resolves_distinct_flight_text_refs_before_dedup(self):
        import json
        def el(tag, props): return ["$", tag, None, props]
        code = 'print("你好")\nprint(42)'
        def render(copy_ref, snippet_ref):
            card = el("div", {"className": "flex overflow-hidden rounded-md bg-tertiary-100", "children": [
                el("div", {"className": "relative flex justify-between p-5", "children": [
                    el("h4", {"children": "Python"}), el("$L21", {"code": copy_ref})]}),
                el("$L22", {"code": snippet_ref, "language": "python"})]})
            tabs = {"tabs": [{"id":"a", "label":"Request", "content":card},
                            {"id":"b", "label":"Output", "content":el("p", {"children":"Example output"})}]}
            text_row = lambda key, value: key + ":T" + format(len(value.encode("utf8")),"x") + "," + value
            payload = "1:" + json.dumps(tabs) + "\n" + text_row("2", code) + text_row("3", code) + text_row("4", "print(0)")
            script = "<script>self.__next_f.push(" + json.dumps([1,payload]) + ")</script>"
            html = ('<article><h1>Example</h1><p>' + "Real context. "*35 + '</p><section>'
                    '<button id="a"></button><button id="b"></button>'
                    '<div class="flow-root min-w-0"><template id="B:0"></template></div></section></article>' + script)
            return ft.extract_article_markdown(html,"https://openai.com/index/example/")["markdown"]
        valid = render("$2", "$3")
        self.assertEqual(valid.count(code), 1)
        self.assertEqual(len(ft._qc_code_blocks(valid)), 1)
        self.assertNotIn("$2", valid)
        self.assertNotIn("$3", valid)
        self.assertIn("print(0)", render("$4", "$3"))
        self.assertNotIn("$9", render("$2", "$9"))

    def test_openai_pdf_tab_preserves_original_public_document(self):
        import json
        pdf="https://cdn.openai.com/example/report.pdf"
        def tab(identity, url):
            return {"id":identity,"label":identity,"content":["$","$L12",None,
                    {"reactComponent":"PDFEmbed","data":{"sourceUrl":url},"media":[{"altText":"报告封面"}]}]}
        payload="1:"+json.dumps({"tabs":[tab("a",pdf),tab("b",pdf)]},ensure_ascii=False)
        script="<script>self.__next_f.push("+json.dumps([1,payload],ensure_ascii=False)+")</script>"
        html=('<main><article><h1>原文</h1><p>'+"正文。"*50+'</p><section>'
              '<button id="a"></button><button id="b"></button><div class="flow-root min-w-0"><template id="B:0"></template></div></section></article></main>'+script)
        base="https://openai.com/zh-Hans-CN/index/example/"
        body=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn("[查看原文 PDF]("+pdf+")",body)
        self.assertIn("报告封面",body)
        self.assertNotIn("https://evil.test/report.pdf",
                         ft.extract_article_markdown(html.replace(pdf,"https://evil.test/report.pdf"),base)["markdown"])

    def test_unicode_image_path_is_percent_encoded_without_guessing_filename(self):
        html=('<main><article><h1>Example</h1><p>'+"Real article context. "*30+'</p>'
              '<img src="https://images.ctfassets.net/demo/â__Â_图.svg?w=3840" alt="official figure"></article></main>')
        result=ft.extract_article_markdown(html,"https://openai.com/index/example/")["markdown"]
        self.assertIn("https://images.ctfassets.net/demo/%C3%A2__%C3%82_%E5%9B%BE.svg?w=3840",result)
        self.assertNotIn("â__Â_图.svg",result)

    def test_contentful_svg_raster_pair_uses_original_vector(self):
        base = "https://images.ctfassets.net/demo/figure.svg"
        urls = [base + "?w=3840&amp;q=50", base + "?w=3840",
                base + "?w=3840&amp;q=50&amp;fm=png",
                "https://other.example/figure.svg?w=3840&amp;q=50"]
        html = ('<main><article><h1>Example</h1><p>' + "Real article context. " * 30 + '</p>'
                + ''.join(f'<img src="{u}" alt="Figure {i}">' for i, u in enumerate(urls)) + '</article></main>')
        result = ft.extract_article_markdown(html, "https://openai.com/index/example/")["markdown"]
        self.assertIn(f"![Figure 0]({base})", result)
        self.assertIn(f"![Figure 1]({base}?w=3840)", result)
        self.assertIn(f"![Figure 2]({base}?w=3840&q=50&fm=png)", result)
        self.assertIn("![Figure 3](https://other.example/figure.svg?w=3840&q=50)", result)

    def test_anyscale_blog_components_are_scoped_to_exact_author_body(self):
        import json
        url = "https://www.anyscale.com/blog/example"
        video = "https://www.youtube.com/watch?v=abc123XYZ89"
        code = "print(1)\nprint(2)"
        def embed(kind, fields):
            return {"nodeType":"embedded-entry-block", "data":{"target":{"sys":{"contentType":{"sys":{"id":kind}}},"fields":fields}}}
        payload = {"props":{"pageProps":{"slug":"example","publishedDate":"2026-11-09T08:00","dateModified":"2026-12-01","body":{"nodeType":"document","content":[embed("code",{"language":"python","body":code}),embed("embed",{"title":"Actual lecture","videoUrl":video})]},"recommendations":[{"videoUrl":"https://youtu.be/xxxxxxxxxxx","title":"Unrelated"}]}}}
        header = '<h1>Example</h1><div class="image-intro"><p>Intro.</p></div>'
        body = ('<div class="ArticleBody_page-blog-single__hash"><p>Intro.</p><p>'+"Real article context. "*30+'</p>'
                '<h2 class="ArticleBody_linked-anchor__hash"><span id="topic">Link</span>Topic<a class="hidden-anchor" href="#topic">#</a></h2>'
                '<h4>Recommended content</h4><p>Authored paragraph stays.</p>'
                '<pre><code class="language-python"><span><span class="react-syntax-highlighter-line-number">1</span>print(1)\n</span><span><span class="react-syntax-highlighter-line-number">2</span>print(2)</span></code></pre>'
                '<div class="YoutubePlayer_container__hash"></div></div>')
        sidebar = '<div class="sticky top-[65px]"><h4>Sharing</h4><h4>Recommended content</h4><p>Sidebar spam.</p></div>'
        cta = '<section><h2>Explore Anyscale today</h2><a href="https://authkit.anyscale.com/">Start for Free</a><a href="/book/demo">Talk to expert</a></section>'
        html = '<main>'+header+body+sidebar+cta+'</main><script id="__NEXT_DATA__" type="application/json">'+json.dumps(payload)+'</script>'
        result = ft.extract_article_markdown(html,url)
        self.assertEqual(result["date"],"2026-11-09")
        self.assertIn("## Topic",result["markdown"])
        self.assertNotIn("LinkTopic",result["markdown"])
        self.assertEqual(result["markdown"].count("Intro."),1)
        self.assertIn("Authored paragraph stays.",result["markdown"])
        self.assertNotIn("Sidebar spam",result["markdown"])
        self.assertNotIn("Explore Anyscale today",result["markdown"])
        self.assertIn(code,result["markdown"])
        self.assertIn(f"[Actual lecture]({video})",result["markdown"])
        self.assertNotIn("xxxxxxxxxxx",result["markdown"])
        mismatched = ft.extract_article_markdown(html.replace('"example"','"different"'),url)
        self.assertNotIn(video,mismatched["markdown"])
        self.assertNotEqual(mismatched["date"],"2026-11-09")
        extra_player = ft.extract_article_markdown(html.replace('</code></pre>', '</code></pre><div class="YoutubePlayer_container__hash"></div>'),url)
        self.assertNotIn(video,extra_player["markdown"])
        prefix = ft.extract_article_markdown(html.replace("<p>Intro.</p><p>", "<p>Intro. More authored detail.</p><p>"),url)
        self.assertEqual(prefix["markdown"].count("Intro."),1)
        self.assertIn("More authored detail.",prefix["markdown"])
        unique = ft.extract_article_markdown(html.replace('<div class="image-intro"><p>Intro.</p></div>', '<div class="image-intro"><p>Distinct context.</p></div>'),url)
        self.assertIn("Distinct context.",unique["markdown"])
        linked = ft.extract_article_markdown(html.replace('<div class="image-intro"><p>Intro.</p></div>', '<div class="image-intro"><p><a href="https://example.org/unique">Intro.</a></p></div>'),url)
        self.assertIn("https://example.org/unique",linked["markdown"])

    def test_anyscale_code_language_case_and_null_preserve_exact_source(self):
        import json
        source = ["print(1)\nprint(2)", "export X=1\necho $X"]
        def embed(code, lang):
            return {"nodeType":"embedded-entry-block","data":{"target":{"sys":{"contentType":{"sys":{"id":"code"}}},"fields":{"body":code,"language":lang}}}}
        payload={"props":{"pageProps":{"slug":"case","body":{"nodeType":"document","content":[embed(source[0],"Python"),embed(source[1],None)]}}}}
        def highlighted(code, cls):
            return '<pre><code'+cls+'>'+''.join('<span><span class="react-syntax-highlighter-line-number">'+str(i)+'</span>'+line+'\n</span>' for i,line in enumerate(code.splitlines(),1))+'</code></pre>'
        html=('<main><h1>Code</h1><div class="ArticleBody_page-blog-single__hash"><p>'+("Context. "*40)+'</p>'
              +highlighted(source[0],' class="language-python"')+highlighted(source[1],"")+'</div></main>'
              +'<script id="__NEXT_DATA__" type="application/json">'+json.dumps(payload)+'</script>')
        result=ft.extract_article_markdown(html,"https://www.anyscale.com/blog/case")["markdown"]
        self.assertIn(source[0],result)
        self.assertIn(source[1],result)
        self.assertNotIn("1print(1)",result)
        mismatch=ft.extract_article_markdown(html.replace(">print(1)",">print(9)",1),"https://www.anyscale.com/blog/case")["markdown"]
        self.assertNotIn(source[0],mismatch)

    def test_anyscale_wrapped_code_inside_ordered_list(self):
        import json
        code = "apiVersion: ray.io/v1\nkind: RayCluster\nspec:\n  authOptions:\n    mode: token"
        payload = {"props":{"pageProps":{"slug":"example","publishedDate":"2026-08-25","body":{"nodeType":"document","content":[{"nodeType":"embedded-entry-block","data":{"target":{"sys":{"contentType":{"sys":{"id":"code"}}},"fields":{"language":"yaml","body":code}}}}]}}}}
        html = ('<main><h1>KubeRay</h1><div class="ArticleBody_page-blog-single__hash"><p>'+("Context. "*40)+'</p>'
                '<ol><li><p>First item.</p><div class="mx-0 my-4"><div class="font-mono text-base"><div class="my-4"><pre><code class="language-yaml">'+code+'</code></pre></div></div></div><p>After code.</p></li><li><p>Second item.</p></li></ol></div></main>'
                '<script id="__NEXT_DATA__" type="application/json">'+json.dumps(payload)+'</script>')
        result = ft.extract_article_markdown(html,"https://www.anyscale.com/blog/example")["markdown"]
        blocks = ft._qc_code_blocks(result)
        self.assertEqual(len(blocks),1)
        self.assertIn("authOptions:",result)
        self.assertIn("mode: token",result)
        self.assertLess(result.index("First item."),result.index("apiVersion:"))
        self.assertLess(result.index("apiVersion:"),result.index("After code."))
        self.assertLess(result.index("After code."),result.index("Second item."))

    def test_together_sidebar_and_responsive_hero_keep_unique_links(self):
        html = ('<main><a class="btn is-link" href="/blog">All blog posts</a><h1>Article</h1>'
                '<figure class="blog-detail_main-img cc-responsive"><img src="https://example.org/hero.png" alt="Hero"></figure>'
                '<ul class="blog-detail_sidebar"><li><p class="caption-m">Authors</p><p class="body-s text-weight-medium">Together AI</p></li>'
                '<li data-toc=""><p class="caption-m">Table of contents</p><ul class="blog-toc"><li><a href="#">40+ Models Chosen for Production...</a></li></ul></li>'
                '<li><p class="caption-m">Links in this article</p><div class="text-rich-articles"><p><a href="https://example.org/shared">Shared</a></p><p><a href="https://example.org/unique">Unique resource</a></p></div></li></ul>'
                '<article class="blog-detail_main"><figure class="blog-detail_main-img"><img src="https://example.org/hero.png" alt="__wf_reserved_inherit"></figure><p>'+("Actual prose. "*60)+'<a href="https://example.org/shared">Shared source</a></p><h2>Related articles</h2><p>Authored section.</p></article>'
                '<section class="section-100" data-overflow-hidden=""><h2>Related articles</h2><button data-swiper-arrow="blog-related">View All</button></section></main>')
        result=ft.extract_article_markdown(html,"https://www.together.ai/blog/example")["markdown"]
        self.assertNotIn("40+ Models",result)
        self.assertNotIn("All blog posts",result)
        self.assertIn("By Together AI",result)
        self.assertEqual(result.count("https://example.org/hero.png"),1)
        self.assertNotIn("__wf_reserved_inherit",result)
        self.assertEqual(result.count("https://example.org/shared"),1)
        self.assertIn("https://example.org/unique",result)
        self.assertIn("Authored section.",result)
        self.assertNotIn("View All",result)

    def test_together_literal_python_embed_preserves_indentation_only_for_code(self):
        code = 'from demo import Client\n\nclient = Client()\nresult = client.call(\n    model="example",\n)'
        prose = 'This is ordinary text.\nMore information.\nAnother line.\nNot Python code.'
        html = ('<main><h1>Article</h1><ul class="blog-detail_sidebar"><li><p class="caption-m">Authors</p><p class="body-s text-weight-medium">Together AI</p></li></ul>'
                '<article class="blog-detail_main"><p>'+ "Actual prose. "*60+'</p><div class="w-embed">'+code+'</div><div class="w-embed">'+prose+'</div><p>\u200d</p></article></main>')
        result = ft.extract_article_markdown(html,"https://www.together.ai/blog/example")["markdown"]
        self.assertIn("```\n"+code+"\n```", result)
        self.assertEqual(result.count("```"), 2)
        self.assertIn("This is ordinary text. More information.", result)
        self.assertNotIn("\u200d", result)

    def test_together_code_paragraphs_and_split_notebook_link(self):
        html = ('<main><h1>Article</h1><ul class="blog-detail_sidebar"><li><p class="caption-m">Authors</p><p class="body-s text-weight-medium">Together AI</p></li>'
                '<li><p class="caption-m">Links in this article</p><div class="text-rich-articles"><a href="https://example.org/actual">Actual resource</a><a href="https://www.together.ai/newsletter">Newsletter</a><a href="https://example.org/empty">\u200d</a></div></li></ul>'
                '<article class="blog-detail_main"><p>'+ "Actual prose. "*60+'</p><div><p><code>state = init()</code></p><p><code>for frame in frames:</code></p><p><code>\u00a0\u00a0\u00a0emit(frame)</code></p><p>Next paragraph.</p><p><code>single()</code></p></div>'
                '<p><a href="https://github.com/example/repo/blob/main/Notebooks/VLM.ipynb">R</a><a href="https://github.com/example/repo/blob/main/Notebooks/Reasoning_Finetuning.ipynb">easoning fine-tuning</a></p>'
                '<p><a href="https://github.com/example/repo/blob/main/Notebooks/VLM.ipynb">A</a><a href="https://github.com/example/repo/blob/main/Notebooks/Reasoning_Finetuning.ipynb">n unrelated title</a></p></article></main>')
        result = ft.extract_article_markdown(html,"https://www.together.ai/blog/example")["markdown"]
        self.assertIn("```\nstate = init()\nfor frame in frames:\n   emit(frame)\n```", result)
        self.assertIn("`single()`", result)
        self.assertIn("[Reasoning fine-tuning](https://github.com/example/repo/blob/main/Notebooks/Reasoning_Finetuning.ipynb)", result)
        self.assertIn("[A](https://github.com/example/repo/blob/main/Notebooks/VLM.ipynb)[n unrelated title]", result)
        self.assertIn("[Actual resource](https://example.org/actual)", result)
        self.assertNotIn("/newsletter", result)
        self.assertNotIn("/empty", result)

    def test_openai_named_dataset_and_source_chart_anchor(self):
        import json
        dataset=[{"model":"A","score":0.25},{"model":"B","score":0.75}]
        spec={"title":"真实图表","data":{"name":"exact"},"datasets":{"exact":dataset},
              "transform":[{"calculate":"datum.score*100","as":"unexecuted"}]}
        data={"vegaLiteSpec":spec,"dotcomConfig":{"linkId":"chart-source"}}
        payload="1:"+json.dumps({"id":"abc","reactComponent":"DotcomChart","data":data},ensure_ascii=False)
        script="<script>self.__next_f.push("+json.dumps([1,payload],ensure_ascii=False)+")</script>"
        html=('<main><article><h1>原文</h1><p>'+"内容。"*50+'</p><div id="chart-source"></div>'
              '<figure aria-hidden="true"><img alt="" src="https://example.test/logo.png"></figure>'
              '<figure><img alt="正文图" src="https://example.test/real.png"></figure></article></main>'+script)
        base="https://openai.com/zh-Hans-CN/index/demo/"
        out=ft.extract_article_markdown(html,base)["markdown"]
        self.assertIn("| A | 0.25 |",out)
        self.assertIn(base+"#chart-source",out)
        self.assertNotIn("| A | 25 |",out)
        self.assertNotIn("logo.png",out)
        self.assertIn("real.png",out)
        self.assertNotIn("| A |",ft.extract_article_markdown(html.replace('id="chart-source"','id="wrong"'),base)["markdown"])

    def test_openai_model_chart_filters_only_explicit_spacer_and_na(self):
        import json
        spec={"title":"Model accuracy","data":{"values":[
                  {"model":"A","value":0.5,"highlight":True},
                  {"model":"B","value":0,"highlight":False},
                  {"model":"__separator__","value":0,"highlight":False}]},
              "transform":[{"filter":"datum.model !== '__separator__'"}],
              "layer":[{"mark":{"type":"bar"},"encoding":{"color":{"condition":{"test":"datum.highlight","value":"blue"}}}}]}
        def render():
            r={"id":"chart","reactComponent":"DotcomChart","data":{"vegaLiteSpec":spec,"dotcomConfig":{"linkId":"chart-models"}}}
            html='<main><article><h1>Example</h1><p>'+'Article context. '*40+'</p><div id="chart-models"></div></article></main><script>self.__next_f.push('+json.dumps([1,"1:"+json.dumps(r)])+')</script>'
            return ft.extract_article_markdown(html,"https://openai.com/index/test/")["markdown"]
        out=render()
        self.assertIn("| B | 0 |",out)
        self.assertNotIn("__separator__",out)
        self.assertNotIn("| highlight |",out)
        spec["transform"]=[]
        self.assertIn("| __separator__ | 0 |",render())
        spec["data"]["values"]=[
            {"model":"GPT-4.5","type":"whole","value":0,"highlight":False},
            {"model":"GPT-4.5","type":"diff","value":0,"highlight":False},
            {"model":"A","type":"whole","value":0,"highlight":True}]
        rule="datum.model === 'GPT-4.5' && datum.type === 'whole' ? 'N/A (whole)' : format(datum.value, '.0%') + ' (' + datum.type + ')'"
        spec["transform"]=[{"calculate":rule,"as":"label"}]
        out=render()
        self.assertIn("| GPT-4.5 | whole | — |",out)
        self.assertIn("| GPT-4.5 | diff | 0 |",out)
        self.assertIn("| A | whole | 0 |",out)
        spec["transform"][0]["calculate"]="datum.value"
        self.assertIn("| GPT-4.5 | whole | 0 |",render())

    def test_openai_labeled_scatter_uses_literal_tooltip_fields(self):
        import json
        data = {"dotcomConfig": {"linkId": "scatter"}, "vegaLiteSpec": {
            "title": "Compare", "data": {"values": [
                {"label": "A", "gain": 0.1, "usage": 1.2, "labelX": 0.5},
                {"label": "B", "gain": 0.2, "usage": 1.3, "labelX": 0.6, "mobileNudge": True}]},
            "layer": [{"mark": {"type": "point"}, "encoding": {
                "x": {"field": "gain", "type": "quantitative"},
                "y": {"field": "usage", "type": "quantitative"},
                "tooltip": [{"field": "label", "type": "nominal"},
                            {"field": "gain", "type": "quantitative"},
                            {"field": "usage", "type": "quantitative"}]}}]}}
        record = {"id": "scatter-id", "reactComponent": "DotcomChart", "data": data}
        def render():
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(record)]) + ")</script>"
            html = ('<main><article><h1>Example</h1><p>' + "Real article prose. " * 35
                    + '</p><div id="scatter"></div></article></main>' + script)
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        out = render()
        self.assertIn("| label | gain | usage |", out)
        self.assertIn("| A | 0.1 | 1.2 |", out)
        self.assertIn("| B | 0.2 | 1.3 |", out)
        self.assertNotIn("mobileNudge", out)
        self.assertNotIn("labelX", out)
        data["vegaLiteSpec"]["layer"][0]["encoding"]["tooltip"][2]["field"] = "missing"
        self.assertNotIn("| A |", render())

    def test_openai_slider_figure_preserves_caption_and_exact_source_anchor(self):
        base = "https://openai.com/index/demo/"
        figure = ('<figure id="comprehension" aria-label="Conceptual figure">'
                  '<div><svg viewBox="0 0 10 10" aria-hidden="true"><path d="M1 1"/></svg>'
                  '<span aria-hidden="true">Current limit</span><span aria-hidden="true">Expanded limit</span>'
                  '<input type="range" aria-label="Expand the range"/></div>'
                  '<figcaption class="sr-only">Illustrative conceptual boundaries; positions are not measurements.</figcaption></figure>')
        def render(value):
            return ft.extract_article_markdown('<main><article><h1>Example</h1><p>' + 'Real context. ' * 40
                                               + '</p>' + value + '</article></main>', base)["markdown"]
        result = render(figure)
        self.assertIn(base+"#comprehension", result)
        self.assertIn("Illustrative conceptual boundaries", result)
        self.assertNotIn("Current limitExpanded limit", result)
        self.assertNotIn(base+"#comprehension", render(figure.replace('type="range"', 'type="text"')))
        responsive = figure.replace('</div>', '<input type="range" aria-label="Expand the range" value="50"/></div>')
        self.assertIn(base+"#comprehension", render(responsive))
        self.assertNotIn(base+"#comprehension", render(responsive.replace('value="50"', 'value="50" max="10"')))
        self.assertNotIn(base+"#comprehension", render(figure+figure))
        self.assertNotIn(base+"#comprehension", render(figure.replace('</div>', '<img alt="Real illustration" src="https://example.test/real.png"/></div>')))

    def test_openai_named_point_chart_preserves_optional_raw_tooltip_fields(self):
        import json
        spec = {"title": "Measured model score", "data": {"name": "points"},
                "datasets": {"points": [{"month": "2025-01", "year": 2025.0, "score": 0.987,
                                         "model": "A", "milestone": "Observed", "labelX": 3},
                                        {"month": "2025-02", "year": 2025.1, "score": 0.901,
                                         "model": "B", "labelX": 8, "callout": True}]},
                "encoding": {"x": {"field": "year", "type": "quantitative"},
                             "y": {"field": "score", "type": "quantitative"}},
                "transform": [{"calculate": "format(datum.score, '.3f')", "as": "formatted"},
                              {"calculate": "isValid(datum.milestone) ? datum.milestone : ''", "as": "achievement"}],
                "layer": [{"mark": {"type": "point"}, "encoding": {"tooltip": [
                    {"field": "model"}, {"field": "month"}, {"field": "formatted"}, {"field": "achievement"}]}}]}
        record = {"id": "abc", "reactComponent": "DotcomChart",
                  "data": {"vegaLiteSpec": spec, "dotcomConfig": {"linkId": "points-chart"}}}
        def render():
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(record)]) + ")</script>"
            html = '<main><article><h1>Example</h1><p>' + "Real context. " * 40 + '</p><div id="points-chart"></div></article></main>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/demo/")["markdown"]
        out = render()
        self.assertIn("| model | month | score | milestone |", out)
        self.assertIn("| A | 2025-01 | 0.987 | Observed |", out)
        self.assertIn("| B | 2025-02 | 0.901 | — |", out)
        self.assertNotIn("labelX", out)
        self.assertNotIn("callout", out)
        spec["transform"][0]["calculate"] = "datum.score + datum.year"
        self.assertNotIn("| A |", render())
        spec["transform"][0]["calculate"] = "format(datum.score, '.3f')"
        spec["layer"][0]["transform"] = [{"filter": "datum.model === 'B'"}]
        self.assertNotIn("| A |", render())

    def test_openai_legacy_visx_uses_unique_authored_chart_data(self):
        import json
        record = {"id": "abc", "reactComponent": "HorizontalBarChart",
                  "data": {"title": "Benchmark", "unit": "%", "chartData": [
                      {"name": "A", "value": "43.0", "color": "#fff"},
                      {"name": "B", "value": 28.7, "color": "#000"}]}}
        script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(record)]) + ")</script>"
        shell = ('<div class="max-w-container flex-1"><div><h5 class="text-p2 font-bold text-start">'
                 'Benchmark</h5><div class="overflow-x-auto"><svg class="overflow-visible">'
                 '<path d="M123 456"/></svg></div></div></div>')
        prefix = '<main><article><h1>Article</h1><p>' + 'Context. ' * 40 + '</p>'
        suffix = '</article></main>' + script
        base = "https://openai.com/index/demo/"
        render = lambda body: ft.extract_article_markdown(prefix + body + suffix, base)["markdown"]
        out = render(shell)
        self.assertIn("| A | 43.0 |", out)
        self.assertIn("| B | 28.7 |", out)
        self.assertIn("Value (%)", out)
        self.assertNotIn("123 456", out)
        self.assertNotIn("| A |", render(shell.replace("Benchmark", "Other")))
        self.assertNotIn("| A |", render(shell + shell))
        self.assertNotIn("| A |", render('<h5>Benchmark</h5>'))
        self.assertNotIn("| A |", render(shell.replace("overflow-visible", "decorative")))

    def test_openai_legacy_fraction_bar_and_categorical_line_keep_raw_units(self):
        import json
        bar = {"id": "bar", "reactComponent": "SimpleBarChart",
               "data": {"title": "Rates", "unit": "%", "yFormat": {"axis": "percent-1"},
                        "caption": "Original caption.", "chartData": [{"name": "A", "value": 0.0012}]}}
        line = {"id": "line", "reactComponent": "LineChart",
                "data": {"title": "Comparison", "showWhiskers": True,
                         "chartData": [{"X": "Task", "version": "Model", "Y": 0.04, "error": 0.01}]}}
        def shell(title):
            return ('<div class="max-w-container flex-1"><h5 class="text-p2 font-bold text-start">' + title +
                    '</h5><div class="overflow-x-auto"><svg class="overflow-visible"></svg></div></div>')
        def render(markup):
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps([bar, line])]) + ")</script>"
            html = '<main><article><h1>Example</h1><p>' + "Real article prose. " * 35 + '</p>' + markup + '</article></main>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        out = render(shell("Rates") + shell("Comparison"))
        self.assertIn("Value (raw fraction)", out)
        self.assertIn("| A | 0.0012 |", out)
        self.assertIn("Original caption.", out)
        self.assertIn("| Task | Model | 0.04 | 0.01 |", out)
        self.assertNotIn("| A |", render(shell("Wrong title")))
        self.assertNotIn("| A |", render(shell("Rates") + shell("Rates")))
        bar["data"]["yFormat"]["axis"] = "unknown"
        line["data"]["chartData"][0].pop("error")
        out = render(shell("Rates") + shell("Comparison"))
        self.assertNotIn("| A |", out)
        self.assertNotIn("| Task | Model |", out)

    def test_openai_legacy_scalable_line_chart_flattens_only_complete_series(self):
        import json
        record = {"id": "line", "reactComponent": "ScalableLineChart",
                  "data": {"title": "Calibration", "showWhiskers": True,
                           "xAxisLabel": "Confidence", "yAxisLabel": "Accuracy",
                           "chartData": [{"name": "A", "values": [{"X": 0.5, "Y": 0.4, "error": 0.01}]},
                                         {"name": "B", "values": [{"X": 0.5, "Y": 0.3, "error": 0.02}]}]}}
        shell = ('<div class="max-w-container flex-1"><h5 class="text-p2 font-bold text-start">'
                 'Calibration</h5><div class="overflow-x-auto"><svg class="overflow-visible"></svg></div></div>')
        def render():
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(record)]) + ")</script>"
            html = '<main><article><h1>Example</h1><p>' + "Real article prose. " * 35 + '</p>' + shell + '</article></main>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        out = render()
        self.assertIn("| Model | Confidence | Accuracy | Error (raw) |", out)
        self.assertIn("| A | 0.5 | 0.4 | 0.01 |", out)
        self.assertIn("| B | 0.5 | 0.3 | 0.02 |", out)
        record["data"]["chartData"][1]["values"][0].pop("error")
        self.assertNotIn("| A |", render())

    def test_openai_legacy_whiskers_without_intervals_keeps_authored_values(self):
        import json
        record = {"id": "grp", "reactComponent": "WhiskersBarChart",
                  "data": {"title": "Compare", "yAxisLabel": "Task", "xAxisLabel": "Win rate (%)",
                           "chartData": [{"group": "First", "type": "A", "value": 82},
                                         {"group": "First", "type": "B", "value": 18}]}}
        shell = ('<div class="max-w-container flex-1"><h5 class="text-p2 font-bold text-start">'
                 'Compare</h5><div class="overflow-x-auto"><svg class="overflow-visible"></svg></div></div>')
        def render():
            script = "<script>self.__next_f.push(" + json.dumps([1, "1:" + json.dumps(record)]) + ")</script>"
            html = '<main><article><h1>Example</h1><p>' + "Real article prose. " * 35 + '</p>' + shell + '</article></main>' + script
            return ft.extract_article_markdown(html, "https://openai.com/index/test/")["markdown"]
        out = render()
        self.assertIn("| Task | Model | Win rate (%) |", out)
        self.assertIn("| First | A | 82 |", out)
        self.assertIn("| First | B | 18 |", out)
        # A partially specified interval is not evidence for an absent bound.
        record["data"]["chartData"][0]["min"] = 80
        self.assertNotIn("| First | A | 82 |", render())

    def test_openai_audio_and_carousel_controls_keep_body_quotes(self):
        audio = "https://assets.ctfassets.net/kftzwdyauwt9/folder/file.wav"
        html = (
            "<main><article><h1>Example</h1><p>" + "Article context. " * 22 + "</p>"
            '<blockquote>Actual testimony, with text retained.</blockquote>'
            '<div><div class="flex-col items-center"><div class="items-center gap-4">'
            '<button aria-label="Play audio"></button><span class="text-meta">Listen</span>'
            f'</div></div><audio><source src="{audio}"></audio></div>'
            '<div data-testid="testimonial-carousel-controls">'
            '<button aria-label="Previous testimonial"></button>'
            '<span class="text-meta text-primary-60">1 of 4</span>'
            '<button aria-label="Next testimonial"></button></div>'
            '<p>Independent paragraph: 1 of 4 respondents.</p></article></main>'
        )
        result = ft.extract_article_markdown(html, "https://openai.com/index/test")["markdown"]
        self.assertIn(f"[Listen to the audio clip]({audio})", result)
        self.assertIn("Actual testimony, with text retained.", result)
        self.assertIn("1 of 4 respondents", result)
        self.assertNotIn("\n\n1 of 4\n\n", result)
        other = ft.extract_article_markdown(html, "https://example.test/index/test")["markdown"]
        self.assertIn("\n\n1 of 4\n\n", other)
        self.assertNotIn(audio, other)

    def test_cohere_terminal_card_rule_keeps_article_targets(self):
        from ops.cohere_archive_cards import compact_footer
        prefix = "Article body above.\n\n## Read this next\n\n"
        items = [
            f"- [![thumbnail](https://cdn.sanity.io/images/{i}.webp)](https://cohere.com/blog/post-{i})"
            f"[Topic](https://cohere.com/blog/tag/topic)[Title {i}Dec 17, 20265 min read](https://cohere.com/blog/post-{i})"
            for i in range(3)
        ]
        source = prefix + "\n".join(items)
        compact = compact_footer(source, lang="en")
        self.assertEqual(compact.thumbnails, 3)
        self.assertEqual(compact.body, prefix + "\n".join(
            f"- [Title {i}](https://cohere.com/blog/post-{i})" for i in range(3)))
        self.assertIsNone(compact_footer(source + "\n\nReal article prose.", lang="en"))
        self.assertIsNone(compact_footer(source, lang="zh", expected_links=compact.links))

    def test_modular_canonical_hero_date_and_authored_body(self):
        url = "https://www.modular.com/blog/example"
        html = (
            '<html><head><link rel="canonical" href="' + url + '">'
            '<meta property="article:published_time" content="2026-01-16">'
            '</head><body><main><section class="section_blog-detail_hero">'
            '<div class="blog-detail_hero"><div class="text-color-twilight60">'
            '<p class="text-size-accent text-weight-medium">September 13, 2024</p></div>'
            '<h1 class="blog-heading">Actual article</h1>'
            '<div class="blog-detail_hero-list-item"><img src="/avatar.png">'
            '<p class="text-size-tiny text-style-robotomono text-style-allcaps">Actual Author</p></div>'
            '</div><div class="blog-detail_img"><img class="max-width-full" src="/hero.png"></div></section>'
            '<section class="section-content-blog-template"><div class="blog-container">'
            '<figure class="text-rich-text w-richtext"><p id>' + 'Actual article paragraph. ' * 30 + '</p>'
            '<figure><img src="/body.png" alt="__wf_reserved_inherit"></figure><p>\u200d</p><p><code>\u200d<br></code>Visible text <strong>\u200d</strong> <a href="/paper">Paper</a></p><h1><a href="/paper">\u200d</a>Authored section</h1><ul><li><a href="https://github.com/example">example</a> [<a href="https://github.com/modular/modular/pull/10">1</a>]<a href="https://github.com/modular/modular/pull/20">[2]</a></li><li>Discuss <a href="https://github.com/example">example</a> [<a href="https://github.com/modular/modular/pull/30">1</a>]</li></ul></figure>'
            '<div class="blog-cta">Unrelated CTA</div></div></section><p>Unrelated footer</p></main></body></html>'
        )
        result = ft.extract_article_markdown(html, url)
        self.assertEqual(result["date"], "2024-09-13")
        self.assertEqual(result["date_aliases"], ("2024-09-13",))
        self.assertEqual(result["title"], "Actual article")
        self.assertEqual(result["byline"], "Actual Author")
        markdown = result["markdown"]
        for expected in ("Actual Author", "Actual article paragraph", "/hero.png", "/body.png", "Authored section"):
            self.assertIn(expected, markdown)
        for unwanted in ("avatar.png", "Unrelated CTA", "Unrelated footer", "September 13, 2024", "__wf_reserved_inherit", "\u200d"):
            self.assertNotIn(unwanted, markdown)
        self.assertEqual(markdown.count("/hero.png"), 1)
        self.assertEqual(markdown.count("/paper"), 1)
        self.assertIn("Visible text", markdown)
        self.assertIn("[example](https://github.com/example) [1](https://github.com/modular/modular/pull/10) [2](https://github.com/modular/modular/pull/20)", markdown)
        self.assertIn("Discuss [example]", markdown)
        other = ft.extract_article_markdown(html, "https://example.test/blog/example")
        self.assertNotEqual(other["date"], "2024-09-13")
        duplicate = html.replace('</p></div><h1 class="blog-heading">',
                                 '</p><p class="text-size-accent text-weight-medium">December 1, 2025</p></div><h1 class="blog-heading">', 1)
        self.assertNotEqual(ft.extract_article_markdown(duplicate, url)["date"], "2024-09-13")

    def test_modular_shiki_and_video_widgets_preserve_explicit_content(self):
        widget = ('<div class="code-container"><span class="label bash">bash</span>'
                  '<div class="language-bash">\n    <pre class="shiki"><code class="no-highlight">'
                  '<span class="line">echo hello</span>\n<span class="line"></span>\n'
                  '<span class="line">  echo world</span></code></pre>\n  </div><div data-rt-embed-type="true">\n</div><button>Copy</button></div>')
        video = ('<div class="w-embed w-iframe"><iframe allowfullscreen '
                 'src="https://www.youtube-nocookie.com/embed/TrBXHPGRlnQ?si=test"></iframe></div>')
        other_video = ('<div class="video-wrapper"><iframe allowfullscreen '
                       'src="https://example.test/embed/TrBXHPGRlnQ"></iframe></div>')
        direct = ('<video controls src="https://youtu.be/F1X5bmTuMg8?si=test"></video>'
                  '<video autoplay controls src="https://youtu.be/nwZ9nhjb98s"></video>')
        html = '<main><article><h1>Article</h1><p>' + 'Body paragraph. ' * 30 + '</p>' + widget + video + other_video + direct + '</article></main>'
        result = ft.extract_article_markdown(html, "https://www.modular.com/blog/example")["markdown"]
        self.assertIn(ft._fenced_code("echo hello\n\n  echo world", "bash"), result)
        self.assertNotIn("\nbash\n", result)
        self.assertEqual(result.count("https://www.youtube.com/watch?v=TrBXHPGRlnQ"), 1)
        self.assertNotIn("example.test/embed", result)
        self.assertIn("https://www.youtube.com/watch?v=F1X5bmTuMg8", result)
        self.assertNotIn("https://www.youtube.com/watch?v=nwZ9nhjb98s", result)
        other = ft.extract_article_markdown(html, "https://example.test/blog/example")["markdown"]
        self.assertNotIn("```bash", other)
        self.assertNotIn("youtube.com/watch", other)
        ambiguous = html.replace('class="shiki"', 'class="ordinary"')
        self.assertNotIn("```bash", ft.extract_article_markdown(ambiguous, "https://www.modular.com/blog/example")["markdown"])

    def test_modular_legacy_contributor_pr_ordinals_are_separate_links(self):
        html = ('<html><head><link rel="canonical" href="https://www.modular.com/blog/example"></head>'
                '<body><main><section class="section_blog-detail_hero"><div class="blog-detail_hero">'
                '<div class="text-color-twilight60"><p class="text-size-accent text-weight-medium">February 27, 2025</p></div>'
                '<h1 class="blog-heading">Newsletter</h1></div></section>'
                '<section class="section-content-blog-template"><div class="blog-container">'
                '<figure class="text-rich-text w-richtext"><p>' + 'Article body. ' * 30 + '</p><ul>'
                '<li><a href="https://github.com/modularml/mojo/pulls?q=author%3Aalice"><strong>alice</strong></a> '
                '[<a href="https://github.com/modular/mojo/pull/10">1</a>] '
                '[<a href="https://github.com/modular/max/pull/11">2</a>]</li>'
                '<li><a href="https://github.com/other/proj/pulls">bob</a> '
                '[<a href="https://github.com/other/proj/pull/12">1</a>]</li></ul></figure></div></section></main></body></html>')
        md = ft.extract_article_markdown(html, "https://www.modular.com/blog/example")["markdown"]
        self.assertIn("[1](https://github.com/modular/mojo/pull/10) [2](https://github.com/modular/max/pull/11)", md)
        self.assertNotIn("[[1](https://github.com/modular/mojo/pull/10)]", md)
        self.assertIn("[[1](https://github.com/other/proj/pull/12)]", md)

    def test_modular_terminal_transcript_column_fill_is_not_code(self):
        block = '<div class="code-container"><span class="label bash">Bash</span><div class="code language-bash">{}</div></div>'
        html = '<main><article><h1>Code</h1><p>' + 'Body paragraph. ' * 30 + '</p>' + block.format('⏺ Skill(example)   \n  ⎿ Result  \n   \n⏺ Done') + block.format('echo hi  \n  echo done') + '</article></main>'
        md = ft.extract_article_markdown(html, "https://www.modular.com/blog/example")["markdown"]
        self.assertIn(ft._fenced_code("⏺ Skill(example)\n  ⎿ Result\n\n⏺ Done", "bash"), md)
        self.assertIn(ft._fenced_code("echo hi  \n  echo done", "bash"), md)

    def test_list_item_authored_figure_keeps_caption_and_following_item(self):
        html = ('<main><article><h1>News</h1><p>' + 'Article body. ' * 30 + '</p><ul>'
                '<li>First update.<figure><img src="https://example.test/figure.png" alt="Diagram">'
                '<figcaption>Figure caption</figcaption></figure>After figure.</li>'
                '<li>Second update.</li></ul></article></main>')
        md = ft.extract_article_markdown(html, "https://www.modular.com/blog/example")["markdown"]
        self.assertIn("- First update.\n\n    ![Diagram](https://example.test/figure.png)\n\n    Figure caption\n\n    After figure.\n- Second update.", md)
        self.assertEqual(md.count("Figure caption"), 1)

    def test_modular_python_nonbreaking_whitespace_is_repaired_only_when_parseable(self):
        source = 'def example():\n  \u00a0 return "a\u00a0b", \u00a0# preserve comment\u00a0\n'
        expected = 'def example():\n    return "a\u00a0b",  # preserve comment\u00a0\n'
        self.assertEqual(ft._normalize_modular_python_whitespace(source), expected)
        self.assertEqual(ft._normalize_modular_python_whitespace('x = "a\u00a0b"'), 'x = "a\u00a0b"')
        invalid = 'def example(:\n  \u00a0 pass'
        self.assertEqual(ft._normalize_modular_python_whitespace(invalid), invalid)

    def test_modular_legacy_cuda_launch_expression_preserved_verbatim(self):
        html = ('<main><article><h1>CUDA</h1><p>' + 'Article body. ' * 30 + '</p>'
                '<figure class="text-rich-text w-richtext"><div class="code-container">'
                '<span class="label cpp">CUDA</span><div class="code language-cpp">'
                'addVectors<<<blocksPerGrid, threadsPerBlock>>>(a, b, c);'
                '</div>Copy</div></figure><p><em>ordinary emphasis</em></p></article></main>')
        result = ft.extract_article_markdown(html, "https://www.modular.com/blog/example")["markdown"]
        self.assertIn(ft._fenced_code("addVectors<<<blocksPerGrid, threadsPerBlock>>>(a, b, c);", "cpp"), result)
        self.assertIn("*ordinary emphasis*", result)
        negative = html.replace('class="code language-cpp"', 'class="code language-text"')
        self.assertNotIn("<<<blocksPerGrid, threadsPerBlock>>>", ft.extract_article_markdown(negative, "https://www.modular.com/blog/example")["markdown"])

    def test_modular_json_indent_normalized_only_when_that_repairs_parse(self):
        def source(code):
            return ('<main><article><h1>Config</h1><p>' + 'Article body. ' * 30 + '</p>'
                    '<div class="code-container"><span class="label json">JSON</span>'
                    '<div class="code language-json">' + code + '</div><button>Copy</button></div></article></main>')
        url = "https://www.modular.com/blog/example"
        invalid_indent = '{\n&nbsp; &nbsp; "key": "a&nbsp;b"\n}'
        result = ft.extract_article_markdown(source(invalid_indent), url)["markdown"]
        self.assertIn(ft._fenced_code('{\n    "key": "a\u00a0b"\n}', "json"), result)
        malformed = '{\n&nbsp; &nbsp; "key": invalid\n}'
        self.assertIn('\u00a0 \u00a0 "key": invalid', ft.extract_article_markdown(source(malformed), url)["markdown"])

    def test_modular_code_container_is_fenced_only_on_its_official_blog(self):
        html = (
            "<main><article><h1>Code</h1><p>" + "Article body. " * 24 + "</p>"
            '<div class="code-container"><span class="label bash">Bash</span>'
            '<style>.code { white-space: pre; }</style>'
            '<div class="code language-plaintext">\n# explanatory comment\n'
            'echo hi\n  echo indented\n</div><button>Copy</button></div>'
            '<div class="code-container"><p>Use ordinary prose in a similarly named container.</p></div>'
            '</article></main>'
        )
        valid = ft.extract_article_markdown(html, "https://www.modular.com/blog/example")["markdown"]
        code = ft._fenced_code("# explanatory comment\necho hi\n  echo indented", "bash")
        self.assertIn(code, valid)
        self.assertIn("Use ordinary prose", valid)
        self.assertNotIn("\nBash\n", valid)
        other = ft.extract_article_markdown(html, "https://example.test/blog/example")["markdown"]
        self.assertNotIn(code, other)

    def test_qwen_explicit_code_lines_are_not_flattened(self):
        html = (
            "<main><article><h1>Code</h1><p>" + "Article body. " * 24 + "</p>"
            '<pre class="chroma"><div class="html-code-block">'
            '<div class="code-block-header-text">python</div><code>'
            '<span class="line"><span class="cl"># Comment</span></span>'
            '<span class="line"><span class="cl">x = 1</span></span><br>'
            '<span class="line"><span class="cl">  y = 2\n</span></span>'
            '</code></div></pre><pre>raw line 1\nraw line 2</pre></article></main>'
        )
        chinese = ft.extract_article_markdown(html, "https://qwen.ai/blog?id=post")["markdown"]
        self.assertIn(ft._fenced_code("# Comment\nx = 1\n\n  y = 2", "python"), chinese)
        self.assertIn(ft._fenced_code("raw line 1\nraw line 2"), chinese)
        other = ft.extract_article_markdown(html, "https://example.test/blog?id=post")["markdown"]
        self.assertNotIn(ft._fenced_code("# Comment\nx = 1\n\n  y = 2", "python"), other)

    def test_qwen_media_widgets_keep_links_not_controls(self):
        media = 'https://qianwen-res.oss-cn-beijing.aliyuncs.com/Qwen/demo.mp4'
        frame = 'https://docs.qwenlm.ai/resources/example.html'
        video_html = (f'<div class="BlogVideoPlayer--hash"><video class="BlogVideoPlayer__Ele--hash" src="{media}"></video>'
                      '<div class="BlogVideo__PlayController--hash"><div>00:00 / 00:55</div></div></div>')
        frame_html = (f'<div class="container--hash"><div class="header--hash">'
                      '<span class="headerTitle--hash">Official demo</span>'
                      '<div class="toggleBtn--hash">Expand</div></div>'
                      f'<iframe src="{frame}" loading="lazy"></iframe></div>')
        html = ('<main><article><h1>Media</h1><p>' + 'Article body. ' * 24 + '</p>'
                + video_html + '<p>Video caption from the author.</p>' + frame_html
                + '<p>Expand</p><p>00:55</p></article></main>')
        result = ft.extract_article_markdown(html, 'https://qwen.ai/blog?id=post')['markdown']
        self.assertIn(f'[观看视频]({media})\n\nVideo caption from the author.', result)
        self.assertIn(f'[Official demo]({frame})', result)
        self.assertEqual(result.count('Expand'), 1)
        self.assertEqual(result.count('00:55'), 1)
        rejected = html.replace(media, 'https://external.example/demo.mp4').replace(
            frame, 'https://other.example/resources/example.html')
        self.assertNotIn('external.example', ft.extract_article_markdown(
            rejected, 'https://qwen.ai/blog?id=post')['markdown'])
        self.assertNotIn('other.example', ft.extract_article_markdown(
            rejected, 'https://qwen.ai/blog?id=post')['markdown'])
        other = ft.extract_article_markdown(html, 'https://example.test/blog?id=post')['markdown']
        self.assertNotIn(media, other)
        self.assertNotIn(frame, other)
        malformed = html.replace(media, 'https://[malformed/demo.mp4')
        self.assertIn('Video caption from the author.', ft.extract_article_markdown(
            malformed, 'https://qwen.ai/blog?id=post')['markdown'])
        narrative = html.replace('</video>', '</video><p>Real prose beside video.</p>')
        self.assertIn('Real prose beside video.', ft.extract_article_markdown(
            narrative, 'https://qwen.ai/blog?id=post')['markdown'])


    def test_qwen_table_audio_keeps_sample_in_cell_without_player_time(self):
        source = "https://qianwen-res.oss-cn-beijing.aliyuncs.com/samples/例子 (1).wav"
        escaped = "https://qianwen-res.oss-cn-beijing.aliyuncs.com/samples/%E4%BE%8B%E5%AD%90%20%281%29.wav"
        widget = ('<div class="AudioPlayer--aa TableAudioPlayer--bb">'
                  '<div class="audioFileContent--cc"><div class="audioFileContentLeft--dd">'
                  '<div class="audioFileContentInfoTime--ee"><div>00:09</div></div></div>'
                  '<div class="audioFileContentSwitch--ff"><audio class="audioFileItem-player" '
                  f'src="{source}"></audio><i class="icon-pause"></i></div></div>'
                  '<div class="audioProgressContent--gg"><div></div></div></div>')
        html = ('<main><article><h1>Media</h1><p>' + 'Article body. ' * 24 + '</p>'
                '<table><tr><th>Time</th><th>Sample</th></tr>'
                f'<tr><td>00:09</td><td>{widget}</td></tr></table></article></main>')
        extract = lambda h, u: ft.extract_article_markdown(h, u)["markdown"]
        qwen = "https://qwen.ai/blog?id=post"
        self.assertIn(f"| 00:09 | [试听]({escaped}) |", extract(html, qwen))
        self.assertEqual(extract(html, qwen).count("00:09"), 1)
        groups = html.replace('<th>Time</th>', '<th>Group</th><th>Time</th>').replace(
            '<tr><td>00:09</td>', '<tr><td rowspan="2">Clone</td><td>00:09</td>').replace(
            '</table>', f'<tr><td>00:12</td><td>{widget}</td></tr></table>')
        self.assertIn(f"| Clone | 00:12 | [试听]({escaped}) |", extract(groups, qwen))
        self.assertNotIn("[试听]", extract(html, "https://elsewhere.test/blog?id=post"))
        self.assertNotIn("[试听]", extract(html, "https://qwen.ai/elsewhere?id=post"))
        self.assertNotIn("[试听]", extract(html.replace(source, "https://other.test/s.wav"), qwen))
        self.assertNotIn("[试听]", extract(html.replace(source, "https://[bad/s.wav"), qwen))
        self.assertNotIn("[试听]", extract(html.replace(source, source + r"\misleading.wav"), qwen))
        self.assertNotIn("[试听]", extract(html.replace(' TableAudioPlayer--bb', ''), qwen))
        mixed = html.replace('</audio>', '</audio><p>Author note, do not drop.</p>')
        self.assertIn("Author note, do not drop.", extract(mixed, qwen))
        self.assertNotIn("[试听]", extract(mixed, qwen))

    def test_hf_author_video_accepts_exact_titled_fallback_only(self):
        page = "https://huggingface.co/blog/ml-web-games"
        src = "https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/blog/ml-web-games/demo.mp4"
        title = "Doodle Dash demo video"
        video = (f'<video controls="" autoplay="" title="{title}">'
                 f'<source src="{src}" type="video/mp4">Video: {title}</video>')
        body = ('<main><h1>Article title</h1><div class="blog-content copiable-code-container">'
                '<p>' + 'Author content. ' * 25 + '</p>' + video +
                '<p>Author ending.</p></div></main>')
        render = lambda html, url=page: ft.extract_article_markdown(html, url)["markdown"]
        result = render(body)
        self.assertIn(f"[Watch video]({src})", result)
        self.assertNotIn("Video: " + title, result)
        self.assertNotIn("<video", result)
        self.assertIn("Author ending.", result)
        for invalid in (body.replace("Video: " + title, "A separate author caption."),
                        body.replace(src, "https://example.net/demo.mp4"),
                        body.replace(f'title="{title}"', 'title="Different title"')):
            self.assertNotIn("[Watch video]", render(invalid))
        self.assertNotIn("[Watch video]", render(body, "https://example.net/blog/ml-web-games"))

    def test_hf_article_video_keeps_official_demo_not_publisher_html_shell(self):
        url = "https://cdn-uploads.huggingface.co/production/uploads/abc/demo.mp4"
        fallback = "https://huggingface.co/spaces/user/demo/resolve/main/demo.webm"
        shell = "<p>&lt;video autoplay loop muted playsinline width=\"100%\" src=\"</p>"
        body = ('<main><h1>Media</h1><div class="blog-content prose copiable-code-container">'
                '<p>' + "Article body. " * 24 + '</p>' + shell +
                f'<p><video controls src="{url}"></video></p>"&gt;'
                '<p>Author caption intact.</p>'
                f'<video><source src="{fallback}" type="video/webm"></video>'
                '</div></main>')
        page = "https://huggingface.co/blog/user/article"
        render = lambda h, u: ft.extract_article_markdown(h, u)["markdown"]
        result = render(body, page)
        self.assertIn(f"[Watch video]({url})\n\nAuthor caption intact.", result)
        self.assertIn(f"[Watch video]({fallback})", result)
        self.assertNotIn("<video autoplay", result)
        self.assertNotIn('"&gt;', result)
        self.assertNotIn("[Watch video]", render(body, "https://elsewhere.test/blog/user/article"))
        wrong = body.replace(url, "https://other.test/demo.mp4")
        self.assertIn("<video autoplay", render(wrong, page))
        self.assertNotIn("https://other.test/demo.mp4", render(wrong, page))
        authored = body.replace(f'<video controls src="{url}"></video>', f'<a href="{url}">Watch video</a>')
        self.assertIn("<video autoplay", render(authored, page))
        self.assertIn("Author caption intact.", render(authored, page))

    def test_hf_author_video_literal_filename_spaces_become_inert_link(self):
        page = "https://huggingface.co/blog/local-reachy-mini-conversation"
        url = ("https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/"
               "blog/local_reachy_mini_conversation/Reachy mini local.mp4")
        player = f'<video controls><source src="{url}" type="video/mp4"></video>'
        body = ('<main><h1>Demo</h1><div class="blog-content prose copiable-code-container">'
                '<p>' + 'Article content. ' * 25 + '</p>' + player + '<p>Author ending.</p></div></main>')
        render = lambda h: ft.extract_article_markdown(h, page)["markdown"]
        self.assertIn(f"[Watch video]({url.replace(' ', '%20')})", render(body))
        self.assertNotIn("<video", render(body))
        for bad in (url + "?token=demo", url + "#part", url.replace(" ", "\t"),
                    url.replace("huggingface.co", "elsewhere.test"), " " + url,
                    url.replace("Reachy mini", "Reachy(mini)")):
            self.assertNotIn("[Watch video]", render(body.replace(url, bad)))
        self.assertNotIn("[Watch video]", render(body.replace(player, "<pre>" + player + "</pre>")))

    def test_hf_author_iframe_becomes_only_a_static_verified_video_link(self):
        page = "https://huggingface.co/blog/writer-case-study"
        video = "https://www.youtube-nocookie.com/embed/t8Ek1aOtaQw"
        iframe = f'<iframe title="YouTube video player" src="{video}" allowfullscreen></iframe>'
        body = ('<main><h1>Interview</h1><div class="blog-content prose copiable-code-container">'
                '<p>' + 'Article content. ' * 25 + '</p>' + iframe + '<p>Author ending.</p></div>'
                + iframe + '</main>')
        render = lambda h, u: ft.extract_article_markdown(h, u)["markdown"]
        out = render(body, page)
        self.assertEqual(out.count(f"[Watch video]({video})"), 1)
        self.assertIn(f"[Watch video]({video})\n\nAuthor ending.", out)
        self.assertNotIn("<iframe", out)
        for bad in (video.replace('www.youtube-nocookie.com', 'other.test'), video + '?autoplay=1', video.replace('/embed/', '/watch/')):
            self.assertNotIn('[Watch video]', render(body.replace(video, bad), page))
        self.assertNotIn('[Watch video]', render(body, 'https://other.test/blog/article'))
        self.assertNotIn('[Watch video]', render(body.replace('blog-content prose copiable-code-container', 'other'), page))
        self.assertNotIn('[Watch video]', render(body.replace(iframe, '<pre>' + iframe + '</pre>'), page))

    def test_hf_legacy_author_space_calculator_preserves_inert_link(self):
        page = "https://huggingface.co/blog/train_memory"
        url = "https://qgallouedec-train-memory.hf.space"
        frame = (f'<iframe src="{url}" frameborder="0" width="850" height="450" '
                 'sandbox="allow-scripts" referrerpolicy="same-origin"></iframe>')
        body = ('<main><h1>Memory</h1><div class="blog-content prose copiable-code-container">'
                '<p>' + 'Article content. ' * 25 + '</p>' + frame
                + '<h2>Visualizer</h2><p>Calculation tool:</p>' + frame
                + '<h2>Next steps</h2><p>Author ending.</p></div>' + frame + '</main>')
        render = lambda h, u=page: ft.extract_article_markdown(h, u)["markdown"]
        link = f"[Open original interactive demo]({url})"
        out = render(body)
        self.assertEqual(out.count(link), 2)
        self.assertIn(link + "\n\n## Visualizer", out)
        self.assertIn(link + "\n\n## Next steps", out)
        self.assertNotIn("<iframe", out)
        for bad in (url + "?token=sample", url + ".evil.example", url + "/path",
                    url.replace("https://", "http://"), "https://other.example"):
            self.assertNotIn("Open original interactive demo", render(body.replace(url, bad)))
        for bad in ('sandbox="allow-same-origin allow-scripts"', 'sandbox=""'):
            self.assertNotIn("Open original interactive demo",
                             render(body.replace('sandbox="allow-scripts"', bad)))
        self.assertNotIn("Open original interactive demo",
                         render(body.replace('frameborder="0"', 'frameborder="0" srcdoc="demo"')))
        self.assertNotIn("Open original interactive demo",
                         render(body.replace('<h2>', '<p>').replace('</h2>', '</p>')))
        self.assertNotIn("Open original interactive demo", render(body, "https://elsewhere.test/blog/train_memory"))
        self.assertNotIn("Open original interactive demo",
                         render(body.replace(frame, '<pre>' + frame + '</pre>')))

    def test_hf_author_figures_preserve_gif_and_jpeg_in_author_order(self):
        page = "https://huggingface.co/blog/introducing-doi"
        body = ('<main><h1>DOI</h1><div class="blog-content prose copiable-code-container">'
                '<p>' + 'Article content. ' * 25 + '</p>'
                '<figure><img alt="Generating DOI" src="/blog/assets/demo/doi.gif"></figure>'
                '<p>DataCite explanation.</p><figure><img alt="Cite DOI" src="/blog/assets/demo/cite.jpeg"></figure>'
                '<p>Author ending.</p></div></main>')
        out = ft.extract_article_markdown(body, page)['markdown']
        self.assertIn('![Generating DOI](https://huggingface.co/blog/assets/demo/doi.gif)\n\nDataCite explanation.', out)
        self.assertIn('![Cite DOI](https://huggingface.co/blog/assets/demo/cite.jpeg)\n\nAuthor ending.', out)

    def test_hf_centered_author_gif_keeps_caption_in_order(self):
        page = "https://huggingface.co/blog/lerobot-goes-to-driving-school"
        asset = "https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/193_l2d/image6.gif"
        html = ('<main><h1>Dataset</h1><div class="blog-content prose copiable-code-container">'
                '<p>' + 'Article content. ' * 25 + '</p>'
                f'<div align="center"><img src="{asset}" alt="A sample L2D episode"></div>'
                '<p align="center"><em> Fig 4: Author caption</em></p>'
                '<p>Author ending.</p></div></main>')
        out = ft.extract_article_markdown(html, page)["markdown"]
        self.assertIn(f"![A sample L2D episode]({asset})\n\n*Fig 4: Author caption*", out)
        self.assertIn("Author ending.", out)

    def test_link_trailing_html_break_stays_outside_markdown_label(self):
        dst = "https://arxiv.org/abs/2312.00752"
        html = ('<main><article><p>' + 'Article content. ' * 25 + '</p><p>'
                f'<a href="{dst}">Paper<br></a><strong>Authors:</strong> Albert Gu, Tri Dao</p>'
                '<p>Author ending.</p></article></main>')
        out = ft.extract_article_markdown(html, 'https://www.ai21.com/blog/rise-of-hybrid-llms/')["markdown"]
        self.assertIn(f'[Paper]({dst})\n**Authors:** Albert Gu, Tri Dao', out)
        self.assertNotIn('[Paper\n]', out)

    def test_identical_nested_anchor_is_not_double_markdown_link(self):
        dst = "https://www.ai21.com/blog/scaling-agentic-evaluation-swe-bench/"
        nested = f'<a href="{dst}"><strong><a href="{dst}">Read more</a></strong></a>'
        html = ('<main><article><p>' + 'Article content. ' * 25 + '</p><p>'
                + nested + '</p><p>Author ending.</p></article></main>')
        render = lambda x: ft.extract_article_markdown(x, 'https://www.ai21.com/blog/example/')["markdown"]
        self.assertIn(f'**[Read more]({dst})**', render(html))
        self.assertEqual(render(html).count(dst), 1)
        different = nested.replace(f'<strong><a href="{dst}">', '<strong><a href="https://example.test/">')
        self.assertIn(dst, render(html.replace(nested, different)))
        self.assertIn("https://example.test/", render(html.replace(nested, different)))
        with_text = nested.replace('<strong>', 'Prefix <strong>')
        self.assertIn('Prefix', render(html.replace(nested, with_text)))

    def test_multiline_image_alt_preserves_figure_in_markdown(self):
        html = ('<main><article><p>' + 'Article content. ' * 25 + '</p>'
                '<figure><img src="https://example.test/plot.png" alt="Accuracy&#10; comparison "></figure>'
                '<p>Author caption.</p></article></main>')
        out = ft.extract_article_markdown(html, 'https://example.test/article')["markdown"]
        self.assertIn('![Accuracy comparison](https://example.test/plot.png)', out)

    def test_image_alt_literal_brackets_and_backslashes_are_escaped(self):
        html = ('<main><article><p>' + 'Article content. ' * 25 + '</p>'
                r'<figure><img src="https://example.test/plot.png" alt="[Accuracy] C:\plots"></figure>'
                '<p>Author caption.</p></article></main>')
        out = ft.extract_article_markdown(html, 'https://example.test/article')["markdown"]
        self.assertIn(r'![\[Accuracy\] C:\\plots](https://example.test/plot.png)', out)
        self.assertNotIn('![[Accuracy]', out)

    def test_image_url_path_parentheses_are_encoded_without_changing_query(self):
        html = ('<main><article><p>' + 'Article content. ' * 25 + '</p>'
                '<img src="/charts/image%20(6).webp?dpl=abcdef" alt="Chart">'
                '<p>Author caption.</p></article></main>')
        out = ft.extract_article_markdown(html, 'https://example.test/article')["markdown"]
        self.assertIn('![Chart](https://example.test/charts/image%20%286%29.webp?dpl=abcdef)', out)
        self.assertNotIn('image%20(6)', out)

    def test_mistral_article_technical_report_is_preserved_once(self):
        prose = 'Verified research text and results. ' * 25
        html = ('<main><article id="blogpost"><mistral-block-hero-post-example><h1>Article</h1></mistral-block-hero-post-example>'
                '<div><section class="relative w-full"><p>' + prose + '</p></section>'
                '<div><div class="p-4"><h2>Technical Report</h2><div class="prose">'
                '<p>Read the <a href="https://arxiv.org/abs/2607.20785">technical report</a>.</p></div></div>'
                '<a href="https://arxiv.org/abs/2607.20785">Report</a></div></div>'
                '<mistral-section-blog-footer>0%</mistral-section-blog-footer></article></main>')
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/example')["markdown"]
        self.assertIn('## Technical Report', out)
        self.assertIn('[technical report](https://arxiv.org/abs/2607.20785)', out)
        self.assertEqual(out.count('https://arxiv.org/abs/2607.20785'), 1)
        self.assertNotIn('0%', out)

    def test_mistral_custom_hero_and_theme_assets_preserve_labels_and_figures(self):
        prose = 'Article content and verified figures. ' * 25
        html = ('<main><article id="blogpost"><mistral-block-hero-post-example><h1>Article</h1>'
                '<p class="text-body-small text-current">September 16, 2026</p><p>Back to Blog</p></mistral-block-hero-post-example>'
                '<div><section class="relative w-full"><p>' + prose + '</p>'
                '<figure><img src="/_astro/logo-foo_ab.webp" class="dark:hidden" width="50" height="20">'
                '<img src="/_astro/logo-foo-white_xy.webp" class="hidden dark:block" width="50" height="20"></figure>'
                '<div class="aspect-square flex flex-col text-center"><img src="/foo-black.webp" class="dark:hidden" alt="connector-Foo (black)">'
                '<img src="/foo-white.webp" class="hidden dark:block" alt="connector-Foo (white)"><p>Foo</p></div>'
                '<figure><img src="/actual1.webp" alt="Data one"><img src="/actual2.webp" alt="Data two"></figure>'
                '</section></div><mistral-section-blog-footer>0%</mistral-section-blog-footer></article></main>')
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/example')["markdown"]
        self.assertIn('/_astro/logo-foo_ab.webp', out)
        self.assertNotIn('logo-foo-white', out)
        self.assertIn('Foo', out)
        self.assertNotIn('/foo-black.webp', out)
        self.assertNotIn('/foo-white.webp', out)
        self.assertIn('/actual1.webp', out)
        self.assertIn('/actual2.webp', out)
        self.assertNotIn('Back to Blog', out)
        self.assertNotIn('0%', out)

    def test_mistral_current_product_notice_is_separate_from_historical_body(self):
        prose = 'Original publication body and supporting facts. ' * 20
        html = ('<main><article id="blogpost"><section><h1>Old model</h1>'
                '<p class="text-body-small text-current">September 16, 2026</p></section>'
                '<div><div class="payload-richtext"><p><strong>Heads up: this model is deprecated</strong></p>'
                '<p>The old model is no longer maintained.</p><p><a href="/models">See current models</a></p></div></div>'
                '<div><section class="relative w-full"><p>' + prose + '</p></section></div>'
                '<mistral-section-blog-footer>0%</mistral-section-blog-footer></article></main>')
        result = ft.extract_article_markdown(html, 'https://mistral.ai/news/old-model')
        self.assertEqual(result['date'], '2026-09-16')
        self.assertTrue(result['markdown'].startswith('> **Publisher notice (current page):**'))
        self.assertIn('> **Heads up: this model is deprecated**', result['markdown'])
        self.assertIn('[See current models](https://mistral.ai/models)', result['markdown'])
        self.assertIn(prose.strip(), result['markdown'])
        self.assertNotIn('0%', result['markdown'])

    def test_mistral_nested_list_and_heading_markup_preserves_boundaries(self):
        prose = 'Article content and source evidence. ' * 25
        html = ('<main><article id="blogpost"><section><h1>Article</h1></section>'
                '<div><section class="relative w-full"><p>' + prose + '</p>'
                '<ol><li><p>Balances</p></li><li><p><ul><li>Performance</li><li>Cost</li></ul></p></li>'
                '<li><p>Next point</p></li></ol>'
                '<ul><li><p><h5 class="text-h6 font-mistral">Risk</h5>Actual explanation.</p></li></ul>'
                '<ul><li><p>Mixed lead <ul><li>Unique item</li></ul> tail</p></li></ul>'
                '</section></div></article></main>')
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/example')["markdown"]
        self.assertIn('1. Balances\n    - Performance\n    - Cost\n2. Next point', out)
        self.assertIn('- **Risk**: Actual explanation.', out)
        self.assertIn('Mixed lead', out)
        self.assertIn('Unique item', out)
        self.assertIn('tail', out)

    def test_mistral_code_widget_keeps_code_language_not_toolbar(self):
        html = ('<main><article><p>' + 'Article content. ' * 25 + '</p>'
                '<mistral-atom-code-block><div><div><span class="truncate font-code">Bash</span></div>'
                '<div class="code-surface"><pre><code>echo hello</code></pre></div><button>Copy</button>'
                '</div></mistral-atom-code-block><p>Bash is also a shell.</p></article></main>')
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/example')["markdown"]
        self.assertIn('```bash\necho hello\n```', out)
        self.assertNotIn('\nBash\n', out)
        self.assertIn('Bash is also a shell.', out)
        self.assertNotIn('Copy', out)

    def test_hf_legacy_table_qa_widget_archives_structured_example(self):
        model = {"id": "author/table-model", "author": "author", "private": False,
                 "gated": False, "cardExists": True, "pipeline_tag": "table-question-answering",
                 "widgetData": [{"text": "How many stars?", "table": {
                     "Repository": ["Tools", "Data"], "Stars": [123, 45]}}]}
        props = {"apiUrl": "https://api-inference.huggingface.co", "model": model}
        prose = "Authored content explaining model evaluation. " * 20
        def render(data, url="https://huggingface.co/blog/article"):
            widget = ("<div data-target='InferenceWidget' data-props='" + json.dumps(data)
                      + "'><p>Hosted inference API</p><p>Currently loading model</p></div>")
            body = "<main><h1>Article</h1><p>" + prose + "</p>" + widget + "<p>Author ending.</p></main>"
            return ft.extract_article_markdown(body, url)["markdown"]
        md = render(props)
        self.assertIn("[`author/table-model`](https://huggingface.co/author/table-model)", md)
        self.assertIn("Example question: How many stars?", md)
        self.assertIn("| Repository | Stars |", md)
        self.assertIn("| Tools | 123 |", md)
        self.assertNotIn("Hosted inference API", md)
        self.assertNotIn("Currently loading", md)
        self.assertIn("Author ending.", md)
        for changes in ({"author": "unknown"}, {"modelId": "other/model"}, {"private": True},
                        {"pipeline_tag": "text-generation"},
                        {"widgetData": [{"text": "Question", "table": {"A": [1,2], "B": [1]}}]}):
            bad = render(dict(props, model=dict(model, **changes)))
            self.assertNotIn("Example question:", bad)
        self.assertNotIn("Example question:", render(dict(props, apiUrl="https://other.test")))
        self.assertNotIn("Example question:", render(props, "https://other.test/blog/article"))

    def test_hf_inference_widget_archives_model_reference_not_live_status(self):
        prose = 'Authored content with benchmark measurements. ' * 20
        widget = ("<div data-target='InferenceWidget' data-props='" + json.dumps({"model":{"id":"spacy/en_core_web_sm","modelId":"spacy/en_core_web_sm"}})
                  + "'><div>Hosted inference API</div><p>This model is currently loaded and running on the Inference API.</p></div>")
        html = '<main><h1>Article</h1><p>' + prose + '</p>' + widget + '<p>Author ending.</p></main>'
        out = ft.extract_article_markdown(html, 'https://huggingface.co/blog/article')['markdown']
        self.assertIn('[`spacy/en_core_web_sm`](https://huggingface.co/spacy/en_core_web_sm)', out)
        self.assertNotIn('currently loaded', out)
        self.assertIn('Author ending.', out)
        link = '<a href="/spacy/en_core_web_sm"><code>spacy/en_core_web_sm</code></a>'
        with_link = ft.extract_article_markdown(html.replace(widget, '<div>' + link + widget + '</div>'), 'https://huggingface.co/blog/article')['markdown']
        self.assertEqual(with_link.count('[`spacy/en_core_web_sm`](https://huggingface.co/spacy/en_core_web_sm)'), 1)
        self.assertNotIn('currently loaded', with_link)
        distinct = ft.extract_article_markdown(html.replace(widget, '<div><a href="/spacy/other">another model</a>' + widget + '</div>'), 'https://huggingface.co/blog/article')['markdown']
        self.assertIn('[`spacy/en_core_web_sm`](https://huggingface.co/spacy/en_core_web_sm)', distinct)
        self.assertIn('[another model](https://huggingface.co/spacy/other)', distinct)
        other = ft.extract_article_markdown(html, 'https://example.org/blog/article')['markdown']
        self.assertIn('currently loaded', other)
        invalid = ft.extract_article_markdown(html.replace('"modelId": "spacy/en_core_web_sm"', '"modelId": "other/model"'), 'https://huggingface.co/blog/article')['markdown']
        self.assertNotIn('[`spacy/en_core_web_sm`]', invalid)

    def test_hf_setext_metadata_fence_is_repaired_only_with_structure(self):
        metadata = 'tags:\n- mteb\nmodel-index:\n- name: sample\n  results:\n  - task:\n      type: Classification\n    metrics:\n    - type: accuracy\n      value: 61.2'
        malformed = ('<h2><span>Produce <code>metadata.md</code> like this:\n```sh</span></h2>'
                     '<h2><span>' + metadata + '</span></h2>'
                     '<pre><code>Now add the metadata to your model.\n\n## Credits\n\nThank you.</code></pre>')
        text = 'Authored article body with verified benchmark evidence. ' * 20
        body = ('<main><div class="blog-content copiable-code-container prose"><h1>Article</h1>'
                '<div class="relative overflow-clip [&amp;>:last-child]:mb-0"><p>' + text + '</p>' + malformed + '</div></div></main>')
        get = lambda h,u: ft.extract_article_markdown(h,u)['markdown']
        url = 'https://huggingface.co/blog/example'
        out = get(body,url)
        self.assertIn('```sh\n---\n' + metadata + '\n---\n```',out)
        self.assertIn('\n\nNow add the metadata to your model.\n\n## Credits',out)
        self.assertNotIn('## Produce',out)
        other = get(body, 'https://example.test/blog/example')
        self.assertNotIn('```sh\n---\n' + metadata,other)
        wrong = get(body.replace('model-index:','data-index:'),url)
        self.assertIn('## Produce',wrong)

    def test_hf_blog_current_layout_preserves_only_authored_body(self):
        prose = 'Author article and concrete benchmark evidence. ' * 20
        html = ('<main><div class="blog-content copiable-code-container prose">'
                '<div><a href="/blog">Back to Articles</a></div><h1>Article</h1>'
                '<div>Published December 3, 2026 <a href="https://github.com/huggingface/blog/blob/main/article.md">Update on GitHub</a></div>'
                '<div class="relative overflow-clip [&amp;>:last-child]:mb-0"><p>' + prose + '</p>'
                '<p>Author discusses <a href="/blog">Back to Articles</a> as a UI feature.</p></div></div></main>')
        out = ft.extract_article_markdown(html, 'https://huggingface.co/blog/article')['markdown']
        self.assertTrue(out.startswith(prose.strip()))
        self.assertIn('Author discusses', out)
        self.assertNotIn('Update on GitHub', out)
        self.assertEqual(out.count('Back to Articles'), 1)
        foreign = ft.extract_article_markdown(html, 'https://example.test/blog/article')['markdown']
        self.assertIn('Update on GitHub', foreign)

    def test_mistral_speech_demo_preserves_exact_text_not_audio(self):
        prose = 'Authored article and speech model evidence. ' * 22
        data = [{"name":"Jane","title":"Engineer","dialect":"English","prompt":"Example text.","audioSample":"/private.wav"}]
        demo = ('<mistral-block-speech-emulation><script class="js-speakers-data" type="application/json">' + json.dumps(data) + '</script></mistral-block-speech-emulation>')
        workflow = ('<mistral-block-speech-workflows><div class="js-workflow-panel" data-index="0">'
                    '<h3>Support</h3><p class="text-body-small">Example description.</p>'
                    '<audio src="/private.mp3"></audio><div class="js-text-container">'
                    '<span class="js-word" data-index="0">Hello</span><span class="js-word" data-index="1"> world.</span></div>'
                    '<div class="js-speaker-wave">Jane</div></div></mistral-block-speech-workflows>')
        cascade = ('<mistral-block-speech-cascade><button class="js-lang" data-lang="French" data-prompt="Bonjour."></button></mistral-block-speech-cascade>')
        html = '<article id="blogpost"><section><h1>Article</h1></section><div><section class="relative w-full"><p>' + prose + '</p>' + demo + workflow + cascade + '</section></div></article>'
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/example')['markdown']
        self.assertIn('| Jane | Engineer | English | Example text. |', out)
        self.assertIn('Example (Jane): Hello world.', out)
        self.assertIn('| French | Bonjour. |', out)
        self.assertNotIn('/private.wav', out)
        self.assertNotIn('/private.mp3', out)
        self.assertNotIn('Example (Jane): Hello world.', ft.extract_article_markdown(html, 'https://example.test/news/example')['markdown'])

    def test_mistral_plain_text_markdown_table_not_code(self):
        prose = 'Authored model benchmark and evidence. ' * 22
        table = '<mistral-atom-code-block><span class="truncate font-code">text</span><pre>| Model | Score |\n| --- | --- |\n| A | 91 |</pre></mistral-atom-code-block>'
        html = '<article><p>' + prose + '</p>' + table + '</article>'
        self.assertIn('| Model | Score |\n| --- | --- |\n| A | 91 |', ft.extract_article_markdown(html, 'https://mistral.ai/news/example')['markdown'])
        self.assertNotIn('```text', ft.extract_article_markdown(html, 'https://mistral.ai/news/example')['markdown'])
        code = html.replace('| A | 91 |','| A | 91 |\nnot a table')
        self.assertIn('```text', ft.extract_article_markdown(code, 'https://mistral.ai/news/example')['markdown'])

    def test_mistral_quote_carousel_keeps_one_logo_and_attribution(self):
        prose = 'Authored example and context. ' * 25
        quote = ('<figure class="quote-carousel__slide" role="group" aria-roledescription="slide">'
                 '<div class="flex items-center"><img class="dark:hidden" src="/logo.png">'
                 '<img class="hidden dark:block" src="/logo-white.png"></div>'
                 '<blockquote>Firsthand customer quotation.</blockquote><figcaption>Example Author</figcaption></figure>')
        html = ('<article id="blogpost"><section><h1>Article</h1></section>'
                '<div><section class="relative w-full"><p>' + prose + '</p>' + quote + '</section></div></article>')
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/article')['markdown']
        self.assertIn('![](https://mistral.ai/logo.png)', out)
        self.assertNotIn('logo-white.png', out)
        self.assertIn('Firsthand customer quotation.', out)
        self.assertIn('Example Author', out)
        self.assertIn('logo-white.png', ft.extract_article_markdown(html.replace('quote-carousel__slide', 'another-figure'), 'https://mistral.ai/news/article')['markdown'])

    def test_mistral_authored_video_is_reference_only(self):
        prose = 'Authored example and context. ' * 25
        video = ('<section><div class="iframe-wrapper"><iframe title="YouTube video player" '
                 'src="https://www.youtube.com/embed/abcdefghijk?si=x"></iframe></div></section>')
        html = ('<article id="blogpost"><section><h1>Article</h1></section>'
                '<section class="relative w-full"><p>' + prose + '</p>' + video + '</section></article>')
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/article')['markdown']
        self.assertIn('[Watch the original video on YouTube](https://www.youtube.com/watch?v=abcdefghijk)', out)
        self.assertNotIn('iframe', out)
        current = html.replace('class="iframe-wrapper"','class="iframe-wrapper" style="aspect-ratio: 16/9"').replace('title="YouTube video player"','loading="lazy" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen')
        self.assertIn('watch?v=abcdefghijk', ft.extract_article_markdown(current, 'https://mistral.ai/news/article')['markdown'])
        tab = html.replace('class="iframe-wrapper"', 'class="overflow-hidden [&amp;_iframe]:w-full [&amp;_iframe]:h-full" style="aspect-ratio:16/9"')
        self.assertIn('watch?v=abcdefghijk', ft.extract_article_markdown(tab, 'https://mistral.ai/news/article')['markdown'])
        self.assertNotIn('watch?v=abcdefghijk', ft.extract_article_markdown(html, 'https://example.test/news/article')['markdown'])
        self.assertNotIn('watch?v=abcdefghijk', ft.extract_article_markdown(html.replace('www.youtube.com', 'youtube.com.example.net'), 'https://mistral.ai/news/article')['markdown'])

    def test_mistral_structured_chart_values_are_scoped_to_authored_figures(self):
        prose = 'Authored news article and benchmark evidence. ' * 20
        def chart(spec, component="mistral-block-chart"):
            return (f'<figure class="chart"><h3 data-chart-title>{spec["title"]}</h3>'
                    f'<{component}><script type="application/json" data-chart-spec>{json.dumps(spec)}</script>'
                    f'<span>1–5 / 5</span><button>Download SVG</button></{component}></figure>')
        table = {"type":"table", "title":"Capabilities", "rowLabel":"Model", "columns":["Text", "Video"],
                 "rows":[{"label":"A", "sublabel":"1B", "values":[True, False]}, {"label":"B", "values":["Limited", None]}]}
        wide = {"type":"table", "title":"Languages", "rowLabel":"Model", "best":"min", "value":{"suffix":"%"},
                "columns":[{"label":"Average"},{"label":"Chinese (zh)","group":"Core languages","sublabel":"CER"}],
                "rows":[{"label":"A", "values":[4.2, 2.4]}, {"label":"B", "values":[5.0, None]}]}
        bar = {"type":"bar", "title":"Accuracy", "value":{"suffix":"%"}, "categories":["A", "B"],
               "series":[{"name":"Base", "values":[81.2, None]}, {"name":"Tuned", "values":[82.0, 77]}]}
        scatter = {"type":"scatter", "title":"Cost", "x":{"label":"Cost", "prefix":"$"}, "y":{"label":"Score"},
                   "series":[{"name":"Model", "points":[{"label":"A", "x":2.5, "y":81.2, "error":0.1}]}]}
        comparison = {"type":"comparison", "title":"Comparison", "subject":"A", "opponent":"Other model", "data":[{"label":"B", "value":17, "against":8}]}
        line = {"type":"line", "title":"Trend", "x":{"label":"Year"}, "y":{"label":"Score"}, "series":[{"name":"A", "points":[{"x":1, "y":2},{"x":2, "y":3}]}]}
        html = ('<article id="blogpost"><section><h1>Article</h1></section><section class="relative w-full"><p>' + prose + '</p>' +
                chart(table, "mistral-block-chart-table") + chart(wide, "mistral-block-chart-table") + chart(bar) + chart(scatter) + chart(comparison) + chart(line) + '</section></article>')
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/benchmark')['markdown']
        self.assertIn('| A · 1B | Yes | No |', out)
        self.assertIn('| B | Limited | — |', out)
        self.assertIn('| Chinese (zh) | Core languages | CER | **2.4%** | — |', out)
        self.assertIn('| Average | — | — | **4.2%** | 5.0% |', out)
        self.assertIn('| A | 81.2% | 82.0% |', out)
        self.assertIn('| B | — | 77% |', out)
        self.assertIn('| Model | A | $2.5 | 81.2 | 0.1 |', out)
        self.assertIn('| B | 17 | 8 |', out)
        self.assertIn('| A | — | 2 | 3 |', out)
        self.assertNotIn('1–5 / 5', out)
        self.assertNotIn('Download SVG', out)
        foreign = ft.extract_article_markdown(html, 'https://example.test/news/benchmark')['markdown']
        self.assertNotIn('| A | 81.2% | 82.0% |', foreign)
        mismatch = html.replace('<h3 data-chart-title>Accuracy</h3>', '<h3 data-chart-title>Unrelated</h3>')
        self.assertNotIn('| A | 81.2% | 82.0% |', ft.extract_article_markdown(mismatch, 'https://mistral.ai/news/benchmark')['markdown'])

    def test_mistral_news_body_and_hero_date_are_scoped(self):
        prose = 'Authored news article and evidence. ' * 22
        header = ('<section><h1>Official article</h1><p>Product</p>'
                  '<p class="text-body-small text-current">September 16, 2026</p>'
                  '<p class="text-body-small text-current">By Example Author</p>'
                  '<a href="/news/">Back to Blog</a><p>Share this post</p>'
                  '<p>Copy url to clipboardCopied</p></section>')
        content = ('<div><section class="relative w-full"><p>' + prose + '</p>'
                   '<p>Share this post as part of the authored paragraph.</p>'
                   '<img src="/fig.png" alt="Figure">'
                   '<p class="text-body-small text-current">January 1, 2027</p></section></div>')
        html = '<main><article id="blogpost">' + header + content + '<mistral-section-blog-footer>0%</mistral-section-blog-footer></article></main>'
        out = ft.extract_article_markdown(html, 'https://mistral.ai/news/example')
        self.assertEqual(out['date'], '2026-09-16')
        self.assertEqual(out['byline'], 'Example Author')
        self.assertIn('Share this post as part of the authored paragraph.', out['markdown'])
        self.assertIn('![Figure](https://mistral.ai/fig.png)', out['markdown'])
        self.assertNotIn('Back to Blog', out['markdown'])
        self.assertNotIn('Copy url to clipboard', out['markdown'])
        self.assertNotIn('0%', out['markdown'])
        self.assertNotIn('September 16, 2026', out['markdown'])
        stale_metadata = '<script type="application/ld+json">{"@type":"NewsArticle","datePublished":"2026-07-16"}</script>' + html
        self.assertEqual(ft.extract_article_markdown(stale_metadata, 'https://mistral.ai/news/example')['date'], '2026-09-16')
        nested = html.replace('<img src="/fig.png" alt="Figure">',
                              '<p>Before figure.<figure><img src="/fig.png" alt="Figure"></figure><em>Caption.</em></p>')
        self.assertIn('Before figure.\n\n![Figure](https://mistral.ai/fig.png)\n\n*Caption.*',
                      ft.extract_article_markdown(nested, 'https://mistral.ai/news/example')['markdown'])
        studio = html.replace(header, header.replace('<section>', '<mistral-section-hero-studio-2>').replace('</section>', '</mistral-section-hero-studio-2>'))
        self.assertNotIn('Back to Blog', ft.extract_article_markdown(studio, 'https://mistral.ai/news/example')['markdown'])
        no_header_date = html.replace('September 16, 2026', 'Undated')
        self.assertNotEqual(ft.extract_article_markdown(no_header_date, 'https://mistral.ai/news/example')['date'], '2027-01-01')
        foreign = ft.extract_article_markdown(html, 'https://example.test/news/example')['markdown']
        self.assertIn('Back to Blog', foreign)

    def test_kimi_mintlify_update_exact_anchor_and_authored_content(self):
        url = "https://platform.kimi.com/docs/changelog"
        html = ('<main><div id="content" class="mdx-content">'
                '<p>' + 'Official introduction. ' * 25 + '</p>'
                '<div class="update" id="2026年8月"><p>八月发布记录。</p></div>'
                '<div class="update" id="2026年7月"><p>七月的独立内容。</p></div>'
                '</div><p>此页面对您有帮助吗？</p></main>')
        self.assertEqual("## 2026年8月\n\n八月发布记录。", ft._kimi_update_section(html, url, "2026年8月"))
        self.assertEqual("", ft._kimi_update_section(html, url, "2026年8月31日"))
        self.assertIsNone(ft._kimi_update_section(html, "https://example.test/docs/changelog", "2026年8月"))
        self.assertEqual("", ft._kimi_update_section(html.replace('class="update"', 'class="arbitrary"'), url, "2026年8月"))
        self.assertNotIn("此页面对您有帮助吗", ft.extract_article_markdown(html, url)["markdown"])
        self.assertIn("此页面对您有帮助吗", ft.extract_article_markdown(html, "https://example.test/docs/changelog")["markdown"])

    def test_hf_paper_metadata_recovers_authors_and_excludes_sidebar_not_discussion(self):
        import html as html_module
        import json
        paper = {"id": "2605.27209", "publishedAt": "2026-05-26T00:00:00.000Z",
                 "authors": [{"name": "Author A"}, {"name": "Author B", "user": {"name": "author-b"}},
                             {"name": "Hidden Author", "hidden": True}]}
        props = html_module.escape(json.dumps({"paper": paper}), quote=True)
        html = ('<main><div data-target="PaperContent" data-props="' + props + '">'
                '<h1>Paper title</h1><div class="flex flex-wrap items-center leading-tight">'
                '<span>Authors:</span><button>Author A</button>,<button>Author B</button></div>'
                '<p>' + 'Author abstract. ' * 25 + '</p><h3>Community</h3><p>Real comment.</p>'
                '<a href="/login?next=%2Fpapers%2F2605.27209">Add to collection</a></div>'
                '<div><p>Get this paper in your agent:</p></div></main>')
        url = "https://huggingface.co/papers/2605.27209"
        out = ft.extract_article_markdown(html, url)
        self.assertEqual("2026-05-26", out["date"])
        self.assertIn("Authors: Author A, [Author B](https://huggingface.co/author-b)", out["markdown"])
        self.assertIn("Real comment.", out["markdown"])
        self.assertNotIn("Hidden Author", out["markdown"])
        self.assertNotIn("Add to collection", out["markdown"])
        self.assertNotIn("Get this paper in your agent", out["markdown"])
        self.assertNotIn("Authors: Author A", ft.extract_article_markdown(html, "https://huggingface.co/papers/2605.27210")["markdown"])

    def test_hunyuan_research_excludes_platform_widgets_and_preserves_ordered_lists(self):
        url = "https://hunyuan.tencent.com/research/100025"
        html = ('<main><div class="blog-detail-page"><div class="blog-detail-content-wrapper">'
                '<h1>Research article</h1><p>' + 'Authored prose. ' * 30 + '</p>'
                '<ol start="3"><li>Third step</li><li>Fourth step</li></ol>'
                '<ul><li>Unordered detail</li></ul><div class="cherry-flex-toc">Fake TOC</div></div>'
                '<div class="comment-list-wrapper">Comment input 0/2000'
                '<div class="t-comment hyr-comment-list-item"><span class="hyr-comment-list-item-author__name">Reader</span>'
                '<div class="expandable-text__content">Actual discussion.</div>'
                '<span class="hyr-comment-list-item__datetime">2026-02-04</span><span class="hyr-comment-list-item__user-ip-loc">Location</span></div></div>'
                '<div class="blog-recommend">Unrelated recommendation<div class="blog-recommend-card">'
                '<a href="/research/100039">Actual related article</a></div></div></div></main>')
        result = ft.extract_article_markdown(html, url)
        self.assertEqual("", result["reason"])
        self.assertIn("3. Third step\n4. Fourth step", result["markdown"])
        self.assertIn("- Unordered detail", result["markdown"])
        self.assertIn("Reader — 2026-02-04: Actual discussion.", result["markdown"])
        self.assertIn("[Actual related article](https://hunyuan.tencent.com/research/100039)", result["markdown"])
        for junk in ("Fake TOC", "Comment input", "Unrelated recommendation", "Location"):
            self.assertNotIn(junk, result["markdown"])
        other = ft.extract_article_markdown(html, "https://example.test/research/100025")
        self.assertIn("Unrelated recommendation", other["markdown"])

    def test_longcat_rendered_blog_recovers_authored_zoom_figure_not_navigation(self):
        url = "https://longcat.ai/blog/longcat-2.0"
        base = "https://s3.meituan.net/static-prod01/com.sankuai.friday.longcat.next2p/assets/"
        html = ('<div id="app"><div class="page-root min-h-screen"><a class="site-logo" href="/">'
                '<img src="/logo.svg"></a><section><h1>LongCat release</h1>'
                '<p class="text-sm text-gray-500 mb-4">2026-06-30</p></section>'
                '<section><p>' + 'Authored article. ' * 35 + '</p><figure class="figure reveal">'
                '<button class="figure-btn"><img src="' + base + 'figure.png" alt="Official figure"></button>'
                '<figcaption>Author caption.</figcaption></figure>'
                '<button class="random"><img src="' + base + 'random.png"></button>'
                '<div class="stage-media"><video src="' + base + 'example.mp4"></video></div></section></div></div>')
        render = lambda h, u=url: ft.extract_article_markdown(h, u)
        result = render(html)
        self.assertEqual("2026-06-30", result["date"])
        self.assertIn("![Official figure](" + base + "figure.png)", result["markdown"])
        self.assertIn("Author caption.", result["markdown"])
        self.assertIn("[观看原视频](" + base + "example.mp4)", result["markdown"])
        self.assertNotIn("logo.svg", result["markdown"])
        self.assertNotIn("random.png", result["markdown"])
        self.assertNotIn("figure.png", render(html, "https://example.test/blog/longcat-2.0")["markdown"])
        self.assertNotIn("figure.png", render(html.replace("https://s3.meituan.net", "https://example.test"))["markdown"])

    def test_claude_carousel_drops_only_identical_hidden_clones(self):
        rich = '<div class="text-rich-text text-rich-text--article w-richtext">'
        item = '<div class="Testimonials-module-x__carouselItem"{}><blockquote>{}</blockquote><p>Author</p></div>'
        html = ('<main><article class="BlogPostDetail-module-x__article"><div class="ArticleLayout-module-x__wrap">'
                + rich + '<p>' + 'Author prose. ' * 30 + '</p></div><div class="Testimonials-module-x__carouselTrack">'
                + item.format(' aria-hidden="true"', 'Visible quote') + item.format('', 'Visible quote')
                + item.format(' aria-hidden="true"', 'Unique quote') + '</div>'
                '<div class="Testimonials-module-x__carouselNav">1/2</div>' + rich + '<p>Last section.</p><p><em>*Footnote text.</em></p></div></div></article></main>')
        out = ft.extract_article_markdown(html, "https://claude.com/resources/articles/example")["markdown"]
        self.assertIn(r"*\*Footnote text.*", out)
        self.assertEqual(out.count("Visible quote"), 1)
        self.assertIn("Unique quote", out)
        self.assertNotIn("1/2", out)

    def test_aria_price_table_and_hidden_benchmark_label_keep_values(self):
        html = ('<article><p>' + 'Article context. ' * 20 + '</p>'
                '<div role="table"><div role="row"><div role="columnheader">Price</div><div role="columnheader">Model</div></div>'
                '<div role="row"><div role="cell">Input</div><div role="cell">$4</div></div></div>'
                '<table><tr><th>Benchmark</th><th>Model</th></tr>'
                '<tr class="x_label-row" aria-hidden="true"><th>A</th><th></th></tr>'
                '<tr><th>A</th><td><span class="x_value">67%</span><span class="x_qualifier">with tools</span></td></tr>'
                '<tr class="x_label-row" aria-hidden="true"><th>Unique group</th><th></th></tr>'
                '<tr><th><span class="x_category">Coding</span><span class="x_benchmark">B</span></th><td>52%</td></tr></table></article>')
        out = ft.extract_article_markdown(html, "https://www.anthropic.com/news/example")["markdown"]
        self.assertIn("| Price | Model |\n| --- | --- |\n| Input | $4 |", out)
        self.assertEqual(out.count("| A |"), 1)
        self.assertIn("| A | 67% (with tools) |", out)
        self.assertIn("| Unique group |", out)
        self.assertIn("| Coding — B | 52% |", out)
        ragged=html.replace('<div role="cell">$4</div>', '')
        self.assertNotIn("| Price | Model |", ft.extract_article_markdown(ragged, "https://www.anthropic.com/news/example")["markdown"])

    def test_aria_table_with_fully_bold_header_has_strict_structure(self):
        def cell(value):
            return '<div role="cell"><div><p>' + value + '</p></div></div>'
        def row(*values):
            return '<div role="row">' + ''.join(cell(value) for value in values) + '</div>'
        html = ('<article><p>' + 'Article context. ' * 20 + '</p><div role="table">'
                + row('<strong>Phase</strong>', '<strong>Cost</strong>') + row('Planner', '$0.46') + '</div></article>')
        out = ft.extract_article_markdown(html, "https://www.anthropic.com/news/example")["markdown"]
        self.assertIn("| **Phase** | **Cost** |\n| --- | --- |\n| Planner | $0.46 |", out)
        no_header = html.replace('<strong>Phase</strong>', 'Unmarked data')
        self.assertNotIn("| --- | --- |", ft.extract_article_markdown(no_header, "https://www.anthropic.com/news/example")["markdown"])

    def test_aria_row_label_matrix_preserves_header_and_sample_counts(self):
        def row(*values):
            return '<div role="row">' + ''.join('<div role="cell"><div><p>' + v + '</p></div></div>' for v in values) + '</div>'
        html = ('<article><p>' + 'Article context. ' * 20 + '</p><div role="table">'
                + row(' ', '<strong>Traffic</strong><br/>n=10,000', '<strong>Cases<br/></strong>n=52</p><p>')
                + row('First stage', '8.5%', '6.6%') + row('Full pipeline', '0.4%', '17%') + '</div></article>')
        extract = lambda h: ft.extract_article_markdown(h, "https://www.anthropic.com/news/example")["markdown"]
        out = extract(html)
        self.assertIn('| --- | --- | --- |', out)
        self.assertIn('| First stage | 8.5% | 6.6% |', out)
        self.assertIn('n=10,000', out)
        self.assertIn('n=52', out)
        for bad in (html.replace('<strong>Traffic</strong><br/>', '<strong>Traffic</strong> '),
                    html.replace('<p> </p>', '<p>Actual data</p>'),
                    html.replace('<strong>Cases<br/></strong>', 'Cases<br/>'),
                    html.replace('First stage', ' ')):
            self.assertNotIn('| --- | --- | --- |', extract(bad))

    def test_policy_deleted_words_keep_semantics_in_article_and_rss(self):
        import crawler_llm_intel as crawler
        html = ('<article><p>' + 'Article context. ' * 20 + '</p>'
                '<ul><li>Make <del onclick="bad()">all</del> [most] models available.</li>'
                '<li>Generate <s>and grade</s> training data.</li></ul></article>')
        md = ft.extract_article_markdown(html, "https://www.anthropic.com/news/example")["markdown"]
        self.assertIn("Make <del>all</del> [most]", md)
        self.assertIn("Generate <del>and grade</del>", md)
        self.assertNotIn("onclick", md)
        rendered = crawler._md_inline("<del>old</del> `<del>literal</del>` [x](https://x.test/<del>path</del>) ![<del>alt</del>](https://x.test/a.png) <del onclick='bad'>bad</del>")
        self.assertIn("<del>old</del>", rendered)
        self.assertIn("<code>&lt;del&gt;literal&lt;/del&gt;</code>", rendered)
        self.assertEqual(rendered.count("<del>"), 1)

    def test_citation_list_labels_are_not_concatenated_with_body(self):
        html = ('<article><p>' + 'Article context. ' * 20 + '</p><h2>Footnotes</h2><ol>'
                '<li id="citation-bottom-A"><span>A</span><div><p>Alpha <em>note</em>.</p></div></li>'
                '<li id="citation-bottom-2"><span>2</span><div><p>Numeric note.</p></div></li>'
                '<li id="citation-bottom-C"><span>D</span><div><p>Different label.</p></div></li>'
                '<li><span>R</span><div><p>Ordinary list item.</p></div></li>'
                '</ol></article>')
        md = ft.extract_article_markdown(html, "https://openai.com/index/example/")["markdown"]
        self.assertIn("- **A.** Alpha *note*.", md)
        self.assertIn("2. Numeric note.", md)
        self.assertIn("3. DDifferent label.", md)
        self.assertIn("4. ROrdinary list item.", md)

    def test_standalone_cms_footnote_preserves_text_and_number(self):
        html = ('<article><p>' + 'Article context. ' * 20 + '</p>'
                '<h2>Footnotes</h2><div class="x_FootnotesList">'
                '<p id="footnote-1" class="x_FootnoteItem"><span class="x_Sup">01</span>First <em>note</em>.</p>'
                '<p id="footnote-2" class="x_FootnoteItem"><span class="x_Sup">03</span>Actual distinct identifier.</p>'
                '<p id="footnote-3"><span class="x_Sup">03</span>Ordinary number.</p>'
                '</div></article>')
        out = ft.extract_article_markdown(html, "https://www.anthropic.com/news/example")["markdown"]
        self.assertIn("1. First *note*.", out)
        self.assertIn("03Actual distinct identifier.", out)
        self.assertIn("03Ordinary number.", out)

    def test_haiku_benchmark_spacers_reference_and_footnote(self):
        html = ('<article><p>' + 'Article context. ' * 20 + '</p>'
                '<table><tr><th>Benchmark</th><th>Model A</th><th class="x_gap" aria-hidden="true"></th>'
                '<th><span>Model B</span><span class="x_reference-note">For reference</span></th></tr>'
                '<tr class="x_label-row"><th>A</th><th></th><th></th><th></th></tr>'
                '<tr class="x_under-label"><th>A</th><td>67%</td><td class="x_gap" aria-hidden="true"></td><td>50%</td></tr>'
                '<tr class="x_label-row"><th>Unique heading</th><th></th><th></th><th></th></tr>'
                '<tr class="x_under-label"><th>Other</th><td>32%</td><td class="x_gap" aria-hidden="true">real</td><td>40%</td></tr>'
                '</table><ol><li data-footnote="1"><span class="x_number">01</span><div>Official note.</div></li>'
                '<li><span class="x_number">02</span><div>Real identifier.</div></li></ol></article>')
        out = ft.extract_article_markdown(html, "https://www.anthropic.com/news/example")["markdown"]
        self.assertEqual(out.count("| A |"), 1)
        self.assertIn("| A | 67% | 50% |", out)
        self.assertIn("Model B (For reference)", out)
        self.assertIn("Unique heading", out)
        self.assertIn("real", out)
        self.assertIn("1. Official note.", out)
        self.assertIn("02Real identifier.", out)

    def test_anthropic_chart_uses_unique_matching_official_csv_only(self):
        import json
        chart={"_key":"code", "_type":"chart", "chartType":"line", "title":"Test Bench", "subtitle":"Score vs Cost",
               "xAxis":{"label":"Cost (USD)"}, "yAxis":{"label":"Score (%)"},
               "series":[{"id":"m", "name":"**Model A**"}],
               "data":"series,x,y,label,labelPlacement\nm,1.25,67.4,Low,\nm,2.00,79.3,High,hidden"}
        def html(datasets, caption="Test BenchScore vs Cost", extra=""):
            payload='\n'.join(json.dumps(d,separators=(",", ":")) for d in datasets)
            return ('<article><p>'+'Article prose. '*30+'</p><div data-type="chart"><figure><div><figcaption>'+
                    caption+'</figcaption></div><p>Author footnote.</p></figure></div>'+extra+'</article>'
                    '<script>self.__next_f.push('+json.dumps([1,payload],separators=(",", ":"))+')</script>')
        url="https://www.anthropic.com/news/example"
        result=ft.extract_article_markdown(html([chart]),url)["markdown"]
        self.assertIn("Test Bench — Score vs Cost", result)
        self.assertIn("| Model A | Low | 1.25 | 67.4 |", result)
        self.assertIn("| Model A | High | 2.00 | 79.3 |", result)
        self.assertIn("Author footnote.", result)
        self.assertNotIn("| Model A |",ft.extract_article_markdown(html([chart],"Other chart"),url)["markdown"])
        conflicting={**chart,"data":"series,x,y,label,labelPlacement\nm,3,99,Low,"}
        self.assertNotIn("| Model A |",ft.extract_article_markdown(html([chart,conflicting]),url)["markdown"])
        invalid={**chart,"data":"series,x,y,label,labelPlacement\nm,missing,99,Low,"}
        self.assertNotIn("| Model A |",ft.extract_article_markdown(html([invalid]),url)["markdown"])
        self.assertNotIn("| Model A |",ft.extract_article_markdown(html([chart]),"https://example.test/news/example")["markdown"])

    def test_anthropic_chart_resolves_adjacent_flight_csv_records(self):
        line_csv = "series,x,y,label,labelPlacement\nm,1.25,67.4,Low,hidden"
        bar_csv = "group,groupNote,series,value,error\nModèle,,m,0.52,0.130"
        line = {"_key": "line", "_type": "chart", "chartType": "line", "title": "Cost",
                "subtitle": "Score", "xAxis": {"label": "USD"}, "yAxis": {"label": "Score"},
                "series": [{"id": "m", "name": "Model"}], "data": "$ab"}
        bar = {"_key": "bar", "_type": "chart", "chartType": "bar", "title": "Behavior",
               "subtitle": "Share", "yAxis": {"label": "Share (%)"},
               "series": [{"id": "m", "name": "Modèle"}], "data": "$ac"}
        def record(k, value):
            return f"{k}:T{len(value.encode('utf8')):x}," + value
        payload = "\n".join(json.dumps(d, separators=(",", ":")) for d in [line, bar])
        records = record("ab", line_csv) + record("ac", bar_csv)
        def render(extra):
            html = ('<article><p>' + 'Meaningful article content. ' * 30 + '</p>'
                    '<div data-type="chart"><figure><figcaption>CostScore</figcaption></figure></div>'
                    '<div data-type="chart"><figure><figcaption>BehaviorShare</figcaption>'
                    '<ul class="x_legend"><li>Modèle</li></ul><p>Official error bars.</p></figure></div>'
                    '</article><script>self.__next_f.push(' +
                    json.dumps([1, payload + "\n" + extra], separators=(",", ":")) + ')</script>')
            return ft.extract_article_markdown(html, "https://www.anthropic.com/news/example")["markdown"]
        out = render(records)
        self.assertIn("| Model | Low | 1.25 | 67.4 |", out)
        self.assertIn("| Modèle | 0.52 | 0.130 |", out)
        self.assertNotIn("- Modèle", out)
        self.assertIn("Official error bars.", out)
        self.assertNotIn("| Modèle | 0.52 |", render(record("ab", line_csv) + "ac:Tffff," + bar_csv))
        self.assertNotIn("| Model | Low |", render(records + record("ab", line_csv)))
        self.assertEqual(ft._flight_text_records(records), {"ab": line_csv, "ac": bar_csv})
        self.assertEqual(ft._flight_text_records(record("ab", line_csv) + record("ab", line_csv)), {"ab": None})

    def test_anthropic_video_preserves_original_link_and_authored_poster_only(self):
        video = "https://assets.claude.com/" + "a" * 40 + ".mp4"
        poster = "https://assets.claude.com/" + "b" * 40 + ".jpg?w=1080"
        invalid = "https://other.example/" + "c" * 40 + ".mp4"
        html = ('<main id="main-content"><p>' + 'Article context. ' * 25 + '</p>'
                f'<video muted src="{video}" poster="{poster}" aria-label="Authored demo"></video>'
                f'<video src="{invalid}" poster="{poster}"></video>'
                '</main><footer><video src="' + video + '"></video></footer>')
        out = ft.extract_article_markdown(html, "https://www.anthropic.com/example")["markdown"]
        self.assertIn(f"![Authored demo]({poster})", out)
        self.assertEqual(out.count(f"[Authored demo]({video})"), 1)
        self.assertNotIn(invalid, out)
        self.assertNotIn("<video", out)
        unrelated = ft.extract_article_markdown(html, "https://other.example/article")["markdown"]
        self.assertNotIn(f"[Authored demo]({video})", unrelated)

    def test_feature_duplicate_dropcap_and_word_spans_use_verified_text(self):
        html = ('<head><meta property="og:title" content="The Situation Report">'
                '<meta name="twitter:title" content="The Situation Report"></head><article>'
                '<h1><span>The</span><span>situation</span><span>report</span></h1>'
                '<p><span class="x_dropCap" aria-hidden="true">S</span><span class="x_srOnly">S</span>'
                '<span class="x_smallCaps">ince May,</span> ' + 'the report contains real information. ' * 20 + '</p>'
                '<p><span class="x_dropCap" aria-hidden="true">A</span><span class="x_srOnly">B</span> unique content.</p></article>')
        out = ft.extract_article_markdown(html, "https://www.anthropic.com/features/example")
        self.assertEqual(out["title"], "The Situation Report")
        self.assertIn("Since May,", out["markdown"])
        self.assertNotIn("SSince", out["markdown"])
        self.assertIn("AB unique content.", out["markdown"])
        conflicting = html.replace('name="twitter:title" content="The Situation Report"', 'name="twitter:title" content="Different title"')
        self.assertEqual(ft.extract_article_markdown(conflicting, "https://www.anthropic.com/features/example")["title"], "Thesituationreport")

    def test_accessible_carousel_pagination_does_not_remove_authored_numbers(self):
        html = ('<article><p>' + 'Meaningful article content. ' * 25 + '</p><p>01/07</p>'
                '<div role="group" aria-label="Carousel controls" class="x-carousel-controls">'
                '<div aria-live="polite"><span>01</span><span>/</span><span>07</span></div></div>'
                '<p>After the carousel.</p></article>')
        out = ft.extract_article_markdown(html, "https://www.anthropic.com/news/example")["markdown"]
        self.assertEqual(out.count("01/07"), 1)
        self.assertNotIn("01\n\n/\n\n07", out)
        self.assertIn("After the carousel.", out)

    def test_claude_article_single_section_keeps_authored_testimonial_interlude(self):
        url = "https://claude.com/resources/articles/example"
        prose = '<div class="text-rich-text text-rich-text--article w-richtext"><p>' + 'Author prose. ' * 25 + '</p></div>'
        testimonial = ('<div class="BlogPostDetail-module-x__testimonials"><div class="Testimonials-module-x__carouselTrack">'
                       '<div class="Testimonials-module-x__carouselItem" aria-hidden="true"><blockquote>Real quote</blockquote><p>Named speaker</p></div>'
                       '<div class="Testimonials-module-x__carouselItem"><blockquote>Real quote</blockquote><p>Named speaker</p></div></div>'
                       '<div class="Testimonials-module-x__carouselNav">1/4</div></div>')
        html = ('<main><article class="BlogPostDetail-module-x__article"><div class="ArticleLayout-module-x__wrap">'
                + prose + '<div class="ArticleLayout-module-x__interlude">' + testimonial + '</div></div>'
                '<section class="RelatedPosts-module-x__root"><p>External recommendation.</p>'
                + testimonial.replace('Real quote', 'Unrelated quote') + '</section></article></main>')
        out = ft.extract_article_markdown(html, url)["markdown"]
        self.assertEqual(out.count("Real quote"), 1)
        self.assertIn("Named speaker", out)
        self.assertNotIn("Unrelated quote", out)
        self.assertNotIn("External recommendation", out)
        self.assertNotIn("1/4", out)
        non_interlude = html.replace("ArticleLayout-module-x__interlude", "other-widget")
        self.assertNotIn("Real quote", ft.extract_article_markdown(non_interlude, url)["markdown"])

    def test_claude_article_multi_section_keeps_author_testimonials(self):
        url = "https://claude.com/resources/articles/example"
        rich = '<div class="text-rich-text text-rich-text--article w-richtext">'
        html = ('<main><article class="BlogPostDetail-module-x__article">'
                '<header><h1>Announcement</h1><div class="BlogPostDetail-module-x__subheading">Official deck</div></header>'
                '<div class="ArticleLayout-module-x__wrap"><nav>Chapter links</nav>' + rich + '<p>'
                + 'First author section. ' * 20 + '</p></div><div class="ArticleLayout-module-x__interlude">'
                '<blockquote>Customer quote.</blockquote><p>Named author.</p></div>' + rich
                + '<h2>Get started</h2><p>Last author section.</p></div></div>'
                '<section class="RelatedPosts-module-x__root"><h2>Related posts</h2><p>Unrelated recommendation.</p></section></article></main>')
        out = ft.extract_article_markdown(html, url)["markdown"]
        for text in ("Official deck", "First author section", "Customer quote", "Named author", "Last author section"):
            self.assertIn(text, out)
        for text in ("Unrelated recommendation", "Chapter links"):
            self.assertNotIn(text, out)

    def test_claude_article_keeps_authored_deck_not_header_navigation(self):
        url = "https://claude.com/resources/articles/example"
        html = ('<main><article class="BlogPostDetail-module-x__article"><header>'
                '<h1>Announcement</h1><div class="text-rich-text BlogPostDetail-module-x__subheading">'
                '<p>Beta is available on Pro and Max.\u200d<span aria-hidden="true">Hidden helper</span></p></div>'
                '<nav>Related navigation</nav></header>'
                '<div class="text-rich-text text-rich-text--article w-richtext"><p>'
                + 'Author prose. ' * 30 + '<strong>\u200d</strong><br>\u200d</p></div></article></main>')
        out = ft.extract_article_markdown(html, url)["markdown"]
        self.assertNotIn('\u200d', out)
        self.assertTrue(out.startswith("Beta is available on Pro and Max."))
        self.assertNotIn("Hidden helper", out)
        self.assertNotIn("Related navigation", out)
        self.assertNotIn("Beta is available", ft.extract_article_markdown(html.replace("__subheading", "__sidebar"), url)["markdown"])
        self.assertNotIn("Beta is available", ft.extract_article_markdown(html, "https://example.test/blog/example")["markdown"])

    def test_claude_blog_alias_retains_authored_callouts_and_matching_video(self):
        url = "https://claude.com/blog/example"
        html = ('<main><article class="BlogPostDetail-module-x__article">'
                '<div class="ArticleLayout-module-x__wrap"><div class="text-rich-text text-rich-text--article w-richtext"><p>'
                + 'Author prose. ' * 20 + '</p><aside class="ArticleBlocks-module-x__tip"><div><h3 class="ArticleBlocks-module-x__tipTitle">Owner story</h3>'
                '<p class="ArticleBlocks-module-x__tipParagraph">Real case details.</p></div></aside>'
                '<aside><h3>Unrelated sidebar</h3><p>Do not keep.</p></aside>'
                '<aside class="ArticleBlocks-module-x__tip"><p>Missing structure.</p></aside>'
                '<figure><div class="Video-module-x__youtubeEmbed" data-youtube-id="abcdefghijk">'
                '<iframe src="https://www.youtube-nocookie.com/embed/abcdefghijk?rel=0"></iframe></div><figcaption>Original demonstration</figcaption></figure>'
                '</div></div><section><h2>Unrelated recommendation</h2></section></article></main>')
        out = ft.extract_article_markdown(html, url)["markdown"]
        for text in ("Owner story", "Real case details.", "Original demonstration", "https://www.youtube.com/watch?v=abcdefghijk", "https://i.ytimg.com/vi/abcdefghijk/maxresdefault.jpg"):
            self.assertIn(text, out)
        for text in ("Unrelated sidebar", "Missing structure", "Unrelated recommendation"):
            self.assertNotIn(text, out)
        mismatch = html.replace("/embed/abcdefghijk?", "/embed/lmnopqrstuv?")
        self.assertNotIn("https://www.youtube.com/watch", ft.extract_article_markdown(mismatch, url)["markdown"])
        self.assertNotIn("https://i.ytimg.com/vi/", ft.extract_article_markdown(mismatch, url)["markdown"])

    def test_aws_tech_article_boundary_and_compact_author_attribution(self):
        html = ('<main><h2 class="lb-h5 blog-title"><a href="/blogs/machine-learning/">Artificial Intelligence</a></h2>'
                '<article class="blog-post" typeof="TechArticle"><h1>Real headline</h1>'
                '<section class="blog-post-content lb-rtxt"><p>Actual article paragraph. ' + 'The source article explains this example in full. ' * 20 + '</p>'
                '<h2>About the authors</h2><footer>'
                '<div class="blog-author-box"><div class="blog-author-image"><img src="/portrait.jpg"></div><h3>First <a href="/profile">Author</a></h3><p>Repeated biography.</p></div>'
                '<div class="blog-author-box"><h3>Second Author</h3><p>Other biography.</p></div></footer>'
                '</section><footer><h3>Unrelated footer</h3></footer></article></main>')
        md = ft.extract_article_markdown(html, "https://aws.amazon.com/blogs/machine-learning/example/")["markdown"]
        for expected in ("# Real headline", "Actual article paragraph.", "## About the authors", "- First Author", "- Second Author"):
            self.assertIn(expected, md)
        for excluded in ("Artificial Intelligence", "portrait.jpg", "biography", "Unrelated footer"):
            self.assertNotIn(excluded, md)
        other = ft.extract_article_markdown(html, "https://example.com/blogs/machine-learning/example/")["markdown"]
        self.assertNotIn("- First Author", other)

    def test_aws_wordpress_nested_author_footer_only_after_author_heading(self):
        url = "https://aws.amazon.com/blogs/machine-learning/example/"
        prefix = ('<article class="blog-post" typeof="TechArticle"><h1>Guide</h1>'
                  '<section class="blog-post-content lb-rtxt"><div class="mceTemp"><p>' + 'Source paragraph. ' * 40 + '</p>')
        cards = ('<footer><div class="blog-author-box"><div class="blog-author-image"><img src="/portrait.jpg"></div>'
                 '<h3 class="lb-h4">First Name</h3><p>Biography.</p></div>'
                 '<div class="blog-author-box"><h3 class="lb-h4">Second Name</h3><p>Biography.</p></div></footer>')
        suffix = '</div></section><footer><h3>Unrelated footer</h3></footer></article>'
        html = prefix + '<h2>About the authors</h2>' + cards + suffix
        md = ft.extract_article_markdown(html, url)["markdown"]
        self.assertIn("## About the authors\n\n- First Name\n- Second Name", md)
        self.assertNotIn("portrait.jpg", md)
        self.assertNotIn("Biography.", md)
        for changed in (html.replace('About the authors', 'Related reading'),
                        html.replace('class="mceTemp"', 'class="other"'),
                        html.replace('class="blog-author-box"', 'class="other"', 1)):
            self.assertNotIn("- First Name", ft.extract_article_markdown(changed, url)["markdown"])

    def test_html_grouped_table_header_flattens_without_shifting_rows(self):
        html = ('<article><p>' + 'Article body paragraph. ' * 35 + '</p><table>'
                '<tr><td rowspan="2"><b>Dimension</b></td><td rowspan="2"><b>Metric</b></td><td colspan="2"><b>Scenarios</b></td></tr>'
                '<tr><td><b>RAG</b></td><td><b>Tools</b></td></tr>'
                '<tr><td rowspan="2"><b>Quality</b></td><td>accuracy</td><td>✓</td><td></td></tr>'
                '<tr><td>relevance</td><td></td><td>✓</td></tr></table></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertIn("**Scenarios**\n\n| **Dimension** | **Metric** | **RAG** | **Tools** |", md)
        self.assertIn("| **Quality** | relevance |  | ✓ |", md)
        negative = ft.extract_article_markdown(html.replace("<b>RAG</b>", "RAG"), "https://example.com/article")["markdown"]
        self.assertIn("| **Dimension** | **Metric** | **Scenarios** |", negative)
        # AWS CMS uses p/span wrappers around fully bold header labels.
        wrapped = html.replace("<b>", '<p><span style="color: #fff"><b>').replace("</b>", "</b></span></p>")
        md = ft.extract_article_markdown(wrapped, "https://example.com/article")["markdown"]
        self.assertIn("**Scenarios**\n\n| **Dimension** | **Metric** | **RAG** | **Tools** |", md)
        self.assertIn("| **Quality** | relevance |  | \u2713 |", md)
        mixed = wrapped.replace("<b>RAG</b>", "<b>RAG</b> plain")
        md = ft.extract_article_markdown(mixed, "https://example.com/article")["markdown"]
        self.assertIn("| **Dimension** | **Metric** | **Scenarios** |", md)

    def test_legacy_katex_aligned_table_uses_exact_trailing_tex(self):
        tex = r"\begin{aligned}\hat{S} &= F A B \\ &= X Y Z \end{aligned}"
        html = ('<article><p>' + 'Article context. ' * 35 + '</p>'
                '<p><span class="katex-display"><span class="katex"><span class="katex-mathml">'
                '<math display="block"><mtable><mtr><mtd><mi>S</mi></mtd></mtr></mtable>'
                + tex.replace("&", "&amp;") + '</math></span>'
                '<span class="katex-html" aria-hidden="true">DUPLICATED GLYPH</span></span></span></p></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertIn("$$" + tex + "$$", md)
        self.assertNotIn("DUPLICATED GLYPH", md)
        self.assertEqual(md.count(tex), 1)
        negative = html.replace(tex.replace("&", "&amp;"), "ordinary text")
        md = ft.extract_article_markdown(negative, "https://example.com/article")["markdown"]
        self.assertNotIn("$$ordinary text$$", md)

    def test_legacy_katex_align_and_multiline_display_preserve_tex(self):
        # Older HF sanitizes annotation tags; raw TeX follows MathML directly.
        for tag, tex in [("mtable", "\\begin{align*}\n a &= b \\\\n c &= d\n\\end{align*}"),
                         ("mtable", "\\begin{align}\n a &= b\n\\end{align}"),
                         ("mrow", "\\begin{pmatrix}\n a \\\\n b\n\\end{pmatrix}")]:
            with self.subTest(tag=tag, tex=tex):
                html = ('<article><p>' + 'Article context. ' * 35 + '</p>'
                        '<p><span class="katex-display"><span class="katex"><span class="katex-mathml">'
                        '<math display="block"><' + tag + '><mi>GLYPH</mi></' + tag + '>'
                        + tex.replace("&", "&amp;") + '</math></span>'
                        '<span class="katex-html" aria-hidden="true">DUPLICATED GLYPH</span></span></span></p></article>')
                md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
                self.assertIn("$$" + tex + "$$", md)
                self.assertEqual(md.count(tex), 1)
                self.assertNotIn("GLYPH", md)
                negative = html.replace(tex.replace("&", "&amp;"), "ordinary text")
                self.assertNotIn("$$ordinary text$$", ft.extract_article_markdown(negative, "https://example.com/article")["markdown"])

    def test_inline_code_with_single_authored_anchor_keeps_link(self):
        html = ('<article><p>' + 'Article context. ' * 35 + '</p>'
                '<p>Run <code><a href="https://example.com/file.ipynb">file.ipynb</a></code> now.</p>'
                '<p><code>prefix <a href="https://example.com/other">other</a></code></p></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertIn("Run [`file.ipynb`](https://example.com/file.ipynb) now.", md)
        self.assertIn("`prefix other`", md)
        self.assertNotIn("[`prefix other`]", md)

    def test_inline_code_preserves_explicit_ascii_space_delimiters(self):
        html = ('<article><p>' + 'Article context. ' * 35 + '</p>'
                '<ol><li>Split with <code>|</code>, <code>-</code>, or <code> </code>.</li></ol>'
                '<p>Two spaces: <code>  </code>.</p><p>Empty <code></code> element.</p>'
                '<p>Formatting <code>\n\t</code> only.</p></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertIn("1. Split with `|`, `-`, or ` `.", md)
        self.assertIn("Two spaces: `  `.", md)
        self.assertNotIn("Empty ``", md)
        self.assertNotIn("Formatting ` `", md)

    def test_nested_list_keeps_multiline_code_blocks_and_following_steps(self):
        html = ('<article><p>' + 'Article context. ' * 35 + '</p>'
                '<ol><li>Checks<ul><li><p>Load the model.</p>'
                '<pre><code class="language-python"><span>if ready:</span>\n    load()\nverify()\n</code></pre>'
                '<p>If errors occur, review them.</p></li><li>Visibility: <code>public</code>.</li></ul></li>'
                '<li>Continue.</li></ol></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertIn("        ```\n        if ready:\n            load()\n        verify()\n        ```", md)
        self.assertLess(md.index("verify()"), md.index("If errors occur"))
        self.assertLess(md.index("If errors occur"), md.index("Visibility: `public`"))
        self.assertIn("2. Continue.", md)
        self.assertEqual(len(ft._qc_code_blocks(md)), 1)

    def test_nested_list_keeps_following_authored_paragraphs_after_steps(self):
        html = ('<article><p>' + 'Article context. ' * 35 + '</p><ol start="3">'
                '<li><strong>Storage</strong><br>Two operations:<ul>'
                '<li>Copy raw data</li><li>Extract metadata</li></ul>'
                '<p>For example:</p><p><strong>metadata.json</strong></p></li>'
                '<li>Next step<ul><li>Ordinary nested item</li></ul></li></ol></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertIn("3. **Storage**\n    Two operations:", md)
        self.assertLess(md.index("Two operations:"), md.index("- Copy raw data"))
        self.assertLess(md.index("- Extract metadata"), md.index("For example:"))
        self.assertLess(md.index("For example:"), md.index("**metadata.json**"))
        self.assertIn("4. Next step\n    - Ordinary nested item", md)

    def test_nested_lists_keep_intervening_authored_paragraphs_in_order(self):
        html = ('<article><p>' + 'Article context. ' * 35 + '</p><ul>'
                '<li>Three stages:<ul><li>First operation</li></ul>'
                '<p>Next, evaluate:</p><ul><li>Second operation</li></ul>'
                '<p>Finally, validate:</p><ul><li>Third operation</li></ul>'
                '</li><li>Adjacent item</li></ul></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        order = ["Three stages:", "- First operation", "Next, evaluate:",
                 "- Second operation", "Finally, validate:", "- Third operation", "- Adjacent item"]
        self.assertEqual([md.index(x) for x in order], sorted(md.index(x) for x in order))
        self.assertIn("    Next, evaluate:", md)
        self.assertIn("    Finally, validate:", md)

    def test_standalone_code_paragraph_preserves_explicit_html_line_breaks(self):
        html = ('<article><p>' + 'Article context. ' * 35 + '</p>'
                '<p><code>Stack Name: example<br>\n    Region: us-east-1<br>\n    Parameter: value</code></p>'
                '<p>Use <code>x<br>y<br>z</code> here.</p>'
                '<p><code>single command</code></p></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertIn("```\nStack Name: example\nRegion: us-east-1\nParameter: value\n```", md)
        self.assertIn("Use `xyz` here.", md)
        self.assertIn("`single command`", md)
        self.assertEqual(md.count("```"), 2)
        other = html.replace("<br>\n    Region", "<span>\n    Region</span>", 1)
        self.assertNotIn("```", ft.extract_article_markdown(other, "https://example.com/article")["markdown"])

    def test_explicit_multiline_code_after_paragraph_break_keeps_commands_separate(self):
        html = ('<article><p>' + 'Article context. ' * 35 + '</p>'
                '<p>Run the three steps:<br><code>tool first<br>\n  tool second<br>\n  tool third</code></p>'
                '<p>Use <code>x<br>y<br>z</code> here.</p></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertIn("Run the three steps:\n\n```\ntool first\ntool second\ntool third\n```", md)
        self.assertIn("Use `xyz` here.", md)

    def test_aws_centered_wordpress_image_is_separate_from_text(self):
        html = ('<article class="blog-post" typeof="TechArticle"><h1>Guide</h1>'
                '<section class="blog-post-content lb-rtxt"><p>' + 'Body sentence. ' * 40 +
                '<img class="wp-image-146150 aligncenter" src="/diagram.png" alt="" width="800" height="476"></p>'
                '<p>Inline <img src="/icon.png" alt="icon"> text.</p></section></article>')
        md = ft.extract_article_markdown(html, "https://aws.amazon.com/blogs/machine-learning/example/")["markdown"]
        self.assertIn("Body sentence.\n\n![](https://aws.amazon.com/diagram.png)", md)
        self.assertIn("Inline ![icon](https://aws.amazon.com/icon.png) text.", md)
        other = ft.extract_article_markdown(html, "https://example.com/blogs/machine-learning/example/")["markdown"]
        self.assertNotIn("Body sentence.\n\n![](https://example.com/diagram.png)", other)

    def test_jina_explicit_single_tab_bars_restore_all_source_values(self):
        html = ('<article class="article"><section class="gh-content"><p>' + 'Article context. ' * 20 + '</p>'
                '<figure class="fig-plate--rebuilt" data-fig-plate="1" data-fig-kind="chart" aria-label="Model latency">'
                '<div class="fig-chart--bars" role="figure" aria-label="Original chart note"><div><span class="fig-chart__readout-name">v3.5</span><span class="fig-chart__readout-values">0.072 s</span></div>'
                '<button role="tab" class="fig-chart__tab" aria-selected="true">Mean latency</button><div class="fig-chart__rows">'
                '<button class="fig-chart__row" aria-label="v3.5: 0.072 s">active</button><button class="fig-chart__row" aria-label="v3: 0.075 s">other</button></div></div>'
                '<img src="https://cms.jina.ai/content/images/2026/08/example.png" alt="Original chart"><figcaption>Original benchmark caption.</figcaption></figure></section></article>')
        extract = lambda h: ft.extract_article_markdown(h, "https://jina.ai/news/example")["markdown"]
        out = extract(html)
        self.assertIn("| Model | Latency (s) |", out)
        self.assertIn("| v3.5 | 0.072 |", out)
        self.assertIn("| v3 | 0.075 |", out)
        self.assertIn("![Original chart]", out)
        self.assertIn("Original benchmark caption.", out)
        self.assertIn("Original chart note", out)
        self.assertNotIn("v3.50.072", out)
        for bad in (html.replace('v3: 0.075 s','missing'), html.replace('0.072 s</span>','0.100 s</span>'), html.replace('Mean latency</button>', 'Mean latency</button><button role="tab" class="fig-chart__tab" aria-selected="false">P99</button>')):
            self.assertNotIn("| Model | Latency (s) |", extract(bad))

    def test_cloudflare_changelog_feedback_widget_not_last_entry(self):
        html = ('<article><p>' + 'Article context. ' * 20 + '</p><h2>2024-04-11</h2>'
                '<p>Add AI native binding</p><p>A real article asks: Was this helpful?</p>'
                '<astro-island component-url="/_astro/FeedbackPrompt.abc123.js"><div id="feedback-form-content"><p>Was this helpful?</p><button>Yes</button></div></astro-island></article>')
        md = ft.extract_article_markdown(html, "https://developers.cloudflare.com/workers-ai/changelog/")["markdown"]
        self.assertEqual(md.count("Was this helpful?"), 1)
        self.assertIn("A real article asks: Was this helpful?", md)
        self.assertIn("Add AI native binding", md)

    def test_legacy_minimax_hero_dedup_keeps_actual_cta_links(self):
        url = "https://www.minimax.cn/news/example"
        html = ('<main><div><div>2026-01-23</div><h1>Speech “Demo”</h1><div>'
                '<a href="https://platform.minimax.cn/docs/example"><p>API guide</p><svg><path/></svg></a></div></div>'
                '<div><img src="https://filecdn.minimax.chat/public/example.png" alt="Cover"></div>'
                '<div class="text-brand-1 m-0 p-0 lg:w-[768px]"><div><h2>Speech "Demo"</h2><p>' + 'Article prose. ' * 25 + '</p></div></div></main>')
        result = ft.extract_article_markdown(html, url)
        self.assertEqual(result["date"], "2026-01-23")
        self.assertIn("[API guide](https://platform.minimax.cn/docs/example)", result["markdown"])
        self.assertIn("![Cover]", result["markdown"])
        self.assertNotIn('# Speech “Demo”', result["markdown"])
        self.assertIn('## Speech "Demo"', result["markdown"])
        other = html.replace('Speech "Demo"', 'Different heading')
        self.assertIn('# Speech “Demo”', ft.extract_article_markdown(other, url)["markdown"])

    def test_claude_authored_embeds_keep_labels_and_exact_json(self):
        url = "https://claude.com/resources/articles/example"
        html = ('<main><article class="BlogPostDetail-module-x__article"><div class="text-rich-text text-rich-text--article w-richtext"><p>'
                + 'Article context. ' * 25 + '</p><div data-html-embed="" class="HtmlEmbed-module-x__embed">'
                '<div class="sd-k">Getting started</div><div class="sd-kv"><div><b>Prerequisites</b><div>None.</div></div>'
                '<div><b>Leading indicator</b><div>Time to <code>intent.md</code>.</div></div></div>'
                '<div class="sd-vs"><div class="sd-old"><small>Traditional</small>Manual process.</div><div class="sd-new"><small>AI-native</small>Review first.</div></div>'
                '<div class="sd-side sd-ex"><div style="white-space:pre;font-family:monospace">{\n  "enabled": true\n}</div></div>'
                '<div class="sd-res"><a href="https://example.test/docs">Read docs<small>example.test/docs</small></a></div>'
                '</div></div></article></main>')
        out = ft.extract_article_markdown(html, url)["markdown"]
        for text in ("Prerequisites", "None.", "Leading indicator", "`intent.md`", "Traditional", "Manual process.", "AI-native", "Review first.", '{\n  "enabled": true\n}', "[Read docs](https://example.test/docs)"):
            self.assertIn(text, out)
        self.assertNotIn("TraditionalManual", out)
        self.assertNotIn("Read docsexample.test", out)
        other = html.replace('data-html-embed=""', '')
        self.assertNotIn("**Prerequisites**: None.", ft.extract_article_markdown(other, url)["markdown"])

    def test_claude_richtext_excludes_related_cards_but_keeps_author_cta_and_video(self):
        url = "https://claude.com/resources/articles/async-tools"
        vid = "https://assets.claude.com/" + "a" * 40 + ".mp4"
        html = ('<main><article class="BlogPostDetail-module-scss-module__hash__article">'
                '<div class="text-rich-text text-rich-text--article w-richtext"><p>' + 'Author prose. ' * 35
                + '</p><video class="Video-module-scss-module__hash__player" src="' + vid
                + '" aria-label="Original demo"></video><p>Author CTA</p><p>\u200d</p></div>'
                '<section><h2>Related posts</h2><p>Unrelated cards</p></section></article>'
                '<section><p>Newsletter signup</p></section></main>')
        render = lambda h, u=url: ft.extract_article_markdown(h, u)["markdown"]
        result = render(html)
        self.assertIn("[Watch original video: Original demo](" + vid + ")", result)
        self.assertIn("Author CTA", result)
        self.assertNotIn("Related posts", result)
        self.assertNotIn("Newsletter signup", result)
        self.assertNotIn("\u200d", result)
        self.assertIn("Related posts", render(html, "https://example.test/resources/articles/async-tools"))
        self.assertIn("Related posts", render(html.replace("text-rich-text--article", "generic")))
        self.assertNotIn("Watch original video", render(html.replace("assets.claude.com", "example.test")))

    def test_anthropic_news_cover_preserves_only_exact_first_party_hero(self):
        url = "https://www.anthropic.com/news/example"
        image = "https://assets.claude.com/" + "a" * 40 + ".jpg?w=2560"
        html = ('<main id="main-content"><header class="hash_Header"><div class="hash_Cover">'
                '<img class="hash_CoverImage" src="' + image + '" alt="Official cover"></div>'
                '<img src="https://example.test/avatar.png"></header><article><p>'
                + 'Author prose. ' * 40 + '</p></article></main>')
        render = lambda h, u=url: ft.extract_article_markdown(h, u)["markdown"]
        self.assertIn("![Official cover](" + image + ")", render(html))
        self.assertNotIn("avatar.png", render(html))
        self.assertNotIn(image, render(html, "https://example.test/news/example"))
        self.assertNotIn(image, render(html.replace("hash_CoverImage", "avatar")))

    def test_dataeye_article_boundary_cover_lead_and_static_video(self):
        url = "https://www.shuyanai.com/blogs/29"
        vid = "https://ico.shuyanai.com/backend/p/a541ebd9-eb7a-4ed7-b193-881b4d33444e.mp4"
        html = ('<main><article class="flex flex-col gap-8"><img src="/cover.png">'
                '<div><span aria-hidden="true">“</span><p>Lead text</p></div>'
                '<div class="prose prose-stone"><p>' + 'Author content. ' * 30 + '</p>'
                '<video controls="true" src="' + vid + '"></video>'
                '<video controls="true" src="https://example.test/other.mp4"></video>'
                '<p><a href="https://platform.shuyanai.com/），接着正文">https://platform.shuyanai.com/），接着正文</a></p>'
                '<p>Author ending.</p></div></article><section><h2>继续阅读</h2>'
                '<p>Unrelated recommendations</p><h2>准备好使用 AI 创造？</h2></section></main>')
        render = lambda h, u=url: ft.extract_article_markdown(h, u)["markdown"]
        out = render(html)
        self.assertIn("Lead text", out)
        self.assertIn("https://www.shuyanai.com/cover.png", out)
        self.assertIn("[观看原视频](" + vid + ")", out)
        self.assertIn("[https://platform.shuyanai.com/](https://platform.shuyanai.com/)），接着正文", out)
        self.assertIn("Author ending.", out)
        self.assertNotIn("“", out)
        self.assertNotIn("继续阅读", out)
        self.assertNotIn("other.mp4", out)
        self.assertNotIn("[观看原视频]", render(html, "https://example.test/blogs/29"))
        self.assertNotIn("[观看原视频]", render(html.replace("prose prose-stone", "arbitrary")))

    def test_deepseek_docs_body_excludes_markdown_menu_toc_and_empty_heading_anchor(self):
        page = "https://api-docs.deepseek.com/zh-cn/news/news260424"
        html = ('<main><article><div class="doc-markdown-action"><a href="news260424.md">打开 Markdown</a></div>'
                '<div class="theme-doc-markdown markdown"><h1>Announcement</h1><p>' + 'Body content. ' * 25
                + '</p><h2 id="section">Details<a class="hash-link" href="#section">\u200b</a></h2>'
                '<img src="/zh-cn/img/test.png"><p><a href="https://example.test/article">real link</a></p></div>'
                '<ul class="table-of-contents table-of-contents__left-border"><li><a href="#section">Details</a></li></ul></article></main>')
        out = ft.extract_article_markdown(html, page)["markdown"]
        self.assertNotIn("打开 Markdown", out)
        self.assertNotIn("hash-link", out)
        self.assertNotIn("\u200b", out)
        self.assertEqual(out.count("Details"), 1)
        self.assertIn("https://api-docs.deepseek.com/zh-cn/img/test.png", out)
        self.assertIn("[real link](https://example.test/article)", out)
        self.assertIn("打开 Markdown", ft.extract_article_markdown(html, "https://example.test/news/news260424")["markdown"])
        self.assertIn("打开 Markdown", ft.extract_article_markdown(html.replace("theme-doc-markdown markdown", "author-text"), page)["markdown"])

    def test_ai21_numbered_code_strips_only_explicit_sequential_gutters(self):
        card = ('<div class="ai21c"><div class="h"><i class="d"></i></div><pre><code>'
                '<i class="n">1</i><i class="k">x = </i>42\n<i class="n">2</i>\n'
                '<i class="n">3</i>    <i class="v">print(x)</i></code></pre></div>')
        html = ('<main><article class="post-content c-content"><p>' + 'Article content. ' * 25 + '</p>'
                + card + '<p>Author ending.</p></article></main>')
        page = "https://www.ai21.com/blog/teel-turbo-efficient-execution-library"
        render = lambda h, u=page: ft.extract_article_markdown(h, u)["markdown"]
        self.assertIn("x = 42\n\n    print(x)", render(html))
        self.assertIn("1x = 42", render(html.replace('class="ai21c"', 'class="ordinary"')))
        self.assertIn("1x = 42", render(html.replace('class="n">3', 'class="n">4')))
        self.assertIn("1x = 42", render(html, "https://example.test/blog/article"))

    def test_ai21_interactive_figures_preserve_labels_and_original_link(self):
        page = "https://www.ai21.com/blog/frozen-dither-faster-rl-training"
        dither = ('<div id="aoa-dither"><div class="dth-card"><h2>Author title</h2>'
                  '<p class="dth-pitch">Author explanation.</p><div class="dth-ctl"><button>Play</button>'
                  '<input type="range"><span>start</span></div><svg id="aoa-dither-svg" role="img" aria-label="Weight chart"></svg>'
                  '<div class="dth-title">Timeline label</div><svg id="aoa-dither-chart" role="img" aria-label="Timeline"></svg>'
                  '</div></div><p>Figure 1: Author caption.</p>')
        chart = ('<div id="aoa-fd3" role="group" aria-label="Four validation charts"><div class="fd3-card">'
                 '<div class="fd3-head"><div class="fd3-hd">Chart title</div><button class="fd3-replay">Replay</button></div>'
                 '<div class="fd3-key">FDRTN</div><div class="fd3-grid">'
                 + ''.join(f'<svg id="fd3-{k}" role="img" aria-label="Measured {k}"></svg>' for k in ("TL","TR","BL","BR"))
                 + '</div><div class="fd3-note">Source: original experiments.</div></div></div><p>Figure 3: Author caption.</p>')
        html = ('<main><article class="post-content c-content"><p>' + 'Article content. ' * 25 + '</p>'
                + dither + chart + '<p>Author ending.</p></article></main>')
        render = lambda x, u=page: ft.extract_article_markdown(x, u)["markdown"]
        out = render(html)
        self.assertIn(f'[View original interactive figure]({page}#aoa-dither)', out)
        self.assertIn(f'[View original interactive figure]({page}#aoa-fd3)', out)
        for k in ("TL","TR","BL","BR"):
            self.assertIn(f'- Measured {k}', out)
        for text in ("Author explanation.", "Figure 1: Author caption.", "Source: original experiments.", "Figure 3: Author caption.", "Author ending."):
            self.assertIn(text, out)
        for text in ("start", "Timeline label", "FDRTN", "Replay", "<svg"):
            self.assertNotIn(text, out)
        self.assertNotIn('#aoa-dither)', render(html.replace('type="range"', 'type="text"')))
        self.assertNotIn('#aoa-fd3)', render(html.replace('aria-label="Measured TL"', '')))
        self.assertNotIn('View original interactive figure', render(html, "https://example.test/blog/article"))

    def test_ai21_copyable_cache_key_grid_becomes_static_list(self):
        grid = ('<div class="ai21-wrap"><div class="ai21-copy-wrap"><button class="ai21-cbtn" onclick="bad()">Copy</button></div>'
                '<div class="ai21-grid"><div class="ai21-col-code"><span>val_0</span><span>(gen_0)</span></div>'
                '<div class="ai21-col-comment"># first <span>validation</span></div>'
                '<div class="ai21-col-code"><span>fix_0</span><span>(val_0(gen_0))</span></div>'
                '<div class="ai21-col-comment"># fix consuming validation</div></div></div>')
        html = ('<main><article class="post-content c-content"><p>' + 'Article content. ' * 25 + '</p>'
                + grid + '<p>Author ending.</p></article></main>')
        render = lambda x, u="https://www.ai21.com/blog/caching-in-agentic-llm-pipelines/": ft.extract_article_markdown(x, u)["markdown"]
        out = render(html)
        self.assertIn('- `val_0(gen_0)` — first validation', out)
        self.assertIn('- `fix_0(val_0(gen_0))` — fix consuming validation', out)
        self.assertNotIn('Copy', out)
        self.assertNotIn('onclick', out)
        self.assertNotIn('- `val_0(gen_0)`', render(html.replace('ai21-col-comment', 'author-note')))
        self.assertNotIn('- `val_0(gen_0)`', render(html, 'https://example.test/blog/article'))

    def test_ai21_responsive_figure_groups_keep_mobile_details_and_overview_link(self):
        base = "https://www.ai21.com/wp-content/uploads/"
        desktop = (f'<div class="wp-block-image hidden-mobile"><figure><a href="{base}overview-full.webp">'
                   f'<img src="{base}overview.webp"></a><figcaption>Figure 1: Results.</figcaption></figure></div>')
        detail1 = f'<div class="wp-block-image hidden-desktop"><figure><img src="{base}detail1.webp"></figure></div>'
        detail2 = (f'<div class="wp-block-image hidden-desktop"><figure><img src="{base}detail2.webp">'
                   '<figcaption>Figure 1: Results.</figcaption></figure></div>')
        html = ('<main><article class="post-content c-content"><p>' + 'Article content. ' * 25 + '</p>'
                + desktop + detail1 + detail2 + '<p>Author ending.</p></article></main>')
        render = lambda x, u="https://www.ai21.com/blog/query-dependent-chunking/": ft.extract_article_markdown(x, u)["markdown"]
        out = render(html)
        self.assertIn(f'[View desktop overview]({base}overview-full.webp)', out)
        self.assertNotIn(f'{base}overview.webp', out)
        self.assertIn(f'{base}detail1.webp', out)
        self.assertIn(f'{base}detail2.webp', out)
        self.assertEqual(out.count('Figure 1: Results.'), 1)
        other = html.replace(detail2, detail2.replace('Figure 1: Results.', 'Different author caption.'))
        self.assertIn(f'{base}overview.webp', render(other))
        self.assertIn(f'{base}overview.webp', render(html.replace(detail1, '<p>Author paragraph.</p>'+detail1)))
        self.assertIn(f'{base}overview.webp', render(html, 'https://example.test/blog/article'))

    def test_ai21_wordpress_author_video_is_a_static_safe_link(self):
        page = "https://www.ai21.com/blog/jamba-3b-vs-qwen3-4b/"
        video = "https://player.vimeo.com/video/1137614403?h=481d2e7fe4&dnt=1&app_id=122963&autoplay=1"
        frame = f'<iframe src="{video}" allow="autoplay; fullscreen"></iframe>'
        body = ('<main><article class="post-content c-content"><h1>Demo</h1><p>'
                + 'Article content. ' * 25 + '</p><figure class="wp-block-embed">'
                + '<div class="wp-block-embed__wrapper">' + frame + '</div></figure>'
                + '<p>Author caption.</p></article>' + frame + '</main>')
        render = lambda html, url=page: ft.extract_article_markdown(html, url)["markdown"]
        out = render(body)
        self.assertEqual(out.count('[Watch video](https://player.vimeo.com/video/1137614403?h=481d2e7fe4&dnt=1)'), 1)
        self.assertIn('Author caption.', out)
        self.assertNotIn('autoplay=1', out)
        self.assertNotIn('iframe', out)
        self.assertIn('[Watch video]', render(body.replace('post-content c-content', 'entry-content')))
        self.assertNotIn('[Watch video]', render(body, 'https://elsewhere.test/blog/demo'))
        self.assertNotIn('[Watch video]', render(body.replace('post-content c-content', 'other')))
        self.assertNotIn('[Watch video]', render(body.replace(video, video + '&redirect=evil')))
        self.assertNotIn('[Watch video]', render(body.replace('player.vimeo.com', 'player.vimeo.com.evil.test')))
        yt = '<iframe src="https://www.youtube.com/embed/HVywbsZ-Qe4?feature=oembed" allowfullscreen></iframe>'
        self.assertIn('[Watch video](https://www.youtube.com/embed/HVywbsZ-Qe4)', render(body.replace(frame, yt)))
        timed = yt.replace('feature=oembed', 'start=3&amp;feature=oembed')
        self.assertIn('[Watch video](https://www.youtube.com/embed/HVywbsZ-Qe4?start=3)', render(body.replace(frame, timed)))
        self.assertNotIn('[Watch video]', render(body.replace(frame, timed.replace('start=3', 'start=evil'))))
        self.assertNotIn('[Watch video]', render(body.replace(frame, '<pre>' + frame + '</pre>')))

    def test_ai21_wordpress_list_label_and_empty_emphasis(self):
        page = "https://www.ai21.com/blog/annual-soc-2-report/"
        html = ('<main><article class="post-content c-content"><h1>Report</h1><p>'
                + 'Article content. ' * 25 + '<strong>\u200d</strong></p>'
                + '<ol><li><strong>Verified Trust<br></strong>Annual review</li>'
                + '<li><strong>Real <br> label</strong> retained</li></ol></article></main>')
        out = ft.extract_article_markdown(html, page)["markdown"]
        self.assertIn('1. **Verified Trust**: Annual review', out)
        self.assertIn('Real \n label', out)
        self.assertNotIn('**\u200d**', out)
        outside = ft.extract_article_markdown(html, 'https://example.test/blog/report')["markdown"]
        self.assertNotIn('**Verified Trust**: Annual review', outside)

    def test_ai21_wordpress_button_cards_and_cta_are_not_article_figures(self):
        page = "https://www.ai21.com/blog/introducing-jamba-reasoning-3b/"
        icon = "https://www.ai21.com/wp-content/uploads/hf.svg"
        target = "https://huggingface.co/ai21labs/model"
        card = (f'<div class="cards-list"><a class="card" href="{target}"><div class="card__grid"></div>'
                '<div class="card__body"><figure class="card__image">'
                f'<img src="{icon}" alt="Hugging Face icon"></figure><div class="card__text">Hugging Face</div>'
                '<div class="card__link"></div></div></a></div>')
        promo = ('<figure class="wp-block-image post-content-cta"><a href="https://www.ai21.com/custom-ai-systems/">'
                 '<img src="https://www.ai21.com/wp-content/uploads/promo.png" alt="Learn more about models">'
                 '</a></figure>')
        html = ('<main><article class="post-content c-content"><h1>Model</h1><p>'
                + 'Article content. ' * 25 + '</p>' + card + promo + '<p>Author ending.</p></article></main>')
        render = lambda x, u=page: ft.extract_article_markdown(x, u)["markdown"]
        out = render(html)
        self.assertIn(f'[Hugging Face]({target})', out)
        self.assertNotIn(icon, out)
        self.assertNotIn('promo.png', out)
        self.assertIn('Author ending.', out)
        demo = html.replace("custom-ai-systems/", "contact-sales/").replace(
            "Learn more about models", "Looking for enterprise AI? Book a demo")
        self.assertNotIn("promo.png", render(demo))
        self.assertIn("promo.png", render(demo.replace("contact-sales/", "blog/demo/")))
        self.assertIn("promo.png", render(demo.replace("post-content-cta", "author-diagram")))
        self.assertIn('promo.png', render(html.replace('post-content-cta', 'author-diagram')))
        self.assertIn('promo.png', render(html.replace('</a></figure>', '</a><figcaption>Author note.</figcaption></figure>')))
        self.assertIn(icon, render(html.replace('Hugging Face icon', 'Author diagram')))
        self.assertIn(icon, render(html, 'https://example.test/blog/model'))

    def test_qwen_audio_archive_requires_verified_unique_cell_alignment(self):
        from ops.qwen_audio_archive import recover_tables
        src = "https://qianwen-res.oss-cn-beijing.aliyuncs.com/demo.wav"
        official = ('<table><tr><th>Clock</th><th>Sample</th></tr>'
                    '<tr><td>00:33</td><td><div class="AudioPlayer--a TableAudioPlayer--b">'
                    '<div class="audioFileContentInfoTime--t"><div>00:10</div></div>'
                    '<div class="audioFileContentSwitch--s"><audio class="audioFileItem-player" '
                    f'src="{src}"></audio></div></div></td></tr></table>')
        old = "| Clock | Sample |\n| --- | --- |\n| 00:33 | 00:04 |"
        result, links = recover_tables("Intro.\n\n"+old+"\n\nAuthor.", [official], {src})
        self.assertEqual(links, 1)
        self.assertIn(f"| 00:33 | [试听]({src}) |", result)
        self.assertTrue(result.endswith("\n\nAuthor."))
        for ambiguous in (old + "\n\n" + old, old.replace("00:33", "00:45"),
                          chr(96) * 3 + "\n\n" + old + "\n\n" + chr(96) * 3):
            with self.assertRaises(ValueError):
                recover_tables(ambiguous, [official], {src})
        with self.assertRaises(ValueError):
            recover_tables(old, [official], set())

    def test_direct_and_lazy_figure_images_survive_html_extraction(self):
        html = (
            "<main><article><h1>Figures</h1><p>" + "Article body. " * 24 + "</p>"
            '<figure><img src="/one.png" alt="First graph">'
            '<a href="/enlarged"><picture><img data-src="two.png" alt="Second graph"></picture></a>'
            '<figcaption>Two measurements from the same experiment.</figcaption></figure>'
            '<p><img alt="Missing chart"><img src=""></p></article></main>'
        )
        md = ft.extract_article_markdown(html, "https://x.example/blog/post")["markdown"]
        self.assertIn("![First graph](https://x.example/one.png)", md)
        self.assertIn("[![Second graph](https://x.example/blog/two.png)](https://x.example/enlarged)", md)
        self.assertIn("Two measurements from the same experiment.", md)
        self.assertIn("![Missing chart]()", md)
        self.assertNotIn("![]()", md)

    def test_article_publication_date_rejects_related_cards_and_thread_dates(self):
        url = "https://huggingface.co/blog/vendor/actual"
        body = ('<aside><a href="/blog/vendor/related"><time dateTime="2026-12-18">Related</time></a></aside>'
                '<article><h1>Actual article</h1><p>' + "Real content. " * 30 + '</p></article>')
        def structured(target, day):
            data = {"@type": "SocialMediaPosting", "url": target, "datePublished": day,
                    "dateCreated": "2026-12-12", "dateModified": "2026-12-22"}
            return '<script type="application/ld+json">' + json.dumps(data) + '</script>'
        unrelated = structured(url + "-another", "2026-12-19")
        actual = structured(url, "2026-12-21T18:12:39.347Z")
        self.assertEqual(ft.extract_article_markdown(unrelated + body, url)["date"], "")
        self.assertEqual(ft.extract_article_markdown(unrelated + actual + body, url)["date"], "2026-12-21")
        self.assertEqual(ft.extract_article_markdown(actual + structured(url, "2026-12-20") + body, url)["date"], "")
        self.assertEqual(ft.extract_article_markdown(body.replace("dateTime=", 'itemprop="dateModified" dateTime='), url)["date"], "")

    def test_dtmaas_date_uses_publication_label_not_effective_date_or_sidebar(self):
        url = "https://maas.antdigital.com/dt-maas-docs/updates/model-free-ending"
        title = "模型退出免费期公告"
        header = '<head><title>' + title + '</title></head>'
        sidebar = '<aside><p>发布时间：2026 年 12 月 28 日</p></aside>'
        meta = '<p>发布时间：2026 年 12 月 23 日<br>影响产品：DTMaaS<br>生效时间：北京时间 2027 年 1 月 4 日 10:00</p>'
        body = '<h2>变更内容</h2><p>' + "公告说明与原始价格。" * 30 + '</p>'
        def extract(metadata, target=url, head=header, rest=body):
            html = head + sidebar + '<main><div class="markdown"><h1>' + title + '</h1>' + metadata + rest + '</div></main>'
            return ft.extract_article_markdown(html, target)["date"]
        self.assertEqual(extract(meta), "2026-12-23")
        self.assertEqual(extract(meta.replace("发布时间", "生效时间")), "")
        self.assertEqual(extract(meta.replace("12 月 23 日", "2 月 31 日")), "")
        self.assertEqual(extract(meta, head='<head><title>另一篇公告</title></head>'), "")
        self.assertEqual(extract(meta, head="<head><title>模型 退出免费期公告</title></head>"), "2026-12-23")
        self.assertEqual(extract(meta, target="https://maas.antdigital.com/dt-maas-docs/token-plan"), "")
        self.assertEqual(extract('<p>变更通知</p>', rest=body + meta), "")
        self.assertEqual(extract(meta.replace("影响产品：DTMaaS", "发布时间：2026 年 12 月 24 日")), "")

    def test_openai_publication_date_uses_plain_article_heading_and_business_hero(self):
        related = '<a href="/index/another"><time class="text-nowrap" dateTime="2026-11-19">Related</time></a>'
        prose = '<p>' + "Real content. " * 30 + '</p>'
        older = ('<article><div class="wrap-break-word"><p class="mb-6 text-meta text-primary-60">December 21, 2026</p>'
                 '<h1>Article</h1></div>' + prose + related + '</article>')
        self.assertEqual(ft.extract_article_markdown(related + older, "https://openai.com/index/story/")["date"], "2026-12-21")
        business = ('<article><div data-article-hero-copy-region="meta"><span class="text-meta text-primary-60">December 10, 2026</span></div>'
                    '<h1 data-article-hero-copy-region="headline">Article</h1>' + prose + related + '</article>')
        self.assertEqual(ft.extract_article_markdown(related + business, "https://openai.com/business/learn/story/")["date"], "2026-12-10")
        self.assertEqual(ft.extract_article_markdown(related + business.replace("December 10, 2026", "Case study"),
                                                     "https://openai.com/business/learn/story/")["date"], "")

    def test_openai_older_case_study_date_uses_exact_structured_article(self):
        url = "https://openai.com/index/case-study/"
        canonical = '<link rel="canonical" href="' + url + '">'
        article = '<article><h1>Case study</h1><p>' + "Substantive case study. " * 30 + '</p></article>'
        def flight(records):
            return '<script>self.__next_f.push(' + json.dumps([1, json.dumps(records, separators=(",", ":"))]) + ')</script>'
        record = {"slug": "index/case-study", "publicationDateText": "October 11, 2023", "pageType": "Article"}
        other = dict(record, slug="index/related", publicationDateText="December 21, 2026")
        extract = lambda html, origin=url: ft.extract_article_markdown(html, origin)["date"]
        self.assertEqual(extract(canonical + article + flight([other, record])), "2023-10-11")
        self.assertEqual(extract(canonical + article + flight([other])), "")
        self.assertEqual(extract(canonical + article + flight([record, dict(record, publicationDateText="October 12, 2023")])), "")
        self.assertEqual(extract(canonical + article + flight([dict(record, pageType="Landing")])), "")
        self.assertEqual(extract(canonical + article + flight([dict(record, publicationDateText="February 31, 2023")])), "")
        self.assertEqual(extract(article + flight([record])), "")
        self.assertEqual(extract(canonical + article + flight([record]), "https://openai.com/index/other/"), "")
        self.assertEqual(extract(canonical + article + flight([record]), url + "#another-record"), "")
        self.assertEqual(extract(canonical.replace("https://openai.com/", "https://user@openai.com/") + article + flight([record])), "")
        self.assertEqual(extract(canonical + article + flight([record]), "https://example.test/index/case-study/"), "")
        standalone = "https://openai.com/contributions/"
        stand_canonical = canonical.replace(url, standalone)
        self.assertEqual(extract(stand_canonical + article + flight([dict(record, slug="contributions")]), standalone), "2023-10-11")
        self.assertEqual(extract(stand_canonical + article + flight([dict(record, slug="other")]), standalone), "")

    def test_openai_video_asset_mislabeled_as_image_becomes_link(self):
        prose = '<p>' + "Real content. " * 35 + '</p>'
        video = '<img src="https://cdn.openai.com/ctf-cdn/demo.mp4?w=3840&amp;q=90&amp;fm=webp" alt="Video demonstration">'
        image = '<img src="https://cdn.openai.com/ctf-cdn/diagram.png?w=3840" alt="Diagram">'
        other = '<img src="https://example.test/demo.mp4" alt="Other">'
        raw = '<article><h1>Story</h1>' + prose + '<figure>' + video + '</figure>' + image + other + '</article>'
        output = ft.extract_article_markdown(raw, "https://openai.com/index/story/")["markdown"]
        self.assertIn("[Video demonstration](https://cdn.openai.com/ctf-cdn/demo.mp4)", output)
        self.assertNotIn("![Video demonstration]", output)
        self.assertIn("![Diagram](https://cdn.openai.com/ctf-cdn/diagram.png?w=3840)", output)
        self.assertIn("![Other](https://example.test/demo.mp4)", output)

    def test_openai_external_link_retains_label_but_not_browser_hint(self):
        prose = '<p>' + "Real content. " * 35 + '</p>'
        link = '<p><a href="https://example.com/report" target="_blank"><span>Report</span><span class="sr-only">(opens in a new window)</span></a></p>'
        other = '<p><a href="https://example.com/other" target="_blank"><span>Other</span><span class="sr-only"> essential label</span></a></p>'
        raw = '<article><h1>Story</h1>' + prose + link + other + '</article>'
        output = ft.extract_article_markdown(raw, "https://openai.com/index/story/")["markdown"]
        self.assertIn("[Report](https://example.com/report)", output)
        self.assertNotIn("(opens in a new window)", output)
        self.assertIn("essential label", output)
        self.assertIn("(opens in a new window)", ft.extract_article_markdown(raw, "https://example.test/index/story/")["markdown"])

    def test_openai_article_hero_uses_visible_canonical_title_and_publication_date(self):
        html = ('<main><article><div data-article-hero-copy-region="meta">'
                '<p class="text-meta text-primary-100">2026年9月8日</p></div><h1 data-article-hero-copy-region="headline"><span>'
                '<span class="sr-only">图像更新</span>'
                '<span aria-hidden="true">图像更新<span data-letter-index="1"><img src="/spr.png"></span></span>'
                '</span></h1><p>' + "Article body. " * 20 + '</p>'
                '<p><img src="/result.png" alt="Result"><time datetime="2026-12-18">Dec 18, 2026</time></p>'
                '</article></main>')
        zh = "https://openai.com/zh-Hans-CN/index/test/"
        output = ft.extract_article_markdown(html, zh)
        self.assertEqual(output["title"], "图像更新")
        self.assertEqual(output["date"], "2026-09-08")
        self.assertIn("# 图像更新", output["markdown"])
        self.assertNotIn("/spr.png", output["markdown"])
        self.assertIn("/result.png", output["markdown"])
        english = html.replace("2026年9月8日", "November 4, 2026")
        self.assertEqual(ft.extract_article_markdown(english, "https://openai.com/index/test/")["date"], "2026-11-04")
        self.assertEqual(ft.extract_article_markdown(html.replace("2026年9月8日", "2030年2月31日"), zh)["date"], "")
        only = html.replace('<span class="sr-only">图像更新</span>', "")
        self.assertIn("/spr.png", ft.extract_article_markdown(only, zh)["markdown"])
        self.assertIn("/spr.png", ft.extract_article_markdown(html, "https://other.test/zh-Hans-CN/index/test/")["markdown"])

    def test_anthropic_feature_preserves_letter_text_and_real_reused_hero_image(self):
        html = ('<main><article><section class="hash_hero">'
                '<div class="hash_loadingBar" aria-hidden="true"><div class="hash_loadingTrack"></div>'
                '<span class="hash_loadingText">Loading0%</span></div>'
                '<h1 class="hash_textTitle"><span class="hash_letterSpan">'
                '<img class="hash_letterImg" src="/bike.webp" alt=""><span>Project</span></span>'
                '<span class="hash_letterSpan"> Deal</span></h1><p class="hash_postedDate">posted: April 24</p>'
                '</section><p>' + "Article body. " * 20 + '</p>'
                '<p><img src="/bike.webp" alt="Broken bicycle"></p></article></main>')
        origin = "https://www.anthropic.com/features/project-deal"
        result = ft.extract_article_markdown(html, origin)
        self.assertEqual(result["title"], "Project Deal")
        self.assertIn("# Project Deal", result["markdown"])
        self.assertIn("posted: April 24", result["markdown"])
        self.assertIn("![Broken bicycle](https://www.anthropic.com/bike.webp)", result["markdown"])
        self.assertEqual(result["markdown"].count("/bike.webp"), 1)
        self.assertNotIn("Loading0%", result["markdown"])
        alternate = html.replace('aria-hidden="true"', 'aria-hidden="false"')
        self.assertIn("Loading0%", ft.extract_article_markdown(alternate, origin)["markdown"])
        self.assertEqual(ft.extract_article_markdown(html, "https://elsewhere.test/features/project-deal")["markdown"].count("/bike.webp"), 2)

    def test_openai_language_artwork_is_not_an_article_heading_or_figure(self):
        html = (
            '<main><article><h1>'
            '<span aria-hidden="true" data-language-artwork="true"><img src="/art.png">[COBOL]</span>'
            '<span>Advancing coding in low-resource programming languages</span></h1><p>'
            + "Article body describing the published evaluation. " * 10 +
            '</p><p><img src="/figure.png" alt="Evaluation"></p></article></main>'
        )
        result = ft.extract_article_markdown(html, "https://openai.com/index/coding")
        self.assertEqual(result["title"], "Advancing coding in low-resource programming languages")
        self.assertIn("# " + result["title"], result["markdown"])
        self.assertNotIn("/art.png", result["markdown"])
        self.assertIn("![Evaluation](https://openai.com/figure.png)", result["markdown"])
        other = ft.extract_article_markdown(html, "https://example.test/index/coding")
        self.assertIn("[COBOL]", other["title"])

    """正文抽取（密度选主块 + markdown 化 + 硬失败判定），golden fixtures 冻结输入。"""

    FIX = ROOT / "tests" / "fixtures" / "articles"

    def _read(self, name):
        return (self.FIX / name).read_text(encoding="utf-8")

    def test_longform_golden(self):
        r = ft.extract_article_markdown(self._read("longform.html"), "https://vendor.example/p")
        self.assertEqual(r["reason"], "")
        self.assertEqual(r["title"], "发布 GPT-6")
        expected = (self.FIX / "longform.expected.md").read_text(encoding="utf-8").strip()
        self.assertEqual(r["markdown"].strip(), expected)

    def test_nested_ordered_and_unordered_list_steps_preserve_hierarchy(self):
        html = '<article><h1>Fork maintenance</h1><p>' + "Routine instructions. " * 20 + '</p>'
        html += '<ol start="3"><li>Run checks<ul><li>Test <code>unit</code></li><li>Review</li></ul></li><li>Ship</li></ol></article>'
        md = ft.extract_article_markdown(html, "https://cohere.com/blog/fork")["markdown"]
        self.assertIn("3. Run checks\n    - Test `unit`\n    - Review\n4. Ship", md)
        self.assertNotIn("Run checksTest", md)

    def test_explicit_css_tables_preserve_headers_body_and_footer_without_guessing(self):
        prefix = "<html><article><h1>Workload pricing</h1><p>" + "A real inference workload. " * 20 + "</p>"
        grid = """<div class="table w-full text-left">
        <div class="table-header-group"><div class="table-row"><div class="table-cell">Workload</div><div class="table-cell">Break-even</div></div></div>
        <div class="table-row-group"><div class="table-row"><div class="table-cell">Query</div><div class="table-cell">20 | 29</div></div></div>
        <div class="table-footer-group"><div class="table-row"><div class="table-cell">Long doc</div><div class="table-cell"><a href="https://example.com/pricing">4 RPM</a></div></div></div></div>"""
        suffix = "<p>Actual authored conclusion remains.</p></article></html>"
        result = ft.extract_article_markdown(prefix + grid + suffix, "https://cohere.com/blog/workload")["markdown"]
        self.assertIn("| Workload | Break-even |", result)
        self.assertIn(r"| Query | 20 \| 29 |", result)
        self.assertIn("| Long doc | [4 RPM](https://example.com/pricing) |", result)
        self.assertIn("Actual authored conclusion remains.", result)
        for invalid in (grid.replace('table-header-group', 'grid'), grid.replace('<div class="table-cell">20 | 29</div>', '')):
            md = ft.extract_article_markdown(prefix + invalid + suffix, "https://cohere.com/blog/workload")["markdown"]
            self.assertNotIn("| Workload | Break-even |", md)
            self.assertIn("Long doc", md)
            self.assertIn("4 RPM", md)

    def test_underlined_table_values_and_caption_breaks_keep_semantic_formatting(self):
        html = """<html><article><h1>Supported languages</h1><p>""" + "A document parsing model supports many languages. " * 12 + """</p>
        <table><tr><th>Script family</th><th>Languages</th></tr>
        <tr><td>Latin</td><td>English, <u onclick="bad()">Dutch</u></td></tr></table>
        <p><strong><br/>Table 1. Languages.</strong> New languages are underlined.</p>
        <p><em><br/>Note.</em> Read the table.</p></article></html>"""
        result = ft.extract_article_markdown(html, "https://cohere.com/blog/languages")
        md = result["markdown"]
        self.assertIn("| Latin | English, <u>Dutch</u> |", md)
        self.assertIn("**Table 1. Languages.** New languages are underlined.", md)
        self.assertIn("*Note.* Read the table.", md)
        self.assertNotIn("onclick", md)
        self.assertNotIn("**\n", md)

    def test_cohere_article_drops_rotating_footer_and_restores_verified_video(self):
        html = """<html><head><title>Interview</title><meta property="article:published_time" content="2026-12-17"/></head><body>
        <main><p>Dec 17, 2026</p><p>1 minute read</p><h1>Interview</h1>
        <article><p>""" + "This is an authored interview about enterprise AI. " * 10 + """</p>
        <h2>Read this next</h2><p>An authored section must remain.</p>
        <button aria-label="Play video"><img src="https://img.youtube.com/vi/Ht3alEjbk78/maxresdefault.jpg" alt="Video thumbnail"/></button>
        <button aria-label="Play video"><img src="https://img.youtube.com/vi/abcdefghijk/maxresdefault.jpg"/></button></article>
        <section aria-label="Read this next"><p>ROTATING RECOMMENDATION</p></section></main>
        <script>const video = "https://www.youtube.com/watch?v=Ht3alEjbk78";</script></body></html>"""
        r = ft.extract_article_markdown(html, "https://cohere.com/blog/interview")
        self.assertIn("authored section", r["markdown"])
        self.assertIn("[Watch the original video](https://www.youtube.com/watch?v=Ht3alEjbk78)", r["markdown"])
        self.assertNotIn("abcdefghijk", r["markdown"])
        self.assertNotIn("ROTATING RECOMMENDATION", r["markdown"])

    def test_cohere_audio_samples_restore_only_first_party_embedded_media(self):
        good = "https://cdn.sanity.io/files/project/prod/sample.wav"
        bad = "https://cdn.sanity.io.evil.test/sample.wav"
        html = '<article><h1>Speech recognition</h1><p>' + "Speech transcription sample. " * 20 + '</p>'
        html += f'<h2>Example one</h2><audio controls aria-label="Audio" src="{good}"/><h2>Example two</h2><audio controls src="{bad}"/></article>'
        md = ft.extract_article_markdown(html, "https://cohere.com/blog/speech")["markdown"]
        self.assertIn(f"## Example one\n\n[Listen to the original audio]({good})\n\n## Example two", md)
        self.assertNotIn(bad, md)

    def test_cohere_mux_demos_require_matching_count_and_rendered_source(self):
        ids = ["VideoA123", "VideoB456"]
        cms = json.dumps([{"_type":"mux.video","asset":{"_id":"a"+i,"playbackId":i}} for i in ids], separators=(",",":"))
        flight = '<script>self.__next_f.push([1,' + json.dumps(cms) + '])</script>'
        html = '<html><article><h1>Video demos</h1><p>' + "Video intelligence research. " * 20 + '</p><video/><p>First example.</p><video/><p>Second example.</p></article></html>' + flight
        r = ft.extract_article_markdown(html, "https://cohere.com/blog/video")
        for i in ids:
            self.assertIn("https://player.mux.com/watch/" + i, r["markdown"])
        mismatch = html.replace('<video/>','<video src="https://stream.mux.com/Unexpected.m3u8"/>',1)
        other = ft.extract_article_markdown(mismatch, "https://cohere.com/blog/video")
        self.assertNotIn("player.mux.com", other["markdown"])
        extra = html.replace("<video/>","<video/><video/>",1)
        self.assertNotIn("player.mux.com", ft.extract_article_markdown(extra,"https://cohere.com/blog/video")["markdown"])
        poster = "https://cdn.sanity.io/images/example/article/preview.png?w=1920"
        with_poster = html.replace("<video/>", '<video poster="' + poster + '"/>', 1)
        md = ft.extract_article_markdown(with_poster, "https://cohere.com/blog/video")["markdown"]
        self.assertIn("![Video preview](" + poster + ")", md)
        self.assertLess(md.index(poster), md.index("https://player.mux.com/watch/" + ids[0]))
        foreign = with_poster.replace("cdn.sanity.io", "example.invalid")
        self.assertNotIn("example.invalid", ft.extract_article_markdown(foreign, "https://cohere.com/blog/video")["markdown"])


    def test_deepinfra_related_widget_and_code_copy_button_are_not_article_content(self):
        html = ('<meta property="og:image" content="https://deepinfra.com/blog/hero.png"/>'
                '<main><h1>Integration guide</h1><img src="/blog/hero.png" alt="Integration guide"/>'
                '<p>' + "The model is available with an API. " * 20 + '</p>'
                '<pre><code>print("copy")</code><div class="copy-button">copy</div></pre>'
                '<h2>Related articles</h2><p>Author-curated links and recommendations.</p>'
                '<div class="MuiContainer-root"><span>Related articles</span><div class="MuiGrid-container">'
                '<a href="/blog/unrelated"><img src="/blog/unrelated.png"/>Unrelated news</a></div>'
                '<div><a href="/blog">View all</a></div></div></main>')
        md = ft.extract_article_markdown(html, "https://deepinfra.com/blog/guide")["markdown"]
        self.assertIn('print("copy")', md)
        self.assertNotIn('print("copy")copy', md)
        self.assertIn("Author-curated links", md)
        self.assertNotIn("Unrelated news", md)
        self.assertNotIn("unrelated.png", md)
        self.assertIn("https://deepinfra.com/blog/hero.png", md)

    def test_grok_standard_benchmark_labels_preserve_explicit_numeric_rows(self):
        for title in ("GPQA", "USAMO 2025", "HMMT 2025", "AIME’25", "ARC-AGI-2"):
            table = ft._grok_accessible_score_table(title + ": Model A w/ Python 88.4, Model B 87.5")
            self.assertIn("| Model A w/ Python | 88.4 |", table)
            self.assertIn("| Model B | 87.5 |", table)
        self.assertIsNone(ft._grok_accessible_score_table("GPQA: Model A 88.4, Model B"))
        self.assertIsNone(ft._grok_accessible_score_table("Order summary: Item A 2, Item B 3"))

    def test_inference_article_scope_metrics_and_theme_logos(self):
        hero = ('<span><span><img alt="Company" width="100" height="50" src="/assets/acme-light-cropped-abcd.svg"></span>'
                '<span><img alt="Company" width="100" height="50" src="/assets/acme-dark-cropped-efgh.svg"></span></span>')
        body = ('<main><article class="docs-prose">' + hero + '<p>' + 'Authored context. ' * 25 + '</p>'
                '<h2 id="results"><a href="#results" aria-hidden="true" tabindex="-1">#</a>Results</h2>'
                '<dl><div><dt>17x</dt><dd>Cheaper inference</dd></div><div><dt>3x</dt><dd>Lower latency</dd></div></dl>'
                '<h2 id="details"><a href="#other" aria-hidden="true" tabindex="-1">#</a>Details</h2>'
                '</article><section><h2>Related reading</h2><p>Unrelated sidebar recommendation.</p></section></main>')
        url = "https://inference.net/case-study/acme"
        out = ft.extract_article_markdown(body, url)["markdown"]
        self.assertIn("## Results", out)
        self.assertNotIn("[#](https://inference.net/case-study/acme#results)", out)
        self.assertIn("[#](https://inference.net/case-study/acme#other)", out)
        self.assertIn("| Cheaper inference | 17x |", out)
        self.assertIn("| Lower latency | 3x |", out)
        self.assertIn("acme-light-cropped-abcd.svg", out)
        self.assertNotIn("acme-dark-cropped-efgh.svg", out)
        self.assertNotIn("Unrelated sidebar recommendation", out)
        self.assertIn("Unrelated sidebar recommendation", ft.extract_article_markdown(body, "https://other.example/case-study/acme")["markdown"])
        different = body.replace('height="50" src="/assets/acme-dark', 'height="150" src="/assets/acme-dark')
        self.assertIn("acme-dark-cropped-efgh.svg", ft.extract_article_markdown(different,url)["markdown"])
        incomplete = body.replace("<dd>Lower latency</dd>", "")
        self.assertNotIn("| Cheaper inference | 17x |", ft.extract_article_markdown(incomplete,url)["markdown"])

    def test_inference_code_header_recovers_exact_language(self):
        block = ('<article class="docs-prose"><p>' + 'Article prose. ' * 30 + '</p>'
                 '<div class="docs-code-block"><div>python<button>Copy</button></div>'
                 '<pre>print("hello")</pre></div></article>')
        out = ft.extract_article_markdown(block, "https://inference.net/guides/example")["markdown"]
        self.assertIn('```python\nprint("hello")\n```', out)
        self.assertNotIn("python\n\n```", out)
        self.assertIn('print("hello")', ft.extract_article_markdown(block.replace("python", "Unknown title"), "https://inference.net/guides/example")["markdown"])
        self.assertNotIn('```python', ft.extract_article_markdown(block, "https://other.example/guides/example")["markdown"])

    def test_inference_content_route_and_exact_loading_placeholder(self):
        body = ('<main><article class="docs-prose"><p>' + 'Authored context. ' * 25 + '</p>'
                '<h2 id="cost"><a href="#cost" aria-hidden="true" tabindex="-1">#</a>Cost</h2>'
                '<div aria-live="polite">Rendering diagram…</div>'
                '<div aria-live="polite">Diagram ready: real data retained.</div>'
                '<p>Rendering diagram… is quoted prose.</p>'
                '<div class="docs-code-block"><div>python<button>Copy</button></div><pre>print(1)</pre></div>'
                '</article><section><p>Unrelated recommendation.</p></section></main>')
        out = ft.extract_article_markdown(body, "https://inference.net/content/example/")["markdown"]
        self.assertIn("## Cost", out)
        self.assertNotIn("[#]", out)
        self.assertNotIn("Unrelated recommendation", out)
        self.assertIn("Diagram ready: real data retained.", out)
        self.assertEqual(out.count("Rendering diagram…"), 1)
        self.assertIn("```python\nprint(1)\n```", out)
        other = ft.extract_article_markdown(body, "https://other.example/content/example/")["markdown"]
        self.assertEqual(other.count("Rendering diagram…"), 2)

    def test_grok_mockups_only_drop_redundant_decorative_figures(self):
        prior = '<ul><li><strong>Grok:</strong> chat assistant.</li><li><strong>Grok Build:</strong> coding app.</li></ul>'
        cards = ('<figure class="post-figure not-prose"><div class="bg-[var(--gc-card-surface)]">'
                 '<ul><li><span>Grok</span><span>Chat assistant</span></li>'
                 '<li><span>Grok Build</span><span>Coding app</span></li></ul>'
                 '<div class="gc-ide">Redundant UI chrome</div></div>{extra}</figure>')
        terminal = ('<h2>Terminal</h2><figure class="post-figure not-prose"><div class="gc-tui">'
                    'Fake shell prompt{extra}</div></figure><p>Terminal supports coding.</p>')
        def read(body):
            html = '<article><p>' + 'Article context. ' * 30 + '</p>' + body + '</article>'
            return ft.extract_article_markdown(html, "https://grok.com/news/example")["markdown"]
        self.assertNotIn("Redundant UI chrome", read(prior + cards.format(extra="")))
        self.assertIn("**Grok:** chat assistant.", read(prior + cards.format(extra="")))
        self.assertIn("Redundant UI chrome", read(prior.replace("Grok Build:", "Other:") + cards.format(extra="")))
        self.assertIn("Redundant UI chrome", read(prior + cards.format(extra='<figcaption>Real measured result</figcaption>')))
        self.assertIn("Redundant UI chrome", read(prior + cards.format(extra='<img alt="Real result" src="https://grok.com/chart.png">')))
        self.assertIn("Redundant UI chrome", read(prior + cards.format(extra='<a href="https://grok.com/docs">Real reference</a>')))
        self.assertNotIn("Fake shell prompt", read(terminal.format(extra="")))
        self.assertIn("Real command", read(terminal.format(extra="<pre>Real command</pre>")))

    def test_grok_news_code_widget_and_install_button_preserve_commands(self):
        html = ('<article><header><h1>Integration</h1><p class="text-secondary mt-5">Use your subscription.</p>'
                '<a href="/unrelated">Download</a></header>'
                '<div><p>' + "This integration is available. " * 20 + '</p>'
                '<div class="not-prose"><button aria-label="Copy the install command" data-track="news.example.callout.install">'
                '<span>$</span><span class="text-primary break-words">curl -fsSL https://example.com/install | bash</span></button></div>'
                '<span class="not-prose"><div class="code-window-chrome"><pre class="shiki"><code>example start</code></pre>'
                '</div><span class="sr-only">bash</span></span>'
                '<div class="not-prose"><a data-track="model-api-top" href="/api">Try API</a></div>'
                '<p><a href="/docs">Read docs</a></p></div></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/integration")["markdown"]
        self.assertIn("Use your subscription.", md)
        self.assertIn("bash\ncurl -fsSL https://example.com/install | bash", md)
        self.assertIn("bash\nexample start", md)
        self.assertNotIn("Try API", md)
        self.assertNotIn("Download", md)
        self.assertIn("[Read docs](https://grok.com/docs)", md)

    def test_grok_news_headline_and_protected_contact_are_exact(self):
        email = "public@example.com"
        cf = bytes([7] + [ord(c) ^ 7 for c in email]).hex()
        html = ('<meta property="og:title" content="Research announcement | Grok"><article><h1>Research announcement</h1><p>'
                + "A substantive announcement. " * 20
                + '</p><p><a href="/cdn-cgi/l/email-protection#' + cf
                + '">[email&nbsp;protected]</a> <a href="https://other.example/cdn-cgi/l/email-protection#' + cf
                + '">[email protected]</a></p></article>')
        r = ft.extract_article_markdown(html, "https://grok.com/news/research")
        self.assertEqual(r["title"], "Research announcement")
        self.assertIn("[public@example.com](mailto:public@example.com)", r["markdown"])
        self.assertIn("https://other.example/cdn-cgi/l/email-protection#", r["markdown"])
        other = ft.extract_article_markdown(html, "https://example.com/news/research")
        self.assertNotIn("mailto:public@example.com", other["markdown"])

    def test_grok_news_media_widget_matches_poster_and_preserves_demo_label(self):
        html = ('<article><h1>Video</h1><p>' + "The model is available. " * 20 + '</p>'
                '<div class="not-prose"><video poster="https://media.x.ai/poster.jpg" aria-label="Example clip"></video>'
                '<div>0:00 / 0:00</div></div>'
                '<div class="not-prose"><div role="img" aria-label="Animated demo of the app"><div>AutoSave File Menu</div></div></div>'
                '<script> {"src":"https://media.x.ai/example.mp4","poster":"https://media.x.ai/poster.jpg","title":"Example clip"}'
                '{"src":"https://media.x.ai/foreign.mp4","poster":"https://media.x.ai/other.jpg","title":"Example clip"}</script></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/video")["markdown"]
        self.assertIn("![Example clip](https://media.x.ai/poster.jpg)", md)
        self.assertIn("[Example clip](https://media.x.ai/example.mp4)", md)
        self.assertNotIn("0:00", md)
        self.assertNotIn("foreign.mp4", md)
        self.assertIn("Demo: Animated demo of the app", md)
        self.assertNotIn("AutoSave", md)

    def test_grok_video_card_uses_exact_flight_title_and_length_prefixed_prompt(self):
        import json
        prompt = "A dragon turns — a cinematic demo."
        long_record = "42:T" + format(len(prompt.encode("utf-8")), "x") + "," + prompt
        flight = long_record + '43:{"src":"https://media.x.ai/dragon.mp4","prompt":"$42"}\n'
        flight += '44:{"src":"https://data.x.ai/releases/demo.mp4","title":"Demo"}\n'
        flight += '45:{"src":"https://media.x.ai/unrelated.mp4","title":"Other"}'
        # Flight data is streamed as script-embedded JSON.
        html = ('<article><h1>Video</h1><p>' + "Article prose. " * 30 + '</p>'
                '<figure class="not-prose"><div class="relative overflow-hidden bg-card">'
                '<video aria-label="Demo"></video><div>0:00 / 0:00</div></div></figure>'
                '<figure class="not-prose"><div class="relative overflow-hidden bg-card">'
                '<video aria-label="' + prompt + '"></video><div>0:00 / 0:00</div></div></figure>'
                '<figure class="not-prose"><div class="relative overflow-hidden bg-card">'
                '<video aria-label="Missing"></video><div>0:00 / 0:00</div></div></figure>'
                '<script>self.__next_f.push([1,' + json.dumps(flight) + '])</script></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/video")["markdown"]
        self.assertIn("https://data.x.ai/releases/demo.mp4", md)
        self.assertIn("https://media.x.ai/dragon.mp4", md)
        self.assertIn("Video demo: Missing", md)
        self.assertNotIn("unrelated.mp4", md)
        self.assertNotIn("0:00", md)

    def test_grok_video_card_resolves_verified_relative_news_assets(self):
        import json
        prefix = "/grok-marketing-site/images/news/grok-build-adds-mac-vms/"
        flight = json.dumps({"src":prefix+"android-ecommerce-demo-v2.mp4","title":"Android emulator"},separators=(",",":"))
        flight += '\n' + json.dumps({"src":"https://evil.example/x.mp4","title":"Unverified"},separators=(",",":"))
        html = ('<article><h1>Video</h1><p>' + "Article prose. " * 30 + '</p>'
                '<figure class="not-prose"><div class="relative overflow-hidden bg-card">'
                '<video aria-label="Android emulator" poster="' + prefix + 'android-emulator-linux-vm-v2.png"></video></div></figure>'
                '<figure class="not-prose"><div class="relative overflow-hidden bg-card"><video aria-label="Unverified"></video></div></figure>'
                '<script>self.__next_f.push([1,' + json.dumps(flight) + '])</script></article>')
        md = ft.extract_article_markdown(html,"https://grok.com/news/grok-build-adds-mac-vms")["markdown"]
        self.assertIn("![Android emulator](https://grok.com"+prefix+"android-emulator-linux-vm-v2.png)",md)
        self.assertIn("[Android emulator](https://grok.com"+prefix+"android-ecommerce-demo-v2.mp4)",md)
        self.assertNotIn("evil.example",md)
        self.assertIn("Video demo: Unverified",md)

    def test_grok_carousel_requires_exact_label_index_and_count(self):
        import json
        flight = '45:{"media":[{"src":"https://data.x.ai/example/first.mp4"},{"src":"https://data.x.ai/example/second.mp4"}],"label":"Examples"}'
        html = ('<article><h1>Examples</h1><p>' + "Article prose. " * 30 + '</p>'
                '<ul><li><div class="relative overflow-hidden bg-card"><video aria-label="Examples, 1 of 2" '
                'poster="https://data.x.ai/example/first.jpg"></video><div>0:00 / 0:00</div></div></li>'
                '<li><div class="relative overflow-hidden bg-card"><video aria-label="Examples, 2 of 3">'
                '</video><div>0:00 / 0:00</div></div></li></ul>'
                '<script>self.__next_f.push([1,' + json.dumps(flight) + '])</script></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/video")["markdown"]
        self.assertIn("https://data.x.ai/example/first.mp4", md)
        self.assertIn("https://data.x.ai/example/first.jpg", md)
        self.assertNotIn("second.mp4", md)
        self.assertNotIn("0:00", md)

    def test_grok_score_charts_use_accessible_values_not_pixel_positions(self):
        html = ('<article><h1>Benchmarks</h1><p>' + "Model evaluation details. " * 20 + '</p>'
                '<div class="not-prose"><figure class="bg-card">'
                '<figcaption><span><span>Language results</span><span>Higher is better</span></span></figcaption>'
                '<ol><li><span>English</span><span role="img" aria-label="grok-demo 80%, other-model 70%">'
                '<span style="left:100%"></span></span><span>80%</span></li>'
                '<li><span>Chinese</span><span role="img" aria-label="grok-demo 75%, other-model 72%"></span>'
                '<span>75%</span></li></ol></figure></div>'
                '<table><tr><th>Bench</th><th>Score</th></tr>'
                '<tr><td>MMLU</td><td>86.8<span class="text-primary/50 block">5-shot</span></td></tr></table>'
                '<p>Ordinary prose, no fabricated percent.</p></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/test")["markdown"]
        self.assertIn("| Language | grok-demo | other-model |", md)
        self.assertIn("| English | 80% | 70% |", md)
        self.assertIn("| Chinese | 75% | 72% |", md)
        self.assertIn("| MMLU | 86.8 5-shot |", md)
        self.assertNotIn("86.8% 5-shot", md)
        mismatch = html.replace("other-model 72%", "unrelated 72%")
        md = ft.extract_article_markdown(mismatch, "https://grok.com/news/test")["markdown"]
        self.assertNotIn("| Language | grok-demo | other-model |", md)

    def test_grok_elo_chart_keeps_model_provider_and_integer_score(self):
        html = ('<article><h1>Image benchmarks</h1><p>' + "Model evaluation details. " * 20 + '</p>'
                '<figure class="bg-card"><figcaption><span><span>Image Arena</span></span><span>Elo</span></figcaption>'
                '<ol><li><span><span>model-a</span><span>Provider A</span></span>'
                '<span aria-hidden="true"><span style="left:30%"></span></span><span class="tabular-nums">1439</span></li>'
                '<li><span><span>model-b</span><span>Provider B</span></span>'
                '<span aria-hidden="true"><span style="left:90%"></span></span><span class="tabular-nums">1407</span></li>'
                '</ol></figure></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/image")["markdown"]
        self.assertIn("| Rank | Model | Provider | Elo |", md)
        self.assertIn("| 1 | model-a | Provider A | 1439 |", md)
        self.assertIn("| 2 | model-b | Provider B | 1407 |", md)

    def test_grok_evaluation_grid_and_cursorbench_explicit_data(self):
        row = 'grid grid-cols-[minmax(0,1.5fr)_var(--evals-cols)]'
        html = ('<article><h1>Evaluation</h1><p>' + "Evaluation details. " * 25 + '</p>'
                '<div class="not-prose overflow-x-auto"><div><div class="' + row + '">'
                '<div></div><div><span>Grok</span><span>High</span></div><div><span>Peer</span></div></div>'
                '<div class="' + row + '"><div><span>Software engineering</span><span>CursorBench</span></div>'
                '<div>46.3%</div><div>41.7%</div></div></div></div>'
                '<figure class="cursorbench-chart not-prose" aria-label="Cost versus score"><svg>'
                '<g role="button" aria-label="Grok High: 46.3%, $6.01 avg cost per task"></g>'
                '<g role="button" aria-label="Peer Max: 41.7%, $8.23 avg cost per task"></g></svg></figure></article>')
        md = ft.extract_article_markdown(html, "https://spacexsi.com/news/evaluation")["markdown"]
        self.assertIn("| Benchmark | Grok — High | Peer |", md)
        self.assertIn("| Software engineering — CursorBench | 46.3% | 41.7% |", md)
        self.assertIn("| Grok High | 46.3% | $6.01 |", md)
        self.assertNotIn("$8.24", md)
        malformed = html.replace('<div>41.7%</div>', '')
        md = ft.extract_article_markdown(malformed, "https://spacexsi.com/news/evaluation")["markdown"]
        self.assertNotIn("| Benchmark | Grok — High | Peer |", md)

    def test_grok_figure_with_code_keeps_authored_image_and_audio_link(self):
        import json
        flight = '40:{"src":"https://data.x.ai/voice.mp3"}'
        html = ('<article><h1>Examples</h1><p>' + "Example text. " * 25 + '</p>'
                '<figure class="not-prose"><p>Example dialogue</p>'
                '<img alt="Flowchart" src="https://media.x.ai/flowchart.png">'
                '<span class="not-prose"><pre class="shiki"><code>print(1)</code></pre><span class="sr-only">python</span></span>'
                '<p>Explanation after code.</p></figure><figure><audio></audio></figure>'
                '<script>self.__next_f.push([1,' + json.dumps(flight) + '])</script></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/example")["markdown"]
        self.assertIn("https://media.x.ai/flowchart.png", md)
        self.assertIn("Example dialogue", md)
        self.assertIn("Explanation after code.", md)
        self.assertIn("python\nprint(1)", md)
        self.assertIn("https://data.x.ai/voice.mp3", md)
        ambiguous = html.replace(flight, flight + '\n41:{"src":"https://data.x.ai/other.mp3"}')
        md = ft.extract_article_markdown(ambiguous, "https://grok.com/news/example")["markdown"]
        self.assertNotIn("https://data.x.ai/other.mp3", md)

    def test_grok_scalar_and_paired_chart_preserve_explicit_values_only(self):
        html = ('<article><h1>Voice</h1><p>' + "Evaluation details. " * 25 + '</p>'
                '<figure class="bg-card"><figcaption><span><span>Cost per minute</span></span><span>USD per minute</span></figcaption>'
                '<ol><li><span>Model A</span><span aria-hidden="true"></span><span class="tabular-nums">$0.05</span></li>'
                '<li><span>Model B</span><span aria-hidden="true"></span><span class="tabular-nums">$0.09</span></li></ol></figure>'
                '<figure class="bg-card"><figcaption><span><span>Language preference</span></span></figcaption>'
                '<ol><li><span>English</span><span>54.3%</span><span aria-label="Grok 54.3%, OpenAI 45.7%"></span><span>45.7%</span></li>'
                '<li><span>Japanese</span><span>34.2%</span><span aria-label="Grok 34.2%, OpenAI 49.5%"></span><span>49.5%</span></li></ol></figure></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/voice")["markdown"]
        self.assertIn("| Model | Score |", md)
        self.assertIn("| Model A | $0.05 |", md)
        self.assertIn("| Language | Grok | OpenAI |", md)
        self.assertIn("| Japanese | 34.2% | 49.5% |", md)
        self.assertNotIn("16.3%", md)

    def test_grok_gallery_restores_all_bound_outputs_without_adjacent_images(self):
        import json
        cards = [
            {"title":"First","prompt":"Prompt one","outputs":[{"url":"https://data.x.ai/a.webp","alt":"First output"}]},
            {"title":"Second","prompt":"Prompt two","references":[{"url":"https://data.x.ai/a.webp","alt":"First reference"}],
             "outputs":[{"url":"https://data.x.ai/b.webp","alt":"Second output"}]},
            {"title":"Unrelated","prompt":"Another article prompt","outputs":[{"url":"https://data.x.ai/foreign.webp","alt":"Foreign"}]},
        ]
        flight = "41:" + json.dumps(cards) + "\n"
        html = ('<article><h1>Images</h1><p>' + "Article details. " * 25 + '</p>'
                '<div class="not-prose"><img src="https://data.x.ai/a.webp" alt="First output">'
                '<p>“Prompt one”</p><p>“Prompt two”</p></div>'
                '<script>self.__next_f.push([1,' + json.dumps(flight) + '])</script></article>')
        # Actual Flight props use compact JSON as in the public Next.js HTML.
        html = html.replace(json.dumps(flight),json.dumps("41:" + json.dumps(cards,separators=(",",":")) + "\n"))
        md = ft.extract_article_markdown(html,"https://grok.com/news/images")["markdown"]
        self.assertIn("https://data.x.ai/b.webp",md)
        self.assertIn("> Prompt two",md)
        self.assertNotIn("foreign.webp",md)
        md = ft.extract_article_markdown(html.replace("“Prompt two”","“Different prompt”"),"https://grok.com/news/images")["markdown"]
        self.assertNotIn("https://data.x.ai/b.webp",md)

    def test_grok_tabbed_chart_prefers_complete_authored_figcaption(self):
        html = ('<article><h1>Model comparison</h1><p>' + "Model details. " * 25 + '</p>'
                '<figure class="not-prose"><div role="img" aria-label="First tab: A 66.1%, B 64.3%">First tab UI</div>'
                '<figcaption class="sr-only">First tab: A 66.1%, B 64.3%. Second tab: A 70%, B 67%.</figcaption></figure></article>')
        md = ft.extract_article_markdown(html,"https://grok.com/news/models")["markdown"]
        self.assertIn("Second tab: A 70%, B 67%",md)
        self.assertNotIn("First tab UI",md)

    def test_grok_accessible_score_rows_require_complete_numeric_evidence(self):
        html = ('<article><h1>Benchmark comparison</h1><p>' + "Documented scores. " * 25 + '</p>'
                '<div class="not-prose"><div role="img" aria-label="Arena: Model A 1483 (1472 to 1494), '
                'Model B 1465 (1454 to 1476)">Axis controls</div></div></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/models")["markdown"]
        self.assertIn("| Model A | 1483 | 1472 | 1494 |", md)
        self.assertNotIn("Axis controls", md)
        label = "AIME: Model A 77.3 (93.3 cons@64), Model B 70"
        self.assertIn("| Model A | 77.3 | 93.3 |", ft._grok_accessible_score_table(label))
        self.assertIn("| Model B | 70 | — |", ft._grok_accessible_score_table(label))
        self.assertIsNone(ft._grok_accessible_score_table("AIME: Model A 77.3 (93.3 cons@64), Model B unknown"))
        self.assertIsNone(ft._grok_accessible_score_table("Avatars: Example 1, Example 2"))

    def test_grok_spreadsheet_demo_preserves_real_cells_not_ribbon(self):
        html = ('<article><h1>Procurement</h1><p>' + "Documented workflow. " * 25 + '</p>'
                '<div class="not-prose"><div role="img" aria-label="Budget sheet">'
                '<div aria-hidden="true">AutoSave Share Insert'
                '<table><tr><th></th><th>A</th><th>B</th></tr>'
                '<tr><td>1</td><td>Item</td><td>Cost</td></tr>'
                '<tr><td>2</td><td>Keyboard</td><td>$55.49</td></tr></table>'
                'Sheet1 Ready</div></div></div></article>')
        md = ft.extract_article_markdown(html, "https://grok.com/news/procurement")["markdown"]
        self.assertIn("Demo: Budget sheet", md)
        self.assertIn("| 2 | Keyboard | $55.49 |", md)
        self.assertNotIn("AutoSave", md)
        self.assertNotIn("Sheet1", md)
        md = ft.extract_article_markdown(html.replace("<th>A</th>", "<th>Vendor</th>"),
                                         "https://grok.com/news/procurement")["markdown"]
        self.assertIn("Demo: Budget sheet", md)
        self.assertNotIn("$55.49", md)

    def test_deepinfra_pasted_copy_glyph_preserves_split_import(self):
        html = ('<article><h1>CRM guide</h1><p>' + "A documented example. " * 20 + '</p>'
                '<pre><code class="language-python">\ue907import os</code><div class="copy-button">copy</div></pre>'
                '<p>\ue907</p><p>\ue907from openai import OpenAI</p>'
                '<pre><code class="language-python">client = OpenAI()\ntext = "\ue907"</code></pre>'
                '<h2>\ue907Credentials</h2><p>Real user-authored text with \ue907 inside.</p></article>')
        md = ft.extract_article_markdown(html, "https://deepinfra.com/blog/crm")["markdown"]
        self.assertIn("import os\n", md)
        self.assertIn('from openai import OpenAI\n\nclient = OpenAI()', md)
        self.assertIn('text = "\ue907"', md)
        self.assertIn("## Credentials", md)
        self.assertIn("text with \ue907 inside", md)
        self.assertNotIn("\ue907import os", md)
        self.assertNotIn("\n\ue907\n", md)

    def test_centered_image_layout_table_preserves_figure_and_caption(self):
        figure = '<a href="https://example.com/plot.png"><img src="https://example.com/plot.png" alt="plot"></a>'
        caption = '<b>Results. Source: <a href="https://example.com/paper">Paper</a></b>'
        layout = '<table><thead><tr><th align="center">' + figure + '</th></tr></thead><tbody><tr><td align="center">' + caption + '</td></tr></tbody></table>'
        true_table = layout.replace('align="center"', 'align="left"')
        different = layout.replace('href="https://example.com/plot.png"', 'href="https://example.com/details"')
        data = layout.replace(caption, '42')
        html = ('<article><h1>Figure and data</h1><p>' + "Authored explanation. " * 30 + '</p>'
                + layout + '<p>| ' + figure + ' |</p>' + true_table + different + data + '</article>')
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/example")["markdown"]
        image = '[![plot](https://example.com/plot.png)](https://example.com/plot.png)'
        self.assertIn(image + '\n\n**Results. Source: [Paper](https://example.com/paper)**', md)
        self.assertIn('\n\n' + image + '\n\n| ', md)
        self.assertEqual(md.count('| --- |'), 3)
        self.assertIn('| 42 |', md)
        self.assertIn('](https://example.com/details) |', md)

    def test_centered_figure_layout_accepts_plain_prose_caption_not_short_value(self):
        f = '<a href="https://example.com/chart.png"><img src="https://example.com/chart.png" alt="chart"></a>'
        table = '<table><thead><tr><th align="center">' + f + '</th></tr></thead><tbody><tr><td align="center">{}</td></tr></tbody></table>'
        html = ('<article><h1>Figures</h1><p>' + "Authored description. " * 30 + '</p>'
                + table.format('Scores by model in the experiment.')
                + table.format('Image from the <a href="https://example.com/paper">paper</a>')
                + table.format('42') + table.format('OK') + '</article>')
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/example")["markdown"]
        image = '[![chart](https://example.com/chart.png)](https://example.com/chart.png)'
        self.assertIn(image + '\n\nScores by model in the experiment.', md)
        self.assertIn(image + '\n\nImage from the [paper](https://example.com/paper)', md)
        self.assertEqual(md.count('| --- |'), 2)
        self.assertIn('| 42 |', md)
        self.assertIn('| OK |', md)

    def test_single_cell_cms_python_code_preserves_lines_and_smart_quotes(self):
        html = ('<article><h1>Integration guide</h1><p>' + "A documented model API. " * 20 + '</p>'
                '<table><tbody><tr><td>from openai import OpenAI<br/><br/>'
                'client = OpenAI(api_key=“example”)<br/>'
                'if client:<br/>        result = “sample”</td></tr></tbody></table>'
                '<table><tr><td>Notes<br/>First line<br/>Second line<br/>Third line</td></tr></table>'
                '<table><tr><th>Code</th></tr><tr><td>x = 1<br/>y = 2<br/>z = 3<br/>q = 4</td></tr></table>'
                '</article>')
        md = ft.extract_article_markdown(html, "https://example.com/news/guide")["markdown"]
        self.assertIn('python\nfrom openai import OpenAI\n\nclient = OpenAI(api_key="example")\nif client:\n        result = "sample"', md)
        self.assertIn("| Notes", md)
        self.assertIn("| Code |", md)
        self.assertEqual(md.count("python\n"), 1)

    def test_cms_code_nbsp_indentation_only_is_normalized(self):
        html = ('<article><h1>Code</h1><p>' + "A documented example. " * 20 + '</p>'
                '<pre><code>if True:\n        text = "hello world"\n        print(text)</code></pre>'
                '<pre>Plain text\n        not valid syntax.</pre></article>')
        md = ft.extract_article_markdown(html, "https://example.com/news/code")["markdown"]
        self.assertIn('if True:\n        text = "hello world"\n        print(text)', md)
        self.assertIn("Plain text\n        not valid syntax.", md)

    def test_quoted_source_links_and_figures_preserve_destinations(self):
        page = "https://huggingface.co/blog/author/article"
        content = ("<main><article><h1>Article</h1><p>" + "Authored content. " * 35 + "</p>"
                   '<blockquote><p>Official article (<a href="https://vendor.test/en">EN</a>, '
                   '<a href="https://vendor.test/ar">AR</a>)</p></blockquote>'
                   '<blockquote><h3><a href="https://vendor.test/demo">Open demo</a></h3>'
                   '<img src="https://vendor.test/diagram.png" alt="Diagram">'
                   '<p>Original explanation.</p></blockquote><blockquote>Plain quote.</blockquote>'
                   '</article></main>')
        out = ft.extract_article_markdown(content, page)["markdown"]
        self.assertIn("> Official article ([EN](https://vendor.test/en), [AR](https://vendor.test/ar))", out)
        self.assertIn("[Open demo](https://vendor.test/demo)", out)
        self.assertIn("> ![Diagram](https://vendor.test/diagram.png)", out)
        self.assertIn("> Original explanation.", out)
        self.assertIn("> Plain quote.", out)

    def test_quoted_lists_keep_markers_and_inline_code(self):
        html = ('<article><h1>Prompt guide</h1><p>' + "A useful prompt. " * 30 + '</p>'
                '<blockquote><p><strong>Rules:</strong></p>\n\n\n'
                '<ul><li>Use six bullets.</li>\n\n<li>Return <code>null</code>.</li></ul>\n\n'
                '<p><strong>Output:</strong> JSON.</p></blockquote>'
                '<blockquote>Plain quotation.</blockquote></article>')
        md = ft.extract_article_markdown(html, "https://example.com/news/prompt")["markdown"]
        self.assertIn("> **Rules:**\n>\n> - Use six bullets.\n> - Return `null`.\n>\n> **Output:** JSON.", md)
        self.assertIn("> Plain quotation.", md)

    def test_authored_dash_list_without_bold_item_labels(self):
        html = ('<article><h1>Cost guide</h1><p>' + "The model is available. " * 20 + '</p>'
                '<p><strong>Worked example:</strong>\n– Default: 64 minutes = <strong>$0.114</strong>\n'
                '– <code>stop()</code>: 4 minutes = <strong>$0.007</strong></p>'
                '<p>Normal narrative\n– asides\n– are not a list without a bold lead.</p></article>')
        md = ft.extract_article_markdown(html, "https://example.com/news/cost")["markdown"]
        self.assertIn("**Worked example:**\n\n- Default: 64 minutes = **$0.114**\n- `stop()`: 4 minutes = **$0.007**", md)
        self.assertIn("Normal narrative – asides – are not a list", md)

    def test_authored_dash_list_heading_without_colon(self):
        html = ('<article><h1>Cost guide</h1><p>' + "The model is available. " * 20 + '</p>'
                '<p><strong>Cost breakdown</strong>\n– Input: $2\n– Output: $3\n'
                '– <strong>Total: $5</strong></p>'
                '<p><strong>Reminder</strong> in prose\n– with one aside\n– and another.</p></article>')
        md = ft.extract_article_markdown(html, "https://example.com/news/cost")["markdown"]
        self.assertIn("**Cost breakdown**\n\n- Input: $2\n- Output: $3\n- **Total: $5**", md)
        self.assertIn("**Reminder** in prose – with one aside – and another.", md)

    def test_authored_newline_dash_labels_are_lists_not_flat_prose(self):
        html = ('<article><h1>API guide</h1><p>' + "The model is available. " * 20 + '</p>'
                '<p><strong>Key features:</strong>\n– <strong>Context:</strong> 1M tokens.\n'
                '– <strong>API:</strong> <code>reasoning_effort</code> <a href="/docs">docs</a>.</p>'
                '<p>Ordinary prose – <strong>warning:</strong> this remains in a paragraph. '
                '– <strong>reason:</strong> no physical list line.</p></article>')
        md = ft.extract_article_markdown(html, "https://example.com/news/api")["markdown"]
        self.assertIn("**Key features:**\n\n- **Context:** 1M tokens.\n- **API:**", md)
        self.assertIn("[docs](https://example.com/docs)", md)
        self.assertIn("Ordinary prose – **warning:**", md)
        self.assertNotIn("\n- **warning:**", md)

    def test_grouped_colspan_header_keeps_benchmark_labels_aligned(self):
        prose = 'Authored research and benchmark results. ' * 24
        table = ('<table><tr><td></td><td colspan="2">Python</td><td>SQL</td></tr>'
                 '<tr><td><strong>Model</strong></td><td><strong>A</strong></td>'
                 '<td><strong>B</strong></td><td><strong>C</strong></td></tr>'
                 '<tr><td>Example</td><td>1</td><td>2</td><td>3</td></tr></table>')
        html = '<article><p>' + prose + '</p>' + table + '</article>'
        result = ft.extract_article_markdown(html, 'https://example.test/news/benchmark')['markdown']
        self.assertIn('| **Model** | Python — **A** | Python — **B** | SQL — **C** |', result)
        self.assertIn('| Example | 1 | 2 | 3 |', result)
        plain = html.replace('<strong>A</strong>', 'A')
        self.assertNotIn('Python — A', ft.extract_article_markdown(plain, 'https://example.test/news/benchmark')['markdown'])

    def test_benchmark_rowspan_keeps_model_values_aligned(self):
        html = ('<article><h1>Benchmark</h1><p>' + "The serving engine was tested. " * 20 + '</p>'
                '<table><tr><th>Benchmark</th><th>Engine</th><th>Throughput</th><th>Speedup</th></tr>'
                '<tr><td rowspan="2">SciCode</td><td>MK</td><td>711</td><td rowspan="2">1.27x</td></tr>'
                '<tr><td>vLLM</td><td>560</td></tr></table></article>')
        md = ft.extract_article_markdown(html, "https://example.com/research/test")["markdown"]
        self.assertIn("| SciCode | MK | 711 | 1.27x |", md)
        self.assertIn("| SciCode | vLLM | 560 | 1.27x |", md)

    def test_spanning_table_image_renders_once_without_moving_text_cells(self):
        html = ('<article><h1>Conversation example</h1><p>' + 'The diagram shows a conversation and its chronological responses. ' * 8 + '</p>'
                '<table><tr><th>Screenshot</th><th>Conversation</th></tr>'
                '<tr><td rowspan="3"><img src="https://example.com/phone.png" alt="Conversation screenshot"></td><td>Hello</td></tr>'
                '<tr><td>Question</td></tr><tr><td>Answer</td></tr></table></article>')
        md = ft.extract_article_markdown(html, "https://example.com/article")["markdown"]
        self.assertEqual(md.count("https://example.com/phone.png"), 1)
        self.assertIn("| ![Conversation screenshot](https://example.com/phone.png) | Hello |", md)
        self.assertIn("|  | Question |", md)
        self.assertIn("|  | Answer |", md)

    def test_cohere_research_callout_preserves_actual_destination(self):
        html = """<html><head><title>Research</title></head><body><main>
        <h1>Research</h1><img src="https://cdn.sanity.io/background.png" class="z-background"/>
        <img src="https://cdn.sanity.io/art.svg" alt="Image for Aesthetics Purposes"/>
        <a class="group/calloutCard" href="/labormap"><div><img src="https://cdn.sanity.io/icon.svg" alt="Image for Context"/>
        <h3>Labor map</h3><p>""" + "Explore the labor market and its occupational data. " * 10 + """</p></div></a>
        <p><img alt="Actual chart" src="https://cdn.sanity.io/chart.png"/></p>
        </main></body></html>"""
        r = ft.extract_article_markdown(html, "https://cohere.com/research/futures-of-work")
        self.assertIn("[Labor map](https://cohere.com/labormap)", r["markdown"])
        self.assertIn("Actual chart", r["markdown"])
        self.assertNotIn("background.png", r["markdown"])
        self.assertNotIn("art.svg", r["markdown"])
        self.assertNotIn("icon.svg", r["markdown"])

    def test_cohere_research_counters_cards_and_paper_metadata(self):
        sample = '{"countUpNumber":5000,"endCountUpNumber":"$undefined","staticSymbol":"+","description":"Members"}'
        flight = '<script>self.__next_f.push([1,' + json.dumps(sample) + '])</script>'
        html = """<html><main><h1>Research</h1>
        <p>""" + "An open scientific research community. " * 10 + """</p>
        <div class="flex min-w-[150px]"><div>+</div><p>Members</p></div>
        <a class="group/card" href="https://example.test/story"><div><p>An authored story</p><p>Read the story</p></div></a>
        <a class="group/simpleCalloutCard" href="https://youtube.com/shorts/fBRt_fd6Aus"><div><p class="text-web3-18-heading">Original video</p><p>Video description</p></div></a>
        <ul><li class="border-t border-neutral-50"><span>TagTag</span><a class="group/title" href="/research/papers/example">Paper</a><span>TagTag</span><p>Feb 17, 2026</p></li></ul>
        </main></html>""" + flight
        r = ft.extract_article_markdown(html, "https://cohere.com/research/open-science")
        md = r["markdown"]
        self.assertIn("5,000+ — Members", md)
        self.assertIn("[Read the story](https://example.test/story)", md)
        self.assertIn("[Original video](https://youtube.com/shorts/fBRt_fd6Aus)", md)
        self.assertIn("[Paper](https://cohere.com/research/papers/example) (2026-02-17)", md)
        self.assertNotIn("TagTag", md)
        ambiguous = html.replace(flight, flight + '<script>self.__next_f.push([1,' + json.dumps(sample.replace("5000","6000")) + '])</script>')
        other = ft.extract_article_markdown(ambiguous, "https://cohere.com/research/open-science")
        self.assertNotIn("5,000+ — Members", other["markdown"])
        self.assertNotIn("6,000+ — Members", other["markdown"])

    def test_groq_immutable_blob_heading_distinguishes_opposite_events(self):
        import fulltext as ft
        import json
        from urllib.parse import urlsplit
        sha = "a" * 40
        url = "https://github.com/groq/groq-changelog/blob/" + sha + "/CHANGELOG.md"
        lines = ["# Groq Changelog", "## 2026-09-21 (SDK)", "### [DEPRECATED] Model", "", "The model is deprecated.", "## 2026-08-10 (SDK)", "### [ADDED] Model", "", "The model became available.", "### Another", "Other changes."]
        payload = {"payload": {"codeViewLayoutRoute": {"refInfo": {"name": sha, "currentOid": sha}, "path": "CHANGELOG.md", "repo": {"ownerLogin": "groq", "name": "groq-changelog"}}, "codeViewBlobRoute": {"richTextTruncated": False, "headerInfo": {"toc": [{"level": 3, "anchor": "deprecated-model", "text": "[DEPRECATED] Model"}, {"level": 3, "anchor": "added-model", "text": "[ADDED] Model"}]}}, "codeViewBlobLayoutRoute.StyledBlob": {"rawLines": lines}}}
        raw = json.dumps(payload)
        a = ft._groq_blob_changelog(raw, urlsplit(url), "added-model", "2026-08-10")
        self.assertEqual(a, ("[ADDED] Model", "2026-08-10", "### [ADDED] Model\n\nThe model became available."))
        self.assertEqual(ft._groq_blob_changelog(raw, urlsplit(url), "added-model", "2026-09-21"), ("", "", ""))
        self.assertEqual(ft._groq_blob_changelog(raw, urlsplit(url), "model"), ("", "", ""))
        self.assertEqual(ft._groq_blob_changelog(raw, urlsplit(url.replace(sha, "b" * 40)), "added-model"), ("", "", ""))
        html = '<script type="application/json" data-target="react-app.embeddedData">' + raw + '</script>'
        out = ft.extract_article_markdown(html, url + "#added-model")
        self.assertEqual(out["date"], "2026-08-10")
        self.assertNotIn("deprecated", out["markdown"])

    def test_groq_commit_date_from_exact_payload_and_utc_day(self):
        import fulltext as ft
        import json
        oid = "a" * 40
        url = "https://github.com/groq/groq-changelog/commit/" + oid
        commit = {"oid": oid, "url": "/groq/groq-changelog/commit/" + oid, "committedDate": "2025-12-01T19:19:11-05:00"}
        payload = json.dumps({"payload": {"commitRoute": {"commit": commit}}})
        self.assertEqual(ft._groq_commit_date(payload, url), ("2025-12-02", ("2025-12-02", "2025-12-01")))
        self.assertEqual(ft._groq_commit_date(payload, url[:-1]+"b"), ("", ()))

    def test_groq_article_header_date_requires_matching_canonical(self):
        import fulltext as ft
        from urllib.parse import urlsplit
        url = "https://groq.com/blog/example"
        doc = '<head><link rel="canonical" href="' + url + '"></head><main><time class="ArticleLayout_date__cvdh5" datetime="2025-03-01T00:00:00Z"></time><time datetime="2026-01-01"></time></main>'
        builder = ft._TreeBuilder()
        builder.feed(doc)
        self.assertEqual(ft._groq_blog_date(builder.root, urlsplit(url)), "2025-03-01")
        self.assertEqual(ft._groq_blog_date(builder.root, urlsplit("https://groq.com/blog/other")), "")
        builder = ft._TreeBuilder()
        builder.feed(doc.replace('<link rel="canonical" href="' + url + '">', '<meta property="og:url" content="' + url + '"><link rel="canonical" href="https://groq.com/example/">'))
        self.assertEqual(ft._groq_blog_date(builder.root, urlsplit(url)), "2025-03-01")
        builder = ft._TreeBuilder()
        builder.feed(doc.replace('<link rel="canonical" href="' + url + '">', '<meta property="og:url" content="' + url + '"><link rel="canonical" href="https://groq.com/unrelated/">'))
        self.assertEqual(ft._groq_blog_date(builder.root, urlsplit(url)), "")


    def test_groq_commit_fetch_recovers_source_lines_and_rejects_partial_payload(self):
        sha = "a" * 40
        url = f"https://github.com/groq/groq-changelog/commit/{sha}"
        rows = [("HUNK", "@@ -1,2 +1,6 @@"), ("CONTEXT", " # Groq Changelog"),
                ("DELETION", "-Old example"), ("ADDITION", "+**Example Usage:**"),
                ("ADDITION", "+```curl"), ("ADDITION", "+curl https://api.groq.com \\"),
                ("ADDITION", "+  -d 'a+b'"), ("ADDITION", "+```")]
        entry = {"path": "CHANGELOG.md", "linesAdded": 5, "linesDeleted": 1,
                 "diffLines": [{"type": kind, "text": text} for kind, text in rows]}
        route = {"commit": {"oid": sha}, "moreDiffsToLoad": False, "headerInfo": {"filesChanged": 1},
                 "asyncDiffLoadInfo": {"truncated": False}, "diffEntryData": [entry]}
        for label, changes, status in (
            ("complete", {}, "ok"),
            ("other commit", {"commit": {"oid": "b" * 40}}, "fetch_failed"),
            ("truncated", {"asyncDiffLoadInfo": {"truncated": True}}, "fetch_failed"),
            ("missing file", {"moreDiffsToLoad": True}, "fetch_failed"),
            ("missing lines", {"diffEntryData": [dict(entry, diffLines=entry["diffLines"][:-1])]},
             "fetch_failed"),
            ("missing schema", {"diffEntryData": [{}]}, "fetch_failed"),
        ):
            with self.subTest(label), tempfile.TemporaryDirectory() as d:
                payload = json.dumps({"payload": {"commitRoute": dict(route, **changes)}})
                html = ('<script type="application/json" data-target="react-app.embeddedData">'
                        + payload + '</script><main>' + "Diff line number " * 40 + '</main>')
                root, bodies = Path(d), {}
                ft.fetch_bodies(root, [{"vendor": "groq", "url": url, "title": "Groq Changelog"}],
                                bodies, fetch=lambda u: (html, True, 200, u), today="2026-12-06")
                rec = bodies[ft.bodies_key("groq", url)]
                self.assertEqual(rec["en_status"], status)
                _, body = ft.read_body_doc(root / rec["en_path"])
                if status == "ok":
                    self.assertIn("# Groq Changelog\n**Example Usage:**\n```curl\n"
                                  "curl https://api.groq.com \\\n  -d 'a+b'\n```", body)
                    self.assertNotIn("Diff line number", body)
                else:
                    self.assertEqual(body, "")

    def test_groq_diff_preserves_non_markdown_and_incomplete_fences(self):
        rows = [{"type": "HUNK", "text": "@@ -0,0 +1,2 @@"},
                {"type": "ADDITION", "text": "+```sh"},
                {"type": "ADDITION", "text": "+  command"}]
        for path in ("CHANGELOG.md", ".github/workflows/stale.yaml"):
            with self.subTest(path):
                md = ft._groq_file_excerpt(dict(path=path, linesAdded=2, linesDeleted=0, diffLines=rows))
                self.assertEqual(md, "````diff\n@@ -0,0 +1,2 @@\n+```sh\n+  command\n````")

    def test_keeps_headings_links_and_drops_nav_footer(self):
        r = ft.extract_article_markdown(self._read("blog.html"), "https://vendor.example/b")
        md = r["markdown"]
        self.assertEqual(r["reason"], "")
        self.assertIn("## 本周更新", md)
        self.assertIn("[技术报告](https://vendor.example/target)", md)   # 相对链接绝对化
        self.assertNotIn("版权", md)
        self.assertNotIn("Docs", md)

    def test_list_items_grouped_and_code_and_image(self):
        r = ft.extract_article_markdown(self._read("longform.html"), "https://vendor.example/p")
        md = r["markdown"]
        self.assertIn("- 通过 API 立即开放\n- 面向企业版提供更高吞吐", md)   # 同组单块
        self.assertIn("```\nresp =", md)
        self.assertIn("![示意图](https://vendor.example/img/a.png)", md)

    def test_selfhosted_section_main(self):
        r = ft.extract_article_markdown(self._read("selfhosted.html"), "https://vendor.example/r")
        self.assertEqual(r["reason"], "")
        self.assertEqual(r["title"], "稀疏注意力实测")
        self.assertGreater(len(r["markdown"]), 200)

    def test_spa_shell_reports_scaffold_no_body(self):
        r = ft.extract_article_markdown(self._read("spa_shell.html"), "https://vendor.example/app")
        self.assertEqual(r["reason"], "scaffold")
        self.assertEqual(r["markdown"], "")

    def test_blocked_html_reports_blocked(self):
        html = "<html><body>We noticed something unusual. You have been blocked.</body></html>"
        self.assertEqual(ft.extract_article_markdown(html, "https://x/y")["reason"], "blocked")

    def test_security_article_block_markers_are_not_a_challenge(self):
        text = "We monitor coding agents and investigate unexpected tool failures. " * 12
        html = ('<html><title>Monitoring coding agents</title><body><article><h1>Monitoring</h1>'
                '<p>' + text + '</p><pre>Access Denied</pre></article>'
                '<script>const message = "you have been blocked";</script></body></html>')
        result = ft.extract_article_markdown(html, "https://x/y")
        self.assertEqual(result["reason"], "")
        self.assertIn("Access Denied", result["markdown"])
        self.assertNotIn("const message", result["markdown"])

    def test_long_challenge_with_blocked_title_is_rejected(self):
        html = ('<html><title>Access Denied</title><body><main><p>'
                + 'Please contact the site administrator for assistance. ' * 20
                + '</p></main></body></html>')
        self.assertEqual(ft.extract_article_markdown(html, "https://x/y")["reason"], "blocked")

    # ai21 `-gated` 落地页那份夹具：2026-10-15 真抓到的残段，473 字符 + 一句 CTA。
    _AI21_TEASER = (
        '<html><head><link rel="alternate" type="application/json" '
        'href="https://www.ai21.com/wp-json/wp/v2/posts/30488"></head>'
        '<body><main><h1>Spend isn’t going down. What now?</h1>'
        '<p>By now, the token spend problem is well documented. And it’s not going away: '
        '<a href="https://www.goldmansachs.com/insights/articles/ai-agents-forecast-to-boost-tech-cash-flow-as-usage-soars">Goldman Sachs expects token usage to grow ~24x by 2030</a>.</p>'
        '<p>That means AI leaders are tackling different questions. We’ve noticed this in our '
        'own conversations. We no longer hear, “<em>Is my agent good enough?</em>” Now, the '
        'question is: “<em>Can we afford to run it at scale?</em>”</p>'
        '<a>Read the full article</a></main></body></html>')
    _AI21_URL = "https://www.ai21.com/lp/blog/token-spend-gated"

    def test_long_wp_article_with_site_cta_does_not_hit_alternate(self):
        """长文 + 站点框架级 CTA **不许**触发备用源，否则整个 WP 语料会被 REST 版本换一遍。

        这是提交 1fa79af9 自带的漏洞：CTA 那一支原先不看长度，而 CTA 搜的是整页
        HTML（含 nav/footer），站点框架里挂一句 `Sign in to read` 就命中每一篇长文。
        采纳条件又只是「REST 抽出来更长」，而实测 REST 正文常比前台多几个字符 ——
        一次 `--refresh` 就能把所有 WordPress 文章的 `body_sha` 全换一遍。
        """
        api = "https://vendor.example/wp-json/wp/v2/posts/777"
        body = "".join("<p>Real substantive paragraph number %d about token routing.</p>" % i
                       for i in range(40))
        # CTA 挂在 footer 里（框架级措辞），正文本身是正常长文。
        page = ('<html><head><link rel="alternate" type="application/json" href="%s"></head>'
                '<body><article><h1>Full post</h1>' % api + body +
                '</article><footer><a href="/subscribe">Sign in to read more</a></footer>'
                '</body></html>')
        self.assertTrue(ft._GATED_CTA_RE.search(page), "夹具前提：页面带着 CTA 措辞")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/vendor").mkdir(parents=True)
            calls = []

            def fetch(url):
                calls.append(url)
                return (page, True, 200, url)

            bodies = {}
            rows = [{"vendor": "vendor", "url": "https://vendor.example/post",
                     "title": "Full post", "date": "2026-06-30", "original_title": "Full post"}]
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-15")
            self.assertEqual(calls, ["https://vendor.example/post"],
                             "长文不许为框架级 CTA 多发那次请求")
            key = ft.bodies_key("vendor", "https://vendor.example/post")
            _fm, stored = ft.read_body_doc(root / bodies[key]["en_path"])
            self.assertIn("paragraph number 39", stored, "存进去的必须是前台那份长文")

    def test_body_sha_matches_disk_when_body_has_surrounding_newlines(self):
        """指纹与落盘必须出自同一份字符串：正文带首/尾换行也算。

        这条是被两轮 CI 红钉出来的（实测 2 条 → 4 条）：写入端直接
        `sha256(body)`，`write_body_doc` 落盘的却是 `rstrip("\\n")`，`read_body_doc`
        读回又是 `strip("\\n")`。三处口径不一致，正文只要带换行就永远对不上；
        `en_status=ok` 的行永不重抓，错指纹**永久**留在语料里。
        实测 32 个真实页面里 2 个的正文首尾带换行（about.fb.com / anthropic.com）。

        这里钉住往返不变量：无论正文带几层首尾换行，写出去再读回来，指纹必须仍然
        等于读回来的那份正文。
        """
        for body in ("正文一行", "\n正文一行", "正文一行\n", "\n正文一行\n\n",
                     "\n\n正文一行\n\n\n"):
            with self.subTest(body=repr(body)):
                with tempfile.TemporaryDirectory() as d:
                    p = Path(d) / "x.en.md"
                    ft.write_body_doc(p, {"body_sha": ft.body_sha_of(body)}, body)
                    fm, disk = ft.read_body_doc(p)
                    self.assertEqual(fm["body_sha"], ft.body_sha_of(disk),
                                     "frontmatter 指纹与落盘正文对不上")
                    self.assertEqual(ft.body_sha_of(body), ft.body_sha_of(disk))

    def test_guard_itself_accepts_a_newline_padded_body(self):
        """守卫函数本身对新写入的正文必须零告警（否则就是在给自己刷红）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/vendor_a").mkdir(parents=True)
            rel = "docs/articles/vendor_a/aaa111111111.en.md"
            body = "\n# 标题\n\n正文段落。\n\n"
            ft.write_body_doc(root / rel,
                              {"vendor": "vendor_a", "title": "标题", "original_title": "T",
                               "url": "https://a.com/1", "date": "2026-10-01", "lang": "en",
                               "captured": "2026-10-16", "extractor": "readability-v1",
                               "status": "ok", "body_sha": ft.body_sha_of(body)}, body)
            bodies = {ft.bodies_key("vendor_a", "https://a.com/1"): {
                "slug": "aaa111111111", "en_path": rel, "en_status": "ok",
                "zh_status": "", "translator": "", "title": "标题", "date": "2026-10-01",
                "captured": "2026-10-16", "body_sha": ft.body_sha_of(body), "src_lang": "en"}}
            self.assertEqual(ft.corpus_body_sha_mismatches(root, bodies), [])

    def test_gate_cta_alone_is_not_a_paywall_verdict(self):
        """CTA 不是付费墙的证据：只有它 + 一段短残段，也不得判 paywall。

        夹具特意短在 400 闸门**之内**（实测那页是 473 字符，天然被闸门挡住，量到的
        是长度而不是措辞 —— 拿它当守卫会绿得毫无意义）。落在 `_MIN_BODY_CHARS` 之上、
        `_STUB_BODY_CHARS` 之下，`empty` 也不会兜住，于是这一格只能靠「CTA 没进
        `_PAYWALL_RE`」才绿：谁把 read the full article 放回付费墙表，红的就是它。

        那一页当初被判成 `paywall` 是误判：同一篇文章在 `wp-json/wp/v2/posts/30488`
        无鉴权就返回完整正文（7170 字符 HTML / 4455 字符纯文本），服务器自己把全文端
        出来了；前台要的是 HubSpot 留资，不是钱。而 `paywall` 与 `fetch_failed` 同列
        每日重试集，可每天重抓拿到的永远是同一个前台残段 —— 判一次就再也翻不回来，
        中文精译也跟着被删。

        代价要说清：备用源找不到时残段仍按改动前的行为存下，那是对「还没找到全文」的
        如实记账，好过编一个再也翻不回来的终态标签。
        """
        stub = ("<html><body><article><h1>Spend isn’t going down</h1><p>"
                + "By now, the token spend problem is well documented and it is not going away. " * 4
                + "</p><p>Read the full article</p></article></body></html>")
        r = ft.extract_article_markdown(stub, self._AI21_URL)
        self.assertTrue(ft._GATED_CTA_RE.search(stub), "夹具得带着那句 CTA")
        self.assertLess(len(r["markdown"]), ft._STUB_BODY_CHARS,
                        "夹具前提：短到闸门拦得住，量到的才是措辞而不是长度")
        self.assertGreaterEqual(len(r["markdown"]), ft._MIN_BODY_CHARS,
                                "夹具前提：够长，`empty` 不许替措辞兜底")
        self.assertNotEqual(r["reason"], "paywall",
                            "CTA 不是付费墙的证据：全文就摆在页面自报的 REST 端点上")
        self.assertEqual(ft.status_for_reason("paywall"), "paywall", "映射本身不变")

    def test_wprest_alternate_recovers_full_body_behind_gate_page(self):
        """前台残段 + 页面自报 WP REST 端点 → 落盘的必须是全文，不是那句 CTA。"""
        api = "https://www.ai21.com/wp-json/wp/v2/posts/30488"
        rendered = ("<p>Full first paragraph the front end never showed at all.</p>"
                    + "".join("<p>Body paragraph number %d with real substance.</p>" % i
                              for i in range(12)))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/ai21_labs").mkdir(parents=True)
            calls = []

            def fetch(url):
                calls.append(url)
                if url == api:
                    return (json.dumps({"content": {"rendered": rendered}}), True, 200, url)
                return (self._AI21_TEASER, True, 200, url)

            bodies = {}
            rows = [{"vendor": "ai21_labs", "url": self._AI21_URL, "title": "Gate",
                     "date": "2026-06-30", "original_title": "Gate"}]
            n = ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-15")
            key = ft.bodies_key("ai21_labs", self._AI21_URL)
            self.assertEqual(n, 1)
            self.assertEqual(bodies[key]["en_status"], "ok",
                             "找得到全文就不该是 paywall / fetch_failed")
            self.assertEqual(calls, [self._AI21_URL, api],
                             "只为这一页多发那一次备用源请求，不许成常态开销")
            _fm, body = ft.read_body_doc(root / bodies[key]["en_path"])
            self.assertIn("Full first paragraph", body)
            self.assertNotIn("Read the full article", body, "残段 CTA 不该混进正文")
            self.assertGreater(len(body), 400, "存进去的必须是全文量级")

    def test_no_wprest_alternate_means_no_extra_request(self):
        """非 WordPress 站恒不自报 WP 端点 → 不许多发那一次请求，分类也不变。

        残段长度对齐真页面那一档（`_MIN_BODY_CHARS` 之上、400 之下），也就是 0962d1e6
        之前 ai21 那行真实的状态：`ok` + 一段冒充全文的引导文案。这格钉的是「备用源
        缺席时不许顺手改写分类」——机制只负责多找一次，找不到就照旧。
        """
        filler = "Body text that stays under the stub threshold but above the minimum. " * 5
        # 故意挂一个 `application/json` 但**非** WP 端点的 alternate：闸门要是只认
        # rel/type 不认 `/wp-json/`，这格就会多出第二次请求而变红（别家 JSON 元数据
        # 不是正文，拿它当备用源只会抓回一堆 JSON 串）。
        teaser = ("<html><head><link rel=\"alternate\" type=\"application/json\" "
                  "href=\"https://api.example.com/post/note.json\"></head>"
                  "<body><article><h1>Short note</h1><p>" + filler +
                  "</p><p>Read the full article</p></article></body></html>")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/openai").mkdir(parents=True)
            calls = []

            def fetch(url):
                calls.append(url)
                return (teaser, True, 200, url)

            bodies = {}
            rows = [{"vendor": "openai", "url": "https://openai.com/index/note",
                     "title": "Note", "date": "2026-06-30", "original_title": "Note"}]
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-15")
            key = ft.bodies_key("openai", "https://openai.com/index/note")
            self.assertEqual(calls, ["https://openai.com/index/note"],
                             "没有 WP 端点就只能抓这一次")
            self.assertEqual(bodies[key]["en_status"], "ok",
                             "备用源缺席时不得改写页面的原有分类")

    def test_long_article_naming_read_full_article_is_not_paywall(self):
        """判据宁少删不吃内容：正文够长时，句中出现 read the full article 不得误判。"""
        paras = "".join("<p>" + "word " * 40 + "</p>" for _ in range(20))
        html = ("<html><body><main><h1>Real post</h1>" + paras +
                "<p>Then read the full article for the benchmark tables.</p>"
                "</main></body></html>")
        r = ft.extract_article_markdown(html, "https://openai.com/index/real-post")
        self.assertEqual(r["reason"], "", "长文里提到该措辞必须照样判 ok")
        self.assertGreater(len(r["markdown"]), 400,
                           "夹具前提：这份语料本就长（判据靠长度闸门兜住）")

    def test_status_for_reason_mapping(self):
        self.assertEqual(ft.status_for_reason(""), "ok")
        self.assertEqual(ft.status_for_reason("paywall"), "paywall")
        self.assertEqual(ft.status_for_reason("scaffold"), "fetch_failed")
        self.assertEqual(ft.status_for_reason("blocked"), "fetch_failed")
        self.assertEqual(ft.status_for_reason("empty"), "fetch_failed")

    def test_cms_table_rejoins_explicitly_split_code_pipe(self):
        # Actual Inference.net sampling parameter table: a Markdown escaped
        # union separator became two HTML cells, plus a padding column.
        table = ('<table><tr><th>Parameter</th><th>Type</th><th>Default</th>'
                 '<th>Purpose</th><th></th></tr>'
                 '<tr><td>temperature</td><td>float</td><td>1.0</td>'
                 '<td>Sampling temperature</td><td></td></tr>'
                 '<tr><td>seed</td><td>`int \\</td><td>None`</td><td>None</td>'
                 '<td>Random seed</td></tr>'
                 '<tr><td>logprobs</td><td>`int \\</td><td>None`</td><td>None</td>'
                 '<td>Log probabilities</td></tr></table>')
        md = self._page(table)
        self.assertIn('| Parameter | Type | Default | Purpose |', md)
        self.assertIn('| seed | `int \\| None` | None | Random seed |', md)
        self.assertIn('| logprobs | `int \\| None` | None | Log probabilities |', md)
        self.assertEqual(ft._qc_table_shapes(md), {(4, 3): 1})
        # A real nonempty trailing field is not enough to infer a split.
        ambiguous = table.replace('<td>Sampling temperature</td><td></td>',
                                  '<td>Sampling temperature</td><td>Extra note</td>')
        md = self._page(ambiguous)
        self.assertIn('Extra note', md)
        self.assertNotIn('| seed | `int \\| None` | None | Random seed |', md)
        plain = ('<table><tr><th>Name</th><th>Value</th><th></th></tr>'
                 '<tr><td>x</td><td>1</td><td></td></tr>'
                 '<tr><td>y</td><td>2</td><td></td></tr></table>')
        self.assertEqual(ft._qc_table_shapes(self._page(plain)), {(3, 2): 1})

    def test_table_rendered_as_markdown_pipe(self):
        body = ("<article><p>" + "正文内容很丰富。" * 40 + "</p>"
                "<table><tr><th>模型</th><th>VQA</th></tr>"
                "<tr><td>jina-vlm</td><td>72.3</td></tr></table></article>")
        md = ft.extract_article_markdown("<html><body>" + body + "</body></html>",
                                         "https://x/y")["markdown"]
        self.assertIn("| 模型 | VQA |", md)
        self.assertIn("| --- | --- |", md)
        self.assertIn("| jina-vlm | 72.3 |", md)

    # --- 公式排版（KaTeX / MathML）：逐字 span 不该被拆成「一个字一段」----------
    # 实测根因：`_blocks` 对「只含行内元素的容器」继续下钻，把每个文本子节点当独立块，
    # 于是 poolside/modular/minimax 的公式在语料里变成 212/285/389 个单字符行。

    BS = chr(92)          # 反斜杠自己拼，别让编辑工具吃掉

    def _katex(self, tex, glyphs):
        """一个 KaTeX 显示公式的 DOM：MathML(带 TeX 源) + aria-hidden 的逐字 HTML。"""
        spans = "".join('<span class="mord mathnormal">%s</span>' % g for g in glyphs)
        return ('<span class="katex-display"><span class="katex">'
                '<span class="katex-mathml"><math>'
                '<semantics><mrow>%s</mrow>'
                '<annotation encoding="application/x-tex">%s</annotation></semantics>'
                '</math></span>'
                '<span class="katex-html" aria-hidden="true"><span class="base">%s</span></span>'
                '</span></span>') % (spans, tex, spans)

    def _page(self, middle):
        prose = "<p>" + "这段正文用来把密度撑起来，确保主块判定选中它。" * 6 + "</p>"
        # 外面套一层 <main>：真实页面就是 main 包 article，主块选中 main 时，
        # 「子树里有 math 就算公式容器」会把整篇正文当成一个公式吃掉（实测犯过）
        html = ("<html><body><main><article><h1>公式与正文</h1>" + prose + middle + prose
                + "</article></main></body></html>")
        return ft.extract_article_markdown(html, "https://x.test/p")["markdown"]

    def _prose_survives(self, md):
        self.assertEqual(sum(1 for l in md.split("\n") if l.startswith("这段正文")), 2,
                         "公式两侧的正文要各自成段（整篇塌成一行就是判据吃正文）")
        self.assertIn("# 公式与正文", md)

    def test_display_math_is_one_tex_line_not_glyph_per_line(self):
        md = self._page(self._katex("V_{%sell}" % self.BS, "Vl"))
        self._prose_survives(md)
        self.assertIn("$V_{%sell}$" % self.BS, md, "TeX 源要成为公式表示")
        self.assertEqual([l for l in md.split("\n") if len(l.strip()) == 1], [],
                         "一个字一行的碎片必须消失")
        self.assertEqual(md.count("V_{"), 1, "同一公式只能留一份")
        self.assertNotIn(">V<", md)

    def test_inline_math_stays_inside_its_sentence(self):
        md = self._page('<p>其中 %s 表示第 3 层的激活值，句子不该被劈开。</p>'
                        % self._katex("a_{%si}" % self.BS, "ai"))
        self._prose_survives(md)
        line = [l for l in md.split("\n") if "表示第" in l]
        self.assertEqual(len(line), 1, "行内公式要和句子在同一行")
        self.assertIn("其中 $a_{%si}$ 表示" % self.BS, line[0])

    def test_mathml_without_tex_source_keeps_one_line_not_one_glyph(self):
        # 兜底档：拿不到 TeX 源时，退化成「整块一行文本」，宁可少语义也不制造碎片
        md = self._page('<div class="formula"><math><mrow><mi>Q</mi><mi>K</mi>'
                        '<mo>=</mo></mrow></math></div>')
        self._prose_survives(md)
        self.assertEqual([l for l in md.split("\n") if len(l.strip()) == 1], [],
                         "没有 TeX 源也要收成一行")
        self.assertIn("QK=", md.replace(" ", ""))

    def test_plain_inline_spans_still_join_into_one_paragraph(self):
        # 诱饵：普通行内 span（不是公式）本来就该是一行，改动不许把它拆成多块
        md = self._page('<p>品牌 <span class="x">OpenAI</span> 与 <span class="y">Anthropic</span>'
                        ' 的差别在于本句的长度与结构。</p>')
        self.assertIn("品牌 OpenAI 与 Anthropic 的差别在于本句的长度与结构。", md)

    def test_per_char_span_soup_without_math_also_collapses(self):
        # 「纯行内容器收成一行」这条闸的独立证人：不带 <math> 的逐字排版
        # （打字机/分字动画），去掉这道闸就退回一个字一段
        spans = "".join('<span class="ch">%s</span>' % c for c in "Bingo")
        md = self._page('<div class="anim">%s</div>' % spans)
        self._prose_survives(md)
        self.assertIn("Bingo", md)
        self.assertEqual([l for l in md.split("\n") if len(l.strip()) == 1], [],
                         "逐字 span 不该各成一段")

    def test_sibling_div_paragraphs_stay_separate(self):
        # 反向诱饵：容器里真有块级子元素时不许整块并成一行——「收成一行」判据放宽
        # 过头（什么都算行内）就会把两段独立段落粘成一段
        long1 = "第一段讲的是激活值卸载的判定条件，长度要够长才算一段真正文。" * 3
        long2 = "第二段讲的是 C2C 带宽实测出来的结论，同样要够长才算一段真正文。" * 3
        md = self._page('<div><div>%s</div><div>%s</div></div>' % (long1, long2))
        self.assertIn(long1, md.split("\n"))
        self.assertIn(long2, md.split("\n"))
        self.assertNotIn(long1 + long2, md, "两段不许粘成一行")


class TestFulltextLang(unittest.TestCase):
    """源语言判定与「中文原生页不进 .en.md」的重分类。"""

    ZH_HTML = ("<article><h1>通义千问发布新版</h1><p>" + "这是一段中文正文内容。" * 40
               + "</p></article>")
    EN_HTML = ("<article><h1>New Release</h1><p>" + "This is English body text. " * 40
               + "</p></article>")

    def test_captured_stays_put_when_the_body_did_not_change(self):
        """正文逐字没变就**别动 `captured`**。

        回归：`captured` 记的是「这篇正文是哪天抓到的」。重抓一遍拿到相同内容却把
        日期改成今天，信息量是零，却让每次 `--retry-unreadable` 都产出一批只差一行的
        无意义改动（实测 moonshot / siliconflow / streamlake 三家 62 个文件只动了这个
        字段），把真改动淹没在噪声里。空正文的墓碑文件尤其如此。
        """
        rows = [{"vendor": "aliyun_qwen", "url": "https://x/p", "title": "T", "date": "",
                 "original_title": "T"}]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bodies = {}
            # 第一轮：抓出正文，captured 落在当天
            ft.fetch_bodies(root, rows, bodies, fetch=lambda u: (self.EN_HTML, True, 200, u),
                            today="2026-10-01")
            e = bodies[ft.bodies_key("aliyun_qwen", "https://x/p")]
            self.assertEqual(e["captured"], "2026-10-01")
            body_sha = e["body_sha"]

            # 第二轮：同样的内容、换了「今天」，captured 不许跟着跳
            ft.fetch_bodies(root, rows, bodies, fetch=lambda u: (self.EN_HTML, True, 200, u),
                            today="2026-10-10", only_missing=False)
            e2 = bodies[ft.bodies_key("aliyun_qwen", "https://x/p")]
            self.assertEqual(e2["captured"], "2026-10-01", "内容没变却改了 captured")
            self.assertEqual(e2["body_sha"], body_sha)
            fm, _ = ft.read_body_doc(root / e2["en_path"])
            self.assertEqual(fm.get("captured"), "2026-10-01", "frontmatter 也要一致")

            # 第三轮：正文真的变了，captured 才更新
            changed = ("<article><h1>New Release</h1><p>" + "Body text changed here. " * 40
                       + "</p></article>")
            ft.fetch_bodies(root, rows, bodies, fetch=lambda u: (changed, True, 200, u),
                            today="2026-10-10", only_missing=False)
            self.assertEqual(bodies[ft.bodies_key("aliyun_qwen", "https://x/p")]["captured"],
                             "2026-10-10", "内容变了，captured 必须更新")

    def test_detect_source_lang(self):
        self.assertEqual(ft.detect_source_lang(
            ft.extract_article_markdown(self.ZH_HTML, "https://x/p")["markdown"]), "zh")
        self.assertEqual(ft.detect_source_lang(
            ft.extract_article_markdown(self.EN_HTML, "https://x/p")["markdown"]), "en")

    def test_model_id_table_does_not_turn_chinese_notice_into_english(self):
        models = "\n".join(f"| `qwen-model-{i}-instruct` |" for i in range(30))
        table = "| 模型 ID |\n| --- |\n" + models
        zh = "# 模型下线通知\n\n请注意，下列模型将停止提供服务，请及时完成业务迁移与验证。\n\n" + table
        en = "# Model retirement\n\nPlease migrate the listed models before retirement.\n\n" + table.replace("模型 ID", "Model ID")
        self.assertEqual(ft.detect_source_lang(zh), "zh")
        self.assertEqual(ft.detect_source_lang(en), "en")
        self.assertIn("English sentence in a table", ft._body_text_for_lang("| `English sentence in a table` |"))
        self.assertIn("ling-3.2-flash", ft._body_text_for_lang("Refer to `ling-3.2-flash` in prose."))

    def test_fetch_chinese_native_goes_to_zh_not_en(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "aliyun_qwen", "url": "https://x/p", "title": "T", "date": "",
                     "original_title": "T"}]
            bodies = {}

            def fetch(u):
                return (self.ZH_HTML, True, 200, "https://x/p")
            with mock.patch.object(ft, "strip_page_furniture", wraps=ft.strip_page_furniture) as clean:
                ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-05")
            self.assertTrue(clean.called)
            e = bodies[ft.bodies_key("aliyun_qwen", "https://x/p")]
            self.assertEqual(e["src_lang"], "zh")
            self.assertEqual(e["zh_status"], "translated")
            self.assertEqual(e["translator"], "native")
            self.assertEqual(e["en_status"], "")
            self.assertTrue((Path(d) / e["zh_path"]).exists())
            self.assertFalse((Path(d) / "docs/articles/aliyun_qwen" / (e["slug"] + ".en.md")).exists())
            self.assertEqual(ft.pending_translation_keys(bodies), [])

    def test_chinese_changelog_slice_inherits_the_pages_language(self):
        """单页变更日志的一条正文以整页语言为准，别让模型名把中文切片判成英文源。

        Gemini 那条弃用公告整段都是 `deep-research-pro-preview-12-2025` 这类模型名：
        778 字里 425 个拉丁字符、CJK 只占 18%，单看切片过不了 0.4 的中文阈值。若照旧判成
        英文源，已经是中文的正文会被存成 `.en.md` 并排进待译队列，让 CI 再机翻一遍。
        """
        page = ("# 版本说明\n\n本页面记录了 Gemini API 的更新。\n\n"
                "## 2026 年 10 月 8 日\n\n"
                "- **Gemini 3.7 Flash 弃用**：`gemini-3.7-flash` 已弃用并由 "
                "`gemini-3.8-flash` 取代，所有请求会自动路由到新模型上，无需改动。\n\n"
                "- **Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用**："
                "`deep-research-pro-preview-12-2025` 智能体已弃用，并将于 **2026 年 10 月 23 日**"
                "关停。请将 `interactions.create` 请求中的 `agent` 参数从 "
                "`deep-research-pro-preview-12-2025` 迁移到 `deep-research-preview-04-2026`，"
                "或迁移到 `deep-research-max-preview-04-2026` 以获得最大全面性。\n\n"
                "## 2026 年 10 月 6 日\n\n"
                "- **Gemini Nano Banana 2.1 正式版 (GA)**：发布了最新的高效率图片生成和"
                "对话式智能修图模型，可用于生产环境。该版本在主体一致性上有明显提升，"
                "并支持更高的分辨率输出与更自然的指令跟随能力。\n\n"
                "- **弃用公告**：`gemini-3.1-flash-image` 已被弃用，迁移到 "
                "`gemini-nano-banana-2.1`。请注意在迁移后调整请求中的模型名称。\n")
        cut = ft._slice_anchor_section(
            page, "10-08-2026-2", "Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用",
            ["Gemini 3.7 Flash 弃用"], "2026-10-08")
        self.assertIn("关停", cut)
        self.assertEqual(ft.detect_source_lang(page), "zh")
        self.assertNotEqual(ft.detect_source_lang(cut), "zh",
                            "这条切片单看确实判不出中文（回归的前提，别把测试改松了）")
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "google_gemini",
                     "url": "https://ai.google.dev/gemini-api/docs/changelog?hl=zh-cn#10-08-2026-2",
                     "title": "Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用",
                     "date": "2026-10-08", "original_title": ""}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u: (page, True, 200, u), today="2026-10-10")
            e = bodies[ft.bodies_key("google_gemini", rows[0]["url"])]
            self.assertEqual(e["src_lang"], "zh")
            self.assertEqual(e["translator"], "native")
            self.assertEqual(e["en_status"], "", "中文原生不该留英文侧")
            self.assertEqual(ft.pending_translation_keys(bodies), [], "中文原生不进待译队列")

    def test_reclassify_moves_cached_chinese_out_of_en(self):
        with tempfile.TemporaryDirectory() as d:
            slug = "aaaa0000bbbb"
            (Path(d) / "docs/articles/aliyun_qwen").mkdir(parents=True)
            zh_md = "这是一段中文正文内容。" * 40
            ft.write_body_doc(Path(d) / f"docs/articles/aliyun_qwen/{slug}.en.md",
                              {"vendor": "aliyun_qwen", "url": "https://x/p", "title": "T",
                               "status": "ok"}, zh_md)
            bodies = {f"aliyun_qwen\thttps://x/p": {"slug": slug,
                "en_path": f"docs/articles/aliyun_qwen/{slug}.en.md", "en_status": "ok",
                "zh_path": "", "zh_status": "", "translator": "", "title": "T", "date": "",
                "captured": "", "src_lang": ""}}
            self.assertEqual(ft.reclassify_bodies(Path(d), bodies), 1)
            e = bodies["aliyun_qwen\thttps://x/p"]
            self.assertEqual(e["src_lang"], "zh")
            self.assertEqual(e["zh_status"], "translated")
            self.assertFalse((Path(d) / "docs/articles/aliyun_qwen" / (slug + ".en.md")).exists())
            self.assertTrue((Path(d) / e["zh_path"]).exists())
            self.assertEqual(ft.reclassify_bodies(Path(d), bodies), 0)   # 幂等
            self.assertEqual(ft.validate_bodies(Path(d), bodies), [])

    def test_reclassify_leaves_english(self):
        with tempfile.TemporaryDirectory() as d:
            slug = "cccc1111dddd"
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            ft.write_body_doc(Path(d) / f"docs/articles/openai/{slug}.en.md",
                              {"vendor": "openai", "url": "https://x/p", "status": "ok"},
                              "English body " * 40)
            bodies = {f"openai\thttps://x/p": {"slug": slug,
                "en_path": f"docs/articles/openai/{slug}.en.md", "en_status": "ok", "src_lang": "",
                "zh_path": "", "zh_status": "", "translator": "", "title": "T", "date": "",
                "captured": ""}}
            self.assertEqual(ft.reclassify_bodies(Path(d), bodies), 1)   # 补 src_lang=en
            self.assertEqual(bodies["openai\thttps://x/p"]["src_lang"], "en")
            self.assertTrue((Path(d) / f"docs/articles/openai/{slug}.en.md").exists())


class TestFulltextIndexPage(unittest.TestCase):
    """链接目录页（blog index）判定 + 抓取时排除，不占待译队列。"""

    INDEX_MD = "\n".join(
        f"- [→ Post title number {i} with a fairly long descriptive sentence about the topic]({{url}}{i})"
        for i in range(30)).replace("{url}", "https://poolside.ai/blog/")
    ARTICLE_MD = ("Some intro paragraph of real prose that carries the argument. " * 6 +
                  " See [a link](https://x/y) inline, then " + "many more words of body text. " * 20)

    def test_detect_index_page(self):
        self.assertTrue(ft.detect_index_page(self.INDEX_MD))

    def test_real_article_not_flagged(self):
        self.assertFalse(ft.detect_index_page(self.ARTICLE_MD))

    def test_short_body_not_flagged(self):
        self.assertFalse(ft.detect_index_page("[a](u) [b](u) [c](u)"))  # < 200 字符

    def test_reclassify_index_page_preserves_only_preexisting_sha_drift(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for previous in (ft.body_sha_of(self.INDEX_MD), "stale"):
                rel = "docs/articles/v/a.en.md"
                fm = {"status": "ok", "body_sha": ft.body_sha_of(self.INDEX_MD)}
                ft.write_body_doc(root / rel, fm, self.INDEX_MD)
                row = dict(en_status="ok", en_path=rel, body_sha=previous)
                self.assertEqual(ft.reclassify_bodies(root, {"v\tu": row}), 1)
                self.assertEqual(row["body_sha"], "stale" if previous == "stale" else ft.body_sha_of(""))

    def test_fetch_rejects_article_redirect_to_parent_hub_even_with_long_prose(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows=[{"vendor":"openai","url":"https://openai.com/academy/custom-gpts","title":"Using custom GPTs","date":"2026-04-10","original_title":"Using custom GPTs"}]
            bodies={}
            html="<html><main><h1>OpenAI Academy</h1><p>"+"Learn about artificial intelligence. "*50+"</p></main></html>"
            def fetch(url):
                return html,True,200,"https://openai.com/academy/"
            ft.fetch_bodies(Path(tmp),rows,bodies,fetch=fetch,today="2026-12-23")
            entry=bodies[ft.bodies_key("openai",rows[0]["url"])]
            self.assertEqual(entry["en_status"],"index_page")
            self.assertEqual(ft.read_body_doc(Path(tmp)/entry["en_path"])[1].strip(),"")
            self.assertEqual(ft.pending_translation_keys(bodies),[])

    def test_redirect_to_new_article_with_conflicting_date_and_title_is_not_stored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);url="https://anyscale.com/blog/old-runtime"
            current="https://www.anyscale.com/blog/new-runtime"
            rows=[{"vendor":"anyscale","url":url,"title":"Old Runtime","original_title":"Old Runtime","date":"2024-10-01"}]
            def html(title,day,slug="new-runtime"):
                import json
                payload={"props":{"pageProps":{"slug":slug,"publishedDate":day+"T12:00:00Z","body":{"nodeType":"document","content":[]}}}}
                return ('<html><main><h1>'+title+'</h1><div class="ArticleBody_page-blog-single__hash"><p>'+"Official article details and background. "*30+'</p></div></main><script id="__NEXT_DATA__" type="application/json">'+json.dumps(payload)+'</script></html>')
            fetched=lambda _: (html("New Runtime","2025-11-04"),True,200,current)
            bodies={};key=ft.bodies_key("anyscale",url)
            ft.fetch_bodies(root,rows,bodies,fetch=fetched,today="2026-12-25")
            self.assertEqual(bodies[key]["en_status"],"fetch_failed")
            self.assertEqual(ft.read_body_doc(root/bodies[key]["en_path"])[1].strip(),"")
            prior="Original historical runtime article. "*20;prior_fm={"url":url,"status":"ok","lang":"en","body_sha":ft.body_sha_of(prior)}
            ft.write_body_doc(root/bodies[key]["en_path"],prior_fm,prior);bodies[key].update(en_status="ok",body_sha=prior_fm["body_sha"])
            ft.fetch_bodies(root,rows,bodies,fetch=fetched,today="2026-12-25",only_missing=False)
            self.assertEqual(ft.read_body_doc(root/bodies[key]["en_path"])[1].strip(),prior.strip())
            # A same-day rename and www-only redirect are not this conflict.
            for title,day,target in [("New Runtime","2024-10-01",current),("New Runtime","2025-11-04","https://www.anyscale.com/blog/old-runtime")]:
                with tempfile.TemporaryDirectory() as fresh:
                    rows2={};ft.fetch_bodies(Path(fresh),rows,rows2,fetch=lambda _:(html(title,day,target.rsplit("/",1)[-1]),True,200,target),today="2026-12-25")
                    self.assertEqual(rows2[key]["en_status"],"ok")

    def test_undated_changed_title_redirect_keeps_dated_blog_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);url="https://www.together.ai/blog/dated-comparison"
            target="https://www.together.ai/compare/current-comparison"
            rows=[{"vendor":"together_ai","url":url,"title":"Original dated benchmark","original_title":"Original dated benchmark","date":"2026-06-17"}]
            key=ft.bodies_key("together_ai",url);bodies={}
            def html(title):
                return '<main><h1>'+title+'</h1><p>'+("Current comparison and official details. "*35)+'</p></main>'
            ft.fetch_bodies(root,rows,bodies,fetch=lambda _:(html("Different comparison title"),True,200,target),today="2026-12-25")
            self.assertEqual(bodies[key]["en_status"],"fetch_failed")
            self.assertEqual(ft.read_body_doc(root/bodies[key]["en_path"])[1].strip(),"")
            with tempfile.TemporaryDirectory() as fresh:
                same={};ft.fetch_bodies(Path(fresh),rows,same,fetch=lambda _:(html("Original dated benchmark"),True,200,target),today="2026-12-25")
                self.assertEqual(same[key]["en_status"],"ok")

    def test_aws_encoded_slug_404_retries_only_exact_trailing_slash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://aws.amazon.com/blogs/machine-learning/domain%E2%80%90aware-example"
            wrong = url.replace("%", "%25") + "/"
            rows = [{"vendor": "aws_bedrock", "url": url, "title": "Domain-aware example", "date": "2025-05-20"}]
            html = '<article><h1>Domain-aware example</h1><p>' + 'Official article context. ' * 45 + '</p></article>'
            calls = []
            def fetch(u):
                calls.append(u)
                return (html, True, 200, url + "/") if u == url + "/" else ("", False, 404, wrong)
            bodies = {}
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-12-24")
            self.assertEqual(calls, [url, url + "/"])
            entry = bodies[ft.bodies_key("aws_bedrock", url)]
            self.assertEqual(entry["en_status"], "ok")
            self.assertIn("Official article context", ft.read_body_doc(root / entry["en_path"])[1])
            self.assertEqual(len(bodies), 1)

    def test_cohere_research_with_unrendered_papers_uses_browser_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://cohere.com/research/aya"
            rows = [{"vendor": "cohere", "url": url, "title": "Research", "date": ""}]
            intro = "<html><main><h1>Research</h1><p>" + "Open research and model development. " * 20 + "</p><h2>Read the papers</h2>"
            raw = intro + '</main><script>var x={"paperLink":"present"};</script></html>'
            rendered = intro + '<p><a href="/research/papers/example">Complete paper title</a> and its abstract.</p></main></html>'
            seen = []
            def refetch(u):
                seen.append(u)
                return rendered, True, 200, url
            bodies = {}
            ft.fetch_bodies(root, rows, bodies, fetch=lambda u:(raw, True, 200, url),
                            refetch=refetch, today="2026-12-23")
            self.assertEqual(seen, [url])
            entry = bodies[ft.bodies_key("cohere", url)]
            self.assertIn("https://cohere.com/research/papers/example",
                          ft.read_body_doc(root / entry["en_path"])[1])

    def test_research_redirect_to_careers_does_not_replace_archived_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://cohere.com/research/scholars-program"
            rows = [{"vendor": "cohere", "url": url, "title": "Scholars Program", "date": ""}]
            html = "<html><main><h1>Internships</h1><p>" + "Apply to our internships. " * 30 + "</p></main></html>"
            fetch = lambda _: (html, True, 200, "https://cohere.com/careers/internships")
            bodies = {}
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-12-23")
            key = ft.bodies_key("cohere", url)
            self.assertEqual(bodies[key]["en_status"], "index_page")
            self.assertEqual(ft.read_body_doc(root / bodies[key]["en_path"])[1].strip(), "")
            prior = "The historical research program." * 20
            path = root / bodies[key]["en_path"]
            fm = {"url": url, "status": "ok", "lang": "en", "body_sha": ft.body_sha_of(prior)}
            ft.write_body_doc(path, fm, prior)
            bodies[key]["en_status"] = "ok"
            bodies[key]["body_sha"] = fm["body_sha"]
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-12-23", only_missing=False)
            self.assertEqual(bodies[key]["en_status"], "ok")
            self.assertEqual(ft.read_body_doc(path)[1].strip(), prior)

    def test_fetch_marks_index_page_empty_and_unqueued(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "poolside", "url": "https://x/blog", "title": "T", "date": "",
                     "original_title": "T"}]
            bodies = {}
            html = "<html><body><ul>" + "".join(
                f"<li><a href='https://x/blog/{i}'>Post {i} with a long descriptive sentence here</a></li>"
                for i in range(40)) + "</ul></body></html>"

            def fetch(u):
                return (html, True, 200, "https://x/blog")
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-05")
            e = bodies[ft.bodies_key("poolside", "https://x/blog")]
            self.assertEqual(e["en_status"], "index_page")
            _fm, body = ft.read_body_doc(Path(d) / e["en_path"])
            self.assertEqual(body.strip(), "")
            self.assertEqual(ft.pending_translation_keys(bodies), [])
            self.assertEqual(ft.validate_bodies(Path(d), bodies), [])


class TestRssDualFeeds(unittest.TestCase):
    """双语 feed 发射（R1b）：中/英各一，guid 用 ?li=1 后缀区分，native 中文源
    在英文 feed 里整体跳过；单厂商源受 RSS_VENDOR_LIMIT 约束。"""

    BASE = "https://example.test/feeds"

    def _intel(self, vid: str, brand: str, n: int, title_prefix: str = "Post") -> crawler_llm_intel.VendorIntel:
        v = crawler_llm_intel.VendorIntel(vendor_id=vid, brand=brand, homepage="", products=[])
        v.all_news_articles = [
            crawler_llm_intel.Article(
                title=f"{title_prefix} {i}",
                url=f"https://{vid}.test/blog/{i}",
                date=f"2026-01-{i:02d}",
            )
            for i in range(1, n + 1)
        ]
        return v

    def _write_bodies(self, feeds_dir: Path, entries: dict) -> None:
        """entries: {(vendor, url, en_status)}；构造 bodies.json + 空 .en.md 文件。"""
        bodies = {}
        for vendor, url, en_status in entries:
            key = ft.bodies_key(vendor, url)
            slug = ft.url_hash(url)
            en_rel = f"docs/articles/{vendor}/{slug}.en.md"
            en_path = feeds_dir.parent / en_rel
            en_path.parent.mkdir(parents=True, exist_ok=True)
            fm = {"vendor": vendor, "title": "x", "url": ft.normalize_url(url),
                  "status": en_status, "lang": "en"}
            ft.write_body_doc(en_path, fm, "body" if en_status == "ok" else "")
            bodies[key] = {"slug": slug, "en_path": en_rel, "en_status": en_status,
                           "zh_path": "", "zh_status": "", "translator": "",
                           "title": "", "date": "", "captured": "",
                           "body_sha": "", "src_lang": "en" if en_status == "ok" else ""}
        ft.save_bodies(feeds_dir / "bodies.json", bodies)

    def test_dual_feed_files_emitted(self):
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            self._write_bodies(feeds, [("openai", "https://openai.test/blog/1", "ok")])
            crawler_llm_intel.write_rss_feeds(feeds, [self._intel("openai", "OpenAI", 3)], self.BASE, lang_table={"openai.test": "en"})
            self.assertTrue((feeds / "llm-news-all.xml").exists())
            self.assertTrue((feeds / "llm-news-all.en.xml").exists())
            self.assertTrue((feeds / "llm-news-openai.xml").exists())
            self.assertTrue((feeds / "llm-news-openai.en.xml").exists())

    def test_english_feed_guid_has_li_suffix(self):
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            url = "https://openai.test/blog/1"
            self._write_bodies(feeds, [("openai", url, "ok")])
            crawler_llm_intel.write_rss_feeds(feeds, [self._intel("openai", "OpenAI", 1)], self.BASE, lang_table={"openai.test": "en"})
            zh = (feeds / "llm-news-openai.xml").read_text(encoding="utf-8")
            en = (feeds / "llm-news-openai.en.xml").read_text(encoding="utf-8")
            # 硬编码 ?li=1 而非引用常量，否则改坏常量测试一起漂——真正的不变量是
            # "中英 guid 必须不同、英文带 query 后缀"
            self.assertIn(f'<guid isPermaLink="true">{url}</guid>', zh)
            self.assertIn(f'<guid isPermaLink="false">{url}?li=1</guid>', en)
            # <link> 两边都保持原 URL，不带后缀
            self.assertIn(f"<link>{url}</link>", en)
            self.assertIn(f"<link>{url}</link>", zh)

    def test_fragment_guid_is_opaque_without_changing_historical_id(self):
        url = "https://example.test/changelog#release"
        article = crawler_llm_intel.Article(title="Release", url=url, date="2026-01-01")
        en = crawler_llm_intel._rss_item(article, "发布", lang="en")
        zh = crawler_llm_intel._rss_item(article, "发布", lang="zh")
        self.assertIn(f'<guid isPermaLink="false">{url}?li=1</guid>', en)
        self.assertIn(f'<guid isPermaLink="true">{url}</guid>', zh)
        self.assertIn(f"<link>{url}</link>", en)

    def test_native_chinese_source_skipped_in_en_feed(self):
        """源声明为中文（或未声明）→ 英文镜像里整体不出现。

        千问是中文源：`lang: zh` 写在源上，不靠 `en_status` 或标题里有没有拉丁字母。
        """
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            v = self._intel("aliyun_qwen", "通义千问", 2, title_prefix="通义千问更新")
            # 中文原生标题（无拉丁字母）→ _english_eligible 回退判据也排除
            self._write_bodies(feeds, [
                ("aliyun_qwen", "https://aliyun_qwen.test/blog/1", ""),
                ("aliyun_qwen", "https://aliyun_qwen.test/blog/2", ""),
            ])
            crawler_llm_intel.write_rss_feeds(feeds, [v], self.BASE)
            self.assertTrue((feeds / "llm-news-aliyun_qwen.xml").exists(),
                            "中文 feed 仍要出")
            self.assertFalse((feeds / "llm-news-aliyun_qwen.en.xml").exists(),
                             "该厂商全无英文正文，不出 .en.xml")

    def test_vendor_limit_applied(self):
        """单厂商流截到 RSS_VENDOR_LIMIT 条；合并流截 merged_limit。"""
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            entries = [("v", f"https://v.test/blog/{i}", "ok") for i in range(1, 25)]
            self._write_bodies(feeds, entries)
            crawler_llm_intel.write_rss_feeds(
                feeds, [self._intel("v", "V", 24)], self.BASE,
                merged_limit=100, vendor_limit=10, lang_table={"v.test": "en"})
            zh = (feeds / "llm-news-v.xml").read_text(encoding="utf-8")
            en = (feeds / "llm-news-v.en.xml").read_text(encoding="utf-8")
            self.assertEqual(zh.count("<item>"), 10)
            self.assertEqual(en.count("<item>"), 10)

    def test_english_feed_body_absent_when_fetch_failed(self):
        """源声明是英文 → 条目照进英文镜像；但抓不到正文的那条**不许带正文**。

        改前的判据是「en_status 不是 ok 就不进英文 feed」，可那量的是我们的抓取
        状态、不是源的语言：整页复制被判成 index_page 时，条目会凭空从订阅者的镜像里
        消失。现在镜像成员由源声明决定，正文有没有由语料决定，两件事分开。
        """
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            url_ok = "https://v.test/blog/1"
            url_bad = "https://v.test/blog/2"
            self._write_bodies(feeds, [
                ("v", url_ok, "ok"),
                ("v", url_bad, "fetch_failed"),
            ])
            v = self._intel("v", "V", 2)
            crawler_llm_intel.write_rss_feeds(feeds, [v], self.BASE, lang_table={"v.test": "en"})
            en = (feeds / "llm-news-v.en.xml").read_text(encoding="utf-8")
            zh = (feeds / "llm-news-v.xml").read_text(encoding="utf-8")
            items = {i.split("<link>")[1].split("</link>")[0]: i
                     for i in en.split("<item>")[1:]}
            self.assertIn(url_ok, items)
            self.assertIn(url_bad, items, "英文源的条目不该因我们抓不到就消失")
            self.assertNotIn("<content:encoded>", items[url_bad],
                             "抓不到正文的条目只给标题与链接，不许编一段出来"
                             "（正文注入本身由 test_write_rss_feeds_injects_body 钉）")
            self.assertIn("blog/1", zh)
            self.assertIn("blog/2", zh)


class TestMdHtmlDualRun(unittest.TestCase):
    """阅读抽屉和 RSS 渲染同一份 Markdown 时，Python 与 JS 应生成相同的标签序列。

    结构等价而非字节等价：只比 `(tag, text)` 序列；忽略空白与属性顺序差异。
    """

    FIXTURES = [
        ("heading_para", "# Title\n\nHello world.\n"),
        ("bold_code_link", "See [docs](https://x.test/a) with **bold** and `code`.\n"),
        ("image", "![alt](https://x.test/p.png)\n"),
        # 协议白名单两侧必须同进同退：只有一边过滤就会在这里露出差异
        ("js_scheme_link", "[js](javascript:alert(1))\n"),
        ("js_scheme_img", "![x](javascript:alert(1))\n"),
        ("data_img_ok", "![x](data:image/png;base64,AAAA)\n"),
        ("relative_anchor_mailto", "[a](../b) [c](#d) [m](mailto:x@y.test)\n"),
        ("about_blank_label_kept", "[SearchBlox](about:blank) 占位链接\n"),
        ("list", "- a\n- b\n"),
        ("olist", "1. one\n2. two\n"),
        ("olist_start", "3. third\n4. fourth\n"),
        ("math", r"Formula $x^2$ and **$a*b$**. Price $5 and $10." + "\n\n$$\n" + r"\frac{a}{b}" + "\n$$\n\n[URL](https://x.test/$x$) and `$x$`."),
        ("code", "```python\nprint(1)\n```\n"),
        ("table", "| Model | Score |\n|---|---|\n| A | 1 |\n"),
        ("blockquote", "> quoted\n"),
        ("raw_html_escaped", "Type `<div>` here.\n"),
    ]

    def _js_html(self, md: str) -> str:
        # 从 index.html 抠 <script id="fli-core">，eval 后调 mdToHtml；
        # 用 stdin 传 md 避免 shell 转义。node 不在时退回 skip。
        import subprocess, shutil
        if not shutil.which("node"):
            self.skipTest("node 不在 PATH")
        script = (
            "const fs=require('fs');"
            "const html=fs.readFileSync('docs/index.html','utf8');"
            "const m=html.match(/<script id=\"fli-core\">([\\s\\S]*?)<\\/script>/);"
            "if(!m){console.error('no fli-core');process.exit(2);}"
            "const FLI=new Function(m[1]+'\\n;return FLI;')();"
            "let s='';process.stdin.on('data',d=>s+=d);"
            "process.stdin.on('end',()=>{process.stdout.write(FLI.mdToHtml(s));});"
        )
        r = subprocess.run(["node", "-e", script], input=md.encode("utf-8"),
                           capture_output=True, cwd=str(ROOT))
        if r.returncode != 0:
            self.fail(f"node 报错：{r.stderr.decode('utf-8', errors='replace')}")
        return r.stdout.decode("utf-8")

    @staticmethod
    def _tokens(html: str) -> list:
        """(tag, inner_text) 序列。attr 与空白差异忽略。"""
        import html as h_mod
        out = []
        i = 0
        while i < len(html):
            lt = html.find("<", i)
            if lt < 0:
                break
            gt = html.find(">", lt)
            if gt < 0:
                break
            tag_full = html[lt:gt + 1]
            m = re.match(r"</?\s*([a-zA-Z][a-zA-Z0-9]*)", tag_full)
            if m:
                tag = m.group(1).lower()
                closing = tag_full.startswith("</")
                selfclose = tag_full.endswith("/>") or tag in ("img", "br", "input", "hr")
                if not closing and not selfclose:
                    # 抓 inner text 直到匹配的下一个开/闭标签
                    close = html.find("<", gt + 1)
                    inner = html[gt + 1:close if close >= 0 else len(html)]
                    inner = re.sub(r"<[^>]+>", "", inner).strip()
                    out.append((tag, h_mod.unescape(inner)))
                else:
                    out.append((tag + ("/" if selfclose and not closing else ""), ""))
            i = gt + 1
        return out

    def test_hunyuan_interactive_panels_expand_all_items_without_execution(self):
        from ops.hunyuan_research import expand_interactive_source, normalize_research_markdown
        source = '@@@coverCard\ntitle = "Example"\ndate = "2026年12月23日"\nmedia_src = "https://example.test/cover.png"\n@@@\n@@@tabContentCard\n[[tabs]]\nlabel = "第一标签"\nname = "VideoList"\n[[tabs.data.items]]\ntype = "video"\nmedia_src = "https://example.test/one.mp4"\ndescription = "Prompt: # 不应成为文章标题"\n[[tabs]]\nlabel = "第二标签"\nname = "VideoList"\n[[tabs.data.items]]\ntype = "video"\nmedia_src = "https://example.test/two.mp4"\nposter = "https://example.test/poster.png"\n[[tabs]]\nlabel = "第三标签"\nname = "TabInfoCard"\n[tabs.data]\nlabel = "品牌"\nrole = "产品经理"\nnickname = "作者"\ncontent = "完整评价"\n@@@\n@@@mediaGallerySwiper\n[[items]]\nmedia_src = "https://example.test/image.png"\ndescription = "[{type: \'text\', content: \'论文：\'},{type: \'link\', content: \'论文原文\',url:\'https://example.test/paper\'}]"\n@@@\n@@@tabChartCard\n[[tabs]]\nlabel = "评测"\ncontent = "```echarts\\n{xAxis: { name: \'Cost\' }, yAxis: { name: \'Performance\' }, series:[{data:[{name:\'M\',value:[0.2,42.1]}]}]}\\n```"\n@@@\n'
        result = normalize_research_markdown(expand_interactive_source(source, title="Example", date="2026-12-23"))
        self.assertEqual(2, result.count("[观看原始视频]"))
        self.assertIn("第二标签", result)
        self.assertIn("完整评价", result)
        self.assertIn("![官方演示预览图](https://example.test/poster.png)", result)
        self.assertIn("> Prompt: # 不应成为文章标题", result)
        self.assertIn("论文：[论文原文](https://example.test/paper)", result)
        self.assertIn("| M | 0.2 | 42.1 |", result)
        self.assertNotIn("@@@", result)
        with self.assertRaises(ValueError):
            expand_interactive_source(source.replace("VideoList", "UnknownWidget"), title="Example", date="2026-12-23")
        with self.assertRaises(ValueError):
            expand_interactive_source(source, title="wrong", date="2026-12-23")

    def test_hunyuan_comparison_documents_and_scene_panels(self):
        from ops.hunyuan_research import expand_interactive_source, normalize_research_markdown
        source = '@@@tabContentCard\n[[tabs]]\nlabel = "评测图"\nname = "TranslationEvaluation"\n[tabs.data]\ncontent = "![结果](https://example.test/eval.png)"\n[[tabs]]\nlabel = "模型对照"\ndescription = "完整作者分析"\nname = "ModelCompareCard"\n[tabs.data]\nsystemPrompt = "system example"\nuserInput = "user example"\n[[tabs.data.models]]\nname = "M1"\ncontent = "answer one"\n[[tabs.data.models]]\nname = "M2"\ncontent = "answer two"\n[[tabs]]\nlabel = "文档"\nname = "DocChatCard"\n[tabs.data]\nuserInput = "question"\n[[tabs.data.files]]\nname = "example.docx"\nfile_src = "https://example.test/file.docx"\n[tabs.data.model]\nname = "Model"\ncontent = "document response"\n[[tabs]]\nlabel = "比较"\nname = "TabCompareCard"\n[tabs.data]\nprompt = "compare"\n[[tabs.data.panels]]\ntitle = "first response"\ncontent = "first answer"\n[[tabs.data.panels]]\ntitle = "second response"\ncontent = "second answer"\n@@@\n@@@imageGroup\n[[images]]\nimage_src = "https://example.test/group.png"\nalt = "image group"\n@@@\n@@@videoSwiper\n[[items]]\nmedia_src = "https://example.test/example.mp4"\nfooter = "video caption"\n@@@\n@@@scenePillBar\n[[items]]\nheadline = "场景一"\n[items.scene]\nquestion = "question"\n[[items.scene.images]]\nmedia_src = "https://example.test/reference.png"\n[[items.scene.content]]\ntype = "text"\ncontent = "![结果图](https://example.test/output.png)"\n@@@\n'
        result = normalize_research_markdown(expand_interactive_source(source, title="Example", date="2026-12-23"))
        self.assertIn("完整作者分析", result)
        self.assertIn("> system example", result)
        self.assertIn("answer one", result)
        self.assertIn("answer two", result)
        self.assertIn("[example.docx](https://example.test/file.docx)", result)
        self.assertIn("document response", result)
        self.assertIn("first answer", result)
        self.assertIn("second answer", result)
        self.assertIn("[观看原始视频](https://example.test/example.mp4)", result)
        self.assertIn("![参考图 1](https://example.test/reference.png)", result)
        self.assertIn("![结果图](https://example.test/output.png)", result)
        self.assertEqual(4, result.count("!["))
        self.assertNotIn("@@@", result)

    def test_hunyuan_media_layout_and_escaped_prices(self):
        from ops.hunyuan_research import expand_interactive_source, normalize_research_markdown
        source = '@@@videoList\ntitle = ""\ndescription = ""\nfooter = "真实视频说明"\n[[items]]\nmedia_src = "https://example.test/demo.mp4"\n@@@\n<div style="display: flex; gap: 16px; align-items: center;">\n<div style="flex: 1; min-width: 0;">\nAuthor text.\n</div>\n<div style="flex: 1; min-width: 0;">\n![chart.png#S#R #center](https://example.test/chart.png)\n</div>\n</div>\n<table style="width: 100%; border-collapse: separate; border-spacing: 12px 0; table-layout: fixed; margin: 24px 0 28px;"><tr><td style="width:50%"><div style="font-weight: 650; margin-bottom: 6px;">Audio</div><audio controls preload="none" style="display: block; width: 100%;"><source src="https://example.test/a.mp3" type="audio/mpeg">你的浏览器暂不支持音频播放。</audio></td><td>Second cell text.</td></tr></table>\n!!#0080e6 **Author conclusion**!!\nCost \\$51.6 vs \\$12.5, math $R - 2\\sigma$.\n'
        result = normalize_research_markdown(expand_interactive_source(source, title="Example", date="2026-12-23"))
        self.assertIn("[观看原始视频](https://example.test/demo.mp4)", result)
        self.assertIn("[试听原始音频](https://example.test/a.mp3)", result)
        self.assertIn("Second cell text.", result)
        self.assertIn("Author text.", result)
        self.assertIn("**Author conclusion**", result)
        self.assertIn("![chart.png](https://example.test/chart.png)", result)
        self.assertIn("Cost $51.6 vs $12.5", result)
        self.assertNotIn("你的浏览器暂不支持音频播放", result)
        self.assertNotIn("<div", result)
        self.assertNotIn("<table", result)
        self.assertEqual(1, crawler_llm_intel._md_to_html(result).count('data-math='))

    def test_hunyuan_source_math_and_caption_normalization(self):
        from ops.hunyuan_research import normalize_research_markdown
        source = "# 研究\n\n![image.png](https://example.test/a.png)\n\n*!12 图 1：官方图注。!*\n\n$$ x^2 $$ 其中 $ y $ 不变。\n\n```sh\necho $HOME\n```\n\n来源[^r]。\n\n[^r]: <https://example.test/paper>"
        result = normalize_research_markdown(source)
        self.assertIn('## 研究', result)
        self.assertIn('![图 1：官方图注](https://example.test/a.png)', result)
        self.assertIn('$$\nx^2\n$$', result)
        self.assertIn('$y$', result)
        self.assertIn('echo $HOME', result)
        self.assertIn('来源〔1〕', result)
        self.assertIn('1. [https://example.test/paper](https://example.test/paper)', result)
        with self.assertRaises(ValueError):
            normalize_research_markdown('@@@tabContentCard\nunknown')

    def test_math_protection_and_untrusted_tex(self):
        sample = r"$x^2$ **$a*b$** $5 and $10. [URL](https://x.test/$x$) `$x$`" + "\n\n$$\n" + r"\frac{a}{b}" + "\n$$\n\n3. third\n4. fourth"
        for render in (crawler_llm_intel._md_to_html, self._js_html):
            with self.subTest(render=render.__name__):
                html = render(sample)
                self.assertEqual(3, html.count('data-math='))
                self.assertIn('<strong><span class="math-source"', html)
                self.assertIn('$5 and $10.', html)
                self.assertIn('href="https://x.test/$x$"', html)
                self.assertIn('<code>$x$</code>', html)
                self.assertIn('<ol start="3">', html)
                malicious = render(r'$\href{javascript:alert(1)}{<script>alert(1)</script>}$')
                self.assertNotIn('<script>', malicious)
                self.assertNotIn('href="javascript:', malicious)

    def test_math_typographic_quotes_are_not_inline_code(self):
        # Official TeX uses two backticks for an opening typographic quote.
        # It is math, not a Markdown code span between the words.
        formula = r'$(\text{``not"}, \text{``the"})$'
        sample = 'Candidates ' + formula + ' plus $x^2$. Price $5 and $10. [URL](https://x.test/$x$) `$x$`.'
        for render in (crawler_llm_intel._md_to_html, self._js_html):
            with self.subTest(render=render.__name__):
                html = render(sample)
                self.assertEqual(2, html.count('data-math='))
                self.assertIn('``not&quot;', html)
                self.assertIn('``the&quot;', html)
                self.assertNotIn('<code>not', html)
                self.assertIn('$5 and $10.', html)
                self.assertIn('href="https://x.test/$x$"', html)
                self.assertIn('<code>$x$</code>', html)
                protected = render('`' + r'$\text{ordinary}$' + '` [Source](https://x.test/$x$)')
                self.assertNotIn('data-math=', protected)

    def test_nested_example_survives_extraction_and_both_renderers(self):
        sample = "```sh\n  echo ok\n```"
        following = "This paragraph follows the example. " * 8
        page = f"<article><pre>{sample}</pre><p>{following}</p></article>"
        ex = ft.extract_article_markdown(page, "https://huggingface.co/blog/example")
        self.assertEqual(ex["reason"], "")
        self.assertEqual(ex["markdown"], f"````\n{sample}\n````\n\n{following.strip()}")
        for render in (crawler_llm_intel._md_to_html, self._js_html):
            with self.subTest(render=render.__name__):
                self.assertEqual(render(ex["markdown"]),
                                 f"<pre><code>{sample}</code></pre>\n<p>{following.strip()}</p>")

    def test_python_and_js_agree(self):
        import crawler_llm_intel as c
        for name, md in self.FIXTURES:
            with self.subTest(name):
                py = c._md_to_html(md)
                js = self._js_html(md)
                self.assertEqual(self._tokens(py), self._tokens(js),
                                 f"Python/JS tag sequence 不一致\npy={py!r}\njs={js!r}")

    FENCE_INFO_CASES = (
        ("  Python  ", "language-Python"),
        ("c++", "language-c++"),
        ("c#", "language-c#"),
        ("objective-c", "language-objective-c"),
        ("", ""),
        ("python sample.py", ""),
        ('"python"', ""),
        ("python {linenos=true}", ""),
        ("示例", ""),
    )
    FENCE_BODY = '\tprint("<tag> & value")  \n\n    中文示例'

    def test_fence_info_only_renders_a_simple_language_class(self):
        from xml.etree import ElementTree as ET

        for engine, render in (("rss", crawler_llm_intel._md_to_html),
                               ("reader", self._js_html)):
            for info, language_class in self.FENCE_INFO_CASES:
                with self.subTest(engine=engine, info=info):
                    md = f"```{info}\n{self.FENCE_BODY}\n```"
                    block = ET.fromstring(render(md))
                    self.assertEqual(block.tag, "pre")
                    self.assertEqual(block.attrib, {})
                    self.assertEqual([child.tag for child in block], ["code"])
                    code = block[0]
                    self.assertEqual(code.attrib, {"class": language_class} if language_class else {})
                    self.assertEqual(len(code), 0)
                    self.assertEqual(code.text, self.FENCE_BODY)


class TestRetryArticleKeys(unittest.TestCase):
    def test_single_retry_preserves_sibling_boundaries_and_whole_page_guard(self):
        url = "https://example.com/updates"
        html = ("<html><body><article><h1>Recent changes</h1><h2>Other feature</h2><p>"
                + "The new endpoint accepts batch jobs. " * 10 + "</p><h2>Security updates</h2><p>"
                + "Change your account settings now. " * 10 + "</p></article></body></html>")
        first = ft.bodies_key("example", url + "#legacy")
        for title, expected in (("Other feature", "ok"), ("Unknown feature", "index_page")):
            with self.subTest(title=title), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "docs/feeds").mkdir(parents=True)
                (root / "docs/feeds/articles.json").write_text(json.dumps({
                    "fields": ["title", "url", "vendor"],
                    "articles": [[title, url + "#legacy", "example"],
                                 ["Security updates", url + "#new", "example"]]}), encoding="utf-8")
                keys = root / "retry.json"
                keys.write_text(json.dumps([first]), encoding="utf-8")
                page = mock.Mock(raw=html, ok=True, status_code=200, final_url=url)
                with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                        mock.patch.object(crawler_llm_intel, "fetch_url", return_value=page) as fetch:
                    self.assertEqual(crawler_llm_intel.main(["--fetch-bodies", "--no-browser",
                                                            "--fetch-keys-file", str(keys)]), 0)
                    fetch.assert_called_once()
                saved = ft.load_bodies(root / "docs/feeds/bodies.json")
                self.assertEqual(set(saved), {first})
                self.assertEqual(saved[first]["en_status"], expected)
                _, body = ft.read_body_doc(root / saved[first]["en_path"])
                self.assertNotIn("Security updates", body)
                self.assertEqual("batch jobs" in body, expected == "ok")


class TestIndexHasSlug(unittest.TestCase):
    """阅读器用 articles.json 中的厂商 ID 和 slug 定位 Markdown 文件。

    守卫的是：字段名列表含 slug、readable 与 langs；每行 row[5] == fulltext.url_hash(row[1])；
    row[6]/row[7] 各只取自己的那组值（且同源于一次磁盘探测）。
    变异：把 crawler 里 url_hash 换成硬编码 "deadbeef0000"、删掉某一列，或让
    readable 与 langs 走两次不同的探测，本类断言变红。
    """

    def _intel(self, n=3):
        v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
        v.all_news_articles = [
            crawler_llm_intel.Article(
                title=f"post {i}", zh_title=f"文章 {i}",
                url=f"https://v.test/blog/{i}", date=f"2026-01-{i:02d}")
            for i in range(1, n + 1)
        ]
        return v

    def test_articles_json_has_slug_column(self):
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            crawler_llm_intel.write_rss_feeds(feeds, [self._intel(3)], "")
            data = json.loads((feeds / "articles.json").read_text(encoding="utf-8"))
            self.assertEqual(
                data["fields"],
                ["title", "url", "vendor", "date", "original_title", "slug",
                 "readable", "langs", "link", "kind"])
            for row in data["articles"]:
                self.assertEqual(len(row), 10)
                self.assertIn(row[9], ("news", "service", "company"))
                # row[1]=url, row[5]=slug；slug 由 fulltext.url_hash 决定
                self.assertEqual(row[5], ft.url_hash(row[1]),
                                 "slug 必须等于 fulltext.url_hash(url)，与 bodies.json 里的 slug 一致")
                self.assertRegex(row[5], r"^[0-9a-f]{12}$")
                # row[6]=readable 三态：磁盘有正文 '1' / 已判定抓不到 '0' / 还没轮到 ''
                self.assertIn(row[6], ("", "0", "1"),
                              "readable 只允许三态，页面按位置取这一列决定「读全文」按钮")
                # row[7]=langs：盘上有哪门语言的正文。'' = 建索引时还没有（正文晚索引
                # 一步落盘），页面据此退回网络探测，不许据此禁用页签。
                self.assertIn(row[7], ("", "zh", "en", "both"),
                              "langs 只允许这四值，页面按 langFlags 认这三种 + ''")
                self.assertEqual(row[6] == "1", row[7] != "",
                                 "readable 与 langs 必须同源于一次磁盘探测：'1'  ⟺ 至少一门有正文")

    def test_slug_survives_prev_index_without_slug(self):
        """上一版 articles.json 是 5 字段（无 slug），load_original_titles 只按
        字段名读 original_title，不受列数变化的影响。"""
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir(parents=True)
            (feeds / "articles.json").write_text(json.dumps({
                "fields": ["title", "url", "vendor", "date", "original_title"],
                "count": 1,
                "articles": [["中文标题", "https://a.test/x", "v", "2026-01-01",
                              "English Headline"]],
            }, ensure_ascii=False), encoding="utf-8")
            out = crawler_llm_intel.load_original_titles(feeds / "articles.json")
            self.assertEqual(out[("v", "https://a.test/x")], "English Headline")


class TestRssSizeCapDegrade(unittest.TestCase):
    """RSS 体积预算与摘要兜底。"""

    def test_summarize_short_passthrough(self):
        html = "<p>short</p>"
        self.assertEqual(crawler_llm_intel._summarize_html(html, "https://x.test/a"), html)

    def test_summarize_truncates_and_adds_link(self):
        html = "<p>" + ("x" * 800) + "</p>"
        out = crawler_llm_intel._summarize_html(html, "https://x.test/a", limit=200)
        self.assertLess(len(out), 400)
        self.assertIn("<a href=\"https://x.test/a\">", out)
        self.assertIn("阅读完整文章", out)

    def test_summarize_does_not_split_open_tag(self):
        # 截半路 <a href="... 未闭合 → 尾段丢弃
        html = "<p>hi</p><a href=\"https://x.test/a\">link</a>"
        out = crawler_llm_intel._summarize_html(html, "https://x.test/a", limit=15)
        # 15 字大概到 `<p>hi</p><a href=` 附近，末尾的半个 `<a href=` 要剥掉
        self.assertFalse(out.rstrip().endswith("<a"))
        self.assertNotIn("<a href=", out.split("<a href=\"https://x.test/a\">阅读完整文章")[0])

    def test_merged_feed_summarizes_only_the_article_needed_to_fit(self):
        from xml.etree import ElementTree as ET

        cap = 12_000
        with tempfile.TemporaryDirectory() as d, mock.patch.object(crawler_llm_intel, "RSS_MERGED_SOFT_CAP", cap):
            root = Path(d)
            feeds = root / "docs" / "feeds"
            feeds.mkdir(parents=True)
            (root / "docs/articles/v").mkdir(parents=True)
            bodies = {}
            v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
            arts = []
            for i, chars in enumerate((700, 700, 10_000, 700), start=1):
                url = f"https://v.test/blog/{i}"
                slug = ft.url_hash(url)
                rel = f"docs/articles/v/{slug}.md"
                ft.write_body_doc(root / rel,
                                  {"vendor": "v", "title": f"post {i}",
                                   "url": url, "lang": "zh", "status": "translated"},
                                  "文" * chars + f"\n\n正文结尾 {i}")
                bodies[ft.bodies_key("v", url)] = {
                    "slug": slug, "en_path": "", "zh_path": rel,
                    "en_status": "", "zh_status": "translated",
                    "translator": "native", "title": "", "date": "",
                    "captured": "", "body_sha": "", "src_lang": "zh"}
                arts.append(crawler_llm_intel.Article(title=f"post {i}", url=url,
                                                      date=f"2026-01-0{i}", zh_title=f"文章 {i}"))
            v.all_news_articles = arts
            ft.save_bodies(feeds / "bodies.json", bodies)
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds")

            data = (feeds / "llm-news-all.xml").read_bytes()
            self.assertLessEqual(len(data), cap)
            items = ET.fromstring(data).findall("channel/item")
            self.assertEqual([item.findtext("guid") for item in items], [a.url for a in reversed(arts)])
            for i, item in zip((4, 3, 2, 1), items):
                content = item.findtext("{http://purl.org/rss/1.0/modules/content/}encoded")
                if i == 3:
                    self.assertNotIn("正文结尾", content)
                    self.assertIn('href="https://v.test/blog/3">阅读完整文章', content)
                    self.assertIn(f"read.html?read=v/{ft.url_hash(arts[2].url)}", content)
                else:
                    self.assertIn(f"正文结尾 {i}", content)

    def _emit_vendor_feed(self, root, feeds, n_articles, body_size, cap):
        """给单厂商 v 造 n_articles 篇、每篇 body_size 字的中文正文，跑 write_rss_feeds，
        返回 (单厂商流文本, 合并流文本)。cap 用于触发/不触发降级。"""
        old_cap = crawler_llm_intel.RSS_SOFT_CAP
        try:
            crawler_llm_intel.RSS_SOFT_CAP = cap
            bodies = {}
            v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
            arts = []
            (root / "docs/articles/v").mkdir(parents=True, exist_ok=True)
            for i in range(1, n_articles + 1):
                url = f"https://v.test/blog/{i}"
                slug = ft.url_hash(url)
                rel = f"docs/articles/v/{slug}.md"
                ft.write_body_doc(root / rel,
                                  {"vendor": "v", "title": f"post {i}", "url": url,
                                   "lang": "zh", "status": "translated"}, "正文" * body_size)
                bodies[ft.bodies_key("v", url)] = {
                    "slug": slug, "en_path": "", "zh_path": rel, "en_status": "",
                    "zh_status": "translated", "translator": "native", "title": "",
                    "date": "", "captured": "", "body_sha": "", "src_lang": "zh"}
                arts.append(crawler_llm_intel.Article(
                    title=f"post {i}", url=url, date=f"2026-01-{i:02d}", zh_title=f"文章 {i}"))
            v.all_news_articles = arts
            ft.save_bodies(feeds / "bodies.json", bodies)
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds",
                                              merged_limit=100, vendor_limit=50)
            return ((feeds / "llm-news-v.xml").read_text(encoding="utf-8"),
                    (feeds / "llm-news-all.xml").read_text(encoding="utf-8"))
        finally:
            crawler_llm_intel.RSS_SOFT_CAP = old_cap

    def test_vendor_feed_degrades_over_cap(self):
        """新行为：单厂商流超 RSS_SOFT_CAP 也降级（旧版写死「单厂商不降级」→ 大厂商流长到 MB 订不动）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); feeds = root / "docs" / "feeds"; feeds.mkdir(parents=True)
            vtext, _ = self._emit_vendor_feed(root, feeds, n_articles=20, body_size=800, cap=5000)
            self.assertIn("正文降级为首段摘要", vtext, "超大单厂商流必须降级")
            self.assertIn("阅读完整文章", vtext)

    def test_small_vendor_feed_keeps_full_text(self):
        """反向：小单厂商流不越线 → 保留全文，不降级（全文体验仍在，只是不塞爆合并流）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); feeds = root / "docs" / "feeds"; feeds.mkdir(parents=True)
            vtext, _ = self._emit_vendor_feed(root, feeds, n_articles=2, body_size=10, cap=500000)
            self.assertNotIn("正文降级为首段摘要", vtext)
            self.assertIn("<content:encoded>", vtext, "小流仍带全文 content")


class TestRssContentEncoded(unittest.TestCase):
    """R2：md→html helper + content:encoded 注入。

    - _md_to_html 覆盖 ATX 标题 / 段落 / 有序 / 无序 / 代码栅栏 / 表格 /
      链接 / 图片 / 粗体 / 斜体 / inline code
    - 危险标签 <script>/<iframe>/<style> 一律剥除
    - _rss_cdata 处理内部 `]]>` 拆分
    - write_rss_feeds 从 bodies.json 定位 .md/.en.md → 塞 content:encoded；
      文件缺失或正文为空则不塞该字段
    """

    def test_md_heading_para_list_code(self):
        md = "# Title\n\nHello **world**, meet `code`.\n\n- a\n- b\n\n1. one\n2. two\n\n```\nprint(1)\n```\n"
        html = crawler_llm_intel._md_to_html(md)
        self.assertIn("<h1>Title</h1>", html)
        self.assertIn("<strong>world</strong>", html)
        self.assertIn("<code>code</code>", html)
        self.assertIn("<ul><li>a</li><li>b</li></ul>", html)
        self.assertIn("<ol><li>one</li><li>two</li></ol>", html)
        self.assertIn("<pre><code>print(1)</code></pre>", html)

    def test_md_table(self):
        md = "| Model | Score |\n|---|---|\n| A | 1 |\n| B | 2 |\n"
        html = crawler_llm_intel._md_to_html(md)
        self.assertIn("<thead>", html)
        self.assertIn("<th>Model</th>", html)
        self.assertIn("<td>A</td>", html)
        self.assertEqual(html.count("<tr>"), 3)

    def test_md_link_image(self):
        md = "See [docs](https://x.test/a) and ![alt](https://x.test/p.png).\n"
        html = crawler_llm_intel._md_to_html(md)
        self.assertIn('<a href="https://x.test/a">docs</a>', html)
        self.assertIn('<img src="https://x.test/p.png" alt="alt">', html)

    def test_md_url_scheme_allowlist(self):
        """可执行协议不许进 href/src：语料是不可信第三方 HTML。

        实测 Hugging Face 社区评论里有人专门丢 XSS 探针，而 `[x](javascript:...)`
        一旦套成 `<a href="javascript:...">` 就是点击即执行的存储型 XSS。
        """
        md = ("[js](javascript:alert(1)) [JS](JaVaScRiPt:alert(1)) "
              "[v](vbscript:msgbox(1)) [d](data:text/html,<b>hi</b>)\n")
        html = crawler_llm_intel._md_to_html(md)
        for bad in ("javascript:", "JaVaScRiPt:", "vbscript:", "data:text/html"):
            self.assertNotIn(f'href="{bad}', html, html)
        self.assertNotIn("<a ", html, "整行都非白名单 → 一个链接都不该套出来")
        # 丢的是链接形态不是内容：显示文字照留。（尾部那个 `)` 是这个极简渲染器
        # 对「目标串里带括号」的一贯形态，与白名单无关，两侧同形）
        self.assertEqual(html.strip(), "<p>js) JS) v) d</p>")

        self.assertNotIn("<img", crawler_llm_intel._md_to_html("![x](javascript:alert(1))\n"))
        img = crawler_llm_intel._md_to_html("![封面图](javascript:alert)\n")
        self.assertEqual(img.strip(), "<p>封面图</p>", "渲染不出来的图退化成 alt")
        # `data:image/...` 是语料里真实存在的内联 logo（实测 8 处），img 侧放行
        ok = crawler_llm_intel._md_to_html("![x](data:image/png;base64,AAAA)\n")
        self.assertIn('<img src="data:image/png;base64,AAAA"', ok)

        good = crawler_llm_intel._md_to_html(
            "[a](https://x.test/a) [b](http://x.test/b) [m](mailto:a@x.test) "
            "[t](tel:+1) [r](../blog/post) [c](#section)\n")
        self.assertEqual(good.count("<a "), 6, good)

        # 语料实测：inception_labs 正文里有源站的 `about:blank` 占位链接
        # （真实链接是页面脚本填的）。它点不动，但显示文字是内容 → 只丢链接保文字。
        about = crawler_llm_intel._md_to_html("[SearchBlox](about:blank) 正在为企业提供搜索。\n")
        self.assertNotIn("<a ", about)
        self.assertIn("<p>SearchBlox 正在为企业提供搜索。</p>", about)

        # 语料实测行（HF 评论里的探针）：属性突破本来就不成立，现在也不该出标签
        payload = ('![](https://cdn-avatars.huggingface.co/v1/a"><img '
                   'src=x onerror=window.__av296=1>.png)\n')
        out = crawler_llm_intel._md_to_html(payload)
        self.assertNotIn("<img", out)
        self.assertIn("&quot;&gt;&lt;img", out)

    def test_md_strips_unsafe_tags(self):
        """语料正文里的 <script> 原文要**变成转义文本**（读者看见字面量、浏览器不当标签执行）。"""
        html = crawler_llm_intel._md_to_html("Type `<script>alert(1)</script>` in your config.\n")
        # 关键：不能出现**未转义**的 <script> 标签
        self.assertNotIn("<script>", html)
        # 转义后是字面量，浏览器不会当标签解析——alert(1) 作为文本无害
        self.assertIn("&lt;script&gt;", html)
        # 段落形态直接扔 raw HTML 也一样被 escape
        raw = "before\n\n<script>alert(1)</script>\n\nafter\n"
        out = crawler_llm_intel._md_to_html(raw)
        self.assertNotIn("<script>", out)

    def test_md_escapes_angle_brackets(self):
        # 正文里 "<div>" 不该被当标签解读
        html = crawler_llm_intel._md_to_html("Type `<div>` to open a container.\n")
        self.assertIn("&lt;div&gt;", html)
        self.assertNotIn("<div>", html)

    def test_rss_cdata_splits_embedded_close(self):
        wrapped = crawler_llm_intel._rss_cdata("abc]]>def")
        self.assertTrue(wrapped.startswith("<![CDATA["))
        self.assertTrue(wrapped.endswith("]]>"))
        # 内部 `]]>` 被拆成 `]]` + `]>` 转义
        self.assertIn("]]]]><![CDATA[>", wrapped)
        # 反过来拼接应还原字面量
        self.assertEqual(wrapped.replace("<![CDATA[", "").replace("]]>", "").replace("]]]]>", "]]"), "abc]]>def")

    def test_write_rss_feeds_injects_body(self):
        """给定 corpus 里真实一份 .en.md，write_rss_feeds 把它塞进 content:encoded。

        语料布局：feeds_dir = <root>/docs/feeds，正文 = <root>/docs/articles/<vendor>/<slug>.md。
        _body_html_for 从 entries 的相对路径 + feeds_dir.parent.parent 拼出绝对路径。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            feeds = root / "docs" / "feeds"
            feeds.mkdir(parents=True)
            url = "https://openai.test/blog/1"
            slug = ft.url_hash(url)
            zh_rel = f"docs/articles/openai/{slug}.md"
            en_rel = f"docs/articles/openai/{slug}.en.md"
            (root / "docs/articles/openai").mkdir(parents=True)
            ft.write_body_doc(root / en_rel,
                              {"vendor": "openai", "title": "Hello", "url": url,
                               "lang": "en", "status": "ok"},
                              "# Hello\n\nBody **world**.\n")
            ft.write_body_doc(root / zh_rel,
                              {"vendor": "openai", "title": "你好", "url": url,
                               "lang": "zh", "status": "translated"},
                              "# 你好\n\n正文 **世界**.\n")
            bodies = {ft.bodies_key("openai", url): {
                "slug": slug, "en_path": en_rel, "zh_path": zh_rel,
                "en_status": "ok", "zh_status": "translated",
                "translator": "agent", "title": "", "date": "", "captured": "",
                "body_sha": "", "src_lang": "en"}}
            ft.save_bodies(feeds / "bodies.json", bodies)
            v = crawler_llm_intel.VendorIntel(vendor_id="openai", brand="OpenAI",
                                              homepage="", products=[])
            v.all_news_articles = [crawler_llm_intel.Article(
                title="Hello", url=url, date="2026-01-01", zh_title="你好")]
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds", lang_table={"openai.test": "en", "x.test": "en"})
            zh_xml = (feeds / "llm-news-openai.xml").read_text(encoding="utf-8")
            en_xml = (feeds / "llm-news-openai.en.xml").read_text(encoding="utf-8")
            self.assertIn("<content:encoded>", zh_xml)
            self.assertIn("正文", zh_xml)
            self.assertIn("<strong>世界</strong>", zh_xml)
            self.assertIn("在线阅读", zh_xml, "feed 正文要能直接点进中文全文页")
            self.assertNotIn("站内阅读", zh_xml)
            self.assertIn("lang=zh", zh_xml)
            self.assertIn("<content:encoded>", en_xml)
            self.assertIn("<strong>world</strong>", en_xml)
            self.assertIn("Read online:", en_xml, "英文 feed 顶部链接须用英文前缀")
            self.assertNotIn("在线阅读", en_xml)
            self.assertIn("lang=en", en_xml, "英文 feed 也要有英文全文页")

    def test_write_rss_feeds_no_content_when_missing_file(self):
        """缺正文文件 → 该 item 不写 content:encoded（不编造、不塞空字段）。"""
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            url = "https://openai.test/blog/gone"
            slug = ft.url_hash(url)
            en_rel = f"docs/articles/openai/{slug}.en.md"
            # ledger 说 en_status=ok 但磁盘没文件
            bodies = {ft.bodies_key("openai", url): {
                "slug": slug, "en_path": en_rel, "zh_path": "",
                "en_status": "ok", "zh_status": "", "translator": "",
                "title": "", "date": "", "captured": "",
                "body_sha": "", "src_lang": "en"}}
            ft.save_bodies(feeds / "bodies.json", bodies)
            v = crawler_llm_intel.VendorIntel(vendor_id="openai", brand="OpenAI",
                                              homepage="", products=[])
            v.all_news_articles = [crawler_llm_intel.Article(
                title="Gone", url=url, date="2026-01-01")]
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds")
            zh_xml = (feeds / "llm-news-openai.xml").read_text(encoding="utf-8")
            self.assertNotIn("<content:encoded>", zh_xml)

    def test_rss_root_declares_content_ns(self):
        """xmlns:content 必须在 <rss> 根声明，否则 <content:encoded> 是非法 XML。"""
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
            v.all_news_articles = [crawler_llm_intel.Article(
                title="Hi", url="https://v.test/1", date="2026-01-01")]
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds")
            zh = (feeds / "llm-news-v.xml").read_text(encoding="utf-8")
            self.assertIn('xmlns:content="http://purl.org/rss/1.0/modules/content/"', zh)


class TestFulltextLedgerFetch(unittest.TestCase):
    """bodies.json ledger + fetch_bodies（注入 fetch，无网络）+ 翻译队列/mark。"""

    def _stub_fetch(self, mapping, default=("<body>checking your browser</body>", False, 403, "")):
        def fetch(url):
            return mapping.get(ft.normalize_url(url), default)
        return fetch

    def _long_body(self):
        return "<article><h1>T</h1><p>" + "This is substantial English body text. " * 40 + "</p></article>"

    def test_save_bodies_is_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bodies.json"
            b = {"b\thttps://x": {"slug": "2"}, "a\thttps://y": {"slug": "1"}}
            ft.save_bodies(p, b)
            first = p.read_bytes()
            ft.save_bodies(p, dict(reversed(list(b.items()))))
            self.assertEqual(p.read_bytes(), first)

    def test_validate_flags_en_ok_without_file(self):
        with tempfile.TemporaryDirectory() as d:
            b = {"openai\thttps://a/p": {"slug": "deadbeef1234",
                "en_path": "docs/articles/openai/deadbeef1234.en.md", "en_status": "ok"}}
            errs = ft.validate_bodies(Path(d), b)
            self.assertTrue(any("deadbeef1234.en.md" in e for e in errs))

    def test_validate_flags_fetch_failed_with_body(self):
        with tempfile.TemporaryDirectory() as d:
            slug = "aaaa1111bbbb"
            f = Path(d) / "docs/articles/openai"
            f.mkdir(parents=True)
            ft.write_body_doc(f / f"{slug}.en.md",
                              {"vendor": "openai", "status": "fetch_failed", "url": "https://a/p"}, "编造的正文")
            b = {f"openai\thttps://a/p": {"slug": slug, "en_path": f"docs/articles/openai/{slug}.en.md",
                "en_status": "fetch_failed"}}
            self.assertTrue(any("编造" in e or "非空" in e for e in ft.validate_bodies(Path(d), b)))

    def test_refuses_body_already_held_by_another_row(self):
        """不同 URL 抓回同一份内容（首页/空壳回退）→ 第二行不许再存一遍。

        回归：modular.com 三篇博客重抓后都落到「Inference reimagined…」营销首页，
        17,209 字逐字相同，产物侧的 duplicate_body_groups 当场报红。写入侧要有同一句话。
        """
        page = ("<article><h1>Inference reimagined</h1><p>"
                + "One unified stack for AI across GPUs and CPUs. " * 20 + "</p></article>")

        def fetch(u, *a, **kw):
            return (page, True, 200, u)

        rows = [{"vendor": "modular", "url": "https://m.test/blog/a", "title": "A",
                 "date": "", "original_title": "A"},
                {"vendor": "modular", "url": "https://m.test/blog/b", "title": "B",
                 "date": "", "original_title": "B"}]
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-09")
            a = bodies[ft.bodies_key("modular", rows[0]["url"])]
            b = bodies[ft.bodies_key("modular", rows[1]["url"])]
            self.assertEqual(a["en_status"], "ok", "第一行按正常文章收")
            self.assertEqual(b["en_status"], "index_page",
                             "同一份内容已经属于另一条了，这条就没有正文")
            rel = b.get("en_path")
            self.assertFalse(rel and (Path(d) / rel).is_file()
                             and (ft.read_body_doc(Path(d) / rel)[1] or "").strip(),
                             "被拒收的行不许留着非空正文")

    def test_kimi_missing_exact_update_does_not_archive_full_page(self):
        base = "https://platform.kimi.com/docs/changelog"
        source = ('<main><div id="content" class="mdx-content"><p>' + "官方平台更新记录。" * 60
                  + '</p><div class="update" id="2026年8月"><p>八月正式更新仅这一条。</p></div>'
                  '<div class="update" id="2026年7月"><p>七月公告不应混入。</p></div></div></main>')
        rows = [{"vendor": "moonshot_kimi", "url": base + "#2026年8月", "title": "八月更新", "date": ""},
                {"vendor": "moonshot_kimi", "url": base + "#2026年8月31日", "title": "旧日锚点", "date": ""}]
        fetch = lambda _: (source, True, 200, base)
        with tempfile.TemporaryDirectory() as tmp:
            bodies = {}
            ft.fetch_bodies(Path(tmp), rows[:1], bodies, fetch=fetch, today="2026-12-23")
            entry = bodies[ft.bodies_key("moonshot_kimi", rows[0]["url"])]
            self.assertEqual("native", entry["translator"])
            fm, body = ft.read_body_doc(Path(tmp) / entry["zh_path"])
            self.assertEqual("", fm["date"])
            self.assertEqual("## 2026年8月\n\n八月正式更新仅这一条。", body)
        with tempfile.TemporaryDirectory() as tmp:
            bodies = {}
            ft.fetch_bodies(Path(tmp), rows[1:], bodies, fetch=fetch, today="2026-12-23")
            entry = bodies[ft.bodies_key("moonshot_kimi", rows[1]["url"])]
            self.assertEqual("index_page", entry["en_status"])
            self.assertEqual("", ft.read_body_doc(Path(tmp) / entry["en_path"])[1])

    def test_refuses_whole_page_on_shared_changelog_page(self):
        """带 fragment 的条目 + 同页还有其他条目 + 切不出「这一条」→ 记 index_page。

        回归的是重抓那次实测：streamlake 3 行各存了同一份 7,100 字整页，把上一轮的
        清理原地撤销。产物侧的守卫（`duplicate_body_groups`）只能事后报红，写入侧
        必须自己拒收。
        """
        page = ("<article><h1>Release notes</h1><p>"
                + "The changelog page describing everything. " * 30 + "</p></article>")

        def fetch(u, *a, **kw):
            return (page, True, 200, u)

        rows = [{"vendor": "openai", "url": "https://a.test/log#e1", "title": "Entry one",
                 "date": "", "original_title": "Entry one"},
                {"vendor": "openai", "url": "https://a.test/log#e2", "title": "Entry two",
                 "date": "", "original_title": "Entry two"}]
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-09")
            for r in rows:
                e = bodies[ft.bodies_key("openai", r["url"])]
                self.assertEqual(e["en_status"], "index_page",
                                 "切不出「这一条」就不许把整页当正文写下来")
                rel = e.get("en_path")
                if rel:
                    self.assertFalse((Path(d) / rel).is_file()
                                     and (ft.read_body_doc(Path(d) / rel)[1] or "").strip(),
                                     "index_page 的行不许留着非空正文")

        # 反面对照：这一页只有这一个条目时，整页**就是**这一条，照旧收
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            ft.fetch_bodies(Path(d), rows[:1], bodies, fetch=fetch, today="2026-10-09")
            e = bodies[ft.bodies_key("openai", rows[0]["url"])]
            self.assertEqual(e["en_status"], "ok", "单条页不该被这条规则误伤")
            self.assertTrue((Path(d) / e["en_path"]).is_file())

    def test_fetch_bodies_writes_ok_and_updates_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "openai", "url": "https://a.com/p", "title": "T",
                     "date": "2026-01-01", "original_title": "T"}]
            bodies = {}
            with mock.patch.object(ft, "strip_page_furniture", wraps=ft.strip_page_furniture) as clean:
                n = ft.fetch_bodies(Path(d), rows, bodies,
                                    fetch=self._stub_fetch({"https://a.com/p": (self._long_body(), True, 200, "https://a.com/p")}),
                                    today="2026-10-05")
            self.assertTrue(clean.called)
            self.assertEqual(n, 1)
            e = bodies[ft.bodies_key("openai", "https://a.com/p")]
            self.assertEqual(e["en_status"], "ok")
            self.assertTrue((Path(d) / e["en_path"]).exists())

    def test_fetch_bodies_records_fetch_failed_no_body(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "x", "url": "https://spa/app", "title": "T", "date": "", "original_title": "T"}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=self._stub_fetch({}), today="2026-10-05")
            e = bodies[ft.bodies_key("x", "https://spa/app")]
            self.assertEqual(e["en_status"], "fetch_failed")
            _fm, body = ft.read_body_doc(Path(d) / e["en_path"])
            self.assertEqual(body.strip(), "")

    def test_fetch_bodies_only_missing_skips_existing(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "openai", "url": "https://a.com/p", "title": "T", "date": "", "original_title": "T"}]
            fetch = self._stub_fetch({"https://a.com/p": (self._long_body(), True, 200, "https://a.com/p")})
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-05")
            self.assertEqual(ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-06"), 0)

    def test_retry_unreadable_retries_only_judged_unreadable(self):
        """`index_page` 是判定不是事实：只有显式重试才重抓，且有译文的行永远不碰。

        回归的是「标了就永远翻不回来」：CI 每日巡检走 only_missing，标过 index_page
        的行再也不会被看一眼。源站改版、或当初判错，都需要一个比 `--refresh`
        （连好正文一起重抓）窄得多的出口。
        """
        with tempfile.TemporaryDirectory() as d:
            url = "https://a.com/log#entry-2"
            key = ft.bodies_key("openai", url)
            rows = [{"vendor": "openai", "url": url, "title": "T",
                     "date": "", "original_title": "T"}]
            calls = []

            def fetch(u, *a, **kw):
                calls.append(u)
                return (self._long_body(), True, 200, u)

            def judged(status):
                return {key: {"slug": "aaaa1111bbbb", "en_path": "", "en_status": status,
                              "zh_path": "", "zh_status": "", "translator": ""}}

            for status, retriable_by_default in (("index_page", False), ("paywall", True),
                                                 ("fetch_failed", True)):
                calls.clear()
                bodies = judged(status)
                ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-05")
                self.assertEqual(calls, [url] * int(retriable_by_default),
                                 "%s 默认%s" % (status, "每天重抓" if retriable_by_default
                                                else "不再被看一眼"))
                calls.clear()
                bodies = judged(status)
                n = ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-06",
                                    retry_unreadable=True)
                self.assertEqual(calls, [url], f"{status} 行带 retry_unreadable 应重抓")
                self.assertEqual(n, 1)
            # 已有真实中文译文的行：连重试都不碰（重抓会把精译冲掉）
            calls.clear()
            bodies = judged("index_page")
            bodies[key].update({"zh_status": "translated", "zh_path": "docs/articles/openai/x.md",
                                "translator": "agent"})
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-07",
                            retry_unreadable=True)
            self.assertEqual(calls, [], "zh=translated 的行不许被重抓冲掉")
            # 已有英文正文的行照旧跳过（重试不是重抓）
            calls.clear()
            bodies = judged("ok")
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-08",
                            retry_unreadable=True)
            self.assertEqual(calls, [], "en=ok 的行仍应跳过")

    def test_batch_refuses_unrelated_body(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "docs/articles/demo/other.md"
            with self.assertRaises(ValueError), ft.body_batches(root):
                ft.write_body_doc(path, {}, "错误路径")
                ft.save_bodies(root / "docs/feeds/bodies.json", {})
            self.assertFalse(path.exists())

    def test_body_upgrade_and_language_move_recover_at_ledger_boundary(self):
        import state_transaction as tx
        for native in (True, False):
            with self.subTest(native=native), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                key = "demo\thttps://a/p"
                en = "docs/articles/demo/abc.en.md"
                ledger = root / "docs/feeds/bodies.json"
                ft.write_body_doc(root / en, {"status": "ok"}, "中文原生正文。" * 80)
                bodies = {key: dict(slug="abc", en_path=en, en_status="ok")}
                if not native:
                    ft.mark_translated(root, bodies, key=key, zh_body_md="原稿", translator="mt",
                                       today="2026-10-04")
                ft.save_bodies(ledger, bodies)
                publish = tx.atomic_write_bytes

                def fail_ledger(path, data):
                    if path == ledger:
                        raise PermissionError
                    publish(path, data)

                with mock.patch.object(tx, "atomic_write_bytes", fail_ledger), \
                        self.assertRaises(PermissionError), ft.body_batches(root):
                    if native:
                        self.assertEqual(ft.reclassify_bodies(root, bodies), 1)
                    else:
                        ft.mark_translated(root, bodies, key=key, zh_body_md="精译", translator="agent",
                                           today="2026-10-05")
                    ft.save_bodies(ledger, bodies)
                self.assertTrue((root / en).exists())
                tx.recover(root)
                entry = ft.load_bodies(ledger)[key]
                self.assertEqual(entry["translator"], "native" if native else "agent")
                self.assertEqual((root / en).exists(), not native)
                fm, text = ft.read_body_doc(root / entry["zh_path"])
                self.assertEqual(fm["translator"], entry["translator"])
                self.assertEqual(text, "中文原生正文。" * 80 if native else "精译")
                tx.check_clean(root)

    def test_pending_and_mark_translated(self):
        with tempfile.TemporaryDirectory() as d:
            slug = "abcd1234ef56"
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            ft.write_body_doc(Path(d) / f"docs/articles/openai/{slug}.en.md",
                              {"status": "ok", "url": "https://a/p"}, "English body")
            bodies = {f"openai\thttps://a/p": {"slug": slug, "en_path": f"docs/articles/openai/{slug}.en.md",
                "en_status": "ok", "zh_status": "", "translator": "", "title": "T", "date": "", "captured": ""}}
            self.assertEqual(ft.pending_translation_keys(bodies), ["openai\thttps://a/p"])
            ft.mark_translated(Path(d), bodies, key="openai\thttps://a/p",
                               zh_body_md="中文正文。", translator="agent", today="2026-10-05")
            e = bodies["openai\thttps://a/p"]
            self.assertEqual(e["zh_status"], "translated")
            self.assertEqual(e["translator"], "agent")
            fm, body = ft.read_body_doc(Path(d) / e["zh_path"])
            self.assertEqual(fm["translator"], "agent")
            self.assertEqual(body, "中文正文。")
            self.assertEqual(ft.pending_translation_keys(bodies), [])

    def test_reconcile_absorbs_on_disk_translations(self):
        # 子代理只写 .md、控制者单点 reconcile：磁盘有非空译文即标 translated
        with tempfile.TemporaryDirectory() as d:
            slug = "eeee2222ffff"
            (Path(d) / "docs/articles/groq").mkdir(parents=True)
            ft.write_body_doc(Path(d) / f"docs/articles/groq/{slug}.en.md",
                              {"status": "ok", "url": "https://g/x"}, "English")
            ft.write_body_doc(Path(d) / f"docs/articles/groq/{slug}.md",
                              {"lang": "zh", "translator": "agent", "status": "translated"}, "中文译文。")
            bodies = {f"groq\thttps://g/x": {"slug": slug,
                "en_path": f"docs/articles/groq/{slug}.en.md", "en_status": "ok",
                "zh_path": "", "zh_status": "", "translator": "", "title": "T", "date": "", "captured": ""}}
            self.assertEqual(ft.reconcile_translations(Path(d), bodies), 1)
            e = bodies["groq\thttps://g/x"]
            self.assertEqual(e["zh_status"], "translated")
            self.assertEqual(e["translator"], "agent")
            self.assertEqual(ft.reconcile_translations(Path(d), bodies), 0)  # 幂等
            e["zh_status"] = ""
            ft.write_body_doc(Path(d) / e["en_path"], {"url": "https://g/x"}, "Free alpha-1.\n\nPaid beta-2.")
            ft.write_body_doc(Path(d) / e["zh_path"], {"translator": "agent"}, "免费 beta-2。\n\n付费 alpha-1。")
            self.assertEqual(ft.reconcile_translations(Path(d), bodies), 0)
            self.assertEqual(e["zh_status"], "")

    def test_iter_article_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "articles.json"
            p.write_text(json.dumps({"fields": ["title", "url", "vendor", "date", "original_title"],
                "articles": [["T", "https://a/p", "openai", "2026-01-01", "T"]]}), encoding="utf-8")
            rows = ft.iter_article_rows(p)
            self.assertEqual(rows, [{"vendor": "openai", "url": "https://a/p", "title": "T",
                                     "date": "2026-01-01", "original_title": "T"}])


class TestBodyRetryBackoff(unittest.TestCase):
    """正文抓取的失败退避：抓不到的行隔几天再试，而不是每天重打一遍。

    为什么不用状态表达这件事：`fetch_failed` 是**语义**（这篇正文我们没拿到），
    `index_page` 是**判定**（这不是文章）。把被反爬的文章改判 `index_page` 会让
    reader 与后来维护者误判，连本地 `--allow-browser` 回捞也会一起跳过 ——
    所以退避只记「下次什么时候再试」，不动任何判据。
    """

    def test_ladder_and_gone_status(self):
        """三档：临时故障走 1/2/4/7/14/30；确定性失败一次就 30 天；404/410 走 180 天。"""
        # 临时故障（没拿到响应 = 0、429、503）：短阶梯
        entry = None
        days = []
        for _ in range(7):
            entry = crawler_llm_intel.body_retry_after_fail(entry, "2026-11-01")
            days.append(entry["days"])
        self.assertEqual(days, [1, 2, 4, 7, 14, 30, 30])
        self.assertEqual(entry["next"], "2026-12-01")
        self.assertEqual(crawler_llm_intel.body_retry_after_fail(None, "2026-11-01", 503)["days"], 1)
        self.assertEqual(crawler_llm_intel.body_retry_after_fail(None, "2026-11-01", 429)["days"], 1)

        # 确定性失败（200 但没正文 / 403 反爬）：试一次就推后 30 天，不再按天重打
        for status in (200, 403):
            e = crawler_llm_intel.body_retry_after_fail(None, "2026-11-01", status)
            self.assertEqual(e["days"], crawler_llm_intel.BODY_STRUCTURAL_RETRY_DAYS,
                             f"HTTP {status} 是确定性失败，首次失败就该退到 30 天")
            self.assertEqual(e["next"], "2026-12-01")

        # 404/410：终局答复，180 天
        gone = crawler_llm_intel.body_retry_after_fail(None, "2026-11-01", 404)
        self.assertEqual(gone["days"], crawler_llm_intel.BODY_GONE_RETRY_DAYS)
        self.assertEqual(gone["next"], "2027-04-30")

    def test_due_before_and_after_next(self):
        e = {"fails": 2, "next": "2026-11-10", "days": 2}
        self.assertFalse(crawler_llm_intel.body_retry_due(e, "2026-11-09"))
        self.assertTrue(crawler_llm_intel.body_retry_due(e, "2026-11-10"))
        self.assertTrue(crawler_llm_intel.body_retry_due({}, "2026-11-10"))
        self.assertTrue(crawler_llm_intel.body_retry_due(None, "2026-11-10"))

    def test_skip_callback_means_no_request_no_write(self):
        """skip 为真时：不请求、不写文件、不回调（台账不因跳过而变）。"""
        with tempfile.TemporaryDirectory() as d:
            url = "https://a.com/p"
            rows = [{"vendor": "openai", "url": url, "title": "T", "date": "", "original_title": "T"}]
            calls, results = [], []
            ft.fetch_bodies(Path(d), rows, {}, fetch=lambda u, *a: calls.append(u) or ("", False, 0, u),
                            today="2026-11-01", skip=lambda u: True,
                            on_result=lambda u, s: results.append((u, s)))
            self.assertEqual(calls, [], "退避窗口内的行不该发请求")
            self.assertEqual(results, [], "跳过的行不该记结果")
            self.assertFalse((Path(d) / "docs" / "articles").exists())

    def test_fail_records_backoff_and_success_clears(self):
        """失败累加 fails、成功清账；临时故障第二次失败比第一次等得久。"""
        with tempfile.TemporaryDirectory() as d:
            url = "https://a.com/p"
            rows = [{"vendor": "openai", "url": url, "title": "T", "date": "", "original_title": "T"}]
            state = {}

            def on_result(u, status):
                if status == "ok":
                    state.pop(u, None)
                else:
                    state[u] = crawler_llm_intel.body_retry_after_fail(state.get(u), "2026-11-01")

            ft.fetch_bodies(Path(d), rows, {}, fetch=lambda u, *a: ("", False, 503, u),
                            today="2026-11-01", on_result=on_result)
            self.assertEqual(state[url]["fails"], 1)
            first = state[url]["days"]
            ft.fetch_bodies(Path(d), rows, {}, fetch=lambda u, *a: ("", False, 503, u),
                            today="2026-11-01", on_result=on_result)
            self.assertEqual(state[url]["fails"], 2)
            self.assertGreater(state[url]["days"], first, "连续临时失败要越等越久")

            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u, *a: ("<html><article><p>" + "x" * 400 + "</p></article></html>",
                                                 True, 200, u),
                            today="2026-11-01", on_result=on_result)
            self.assertNotIn(url, state, "抓成功要清账")

    def test_ledger_roundtrip_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / crawler_llm_intel.BODY_RETRY_LEDGER_NAME
            crawler_llm_intel._save_body_retry_ledger(p, {"https://a": {"fails": 1, "next": "2026-12-01"}})
            self.assertEqual(crawler_llm_intel._load_body_retry_ledger(p),
                             {"https://a": {"fails": 1, "next": "2026-12-01"}})
            p.write_text("{not json", encoding="utf-8")
            self.assertEqual(crawler_llm_intel._load_body_retry_ledger(p), {},
                             "台账损坏当空账，不能中断抓取")


class TestUnreachableStatus(unittest.TestCase):
    """`unreachable`：已核实取不到正文的行，默认不再每天重打。

    它和 `index_page` 是两件事：后者说「这不是文章」，前者说「这是文章（或本该有正文），
    但这条管线取不到」（反爬 / 客户端渲染 / 已下线 / 非文章页面）。混用会让 reader 与
    后来维护者分不清，也会让本地 `--allow-browser` 回捞一起跳过。
    """

    def _seed_mark_batch(self, root):
        bodies = {}
        for slug in ("aaaa1111bbbb", "cccc2222dddd"):
            url = f"https://a.com/{slug}"
            rel = f"docs/articles/openai/{slug}.en.md"
            ft.write_body_doc(root / rel, {"status": "fetch_failed", "url": url}, "")
            bodies[ft.bodies_key("openai", url)] = {
                "slug": slug, "en_path": rel, "en_status": "fetch_failed",
                "zh_path": "", "zh_status": "", "translator": ""}
        ft.save_bodies(root / "docs/feeds/bodies.json", bodies)
        crawler_llm_intel._save_body_retry_ledger(
            root / crawler_llm_intel.BODY_RETRY_LEDGER_NAME,
            {k.split("\t", 1)[1]: {"fails": 3, "next": "2026-12-01"} for k in bodies})
        return bodies

    def _snapshot_mark_files(self, root):
        return {p.relative_to(root).as_posix(): p.read_bytes()
                for p in root.rglob("*") if p.is_file() and p != root / ".runtime-state/writer.lock"}

    def test_unreachable_keeps_retry_state_until_ledger_published(self):
        import state_transaction as tx
        c = crawler_llm_intel
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self._seed_mark_batch(root)
            retry = root / c.BODY_RETRY_LEDGER_NAME
            before = retry.read_bytes()
            publish = tx.atomic_write_bytes

            def fail(path, data):
                if path.name == "bodies.json":
                    raise PermissionError
                publish(path, data)

            with mock.patch.object(c, "_repo_root", return_value=root), \
                    mock.patch.object(tx, "atomic_write_bytes", fail), self.assertRaises(PermissionError):
                c.main(["--mark-unreachable", "aaaa1111bbbb"])
            self.assertEqual(retry.read_bytes(), before)
            tx.recover(root)
            entries = ft.load_bodies(root / "docs/feeds/bodies.json")
            item = next(e for e in entries.values() if e["slug"] == "aaaa1111bbbb")
            self.assertEqual(item["en_status"], "unreachable")
            self.assertEqual(ft.read_body_doc(root / item["en_path"])[0]["status"], "unreachable")

    def test_mixed_unknown_batch_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bodies = self._seed_mark_batch(root)
            before = self._snapshot_mark_files(root)
            original = json.loads(json.dumps(bodies))
            slugs = ["aaaa1111bbbb", "missing"]
            self.assertEqual(crawler_llm_intel.mark_unreachable(root, bodies, slugs),
                             (["missing"], 0))
            self.assertEqual(bodies, original)
            self.assertEqual(self._snapshot_mark_files(root), before)
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root):
                rc = crawler_llm_intel.main([
                    "--mark-unreachable", slugs[0], "--mark-unreachable", slugs[1]])
            self.assertEqual(rc, 2)
            self.assertEqual(self._snapshot_mark_files(root), before)

    def test_readable_batch_rejected_before_any_write(self):
        # 受保护项放在最后；前面的合法失败项也不能被修改。
        for case in ("en_ok", "zh_translated", "saved_en", "unregistered_zh"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                bodies = self._seed_mark_batch(root)
                e = list(bodies.values())[-1]
                if case == "en_ok":
                    e["en_status"] = "ok"
                elif case == "zh_translated":
                    e["zh_status"] = "translated"
                    e["translator"] = "agent"
                elif case == "saved_en":
                    ft.write_body_doc(root / e["en_path"], {"status": "ok"}, "Real source body")
                else:
                    # agent 已写磁盘、reconcile 尚未登记的译文也要保护。
                    ft.write_body_doc(root / f"docs/articles/openai/{e['slug']}.md",
                                      {"status": "translated", "translator": "agent"}, "真实译文")
                ft.save_bodies(root / "docs/feeds/bodies.json", bodies)
                before = self._snapshot_mark_files(root)
                original = json.loads(json.dumps(bodies))
                slugs = [e["slug"] for e in bodies.values()]
                with self.assertRaisesRegex(ValueError, slugs[-1]):
                    crawler_llm_intel.mark_unreachable(root, bodies, slugs)
                self.assertEqual(bodies, original)
                self.assertEqual(self._snapshot_mark_files(root), before)
                with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root):
                    rc = crawler_llm_intel.main([
                        "--mark-unreachable", slugs[0], "--mark-unreachable", slugs[1]])
                self.assertEqual(rc, 2)
                self.assertEqual(self._snapshot_mark_files(root), before)

    def test_not_retried_by_default_but_retry_unreadable_reopens(self):
        with tempfile.TemporaryDirectory() as d:
            url = "https://a.com/p"
            key = ft.bodies_key("openai", url)
            rows = [{"vendor": "openai", "url": url, "title": "T", "date": "", "original_title": "T"}]
            calls = []

            def fetch(u, *a, **kw):
                calls.append(u)
                return ("", False, 404, u)

            bodies = {key: {"slug": "aaaa1111bbbb", "en_path": "", "en_status": "unreachable",
                            "zh_path": "", "zh_status": "", "translator": ""}}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-11-01")
            self.assertEqual(calls, [], "unreachable 默认不该再抓")
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-11-01",
                            retry_unreadable=True)
            self.assertEqual(calls, [url], "显式重看时才抓")

    def test_must_have_empty_body(self):
        """与 fetch_failed 同一条防编造闸：标了 unreachable 就不许有正文。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            slug = "aaaa1111bbbb"
            rel = f"docs/articles/openai/{slug}.en.md"
            ft.write_body_doc(root / rel, {"vendor": "openai", "url": "https://a.com/p",
                                           "status": "unreachable"}, "编出来的正文")
            bodies = {ft.bodies_key("openai", "https://a.com/p"):
                      {"slug": slug, "en_path": rel, "en_status": "unreachable",
                       "zh_path": "", "zh_status": "", "translator": ""}}
            errs = ft.validate_bodies(root, bodies)
            self.assertTrue(any("unreachable" in e and "非空" in e for e in errs), errs)

    def test_mark_unreachable_writes_note_and_drops_backoff(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            url = "https://a.com/p"
            key = ft.bodies_key("openai", url)
            rel = "docs/articles/openai/aaaa1111bbbb.en.md"
            ft.write_body_doc(root / rel, {"vendor": "openai", "title": "T", "url": url,
                                           "status": "fetch_failed"}, "")
            bodies = {key: {"slug": "aaaa1111bbbb", "en_path": rel, "en_status": "fetch_failed",
                            "zh_path": "", "zh_status": "", "translator": "", "body_sha": ""}}
            crawler_llm_intel._save_body_retry_ledger(
                root / crawler_llm_intel.BODY_RETRY_LEDGER_NAME,
                {url: {"fails": 3, "next": "2026-12-01", "days": 30}})

            unknown, dropped = crawler_llm_intel.mark_unreachable(
                root, bodies, ["aaaa1111bbbb"], note="403 反爬", today="2026-11-16")
            self.assertEqual(unknown, [])
            self.assertEqual(dropped, 1, "状态已表达「别再抓」，退避账要清")
            self.assertEqual(bodies[key]["en_status"], "unreachable")
            fm, body = ft.read_body_doc(root / rel)
            self.assertEqual(fm["status"], "unreachable")
            self.assertEqual(fm["note"], "403 反爬")
            self.assertEqual(body, "", "标 unreachable 必须清空正文")
            self.assertEqual(
                crawler_llm_intel._load_body_retry_ledger(
                    root / crawler_llm_intel.BODY_RETRY_LEDGER_NAME), {})
            # 未知 slug 不写盘，只回报
            unknown, _ = crawler_llm_intel.mark_unreachable(root, bodies, ["ffffffffffff"])
            self.assertEqual(unknown, ["ffffffffffff"])


class TestBodyChunkSplitter(unittest.TestCase):
    """长文分块：围栏绝不跨块、段落顺序与内容守恒、超长单段不硬切。"""

    def test_code_fence_never_split(self):
        fence = "```python\n" + "\n".join(f"v{i} = {i}" for i in range(400)) + "\n```"
        chunks = ft._split_body_chunks("intro\n\n" + fence + "\n\noutro", 1000)
        self.assertGreater(len(chunks), 1, "长围栏必须触发分块")
        self.assertTrue(any(fence in c for c in chunks), "围栏必须整段落在同一块")
        for chunk in chunks:
            self.assertEqual(chunk.count("```") % 2, 0, "每块围栏必须成对，不能跨块")

    def test_longer_and_tilde_fences_keep_embedded_backticks(self):
        for opening, closing in (("````markdown", "````"), ("~~~markdown", "~~~")):
            with self.subTest(opening=opening):
                fence = f"{opening}\n```python\n\nLoading…\n\n```\n{closing}"
                body = f"intro\n\n{fence}\n\noutro"
                self.assertIn(fence, ft._split_body_chunks(body, 30))
                self.assertIn(fence, ft.strip_page_furniture(body))

    def test_short_body_single_chunk(self):
        self.assertEqual(ft._split_body_chunks("one\n\ntwo", 10_000), ["one\n\ntwo"])

    def test_join_equals_original(self):
        paras = [f"paragraph-{i} " + "x" * 40 for i in range(30)]
        body = "\n\n".join(paras)
        chunks = ft._split_body_chunks(body, 300)
        self.assertGreater(len(chunks), 1)
        self.assertEqual("\n\n".join(chunks), body, "按块拼回必须逐字等于原文")

    def test_oversized_paragraph_kept_whole(self):
        big = "y" * 1200
        chunks = ft._split_body_chunks("a\n\n" + big + "\n\nb", 500)
        self.assertTrue(any(big in c for c in chunks), "超长单段不硬切")
        self.assertEqual(len(chunks), 3)

    def test_unclosed_fence_mirrored(self):
        body = "para\n\n```python\ncode\n\nnever closed"
        joined = "\n\n".join(ft._split_body_chunks(body, 100))
        self.assertIn("```python\ncode\n\nnever closed", joined)


class TestTranslateBodiesLlm(unittest.TestCase):
    """--ai-bodies 核心：pending 英文正文 → LLM 中文 → .md（translator=llm），不产半成品。"""

    def _seed(self, d, slug, en_body, *, zh_status="", translator="", vendor="openai"):
        (Path(d) / f"docs/articles/{vendor}").mkdir(parents=True, exist_ok=True)
        en_rel = f"docs/articles/{vendor}/{slug}.en.md"
        ft.write_body_doc(Path(d) / en_rel, {"status": "ok", "url": "https://a/p",
                                             "title": "Eng Title"}, en_body)
        key = f"{vendor}\thttps://a/p"
        bodies = {key: {"slug": slug, "en_path": en_rel, "en_status": "ok",
                        "zh_path": "", "zh_status": zh_status, "translator": translator,
                        "title": "中文标题", "date": "", "captured": ""}}
        return key, bodies

    def test_happy_path_writes_llm_translation(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "aaaa00001111", "English article body here.")
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: "这是一篇中文正文的翻译内容。",
                                        today="2026-10-06")
            self.assertEqual(n, 1)
            e = bodies[key]
            self.assertEqual(e["zh_status"], "translated")
            self.assertEqual(e["translator"], "llm")
            fm, zh = ft.read_body_doc(Path(d) / e["zh_path"])
            self.assertEqual(fm["translator"], "llm")
            self.assertEqual(fm["lang"], "zh")
            self.assertEqual(zh, "这是一篇中文正文的翻译内容。")
            self.assertEqual(ft.pending_translation_keys(bodies), [])

    def test_idempotent_skips_already_translated(self):
        with tempfile.TemporaryDirectory() as d:
            _key, bodies = self._seed(d, "bbbb00002222", "English body.",
                                      zh_status="translated", translator="agent")
            calls = []
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: calls.append(1) or "中文",
                                        today="2026-10-06")
            self.assertEqual(n, 0)
            self.assertEqual(calls, [], "已 translated 的绝不重译（幂等）")

    def test_automatic_translation_with_damaged_code_stays_pending(self):
        en = "Use this example.\n\n```sh\n  echo ok\n```"
        for backend in ("llm", "mt"):
            with self.subTest(backend), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                key, bodies = self._seed(d, "aaaa00001111", en)
                for code, expected in (("", 0), ("\n\n```sh\necho ok\n```", 0),
                                       ("\n\n```sh\n  echo ok\n```", 1)):
                    stats = {}
                    done = ft.translate_bodies_llm(root, bodies, lambda t, b: "可以使用下面这段示例代码。" + code,
                                                   today="2026-12-06", translator=backend, stats=stats)
                    self.assertEqual(done, expected)
                    self.assertEqual(stats["rejected"], 1 - expected)
                    self.assertEqual(ft.pending_translation_keys(bodies), [] if expected else [key])
                    self.assertEqual((root / "docs/articles/openai/aaaa00001111.md").exists(), bool(expected))

    def test_over_char_cap_left_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "cccc00003333", "x" * 500)
            calls = []
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: calls.append(1) or "中文翻译内容",
                                        today="2026-10-06", char_cap=200)
            self.assertEqual(n, 0)
            self.assertEqual(calls, [], "超长篇不送翻译，避免截断产半成品")
            self.assertEqual(bodies[key]["zh_status"], "")
            self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_refusal_output_not_written(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "dddd00004444", "English body.")
            # 模型吐回英文（没翻）→ 校验不过 → 留 pending、不写 .md
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: "English body.", today="2026-10-06")
            self.assertEqual(n, 0)
            self.assertEqual(bodies[key]["zh_status"], "")
            self.assertFalse((Path(d) / f"docs/articles/openai/{'dddd00004444'}.md").exists())

    def test_exception_leaves_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "eeee00005555", "English body.")

            def boom(t, b):
                raise RuntimeError("quota exhausted")
            n = ft.translate_bodies_llm(Path(d), bodies, boom, today="2026-10-06")
            self.assertEqual(n, 0)
            self.assertEqual(ft.pending_translation_keys(bodies), [key],
                             "调用异常留 pending，下次再试，不崩整批")

    def test_strips_fence_and_label(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "ffff00006666", "English body.")
            ft.translate_bodies_llm(Path(d), bodies,
                                    lambda t, b: "```markdown\n译文：这是一段中文正文。\n```",
                                    today="2026-10-06")
            _fm, zh = ft.read_body_doc(Path(d) / bodies[key]["zh_path"])
            self.assertEqual(zh, "这是一段中文正文。")

    def test_limit_caps_batch(self):
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            for i in range(5):
                slug = f"l{i:011d}"
                (Path(d) / "docs/articles/openai").mkdir(parents=True, exist_ok=True)
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{i}"}, "body")
                bodies[f"openai\thttps://a/{i}"] = {"slug": slug, "en_path": rel,
                    "en_status": "ok", "zh_status": "", "translator": "", "title": "T",
                    "date": "", "captured": ""}
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: "这是一段中文正文内容。",
                                        today="2026-10-06", limit=2)
            self.assertEqual(n, 2, "limit 封顶本次译量，控 CI 成本")

    def test_incremental_flush(self):
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            for i in range(3):
                slug = f"f{i:011d}"
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{i}"}, "body")
                bodies[f"openai\thttps://a/{i}"] = {"slug": slug, "en_path": rel,
                    "en_status": "ok", "zh_status": "", "translator": "", "title": "T",
                    "date": "", "captured": ""}
            saves = []
            ft.translate_bodies_llm(Path(d), bodies, lambda t, b: "中文翻译的正文内容。",
                                    today="2026-10-06", save=lambda b: saves.append(len(b)),
                                    flush_every=1)
            self.assertEqual(len(saves), 3, "每译一篇即落一次 ledger，中断也保住已完成项")

    def test_limit_caps_calls_not_scan(self):
        """limit 封的是「实际调用次数」：超长项不占预算，排在长文后面的短文照样轮到。

        回归：旧实现先 keys[:limit] 再过滤，若前 limit 条恰好都超长，则本轮译 0，
        短文永远排在长文后面饿死。这里把 3 篇超长排在 3 篇短文前面，limit=2 →
        应译成 2（短文）、over_cap=3、deferred=1，而不是被超长项吃光预算译 0。
        """
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            bodies = {}
            ordered = [("cap_a", "y" * 300), ("cap_b", "y" * 300), ("cap_c", "y" * 300),
                       ("short_a", "short english"), ("short_b", "short english"),
                       ("short_c", "short english")]
            for slug, eb in ordered:
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{slug}"}, eb)
                bodies[f"openai\thttps://a/{slug}"] = {"slug": slug, "en_path": rel,
                    "en_status": "ok", "zh_status": "", "translator": "", "title": slug,
                    "date": "", "captured": ""}
            stats = {}
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: "这是一段合格的中文正文翻译。",
                                        today="2026-10-06", limit=2, char_cap=100, stats=stats)
            self.assertEqual(n, 2)
            self.assertEqual(stats["over_cap"], 3)
            self.assertEqual(stats["deferred"], 1)
            self.assertEqual(stats["translated"], 2)

    def test_stats_categorizes_every_skip(self):
        """stats 把每篇归类摊开——专治「批量译了 0 篇却看不出为什么」。"""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            b2 = {}
            # 四篇各走一条出口：正常译 / 超长 / 调用抛错 / 输出校验不过
            for slug, eb in [("t_ok", "normal english prose"),
                             ("t_cap", "x" * 300),
                             ("t_err", "boom body"),
                             ("t_rej", "english echo")]:
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{slug}"}, eb)
                b2[f"openai\thttps://a/{slug}"] = {"slug": slug, "en_path": rel,
                    "en_status": "ok", "zh_status": "", "translator": "", "title": slug,
                    "date": "", "captured": ""}
            def translate2(title, en_body):
                if en_body == "boom body":
                    raise RuntimeError("HTTP 400 maxOutputTokens exceeded")
                if en_body == "english echo":
                    return "english echo"               # 原样吐回 = 没翻，校验不过
                return "这是一段合格的中文正文翻译。"
            stats = {}
            ft.translate_bodies_llm(Path(d), b2, translate2, today="2026-10-06",
                                    char_cap=100, stats=stats)
            self.assertEqual(stats["translated"], 1)
            self.assertEqual(stats["over_cap"], 1)
            self.assertEqual(stats["errored"], 1)
            self.assertEqual(stats["rejected"], 1)
            self.assertTrue(stats["errors"] and "400" in stats["errors"][0],
                            "异常样本要带出来，否则又是静默 0")


    # ---- 长文分块 / 墙钟预算-----------------------------------------

    @staticmethod
    def _long_body(paragraphs: int = 40) -> str:
        return "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(paragraphs))

    def test_long_body_chunked_into_one_translation(self):
        with tempfile.TemporaryDirectory() as d:
            body = self._long_body()
            key, bodies = self._seed(d, "chunk00001111", body)
            calls = []

            def tr(title, chunk):
                calls.append(chunk)
                return "这是一段中文译文内容。" * max(1, len(chunk) // 40)

            stats = {}
            n = ft.translate_bodies_llm(Path(d), bodies, tr, today="2026-11-18",
                                        char_cap=1000, chunk_chars=2000, chunk_max=10,
                                        stats=stats)
            self.assertEqual(n, 1)
            self.assertGreater(len(calls), 1, "超过单次上限的长文应分块多次调用")
            self.assertEqual(stats["chunked"], 1)
            self.assertEqual(bodies[key]["translator"], "llm")
            self.assertEqual(ft.pending_translation_keys(bodies), [])
            _fm, zh = ft.read_body_doc(Path(d) / bodies[key]["zh_path"])
            self.assertIn("这是一段中文译文内容", zh)

    def test_chunk_failure_keeps_whole_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "chunk00002222", self._long_body())
            calls = []

            def tr(title, chunk):
                calls.append(chunk)
                if len(calls) == 2:
                    raise RuntimeError("HTTP 500")
                return "这是一段中文译文内容。" * max(1, len(chunk) // 40)

            stats = {}
            n = ft.translate_bodies_llm(Path(d), bodies, tr, today="2026-11-18",
                                        char_cap=1000, chunk_chars=2000, chunk_max=10,
                                        stats=stats)
            self.assertEqual(n, 0)
            self.assertEqual(stats["errored"], 1)
            self.assertEqual(ft.pending_translation_keys(bodies), [key])
            self.assertFalse((Path(d) / "docs/articles/openai/chunk00002222.md").exists(),
                             "任一块失败不得写半篇")

    def test_too_many_chunks_left_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "chunk00003333", self._long_body())
            stats = {}
            n = ft.translate_bodies_llm(Path(d), bodies, lambda t, b: "中文译文内容。",
                                        today="2026-11-18", char_cap=1000,
                                        chunk_chars=800, chunk_max=1, stats=stats)
            self.assertEqual(n, 0)
            self.assertEqual(stats["over_cap"], 1, "块数超安全阀留 pending")
            self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_unsplittable_long_block_left_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "chunk00004444", "z" * 3000)
            calls = []
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: calls.append(b) or "中文译文内容。",
                                        today="2026-11-18", char_cap=100,
                                        chunk_chars=800, chunk_max=10)
            self.assertEqual(n, 0)
            self.assertEqual(calls, [], "单个超长段落切不动 → 不硬切、不送翻译")
            self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_mixed_oversized_block_is_rejected_before_any_request(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "chunk00004444", "Intro paragraph\n\n" + "z" * 3000)
            translate = mock.Mock()
            self.assertEqual(ft.translate_bodies_llm(
                Path(d), bodies, translate, today="2026-11-18", char_cap=1000,
                chunk_chars=800, chunk_max=8), 0)
            translate.assert_not_called()
            self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_invalid_chunk_cannot_be_hidden_by_a_long_valid_chunk(self):
        paragraphs = ["English explanatory prose. " * 15, "An [example](https://a/p)."]
        for invalid in ("译文：", paragraphs[1], "这是[示例](https://a/changed)。"):
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as d:
                key, bodies = self._seed(d, "chunk00004444", "\n\n".join(paragraphs))
                translate = mock.Mock(side_effect=["这是一段完整的中文译文。" * 30, invalid])
                self.assertEqual(ft.translate_bodies_llm(
                    Path(d), bodies, translate, today="2026-11-18", char_cap=400,
                    chunk_chars=410, chunk_max=8), 0)
                self.assertEqual(translate.call_count, 2)
                self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_chunk_validation_preserves_link_and_image_types_and_counts(self):
        url = "https://a.test/chart(v2).png"
        source = f"Compare the [chart]({url}) and ![throughput]({url}) at ![preview]({url})."
        translated = f"请比较 ![预览]({url})、![吞吐量]({url}) 和[图表]({url})。"
        for output, accepted in (
                (translated, 1),
                (translated.replace("![吞吐量]", "[吞吐量]"), 0),
                (translated.replace(f"[图表]({url})", url), 0),
                (translated.replace(f"![预览]({url})、", ""), 0),
        ):
            with self.subTest(output=output), tempfile.TemporaryDirectory() as d:
                key, bodies = self._seed(d, "links0000001", source)
                n = ft.translate_bodies_llm(Path(d), bodies, lambda t, b: output,
                                            today="2026-11-18", chunk_chars=800)
                self.assertEqual(n, accepted)
                if accepted:
                    self.assertEqual(ft.read_body_doc(Path(d) / bodies[key]["zh_path"])[1], output)
                else:
                    self.assertEqual(ft.pending_translation_keys(bodies), [key])
                    self.assertFalse((Path(d) / "docs/articles/openai/links0000001.md").exists())

    def test_code_only_chunk_is_kept_without_a_translation_request(self):
        with tempfile.TemporaryDirectory() as d:
            prose = "Plain English prose. " * 10
            fence = "````markdown\n```python\n" + "print(123)\n" * 20 + "```\n````"
            key, bodies = self._seed(d, "chunk00004444", f"{prose.rstrip()}\n\n{fence}")
            chinese = "这是一段完整的中文译文。" * 10
            translate = mock.Mock(return_value=chinese)
            self.assertEqual(ft.translate_bodies_llm(
                Path(d), bodies, translate, today="2026-11-18", char_cap=340,
                chunk_chars=320, chunk_max=8), 1)
            translate.assert_called_once_with("Eng Title", prose.rstrip())
            self.assertEqual(ft.read_body_doc(Path(d) / bodies[key]["zh_path"])[1],
                             f"{chinese}\n\n{fence}")

    def test_budget_stops_between_articles(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            bodies = {}
            for i in range(2):
                slug = f"budget{i}000000"
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{i}"},
                                  "short english article body")
                bodies[f"openai\thttps://a/{i}"] = {
                    "slug": slug, "en_path": rel, "en_status": "ok", "zh_path": "",
                    "zh_status": "", "translator": "", "title": "T", "date": "", "captured": ""}
            clock = {"t": 0.0}

            def fake_monotonic():
                return clock["t"]

            def tr(title, chunk):
                clock["t"] += 4.0          # 每篇耗时 4s，第二篇必然撞上 3s 预算
                return "这是一段中文译文内容。"

            stats = {}
            with mock.patch.object(ft.time, "monotonic", side_effect=fake_monotonic):
                n = ft.translate_bodies_llm(Path(d), bodies, tr, today="2026-11-18",
                                            budget_seconds=3.0, stats=stats)
            self.assertEqual(n, 1)
            self.assertEqual(stats["budget"], 1)
            self.assertEqual(len(ft.pending_translation_keys(bodies)), 1,
                             "预算到点即停，剩余留 pending 给机翻")


class TestFulltextCiInvariants(unittest.TestCase):
    """检查 CI 增量抓取、无浏览器回退、已有语料保护与失败正文留空。

    每条都在临时根里跑真实函数（注入 fetch，无网络），并配一次「故意破坏证明会咬」
    （见提交说明）——这是每日 CI 抓正文/译正文不失控、不吞语料、不编正文的底线。
    """

    def _long_body(self):
        return "<article><h1>T</h1><p>" + "Substantial English body prose. " * 40 + "</p></article>"

    # -- 守卫 1：增量有界 --------------------------------------------------
    def test_only_missing_makes_no_fetch_for_done_entries(self):
        """已 ok 的条目在 only_missing 下必须一次网络都不发（否则 CI 时长/成本失控）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            slug = "bound0000001"
            (root / "docs/articles/openai").mkdir(parents=True)
            en_rel = f"docs/articles/openai/{slug}.en.md"
            ft.write_body_doc(root / en_rel, {"status": "ok", "url": "https://a/1"}, "已有英文正文")
            bodies = {ft.bodies_key("openai", "https://a/1"): {
                "slug": slug, "en_path": en_rel, "en_status": "ok", "zh_status": "translated"}}
            rows = [{"vendor": "openai", "url": "https://a/1", "title": "T", "date": "", "original_title": "T"}]
            calls = []
            def fetch(url):
                calls.append(url)
                return (self._long_body(), True, 200, url)
            n = ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-06",
                                only_missing=True)
            self.assertEqual(n, 0)
            self.assertEqual(calls, [], "增量有界：已 ok 且未变条目不得重抓")

    # -- 守卫 2：requests-only，SPA 不崩不编 ------------------------------
    def test_spa_page_without_browser_yields_empty_failed(self):
        """无浏览器环境抓到反爬/SPA 空壳 → fetch_failed、正文留空、绝不抛异常。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [{"vendor": "x", "url": "https://spa/app", "title": "T", "date": "", "original_title": "T"}]
            bodies = {}
            blocked = ("<html><title>Just a moment</title><body>Checking your browser"
                       " before you access</body></html>")
            n = ft.fetch_bodies(root, rows, bodies,
                                fetch=lambda u: (blocked, False, 403, u), today="2026-10-06")
            e = bodies[ft.bodies_key("x", "https://spa/app")]
            self.assertEqual(e["en_status"], "fetch_failed")
            _fm, body = ft.read_body_doc(root / e["en_path"])
            self.assertEqual(body.strip(), "", "抓不到就留空，绝不把空壳/JS 壳当正文")
            self.assertEqual(ft.validate_bodies(root, bodies), [])

    # -- 守卫 3：非覆盖，清理不碰语料 --------------------------------------
    def test_archive_cleanup_does_not_touch_corpus(self):
        """write_news_archives 的 clean_removed 只清 llm-news/*.md，不得碰 docs/articles/**。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            news_dir = root / "llm-news"
            news_dir.mkdir()
            (news_dir / "gone_vendor.md").write_text("# 旧归档\n", encoding="utf-8")
            # 语料层：与 llm-news 完全不同的目录，清理逻辑不该越界删它
            art = root / "docs/articles/openai"
            art.mkdir(parents=True)
            (art / "keep.md").write_text("正文语料", encoding="utf-8")
            (art / "keep.en.md").write_text("corpus", encoding="utf-8")
            ledger = root / "docs/feeds"
            ledger.mkdir(parents=True)
            ft.save_bodies(ledger / "bodies.json", {"openai\thttps://a/1": {"slug": "keep"}})
            crawler_llm_intel.write_news_archives(news_dir, [], clean_removed=True)
            self.assertFalse((news_dir / "gone_vendor.md").exists(), "下线厂商归档应被清掉")
            self.assertTrue((art / "keep.md").exists(), "非覆盖：清理不得删 docs/articles/**")
            self.assertTrue((art / "keep.en.md").exists())
            self.assertEqual(list(ft.load_bodies(ledger / "bodies.json").keys()),
                             ["openai\thttps://a/1"], "非覆盖：清理不得清空 bodies.json")

    # -- 守卫 4：防编造，失败项正文必空 ------------------------------------
    def test_failed_rows_never_carry_body(self):
        """抓到内容但 fetch 判为失败（ok=False）时，正文文件必须留空——不得把
        半页 / 未确认来源的抽取结果当正文冻进语料（这才是「不编」真正要挡的）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [
                {"vendor": "v", "url": "https://v/ok", "title": "T", "date": "", "original_title": "T"},
                {"vendor": "v", "url": "https://v/softfail", "title": "T", "date": "", "original_title": "T"},
            ]
            bodies = {}
            def fetch(u):
                # 两页都能抽出正文，但 softfail 那页 HTTP 层判失败（5xx / 软封锁）
                if u.endswith("/ok"):
                    return (self._long_body(), True, 200, u)
                return (self._long_body(), False, 500, u)
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-06")
            bad = [k for k, e in bodies.items()
                   if e.get("en_status") in ("fetch_failed", "paywall", "index_page")]
            self.assertTrue(bad, "夹具应含失败项")
            for k in bad:
                _fm, body = ft.read_body_doc(root / bodies[k]["en_path"])
                self.assertEqual(body.strip(), "", f"防编造：{k} 状态 {bodies[k]['en_status']} 却带正文")


    # -- 守卫 5（CI 实产物兜底）：已提交语料整体过 schema ------------------
    def test_committed_corpus_passes_schema(self):
        """真实 docs/feeds/bodies.json + docs/articles/** 必须过 validate_bodies。

        巡检在抓取和翻译后检查真实产物，阻止缺文件、失败项带正文或已登记却无译文的提交。
        """
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        ledger = repo / "docs/feeds/bodies.json"
        if not ledger.exists():          # 精简检出 / fork 无语料时不硬失败
            self.skipTest("仓库无 bodies.json，跳过实产物校验")
        bodies = ft.load_bodies(ledger)
        errs = ft.validate_bodies(repo, bodies)
        self.assertEqual(errs, [], f"已提交语料未通过 validate_bodies 校验：{errs[:5]}")


    # -- 守卫 6（实产物）：台账已是中文的标题，归档行不许显示成英文 ----------------
    def test_committed_archive_titles_keep_ledger_chinese(self):
        """归档可见标题没汉字、而台账同一 URL 有汉字 = 中文被挡在展示层之外。

        `orig == 可见标题` 会被 `parse_archived_articles` 当成「故意留英文」永久冻住，
        不再有任何回访路径；但同一形态也可能是标题残骸（实测 huggingface 的
        `BenCzechMark` 掉了整段副标题、groq 18 行显示英文锚文本而台账里早有 agent
        中文标题）。只看归档分不出这两种，所以这道闸拿台账反向对。
        """
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/bodies.json").exists():
            self.skipTest("仓库无 bodies.json，跳过实产物校验")
        drift = crawler_llm_intel.find_title_drift(repo)
        self.assertEqual(drift, [], f"归档挡住了台账里已有的中文标题：{drift[:5]}")

    def test_title_drift_guard_bites_and_spares_legit_shapes(self):
        """证人要因对的理由变红：先咬一次漂移，再确认「台账也留英文」不算漂移。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            (root / "docs/feeds").mkdir(parents=True)
            a, bb = "https://x.com/a", "https://x.com/b"
            (root / "llm-news/v.md").write_text(
                f"1. [Widget]({a})（2026-01-01） <!--orig:Widget-->\n"
                f"2. [部件]({bb})（2026-01-02） <!--orig:Widget two-->\n",
                encoding="utf-8")
            bodies = {"v\t" + a: {"title": "部件"}, "v\t" + bb: {"title": "部件二"}}

            def write():
                (root / "docs/feeds/bodies.json").write_text(
                    json.dumps({"count": len(bodies), "bodies": bodies}, ensure_ascii=False),
                    encoding="utf-8")
            write()
            drift = crawler_llm_intel.find_title_drift(root)
            self.assertEqual(len(drift), 1, f"漂移应恰好抓到第 1 行：{drift}")
            self.assertTrue(drift[0].startswith("v: "), f"报警要指得出厂商文件：{drift[0]}")
            self.assertIn("'Widget'", drift[0], f"要披露被显示的英文标题：{drift[0]}")
            self.assertIn("部件", drift[0], "要披露台账里被挡住的那份中文")
            # 合法形态：台账同样留英文（真·产品名）→ 不是漂移
            bodies["v\t" + a]["title"] = "Widget"
            write()
            self.assertEqual(crawler_llm_intel.find_title_drift(root), [],
                             "台账也留英文时不该报警")
            # 无台账行的英文标题（单页锚点等）同样不归它管
            (root / "llm-news/v.md").write_text(f"3. [Solo]({a})\n", encoding="utf-8")
            self.assertEqual(crawler_llm_intel.find_title_drift(root), [])

    def test_title_drift_guard_follows_identity_not_visible_link(self):
        """带 `<!--url:-->` 的行必须按**身份**查台账，可见链接被截断不算数。

        过去这道闸拿 group(2)（可见链接）当 join 键，而 `parse_archived_articles` 与
        `fetch_bodies` 都以 group(5) 为身份：实测已提交归档里 54 行 ident≠可见链接、
        其中 47 行在台账里查不到 —— 全是单页变更日志的切片行，可见链接被截到 `…`、
        身份带完整锚点，闸对它们整片失明。这格照抄那个形态。
        """
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            (root / "docs/feeds").mkdir(parents=True)
            ident = "https://ai.google.dev/gemini-api/docs/changelog?hl=zh-cn#gemini-4-argon"
            shown = "https://ai.google.dev/gemini-api/docs/changelog?hl=z..."
            (root / "llm-news/google_gemini.md").write_text(
                f"1. [Gemini 4 Argon 正式]({shown})（2026-10-01） "
                f"<!--url:{ident}-->\n", encoding="utf-8")
            (root / "docs/feeds/bodies.json").write_text(
                json.dumps({"count": 1, "bodies": {
                    "google_gemini\t" + ident: {"title": "Gemini 4 Argon 正式发布说明"}}},
                    ensure_ascii=False), encoding="utf-8")

            # 正例：归档显示英文锚文本、台账身份行有中文 → 必须报警
            (root / "llm-news/google_gemini.md").write_text(
                f"1. [Gemini 4 Argon]({shown})（2026-10-01） <!--url:{ident}-->\n",
                encoding="utf-8")
            drift = crawler_llm_intel.find_title_drift(root)
            self.assertEqual(len(drift), 1, f"按身份查台账才抓得到：{drift}")
            self.assertIn("Gemini 4 Argon 正式发布说明", drift[0])

            # 反例：台账那边也是英文 → 合规
            (root / "docs/feeds/bodies.json").write_text(
                json.dumps({"count": 1, "bodies": {
                    "google_gemini\t" + ident: {"title": "Gemini 4 Argon"}}},
                    ensure_ascii=False), encoding="utf-8")
            self.assertEqual(crawler_llm_intel.find_title_drift(root), [],
                             "台账那边同样留英文时不算漂移")


    # -- 守卫 7（实产物）：body_sha 必须与磁盘正文对得上 ----------------------
    def test_committed_corpus_body_sha_matches_body(self):
        """语料文件 frontmatter 的 `body_sha` 缺行或指向旧正文，都在这里拦下。

        为什么单独一道：`validate_bodies` 管的是「有没有编造正文」，而 sha 假账不会
        让产物说谎——它只会让「洗稿后重算 sha」这条规矩悄悄失效（实测 bootstrap 落库
        的 1649 个文件根本没写这行，另有 452 个的 sha 对不上现存正文）。
        """
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        ledger = repo / "docs/feeds/bodies.json"
        if not ledger.exists():
            self.skipTest("仓库无 bodies.json，跳过实产物校验")
        bodies = ft.load_bodies(ledger)
        errs = ft.corpus_body_sha_mismatches(repo, bodies)
        self.assertEqual(errs, [], f"body_sha 与磁盘正文对不上：{errs[:5]}")
        # 形状证人：扫描器确实在逐个数文件，不是靠空集蒙绿
        n = sum(1 for e in bodies.values()
                for rel in (e.get("zh_path"), e.get("en_path"))
                if rel and (repo / rel).exists())
        self.assertGreater(n, 3000, f"实产物扫描没覆盖到语料规模（只看了 {n} 个文件）")

    def test_repair_body_sha_adds_fixes_and_the_guard_bites(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key = "openai\thttps://openai.com/x"
            bodies = {key: {"slug": "abc123", "en_status": "ok", "zh_status": "translated",
                            "translator": "agent",
                            "en_path": "docs/articles/openai/abc123.en.md",
                            "zh_path": "docs/articles/openai/abc123.md"}}
            body = "# 标题\n\n正文。"
            want = ft.body_sha_of(body)
            # 三种形态：缺行 / sha 是旧版本的 / 已经对
            ft.write_body_doc(root / "docs/articles/openai/abc123.md",
                              {"vendor": "openai", "title": "标题", "lang": "zh",
                               "translator": "agent", "status": "translated"}, body)
            ft.write_body_doc(root / "docs/articles/openai/abc123.en.md",
                              {"vendor": "openai", "title": "Title", "lang": "en",
                               "status": "ok", "body_sha": "deadbeefcafe"}, body)
            self.assertEqual(len(ft.corpus_body_sha_mismatches(root, bodies)), 2)
            for lang in ("en", "zh"):
                path = root / bodies[key][lang + "_path"]
                original = path.read_bytes()
                with self.subTest(lang=lang), \
                        mock.patch.object(atomic_io, "replace_with_retry", side_effect=PermissionError), \
                        self.assertRaises(PermissionError):
                    ft.repair_body_sha(root, {key: {lang + "_path": bodies[key][lang + "_path"]}})
                self.assertEqual(path.read_bytes(), original)
                self.assertFalse(list(path.parent.glob("*.tmp")))
            stats = ft.repair_body_sha(root, bodies)
            self.assertEqual((stats["added"], stats["fixed"], stats["checked"]), (1, 1, 2), stats)
            self.assertEqual(ft.corpus_body_sha_mismatches(root, bodies), [])
            # 幂等：第二次不动任何文件
            self.assertEqual(ft.repair_body_sha(root, bodies), {"added": 0, "fixed": 0, "checked": 2})
            # 修完必须是「正文逐字未动 + sha 落在闭块之前」
            fm, kept = ft.read_body_doc(root / "docs/articles/openai/abc123.md")
            self.assertEqual(kept, body, "回填不许动正文")
            self.assertEqual(fm["body_sha"], want)
            self.assertEqual(fm["translator"], "agent", "其他字段逐字保全")
            # 诱饵：正文被改掉而 sha 没跟上，这道闸必须变红（不是静默放行）
            p = root / "docs/articles/openai/abc123.md"
            p.write_text(p.read_text(encoding="utf-8").replace("正文。", "正文被改了。"),
                         encoding="utf-8", newline="\n")
            errs = ft.corpus_body_sha_mismatches(root, bodies)
            self.assertEqual(len(errs), 1, f"篡改正文必须被拦下：{errs}")
            self.assertIn("abc123.md", errs[0])


class TestTranslateBodyMt(unittest.TestCase):
    """正文机器翻译：按块处理、代码块原样保留、失败块留原文、结构不塌。"""

    def _patch_gtx(self, fn):
        patcher = mock.patch.object(provider_profiles, "_gtx_translate", fn)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_code_block_preserved_verbatim(self):
        self._patch_gtx(lambda t, timeout=8.0: "【" + t + "】")
        md = "Intro para.\n\n```python\nprint('keep')  # 别译\n```\n\nTail para."
        out = provider_profiles.translate_body_to_zh(md)
        self.assertIn("print('keep')  # 别译", out)
        self.assertNotIn("【print", out, "代码块内容不得被翻译")
        self.assertIn("【Intro para.", out, "散文块应被送去翻译")

    def test_failed_chunk_keeps_original(self):
        # 两块散文被中间的代码块分开 → 各自独立成块；gtx 只对含 B 的块失败 → 该块留原文
        def gtx(t, timeout=8.0):
            return None if "Bad B" in t else "中" + t
        self._patch_gtx(gtx)
        out = provider_profiles.translate_body_to_zh("Good A here\n\n```\ncode\n```\n\nBad B here")
        self.assertIn("中Good A here", out, "成功块被翻译")
        self.assertIn("Bad B here", out, "失败块留原文，绝不吞")
        self.assertNotIn("中Bad B", out)
        self.assertIn("```\ncode\n```", out, "中间代码块原样")

    def test_blank_lines_between_blocks_not_collapsed(self):
        self._patch_gtx(lambda t, timeout=8.0: "T:" + t)
        md = "para one\n\n```\ncode\n```\n\npara two"
        out = provider_profiles.translate_body_to_zh(md)
        self.assertIn("```\ncode\n```", out, "代码块前后空行/围栏不能被吞掉")

    def test_empty_input_passthrough(self):
        self.assertEqual(provider_profiles.translate_body_to_zh(""), "")
        self.assertEqual(provider_profiles.translate_body_to_zh("   "), "   ")

    def test_brand_transliterations_restored_in_body(self):
        """正文机翻也要回正品牌：`克劳德作品`/`拥抱脸部`/`法学硕士` 不是可交付译文。"""
        self._patch_gtx(lambda t, timeout=8.0:
                        "选择克劳德作品 5.5，在拥抱脸部上跑法学硕士。"
                        if "Claude Opus" in t else t)
        out = provider_profiles.translate_body_to_zh(
            "Claude Opus 5.5 runs on Hugging Face with the LLM.")
        self.assertIn("Claude Opus 5.5", out)
        self.assertIn("Hugging Face", out)
        self.assertIn("LLM", out)
        self.assertNotIn("克劳德", out)
        self.assertNotIn("拥抱脸", out)
        self.assertNotIn("法学硕士", out)

    def test_body_restore_requires_exact_case_in_source(self):
        """`Modular` 的小写普通词不能当品牌：正文里 modular 遍地都是。"""
        self._patch_gtx(lambda t, timeout=8.0: "这是一个模块化平台。" if "platform" in t else t)
        lower = provider_profiles.translate_body_to_zh("This is a modular platform.")
        self.assertIn("模块化", lower, "小写 modular 是普通词，不得回正成品牌")
        upper = provider_profiles.translate_body_to_zh("Modular platform")
        self.assertIn("Modular", upper, "英文源写的是品牌 Modular 时必须回正")

    def test_brand_restore_never_touches_code_fence(self):
        self._patch_gtx(lambda t, timeout=8.0: "正文里的克劳德。" if "Claude" in t else t)
        out = provider_profiles.translate_body_to_zh(
            "Claude in prose.\n\n```\n克劳德 in code\n```")
        self.assertIn("正文里的Claude。", out)
        self.assertIn("克劳德 in code", out, "``` 内部一个字都不动")

    def test_link_target_not_sent_and_restored(self):
        """gtx 会翻 URL 路径（managed-agents → management-agents），链接目标必须绕开它。"""
        sent: list[str] = []

        def gtx(t, timeout=8.0):
            sent.append(t)
            return t.replace("See", "请看")

        self._patch_gtx(gtx)
        out = provider_profiles.translate_body_to_zh(
            "See the [Claude docs](https://example.com/managed-agents?x=1) for details.")
        self.assertIn("](https://example.com/managed-agents?x=1)", out,
                      "链接目标必须逐字还原")
        self.assertNotIn("example.com", sent[0], "链接目标不得送进 gtx")
        self.assertIn("请看", out, "散文照常翻译")

    def test_link_title_kept(self):
        self._patch_gtx(lambda t, timeout=8.0: t.replace("See", "看"))
        out = provider_profiles.translate_body_to_zh(
            'See [docs](https://e.com/a "Docs") now.')
        self.assertIn('](https://e.com/a "Docs")', out)

    def test_inline_code_not_sent_to_gtx(self):
        sent: list[str] = []

        def gtx(t, timeout=8.0):
            sent.append(t)
            return "运行命令即可。"

        self._patch_gtx(gtx)
        out = provider_profiles.translate_body_to_zh(
            "Run `kubectl apply -f x.yaml` now.")
        self.assertIn("`kubectl apply -f x.yaml`", out)
        self.assertNotIn("kubectl", sent[0], "行内代码不得送进 gtx")

    def test_bare_url_and_autolink_preserved(self):
        self._patch_gtx(lambda t, timeout=8.0: "访问链接。")
        out = provider_profiles.translate_body_to_zh(
            "Visit https://example.com/production/uploads/a.png and "
            "<https://e.com/managed-agents> now.")
        self.assertIn("https://example.com/production/uploads/a.png", out)
        self.assertIn("<https://e.com/managed-agents>", out)

    def test_image_url_preserved(self):
        self._patch_gtx(lambda t, timeout=8.0: "图片：" + t)
        out = provider_profiles.translate_body_to_zh(
            "An image: ![Claude logo](https://cdn.example.com/product/uploads/logo.png) here.")
        self.assertIn("](https://cdn.example.com/product/uploads/logo.png)", out)

    def test_placeholder_survives_gtx_spacing_and_case(self):
        self._patch_gtx(lambda t, timeout=8.0:
                        t.replace("ZZTOK0ZZ", "zz tok 0 zz").replace("See", "看"))
        out = provider_profiles.translate_body_to_zh("See [x](https://e.com/a-b) now.")
        self.assertIn("](https://e.com/a-b)", out)
        self.assertNotIn("tok", out.lower(), "占位不得漏进正文")

    def test_dropped_placeholder_falls_back_to_english_chunk(self):
        self._patch_gtx(lambda t, timeout=8.0: "译文丢了链接。")
        out = provider_profiles.translate_body_to_zh("Read [docs](https://e.com/a-b) now.")
        self.assertIn("[docs](https://e.com/a-b)", out, "占位被吞时整块回退原文")
        self.assertNotIn("译文丢了链接。", out)


class TestMtBodiesCli(unittest.TestCase):
    """crawler main(["--mt-bodies"])：走机翻回调、标 translator=mt、无 key 也能跑。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.root
        self.slug = "mt12ab34cd56"
        (self.root / "docs/feeds").mkdir(parents=True)
        (self.root / "docs/articles/openai").mkdir(parents=True)
        en_rel = f"docs/articles/openai/{self.slug}.en.md"
        ft.write_body_doc(self.root / en_rel, {"status": "ok", "url": "https://a/p", "title": "Eng",
                                               "original_title": "Original: AI & APIs"},
                          "This is an English article body with plenty of words here.")
        bodies = {f"openai\thttps://a/p": {"slug": self.slug, "en_path": en_rel,
                  "en_status": "ok", "zh_path": "", "zh_status": "", "translator": "",
                  "title": "中文标题", "date": "", "captured": ""}}
        ft.save_bodies(self.root / "docs/feeds/bodies.json", bodies)

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        self.temp.cleanup()

    def test_writes_mt_translation_and_marks_mt(self):
        # MT 用 gtx，无需任何 key；这里 mock translate_body_to_zh 返回中文
        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               return_value="这是一篇中文正文的完整机翻内容。\n收藏\n42"):
            rc = crawler_llm_intel.main(["--mt-bodies"])
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        e = saved["openai\thttps://a/p"]
        self.assertEqual(e["zh_status"], "translated")
        self.assertEqual(e["translator"], "mt")
        fm, zh = ft.read_body_doc(self.root / e["zh_path"])
        self.assertEqual(fm["translator"], "mt")
        self.assertEqual(fm["original_title"], "Original: AI & APIs")
        self.assertEqual(zh, "这是一篇中文正文的完整机翻内容。")

    def test_gtx_failure_leaves_pending_no_crash(self):
        # translate_body_to_zh 原样退回（gtx 全失败）→ 校验不过 → 留 pending、不崩、不写坏
        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               side_effect=lambda b, **_kw: b):   # 返回英文原文 = 没翻
            rc = crawler_llm_intel.main(["--mt-bodies"])
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(saved["openai\thttps://a/p"]["zh_status"], "")
        self.assertEqual(ft.pending_translation_keys(saved), ["openai\thttps://a/p"])

    def test_fences_preserved_from_input_through_written_translation(self):
        ledger = self.root / "docs/feeds/bodies.json"
        key = "openai\thttps://a/p"
        en_path = self.root / ft.load_bodies(ledger)[key]["en_path"]
        prose = "Here is how the examples work."
        translated = "下面介绍这些示例的用途。"
        start = "  ```\nfirst()  \n```"
        middle = "~~~~python\n" + "print('untranslated example')\n" * 30 + "~~~~"
        nested = "````markdown\n```python\ninside()\n```\n````"
        end = "```\nlast()\n```  "
        blocks = [start, prose, middle, prose, nested, prose, end]
        ft.write_body_doc(en_path, {"status": "ok", "url": "https://a/p"}, "\n\n".join(blocks))

        with mock.patch.object(provider_profiles, "_gtx_translate", return_value=translated) as gtx:
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
        self.assertEqual([call.args[0] for call in gtx.call_args_list], [prose] * 3)
        e = ft.load_bodies(ledger)[key]
        self.assertEqual(e["translator"], "mt")
        _, body = ft.read_body_doc(self.root / e["zh_path"])
        self.assertEqual(body, "\n\n".join(translated if block == prose else block for block in blocks))

    def test_budget_is_shared_with_mt_bodies(self):
        """--mt-bodies 也吃同一个墙钟开关：默认与 --ai-bodies 同值，显式 0 关闭。"""
        seen = []

        def fake(root, bodies, translate, **kw):
            seen.append(kw.get("budget_seconds"))
            return 0

        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               return_value="这是一篇中文正文的完整机翻内容。"), \
             mock.patch.object(ft, "translate_bodies_llm", side_effect=fake):
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
            self.assertEqual(crawler_llm_intel.main(
                ["--mt-bodies", "--ai-bodies-budget-seconds", "300"]), 0)
            self.assertEqual(crawler_llm_intel.main(
                ["--mt-bodies", "--ai-bodies-budget-seconds", "0"]), 0)
        self.assertEqual(seen, [900, 300, 0])

    def test_request_finishing_after_deadline_leaves_whole_article_pending(self):
        ledger = self.root / "docs/feeds/bodies.json"
        key = "openai\thttps://a/p"
        en_path = self.root / ft.load_bodies(ledger)[key]["en_path"]
        ft.write_body_doc(en_path, {"status": "ok", "url": "https://a/p"},
                          "First paragraph.\n\n```\ncode()\n```\n\nLast paragraph.")
        elapsed = 0.0
        timeouts = []

        def translate(_text, timeout):
            nonlocal elapsed
            timeouts.append(timeout)
            elapsed += 9.0 if len(timeouts) == 1 else 2.0
            return "这是一段完整的中文译文内容。"

        with mock.patch.object(ft.time, "monotonic", side_effect=lambda: elapsed), \
             mock.patch.object(provider_profiles, "_gtx_translate", side_effect=translate):
            self.assertEqual(crawler_llm_intel.main(
                ["--mt-bodies", "--ai-bodies-budget-seconds", "10"]), 0)
        self.assertEqual(timeouts, [8.0, 1.0])
        self.assertEqual(ft.pending_translation_keys(ft.load_bodies(ledger)), [key])
        self.assertFalse(en_path.with_name(en_path.name.replace(".en.md", ".md")).exists())

    def test_budget_exhausted_leaves_body_pending(self):
        """墙钟到点即停：不写半篇、不崩，正文留 pending。"""
        clock = {"t": 0.0}

        def tick():
            clock["t"] += 5.0           # 每次读数推进 5s，1s 预算必然在首篇前到点
            return clock["t"]

        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               return_value="这是一篇中文正文的完整机翻内容。"), \
             mock.patch.object(ft.time, "monotonic", side_effect=tick):
            rc = crawler_llm_intel.main(
                ["--mt-bodies", "--ai-bodies-budget-seconds", "1"])
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(ft.pending_translation_keys(saved), ["openai\thttps://a/p"],
                         "到点不再开译，剩余留 pending 而不是写残篇")


class TestTranslationQc(unittest.TestCase):
    """翻译批次 QC：代码块逐字、URL 多重集、U+FFFD；只读。"""

    def _pair(self, root, rel, en, zh, *, url="https://v.example/a"):
        en_rel = str(Path(rel).with_suffix(".en.md")).replace("\\", "/")
        ft.write_body_doc(root / rel, {
            "vendor": "v", "title": "T", "original_title": "T", "url": url,
            "date": "", "lang": "zh", "captured": "", "extractor": "readability-v1",
            "translator": "agent", "status": "translated", "body_sha": ft.body_sha_of(zh),
        }, zh)
        ft.write_body_doc(root / en_rel, {
            "vendor": "v", "title": "T", "original_title": "T", "url": url,
            "date": "", "lang": "en", "captured": "", "extractor": "readability-v1",
            "translator": "", "status": "ok", "body_sha": ft.body_sha_of(en),
        }, en)

    def _run(self, en, zh, *, links_advisory=False):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, en, zh)
            res = ft.translation_qc(root, [rel], links_advisory=links_advisory)
        self.assertEqual(res["checked"], 1, "夹具必须真的被检查到，零检查不算通过")
        return res

    def test_qc_warns_when_source_table_is_flattened_or_rows_are_missing(self):
        source = "| Model | Cost |\n| --- | --- |\n| A | 5 |\n| B | 7 |"
        for zh in ("模型\n\n费用\n\nA\n\n5\n\nB\n\n7", "| 模型 | 费用 |\n| --- | --- |\n| A | 5 |"):
            with self.subTest(zh=zh):
                result = self._run(source, zh)
                self.assertEqual(result["hard"], 0)
                self.assertEqual(result["warn"], 1)
                self.assertIn("表格", result["files"][0]["warn"][0])

    def test_qc_preserves_table_shape_with_escaped_pipes_and_ignores_fences(self):
        example = "```\n| A | B |\n| --- | --- |\n| X | Y |\n```"
        source = example + "\n\n| Model | Cost |\n| --- | --- |\n| A \\| B | 5 |"
        target = example + "\n\n| 模型 | 费用 |\n| --- | --- |\n| A \\| B | 5 |"
        result = self._run(source, target)
        self.assertEqual(result["hard"], 0)
        self.assertEqual(result["warn"], 0)
        self.assertEqual(ft._qc_table_shapes(example), {})

    def test_qc_all_works_without_git_and_respects_vendor_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self._pair(root, "docs/articles/v/a.md", "Intro.", "介绍。")
            self._pair(root, "docs/articles/w/b.md", "Other.", "其他。")
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    mock.patch.object(crawler_llm_intel, "_corpus_changes", side_effect=AssertionError("Git")), \
                    contextlib.redirect_stdout(io.StringIO()) as buf:
                rc = crawler_llm_intel.main(["--translation-qc", "--qc-all", "--fetch-vendor", "v"])
            self.assertEqual(rc, 0)
            self.assertIn("检查 1 篇", buf.getvalue())

    def test_manual_article_review_requires_a_matching_snapshot(self):
        from ops import article_review
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "Intro.", "介绍。")
            ledger = root / "docs/feeds/bodies.json"
            ft.save_bodies(ledger, {"v" + chr(9) + "https://v.example/a": dict(
                en_status="ok", en_path=rel[:-3] + ".en.md", zh_status="translated",
                zh_path=rel, translator="agent")})
            row, = article_review.build_queue(root, {})
            self.assertEqual(row["source"], "https://v.example/a")
            self.assertEqual(row["status"], "pending")
            self.assertEqual(article_review.build_queue(root, {}, vendor="other"), [])
            decisions = {rel: dict(status="reviewed", revision=row["revision"], note="Read both sources.")}
            self.assertEqual(article_review.build_queue(root, decisions)[0]["status"], "reviewed")
            self._pair(root, rel, "Intro. A new paragraph.", "介绍。")
            self.assertEqual(article_review.build_queue(root, decisions)[0]["status"], "stale")
            (root / rel).with_suffix(".en.md").unlink()
            self.assertIn("no-reference", article_review.build_queue(root, {})[0]["signals"])

    def test_article_review_blocked_reasons_and_excluded_are_distinct(self):
        from ops import article_review
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ledger = root / "docs/feeds/bodies.json"
            entries = {}
            for slug in ("a", "b", "c", "d"):
                rel = f"docs/articles/v/{slug}.md"
                self._pair(root, rel, "Intro.", "介绍。")
                entries["v\thttps://v.example/" + slug] = dict(
                    zh_status="translated", zh_path=rel, translator="agent")
            ft.save_bodies(ledger, entries)
            rows = article_review.build_queue(root, {})
            decisions = {}
            for row, status, reason in zip(rows, ("blocked", "excluded", "reviewed", "blocked"),
                                            ("scope", "non-article", "", "missing-material")):
                item = dict(status=status, revision=row["revision"],
                            evidence=row["source"], note="Verified provenance.")
                if reason:
                    item["reason"] = reason
                self.assertTrue(article_review.valid_decision(item))
                decisions[row["path"]] = item
            self.assertFalse(article_review.valid_decision({**decisions[rows[0]["path"]], "reason": ""}))
            self.assertFalse(article_review.valid_decision({**decisions[rows[1]["path"]], "reason": "missing-material"}))
            state = root / article_review.STATE
            state.parent.mkdir(exist_ok=True)
            state.write_text(json.dumps(decisions), encoding="utf-8")
            with mock.patch.object(article_review, "__file__", str(root / "ops/article_review.py")), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(article_review.main(["--blocked", "--limit", "0", "--json"]), 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["counts"], {"blocked": 2, "excluded": 1, "reviewed": 1})
            self.assertEqual(result["blocked_reasons"], {"missing-material": 1, "scope": 1})
            self.assertEqual([row["reason"] for row in result["articles"]], ["missing-material", "scope"])
            # The exclusion never hides a changed snapshot; a new decision is required.
            self._pair(root, rows[1]["path"], "New source.", "新正文。")
            updated = article_review.build_queue(root, decisions)
            self.assertEqual(next(row for row in updated if row["path"] == rows[1]["path"])["status"], "stale")

    def test_review_queue_can_include_native_and_flag_an_exact_chinese_duplicate(self):
        from ops import article_review
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            ledger = root / "docs/feeds/bodies.json"
            key = "v\thttps://v.example/a"
            row = dict(zh_status="translated", zh_path=rel, translator="native")
            prose = "官方中文正文讨论适用条件、实际限制、使用场景和验证方式。" * 4
            self._pair(root, rel, prose, prose)
            zh = root / rel
            fm, body = ft.read_body_doc(zh)
            fm["translator"] = "native"
            ft.write_body_doc(zh, fm, body)
            ft.save_bodies(ledger, {key: row})
            self.assertEqual(article_review.build_queue(root, {}), [])
            included, = article_review.build_queue(root, {}, include_native=True)
            self.assertEqual(included["status"], "pending")
            self.assertIn("duplicated-chinese-snapshot", included["signals"])
            # Matching examples are not evidence of duplicated Chinese prose.
            fence = chr(96) * 3
            sample = "Intro.\n\n" + fence + "\n" + prose + "\n" + fence
            self._pair(root, rel, sample, sample)
            row["translator"] = "agent"
            ft.save_bodies(ledger, {key: row})
            self.assertNotIn("duplicated-chinese-snapshot", article_review.build_queue(root, {})[0]["signals"])

    def test_corpus_audit_flags_a_repeated_heading_sequence_not_a_single_heading(self):
        from ops.corpus_audit import inspect_body
        gap = "\n" + "A substantive paragraph.\n" * 8
        sections = "## Intro" + gap + "## Results" + gap + "## Methods" + gap
        rules = lambda text: [h["rule"] for h in inspect_body(text)[0]]
        self.assertIn("repeated-section-sequence", rules(sections + sections))
        self.assertNotIn("repeated-section-sequence", rules(sections + "## Results" + gap))
        fence = chr(96) * 3
        self.assertNotIn("repeated-section-sequence", rules(fence + "\n" + sections + sections + fence))

    def test_archive_screening_separates_prose_controls_and_code_literals(self):
        from ops.corpus_audit import inspect_body
        fence = chr(96) * 3
        body = "\n".join([
            "普通正文里可以说 Copy code，然后继续。", "复制代码",
            fence + "python", 'a = "![]()"; b = "[[7]]()"', fence,
            "示例： " + chr(96) + "![]()" + chr(96), "![Illustration]()",
            "![Figure](https://example.test/figure.png)",
            fence + "bash", "visible in unclosed fence", "missing close",
        ])
        findings, images = inspect_body(body)
        self.assertEqual([r["rule"] for r in findings],
                         ["unclosed-fence", "interactive-control", "image-empty-address"])
        self.assertEqual(images, {"https://example.test/figure.png": 1})
        self.assertNotIn("image-nested-address", {
            r["rule"] for r in inspect_body("![x](https://x.test/f.png)")[0]})

    def test_qwen_media_leftovers_are_advisory_and_ignore_code(self):
        from ops.corpus_audit import FAIL_ON_NEW, inspect_body
        body = "\n".join(["Expand", "00:00 / 01:26", "Use Expand to see more.",
                          "At 00:55 there is dialogue.", chr(96) * 3, "Collapse", chr(96) * 3])
        self.assertEqual(inspect_body(body, vendor="aliyun_qwen")[0],
                         [{"rule": "qwen-media-ui-label", "line": 1},
                          {"rule": "qwen-media-ui-label", "line": 2}])
        self.assertEqual(inspect_body(body, vendor="other")[0], [])
        self.assertNotIn("qwen-media-ui-label", FAIL_ON_NEW)

    def test_archive_screening_does_not_block_old_or_advisory_findings(self):
        from ops.corpus_audit import corpus_report
        fence = chr(96) * 3
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = root / "docs/articles/v/a.md"
            q = root / "docs/articles/v/new.md"
            ft.write_body_doc(p, {}, fence + "python\nx = 1")
            ft.write_body_doc(q, {}, "暂缺配图：![alt]()")
            with mock.patch("ops.corpus_audit.read_baseline_articles",
                            return_value={p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")}):
                self.assertEqual(corpus_report(root, [p, q], base="before")["hard"], [])
            ft.write_body_doc(q, {}, "![bad]([https://example.test/p.png])")
            with mock.patch("ops.corpus_audit.read_baseline_articles", return_value={}):
                self.assertEqual(corpus_report(root, [q], base="before")["hard"][0]["rule"],
                                 "image-nested-address")

    def test_batch_option_cannot_start_a_crawl(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            crawler_llm_intel.main(["--qc-batch"])
        self.assertEqual(exc.exception.code, 2)

    def test_batch_gate_scopes_backlog_and_rejects_empty_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "Intro.", "介绍。")
            ledger = root / "docs/feeds/bodies.json"
            rows = {"v\thttps://v.example/a": dict(en_status="ok", en_path=rel[:-3] + ".en.md",
                                  zh_status="translated", zh_path=rel, translator="agent"),
                    "w\tfail": dict(en_status="fetch_failed"),
                    "w\tpending": dict(en_status="ok", en_path=rel[:-3] + ".en.md")}
            ft.save_bodies(ledger, rows)
            before = ledger.read_bytes()

            def check(*args):
                buf = io.StringIO()
                with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                        contextlib.redirect_stdout(buf):
                    rc = crawler_llm_intel.main(["--translation-qc", "--qc-batch", "--qc-path", rel, *args])
                return rc, buf.getvalue()

            self.assertEqual(check("--fetch-vendor", "v")[0], 0)
            self.assertNotEqual(check("--fetch-vendor", "v", "--fetch-vendor", "unknown")[0], 0)
            rc, output = check()
            self.assertEqual(rc, 1)
            self.assertIn("fetch_failed", output)
            self.assertIn("pending", output)
            self.assertEqual(ledger.read_bytes(), before)

    def test_qc_data_image_payload_is_not_counted_as_prose(self):
        payload = "data:image/svg+xml;base64," + "A" * 12000
        source = "This article explains the verified training process and experimental results. " * 12
        translated = "本文介绍了经过验证的训练过程及实验结果，说明关键指标和应用条件。" * 12
        en = f"![Logo]({payload})\n\n" + source
        zh = f"![标志]({payload})\n\n" + translated
        self.assertNotIn("A" * 100, ft._body_text_for_lang(zh))
        self.assertIn("标志", ft._body_text_for_lang(zh))
        self.assertEqual(self._run(en, zh)["warn"], 0)
        self.assertGreater(self._run(en, f"![标志]({payload})\n\n简述。")["warn"], 0)

    def test_agent_qc_detects_untranslated_and_suspiciously_short_prose(self):
        source = "This is a long paragraph of source text. " * 20
        self.assertGreater(self._run(source, source)["hard"], 0)
        self.assertGreater(self._run(source, "介绍。")["warn"], 0)
        self.assertEqual(self._run("```\n" + source + "\n```", "```\n" + source + "\n```")["hard"], 0)

    def test_agent_qc_detects_partially_untranslated_sections(self):
        first = "This detailed explanatory passage describes the workflow and establishes the requirements for building a reliable service in production. " * 2
        second = "The following section explains the implications for users and describes the operational constraints that must be considered when configuring this service. " * 2
        prefix = "这部分中文译文覆盖了正常的功能说明、配置介绍、实际用途和使用限制。" * 25
        code = "\n\n````text\n" + first + "\n```\n" + second + "\n```\n````"
        table = "\n\n| " + first + " | " + second + " |"
        quote = "\n\n> " + first
        protected = code + table + quote
        res = self._run(first + "\n\n" + second + protected, prefix + "\n\n" + first + "\n\n" + second + protected)
        self.assertEqual(res["hard"], 0, res["files"])
        self.assertTrue(any("疑似原样复制" in w for w in res["files"][0]["warn"]), res["files"])
        resolved = self._run(first + "\n\n" + second + protected, prefix + "\n\n已完整翻译。" + protected)
        self.assertFalse(any("疑似原样复制" in w for w in resolved["files"][0]["warn"]), resolved["files"])

    def test_partial_prose_qc_ignores_protected_literal_material(self):
        paper = "- Person One, Person Two, Person Three. A Detailed Paper Describing Research Results and Experimental Conditions for Evaluating Modern Models. arXiv:2401.12345."
        prompt = "*“Please carefully evaluate the response against the supplied instructions and return the original example without changing the text in this prompt.”*"
        names = "Person One, Person Two, Person Three, Person Four, Person Five, Person Six, Person Seven, Person Eight, Person Nine, Person Ten, Person Eleven, Person Twelve, Person Thirteen, Person Fourteen, Person Fifteen, Person Sixteen"
        formula = r"\mathbf{a} = \text{This English text is used as an example in a mathematical expression and needs to remain literal so the formula continues to preserve the example as written.}"
        literal = "\n\n".join((paper, prompt, names, formula))
        self.assertEqual(ft._qc_shared_untranslated_prose(literal, literal), 0)

    def test_unknown_status_and_translator_fail_schema(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "Intro.", "介绍。")
            row = dict(en_status="ok", en_path=rel[:-3] + ".en.md", zh_status="translated",
                       zh_path=rel, translator="agent")
            self.assertEqual(ft.validate_bodies(root, {"v\thttps://v.example/a": row}), [])
            for field in ("en_status", "zh_status", "translator"):
                with self.subTest(field=field):
                    errors = ft.validate_bodies(root, {"v\thttps://v.example/a": dict(row, **{field: "typo"})})
                    self.assertTrue(any(field in error for error in errors), errors)
            for metadata in ({}, {"status": "index_page"}):
                ft.write_body_doc(root / row["en_path"], metadata, "Intro.")
                self.assertTrue(any("frontmatter" in e for e in ft.validate_bodies(root, {"v\thttps://v.example/a": row})))

    def test_good_pair_has_no_issues(self):
        res = self._run(
            "Intro.\n\n```py\nprint(1)\n```\n\n[other](https://v.example/other)",
            "介绍。\n\n```py\nprint(1)\n```\n\n[其它](https://v.example/other)")
        self.assertEqual(res["hard"], 0, res["files"])
        self.assertEqual(res["warn"], 0, res["files"])

    def test_known_original_is_required_and_machine_writers_must_copy_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "Intro.", "介绍。")
            fm, body = ft.read_body_doc(root / rel)
            for translator, original, hard in (("mt", "", 1), ("llm", "Wrong", 1),
                                               ("agent", "", 1), ("agent", "Verified", 0)):
                with self.subTest(translator=translator, original=original):
                    ft.write_body_doc(root / rel, dict(fm, translator=translator,
                                                       original_title=original), body)
                    res = ft.translation_qc(root, [rel], links_advisory=True)
                    self.assertEqual(res["hard"], hard, res["files"])
                    if hard:
                        self.assertIn("original_title", res["files"][0]["hard"][0])

    def test_inline_code_typographic_closing_delimiter_is_hard(self):
        en = "Use `:tee` and `provider.tee: true`."
        zh = "使用 `:tee» 或 `provider.tee: true»。"
        result = self._run(en, zh)
        self.assertEqual(result["hard"], 1, result["files"])
        self.assertIn("行内代码", result["files"][0]["hard"][0])
        self.assertEqual(self._run(en, "使用 `:tee` 或 `provider.tee: true`。")["hard"], 0)
        self.assertEqual(self._run(en, "这里有《引号》和「普通文字」»。")["hard"], 0)
        fenced = "\n\n```text\n`:tee»\n```"
        self.assertEqual(self._run(en + fenced, "使用 `:tee`。" + fenced)["hard"], 0)

    def test_shared_malformed_nested_url_is_hard(self):
        malformed = "https://v.example/blog/entry/(https:/v.example/docs)"
        en = f"Read [docs]({malformed})."
        zh = f"查看[文档]({malformed})。"
        result = self._run(en, zh)
        self.assertEqual(result["hard"], 2, result["files"])
        self.assertTrue(all("嵌套" in problem for problem in result["files"][0]["hard"]))
        valid = "https://v.example/docs?next=https%3A%2F%2Fv.example%2Fother"
        self.assertEqual(self._run(f"[Docs]({valid})", f"[文档]({valid})")["hard"], 0)

    def test_changed_code_block_is_hard(self):
        res = self._run("Intro.\n\n```py\nprint(1)\n```", "介绍。\n\n```py\nprint(2)\n```")
        self.assertEqual(res["hard"], 1, res["files"])
        self.assertIn("代码块", res["files"][0]["hard"][0])

    def test_groq_diff_table_cannot_hide_missing_code_in_either_language(self):
        url = "https://github.com/groq/groq-changelog/commit/" + "a" * 40
        table = "|  | `29` | `+```curl` |"
        with tempfile.TemporaryDirectory() as d:
            root, rel = Path(d), "docs/articles/groq/a.md"
            for en, zh, expected in ((table, "示例", 1), ("Example", table, 1),
                                     (table, table, 2), ("plain", "普通段落", 0)):
                self._pair(root, rel, en, zh, url=url)
                issues = ft.translation_qc_pair(root, rel)["hard"]
                self.assertEqual(len(issues), expected, issues)
                self.assertTrue(all("差异表" in issue for issue in issues))

    def test_code_block_count_mismatch_is_hard(self):
        res = self._run("Intro.\n\n```py\nprint(1)\n```",
                        "介绍。\n\n```py\nprint(1)\n```\n\n```\nextra\n```")
        self.assertIn("代码块数量", res["files"][0]["hard"][0])

    def test_fence_contents_keep_trailing_spaces_and_inner_markers(self):
        nested = "```\n```json\n{}\n```\nProse"
        self.assertEqual(ft._qc_code_blocks(nested), [("```", "```json", "{}", "```")])
        for marker in ("````", "~~~"):
            with self.subTest(marker=marker):
                en = f"Intro.\n\n{marker}md\n```\nline  \n```\n{marker}"
                zh = en.replace("Intro.", "介绍。").replace("line  ", "line")
                res = self._run(en, zh)
                self.assertEqual(res["hard"], 1, res["files"])
                self.assertIn("第 1 个代码块", res["files"][0]["hard"][0])

    def test_links_can_be_advisory_without_weakening_code_check(self):
        res = self._run(
            "Intro.\n\n```\na\n```\n\n[old](https://v.example/old)",
            "介绍。\n\n```\nb\n```\n\n[新](https://v.example/new)",
            links_advisory=True)
        self.assertEqual(res["hard"], 1, res["files"])
        self.assertEqual(res["warn"], 2, res["files"])

    def test_ledger_sha_guard_includes_source_only_and_ledger_only_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def git(*args):
                subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.test",
                                "-c", "commit.gpgsign=false", *args], cwd=root, check=True)

            git("init", "-q")
            rel = "docs/articles/v/a.en.md"
            ledger = root / "docs/feeds/bodies.json"
            row = dict(en_status="ok", en_path=rel, body_sha=ft.body_sha_of("Original"))
            def save():
                ft.save_bodies(ledger, {"v\tu": row})

            def write(body):
                ft.write_body_doc(root / rel, {"status": "ok", "body_sha": ft.body_sha_of(body)}, body)

            def check():
                with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                        contextlib.redirect_stdout(io.StringIO()):
                    return crawler_llm_intel.main(["--translation-qc"])

            write("Original")
            save()
            git("add", "docs")
            git("commit", "-qm", "baseline")
            self.assertEqual(check(), 0)
            row["body_sha"] = "stale"
            save()
            self.assertEqual(check(), 1)
            git("commit", "-qam", "historical mismatch")
            write("Changed")
            self.assertEqual(check(), 0, "已有旧值保持原样")
            row["body_sha"] = ft.body_sha_of("Changed")
            save()
            git("commit", "-qam", "aligned")
            write("Next")
            self.assertEqual(check(), 1)
            row["body_sha"] = ft.body_sha_of("Next")
            save()
            self.assertEqual(check(), 0)
            zh = "docs/articles/v/a.md"
            row.update(zh_path=zh, zh_status="translated", translator="agent")
            ft.write_body_doc(root / zh, {"status": "translated", "translator": "mt"}, "译文")
            save()
            self.assertEqual(check(), 1)
            row["translator"] = "mt"
            save()
            self.assertEqual(check(), 0)
            ft.save_bodies(ledger, {})
            self.assertEqual(check(), 1)

    def test_ledger_only_edits_recheck_pairs_and_reject_orphans(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            ledger = root / "docs/feeds/bodies.json"
            zh = "docs/articles/v/a.md"
            en = "docs/articles/v/a.en.md"
            self._pair(root, zh, "Original\n\n```\nx\n```", "译文")
            row = dict(en_path=en, en_status="ok", zh_path=zh, zh_status="translated",
                       translator="mt", body_sha=ft.body_sha_of(ft.read_body_doc(root / en)[1]))
            other = {"v\tb": {"en_status": "fetch_failed"}}
            ft.save_bodies(ledger, {**other, "v\ta": row})
            for args in (["init", "-q"], ["add", "docs"], ["commit", "-qm", "base"]):
                subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=t@example.org",
                                "-c", "commit.gpgsign=false", *args], cwd=root, check=True)

            def check(rows, expected, message=""):
                ft.save_bodies(ledger, {**other, **rows})
                with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                        contextlib.redirect_stdout(io.StringIO()) as out:
                    rc = crawler_llm_intel.main(["--translation-qc"])
                self.assertEqual(rc, expected, out.getvalue())
                self.assertIn(message, out.getvalue())

            with self.subTest("只改台账译者，仍须检查缺失代码块"):
                check({"v\ta": dict(row, translator="agent")}, 1, "HARD 代码块数量")
            with self.subTest("删除单行，正文仍在"):
                check({}, 1, "失去台账关联")
            with self.subTest("仅移除译文路径"):
                check({"v\ta": dict(row, zh_path="")}, 1, zh)
            self._pair(root, zh, "Original\n\n```\nx\n```", "译文\n\n```\nx\n```")
            check({"v\tnew": dict(row, translator="agent")}, 0)
            (root / zh).unlink()
            (root / en).unlink()
            check({}, 0)

    def test_incremental_paths_cover_committed_and_local_edits(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", d, *args], stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8").strip()

            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.test")
            git("config", "commit.gpgsign", "false")
            git("commit", "--allow-empty", "-qm", "base")
            base = git("rev-parse", "HEAD")
            corpus = root / "docs/articles/v"
            corpus.mkdir(parents=True)
            for name in ("committed.md", "deleted.md", "ignore.en.md"):
                (corpus / name).write_text(name, encoding="utf-8")
            git("add", "--", "docs/articles")
            git("commit", "-qm", "new corpus")
            (corpus / "deleted.md").unlink()
            (corpus / "untracked space.md").write_text("local", encoding="utf-8")
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root),
                             ["docs/articles/v/untracked space.md"])
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root, base),
                             ["docs/articles/v/committed.md", "docs/articles/v/untracked space.md"])
            with self.assertRaises(subprocess.CalledProcessError):
                crawler_llm_intel._changed_corpus_paths(root, "missing-base")

    def test_date_only_qc_does_not_reopen_old_translation_defects(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "Intro.", "介绍。[旧链接](https://v.example/old)")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "docs/articles"], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.test",
                            "-c", "commit.gpgsign=false", "commit", "-qm", "baseline"], cwd=root, check=True)
            zh = root / rel
            en = zh.with_suffix(".en.md")
            for path in (zh, en):
                fm, body = ft.read_body_doc(path)
                ft.write_body_doc(path, dict(fm, date="2026-12-23"), body)
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(crawler_llm_intel.main(["--translation-qc"]), 0)
                self.assertEqual(crawler_llm_intel.main(["--translation-qc", "--qc-path", rel]), 1)
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root), [])
            fm, body = ft.read_body_doc(en)
            ft.write_body_doc(en, dict(fm, original_title="New"), body)
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root), [rel])
            ft.write_body_doc(en, dict(fm), body + "\n\ndate: this is article text")
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root), [rel])
            ft.write_body_doc(en, fm, body)
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root), [])
            fm, body = ft.read_body_doc(zh)
            ft.write_body_doc(zh, fm, body + "\n\n新正文。")
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root), [rel])


    def test_incremental_qc_checks_translation_when_only_english_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "Intro.", "介绍。")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "docs/articles"], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.test",
                            "-c", "commit.gpgsign=false", "commit", "-qm", "baseline"], cwd=root, check=True)

            en_path = (root / rel).with_suffix(".en.md")
            fm, en = ft.read_body_doc(en_path)
            en += "\n\n```py\nprint(1)\n```"
            ft.write_body_doc(en_path, dict(fm, body_sha=ft.body_sha_of(en)), en)
            buf = io.StringIO()
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(buf):
                rc = crawler_llm_intel.main(["--translation-qc"])
            self.assertEqual(rc, 1, buf.getvalue())
            self.assertIn(rel, buf.getvalue())
            self.assertIn("HARD 代码块数量", buf.getvalue())

            self._pair(root, rel, en, "介绍。\n\n```py\nprint(1)\n```")
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root), [rel])

    def test_extra_url_is_hard_missing_url_is_warn(self):
        res = self._run(
            "Intro.\n\n[keep](https://v.example/keep)\n\n[drop](https://v.example/drop)",
            "介绍。\n\n[保留](https://v.example/keep)\n\n[多出](https://v.example/new)")
        msgs = res["files"][0]["hard"] + res["files"][0]["warn"]
        self.assertTrue(any("多出" in m for m in msgs), msgs)
        self.assertTrue(any("未出现" in m for m in msgs), msgs)

    def test_self_anchor_links_do_not_count_as_missing(self):
        res = self._run(
            "Intro.\n\n[top](https://www.v.example/a#section)\n\n[other](https://v.example/other)",
            "介绍。\n\n[其它](https://v.example/other)")
        self.assertEqual(res["warn"], 0, res["files"])

    def test_cli_accepts_common_adjective_that_matches_brand(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "# Simpler, Clearer, and More Modular", "# 更简单、更清晰、更模块化")
            buf = io.StringIO()
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(buf):
                rc = crawler_llm_intel.main(["--translation-qc", "--qc-path", rel])
            self.assertEqual(rc, 0, buf.getvalue())
            self.assertIn("HARD 0", buf.getvalue())

    def test_replacement_character_is_hard(self):
        res = self._run("Intro.", "介绍\ufffd。")
        self.assertEqual(res["hard"], 1, res["files"])
        self.assertIn("U+FFFD", res["files"][0]["hard"][0])

    def test_no_english_source_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/native.md"
            ft.write_body_doc(root / rel, {
                "vendor": "v", "title": "T", "url": "https://v.example/a", "lang": "zh",
                "translator": "native", "status": "translated", "body_sha": ft.body_sha_of("中文"),
            }, "中文")
            res = ft.translation_qc(root, [rel])
        self.assertEqual(res["checked"], 0)
        self.assertEqual(res["skipped"], 1)

    def test_cli_returns_nonzero_on_hard_issue(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "```py\nprint(1)\n```", "```py\nprint(2)\n```")
            buf = io.StringIO()
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(buf):
                rc = crawler_llm_intel.main(["--translation-qc", "--qc-path", rel])
            self.assertEqual(rc, 1, buf.getvalue())
            self.assertIn("HARD 1", buf.getvalue())



if __name__ == "__main__":
    unittest.main()


class TestVerifiedFigureBackfill(unittest.TestCase):
    def test_keeps_existing_and_ambiguous_slots_and_replays_only_a_verified_image(self):
        from ops.corpus_audit import restore_official_figures
        quoted = "\n".join(("Examples:", "~~~md", "Figure 1: example", "~~~", ""))
        archive = quoted + "\n".join((
            "", "Text before.", "", "*图 1：原文图注。*", "",
            "![Existing](https://img.example/existing.png)", "", "图 2：不替换现有图。", "",
            "图 3：重复编号 A。", "", "图 3：重复编号 B。", "",
            "图 4：未验证的本地路径。", "",
        ))
        images = {1: "https://img.example/verified.png", 2: "https://img.example/other.png",
                  3: "https://img.example/ambiguous.png", 4: "/guessed.png"}
        changed, applied = restore_official_figures(archive, images)
        self.assertEqual(applied, (1,))
        self.assertEqual(changed, archive.replace(
            "*图 1：原文图注。*", "![原文图注。](https://img.example/verified.png)\n\n*图 1：原文图注。*"))
        self.assertEqual(restore_official_figures(changed, images), (changed, ()))


class TestReferenceLabelBackfill(unittest.TestCase):
    def test_no_href_is_label_and_real_fragments_keep_links(self):
        tree = ft._TreeBuilder()
        tree.feed('<p><a id="1">[1]</a>: <a href="#1">Original</a>; <a href=" ">Plain label</a></p>')
        root = ft._find_main(tree.root)
        ft._absolutize(root, 'https://example.test/article')
        self.assertEqual(ft._inline(root), '[1]: [Original](https://example.test/article#1); Plain label')

    def test_only_repairs_verified_unique_bibliography_rows(self):
        from ops.corpus_audit import repair_empty_reference_labels
        prose = ('[[1]](): narrative sample\n\n## 参考文献\n\n'
                 '- [[1]]() : [Paper](https://example.test/paper)\n'
                 '- [[2]]() : no matching anchor\n'
                 '- [[3]]() : first\n- [[3]]() : duplicate\n\n'
                 '~~~md\n[[4]](): snippet\n~~~\n\n'
                 '## Elsewhere\n\n[[5]](): not in references\n')
        changed, found = repair_empty_reference_labels(prose, {1, 3, 4, 5})
        self.assertEqual(found, (1,))
        self.assertEqual(changed, prose.replace('- [[1]]() :', '- [1] :'))
        self.assertEqual(repair_empty_reference_labels(changed, {1, 3, 4, 5}), (changed, ()))


class TestHuggingFaceZoomFigures(unittest.TestCase):
    def test_original_article_figures_only_no_examples_remote_widgets_or_ambiguous_numbering(self):
        from ops.corpus_audit import hf_author_zoom_figures
        def fig(number, src):
            return (f'<figure><medium-zoom src="{src}"></medium-zoom>'
                    f'<figcaption>Figure {number}. Sample</figcaption></figure>')
        body = '\n'.join([
            fig(1, 'assets/real_demo/overview.png'),
            fig(2, 'https://unverified.example/image.png'),
            fig(3, 'assets/../hidden.png'),
            '~~~md', fig(4, 'assets/example/image.png'), '~~~',
            fig(5, 'assets/demo/one.png'),
            fig(5, 'assets/demo/two.png'),
            fig(6, '/blog/assets/team/example.webp'),
        ])
        self.assertEqual(hf_author_zoom_figures(body), {
            1: 'https://huggingface.co/blog/assets/real_demo/overview.png',
            6: 'https://huggingface.co/blog/assets/team/example.webp',
        })


class TestExactCaptionGalleries(unittest.TestCase):
    def test_cerebras_only_exact_article_header_is_removed(self):
        import fulltext as ft
        doc = '<html><head><meta property="og:title" content="Example"><script type="application/ld+json">{"@type":"BlogPosting","headline":"Example","datePublished":"2026-05-06","url":"https://www.cerebras.ai/blog/example"}</script></head><main><p>May 06 2026</p><h1>Example</h1><p><a href="/author/name">Author Name</a></p><p>The author explains how the system was designed, how the experiments were carried out, and which engineering choices were important. The original article includes all required background and benchmark information.</p><h2>May 06 2026</h2><p>Actual content after a dated heading.</p></main></html>'
        url = "https://www.cerebras.ai/blog/example"
        md = ft.extract_article_markdown(doc,url)["markdown"]
        self.assertNotIn("# Example",md)
        self.assertTrue(md.startswith("[Author Name]"))
        self.assertIn("## May 06 2026",md)
        other = ft.extract_article_markdown(doc.replace("<p>May 06 2026</p>","<p>May 05 2026</p>"),url)["markdown"]
        self.assertIn("May 05 2026",other)
        self.assertIn("# Example",other)

    def test_zero_width_heading_permalink_is_not_article_link(self):
        import fulltext as ft
        doc = '<main><h1>Article</h1><p>These pages describe benchmark evidence and the experimental methodology in sufficient detail, including how to interpret reported model performance and limitations.</p><h2><a href="http://localhost:3000/post#section">&#8203;</a>Actual heading</h2><p><a href="https://example.com/page#section">Read the actual documentation</a>.</p></main>'
        md = ft.extract_article_markdown(doc,"https://www.cerebras.ai/blog/example")["markdown"]
        self.assertIn("## Actual heading",md)
        self.assertNotIn("localhost",md)
        self.assertIn("[Read the actual documentation](https://example.com/page#section)",md)

    def test_cerebras_metadata_space_and_author_list(self):
        import fulltext as ft
        doc = '<html><head><meta property="og:title" content="Example  Title"><script type="application/ld+json">{"@type":"BlogPosting","headline":"Example  Title","datePublished":"2026-05-06","url":"https://www.cerebras.ai/blog/example"}</script></head><main><p>May 06 2026</p><h1>Example Title</h1><p><a href="/author/one">One</a><a href="/author/two">Two</a></p><p>The author explains how the system was designed, how experiments were carried out, which conditions were held fixed, and how readers should interpret the results.</p></main></html>'
        md = ft.extract_article_markdown(doc,"https://www.cerebras.ai/blog/example")["markdown"]
        self.assertNotIn("# Example Title",md)
        self.assertIn("[One](https://www.cerebras.ai/author/one) · [Two](https://www.cerebras.ai/author/two)",md)

    def test_cerebras_adjacent_duplicate_sections_and_summary_byline(self):
        import fulltext as ft
        paragraph = "A complete authored paragraph describes the benchmark and its interpretation, including the results, experimental methodology, limitations, and reproducibility of the reported measurements."
        def section(name, bold=False, text=paragraph):
            name = f"<strong>{name}</strong>" if bold else name
            return f"<h3>{name}</h3><p>{text}</p><p>{text} Further explanation.</p>"
        a = "".join(section(name, True) for name in ("Design", "Results", "Limits"))
        b = "".join(section(name) for name in ("Design", "Results", "Limits"))
        start = '<main><p>Article summary.</p><p><a href="/author/one">One</a><a href="/author/two">Two</a></p>'
        url = "https://www.cerebras.ai/blog/example"
        md = ft.extract_article_markdown(start + a + b + "</main>", url)["markdown"]
        self.assertEqual(md.count("### "), 3)
        self.assertIn("[One](https://www.cerebras.ai/author/one) · [Two](https://www.cerebras.ai/author/two)", md)
        distinct = b.replace("Further explanation.", "Different explanation.", 1)
        md = ft.extract_article_markdown(start + a + distinct + "</main>", url)["markdown"]
        self.assertEqual(md.count("### "), 6)

    def test_cerebras_interactive_figure_semantics_and_chart_rows(self):
        import fulltext as ft
        doc = '<main><h1>Example</h1><p>This technical article explains why measured outputs vary with workload, and supplies an interactive figure with a source chart and supporting explanation.</p><div class="cb-fig"><svg><title>Meaningful schematic</title><desc>Actual explanation.</desc><text>1234</text></svg><button>Click me</button></div><div class="cb-fig"><div class="ps-title">Test model</div><div class="ps-workload">10,000 input tokens</div><div class="ps-row"><span class="ps-provider">First provider</span><span class="ps-value">1,234 output tokens per second</span></div><div class="ps-row"><span class="ps-provider">Second provider</span><span class="ps-value">567 output tokens per second</span></div><a href="https://example.com/data">Source</a></div></main>'
        md = ft.extract_article_markdown(doc, "https://www.cerebras.ai/blog/example")["markdown"]
        self.assertIn("Meaningful schematic", md)
        self.assertIn("Actual explanation.", md)
        self.assertNotIn("Click me", md)
        self.assertNotIn("\\n1234", md)
        self.assertIn("| First provider | 1,234 |", md)
        self.assertIn("| Second provider | 567 |", md)
        self.assertIn("[Source](https://example.com/data)", md)
        self.assertIn("10,000 input tokens", md)

    def test_cerebras_series_cards_keep_only_unique_destinations(self):
        import fulltext as ft
        doc = '<main><h1>Example</h1><p>The article describes mathematical derivations and their practical consequences for readers who want to understand the original experiment and its results.</p><p><a href="/blog/moe-guide-debug">Debugging</a></p><div class="cursor-grab active:cursor-grabbing"><a href="/moe-guide"><img src="/cover.jpg"><h3>The MoE 101 Guide</h3><p>Page</p></a><a href="/blog/moe-guide-debug"><img src="/debug.jpg"><h3>Debugging</h3><p>Blog</p></a></div></main>'
        md = ft.extract_article_markdown(doc, "https://www.cerebras.ai/blog/example")["markdown"]
        self.assertIn("[The MoE 101 Guide](https://www.cerebras.ai/moe-guide)", md)
        self.assertEqual(md.count("https://www.cerebras.ai/blog/moe-guide-debug"), 1)
        self.assertNotIn("cover.jpg", md)
        changed = doc.replace("/moe-guide\"><img", "/unrelated\"><img")
        md = ft.extract_article_markdown(changed, "https://www.cerebras.ai/blog/example")["markdown"]
        self.assertIn("cover.jpg", md)

    def test_cerebras_failed_widgets_require_matching_article_and_positions(self):
        import fulltext as ft
        import json
        from unittest.mock import patch
        def span(text):
            return {"_type": "span", "text": text}
        def paragraph(*children):
            return {"_type": "block", "children": list(children)}
        description = "This article gives the exact mathematical derivation and a source code example, with enough context for the reader to understand the assumptions."
        blocks = [
            paragraph(span(description)),
            paragraph(span("For "), {"_type": "latex", "body": "x"}, span(" the value is "), {"_type": "latex", "body": "y"}, span(".")),
            {"_type": "latex", "body": "$$$\n" + r"x^2 = y" + "\n$$"},
            {"_type": "codeDisplay", "code": "print(42)"},
            {"_type": "imageBlock", "image": {"asset": {"_type": "sanity.imageAsset", "_id": "image-" + "a" * 40 + "-100x200-png"}, "altText": "Actual diagram"}, "caption": "Caption"},
            paragraph(span("Final paragraph confirms the example.")),
        ]
        tpl = '<template data-dgst=""></template>'
        doc = '<main><h1>Example</h1><div class="[&amp;>*:first-child]:mt-0 [&amp;>*:last-child]:mb-0"><p>' + description + '</p><p>For ' + tpl + ' the value is ' + tpl + '.</p>' + tpl * 3 + '<p>Final paragraph confirms the example.</p></div><img src="https://cdn.sanity.io/images/e4qjo92p/production/other.png"></main>'
        url = "https://www.cerebras.ai/blog/example"
        with patch.object(ft, "_next_flight_text", return_value=json.dumps({"blocks": blocks}, separators=(",", ":"))):
            md = ft.extract_article_markdown(doc, url)["markdown"]
            self.assertIn("For $x$ the value is $y$.", md)
            self.assertIn("$$x^2 = y$$", md)
            self.assertIn("print(42)", md)
            self.assertIn("![Actual diagram](https://cdn.sanity.io/images/e4qjo92p/production/" + "a" * 40 + "-100x200.png)", md)
            self.assertIn("Caption", md)
            # A same-length article with misplaced inline placeholder must not inherit anything.
            different = doc.replace("For " + tpl + " the value is " + tpl, "For the value is " + tpl + tpl)
            md = ft.extract_article_markdown(different, url)["markdown"]
            self.assertNotIn("$$x^2 = y$$", md)
            self.assertNotIn("print(42)", md)
            self.assertNotIn("Actual diagram", md)

    def test_cerebras_mux_poster_requires_exact_public_playback_id(self):
        import fulltext as ft
        from unittest.mock import patch
        doc = '<main><h1>Example</h1><p>In this article the author discusses the technical details of a benchmark and includes a video of the actual demonstration. The original example has enough content to verify the rendered article.</p><img src="https://image.mux.com/Public123/thumbnail.jpg?width=1280&amp;time=0" alt="Video thumbnail"><img src="https://image.mux.com/Signed321/thumbnail.jpg?width=1280" alt="Other preview"><img src="https://image.mux.com/Other456/thumbnail.jpg" alt="Unmatched preview"></main>'
        flight = '{"playback_ids":[{"id":"Public123","policy":"public"},{"id":"Signed321","policy":"signed"}]}'
        with patch.object(ft,"_next_flight_text",return_value=flight):
            md = ft.extract_article_markdown(doc,"https://www.cerebras.ai/blog/demo")["markdown"]
            self.assertIn("[Watch video](https://player.mux.com/Public123)",md)
            self.assertNotIn("https://player.mux.com/Signed321",md)
            self.assertNotIn("https://player.mux.com/Other456",md)

    def test_fireworks_authored_lightbox_restores_direct_figure_not_controls(self):
        import fulltext as ft
        from urllib.parse import quote
        src = "https://cdn.sanity.io/images/pv37i0yn/horizon/abcdef-1600x900.png?auto=format"
        def markup(url):
            return f'<main><h1>Article</h1><p>The author reports benchmark measurements and describes the experimental settings, model architecture and the results obtained in the evaluation.</p><figure><button type="button" class="cursor-zoom-in"><img src="/_next/image?url={quote(url,safe="")}&amp;w=3840&amp;q=75" alt="Actual benchmark">Open in lightbox</button><figcaption>Figure 1: Author caption</figcaption></figure></main>'
        md = ft.extract_article_markdown(markup(src),"https://fireworks.ai/blog/example")["markdown"]
        self.assertIn(f"![Actual benchmark]({src})",md)
        self.assertIn("Figure 1: Author caption",md)
        self.assertNotIn("Open in lightbox",md)
        bad = ft.extract_article_markdown(markup("https://evil.example/abc.png"),"https://fireworks.ai/blog/example")["markdown"]
        self.assertNotIn("evil.example",bad)
        svg = "https://cdn.sanity.io/images/pv37i0yn/horizon/abcdef-1200x800.svg"
        direct = markup(svg).replace(f"/_next/image?url={quote(svg,safe='')}&amp;w=3840&amp;q=75",svg)
        self.assertIn(f"![Actual benchmark]({svg})",ft.extract_article_markdown(direct,"https://fireworks.ai/blog/example")["markdown"])
        self.assertNotIn("evil.example",ft.extract_article_markdown(direct.replace(svg,"https://evil.example/abc.svg"),"https://fireworks.ai/blog/example")["markdown"])

    def test_fireworks_dxkit_code_and_research_figures(self):
        import fulltext as ft
        from urllib.parse import quote
        src = "https://cdn.sanity.io/images/pv37i0yn/production/abcdef-1600x900.png"
        lead = "<main><h1>Article</h1><p>The author reports benchmark measurements and documents the experimental methodology with sufficient detail for the archive.</p>"
        code = '<code class="block border-dxkit-border bg-dxkit-surface"><div>Copy</div><pre><div class="text-dxkit-text-dim"><span>1</span><span>2</span></div><div><div class="token-line"><span>legacy: 4</span></div><div class="token-line"><span>global: 8</span></div></div></pre></code>'
        figure = f'<figure><button type="button" class="cursor-zoom-in"><img src="/_next/image?url={quote(src,safe="")}" alt="Benchmark"></button></figure>'
        for route in ("blog", "research", "customers"):
            md = ft.extract_article_markdown(lead+code+figure+"</main>",f"https://fireworks.ai/{route}/example")["markdown"]
            self.assertIn("legacy: 4\nglobal: 8",md)
            self.assertNotIn("12legacy",md)
            self.assertNotIn("Copy",md)
            self.assertIn(f"![Benchmark]({src})",md)
        md = ft.extract_article_markdown(lead+code.replace("<span>2</span>","<span>7</span>")+"</main>","https://fireworks.ai/blog/example")["markdown"]
        self.assertNotIn("legacy: 4\nglobal: 8",md)

    def test_fireworks_structured_table_recovers_missing_last_cell(self):
        import json
        import fulltext as ft
        from unittest.mock import patch
        css = "grid-template-columns:minmax(220px, 1.4fr) repeat(1, minmax(120px, 1fr))"
        def row(*vals):
            return '<div class="grid" style="'+css+'">'+''.join('<div class="border-b border-r border-stroke-secondary">'+v+'</div>' for v in vals)+'</div>'
        markup = '<main><h1>Article</h1><p>A detailed benchmark comparing models and the measured cost and quality using a shared evaluation protocol. The author describes the experimental conditions, the scoring methodology, and the number of test tasks so readers can judge how to interpret the reported results.</p><div class="min-w-max border-stroke-secondary bg-white">'+row('N','Score')+'<div>'+row('SWE','100')+row('GPQA','120')+'</div></div></main><!-- tableModule -->'
        module = {"_key":"exact","_type":"tableModule","variant":"article","labelColumnHeading":"N","columns":[{"heading":"Score"}],"groups":[{"heading":None,"rows":[{"label":"SWE","cells":[{"kind":"text","text":"100"},{"kind":"text","text":"96.2%"}]},{"label":"GPQA","cells":[{"kind":"text","text":"120"},{"kind":"text","text":"92.1%"}]}]}]}
        with patch.object(ft,"_next_flight_text",return_value=json.dumps(module,separators=(",",":"))):
            md = ft.extract_article_markdown(markup,"https://fireworks.ai/blog/example")["markdown"]
            self.assertIn("|  | N | Score |",md)
            self.assertIn("| SWE | 100 | 96.2% |",md)
            self.assertIn("| GPQA | 120 | 92.1% |",md)
            mismatched = ft.extract_article_markdown(markup.replace(">120<",">121<"),"https://fireworks.ai/blog/example")["markdown"]
            self.assertNotIn("92.1%",mismatched)
            self.assertIn("| GPQA | 121 |",mismatched)
        with patch.object(ft,"_next_flight_text",return_value=json.dumps(module,separators=(",",":"))*2):
            md = ft.extract_article_markdown(markup,"https://fireworks.ai/blog/example")["markdown"]
            self.assertNotIn("96.2%",md)

    def test_fireworks_grid_benchmark_table_and_chrome(self):
        import fulltext as ft
        u = "https://fireworks.ai/blog/example"
        css = "grid-template-columns:minmax(220px, 1.4fr) repeat(1, minmax(120px, 1fr))"
        def cell(text):
            return f'<div class="border-b border-r border-stroke-secondary">{text}</div>'
        def row(*values):
            return f'<div class="grid" style="{css}">'+''.join(cell(v) for v in values)+'</div>'
        table = '<div class="min-w-max border-stroke-secondary bg-white">'+row('Benchmark','Score')+'<div>'+row('AIME','96.67')+row('GPQA','91.92')+'</div></div>'
        h = '<html><main><h1>Article</h1><p>The author reports a series of benchmarks with the same harness and discusses the model performance and cost in significant detail. The results are recorded below.</p><figure>'+table+'<figcaption>Author caption</figcaption></figure><div class="article-sidebar:hidden">Talk to experts</div><ul class="border-t border-stroke-secondary pt-8"><li><a href="/blog?topics=Inference">Inference</a></li></ul><p><a href="/contact">Talk to experts</a> for this actual offer.</p></main></html>'
        md = ft.extract_article_markdown(h,u)["markdown"]
        self.assertIn("| Benchmark | Score |",md)
        self.assertIn("| AIME | 96.67 |",md)
        self.assertIn("| GPQA | 91.92 |",md)
        self.assertIn("Author caption",md)
        self.assertNotIn("blog?topics=Inference",md)
        self.assertEqual(md.count("Talk to experts"),1)
        bad = h.replace(row('GPQA','91.92'),row('GPQA'))
        md = ft.extract_article_markdown(bad,u)["markdown"]
        self.assertNotIn("| Benchmark | Score |",md)
        self.assertIn("GPQA",md)

    def test_meta_author_carousel_and_jetpack_gallery_restore_exact_assets(self):
        import fulltext as ft
        import html as html_module
        import json
        url = "https://about.fb.com/news/2026/12/example/"
        base = "https://about.fb.com/wp-content/uploads/2026/12/"
        rows = [{"id": "11", "src": base + "one.jpg", "alt": "First quote", "caption": ""},
                {"id": "12", "src": base + "two.jpg", "alt": "Second quote", "caption": "Caption"}]
        def gallery(items, ids="11,12"):
            data = html_module.escape(json.dumps(items), quote=True)
            return f'<div id="gallery-{ids}-1-slideshow" class="jetpack-slideshow-window jetpack-slideshow" itemtype="https://schema.org/ImageGallery" data-gallery="{data}"></div>'
        def video(src):
            return f'<figure class="fbcorp-mixed-media-carousel__slide" data-media-type="video"><div><video class="fbcorp-mixed-media-carousel__media"><source src="{src}" type="video/mp4"></video></div><figcaption>Authored demonstration</figcaption></figure>'
        h = f'<html><main><h1>Example</h1><div class="entry-content"><p>The author documents the methods used to create these examples and describes a complete experiment with many practical observations of how the system works in detail.</p>{video(base+"demo.mp4")}{video("https://other.example/demo.mp4")}{gallery(rows)}{gallery(rows,"11,13")}{gallery([rows[0],dict(rows[1],src="https://other.example/two.jpg")])}</div>{gallery(rows)}</main></html>'
        md = ft.extract_article_markdown(h, url)["markdown"]
        self.assertEqual(md.count(base+"demo.mp4"), 1)
        self.assertEqual(md.count(base+"one.jpg"), 1)
        self.assertEqual(md.count(base+"two.jpg"), 1)
        self.assertIn("Second quote", md)
        self.assertIn("Caption", md)
        self.assertNotIn("other.example", md)

    def test_meta_research_native_video_retains_media_and_captions(self):
        import fulltext as ft
        url = "https://research.meta.ai/blog/example"
        html = """<html><main><article><h1>Article title</h1>
        <p>The official article describes the methodology and results of the experiments in enough detail to explain how they can be reproduced.</p>
        <div class="dash-video-player-module__hash__player"><video data-observability-video-media-key="example/demo/v1" src="https://video-atl1-1.xx.fbcdn.net/o/demo.mp4" aria-label="Original demonstration"><track kind="captions" label="English" src="/articles/example/demo.en-US.vtt"></video><div>Play Show captionsMute playback position</div></div>
        </article></main></html>"""
        md = ft.extract_article_markdown(html,url)["markdown"]
        self.assertIn("[Original demonstration](https://video-atl1-1.xx.fbcdn.net/o/demo.mp4)",md)
        self.assertIn("https://research.meta.ai/articles/example/demo.en-US.vtt",md)
        self.assertNotIn("Show captionsMute",md)
        bad = html.replace("video-atl1-1.xx.fbcdn.net","evil.example")
        self.assertNotIn("https://evil.example/o/demo.mp4",ft.extract_article_markdown(bad,url)["markdown"])

    def test_meta_research_footer_and_reading_time_only_when_exact(self):
        import fulltext as ft
        url = "https://ai.meta.com/blog/example/"
        body = "# Article title\n\nReal authored content and [code](https://github.com/author/repo)."
        tail = ("Our latest updates delivered to your inbox\n\n"
                "[Subscribe](https://ai.facebook.com/subscribe/) to our newsletter to keep up with Meta AI news, events, research breakthroughs, and more.\n\n"
                "## Join us in the pursuit of what’s possible with AI.\n\n"
                "[See all open positions](https://www.metacareers.com/jobs/?query=ai)")
        source = "FEATURED\n\n"+body.replace("# Article title","# Article title\n\nApril 8, 2026\n\n•\n\n8 minute read")+"\n\n"+tail
        result = ft.strip_page_furniture(source,url)
        self.assertIn("Real authored content",result)
        self.assertIn("https://github.com/author/repo",result)
        for label in ("FEATURED","April 8, 2026","8 minute read","See all open positions"):
            self.assertNotIn(label,result)
        self.assertIn("See all open positions", ft.strip_page_furniture(source+"\n\nAuthor's additional explanation.",url))
        self.assertIn("April 8, 2026",ft.strip_page_furniture(body+"\n\nApril 8, 2026",url))

    def test_legacy_meta_research_authored_button_retains_destination(self):
        import fulltext as ft
        html = """<html><main><h1>Article title</h1>
        <p>The official article describes the methodology and research findings and includes a complete description of the experiment and how it can be reproduced by other researchers.</p>
        <a class="_a6rw _a6ee" href="https://github.com/author/repo" data-ms-clickable="true"><div class="_a6eu">Download source code<svg><title>Arrow icon</title></svg></div></a>
        </main></html>"""
        md = ft.extract_article_markdown(html, "https://ai.meta.com/blog/example/")["markdown"]
        self.assertIn("[Download source code](https://github.com/author/repo)",md)
        self.assertNotIn("Arrow icon",md)

    def test_legacy_meta_research_header_date_requires_exact_identity(self):
        import fulltext as ft
        url = "https://ai.meta.com/blog/example/"
        head = f'<head><title>Article title</title><link rel="canonical" href="{url}"><meta name="og:url" content="{url}"></head>'
        date = '<div class="_amge"><span class="_amum">June 29, 2026</span><span class="_amgg">•</span></div>'
        body = '<main><h1>Article title</h1><p>This official article describes the detailed scientific research, its methods and published outcomes for the reader, including several practical observations from the experiment.</p></main>'
        def extract(h, d):
            return ft.extract_article_markdown("<html>"+h+"<body>"+d+body+"</body></html>", url)["date"]
        self.assertEqual(extract(head,date),"2026-06-29")
        self.assertEqual(extract(head.replace(url,"https://ai.meta.com/blog/other/"),date),"")
        self.assertEqual(extract(head,date+date),"")
        self.assertEqual(extract(head,date.replace("_amge","other")),"")
        self.assertEqual(extract(head,date.replace("June 29, 2026","Updated June 29, 2026")),"")

    def test_literal_asterisks_inside_emphasis_do_not_form_mismatched_markers(self):
        html = ("<article><p>" + "Authored paragraph. " * 25 + "</p>"
                "<p><em>*Cache rate is low.</em></p>"
                "<p><strong>Literal footnote*</strong></p>"
                "<p><em><strong>Nested emphasis</strong></em></p></article>")
        markdown = ft.extract_article_markdown(html, "https://example.test/post")["markdown"]
        self.assertIn(r"*\*Cache rate is low.*", markdown)
        self.assertIn(r"**Literal footnote\***", markdown)
        self.assertIn("***Nested emphasis***", markdown)

    def test_punctuation_only_bold_does_not_expose_markdown_markers(self):
        import fulltext as ft
        html = '<html><main><h1>Article</h1><p>The original feature works on a schedule<b>.&nbsp;</b> The author discusses the experiment in sufficient detail and explains how the published results were obtained. This is <b>important</b> for the reader.</p></main></html>'
        md = ft.extract_article_markdown(html,"https://about.fb.com/news/2026/12/article/")["markdown"]
        self.assertIn("on a schedule.",md)
        self.assertIn("**important**",md)
        self.assertNotIn("**. **",md)

    def test_meta_recap_mosaic_and_empty_logos_are_not_authored_content(self):
        import fulltext as ft
        h = '<html><main><h1>Recap article</h1><section class="recap-collage js-recap-collage"><div>Repeated interactive mosaic</div></section><article><p>The official article explains all the substantive announcements and details the work conducted throughout the year, including numerous research and development projects.</p><img class="recap-panel__logo" alt="" src="https://about.fb.com/logo.png"><img class="recap-panel__logo" alt="Genuine figure with explanation" src="https://about.fb.com/figure.png"><div class="archive-links-column">Follow social accounts</div></article></main></html>'
        md = ft.extract_article_markdown(h,"https://about.fb.com/news/2026/12/recap/")["markdown"]
        self.assertNotIn("Repeated interactive mosaic",md)
        self.assertNotIn("logo.png",md)
        self.assertNotIn("Follow social accounts",md)
        self.assertIn("figure.png",md)

    def test_meta_research_related_card_wrapper_is_not_authored_content(self):
        import fulltext as ft
        h = '<html><main><h1>Article title</h1><p>The researcher provides enough detailed text to describe the study, its aims and its original results for a reader who wants to reproduce the work.</p><div class="_ampp"><h2>Related Posts</h2><a href="/blog/a">Read post</a><a href="/blog/b">Read post</a></div><h2>Related Posts</h2><p>Authored comparison and actual discussion.</p></main></html>'
        md = ft.extract_article_markdown(h,"https://ai.meta.com/blog/example/")["markdown"]
        self.assertNotIn("/blog/a",md)
        self.assertNotIn("/blog/b",md)
        self.assertIn("Authored comparison",md)

    def test_meta_newsroom_chrome_and_svg_title_not_article_content(self):
        import fulltext as ft
        url = "https://about.fb.com/news/2026/12/example/"
        html = f"""<html><head><title>Real headline</title>
        <meta property="og:url" content="{url}"><meta property="article:published_time" content="2026-12-01T12:00:00Z"></head>
        <body><svg><title>Dismiss locale prompt</title></svg><main>
        <div class="back-to-newsroom"><a href="/news">Back to Newsroom</a></div>
        <div class="news-label"><a href="/news/category/meta/">Meta</a></div>
        <div class="post-date"><time class="entry-date published" datetime="2026-12-01">December 1, 2026</time><time class="updated">December 2, 2026</time></div>
        <div class="speechify-player">0.25× 0.5× 1× 1.25× 1.5× 2×</div>
        <img src="/wp-content/uploads/hero.jpg" alt="Actual figure">
        <p>The official article explains its technology in detail and includes meaningful text for the reader. It also describes the experimental results and how the system was developed.</p>
        <h2>Related News</h2><p>Authored section with a deliberately similar heading.</p>
        <div class="entry-taxonomy">Categories and download buttons</div>
        <div class="entry-share"><img src="/share.png" alt="Share this article"></div>
        <h2 class="related-posts-title">Related News</h2><div class="related-posts"><p>Unrelated suggestions</p></div>
        </main></body></html>"""
        out = ft.extract_article_markdown(html, url)
        self.assertEqual(out["title"], "Real headline")
        self.assertEqual(out["date"], "2026-12-01")
        md = out["markdown"]
        self.assertIn("Actual figure", md)
        self.assertIn("Authored section", md)
        for unwanted in ("Dismiss locale prompt", "Back to Newsroom", "December 2", "0.25×",
                         "download buttons", "Share this article", "Unrelated suggestions"):
            self.assertNotIn(unwanted, md)
        self.assertEqual(md.count("Related News"), 1)

    def test_hf_legacy_katex_annotation_text_does_not_duplicate_math(self):
        import fulltext as ft
        h = '<html><main><h1>Article title</h1><p>This article explains the mathematical complexity of attention and gives the reader full context about the original experiments and results. With <span class="katex"><span class="katex-mathml"><math><mrow><msup><mi>n</mi><mn>2</mn></msup></mrow>n^2</math></span><span class="katex-html" aria-hidden="true">n2</span></span> memory, the method is quadratic.</p></main></html>'
        md = ft.extract_article_markdown(h, "https://huggingface.co/blog/formula")["markdown"]
        self.assertIn("With $n^2$ memory", md)
        self.assertNotIn("n2n^2", md)
        display = h.replace('class="katex"', 'class="katex-display"')
        md = ft.extract_article_markdown(display, "https://huggingface.co/blog/formula")["markdown"]
        self.assertIn("With $n^2$ memory", md)
        h = h.replace("</mrow>n^2</math>", "</mrow></math>")
        md = ft.extract_article_markdown(h, "https://huggingface.co/blog/formula")["markdown"]
        self.assertNotIn("$n^2$", md)  # no source TeX, no fabricated formula

    def test_blockquote_math_uses_single_tex_and_preserves_paragraphs(self):
        import fulltext as ft
        h = ('<html><main><h1>Quote example</h1><p>A real article explains the behavior of attention, the memory complexity, and the measurements taken by the researchers in the experiment.</p>'
             '<blockquote class="tip"><p>With <span class="katex"><span class="katex-mathml"><math><mrow><mi>O</mi><mo>(</mo><msup><mi>n</mi><mn>2</mn></msup><mo>)</mo></mrow> O(n^2) </math></span>'
             '<span class="katex-html" aria-hidden="true">O(n2)</span></span> memory.</p><p>Keep the <code>position_ids</code> detail.</p></blockquote>'
             '<blockquote><p>Plain author quote.</p></blockquote></main></html>')
        md = ft.extract_article_markdown(h, "https://huggingface.co/blog/formula")["markdown"]
        self.assertIn("> With $O(n^2)$ memory.\n>\n> Keep the `position_ids` detail.", md)
        self.assertEqual(md.count("$O(n^2)$"), 1)
        self.assertNotIn("O(n2)", md)
        self.assertIn("> Plain author quote.", md)

    def test_hf_nested_markdown_href_repairs_only_identical_absolute_targets(self):
        import fulltext as ft
        h = ('<html><main><h1>Source links</h1><p>This article has real explanatory prose with links to related releases and enough content to be selected as the article body.</p>'
             '<p><a href="/blog/%5Bhttps://example.org/news%5D(https://example.org/news)">Valid duplicate</a> '
             '<a href="/blog/%5Bhttps://example.org/news%5D(https://example.org/other)">Mismatched duplicate</a> '
             '<a href="/blog/normal-post">Normal blog link</a></p></main></html>')
        md = ft.extract_article_markdown(h, "https://huggingface.co/blog/source")["markdown"]
        self.assertIn("[Valid duplicate](https://example.org/news)", md)
        self.assertIn("[Mismatched duplicate](https://huggingface.co/blog/%5Bhttps://example.org/news%5D(https://example.org/other))", md)
        self.assertIn("[Normal blog link](https://huggingface.co/blog/normal-post)", md)
        other = ft.extract_article_markdown(h, "https://example.com/blog/source")["markdown"]
        self.assertNotIn("[Valid duplicate](https://example.org/news)", other)

    def test_hf_original_zoom_tables_recover_only_unique_missing_source_cells(self):
        import fulltext as ft
        url = "https://huggingface.co/blog/example"
        a = "https://huggingface.co/blog/assets/demo/a.png"
        b = "https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/blog/demo/b.png"
        raw = f"""<table><tr><td>A<figure><medium-zoom src="{a}" alt="A sample"></medium-zoom></figure></td>
        <td>B<figure><medium-zoom src="{b}" alt="B sample"></medium-zoom></figure></td></tr>
        <tr><td colspan="2"><em>Source comparison</em></td></tr></table>"""
        md = "| A | B |\n| --- | --- |\n| *Source comparison* |  |"
        result = ft._hf_restore_raw_zoom(md, raw)
        self.assertIn(f"[![A sample]({a})]({a})", result)
        self.assertIn(f"[![B sample]({b})]({b})", result)
        self.assertEqual(ft._hf_restore_raw_zoom(result, raw), result)
        self.assertEqual(ft._hf_restore_raw_zoom(md + "\n\n" + md, raw), md + "\n\n" + md)
        self.assertEqual(ft._hf_restore_raw_zoom(md, raw.replace(b, "https://other.example/b.png")), md)
        self.assertEqual(ft._hf_restore_raw_zoom(md, "~~~html\n" + raw + "\n~~~"), md)
        html = '<a href="https://github.com/huggingface/blog/blob/main/example.md">Update on GitHub</a><figure class="image table"> </figure>'
        self.assertEqual(ft._hf_raw_zoom_url(html, url), "https://raw.githubusercontent.com/huggingface/blog/main/example.md")
        self.assertFalse(ft._hf_raw_zoom_url(html, "https://huggingface.co/blog/other"))
        self.assertFalse(ft._hf_raw_zoom_url(html.replace('> </figure>', '><img src="real.png"></figure>'), url))

    def test_hf_caption_only_zoom_triggers_exact_official_source(self):
        import fulltext as ft
        url = "https://huggingface.co/blog/example"
        link = '<a href="https://github.com/huggingface/blog/blob/main/example.md">Update on GitHub</a>'
        fig = '<figure class="image table text-center"><figcaption>Original chart</figcaption></figure>'
        raw = '<figure class="image table"><medium-zoom src="assets/example/chart.png" alt="Chart"></medium-zoom><figcaption>Original chart</figcaption></figure>'
        md = "Before\n\nOriginal chart\n\nAfter"
        self.assertEqual(ft._hf_raw_zoom_url(link + fig, url), "https://raw.githubusercontent.com/huggingface/blog/main/example.md")
        self.assertIn("![Chart](https://huggingface.co/blog/assets/example/chart.png)", ft._hf_restore_raw_zoom(md, raw))
        for other in (fig.replace('><figcaption>', '><img src="real.png"><figcaption>'),
                      fig.replace('><figcaption>', '><video src="demo.mp4"></video><figcaption>'),
                      fig.replace('class="image table text-center"', 'class="quoted"')):
            self.assertFalse(ft._hf_raw_zoom_url(link + other, url))
        self.assertFalse(ft._hf_raw_zoom_url(fig, url))
        self.assertFalse(ft._hf_raw_zoom_url(link + fig, "https://huggingface.co/blog/another"))
        self.assertEqual(ft._hf_restore_raw_zoom(md + "\n\nOriginal chart\n\nEnd", raw), md + "\n\nOriginal chart\n\nEnd")

    def test_hf_literal_credential_placeholder_preserves_normal_code(self):
        import fulltext as ft
        # Construct a deliberately fake token-shaped fixture, never a real token.
        token = "hf_" + "A" * 29
        body = '<html><main><h1>Historical guide</h1><p>' + ('A useful explanatory paragraph. ' * 25) + '</p><pre><code>' + f'hf_token = "{token}"\nother = "example"\nhf_token = "ADD_YOUR_HUGGING_FACE_TOKEN_HERE"' + '</code></pre></main></html>'
        md = ft.extract_article_markdown(body, "https://huggingface.co/blog/example")["markdown"]
        self.assertNotIn(token, md)
        self.assertIn('hf_token = "<YOUR_HF_TOKEN>"', md)
        self.assertIn('other = "example"', md)
        self.assertIn('hf_token = "ADD_YOUR_HUGGING_FACE_TOKEN_HERE"', md)

    def test_hf_original_uncaptioned_zoom_after_exact_ordered_code(self):
        import fulltext as ft
        a = "https://huggingface.co/blog/assets/demo/output-a.png"
        b = "https://huggingface.co/blog/assets/demo/output-b.png"
        figure = lambda u, alt: (f'<figure class="image table"><medium-zoom src="{u}" '
                                 f'alt="{alt}"></medium-zoom></figure>')
        raw = ("## Output\n\n```python\nprepare(1)\n```\n\n"
               "```python\nplot()\n```\n\n" + figure(a, "First output")
               + "\n\n```python\nprepare(2)\n```\n\n"
               "```python\nplot()\n```\n\n" + figure(b, "Second output")
               + "\n\n## End\n\nFinish.")
        md = raw.replace(figure(a, "First output") + "\n\n", "").replace(
            figure(b, "Second output") + "\n\n", "").replace("```python", "```")
        out = ft._hf_restore_raw_zoom(md, raw)
        self.assertIn(f"```\nplot()\n```\n\n![First output]({a})\n\n```\nprepare(2)", out)
        self.assertIn(f"```\nplot()\n```\n\n![Second output]({b})\n\n## End", out)
        self.assertEqual(ft._hf_restore_raw_zoom(out, raw), out)
        self.assertEqual(ft._qc_code_blocks(out), ft._qc_code_blocks(md))
        self.assertEqual(ft._hf_restore_raw_zoom(md.replace("prepare(2)", "prepare(3)"), raw),
                         md.replace("prepare(2)", "prepare(3)"))
        self.assertEqual(ft._hf_restore_raw_zoom(md.replace("## End", "## Other"), raw),
                         md.replace("## End", "## Other"))
        reject = ft._hf_restore_raw_zoom(md, raw.replace(a, "https://other.example/a.png"))
        self.assertNotIn("First output", reject)
        self.assertIn("Second output", reject)
        existing = md.replace("```\nplot()\n```", "```\nplot()\n```\n\n![Other](https://example.test/p.png)", 1)
        self.assertNotIn("First output", ft._hf_restore_raw_zoom(existing, raw))
        self.assertEqual(ft._hf_restore_raw_zoom(md, "~~~markdown\n" + raw + "\n~~~"), md)

    def test_hf_author_audio_and_video_with_fallback_text(self):
        import fulltext as ft
        base = "https://huggingface.co/datasets/author/assets/resolve/main/"
        html = f"""<html><main><h1>Source title</h1><div class="blog-content copiable-code-container">
        <p>The author documents actual benchmark measurements in this article. The complete experiment includes multiple models and clearly documents how the measured scores were obtained and interpreted.</p>
        <video><source src="{base}video.webm" type="video/webm">Your browser does not support the video tag.</video>
        <audio controls><source src="{base}sample.wav" type="audio/wav">Your browser does not support the audio element.</audio>
        <video><source src="assets/author/demo.mp4" type="video/mp4"></video>
        <audio src="https://evil.example/sample.wav"></audio>
        </div></main></html>"""
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/source-example")["markdown"]
        self.assertIn(f"[Watch video]({base}video.webm)", md)
        self.assertIn(f"[Listen to original audio]({base}sample.wav)", md)
        self.assertIn("[Watch video](https://huggingface.co/blog/assets/author/demo.mp4)", md)
        self.assertNotIn("Your browser does not support", md)
        self.assertNotIn("evil.example", md)

    def test_hf_adjacent_authored_media_download_link_not_duplicated(self):
        base = "https://huggingface.co/datasets/author/assets/resolve/main/"
        html = f"""<main><h1>Source title</h1><div class="blog-content copiable-code-container">
        <p>{'Author article benchmark prose. '*25}</p><p>Output (<a href="{base}sample.wav">download</a>, <a href="{base}other.wav">download</a>):</p>
        <audio controls><source src="{base}sample.wav" type="audio/wav"></audio>
        <audio controls><source src="{base}other.wav" type="audio/wav"></audio>
        <p>Another output</p><audio><source src="{base}new.wav" type="audio/wav"></audio>
        <p>Different file: <a href="{base}first.wav">download</a></p><audio><source src="{base}second.wav" type="audio/wav"></audio>
        </div></main>"""
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/source-example")["markdown"]
        self.assertEqual(md.count(base+"sample.wav"), 1)
        self.assertEqual(md.count(base+"other.wav"), 1)
        self.assertIn(f"[Listen to original audio]({base}new.wav)", md)
        self.assertIn(f"[Listen to original audio]({base}second.wav)", md)

    def test_hf_malformed_figure_and_heading_do_not_swallow_prose_or_code(self):
        url = "https://huggingface.co/datasets/author/assets/resolve/main/blog/figure.png"
        html = (f'<main><h1>Source title</h1><div class="blog-content copiable-code-container">'
                f'<p>{"Article benchmark discussion. " * 25}</p>'
                f'<ul><li>Results <figure><img src="{url}</li></ul><p>&quot; ></image></figure>'
                f'Figure caption with the training configuration.</p><pre><code>rank = 32</code></pre>'
                '<h2 class="> <a id="inference" href="#inference"><span> </span></a>'
                '<span>Inference</span><p>Actual inference prose.</p>'
                '<pre><code>value = 1\nprint(value)</code></pre></div></main>')
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/example")["markdown"]
        self.assertIn(f"![]({url})", md)
        self.assertIn("Figure caption with the training configuration.", md)
        self.assertIn("## Inference", md)
        self.assertIn("Actual inference prose.", md)
        self.assertIn("```\nrank = 32\n```", md)
        self.assertIn("```\nvalue = 1\nprint(value)\n```", md)
        self.assertNotIn("%3C/li%3E", md)

    def test_hf_zoom_link_and_image_encode_literal_parentheses(self):
        url = "https://huggingface.co/datasets/author/assets/resolve/main/blog/figure_(2).png"
        encoded = url.replace("(", "%28").replace(")", "%29")
        html = (f'<main><h1>Source title</h1><div class="blog-content copiable-code-container">'
                f'<p>{"Actual benchmark article prose. " * 30}</p>'
                f'<p><a href="{url}"><img src="{url}" alt="Figure"></a></p></div></main>')
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/example")["markdown"]
        self.assertIn(f"[![Figure]({encoded})]({encoded})", md)
        self.assertNotIn(url, md)

    def test_hf_static_image_duplicate_download_query_is_normalized(self):
        url = "https://huggingface.co/datasets/author/assets/resolve/main/blog/figure.png"
        html = (f'<main><h1>Source title</h1><div class="blog-content copiable-code-container">'
                f'<p>{"Actual benchmark article prose. " * 30}</p>'
                f'<p><img src="{url}?download=true?download=true" alt="Figure"></p>'
                f'<p><img src="{url}?download=true&amp;signature=abc" alt="Signed figure"></p></div></main>')
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/example")["markdown"]
        self.assertIn(f"![Figure]({url}?download=true)", md)
        self.assertIn(f"![Signed figure]({url}?download=true&signature=abc)", md)
        self.assertNotIn("?download=true?download=true", md)

    def test_hf_long_image_alt_source_is_separate_from_image_target(self):
        image = "https://cdn-uploads.huggingface.co/production/uploads/example/chart.png"
        source = "https://example.org/original-chart"
        description = "Distribution of the model responses shows that some responses are much longer than the average."
        html = (f'<main><h1>Source title</h1><div class="blog-content copiable-code-container">'
                f'<p>{"Article body with benchmark discussion. " * 30}</p>'
                f'<p><a href="{image}"><img src="{image}" alt="{description} (src: [{source}]({source}))"></a></p>'
                f'<p>Further discussion of the results.</p></div></main>')
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/example")["markdown"]
        self.assertIn(f"![{description}]({image})", md)
        self.assertIn(f"{description} ([Original source]({source}))", md)
        self.assertNotIn(f"![{source}]", md)

    def test_hf_named_static_charts_preserve_inert_figure_and_standalone_links(self):
        chart = "https://author-figures.static.hf.space/training-success.html"
        chart2 = "https://author-figures.static.hf.space/heldout-scores.html"
        attrs = ' width="100%" height="500" frameborder="0" sandbox="allow-scripts" referrerpolicy="same-origin"'
        html = ('<main><h1>Source title</h1><div class="blog-content copiable-code-container"><p>'+ 'Actual article prose with benchmark discussion. '*20+'</p>'
                '<figure class="image text-center"><iframe src="'+chart+'"'+attrs+'></iframe><figcaption>Figure 3. Training success.</figcaption></figure>'
                '<p>Benchmark answers measured.</p><iframe src="'+chart2+'"'+attrs+'></iframe><p>These outcomes are distinct.</p>'
                '<iframe src="https://author-figures.static.hf.space/unsafe.html" sandbox="allow-same-origin"></iframe><p>Further text.</p></div></main>')
        md = ft.extract_article_markdown(html,"https://huggingface.co/blog/example")["markdown"]
        self.assertIn("[Open original interactive demo]("+chart+")",md)
        self.assertIn("[Open original interactive demo]("+chart2+")",md)
        self.assertIn("Figure 3. Training success.",md)
        self.assertNotIn("<iframe",md)
        self.assertNotIn("unsafe.html",md)

    def test_hf_author_restricted_document_drive_image_omits_auth_query(self):
        page = "https://huggingface.co/blog/author/model"
        restricted = ("https://internal-api-drive-stream.feishu.cn/space/api/box/stream/download/"
                      "authcode/?code=fixture-not-a-real-token")
        image = f'<a href="{restricted}"><img src="{restricted}" alt="Architecture"></a>'
        other = '<img src="https://huggingface.co/blog/assets/model/diagram.png" alt="Public">'
        body = ('<main><h1>Model</h1><div class="blog-content prose copiable-code-container">'
                '<p>' + 'Article content. ' * 25 + '</p>' + image + other
                + '<p>Author ending.</p></div></main>')
        out = ft.extract_article_markdown(body, page)["markdown"]
        self.assertIn("[Original image omitted: authorization link]", out)
        self.assertNotIn("fixture-not-a-real-token", out)
        self.assertIn("![Public](https://huggingface.co/blog/assets/model/diagram.png)", out)
        self.assertIn("Author ending.", out)
        plain = body.replace(image, f'<img src="{restricted}" alt="Architecture">')
        self.assertNotIn("fixture-not-a-real-token", ft.extract_article_markdown(plain, page)["markdown"])
        unrelated = body.replace(restricted, "https://other.example/diagram.png?code=public-fixture")
        self.assertNotIn("[Original image omitted: authorization link]", ft.extract_article_markdown(unrelated, page)["markdown"])

    def test_hf_standalone_static_space_between_author_prose_and_caption(self):
        page = "https://huggingface.co/blog/author/falcon-comparison"
        demo = "https://author-model-comparison.static.hf.space/"
        frame = (f'<iframe src="{demo}" width="100%" height="1050" '
                 'sandbox="allow-scripts" referrerpolicy="same-origin"></iframe>')
        caption = '<p><em>Original interactive comparison caption.</em></p>'
        prose = '<p>' + 'Article content. ' * 25 + '</p>'
        body = ('<main><h1>Model comparison</h1><div class="blog-content prose copiable-code-container">'
                + prose + frame + caption + '</div>' + frame + '</main>')
        render = lambda h, u=page: ft.extract_article_markdown(h, u)["markdown"]
        out = render(body)
        self.assertEqual(out.count(f"[Open original interactive demo]({demo})"), 1)
        self.assertIn(f"[Open original interactive demo]({demo})\n\n*Original interactive comparison caption.*", out)
        self.assertNotIn("<iframe", out)
        for bad in (frame.replace('same-origin', 'unsafe-url'),
                    frame.replace('allow-scripts', 'allow-same-origin'),
                    frame.replace('static.hf.space/', 'static.hf.space.other.test/'),
                    frame.replace('width="100%"', 'width="600"')):
            self.assertNotIn("[Open original interactive demo]", render(body.replace(frame, bad)))
        self.assertNotIn("[Open original interactive demo]", render(body.replace(caption, '<p>Not a caption.</p>')))
        self.assertNotIn("[Open original interactive demo]", render(body, "https://other.test/blog/article"))

    def test_hf_versioned_interactive_chart_with_numbered_caption(self):
        page = "https://huggingface.co/blog/mapping-evaluation-ecosystem"
        demo = "https://author-assets.static.hf.space/evaluation/charts/coverage.html?v=6926a0a4"
        frame = (f'<iframe src="{demo}" width="100%" height="1422" frameborder="0" '
                 'sandbox="allow-scripts" referrerpolicy="same-origin"></iframe>')
        caption = '<p><em><strong>Figure 3.</strong></em> <em>Coverage by expertise.</em></p>'
        prose = '<p>' + 'Documented sample and evaluation conditions. ' * 15 + '</p>'
        def make(previous, iframe=frame, ending=caption):
            return ('<main><div class="blog-content copiable-code-container">' +
                    prose + previous + iframe + ending + '</div>' + iframe + '</main>')
        for previous in ('<h3>Coverage</h3>', '<p>Figure 3 reports coverage.</p>'):
            with self.subTest(previous=previous):
                out = ft.extract_article_markdown(make(previous), page)["markdown"]
                self.assertEqual(out.count(f"[Open original interactive demo]({demo})"), 1)
                self.assertIn("Coverage by expertise.", out)
                self.assertNotIn("<iframe", out)
        for bad in (frame.replace("v=6926a0a4", "token=6926a0a4"),
                    frame.replace("static.hf.space", "static.hf.space.invalid"),
                    frame.replace("allow-scripts", "allow-scripts allow-same-origin"),
                    frame.replace("frameborder=", 'srcdoc="example" frameborder='),
                    frame.replace("/evaluation/", "/../")):
            self.assertNotIn("[Open original interactive demo]", ft.extract_article_markdown(
                make('<h3>Coverage</h3>', bad), page)["markdown"])
        self.assertNotIn("[Open original interactive demo]", ft.extract_article_markdown(
            make('<h3>Coverage</h3>', ending='<p><em>Metadata is not a figure.</em></p>'), page)["markdown"])

    def test_hf_author_static_space_links_not_active_iframes(self):
        import fulltext as ft
        good = "https://author-tokenizers-results.static.hf.space"
        html = f"""<html><main><h1>Author title</h1>
        <div class="blog-content copiable-code-container">
        <p>Here are the author's actual measurements with meaningful article text. The benchmark contains throughput, latency and capacity observations from the documented performance experiment. It also explains the methods and controls used to compare the models and recreate the results.</p>
        <figure class="image text-center"><iframe src="{good}" sandbox="allow-scripts"></iframe></figure>
        <figure class="image"><iframe src="https://evil.static.hf.space.invalid" sandbox="allow-scripts"></iframe></figure>
        <figure class="image"><iframe src="https://other.static.hf.space" sandbox="allow-same-origin"></iframe></figure>
        <iframe src="https://huggingface.co/datasets/author/data/embed/viewer/default/train" sandbox="allow-scripts"></iframe>
        </div><figure class="image"><iframe src="https://outside.static.hf.space" sandbox="allow-scripts"></iframe></figure>
        </main></html>"""
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/source-example")["markdown"]
        self.assertIn(f"[Open original interactive demo]({good})", md)
        self.assertIn("[View original dataset](https://huggingface.co/datasets/author/data/viewer/default/train)", md)
        self.assertNotIn("evil.static.hf.space.invalid", md)
        self.assertNotIn("other.static.hf.space", md)
        self.assertNotIn("outside.static.hf.space", md)
        self.assertNotIn("<iframe", md)

    def test_hf_alternative_ai2_author_media_is_an_inert_reference(self):
        page = "https://huggingface.co/blog/allenai/toyblocks"
        url = "https://www.datocms-assets.com/64837/1793909477-vecgen_pipeline_animation_ai2_v21-1.mp4"
        frame = (f'<video controls preload="metadata" style="width: 100%; height: auto;" '
                 f'src="{url}"></video>')
        prose = '<p>' + 'The authors describe their controlled demonstration. ' * 12 + '</p>'
        html = '<main><div class="blog-content copiable-code-container">' + prose + frame + '</div>' + frame + '</main>'
        out = ft.extract_article_markdown(html, page)["markdown"]
        self.assertEqual(out.count(f"[Watch video]({url})"), 1)
        self.assertNotIn("<video", out)
        for bad in (url.replace("/64837/", "/64838/"),
                    url.replace("www.datocms-assets.com", "www.datocms-assets.com.invalid"),
                    url + "?token=fixture",
                    url.replace(".mp4", ".html")):
            self.assertNotIn("[Watch video]", ft.extract_article_markdown(html.replace(url, bad), page)["markdown"])
        self.assertNotIn("[Watch video]", ft.extract_article_markdown(html, "https://huggingface.co/blog/other/fixture")["markdown"])
        self.assertNotIn("[Watch video]", ft.extract_article_markdown(html.replace('preload="metadata"', 'preload="auto"'), page)["markdown"])

    def test_hf_model_repo_authored_video_source_static_reference(self):
        page = "https://huggingface.co/blog/video_gen"
        url = "https://huggingface.co/author/model/resolve/main/assets/example.mp4"
        prose = '<p>' + 'The authors describe a documented example. ' * 12 + '</p>'
        frame = f'<video autoplay loop muted playsinline><source src="{url}" type="video/mp4"></video>'
        html = '<main><div class="blog-content copiable-code-container">' + prose + frame + '</div>' + frame + '</main>'
        out = ft.extract_article_markdown(html, page)["markdown"]
        self.assertEqual(out.count(f"[Watch video]({url})"), 1)
        self.assertNotIn("<video", out)
        for bad in (url.replace("huggingface.co", "huggingface.co.invalid"),
                    url.replace("/assets/", "/api/"),
                    url + "?token=fixture",
                    url.replace("example.mp4", "example.bin")):
            self.assertNotIn("[Watch video]", ft.extract_article_markdown(html.replace(url, bad), page)["markdown"])

    def test_hf_author_themed_static_image_keeps_one_matching_variant(self):
        page = "https://huggingface.co/blog/agent-evals-on-the-hub"
        base = "https://huggingface.co/buckets/example/charts/resolve/diagram-"
        light = f'<img class="block dark:hidden" src="{base}light.png" alt="Same public chart" width="100%">'
        dark = f'<img class="hidden dark:block" src="{base}dark.png" alt="Same public chart" width="100%">'
        prose = '<p>' + 'The authors document the benchmark procedure. ' * 15 + '</p>'
        html = '<main><div class="blog-content copiable-code-container">' + prose + light + dark + '</div></main>'
        out = ft.extract_article_markdown(html, page)["markdown"]
        self.assertIn(base + "light.png", out)
        self.assertNotIn(base + "dark.png", out)
        # Two distinct captions or an unpaired image are not equivalent.
        self.assertIn(base + "dark.png", ft.extract_article_markdown(
            html.replace(dark, dark.replace("Same public chart", "Different chart")), page)["markdown"])
        self.assertIn(base + "dark.png", ft.extract_article_markdown(html.replace(light, ""), page)["markdown"])
        self.assertIn(base + "dark.png", ft.extract_article_markdown(html, "https://other.test/article")["markdown"])

    def test_openrouter_article_shell_preserves_actual_hero_and_prose(self):
        page = "https://openrouter.ai/blog/announcements/example"
        prose = '<p>' + 'The public announcement describes a substantive feature. ' * 10 + '</p>'
        markup = ('<html><head><title>Example</title><meta property="og:title" content="Example">'
                  '<meta property="article:published_time" content="2025-01-23T00:00:00Z"></head><body><main><article>'
                  '<h1>Example</h1><p class="text-faint text-body text-center">OpenRouter ·<time datetime="2025-01-23T00:00:00Z">1/23/2025</time>'
                  ' · Updated <time datetime="2026-06-11T20:49:47Z">6/11/2026</time></p>'
                  '<div><img src="/blog/images/example.png" alt="Original hero"></div>'
                  '<div id="mobile-toc"><p>Navigation only</p></div><div class="prose-blog flex">'
                  + prose + '<h2>Actual section</h2><p>OpenRouter describes the publication date.</p></div></article>'
                  '<nav><p>Related page menu</p></nav></main></body></html>')
        result = ft.extract_article_markdown(markup, page)
        self.assertEqual(result["date"], "2025-01-23")
        self.assertNotIn("# Example", result["markdown"])
        self.assertNotIn("Updated 6/11/2026", result["markdown"])
        self.assertNotIn("Navigation only", result["markdown"])
        self.assertIn("![Original hero](https://openrouter.ai/blog/images/example.png)", result["markdown"])
        self.assertIn("## Actual section", result["markdown"])
        self.assertIn("OpenRouter describes the publication date.", result["markdown"])
        self.assertIn("Ada ·", ft.extract_article_markdown(markup.replace("OpenRouter ·", "Ada ·"), page)["markdown"])

    def test_openrouter_decorative_theme_hero_preserves_authored_comparison(self):
        page = "https://openrouter.ai/blog/announcements/example"
        base = "/blog/images/brand"
        light = f'<img src="{base}-light.png" alt="Same hero" width="100" height="50" class="dark:hidden">'
        dark = f'<img src="{base}-dark.png" alt="Same hero" width="100" height="50" class="hidden dark:block">'
        content = '<p>' + ('The authored example explains a design principle. ' * 10) + '</p>'
        markup = ('<html><head><meta property="og:title" content="Example"></head><main><article><h1>Example</h1>'
                  '<div><div class="inline-block overflow-hidden rounded-md">' + light + dark + '</div></div>'
                  '<div class="prose-blog">' + content + '<img src="/blog/images/comparison-light.png" alt="Light theme comparison">'
                  '<img src="/blog/images/comparison-dark.png" alt="Dark theme comparison"></div></article></main></html>')
        result = ft.extract_article_markdown(markup, page)["markdown"]
        self.assertIn(base + "-light.png", result)
        self.assertNotIn(base + "-dark.png", result)
        self.assertIn("comparison-light.png", result)
        self.assertIn("comparison-dark.png", result)
        self.assertIn(base + "-dark.png", ft.extract_article_markdown(markup.replace(dark, dark.replace("Same hero", "Distinct image")), page)["markdown"])
        self.assertIn(base + "-dark.png", ft.extract_article_markdown(markup.replace(light, ""), page)["markdown"])

    def test_openrouter_authored_muted_demo_keeps_poster_and_link_without_duplicate_hero(self):
        url = "https://openrouter.ai/blog/announcements/example"
        video = ('<video src="/blog/videos/example.mp4" poster="/blog/images/demos/example.png" '
                 'muted autoplay aria-label="Example demo of the extraction output"></video>')
        hero = video.replace("demos/example.png", "hero.png")
        prose = '<p>' + 'This publisher demonstrates the documented extraction interface. ' * 10 + '</p>'
        source = ('<html><head><meta property="og:title" content="Example"></head><main><article><h1>Example</h1>'
                  '<div class="flex justify-center">' + hero + '</div><div class="prose-blog">' + prose
                  + '<p>' + video + '</p><p>Next section here.</p></div></article></main></html>')
        def extract(html, page=url):
            return ft.extract_article_markdown(html, page)["markdown"]
        md = extract(source)
        self.assertIn("![Example demo of the extraction output](https://openrouter.ai/blog/images/demos/example.png)", md)
        self.assertIn("[Watch the original demo](https://openrouter.ai/blog/videos/example.mp4)", md)
        self.assertEqual(md.count("/blog/videos/example.mp4"), 1)
        self.assertNotIn("hero.png", md)
        self.assertNotIn("<video", md)
        self.assertIn("Next section here.", md)
        # A unique hero is kept. Unmuted, third-party, and non-HTTPS assets
        # cannot be rewritten into a new media reference.
        self.assertIn("hero.png", extract(source.replace(video, "")))
        for bad in (video.replace("muted ", ""), video.replace("/blog/videos/example.mp4", "https://evil.test/example.mp4"),
                    video.replace("/blog/images/demos/example.png", "http://openrouter.ai/blog/images/no.png")):
            self.assertNotIn("/blog/videos/example.mp4", extract(source.replace(hero, "").replace(video, bad)))
        self.assertNotIn("/blog/videos/example.mp4", extract(source, "https://other.test/blog/example"))

    def test_openrouter_identical_responsive_hero_keeps_authored_body_figure(self):
        page = "https://openrouter.ai/blog/tutorials/example"
        image = "/blog/images/same.jpg"
        light = f'<img src="{image}" alt="Title" width="1280" height="720" class="dark:hidden">'
        dark = light.replace("dark:hidden", "hidden dark:block")
        body = '<p>' + 'Author explains the figure in detail. ' * 25 + '</p>'
        figure = f'<p><img src="{image}" alt="Actual figure"><em>Caption showing the result.</em></p>'
        markup = ('<html><head><meta property="og:title" content="Example"></head><main><article><h1>Example</h1>'
                  '<div><div class="inline-block overflow-hidden rounded-md">' + light + dark + '</div></div>'
                  '<div class="prose-blog">' + body + figure + '</div></article></main></html>')
        def extract(html):
            return ft.extract_article_markdown(html, page)["markdown"]
        markdown = extract(markup)
        self.assertEqual(markdown.count(image), 1)
        self.assertIn("![Actual figure]", markdown)
        self.assertIn("Caption showing the result.", markdown)
        self.assertEqual(extract(markup.replace(figure, "")).count(image), 1)
        self.assertEqual(extract(markup.replace(dark, dark.replace("Title", "Different"))).count(image), 3)

    def test_hf_documentation_theme_images_keep_one_matching_variant(self):
        page = "https://huggingface.co/blog/hf-cli-for-agents"
        base = "https://huggingface.co/datasets/huggingface/documentation-images/resolve/main/huggingface_hub/chart"
        light = f'<img class="block dark:hidden" src="{base}.png" alt="Same chart" width="80%">'
        dark = f'<img class="hidden dark:block" src="{base}-dark.png" alt="Same chart" width="80%">'
        prose = '<p>' + 'The author documents actual benchmark measurements. ' * 15 + '</p>'
        source = '<main><div class="blog-content copiable-code-container">' + prose + '<div>' + light + dark + '</div></div></main>'
        def extract(html, url=page):
            return ft.extract_article_markdown(html, url)["markdown"]
        self.assertIn(base + ".png", extract(source))
        self.assertNotIn(base + "-dark.png", extract(source))
        for modified in (source.replace(light, ""), source.replace(dark, dark.replace("Same chart", "Other chart")),
                         source.replace(dark, dark.replace('80%', '100%')),
                         source.replace(dark, dark.replace('hidden dark:block', 'block')),
                         source.replace(dark, dark + dark)):
            self.assertIn(base + "-dark.png", extract(modified))
        self.assertIn(base.replace("chart", "other") + "-dark.png", extract(source.replace(dark, dark.replace("chart-dark", "other-dark"))))
        self.assertIn(base + "-dark.png", extract(source, "https://other.test/article"))

    def test_hf_author_themed_media_preserves_one_original_variant(self):
        import fulltext as ft
        base = "https://huggingface.co/buckets/author/assets/resolve/v1/"
        space = "https://author-tokenizers-results.static.hf.space/?theme="
        html = f"""<html><main><h1>Article title</h1>
        <div class="blog-content copiable-code-container">
        <p>The author documents actual benchmark measurements and explains the experiments in detail to support the conclusions and reproduce the results.</p>
        <div class="hidden dark:block"><iframe src="{space}dark" sandbox="allow-scripts"></iframe></div>
        <div class="block dark:hidden"><iframe src="{space}light" sandbox="allow-scripts"></iframe></div>
        <p><video class="block dark:hidden" src="{base}demo-light.mp4"></video><video class="hidden dark:block" src="{base}demo-dark.mp4"></video></p>
        <video class="hidden dark:block" src="{base}unpaired-dark.mp4"></video>
        <div class="block dark:hidden"><iframe src="https://other.static.hf.space/?theme=light" sandbox="allow-scripts"></iframe></div>
        <video src="https://evil.example/buckets/author/assets/resolve/v1/demo.mp4"></video>
        </div></main></html>"""
        md = ft.extract_article_markdown(html, "https://huggingface.co/blog/source-example")["markdown"]
        self.assertEqual(md.count(space + "light"), 1)
        self.assertNotIn(space + "dark", md)
        self.assertEqual(md.count(base + "demo-light.mp4"), 1)
        self.assertNotIn(base + "demo-dark.mp4", md)
        self.assertIn(base + "unpaired-dark.mp4", md)
        self.assertNotIn("other.static.hf.space", md)
        self.assertNotIn("evil.example", md)

    def test_hf_recommendation_dom_removed_without_deleting_author_or_comments(self):
        import fulltext as ft
        url = "https://huggingface.co/blog/actual-post"
        for label in ("More Articles from our Blog", "More from this author"):
            html = f"""<html><title>A test article</title><main><h1>A test article</h1>
            <p>Authored content about a model, with a real <a href="/author/model">model link</a>.</p>
            <h2>More from this author</h2><p>An intentional authored section with a meaningful resource.</p>
            <div class="mx-auto border-t max-w-7xl"><div><p>{label}</p>
            <div data-target="BlogThumbnail"><h2>Unrelated suggested article</h2>
            <a href="/blog/unrelated">Suggested link</a></div></div></div>
            <div><h2>Models mentioned in this article <span>1</span></h2>
            <nav><article class="overview-card-wrapper"><a href="/author/model">Model card</a></article></nav></div>
            <h2>Community</h2><p>A real reader contribution that must remain.</p>
            </main></html>"""
            md = ft.extract_article_markdown(html, url)["markdown"]
            self.assertIn("intentional authored section", md)
            self.assertIn("https://huggingface.co/author/model", md)
            self.assertIn("real reader contribution", md)
            self.assertNotIn("Unrelated suggested article", md)
            self.assertNotIn("Models mentioned in this article", md)
            self.assertNotIn("/blog/unrelated", md)


    def test_hf_related_footer_keeps_author_links_community_and_ambiguous_tails(self):
        from fulltext import furniture_drops

        pre = ["## Resources", "- [Author’s resource](https://example.test/)",
               "## Models mentioned in this article 2"]
        card = ["guide", "## A recommendation", "- ![](https://huggingface.co/avatars/a.svg)",
                "- +2", "15", "March 7, 2025"]
        heading = ["More Articles from our Blog"]
        footer = heading + card + card
        post = ["### Community", "Reader contribution"]
        url = "https://huggingface.co/blog/a-normal-article"
        combined = pre + footer + post
        self.assertEqual([line for i, line in enumerate(combined) if furniture_drops(combined, url).get(i) != "R25"],
                         pre[:2] + post)
        fence = chr(96) * 3
        for unchanged in (pre + heading + card + post, pre + footer + ["An author note"] + post,
                          pre + [fence] + footer + [fence] + post, pre + card + post):
            self.assertNotIn("R25", furniture_drops(unchanged, url).values())
        self.assertNotIn("R25", furniture_drops(combined, "https://example.test/blog/post").values())

    def test_stepfun_native_media_and_publication_evidence(self):
        import fulltext as ft
        url = "https://www.stepfun.com/news/article-test"
        prose = "这是官方发布的真实研发介绍和技术正文。" * 30
        html = f"""<html><head><title>标题</title></head><body>
        <article><p>2026年12月1日</p><h1>标题</h1><div><p>{prose}</p>
        <video controls src="https://static.stepfun.com/static/step-website/assets/demo.mp4"></video>
        <p>真实图注</p><audio controls src="https://static.stepfun.com/static/step-website/assets/sample.wav"></audio>
        <audio src="https://outside.test/sample.mp3"></audio>
        <p>作者在正文中提及2026年12月15日安排。</p></div></article>
        <footer><video src="https://static.stepfun.com/footer.mp4"></video></footer></body></html>"""
        result = ft.extract_article_markdown(html, url)
        self.assertEqual(result["date"], "2026-12-01")
        md = result["markdown"]
        self.assertIn(f"[观看原文视频 1（在官方页面查看）]({url})", md)
        self.assertIn(f"[试听原文音频 1（在官方页面查看）]({url})", md)
        self.assertIn("真实图注", md)
        self.assertNotIn("demo.mp4", md)
        self.assertNotIn("sample.wav", md)
        self.assertNotIn("outside.test", md)
        self.assertNotIn("footer.mp4", md)
        self.assertNotIn("原文视频 2", md)
        # A date inside the authored prose isn't a publication dateline.
        bad = html.replace("<p>2026年12月1日</p>", "")
        self.assertNotEqual(ft.extract_article_markdown(bad, url)["date"], "2026-12-15")
        self.assertNotIn("观看原文视频", ft.extract_article_markdown(html, "https://elsewhere.test/news/article-test")["markdown"])

    def test_stepfun_news_back_link_is_only_removed_at_article_boundary(self):
        import fulltext as ft
        url = "https://www.stepfun.com/news/step-5"
        link = "[返回新闻动态](https://www.stepfun.com/news)"
        body = link + "\n\n# 标题\n\n正文。\n\n引用：" + link
        cleaned = ft.strip_page_furniture(body, url)
        self.assertNotIn(link, cleaned.split("# 标题")[0])
        self.assertIn("引用：" + link, cleaned)
        self.assertIn(link, ft.strip_page_furniture(link, "https://elsewhere.test/post"))

    def test_hf_author_cards_without_tags_and_unrated_blog_cards(self):
        from fulltext import furniture_drops, strip_page_furniture
        url = "https://huggingface.co/blog/Arm/neural-super-sampling"
        avatar = "- ![](https://cdn-avatars.huggingface.co/a.png)"
        card = ["## A recommendation", avatar, "2", "October 10, 2025"]
        no_count = ["## B recommendation", avatar, "August 13, 2025"]
        before = ["# Article", "Author prose."]
        after = ["### Community", "Reader comment."]
        for header, cards in (
            ("More from this author", card + no_count),
            ("该作者的更多文章", card + no_count),
            ("来自该作者的更多内容", card + no_count),
            ("More Articles from our Blog", ["robotics"] + card + ["nlp"] + no_count),
            ("我们博客的更多文章", ["音频、语音、排行榜", "热门"] + card + ["评测、agent、基准"] + no_count),
        ):
            lines = before + [header] + cards + after
            drops = furniture_drops(lines, url)
            self.assertEqual([v for i, v in enumerate(lines) if drops.get(i) != "R25"], before + after)
            self.assertEqual(strip_page_furniture("\n".join(lines), url), "\n".join(before + after))
            for invalid in (cards[:-1], cards + ["An author note"], ["## A real heading", "Article text"]):
                lines = before + [header] + invalid + after
                self.assertNotIn("R25", furniture_drops(lines, url).values())

    def test_hf_translated_comment_controls_preserve_real_comments(self):
        url = "https://huggingface.co/blog/team/post"
        login = "· [注册](https://huggingface.co/join?next=%2Fblog%2Fteam%2Fpost)或[登录](https://huggingface.co/login?next=%2Fblog%2Fteam%2Fpost)后即可评论"
        media = "你可以通过把图片、音频和视频拖进文本输入框、粘贴，或点击这里来上传。"
        image = "点击或粘贴到这里以上传图片"
        voters = ["6", "- [![](https://huggingface.co/avatars/a.svg)](https://huggingface.co/alice)"]
        body = ["# Article", "## 本文提及的模型 3", "### Community", "真实评论保留。", media, image, login, *voters, "## 本文提及的模型 3"]
        drops = ft.furniture_drops(body, url)
        self.assertEqual([v for i, v in enumerate(body) if i not in drops], body[:4])
        different = body.copy()
        different[6] = login.replace("%2Fpost", "%2Fanother")
        self.assertIn(different[6], ft.strip_page_furniture("\n".join(different), url))
        self.assertIn(media, ft.strip_page_furniture("\n".join(different), url))
        # No same-page login: a genuine comment containing these words is not
        # eligible for the new translation-only fallback.
        self.assertIn(media, ft.strip_page_furniture("\n".join(body[:5]), url))

    def test_caption_only_table_restores_verified_images_in_column_order(self):
        from ops.corpus_audit import restore_caption_table_images

        left, right = "Figure 23. Absolute latency", "Figure 24. Relative latency"
        a, b = "https://example.test/absolute.svg", "https://example.test/relative.png"
        header = f"| {left} | {right} |"
        table = header + "\n| :--- | ---: |"
        verified = {(left, right): (a, b)}
        fixed, restored = restore_caption_table_images(table, verified)
        self.assertEqual(fixed, table + f"\n| ![{left}]({a}) | ![{right}]({b}) |")
        self.assertEqual(restored, ((left, right),))
        for unchanged in (fixed, table + "\n\n" + table, "```md\n" + table + "\n```",
                          f"| {right} | {left} |\n| --- | --- |", table + "\n| existing | row |"):
            self.assertEqual(restore_caption_table_images(unchanged, verified), (unchanged, ()))

    def test_exact_caption_gallery_skips_prose_reused_figure_number_and_examples(self):
        from ops.corpus_audit import restore_caption_galleries
        caption = '* Figure 5: Model ratings *'
        prose = ('Figure 5. The text above describes a different example.\n\n'
                 '* Figure 5: Repeated feature plots *\n\n~~~md\n'
                 + caption + '\n~~~\n\n' + caption + '\n')
        assets = ('https://assets.example/rating-a.png', 'https://assets.example/rating-b.png')
        patched, applied = restore_caption_galleries(prose, {caption: assets})
        self.assertEqual(applied, (caption,))
        self.assertEqual(patched.count(caption), 2)
        self.assertNotIn(assets[0], patched.split('~~~')[1])
        self.assertEqual([patched.count(u) for u in assets], [1, 1])
        self.assertIn('rating-b.png)\n\n' + caption, patched)
        self.assertEqual(restore_caption_galleries(patched, {caption: assets}), (patched, ()))
        self.assertEqual(restore_caption_galleries(prose + '\n' + caption, {caption: assets})[1], ())
