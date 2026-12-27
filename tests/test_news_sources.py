"""各厂商动态源适配（JSON API / WordPress / 专用解析）。"""

import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import crawler_llm_intel

ROOT = Path(__file__).resolve().parent.parent


class TestEditorialNoticeScope(unittest.TestCase):
    def test_lifecycle_snapshot_keeps_table_identity_and_adjacent_dates(self):
        c = crawler_llm_intel
        def vendor(model, day="2026-12-24", counter=23):
            text = f"模型下线与迁移\n下线模型 ID\n{model}\n{day}\n替代模型\nvoice-2\n{counter} tokens/sec"
            page = c.PageResult("https://example.org/models", "lifecycle", text=text, ok=True,
                                snapshot_text=text, snapshot_ok=True)
            return c.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state = c.SnapshotState(root)
            state.stage_vendor("demo", vendor("demo/audio-1"))
            state.commit_vendor("demo")
            state.save({"demo"}, full_run=True)
            self.assertFalse(c.SnapshotState(root).stage_vendor("demo", vendor("demo/audio-1", counter=99)))
            for model, day in [("demo/audio-2", "2026-12-24"), ("demo/audio-1", "2026-12-25")]:
                with self.subTest(model=model, day=day):
                    current = c.SnapshotState(root)
                    self.assertTrue(current.stage_vendor("demo", vendor(model, day), ai_enabled=True))
                    self.assertIn(model, next(iter(current.staged_snapshot("demo").values()))["fact"])
            self.assertFalse(c._snapshot_fact_text("demo/audio-1\nvoice-2", False))
            prefix = ("Model retirement\n" * 4000)
            self.assertNotEqual(c._snapshot_hash(prefix + "o1", True), c._snapshot_hash(prefix + "o2", True))

    def test_service_notices_and_mixed_releases_are_not_confused(self):
        classify = crawler_llm_intel.news_kind
        for title in ("Atria Dawn 折扣调整及 Preview 版本下线公告",
                      "LingSante-3.1-Flash 退出免费期公告",
                      "部分历史老旧模型下线通知", "Gemini 3.5 Flash 弃用",
                      "【模型服务调整】Xing4.0-29B 模型将下线", "API 端点迁移公告"):
            self.assertEqual(classify(title), "service", title)
        for title, orig in (("用 AgentCore 迁移旧版 ETL", "Migration guide"),
                            ("推出模型生命周期功能。部分模型指定弃用时间表", "Model deprecation schedule"),
                            ("Wan2.2 系列下线，MiniMax-H3 上线", "Model retirement"),
                            ("GPT-4 API 全面可用及 Completions API 旧模型弃用", "GPT-4 API general availability and deprecation"),
                            ("ChatGPT 免费开放，助力退役美军顺利转型", "ChatGPT for veterans"),
                            ("模型退役：构建经得起时间的 LLM 应用", "Building LLM applications")):
            self.assertEqual(classify(title, orig), "news", title)
        self.assertEqual(classify("阶跃与金蝶战略合作！大模型驱动产业范式变革"), "company")
        self.assertEqual(classify("官宣！印奇出任阶跃星辰董事长"), "company")

    def test_historical_service_and_company_boundaries(self):
        classify = crawler_llm_intel.news_kind
        for title in ("【模型服务调整】DeepSeek-V3.1 模型停止服务",
                      "【价格调整】LTX-Video 模型开始计费", "【平台维护】6 月 10 日平台维护通知",
                      "Deep Research 智能体 deep-research-pro-preview-12-2025 弃用",
                      "Gemini 4 Argon、Gemini 2.5 Pro/Flash 弃用及定价更新"):
            original = "Gemini API release notes" if title.startswith("Gemini") else ""
            self.assertEqual(classify(title, original), "service", title)
        for title in ("OpenRouter 完成 1.13 亿美元 B 轮融资", "OpenAI 任命 Denise Dresser 为首席营收官",
                      "在加拿大开设 OpenAI 办事处", "OpenAI 将收购 Astral"):
            self.assertEqual(classify(title), "company", title)
        for title in ("发布了 gemini-embedding-001，旧模型将弃用", "【功能更新】动态限流上线",
                      "MiMo-V2.5 系列 API 永久降价", "OpenAI 安全事件披露", "如何迁移旧模型"):
            self.assertEqual(classify(title), "news", title)
        title = "Together AI 宣布与 Moonshot AI 战略合作，原生服务 Kimi 模型"
        self.assertEqual(classify(title), "company")
        self.assertEqual(classify(title, body="Kimi K3 模型已在 Together AI 上线。"), "news")
        self.assertEqual(classify(title, body="计划未来上线模型。"), "company")
        self.assertEqual(classify("Cursor 被 SpaceX 收购后，我们作出的相关决定", body="计划逐步终止向 Cursor 提供 OpenAI 模型的合同，提议于 2026 年 11 月 12 日停止服务。"), "service")

    def test_customer_story_metadata_uses_archived_implementation_evidence(self):
        import fulltext
        url = "https://example.test/business/customer-stories/foo"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / "docs" / "articles" / "demo" / (fulltext.url_hash(url) + ".md")
            p.parent.mkdir(parents=True)
            fulltext.write_body_doc(p, {"vendor":"demo"}, "公司节省了成本，没有实现细节。")
            self.assertEqual(crawler_llm_intel.article_news_kind(root, "demo", url, "如何使用 API"), "company")
            fulltext.write_body_doc(p, {"vendor":"demo"}, "实现方法\n```python\nprint(1)\n```\n")
            self.assertEqual(crawler_llm_intel.article_news_kind(root, "demo", url, "如何使用 API"), "news")
        self.assertEqual(crawler_llm_intel.news_kind("服务支持体系升级：在线咨询与工单中心功能上线"), "service")
        self.assertEqual(crawler_llm_intel.news_kind("日常维护：GitHub Terraform 创建/更新 .github/workflows/stale.yaml"), "service")

    def test_dot_classification_bound_to_official_identity_and_body_revision(self):
        from ops import news_kind_review as review
        import fulltext
        url = "https://example.test/news/one"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            zh, en = review.body_paths(root, "demo", url)
            fulltext.write_body_doc(zh, {"url": url}, "新模型正式上线。")
            state = root / review.STATE
            state.parent.mkdir(parents=True)
            row = ["新模型上线", url, "demo", "2026-01-01", "", fulltext.url_hash(url), "1", "zh", "", "news"]
            self.assertEqual(review.queue(root, [], [row], set())[0]["proposed_kind"], "news")
            record = {"kind":"service", "revision":review.revision(root, "demo", url), "evidence":url, "note":"原文说明是客户名单支持变更，不是真正新模型。"}
            state.write_text(json.dumps({"demo\t" + url: record}), encoding="utf-8")
            self.assertEqual(crawler_llm_intel.article_news_kind(root, "demo", url, row[0]), "service")
            self.assertEqual(review.queue(root, [], [row], set()), [])
            fulltext.write_body_doc(zh, {"url":url}, "正文有变，需复核。")
            self.assertEqual(crawler_llm_intel.article_news_kind(root, "demo", url, row[0]), "news")
            self.assertEqual(review.queue(root, [row], [row], set())[0]["status"], "stale")
            self.assertFalse(review.valid_decision("demo\t" + url, {**record, "evidence":"https://other.test"}))

    def test_lifecycle_role_does_not_turn_other_news_into_fact_sources(self):
        c = crawler_llm_intel
        sources = [{"type":"updates", "url":"https://a.test/updates", "fact_review":True, "lang":"zh"},
                   {"type":"news", "url":"https://a.test/news"}, {"type":"pricing", "url":"https://a.test/pricing"}]
        self.assertEqual([s["type"] for s in c.fact_sources(sources)], ["lifecycle", "pricing"])
        self.assertEqual(sources[0]["type"], "updates")
        text = "旧 FAQ 免费模型示例\n2026-12-04 下线模型 Xing4.0-29B\n导航"
        self.assertNotIn("下线", c._snapshot_fact_text(text))
        self.assertIn("2026-12-04 下线模型 Xing4.0-29B", c._snapshot_fact_text(text, True))
        self.assertNotEqual(c._snapshot_hash(text, True), c._snapshot_hash(text))
        self.assertNotIn("导航", c._snapshot_fact_text(text, True))

    def test_body_browser_is_scoped_to_opted_in_source(self):
        rows = [{"vendor":"stepfun", "url":"https://www.stepfun.com/news/step-5"},
                {"vendor":"stepfun", "url":"https://www.stepfun.com/other/a"},
                {"vendor":"other", "url":"https://www.stepfun.com/news/other"},
                {"vendor":"stepfun", "url":"https://fake.test/news/a"}]
        sources = [{"vendor_id":"stepfun", "type":"news", "url":"https://www.stepfun.com/news", "body_browser":True}]
        self.assertEqual(crawler_llm_intel.source_body_browser_urls(rows, sources), {rows[0]["url"]})

    def test_service_rss_category_keeps_guid_and_vendor_category(self):
        c = crawler_llm_intel
        art = c.Article(title="模型下线通知", url="https://x.test/updates#model", date="2026-12-20")
        item = c._rss_item(art, art.title, "Demo", "https://x.test/feed.xml")
        self.assertIn('<category>Demo</category>', item)
        self.assertIn('<category domain="news-kind">服务公告</category>', item)
        self.assertIn('<guid isPermaLink="true">https://x.test/updates#model</guid>', item)


