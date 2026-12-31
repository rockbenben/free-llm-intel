"""新闻归档：标题、日期、去重、抽取与归档完整性。"""

import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import requests
import yaml

import ai_review
import crawler_llm_intel
import provider_profiles
import fulltext as ft

ROOT = Path(__file__).resolve().parent.parent


class TestVerifiedAgentTitleIdentity(unittest.TestCase):
    def test_listing_seo_and_brand_heuristic_cannot_override_verified_pair(self):
        c = crawler_llm_intel
        url = "https://example.org/article"
        original = "A Sonnet for Another Machine"
        translated = "献给另一台机器的十四行诗"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            news = root / "llm-news"
            news.mkdir()
            arch = news / "demo.md"
            arch.write_text(f"1. [{translated}]({url})（2026-12-23） <!--orig:{original}-->\n",
                            encoding="utf-8")
            slug = ft.url_hash(url)
            en_rel = f"docs/articles/demo/{slug}.en.md"
            zh_rel = f"docs/articles/demo/{slug}.md"
            en_body, zh_body = "A factual original.", "一篇事实原文。"
            common = dict(vendor="demo", url=url, date="2026-12-23", original_title=original)
            ft.write_body_doc(root / en_rel, dict(common, title=original, lang="en", status="ok",
                                                  body_sha=ft.body_sha_of(en_body)), en_body)
            ft.write_body_doc(root / zh_rel, dict(common, title=translated, lang="zh", status="translated",
                                                  translator="agent", body_sha=ft.body_sha_of(zh_body)), zh_body)
            ft.save_bodies(root / "docs/feeds/bodies.json", {
                ft.bodies_key("demo", url): dict(slug=slug, en_path=en_rel, zh_path=zh_rel, en_status="ok",
                                                zh_status="translated", translator="agent", title=translated,
                                                date="2026-12-23", body_sha=ft.body_sha_of(en_body))})
            for fresh_title, fresh_zh in ((original, ""), ("An alternative SEO title", ""),
                                          (original, "未经核实的列表译名")):
                intel = c.VendorIntel("demo", "Demo", "", [])
                intel.all_news_articles = [c.Article(fresh_title, url, "2026-12-23", zh_title=fresh_zh)]
                with mock.patch.object(c, "translate_to_zh", side_effect=AssertionError("verified title must not be translated")):
                    c.write_news_archives(news, [intel], clean_removed=False)
                row = c.parse_archived_articles(arch)[0]
                self.assertEqual((row.title, row.zh_title, row.date), (original, translated, "2026-12-23"))
            # The same filename/ledger must not authenticate another article.
            ft.write_body_doc(root / en_rel, dict(common, url="https://example.org/other", title=original,
                                                  lang="en", status="ok", body_sha=ft.body_sha_of(en_body)), en_body)
            intel = c.VendorIntel("demo", "Demo", "", [])
            intel.all_news_articles = [c.Article("Different actual title", url, "2026-12-23")]
            c.write_news_archives(news, [intel], clean_removed=False)
            self.assertEqual(c.parse_archived_articles(arch)[0].title, "Different actual title")


class TestBigModelUpdateIdentity(unittest.TestCase):
    def test_same_date_anchor_shift_preserves_old_article_and_new_notice(self):
        base = "https://docs.bigmodel.cn/cn/update/new-releases"
        Article = crawler_llm_intel.Article
        old = Article(title="旧模型上线", url=base+"#2026-11-23", date="2026-11-23")
        def fresh():
            return [Article(title="新增智能体", url=base+"#2026-11-23", date="2026-11-23"),
                    Article(title="旧模型上线", url=base+"#2026-11-23-2", date="2026-11-23")]
        rows = fresh()
        crawler_llm_intel._reconcile_bigmodel_update_ids(rows, [old])
        self.assertEqual(rows[1].url, old.url)
        self.assertEqual(rows[1].link, base+"#2026-11-23-2")
        self.assertNotEqual(rows[0].url, old.url)
        self.assertEqual(rows[0].link, old.url)
        next_rows = fresh()
        crawler_llm_intel._reconcile_bigmodel_update_ids(next_rows, rows)
        self.assertEqual([a.url for a in rows], [a.url for a in next_rows])


class TestAwsVerifiedArticleAlias(unittest.TestCase):
    def test_renamed_article_does_not_duplicate_canonical_or_drop_unrelated(self):
        c = crawler_llm_intel
        base = "https://aws.amazon.com/blogs/machine-learning/"
        old = base + "private-certificate-authority-support-in-amazon-bedrock-agentcore-identity/"
        canonical = base + "custom-tls-trust-store-support-for-private-idps-in-amazon-bedrock-agentcore-identity/"
        other = base + "another-private-ca-article/"
        with tempfile.TemporaryDirectory() as tmp:
            news = Path(tmp) / "llm-news"
            news.mkdir()
            arch = news / "aws_bedrock.md"
            arch.write_text(f"1. [Canonical]({canonical})（2026-11-18）\n"
                            f"2. [Old title]({old})（2026-11-18）\n"
                            f"3. [Other]({other})（2026-11-18）\n", encoding="utf-8")
            for _ in range(2):
                intel = c.VendorIntel("aws_bedrock", "Amazon Bedrock", "", [])
                intel.all_news_articles = [c.Article("Old title", old.rstrip("/"), "2026-11-18", zh_title="Old title")]
                with mock.patch.object(c, "translate_to_zh", side_effect=lambda title: title):
                    c.write_news_archives(news, [intel], clean_removed=False)
                rows = c.parse_archived_articles(arch)
                self.assertEqual({c._article_key(row.url) for row in rows},
                                 {c._article_key(canonical), c._article_key(other)})
                self.assertEqual(next(row.date for row in rows if c._article_key(row.url) == c._article_key(canonical)), "2026-11-18")


class TestXaiDomainMigration(unittest.TestCase):
    def test_migration_keeps_frozen_identity_and_link_through_archive_roundtrip(self):
        c = crawler_llm_intel
        old_url = "https://x.ai/news/grok-4-7"
        new_url = "https://spacexsi.com/news/grok-4-7"
        date = "2026-09-21"
        with tempfile.TemporaryDirectory() as d:
            news = Path(d) / "llm-news"
            news.mkdir()
            archive = news / "xai_grok.md"
            archive.write_text(
                f"1. [介绍 Grok 4.7]({old_url})（{date}） <!--orig:Introducing Grok 4.7-->\n",
                encoding="utf-8")
            for _ in range(2):
                intel = c.VendorIntel(vendor_id="xai_grok", brand="xAI Grok",
                                      homepage="", products=[])
                intel.all_news_articles = [
                    c.Article("Read post: Introducing Grok 4.7", new_url, date),
                    c.Article("Grok 4", "https://spacexsi.com/news/grok-4",
                              "2025-07-09", zh_title="Grok 4"),
                ]
                with mock.patch.object(c, "translate_to_zh", side_effect=AssertionError("frozen title must not be translated")):
                    c.write_news_archives(news, [intel], clean_removed=False)
                rows = c.parse_archived_articles(archive)
                self.assertEqual(len(rows), 2)
                kept = next(a for a in rows if a.url == old_url)
                self.assertEqual((kept.link, kept.title, kept.zh_title, kept.date),
                                 (new_url, "Introducing Grok 4.7", "介绍 Grok 4.7", date))
                self.assertTrue(any(a.url == "https://spacexsi.com/news/grok-4" for a in rows))
                rss = c._rss_item(kept, kept.zh_title)
                self.assertIn(f"<link>{new_url}</link>", rss)
                self.assertIn(f">{old_url}</guid>", rss)
                self.assertIn("21 Sep 2026", rss)

    def test_identity_rejects_unverified_paths_dates_and_domains(self):
        c = crawler_llm_intel
        old = c.Article("original", "https://x.ai/news/same-path", "2026-01-02")
        candidates = [
            c.Article("same title", "https://spacexsi.com/news/same-path", "2026-01-03"),
            c.Article("same title", "https://spacexsi.com/news/same-path", ""),
            c.Article("same title", "https://spacexsi.com/news/other-path", old.date),
            c.Article("same title", "https://spacexsi.com/news/same-path#different", old.date),
            c.Article("same title", "https://spacexsi.com/news/same-path?other=1", old.date),
            c.Article("same title", "https://spacexsi.com.evil.net/news/same-path", old.date),
            c.Article("same title", "http://spacexsi.com/news/same-path", old.date),
        ]
        identities = [a.url for a in candidates]
        c._reconcile_xai_news_ids(candidates, [old])
        self.assertEqual([a.url for a in candidates], identities)

    def test_dotted_model_slugs_are_preserved(self):
        c = crawler_llm_intel
        old = c.Article("Grok-1.5 Vision", "https://x.ai/news/grok-1.5v", "2024-04-12")
        new = c.Article("Product Grok-1.5 Vision", "https://spacexsi.com/news/grok-1.5v", old.date)
        c._reconcile_xai_news_ids([new], [old])
        self.assertEqual(new.url, old.url)
        self.assertEqual(new.link, "https://spacexsi.com/news/grok-1.5v")

    def test_ambiguous_prior_identity_is_not_guessed(self):
        c = crawler_llm_intel
        old = c.Article("original", "https://x.ai/news/same-path", "2026-01-02")
        other = c.Article("other", old.url + "/", old.date)
        new = c.Article("new", "https://spacexsi.com/news/same-path", old.date)
        c._reconcile_xai_news_ids([new], [old, other])
        self.assertEqual(new.url, "https://spacexsi.com/news/same-path")

    def test_migrated_archive_language_keeps_old_english_rss(self):
        c = crawler_llm_intel
        source = {"vendor_id": "xai_grok", "type": "news", "lang": "en",
                  "url": "https://spacexsi.com/news", "archive_lang_urls": ["https://x.ai/news"]}
        langs = c.news_source_langs([source])
        for url in ("https://x.ai/news/grok-4-7", "https://x.ai/news", "https://spacexsi.com/news/grok-4"):
            self.assertTrue(c._english_eligible(c.Article("Grok",url),{},"xai_grok",langs))
        for url in ("https://x.ai/docs", "https://x.ai/newsroom/grok", "https://other.example/news"):
            self.assertFalse(c._english_eligible(c.Article("Grok",url),{},"xai_grok",langs))

    def test_split_domains_follow_verified_destination_without_guessing(self):
        c = crawler_llm_intel
        old_url = "https://x.ai/news/product"
        product = "https://grok.com/news/product"
        company = "https://spacexsi.com/news/product"
        old = c.Article("Product", old_url, "2026-01-02")
        fresh = [c.Article("Product label", product, old.date), c.Article("Company label", company, old.date)]
        c._reconcile_xai_news_ids(fresh, [old])
        self.assertEqual([a.url for a in fresh], [product, company])
        old.link = product
        c._reconcile_xai_news_ids(fresh, [old])
        self.assertEqual([a.url for a in fresh], [old_url, company])
        self.assertEqual(fresh[0].link, product)
        self.assertEqual(fresh[0].title, old.title)

    def test_grok_product_list_titles_and_header_dates(self):
        c = crawler_llm_intel
        base = "https://grok.com/news"
        html = """
        <header><a data-track="news.card.feature" href="/news/feature"><p><span>Grok Build</span><span>22 Dec 2026</span></p><h4>New Android development workflows</h4></a></header>
        <a data-track="news.list.grok-bot" href="/news/grok-bot"><time datetime="2026-11-11">11 Nov 2026</time><span><span>Grok Bot</span><span class="text-primary mt-1.5 font-medium text-pretty">Introducing Grok Bot</span><span class="text-secondary text-pretty">A very long description not part of title.</span></span><span>Read</span></a>
        """
        text, title, feeds, links, headings = c.parse_html(html, base)
        page = c.PageResult(url=base, final_url=base, stype="news", ok=True,
                            raw=html, text=text, links=links, link_headings=headings)
        items = {a.url:(a.title,a.date) for a in c.extract_articles_from_page(page)}
        self.assertEqual(items, {
            base + "/feature": ("New Android development workflows","2026-12-22"),
            base + "/grok-bot": ("Introducing Grok Bot","2026-11-11"),
        })

    def test_new_site_card_titles_are_not_ctas_kickers_or_dates(self):
        c = crawler_llm_intel
        base = "https://spacexsi.com/news"
        html = """
        <a data-track="news.featured" href="/news/grok-4-7"><span>Read post<span class="sr-only">: Introducing Grok 4.7</span></span></a>
        <a data-track="news.timeline.grok-4" href="/news/grok-4"><span class="label"><span class="hash_model">Grok 4</span><time datetime="2025-07-09">Jul 2025</time></span></a>
        <a data-track="news.timeline.grok-4-7" href="/news/grok-4-7"><span class="label"><span class="hash_model">Grok 4.7</span><time datetime="2026-09-21">Sep 2026</time></span></a>
        <a data-track="news.previous" href="/news/government"><span><span>Company</span><time datetime="2025-07-14">Jul 14, 2025</time></span><span class="text-pretty row-start-2">Announcing xAI for Government</span></a>
        <a href="/news/unrelated"><span>Go</span></a>
        """
        text, title, feeds, links, headings = c.parse_html(html, base)
        page = c.PageResult(url="https://x.ai/news", final_url=base, stype="news",
                            ok=True, raw=html, text=text, links=links, link_headings=headings)
        by_url = {a.url: (a.title, a.date) for a in c.extract_articles_from_page(page, max_items=100)}
        self.assertEqual(by_url, {
            base + "/grok-4-7": ("Introducing Grok 4.7", "2026-09-21"),
            base + "/grok-4": ("Grok 4", "2025-07-09"),
            base + "/government": ("Announcing xAI for Government", "2025-07-14"),
        })


