"""产出层：README、攻略、RSS / OPML、JSON 索引与浏览页。"""

import ast
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import date, datetime
from functools import wraps
from pathlib import Path
from unittest import mock

import yaml

import ai_review
import crawler_llm_intel
import provider_profiles

ROOT = Path(__file__).resolve().parent.parent


def build_records():
    """按 README 展示顺序构造 (序号, VendorIntel, profile) 三元组（无真实抓取）。"""
    root = ROOT
    vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
    records = []
    for i, v in enumerate(vendors, 1):
        # yaml 厂商键是 brand（曾误用 name → 全部空品牌，品牌回退路径从未被测到）
        prof = provider_profiles.get_provider_profile(
            v["id"], v.get("brand", ""), v.get("homepage", ""))
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=v["id"], brand=v.get("brand", ""),
            homepage=v.get("homepage", ""), products=[])
        records.append((i, intel, prof))
    return records


class TestRebuildOnly(unittest.TestCase):
    """--rebuild-only：不触网，从磁盘产物重建动态类产物。

    场景固化：开发者改了 llm-news/*.md 里的归档标题，本地一条命令刷新
    RSS/索引/总表，不必等 CI、也不用手工对齐产物 diff。
    """

    YAML = """
vendors:
  - id: vendor_a
    brand: Vendor A
    homepage: https://a.com
    products: []
  - id: vendor_b
    brand: Vendor B
    homepage: https://b.com
    products: []
sources:
  - vendor_id: vendor_a
    type: blog
    url: https://a.com/blog
  - vendor_id: vendor_a
    type: pricing
    url: https://a.com/pricing
  - vendor_id: vendor_b
    type: feed
    url: https://b.com/rss.xml
"""

    NEWS_MD = """# 动态总览

### Vendor A (vendor_a)
- 页面：[官方博客](https://a.com/blog)
  - 📡 RSS/Atom：https://a.com/blog/rss.xml
- 📰 **最新文章**（官方源抓取于 2026-09-25，标题自动汉化）：
  1. [甲文章标题](https://a.com/1)（2026-09-01）
  - 📄 完整文章归档（共 1 篇）：[vendor_a.md](llm-news/vendor_a.md)

### Vendor B (vendor_b)
- 📡 [RSS/Atom 订阅源](https://b.com/rss.xml)：`https://b.com/feed`
- 📰 **最新文章**（官方源抓取于 2026-09-25，标题自动汉化）：
  1. [乙条目标题](https://b.com/1)（2026-09-02）

---
共整理 2 个厂商的动态入口
"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.root
        (self.root / "llm-news").mkdir()
        (self.root / "intel.yaml").write_text(self.YAML, encoding="utf-8")
        (self.root / "news.md").write_text(self.NEWS_MD, encoding="utf-8")
        (self.root / "llm-news" / "vendor_a.md").write_text(
            "# Vendor A 文章归档\n\n## 全部文章（共 1 篇）\n\n"
            "1. [甲文章标题](https://a.com/1)（2026-09-01）\n", encoding="utf-8")
        (self.root / "llm-news" / "vendor_b.md").write_text(
            "# Vendor B 文章归档\n\n## 全部文章（共 1 篇）\n\n"
            "1. [乙条目标题](https://b.com/1)（2026-09-02）\n", encoding="utf-8")

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        self.temp_dir.cleanup()

    def test_parse_page_states_recovers_feeds_and_flags(self):
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        a = states["vendor_a"]
        self.assertEqual(a[0]["url"], "https://a.com/blog")
        self.assertEqual(a[0]["feeds"], ["https://a.com/blog/rss.xml"])
        self.assertTrue(a[0]["ok"])
        b = states["vendor_b"]
        self.assertEqual(b[0]["url"], "https://b.com/rss.xml")
        self.assertEqual(b[0]["final_url"], "https://b.com/feed")

    def test_rebuild_intel_uses_yaml_stype_and_archives(self):
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news")
        self.assertEqual([v.vendor_id for v in intel_list], ["vendor_a", "vendor_b"])
        va = intel_list[0]
        # stype 来自 yaml（非反查 label），feed 检测状态来自产物
        self.assertEqual(va.news_pages[0].stype, "blog")
        self.assertEqual(va.news_pages[0].feeds, ["https://a.com/blog/rss.xml"])
        self.assertEqual([a.url for a in va.all_news_articles], ["https://a.com/1"])
        self.assertEqual(va.news_articles[0].title, "甲文章标题")
        # feed 型源重建后仍被判为原生源厂商
        self.assertIn("vendor_b", crawler_llm_intel._native_feed_vendors(intel_list))

    def test_rebuild_skips_yaml_removed_pages(self):
        """产物里残留、yaml 已删除的入口不得被重建复活。"""
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        sources = [s for s in sources if s["url"] != "https://a.com/blog"]
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news")
        va = next(v for v in intel_list if v.vendor_id == "vendor_a")
        self.assertEqual(va.news_pages, [])

    def test_rebuild_attaches_original_titles(self):
        """英文原文从 articles.json 回填到 art.title，中文归档标题落成 zh_title。

        归档 .md 只有中文显示标题；没有回填的话，RSS 的「原文标题」与索引
        第 5 列会在 rebuild 后静默丢失。
        """
        feeds = self.root / "docs" / "feeds"
        feeds.mkdir(parents=True)
        (feeds / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 1,
            "articles": [["甲文章标题", "https://a.com/1", "vendor_a",
                          "2026-09-01", "Original English Headline"]],
        }, ensure_ascii=False), encoding="utf-8")
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        orig = crawler_llm_intel.load_original_titles(feeds / "articles.json")
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news", orig)
        art = intel_list[0].all_news_articles[0]
        self.assertEqual(art.zh_title, "甲文章标题")
        self.assertEqual(art.title, "Original English Headline")

    def test_rebuild_keeps_frozen_translation_on_new_style_rows(self):
        """带 `<!--orig:-->` 的行：冻结译文必须原样带过，不许被原文覆盖。

        这条是被一次 CI 红钉出来的：huggingface 的 `Nemotron-Personas-Japan` 归档显示
        `…主权人工智能的综合数据集`，而索引被重建成了原文 `…ソブリン AI のための合成データセット`。
        原因是重建那步见 `a.title` 含汉字（日文里也有汉字）就用它盖掉 `zh_title`，把
        好不容易冻住的译文换了回去 —— 归档是源、索引是视图，视图一漂 G1/G2 当场对不上。
        自愈只该发生在旧式行（title 与 zh_title 同为冻结中文）上。
        """
        arch = self.root / "llm-news" / "vendor_a.md"
        arch.write_text(
            "# Vendor A 文章归档\n\n"
            "## 全部文章（共 1 篇）\n\n"
            "1. [主权 AI 综合数据集](https://a.com/ja)（2025-09-26） "
            "<!--orig:Nemotron のための合成データセット-->\n", encoding="utf-8")
        feeds = self.root / "docs" / "feeds"
        feeds.mkdir(parents=True)
        (feeds / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 1,
            "articles": [["主权 AI のための合成データセット", "https://a.com/ja",
                          "vendor_a", "2025-09-26", "主权 AI のための合成データセット"]],
        }, ensure_ascii=False), encoding="utf-8")
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        orig = crawler_llm_intel.load_original_titles(feeds / "articles.json")
        art = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news", orig
        )[0].all_news_articles[0]
        self.assertEqual(art.zh_title, "主权 AI 综合数据集",
                         "已冻结的译文不许在重建时被原文覆盖")
        self.assertEqual(art.title, "Nemotron のための合成データセット")

    def test_rebuild_still_self_heals_legacy_rows(self):
        """旧式行（无 orig 注释、title 与 zh_title 同为冻结中文）仍要借原文自愈。"""
        arch = self.root / "llm-news" / "vendor_a.md"
        arch.write_text(
            "# Vendor A 文章归档\n\n"
            "## 全部文章（共 1 篇）\n\n"
            "1. [克劳德的提示缓存全面升级](https://a.com/legacy)（2026-09-02）\n",
            encoding="utf-8")
        feeds = self.root / "docs" / "feeds"
        feeds.mkdir(parents=True)
        (feeds / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 1,
            "articles": [["克劳德的提示缓存全面升级", "https://a.com/legacy", "vendor_a",
                          "2026-09-02", "Claude prompt caching upgrade"]],
        }, ensure_ascii=False), encoding="utf-8")
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        orig = crawler_llm_intel.load_original_titles(feeds / "articles.json")
        art = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news", orig
        )[0].all_news_articles[0]
        self.assertEqual(art.zh_title, "Claude的提示缓存全面升级",
                         "旧式行的音译仍要借英文原文自愈")
        self.assertEqual(art.title, "Claude prompt caching upgrade")

    def test_snapshot_original_titles_are_decoded_before_reuse(self):
        """上一版 articles.json 里的 HTML 实体要先还原，否则每轮自我复制。

        `&amp;` 曾在解码之前被写进索引；不做这步，长列表回填会把它当「另一个标题」
        重新冻进归档注释与 JSON（实测 longcat 的 `&amp;`、腾讯混元的 `&nbsp;`
        就这样在产物里活了每一轮），而还原后与显示标题相等说明它根本不是原文。
        """
        rows = {
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 2,
            "articles": [
                ["发布 & 计费服务", "https://a.com/ent", "vendor_a", "2026-06-30",
                 "发布 &amp; 计费服务"],
                ["Cost & speed", "https://a.com/real", "vendor_a", "2026-06-01",
                 "Cost &amp; speed report"],
            ],
        }
        feeds = self.root / "docs" / "feeds"
        feeds.mkdir(parents=True)
        (feeds / "articles.json").write_text(json.dumps(rows, ensure_ascii=False),
                                             encoding="utf-8")
        orig = crawler_llm_intel.load_original_titles(feeds / "articles.json")
        self.assertNotIn(("vendor_a", "https://a.com/ent"), orig,
                         "实体形态与显示标题同串，不该再当原文回填")
        self.assertEqual(orig[("vendor_a", "https://a.com/real")], "Cost & speed report",
                         "真原文里的实体要还原成 &")

    def test_rebuild_matches_md_endpoint_switch(self):
        """换源到 `.md` 端点（groq 实测）：产物记旧 URL，归一后缀仍能富化检测到的 feed。"""
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        sources = [s for s in sources if s["url"] != "https://a.com/blog"]
        sources.append({"vendor_id": "vendor_a", "type": "blog", "url": "https://a.com/blog.md"})
        (self.root / "intel.yaml").write_text(
            self.YAML.replace(
                "  - vendor_id: vendor_a\n    type: blog\n    url: https://a.com/blog\n",
                "  - vendor_id: vendor_a\n    type: blog\n    url: https://a.com/blog.md\n"),
            encoding="utf-8")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news")
        va = next(v for v in intel_list if v.vendor_id == "vendor_a")
        self.assertEqual(va.news_pages[0].url, "https://a.com/blog.md")
        self.assertEqual(va.news_pages[0].feeds, ["https://a.com/blog/rss.xml"],
                         "切换 .md 端点后不得丢失已发现的原生 feed")

    def test_rebuild_includes_yaml_only_new_sources(self):
        """yaml 新增、产物里从没有过的源：首轮即按声明建页，不必等实抓补 feeds.md。"""
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        sources.append({"vendor_id": "vendor_a", "type": "news", "url": "https://a.com/press"})
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, {}, self.root / "llm-news")
        va = next(v for v in intel_list if v.vendor_id == "vendor_a")
        urls = [p.url for p in va.news_pages]
        self.assertEqual(urls, ["https://a.com/blog", "https://a.com/press"])

    def test_main_rebuild_only_touches_no_network(self):
        """端到端守卫：rebuild 全流程不得调用抓取 / 浏览器 / 翻译接口。"""
        with (
            mock.patch.object(crawler_llm_intel, "crawl_vendor",
                              side_effect=AssertionError("rebuild 不得抓取")),
            mock.patch.object(crawler_llm_intel, "BrowserSession",
                              side_effect=AssertionError("rebuild 不得开浏览器")),
            mock.patch.object(crawler_llm_intel, "translate_to_zh",
                              side_effect=AssertionError("归档中文标题不该触发翻译")),
        ):
            rc = crawler_llm_intel.main([
                "--rebuild-only", "--yaml", "intel.yaml", "--news-md", "news.md",
                "--news-opml", "news.opml"])
        self.assertEqual(rc, 0)
        xml = (self.root / "docs" / "feeds" / "llm-news-vendor_a.xml").read_text(
            encoding="utf-8")
        self.assertIn("甲文章标题", xml)
        index = json.loads((self.root / "docs" / "feeds" / "articles.json").read_text(
            encoding="utf-8"))
        self.assertEqual({r[2] for r in index["articles"]}, {"vendor_a", "vendor_b"})
        # 快照状态与 README 都不许被 rebuild 触碰
        self.assertFalse((self.root / "llm-intel-state.json").exists())
        self.assertFalse((self.root / "README.md").exists())

    def test_main_review_apply_skips_readme(self):
        """局部重验后重排视图时，不用部分厂商的情报覆盖全站 README。"""
        with (
            mock.patch.object(crawler_llm_intel, "apply_review_packets",
                              return_value={"vendor_a"}),
            mock.patch.object(crawler_llm_intel, "update_readme",
                              side_effect=AssertionError("局部重验不得渲染 README")),
        ):
            rc = crawler_llm_intel.main([
                "--review-apply", "--yaml", "intel.yaml", "--news-md", "news.md",
                "--news-opml", "news.opml"])
        self.assertEqual(rc, 0)
        self.assertFalse((self.root / "README.md").exists())

    def test_rebuild_only_keeps_every_vendor_in_quotas(self):
        """rebuild 的重建集只有「有动态归档的厂商」，一览必须仍是全集。

        2026-09 回归：quotas.json 跟着 intel_list 出，本地一次 rebuild 就把线上
        一览砍掉一半，Part 1 的几家国内平台和整条 Part 4 工具线静默消失。
        """
        # vendor_c 只有情报源：既没登记动态页，也没归档 → rebuild 不会重建它
        (self.root / "intel.yaml").write_text("""
vendors:
  - id: vendor_a
    brand: Vendor A
    homepage: https://a.com
    products: []
  - id: vendor_b
    brand: Vendor B
    homepage: https://b.com
    products: []
  - id: vendor_c
    brand: Vendor C
    homepage: https://c.com
    products: []
sources:
  - vendor_id: vendor_a
    type: blog
    url: https://a.com/blog
  - vendor_id: vendor_a
    type: pricing
    url: https://a.com/pricing
  - vendor_id: vendor_b
    type: feed
    url: https://b.com/rss.xml
  - vendor_id: vendor_c
    type: pricing
    url: https://c.com/pricing