class TestArticleSitemap(unittest.TestCase):
    def test_sitemap_only_uses_same_origin_dated_article_details(self):
        base = "https://publisher.example"
        raw = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://publisher.example/blog/one</loc><lastmod>2026-12-24</lastmod></url>
          <url><loc>https://publisher.example/blog/undated</loc><lastmod>2026-12-24</lastmod></url>
          <url><loc>https://publisher.example/blog/external</loc></url>
          <url><loc>https://publisher.example/blog/one</loc></url>
          <url><loc>https://other.example/blog/other</loc></url>
          <url><loc>https://publisher.example/blog/</loc></url>
          <url><loc>https://publisher.example/products/one</loc></url>
        </urlset>"""
        page = crawler_llm_intel.PageResult(base + "/sitemap.xml", "article_sitemap",
                    article_path_prefix="/blog/", ok=True, raw=raw)
        session = mock.Mock()
        def get(url, **kwargs):
            self.assertFalse(kwargs["allow_redirects"])
            return mock.Mock(status_code=301 if url.endswith("external") else 200,
                url=url, encoding="utf-8", text="body")
        session.get.side_effect = get
        def date_for_article(html, url):
            return "2026-12-20" if url.endswith("one") else ""
        with mock.patch.object(crawler_llm_intel, "resolve_article_date", side_effect=date_for_article), \
             mock.patch.object(crawler_llm_intel, "resolve_article_original", return_value="Title"):
            found = crawler_llm_intel.articles_from_sitemap(page, session)
        self.assertEqual([(a.url, a.date) for a in found], [(base + "/blog/one", "2026-12-20")])
        self.assertEqual(session.get.call_count, 3)

    def test_sitemap_accepts_native_article_title_not_only_english(self):
        base = "https://www.siliconflow.cn"
        url = base + "/developer-talk/campaign"
        page = crawler_llm_intel.PageResult(base + "/sitemap.xml", "article_sitemap",
                    article_path_prefix="/developer-talk/", ok=True,
                    raw=f"<urlset><url><loc>{url}</loc><lastmod>2026-12-28</lastmod></url></urlset>")
        title = "硅基流动推荐官计划上线"
        html = f'<html><head><title>{title} - 硅基流动</title><meta property="article:published_time" content="2026-01-15T00:00:00+08:00"><meta property="og:url" content="{url}"></head><body><article><h1>{title}</h1><time datetime="2026-01-15">2026-01-15</time><p>官方活动规则。' + "活动说明、资格和领取条件。" * 50 + '</p></article></body></html>'
        session = mock.Mock()
        session.get.return_value = mock.Mock(status_code=200, url=url, encoding="utf-8", text=html)
        found = crawler_llm_intel.articles_from_sitemap(page, session)
        self.assertEqual([(a.title, a.date, a.url) for a in found], [(title, "2026-01-15", url)])

    def test_missing_prefix_or_invalid_xml_does_not_fetch(self):
        session = mock.Mock()
        for raw, prefix in (("<notxml", "/blog/"), ("<urlset/>", ""), ("<sitemapindex/>", "/blog/")):
            page = crawler_llm_intel.PageResult("https://publisher.example/sitemap.xml",
                      "article_sitemap", article_path_prefix=prefix, ok=True, raw=raw)
            self.assertEqual(crawler_llm_intel.articles_from_sitemap(page, session), [])
        session.get.assert_not_called()


class TestMimoPreviousNews(unittest.TestCase):
    def test_same_title_different_dates_are_distinct_directory_entries(self):
        c = crawler_llm_intel
        base = "https://mimo.mi.com/docs/zh-CN/news/previous-news"
        page = c.PageResult(base, "updates", ok=True, links=[
            (base + "/news20260303", "MiMo-V2-Flash 更新日志 2026/03/03"),
            (base + "/news20260212", "MiMo-V2-Flash 更新日志 2026/02/04"),
            (base + "/news20260112", "MiMo-V2-Flash 更新日志 2026/01/12"),
            (base + "/news20260303", "MiMo-V2-Flash 更新日志 2026/03/03"),
        ])
        rows = c.extract_articles_from_page(page, 100)
        self.assertEqual([(a.url.rsplit('/', 1)[-1], a.date) for a in rows], [
            ("news20260303", "2026-03-03"), ("news20260212", "2026-02-04"),
            ("news20260112", "2026-01-12")])

    def test_duplicate_full_update_preserves_established_anchor(self):
        c = crawler_llm_intel
        base = "https://mimo.mi.com/docs/zh-CN/"
        old = base + "updates/model#2026-01-12-mimo-v2-flash-更新"
        with tempfile.TemporaryDirectory() as d:
            news = Path(d) / "llm-news"
            news.mkdir()
            archive = news / "xiaomi_mimo.md"
            archive.write_text(f"1. [旧版本更新]({old})（2026-01-12）\n", encoding="utf-8")
            intel = c.VendorIntel(vendor_id="xiaomi_mimo", brand="小米 MiMo", homepage="", products=[])
            intel.all_news_articles = [
                c.Article("MiMo-V2-Flash 更新日志", base + "news/previous-news/news20260112", "2026-01-12"),
                c.Article("另一个独立公告", base + "news/previous-news/news20260303", "2026-03-03"),
            ]
            c.write_news_archives(news, [intel], clean_removed=False)
            rows = c.parse_archived_articles(archive)
            self.assertEqual({c._article_key(a.url) for a in rows}, {
                c._article_key(old), c._article_key(base + "news/previous-news/news20260303")})


class TestClaudeArchiveAliases(unittest.TestCase):
    def test_marketplace_verified_alias_keeps_established_identity(self):
        c = crawler_llm_intel
        old = "https://claude.com/blog/claude-marketplace"
        alias = "https://claude.com/resources/articles/claude-marketplace"
        other = "https://claude.com/resources/articles/new-agents-and-products-claude-marketplace"
        with tempfile.TemporaryDirectory() as d:
            news = Path(d) / "llm-news"
            news.mkdir()
            archive = news / "anthropic.md"
            archive.write_text(f"1. [旧标题]({old})（2026-09-23）\n2. [不同标题]({alias})（2026-09-23）\n", encoding="utf-8")
            intel = c.VendorIntel(vendor_id="anthropic", brand="Anthropic", homepage="", products=[])
            intel.all_news_articles = [c.Article("New title", alias, "2026-09-23"), c.Article("Independent update", other, "2026-11-04")]
            c.write_news_archives(news, [intel], clean_removed=False)
            self.assertEqual({a.url for a in c.parse_archived_articles(archive)}, {old, other})
            # A new installation that has never archived the old URL must
            # still discover and retain the canonical detail article.
            archive.write_text("", encoding="utf-8")
            intel.all_news_articles = [c.Article("New title", alias, "2026-09-23"), c.Article("Independent update", other, "2026-11-04")]
            c.write_news_archives(news, [intel], clean_removed=False)
            self.assertEqual({a.url for a in c.parse_archived_articles(archive)}, {alias, other})


class TestCohereCardTitle(unittest.TestCase):
    def test_cohere_card_title_is_not_concatenated_with_standfirst(self):
        raw = """<a class="group/article-card" aria-label="Read full article: Actual article title" href="/blog/actual"></a>
        <a href="/blog/actual"><p class="text-web3-20 font-body text-balance">Actual article title</p>
        <p class="text-web3-16 font-body">A long standfirst that is not the title.</p>
        <p>Dec 22, 2026</p></a>
        <a href="/blog/another"><p>Another legitimate article title.</p></a>"""
        p = crawler_llm_intel.PageParser("https://cohere.com/blog")
        p.feed(raw)
        self.assertEqual(p.link_headings[:2], ["Actual article title", "Actual article title"])
        self.assertEqual(p.link_headings[2], "")
        other = crawler_llm_intel.PageParser("https://example.test/blog")
        other.feed(raw)
        self.assertEqual(other.link_headings[0], "")


class TestRetiredNewsSource(unittest.TestCase):
    """已废弃新闻源的历史条目要收口。

    归档是「增量合并、只增不减」的 —— 从 yaml 删掉一个源之后，它的历史条目会一直留在
    `llm-news/*.md` 与单厂商 feed 里。实例：`cloud.google.com/blog/products/`
    （Google Cloud 通用 AI 博客：Gartner 魔力象限、印度板球转播、I/O 大会速览）
    于 2026-09-18 从 yaml 移除，当时归档里仍有 11 条残留（收口过滤器装上后已清零），故需本过滤器。
    """

    def test_deepseek_raw_markdown_is_article_alternate_not_news(self):
        r = crawler_llm_intel._is_retired_news_url
        self.assertTrue(r("https://api-docs.deepseek.com/zh-cn/news/news260424.md"))
        self.assertTrue(r("https://api-docs.deepseek.com/news/news0802.md"))
        self.assertFalse(r("https://api-docs.deepseek.com/zh-cn/news/news260424"))
        self.assertFalse(r("https://api-docs.deepseek.com/zh-cn/updates.md"))
        self.assertFalse(r("https://example.test/zh-cn/news/news260424.md"))

    def test_retired_url_recognised(self):
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://cloud.google.com/blog/products/ai-machine-learning/the-new-gemini"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://ai.google.dev/gemini-api/docs/changelog#09-17-2026"))

    def test_content_reviewed_nonarticles_blocked(self):
        """内容复核确认「不是文章」的个别条目：栏目卡片 / 表单页。只挡这两条，
        不误伤同厂商真帖子/真文章。"""
        r = crawler_llm_intel._is_retired_news_url
        self.assertTrue(r("https://poolside.ai/blog#d-2025-07-17-17"), "poolside 栏目卡片")
        self.assertTrue(r("https://openai.com/form/stargate-infrastructure"), "openai 表单页")
        # 同厂商真实文章不得被挡
        self.assertFalse(r("https://poolside.ai/blog#d-2026-07-21-19"), "poolside 真帖子卡片")
        self.assertFalse(r("https://openai.com/index/introducing-gpt-5-5"), "openai 真文章")

    def test_claude_index_urls_do_not_match_article_details(self):
        retired = crawler_llm_intel._is_retired_news_url
        for path in (
            "/es/blog", "/fr/blog/", "/de/resources/articles",
            "/pt-BR/resources/articles?categories=product-updates",
            "/blog-category/announcements#featured",
        ):
            with self.subTest(path=path):
                self.assertTrue(retired("https://claude.com" + path))
        for url in (
            "https://claude.com/es/blog/launch-post",
            "https://claude.com/resources/articles/agent-observability-on-the-claude-platform",
            "https://claude.com/es/resources/articles/launch-post",
            "https://claude.com/es/blogger",
            "https://claude.com.example/es/blog",
            "https://example.com/es/blog",
        ):
            with self.subTest(url=url):
                self.assertFalse(retired(url))

    def test_claude_indexes_are_not_collected_or_retained_in_news(self):
        listing = "https://claude.com/es/blog"
        category = "https://claude.com/blog-category/announcements"
        detail = "https://claude.com/es/blog/sample-article"
        rows = [(listing, "Español (España)"), (category, "Product announcements Category"),
                (detail, "Official sample article")]
        xml = "<rss version=\"2.0\"><channel>" + "".join(
            f"<item><title>{title}</title><link>{url}</link></item>" for url, title in rows
        ) + "</channel></rss>"
        page = crawler_llm_intel.PageResult(
            url="https://claude.com/blog/rss.xml", stype="feed", ok=True, raw=xml)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="anthropic", brand="Claude", homepage="https://claude.com",
            products=[], news_pages=[page])
        crawler_llm_intel.collect_news_articles(intel, session=None)
        self.assertEqual([a.url for a in intel.all_news_articles], [detail])
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "anthropic.md"
            archive.write_text(
                "# Anthropic 文章归档\n\n## 全部文章（共 2 篇）\n\n"
                f"1. [西班牙语（西班牙）]({listing})\n"
                f"2. [产品发布公告]({category})\n",
                encoding="utf-8")
            self.assertEqual([a.url for a in crawler_llm_intel.parse_archived_articles(archive)],
                             [listing, category])
            with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
                crawler_llm_intel.write_news_archives(Path(td), [intel], clean_removed=False)
            self.assertEqual([a.url for a in crawler_llm_intel.parse_archived_articles(archive)], [detail])

    def test_bailian_changelog_retired_without_hitting_sibling_docs(self):
        """阿里云百炼「新发布模型」变更日志（2026-09-30 换成千问官方动态接口）。

        同一条判据：聚合第三方模型的平台不汇聚 —— 实测 109 条里 68 条是第三方模型上架，
        含「免费/限免」「下线」「价格/计费」的各 0 条。同厂商的 first_call_docs 源
        （`first-api-call-to-qwen`，情报页）路径不同，不得被误伤。
        """
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://help.aliyun.com/zh/model-studio/newly-released-models"))
        # 归档里的历史条目带日期锚点，前缀匹配要连锚点一起挡住
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://help.aliyun.com/zh/model-studio/newly-released-models#2026-09-01"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://help.aliyun.com/zh/model-studio/first-api-call-to-qwen"),
            "同厂商的情报页源不受影响")
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://qwen.ai/blog?id=qwen3-max"), "新源的条目当然不能挡")
        # yaml 侧：百炼源已删、千问接口源已登记（换源两半都要在）
        root = ROOT
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        urls = [s.get("url") or "" for s in sources]
        self.assertFalse(any("newly-released-models" in u for u in urls),
                         "百炼变更日志源应从 yaml 移除")
        self.assertTrue(any("qwen.ai/api/v2/article/retrieval" in u for u in urls),
                        "千问官方动态接口应已登记")

    def test_archived_articles_from_retired_source_are_dropped(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            (out / "v.md").write_text(
                "# V 文章归档\n\n> 由脚本整理\n\n"
                "## 全部文章（共 2 篇，按日期倒序；无日期条目列于最后）\n\n"
                "1. [真条目](https://ai.google.dev/gemini-api/docs/changelog#a)（2026-09-17）\n"
                "2. [云博客残留](https://cloud.google.com/blog/products/ai-machine-learning/x)\n",
                encoding="utf-8")
            intel = crawler_llm_intel.VendorIntel(
                vendor_id="v", brand="V", homepage="", products=[])
            with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
                # clean_removed=False：本用例的 intel 没有新抓条目，
                # 传 True 会把整个归档当「已下线厂商」删掉（那是另一条逻辑）
                crawler_llm_intel.write_news_archives(out, [intel], clean_removed=False)
            text = (out / "v.md").read_text(encoding="utf-8")
            self.assertIn("真条目", text, "对口的条目必须保留")
            self.assertNotIn("云博客残留", text, "已废弃源的历史条目应被清理")


class TestJsonApiNewsSource(unittest.TestCase):
    """数据接口型动态源：页面纯前端渲染、官方又没有 RSS 时的唯一通路。

    实例是千问 qwen.ai/research（2026-09-30 换源，替代阿里云百炼「新发布模型」变更日志）。
    为什么只能走接口——CSR 页面渲染后整页 0 个 `<a>`、详情正链 path 是 `/blog` 会被
    `_SECTION_ROOT` 判成栏目根、全站无 RSS——见 llm-intel.yaml 的 research 源注释。
    """

    API = "https://qwen.ai/api/v2/article/retrieval?type=qwen_ai&language=zh-CN"
    HUMAN = "https://qwen.ai/research"

    # ---- 夹具 ----

    @staticmethod
    def _articles_payload():
        return [
            # content 是站点返回的 HTML 富文本 —— 里面的日期与 <h3> 正是 HTML 提取器
            # 会误当成「变更日志条目」的东西（见 test_html_fallback_skips_api_body）
            {"title": "Qwen3-Max 正式发布", "path": "qwen3-max",
             "extra": {"date": "2026-09-20", "tags": ["release"]},
             "content": "<h3>Qwen3-Max 的核心能力</h3><p>2026-09-20 上线，支持 256K 上下文，"
                        "覆盖文本、图像与代码三类任务的统一推理。</p>"},
            # 日期带时间与时区后缀：只取前 10 位
            {"title": "Qwen-Image 编辑能力升级", "path": "qwen-image-edit",
             "extra": {"date": "2026-09-10T08:00:00.000Z"},
             "content": "<h3>局部重绘的使用方式</h3><p>2026-09-10 起支持蒙版重绘，"
                        "并保留原图的构图与光照。</p>"},
            {"title": "Qwen3-Coder 上下文扩容", "path": "qwen3-coder",
             "extra": {"date": "2026-08-28"},
             "content": "<h3>仓库级理解能力的改动</h3><p>2026-08-28 起上下文窗口扩到 1M，"
                        "并调整了工具调用的返回结构。</p>"},
            {"title": "太短", "path": "x"},              # 丢：标题 < 4 字符
            {"title": "缺少 slug 的条目", "path": ""},     # 丢：拼不出正链
            {"title": "没有日期的条目", "path": "no-date", "extra": {}},
            {"title": "日期在未来的条目", "path": "future",
             "extra": {"date": "2099-01-01"}},           # 保条目、丢日期
            "不是字典的条目",
        ]

    def _body(self, articles=None):
        return json.dumps(
            {"code": 200, "data": {"articles": articles if articles is not None
                                   else self._articles_payload()}},
            ensure_ascii=False)

    def _page(self, *, raw=None, text="", stype="research", ok=True, url=API,
              display_url=HUMAN):
        return crawler_llm_intel.PageResult(
            url=url, stype=stype, ok=ok, final_url=url, raw=raw if raw is not None
            else self._body(), text=text, display_url=display_url)

    def _intel(self, pages):
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="aliyun_qwen", brand="通义千问 Qwen", homepage="", products=[])
        intel.news_pages = pages
        return intel

    # ---- 1) 适配器解析 ----

    def test_adapter_parses_official_shape(self):
        arts = crawler_llm_intel.extract_articles_from_json(self._page())
        by_url = {a.url: a for a in arts}
        self.assertIn("https://qwen.ai/blog?id=qwen3-max", by_url,
                      "正链必须是站点自己的规范地址 <origin>/blog?id=<slug>")
        a = by_url["https://qwen.ai/blog?id=qwen3-max"]
        self.assertEqual(a.title, "Qwen3-Max 正式发布")
        self.assertEqual(a.date, "2026-09-20")
        self.assertEqual(a.source, "官方 JSON 接口")
        self.assertEqual(a.stype, "research")
        # extra.date 带时间/时区后缀时只取日期部分
        self.assertEqual(by_url["https://qwen.ai/blog?id=qwen-image-edit"].date,
                         "2026-09-10")

    def test_adapter_drops_junk_and_future_dates_but_keeps_entries(self):
        arts = crawler_llm_intel.extract_articles_from_json(self._page())
        slugs = [u.split("id=")[-1] for u in (a.url for a in arts)]
        self.assertNotIn("x", slugs, "标题 < 4 字符的不是文章")
        self.assertNotIn("", slugs, "没有 slug 拼不出正链")
        by_slug = dict(zip(slugs, arts))
        self.assertEqual(by_slug["no-date"].date, "", "没有日期只是排到末尾，条目要留")
        self.assertEqual(by_slug["future"].date, "",
                         "远未来日期必须在入口丢掉：归档只增不减，错日期会永久留存")
        self.assertNotIn("不是字典的条目", [a.title for a in arts])

    def test_adapter_respects_max_items(self):
        many = [{"title": f"第 {i} 篇发布说明", "path": f"p{i}",
                 "extra": {"date": "2026-09-01"}} for i in range(300)]
        arts = crawler_llm_intel.extract_articles_from_json(
            self._page(raw=self._body(many)), max_items=5)
        self.assertEqual(len(arts), 5, "接口一次可能给几百条，必须有上限")

    def test_adapter_returns_empty_for_unusable_bodies(self):
        cases = {
            "HTML 页": "<html><body>前端渲染的空壳</body></html>",
            "坏 JSON": '{"data": {"articles": [',
            "缺 articles": '{"data": {"total": 40}}',
            "articles 不是列表": '{"data": {"articles": {"a": 1}}}',
            "空正文": "",
        }
        for label, body in cases.items():
            self.assertEqual(
                crawler_llm_intel.extract_articles_from_json(self._page(raw=body)),
                [], label)

    def test_adapter_origin_comes_from_url_not_hardcoded(self):
        page = self._page(url="https://mirror.example/api/list", raw=self._body())
        arts = crawler_llm_intel.extract_articles_from_json(page)
        self.assertTrue(all(a.url.startswith("https://mirror.example/blog?id=")
                            for a in arts), "域名要从接口 URL 推，不能写死")

    # ---- 2) 截断守卫：接口响应体是兆级 ----

    def test_json_body_prefers_raw_over_truncated_text(self):
        """`text` 在非 HTML 分支被截到 20000 字符，日期全在 extra 里 → 只能读 `raw`。

        Regression: 只改 yaml 换源、不动抓取层时，实测 4.9MB 响应截断后前 20000 字符里
        `"date"` 出现 **0** 次，整源 0 条目，而产物上看不出任何异常。
        """
        padded = self._body([
            {"title": "开头的一篇", "path": "first", "content": "填充正文" * 8000},
            {"title": "Qwen3-Max 正式发布", "path": "qwen3-max",
             "extra": {"date": "2026-09-20"}},
        ])
        truncated = padded[:20000]
        self.assertNotIn('"date"', truncated, "夹具前提：截断后确实拿不到日期")
        page = self._page(raw=padded, text=truncated)
        arts = {a.url: a for a in crawler_llm_intel.extract_articles_from_json(page)}
        self.assertIn("https://qwen.ai/blog?id=qwen3-max", arts,
                      "必须从 raw 拿到完整响应体：截断后连条目本身都不在里面")
        self.assertEqual(arts["https://qwen.ai/blog?id=qwen3-max"].date, "2026-09-20")
        self.assertTrue(crawler_llm_intel.json_api_body(page))

    def test_json_api_body_detection(self):
        self.assertEqual(crawler_llm_intel.json_api_body(
            self._page(raw="<html></html>")), "", "HTML 页不是数据接口")
        for body in ('{"a": 1}', '[{"a": 1}]', '  {"a": 1}'):
            self.assertEqual(crawler_llm_intel.json_api_body(self._page(raw=body)),
                             body.lstrip())
        # 只有 text 时也要认得出来（--rebuild-only 之外的兜底路径）
        self.assertTrue(crawler_llm_intel.json_api_body(
            self._page(raw="", text='{"a": 1}')))

    def test_fetch_keeps_full_body_for_news_types(self):
        """抓取层：非 HTML 响应体对动态类源必须留全文（`text` 的 20000 字符上限不够）。

        Regression: 只改 yaml 换源、不动抓取层时，千问接口实测响应 4.9MB，
        前 20000 字符里 `"date"` 出现 **0** 次，配好源跑下来是 0 条目。
        """
        body = self._body([
            {"title": "开头的一篇", "path": "first",
             "content": "填充正文" * 8000},          # 把日期挤到 20000 字符之后
            {"title": "后面的一篇", "path": "second",
             "extra": {"date": "2026-09-20"}},
        ])
        self.assertGreater(len(body), 20000, "夹具前提：响应体要超过旧的截断上限")
        resp = mock.Mock(status_code=200, url=self.API, text=body,
                         headers={"Content-Type": "application/json"},
                         encoding="utf-8")
        session = mock.Mock()
        session.get.return_value = resp
        page = crawler_llm_intel._fetch_with_requests(
            session, self.API, "research", (1.0, 2.0), retries=0)
        self.assertTrue(page.ok)
        self.assertNotIn('"date"', page.text[:20000])
        urls = [a.url for a in crawler_llm_intel.extract_articles_from_json(page)]
        self.assertIn("https://qwen.ai/blog?id=second", urls,
                      "全文留在 raw 里才提得出 20000 字符之后的条目")

    def test_fetch_still_truncates_non_news_body(self):
        """对照组：情报页（非 NEWS_TYPES）仍按 20000 字符截断，不把兆级正文常驻内存。"""
        body = '{"quota": "' + "x" * 60000 + '"}'
        resp = mock.Mock(status_code=200, url="https://q.example/api/quota",
                         text=body, headers={"Content-Type": "application/json"},
                         encoding="utf-8")
        session = mock.Mock()
        session.get.return_value = resp
        page = crawler_llm_intel._fetch_with_requests(
            session, "https://q.example/api/quota", "free_quota", (1.0, 2.0),
            retries=0)
        self.assertEqual(len(page.text), 20000)
        self.assertEqual(page.raw, "", "情报页不需要全文")

    # ---- 3) collect_news_articles 的步骤编排 ----

    def test_html_fallback_skips_api_body(self):
        """步骤 3 不得把接口响应体喂给 HTML 提取器。

        Regression: 实测千问接口经 `extract_changelog_sections` 凭空造出 **53** 条，
        URL 全是「接口地址 + 合成 `#d-<日期>-<n>` 锚点」（点进去是 4.9MB 的 JSON），
        标题里还混着文章正文的小标题。
        """
        page = self._page()
        junk = crawler_llm_intel.extract_articles_from_page(page, max_items=100)
        self.assertTrue(any("#d-" in a.url or a.url == self.API for a in junk),
                        "夹具前提：HTML 提取器对这个响应体确实会产出伪条目")

        intel = self._intel([page])
        with mock.patch.object(crawler_llm_intel, "extract_articles_from_page",
                              wraps=crawler_llm_intel.extract_articles_from_page) as spy:
            crawler_llm_intel.collect_news_articles(intel, session=None)
        spy.assert_not_called()
        urls = [a.url for a in intel.all_news_articles]
        self.assertTrue(urls, "接口条目本身要进归档")
        self.assertTrue(all(u.startswith("https://qwen.ai/blog?id=") for u in urls),
                        f"不得出现伪锚点条目：{urls}")

    def test_api_step_runs_after_html_fallback(self):
        """接口条目若先进 `articles`，步骤 3 的 `if not articles` 会把同厂商的 HTML
        动态页永久挡掉 —— 而归档只增不减，这种「静默停更」在产物上完全看不出来。"""
        html_page = crawler_llm_intel.PageResult(
            url="https://qwen.ai/updates", stype="updates", ok=True,
            final_url="https://qwen.ai/updates", text="y" * 300)
        html_art = crawler_llm_intel.Article(
            title="来自 HTML 动态页的条目", url="https://qwen.ai/updates/one",
            date="2026-09-18")
        intel = self._intel([self._page(), html_page])
        with mock.patch.object(crawler_llm_intel, "extract_articles_from_page",
                              return_value=[html_art]):
            crawler_llm_intel.collect_news_articles(intel, session=None)
        urls = [a.url for a in intel.all_news_articles]
        self.assertIn("https://qwen.ai/updates/one", urls, "HTML 动态页不得被接口条目挡掉")
        self.assertIn("https://qwen.ai/blog?id=qwen3-max", urls)

    def test_failed_api_page_yields_nothing(self):
        """抓取失败的接口页不得产出条目 —— 响应体可能仍在（503 也常带 JSON 错误体）。"""
        page = self._page(ok=False)
        self.assertTrue(crawler_llm_intel.json_api_body(page),
                        "夹具前提：失败页仍带着可解析的响应体")
        intel = self._intel([page])
        crawler_llm_intel.collect_news_articles(intel, session=None)
        self.assertEqual(intel.all_news_articles, [])

    # ---- 4) 产物渲染：印给人看的地址 ----

    def test_feeds_md_prints_human_url_and_api_hint(self):
        intel = self._intel([self._page()])
        intel.news_articles = intel.all_news_articles = [
            crawler_llm_intel.Article(title="Qwen3-Max 正式发布",
                                      url="https://qwen.ai/blog?id=qwen3-max",
                                      date="2026-09-20")]
        md = crawler_llm_intel.render_news_section([intel], "https://x.example/feeds")
        self.assertIn(f"- 页面：[研究页]({self.HUMAN})", md)
        self.assertNotIn("article/retrieval", md,
                         "订阅入口不得印接口长串（读者点进去是 4.9MB 的 JSON）")
        self.assertIn("🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口", md)
        self.assertNotIn("未发现 RSS/Atom 链接", md,
                         "接口源本来就没有 HTML 页面可发现，这句是错话")

    def test_feeds_md_api_hint_survives_rebuild(self):
        """重建出的页没有响应体，`json_api_body` 判不出来 —— 靠 display_url 兜住。

        否则同一份产物在实抓与 --rebuild-only 之间来回翻这一行。
        """
        page = crawler_llm_intel.PageResult(
            url=self.API, stype="research", ok=True, final_url=self.API,
            display_url=self.HUMAN)
        intel = self._intel([page])
        intel.news_articles = intel.all_news_articles = [
            crawler_llm_intel.Article(title="Qwen3-Max 正式发布",
                                      url="https://qwen.ai/blog?id=qwen3-max",
                                      date="2026-09-20")]
        md = crawler_llm_intel.render_news_section([intel], "https://x.example/feeds")
        self.assertIn("🔌 官方未提供 RSS/Atom", md)
        self.assertNotIn("未发现 RSS/Atom 链接", md)

    def test_archive_subscription_entry_prints_human_url(self):
        intel = self._intel([self._page()])
        intel.news_articles = intel.all_news_articles = [
            crawler_llm_intel.Article(title="Qwen3-Max 正式发布",
                                      url="https://qwen.ai/blog?id=qwen3-max",
                                      date="2026-09-20")]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
                crawler_llm_intel.write_news_archives(out, [intel], clean_removed=False)
            text = (out / "aliyun_qwen.md").read_text(encoding="utf-8")
        self.assertIn(f"- 页面：[研究页]({self.HUMAN})", text)
        self.assertNotIn("article/retrieval", text)

    # ---- 5) --rebuild-only 的状态回填 ----

    YAML = f"""