class TestArchiveTitleRetention(unittest.TestCase):
    """重抓回来的英文标题必须沿用归档里已有的中文标题。

    归档合并取的是**本次抓到的** Article（英文原标题），翻译走 translate_to_zh；
    CI 端 .translate_cache.json 不随仓库走，AI 手工重译过的标题第二天就会被
    Google 机翻冲掉（实测：「GPT-6 的提示缓存全面升级」→「更好的 GPT-6 提示缓存」）。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        self.feeds_dir = Path(self.temp_dir.name) / "feeds"

    def tearDown(self):
        self.temp_dir.cleanup()

    def _intel(self, articles):
        return crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=articles)

    def test_kept_english_title_is_not_retranslated(self):
        """`<!--orig:X-->` 与可见标题相同 = 冻结「这条不再送机翻」，必须原样留在归档里。

        机翻失败留下的英文行**不写注释**，所以「相同」是唯一的冻结信号；
        少了这层冻结，产品名标题每轮都会被改写成译名（实测 `Grok Imagine API`
        → 「Grok 想象 API」、`Grok Voice Agent API` → 「Grok 语音代理 API」）。

        ⚠ 冻结 ≠ 有人做过决定。有两批是抽取 artifact 而非人工判断：
        `llm-news/minimax.md` 的 `width` / `fast_pretreatment` / `last_frame_image`
        （单页 changelog 把列表项里的参数名当成了标题，同锚点另有一行带正常中文）
        和 `llm-news/deepseek.md` 的 `deepseek-chat` / `-reasoner` / `-coder`
        （那是它自己 API changelog 给日期段起的名字）。行为照旧冻结是对的——
        放开就会被机翻成「宽度」写回归档 —— 但别把它们当成「有人看过并判定留英文」。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 3 篇）\n\n"
            "1. [Grok Imagine API](https://a.com/keep)（2026-09-22） "
            "<!--orig:Grok Imagine API-->\n"
            "2. [Introducing Grok Voice](https://a.com/todo)（2026-09-21）\n"
            "3. [Grok Bot 现已包含在更多计划中](https://a.com/old)（2026-08-26）\n",
            encoding="utf-8")
        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        keep = next(a for a in arts if a.url.endswith("/keep"))
        todo = next(a for a in arts if a.url.endswith("/todo"))
        self.assertEqual(keep.zh_title, "Grok Imagine API",
                         "与原文同名的可见标题要冻结成 zh_title，否则等于没做过决定")
        self.assertEqual(todo.zh_title, "",
                         "机翻失败留下的英文行必须仍未冻结，下一轮继续试")

        intel = self._intel(list(arts))
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                side_effect=lambda t: ("Grok 想象 API" if "Imagine" in t
                                       else f"中文 · {t}")):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("[Grok Imagine API](https://a.com/keep)", content,
                      "判定保留英文的那条不得被改写成译名")
        self.assertIn("<!--orig:Grok Imagine API-->", content,
                      "注释必须写回归档，丢了它下一轮就退化成「未汉化」")
        self.assertIn("中文 · Introducing Grok Voice", content,
                      "没有标记的英文行照常送去翻译")
        # 老行（无注释、可见标题即中文译文）是第三种情况：既没保留英文，也没判定过原文。
        # 它 title == zh_title == 中文，若emit 条件只看「相同就写注释」，就会被钉上
        # `<!--orig:中文…-->`，产出层的原文列随即掺进译文（实测 xai_grok 26 行中招）。
        self.assertIn("[Grok Bot 现已包含在更多计划中](https://a.com/old)", content,
                      "老中文行的可见标题必须原样保留")
        for payload in re.findall(r"<!--orig:(.*?)-->", content):
            self.assertFalse(crawler_llm_intel._CJK_CHAR_RE.search(payload),
                             f"注释只能装英文原文，不能装中文译文：{payload}")

    def test_html_entities_in_archived_titles_get_decoded(self):
        """归档里的 `&amp;` 必须在读取时解码，否则实体被写进产物。

        实抓路径经 HTMLParser 已解码，`--rebuild-only` 是直接读 .md 的，少这一步
        产出层就会显示「发布 &amp; 全新推出」（实测 longcat 条目在
        model-releases.json / intel-changes.json 里这样回归过一次）。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [LongCat-2.0 发布 &amp; 全新推出计费服务](https://a.com/lc)（2026-06-30）\n"
            "2. [成本与速度对比](https://a.com/cs)（2026-06-20） <!--orig:Cost &amp; speed--> \n",
            encoding="utf-8")
        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        lc = next(a for a in arts if a.url.endswith("/lc"))
        cs = next(a for a in arts if a.url.endswith("/cs"))
        self.assertEqual(lc.title, "LongCat-2.0 发布 & 全新推出计费服务")
        self.assertEqual(lc.zh_title, "LongCat-2.0 发布 & 全新推出计费服务")
        self.assertEqual(cs.title, "Cost & speed",
                         "注释里的原文同样要解码，它是 articles.json 原文列的来源")
        self.assertEqual(cs.zh_title, "成本与速度对比")

        intel = self._intel(list(arts))
        crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                              clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertNotIn("&amp;", content, "写回的归档不该把实体再抬一遍")
        self.assertIn("<!--orig:Cost & speed-->", content)

    def test_refetched_english_title_keeps_archived_chinese(self):
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [GPT-6 的提示缓存全面升级](https://a.com/x)（2026-09-22）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="Better prompt caching for GPT-6",
            url="https://a.com/x", date="2026-09-22")
        intel = self._intel([fresh])
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                side_effect=AssertionError("沿用归档中文标题时不应再发起翻译")):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("GPT-6 的提示缓存全面升级", content,
                      "归档已有的中文标题不得被重抓的英文原标题冲掉")
        # 英文原文现在是**刻意**保留的（冻结进 `<!--orig:…-->` 注释，供 articles.json
        # 原文列），但它只能待在注释里：可见的列表标题必须仍是中文。
        self.assertIn("<!--orig:Better prompt caching for GPT-6-->", content,
                      "英文原文应被冻结进注释，供产出层稳定恢复 original_title")
        self.assertNotIn("[Better prompt caching", content,
                         "英文原文不得成为可见的列表标题")

    def test_orig_comment_recovers_english_original(self):
        """归档行里的 `<!--orig:…-->` 注释要还原成 title=英文 / zh_title=中文这对形态。"""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v.md"
            p.write_text(
                "## 全部文章（共 1 篇）\n\n"
                "1. [中文译文标题](https://a.com/x)（2026-01-01） "
                "<!--orig:English Original Title-->\n", encoding="utf-8")
            arts = crawler_llm_intel.parse_archived_articles(p)
            self.assertEqual(len(arts), 1)
            self.assertEqual(arts[0].title, "English Original Title",
                             "注释里的英文原文要还原为 title，供原文列使用")
            self.assertEqual(arts[0].zh_title, "中文译文标题",
                             "可见中文标题要还原为 zh_title")
            self.assertEqual(crawler_llm_intel.article_title_zh(arts[0]), "中文译文标题",
                             "显示标题仍取冻结的中文，不回退机翻")

    def test_frozen_calque_self_heals_on_carry_over(self):
        """守卫装好前冻结进归档的音译/直译标题，沿用时要借英文原文自愈。

        CI 侧实测：坏译文被 Actions 翻译缓存复活 → 写进归档 → 靠沿用机制永生，
        三道各自正确的机制合谋让产物扫描天天红。沿用点复原是最后一道闸。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [Hugging Face中的贴片时间序列Transformer](https://a.com/patchtst)（2024-02-01）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="Patch Time Series Transformer in Hugging Face",
            url="https://a.com/patchtst", date="2024-02-01")
        intel = self._intel([fresh])
        crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                              clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("Hugging Face 中的 Patch Time Series Transformer", content,
                      "英文产品名应复原、中文连接词保持原样（汉字与拉丁文之间补空格）")
        self.assertNotIn("贴片时间序列", content)

    def test_archive_only_row_is_not_retranslated(self):
        """只在归档里、本次没抓到的条目，同样不许回炉重翻。

        CI 每日红：2024 年的 patchtst 早掉出博客页首屏，合并时按「历史条目只增
        不减」被追加回来，但 parse_archived_articles 把冻结的中文标题放进 title、
        zh_title 留空 → article_title_zh 又把它送回机翻。Google 对已经是中文的串
        再翻一次，就把里面原样保留的英文产品名直译了
        （「Patch Time Series」→「贴片时间序列」），守卫报的正是这条。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [Hugging Face 中的 Patch Time Series Transformer]"
            "(https://a.com/patchtst)（2024-02-01）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="A newer post", url="https://a.com/new", date="2026-09-27")
        intel = self._intel([fresh])

        def mangle(text):
            # 模拟 Google 拿到中文标题时的真实行为：英文词被直译、空格被吃掉
            return ("Hugging Face中的贴片时间序列Transformer"
                    if "Patch" in text else text)

        with mock.patch.object(crawler_llm_intel, "translate_to_zh",
                               side_effect=mangle):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("Hugging Face 中的 Patch Time Series Transformer", content,
                      "归档冻结的中文标题必须原样写回")
        self.assertNotIn("贴片", content)

    def test_changelog_row_keeps_its_frozen_chinese_title(self):
        """changelog 条目的冻结中文标题不许被每日巡检退回英文。

        2026-10-16 的一次 CI 红：本地精译过的 18 条 groq changelog 中文标题，跑一次
        巡检全部退回源站英文（当时 `STRUCTURED_NEWS_TYPES` 有一条无条件豁免）。页面
        显示不出中文，正是精译要解决的问题；而台账因 ok 行不重抓仍记着中文，
        `find_title_drift` 当场炸红。

        「条目名是模型名、机翻会翻坏」只成立于让机翻去翻标题；沿用冻结译文时标题不再
        过机翻，且 `_restore_brand_names` 会借当次英文原文把音译复原。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [MiniMax M2.5 与 Qwen3-VL 32B Instruct（企业版）]"
            "(https://a.com/changelog.md#minimax)（2026-04-18） "
            "<!--orig:MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)-->\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)",
            url="https://a.com/changelog.md#minimax", date="2026-04-18",
            stype="changelog")
        intel = self._intel([fresh])
        crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                              clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("MiniMax M2.5 与 Qwen3-VL 32B Instruct（企业版）", content,
                      "changelog 条目的冻结中文标题必须保住")
        self.assertIn("<!--orig:MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)-->",
                      content, "英文原文仍要留在注释里")

    def test_changelog_row_without_translation_keeps_its_orig_marker(self):
        """没有中文可沿用的 changelog 行：按原样显示，但**必须**留 `<!--orig:-->` 注释。

        丢了注释，`parse_archived_articles` 就判不出「有意留英文」，该行隔天重新变成
        待翻译状态，正是原豁免要防的事（实测 17 行纯型号行会掉注释）。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [OpenAI GPT-OSS-Safeguard 20B](https://a.com/changelog.md#oss)"
            "（2025-10-29） <!--orig:OpenAI GPT-OSS-Safeguard 20B-->\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="OpenAI GPT-OSS-Safeguard 20B",
            url="https://a.com/changelog.md#oss", date="2025-10-29",
            stype="changelog")
        intel = self._intel([fresh])
        crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                              clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("<!--orig:OpenAI GPT-OSS-Safeguard 20B-->", content,
                      "有意留英文的标记（orig 注释）必须留在归档行里")

    def test_no_cjk_title_ever_reaches_the_translator(self):
        """不变量：翻译器只该收到非中文标题——含汉字的输入一律是回炉。"""
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [用开源 LLM 实现 Constitutional AI](https://a.com/cai)（2024-02-02）\n"
            "2. [Old English Title](https://a.com/en)（2024-02-01）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="A newer post", url="https://a.com/new", date="2026-09-27")
        intel = self._intel([fresh])
        seen: list[str] = []

        def spy(text):
            seen.append(text)
            return text

        with mock.patch.object(crawler_llm_intel, "translate_to_zh", side_effect=spy):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        self.assertEqual([t for t in seen if crawler_llm_intel._CJK_CHAR_RE.search(t)],
                         [], "含汉字的标题被送回机翻，等于让 Google 改自己的归档")
        self.assertIn("Old English Title", seen, "未汉化的英文标题仍应送去翻译")

    def test_rss_feed_uses_retained_title(self):
        fresh = crawler_llm_intel.Article(
            title="Better prompt caching for GPT-6",
            url="https://a.com/x", date="2026-09-22")
        fresh.zh_title = "GPT-6 的提示缓存全面升级"  # 模拟 write_news_archives 合并结果
        intel = self._intel([fresh])
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                side_effect=AssertionError("zh_title 已给出时不应再翻译")):
            crawler_llm_intel.write_rss_feeds(self.feeds_dir, [intel],
                                              clean_removed=False)
        xml = (self.feeds_dir / "llm-news-vendor_a.xml").read_text(encoding="utf-8")
        self.assertIn("<title>GPT-6 的提示缓存全面升级</title>", xml)
        # <description> 里的「原文标题」是刻意保留的英文副标题，不该被算作回退
        self.assertIn("原文标题：Better prompt caching", xml)

    def test_english_only_archive_title_still_translated(self):
        """归档标题本身是英文（未汉化）时，照常走翻译，不阻断汉化。"""
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [Old English Title](https://a.com/x)（2026-09-22）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="Old English Title", url="https://a.com/x", date="2026-09-22")
        intel = self._intel([fresh])
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                return_value="旧英文标题"):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        self.assertIn("旧英文标题", arch_path.read_text(encoding="utf-8"))


class TestArchiveShadowFold(unittest.TestCase):
    """归档增量合并里「影子折叠」的真实边界。

    `_rss_articles` 的旧注释写「折叠只在产出层生效，归档 `.md` 仍逐条全量留档」——
    实测不成立：`write_news_archives` 的合并同样调 `_dedup_same_title`（本地
    `--rebuild-only` 把 deepseek 4 条 `news260424#d-<日期>-N` 影子行折掉了，46 → 42）。
    两边都可能跑偏，所以这里把边界钉死：
    - 不许有人拿「归档只增不减」当口号把折叠关掉（提取期的 junk 影子会复活）；
    - 更不许把折叠放宽到吃掉合法历史（单页变更日志全靠锚点当身份）。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _roundtrip(self, arch_text, vendor_id="vendor_a"):
        """把归档原文喂回收档写出路径（等价 `--rebuild-only`），返回留下的 URL 集合。"""
        arch_path = self.news_dir / f"{vendor_id}.md"
        arch_path.write_text(arch_text, encoding="utf-8")
        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=list(arts))
        crawler_llm_intel.write_news_archives(self.news_dir, [intel], clean_removed=False)
        return {a.url for a in crawler_llm_intel.parse_archived_articles(arch_path)}, arch_path

    def test_shadow_anchor_folds_into_canonical_link(self):
        """同标题、一条锚点卡一条详情页直链 → 折成直链那条（这是规则本意）。"""
        urls, _ = self._roundtrip(
            "## 全部文章（共 2 篇）\n\n"
            "1. [深度求索 V4 预览版](https://a.com/news/v4)（2026-04-24）\n"
            "2. [深度求索 V4 预览版](https://a.com/news/v4#d-2024-11-20-0)（2024-11-20）\n")
        self.assertEqual(urls, {"https://a.com/news/v4"},
                         "影子行该折进规范直链，不然读者点进去还是同一篇文章")

    def test_canonical_only_history_is_never_folded(self):
        """两条都是详情页直链、日期不同 = 真重名文章，一条都不许丢。

        实测 openai 跨年三篇「团队近况」就是这种；折叠一旦只看标题就会吃掉两篇真文章。
        """
        urls, _ = self._roundtrip(
            "## 全部文章（共 3 篇）\n\n"
            "1. [团队近况更新](https://a.com/team-2024)（2024-03-01）\n"
            "2. [团队近况更新](https://a.com/team-2025)（2025-06-01）\n"
            "3. [团队近况更新](https://a.com/team-2026)（2026-09-01）\n")
        self.assertEqual(len(urls), 3, "同标题的不同直链条目必须全留")

    def test_anchor_only_changelog_keeps_every_entry(self):
        """单页变更日志：身份就是 `#锚点`，且标题各不相同 → 一条都不许塌。

        这类厂商（minimax / gemini / 阿里云百炼…）整页只有一个 URL，锚点被折掉
        等于历史条目凭空消失，比 deepseek 那 4 条 junk 严重得多。
        """
        urls, arch_path = self._roundtrip(
            "## 全部文章（共 3 篇）\n\n"
            "1. [新增语音合成档位](https://a.com/docs/changelog#voices)（2026-10-01）\n"
            "2. [下调批量推理价格](https://a.com/docs/changelog#price)（2026-09-11）\n"
            "3. [上线远程工具调用](https://a.com/docs/changelog#tools)（2026-08-02）\n")
        self.assertEqual(len(urls), 3, f"锚点即身份的行不能被折掉：{sorted(urls)}")
        # 幂等：再跑一轮不该少行（`--rebuild-only` 反复跑要稳定）
        again, _ = self._roundtrip(arch_path.read_text(encoding="utf-8"))
        self.assertEqual(again, urls, "第二次重建不得继续减少条目")