""", encoding="utf-8")
        with mock.patch.object(crawler_llm_intel, "crawl_vendor",
                               side_effect=AssertionError("rebuild 不得抓取")):
            crawler_llm_intel.main(["--rebuild-only", "--yaml", "intel.yaml",
                                    "--news-md", "news.md", "--news-opml", "news.opml"])
        feeds = self.root / "docs" / "feeds"
        payload = json.loads((feeds / "quotas.json").read_text(encoding="utf-8"))
        indexed = json.loads((feeds / "articles.json").read_text(encoding="utf-8"))
        self.assertEqual({r[2] for r in indexed["articles"]}, {"vendor_a", "vendor_b"},
                         "夹具前提：动态类产物确实只重建出两家")
        self.assertEqual([r["id"] for r in payload["vendors"]],
                         ["vendor_a", "vendor_b", "vendor_c"],
                         "一览不得因为少重建一家而缩水")
        self.assertEqual([r["rank"] for r in payload["vendors"]], [1, 2, 3],
                         "rank 连续，档案锚点才不会串号")

    def test_rebuild_only_rejects_only_and_no_news(self):
        rc = crawler_llm_intel.main(["--rebuild-only", "--no-news",
                                     "--yaml", "intel.yaml"])
        self.assertEqual(rc, 2)


class TestNewsSectionCountConsistency(unittest.TestCase):
    """总表「共 N 篇」必须取自**归档合并后**的全量列表，而不是本次抓取结果。

    归档刻意保留页面已不再链接的历史文章（永不丢失），所以合并后的数量常大于本次
    抓取数。main() 里若把 render_news_section 排在 write_news_archives 之前，总表
    就会用合并前的计数，比归档文件少 —— 排查当时线上实测 anthropic 52/54、ppio 51/55、
    cohere 28/29、moonshot_kimi 14/15。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        # 隔离网络：标题汉化在测试里恒等返回
        self._orig_translate = crawler_llm_intel.translate_to_zh
        crawler_llm_intel.translate_to_zh = lambda text: text

    def tearDown(self):
        crawler_llm_intel.translate_to_zh = self._orig_translate
        self.temp_dir.cleanup()

    @staticmethod
    def _vendor():
        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="cohere", brand="Cohere", homepage="https://cohere.com", products=[]
        )
        vendor.news_pages = [crawler_llm_intel.PageResult(
            url="https://cohere.com/blog", stype="blog", ok=True)]
        # 本次只抓到 1 篇（模拟页面改版后旧文章不再出现在列表里）
        vendor.news_articles = [crawler_llm_intel.Article(
            title="New post", url="https://cohere.com/blog/new", date="2026-09-01")]
        vendor.all_news_articles = list(vendor.news_articles)
        return vendor

    def test_section_count_matches_archive_after_merge(self):
        rows = ["1. [新文章](https://cohere.com/blog/new)（2026-09-01）"]
        for i in range(1, 6):  # 5 篇历史文章，页面已不再链接
            rows.append(f"{i + 1}. [旧文章{i}](https://cohere.com/blog/old-{i})（2025-0{i}-01）")
        (self.news_dir / "cohere.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

        vendor = self._vendor()
        # main() 中的正确顺序：先合并归档（回写 intel.all_news_articles），再渲染总表
        crawler_llm_intel.write_news_archives(self.news_dir, [vendor], clean_removed=True)
        section = crawler_llm_intel.render_news_section([vendor])

        arch = (self.news_dir / "cohere.md").read_text(encoding="utf-8")
        self.assertIn("共 6 篇", arch, "归档应保留 1 篇新抓取 + 5 篇历史")
        self.assertIn("完整文章归档（共 6 篇）", section,
                      "总表计数必须与归档文件一致（先合并归档、再渲染总表）")

    def test_main_merges_archives_before_rendering_section(self):
        """归档合并必须排在总表渲染之前 —— 跨 `main` 与 `render_outputs` 两个函数成立。

        用 AST 取调用行号，而不是匹配源码文本 —— 文本匹配会因为一次格式化（把调用
        折成多行）就误报，而那次改动与它要守的顺序毫无关系（实测踩过）。

        产出层抽进 `render_outputs` 之后，`render_news_section` 不再出现在 main 里；
        不变量本身没变（总表计数只能取合并后的列表），所以要断言三件事：
        ① main 先调 `write_news_archives` 再调 `render_outputs`；
        ② 真正渲染总表的 `render_news_section` 在 `render_outputs` 内部被调用；
        ③ 它确实是以实参身份喂给 `update_news_md` 的（嵌套关系，不是行号先后 ——
          按行号断言会得出反的结论，`update_news_md` 的调用节点行号比它的实参更靠前）。
        """
        tree = ast.parse(Path(crawler_llm_intel.__file__).read_text(encoding="utf-8"))

        def call_names(fn_name):
            fn = next(n for n in tree.body
                      if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            out = []
            for node in ast.walk(fn):
                if isinstance(node, ast.Call):
                    f = node.func
                    out.append((node.lineno, f.id if isinstance(f, ast.Name)
                                else getattr(f, "attr", "")))
            return out

        main_calls = call_names("main")
        render_calls = call_names("render_outputs")
        write_lines = [ln for ln, name in main_calls if name == "write_news_archives"]
        render_out = [ln for ln, name in main_calls if name == "render_outputs"]
        self.assertTrue(write_lines, "main 必须调用 write_news_archives")
        self.assertTrue(render_out, "main 必须调用 render_outputs")
        self.assertLess(max(write_lines), min(render_out),
                        "write_news_archives 必须排在 render_outputs 之前，"
                        "否则总表「共 N 篇」会用合并前计数、比归档少")
        section = [ln for ln, name in render_calls if name == "render_news_section"]
        md = [ln for ln, name in render_calls if name == "update_news_md"]
        self.assertTrue(section, "总表渲染应在 render_outputs 里（产出层唯一入口）")
        self.assertTrue(md, "render_outputs 必须写 llm-news-feeds.md")
        # 结构判据：render_news_section 必须出现在某个 update_news_md 调用的实参里
        md_nodes = [n for n in ast.walk(
                        next(f for f in tree.body if isinstance(f, ast.FunctionDef)
                             and f.name == "render_outputs"))
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "update_news_md"]
        self.assertTrue(md_nodes, "render_outputs 里要有 update_news_md 调用")
        nested = any(isinstance(a, ast.Call) and isinstance(a.func, ast.Name)
                     and a.func.id == "render_news_section"
                     for c in md_nodes for a in c.args)
        self.assertTrue(nested,
                        "render_news_section 必须作为 update_news_md 的实参（先算内容再写盘）")


    def test_committed_news_md_counts_match_archives(self):
        """守卫已提交的产物：总表每个「共 N 篇」都必须等于对应归档文件里的篇数。

        纯文件读取、不联网，因此能作为 CI 里最后一道一致性闸门。
        """
        root = Path(crawler_llm_intel.__file__).resolve().parent
        md = (root / "llm-news-feeds.md").read_text(encoding="utf-8")
        link_re = re.compile(r"完整文章归档（共 (\d+) 篇）：\[([\w\-]+)\.md\]")
        checked = 0
        for md_count, vendor_id in link_re.findall(md):
            arch = root / "llm-news" / f"{vendor_id}.md"
            self.assertTrue(arch.exists(), f"总表链接了不存在的归档 {arch.name}")
            m = re.search(r"共 (\d+) 篇", arch.read_text(encoding="utf-8"))
            self.assertIsNotNone(m, f"{arch.name} 缺少「共 N 篇」标题")
            self.assertEqual(
                int(md_count), int(m.group(1)),
                f"{vendor_id}：总表写「共 {md_count} 篇」，归档实际「共 {m.group(1)} 篇」"
                "（归档合并必须发生在总表渲染之前）")
            checked += 1
        self.assertGreater(checked, 5, "至少应校验到 5 个厂商的归档计数，疑似正则失配")


class TestSelfHostedRss(unittest.TestCase):
    """自建 RSS 订阅源：日期规则、标题清洗、确定性与旧源清理。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.out_dir = Path(self.temp_dir.name) / "feeds"
        # 仓库根：浏览页 docs/index.html 与输入 llm-intel.yaml 都在这里（页面守卫测试要用）
        self.repo_root = Path(crawler_llm_intel.__file__).resolve().parent
        # 隔离网络：标题汉化在测试里恒等返回（线上走 .translate_cache.json 缓存）
        self._orig_translate = crawler_llm_intel.translate_to_zh
        crawler_llm_intel.translate_to_zh = lambda text: text

    def tearDown(self):
        crawler_llm_intel.translate_to_zh = self._orig_translate
        self.temp_dir.cleanup()

    @staticmethod
    def _vendor(vendor_id: str, brand: str, articles: list) -> "crawler_llm_intel.VendorIntel":
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand=brand, homepage="", products=[])
        intel.all_news_articles = articles
        return intel

    def _read(self, name: str) -> str:
        return (self.out_dir / name).read_text(encoding="utf-8")

    def test_generates_merged_and_per_vendor_feeds(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="A 新文章", url="https://a.com/1", date="2026-01-02")])
        b = self._vendor("vendor_b", "Vendor B", [
            crawler_llm_intel.Article(title="B 新文章", url="https://b.com/1", date="2026-03-01")])
        files, items, changed, skipped = crawler_llm_intel.write_rss_feeds(
            self.out_dir, [a, b], base_url="https://example.github.io/repo/feeds")
        # 4 个产物：合并流 + 2 个单厂商源 + 全量文章索引（articles.json）；
        # 4 条 feed 条目：合并流 2 条 + 单源各 1 条；
        # changed 多 2 是 vendors.json 厂商索引与 articles.json 全量索引
        self.assertEqual((files, items, changed, skipped), (6, 6, 7, 0))
        merged = self._read("llm-news-all.xml")
        self.assertIn('<rss version="2.0"', merged)
        self.assertIn('<category domain="feed-scope">selected-v1</category>', merged)
        self.assertIn('rel="self" type="application/rss+xml"', merged)
        self.assertIn('href="https://example.github.io/repo/feeds/llm-news-all.xml"', merged)
        # 合并流按日期倒序（B 更新），并带厂商前缀与 category 供阅读器过滤
        self.assertLess(merged.index("B 新文章"), merged.index("A 新文章"))
        self.assertIn("[Vendor B] B 新文章", merged)
        self.assertIn("<category>Vendor B</category>", merged)
        # 合并流用 <source url> 自描述「这条来自哪个厂商的单源」，浏览页据此生成订阅链接
        self.assertIn(
            '<source url="https://example.github.io/repo/feeds/llm-news-vendor_b.xml">'
            'Vendor B</source>', merged)
        # 单厂商源不带前缀，也不需要 <source>（它本身就是那个源）
        single = self._read("llm-news-vendor_a.xml")
        self.assertNotIn('domain="feed-scope"', single)
        self.assertIn("<title>A 新文章</title>", single)
        self.assertNotIn("<source ", single)

    def test_merged_feed_selects_news_before_limit_and_keeps_complete_vendor(self):
        import xml.etree.ElementTree as ET
        A = crawler_llm_intel.Article
        a = self._vendor("vendor_a", "Vendor A", [
            A(title="模型下线通知", url="https://a.test/retire", date="2026-01-04"),
            A(title="宣布收购 Example", url="https://a.test/company", date="2026-01-03"),
            A(title="新模型上线", url="https://a.test/news", date="2026-01-02"),
            A(title="在此页面上", url="https://a.test/notes#d-2026-01-01-1", date="2026-01-01"),
        ])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a], merged_limit=1, vendor_limit=0)
        links = lambda name: [item.findtext("guid") for item in ET.fromstring(self._read(name)).findall("./channel/item")]
        self.assertEqual(links("llm-news-all.xml"), ["https://a.test/news"])
        self.assertEqual(links("llm-news-vendor_a.xml"), ["https://a.test/retire", "https://a.test/company", "https://a.test/news"])
        self.assertEqual(links("selected/llm-news-vendor_a.xml"), ["https://a.test/news"])
        self.assertEqual(len(a.all_news_articles), 4)
        a.all_news_articles = a.all_news_articles[:2]
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a], merged_limit=1, vendor_limit=0)
        self.assertEqual(links("llm-news-all.xml"), [])
        self.assertEqual(links("selected/llm-news-vendor_a.xml"), [])

    def test_same_title_entries_collapse_preferring_canonical_url(self):
        """单页新闻列表的同标题重复条目必须在产出层折叠成一条，且保留规范直链。

        实测 x.ai：列表页锚点 `news#d-2026-07-16-28` 与真实文章 `news/grok-x` 是同一篇，
        锚点那条日期还更新（列表页按分节取日期）。不折叠的话浏览页会出现两行同标题；
        折叠时若按「日期最新」会错留锚点，故规范直链优先。
        """
        arts = [
            crawler_llm_intel.Article(
                title="Grok X", url="https://x.ai/news#d-2026-07-16-28", date="2026-07-16"),
            crawler_llm_intel.Article(
                title="Grok X", url="https://x.ai/news/grok-x", date="2026-07-15"),
            crawler_llm_intel.Article(
                title="另一篇公告", url="https://x.ai/news/other", date="2026-07-10"),
        ]
        v = self._vendor("xai_grok", "xAI", arts)
        crawler_llm_intel.write_rss_feeds(self.out_dir, [v], base_url="")
        index = json.loads((self.out_dir / "articles.json").read_text(encoding="utf-8"))
        rows = {r[0]: r[1] for r in index["articles"]}
        self.assertEqual(set(rows), {"Grok X", "另一篇公告"},
                         "同标题应折叠成一条，不同标题必须各自保留")
        self.assertEqual(rows["Grok X"], "https://x.ai/news/grok-x",
                         "应保留规范直链，而不是列表页锚点")
        # 输入不被改写：归档仍应持有全部原始条目
        self.assertEqual(len(v.all_news_articles), 3)

    def test_same_title_anchor_only_keeps_most_recent(self):
        """白名单外的单页站：同标题、只有锚点（无规范直链）时，按日期最新折叠成一条。"""
        arts = [
            crawler_llm_intel.Article(
                title="某功能预览版", url="https://docs.demo.cn/changelog#a", date="2024-09-05"),
            crawler_llm_intel.Article(
                title="某功能预览版", url="https://docs.demo.cn/changelog#b", date="2026-04-24"),
        ]
        kept = crawler_llm_intel._rss_articles(
            self._vendor("demo_spa", "Demo", arts), "2099-12-31")
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].date, "2026-04-24", "同锚点形态下保留日期更新的一条")

    def test_title_collapse_is_case_and_space_insensitive(self):
        arts = [
            crawler_llm_intel.Article(title="New  Model", url="https://a.com/1", date="2026-01-01"),
            crawler_llm_intel.Article(title="new model", url="https://a.com/2", date="2026-01-02"),
        ]
        kept = crawler_llm_intel._rss_articles(
            self._vendor("v", "V", arts), "2099-12-31")
        self.assertEqual(len(kept), 1, "大小写/空白差异的同一标题也应折叠")

    def test_canonical_only_vendors_drop_synthetic_anchors(self):
        """deepseek/x.ai/claude 的合成 `#锚点` 条目必须被丢掉，只留规范直链。

        这三家每条新闻都有独立文章页，动态页又是单页列表，变更日志提取器会另造
        `#d-<日期>-<n>` 锚点条目（同一篇的第二份拷贝、标题常重复），读者看到就是重复。
        """
        arts = [
            crawler_llm_intel.Article(
                title="Grok 4.6", url="https://x.ai/news/grok-4-6", date="2026-08-14"),
            crawler_llm_intel.Article(
                title="Grok 4.6 分节", url="https://x.ai/news#d-2026-08-19-13", date="2026-08-19"),
        ]
        v = self._vendor("xai_grok", "xAI", arts)
        crawler_llm_intel.write_rss_feeds(self.out_dir, [v], base_url="")
        urls = [r[1] for r in json.loads(
            (self.out_dir / "articles.json").read_text(encoding="utf-8"))["articles"]]
        self.assertEqual(urls, ["https://x.ai/news/grok-4-6"],
                         "锚点条目应被丢弃，只保留规范直链")

    def test_canonical_only_vendor_keeps_real_section_anchors(self):
        """真实页内锚（deepseek 的 `#时间-2026-10-17`）不是合成锚，不能连带丢掉。

        反向：把判据退回「有 fragment 就丢」，本条在断言处变红。
        """
        arts = [
            crawler_llm_intel.Article(
                title="开放自研搜索 API",
                url="https://api-docs.deepseek.com/zh-cn/updates/#时间-2026-10-17",
                date="2026-10-17"),
            crawler_llm_intel.Article(
                title="影子条目（合成锚点）",
                url="https://api-docs.deepseek.com/zh-cn/updates/#d-2026-10-17-3",
                date="2026-10-17"),
        ]
        kept = crawler_llm_intel._rss_articles(
            self._vendor("deepseek", "DeepSeek", arts), "2099-12-31")
        self.assertEqual({a.url for a in kept},
                         {"https://api-docs.deepseek.com/zh-cn/updates/#时间-2026-10-17"},
                         "真实页内锚保留、合成锚点丢弃")

    def test_fragment_identity_vendors_keep_anchors(self):
        """白名单外的单页站（锚点即条目身份、无独立直链页）不受影响。"""
        arts = [
            crawler_llm_intel.Article(title="更新 A", url="https://x.cn/docs#a", date="2026-01-01"),
            crawler_llm_intel.Article(title="更新 B", url="https://x.cn/docs#b", date="2026-01-02"),
        ]
        kept = crawler_llm_intel._rss_articles(
            self._vendor("aliyun_qwen", "Q", arts), "2099-12-31")
        self.assertEqual({a.url for a in kept},
                         {"https://x.cn/docs#a", "https://x.cn/docs#b"},
                         "非白名单厂商的同页锚点必须各自保留")

    def test_original_title_surfaces_in_index(self):
        """带英文原文（title=英文 / zh_title=中文）的条目：索引显示中文、原文列填英文。"""
        arts = [crawler_llm_intel.Article(
            title="Grok 4.6 is here", url="https://x.ai/news/grok-4-6",
            date="2026-08-14", zh_title="Grok 4.6 已发布")]
        v = self._vendor("xai_grok", "xAI", arts)
        crawler_llm_intel.write_rss_feeds(self.out_dir, [v], base_url="")
        row = json.loads((self.out_dir / "articles.json").read_text(
            encoding="utf-8"))["articles"][0]
        self.assertEqual(row[0], "Grok 4.6 已发布", "显示标题用冻结的中文")
        self.assertEqual(row[4], "Grok 4.6 is here", "original_title 用英文原文")

    def test_vendors_index_lists_every_vendor_even_without_dates(self):
        """厂商索引必须列出**全部**厂商，包括文章全无日期、因而进不了聚合流的那几家。

        回归：当时只从聚合流推导厂商清单会漏掉 3/15 家（google_gemini / meta_llama 全无日期，
        groq 文章都偏旧，排不进当时聚合流的旧 200 条上限），而它们恰恰是"官方没有原生 RSS"最需要被订到的。
        """
        dated = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="有日期", url="https://a.com/1", date="2026-01-01")])
        undated = self._vendor("vendor_b", "Vendor B", [
            crawler_llm_intel.Article(title="无日期", url="https://b.com/1")])
        crawler_llm_intel.write_rss_feeds(
            self.out_dir, [dated, undated], base_url="https://example.github.io/repo/feeds")
        index = json.loads(self._read("vendors.json"))
        ids = [v["id"] for v in index["vendors"]]
        self.assertEqual(ids, ["vendor_a", "vendor_b"], "索引必须覆盖全部厂商且保持顺序")
        self.assertIn("llm-news-vendor_b.xml", index["vendors"][1]["feed"])
        self.assertEqual(index["vendors"][1]["articles"], 1)
        self.assertEqual(index["vendors"][1]["latest"], "", "全无日期时 latest 为空串")
        # 反面对照：无日期厂商确实不在聚合流里 —— 所以索引不是冗余的
        self.assertNotIn("https://b.com/1", self._read("llm-news-all.xml"))

    def test_vendors_index_no_rewrite_when_unchanged(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="新文章", url="https://a.com/1", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        target = self.out_dir / "vendors.json"
        before = target.stat().st_mtime_ns
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        self.assertEqual(target.stat().st_mtime_ns, before, "内容不变不得重写索引（避免无变化日刷 diff）")

    def test_future_dated_article_excluded_from_all_feeds(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="日期写错了", url="https://a.com/f", date="2099-12-10"),
            crawler_llm_intel.Article(title="正常日期", url="https://a.com/n", date="2026-01-01")])
        _, _, _, skipped = crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        self.assertEqual(skipped, 1, "晚于今天的日期必然来自源页面错误，必须排除")
        self.assertNotIn("https://a.com/f", self._read("llm-news-vendor_a.xml"))
        self.assertNotIn("https://a.com/f", self._read("llm-news-all.xml"))

    def test_undated_article_kept_in_vendor_feed_only(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="无日期", url="https://a.com/u"),
            crawler_llm_intel.Article(title="有日期", url="https://a.com/d", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        self.assertIn("https://a.com/u", self._read("llm-news-vendor_a.xml"),
                      "无日期是常态，丢掉会让 Google Gemini / Meta Llama 这类整源消失")
        self.assertNotIn("https://a.com/u", self._read("llm-news-all.xml"),
                         "合并流是时间排序的流，无日期条目无法参与排序")

    def test_long_title_truncated_and_full_text_kept_in_description(self):
        long_title = "标题" * 60
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title=long_title, url="https://a.com/l", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        xml = self._read("llm-news-vendor_a.xml")
        self.assertIn("…</title>", xml, "超长标题必须截断，否则会撑爆阅读器列表")
        self.assertIn(f"完整标题：{long_title}", xml, "完整文本不得丢失")

    def test_stale_vendor_feed_removed(self):
        self.out_dir.mkdir(parents=True)
        (self.out_dir / "llm-news-gone.xml").write_text("<rss/>", encoding="utf-8")
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="新文章", url="https://a.com/1", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a], clean_removed=True)
        self.assertFalse((self.out_dir / "llm-news-gone.xml").exists(), "已下线厂商的旧订阅源必须清理")
        self.assertTrue((self.out_dir / "llm-news-all.xml").exists())

    def test_stale_english_feed_removed_when_vendor_goes_english_less(self):
        """厂商还在、但本轮再也产不出英文镜像时，旧那份 `.en.xml` 必须收掉。

        回归：英文正文被判定为整页复制并清空后，vendors.json 已不再引用该厂商的
        `.en.xml`，而 `write_opml` 是**按文件在不在**决定列不列英文镜像源的 —— 于是
        一份永远不再更新的旧快照会以「活的英文订阅源」挂在 OPML 上给读者。
        """
        self.out_dir.mkdir(parents=True)
        stale = self.out_dir / "llm-news-vendor_e.en.xml"
        stale.write_text("<rss>上一轮的英文镜像旧快照</rss>", encoding="utf-8")
        # 纯中文标题 + 台账里这条已是 index_page：英文侧一条都不合格
        (self.out_dir / "bodies.json").write_text(json.dumps({
            "bodies": {"vendor_e\thttps://e.test/1": {"slug": "x", "en_status": "index_page"}}},
            ensure_ascii=False), encoding="utf-8")
        e = self._vendor("vendor_e", "Vendor E", [
            crawler_llm_intel.Article(title="全新中文动态说明", url="https://e.test/1",
                                      date="2026-01-02")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [e], clean_removed=True)
        self.assertFalse(stale.exists(), "本轮没出英文镜像，就不许留着上一轮那份")
        self.assertTrue((self.out_dir / "llm-news-vendor_e.xml").is_file(),
                        "中文源与英文侧互不影响")

    def test_no_rewrite_when_content_unchanged(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="新文章", url="https://a.com/1", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        target = self.out_dir / "llm-news-all.xml"
        before = target.stat().st_mtime_ns
        _, _, changed, _ = crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        self.assertEqual(changed, 0, "内容无变化时不得改写文件（避免无变化日产生 diff）")
        self.assertEqual(target.stat().st_mtime_ns, before)

    def test_browse_page_references_real_artifact_names(self):
        """浏览页 docs/index.html 引用的产物名必须与爬虫真实产出的一致。

        Regression: 页面把 feed 与索引的文件名写死在 JS 常量里（`FEED` / `INDEX`），
        产物一旦改名，页面不会报错、只会永远停在"加载失败"——属于静默失效。
        这里两侧对齐：先真跑一次 write_rss_feeds 拿到真实文件名，再断言页面引用的是同名文件。
        """
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="新文章", url="https://a.com/1", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        produced = {p.name for p in self.out_dir.iterdir()}
        self.assertIn("llm-news-all.xml", produced, "合并流文件名变了 —— 页面常量也要跟着改")
        self.assertIn("vendors.json", produced, "厂商索引文件名变了 —— 页面常量也要跟着改")

        page = (self.repo_root / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("feeds/llm-news-all.xml", page, "页面必须引用真实的合并流文件名")
        self.assertIn("feeds/vendors.json", page, "页面必须引用真实的厂商索引文件名")

    def test_browse_page_does_not_hardcode_vendors(self):
        """浏览页的厂商清单只能来自 vendors.json，不得硬编码厂商 id。

        硬编码的厂商列表会随厂商增删而漂移（列出已下线的厂商、漏掉新增的），
        而这种漂移不会报任何错。用 llm-intel.yaml 的真实 id 反查页面正文。

        匹配要求 id 是独立词元：前后都不能是单词字符或连字符。裸子串匹配会被
        `aria-modal="true"` 撞车（modal 是真实厂商 id，drawer 的无障碍属性名里
        恰好含这个词），但那是 ARIA 属性名，不是硬编码厂商列表；JS 里
        `["openai","anthropic"]` 这类字面量前后是引号/方括号，仍会被抓。
        """
        page = (self.repo_root / "docs" / "index.html").read_text(encoding="utf-8")
        # 剔除 --render-only 自动生成的 SEO-SNAPSHOT 块（其内容随每次渲染从最新档案/发布刷新，并非硬编码）
        page = re.sub(
            r"<!-- SEO-SNAPSHOT:BEGIN -->[\s\S]*?<!-- SEO-SNAPSHOT:END -->",
            "",
            page,
        )
        yaml_text = (self.repo_root / "llm-intel.yaml").read_text(encoding="utf-8")
        ids = re.findall(r"^\s*-\s*id:\s*([A-Za-z0-9_]+)", yaml_text, re.M)
        self.assertTrue(ids, "没解析到厂商 id —— 解析正则失配，先修测试本身")
        hits = sorted(i for i in ids
                      if re.search(rf"(?<![-\w]){re.escape(i)}(?![\w-])", page))
        self.assertEqual(
            hits, [], f"浏览页硬编码了厂商 id {hits}；厂商清单应取自 feeds/vendors.json")


class TestPublishedFeeds(unittest.TestCase):
    def test_published_feed_links_match_rss_self(self):
        opml = ET.parse(ROOT / "llm-news-feeds.opml")
        urls = [node.attrib["xmlUrl"] for node in opml.findall(".//outline[@xmlUrl]")]
        hosted = {url.rsplit("/", 1)[-1]: url for url in urls
                  if re.search(r"/llm-(?:news-[\w.-]+|intel-changes|weekly|monthly)\.xml$", url)}
        for name in ("llm-news-all.xml", "llm-news-all.en.xml", "llm-intel-changes.xml",
                     "llm-weekly.xml", "llm-monthly.xml"):
            self.assertIn(name, hosted)
        guide = (ROOT / "llm-news-feeds.md").read_text(encoding="utf-8")
        for link in re.findall(r"https?://[^\s`)]*/llm-[\w.-]+\.xml", guide):
            self.assertIn(link, hosted.values())
        for name, url in hosted.items():
            with self.subTest(name=name):
                feed = ET.parse(ROOT / "docs/feeds" / name)
                links = feed.findall("./channel/{http://www.w3.org/2005/Atom}link[@rel='self']")
                self.assertEqual([link.get("href") for link in links], [url])


class TestOpmlAndNewsDocCoverage(unittest.TestCase):
    """OPML 与新闻总文档必须覆盖**自建源**，而不只是厂商官网自带的原生源。

    当时实测：官网有原生 RSS 的只有 3 家（分母是当时全部厂商），其余各家官方页面根本没有
    feed —— 而这正是本仓库自建订阅源存在的理由。旧版两处产物只提原生源：OPML 只列 3 条，
    文档对其余厂商写「未发现 RSS/Atom 链接」且只字不提自建源，读者据此会以为这些厂商订不了。
    """

    BASE = "https://example.github.io/repo/feeds"

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.out_dir = Path(self.temp_dir.name)
        self._orig_translate = crawler_llm_intel.translate_to_zh
        crawler_llm_intel.translate_to_zh = lambda text: text

    def tearDown(self):
        crawler_llm_intel.translate_to_zh = self._orig_translate
        self.temp_dir.cleanup()

    @staticmethod
    def _vendor(vendor_id, brand, *, native_feed="", articles=None):
        """native_feed 非空 → 该厂商官网自带 feed（stype=feed 的源页）。"""
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand=brand, homepage="", products=[])
        if native_feed:
            intel.news_pages = [crawler_llm_intel.PageResult(
                url=native_feed, stype="feed", ok=True, final_url=native_feed)]
        else:
            intel.news_pages = [crawler_llm_intel.PageResult(
                url=f"https://{vendor_id}.example/blog", stype="blog", ok=True)]
        arts = articles if articles is not None else [
            crawler_llm_intel.Article(title="一篇文章", url=f"https://{vendor_id}.example/1",
                                      date="2026-01-01")]
        intel.news_articles = arts
        intel.all_news_articles = arts
        return intel

    def _intel_list(self):
        return [
            self._vendor("native_a", "Native A", native_feed="https://a.example/rss.xml"),
            self._vendor("selfhost_b", "SelfHost B"),
        ]

    # 真实厂商 id：用于钉「订阅文档也按 VENDOR_RANK 排、用 display_name」
    _RANK_SCRAMBLE_IDS = ["moonshot_kimi", "openai", "siliconflow",
                          "anthropic", "sensetime_sensenova", "aliyun_qwen"]

    def _scramble_intel(self):
        """故意打乱顺序 + 用旧 brand（不是 display_name）构造，看渲染会不会纠正。"""
        return [self._vendor(vid, f"brand-{vid}",
                              native_feed=f"https://{vid}.example/rss.xml")
                for vid in self._RANK_SCRAMBLE_IDS]

    def test_news_doc_orders_by_vendor_rank(self):
        """回归：`llm-news-feeds.md` 曾沿用 yaml 抓取序，与 README/quotas/浏览页的
        VENDOR_RANK 序不一致（Anthropic 排在 OpenAI 之后、被下调的硅基流动仍压在
        自研厂商之前）。订阅文档必须与其余出口同一顺序。"""
        import re as _re
        md = crawler_llm_intel.render_news_section(self._scramble_intel(), self.BASE)
        ids = _re.findall(r"^### .* \((\w+)\)$", md, _re.M)
        self.assertEqual(ids, sorted(self._RANK_SCRAMBLE_IDS,
                                     key=provider_profiles.vendor_rank_index),
                         "厂商章节顺序必须按 VENDOR_RANK 单调不减")
        # 具体锚点：知名度最高的两家相对顺序、以及「自研>聚合」在订阅文档里同样成立
        self.assertLess(ids.index("anthropic"), ids.index("openai"))
        self.assertLess(ids.index("sensetime_sensenova"), ids.index("siliconflow"))

    def test_news_doc_uses_display_name_not_yaml_brand(self):
        """订阅文档的读者可见名 = display_name 的短名（去掉括号限定），不是 yaml brand。"""
        md = crawler_llm_intel.render_news_section(self._scramble_intel(), self.BASE)
        self.assertIn("### 通义千问 (aliyun_qwen)", md,
                      "aliyun_qwen 章节头应显示读者短名（display_name 去掉括号限定）")
        self.assertNotIn("### brand-aliyun_qwen", md, "不得退回 yaml brand")
        self.assertNotIn("(阿里云) (aliyun_qwen)", md, "章节头不应带括号限定")

    def test_opml_orders_by_vendor_rank(self):
        """OPML 是读者真正导入的清单，组内顺序同样要按 VENDOR_RANK。"""
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._scramble_intel(), self.BASE)
        opml = path.read_text(encoding="utf-8")
        pos = {vid: opml.index(f"https://{vid}.example/rss.xml")
               for vid in self._RANK_SCRAMBLE_IDS}
        order = sorted(self._RANK_SCRAMBLE_IDS, key=lambda v: pos[v])
        self.assertEqual(order, sorted(self._RANK_SCRAMBLE_IDS,
                                       key=provider_profiles.vendor_rank_index),
                         "OPML 原生源分组必须按 VENDOR_RANK 排")

    def test_opml_uses_reader_facing_short_name(self):
        """OPML 用读者认得的短名（与 RSS 频道标题、订阅文档同一口径）。

        Regression: 早先 OPML 用完整 `display_name`、RSS 频道标题用 yaml `brand`，
        同一家厂商在导入清单和阅读器里显示两个名字（`通义千问 (阿里云)` vs
        `通义千问 Qwen`）；括号限定在阅读器侧栏里只会被截断，订阅语境里没有增量信息。
        """
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._scramble_intel(), self.BASE)
        opml = path.read_text(encoding="utf-8")
        self.assertIn("通义千问 · ", opml, "OPML 标题须用读者短名")
        self.assertNotIn("(阿里云)", opml, "OPML 标题不应带括号限定")
        self.assertNotIn("brand-aliyun_qwen", opml)

    def test_feed_name_alias_is_exception_only(self):
        """别名只给「回落名对读者不友好」的例外；清楚的完整名不要简化。

        2026-11-04 用户反馈：把 `Anthropic Claude` 改成 `Claude`、`Cloudflare
        Workers AI` 改成 `Cloudflare AI` 属于过度简化——完整产品名本身就是读者
        在侧栏里认的东西，去掉公司名/平台名反而丢信息。
        """
        def feed(vid, brand="ignored"):
            return crawler_llm_intel._feed_name(crawler_llm_intel.VendorIntel(
                vendor_id=vid, brand=brand, homepage="", products=[]))
        # 例外：英文品牌 → 中文读者更认的产品名
        self.assertEqual(feed("streamlake"), "快手万擎")
        # 默认：回落 display_name 短名（只剥末尾括号，不改写名字本身）
        self.assertEqual(feed("anthropic"), "Anthropic Claude")
        self.assertEqual(feed("cloudflare_workers_ai"), "Cloudflare Workers AI")
        self.assertEqual(feed("meta_llama"), "Meta Llama")
        self.assertEqual(feed("huggingface"), "Hugging Face")
        self.assertEqual(feed("aliyun_qwen"), "通义千问")
        self.assertEqual(feed("no_such_vendor", "Some (Brand)"), "Some",
                         "未登记厂商也要剥掉括号限定")

    def test_feed_aliases_cover_only_news_vendors(self):
        """FEED_ALIASES 是例外表：只能给有动态源的厂商配，且名字要短、不带括号。"""
        root = ROOT
        vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        known = {v["id"] for v in vendors}
        news_ids = {s["vendor_id"] for s in sources
                    if s.get("type") in crawler_llm_intel.NEWS_TYPES}
        stale = sorted(set(provider_profiles.FEED_ALIASES) - known)
        self.assertEqual(stale, [], f"FEED_ALIASES 里有不存在的厂商 id：{stale}")
        no_feed = sorted(set(provider_profiles.FEED_ALIASES) - news_ids)
        self.assertEqual(no_feed, [], f"这些厂商没有动态源，不该配 feed 名：{no_feed}")
        for vid, name in provider_profiles.FEED_ALIASES.items():
            self.assertLessEqual(len(name), 16, f"{vid} 的 feed 名过长：{name}")
            self.assertNotIn("(", name, f"{vid} 的 feed 名不应带括号限定：{name}")
            self.assertNotIn("（", name, f"{vid} 的 feed 名不应带括号限定：{name}")

    def test_opml_adds_self_hosted_group_for_vendors_without_native_rss(self):
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._intel_list(), self.BASE)
        opml = path.read_text(encoding="utf-8")
        # 自建源必须收录；有原生源的厂商不得重复收录（自建源与其原生源内容重叠）
        self.assertIn(f"{self.BASE}/llm-news-selfhost_b.xml", opml)
        self.assertNotIn(f"{self.BASE}/llm-news-native_a.xml", opml,
                         "有原生源的厂商不该再出自建源条目 —— 会与原生源重复")
        self.assertIn("官方原生源", opml)
        self.assertIn("自建源", opml)
        # 聚合流单独成组，便于读者只勾一个
        self.assertIn(f"{self.BASE}/llm-news-all.xml", opml)

    def test_opml_stays_native_only_without_feeds_base(self):
        """本地运行推不出 Pages 前缀：不能凭空编地址，只能维持原生源清单。"""
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._intel_list(), "")
        opml = path.read_text(encoding="utf-8")
        self.assertIn("https://a.example/rss.xml", opml)
        self.assertNotIn("llm-news-selfhost_b.xml", opml)
        self.assertNotIn("llm-news-all.xml", opml)

    def test_opml_no_rewrite_when_unchanged(self):
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._intel_list(), self.BASE)
        before = path.stat().st_mtime_ns
        crawler_llm_intel.write_opml(path, self._intel_list(), self.BASE)
        self.assertEqual(path.stat().st_mtime_ns, before,
                         "内容不变不得重写（dateCreated 已屏蔽），否则无变化日会刷 diff")

    def test_news_doc_points_to_self_hosted_feed_for_vendors_without_native_rss(self):
        md = crawler_llm_intel.render_news_section(self._intel_list(), self.BASE)
        self.assertIn("最近整理", md)
        self.assertNotIn("官方源抓取于", md)
        self.assertIn("最新归档文章", md)
        # 逐厂商那条自建源指引（文首的总述另有「本仓库自建 RSS」，故按整行匹配）
        marker = "- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）："
        self.assertIn(marker, md)
        self.assertIn(f"{self.BASE}/llm-news-selfhost_b.xml", md)
        # 只给缺原生源的那一家标；有原生源的厂商不该出现自建源链接
        self.assertNotIn(f"{self.BASE}/llm-news-native_a.xml", md)
        self.assertEqual(md.count(marker), 1, "有原生源的厂商不得再标自建源")
        # 浏览页入口也要出现在文首，否则读者不知道还能按厂商筛
        self.assertIn("https://example.github.io/repo/", md)

    def test_news_doc_omits_self_hosted_markers_without_feeds_base(self):
        md = crawler_llm_intel.render_news_section(self._intel_list(), "")
        self.assertNotIn("本仓库自建源", md)
        self.assertNotIn("llm-news-all.xml", md)

    def test_feeds_site_base_derives_page_url(self):
        self.assertEqual(crawler_llm_intel._feeds_site_base(self.BASE),
                         "https://example.github.io/repo/")
        self.assertEqual(crawler_llm_intel._feeds_site_base(""), "",
                         "推不出前缀时必须返回空串，不能猜域名")

    def test_self_hosted_annotation_matches_feed_generation(self):
        """标注「本仓库自建源」的判据必须与真正出源的判据一致。

        Regression: 标注只看「有文章」，而出源还要求「有日期不晚于今天的文章」。
        于是当某厂商的文章日期全被源页面误写成未来时，文档/OPML 会给出一个**并不存在**
        的订阅地址（死链），而两边各自看都「对」。
        """
        future = [crawler_llm_intel.Article(title="日期写错了", url="https://c.example/1",
                                           date="2099-01-01")]
        normal = [crawler_llm_intel.Article(title="正常", url="https://d.example/1",
                                           date="2026-01-01")]
        intel = [
            self._vendor("selfhost_b", "SelfHost B", articles=normal),
            self._vendor("all_future_c", "AllFuture C", articles=future),
        ]
        # 真正出源：只有 B 会被写出来
        crawler_llm_intel.write_rss_feeds(self.out_dir, intel, base_url=self.BASE)
        self.assertTrue((self.out_dir / "llm-news-selfhost_b.xml").exists())
        self.assertFalse((self.out_dir / "llm-news-all_future_c.xml").exists(),
                         "整源日期都在未来时不会出源")

        # 文档与 OPML 必须与之一致：不得给 C 标注/列出订阅地址
        md = crawler_llm_intel.render_news_section(intel, self.BASE)
        self.assertNotIn(f"{self.BASE}/llm-news-all_future_c.xml", md,
                         "不得标注不存在的订阅源（死链）")
        self.assertIn(f"{self.BASE}/llm-news-selfhost_b.xml", md)
        opml_path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(opml_path, intel, self.BASE)
        opml = opml_path.read_text(encoding="utf-8")
        self.assertNotIn("llm-news-all_future_c.xml", opml, "OPML 不得列出不存在的源")
        self.assertIn("llm-news-selfhost_b.xml", opml)

    def test_opml_and_news_doc_use_the_actual_merged_limit(self):
        """条目文案里的「最近 N 条」必须跟着实际上限走。

        Regression: 文案写死了常量，而 `--rss-limit` 可以覆盖它 —— 于是用
        `--rss-limit 500` 跑出来的清单会写着「最近 200 条」。
        """
        intel = self._intel_list()
        opml_path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(opml_path, intel, self.BASE, merged_limit=7)
        self.assertIn("最近 7 条", opml_path.read_text(encoding="utf-8"))
        md = crawler_llm_intel.render_news_section(intel, self.BASE, merged_limit=7)
        self.assertIn("最近 7 条", md)


class TestFeedsBaseDerivation(unittest.TestCase):
    """订阅源对外前缀：优先 docs/CNAME（自定义域名），其次按 Actions 注入的
    GITHUB_REPOSITORY 推导（fork 后无需改代码）。

    `_repo_root` 注入到临时目录：真实仓库带有 docs/CNAME，不注入的话
    GITHUB_REPOSITORY 分支永远测不到（CNAME 会先命中）。
    """

    def setUp(self):
        self._orig = os.environ.get("GITHUB_REPOSITORY")
        self.temp_dir = tempfile.TemporaryDirectory()
        self.fake_root = Path(self.temp_dir.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.fake_root

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        self.temp_dir.cleanup()
        if self._orig is None:
            os.environ.pop("GITHUB_REPOSITORY", None)
        else:
            os.environ["GITHUB_REPOSITORY"] = self._orig

    def _write_cname(self, text: str):
        docs = self.fake_root / "docs"
        docs.mkdir(exist_ok=True)
        (docs / "CNAME").write_text(text, encoding="utf-8")

    def test_cname_wins_over_github_repository(self):
        """配了自定义域名后 github.io 会 301 跳转，rel=self 必须直接给规范地址。"""
        self._write_cname("free-llm-intel.aishort.top\n")
        os.environ["GITHUB_REPOSITORY"] = "someone/free-llm-intel"
        self.assertEqual(crawler_llm_intel.default_feeds_base(),
                         "https://free-llm-intel.aishort.top/feeds")

    def test_cname_tolerates_url_form_and_extra_lines(self):
        # Pages 只写裸域名，但有人手工填成 URL / 带注释行——取首行、剥协议、去尾斜线
        self._write_cname("https://example.com/\n# old domain\n")
        self.assertEqual(crawler_llm_intel.default_feeds_base(),
                         "https://example.com/feeds")

    def test_project_page_and_user_page(self):
        os.environ["GITHUB_REPOSITORY"] = "someone/free-llm-intel"
        self.assertEqual(crawler_llm_intel.default_feeds_base(),
                         "https://someone.github.io/free-llm-intel/feeds")
        os.environ["GITHUB_REPOSITORY"] = "someone/someone.github.io"
        self.assertEqual(crawler_llm_intel.default_feeds_base(),
                         "https://someone.github.io/feeds")

    def test_local_run_without_env_yields_empty_base(self):
        os.environ.pop("GITHUB_REPOSITORY", None)
        self.assertEqual(crawler_llm_intel.default_feeds_base(), "",
                         "本地运行时省略 rel=self 即可，不得猜一个域名出来")


class TestReadmeIntegrity(unittest.TestCase):
    """测试 README.md 完整性与本地链接有效性"""

    def setUp(self):
        self.root = ROOT
        self.readme_path = self.root / "README.md"

    def test_readme_blocks_exist(self):
        self.assertTrue(self.readme_path.exists(), "README.md 必须存在")
        content = self.readme_path.read_text(encoding="utf-8")
        self.assertIn("<!-- LLM-GUIDE:BEGIN", content)
        self.assertIn("<!-- LLM-GUIDE:END -->", content)
        self.assertIn("<!-- LLM-INTEL:BEGIN", content)
        self.assertIn("<!-- LLM-INTEL:END -->", content)

    def test_readme_local_links_valid(self):
        import re
        content = self.readme_path.read_text(encoding="utf-8")
        links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", content)
        for text, target in links:
            if target.startswith("http") or target.startswith("#"):
                continue
            clean_path = target.split("#")[0].strip("`")
            target_path = self.root / clean_path
            self.assertTrue(
                target_path.exists(),
                f"README.md 中的本地文件链接失效: [{text}]({target}) -> {target_path}"
            )

    def test_readme_links_into_docs_use_absolute_urls(self):
        """README 里指向 `docs/` 的**链接**必须是绝对地址，不能用相对路径。

        Regression: 相对路径在 github.com 上打开的是**源码视图** —— `docs/index.html`
        显示 HTML 源码、`docs/feeds/*.xml` 显示 XML 源码（而 `raw.githubusercontent.com`
        返回 `text/plain`，根本不能当订阅源）。读者点「网页浏览 / 一键订阅」看到的是一堆
        源码，而不是能用的页面。
        **图片不受影响**（GitHub 会正常渲染相对路径的图片），所以只校验链接、不校验 `![]()`。
        """
        content = self.readme_path.read_text(encoding="utf-8")
        without_images = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", content)
        bad = [target for _text, target in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", without_images)
               if target.split("#")[0].strip().startswith("docs/")]
        self.assertEqual(
            bad, [],
            f"这些 README 链接用了相对路径，在 GitHub 上只会打开源码视图: {bad}")

    def test_readme_internal_anchors_valid(self):
        import re
        import urllib.parse
        content = self.readme_path.read_text(encoding="utf-8")

        explicit_ids = set(re.findall(r'id=["\']([^"\']+)["\']', content))
        explicit_ids |= set(re.findall(r'name=["\']([^"\']+)["\']', content))

        headings = re.findall(r"^(#{1,6})\s+(.+)$", content, re.MULTILINE)
        heading_slugs = {crawler_llm_intel._gh_slug(h[1]) for h in headings}
        valid_targets = explicit_ids | heading_slugs

        links = re.findall(r"\[([^\]]+)\]\(#([^)]+)\)", content)
        self.assertGreater(len(links), 50, "README 中应包含大量内部锚点跳转链接")
        for text, anchor in links:
            decoded = urllib.parse.unquote(anchor)
            self.assertIn(
                decoded,
                valid_targets,
                f"README.md 中存在失效的内部锚点跳转: [{text}](#{anchor}) 未找到对应标题或 id 锚点"
            )

    def test_vendor_source_and_profile_shapes(self):
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "llm-intel.yaml")
        ids = {v["id"] for v in vendors}
        self.assertEqual(len(ids), len(vendors), "duplicate vendor id")

        def text(value):
            self.assertIsInstance(value, str)
            self.assertTrue(value.strip())

        def url(value):
            text(value)
            self.assertRegex(value, r"^https?://[^/\s]+")

        def texts(values):
            self.assertIsInstance(values, list)
            self.assertTrue(values)
            for value in values:
                text(value)

        for v in vendors:
            with self.subTest(vendor=v["id"]):
                self.assertRegex(v["id"], r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
                text(v["brand"])
                texts(v["products"])
                url(v["homepage"])
                profile = provider_profiles.PROVIDER_PROFILES[v["id"]]
                self.assertIn(profile["category"], {"domestic", "international", "cloud", "tools"})
                texts(profile["free_models"])
                for field in ("display_name", "free_quota", "validity"):
                    text(profile[field])
                for field in ("preconditions", "notes", "promotions", "invite_reward", "student_benefit"):
                    if field in profile:
                        self.assertIsInstance(profile[field], str)
                if "tier_caveats" in profile:
                    texts(profile["tier_caveats"])
                self.assertIsInstance(profile["links"], list)
                self.assertTrue(profile["links"])
                for label, target in profile["links"]:
                    text(label)
                    url(target)

        for source in sources:
            with self.subTest(source=source):
                self.assertIn(source["vendor_id"], ids)
                text(source["type"])
                url(source["url"])
                if source["type"] == "feed":
                    self.assertNotRegex(source["url"], r"(?i)/sitemap\.xml(?:[?#]|$)")
                if "api" in source:
                    url(source["api"])
                if "api_pages" in source:
                    self.assertIs(type(source["api_pages"]), int)
                    self.assertGreater(source["api_pages"], 0)
                    self.assertIn("{page}", source["api"])

    def test_yaml_and_profiles_vendor_sync(self):
        yaml_path = self.root / "llm-intel.yaml"
        self.assertTrue(yaml_path.exists(), "llm-intel.yaml 必须存在")
        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        yaml_vendors = {v["id"] for v in data.get("vendors", [])}
        profile_vendors = set(provider_profiles.PROVIDER_PROFILES.keys())

        missing_in_profiles = yaml_vendors - profile_vendors
        missing_in_yaml = profile_vendors - yaml_vendors
        self.assertEqual(
            missing_in_profiles,
            set(),
            f"YAML 中存在但在 provider_profiles.py 中缺失的厂商: {missing_in_profiles}"
        )
        self.assertEqual(
            missing_in_yaml,
            set(),
            f"provider_profiles.py 中存在但在 YAML 中缺失的厂商: {missing_in_yaml}"
        )
        self.assertGreaterEqual(
            len(yaml_vendors), 60,
            "厂商总数跌破 60：疑似误删（本阈值是防误删下限，不钉死精确值——"
            "精确家数由 yaml 与上方双向集合校验共同保证一致）")


def with_quota_changes(test):
    """同一组渲染断言同时覆盖当前配置和巡检撤销免费权益后的配置。"""
    @wraps(test)
    def run(self):
        with self.subTest(policy="current"):
            test(self)
        # 覆盖一次性赠额、工具、首选和手机号注册。保留其他厂商作为对照。
        changes = {
            "moonshot_kimi": {"guide_meta": {"tiers": []}},
            "trae": {"guide_meta": {"tiers": []}},
            "google_gemini": {"guide_meta": {"tiers": []}},
            "modelscope": {"guide_meta": {"tiers": [], "signup": "card"}},
        }
        with self.subTest(policy="withdrawn"), mock.patch.dict(
                provider_profiles._PROFILE_OVERRIDES, changes):
            test(self)
    return run


class TestGuideRendering(unittest.TestCase):
    """白嫖攻略：过期促销自动过滤、懒人首选块渲染。"""

    def test_vendors_without_guide_meta_are_known_deliberate_omissions(self):
        """没有 GUIDE_META 的厂商会被攻略**静默跳过** —— 名单冻结，新增厂商必须显式决定。

        攻略按 `GUIDE_META` 过滤：没条目的厂商直接 `continue`，**不会报错**。于是
        「新增一家有免费额度的厂商、忘了写 GUIDE_META」＝ 它从攻略里消失，而攻略自称
        「与下方厂商总表同源」。这类静默漏项只能靠守卫拦（2026-09-18 就是靠人工比对
        才发现 4 家有免费能力却不在攻略里）。

        名单里每家都是**有意不进攻略**的，理由见注释。要新增厂商时：该进攻略就补
        `GUIDE_META`（+ 档案的 `tier_caveats`），不该进就把 id 加进来并写明原因。
        """
        KNOWN_OMITTED = {
            # 官方明确「无免费额度 / 无赠送」（档案里有一手原文）
            "openai", "deepseek", "minimax", "together_ai", "deepinfra",
            # AI21 Studio 的试用对应已下线的 Jamba API
            "ai21_labs",
            # 存疑：不应作为可用免费额度来源（README 已如实标注）
            "ncompass", "mara",
            # 免费权益无法从官方公开页核实（宁缺毋假）
            "china_mobile_moma",
            # SambaNova：Plans 页要求付款方式并购买 credits，脚本赠金配置不作为实际权益依据
            "sambanova",
            # StepFun：StepAudio 3 已于 2026-11-23 中午恢复计费。
            "stepfun",
        }
        root = ROOT
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        self.assertTrue(vendors, "没解析到厂商 —— 解析失配，先修测试本身")
        missing = {v["id"] for v in vendors} - set(provider_profiles.GUIDE_META)
        new = sorted(missing - KNOWN_OMITTED)
        self.assertEqual(
            new, [],
            f"这些厂商没有 GUIDE_META，会被攻略静默跳过。该进攻略就补 GUIDE_META，"
            f"不该进就加进 KNOWN_OMITTED 并写明原因: {new}")
        stale = sorted(KNOWN_OMITTED & set(provider_profiles.GUIDE_META))
        self.assertEqual(
            stale, [],
            f"这些厂商已经有 GUIDE_META 了，该从 KNOWN_OMITTED 移除（名单过时了）: {stale}")

    @with_quota_changes
    def test_cn_tool_vendors_bucket_as_domestic_in_guide(self):
        """Part 4 工具类的国内产品在攻略表格里必须进「国内：」行。

        Regression: 工具类不属于 domestic/international 任何 category，早期
        全部落到「海外：」，Trae 中国版 / 通义灵码 / 文心快码 被标成海外产品。
        现在看 GUIDE_META["region"]=="cn"。
        """
        meta = provider_profiles.GUIDE_META
        for vid in ("trae", "tongyi_lingma", "comate", "codebuddy_workbuddy"):
            self.assertEqual(meta[vid].get("region"), "cn",
                             f"{vid} 是国内工具，攻略归类需要 region=cn")
        for vid in ("kiro", "zed", "github_copilot", "qoder"):
            self.assertIsNone(meta[vid].get("region"),
                              f"{vid} 是海外产品，不应标 region")
        # 固定权益档位，地区仍取自厂商配置。工具退出免费层不应影响地区测试。
        tools = ("trae", "comate", "codebuddy_workbuddy", "kiro", "zed", "github_copilot")
        overrides = {vid: {"guide_meta": {"tiers": ["recurring"], "signup": "email"}}
                     for vid in tools}
        overrides["tongyi_lingma"] = {"guide_meta": {"tiers": ["onetime"], "signup": "phone"}}
        with mock.patch.dict(provider_profiles._PROFILE_OVERRIDES, overrides):
            block = crawler_llm_intel.render_guide_block(build_records())
        row_a = next(l for l in block.splitlines() if l.startswith("| **A."))
        dom, ovs = row_a.split("国内：")[1].split("<br>海外：")
        for name in ("Trae", "文心快码", "CodeBuddy"):
            self.assertIn(name, dom)
            self.assertNotIn(name, ovs)
        row_b = next(l for l in block.splitlines() if l.startswith("| **B."))
        trial_dom, trial_ovs = row_b.split("国内：")[1].split("<br>海外：")
        self.assertIn("通义灵码", trial_dom)
        self.assertNotIn("通义灵码", trial_ovs)
        for name in ("Kiro", "Zed", "Copilot"):
            self.assertIn(name, ovs)

    def test_guide_meta_keys_are_real_vendors(self):
        """GUIDE_META 的 key 必须是真实厂商 id。

        攻略是按 GUIDE_META 过滤渲染的：key 打错（拼写 / 厂商改名后没跟着改）**不会报错**，
        只是那家厂商从攻略里静默消失 —— 而攻略自称「与下方厂商总表同源」。
        2026-09-18 就是靠人工比对才发现 4 家「有免费能力却不在攻略里」。
        """
        root = ROOT
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        ids = {v["id"] for v in vendors}
        self.assertTrue(ids, "没解析到厂商 id —— 解析失配，先修测试本身")
        unknown = sorted(set(provider_profiles.GUIDE_META) - ids)
        self.assertEqual(unknown, [],
                         f"GUIDE_META 里有不属于任何厂商的 key（写错了？）: {unknown}")
        self.assertEqual(sorted(set(provider_profiles.GUIDE_META) - set(provider_profiles.PROVIDER_PROFILES)), [],
                         "GUIDE_META 的 key 必须在 PROVIDER_PROFILES 里有对应档案")

    def test_vendor_rank_covers_all_vendors(self):
        """热度排序表 `VENDOR_RANK` 必须**双向**对齐真实厂商 id。

        浏览页的厂商标签与订阅列表都按这张表排序。表里打错一个 id 不会报任何错 ——
        那家厂商的 rank 静默变成「未登记」，被排到列表最末，而页面看起来完全正常；
        漏项同理。所以拼写与漏项两个方向都要卡住，新增厂商时必须显式登记。
        """
        root = ROOT
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        ids = {v["id"] for v in vendors}
        self.assertTrue(ids, "没解析到厂商 id —— 解析失配，先修测试本身")
        rank = list(provider_profiles.VENDOR_RANK)
        unknown = sorted(set(rank) - ids)
        self.assertEqual(unknown, [],
                         f"VENDOR_RANK 里有不属于任何厂商的 id（拼写错了？）: {unknown}")
        missing = sorted(ids - set(rank))
        self.assertEqual(missing, [],
                         f"这些厂商没登记进 VENDOR_RANK，会被静默排到列表最后: {missing}")
        self.assertEqual(len(rank), len(set(rank)), "VENDOR_RANK 里有重复的 id")

    def test_vendor_rank_index_falls_back_to_tail(self):
        """未登记厂商的 rank 必须是「排在所有已登记厂商之后」，而不是 0。"""
        tail = provider_profiles.vendor_rank_index("__not_a_real_vendor__")
        self.assertEqual(tail, len(provider_profiles.VENDOR_RANK))
        self.assertGreater(tail, provider_profiles.vendor_rank_index("anthropic"))

    def test_display_names_are_reader_facing_not_platform_clutter(self):
        """厂商展示名用读者认识的模型/品牌名，不堆内部平台名（2026-10-05 定）。

        display_name 会进 README 章节标题与 quotas.json 名/锚点，是读者看到的名字。
        「百炼」只是阿里云平台旧名（真身是通义千问）；「开放平台 / 大模型平台 /
        人工智能平台 / MaaS / 大装置 / 长猫」这类是国内厂商的内部平台/服务名，
        读者搜不到、也不该在一览页替模型名当家。URL 里保留真实控制台地址不受此约束。
        （境外 Modal 的「Serverless AI 云平台」是给中文读者的解释性注解，非内部平台名，不在此列。）
        """
        banned = ("百炼", "开放平台", "大模型平台", "人工智能平台", "MaaS",
                  "大装置", "长猫开放平台")
        for vid, prof in provider_profiles.PROVIDER_PROFILES.items():
            dn = prof.get("display_name", "")
            hit = [b for b in banned if b in dn]
            self.assertFalse(hit, f"{vid} 的 display_name 含平台堆叠 {hit}: {dn}")
        # 正例锚定：改过的这几家现名必须落在模型/品牌名上
        for vid, want in (("aliyun_qwen", "通义"), ("baidu_qianfan", "文心"),
                          ("zhipu_glm", "智谱"), ("xiaomi_mimo", "MiMo")):
            self.assertIn(want, provider_profiles.PROVIDER_PROFILES[vid]["display_name"])

    def test_readme_buckets_sort_within_part_by_vendor_rank(self):
        """README 指南 / quotas.json 的每个 Part 桶内必须按 VENDOR_RANK（模型知名度）排。

        回归：`bucket_by_readme_order` 曾只按 category 分桶、桶内沿用 yaml 定义序，
        于是自研旗舰厂商小米 MiMo（VENDOR_RANK 第 15）在一览页掉到 Part 1 的第 22 位，
        与厂商胶囊 / 页脚 / vendors.json 的知名度排序打架——同一份情报在浏览页不同
        视图给出两种顺序。修法：桶内按 vendor_rank_index 排。
        """
        ids = list(provider_profiles.PROVIDER_PROFILES)
        intel_list = [crawler_llm_intel.VendorIntel(
            vendor_id=v, brand=v, homepage="", products=[]) for v in ids]
        ordered = [intel.vendor_id for _i, intel, _p
                   in crawler_llm_intel.order_vendor_records(intel_list)]
        # 每个 Part（category）内部，vendor_rank_index 必须单调不减
        by_cat = {}
        for vid in ordered:
            cat = crawler_llm_intel.get_provider_profile(vid, "", "").get("category", "domestic")
            by_cat.setdefault(cat, []).append(provider_profiles.vendor_rank_index(vid))
        for cat, ranks in by_cat.items():
            self.assertEqual(ranks, sorted(ranks),
                             f"Part[{cat}] 桶内没按 VENDOR_RANK 排：{ranks}")
        # 具体证人：小米（自研 MiMo，rank 靠前）必须排在国内的百度千帆之前
        self.assertLess(ordered.index("xiaomi_mimo"), ordered.index("baidu_qianfan"),
                        "小米 MiMo 应凭模型知名度排在百度千帆前，不该掉到 Part 1 末尾")

    def test_promo_fragment_expired(self):
        f = crawler_llm_intel._promo_fragment_expired
        today = date(2026, 9, 12)
        # 写明截止/结束日期且已过 -> 过期剔除
        self.assertTrue(f("GLM-5.3-Flash 限时五折活动（官方标注截止 2026-09-09 24:00）", today))
        self.assertTrue(f("“邀请奖励”活动已于 2025-11-30 结束", today))
        # 日期在未来 -> 保留
        self.assertFalse(f("限时活动截止 2026-12-31，先到先得", today))
        # 无明确日期（限量/未公布截止日）-> 保留，交人工复核
        self.assertFalse(f("免费试用 30 天，每日限量 100 名", today))
        self.assertFalse(f("代码模型限时免费（官方未公布截止日）", today))

    #: 免费期的终点被写成收费的起点（DeepSeek Search/Fetch 实测措辞），没有截止字样
    DEAD_ONSET = ("**限时免费活动**：Search/Fetch 接口目前未计费，"
                  "将于北京时间 2026 年 11 月 1 日 00:00 起按次收取调用费用。")
    LIVE_TAIL = "实行**峰谷定价**（元/百万 tokens）：deepseek-flash 输出 8.0（高峰）/4.0（空闲）。"

    def test_promo_onset_without_deadline_word(self):
        f = crawler_llm_intel._promo_fragment_expired
        today = date(2026, 11, 4)
        self.assertTrue(f("Search/Fetch 目前未计费，将于北京时间 2026 年 11 月 1 日 00:00 "
                          "起按次收取调用费用", today))
        # 日期还没到 -> 仍是在世的优惠，必须留着
        self.assertFalse(f("将于 2026 年 12 月 1 日起开始收费", date(2026, 11, 4)))
        # 过去的权益起点（自 X 起每日领取）不是到期，不能当过期活动删
        self.assertFalse(f("自 2026-09-18 起每日领取 100 Credits", today))
        # 无 将 的常态计费描述不受影响
        self.assertFalse(f("按 token 计费，每 1,000 次成功请求 5 元", today))

    def test_strip_dead_promos_removes_every_dead_segment(self):
        s = crawler_llm_intel.strip_dead_promos
        today = date(2026, 11, 4)
        self.assertEqual(s(self.LIVE_TAIL + self.DEAD_ONSET, today), self.LIVE_TAIL)
        # 「已于 X 结束」同样是死活动：过期即摘，前端不复述
        self.assertEqual(s("官方公告原文：“邀请奖励”活动已于 2025-11-30 结束", today), "")
        # 摘掉末句后不留悬空的连接标点（句号是句子收尾，留着）
        self.assertEqual(s("现行文档无赠金记载；“邀请奖励”已于 2025-11-30 结束", today),
                         "现行文档无赠金记载")
        self.assertEqual(s("长期活动，截止 2025-01-01。另有无日期优惠", today),
                         "另有无日期优惠")
        # 未来截止日与无日期优惠都留
        self.assertEqual(s("限时五折（截止 2026-12-31）", today), "限时五折（截止 2026-12-31）")
        self.assertEqual(s("每日限量 100 名", today), "每日限量 100 名")
        # 幂等：摘完再摘一次不动
        once = s(self.LIVE_TAIL + self.DEAD_ONSET, today)
        self.assertEqual(s(once, today), once)
        # 非字符串（列表列）原样返回
        self.assertEqual(s(["a", "b"], today), ["a", "b"])

    def test_dated_new_user_tiers_expire_but_standing_access_remains(self):
        vid = "demo_timed_grant"
        meta = {"tiers": ["permanent", "onetime"], "tier_deadlines": {"onetime": "2026-12-31"},
                "short": "指定模型免费"}
        with mock.patch.dict(provider_profiles.GUIDE_META, {vid: meta}):
            before = provider_profiles.get_guide_meta(vid, date(2026, 12, 31))
            after = provider_profiles.get_guide_meta(vid, date(2027, 1, 1))
            self.assertEqual(before["tiers"], ["permanent", "onetime"])
            self.assertEqual(after["tiers"], ["permanent"])
            self.assertEqual(before["short"], after["short"])
            with mock.patch.dict(provider_profiles._PROFILE_OVERRIDES, {vid: {"guide_meta": {
                    "tier_deadlines": {"onetime": "2027-01-31"}}}}):
                self.assertEqual(provider_profiles.get_guide_meta(vid, date(2027, 1, 1))["tiers"],
                                 before["tiers"])

    def test_referral_expiration_preserves_earned_coupon_and_source(self):
        profile = {
            "free_quota": "首次实名可领 16 元券（截止 2026-12-31）",
            "invite_reward": "符合邀请资格，双方各获 16 元券（截止 2026-12-31）",
            "validity": "已获得的邀请券自到账起 180 天有效。",
            "promotions": "推荐官活动（截止 2026-12-31）",
        }
        before = crawler_llm_intel.sanitize_profile_view(profile, date(2026, 12, 31))
        after = crawler_llm_intel.sanitize_profile_view(profile, date(2027, 1, 1))
        self.assertEqual(before, profile)
        self.assertEqual(after["free_quota"], "")
        self.assertEqual(after["invite_reward"], "")
        self.assertEqual(after["promotions"], "")
        self.assertEqual(after["validity"], profile["validity"])
        self.assertIn("16 元券", profile["invite_reward"])

    def test_dead_promo_leaves_both_render_views(self):
        """活动列（README 表）与机读镜像（quotas.json）都不许登已过期的时效承诺。"""
        vid = "deepseek_test_deadpromo"
        prof = {"category": "domestic", "display_name": "DeepSeek", "free_models": [],
                "links": [("官方主页", "")], "openai_compat": True,
                "promotions": self.LIVE_TAIL + self.DEAD_ONSET,
                "free_quota": "无账户赠送", "validity": "按量计费"}
        today = date(2026, 11, 4)
        real = crawler_llm_intel.get_provider_profile
        crawler_llm_intel.get_provider_profile = lambda *a, **k: prof
        try:
            intel = crawler_llm_intel.VendorIntel(
                vendor_id=vid, brand="DeepSeek", homepage="", products=[])
            table = "\n".join(crawler_llm_intel.render_freellm_table(
                intel, crawler_llm_intel.sanitize_profile_view(prof, today), 1))
            rows = crawler_llm_intel.build_quotas_payload(
                [{"id": vid, "brand": "DeepSeek", "homepage": ""}],
                {}).get("vendors", [])
        finally:
            crawler_llm_intel.get_provider_profile = real
        self.assertNotIn("将于北京时间 2026 年 11 月 1 日", table)
        self.assertIn("峰谷定价", table)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("目前未计费", rows[0]["promotions"])
        self.assertIn("峰谷定价", rows[0]["promotions"])
        # 视图归视图，源不动：档案原值仍含那句（AI 核查与证据链要看得到它）
        self.assertIn(self.DEAD_ONSET, prof["promotions"])

    @staticmethod
    def _active_pick_ids(records):
        """按有效元数据（GUIDE_META + profile_overrides）筛出仍有常设免费权益的首选。"""
        active = []
        for _, intel, _ in records:
            vid = intel.vendor_id
            meta = provider_profiles.get_guide_meta(vid)
            if meta.get("pick") and ({"permanent", "recurring"} & set(meta.get("tiers") or [])):
                active.append(vid)
        return active

    @with_quota_changes
    def test_guide_section_picks_and_expiry(self):
        import re
        records = build_records()
        text = "\n".join(crawler_llm_intel.render_guide_section(records))

        self.assertIn("### 0. 懒人首选", text)
        picks_block = text.split("### 1.")[0]
        pick_ids = self._active_pick_ids(records)
        self.assertTrue(pick_ids, "至少应有 1 家常设免费首选")
        self.assertEqual(
            len(re.findall(r"^\d+\. \[", picks_block, re.M)), len(pick_ids),
            f"懒人首选数量应与有效常设免费 pick 一致（应为 {len(pick_ids)} 家）")
        # 导语里的数量必须跟有效首选一起变：早先硬编码「五家都免绑信用卡」，
        # 名单一改就与标题「这 N 个」自相矛盾（改名单的人不会记得回来改这句话）。
        self.assertIn(f"这 {len(pick_ids)} 家都", picks_block)
        self.assertNotIn("五家都", picks_block)
        for vid in pick_ids:
            pick = provider_profiles.get_guide_meta(vid)["pick"]
            self.assertIn(pick, picks_block, f"{vid} 的首选推荐语应出现在攻略中")
        # 实名不算门槛：首选清单不得再用「需手机号+实名」给平台贴摩擦标签
        self.assertNotIn("需手机号+实名", text)
        # 四家分级（实名/邮箱同属无条件），不再有「需实名」独立等级
        self.assertIn("免费权益与使用条件", text)
        self.assertNotIn("先认清五类", text)
        # 已过期的限时五折不得出现在任何攻略片段中
        self.assertNotIn("限时五折", text)

    @with_quota_changes
    def test_top_picks_require_standing_free_access_and_mark_card_requirements(self):
        records = [record for record in build_records()
                   if record[1].vendor_id in {"zhipu_glm", "siliconflow", "google_gemini", "groq"}]
        overrides = {
            "zhipu_glm": {"guide_meta": {"tiers": ["limited", "onetime"], "signup": "card"}},
            "siliconflow": {"guide_meta": {"tiers": ["permanent", "onetime"], "signup": "phone"}},
            "google_gemini": {"guide_meta": {"tiers": ["recurring"], "signup": "card"}},
            "groq": {"guide_meta": {"tiers": ["recurring"], "signup": "email"}},
        }
        with mock.patch.dict(provider_profiles._PROFILE_OVERRIDES, overrides):
            guide = "\n".join(crawler_llm_intel.render_guide_section(records)).split("### 1.", 1)[0]
            svg = crawler_llm_intel.render_picks_svg(records)

        for view in (guide, svg):
            self.assertIn("硅基流动", view)
            self.assertIn("Groq Cloud", view)
            self.assertNotIn("智谱 GLM", view)
            self.assertIn("Google Gemini", view)
        self.assertRegex(guide, r"\[Google Gemini\]\([^)]+\)（需绑卡）")
        self.assertEqual(svg.count(">需绑卡</text>"), 1)
        self.assertEqual(svg.count(">无需</text>"), 2)

    def _all_vendor_intel(self):
        return [crawler_llm_intel.VendorIntel(vendor_id=v, brand="", homepage="", products=[])
                for v in provider_profiles.PROVIDER_PROFILES]

    def test_guide_scenarios_are_valid_and_rendered(self):
        """新增场景须同时进入核查白名单与攻略，避免元数据静默失效。"""
        text = crawler_llm_intel.render_guide_block(
            crawler_llm_intel.order_vendor_records(self._all_vendor_intel()))
        scenarios = text.split("### 3. 按场景选", 1)[1].split("### 4.", 1)[0]
        for vid in provider_profiles.GUIDE_META:
            meta = provider_profiles.get_guide_meta(vid)
            for scenario in meta.get("scenarios", []):
                self.assertIn(scenario, ai_review.ALLOWED_SCENARIOS, vid)
            if meta.get("scenarios"):
                name = provider_profiles.get_provider_profile(vid)["display_name"]
                name = re.sub(r"[（(][^（）()]*[)）]\s*$", "", name).strip()
                if meta.get("tiers"):
                    self.assertIn(name, scenarios, f"{vid} 的场景未进入攻略")
                else:
                    self.assertNotIn(name, scenarios, f"{vid} 未确认免费权益却进入攻略")

    @with_quota_changes
    def test_picks_svg_covers_every_pick(self):
        """顶部速览图必须是「名单的视图」：每家首选都画进去，且没有漏出 Markdown 记号。"""
        import xml.etree.ElementTree as ET
        records = crawler_llm_intel.order_vendor_records(self._all_vendor_intel())
        svg = crawler_llm_intel.render_picks_svg(records)
        ET.fromstring(svg)  # 非法 XML 的话 GitHub 直接不渲染
        pick_ids = self._active_pick_ids(records)
        self.assertTrue(pick_ids, "至少应有 1 家常设免费首选")
        self.assertIn(f"先注册这 {len(pick_ids)} 个", svg)
        for vid in pick_ids:
            name = provider_profiles.get_provider_profile(vid)["display_name"]
            head = re.sub(r"[（(][^（）()]*[)）]\s*$", "", name).strip()
            self.assertIn(head, svg, f"{vid} 没画进速览图")
        self.assertNotIn("**", svg, "SVG 里漏出了 Markdown 加粗记号")
        self.assertNotIn("`", svg, "SVG 里漏出了 Markdown 反引号")

    def test_picks_svg_matches_guide_meta(self):
        """磁盘上的 top-picks.svg 必须与 GUIDE_META 现渲染一致。

        手绘 PNG 时代「改了名单忘了换图」只能靠人记（本期实测漏过一次）；
        现在图是生成物，改推荐后不跑 `--render-only` 就会被这条钉住。
        """
        expected = crawler_llm_intel.render_picks_svg(
            crawler_llm_intel.order_vendor_records(self._all_vendor_intel()))
        path = ROOT / "docs" / "images" / "top-picks.svg"
        self.assertTrue(path.exists(), "docs/images/top-picks.svg 不存在（跑 --render-only 生成）")
        self.assertEqual(path.read_text(encoding="utf-8"), expected,
                         "top-picks.svg 与 GUIDE_META 不同步：改完推荐请跑 --render-only")

    def test_readme_uses_generated_picks_svg(self):
        content = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/images/top-picks.svg", content,
                      "README 顶部速览图应引用自动生成的 SVG")
        self.assertNotIn("intel-top5.png", content,
                         "旧的 5 家手绘图已废弃（名单一变就过期）")

    def test_guide_render_mode_rewrites_only_the_guide_block(self):
        """`--guide-render` 只动攻略块：块外的正文、图、幂等性都要守住。"""
        import tempfile
        root = ROOT
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
            records = crawler_llm_intel.order_vendor_records(
                crawler_llm_intel._stub_intel_list(vendors))
            readme = tmpdir / "README.md"
            readme.write_text(
                "# 标题\n\n正文之前\n\n"
                + crawler_llm_intel.render_guide_block(records)
                + "\n\n正文之后\n", encoding="utf-8")
            # 故意塞一个过期的首选，验证会被重排回 GUIDE_META 的现渲染
            # 首选家数由 GUIDE_META 的 pick 条目数动态决定（新增进首选的厂商会改这个数），
            # 使用非数字占位，避免未来首选恰好变成 5 家时测试未制造任何变更。
            text_before = readme.read_text(encoding="utf-8")
            _m = re.search(r"这 (\d+) 家都", text_before)
            self.assertIsNotNone(_m, "攻略块里应有「这 N 家都」首选文案")
            stale = text_before.replace(f"这 {_m.group(1)} 家都", "这 过期 家都")
            readme.write_text(stale, encoding="utf-8")

            rc = crawler_llm_intel.render_guide_only(tmpdir, vendors, readme)
            self.assertEqual(rc, 0)
            text = readme.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# 标题\n\n正文之前\n"))
            self.assertTrue(text.endswith("\n\n正文之后\n"))
            self.assertIn(f"这 {_m.group(1)} 家都", text)
            self.assertNotIn("这 过期 家都", text)
            self.assertTrue((tmpdir / "docs" / "images" / "top-picks.svg").exists())

            # 同一份源再跑一次：零改写（G5 同款契约）
            before = readme.read_text(encoding="utf-8")
            svg_before = (tmpdir / "docs" / "images" / "top-picks.svg").read_text(encoding="utf-8")
            crawler_llm_intel.render_guide_only(tmpdir, vendors, readme)
            self.assertEqual(readme.read_text(encoding="utf-8"), before)
            self.assertEqual(
                (tmpdir / "docs" / "images" / "top-picks.svg").read_text(encoding="utf-8"),
                svg_before)

    def test_audit_lines_prefer_quota_facts_over_nav(self):
        """审计摘要要挑「带数字的额度行」，别把面包屑/导航词当真事实。"""
        text = "\n".join([
            "模型价格",
            "输入价格（M Tokens）",
            "免费模型 GLM-4.7-Flash 输入免费、输出免费，上下文 200K",
            "限时免费：每 5 小时 120,000 积分",
        ])
        lines = crawler_llm_intel._audit_lines(text, title="模型价格")
        self.assertTrue(lines)
        self.assertNotIn("模型价格", lines)
        self.assertTrue(any("120,000" in ln or "200K" in ln for ln in lines),
                        f"应优先挑出带额度数字的行，实际：{lines}")
        self.assertNotIn("输入价格（M Tokens）", lines, "只有表头的行不该入选")

    @with_quota_changes
    def test_tier_rows_value_ordered_not_realname_segmented(self):
        """全量分级跟随生效配置，固定样例验证实名、绑卡和权益期限的边界。"""
        records = build_records()

        def render_rows(recs):
            text = "\n".join(crawler_llm_intel.render_guide_section(recs))
            return {ln.split("|")[1].strip().strip("*"): ln
                    for ln in text.splitlines() if ln.startswith("| **")}

        def vendor_anchor(idx, prof):
            dname = prof["display_name"]
            short_name = re.sub(r"[（(][^（）()]*[)）]\s*$", "", dname).strip()
            return f"[{short_name}](#{crawler_llm_intel._gh_slug(f'{idx}. {dname}')})"

        rows = render_rows(records)
        for idx, intel, prof in records:
            vid = intel.vendor_id
            meta = provider_profiles.get_guide_meta(vid)
            tiers = set(meta.get("tiers") or [])
            is_card = meta.get("signup") == "card"
            has_standing = bool({"permanent", "recurring"} & tiers)
            anchor = vendor_anchor(idx, prof)
            expected = {
                "A. 常设免费权益": (not is_card) and has_standing,
                "B. 一次性赠额或试用": (not is_card) and ("onetime" in tiers) and (not has_standing),
                "C. 需绑卡 · 免费额度或试用": is_card and bool(tiers),
                "D. 开源权重 / 自托管": "selfhost" in tiers,
                "E. 限时免费 / 公测": "limited" in tiers,
                "F. 免费评估 / 研究": "evaluation" in tiers,
            }
            for label, want in expected.items():
                actual = anchor in rows[label]
                self.assertEqual(actual, want, f"{vid} 在 {label} 归类与生效元数据不一致")

        # 固定元数据夹具：明确钉住实名/绑卡/限免/评估/无免费权益的分级边界
        fixture_meta = {
            "zhipu_glm": {"tiers": ["permanent", "onetime"], "signup": "phone"},
            "moonshot_kimi": {"tiers": ["onetime"], "signup": "phone"},
            "groq": {"tiers": ["recurring"], "signup": "email"},
            "cerebras": {"tiers": ["onetime"], "signup": "card"},
            "gcp_vertex_ai": {"tiers": [], "signup": "card"},
            "fireworks_ai": {"tiers": ["limited"], "signup": "email"},
            "cohere": {"tiers": ["evaluation"], "signup": "email"},
            "inference_net": {"tiers": [], "signup": "email"},
        }
        sub_records = [r for r in records if r[1].vendor_id in fixture_meta]
        anchors = {intel.vendor_id: vendor_anchor(idx, prof) for idx, intel, prof in sub_records}
        overrides = {vid: {"guide_meta": meta} for vid, meta in fixture_meta.items()}
        with mock.patch.dict(provider_profiles._PROFILE_OVERRIDES, overrides):
            frows = render_rows(sub_records)

        expected_rows = {
            "zhipu_glm": {"A. 常设免费权益"},
            "moonshot_kimi": {"B. 一次性赠额或试用"},
            "groq": {"A. 常设免费权益"},
            "cerebras": {"C. 需绑卡 · 免费额度或试用"},
            "gcp_vertex_ai": set(),
            "fireworks_ai": {"E. 限时免费 / 公测"},
            "cohere": {"F. 免费评估 / 研究"},
            "inference_net": set(),
        }
        for vid, labels in expected_rows.items():
            with self.subTest(vendor=vid):
                self.assertEqual({k for k, row in frows.items() if anchors[vid] in row}, labels)

    def test_refresh_withdraws_signup_credit_from_guide_and_quotas(self):
        """首充券替代注册赠额时，巡检必须清除旧档位，保留未修改的注册方式。"""
        vid = "moonshot_kimi"
        url = "https://example.org/quota"
        vendor = {"id": vid, "brand": "Kimi", "homepage": url}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(
                provider_profiles, _PROFILE_OVERRIDES={},
                _OVERLAY_PATH=Path(tmp) / "profile_overrides.json"):
            path = provider_profiles._OVERLAY_PATH
            for quota, meta, eligible in (
                ("注册后即可领取代金券", {"tiers": ["onetime"], "signup": "phone"}, True),
                ("首次充值后才可领取代金券", {"tiers": []}, False),
            ):
                with self.subTest(quota=quota):
                    patch = ai_review.validate_patch({
                        "changed": True, "fields": {"free_quota": quota}, "guide_meta": meta,
                        "evidence": [{"url": url, "quote": quota}],
                    }, {url: [quota]})
                    ai_review.apply_patches(path, {vid: patch})
                    provider_profiles.reload_overrides()
                    row = crawler_llm_intel.build_quotas_payload([vendor], {})["vendors"][0]
                    self.assertEqual(row["free_quota"], quota)
                    self.assertEqual(row["tiers"], meta["tiers"])
                    self.assertEqual(row["signup"], "phone")

                    records = build_records()
                    idx, _, prof = next(r for r in records if r[1].vendor_id == vid)
                    link = f"](#{crawler_llm_intel.vendor_anchor(idx, prof)})"
                    lines = crawler_llm_intel.render_guide_section(records)
                    hits = [line.split("|")[1].strip("* ") for line in lines
                            if line.startswith("| **") and link in line]
                    self.assertEqual(hits, ["B. 一次性赠额或试用"] if eligible else [])


class TestTierCaveats(unittest.TestCase):
    """A 类（无条件长期免费）厂商必须写清免费层的真实边界。

    「全家桶永久免费」式的笼统说法会盖住版本代差、限速与商用限制，
    强制每家提供 tier_caveats 才能进永久/周期层。
    """

    def test_all_permanent_vendors_have_caveats(self):
        # A 类（长期）与 B 类（一次性限时）都属「无条件免费」，限制必须写清
        missing, empty = [], []
        for vid, meta in provider_profiles.GUIDE_META.items():
            tiers = set(meta.get("tiers") or [])
            if not tiers or meta.get("signup") == "card":
                continue
            if not ({"permanent", "recurring", "onetime"} & tiers):
                continue
            prof = provider_profiles.PROVIDER_PROFILES.get(vid, {})
            caveats = prof.get("tier_caveats")
            if caveats is None:
                missing.append(vid)
            elif not isinstance(caveats, list) or not all(
                    isinstance(x, str) and x.strip() for x in caveats):
                empty.append(vid)
        self.assertEqual(missing, [],
                         f"无条件免费（A/B 类）厂商缺少 tier_caveats（免费额度限制未写清）: {missing}")
        self.assertEqual(empty, [],
                         f"tier_caveats 必须是非空字符串列表: {empty}")

    def test_caveats_render_as_table_row(self):
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="zhipu_glm", brand="智谱", homepage="", products=[])
        prof = provider_profiles.get_provider_profile("zhipu_glm")
        table = "\n".join(provider_profiles.render_freellm_table(intel, prof, 1))
        self.assertIn("免费层限制 / 注意事项", table)
        # 关键限制必须出现在渲染产物里：版本代差
        self.assertIn("5.x", table)


class TestTextSanitization(unittest.TestCase):
    """控制字符清洗：抓到的 \x00 不得进入 Markdown 产物（会让 git/grep 判为二进制）。"""

    def setUp(self):
        self.readme_path = ROOT / "README.md"

    def test_sanitize_text_strips_control_chars(self):
        s = crawler_llm_intel.sanitize_text
        self.assertEqual(s("请参考\x00限速与隔离。"), "请参考限速与隔离。")
        self.assertEqual(s("\x00\x08\x0b\x0c\x0e\x7f"), "")
        # \t \n \r 必须保留（块级换行与制表符是文本结构的一部分）
        self.assertEqual(s("a\tb\nc\rd"), "a\tb\nc\rd")
        self.assertEqual(s(""), "")
        self.assertEqual(s(None), "")

    def test_article_construction_sanitizes_all_fields(self):
        a = crawler_llm_intel.Article(title="标题\x00", url="https://x.io/a\x00",
                                      date="2026-09-13", source="RSS\x7f")
        self.assertEqual(a.title, "标题")
        self.assertEqual(a.url, "https://x.io/a")
        self.assertEqual(a.source, "RSS")

    def test_readme_is_pure_text(self):
        """生成的 README 不得含任何控制字符——曾有一次巡检把 \x00 写进 DeepSeek 档案。"""
        content = self.readme_path.read_text(encoding="utf-8")
        bad = {hex(ord(ch)) for ch in content
               if ord(ch) < 0x20 and ch not in "\t\n\r"}
        self.assertEqual(bad, set(), f"README.md 含控制字符: {sorted(bad)}")


class TestEndpointTable(unittest.TestCase):
    """一键接入速查表：表体由 provider_profiles.openai_compat 驱动，不再硬编码。"""

    def test_endpoint_table_rows_match_profiles(self):
        records = build_records()
        text = "\n".join(crawler_llm_intel.render_guide_section(records))

        self.assertIn("| 平台名称 | 免费额度简述 |", text)
        table = text.split("| 平台名称 | 免费额度简述 |")[1].split("\n## ")[0]
        rows = [ln for ln in table.splitlines() if ln.startswith("| **")]

        expected = []
        for _idx, _intel, prof in records:
            oc = prof.get("openai_compat")
            if isinstance(oc, dict) and oc.get("base_url"):
                expected.append(oc["base_url"])
        self.assertGreaterEqual(len(expected), 9, "应有至少 9 家 OpenAI 兼容厂商")
        self.assertEqual(len(rows), len(expected),
                         "表体行数必须等于带 openai_compat.base_url 的厂商数")

        # 每个 base_url 都必须在表里出现，且不得在渲染代码里硬编码
        for base in expected:
            self.assertIn(base, table, f"{base} 未出现在一键接入表")
        crawler_src = Path(crawler_llm_intel.__file__).read_text(encoding="utf-8")
        self.assertNotIn("open.bigmodel.cn/api/paas/v4 |", crawler_src,
                         "端点表不应在 crawler 里硬编码厂商行")

    def test_endpoint_field_shape(self):
        """openai_compat 字段必须齐全：缺字段会渲染出空链接。"""
        required = {"base_url", "api_key_url", "models"}
        bad = []
        for _idx, _intel, prof in build_records():
            oc = prof.get("openai_compat")
            if not isinstance(oc, dict):
                continue
            miss = required - set(oc)
            if miss:
                bad.append(f"{prof.get('display_name')} 缺 {sorted(miss)}")
        self.assertEqual(bad, [], f"openai_compat 字段不完整: {bad}")


class TestSignupEnum(unittest.TestCase):
    """signup 是「注册通道 / 门槛」枚举，phone 必须被全链路认得。

    Regression（issue #9）：枚举只认 email/card，国内手机号注册的厂商一律被
    记成 email；浏览页也只渲染 card —— 值错了，值对了照样显示不出来。
    phone 与 email 同属**免卡常规注册**，只有 card 是真门槛，所以 A/B 类
    分级（signup != card）与 TestTierCaveats 的判定不许跟着变。
    """

    # 含空串：厂商不在白嫖攻略里时 signup 留空，是合法状态
    ALLOWED = {"", "email", "phone", "card"}

    @staticmethod
    def _root():
        return Path(crawler_llm_intel.__file__).resolve().parent

    def _effective_signup(self):
        """基线与 AI overlay 合并后的实际取值（以磁盘为准）。"""
        root = self._root()
        overrides = json.loads((root / "profile_overrides.json").read_text(encoding="utf-8"))
        ids = set(provider_profiles.GUIDE_META) | set(overrides)
        return {vid: provider_profiles.get_guide_meta(vid).get("signup", "")
                for vid in ids}

    def test_ai_review_allows_phone_and_rejects_unknown(self):
        """AI 核查白名单与提示词都要认 phone，未知枚举值必须拒绝。"""
        self.assertIn("phone", ai_review.ALLOWED_SIGNUP)
        self.assertIn("signup 取值 email/phone/card", ai_review.SYSTEM_PROMPT)
        corpus = {"https://bigmodel.cn": ["智谱 AI 开放平台面向新用户赠送 2000 万 tokens 资源包，Flash 全家桶永久 0 元免费。"]}
        patch = {
            "changed": True, "summary": "注册改为手机号",
            "fields": {"free_quota": "2000 万 tokens 资源包"},
            "evidence": [{"quote": "新用户赠送 2000 万 tokens 资源包",
                          "url": "https://bigmodel.cn"}],
            "guide_meta": {"tiers": ["permanent"], "signup": "phone",
                           "scenarios": ["code"]},
        }
        res = ai_review.validate_patch(patch, corpus)
        self.assertEqual(res["guide_meta"]["signup"], "phone")
        bad = dict(patch, guide_meta={"signup": "wechat"})
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(bad, corpus)

    def test_all_signup_values_are_in_enum(self):
        """GUIDE_META + AI 补丁里出现的值必须是闭集内的枚举。"""
        bad = {vid: val for vid, val in self._effective_signup().items()
               if val not in self.ALLOWED}
        self.assertEqual(bad, {}, f"signup 出现未登记的枚举值: {bad}")

    def test_phone_only_for_cn_vendors(self):
        """phone 只给国内厂商（category=domestic 或 region=cn）。"""
        bad = []
        for vid, val in self._effective_signup().items():
            if val != "phone":
                continue
            meta = provider_profiles.get_guide_meta(vid)
            prof = provider_profiles.get_provider_profile(vid)
            if prof.get("category") != "domestic" and meta.get("region") != "cn":
                bad.append(vid)
        self.assertEqual(bad, [], f"非国内厂商被标成手机号注册: {bad}")

    @with_quota_changes
    def test_phone_vendor_stays_in_free_tier_group(self):
        """改成 phone 不许把厂商从 A/B 类「免卡」分级里踢出去。"""
        override = {"modelscope": {"guide_meta": {"tiers": ["recurring"], "signup": "phone"}}}
        with mock.patch.dict(provider_profiles._PROFILE_OVERRIDES, override):
            block = crawler_llm_intel.render_guide_block(build_records())
        row_a = next(line for line in block.splitlines()
                     if line.startswith("| **A."))
        self.assertIn("ModelScope", row_a)

    @with_quota_changes
    def test_quotas_payload_carries_phone(self):
        """build_quotas_payload 必须原样把 phone 带进机读镜像。"""
        vendor = {"id": "modelscope", "brand": "ModelScope",
                  "homepage": "https://modelscope.cn"}
        override = {"modelscope": {"guide_meta": {"signup": "phone"}}}
        with mock.patch.dict(provider_profiles._PROFILE_OVERRIDES, override):
            row = crawler_llm_intel.build_quotas_payload([vendor], {})["vendors"][0]
        self.assertEqual(row["signup"], "phone")

    def test_committed_quotas_signup_matches_guide_meta(self):
        """quotas.json 是 GUIDE_META 的视图：改 signup 忘了 --render-only 就拦下。"""
        root = self._root()
        feed = root / "docs" / "feeds" / "quotas.json"
        if not feed.exists():          # 精简检出 / fork 无机读镜像时不硬失败
            self.skipTest("仓库无 quotas.json，跳过实产物校验")
        committed = {r["id"]: r["signup"] for r in
                     json.loads(feed.read_text(encoding="utf-8"))["vendors"]}
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        fresh = {r["id"]: r["signup"] for r in
                 crawler_llm_intel.build_quotas_payload(vendors, {})["vendors"]}
        self.assertEqual(
            committed, fresh,
            "docs/feeds/quotas.json 的 signup 与 GUIDE_META 不同步——"
            "跑 python crawler_llm_intel.py --render-only 重排视图")

    def test_browser_page_renders_phone(self):
        """浏览页必须给 phone 出「手机号注册」徽章，别只认 card。"""
        html = (self._root() / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("v.signup === 'phone'", html)
        self.assertIn("手机号注册", html)
        self.assertIn("v.signup === 'card'", html)


class TestQuotasIndex(unittest.TestCase):
    """「免费额度与活动一览」的机读镜像 quotas.json。"""

    def _yaml_vendors(self):
        root = ROOT
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        return vendors

    def test_payload_fields_and_part_mapping(self):
        vendors = [{"id": "trae", "brand": "Trae", "homepage": "https://www.trae.cn/"}]
        payload = crawler_llm_intel.build_quotas_payload(vendors, {})
        row = payload["vendors"][0]
        self.assertEqual(payload["count"], 1)
        self.assertEqual(row["part"], 4, "tools 必须是 Part 4")
        self.assertEqual(row["anchor"], crawler_llm_intel.vendor_anchor(
            1, provider_profiles.get_provider_profile("trae")))
        self.assertEqual(row["homepage"], "https://www.trae.cn/")
        self.assertIn("promotions", row)
        self.assertIsNone(row["openai_compat"])

    def test_reviewed_date_carried(self):
        payload = crawler_llm_intel.build_quotas_payload(
            [{"id": "trae", "brand": "Trae", "homepage": "https://www.trae.cn/"}],
            {"trae": "2026-09-20"})
        self.assertEqual(payload["vendors"][0]["reviewed"], "2026-09-20")

    def test_every_vendor_part_matches_readme_ordering(self):
        """part 编号必须与 README 章节一致：桶序 domestic→international→cloud→tools。"""
        payload = crawler_llm_intel.build_quotas_payload(self._yaml_vendors(), {})
        parts = [r["part"] for r in payload["vendors"]]
        self.assertEqual(parts, sorted(parts),
                         "quotas.json 的 part 必须单调不减（README 章节同序）")
        self.assertEqual(max(parts), 4)

    def test_covers_every_yaml_vendor(self):
        """一览必须是全集：漏一家 = 页面上查无此厂商，且没有任何报错。

        2026-09 的回归：quotas.json 曾跟着 intel_list 出，而 intel_list 在
        --rebuild-only / 核查包快进下只含有博客归档的那部分厂商，线上一度少掉一半，
        国内平台若干家与整条 Part 4 工具线静默消失。
        """
        vendors = self._yaml_vendors()
        payload = crawler_llm_intel.build_quotas_payload(vendors, {})
        self.assertEqual(payload["count"], len(vendors))
        self.assertEqual({r["id"] for r in payload["vendors"]},
                         {v["id"] for v in vendors})
        self.assertEqual([r["rank"] for r in payload["vendors"]],
                         list(range(1, len(vendors) + 1)), "rank 必须连续，锚点才不串号")

    def test_cursor_is_legacy_identity_not_a_free_grok_api(self):
        vendors, sources = crawler_llm_intel.parse_yaml(ROOT / "llm-intel.yaml")
        self.assertNotIn("cursor_ide", {v["id"] for v in vendors})
        self.assertNotIn("cursor_ide", {src["vendor_id"] for src in sources})
        for url in ("https://grok.com/pricing", "https://grok.com/help/account-and-billing/pricing"):
            self.assertEqual([src["vendor_id"] for src in sources if src["url"] == url], ["xai_grok"])
        payload = crawler_llm_intel.build_quotas_payload(vendors, {})
        row = next(v for v in payload["vendors"] if v["id"] == "xai_grok")
        self.assertEqual(payload["count"], len(vendors))
        self.assertTrue(row["model_api"])
        self.assertFalse(row["no_card"])
        self.assertEqual(row["tiers"], [])
        self.assertIn("Grok Build Free", row["free_quota"])
        self.assertIn("不含 Grok API", row["free_quota"])
        self.assertEqual(row["merged_vendors"], [{"id": "cursor_ide", "name": "Cursor", "readme_anchor": "80-cursor-现-grok-build"}])
        self.assertNotIn("cursor_ide", {v["id"] for v in payload["vendors"]})
        from site_builder import _free_api_rows
        for view in ("all", "recurring", "no-card"):
            self.assertNotIn("xai_grok", {v["id"] for v in _free_api_rows(payload, view)})
        self.assertIn('<a id="80-cursor-现-grok-build"></a>', (ROOT / "README.md").read_text(encoding="utf8"))

    def test_anchors_match_readme_headings(self):
        """rank/anchor 要能真的跳到 README 里那一家的章节。"""
        root = ROOT
        readme = (root / "README.md").read_text(encoding="utf-8")
        payload = crawler_llm_intel.build_quotas_payload(self._yaml_vendors(), {})
        headings = {crawler_llm_intel._gh_slug(m.group(0))
                    for m in re.finditer(r"^### \d+\. .+$", readme, re.M)}
        self.assertTrue(headings, "README 里没解析到厂商章节，先修测试本身")
        for row in payload["vendors"]:
            self.assertIn(row["anchor"], headings,
                          f"{row['id']} 的锚点 {row['anchor']} 在 README 里不存在")

    def test_gh_slug_matches_github_for_spaces_around_removed_punctuation(self):
        """标点删掉后留下的空格必须各变一个连字符，不能折叠成一个。

        期望值取自线上 README 渲染后的 `user-content-*` id（GitHub 只做
        「删标点 + 空格换连字符」，连续空格会保留成 `--`）。折叠版本的
        锚点不存在，点击厂商名只会停在 README 顶部。
        """
        cases = {
            "6. 火山引擎 (火山方舟 / 豆包)": "6-火山引擎-火山方舟--豆包",
            "54. Azure OpenAI / Azure AI Foundry": "54-azure-openai--azure-ai-foundry",
            "62. Qoder (Agentic Coding Platform · 国际版)":
                "62-qoder-agentic-coding-platform--国际版",
            "1. DeepSeek (深度求索)": "1-deepseek-深度求索",
            "3. 智谱 GLM": "3-智谱-glm",
        }
        for heading, want in cases.items():
            self.assertEqual(crawler_llm_intel._gh_slug(heading), want, heading)


class TestBrowsePageDesignContract(unittest.TestCase):
    """docs/index.html 的设计契约守卫；DESIGN.md 是同一份契约的文字版。

    2026-09-28 Design QA 查出的四类问题都会静默复发（页面没有构建、没有组件库，
    坏了不报错）：页签与面板的 ARIA 关联、字号标度、常驻 chrome、空结果文案。
    """

    @classmethod
    def setUpClass(cls):
        page = (ROOT / "docs" / "index.html").read_text(
            encoding="utf-8")
        cls.page = page
        cls.style = re.search(r"<style>(.*?)</style>", page, re.S).group(1)

    def _rule(self, selector):
        m = re.search(r"\n\s*" + re.escape(selector) + r"[^{]*\{([^}]*)\}", self.style)
        self.assertIsNotNone(m, f"CSS 里找不到 {selector} 规则")
        return m.group(1)

    def test_free_models_string_does_not_break_search(self):
        """`free_models` 的上游（provider 档案 / overrides 手写）允许是字符串。

        字符串没有 `.join`，异常会打断整个 filter 回调 —— 表现是「一搜索整个
        一览变空」，且页面没有构建、坏了不报错。守卫：搜索与渲染都必须走
        `FLI.asList` 归一，不能再各自手写一套。
        """
        self.assertGreaterEqual(
            self.page.count("FLI.asList(v.free_models)"), 2,
            "free_models 的搜索与渲染都要先归一成数组（手写档案可能是字符串）")

    def test_quota_search_covers_conditions_and_link_labels(self):
        """屏上新增的「注册条件」「官方直达」文本必须能被搜索命中。

        回归场景：页面上出现「注册条件：完成实名认证」，用户搜「实名」却只找到
        一部分厂商——搜索 haystack 少了 preconditions / 链接标签。
        """
        body = self.page[self.page.index("function renderQuotas"):
                         self.page.index("function loadQuotas")]
        search = body[:body.index("var host = document.getElementById('quotas-list')")]
        for needle in ("v.preconditions", "v.links", "pair[0]",
                       "官网", "前置条件", "官方直达", "免费模型与额度"):
            self.assertIn(needle, search,
                          f"额度搜索 haystack 缺少 {needle}（屏上可见文本应可搜）")

    def test_changes_search_matches_rendered_note_labels(self):
        """变化页 note 显示中文键名，搜索也必须匹配这层显示文本。"""
        body = self.page[self.page.index("function renderChanges"):
                         self.page.index("function loadChanges")]
        self.assertIn("changeNoteText(r[5])", body,
                      "变化搜索应使用渲染后的中文 note（同时保留原文）")

    def test_quota_rows_expose_free_models_conditions_and_official_links(self):
        """「免费额度与活动」行不能只剩账户级赠送和 GitHub 跳转。

        数据里每家都有 free_models / preconditions / links（实测 70/70），
        但页面原先只渲染 free_quota + promotions + 元信息，读者看不到哪些模型
        免费、注册要什么条件、以及去哪注册；唯一链接还指向 README 档案。
        """
        body = self.page[self.page.index("function renderQuotas"):
                         self.page.index("function loadQuotas")]
        for needle in ("v.free_models", "v.preconditions", "v.links", "v.homepage",
                       "免费模型", "前置条件", "官方直达", "官网", "aria-label"):
            self.assertIn(needle, body, f"一览行缺少 {needle}")

    def test_reader_close_pops_history_instead_of_pushing(self):
        """关闭抽屉不能再 push 一条地址：否则关掉后按浏览器返回会重新打开文章。"""
        body = self.page[self.page.index("function closeReader"):
                         self.page.index("rdClose.addEventListener")]
        self.assertIn("history.back()", body,
                      "关闭抽屉应退回打开前的那条历史项")
        self.assertNotIn("history.pushState", body,
                         "关闭抽屉不许再塞一条历史项")
        self.assertIn("history.replaceState", body,
                      "深链打开（无列表历史项）时只抹掉 read 参数")
        open_ = self.page[self.page.index("function openReader"):
                          self.page.index("function closeReader")]
        self.assertIn("fliPushed: true", open_,
                      "pushState 要写一个只属于本站列表的显式标记")
        self.assertIn("history.state && history.state.fliPushed", open_,
                      "关闭判据只能看 fliPushed")
        self.assertNotIn("history.state && history.state.read", open_,
                         "深链页的 read state 不能证明上一项是列表")
        self.assertIn("if (reader.pendingClose) return", open_,
                      "back 落地前的新 openReader 必须被挡住")
        self.assertIn("reader.pendingClose = true", body,
                      "关闭必须标记 pendingClose")
        pop = self.page[self.page.index("window.addEventListener('popstate'"):
                        self.page.index("(function maybeOpenFromUrl")]
        self.assertIn("settlePendingClose()", pop,
                      "popstate 落地后要恢复焦点并解除 pendingClose")

    def test_reader_success_exposes_original_article_link(self):
        """读全文成功态要能一键回到官方原文，而不是关闭抽屉再找列表标题。"""
        head = self.page[self.page.index('<div class="reader-head">'):
                         self.page.index('<div class="reader-body"')]
        self.assertIn('id="reader-orig"', head, "抽屉头部缺少原文链接")
        open_ = self.page[self.page.index("function openReader"):
                          self.page.index("function closeReader")]
        self.assertIn("rdOrig.hidden = !reader.link", open_,
                      "没有原文 URL 时不能亮一个无效链接")
        self.assertIn("rdOrig.href = reader.link", open_,
                      "有原文 URL 时要给链接赋值")
        err = self.page[self.page.index("function readerShowError"):
                        self.page.index("function readerFillLinkFromState")]
        self.assertIn("rdOrig.hidden = true", err,
                      "错误态正文已有访问原文，头部不重复放")

    def test_news_vendor_badge_filters_like_the_chips(self):
        """条目里的厂商按钮要切换厂商筛选，不能打开单厂商 XML。"""
        row = self.page[self.page.index("function newsRowNode"):
                         self.page.index("function renderNews")]
        self.assertIn("vBtn = document.createElement('button')", row,
                      "厂商名应是筛选按钮")
        self.assertIn("vk = FLI.vendorKey(it)", row,
                      "有厂商 ID 时选择应独立于显示名")
        self.assertNotIn("vBtn.href", row,
                         "厂商按钮不许直接链到 RSS/XML")

    def test_tab_panel_aria_wiring(self):
        """动态页的三个范围页签都要指向真实存在、且反向标注自己的 tabpanel。"""
        tabs = re.findall(r"<button[^>]*role=\"tab\"[^>]*>", self.page)
        self.assertEqual(len(tabs), 3, "页签数量变了？同步改这条守卫")
        for tag in tabs:
            tid = re.search(r'id="([^"]+)"', tag).group(1)
            ctl = re.search(r'aria-controls="([^"]+)"', tag)
            self.assertIsNotNone(ctl, f"{tid} 缺 aria-controls，读屏无法跳到面板")
            panel = re.search(r'<div class="pane" id="%s"[^>]*>' % ctl.group(1), self.page)
            self.assertIsNotNone(panel,
                                 f"{tid} 的 aria-controls 指向不存在的 {ctl.group(1)}")
            self.assertIn('role="tabpanel"', panel.group(0))
            self.assertIn('aria-labelledby="%s"' % tid, panel.group(0),
                          "面板要能报出自己属于哪个页签")

    def test_single_main_landmark_wrapping_the_panes(self):
        self.assertEqual(len(re.findall(r"<main\b", self.page)), 1,
                         "读屏的「跳到主内容」依赖唯一 main")
        body = self.page[self.page.index("<main"):self.page.index("</main>")]
        for pid in ("pane-news", "pane-releases", "pane-changes", "pane-quotas"):
            self.assertIn('id="%s"' % pid, body, f"{pid} 落在了 main 之外")

    def test_design_tokens_match_light_and_dark_themes(self):
        config = yaml.safe_load((ROOT / "design.qa.yaml").read_text(encoding="utf-8"))
        design = (ROOT / config["design"]["designMd"]).read_text(encoding="utf-8")
        contract = yaml.safe_load(design.split("---", 2)[1])

        def tokens(selector):
            return dict(re.findall(r"--([\w-]+):\s*([^;]+);", self._rule(selector)))

        light = tokens(":root")
        dark = [tokens(':root:not([data-theme="light"])'), tokens(':root[data-theme="dark"]')]
        for name, value in contract["colors"].items():
            for theme in dark if name.endswith("-dark") else [light]:
                self.assertEqual(theme.get(name.removesuffix("-dark")), value, name)
        for name, value in contract["spacing"].items():
            self.assertEqual(light.get(name), value, name)
        for name, value in contract["rounded"].items():
            self.assertEqual(light.get("rd-" + name), value, name)
        self.assertEqual({v for k, v in light.items() if k.startswith("fs-")},
                         {v["fontSize"] for v in contract["typography"].values()})

    def test_font_sizes_stay_on_the_scale(self):
        """字号一律走 --fs-*；半像素值（11.5/12.5/13.5）已清过一轮，不许回来。"""
        off_scale = [ln.strip() for ln in self.style.splitlines()
                     if "font-size:" in ln and "var(--fs-" not in ln]
        self.assertEqual(off_scale, [], "这些字号没落在标度 token 上")
        self.assertFalse(re.search(r"font-size:\s*\d+\.\d+px", self.style),
                         "又引入半像素字号了")
        self.assertGreaterEqual(len(re.findall(r"--fs-\w+:", self.style)), 5,
                                "标度档位定义被删了？")

    def test_controls_are_not_sticky(self):
        """筛选块不许常驻置顶，避免手机端首屏被控件遮挡。"""
        self.assertNotIn("sticky", self._rule(".controls"),
                         "筛选块不许常驻置顶")

    def test_focus_ring_follows_the_contract(self):
        """DESIGN.md 状态口径表：focus-visible = 2px --accent 外描边。

        曾经只有搜索框实现了这条，其余控件全用浏览器默认环——两套并存。
        钉形状不钉措辞：全局 :focus-visible 必须给 accent 描边，
        且不许出现把 outline 抹掉的声明。
        """
        self.assertRegex(self.style,
                         r":focus-visible\s*\{[^}]*outline:\s*2px solid var\(--accent\)")
        self.assertNotIn("outline: none", self.style)
        self.assertNotIn("outline:none", self.style)

    def test_every_css_var_is_defined(self):
        """引用一个不存在的 --token 不会报错，只会让那条声明静默失效。

        写这条的理由是现成的：间距收进 var(--sp-*) 时我引用了未定义的 --sp-1，
        margin-top 直接变成 0，页面看起来"正常"，只有对比像素才会发现。
        """
        defined = set(re.findall(r"(--[\w-]+)\s*:", self.style))
        used = set(re.findall(r"var\((--[\w-]+)\)", self.style))
        self.assertEqual(sorted(used - defined), [],
                         "这些 var() 引用没有对应的 token 定义")

    def test_spacing_and_radius_stay_on_tokens(self):
        """margin/padding/gap/圆角一律走 token；裸 px 只允许出现在 :root 定义里。

        逐条声明检查，不是逐行——一行里常混着 `border: 1px` 与 `letter-spacing`，
        那些本来就不属于间距标度。0 与 1px 放行：前者是清零，后者是发丝内边距。
        """
        body = re.sub(r":root\s*\{.*?\}", "", self.style, flags=re.S)
        offenders = []
        for decl in re.findall(r"([-a-z]+)\s*:\s*([^;{}]+)", body):
            prop, value = decl
            if not re.match(r"^(margin|padding|gap|row-gap|column-gap|border-radius)", prop):
                continue
            for num in re.findall(r"(\d+(?:\.\d+)?)px", value):
                if num not in ("0", "1"):
                    offenders.append("%s: %s" % (prop, value.strip()))
                    break
        self.assertEqual(offenders, [],
                         "又写回裸 px 了，新增间距请从 --sp-* / --rd-* 取")

    def test_capsule_base_is_not_reimplemented(self):
        """胶囊基元只允许 .pill 一处；新胶囊挂 .pill + 角色类，别再抄第五遍。

        去重前 .chip/.vendor/.kind/.qpart/.qp-tag 各写了一遍同一套
        display/圆角/描边/底色/文字色，共 38 条声明。
        """
        owners = []
        for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", self.style):
            if "var(--rd-pill)" in body:
                owners.append(sel.strip().splitlines()[-1].strip())
        self.assertEqual(owners, [".pill"],
                         f"圆角胶囊被重复定义了：{owners}")

    def test_text_is_never_dimmed_with_opacity(self):
        """opacity 压暗文字会在深色底上直接跌破对比度线（.chip .n 就是这么翻车的）。"""
        self.assertNotIn("opacity", self.style,
                         "层级请用 --muted / --chip-fg 表达，不要用透明度")

    def test_every_pane_has_loading_copy(self):
        loading = re.findall(r'data-loading="([^"]+)"', self.page)
        self.assertEqual(len(loading), 4, "每个提示行都要带 loading 文案")

    def test_news_title_opens_reader_directly_and_note_does_not_truncate(self):
        """点击可读新闻标题直接就地打开抽屉（最小费茨成本），且裸 .note 不截断。"""
        row = self.page[self.page.index("function newsRowNode"):
                         self.page.index("function renderNews")]
        self.assertIn("openReader(it.vendorId, it.slug, lang, it.title", row,
                      "点击可读新闻标题应直接打开侧栏阅读抽屉")
        bare = re.search(r"\n\s*\.note\s*\{([^}]*)\}", self.style)
        self.assertIsNotNone(bare, "CSS 里找不到 .note 基元规则")
        self.assertNotIn("text-overflow", bare.group(1),
                         "裸 .note 不得截断——额度异动页的正文靠它")

    def test_news_search_is_debounced(self):
        """搜索全量过滤不能逐键同步渲染，必须走 setTimeout 防抖。"""
        handler = self.page[self.page.index("el.q.addEventListener"):]
        handler = handler[:handler.index("});") + 3]
        self.assertIn("state.q = el.q.value.trim();", handler,
                      "state.q 要同步更新，别的渲染路径才读得到最新查询")
        self.assertRegex(handler, r"setTimeout\([\s\S]*?renderNews",
                         "renderNews 要在 setTimeout 里防抖，不能每键同步跑")

    def test_copy_success_is_announced_to_screen_readers(self):
        """「已复制」只改按钮文案，读屏用户点完得不到任何反馈——必须有 live region。"""
        self.assertRegex(self.page,
                         r'id="copy-status"[^>]*role="status"[^>]*aria-live="polite"',
                         "复制确认要挂在一个 polite status 区上")
        handler = self.page[self.page.index("function copyWithFeedback"):]
        self.assertIn("copy-status", handler, "复制处理器要写入 live region")
        self.assertRegex(handler, r"status\.textContent\s*=\s*''",
                         "回弹时要清空 status，否则连续两次复制不会重新播报")

    def test_view_switch_resets_scroll_into_new_view(self):
        """深滚后切换范围或视图要把新视图滚回顶部。"""
        show = re.search(r"function showScope\([^)]*\)\s*\{(.*?)\n  \}", self.page, re.S)
        body = show.group(1) if show else ""
        self.assertIn("window.scrollTo(0, 0)", body,
                      "深滚后切换范围应回到页面顶部")


class TestBrowsePagePureLogic(unittest.TestCase):
    """浏览页纯逻辑（index.html 内联 <script id="fli-core"> 块）的行为测试经 node 跑。

    页面保持单文件（DESIGN.md 契约），纯逻辑内联、无 DOM 依赖；docs/app.test.mjs 从
    index.html 抽出该块 eval 后真调函数断言返回值，替掉「正则扫源码字符串形状」。
    node 缺失时 skip（本地与 ubuntu CI runner 都自带 node）。经 ci_suite() 的
    「全部−白名单」自动进 CI，无需改 workflow。
    """

    ROOT = ROOT

    @unittest.skipUnless(shutil.which("node"), "需要 node 才能跑核心块行为测试")
    def test_browse_page_core_behavior_passes(self):
        proc = subprocess.run(
            ["node", "--test", "docs/app.test.mjs"],
            cwd=str(self.ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        # 只看 returncode 会把「一条用例都没匹配到」当通过——必须确认真跑了足够用例。
        m = re.search(r"\bpass (\d+)", out)
        self.assertIsNotNone(m, "node --test 没输出 pass 计数（测试文件没被跑到？）")
        self.assertGreaterEqual(int(m.group(1)), 10,
                                f"核心块行为用例应至少 10 条，实得 {m.group(1)}")
        self.assertEqual(proc.returncode, 0, f"核心块行为测试未通过：\n{out}")


class TestIntelChangesFeed(unittest.TestCase):
    """额度/活动变化流：变更日志解析、只出额度事件、README 人工尾部保留。"""

    CHANGELOG = (
        "# 情报变更日志\n\n> 头\n\n"
        "## 2026-09-26\n\n"
        "### Groq Cloud（`groq`）\n"
        "- 摘要：免费层模型换代\n"
        "- `free_models`：A → B\n"
        "- `validity`：C → D\n\n"
        "## 2026-09-20\n\n"
        "### Cohere（`cohere`）\n"
        "- 摘要：试用限速调整\n"
        "- `free_quota`：E → F\n")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_changelog_blocks(self):
        entries = crawler_llm_intel.parse_intel_changelog(self.CHANGELOG)
        self.assertEqual([e["date"] for e in entries], ["2026-09-26", "2026-09-20"])
        self.assertEqual(entries[0]["vendor_id"], "groq")
        self.assertEqual(entries[0]["summary"], "免费层模型换代")
        self.assertEqual(entries[0]["diffs"], [("free_models", "A → B"),
                                               ("validity", "C → D")])

    def test_feed_is_quota_only(self):
        n = crawler_llm_intel.write_intel_changes_feed(
            self.root, self.CHANGELOG, "https://x/feeds")
        self.assertEqual(n, 2, "变化流只收额度/活动变化，不再有模型发布")
        xml = (self.root / crawler_llm_intel.INTEL_CHANGES_FEED).read_text(encoding="utf-8")
        import xml.etree.ElementTree as ET
        items = ET.fromstring(xml).findall("./channel/item")
        # 日期倒序：09-26 Groq、09-20 Cohere，两条都是额度变化
        self.assertIn("额度变化 · Groq", items[0].findtext("title"))
        self.assertIn("额度变化 · Cohere", items[1].findtext("title"))
        self.assertNotIn("新模型", xml, "模型发布不再进变化流（已移到 model-releases.json）")
        self.assertIn("A → B", items[0].findtext("description"))
        guids = [it.findtext("guid") for it in items]
        self.assertEqual(len(set(guids)), 2, "guid 必须稳定且唯一")

    def test_quota_items_link_to_readme_anchor(self):
        n = crawler_llm_intel.write_intel_changes_feed(
            self.root, self.CHANGELOG, "",
            anchors={"groq": "38-groq-cloud-lpu", "cohere": "40-cohere"})
        self.assertEqual(n, 2)
        xml = (self.root / crawler_llm_intel.INTEL_CHANGES_FEED).read_text(encoding="utf-8")
        self.assertIn("#38-groq-cloud-lpu", xml, "额度变化条目应直达 README 厂商档案")
        js = json.loads((self.root / "intel-changes.json").read_text(encoding="utf-8"))
        self.assertEqual(js["items"][0][1], "quota", "伴生 JSON 供浏览页消费，kind 标记类别")

    def test_feed_without_changelog_produces_nothing(self):
        # 首次 AI 采纳前 changelog 不存在：变化流不产出（雷达已移到 model-releases.json）
        n = crawler_llm_intel.write_intel_changes_feed(self.root, "", "")
        self.assertEqual(n, 0)
        self.assertFalse((self.root / crawler_llm_intel.INTEL_CHANGES_FEED).exists(),
                         "无额度条目就不该写空的变化流文件（OPML 据此决定列不列它）")

    def test_opml_lists_changes_feed(self):
        out = self.root / "x.opml"
        crawler_llm_intel.write_opml(out, [], feeds_base="https://x/feeds")
        text = out.read_text(encoding="utf-8")
        self.assertIn("llm-intel-changes.xml", text,
                      "OPML 必须带上「情报变化」组，导入即订到额度变化流")
        # 本地（无 feeds_base）不列 Pages 绝对地址
        out2 = self.root / "y.opml"
        crawler_llm_intel.write_opml(out2, [], feeds_base="")
        self.assertNotIn("llm-intel-changes.xml", out2.read_text(encoding="utf-8"))

    def test_update_readme_preserves_manual_tail(self):
        """END 之后的人工尾部（开发者章节 + 365 页脚）必须在刷新时原样保留。

        旧行为是「END 之后全丢」——布局调整后总表不再是文末，丢尾部会把
        仓库结构 / 更新机制 / 页脚整段吃掉。
        """
        path = self.root / "README.md"
        tail = "\n\n## 仓库结构\n\n表\n\n## 关于 365 开源计划\n\n页脚文本\n"
        path.write_text(
            "头部\n\n" + crawler_llm_intel.README_BEGIN + "\n旧表\n"
            + crawler_llm_intel.README_END + tail, encoding="utf-8")
        wrote = crawler_llm_intel.update_readme(
            path, crawler_llm_intel.README_BEGIN + "\n新表\n"
            + crawler_llm_intel.README_END + "\n", guide_section="")
        self.assertTrue(wrote)
        new = path.read_text(encoding="utf-8")
        self.assertIn("新表", new)
        self.assertNotIn("旧表", new)
        self.assertTrue(new.endswith(tail.lstrip("\n")), "人工尾部必须原样保留")

    def test_update_readme_does_not_accumulate_blank_lines(self):
        """连续刷新 README 时，INTEL END 与人工尾部之间不得反复叠空行。"""
        path = self.root / "README.md"
        tail = "\n\n## 仓库结构\n\n表\n"
        path.write_text(
            "头部\n\n" + crawler_llm_intel.README_BEGIN + "\n旧表\n"
            + crawler_llm_intel.README_END + tail, encoding="utf-8")
        for label in ("第一版", "第二版", "第三版"):
            crawler_llm_intel.update_readme(
                path, crawler_llm_intel.README_BEGIN + f"\n{label}\n"
                + crawler_llm_intel.README_END + "\n", guide_section="")
        new = path.read_text(encoding="utf-8")
        self.assertIn(crawler_llm_intel.README_END + "\n\n## 仓库结构", new)
        self.assertNotIn(crawler_llm_intel.README_END + "\n\n\n", new)


class TestRenderOutputs(unittest.TestCase):
    """render_outputs 只写视图、可重复跑、不碰源。见 CONTRIBUTING.md「生成与验证」。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "llm-news").mkdir(parents=True)
        (self.root / "docs" / "feeds").mkdir(parents=True)
        (self.root / "docs" / "articles" / "vendor_a").mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _fixture_tree(self):
        """1 厂商 3 条归档：1 条有中文译文、1 条只英文、1 条无日期。"""
        (self.root / "llm-news" / "vendor_a.md").write_text(
            "# Vendor A 文章归档\n\n"
            "> 由 `crawler_llm_intel.py` 自动整理，抓取于 **2026-10-15**。\n\n"
            "## 全部文章（共 3 篇，按日期倒序；无日期条目列于最后）\n\n"
            "1. [第一篇中文标题](https://a.com/one)（2026-10-14） <!--orig:First post-->\n"
            "2. [Second post](https://a.com/two)（2026-10-13）\n"
            "3. [无日期条目](https://a.com/three)\n",
            encoding="utf-8")
        zh = ("---\nvendor: vendor_a\ntitle: 第一篇中文标题\noriginal_title: First post\n"
              "url: https://a.com/one\ndate: 2026-10-14\nlang: zh\ncaptured: 2026-10-15\n"
              "extractor: readability-v1\ntranslator: agent\nstatus: translated\n"
              "body_sha: 000000000000\n---\n\n# 第一篇中文标题\n\n这是中文正文，够长以便断言。\n")
        (self.root / "docs" / "articles" / "vendor_a" / "one.md").write_text(
            zh, encoding="utf-8", newline="\n")
        en = ("---\nvendor: vendor_a\ntitle: First post\noriginal_title: First post\n"
              "url: https://a.com/one\ndate: 2026-10-14\nlang: en\ncaptured: 2026-10-15\n"
              "extractor: readability-v1\nstatus: ok\nbody_sha: 111111111111\n---\n\n"
              "# First post\n\nEnglish body text here.\n")
        (self.root / "docs" / "articles" / "vendor_a" / "one.en.md").write_text(
            en, encoding="utf-8", newline="\n")
        bodies = {"vendor_a\thttps://a.com/one": {
            "slug": "aaa111", "en_path": "docs/articles/vendor_a/one.en.md",
            "zh_path": "docs/articles/vendor_a/one.md", "en_status": "ok",
            "zh_status": "translated", "translator": "agent", "title": "第一篇中文标题",
            "date": "2026-10-14", "captured": "2026-10-15", "body_sha": "111111111111",
            "src_lang": "en"}}
        (self.root / "docs" / "feeds" / "bodies.json").write_text(
            json.dumps({"count": 1, "bodies": bodies}, ensure_ascii=False, indent=2),
            encoding="utf-8", newline="\n")

    def _render(self):
        vendors = [{"id": "vendor_a", "brand": "Vendor A", "homepage": "https://a.com"}]
        intel = crawler_llm_intel.rebuild_intel_from_disk(vendors, {}, {}, self.root / "llm-news")
        return crawler_llm_intel.render_outputs(
            self.root, intel, feeds_base="https://x.test/feeds", all_vendors=vendors, reviews={})

    def test_writes_views_and_returns_counts(self):
        self._fixture_tree()
        out = self._render()
        self.assertIsInstance(out, dict)
        for k in ("news_md_changed", "rss_files", "rss_items", "rss_changed",
                  "rss_future_excluded", "rss_other_excluded", "releases",
                  "releases_changed",
                  "changes", "opml_feeds", "quotas_count", "quotas_changed"):
            self.assertIn(k, out, f"返回契约缺键 {k}")
        self.assertTrue((self.root / "docs" / "feeds" / "articles.json").exists())
        self.assertTrue((self.root / "llm-news-feeds.opml").exists())
        self.assertGreater(out["rss_items"], 0,
                           "夹具应产出条目，否则后面的断言都是空集蒙绿")

    def test_picks_include_vendors_without_news(self):
        """无新闻源的首选在磁盘重排后仍须留在图中。"""
        vendors = [{"id": "demo_pick", "brand": "Demo Pick", "homepage": "https://pick.test"}]
        with mock.patch.dict(provider_profiles.PROVIDER_PROFILES, {
            "demo_pick": {"display_name": "Demo Pick", "category": "domestic"}
        }), mock.patch.dict(provider_profiles.GUIDE_META, {
            "demo_pick": {"pick": "每日免费额度", "tiers": ["recurring"]}
        }):
            crawler_llm_intel.render_outputs(
                self.root, [], feeds_base="https://x.test/feeds", all_vendors=vendors, reviews={})
        svg = (self.root / crawler_llm_intel.TOP_PICKS_SVG).read_text(encoding="utf-8")
        self.assertIn("Demo Pick", svg)
        self.assertIn("先注册这 1 个", svg)

    def test_idempotent_second_run_changes_nothing(self):
        self._fixture_tree()
        self._render()
        before = {p.relative_to(self.root).as_posix():
                  hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in self.root.rglob("*") if p.is_file()}
        self._render()
        after = {p.relative_to(self.root).as_posix():
                 hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after, "G5 幂等：第二次渲染不得改写任何文件")

    def test_render_only_rebuilds_cold_from_saved_news_pages(self):
        self._fixture_tree()
        (self.root / "llm-intel.yaml").write_text(
            "vendors:\n"
            "  - {id: vendor_a, brand: Vendor A, homepage: 'https://a.com'}\n"
            "sources:\n"
            "  - {vendor_id: vendor_a, type: blog, url: 'https://a.com/blog'}\n"
            "  - {vendor_id: vendor_a, type: news, url: 'https://a.com/news'}\n",
            encoding="utf-8")
        crawler = crawler_llm_intel
        snapshots = crawler.SnapshotState(self.root)
        snapshots.update_news_pages([
            crawler.VendorIntel("vendor_a", "Vendor A", "https://a.com", [],
                               news_pages=[
                                   crawler.PageResult("https://a.com/blog", "blog", ok=True,
                                                      final_url="https://a.com/en/blog",
                                                      feeds=["https://a.com/feed.xml"]),
                                   crawler.PageResult("https://a.com/news", "news", error="HTTP 503"),
                               ])
        ], full_run=True)
        snapshots.save({"vendor_a"}, full_run=True)
        state = snapshots.path.read_bytes()
        with mock.patch.object(crawler, "_repo_root", return_value=self.root), \
                mock.patch.object(crawler, "load_original_titles",
                                  side_effect=AssertionError("新格式须直接使用归档和快照")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(crawler.main(["--render-only", "--feeds-base", "https://x.test/feeds"]), 0)
        self.assertEqual(snapshots.path.read_bytes(), state)
        opml = (self.root / "llm-news-feeds.opml").read_text(encoding="utf-8")
        self.assertIn('xmlUrl="https://a.com/feed.xml" htmlUrl="https://a.com/en/blog"', opml)
        news = (self.root / "llm-news-feeds.md").read_text(encoding="utf-8")
        self.assertIn("抓取失败：HTTP 503", news)
        article_index = json.loads((self.root / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        self.assertIn("First post", article_index["articles"][0])

    def test_render_never_writes_sources(self):
        """G6：渲染前后源层文件的哈希集合必须完全一致。

        产出层允许读源、不允许写源。今天 `--rebuild-only` 实测把 deepseek 归档从
        46 行折到 42 行（影子折叠属抓取路径的判据），于是「重排一次产物」也得人工
        判断那几行 diff 是折叠还是丢数据 —— 本闸就是防止 render 这条路径重新长出写源能力。

        集合必须含 `llm-intel-state.json` 与 `README.md`：`render_outputs` 的契约注释
        把这两个路径也列进了「一律不碰」，只钉归档与 bodies.json 时契约是空喊的
        （state 文件被改名/清空就是这么漏过去的）。缺失文件记 `None`，于是「凭空出现」
        与「凭空消失」同样判红。
        """
        self._fixture_tree()

        def snapshot():
            out = {p.relative_to(self.root).as_posix():
                   hashlib.sha256(p.read_bytes()).hexdigest()
                   for d in ("llm-news", "docs/articles")
                   for p in (self.root / d).rglob("*") if p.is_file()}
            for rel in ("docs/feeds/bodies.json", "llm-intel-state.json", "README.md",
                        crawler_llm_intel.DIGEST_CURATIONS_FILE,
                        crawler_llm_intel.DIGEST_SCORES_FILE):
                p = self.root / rel
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
            return out

        before = snapshot()
        self.assertGreater(len(before), 3, "夹具必须有源文件，否则本闸是空转")
        self._render()
        self.assertEqual(snapshot(), before, "render_outputs 写了源层文件")

    def test_render_only_on_corrupt_state_refuses_instead_of_wiping_quotas(self):
        """state 损坏 + `--render-only`：必须非零退出，且**不动**源文件、不重排产物。

        这条是被真实事故钉出来的：`SnapshotState.__init__` 过去在构造期就把损坏的
        `llm-intel-state.json` 改名成 `.corrupt-<date>`，而 `--render-only` 根本不调
        `save()` —— 源文件于是被删掉且永不重建；同时 `reviews` 读成空表，
        `quotas.json` 被「已刷新」成全部厂商核查日期为空（实测 56/70 → 0/70），CI 照常
        exit 0 提交，第二天变化检测整片失效。

        本闸钉四件事：退出码为 2、`llm-intel-state.json` 原地未动（既没被改名也没消失）、
        `quotas.json` 一字未改、不产生 `.corrupt` 备份。少任何一件都说明「源层坏了就停下
        来」没做到。走 `main()` 而不是直接调 `render_outputs()`：事故发生在 `main()` 的
        装配顺序里（构造 SnapshotState 在 disk_only 分支之前），只测 `render_outputs()`
        根本碰不到 —— 上一版 G6 就是这么漏过去的。
        """
        self._fixture_tree()
        real_root = crawler_llm_intel._repo_root()
        shutil.copy(real_root / "llm-intel.yaml", self.root / "llm-intel.yaml")
        state = self.root / "llm-intel-state.json"
        state.write_text("{ this is not json", encoding="utf-8", newline="\n")
        quotas = self.root / "docs" / "feeds" / "quotas.json"
        good_quotas = json.dumps({"count": 1, "vendors": [
            {"id": "vendor_a", "brand": "Vendor A", "reviewed": "2026-10-01"}]},
            ensure_ascii=False, indent=2)
        quotas.write_text(good_quotas, encoding="utf-8", newline="\n")
        state_before = state.read_bytes()

        with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=self.root), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = crawler_llm_intel.main(["--render-only"])

        self.assertEqual(rc, 2, "源层损坏时 --render-only 必须以 2 退出，不许 exit 0 提交垃圾")
        self.assertTrue(state.exists(), "损坏的 state 原地保留，不许被改名/删除")
        self.assertEqual(state.read_bytes(), state_before, "损坏的 state 内容不许被改动")
        self.assertEqual(quotas.read_text(encoding="utf-8"), good_quotas,
                         "退出前不许拿空 reviews 重排 quotas.json")
        self.assertFalse(any(p.name.startswith("llm-intel-state.json.corrupt")
                             for p in self.root.iterdir()),
                         "不落盘的模式不许产生 .corrupt 备份（存档与重建成对）")

    def test_render_only_flag_is_wired(self):
        """旗标本身：存在、独立于 --rebuild-only（不在测试里真跑，避免重写真仓库产物）。"""
        args = crawler_llm_intel.build_arg_parser().parse_args(["--render-only"])
        self.assertTrue(args.render_only)
        self.assertFalse(args.rebuild_only, "两个旗标各自独立，不得互相隐含")
        args2 = crawler_llm_intel.build_arg_parser().parse_args(["--rebuild-only"])
        self.assertTrue(args2.rebuild_only)
        self.assertFalse(args2.render_only)

    def test_render_only_is_mutually_exclusive_with_crawl_flags(self):
        """render 不联网：与 --only / --no-news / 核查导包互斥。

        `main()` 在这些校验里是先打印 fatal 再 `return 2`，走不到任何写盘分支，
        所以这条测试无副作用（真跑一次不动源留给手工核验）。
        """
        for extra in (["--only", "openai"], ["--no-news"],
                      ["--review-export"], ["--review-apply"]):
            with self.subTest(extra=extra):
                with contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    rc = crawler_llm_intel.main(["--render-only"] + extra)
                self.assertEqual(rc, 2, f"--render-only 应与 {extra} 互斥")


class TestRssExclusionAccounting(unittest.TestCase):
    """订阅流「没进 feed」的账要按原因分开记。

    2026-10-15 实测：那条 warn 天天喊「N 条因发布日期晚于今天被排除…建议核查」，
    而当时全库晚于今天的日期是 0 条 —— 77 条其实是 63 条合成 `#锚点` 剔除
    （canonical-only 厂商）加 14 条同标题折叠，两类都是判据本身要的。
    一个骗人的数字每轮都会把人（和 agent）派去查不存在的队列。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "llm-news").mkdir()
        (self.root / "docs" / "feeds").mkdir(parents=True)
        (self.root / "docs" / "articles").mkdir()
        (self.root / "docs" / "feeds" / "bodies.json").write_text(
            json.dumps({"count": 0, "bodies": {}}, ensure_ascii=False),
            encoding="utf-8")
        self.addCleanup(self.temp_dir.cleanup)

    def _render(self, arts, vendor_id="deepseek"):
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand="DeepSeek", homepage="https://d.com",
            products=[], all_news_articles=arts)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), \
                contextlib.redirect_stderr(io.StringIO()):
            out = crawler_llm_intel.render_outputs(
                self.root, [intel], feeds_base="https://x.test/feeds",
                all_vendors=[{"id": vendor_id, "brand": "DeepSeek"}], reviews={})
        return out, buf.getvalue()

    def test_synthetic_anchor_drop_is_not_counted_as_future_date(self):
        """canonical-only 厂商的**合成**锚点行不得冒名「未来日期」；真实页内锚照留。"""
        self.assertIn("deepseek", crawler_llm_intel.NEWS_CANONICAL_ONLY_VENDORS,
                      "夹具前提：deepseek 走 canonical-only，合成锚点必被剔")
        arts = [
            crawler_llm_intel.Article(
                title="Synthetic", url="https://d.com/updates#d-2025-05-28-1",
                date="2025-05-28"),
            crawler_llm_intel.Article(
                title="Section", url="https://d.com/updates#%E9%94%9A",
                date="2025-05-29"),
            crawler_llm_intel.Article(
                title="Direct", url="https://d.com/updates", date="2025-05-27"),
        ]
        out, text = self._render(arts)
        self.assertEqual(out["rss_future_excluded"], 0,
                         "没有任何晚于今天的日期，这个数必须是 0")
        self.assertEqual(out["rss_other_excluded"], 1,
                         "只剔合成锚点；真实页内锚不算剔除")
        urls = [r[1] for r in json.loads(
            (self.root / "docs" / "feeds" / "articles.json").read_text(encoding="utf-8"))["articles"]]
        self.assertIn("https://d.com/updates#%E9%94%9A", urls, "真实页内锚要进索引")
        self.assertNotIn("https://d.com/updates#d-2025-05-28-1", urls, "合成锚点不进索引")
        self.assertNotIn("晚于今天", text, "零未来日期时不该出现这句话")
        self.assertNotIn("建议核查", text, "没有真日期问题就别派活")

    def test_real_future_date_still_warns(self):
        """反面对照：真有一个未来日期时告警必须响，别把修文案变成静音。"""
        arts = [
            crawler_llm_intel.Article(
                title="日期写错", url="https://d.com/future", date="2099-12-10"),
            crawler_llm_intel.Article(
                title="正常", url="https://d.com/ok", date="2025-05-27"),
        ]
        out, text = self._render(arts)
        self.assertEqual(out["rss_future_excluded"], 1)
        self.assertIn("晚于今天", text)
        self.assertIn("建议核查", text)


class TestIndexMatchesArchives(unittest.TestCase):
    """G1/G2：docs/feeds/articles.json 是归档的视图，标题与日期不得滞后。

    这条闸抓的是 2026-10-15 那次事故：34 条已在归档里冻成中文的标题，索引里还是英文，
    页面与 feed 因此显示旧文案，而当天门禁 512 全绿 —— 没有任何检查能发现「产物比源旧」。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "llm-news").mkdir(parents=True)
        (self.root / "docs" / "feeds").mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _write(self, arch_title, idx_title, date="2026-10-14"):
        (self.root / "llm-news" / "vendor_a.md").write_text(
            "## 全部文章（共 1 篇）\n\n"
            f"1. [{arch_title}](https://a.com/one)（{date}） <!--orig:First post-->\n",
            encoding="utf-8", newline="\n")
        (self.root / "docs" / "feeds" / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title",
                       "slug", "readable", "langs", "link"],
            "articles": [[idx_title, "https://a.com/one", "vendor_a", date,
                          "First post", "aaa111", "1", "both", ""]],
        }, ensure_ascii=False), encoding="utf-8", newline="\n")

    def test_matches_when_in_sync(self):
        self._write("第一篇中文标题", "第一篇中文标题")
        self.assertEqual(crawler_llm_intel.verify_index_matches_archives(self.root), [])

    def test_stale_title_is_caught(self):
        self._write("第一篇中文标题", "First post")
        errs = crawler_llm_intel.verify_index_matches_archives(self.root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("First post", errs[0])

    def test_archive_writer_freezes_display_title_for_index(self):
        """归档写出的可见标题必须回填成同一份 display_title，索引不再重翻。"""
        v = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="", products=[])
        v.all_news_articles = [crawler_llm_intel.Article(
            title="English title", url="https://a.com/one", date="2026-10-14")]
        v.news_articles = list(v.all_news_articles)
        crawler_llm_intel.write_news_archives(
            self.root / "llm-news", [v],
            title_polish=lambda _brand, _titles: {"English title": "中文标题"})
        art = v.all_news_articles[0]
        self.assertEqual(art.display_title, "中文标题")
        self.assertEqual(crawler_llm_intel.article_title_zh(art), "中文标题")
        self.assertIn("[中文标题]", (self.root / "llm-news" / "vendor_a.md")
                      .read_text(encoding="utf-8"))
        crawler_llm_intel.write_rss_feeds(self.root / "docs" / "feeds", [v], base_url="")
        idx = json.loads((self.root / "docs" / "feeds" / "articles.json")
                         .read_text(encoding="utf-8"))
        self.assertEqual(idx["articles"][0][0], "中文标题",
                         "索引必须复用归档那一次算出的 display_title")

    def test_rebuild_uses_archive_visible_title_as_display(self):
        """--render-only 重建时索引取归档可见标题，不重新机翻。"""
        (self.root / "llm-news" / "vendor_a.md").write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [中文标题](https://a.com/zh)（2026-10-14） <!--orig:English title-->\n"
            "2. [English title](https://a.com/en)（2026-10-14）\n",
            encoding="utf-8", newline="\n")
        intel = crawler_llm_intel.rebuild_intel_from_disk(
            [{"id": "vendor_a", "brand": "Vendor A", "homepage": "", "products": []}],
            {}, {}, self.root / "llm-news")
        arts = {a.url: a for a in intel[0].all_news_articles}
        self.assertEqual(arts["https://a.com/zh"].display_title, "中文标题")
        self.assertEqual(arts["https://a.com/en"].display_title, "English title")
        self.assertEqual(crawler_llm_intel.article_title_zh(arts["https://a.com/zh"]),
                         "中文标题")

    def test_stale_date_is_caught(self):
        self._write("第一篇中文标题", "第一篇中文标题", date="2026-10-14")
        p = self.root / "docs" / "feeds" / "articles.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["articles"][0][3] = "2026-10-01"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8", newline="\n")
        errs = crawler_llm_intel.verify_index_matches_archives(self.root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("date", errs[0])

    def test_row_absent_from_index_is_left_to_coverage_guard(self):
        """只比对两边都有的行：收录口径归 G3，别在这里重复实现一遍互相掩盖。"""
        self._write("第一篇中文标题", "第一篇中文标题")
        p = self.root / "docs" / "feeds" / "articles.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["articles"] = []
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8", newline="\n")
        self.assertEqual(crawler_llm_intel.verify_index_matches_archives(self.root), [])

    def test_committed_index_matches_committed_archives(self):
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/articles.json").exists():
            self.skipTest("仓库无 articles.json，跳过实产物校验")
        errs = crawler_llm_intel.verify_index_matches_archives(repo)
        self.assertEqual(errs, [], f"索引与归档不同步（忘了 --render-only？）：{errs[:5]}")
        rows = json.loads((repo / "docs/feeds/articles.json")
                          .read_text(encoding="utf-8"))["articles"]
        self.assertGreater(len(rows), 3000, "实产物扫描没覆盖到语料规模，形状证人失败")


class TestFeedCarriesTranslatedBodies(unittest.TestCase):
    """G4：已译条目进入中文 RSS 时必须带全文或超限降级后的摘要。

    2026-10-15 的实测反例：Higgsfield 那条在合并流里只有 title/link/guid（456 字节），
    因为 RSS 由 crawler 生成、而中文正文在它之后两步才落盘。CI 把 render 挪到正文
    步骤之后 + 这条闸，「正文晚一天」才不会再静默发生。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "docs" / "feeds").mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _write(self, items_xml, translated_url="https://a.com/one"):
        (self.root / "docs" / "feeds" / "llm-news-vendor_a.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>'
            + items_xml + '</channel></rss>', encoding="utf-8", newline="\n")
        bodies = {"vendor_a\t" + translated_url: {
            "slug": "aaa111", "en_path": "", "zh_path": "docs/articles/vendor_a/one.md",
            "en_status": "", "zh_status": "translated", "translator": "agent",
            "title": "第一篇", "date": "2026-10-14", "captured": "2026-10-15",
            "body_sha": "", "src_lang": "zh"}}
        (self.root / "docs" / "feeds" / "bodies.json").write_text(
            json.dumps({"count": len(bodies), "bodies": bodies}, ensure_ascii=False),
            encoding="utf-8", newline="\n")

    def _item(self, url, body="", guid=None):
        guid_xml = f"<guid isPermaLink=\"true\">{guid}</guid>" if guid else ""
        return (f"<item><title>第一篇</title><link>{url}</link>{guid_xml}{body}</item>")

    def test_translation_registered_under_guid_only_still_flags(self):
        """台账按 `art.url`（= `<guid>`）建键，`<link>` 取 `art.link` —— 两者不同时也要查得到。

        `_rss_item` 的 `<link>` 是 `art.link or art.url`，`--backfill-links` 那批条目
        两者不同（实测已提交产物里 58 个 item guid≠link、48 个涉及已译条目）。只认
        `<link>` 时本闸拿的是另一把钥匙，对这些条目整片失明。
        """
        self._write(self._item("https://a.com/one", guid="https://a.com/real#frag")
                    + self._item("https://a.com/other",
                                 "<content:encoded><![CDATA[<p>正文</p>]]></content:encoded>"),
                    translated_url="https://a.com/real#frag")
        errs = crawler_llm_intel.verify_feed_bodies(self.root)
        self.assertEqual(len(errs), 1, f"按 guid 也必须查到缺全文的那条：{errs}")
        self.assertIn("content:encoded", errs[0])

    def test_item_with_translation_must_carry_full_text(self):
        """同源的新条目缺全文时必须报警。"""
        self._write(self._item("https://a.com/one")
                    + self._item("https://a.com/other",
                                 "<content:encoded><![CDATA[<p>有全文</p>]]></content:encoded>"))
        errs = crawler_llm_intel.verify_feed_bodies(self.root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("content:encoded", errs[0])
        self.assertIn("https://a.com/one", errs[0])

    def test_item_with_content_passes(self):
        self._write(self._item("https://a.com/one",
                               "<content:encoded><![CDATA[<p>正文</p>]]></content:encoded>"))
        self.assertEqual(crawler_llm_intel.verify_feed_bodies(self.root), [])

    def test_untranslated_item_is_not_required_to_have_body(self):
        """只等中文正文的行（台账没有 / 未 translated）不该报警，否则闸门会挡住巡检。"""
        self._write(self._item("https://a.com/two"))
        self.assertEqual(crawler_llm_intel.verify_feed_bodies(self.root), [])

    def test_whole_source_without_content_is_not_an_rss_summary(self):
        self._write(self._item("https://a.com/one") + self._item("https://a.com/two"))
        self.assertEqual(len(crawler_llm_intel.verify_feed_bodies(self.root)), 1)

    def test_empty_encoded_content_is_rejected(self):
        self._write(self._item("https://a.com/one", "<content:encoded> </content:encoded>"))
        self.assertEqual(len(crawler_llm_intel.verify_feed_bodies(self.root)), 1)

    def test_degraded_feed_keeps_valid_summary(self):
        url = "https://a.com/one"
        summary = crawler_llm_intel._summarize_html("<p>" + "正文" * 400 + "</p>", url, limit=100)
        article = crawler_llm_intel.Article(title="第一篇", url=url)
        self._write(crawler_llm_intel._rss_item(article, "第一篇", content_html=summary))
        self.assertEqual(crawler_llm_intel.verify_feed_bodies(self.root), [])

    def test_english_mirror_is_out_of_scope_here(self):
        """英文镜像的全文来自 `en_path`，是另一条判据；本闸只管中文版。"""
        (self.root / "docs" / "feeds" / "llm-news-vendor_a.en.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            + self._item("https://a.com/one") + '</channel></rss>',
            encoding="utf-8", newline="\n")
        self._write(self._item("https://a.com/one",
                               "<content:encoded><![CDATA[x]]></content:encoded>"))
        self.assertEqual(crawler_llm_intel.verify_feed_bodies(self.root), [])

    def test_committed_feeds_carry_translated_bodies(self):
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/bodies.json").exists():
            self.skipTest("仓库无语料台账，跳过实产物校验")
        errs = crawler_llm_intel.verify_feed_bodies(repo)
        self.assertEqual(errs, [], f"feed 缺全文（正文步骤之后没重排？）：{errs[:5]}")
        xmls = list((repo / "docs/feeds").glob("llm-news-*.xml"))
        self.assertGreater(len(xmls), 20, "实产物扫描没覆盖到 feed 规模，形状证人失败")


class TestIndexCoverageIndependent(unittest.TestCase):
    """G3：归档里没进索引的每一行，都必须能用**已记录的成因**解释。

    判据在测试里独立实现，不调产出层代码 —— 用实现验证实现等于没验证。
    成因清单来自 2026-10-15 的一次实测：归档 3831 行、索引 3750 行，缺的 77 行
    逐条归类后是 63 条 `NEWS_CANONICAL_ONLY_VENDORS` 的合成锚点 + 14 条同标题折叠，
    **零条无解释**。所以本闸断言的是「无解释的缺失必须为 0」，而不是去复算收录条数上限
    （复算上限会把截窗规则抄第二遍，两边一起错就查不出来）。

    源站提前刊出的明日文章也属合法排除：入口为时区容差保留明日日期，归档照存，
    索引与 RSS 则等到发布日期才收录。2026-11-11 OpenAI RSS 的 Gilbert + Tobin
    条目触发过这类误报；到发布当天仍缺失时，本闸必须重新报警。
    """

    def _missing_without_explanation(self, repo):
        idx = repo / "docs/feeds/articles.json"
        data = json.loads(idx.read_text(encoding="utf-8"))
        fields = data["fields"]
        i_u, i_t = fields.index("url"), fields.index("title")
        have = {crawler_llm_intel._article_key(r[i_u]) for r in data["articles"]}
        rows = []
        for arch in sorted((repo / "llm-news").glob("*.md")):
            for art in crawler_llm_intel.parse_archived_articles(arch):
                rows.append((arch.stem, art.url, art.zh_title or art.title, art.title, art.date))

        def alias(s: str) -> str:
            # 产出层的折叠键是「空白折叠 + casefold」（见 _dedup_same_title 的 aliases）；
            # 守卫若按逐字比较，`Introducing The...` 与 `Introducing the...` 这类
            # 大小写差异就会被误报成漏收（实测 Fireworks 旧/新 URL 同一篇）。
            return re.sub(r"\s+", " ", s or "").strip().casefold()

        # 已索引行的「显示标题」与「英文原文」两个别名集合：产出层按标题折叠时
        # 两个别名任一命中即同一篇（见 _dedup_same_title 与 _rss_articles 的说明）。
        indexed_disp = {(vid, alias(disp)) for vid, _u, disp, _en, _date in rows
                        if disp and crawler_llm_intel._article_key(_u) in have}
        indexed_en = {(vid, alias(en)) for vid, _u, _disp, en, _date in rows
                      if en and crawler_llm_intel._article_key(_u) in have}
        bad = []
        today = datetime.now().strftime("%Y-%m-%d")
        for vid, url, disp, en, day in rows:
            if crawler_llm_intel._article_key(url) in have:
                continue
            if day and day > today:
                continue                      # 归档保留未来日期，索引等到发布日期才收录
            # Independently verify that the raw Markdown format alternate has
            # its corresponding official HTML article in the index. Missing
            # both is still an unexplained gap, not a permissible suppression.
            if (vid == "deepseek" and re.fullmatch(
                    r"https://api-docs\.deepseek\.com/(?:zh-cn/)?news/news[0-9]+\.md", url)
                    and crawler_llm_intel._article_key(url[:-3]) in have):
                continue
            # These are exact navigation headings, not unreadable articles. Their
            # historical traces remain in the archive, but not the public index.
            if "#" in url and any(alias(title) in {
                    "在此页面上", "on this page", "想找更早的更新日志？", "想找更早的更新日志?",
                    "想找更早的更新日志", "looking for older changelogs?", "looking for older changelogs"}
                    for title in (disp, en)):
                continue
            if "#" in url and vid in crawler_llm_intel.NEWS_CANONICAL_ONLY_VENDORS:
                continue                      # 这几家只收规范直链（源码里明写的口径）
            if (vid, alias(disp)) in indexed_disp or (en and (vid, alias(en)) in indexed_en):
                # 同标题（或同英文原文）的那条已在索引里 = 产出层的「两份真实来源」折叠。
                # 成因 (c) 是 2026-10-15 实测补的：ai21 的 `spend-isnt-going-down-what-now/`
                # 与 `…-gated/` 英文原文逐字相同，前一条因此不进索引——那是既定折叠，
                # 不是漏收。判据只认「索引里真有同一别名」，不放宽成「看起来像重复」。
                continue
            bad.append(f"{vid}: {disp[:36]!r} 既非合成锚点、索引里也没有同名或同原文的条目")
        return bad, len(data["articles"]), len(rows)

    def test_committed_index_has_no_unexplained_gap(self):
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/articles.json").exists():
            self.skipTest("仓库无 articles.json，跳过实产物校验")
        bad, n_index, n_arch = self._missing_without_explanation(repo)
        self.assertEqual(bad, [], f"{len(bad)} 条归档行无成因地消失在索引里：{bad[:5]}")
        self.assertGreater(n_arch, n_index,
                           "形状证人：归档必须比索引多，否则本闸是空转")
        self.assertGreater(n_index, 3000, "形状证人：索引必须真有规模")

    def test_deepseek_format_alternate_requires_canonical_article_in_index(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir()
            (root / "docs/feeds").mkdir(parents=True)
            canonical = "https://api-docs.deepseek.com/zh-cn/news/news260424"
            (root / "llm-news/deepseek.md").write_text(
                f"## 全部文章（共 2 篇）\n\n1. [打开 Markdown]({canonical}.md)\n"
                f"2. [正式新闻]({canonical})\n", encoding="utf-8")
            index = {"fields": ["title", "url"], "articles": [["正式新闻", canonical + "/"]]}
            path = root / "docs/feeds/articles.json"
            path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(self._missing_without_explanation(root)[0], [])
            index["articles"] = []
            path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
            bad, _, _ = self._missing_without_explanation(root)
            self.assertEqual(len(bad), 2)

    def test_bites_when_a_legit_row_disappears_from_index(self):
        """破坏验证：把一条无锚点、标题唯一的归档行从索引里删掉，必须报出来。"""
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/articles.json").exists():
            self.skipTest("仓库无 articles.json")
        data = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        fields = data["fields"]
        i_u = fields.index("url")
        legit = [r for r in data["articles"]
                 if "#" not in r[i_u] and r[i_u].startswith("https://openai.com/")]
        self.assertTrue(legit, "夹具需要一条 openai 的无锚点行")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            (root / "docs" / "feeds").mkdir(parents=True)
            for p in (repo / "llm-news").glob("*.md"):
                (root / "llm-news" / p.name).write_text(
                    p.read_text(encoding="utf-8"), encoding="utf-8")
            victim = legit[0]
            victim_disp = victim[fields.index("title")]
            victim_orig = (victim[fields.index("original_title")]
                           if "original_title" in fields else "")
            data["articles"] = [r for r in data["articles"] if r is not victim]
            (root / "docs" / "feeds" / "articles.json").write_text(
                json.dumps(data, ensure_ascii=False), encoding="utf-8")
            bad, _, _ = self._missing_without_explanation(root)
        self.assertTrue(bad, "删掉一条合法行后必须报出缺失，否则这条闸是空转")
        self.assertTrue(
            any(victim_disp[:12] in b or (victim_orig and victim_orig[:12] in b)
                for b in bad),
            f"报告必须指名被删的那条（显示或原文；{victim_disp[:20]!r}）：{bad[:3]}")

    def test_case_only_alias_explains_old_url_row(self):
        """同一英文标题只有大小写差异、URL 不同 → 产出层已按标题折叠，守卫不能误报。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            (root / "docs" / "feeds").mkdir(parents=True)
            idx = {
                "fields": ["title", "url", "vendor", "date", "original_title"],
                "articles": [["Introducing the Index", "https://v.example/new",
                              "vendor_a", "", "Introducing the Index"]],
            }
            (root / "docs" / "feeds" / "articles.json").write_text(
                json.dumps(idx, ensure_ascii=False), encoding="utf-8", newline="\n")

            def write_arch(old_title):
                (root / "llm-news" / "vendor_a.md").write_text(
                    "## 全部文章（共 2 篇）\n\n"
                    f"1. [{old_title}](https://v.example/old)\n"
                    "2. [Introducing the Index](https://v.example/new)\n",
                    encoding="utf-8", newline="\n")

            write_arch("Introducing The Index")
            bad, n_index, n_arch = self._missing_without_explanation(root)
            self.assertEqual(n_arch, 2)
            self.assertEqual(n_index, 1)
            self.assertEqual(bad, [], "大小写不同的同名条目已被产出层折叠，不该报漏收")
            # 反面对照：真正不同的标题必须仍被报出，别把大小写折叠当万能解释。
            write_arch("A Different Index")
            bad, _, _ = self._missing_without_explanation(root)
            self.assertTrue(any("A Different Index" in b for b in bad), bad)

    def test_future_dated_archive_waits_until_publication_day(self):
        """RSS 提前一天刊出：归档保留、索引暂缓；到当天仍缺失就必须报警。"""
        class Clock(datetime):
            current = datetime(2026, 11, 11, 10)

            @classmethod
            def now(cls, tz=None):
                return cls.current

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            title = "Gilbert + Tobin rethinks the business of law with AI"
            url = "https://openai.com/index/gilbert-tobin-sam-nickless"
            xml = (f"<rss><channel><item><title>{title}</title><link>{url}</link>"
                   "<pubDate>Thu, 12 Nov 2026 00:00:00 GMT</pubDate>"
                   "</item></channel></rss>")
            with mock.patch.object(crawler_llm_intel, "datetime", Clock), \
                    mock.patch(f"{__name__}.datetime", Clock), \
                    mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    mock.patch.object(crawler_llm_intel, "translate_to_zh", side_effect=lambda s: s):
                v = crawler_llm_intel.VendorIntel(
                    vendor_id="openai", brand="OpenAI", homepage="", products=[],
                    all_news_articles=crawler_llm_intel.parse_feed_xml(xml, url))
                crawler_llm_intel.write_news_archives(root / "llm-news", [v])
                feeds = root / "docs" / "feeds"
                crawler_llm_intel.write_rss_feeds(feeds, [v])
                bad, n_index, n_arch = self._missing_without_explanation(root)
                self.assertEqual((n_index, n_arch), (0, 1))
                self.assertEqual(bad, [], "明天发布的归档行暂不入索引是合法排除")

                # 日期一到，旧索引的缺失必须重新报出，不能永久豁免这条文章。
                Clock.current = datetime(2026, 11, 12, 10)
                bad, _, _ = self._missing_without_explanation(root)
                self.assertEqual(len(bad), 1, bad)
                self.assertIn(title[:36], bad[0])
                crawler_llm_intel.write_rss_feeds(feeds, [v])
                bad, n_index, n_arch = self._missing_without_explanation(root)
                self.assertEqual((bad, n_index, n_arch), ([], 1, 1))

                # 已发布和无日期条目均须入索引；真实丢失不能借未来日期豁免。
                for day in ("2026-11-11", "2026-11-12", ""):
                    with self.subTest(date=day):
                        (root / "llm-news" / "openai.md").write_text(
                            f"1. [{title}]({url})" + (f"（{day}）" if day else "") + "\n",
                            encoding="utf-8", newline="\n")
                        (feeds / "articles.json").write_text(json.dumps({
                            "fields": ["title", "url", "vendor", "date", "original_title"],
                            "articles": [],
                        }), encoding="utf-8", newline="\n")
                        bad, _, _ = self._missing_without_explanation(root)
                        self.assertEqual(len(bad), 1, bad)



if __name__ == "__main__":
    unittest.main()
