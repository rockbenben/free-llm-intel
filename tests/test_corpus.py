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
                post.assert_called_once()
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

    def test_modular_code_container_is_fenced_only_on_its_official_blog(self):
        html = (
            "<main><article><h1>Code</h1><p>" + "Article body. " * 24 + "</p>"
            '<div class="code-container"><span class="label bash">Bash</span>'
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
            self.assertIn(f'<guid isPermaLink="true">{url}?li=1</guid>', en)
            # <link> 两边都保持原 URL，不带后缀
            self.assertIn(f"<link>{url}</link>", en)
            self.assertIn(f"<link>{url}</link>", zh)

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
                 "readable", "langs", "link"])
            for row in data["articles"]:
                self.assertEqual(len(row), 9)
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
    """R3：合并流产物超 RSS_SOFT_CAP 自动降级为首段摘要 + 回源链接。"""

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

    def test_merged_feed_degrades_over_cap(self):
        """注入超大正文，write_rss_feeds 走降级路径：产物含"降级"字样 + 摘要 + 回源链接。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            feeds = root / "docs" / "feeds"
            feeds.mkdir(parents=True)
            old_cap = crawler_llm_intel.RSS_SOFT_CAP
            try:
                crawler_llm_intel.RSS_SOFT_CAP = 2000  # 极小阈值触发降级
                bodies = {}
                v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V",
                                                  homepage="", products=[])
                arts = []
                for i in range(1, 5):
                    url = f"https://v.test/blog/{i}"
                    slug = ft.url_hash(url)
                    rel = f"docs/articles/v/{slug}.md"
                    (root / "docs/articles/v").mkdir(parents=True, exist_ok=True)
                    ft.write_body_doc(root / rel,
                                      {"vendor": "v", "title": f"post {i}",
                                       "url": url, "lang": "zh", "status": "translated"},
                                      "x" * 3000)
                    bodies[ft.bodies_key("v", url)] = {
                        "slug": slug, "en_path": "", "zh_path": rel,
                        "en_status": "", "zh_status": "translated",
                        "translator": "native", "title": "", "date": "",
                        "captured": "", "body_sha": "", "src_lang": "zh"}
                    arts.append(crawler_llm_intel.Article(
                        title=f"post {i}", url=url, date=f"2026-01-0{i}",
                        zh_title=f"文章 {i}"))
                v.all_news_articles = arts
                ft.save_bodies(feeds / "bodies.json", bodies)
                crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds",
                                                  merged_limit=100)
                text = (feeds / "llm-news-all.xml").read_text(encoding="utf-8")
                self.assertIn("正文降级为首段摘要", text)
                self.assertIn("阅读完整文章", text)
                # 4 条 * 3000 字 ≈ 12 KB >> 2 KB 阈值 → 应真的降级
                self.assertLess(len(text.encode("utf-8")), 6000)
            finally:
                crawler_llm_intel.RSS_SOFT_CAP = old_cap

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

    def test_agent_qc_detects_untranslated_and_suspiciously_short_prose(self):
        source = "This is a long paragraph of source text. " * 20
        self.assertGreater(self._run(source, source)["hard"], 0)
        self.assertGreater(self._run(source, "介绍。")["warn"], 0)
        self.assertEqual(self._run("```\n" + source + "\n```", "```\n" + source + "\n```")["hard"], 0)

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
            ("More Articles from our Blog", ["robotics"] + card + ["nlp"] + no_count),
        ):
            lines = before + [header] + cards + after
            drops = furniture_drops(lines, url)
            self.assertEqual([v for i, v in enumerate(lines) if drops.get(i) != "R25"], before + after)
            self.assertEqual(strip_page_furniture("\n".join(lines), url), "\n".join(before + after))
            for invalid in (cards[:-1], cards + ["An author note"], ["## A real heading", "Article text"]):
                lines = before + [header] + invalid + after
                self.assertNotIn("R25", furniture_drops(lines, url).values())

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