class TestAiTitlePolish(unittest.TestCase):
    """--ai-titles：本轮新增标题交给 LLM 润色一次，失败回落 Google 机翻。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_polish_response(self):
        expected = ["Alpha release", "Beta release"]
        out = crawler_llm_intel.parse_polish_response(
            "1\t甲发布\n"      # 制表分隔
            "2.乙发布\n"        # 点号分隔也要认
            "3\t越界编号\n"      # 越界 → 丢
            "废话行\n"           # 无编号 → 丢
            "1\t重复取首个",
            expected)
        self.assertEqual(out["Alpha release"], "甲发布")
        self.assertEqual(out["Beta release"], "乙发布")
        self.assertNotIn("重复", "".join(out.values()))

    def test_parse_polish_rejects_untranslated_and_runon(self):
        expected = ["Some headline"]
        out = crawler_llm_intel.parse_polish_response(
            "1\tSome headline still English without any Chinese", expected)
        self.assertEqual(out, {})
        prose = "Keep agents working while they wait for tools"
        self.assertEqual(crawler_llm_intel.parse_polish_response(
            f"1\t{prose}", [prose]), {},
            "模型把原文抄回来（没翻）不能当成润色成功：否则英文标题会被冻结成「已汉化」")
        long_zh = "好" * 300
        self.assertEqual(crawler_llm_intel.parse_polish_response(
            f"1\t{long_zh}", expected), {}, "超长疑似续写解释应丢弃")

    def test_space_cjk_latin_inserts_missing_spaces(self):
        """润色 / 机翻稿偶尔整段不漏空格；落盘前统一补成「GoDaddy 如何将 OpenAI …」。"""
        self.assertEqual(
            crawler_llm_intel.space_cjk_latin("GoDaddy如何将OpenAI Daybreak引入日常安全工作"),
            "GoDaddy 如何将 OpenAI Daybreak 引入日常安全工作")
        self.assertEqual(crawler_llm_intel.space_cjk_latin("用AI重构分子结构"),
                         "用 AI 重构分子结构")
        already = "已经排好的 Claude Code 标题"
        self.assertEqual(crawler_llm_intel.space_cjk_latin(already), already)

    def test_parse_polish_keeps_short_label_echo(self):
        """型号 / 产品名本来就该原样返回，归档靠它记下「有意留英文」。"""
        for label in ("Grok Imagine API", "Gemini 3.5 Transcribe Live"):
            with self.subTest(label=label):
                self.assertEqual(
                    crawler_llm_intel.parse_polish_response(f"1\t{label}", [label]),
                    {label: label})

    def test_polish_applied_to_new_english_items_only(self):
        # 归档已有中文标题的旧文章 + 本轮新增一篇英文文章
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [既有中文标题](https://a.com/old)（2026-09-01）\n", encoding="utf-8")
        old_fresh = crawler_llm_intel.Article(
            title="Existing headline", url="https://a.com/old", date="2026-09-01")
        new_fresh = crawler_llm_intel.Article(
            title="Brand new headline", url="https://a.com/new", date="2026-09-25")
        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[old_fresh, new_fresh])
        seen: list[list[str]] = []

        def polish(brand, titles):
            seen.append(list(titles))
            return {t: f"译文{t}" for t in titles}

        crawler_llm_intel.write_news_archives(self.news_dir, [vendor],
                                              clean_removed=False, title_polish=polish)
        self.assertEqual(seen, [["Brand new headline"]],
                         "只应把**新增**且仍是英文的标题送润色")
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("译文 Brand new headline", content,
                      "汉字与拉丁文之间补空格（parse_polish_response 统一收口）")
        self.assertIn("既有中文标题", content, "旧条目的归档译文不受影响")

    def test_polish_failure_falls_back_to_translate(self):
        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[crawler_llm_intel.Article(
                title="Failing headline", url="https://a.com/x", date="2026-09-25")])

        def boom(brand, titles):
            raise RuntimeError("quota 炸了")

        with mock.patch.object(crawler_llm_intel, "translate_to_zh",
                               return_value="机翻兜底"):
            crawler_llm_intel.write_news_archives(self.news_dir, [vendor],
                                                  clean_removed=False,
                                                  title_polish=boom)
        self.assertIn("机翻兜底",
                      (self.news_dir / "vendor_a.md").read_text(encoding="utf-8"))

    def test_polish_fallback_is_logged(self):
        """全量回落机翻必须在日志里留一行：2026-12 的标题劣化就是「看不出回落」。"""
        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[crawler_llm_intel.Article(
                title="Failing headline", url="https://a.com/x", date="2026-09-25")])
        err = io.StringIO()
        with mock.patch.object(crawler_llm_intel, "translate_to_zh",
                               return_value="机翻兜底"), \
                contextlib.redirect_stderr(err):
            crawler_llm_intel.write_news_archives(
                self.news_dir, [vendor], clean_removed=False, title_polish=lambda b, t: {})
        self.assertIn("[ai-titles] Vendor A：新标题 1 条，润色 0 条", err.getvalue())

    def test_polisher_batches_and_respects_budget(self):
        titles = [f"Headline number {i}" for i in range(95)]
        calls: list[int] = []

        def fake_call_llm(prompt, **kw):
            self.assertIn("编号<TAB>中文标题", kw["system"])
            n = prompt.count("\t")
            calls.append(n)
            idxs = re.findall(r"(?m)^(\d+)\t", prompt)
            return "\n".join(f"{i}\t标题{i}" for i in idxs)

        with mock.patch.object(ai_review, "call_llm_text", side_effect=fake_call_llm):
            polish = crawler_llm_intel.make_llm_title_polisher(budget=50, batch=40)
            out = polish("Brand", titles)
        self.assertEqual(calls, [40, 10], "应按 batch 切分且总预算封顶 50")
        self.assertEqual(len(out), 50)

    def test_title_abort_preserves_completed_titles_and_skips_later_vendors(self):
        for reason in (ai_review.AiServiceOutage, ai_review.AiQuotaExhausted):
            with self.subTest(reason=reason), mock.patch.object(
                    ai_review, "call_llm_text", side_effect=["1\t甲", reason("停止")]) as call:
                polish = crawler_llm_intel.make_llm_title_polisher(batch=1)
                self.assertEqual(polish("A", ["First", "Second", "Third"]), {"First": "甲"})
                self.assertEqual(polish("B", ["Fourth"]), {})
                self.assertEqual(call.call_count, 2)

    def test_review_outage_skips_title_ai_but_still_archives_news(self):
        root = self.news_dir.parent
        url = "https://a.com/pricing"
        key = f"vendor_a|pricing|{url}"
        state = root / crawler_llm_intel.SNAPSHOT_STATE
        state.write_text(json.dumps({"sources": {key: {"sha256": "old"}}}), encoding="utf-8")
        (root / "llm-intel.yaml").write_text(yaml.safe_dump({
            "vendors": [{"id": "vendor_a", "brand": "Vendor A", "homepage": "https://a.com"}],
            "sources": [{"vendor_id": "vendor_a", "type": "pricing", "url": url}],
        }), encoding="utf-8")
        page = crawler_llm_intel.PageResult(url=url, stype="pricing", ok=True, text="Free tier: 10 RPM",
                                            snapshot_ok=True, snapshot_text="Free tier: 10 RPM")
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com", products=[],
            intel_pages=[page], all_news_articles=[crawler_llm_intel.Article("New release", "https://a.com/new")])
        with (
            mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root),
            mock.patch.object(crawler_llm_intel, "crawl_vendor", return_value=intel),
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test", "AI_REVIEW_BACKEND": "gemini"}),
            mock.patch.object(ai_review, "review_vendor", side_effect=ai_review.AiServiceOutage("503")) as review,
            mock.patch.object(ai_review, "call_llm_text") as title_call,
            mock.patch.object(crawler_llm_intel, "translate_to_zh", return_value="新版发布"),
        ):
            rc = crawler_llm_intel.main(["--ai-review", "--ai-titles", "--no-browser", "--only", "vendor_a"])
        self.assertEqual(rc, 0)
        review.assert_called_once()
        title_call.assert_not_called()
        self.assertEqual(json.loads(state.read_text(encoding="utf-8"))["sources"][key]["sha256"], "old")
        self.assertIn("新版发布", (self.news_dir / "vendor_a.md").read_text(encoding="utf-8"))


class TestDateBackfill(unittest.TestCase):
    """--backfill-dates 的解析器与回填写行逻辑（网络以注入的 fetch 替身）。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news = Path(self.temp_dir.name) / "llm-news"
        self.news.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_resolver_priority_and_noise(self):
        url = "https://example.com/article"
        def structured(date):
            return ('<script type="application/ld+json">{"@type":"Article","url":"' +
                    url + '","datePublished":"' + date + '"}</script>')
        self.assertEqual(crawler_llm_intel.resolve_article_date(structured("2026-09-24T00:00:00Z"), url), "2026-09-24")
        self.assertEqual(crawler_llm_intel.resolve_article_date(
            '<head><link rel="canonical" href="' + url + '"><meta property="article:published_time" content="2026-09-15"></head>', url), "2026-09-15")
        self.assertEqual(crawler_llm_intel.resolve_article_date('<time datetime="2026-08-01">x</time>', url), "",
                         "无文章发布语义的独立时间不作为发布日期")
        self.assertEqual(crawler_llm_intel.resolve_article_date(structured("0001-01-01"), url), "")
        self.assertEqual(crawler_llm_intel.resolve_article_date("<p>无日期</p>", url), "")


    def test_backfill_fills_only_missing_and_rewrites_suffix(self):
        (self.news / "v.md").write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [有日期文章](https://x.com/a)（2026-09-01）\n"
            "2. [缺日期文章](https://x.com/b)\n", encoding="utf-8")
        calls = []

        def fetch(url):
            calls.append(url)
            return '<script type="application/ld+json">{"@type":"Article","url":"' + url + '","datePublished":"2026-07-19T08:00:00Z"}</script>'

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, delay=0)
        self.assertEqual(calls, ["https://x.com/b"], "只访问缺日期的条目")
        self.assertEqual((visited, filled), (1, 1))
        content = (self.news / "v.md").read_text(encoding="utf-8")
        self.assertIn("2. [缺日期文章](https://x.com/b)（2026-07-19）", content)
        self.assertIn("1. [有日期文章](https://x.com/a)（2026-09-01）", content,
                      "已有日期行不得被改写")

    def test_backfill_respects_limit_and_swallows_errors(self):
        lines = [f"{i+1}. [t{i}](https://x.com/{i})" for i in range(5)]
        (self.news / "v.md").write_text(
            "## 全部文章\n\n" + "\n".join(lines) + "\n", encoding="utf-8")

        def fetch(url):
            if url.endswith("1"):
                raise RuntimeError("网络炸了")
            return '<script type="application/ld+json">{"@type":"Article","url":"' + url + '","datePublished":"2026-05-05"}</script>'

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, limit=3, delay=0)
        self.assertEqual(visited, 3, "不得超过单次访问上限")
        self.assertEqual(filled, 2, "抓取失败按解不出处理，不写日期")

    def test_backfill_fills_comment_line_and_preserves_orig(self):
        r"""行尾带 <!--orig:--> 的缺日期条目也要能回填，且注释必须原样保住。

        实测 136 条无日期归档里 120 条带注释，旧判据 `\s*$` 让它们全部漏掉；
        而整行重写会把注释抹掉，标题冻结退化后下轮机翻会改坏中文标题。
        """
        (self.news / "v.md").write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [Kimi K3.1 Pro 上线 Fireworks](https://x.com/a) <!--orig:Kimi K3.1 Pro is live on Fireworks-->\n"
            "2. [无注释文章](https://x.com/b)\n", encoding="utf-8")
        calls = []

        def fetch(url):
            calls.append(url)
            return '<script type="application/ld+json">{"@type":"Article","url":"' + url + '","datePublished":"2026-11-04T00:00:00Z"}</script>'

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, delay=0)
        self.assertEqual(calls, ["https://x.com/a", "https://x.com/b"])
        self.assertEqual((visited, filled), (2, 2))
        content = (self.news / "v.md").read_text(encoding="utf-8")
        self.assertIn(
            "1. [Kimi K3.1 Pro 上线 Fireworks](https://x.com/a)（2026-11-04） "
            "<!--orig:Kimi K3.1 Pro is live on Fireworks-->", content)
        self.assertIn("2. [无注释文章](https://x.com/b)（2026-11-04）", content)

    def test_backfill_skips_dated_line_with_comment(self):
        """已有日期 + 注释的行不访问、不改写（重复回填不能把冻结元数据弄坏）。"""
        line = "1. [已冻结的文章](https://x.com/a)（2026-01-01） <!--orig:Already here-->\n"
        (self.news / "v.md").write_text("## 全部文章\n\n" + line, encoding="utf-8")
        calls = []

        def fetch(url):
            calls.append(url)
            return '<script type="application/ld+json">{"@type":"Article","url":"' + url + '","datePublished":"2026-11-04"}</script>'

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, delay=0)
        self.assertEqual((visited, filled), (0, 0))
        self.assertEqual(calls, [], "已有日期的条目不该被访问")
        self.assertEqual((self.news / "v.md").read_text(encoding="utf-8"),
                         "## 全部文章\n\n" + line, "整份文件不得被改写")

    def test_backfill_unresolved_date_leaves_comment_intact(self):
        """解不出日期时不写文件，注释也不能因为走了一趟就被改掉。"""
        line = "1. [解不出日期](https://x.com/a) <!--orig:No date here-->\n"
        original = "## 全部文章\n\n" + line
        (self.news / "v.md").write_text(original, encoding="utf-8")

        def fetch(url):
            return "<p>页面里没有 datePublished</p>"

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, delay=0)
        self.assertEqual((visited, filled), (1, 0))
        self.assertEqual((self.news / "v.md").read_text(encoding="utf-8"), original)

    def test_resolve_article_original_english_vs_native(self):
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                "<title>Grok 4.6 is here | xAI</title>", "https://x.ai/news/grok-4-6"),
            "Grok 4.6 is here", "取 <title> 并去站点名后缀")
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                "<title>硅基流动发布说明</title>", "https://x.cn/y"), "",
            "中文原生页没有英文原文，不得把中文当原文")

    def test_backfill_orig_writes_comment_and_skips(self):
        """只给「可见标题已汉化、且尚无 orig 注释」的条目访问并回填；已注释/英文可见标题跳过。"""
        (self.news / "v.md").write_text(
            "## 全部文章（共 3 篇）\n\n"
            "1. [已存原文的文章](https://x.com/a)（2026-01-01） <!--orig:Already here-->\n"
            "2. [Grok 4.6 已发布](https://x.ai/news/grok-4-6)（2026-01-02）\n"
            "3. [English visible title](https://x.com/c)（2026-01-03）\n",
            encoding="utf-8")

        def fetch(url):
            return "<title>Grok 4.6 is here | xAI</title>"

        visited, filled, recorded = crawler_llm_intel.backfill_archive_originals(
            self.news, fetch, delay=0)
        self.assertEqual((visited, filled, recorded), (1, 1, 0),
                         "只访问第 2 条（已汉化且无注释）；已注释的、英文可见标题的都不访问")
        content = (self.news / "v.md").read_text(encoding="utf-8")
        self.assertIn("2. [Grok 4.6 已发布](https://x.ai/news/grok-4-6)（2026-01-02） "
                      "<!--orig:Grok 4.6 is here-->", content)
        self.assertIn("1. [已存原文的文章](https://x.com/a)（2026-01-01） "
                      "<!--orig:Already here-->", content, "已有注释的行原样保留")
        self.assertIn("3. [English visible title](https://x.com/c)（2026-01-03）", content)

    # ---- 回填台账：失败/取不到的行不能每轮重打 ----

    LEDGER_ARCHIVE = (
        "## 全部文章（共 4 篇）\n\n"
        "1. [锚点行标题](https://x.ai/news#d-2026-01-01-0)（2026-01-01）\n"
        "2. [吃 403 的文章](https://x.ai/news/blocked)（2026-01-02）\n"
        "3. [中文原生页](https://x.ai/news/chinese)（2026-01-03）\n"
        "4. [能取到原文的文章](https://x.ai/news/good)（2026-01-04）\n")

    def _ledger_case(self, fetch, tmp: Path):
        (tmp / "v.md").write_text(self.LEDGER_ARCHIVE, encoding="utf-8")
        ledger = tmp / crawler_llm_intel.BACKFILL_LEDGER_NAME
        calls: list[str] = []

        def spy(url):
            calls.append(url)
            return fetch(url)
        return spy, calls, ledger

    @staticmethod
    def _http_error(code: int) -> requests.HTTPError:
        err = requests.HTTPError(f"{code} Error")
        err.response = mock.Mock(status_code=code)
        return err

    def test_anchor_rows_are_never_fetched(self):
        """列表页锚点没有独立文章页，访问它取回的是**列表页**标题，写进去就是假原文。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            spy, calls, ledger = self._ledger_case(
                lambda u: "<title>News | xAI</title>", tmp)
            visited, filled, recorded = crawler_llm_intel.backfill_archive_originals(
                tmp, spy, delay=0, ledger_path=ledger)
        self.assertNotIn("https://x.ai/news#d-2026-01-01-0", calls,
                         "锚点行一次都不该被访问")
        self.assertNotIn("https://x.ai/news", [u.split("#")[0] for u in calls])

    def test_permanent_and_unusable_outcomes_are_ledgered(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            def fetch(url):
                if "blocked" in url:
                    raise self._http_error(403)
                if "chinese" in url:
                    return "<title>发布说明 | xAI</title>"      # 取到了页，但没有英文原文
                return "<title>Grok lands everywhere | xAI</title>"

            spy, calls, ledger = self._ledger_case(fetch, tmp)
            v1, f1, r1 = crawler_llm_intel.backfill_archive_originals(
                tmp, spy, delay=0, ledger_path=ledger)
            self.assertEqual(sorted(calls), [
                "https://x.ai/news/blocked", "https://x.ai/news/chinese",
                "https://x.ai/news/good"], "首轮把三条直链都试一遍，锚点跳过")
            self.assertEqual(f1, 1)
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertEqual(data["https://x.ai/news/blocked"], "http-403")
            self.assertEqual(data["https://x.ai/news/chinese"], "none")
            self.assertNotIn("https://x.ai/news/good", data, "成功回填的不记账")

            # 第二轮：已记账的两条不再打，只剩成功那条（已带注释）→ 0 访问
            calls2: list[str] = []
            v2, f2, r2 = crawler_llm_intel.backfill_archive_originals(
                tmp, lambda u: calls2.append(u) or "", delay=0, ledger_path=ledger)
            self.assertEqual((v2, f2, r2, calls2), (0, 0, 0, []),
                             "台账生效后不再重打同一批失败项")

    def test_transient_failures_are_retried_next_run(self):
        """超时 / 5xx 不记账：那是服务端临时故障，下一轮还得再试。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            def fetch(url):
                if "good" in url:
                    raise requests.Timeout("slow")
                if "blocked" in url:
                    raise self._http_error(503)
                return "<title>发布说明 | xAI</title>"     # 取到页面，但没有英文原文

            spy, calls, ledger = self._ledger_case(fetch, tmp)
            crawler_llm_intel.backfill_archive_originals(tmp, spy, delay=0, ledger_path=ledger)
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertNotIn("https://x.ai/news/good", data, "超时不该被当成永久取不到")
            self.assertNotIn("https://x.ai/news/blocked", data, "5xx 是临时的")
            self.assertEqual(data["https://x.ai/news/chinese"], "none")

    def test_vendors_filter_bounds_the_batch(self):
        """`--only` 必须能圈定回填范围：字母序靠前的厂商吃光配额，后面的就永远轮不到。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for name, marker in (("aardvark.md", "aa"), ("zebra.md", "zz")):
                (tmp / name).write_text(
                    "## 全部文章（共 1 篇）\n\n"
                    f"1. [文章 {marker}](https://x.ai/news/{marker})（2026-01-01）\n",
                    encoding="utf-8")
            seen: list[str] = []

            def fetch(url):
                seen.append(url)
                return f"<title>Post {url.rsplit('/', 1)[-1]} | xAI</title>"

            crawler_llm_intel.backfill_archive_originals(
                tmp, fetch, limit=10, delay=0, vendors={"zebra"})
            self.assertEqual(seen, ["https://x.ai/news/zz"], "只碰被圈定的那一家")
            text = (tmp / "zebra.md").read_text(encoding="utf-8")
            self.assertIn("<!--orig:Post zz-->", text)
            self.assertNotIn("<!--orig:", (tmp / "aardvark.md").read_text(encoding="utf-8"),
                             "没被圈定的厂商不得改动")

            seen.clear()
            crawler_llm_intel.backfill_archive_originals(tmp, fetch, limit=10, delay=0)
            self.assertEqual(seen, ["https://x.ai/news/aa"], "不传 vendors = 全部处理")

    def test_rate_limit_is_not_a_verdict(self):
        """429 / 408 / 425 是「慢点再来」，不能当成「这页没有原文」永久烧进台账。

        实测踩过：两轮并发打 huggingface 触发限流，335 条链接被记成 `http-429`，
        此后永远不再尝试——一次我自己的操作失误就把整家厂商的原文恢复判了死刑。
        """
        for code in (429, 408, 425, 500, 503):
            exc = self._http_error(code)
            self.assertEqual(crawler_llm_intel._failure_tag(exc), "",
                             f"{code} 属于可重试，不该记账")
        for code in (403, 404, 410):
            self.assertEqual(crawler_llm_intel._failure_tag(self._http_error(code)),
                             f"http-{code}", f"{code} 是站方的稳定答复，应当记账")

    def test_shared_shell_title_is_not_written(self):
        """SPA 外壳页把站点名当 <title> 交回来（实测小米 MiMo 15 条同一个
        `Xiaomi MiMo Home`）：同一份原文挂到第二条**不同的非锚点 URL** 上就是假原文。

        锚点行不参与这条判据——「锚点 + 直链」共用同一原文是同一篇文章的两个入口
        （xai_grok / anthropic 各有一批那样的真重复），一刀切会误删合法原文。
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "v.md").write_text(
                "## 全部文章（共 4 篇）\n\n"
                "1. [第一篇的中文标题](https://mimo.mi.com/news/a)（2026-01-01）\n"
                "2. [第二篇的中文标题](https://mimo.mi.com/news/b)（2026-01-02）\n"
                "3. [真正有标题的一篇](https://mimo.mi.com/news/c)（2026-01-03）\n"
                "4. [同一篇的锚点入口](https://mimo.mi.com/news#d-2026-01-03-9)"
                "（2026-01-03）\n",
                encoding="utf-8")
            ledger = tmp / crawler_llm_intel.BACKFILL_LEDGER_NAME

            def fetch(url):
                if "/news/c" in url:
                    return "<title>MiMo-V2 launches | Xiaomi</title>"
                return "<title>Xiaomi MiMo Home</title>"

            visited, filled, recorded = crawler_llm_intel.backfill_archive_originals(
                tmp, fetch, delay=0, ledger_path=ledger)
            text = (tmp / "v.md").read_text(encoding="utf-8")
            self.assertEqual(filled, 1, "只有第一条能写；第二条共用同一站点名，被判假原文")
            self.assertIn("<!--orig:MiMo-V2 launches-->", text)
            self.assertNotIn("Xiaomi MiMo Home", text)
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertEqual(data["https://mimo.mi.com/news/a"], "shell",
                             "共用外壳标题的两条都不写、都记账（第一条也不能幸免）")
            self.assertEqual(data["https://mimo.mi.com/news/b"], "shell")
            self.assertNotIn("https://mimo.mi.com/news/c", data, "真拿到原文的那条不记账")

    def test_ledger_flushes_during_the_run_not_only_at_the_end(self):
        """中断的一轮也必须留住已判过的账，否则几百个请求全白打。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            rows = "\n".join(
                f"{i}. [文章 {i}](https://x.ai/news/p{i})（2026-01-01）" for i in range(1, 91))
            (tmp / "v.md").write_text(f"## 全部文章（共 90 篇）\n\n{rows}\n", encoding="utf-8")
            ledger = tmp / crawler_llm_intel.BACKFILL_LEDGER_NAME
            seen: list[str] = []
            interrupt_at = 2 * crawler_llm_intel.LEDGER_FLUSH_EVERY + 10

            def fetch(url):
                if len(seen) >= interrupt_at:
                    raise KeyboardInterrupt("巡检被取消")
                seen.append(url)
                return "<title>发布说明 | xAI</title>"      # 每条都判为 none

            with self.assertRaises(KeyboardInterrupt):
                crawler_llm_intel.backfill_archive_originals(
                    tmp, fetch, limit=200, delay=0, ledger_path=ledger)
            self.assertEqual(len(seen), interrupt_at, "夹具前提：确实在跑完前被打断")
            self.assertTrue(ledger.exists(), "中途被中断也要有落盘，不能只在结尾写一次")
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(data), crawler_llm_intel.LEDGER_FLUSH_EVERY,
                                    "已判过的账必须已写入")
            self.assertLess(len(data), len(seen), "只该留住已 flush 的批次，没 flush 的随中断丢掉")

    def test_clearing_the_ledger_resumes_the_retry(self):
        """台账是缓存不是判决：删掉文件就重新尝试（站点日后改版能取到原文）。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            spy, _calls, ledger = self._ledger_case(
                lambda u: "<title>发布说明 | xAI</title>", tmp)
            crawler_llm_intel.backfill_archive_originals(tmp, spy, delay=0, ledger_path=ledger)
            self.assertEqual(json.loads(ledger.read_text(encoding="utf-8"))[
                "https://x.ai/news/good"], "none")

            def fetch_ok(url):
                if url.endswith("/good"):
                    return "<title>Grok 4.7 is here | xAI</title>"
                return "<title>发布说明 | xAI</title>"
            fixed_calls: list[str] = []
            v, f, r = crawler_llm_intel.backfill_archive_originals(
                tmp, lambda u: (fixed_calls.append(u), fetch_ok(u))[1],
                delay=0, ledger_path=None)     # 无台账 = 每次都试
            self.assertEqual(f, 1, "站点改版给出英文标题后应能补上")
            self.assertIn("<!--orig:Grok 4.7 is here-->",
                          (tmp / "v.md").read_text(encoding="utf-8"))


class TestMdChangelogExtraction(unittest.TestCase):
    """Mintlify `.md` 变更日志抽取（groq console changelog.md 实测格式）。"""

    MD = """---
description: Track the latest updates.
title: Changelog - GroqDocs
---

# Changelog

[RSS](https://github.com/groq/groq-changelog/commits/main.atom)[Get Email Updates](https://groq.com/x)

---

Apr 18

### Added[MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)](#minimax-m25)

`minimaxai/minimax-m2.5` and `qwen/qwen3-vl-32b-instruct` are now available.

### Changed[Python SDK v1.2.0](#python-sdk-v120)

Details here.

---

Dec 1, 2025

### Added[MCP Connectors (Beta)](#mcp-connectors-beta)

Some text.

#### NotADate[Kept only if heading level varies](#x)
"""

    def _page(self, raw):
        return crawler_llm_intel.PageResult(
            url="https://console.groq.com/docs/changelog.md",
            stype="changelog", ok=True, raw=raw)

    def test_entries_titles_anchors_dates(self):
        arts = crawler_llm_intel.extract_md_changelog(
            self.MD, "https://console.groq.com/docs/changelog.md", today="2026-09-26")
        titles = [a.title for a in arts]
        self.assertIn("MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)", titles)
        self.assertIn("MCP Connectors (Beta)", titles)
        got = {a.title: a for a in arts}
        # 无年份的 `Apr 18` → 今年（不晚于今天）
        self.assertEqual(got["MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)"].date,
                         "2026-04-18")
        self.assertEqual(got["MCP Connectors (Beta)"].date, "2025-12-01")
        later = crawler_llm_intel.extract_md_changelog(
            self.MD, "https://console.groq.com/docs/changelog.md", today="2027-09-26")
        self.assertEqual(next(a.date for a in later if a.url.endswith("#minimax-m25")), "2026-04-18")
        self.assertTrue(got["MCP Connectors (Beta)"].url.endswith("#mcp-connectors-beta"))
        # 分类前缀（Added/Changed）不得留在标题里
        self.assertTrue(all(not t.startswith(("Added", "Changed")) for t in titles))

    def test_md_duplicate_anchor_distinct_events_report_conflict(self):
        import io
        from contextlib import redirect_stdout
        md = """# Changelog

Sep 21

### Deprecated[Model A](#same)

### Added[Other model](#other)

Aug 10

### Added[Model A](#same)

Dec 1, 2025

### Added[Old model](#old)
"""
        log = io.StringIO()
        with redirect_stdout(log):
            rows = crawler_llm_intel.extract_md_changelog(md, "https://console.groq.com/docs/changelog.md", today="2026-12-23")
        same = [a for a in rows if a.url.endswith("#same")]
        self.assertEqual(len(same), 1)
        self.assertEqual(same[0].date, "2026-09-21")
        self.assertIn("[source-anchor-conflict]", log.getvalue())
        self.assertIn("2026-08-10", log.getvalue())

    def test_md_section_identity_and_fences(self):
        import fulltext as ft
        base = "https://console.groq.com/docs/changelog.md"
        source = """# Changelog

Sep 21

### Deprecated[Model A](#same)

Retired model.

```text
Jan 01, 2020
### Added[Fake](#fake)
```

---

Aug 10

### Added[Model A](#same)

Introduced model.

---

Dec 1, 2025

### Added[Earlier model](#old)

Earlier entry.
"""
        end = ft._groq_console_changelog(source, base + "#same", base, "2026-09-21", "2027-01-01")
        start = ft._groq_console_changelog(source, base + "#same", base, "2026-08-10", "2027-01-01")
        self.assertIn("Retired model", end)
        self.assertIn("### Added[Fake]", end)
        self.assertNotIn("Introduced model", end)
        self.assertEqual(start, "Introduced model.")
        self.assertEqual(ft._groq_console_changelog(source, base + "#fake", base, "2020-01-01"), "")
        self.assertEqual(ft._groq_console_changelog(source, base + "#same", base, ""), "")
        self.assertEqual(ft._groq_console_changelog(source, base + "#same", base, "2026-07-01"), "")
        self.assertEqual(ft._groq_console_changelog(source, base + "#same", "https://groq.com/", "2026-09-21"), "")
        duplicated = source.replace("Retired model.", "Retired model.\n\n### Deprecated[Other](#same)\n\nDuplicate.")
        self.assertEqual(ft._groq_console_changelog(duplicated, base + "#same", base, "2026-09-21"), "")

    def test_archived_official_source_language_does_not_expand_collection(self):
        source = {"vendor_id": "groq", "type": "changelog", "lang": "en",
                  "url": "https://console.groq.com/docs/changelog.md",
                  "archive_lang_urls": ["https://github.com/groq/groq-changelog"]}
        table = crawler_llm_intel.news_source_langs([source])
        for url in ["https://github.com/groq/groq-changelog/commit/abc",
                    "https://github.com/groq/groq-changelog/blob/abc/CHANGELOG.md#added",
                    source["url"]]:
            self.assertEqual(crawler_llm_intel.declared_source_lang(url, table), "en")
        for url in ["https://github.com/another/repo", "https://github.com/groq/other",
                    "https://github.com/groq/groq-changelog-copy"]:
            self.assertEqual(crawler_llm_intel.declared_source_lang(url, table), "")

    def test_too_few_entries_not_trusted(self):
        md = "# Changelog\n\n---\n\nApr 18\n\n### Added[Solo Item](#solo)\n"
        self.assertEqual(crawler_llm_intel.extract_articles_from_page(self._page(md), max_items=100), [])

    def test_html_page_skips_md_branch(self):
        html = "<html><body><h2>2026-01-01</h2></body></html>"
        page = crawler_llm_intel.PageResult(url="https://x.com/blog", stype="blog", ok=True, raw=html)
        arts = crawler_llm_intel.extract_articles_from_page(page)
        self.assertTrue(all(a.url.startswith("http") for a in arts))