vendors:
  - id: aliyun_qwen
    brand: 通义千问 Qwen
    homepage: https://qwen.ai
    products: []
sources:
  - vendor_id: aliyun_qwen
    type: research
    url: "{API}"
    page: {HUMAN}
"""

    def test_rebuild_restores_display_url_and_page_state(self):
        """产物里印的是 display_url，状态也只能按它找回来。

        Regression: 只按 yaml `url` 匹配时状态匹配不上，「上一轮接口抓取失败」的 ❌
        标记被丢掉，重建出来的产物于是宣称这个源是健康的。
        """
        news_md = (
            "# 动态总览\n\n"
            "### 通义千问 Qwen (aliyun_qwen)\n"
            f"- 页面：[研究页]({self.HUMAN})\n"
            "  - ❌ 抓取失败：HTTP 503（可直接访问页面查看）\n"
        )
        states = crawler_llm_intel._parse_news_md_page_states(news_md)
        self.assertFalse(states["aliyun_qwen"][0]["ok"], "夹具前提：❌ 行要被解析出来")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir()
            (root / "intel.yaml").write_text(self.YAML, encoding="utf-8")
            vendors, sources = crawler_llm_intel.parse_yaml(root / "intel.yaml")
            grouped = crawler_llm_intel.group_sources_by_vendor(sources)
            intel_list = crawler_llm_intel.rebuild_intel_from_disk(
                vendors, grouped, states, root / "llm-news")
        self.assertEqual(len(intel_list), 1)
        page = intel_list[0].news_pages[0]
        self.assertEqual(page.display_url, self.HUMAN)
        self.assertEqual(page.url, self.API)
        self.assertFalse(page.ok, "接口抓取失败的 ❌ 标记不得在重建中丢失")
        self.assertEqual(page.stype, "research")

    def test_yaml_declares_page_for_api_source(self):
        """yaml 侧的契约：接口源必须带 `page`，否则产物会把接口长串印给读者。"""
        root = ROOT
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        api_sources = [s for s in sources
                       if any(k in (s.get("url") or "") for k in ("/api/", "wp-json"))
                       and (s.get("type") or "") in crawler_llm_intel.NEWS_TYPES]
        self.assertTrue(api_sources, "至少有一个配置的数据接口源可校验")
        for s in api_sources:
            self.assertTrue(s.get("page"), f"数据接口源缺 page：{s}")
            self.assertNotIn("/api/", s["page"], "page 必须是给人看的地址")
            self.assertNotIn("wp-json", s["page"])


class TestWordpressNewsSource(unittest.TestCase):
    """WordPress `wp-json` 作为动态源（AI21）—— 第二个 JSON 消费者，形状完全不同。

    换源动因是实测出来的缺陷：AI21 归档 13 条**全是** `blog/#d-<日期>-<n>` 合成锚点，
    一条都打不开（与 deepseek / x.ai / claude 那个缺陷同源，见
    NEWS_CANONICAL_ONLY_VENDORS）。站上没有 RSS：/feed、/blog/feed、/rss.xml 实测全部
    落到首页 HTML 或 404，只有 wp-json 给规范直链与精确发布时间。
    """

    ENDPOINT = ("https://www.ai21.com/wp-json/wp/v2/posts?per_page=100"
                "&orderby=date&order=desc&_fields=date,link,title")
    HUMAN = "https://www.ai21.com/blog"

    @staticmethod
    def _day(offset_days: int) -> str:
        """相对抓取日的日期，测试不随时间腐烂。"""
        return (date.today() - timedelta(days=offset_days)).isoformat()

    def _body(self, items=None):
        return json.dumps(items if items is not None else [
            # title 是 `{"rendered": ...}` 且带 HTML 实体，link 带尾斜杠
            {"date": f"{self._day(10)}T14:25:38",
             "link": "https://www.ai21.com/blog/you-need-a-verifier/",
             "title": {"rendered": "You don&#8217;t need a frontier model. "
                                   "You need a verifier."}},
            {"date": f"{self._day(400)}T09:00:00",
             "link": "https://www.ai21.com/blog/older-post/",
             "title": {"rendered": "Better and cheaper together"}},
            {"date": f"{self._day(900)}T09:00:00",          # 超出两年窗口
             "link": "https://www.ai21.com/blog/ancient-post/",
             "title": {"rendered": "2023 年的旧帖不该灌进浏览页"}},
            {"date": "", "link": "https://www.ai21.com/blog/no-date/",
             "title": {"rendered": "没有日期的条目照收，只是排到最后"}},
            {"date": (date.today() + timedelta(days=30)).isoformat() + "T00:00:00",
             "link": "https://www.ai21.com/blog/from-the-future/",
             "title": {"rendered": "日期写在未来的条目"}},
            {"date": self._day(20), "link": "",             # 丢：没有 link 打不开
             "title": {"rendered": "缺 link 的条目"}},
            {"date": self._day(20), "link": "https://www.ai21.com/blog/x/",
             "title": {"rendered": "太短"}},                # 丢：标题 < 4 字符
            "不是字典的一行",
        ], ensure_ascii=False)

    def _page(self, body=None, stype="blog"):
        return crawler_llm_intel.PageResult(
            url=self.ENDPOINT, stype=stype, ok=True, final_url=self.ENDPOINT,
            raw=body if body is not None else self._body(), display_url=self.HUMAN)

    def _intel(self, pages, vendor_id="ai21_labs", brand="AI21 Labs"):
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand=brand, homepage="", products=[])
        intel.news_pages = pages
        return intel

    # ---- 解析 ----

    def test_wordpress_adapter_decodes_title_and_trims_date(self):
        arts = {a.url: a for a in crawler_llm_intel.extract_articles_from_wordpress(
            self._page())}
        url = "https://www.ai21.com/blog/you-need-a-verifier/"
        self.assertIn(url, arts, "link 就是站方给的规范地址，原样保留")
        self.assertEqual(arts[url].title,
                         "You don\u2019t need a frontier model. You need a verifier.",
                         "`&#8217;` 这类实体要解码，否则进归档就是 `&#8217;` 字面量")
        self.assertEqual(arts[url].date, self._day(10), "date 带时间后缀，只取前 10 位")
        self.assertEqual(arts[url].source, "官方内容接口")
        self.assertEqual(arts[url].stype, "blog")

    def test_wordpress_window_drops_aged_posts(self):
        urls = {a.url for a in crawler_llm_intel.extract_articles_from_wordpress(
            self._page())}
        self.assertIn("https://www.ai21.com/blog/older-post/", urls, "窗口内的要留")
        self.assertNotIn("https://www.ai21.com/blog/ancient-post/", urls,
                         "超过两年的旧帖不收：浏览页不是历史存档")

    def test_wordpress_window_is_rolling_not_fixed(self):
        """窗口按「抓取日减天数」算，不是写死日期 —— 写死会随时间越放越宽。"""
        items = [{"date": f"{self._day(cut)}T00:00:00",
                  "link": f"https://www.ai21.com/blog/p{cut}/",
                  "title": {"rendered": f"第 {cut} 天前的一篇帖子"}}
                 for cut in (729, 731)]
        urls = {a.url.rsplit("/p", 1)[-1].strip("/") for a in
                crawler_llm_intel.extract_articles_from_wordpress(self._page(self._body(items)))}
        self.assertEqual(urls, {"729"}, "窗口边界外一天的必须被挡掉")
        # 同一个夹具把窗口放宽就都在 —— 证明挡住它的是窗口，不是别的判据
        wide = crawler_llm_intel.extract_articles_from_wordpress(
            self._page(self._body(items)), window_days=5 * 365)
        self.assertEqual(len(wide), 2)

    def test_wordpress_window_rolls_with_the_clock(self):
        """把抓取日推到三年后，同一批帖子的去留必须跟着变。

        写死一个 cutoff 基准日（哪怕算法同样是「减 730 天」）在这里就会露馅：
        老帖会被永久放行，窗口随着时间越放越宽。
        """
        future = datetime(2029, 1, 1)
        ref = (future - timedelta(days=crawler_llm_intel.JSON_NEWS_WINDOW_DAYS)).date()
        items = [{"date": f"{(ref + timedelta(days=1)).isoformat()}T00:00:00",
                  "link": "https://www.ai21.com/blog/inside/",
                  "title": {"rendered": "窗口内的一条帖子"}},
                 {"date": f"{(ref - timedelta(days=1)).isoformat()}T00:00:00",
                  "link": "https://www.ai21.com/blog/outside/",
                  "title": {"rendered": "窗口外的一条帖子"}}]
        clock = mock.Mock()
        clock.now.return_value = future
        page = self._page(self._body(items))
        with mock.patch.object(crawler_llm_intel, "datetime", clock):
            urls = {a.url.rsplit("/", 2)[-2] for a in
                    crawler_llm_intel.extract_articles_from_wordpress(page)}
        self.assertEqual(urls, {"inside"},
                         "以 2029-01-01 为抓取日时，边界应按 window 天数整体前移")

    def test_wordpress_keeps_undated_and_defuses_future_dates(self):
        arts = {a.url: a for a in crawler_llm_intel.extract_articles_from_wordpress(
            self._page())}
        self.assertIn("https://www.ai21.com/blog/no-date/", arts,
                      "没有日期只是排到末尾，条目本身不该消失")
        future = arts.get("https://www.ai21.com/blog/from-the-future/")
        self.assertIsNotNone(future)
        self.assertEqual(future.date, "", "远未来日期要在入口丢掉（归档只增不减）")

    def test_wordpress_drops_unusable_rows(self):
        urls = [a.url for a in crawler_llm_intel.extract_articles_from_wordpress(
            self._page())]
        self.assertNotIn("", urls, "没有 link 的条目打不开")
        self.assertNotIn("https://www.ai21.com/blog/x/", urls, "标题过短不是文章")
        self.assertNotIn("不是字典的一行", urls)

    def test_wordpress_respects_max_items(self):
        items = [{"date": self._day(1), "link": f"https://www.ai21.com/blog/p{i}/",
                  "title": {"rendered": f"第 {i} 篇帖子"}} for i in range(300)]
        arts = crawler_llm_intel.extract_articles_from_wordpress(
            self._page(self._body(items)), max_items=5)
        self.assertEqual(len(arts), 5)

    def test_shapes_do_not_cross(self):
        """两种接口形状互不认领：认错了会把 0 条当成「源停更」。"""
        wp_page = self._page()
        qwen_shape = json.dumps({"data": {"articles": [
            {"title": "Qwen3-Max 正式发布", "path": "qwen3-max",
             "extra": {"date": self._day(5)}}]}}, ensure_ascii=False)
        self.assertEqual(crawler_llm_intel.extract_articles_from_json(wp_page), [],
                         "千问适配器不该认 WP 的裸数组")
        self.assertEqual(
            crawler_llm_intel.extract_articles_from_wordpress(
                crawler_llm_intel.PageResult(url="https://qwen.ai/api/x", stype="research",
                                             ok=True, raw=qwen_shape)),
            [], "WP 适配器不该认千问的 data.articles")

    # ---- 步骤 3.5 分派 ----

    def test_collect_news_dispatches_to_wordpress_adapter(self):
        intel = self._intel([self._page()])
        with mock.patch.object(crawler_llm_intel, "extract_articles_from_page",
                              wraps=crawler_llm_intel.extract_articles_from_page) as spy:
            crawler_llm_intel.collect_news_articles(intel, session=None)
        spy.assert_not_called()
        urls = [a.url for a in intel.all_news_articles]
        self.assertTrue(urls and all("#d-" not in u for u in urls),
                        f"接口源不得产出合成锚点：{urls}")
        self.assertIn("https://www.ai21.com/blog/you-need-a-verifier/", urls)

    def test_feeds_md_hint_does_not_claim_client_rendering(self):
        """两家的接口源共用一行提示，措辞只能陈述共同事实。

        AI21 是 WordPress **服务端**渲染，弃用 HTML 是因为列表页只给合成锚点且官方
        没留 RSS；提示里写「页面为前端渲染」对它就是一句假话（千问那句才是）。
        """
        intel = self._intel([self._page()])
        intel.news_articles = intel.all_news_articles = []
        md = crawler_llm_intel.render_news_section([intel], "https://x.example/feeds")
        self.assertIn("🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口", md)
        self.assertNotIn("前端渲染", md)
        self.assertNotIn("wp-json", md, "订阅入口印 yaml `page` 的人类地址，不印接口长串")

    # ---- 老锚点收口（换源的直接动因） ----

    def _anchored_intel(self):
        intel = self._intel([self._page()])
        intel.all_news_articles = [
            crawler_llm_intel.Article(title="合成锚点老条目",
                                      url="https://www.ai21.com/blog/#d-2026-08-19-0",
                                      date="2026-08-19"),
            crawler_llm_intel.Article(title="有直链的新条目",
                                      url="https://www.ai21.com/blog/new-post",
                                      date="2026-09-20"),
        ]
        intel.news_articles = intel.all_news_articles
        return intel

    def test_ai21_is_canonical_only_so_anchors_stop_shipping(self):
        self.assertIn("ai21_labs", crawler_llm_intel.NEWS_CANONICAL_ONLY_VENDORS,
                      "换源前那批 blog/#d-… 锚点全是死链，产出层必须挡掉")
        urls = [a.url for a in crawler_llm_intel._rss_articles(
            self._anchored_intel(), date.today().isoformat())]
        self.assertEqual(urls, ["https://www.ai21.com/blog/new-post"],
                         "只留规范直链；归档 .md 仍全量留档")

    def test_anchor_filter_does_not_spill_to_other_vendors(self):
        """对照组：没进白名单的厂商，锚点就是它的条目身份，不能跟着挡。"""
        intel = self._anchored_intel()
        intel.vendor_id = "minimax"
        urls = [a.url for a in crawler_llm_intel._rss_articles(
            intel, date.today().isoformat())]
        self.assertIn("https://www.ai21.com/blog/#d-2026-08-19-0", urls,
                      "白名单外的厂商维持原状")

    # ---- yaml 契约 ----

    def test_yaml_ai21_source_shape(self):
        root = ROOT
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        src = next(s for s in sources if s.get("vendor_id") == "ai21_labs"
                   and "wp-json" in (s.get("url") or ""))
        self.assertEqual(src.get("page"), "https://www.ai21.com/blog")
        self.assertEqual(src.get("type"), "blog")
        # 窗口必须在爬虫侧，URL 里不许出现固定日期
        self.assertNotIn("after=", src["url"],
                         "写死 after= 日期会随时间越放越宽，等于没有窗口")
        self.assertIn("_fields=", src["url"], "不裁字段会把整篇正文拉回来")
        listing = [s for s in sources if (s.get("url") or "") == "https://www.ai21.com/blog"]
        self.assertEqual(listing, [], "列表页源已换掉")


class TestHunyuanNewsSource(unittest.TestCase):
    """腾讯混元官网 research 页背后的接口 —— 第三个 JSON 消费者（2026-11-21 换源）。

    换源动因：原 `updates` 指向腾讯云文档「混元大模型产品动态」（1729/97765），那页是
    一张**表格**（日期列 + 发布说明），抽出来的是「1. 适用场景：AI 数字分身…」这种表格
    碎片：95 条里大量重复、最新停在 2026-06-22（混元迁 TokenHub 后旧平台只留迁移公告）。
    官网 research 才是带日期的真动态（14 篇，含 Hy4 flash 的 API 价目表）。

    三处站点私有约定：接口只收 POST（GET 405）、只认 `Accept-Language: zh`（`zh-CN`
    就回英文那 12 条）、详情页 slug 在 `customUrl`（论文类为空，只有数字 id）。
    """

    API = "https://api.hunyuan.tencent.com/api/blog/publicList"
    HUMAN = "https://hunyuan.tencent.com/research"

    @staticmethod
    def _items():
        return [
            {"id": 100145, "title": "Hy4 flash：日常工作的极致性价比模型",
             "customUrl": "hy4-flash", "displayPublishTime": 1794758400,
             "publishedAt": 1794803377, "lang": "zh"},
            # 论文类：customUrl 为空，详情页只有数字 id（/research/<id> 实测能打开）
            {"id": 100116, "title": "当大模型强化学习走向规模化",
             "customUrl": "", "displayPublishTime": 1790006400},
            {"id": 100117, "title": "太短", "customUrl": "x"},
            {"id": "", "title": "既没有 slug 也没有 id 的条目", "customUrl": ""},
            "不是字典的条目",
        ]

    def _body(self):
        return json.dumps({"code": 0, "msg": "success",
                           "data": {"totalNum": len(self._items()),
                                    "list": self._items()}},
                          ensure_ascii=False)

    def _page(self, *, raw=None, url=API, display_url=HUMAN):
        return crawler_llm_intel.PageResult(
            url=url, stype="research", ok=True, final_url=url,
            raw=self._body() if raw is None else raw, display_url=display_url)

    # ---- 1) 适配器解析 ----

    def test_adapter_parses_official_shape(self):
        arts = crawler_llm_intel.extract_articles_from_hunyuan(self._page())
        by_url = {a.url: a for a in arts}
        art = by_url["https://hunyuan.tencent.com/research/hy4-flash"]
        self.assertEqual(art.title, "Hy4 flash：日常工作的极致性价比模型")
        # displayPublishTime 是北京时间零点：CI 在 UTC 跑时按本机时区换算会退一天
        self.assertEqual(art.date, "2026-11-16")
        self.assertEqual(art.source, "官方 JSON 接口")
        self.assertEqual(art.stype, "research")

    def test_paper_entries_fall_back_to_numeric_id(self):
        arts = crawler_llm_intel.extract_articles_from_hunyuan(self._page())
        urls = {a.url for a in arts}
        self.assertIn("https://hunyuan.tencent.com/research/100116", urls,
                      "customUrl 为空的论文条目用数字 id 拼正链")

    def test_adapter_drops_junk(self):
        arts = crawler_llm_intel.extract_articles_from_hunyuan(self._page())
        titles = [a.title for a in arts]
        self.assertNotIn("太短", titles, "标题 < 4 字符的不是文章")
        self.assertNotIn("既没有 slug 也没有 id 的条目", titles, "拼不出正链就丢")
        self.assertNotIn("不是字典的条目", titles)

    def test_origin_comes_from_page_not_api_host(self):
        """正链必须落在给人看的 host 上：接口在 api.hunyuan.tencent.com。"""
        default = crawler_llm_intel.extract_articles_from_hunyuan(self._page())
        self.assertTrue(all(a.url.startswith("https://hunyuan.tencent.com/research/")
                            for a in default), [a.url for a in default])
        mirrored = crawler_llm_intel.extract_articles_from_hunyuan(
            self._page(display_url="https://mirror.example/research"))
        self.assertTrue(all(a.url.startswith("https://mirror.example/research/")
                            for a in mirrored), "origin 要从 page 推，不能写死")

    def test_adapter_returns_empty_for_unusable_bodies(self):
        cases = {
            "HTML 页": "<html><body>前端渲染的空壳</body></html>",
            "坏 JSON": '{"data": {"list": [',
            "缺 list": '{"data": {"totalNum": 14}}',
            "list 不是列表": '{"data": {"list": {"a": 1}}}',
            "空正文": "",
        }
        for label, body in cases.items():
            self.assertEqual(
                crawler_llm_intel.extract_articles_from_hunyuan(self._page(raw=body)),
                [], label)

    # ---- 2) 抓取层：POST + 语言头 + 不走浏览器 ----

    def test_post_source_sends_json_with_source_headers(self):
        resp = mock.Mock(status_code=200, url=self.API, text=self._body(),
                         headers={"Content-Type": "text/plain; charset=utf-8"},
                         encoding="utf-8")
        session = mock.Mock()
        session.post.return_value = resp
        browser = mock.Mock(enabled=True)
        page = crawler_llm_intel.fetch_url(
            session, self.API, "research", browser=browser,
            post={"pageNum": 1, "pageSize": 1000, "renderType": 0},
            accept_language="zh")
        self.assertTrue(page.ok)
        self.assertEqual(session.post.call_count, 1, "声明了 post 就必须走 POST")
        self.assertEqual(session.get.call_count, 0, "POST 源不该再发一遍 GET")
        self.assertEqual(session.post.call_args.kwargs["json"],
                         {"pageNum": 1, "pageSize": 1000, "renderType": 0})
        self.assertEqual(session.post.call_args.kwargs["headers"]["Accept-Language"],
                         "zh", "源级语言头要盖过 lang 表里的 zh-CN")

    def test_failed_post_source_does_not_fall_through_to_browser(self):
        """浏览器只能发 GET：POST 源失败时转浏览器只会把「失败」翻成「ok 但 0 条」。"""
        resp = mock.Mock(status_code=405, url=self.API, text="", headers={},
                         encoding="utf-8")
        session = mock.Mock()
        session.post.return_value = resp
        browser = mock.Mock(enabled=True)
        page = crawler_llm_intel.fetch_url(session, self.API, "research",
                                           browser=browser, post={})
        self.assertFalse(page.ok)
        self.assertFalse(browser.render.called)

    # ---- 3) 语言声明：文章页要能查到这条源是中文 ----

    def test_accept_language_override_follows_article_urls(self):
        """语言头覆盖要按 host 跟到文章页：混元只认裸 `zh`，`zh-CN` 就变英文版。"""
        srcs = [{"vendor_id": "tencent_hunyuan", "type": "research",
                 "lang": "zh", "url": self.API, "page": self.HUMAN,
                 "accept_language": "zh"}]
        table = crawler_llm_intel.news_source_accept_languages(srcs)
        self.assertEqual(table.get("hunyuan.tencent.com/research"), "zh",
                         "正文页与列表接口同一套语言判定，覆盖值要一起跟过去")
        self.assertEqual(crawler_llm_intel.declared_source_accept_language(
            "https://hunyuan.tencent.com/research/hy4-flash", table), "zh")

    def test_browser_render_uses_the_override_header(self):
        seen = {}

        class _Page:
            def set_extra_http_headers(self, headers):
                seen.update(headers)

        bs = crawler_llm_intel.BrowserSession(enabled=False)
        bs._page = _Page()
        bs._ensure = lambda: True
        bs._render_once = lambda url: ("<html></html>", url, 200)
        bs.render("https://hunyuan.tencent.com/research/hy4-flash", lang="zh",
                  accept_language="zh")
        self.assertEqual(seen.get("Accept-Language"), "zh",
                         "覆盖值必须压过 _LANG_HEADERS 里那条带 q 值的 zh-CN 串")

    def test_human_page_is_registered_for_declared_language(self):
        srcs = [{"vendor_id": "tencent_hunyuan", "type": "research",
                 "lang": "zh", "url": self.API, "page": self.HUMAN}]
        table = crawler_llm_intel.news_source_langs(srcs)
        self.assertEqual(table.get("api.hunyuan.tencent.com/api"), "zh")
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://hunyuan.tencent.com/research/hy4-flash", table), "zh",
            "只登记接口 URL 的话，正文抓取与浏览器兜底查不到语言，中文站会被渲染成英文")

    # ---- 4) yaml 契约与退役旧源 ----

    def test_yaml_declares_post_headers_and_page(self):
        root = ROOT
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        src = next(s for s in sources
                   if s.get("vendor_id") == "tencent_hunyuan"
                   and s.get("type") == "research")
        self.assertTrue(str(src["url"]).startswith("https://api.hunyuan.tencent.com/"),
                        "混元动态只能走官方接口（页面是 CSR 空壳）")
        self.assertEqual(src.get("post"),
                         {"pageNum": 1, "pageSize": 1000, "renderType": 0})
        self.assertEqual(src.get("accept_language"), "zh",
                         "换成 zh-CN 接口就回英文那 12 条")
        self.assertEqual(src.get("page"), self.HUMAN)
        self.assertEqual(src.get("lang"), "zh")

    def test_tencent_changelog_prefix_is_retired(self):
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://cloud.tencent.com/document/product/1729/97765#t2026-06-22-0"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://cloud.tencent.com/document/product/1729/97731"),
            "同厂商的计费页是情报页，不能被退役前缀误伤")


class TestKimiBlogSource(unittest.TestCase):
    """月之暗面 Kimi 研究博客（www.kimi.com/blog/）—— 第一个站点专用**页面**适配器。

    换源动因（2026-11-21）：原 `changelog` 指向开放平台更新日志，卡片锚文本把「标题 +
    整段说明」粘成一串（27 条里 22 条标题 100+ 字），且只有 API 变更、没有研究发布。
    官网研究博客有日期、有站内文章，但卡片是 div + 绝对定位的空锚点，通用链接提取会
    把标题/日期拼成合成锚点；列表数据在 Next.js RSC 流的 `articleList` 里。
    """

    URL = "https://www.kimi.com/blog/"

    @staticmethod
    def _items():
        return [
            {"id": "kimi-k3-1-pro", "title": "Kimi K3.1 Pro", "date": "2026-10-24",
             "href": "/en/blog/kimi-k3-1-pro"},
            {"id": "kimi-k2-6", "title": "Kimi K2.6", "date": "2026-04-20",
             "href": "/en/blog/kimi-k2-6"},
            # 外链（GitHub / HF / 项目主页）不是文章：没有正文可抓，必须跳过
            {"id": "Kimi-Dev", "title": "Kimi-Dev", "date": "2025-06-17",
             "href": "https://github.com/MoonshotAI/Kimi-Dev"},
            {"id": "Moonlight", "title": "Muon is Scalable for LLM Training",
             "date": "2025-02-23", "href": "https://github.com/MoonshotAI/Moonlight"},
            {"id": "", "title": "没有 href 的条目", "date": "2025-01-01", "href": ""},
            {"id": "x", "title": "太短", "date": "2025-01-01",
             "href": "/en/blog/x"},
            "不是字典的条目",
        ]

    def _html(self, items=None):
        payload = {"articleList": {"cardLayout": "firstCardHero",
                                  "items": self._items() if items is None else items}}
        flight = "9:" + json.dumps(payload, ensure_ascii=False) + "\n"
        return ("<html><body><script>self.__next_f.push([1,"
                + json.dumps(flight, ensure_ascii=False)
                + "])</script></body></html>")

    def _page(self, html=None, url=URL):
        return crawler_llm_intel.PageResult(url=url, stype="blog", ok=True,
                                            final_url=url, raw=self._html() if html is None else html)

    def test_adapter_reads_article_list_from_flight_payload(self):
        arts = crawler_llm_intel.extract_articles_from_kimi_blog(self._page())
        by_url = {a.url: a for a in arts}
        art = by_url["https://www.kimi.com/blog/kimi-k3-1-pro"]
        self.assertEqual(art.title, "Kimi K3.1 Pro")
        self.assertEqual(art.date, "2026-10-24")
        self.assertEqual(art.stype, "blog")
        self.assertEqual(art.source, "官方页面")

    def test_canonical_url_drops_the_en_prefix(self):
        """卡片 href 是 /en/blog/<slug>（服务端默认英文），正链要落回 /blog/<slug>。"""
        arts = crawler_llm_intel.extract_articles_from_kimi_blog(self._page())
        self.assertIn("https://www.kimi.com/blog/kimi-k2-6", {a.url for a in arts})
        self.assertFalse([a.url for a in arts if "/en/" in a.url])

    def test_external_links_are_not_articles(self):
        arts = crawler_llm_intel.extract_articles_from_kimi_blog(self._page())
        urls = [a.url for a in arts]
        self.assertNotIn("https://github.com/MoonshotAI/Kimi-Dev", urls)
        self.assertNotIn("https://github.com/MoonshotAI/Moonlight", urls)
        self.assertNotIn("太短", [a.title for a in arts])
        self.assertNotIn("不是字典的条目", [a.title for a in arts])

    def test_missing_payload_returns_empty_so_generic_logic_can_take_over(self):
        for label, html in (("普通 HTML", "<html><body><a href='/blog/x'>x</a></body></html>"),
                            ("坏 RSC", "<script>self.__next_f.push([1,\"not json\"])</script>"),
                            ("空正文", "")):
            self.assertEqual(
                crawler_llm_intel.extract_articles_from_kimi_blog(self._page(html=html)),
                [], label)

    def test_site_extractor_is_selected_by_host(self):
        self.assertTrue(crawler_llm_intel.extract_articles_from_site_page(self._page()))
        other = crawler_llm_intel.PageResult(url="https://example.com/blog", stype="blog",
                                             ok=True, final_url="https://example.com/blog",
                                             raw=self._html())
        self.assertEqual(crawler_llm_intel.extract_articles_from_site_page(other), [],
                         "别的站不该被 Kimi 适配器接管")

    def test_yaml_points_at_the_blog_and_retires_the_changelog(self):
        root = ROOT
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        news = [s for s in sources if s.get("vendor_id") == "moonshot_kimi"
                and (s.get("type") or "") in crawler_llm_intel.NEWS_TYPES]
        self.assertEqual([s["url"] for s in news], [self.URL])
        self.assertEqual(news[0].get("lang"), "zh")
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://platform.kimi.com/docs/changelog#2026-09-01-a"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://platform.kimi.com/docs/pricing/chat"),
            "同厂商的定价文档是情报页，不能被退役前缀误伤")


class TestBedrockArticleSource(unittest.TestCase):
    def test_source_is_the_bedrock_blog_category_feed(self):
        root = ROOT
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        news = [s for s in sources if s["vendor_id"] == "aws_bedrock"
                and s["type"] in crawler_llm_intel.NEWS_TYPES]
        [source] = news
        self.assertEqual(source["type"], "feed")
        self.assertTrue(source["url"].endswith("/amazon-bedrock/feed/"))
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://docs.aws.amazon.com/bedrock/latest/userguide/bedrock-ug-doc-history.html#rss-old"))


class TestSenseNovaArticleSource(unittest.TestCase):
    API = "https://www.sensetime.com/api/news"
    PAGE = "https://www.sensetime.com/cn/news"

    def test_official_queries_keep_articles_and_drop_unrelated_coverage(self):
        yesterday = date.today() - timedelta(days=1)
        release = {"title": "SenseNova Loop-9B 正式版发布", "slug": "loop-9b",
                   "releaseDate": f"{yesterday.isoformat()}T17:00:00Z"}
        pr = {"title": "SenseNova U1 Pro 获设计榜第一", "slug": "award",
              "releaseDate": f"{yesterday.isoformat()}T00:00:00Z"}
        pages = [
            crawler_llm_intel.PageResult(url=f"{self.API}?q={query}", stype="news",
                                         ok=True, display_url=self.PAGE,
                                         raw=json.dumps({"items": items, "pageCount": 1}))
            for query, items in (("SenseNova", [release, pr]), ("Token+Plan", [release]))
        ]
        intel = crawler_llm_intel.VendorIntel(
            "sensetime_sensenova", "商汤", self.PAGE, [], news_pages=pages)
        crawler_llm_intel.collect_news_articles(intel, mock.Mock())
        [article] = intel.all_news_articles
        self.assertEqual(article.url, f"{self.PAGE}/loop-9b")
        self.assertEqual(article.date, date.today().isoformat())
        section = crawler_llm_intel.render_news_section([intel])
        self.assertEqual(section.count(f"]({self.PAGE})"), 1)

    def test_archive_keeps_developer_history_and_drops_group_pr(self):
        intel = crawler_llm_intel.VendorIntel("sensetime_sensenova", "商汤", self.PAGE, [])
        news = "https://www.sensetime.com/cn/news"
        with tempfile.TemporaryDirectory() as tmp:
            news_dir = Path(tmp)
            archive = news_dir / "sensetime_sensenova.md"
            archive.write_text(
                f"1. [商汤科技获纳入MSCI中国指数]({news}/stock)（2026-01-20）\n"
                f"2. [空间智能再突破！联合创新研究]({news}/51170214)（2025-11-20）\n"
                f"3. [商汤大装置上架DeepSeek系列模型，限免体验]({news}/51169337)（2025-02-10）\n"
                "4. [SenseNova-Loop-9B](https://huggingface.co/sensenova/SenseNova-Loop-9B)（2026-11-17）\n",
                encoding="utf-8")
            crawler_llm_intel.write_news_archives(news_dir, [intel], clean_removed=False)
            self.assertEqual(
                [a.url for a in crawler_llm_intel.parse_archived_articles(archive)],
                [f"{news}/51170214", f"{news}/51169337"])

    def test_yaml_targets_only_the_technical_category_and_three_official_queries(self):
        from urllib.parse import parse_qs, urlsplit

        root = ROOT
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        news = [s for s in sources if s.get("vendor_id") == "sensetime_sensenova"
                and s.get("type") in crawler_llm_intel.NEWS_TYPES]
        args = []
        for source in news:
            self.assertTrue(source["url"].startswith(self.API + "?"))
            self.assertEqual(source["page"], self.PAGE)
            self.assertEqual(source["lang"], "zh")
            self.assertEqual(source["api"].replace("{page}", "1"), source["url"])
            args.append(parse_qs(urlsplit(source["url"]).query))
        self.assertCountEqual([q["q"][0] for q in args if "q" in q],
                              ["SenseNova", "日日新", "Token Plan"])
        self.assertEqual([q["categoryLabel"] for q in args if "categoryLabel" in q], [["技术博客"]])

    def test_removed_news_has_no_published_body(self):
        root = ROOT
        vid = "sensetime_sensenova"
        urls = {a.url for a in crawler_llm_intel.parse_archived_articles(root / "llm-news" / f"{vid}.md")}
        import fulltext
        ledger = fulltext.load_bodies(root / "docs/feeds/bodies.json")
        self.assertEqual(
            [key for key in ledger if key.startswith(f"{vid}\t") and key.split("\t", 1)[1] not in urls],
            [])


class TestLongCatResearchSource(unittest.TestCase):
    """美团 LongCat 官网首页「最新研究」卡片 —— 卡片指向的才是真实文章。

    换源动因（2026-11-21）：原 `updates` 指向 longcat.chat 的 ChangeLog，15 条「文章」
    其实是同一页上的版本锚点（`#版本-2026-11-02`），正文从同页切出来，不是文章。
    官网首页的 `research-card` 每张卡「阅读更多」就是文章页本身。
    """

    URL = "https://longcat.ai/"

    @staticmethod
    def _card(href, title, day="2026-11-01"):
        # 属性顺序按线上真实写法：href 在 class 之前（写死顺序的正在实测中匹配到 0 条）
        return (f'<a data-v-x="" href="{href}" target="_blank" class="research-card">'
                f'<div class="research-card-thumb"><img></div>'
                f'<div class="research-card-body"><div class="research-card-meta">'
                f'<span class="research-card-tag">文章</span>'
                f'<span class="research-card-date">{day}</span></div>'
                f'<h3>{title}</h3><p>摘要</p>'
                f'<span class="research-card-link">阅读更多 →</span></div></a>')

    def _html(self):
        return ("<html><body><section class=\"research-section\">"
                + self._card("https://longcat.ai/blog/longcat-2.5",
                             "LongCat-2.5：面向智能体任务的原生多模态模型", "2026-11-01")
                + self._card("https://longcat.ai/blog/longcat-2.0",
                             "LongCat-2.0：万亿参数 MoE 大语言模型", "2026-06-29")
                # 阅读更多指向站外论文页：那就是它的真实落点，照收
                + self._card("https://huggingface.co/papers/2605.27209",
                             "Learning to Act under Noise：通过噪声环境增强 Agent 鲁棒性",
                             "2026-05-26")
                # 没有 h3 的卡不是文章
                + '<a class="research-card" href="https://longcat.ai/blog/x"><p>无标题</p></a>'
                + "</section></body></html>")

    def _page(self, html=None, url=URL):
        return crawler_llm_intel.PageResult(url=url, stype="news", ok=True,
                                            final_url=url, raw=self._html() if html is None else html)

    def test_adapter_reads_research_cards(self):
        arts = crawler_llm_intel.extract_articles_from_longcat_home(self._page())
        by_url = {a.url: a for a in arts}
        art = by_url["https://longcat.ai/blog/longcat-2.5"]
        self.assertEqual(art.title, "LongCat-2.5：面向智能体任务的原生多模态模型")
        self.assertEqual(art.date, "2026-11-01")
        self.assertEqual(len(arts), 3)

    def test_external_paper_link_is_kept(self):
        arts = crawler_llm_intel.extract_articles_from_longcat_home(self._page())
        self.assertIn("https://huggingface.co/papers/2605.27209", {a.url for a in arts},
                      "第三张卡的阅读更多就指向论文页，换成合成锚点反而指回首页")

    def test_cards_without_heading_are_skipped(self):
        arts = crawler_llm_intel.extract_articles_from_longcat_home(self._page())
        self.assertNotIn("https://longcat.ai/blog/x", {a.url for a in arts})

    def test_missing_markup_returns_empty_so_generic_logic_can_take_over(self):
        for label, html in (("普通 HTML", "<html><body><h1>LongCat</h1></body></html>"),
                            ("空正文", "")):
            self.assertEqual(
                crawler_llm_intel.extract_articles_from_longcat_home(self._page(html=html)),
                [], label)

    def test_yaml_points_at_the_home_page_and_retires_the_changelog(self):
        root = ROOT
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        news = [s for s in sources if s.get("vendor_id") == "longcat_meituan"
                and (s.get("type") or "") in crawler_llm_intel.NEWS_TYPES]
        self.assertEqual([s["url"] for s in news], [self.URL])
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://longcat.chat/platform/docs/zh/ChangeLog.html#版本-2026-11-02"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://longcat.chat/platform/docs/zh/token-pack"),
            "同站 Token Pack 文档是情报页，不能被退役前缀误伤")



if __name__ == "__main__":
    unittest.main()