class TestDeclaredSourceLanguage(unittest.TestCase):
    """动态源的**语言是声明**，不是事后判断：它决定发什么 Accept-Language、出不出英文镜像。"""

    TABLE = {"openai.com/news": "zh", "groq.com": "en",
             "minimax.io/blog": "en", "minimax.cn/blog": "zh"}

    def test_declared_chinese_source_has_no_chinese_in_original_slot(self):
        """源声明中文 → 原文槽里不许装着中文（那等于给中文文章编了个英文原文）。

        回归的是 21 行：`translator=agent` 的中文稿同时躺在 `.en.md`（原文槽）与
        `.md`，两份内容逐字相同，ledger 还记着 `src_lang=en`。对中文源来说那是
        「原文」，对读者却是同一篇中文被展示两遍。
        """
        repo = ROOT
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        entries = json.loads((repo / "docs/feeds/bodies.json").read_text(encoding="utf-8"))["bodies"]
        f = {k: i for i, k in enumerate(idx["fields"])}
        langs = crawler_llm_intel.news_lang_table(repo / "llm-intel.yaml")
        bad = []
        for row in idx["articles"]:
            v, s, url = row[f["vendor"]], row[f["slug"]], row[f["url"]]
            rec = entries.get(ft.bodies_key(v, url)) or {}
            rel = rec.get("en_path")
            if not rel or not (repo / rel).is_file():
                continue
            body = (ft.read_body_doc(repo / rel)[1] or "").strip()
            if len(body) < 40:
                continue
            # 判据与写入器同一个函数：两条路各设一个中文占比阈值，边界上必然互相打架
            if ft.detect_source_lang(body) != "zh":
                continue
            declared = (langs.get(crawler_llm_intel._lang_match_key(url))
                        or crawler_llm_intel.declared_source_lang(url, langs))
            if declared == "zh":
                bad.append(f"{v}/{s}")
        self.assertEqual(bad, [], "这些行的源声明为中文，原文槽里却装着中文正文：%s" % bad[:8])

    def test_every_shipped_news_source_declares_a_language(self):
        root = ROOT
        data = yaml.safe_load((root / "llm-intel.yaml").read_text(encoding="utf-8"))
        news = [s for s in data["sources"]
                if (s.get("type") or "") in crawler_llm_intel.NEWS_TYPES]
        bad = [s["vendor_id"] for s in news if (s.get("lang") or "") not in ("en", "zh")]
        self.assertEqual(bad, [], "这些动态源没声明 lang：%s" % bad[:6])
        self.assertGreater(len(news), 40, "源清单不该空到认不出语言")

    def test_declaration_beats_title_shape_and_body_state(self):
        """中文源就算标题全是英文、正文也留着英文，也不出英文镜像。"""
        art = crawler_llm_intel.Article(title="GLM-5.3 Flash Now Available",
                                        url="https://openai.com/index/some-post")
        table = {"openai.com/index": "zh", "openai.com/news": "zh"}
        self.assertFalse(crawler_llm_intel._english_eligible(art, {}, "openai", table),
                         "旧判据（标题含 ≥4 拉丁 / en_status=ok）会把这条塞进英文镜像")
        en = crawler_llm_intel.Article(title="New model release",
                                       url="https://console.groq.com/docs/changelog")
        self.assertTrue(crawler_llm_intel._english_eligible(en, {}, "groq",
                                                            {"console.groq.com": "en"}))

    def test_host_level_fallback_only_when_unambiguous(self):
        """同 host 上声明了两种语言时，路径匹配不上就不给语言 —— 宁缺不猜。"""
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://groq.com/blog/post-1", {"groq.com": "en"}), "en")
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://example.com/other", {"example.com/a": "en", "example.com/b": "zh"}), "",
            "同 host 两种语言、路径又匹配不上时不能任选一种")

    def test_mixed_language_vendor_is_legal(self):
        """一家厂商同时有中英文动态源是正常配置，两种语言都要留住。"""
        srcs = [{"vendor_id": "vmix", "type": "blog", "url": "https://vmix.io/blog", "lang": "en"},
                {"vendor_id": "vmix", "type": "updates", "url": "https://vmix.cn/news", "lang": "zh"}]
        table = crawler_llm_intel.news_source_langs(srcs)
        self.assertEqual(table, {"vmix.io/blog": "en", "vmix.cn/news": "zh"},
                         "不许因为『一家只能一种语言』把声明丢掉")
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://vmix.cn/news/release-1", table), "zh")
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://vmix.io/blog/post", table), "en")

    def test_browser_fallback_uses_declared_language(self):
        """浏览器兜底通路也要按源声明发语言头，不许跟 requests 通路各说各话。"""
        seen = {}

        class _Page:
            def set_extra_http_headers(self, headers):
                seen.update(headers)

        bs = crawler_llm_intel.BrowserSession(enabled=False)
        bs._page = _Page()
        bs._ensure = lambda: False        # 不真起浏览器，只验头是否在 goto 前被覆盖
        bs.render("https://openai.com/zh-Hans-CN/news/", lang="zh")
        self.assertEqual(seen, {}, "_ensure 失败时不该碰页面")

        bs._ensure = lambda: True
        bs._render_once = lambda url: ("<html></html>", url, 200)
        bs.render("https://openai.com/zh-Hans-CN/news/", lang="zh")
        self.assertTrue(seen.get("Accept-Language", "").startswith("zh"), seen)
        seen.clear()
        bs.render("https://console.groq.com/docs/changelog", lang="en")
        self.assertTrue(seen.get("Accept-Language", "").startswith("en"),
                        "英文源走浏览器兜底也必须发英文优先头")

    def test_fetch_sends_declared_language(self):
        """抓源时按声明发 Accept-Language：en 源不许拿中文头去抓。"""
        seen = {}

        class _Resp:
            status_code = 200
            url = "https://groq.com/docs"
            text = "<html><body>" + ("English prose here. " * 40) + "</body></html>"
            content = text.encode()
            headers = {"Content-Type": "text/html"}

            def raise_for_status(self):
                pass

        class _Session:
            headers = {}

            def get(self, url, timeout=None, allow_redirects=True, headers=None):
                seen["al"] = (headers or {}).get("Accept-Language", "")
                return _Resp()

        crawler_llm_intel._fetch_with_requests(_Session(), "https://groq.com/docs",
                                               "changelog", (5.0, 5.0), 0, lang="en")
        self.assertTrue(seen["al"].startswith("en"), "en 源必须发 en 优先头：%s" % seen["al"])
        crawler_llm_intel._fetch_with_requests(_Session(), "https://groq.com/docs",
                                               "changelog", (5.0, 5.0), 0, lang="zh")
        self.assertTrue(seen["al"].startswith("zh"), "zh 源发中文头：%s" % seen["al"])
        crawler_llm_intel._fetch_with_requests(_Session(), "https://groq.com/docs",
                                               "changelog", (5.0, 5.0), 0)
        self.assertEqual(seen["al"], "", "没声明就不该覆盖会话默认头")

    def test_locale_cookie_table_and_lookup(self):
        """`locale_cookie` 与 `lang` 同表同键：只有动态源声明的才收，查找按 host+首段。"""
        srcs = [{"vendor_id": "v", "type": "updates", "locale_cookie": "FD_LOCALE=cn",
                 "url": "https://docs.v.cn/docs/release-notes/overview"},
                # 情报页（非 NEWS_TYPES）声明了也不收 —— 它不进动态源的语言通路
                {"vendor_id": "v", "type": "pricing", "locale_cookie": "X=1",
                 "url": "https://docs.v.cn/pricing"},
                # 没 URL / 没声明的都不进表
                {"vendor_id": "v", "type": "blog", "url": "https://v.io/blog"},
                {"vendor_id": "v", "type": "blog", "locale_cookie": "  ",
                 "url": "https://v.io/news"}]
        table = crawler_llm_intel.news_source_locale_cookies(srcs)
        self.assertEqual(table, {"docs.v.cn/docs": "FD_LOCALE=cn"}, table)
        # 条目 URL 与源 URL 首段一致即可命中（锚点、深浅路径都不该影响语言）
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://docs.v.cn/docs/release-notes/overview#%E4%B8%AD%E6%96%87", table),
            "FD_LOCALE=cn")
        # locale cookie 是**站点级**的（一个 cookie 管全站语言），所以同 host 其它路径
        # 也照带 —— 与 `lang` 的「host 上只有一种声明才退到 host 级」同一条规则。
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://docs.v.cn/pricing", table), "FD_LOCALE=cn")
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://other.host/docs", table), "", "别的 host 不该被带上")
        self.assertEqual(crawler_llm_intel.declared_source_cookie("", table), "")

    def test_host_level_cookie_only_when_unambiguous(self):
        """同一个 host 上声明不一致时宁可返回空串，不猜语言。"""
        table = {"a.cn/docs": "FD_LOCALE=cn", "a.cn/blog": "OTHER=1"}
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://a.cn/docs/x", table), "FD_LOCALE=cn")
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://a.cn/other/path", table), "", "host 上有两种声明时不该挑一个")
        single = {"a.cn/docs": "FD_LOCALE=cn"}
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://a.cn/somewhere/else", single), "FD_LOCALE=cn",
            "host 上只有一种声明时可以退到 host 级")

    def test_fetch_sends_declared_locale_cookie(self):
        """requests 通路：声明了就发 Cookie；与 lang 同时声明就两个都发；没声明不许带上。"""
        seen = {}

        class _Resp:
            status_code = 200
            url = "https://docs.sf.cn/docs/release-notes/overview"
            text = "<html><body>" + ("模型上下线与价格调整公告。 " * 40) + "</body></html>"
            content = text.encode()
            headers = {"Content-Type": "text/html"}

            def raise_for_status(self):
                pass

        class _Session:
            headers = {}

            def get(self, url, timeout=None, allow_redirects=True, headers=None):
                seen["cookie"] = (headers or {}).get("Cookie", "")
                seen["al"] = (headers or {}).get("Accept-Language", "")
                return _Resp()

        crawler_llm_intel._fetch_with_requests(
            _Session(), "https://docs.sf.cn/docs/release-notes/overview", "updates",
            (5.0, 5.0), 0, lang="zh", locale_cookie="FD_LOCALE=cn")
        self.assertEqual(seen["cookie"], "FD_LOCALE=cn",
                         "只看 cookie 的站，中文头压不住它：%s" % seen["cookie"])
        self.assertTrue(seen["al"].startswith("zh"), seen["al"])
        crawler_llm_intel._fetch_with_requests(
            _Session(), "https://docs.sf.cn/docs/release-notes/overview", "updates",
            (5.0, 5.0), 0)
        self.assertEqual(seen["cookie"], "", "没声明就不该发 Cookie 头")
        self.assertEqual(seen["al"], "", "没声明就不该覆盖会话默认头")

    def test_browser_fallback_sends_locale_cookie(self):
        """浏览器兜底通路也要带 cookie —— 它自己维护 cookie jar，光发头没用。"""
        added = []

        class _Ctx:
            def add_cookies(self, pairs):
                added.append(pairs)

        class _Page:
            context = _Ctx()

            def set_extra_http_headers(self, headers):
                pass

        bs = crawler_llm_intel.BrowserSession(enabled=False)
        bs._page = _Page()
        bs._ensure = lambda: True
        bs._render_once = lambda url: ("<html></html>", url, 200)
        bs.render("https://docs.sf.cn/docs/release-notes/overview", "zh", "FD_LOCALE=cn")
        self.assertEqual(added, [[{"name": "FD_LOCALE", "value": "cn",
                                   "url": "https://docs.sf.cn/docs/release-notes/overview"}]])
        added.clear()
        bs.render("https://docs.sf.cn/docs/release-notes/overview", "zh")
        self.assertEqual(added, [], "源没声明 cookie 时不该往上下文里塞")

    def test_every_fetch_call_site_carries_locale(self):
        """每个抓取调用点都要把 locale cookie 传下去 —— 漏一个入口，那个入口就照旧按访客语言抓。

        扫描器自己先证形状：按行找调用、向后拼到括号平衡，并数出调用点个数当证人
        （只数到 0 个 = 正则失配，不许当成通过）。
        """
        lines = (ROOT / "crawler_llm_intel.py").read_text(
            encoding="utf-8").splitlines()
        sites = []
        for i, ln in enumerate(lines):
            s = ln.strip()
            if s.startswith("def ") or s.startswith("#"):
                continue
            if "fetch_url(" not in s and "browser.render(" not in s:
                continue
            buf, depth = "", 0
            for cont in lines[i:]:
                buf += cont.strip() + " "
                depth += cont.count("(") - cont.count(")")
                if depth <= 0:
                    break
            sites.append(buf.strip())
        self.assertGreaterEqual(len(sites), 5,
                                f"只扫到 {len(sites)} 个抓取调用点，疑似扫描器失配：{sites}")
        missing = [s for s in sites if "locale_cookie" not in s]
        self.assertEqual(missing, [], "这些调用点没带 locale_cookie：%s" % missing)

    def test_shipped_locale_cookie_reaches_the_fetching_path(self):
        """Each configured cookie must reach its actual source and any derived body fetch.

        News-derived URLs use the host/path lookup table; direct fact sources use
        the per-source declaration. Multiple sources can share a lookup key.
        """
        c = crawler_llm_intel
        data = yaml.safe_load((ROOT / "llm-intel.yaml").read_text(encoding="utf-8"))
        srcs = data.get("sources") or []
        declared = [s for s in srcs if (s.get("locale_cookie") or "").strip()]
        self.assertGreaterEqual(len(declared), 1, "扫描没读到任何声明")
        table = c.news_source_locale_cookies(srcs)
        for src in declared:
            with self.subTest(url=src["url"]):
                cookie = src["locale_cookie"].strip()
                self.assertIn(src["type"], c.NEWS_TYPES | c.INTEL_TYPES | c.CONDITION_TYPES)
                if src["type"] in c.NEWS_TYPES:
                    self.assertEqual(c.declared_source_cookie(src["url"], table), cookie)
                def fake_fetch(session, url, stype, **kwargs):
                    return c.PageResult(url=url, stype=stype, ok=True, text="verified")
                # Exercise direct crawl and the fact-only recheck, including
                # dual-role news source conversion to lifecycle.
                variants = [src] + [item for item in c.fact_sources([src]) if item != src]
                for variant in variants:
                    with mock.patch.object(c, "fetch_url", side_effect=fake_fetch) as fetch, \
                         mock.patch.object(c, "extract_evidence", return_value={"free_tier": ["verified"]}), \
                         mock.patch.object(c, "collect_news_articles"):
                        c.crawl_vendor({"id": src["vendor_id"]}, [variant], mock.Mock(), delay=0)
                    fetch.assert_called_once()
                    self.assertEqual(fetch.call_args.kwargs["locale_cookie"], cookie)
        hit = c.declared_source_cookie(
            "https://docs.siliconflow.cn/docs/release-notes/overview#%E4%BB%B7%E6%A0%BC", table)
        self.assertEqual(hit, "FD_LOCALE=cn", "锚点条目 URL 拿不到 cookie，双份条目会回来")


class TestCardAnchorTitleExtraction(unittest.TestCase):
    """卡片式列表页：`<a>` 把标题与整段描述一起包住时，标题要取**锚内标题元素**。

    Regression: 锚文本被拍平后是「标题 + 整段描述」粘成的长串（解析器在 `<a>` 内不插
    块级分隔）。实测通义更新日志 **100%**、x.ai/news 37%、MiniMax 30% 的条目如此 ——
    那些条目的「标题」是一整段正文，订阅后根本没法扫读。
    """

    CARD_HTML = """
    <html><body>
      <div class="card"><a href="/news/grok-4-6-microsoft-foundry">
        <h3>Microsoft Foundry 上的 Grok 4.6</h3>
        <p>Grok 4.6 现已通过 Microsoft Foundry 提供。</p>
      </a></div>
      <div class="card"><a href="/news/plain-item-without-heading">
        Plain item without any heading element, long enough to pass the length gate
      </a></div>
      <div class="card"><a href="/news/short-heading-item">
        <h3>Grok 4.6</h3>
        <p>这是一段很长的描述文本，用来确认标题元素过短时会退回锚文本而不是把条目丢掉。</p>
      </a></div>
    </body></html>
    """

    def _parse(self):
        return crawler_llm_intel.parse_html(self.CARD_HTML, "https://x.ai/news")

    def _page(self):
        text, title, feeds, links, headings = self._parse()
        return crawler_llm_intel.PageResult(
            url="https://x.ai/news", stype="news", ok=True,
            final_url="https://x.ai/news", links=links, link_headings=headings)

    def test_link_headings_align_with_links(self):
        _t, _ti, _f, links, headings = self._parse()
        self.assertEqual(len(headings), len(links),
                         "link_headings 必须与 links 逐项对齐（按下标取用）")
        by_url = {u: h for (u, _a), h in zip(links, headings)}
        self.assertEqual(by_url["https://x.ai/news/grok-4-6-microsoft-foundry"],
                         "Microsoft Foundry 上的 Grok 4.6")
        self.assertEqual(by_url["https://x.ai/news/plain-item-without-heading"], "",
                         "锚内没有标题元素时该位置必须是空串，而不是 None")

    def test_extraction_prefers_inner_heading(self):
        arts = crawler_llm_intel.extract_articles_from_page(self._page())
        got = {a.url.rsplit("/", 1)[-1]: a.title for a in arts}
        self.assertEqual(
            got.get("grok-4-6-microsoft-foundry"), "Microsoft Foundry 上的 Grok 4.6",
            "卡片条目必须取锚内标题，而不是拍平后的「标题+正文」长串")
        self.assertIn("plain-item-without-heading", got,
                      "锚内没有标题元素的条目仍要能提取出来（退回锚文本）")
        self.assertIn("short-heading-item", got,
                      "标题元素过短时不得把条目丢掉 —— 应退回锚文本，而不是被长度下限滤掉")


    def test_jina_card_uses_quasar_title_not_standfirst(self):
        raw = """
        <a href="/news/omni"><div class="q-item__label text-h5">
          Jina Omni <div>embeddings for four modalities</div></div>
          <div class="q-item__label q-item__label--caption">Different standfirst.</div>
        </a><a href="/news/fallback">A second article without a title element</a>
        """
        base = "https://jina.ai/news/"
        text, _title, _feeds, links, headings = crawler_llm_intel.parse_html(raw, base)
        self.assertEqual(headings, ["Jina Omni embeddings for four modalities", ""])
        page = crawler_llm_intel.PageResult(
            url=base, stype="news", ok=True, raw=raw, text=text,
            links=links, link_headings=headings)
        self.assertEqual(
            [x.title for x in crawler_llm_intel.extract_articles_from_page(page)],
            ["Jina Omni embeddings for four modalities", "A second article without a title element"])
        self.assertEqual(crawler_llm_intel.parse_html(raw, "https://example.com/news/")[4], ["", ""])

    def test_misaligned_headings_are_ignored(self):
        """两个列表长度不一致时**整体忽略**标题列表、退回锚文本。

        宁可少修几条，也不要错位取到别人的标题 —— 错位是静默的，没人会发现。
        """
        page = self._page()
        page.link_headings = []          # 模拟未来有人只改了 links 的赋值处
        arts = crawler_llm_intel.extract_articles_from_page(page)
        got = {a.url.rsplit("/", 1)[-1]: a.title for a in arts}
        self.assertIn("grok-4-6-microsoft-foundry", got, "失配时仍要能提取条目")
        self.assertTrue(
            got["grok-4-6-microsoft-foundry"].startswith("Microsoft Foundry 上的 Grok 4.6"),
            "失配时应退回锚文本（标题+正文粘成一串），而不是崩溃或错位")

    CONTEXT_DATE_HTML = """
    <html><body>
      <div class="card"><time datetime="2026-09-22">Sep 22, 2026</time>
        <h3><a href="/news/dated-item">A dated item with a long enough title</a></h3></div>
      <div class="card"><span class="date">2026.08.01</span>
        <h3><a href="/news/another-dated-item">Another dated item, also long enough</a></h3></div>
      <div class="card"><h3><a href="/news/undated-item">An item with no date anywhere near it</a></h3></div>
    </body></html>
    """

    def test_link_context_dates_from_html_structure(self):
        """日期只存在于 HTML 结构里（`<time datetime>` / 独立日期元素）时也要取到。

        Regression: `x.ai/news` 用 `<time dateTime="2026-09-22">`、poolside 用
        `<time datetime="2026-05-11">`、cohere 用 `<p>Sep 10, 2026</p>` —— 锚文本与
        锚内标题元素里**都没有**日期，只从标题找日期的旧逻辑在这些页面 8 条里
        0 条带日期，条目因此进不了合并流（无日期只进单厂商源，见 write_rss_feeds）。
        """
        _t, _ti, _f, links, headings = crawler_llm_intel.parse_html(
            self.CONTEXT_DATE_HTML, "https://example.com/news")
        page = crawler_llm_intel.PageResult(
            url="https://example.com/news", stype="news", ok=True,
            final_url="https://example.com/news", raw=self.CONTEXT_DATE_HTML,
            links=links, link_headings=headings)
        arts = crawler_llm_intel.extract_articles_from_page(page)
        got = {a.url.rsplit("/", 1)[-1]: a.date for a in arts}
        self.assertEqual(got.get("dated-item"), "2026-09-22", "`<time datetime>` 里的日期要认")
        self.assertEqual(got.get("another-dated-item"), "2026-08-01", "独立日期元素里的日期也要认")
        self.assertEqual(got.get("undated-item"), "", "附近确实没有日期时保持空，不得张冠李戴")

    def test_context_dates_never_borrow_neighbor_or_script_dates(self):
        html = ('<script>const x = "<a href=/news/a>2026-12-03</a>"</script>'
                '<time datetime="2026-12-04"></time>'
                '<a href="/news/undated"><h3>Undated article title</h3></a>'
                '<a href="/news/dated"><h3>Dated article title</h3>'
                '<footer><time datetime="2026-12-22T04:11:34.000Z">2026-12-22</time></footer></a>'
                '<a href="/news/other"><h3>Other dated article title</h3><span>22 DEC, 2026</span></a>'
                '<a href="/news/conflict"><h3>Two conflicting dates</h3>'
                '<time datetime="2026-12-18"></time><time datetime="2026-12-19"></time></a>')
        got = crawler_llm_intel._scoped_link_dates(html, "https://example.com/news")
        self.assertNotIn("https://example.com/news/undated", got)
        self.assertEqual(got["https://example.com/news/dated"], {"2026-12-22"})
        self.assertEqual(got["https://example.com/news/other"], {"2026-12-22"})
        self.assertEqual(got["https://example.com/news/conflict"], {"2026-12-18", "2026-12-19"})
        self.assertEqual(crawler_llm_intel._scoped_link_dates("", "https://example.com"), {})


class TestTableAndAdjacentHeadingExtraction(unittest.TestCase):
    """表格行式 / 「日期 + 相邻标题」式发布记录（腾讯混元、快手、商汤）。

    Regression: 这三家的更新日志此前要么提取 **0 条**、要么只产出「更新时间」
    这种零信息标题 —— 结构 3 要求表格行内有 `<code>` 模型 ID（阿里云百炼那种），
    结构 2 会把表格表头当正文首行，结构 4 要求子标题层级**更深**，三家都不满足。
    """

    TABLE_HTML = """
    <html><body>
      <h3 id="1_发布时间：2026年8月">发布时间：2026年8月</h3>
      <table><tr><th>更新时间</th><th>功能模块</th><th>功能说明</th></tr>
        <tr><td>8月14日</td><td>数据分析</td>
            <td>【新增】数据分析任务完成后可将结果下载至本地，便于进一步处理。</td></tr>
        <tr><td>8月2日</td><td>模型部署</td>
            <td>【新增】新增 GLM-5.2-FP8 模型部署能力，支持预付费与后付费模式。</td></tr>
        <tr><td>8月1日</td><td>开发机</td>
            <td>【新增】开发机支持通过 IP 和 Port 进行 SSH 登录及 SCP 文件传输。</td></tr>
      </table>
    </body></html>
    """

    ADJACENT_HTML = """
    <html><body>
      <h3 id="release-202507">release-202507</h3>
      <p><code>2025.07.23</code></p>
      <h2 id="m1"><strong>【模型更新】发布最新版本日日新-融合模态模型 V6.5</strong></h2>
      <h3 id="release-202506">release-202506</h3>
      <p><code>2025.06.03</code></p>
      <h2 id="m2"><strong>【模型更新】发布最新版本日日新-语音大模型合成</strong></h2>
      <h3 id="release-202504">release-202504</h3>
      <p><code>2025.04.09</code></p>
      <h2 id="m3"><strong>【功能更新】OpenAPI 全面支持通过 API Key 调用</strong></h2>
    </body></html>
    """

    def _extract(self, html, url):
        text, _t, _f, links, lh = crawler_llm_intel.parse_html(html, url)
        page = crawler_llm_intel.PageResult(
            url=url, stype="updates", ok=True, final_url=url, raw=html,
            text=text, links=links, link_headings=lh)
        return crawler_llm_intel.extract_articles_from_page(page)

    def test_table_rows_take_year_from_month_section(self):
        """表格行式：日期只写「8月14日」，年份从月份分节标题取（快手式）。"""
        arts = self._extract(self.TABLE_HTML, "https://www.streamlake.com/document/x")
        self.assertGreaterEqual(len(arts), 3, "表格行要能提取出来")
        self.assertIn("2026-08-14", {a.date for a in arts}, "年份必须从月份分节标题取到")
        self.assertNotIn("更新时间", {a.title for a in arts}, "表格表头不得变成条目")
        self.assertTrue(all(a.date for a in arts), "每一行都要有日期")

    def test_adjacent_heading_after_date(self):
        """「日期 + 其后相邻标题」（商汤式：h2 出现在 h3 分节之后，层级是倒的）。"""
        arts = self._extract(self.ADJACENT_HTML, "https://www.sensecore.cn/help/x")
        self.assertGreaterEqual(len(arts), 3)
        got = {a.date: a.title for a in arts}
        self.assertEqual(got.get("2025-07-23"), "【模型更新】发布最新版本日日新-融合模态模型 V6.5")
        self.assertNotIn("release-202507", {a.title for a in arts},
                         "分节标题（release-YYYYMM）不得变成条目名")

    def test_adjacent_heading_uses_publication_date_after_body_deadline(self):
        """SiliconFlow：上一条正文的生效日不能抢占下一条标题前的发布日期。"""
        html = """
        <div>2026.11.03</div><h3 id="wan">Wan2.2 系列下线，MiniMax-H3 上线</h3>
        <p>请在 2026-11-10 前切换到新模型。</p>
        <div>2026.11.03</div>
        <h3 id="qwen">【模型服务调整】Qwen3-Coder-30B-A3B-Instruct、GLM-4.5V 等模型将下线</h3>
        <p>以下模型将在 2026-11-16 停止服务。</p>
        <div>2026.11.03</div><h3 id="moss">OpenMOSS-Team/MOSS-Image 上线</h3>
        """
        clock = mock.Mock(wraps=datetime)
        clock.now.return_value = datetime(2026, 11, 9, 10)
        with mock.patch.object(crawler_llm_intel, "datetime", clock):
            arts = self._extract(html, "https://docs.example/release-notes")
        self.assertEqual(len(arts), 3)
        self.assertEqual([a.date for a in arts], ["2026-11-03"] * 3)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="siliconflow", brand="SiliconFlow", homepage="", products=[],
            all_news_articles=arts)
        kept = crawler_llm_intel._rss_articles(intel, "2026-11-09")
        self.assertEqual({a.url for a in kept}, {a.url for a in arts},
                         "已发布公告不能被正文里的未来生效日挡在索引之外")

    def test_adjacent_heading_deduplicates_time_attribute_and_label(self):
        """同一 time 的属性和显示文字各有一份日期，只生成一条且保留顺序。"""
        html = "".join(
            f'<time datetime="2025-07-{day:02d}">Jul {day}, 2025</time>'
            f'<h2>Model release number {day}</h2>'
            for day in (23, 22, 21))
        arts = self._extract(html, "https://docs.example/changelog")
        self.assertEqual([a.date for a in arts],
                         ["2025-07-23", "2025-07-22", "2025-07-21"])
        self.assertEqual(len({a.url for a in arts}), 3)


class TestChineseDateFormat(unittest.TestCase):
    """「2026 年 7 月 31 日」这种**单位两侧都有空格**的写法，所有日期解析处都要认。

    Regression: 6 处日期正则里只有 `_PROMO_DATE_PAT` 写成 `\\s*[-/年.]\\s*`，其余写成
    `[-/年.]\\s?`（只容忍单位**后**的空格），于是带前导空格的写法在别处全部漏判 ——
    MiniMax 发布说明的目录锚点（`<a href="#2026-年-7-月-31-日">2026 年 7 月 31 日</a>`）
    因此没被「标题就是日期」的守卫拦住，**每次巡检都往归档里加 8 条日期标题的垃圾**。
    """

    SAMPLES = ("2026 年 7 月 31 日", "2026年7月31日", "2026-07-31", "2026/7/31", "2026.7.31")

    def test_inline_date_re_accepts_spaced_chinese(self):
        for s in self.SAMPLES:
            self.assertTrue(crawler_llm_intel._INLINE_DATE_RE.search(s), f"未识别: {s}")

    def test_normalize_feed_date_accepts_spaced_chinese(self):
        for s in self.SAMPLES:
            self.assertEqual(crawler_llm_intel.normalize_feed_date(s), "2026-07-31",
                             f"未归一化: {s}")

    def test_promo_date_pattern_accepts_spaced_chinese(self):
        """促销到期判定用的是同一套写法，不能只有它一个认。"""
        from datetime import date
        for s in self.SAMPLES:
            self.assertTrue(crawler_llm_intel._promo_fragment_expired(
                f"活动截止 {s}", date(2026, 8, 1)), f"未识别: {s}")
            self.assertFalse(crawler_llm_intel._promo_fragment_expired(
                f"活动截止 {s}", date(2026, 7, 31)), f"提前移除: {s}")

    def _extract(self, anchors):
        rows = "".join(
            f'<a href="https://x.example/docs/release-notes/models#{u}">{t}</a>'
            for t, u in anchors)
        html = f"<html><body>{rows}</body></html>"
        _t, _ti, _f, links, headings = crawler_llm_intel.parse_html(
            html, "https://x.example/docs/release-notes/models")
        page = crawler_llm_intel.PageResult(
            url="https://x.example/docs/release-notes/models", stype="changelog",
            ok=True, final_url="https://x.example/docs/release-notes/models",
            links=links, link_headings=headings)
        return crawler_llm_intel.extract_articles_from_page(page)

    def test_date_only_titles_are_dropped(self):
        """整条标题就是日期的（含只写年月的）不得成为条目。"""
        arts = self._extract([
            ("2026 年 7 月 31 日", "d1"),
            ("2026 年 4 月", "d2"),
            ("2026-07-31", "d3"),
            ("MiniMax H3 正式发布，支持多模态视频生成", "real"),
        ])
        titles = [a.title for a in arts]
        self.assertEqual(len(arts), 1, f"只应留下真实标题，实际: {titles}")
        self.assertIn("MiniMax H3", titles[0])

    def test_date_prefix_is_stripped_and_kept_as_article_date(self):
        """日期粘在标题前面时：日期归到条目上，标题剥干净。"""
        arts = self._extract([("2026 年 7 月 31 日 MiniMax H3 正式发布", "d")])
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0].date, "2026-07-31")
        self.assertNotIn("2026", arts[0].title)


class TestSinglePageAnchorIdentity(unittest.TestCase):
    """单页文档站的条目是「同页不同 `#锚点`」，**fragment 才是它们的身份**。

    Regression: 归档增量合并与合并流去重都用了 `_norm_url`（去掉 fragment）做键，于是同一页的
    N 条折叠成一个键 —— 归档会把历史条目误判成「本次已抓到」而**丢弃**（实测 3 条只重抓到 1 条时
    归档从 3 条掉到 1 条，违反「归档只增不减」），合并流也会把同页条目吃掉（通义 100 条只剩 1 条）。
    `extract_articles_from_page` 与 `collect_news_articles` 早就按 fragment 处理，唯独这两处漏了。
    """

    def test_article_key_keeps_fragment(self):
        self.assertEqual(crawler_llm_intel._article_key("https://x.example/docs#a"),
                         "https://x.example/docs#a")
        self.assertNotEqual(crawler_llm_intel._article_key("https://x.example/docs#a"),
                            crawler_llm_intel._article_key("https://x.example/docs#b"),
                            "同页不同锚点必须是不同的身份键")
        # 仍然做常规规范化：host 小写、去末尾斜线
        self.assertEqual(crawler_llm_intel._article_key("https://X.example/docs/#a"),
                         "https://x.example/docs#a")

    def test_archive_merge_keeps_same_page_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            news_dir = Path(tmp) / "llm-news"
            news_dir.mkdir(parents=True)
            (news_dir / "vendor_a.md").write_text(
                "# t\n\n## 全部文章（共 3 篇，按日期倒序；无日期条目列于最后）\n\n"
                "1. [第一篇](https://x.example/docs#a)（2026-01-03）\n"
                "2. [第二篇](https://x.example/docs#b)（2026-01-02）\n"
                "3. [第三篇](https://x.example/docs#c)（2026-01-01）\n", encoding="utf-8")
            v = crawler_llm_intel.VendorIntel(
                vendor_id="vendor_a", brand="A", homepage="", products=[])
            # 本次只重抓到 1 条（页面改版只剩一条）
            v.all_news_articles = [crawler_llm_intel.Article(
                title="第一篇", url="https://x.example/docs#a", date="2026-01-03")]
            v.news_articles = v.all_news_articles
            _n, total, _c = crawler_llm_intel.write_news_archives(
                news_dir, [v], clean_removed=False)
            self.assertEqual(total, 3,
                             "同页锚点的历史条目被当成「已抓到」丢掉了 —— 归档必须只增不减")

    def test_merged_feed_keeps_same_page_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feeds"
            v = crawler_llm_intel.VendorIntel(
                vendor_id="vendor_b", brand="B", homepage="", products=[])
            v.all_news_articles = [
                crawler_llm_intel.Article(title="第一篇", url="https://y.example/docs#a",
                                          date="2026-01-03"),
                crawler_llm_intel.Article(title="第二篇", url="https://y.example/docs#b",
                                          date="2026-01-02"),
                crawler_llm_intel.Article(title="第三篇", url="https://y.example/docs#c",
                                          date="2026-01-01"),
            ]
            crawler_llm_intel.write_rss_feeds(out, [v])
            merged = (out / "llm-news-all.xml").read_text(encoding="utf-8")
            self.assertEqual(merged.count("<item>"), 3,
                             "合并流把同页不同锚点的条目去重成一条了")


class TestChangelogTitleIsNameOnly(unittest.TestCase):
    """更新日志条目的标题**只取名称**，不把卡片正文拼进来。

    两种结构都构造过 `名称：描述` 的长标题（阿里云百炼 100/100、MiniMax 9/30 的条目如此），
    中位 145 字 —— 订阅列表里根本没法扫读。正文点进链接就能看到，不必塞进标题。
    """

    def test_structure2_card_title_only(self):
        """结构 2：日期 id 的 h2 + Mintlify 卡片（card-title / card-content）。"""
        html = """
        <html><body>
        <h2 id="2026-07-31">2026 年 7 月 31 日</h2>
        <div data-component-part="card">
          <h3 data-component-part="card-title">MiniMax H3</h3>
          <div data-component-part="card-content">新一代开放通用多模态视频模型，面向由文本、图像、
          视频与声音共同构成的多模态上下文，统一理解创作意图。</div>
        </div>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://p.example/docs/release-notes/models", stype="changelog", ok=True,
            final_url="https://p.example/docs/release-notes/models", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0].title, "MiniMax H3", "标题不得拼上卡片正文")
        self.assertEqual(arts[0].date, "2026-07-31")

    def test_structure3_table_id_only(self):
        """结构 3：帮助中心表格行（类型 | 时间 | <code>模型ID</code> | 功能说明）。"""
        rows = "".join(
            f'<tr><td><p>文本生成</p></td><td><p>2026-09-1{i}</p></td>'
            f'<td><p><code>model-{i}</code></p></td>'
            f'<td><p>这是第 {i} 个模型的详细功能说明，长度足够通过校验。</p></td></tr>'
            for i in range(1, 5))
        html = f'<html><body><table><tbody>{rows}</tbody></table></body></html>'
        page = crawler_llm_intel.PageResult(
            url="https://q.example/zh/docs/newly-released-models", stype="updates", ok=True,
            final_url="https://q.example/zh/docs/newly-released-models", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual(len(arts), 4)
        for i, a in enumerate(arts, 1):
            # 只写模型 ID（`qwen3.8-max-0902`）在订阅列表里零信息量 —— 2026-09-22
            # 数据审计实测线上 43 条这样。改为「模型 ID + 说明首句」：既保留可检索的
            # ID，又能看出这是什么模型；但不能把整段说明拼进来（中位 145 字），故取首句。
            self.assertEqual(
                a.title, f"model-{i}：这是第 {i} 个模型的详细功能说明，长度足够通过校验")
            self.assertEqual(a.date, f"2026-09-1{i}")
            self.assertTrue(a.url.endswith(f"#model-{i}"), "URL 仍用模型 ID 做锚点")


class TestNewsIntelFilterRemoved(unittest.TestCase):
    """动态条目**不再做「情报过滤」** —— 用户 2026-10-10 定。

    此前按标题词表剔除客户案例 / 公司新闻 / 营销 / 教程 / 研究论文，只留「看起来像
    模型发布或 API 变更」的条目。那是编辑口味而不是正确性判断，且按措辞判断本来就不稳：
    实测把 Gemini 版本说明 40 条里的 27 条判成非情报，含「Gemini Robotics ER 2 公开预览版」、
    「Antigravity Agent 09-2026」、「文件搜索」这些正是本仓库该收录的东西。

    这里钉的是**新口径**：厂商官方发布的内容一律收录。真正的「不是一篇文章」由别处的
    正确性判据守着（日期当标题、栏目名当标题、通用锚文本、表格表头、已废弃源前缀）。
    """

    def test_filter_is_gone_rather_than_neutered(self):
        """整段移除，而不是留个永远返回 True 的空壳。

        留空壳的话，下一个读代码的人会分不清哪套口径在生效 —— 而这套口径恰恰是
        按措辞猜的，最需要有人能一眼看出它已经不成立了。
        """
        src = (ROOT / "crawler_llm_intel.py").read_text(
            encoding="utf-8")
        for gone in ("def is_intel_news", "NEWS_INTEL_SIGNALS", "NEWS_NOISE_PATTERNS",
                     "NEWS_SIGNAL_STRONG", "news_filtered"):
            self.assertNotIn(gone, src, "%s 应已整段移除" % gone)
        self.assertFalse(hasattr(crawler_llm_intel.VendorIntel, "news_filtered"))

    def test_collect_news_articles_keeps_everything(self):
        """旧判据下会被剔的三类标题，现在必须全部留下，且保持日期倒序。"""
        xml = ('<?xml version="1.0"?><rss version="2.0"><channel>'
               '<item><title>Introducing GPT-5.5</title>'
               '<link>https://x.example/a</link>'
               '<pubDate>Mon, 01 Sep 2026 00:00:00 +0000</pubDate></item>'
               '<item><title>How Cooley is accelerating IPO work with ChatGPT</title>'
               '<link>https://x.example/b</link>'
               '<pubDate>Tue, 02 Sep 2026 00:00:00 +0000</pubDate></item>'
               '<item><title>Fine-tuning a 350M Model for Better Structured Outputs</title>'
               '<link>https://x.example/c</link>'
               '<pubDate>Wed, 03 Sep 2026 00:00:00 +0000</pubDate></item>'
               '</channel></rss>')
        page = crawler_llm_intel.PageResult(
            url="https://x.example/feed.xml", stype="feed", ok=True,
            final_url="https://x.example/feed.xml", raw=xml)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="openai", brand="OpenAI", homepage="", products=[])
        intel.news_pages = [page]
        crawler_llm_intel.collect_news_articles(intel, session=None)
        self.assertEqual([a.title for a in intel.all_news_articles],
                         ["Fine-tuning a 350M Model for Better Structured Outputs",
                          "How Cooley is accelerating IPO work with ChatGPT",
                          "Introducing GPT-5.5"],
                         "客户案例与教程现在都要收录，且保持日期倒序")
        self.assertEqual(len(intel.news_articles), 3,
                         "主文档展示最新 5 篇；这里总共就 3 条")


class TestSyntheticAnchorStaysOutOfArchive(unittest.TestCase):
    """合成锚点（`#d-<日期>-<n>`）不许在归档里冒充文章 —— 但只对 meta 收紧。

    实例：`ai.meta.com/blog` 的卡片区里混着**栏目标签**（Open Source / Research /
    Blog Posts / Computer Vision），抽取器给它们也编了 `#d-…` 锚点。归档侧原本只
    过滤「退役源前缀」，于是这 8 条「文章」长期留在 meta 归档里、每轮抓正文都 0 字，
    攒成 6 条 `fetch_failed`。

    边界同样重要：锚点**是唯一记录**的厂商（xai / anthropic 的模型发布事件、
    minimax / 百炼 / gemini 的整页变更日志）一条都不许丢，所以归档侧用的是比
    `NEWS_CANONICAL_ONLY_VENDORS` 更窄的白名单。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _rebuild(self, arch_text, vendor_id):
        arch_path = self.news_dir / f"{vendor_id}.md"
        arch_path.write_text(arch_text, encoding="utf-8")
        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand="V", homepage="https://a.com",
            products=[], all_news_articles=list(arts))
        with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        return {a.url for a in crawler_llm_intel.parse_archived_articles(arch_path)}

    def test_meta_category_labels_dropped_real_links_kept(self):
        """栏目名锚点清掉，同页的 `/blog/<slug>/` 真文章保留。"""
        urls = self._rebuild(
            "## 全部文章（共 3 篇）\n\n"
            "1. [Open Source](https://ai.meta.com/blog/#d-2026-07-27-2)（2026-07-27）\n"
            "2. [Research](https://ai.meta.com/blog/#d-2026-07-09-5)（2026-07-09）\n"
            "3. [Muse Spark 简介](https://ai.meta.com/blog/introducing-muse-spark-msl/)"
            "（2026-04-08）\n", "meta_llama")
        self.assertEqual(urls, {"https://ai.meta.com/blog/introducing-muse-spark-msl/"},
                         "栏目标签不是文章，真帖子必须留")

    def test_fresh_synthetic_anchor_also_rejected(self):
        """新抓的这一批也要挡 —— 只挡历史行的话，每轮巡检会把栏目名再灌回来。"""
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="meta_llama", brand="V", homepage="https://a.com", products=[],
            all_news_articles=[
                crawler_llm_intel.Article(
                    title="Research", url="https://ai.meta.com/blog#d-2026-07-09-5",
                    date="2026-07-09", source="官方页面文章列表", stype="html"),
                crawler_llm_intel.Article(
                    title="真文章", url="https://ai.meta.com/blog/real-post/",
                    date="2026-07-08", source="官方页面文章列表", stype="html"),
            ])
        with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        text = (self.news_dir / "meta_llama.md").read_text(encoding="utf-8")
        self.assertNotIn("#d-2026-07-09-5", text, "新抓的栏目标签不许落归档")
        self.assertIn("real-post", text)

    def test_anchor_identity_vendors_untouched(self):
        """单页变更日志的锚点就是条目身份：白名单外的厂商一条都不许丢。"""
        urls = self._rebuild(
            "## 全部文章（共 2 篇）\n\n"
            "1. [MiniMax M2 发布](https://platform.minimaxi.com/release-notes#d-2026-05-01-1)"
            "（2026-05-01）\n"
            "2. [MiniMax M2.1 发布](https://platform.minimaxi.com/release-notes#d-2026-06-01-2)"
            "（2026-06-01）\n", "minimax")
        self.assertEqual(len(urls), 2, "锚点身份厂商的条目一条都不能掉")

    def test_predicate_edges(self):
        r = crawler_llm_intel._drops_news_article
        self.assertTrue(r("meta_llama", "https://ai.meta.com/blog/#d-2026-04-06-10"))
        self.assertTrue(r("meta_llama", "https://ai.meta.com/blog#d-2026-04-06-10"),
                        "两种写法（有无斜杠）都要挡")
        self.assertFalse(r("meta_llama", "https://ai.meta.com/blog/brain2qwerty-x/"))
        # 真实页内锚不是合成锚点，照旧保留
        self.assertFalse(r("deepseek", "https://api-docs.deepseek.com/zh-cn/news/news250115"))
        # 退役源前缀这条老判据要一起继承
        self.assertTrue(r("openai", "https://openai.com/form/stargate-infrastructure"))

    def test_archive_side_is_narrower_than_rss(self):
        """归档侧只对 meta 生效：xai/anthropic 的锚点行还承载唯一记录。

        实测代价：把它们一起剔掉，2026-09-01 的 Fable/Mythos 5.1 与 2026-07-31 的
        Grok Voice Think Fast 2.0 三条模型发布事件会从 `model-releases.json` 消失
        （229 → 226）。所以两个判据分开：订阅流全剔，归档只剔 meta。
        """
        r = crawler_llm_intel._drops_news_article
        self.assertTrue(r("meta_llama", "https://ai.meta.com/blog/#d-2026-07-27-2",
                          in_archive=True))
        self.assertFalse(r("xai_grok", "https://x.ai/news#d-2026-07-31-18",
                           in_archive=True), "xai 锚点行是唯一记录，归档要留")
        self.assertFalse(r("anthropic", "https://www.anthropic.com/news#d-2026-09-01-3",
                           in_archive=True), "anthropic 锚点行是唯一记录，归档要留")
        # 但订阅流（in_archive=False）对这些厂商照旧全剔
        self.assertTrue(r("xai_grok", "https://x.ai/news#d-2026-07-31-18"))
        self.assertTrue(r("anthropic", "https://www.anthropic.com/news#d-2026-09-01-3"))


class TestNewsTitleQuality(unittest.TestCase):
    """抓取条目的标题质量 —— 2026-09-22 数据审计发现的问题逐类冻结。

    审计线上 3376 条，其中 228 条「根本不是一篇文章」：digitalocean 100 条标题=日期、
    ppio/aliyun 88 条标题=模型 ID、groq 4 条标题=GitHub PR 号、其余为导航文案。
    这里为每一类修好后的行为加守卫，避免以后静默退化。
    """

    def test_feed_date_meta_title_uses_description(self):
        """RSS 标题是「日期 + 栏目」时（DigitalOcean 发布记录），改用 description 首句。"""
        xml = (
            '<?xml version="1.0"?><rss version="2.0"><channel><item>'
            '<title>17 September 2026 (postgresql, mysql)</title>'
            '<link>https://docs.example/notes/2026/dbaas-advanced-edition-ga/</link>'
            '<pubDate>Thu, 17 Sep 2026 00:00:00 +0000</pubDate>'
            '<description>PostgreSQL Advanced Edition and MySQL Advanced Edition '
            'managed database clusters are now generally available. To create a '
            'cluster, see the docs.</description>'
            '</item></channel></rss>')
        arts = crawler_llm_intel.parse_feed_xml(
            xml, "https://docs.example/release-notes/index.xml")
        self.assertEqual(len(arts), 1)
        self.assertEqual(
            arts[0].title,
            "PostgreSQL Advanced Edition and MySQL Advanced Edition managed "
            "database clusters are now generally available")
        self.assertEqual(arts[0].date, "2026-09-17")

    def test_feed_date_title_without_description_is_dropped(self):
        """拿不到真标题、只剩日期时丢弃 —— 产出纯日期条目等于什么都没说。"""
        xml = ('<?xml version="1.0"?><rss version="2.0"><channel><item>'
               '<title>2026 年 9 月 17 日</title>'
               '<link>https://docs.example/notes/2026/x/</link>'
               '</item></channel></rss>')
        self.assertEqual(
            crawler_llm_intel.parse_feed_xml(xml, "https://docs.example/f.xml"), [])

    def test_commit_feed_title_cleaned(self):
        """GitHub 提交式 feed（Groq 的 changelog 仓库）标题是 commit message。"""
        xml = (
            '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">'
            '<entry><title>Add prompt caching (#14)</title>'
            '<link rel="alternate" href="https://github.com/groq/groq-changelog/commit/aaa"/>'
            '<updated>2025-08-20T00:00:00Z</updated></entry>'
            '<entry><title>chore: GitHub Terraform: Create/Update workflows (#20)</title>'
            '<link rel="alternate" href="https://github.com/groq/groq-changelog/commit/bbb"/>'
            '<updated>2025-08-21T00:00:00Z</updated></entry>'
            '<entry><title>yay first ever groq changelog entry (#1)</title>'
            '<link rel="alternate" href="https://github.com/groq/groq-changelog/commit/ccc"/>'
            '<updated>2025-08-22T00:00:00Z</updated></entry>'
            '</feed>')
        arts = crawler_llm_intel.parse_feed_xml(
            xml, "https://github.com/groq/groq-changelog/commits/main.atom")
        # 去 PR 号、去 conventional 前缀；纯维护性提交丢弃
        self.assertEqual([a.title for a in arts], ["Add prompt caching"])

    def test_model_id_anchor_dropped(self):
        """纯 `vendor/model` 形态的锚点（PPIO 模型清单页）是目录条目，丢弃。"""
        base = "https://p.example/docs/announcement/changelog-llm"
        links = [
            (base + "#qwen/qwen3-14b", "qwen/qwen3-14b"),
            (base + "#kat-coder", "kat-coder"),
            (base + "#a1", "部分多模态模型计划下线：Qwen-Image 等模型将下线"),
        ]
        page = crawler_llm_intel.PageResult(
            url=base, stype="updates", ok=True, final_url=base,
            raw="<html><body>x</body></html>", text="", links=links,
            link_headings=["", "", ""])
        arts = crawler_llm_intel.extract_articles_from_page(page, max_items=10)
        titles = [a.title for a in arts]
        self.assertNotIn("qwen/qwen3-14b", titles, "纯模型 ID 锚点应被丢弃")
        self.assertTrue(any("部分多模态模型计划下线" in t for t in titles), "真公告保留")

    def test_list_item_sub_bullets_dropped(self):
        """结构 5 里，公告的子要点（纯中文短词 + strong 后紧跟分隔符）不是条目。

        PPIO 线上实测：「Playground 支持 Function Call」那条公告之下还有
        「智能交互 ：在对话页面…」「三大优势 ： ⚡ 更强时效性」等 li，
        被当成独立条目后会产出 4 条营销短语。
        """
        html = """
        <html><body>
          <h2 id="2025年7月14日-7月18日">2025年7月14日-7月18日</h2>
          <ul>
            <li><strong>Playground 支持 Function Call</strong> 为了更好地满足用户需求，
                我们在 Playground 中正式推出 Function Call 功能。</li>
            <li><strong>Kimi K2 模型上线</strong> 新增模型。</li>
            <li><strong>计费规则调整</strong> 按量计费说明更新。</li>
            <li><strong>智能交互</strong> ：在对话页面输入与主题相关的问题。</li>
            <li><strong>三大优势</strong> ： ⚡ 更强时效性 - 实时获取最新信息。</li>
            <li><strong>更低幻觉率</strong> - 基于真实数据源，减少错误信息。</li>
          </ul>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://p.example/docs/announcement/changelog-llm", stype="updates",
            ok=True, final_url="https://p.example/docs/announcement/changelog-llm",
            raw=html)
        titles = [a.title for a in crawler_llm_intel.extract_changelog_sections(page)]
        for keep in ("Playground 支持 Function Call", "Kimi K2 模型上线", "计费规则调整"):
            self.assertIn(keep, titles, f"{keep} 是真条目，必须保留")
        for noise in ("智能交互", "三大优势", "更低幻觉率"):
            self.assertNotIn(noise, titles, f"{noise} 是子要点，不是条目")


class TestFeedLimitedPageFull(unittest.TestCase):
    """订阅流默认「收数量、保全文」；页面仍读全量 articles.json 索引。

    具体上限是 `RSS_MERGED_LIMIT` / `RSS_VENDOR_LIMIT`（改数字不必改本类），这里钉三件事：
    默认非零、**真的按默认截了**、范围文案跟着上限走。
    背景：全文单条实测均值 ~12 KB（最长 ~130 KB），200 条 ≈ 3.3 MB 在大陆 ~14 KB/s × 45s
    超时下订不动，所以策略是「保全文、砍数量」而不是「摘要化」（用户明确要全文）。
    体积预算见 `RSS_MERGED_SOFT_CAP` 和 `RSS_SOFT_CAP`：合并流超限时按篇改用摘要，保留全部选中条目。
    想拉更多：`--rss-limit N` / `--rss-vendor-limit N`，或订单厂商源；
    浏览页索引不受 RSS 条数限制，阅读器按需加载 Markdown 全文。
    """

    def _intel(self, n):
        v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
        # 日期按天偏移生成：夹具要能喂任意条数（写死 `2026-01-{i:02d}` 在 n>31 时
        # 造出 2026-01-32 这种假日期，截断谁在前就不可控了）
        base = date(2026, 1, 1)
        v.all_news_articles = [
            crawler_llm_intel.Article(title=f"标题{i}", url=f"https://v.example/news/{i}",
                                      date=(base + timedelta(days=i)).isoformat())
            for i in range(1, n + 1)
        ]
        return v

    def test_default_limits_actually_apply(self):
        """两个默认上限都真的截了；数字跟着常量走，不在这里钉死。

        钉死数字会让「放宽上限」变成一次改测试的仪式。真正要防的是上限被静默设成
        0（=无限）或范围文案与实际值脱钩；体积扛不扛由 `RSS_SOFT_CAP` 那条兜底
        和常量注释里的实测预算负责。
        """
        merged_n = crawler_llm_intel.RSS_MERGED_LIMIT
        vendor_n = crawler_llm_intel.RSS_VENDOR_LIMIT
        self.assertGreater(merged_n, 0, "合并流默认要收数量；放开要显式 merged_limit=0")
        self.assertGreater(vendor_n, 0, "单厂商默认要收数量；放开要显式 vendor_limit=0")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feeds"
            crawler_llm_intel.write_rss_feeds(out, [self._intel(max(merged_n, vendor_n) + 30)])
            merged = (out / "llm-news-all.xml").read_text(encoding="utf-8")
            self.assertEqual(merged.count("<item>"), merged_n, "合并流默认上限应生效")
            self.assertIn("最近 %d 条" % merged_n,
                          crawler_llm_intel.merged_scope_text(merged_n))
            vfeed = out / "llm-news-v.xml"
            self.assertTrue(vfeed.exists(), "单厂商源要出")
            self.assertEqual(vfeed.read_text(encoding="utf-8").count("<item>"), vendor_n,
                             "单厂商默认上限应生效")
            self.assertIn("最近 %d 条" % vendor_n,
                          crawler_llm_intel.vendor_scope_text(vendor_n))

    def test_merged_limit_zero_still_unlimited(self):
        """显式 merged_limit=0 走"不限制"分支（`--rss-limit 0` 逃生阀仍有效）。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feeds"
            crawler_llm_intel.write_rss_feeds(out, [self._intel(60)], merged_limit=0)
            merged = (out / "llm-news-all.xml").read_text(encoding="utf-8")
            self.assertEqual(merged.count("<item>"), 60,
                             "merged_limit=0 时不截；文案改口'收录全部有日期的资讯'")
            self.assertIn("收录全部有日期的资讯",
                          crawler_llm_intel.merged_scope_text(0))

    def test_explicit_limit_still_works(self):
        """显式给上限时仍生效（`--rss-limit` 与全量索引不受影响）。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feeds"
            crawler_llm_intel.write_rss_feeds(out, [self._intel(5)], merged_limit=2)
            merged = (out / "llm-news-all.xml").read_text(encoding="utf-8")
            self.assertEqual(merged.count("<item>"), 2, "显式上限应生效")
            data = json.loads((out / "articles.json").read_text(encoding="utf-8"))
            self.assertEqual(data["count"], 5, "全量索引不受合并流上限约束")
            self.assertEqual(len(data["articles"]), 5)
            self.assertEqual(data["fields"][:4], ["title", "url", "vendor", "date"])
            dates = [r[3] for r in data["articles"]]
            self.assertEqual(dates, sorted(dates, reverse=True), "有日期的应按日期倒序排在前")

    def test_page_reads_the_full_index(self):
        """页面读 articles.json（体积只有合并流一半、标题不截断、带原文标题）。"""
        page = (ROOT / "docs" / "index.html").read_text(
            encoding="utf-8")
        self.assertIn("feeds/articles.json", page,
                      "浏览页要读全量索引（更小、标题完整、带原文标题）")
        self.assertIn("feeds/llm-news-all.xml", page,
                      "合并流仍是订阅地址与索引缺失时的兜底，不能删")


class TestTranslationSkipsIdentifiers(unittest.TestCase):
    """模型 id 这类标识符不该送去翻译。

    Regression: Google 把 `qwen/qwen3-coder-30b-a3b-instruct：—` 译成
    `qwen/qwen3-coder-30b-a3b-指令：—` —— **模型名被改掉**，比不翻更糟。
    已发布产物里没坏，只是因为那次翻译恰好失败（回退原文），属于侥幸。
    """

    SAMPLES = (
        "qwen/qwen3-coder-30b-a3b-instruct：—",
        "qwen/qwen3-next-80b-a3b-instruct：—",
        "gpt-4.1-mini",
        "claude-sonnet-5",
    )

    # 含**型号**（字母紧邻数字）的标题：宁可留英文，也不翻坏品牌名。
    # 实测 `MiniMax H3` → `迷你最大H3`、`qwen3.8-omni-flash` → `qwen3.8-全向闪存`。
    SAMPLES_WITH_MODEL_NUMBER = (
        "MiniMax H3",
        "qwen3.8-omni-flash",
        "Announcing v2 of our platform",
    )

    def test_identifier_like_text_is_returned_unchanged(self):
        for s in self.SAMPLES:
            self.assertEqual(provider_profiles.translate_to_zh(s), s,
                             f"标识符被改写了: {s}")

    def test_titles_with_model_number_are_returned_unchanged(self):
        for s in self.SAMPLES_WITH_MODEL_NUMBER:
            self.assertEqual(provider_profiles.translate_to_zh(s), s,
                             f"含型号的标题被翻译了（品牌名有被改写风险）: {s}")

    # 纯专名短标题：Mistral 线上实测 `Magistral` → 「公路」、`Pixtral Large`
    # → 「像素大号」、`Le Chat` → 「猫」、`Codestral` → 「共纹」。
    SAMPLES_PROPER_NOUN = (
        "Magistral",
        "Pixtral Large",
        "Le Chat",
        "Codestral",
        "Mistral NeMo",
        "Au Large",
    )

    def test_proper_noun_titles_are_returned_unchanged(self):
        for s in self.SAMPLES_PROPER_NOUN:
            self.assertEqual(provider_profiles.translate_to_zh(s), s,
                             f"品牌 / 产品名被汉化了: {s}")

    def test_sentence_like_short_titles_are_not_treated_as_proper_nouns(self):
        """首词是常见英文词说明是句子（`Introducing Mistral`），不能当专名放过。"""
        for s in ("Introducing Mistral", "Large Enough", "New models", "Cheaper, Better"):
            self.assertFalse(provider_profiles._is_proper_noun_title(s), s)

    # `Grok 4.1` 实测被 Google 音译成「格罗克4.1」：型号守卫（字母紧邻数字）
    # 被中间的空格隔开拦不住，需要「品牌 + 版本号」整标题守卫。
    SAMPLES_BRAND_VERSION = (
        "Grok 4.1",
        "Grok 4 Fast",
        "Codestral 25.01",
    )

    def test_brand_version_titles_are_returned_unchanged(self):
        for s in self.SAMPLES_BRAND_VERSION:
            self.assertTrue(provider_profiles._is_brand_version_title(s), s)
            self.assertEqual(provider_profiles.translate_to_zh(s), s,
                             f"品牌+版本号标题被音译风险拦截失败: {s}")
        # 真句子不受该守卫影响（存在小写散文词即照常翻译）
        for s in ("New release 1.2 for everyone", "version 2 is out"):
            self.assertFalse(provider_profiles._is_brand_version_title(s), s)

    def test_body_text_with_model_number_is_translated(self):
        """证据正文不套标题型号守卫：`K8s` / `200K` / `10M` 不能让整句退回英文。

        Regression：Akamai 证据行 "… managed K8s, built for your business." 曾因
        型号守卫命中 `K8` 而整句原样落盘，README 里出现未汉化的英文 CTA。
        """
        samples = (
            "Sign up today and unlock AI compute, storage, and managed K8s, built for your business.",
            "Example: Let's say your RPM = 50 and your TPM = 200K for the free tier.",
            "Don't panic! Every new API key comes with 10M free tokens!",
        )
        saved_cache = dict(provider_profiles._TRANS_CACHE)
        saved_failed = set(provider_profiles._TRANS_FAILED)
        try:
            for s in samples:
                provider_profiles._TRANS_CACHE.pop(s, None)
                provider_profiles._TRANS_FAILED.discard(s)
                with mock.patch.object(provider_profiles, "_gtx_translate",
                                       return_value="已译成中文的证据句。"):
                    self.assertEqual(
                        provider_profiles.translate_to_zh(s, protect_titles=False),
                        "已译成中文的证据句。", s)
                # 标题路径不受影响：守卫仍先于缓存查询，含型号的标题照旧留英文
                self.assertEqual(provider_profiles.translate_to_zh(s), s, s)
        finally:
            provider_profiles._TRANS_CACHE.clear()
            provider_profiles._TRANS_CACHE.update(saved_cache)
            provider_profiles._TRANS_FAILED.clear()
            provider_profiles._TRANS_FAILED.update(saved_failed)

    def test_body_model_tokens_survive_translation(self):
        """正文型号 token 译后原样：`K8s` 不许被 Google 吃掉尾缀变成 `K8`。"""
        cases = (
            ("Sign up today and unlock AI compute, storage, and managed K8s, built for your business.",
             "立即注册并解锁专为您的业务打造的 AI 计算、存储和托管 ZZTOK0ZZ。", "K8s"),
            ("Example: Let's say your RPM = 50 and your TPM = 200K for the free tier.",
             "示例：假设免费套餐的 RPM = 50，TPM = ZZTOK0ZZ。", "200K"),
        )
        saved_cache = dict(provider_profiles._TRANS_CACHE)
        saved_failed = set(provider_profiles._TRANS_FAILED)
        try:
            for src, translated, token in cases:
                provider_profiles._TRANS_CACHE.pop(src, None)
                provider_profiles._TRANS_FAILED.discard(src)
                sent = []

                def fake_gtx(text, timeout=4.0, _sent=sent):
                    _sent.append(text)
                    return translated

                with mock.patch.object(provider_profiles, "_gtx_translate",
                                       side_effect=fake_gtx):
                    out = provider_profiles.translate_to_zh(src, protect_titles=False)
                self.assertIn(token, out, (src, out))
                self.assertNotIn("ZZTOK", out, (src, out))
                self.assertEqual(len(sent), 1)
                self.assertNotIn(token, sent[0], "型号 token 没被占位保护就送进了翻译接口")
        finally:
            provider_profiles._TRANS_CACHE.clear()
            provider_profiles._TRANS_CACHE.update(saved_cache)
            provider_profiles._TRANS_FAILED.clear()
            provider_profiles._TRANS_FAILED.update(saved_failed)

    def test_transliterated_brands_are_restored_in_translations(self):
        r = provider_profiles._restore_brand_names
        self.assertEqual(
            r("介绍克劳德寓言 5.1 和克劳德神话 5.1",
              "Introducing Claude Fable 5.1 and Claude Mythos 5.1"),
            "介绍Claude寓言 5.1 和Claude神话 5.1")
        self.assertEqual(r("PowerPoint 版 格洛克", "PowerPoint 版 Grok"),
                         "PowerPoint 版 Grok")
        # CI 实测音译过的新族：Laguna → 拉古纳（证据行「开始使用拉古纳」）
        self.assertEqual(r("开始使用拉古纳。限时免费使用。",
                           "Start using Laguna. Free to use for a limited time."),
                         "开始使用Laguna。限时免费使用。")
        # Falcon 家族：Google 把 "Falcon-Emirati" 意译成「猎鹰阿联酋」、把 "Falcon"
        # 意译成「猎鹰」——模型名一旦意译就查不到。复合名先整串复原，再兜通用 Falcon。
        self.assertEqual(
            r("猎鹰阿联酋：当LLM学习方言、文化和细微差别时",
              "Falcon-Emirati: When an LLM Learns the Dialect, the Culture, and the Nuance"),
            "Falcon-Emirati：当LLM学习方言、文化和细微差别时")
        self.assertEqual(r("欢迎使用猎鹰 3 系列开源模型",
                           "Welcome to the Falcon 3 Family of Open Models"),
                         "欢迎使用Falcon 3 系列开源模型")
        # Claude 型号名单独被音译/直译（CI 实测的机翻标题）：奥普斯/十四行诗/俳句。
        self.assertEqual(
            r("Claude·奥普斯 (Claude Opus)、十四行诗 (Sonnet) 和俳句 (Haiku)：您应该使用哪一个？",
              "Claude Opus vs Sonnet vs Haiku: Which Should You Use?"),
            "Claude·Opus (Claude Opus)、Sonnet (Sonnet) 和Haiku (Haiku)：您应该使用哪一个？")
        # 复合名「克劳德俳句」必须先整串复原成 Claude Haiku，不能被单词条拆成 Claude俳句
        self.assertEqual(r("欢迎克劳德俳句 4.5", "Welcome Claude Haiku 4.5"),
                         "欢迎Claude Haiku 4.5")
        # 正文路径 strict_case：源里没按原大小写写该型号就不动（十四行诗/俳句本是诗体名）
        self.assertEqual(
            r("用十四行诗与俳句训练的模型", "Models trained on sonnets and haiku",
              strict_case=True),
            "用十四行诗与俳句训练的模型")
        # 原文里没有该英文品牌时不能乱动（官方中文名/巧合词）
        self.assertEqual(r("克劳德是一名常见译名", "没有英文品牌的中文句子"),
                         "克劳德是一名常见译名")
        # 整串就是音译词：保守不动
        self.assertEqual(r("克劳德", "Claude"), "克劳德")

    def test_published_artifacts_have_no_transliterated_brands(self):
        """已发布产物里不允许残留品牌音译/直译（防线装好前的历史数据回归守卫）。

        扫描范围是**标题与摘要**——feed 的 `<content:encoded>` 整段正文不在守卫内：
        正文里"搜索拉取"（索+拉相邻）与人名音译（Solaiman → 索拉曼）都会误命中
        "索拉"，而正文质量走 agent 逐篇翻译 + 抽查，不靠这个字符串守卫。
        """
        root = ROOT
        pat = re.compile(r"克劳德|格罗克|格洛克|共纹|拥抱人脸|拥抱脸部|拥抱脸|抱脸|拥抱面"
                         r"|法学硕士|双子座|稳定扩散|变压器|扩散器|米斯特拉尔|迷你最大"
                         r"|索拉|反重力|变形金刚|活生生|拉古纳|元人工|公共人工智能|猎鹰"
                         r"|贴片时间序列|双子座3|奥普斯"
                         r"|(?:Claude|Anthropic)[\s·：:－-]*(?:十四行诗|俳句)"
                         r"|(?:十四行诗|俳句)\s*[1-9]\d*(?:\.\d+)+", re.I)
        # Sonnet / Haiku 同时是真实诗体；只有品牌或数字版本语境才算误译。
        for text in ("Claude 十四行诗", "俳句 4.5", "Anthropic 俳句"):
            self.assertIsNotNone(pat.search(text), text)
        for text in ("献给另一台机器的十四行诗", "用十四行诗与俳句创作故事"):
            self.assertIsNone(pat.search(text), text)
        # provider_profiles.py 自身是音译对照表（守卫定义），排除
        files = [root / "README.md", root / "llm-news-feeds.md"]
        files += sorted((root / "llm-news").glob("*.md"))
        files += sorted((root / "docs" / "feeds").glob("*.xml"))
        bad = []
        CDATA_OPEN = "<content:encoded>"
        CDATA_CLOSE = "</content:encoded>"
        for f in files:
            if not f.exists():
                continue
            text = f.read_text(encoding="utf-8")
            if f.suffix == ".xml":
                # 剥掉 <content:encoded>...</content:encoded> 段，只扫标题/description
                text = re.sub(re.escape(CDATA_OPEN) + r".*?" + re.escape(CDATA_CLOSE),
                              "", text, flags=re.DOTALL)
            for i, line in enumerate(text.splitlines(), 1):
                if pat.search(line):
                    bad.append(f"{f.name}:{i}: {line[:60]}")
        self.assertEqual(bad, [], "产物里残留了被音译的品牌名:\n" + "\n".join(bad))


class TestDateOnlyTitleIsNotATitle(unittest.TestCase):
    """整条标题就是日期 / 数字的（含**只写年月**的 `2026年9月`）不是标题。

    Regression: 这类标题来自日期分节与目录锚点。判据原先在两处各写一遍且**都漏了
    「只写年月」的形态**，于是 Kimi 平台发布记录抓到的 24 条全是「2026年9月」这种月份名
    —— 看着像动态、实际一条内容都没有。抽成 `_is_date_only_title` 后三处共用。
    """

    def test_recognises_date_only_forms(self):
        for s in ("2026 年 7 月 31 日", "2026年9月", "2026-07-31", "2026 年 4 月", "2026"):
            self.assertTrue(crawler_llm_intel._is_date_only_title(s), s)

    def test_real_titles_are_not_dates(self):
        for s in ("GLM-5.3 新一代旗舰模型上线", "MiniMax H3", "2026 年发布计划：模型上下线", ""):
            self.assertFalse(crawler_llm_intel._is_date_only_title(s), s)

    def test_update_container_uses_next_line_when_first_line_is_a_month(self):
        """Kimi 式 update-container：第一行是月份，真标题在下一行。"""
        html = """
        <html><body>
          <div class="x update-container" id="2026年9月">
            <p>2026年9月</p>
            <p>🤖 Kimi 托管智能体（Hosted Agents）Beta 上线</p>
            <p>在模型推理 API 之上，我们封装了 Kimi Durable Harness。</p>
          </div>
          <div class="x update-container" id="2026年8月">
            <p>2026年8月</p>
            <p>kimi-k2.5 与 moonshot-v1 全系列模型上线</p>
          </div>
          <div class="x update-container" id="2026年7月">
            <p>2026年7月</p>
            <p>Kimi K3 上线开放平台 API</p>
          </div>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://k.example/docs/changelog", stype="changelog", ok=True,
            final_url="https://k.example/docs/changelog", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual(len(arts), 3)
        titles = [a.title for a in arts]
        self.assertNotIn("2026年9月", titles, "月份名不得当标题")
        self.assertTrue(any("Kimi 托管智能体" in t for t in titles), titles)
        self.assertEqual([a.date for a in arts], ["", "", ""])


    def test_date_section_with_child_headings(self):
        """结构 4：日期分节 + 更深的子标题条目（分节标题本身不是条目）。"""
        html = """
        <html><body>
          <h2 id="2026年9月">2026年9月</h2>
          <h3 id="a">条目 A：新模型上线</h3><p>说明一</p>
          <h3 id="b">条目 B：计费调整</h3><p>说明二</p>
          <h3 id="c">条目 C：SDK 更新</h3><p>说明三</p>
          <h2 id="2026年8月">2026年8月</h2>
          <h3 id="d">条目 D：更早的一条</h3><p>说明四</p>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://s.example/docs/changelog", stype="changelog", ok=True,
            final_url="https://s.example/docs/changelog", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual([a.title for a in arts],
                         ["条目 A：新模型上线", "条目 B：计费调整", "条目 C：SDK 更新",
                          "条目 D：更早的一条"])
        self.assertEqual([a.date for a in arts],
                         ["", "", "", ""])


    def test_date_section_with_list_items(self):
        """结构 5：日期分节 + 列表项条目（PPIO 发版记录：`li` 的首个 `<strong>` 才是标题）。

        只取分节标题旁的栏目名（「模型调整 🔧」）等于把内容丢了。
        """
        html = """
        <html><body>
          <h2 id="2026年9月1日-9月4日">2026年9月1日-9月4日</h2>
          <span><strong>模型调整</strong> 🔧</span>
          <ul>
            <li><span><strong>部分多模态模型计划下线</strong></span>
                <span>Qwen-Image、Wan 2.5 等将于 2026 年 9 月 30 日下线。</span></li>
            <li><span><strong>新模型上架</strong></span><span>新增若干模型。</span></li>
          </ul>
          <h2 id="2026年8月25日-8月29日">2026年8月25日-8月29日</h2>
          <span><strong>功能优化</strong> 🔧</span>
          <ul>
            <li><span><strong>控制台改版</strong></span><span>说明。</span></li>
          </ul>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://p.example/docs/announcement/changelog", stype="updates", ok=True,
            final_url="https://p.example/docs/announcement/changelog", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual([a.title for a in arts],
                         ["部分多模态模型计划下线", "新模型上架", "控制台改版"])
        self.assertEqual([a.date for a in arts], ["2026-09-01", "2026-09-01", "2026-08-25"])
        self.assertNotIn("模型调整", [a.title for a in arts], "栏目名不得当标题")
        self.assertEqual(len({a.url for a in arts}), 3, "每个 li 要有各自稳定的 URL")


class TestChangelogDateIdFormats(unittest.TestCase):
    """日期标题的 id 有 `YYYY-MM-DD` 与 `MM-DD-YYYY` 两种写法，都要认。

    Regression: 只认前者时，Mintlify 系文档站（如 Gemini API changelog 的
    `id="09-17-2026"`）解析不出日期 → 结构 2 的 `if not norm_date: continue` 把
    **整页 113 条全部丢弃**，看起来像「这页没有内容 / 是 JS 渲染」，其实是日期格式没认。
    """

    def _extract(self, heading_id, title):
        html = (f'<html><body><h2 id="{heading_id}">{title}</h2>'
                f'<ul><li><p>这是这一条变更的说明，长度足够通过校验。</p></li></ul>'
                f'</body></html>')
        page = crawler_llm_intel.PageResult(
            url="https://x.example/docs/changelog", stype="changelog", ok=True,
            final_url="https://x.example/docs/changelog", raw=html)
        return crawler_llm_intel.extract_changelog_sections(page)

    def test_year_first_id(self):
        arts = self._extract("2026-09-17", "2026-09-17")
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0].date, "2026-09-17")

    def test_month_first_id(self):
        """Gemini API changelog 的形态：id="09-17-2026"。"""
        arts = self._extract("09-17-2026", "September 17, 2026")
        self.assertEqual(len(arts), 1, "MM-DD-YYYY 的 id 不得被整条丢弃")
        self.assertEqual(arts[0].date, "2026-09-17")

    def test_month_first_id_rejects_impossible_dates(self):
        """月份/日做范围校验：`model-25-99-2026` 这种不该被当日期。"""
        arts = self._extract("25-99-2026", "not a date")
        self.assertEqual(arts, [])


class TestDateIntegrity(unittest.TestCase):
    """日期正确性：归档按 URL 增量合并、不会自我纠正，错误日期一旦写入就永久留存。

    真实案例：cohere 一篇 2026-07-10 的文章，博客卡片上印的是 "Dec 10, 2026"，
    于是它被当成未来日期、长期钉在归档与 README 第一条，并被 RSS 排除。
    """

    def setUp(self):
        self._quiet = contextlib.redirect_stderr(io.StringIO())
        self._quiet.__enter__()

    def tearDown(self):
        self._quiet.__exit__(None, None, None)

    def test_drop_future_date(self):
        self.assertEqual(crawler_llm_intel._drop_future_date("2099-12-10"), "")
        self.assertEqual(crawler_llm_intel._drop_future_date(""), "")
        today = date.today().strftime("%Y-%m-%d")
        self.assertEqual(crawler_llm_intel._drop_future_date(today), today,
                         "今天不算未来日期")
        self.assertEqual(crawler_llm_intel._drop_future_date("2020-01-01"), "2020-01-01")

    def test_archive_read_drops_future_date(self):
        """老归档里的未来日期必须在读取时就地丢弃，否则会被合并逻辑一路带下去。"""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "vendor_a.md"
            p.write_text("1. [未来日期文章](https://a.com/f)（2099-12-10）\n"
                         "2. [正常文章](https://a.com/n)（2026-01-01）\n", encoding="utf-8")
            arts = crawler_llm_intel.parse_archived_articles(p)
            self.assertEqual(arts[0].date, "")
            self.assertEqual(arts[1].date, "2026-01-01")

    def test_page_extraction_backfills_date_from_duplicate_card(self):
        """同一 URL 在一页里出现两次时，用后来卡片上的日期补全先出现的那条。

        Regression: 只按 URL 去重会让先出现的首屏 hero 卡片（无日期）胜出，
        把下方列表卡片上本可拿到的日期丢掉 —— 实测 cohere 博客页有 2 条因此退化成无日期。
        """
        page = crawler_llm_intel.PageResult(
            url="https://a.com/blog", stype="blog", ok=True,
            links=[
                ("https://a.com/blog/hero-post", "Hero post title here"),
                ("https://a.com/blog/hero-post",
                 "Hero post title here Sep 13, 2026 15 min read"),
            ])
        arts = crawler_llm_intel.extract_articles_from_page(page, max_items=10)
        self.assertEqual(len(arts), 1, "同一 URL 只保留一条")
        self.assertEqual(arts[0].title, "Hero post title here", "标题保留先出现的（更干净）")
        self.assertEqual(arts[0].date, "2026-09-13", "日期必须从后来的卡片补上")

    def test_archive_merge_keeps_existing_date(self):
        """本次抓取没拿到日期时，必须沿用归档里已有的日期，不能把它抹掉。"""
        with tempfile.TemporaryDirectory() as d:
            news_dir = Path(d) / "llm-news"
            news_dir.mkdir(parents=True)
            arch = news_dir / "vendor_a.md"
            arch.write_text("1. [老文章](https://a.com/x)（2026-05-01）\n", encoding="utf-8")
            intel = crawler_llm_intel.VendorIntel(
                vendor_id="vendor_a", brand="Vendor A", homepage="", products=[])
            intel.all_news_articles = [crawler_llm_intel.Article(
                title="老文章", url="https://a.com/x")]  # 本次页面没给出日期
            crawler_llm_intel.write_news_archives(news_dir, [intel], clean_removed=False)
            self.assertIn("（2026-05-01）", arch.read_text(encoding="utf-8"),
                          "本次无日期时不得抹掉归档里已有的日期")


class TestArchivePollutionGuards(unittest.TestCase):
    """归档污染三源的守卫：非法日期、结构 4 日期渗漏、索引原文列丢失。

    归档按 URL 增量合并、不会自我纠正 —— 这三类污染一旦写入就永久留存。
    """

    def setUp(self):
        self._quiet = contextlib.redirect_stderr(io.StringIO())
        self._quiet.__enter__()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.feeds_dir = Path(self.temp_dir.name) / "feeds"

    def tearDown(self):
        self.temp_dir.cleanup()
        self._quiet.__exit__(None, None, None)

    def test_illegal_dates_dropped(self):
        """`2025-13-01` 这类日历上不存在的日期：字符串比较防不住（它 < 今天），
        必须按日历校验后丢弃，否则永不自纠。"""
        self.assertEqual(crawler_llm_intel._drop_future_date("2025-13-01"), "")
        self.assertEqual(crawler_llm_intel._drop_future_date("2026-02-30"), "")
        self.assertEqual(crawler_llm_intel._drop_future_date("2026-00-10"), "")
        self.assertEqual(crawler_llm_intel._drop_future_date("2026-09-17"), "2026-09-17")

    def test_normalize_feed_date_rejects_illegal(self):
        self.assertEqual(crawler_llm_intel.normalize_feed_date("2026年13月1日"), "")
        self.assertEqual(crawler_llm_intel.normalize_feed_date("Feb 30, 2026"), "")
        self.assertEqual(crawler_llm_intel.normalize_feed_date("2026-02-28"), "2026-02-28")

    def test_tz_tomorrow_allowed_far_future_dropped(self):
        """东九区源站凌晨发布而管线跑在 UTC 时，源日期是「本地明天」：放行一天。"""
        tomorrow = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")
        day_after = (date.today() + timedelta(days=2)).strftime("%Y-%m-%d")
        self.assertEqual(crawler_llm_intel._drop_future_date(tomorrow), tomorrow,
                         "时区偏差最多 26h，明天必须放行")
        self.assertEqual(crawler_llm_intel._drop_future_date(day_after), "")

    def test_structure4_date_does_not_seep_into_undated_section(self):
        """结构 4：日期分节结束后，后面**无日期分节**的子标题不得继承上一个日期。

        Regression: 原判据把「与分节同级的非日期标题」只是跳过、不清 sec_date，
        于是日期渗进后续无日期分节，抓出「2026-09-01｜产品概览子条目」这类
        日期与内容错配的归档条目。
        """
        html = """
        <html><body>
          <h2 id="2026年9月">2026年9月</h2>
          <h3 id="a">条目 A：新模型上线</h3><p>说明一</p>
          <h3 id="b">条目 B：计费调整</h3><p>说明二</p>
          <h3 id="c">条目 C：SDK 更新</h3><p>说明三</p>
          <h2 id="overview">产品概览</h2>
          <h3 id="d">概览子页 D</h3><p>不是动态</p>
          <h3 id="e">概览子页 E</h3><p>不是动态</p>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://s.example/docs/changelog", stype="changelog", ok=True,
            final_url="https://s.example/docs/changelog", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual([a.title for a in arts],
                         ["条目 A：新模型上线", "条目 B：计费调整", "条目 C：SDK 更新"],
                         "无日期分节下的子标题不得带着上一分节的日期混进归档")
        self.assertTrue(all(a.date == "" for a in arts))

    def test_index_orig_recovers_from_previous_for_archive_titles(self):
        """纯归档来源的文章（内存里标题已是汉化归档标题，orig == t）：
        写全量索引时必须回退上一版索引的英文原文。

        Regression: 原回退条件是 `orig != t and 无英文` —— 纯归档文章恰恰
        orig == t，永远进不了回退分支；一旦某轮实抓丢了原文列（实测 2769 条
        为空），后续所有轮次都拿不回来。
        """
        self.feeds_dir.mkdir(parents=True)
        (self.feeds_dir / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 1,
            "articles": [["甲文章标题", "https://a.com/1", "vendor_a",
                          "2026-09-01", "Original English Headline"]],
        }, ensure_ascii=False), encoding="utf-8")
        art = crawler_llm_intel.Article(
            title="甲文章标题", url="https://a.com/1", date="2026-09-01")
        art.zh_title = "甲文章标题"  # 归档合并后 title 已被冻结成中文
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[art])
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                side_effect=AssertionError("zh_title 已给出时不应再翻译")):
            crawler_llm_intel.write_rss_feeds(self.feeds_dir, [intel],
                                              clean_removed=False)
        data = json.loads((self.feeds_dir / "articles.json").read_text(encoding="utf-8"))
        self.assertEqual(data["articles"][0][4], "Original English Headline",
                         "上一版索引里的英文原文必须回填，不得静默置空")

    def test_index_orig_not_invented_when_previous_empty(self):
        """上一版索引也没有原文时保持为空，不得把中文标题自己填进原文列。"""
        self.feeds_dir.mkdir(parents=True)
        art = crawler_llm_intel.Article(
            title="甲文章标题", url="https://a.com/1", date="2026-09-01")
        art.zh_title = "甲文章标题"
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[art])
        crawler_llm_intel.write_rss_feeds(self.feeds_dir, [intel],
                                          clean_removed=False)
        data = json.loads((self.feeds_dir / "articles.json").read_text(encoding="utf-8"))
        self.assertEqual(data["articles"][0][4], "")


class TestArchiveDedup(unittest.TestCase):
    """归档合并折叠「同一篇文章的两个入口」，但真同名文章必须保住。"""

    A = crawler_llm_intel.Article
    ANCHOR = "https://blog.example/post-x"
    DIRECT = "https://blog.example/posts/grok-4-7"

    def test_anchor_card_collapses_into_direct_link(self):
        anchor = self.A(title="Introducing Grok 4.7", zh_title="介绍 Grok 4.7",
                        url=self.ANCHOR + "#d-2026-09-21-0", date="2026-09-21")
        direct = self.A(title="Introducing Grok 4.7",
                        url=self.DIRECT, date="2026-09-21")
        out = crawler_llm_intel._dedup_same_title([anchor, direct])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].url, self.DIRECT, "保留的必须是详情页直链")

    def test_rss_english_and_archive_chinese_group_together(self):
        """一条带 zh_title（title 英文）、一条只有中文标题：按显示标题归组。"""
        rss = self.A(title="Claude in Chrome is generally available",
                     zh_title="Claude in Chrome 正式全面可用",
                     url="https://blog.example#d-1", date="2026-09-15")
        arch = self.A(title="Claude in Chrome 正式全面可用",
                      url="https://blog.example/chrome-ga", date="2026-08-26")
        out = crawler_llm_intel._dedup_same_title([rss, arch])
        self.assertEqual(len(out), 1, "锚点卡与直链是同一篇的两个入口")

    def test_same_title_same_date_duplicates_collapse(self):
        a = self.A(title="版本更新", url="https://docs.example/changelog#v1", date="2026-09-25")
        b = self.A(title="版本更新", url="https://docs.example/changelog#v1-1", date="2026-09-25")
        self.assertEqual(len(crawler_llm_intel._dedup_same_title([a, b])), 1)

    def test_distinct_same_title_articles_are_kept(self):
        """openai 实测：2016/2017 三篇都叫「团队近况」，都是直链不同日期 → 全保。"""
        arts = [self.A(title="Team update", url=f"https://openai.example/index/u{i}",
                       date=f"201{i}-0{4-i}-10") for i in (7, 6, 5)]
        self.assertEqual(len(crawler_llm_intel._dedup_same_title(arts)), 3)

    def test_order_after_dedup_follows_input(self):
        arts = [self.A(title="B", url="https://x/b", date="2026-09-02"),
                self.A(title="A", url="https://x/a#card", date="2026-09-01"),
                self.A(title="A", url="https://x/a/page", date="2026-08-01")]
        out = crawler_llm_intel._dedup_same_title(arts)
        self.assertEqual([a.url for a in out], ["https://x/b", "https://x/a/page"],
                         "折叠不能打乱日期倒序")


class TestEveryArchiveLineParses(unittest.TestCase):
    """归档里每条文章行都必须能被解析器读回来：读不回 = 这篇文章从所有产物里消失。

    为什么已有对账闸挡不住：`TestIndexCoverageIndependent` 的缺失清单是**从解析结果出发**
    数行的，一行只要解析器读不出，它就从来没进过 `rows`，那条闸只会看见「归档少了一条」，
    而不是「归档里有一条没人能读」。批量润色标题的脚本如果在 `<!--orig:…-->` 之后再粘一段
    裸文本，行的开头形态完全正常，文章却整篇掉出索引与 feed，按解析对账的守卫一片绿。
    """

    _LINE = re.compile(r"^\d+\.\s+\[.+?\]\((https?://[^)#]+)\)")

    def _unparsable(self, repo):
        bad = []
        for arch in sorted((repo / "llm-news").glob("*.md")):
            parsed = {crawler_llm_intel._article_key(a.url or "")
                      for a in crawler_llm_intel.parse_archived_articles(arch)}
            for i, line in enumerate(arch.read_text(encoding="utf-8").splitlines(), 1):
                s = line.strip()
                m = self._LINE.match(s)
                if not m:
                    continue
                # 行的身份可以是可见链接，也可以是 `<!--url:…-->` 注释里的那条
                keys = [crawler_llm_intel._article_key(m.group(1))]
                ident = re.search(r"<!--\s*url:(.*?)\s*-->", s)
                if ident:
                    keys.append(crawler_llm_intel._article_key(ident.group(1).strip()))
                if not any(k in parsed for k in keys):
                    bad.append(f"{arch.name}:{i}: {s[:70]}")
        return bad

    def test_real_archives_are_fully_readable(self):
        repo = ROOT
        bad = self._unparsable(repo)
        self.assertEqual(bad, [], "归档存在解析器读不回的行:\n" + "\n".join(bad[:15]))
        # 形状证人：扫描范围必须真的覆盖到产物规模，否则「零命中」只是没数过
        lines = sum(1 for f in (repo / "llm-news").glob("*.md")
                    for l in f.read_text(encoding="utf-8").splitlines()
                    if self._LINE.match(l.strip()))
        self.assertGreater(lines, 3000, f"归档行扫描数量异常（{lines}），形状证人失败")

    def test_guard_fires_on_a_line_the_parser_cannot_read(self):
        repo = ROOT
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            victim = None
            for f in sorted((repo / "llm-news").glob("*.md")):
                lines = f.read_text(encoding="utf-8").splitlines()
                hit = next((i for i, l in enumerate(lines)
                            if self._LINE.match(l.strip())
                            and l.strip().endswith("-->")), None)
                if hit is None:
                    continue
                lines[hit] = lines[hit] + "一段解析器读不到的裸文本"
                (root / "llm-news" / f.name).write_text("\n".join(lines) + "\n", encoding="utf-8")
                victim = f"{f.name}:{hit + 1}"
                break
            self.assertIsNotNone(victim, "夹具没造出被污染的行，证人无从开枪")
            bad = self._unparsable(root)
        self.assertTrue(any(b.startswith(victim) for b in bad),
                        f"故意写坏一条归档行后守卫必须点名它（{victim}），实际: {bad[:3]}")



class TestRepolishFrozenTitles(unittest.TestCase):
    """`--repolish-titles`：只把仍是机翻的冻结标题换成 LLM 稿，其余字节不动。

    背景：标题润色只在「首次收录当天」跑一次，结果进归档即冻结；那天通道不可用，
    机翻标题就一直挂着（2026-12 实测近期 26 条里 22 条是机翻，其中 4 条有硬错）。
    归档是脚本产物，不手改 —— 所以这条维护入口必须自己守住「只动标题、可重入」。
    """

    ARCHIVE = """## 全部文章（共 4 篇）

1. [让客服人员在等待工具时继续工作](https://a.com/async)（2026-12-09） <!--orig:Keep agents working while they wait for tools-->
2. [已经是润色稿的标题](https://a.com/polished)（2026-12-08） <!--orig:Headline the model already polished-->
3. [FP8 and Dedicated Inference Endpoints: Providers and Pricing (2026)](https://a.com/fp8)（2026-12-07）
4. [十月的老条目](https://a.com/old)（2026-10-01） <!--orig:Old headline from October-->
"""

    MACHINE = {
        "Keep agents working while they wait for tools": "让客服人员在等待工具时继续工作",
        "Old headline from October": "十月的老条目",
    }

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "llm-news").mkdir(parents=True)
        (self.root / "docs/feeds").mkdir(parents=True)
        self.arch = self.root / "llm-news" / "vendor_a.md"
        self.arch.write_text(self.ARCHIVE, encoding="utf-8")
        self.ledger = self.root / "docs/feeds/bodies.json"
        ft.save_bodies(self.ledger, {
            ft.bodies_key("vendor_a", "https://a.com/async"): {
                "slug": "aa", "title": "让客服人员在等待工具时继续工作"},
            ft.bodies_key("vendor_a", "https://a.com/polished"): {
                "slug": "bb", "title": "已经是润色稿的标题"},
        })

    def _translate(self, en):
        # 归档里那两条与「重跑一次机翻」逐字相同 → 判成机翻；其余返回不同文案。
        return self.MACHINE.get(en, "机翻换个说法：" + en)

    def _polish(self, brand, titles):
        self.assertEqual(brand, "vendor_a")
        return {
            "Keep agents working while they wait for tools":
                "让 Agent 在等待工具时保持工作",
            "FP8 and Dedicated Inference Endpoints: Providers and Pricing (2026)":
                "FP8 与专用推理端点：提供商与定价（2026）",
        }

    def test_title_and_ledger_recover_together(self):
        import state_transaction as tx
        publish = tx.atomic_write_bytes

        def fail_ledger(path, data):
            if path == self.ledger:
                raise PermissionError
            publish(path, data)

        with mock.patch.object(tx, "atomic_write_bytes", fail_ledger), self.assertRaises(PermissionError):
            crawler_llm_intel.repolish_archived_titles(
                self.root, today="2026-12-12", translate=self._translate, polish=self._polish)
        tx.recover(self.root)
        title = ft.load_bodies(self.ledger)[ft.bodies_key("vendor_a", "https://a.com/async")]["title"]
        self.assertEqual(title, "让 Agent 在等待工具时保持工作")
        self.assertIn(title, self.arch.read_text(encoding="utf-8"))
        tx.check_clean(self.root)

    def test_archive_cleanup_waits_for_success(self):
        c = crawler_llm_intel
        other = c.VendorIntel("other", "Other", "", [])
        with mock.patch.object(c, "_read_archive_text", side_effect=PermissionError), \
                self.assertRaises(PermissionError):
            c.write_news_archives(self.arch.parent, [other], clean_removed=True)
        self.assertTrue(self.arch.exists())

    def test_rewrites_machine_rows_and_syncs_ledger(self):
        stats = crawler_llm_intel.repolish_archived_titles(
            self.root, today="2026-12-12", translate=self._translate, polish=self._polish)
        text = self.arch.read_text(encoding="utf-8")
        self.assertIn("[让 Agent 在等待工具时保持工作](https://a.com/async)（2026-12-09）", text)
        self.assertIn("<!--orig:Keep agents working while they wait for tools-->", text,
                      "原题注释必须逐字保全")
        self.assertIn("[已经是润色稿的标题](https://a.com/polished)", text,
                      "非机翻的行一个字都不能动")
        self.assertIn("[十月的老条目](https://a.com/old)（2026-10-01）", text,
                      "窗口外的行不动")
        self.assertIn(
            "[FP8 与专用推理端点：提供商与定价（2026）](https://a.com/fp8)"
            "（2026-12-07） <!--orig:FP8 and Dedicated Inference Endpoints: Providers and Pricing (2026)-->",
            text, "英文残留（当天润色没落地）也是候选；重写时把原来的英文标题记进注释")
        self.assertEqual(stats["rewritten"], 2)
        bodies = ft.load_bodies(self.ledger)
        self.assertEqual(
            bodies[ft.bodies_key("vendor_a", "https://a.com/async")]["title"],
            "让 Agent 在等待工具时保持工作")
        self.assertEqual(
            bodies[ft.bodies_key("vendor_a", "https://a.com/polished")]["title"],
            "已经是润色稿的标题", "没被重写的行不动台账")

    def test_second_run_changes_nothing(self):
        crawler_llm_intel.repolish_archived_titles(
            self.root, today="2026-12-12", translate=self._translate, polish=self._polish)
        before = self.arch.read_bytes()
        stats = crawler_llm_intel.repolish_archived_titles(
            self.root, today="2026-12-12", translate=self._translate, polish=self._polish)
        self.assertEqual(self.arch.read_bytes(), before)
        self.assertEqual(stats["rewritten"], 0, "已润色的行不再是候选（幂等）")

    def test_dry_run_writes_nothing(self):
        before_arch, before_ledger = self.arch.read_bytes(), self.ledger.read_bytes()
        stats = crawler_llm_intel.repolish_archived_titles(
            self.root, today="2026-12-12", dry_run=True,
            translate=self._translate, polish=self._polish)
        self.assertEqual(stats["rewritten"], 2)
        self.assertEqual(self.arch.read_bytes(), before_arch)
        self.assertEqual(self.ledger.read_bytes(), before_ledger)

    def test_only_limits_vendors(self):
        other = self.root / "llm-news" / "vendor_b.md"
        other.write_text(
            "1. [别的厂商](https://b.com/x)（2026-12-09） <!--orig:Other vendor headline-->\n",
            encoding="utf-8")
        before = other.read_bytes()
        crawler_llm_intel.repolish_archived_titles(
            self.root, vendors=("vendor_a",), today="2026-12-12",
            translate=self._translate, polish=self._polish)
        self.assertEqual(other.read_bytes(), before, "--only 之外的厂商不得被改写")

    def test_intentional_english_rows_are_not_candidates(self):
        self.arch.write_text(
            "1. [Grok Imagine API](https://a.com/grok)（2026-12-09） <!--orig:Grok Imagine API-->\n",
            encoding="utf-8")
        seen = []
        stats = crawler_llm_intel.repolish_archived_titles(
            self.root, today="2026-12-12", translate=self._translate,
            polish=lambda brand, titles: seen.append(list(titles)) or {})
        self.assertEqual(stats["candidates"], 0,
                         "可见标题与 <!--orig:--> 同名 = 有意留英文，不得重翻")
        self.assertEqual(seen, [])


if __name__ == "__main__":
    unittest.main()


class TestGeminiAnchoredMarkdown(unittest.TestCase):
    def test_official_heading_date_and_literal_anchor_are_independent(self):
        raw = """# Release notes
## December 18, 2026 {#12-18-2026}
* First event
* Second event
### Nested heading {#nested}
## June 12, 2024 {#06-12-204}
* Another event
## December 13 2023 {#12-13-23}
* Older event
## No publication date {#undated}
"""
        url = "https://aistudio.google.com/docs/changelog.md"
        page = crawler_llm_intel.PageResult(url, "changelog", final_url=url, raw=raw, ok=True)
        rows = crawler_llm_intel.extract_articles_from_page(page, max_items=500)
        self.assertEqual([(a.date, a.url) for a in rows], [
            ("2026-12-18", "https://aistudio.google.com/docs/changelog#12-18-2026"),
            ("2024-06-12", "https://aistudio.google.com/docs/changelog#06-12-204"),
            ("2023-12-13", "https://aistudio.google.com/docs/changelog#12-13-23"),
        ])
        self.assertEqual(len({a.title for a in rows}), 3)
