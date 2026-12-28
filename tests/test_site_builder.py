"""Tests for site_builder: static SEO/GEO pages, robots/sitemap, idempotency, and index markers."""

import hashlib
import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from unittest import mock

import site_builder


@dataclass
class _Art:
    title: str
    url: str
    date: str = ""
    zh_title: str = ""
    display_title: str = ""
    link: str = ""


@dataclass
class _Vendor:
    vendor_id: str
    brand: str
    homepage: str = ""
    news_pages: list = field(default_factory=list)
    all_news_articles: list = field(default_factory=list)


class TestSiteBuilderIsolated(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.docs = Path(self.tmp.name) / "docs"
        (self.docs / "feeds").mkdir(parents=True)
        (self.docs / "digests" / "weekly").mkdir(parents=True)
        (self.docs / "digests" / "monthly").mkdir(parents=True)
        (self.docs / "feeds" / "llm-news-alpha.xml").write_text("<rss/>", encoding="utf-8")
        (self.docs / "feeds" / "llm-news-alpha.en.xml").write_text("<rss/>", encoding="utf-8")
        (self.docs / "feeds" / "articles.json").write_text(
            json.dumps({
                "fields": ["title", "url", "vendor", "date", "original_title", "slug", "readable", "langs", "link"],
                "articles": [[
                    "Alpha-2 发布", "https://alpha.test/post-1", "alpha", "2026-12-05",
                    "Alpha-2 Launch", "abc123", "1", "both", "",
                ]],
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        (self.docs / "index.html").write_text(
            "<html><head>\n"
            f"{site_builder.JSONLD_BEGIN}\n<script></script>\n{site_builder.JSONLD_END}\n"
            "</head><body>\n"
            f"{site_builder.SNAPSHOT_BEGIN}\n<div>old</div>\n{site_builder.SNAPSHOT_END}\n"
            "<div id=\"items\"></div>\n</body></html>\n",
            encoding="utf-8",
        )

    def _run_build(self, *, clean_removed: bool = True, merged: bool = False):
        intel_list = [
            _Vendor(
                vendor_id="alpha",
                brand="Alpha AI",
                homepage="https://alpha.test",
                news_pages=[object()],
                all_news_articles=[
                    _Art("Alpha-2 Launch", "https://alpha.test/post-1", "2026-12-05", zh_title="Alpha-2 发布"),
                ],
            ),
            _Vendor(vendor_id="beta", brand="Beta Cloud", homepage="https://beta.test"),
        ]
        quotas = {
            "count": 2,
            "vendors": [
                {
                    "id": "alpha", "name": "Alpha AI", "part": 2,
                    "homepage": "https://alpha.test", "signup": "email",
                    "tiers": ["permanent"], "model_api": True, "no_card": True, "free_quota": "每日 1000 次免费调用",
                    "summary": "每日一千次", "summary_en": "1,000 requests per day",
                    "validity": "永久有效", "free_models": ["alpha-2-mini"],
                    "tier_caveats": ["限速 30 RPM"], "preconditions": "邮箱注册",
                    "promotions": "", "openai_compat": {"base_url": "https://api.alpha.test/v1", "models": "alpha-2-mini"},
                    "links": [("定价页", "https://alpha.test/pricing")],
                    "reviewed": "2026-12-06",
                },
                {
                    "id": "beta", "name": "Beta Cloud", "part": 3,
                    "homepage": "https://beta.test", "signup": "card",
                    "tiers": ["onetime"], "free_quota": "$100 试用金",
                    "validity": "30 天", "free_models": [], "tier_caveats": [],
                    "preconditions": "需绑卡", "promotions": "", "openai_compat": None,
                    "links": [], "reviewed": "2026-12-01",
                },
            ],
        }
        releases = [{
            "date": "2026-12-05", "vendor_id": "alpha", "brand": "Alpha AI",
            "model": "Alpha-2", "title": "Alpha-2 发布", "url": "https://alpha.test/post-1",
        }]
        changes = [{
            "date": "2026-12-04", "vendor_id": "alpha", "brand": "Alpha AI",
            "summary": "免费日限提升", "diffs": [("free_quota", "500 → 1000")],
        }]
        if merged:
            quotas["vendors"][0]["merged_vendors"] = [{"id": "old_alpha", "name": "Old Alpha", "readme_anchor": "old-alpha"}]
            changes.append({"date": "2026-11-30", "vendor_id": "old_alpha", "brand": "Old Alpha",
                            "summary": "历史权益调整", "diffs": [("free_quota", "200 → 500")]})
        digest_issues = [
            {
                "kind": "weekly", "period": "2026-W49", "title": "2026 年第 49 周 LLM 情报周报",
                "start": "2026-11-30", "end": "2026-12-06", "updated": "2026-12-06",
                "status": "closed", "curator": "agent", "summary": "Alpha 发布 Alpha-2 并提升免费日限。",
                "counts": {"changes": 1, "releases": 1, "articles": 1, "selected": 1},
                "markdown": "---\nid: weekly-2026-W49\n---\n\n# 2026 年第 49 周 LLM 情报周报\n\n本周总结。\n\n## 精选\n\n- [安全测试](javascript:alert(1))\n- [Alpha-2](https://alpha.test/post-1)\n",
            },
            {
                "kind": "monthly", "period": "2026-11", "title": "2026 年 11 月 LLM 情报月报",
                "start": "2026-11-01", "end": "2026-11-30", "updated": "2026-11-30",
                "status": "closed", "curator": "none", "summary": "11 月汇总",
                "counts": {"changes": 0, "releases": 0, "articles": 1, "selected": 0},
                "markdown": "# 2026 年 11 月 LLM 情报月报\n\n月度概览。\n",
            },
        ]
        return site_builder.build_static_site(
            self.docs,
            site_base="https://example.test/",
            feeds_base="https://example.test/feeds",
            intel_list=intel_list,
            quotas=quotas,
            releases=releases,
            changes=changes,
            digest_issues=digest_issues,
            native_feed_vendors=set(),
            clean_removed=clean_removed,
        )

    def test_release_article_grouping_preserves_model_rows_and_distinct_fragments(self):
        release = {"date": "2026-12-21", "vendor_id": "alpha", "brand": "Alpha AI",
                   "title": "Joint release", "url": "https://alpha.test/post-1", "model": "Opus 5.6"}
        original = [release, {**release, "model": "Sonnet 5.6"}, release,
                    {**release, "model": "Other 1", "url": "https://alpha.test/post-1#other"},
                    {**release, "model": "Previous 1", "date": "2026-12-20"},
                    {**release, "model": "Another 1", "vendor_id": "beta"}]
        groups = site_builder._release_articles(original)
        self.assertEqual(len(groups), 4)
        self.assertEqual(groups[0]["models"], ["Opus 5.6", "Sonnet 5.6"])
        self.assertNotIn("models", release)
        site_builder._render_releases_page(self.docs, site_base="https://example.test/",
            releases=original, vendor_names={}, reader_map={}, site_updated="2026-12-21")
        html = (self.docs / "releases/index.html").read_text(encoding="utf-8")
        self.assertEqual(html.count('class="item-title"'), 4)
        self.assertIn('<span class="pill ok">Opus 5.6</span> <span class="pill ok">Sonnet 5.6</span>', html)
        self.assertIn('4 篇发布公告 · 6 个模型', html)
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html).group(1))
        self.assertEqual(len(ld[0]["mainEntity"]["itemListElement"]), 4)

    def test_single_model_title_has_no_redundant_badge(self):
        base = {"date": "2026-12-21", "vendor_id": "alpha", "brand": "Alpha AI"}
        releases = [
            {**base, "title": "Solo 1", "model": "Solo 1", "url": "https://alpha.test/solo"},
            {**base, "title": "Joint release", "model": "First", "url": "https://alpha.test/joint"},
            {**base, "title": "Joint release", "model": "Second", "url": "https://alpha.test/joint"},
        ]
        site_builder._render_releases_page(self.docs, site_base="https://example.test/",
            releases=releases, vendor_names={}, reader_map={}, site_updated="2026-12-21")
        html = (self.docs / "releases/index.html").read_text(encoding="utf-8")
        self.assertNotIn('<span class="pill ok">Solo 1</span>', html)
        self.assertIn('>Solo 1</a>', html)
        self.assertIn('<span class="pill ok">First</span> <span class="pill ok">Second</span>', html)

    def test_merged_vendor_legacy_page_is_canonical_and_history_keeps_original_brand(self):
        old = self.docs / "vendors" / "old_alpha"
        old.mkdir(parents=True)
        (old / "index.html").write_text("old content", encoding="utf8")
        article = self.docs / "articles" / "old_alpha" / "existing.md"
        article.parent.mkdir(parents=True)
        article.write_text("historical article", encoding="utf8")
        self._run_build(merged=True)
        alias = (old / "index.html").read_text(encoding="utf8")
        self.assertIn('rel="canonical" href="https://example.test/vendors/alpha/"', alias)
        self.assertIn('href="../alpha/"', alias)
        current = (self.docs / "vendors" / "alpha" / "index.html").read_text(encoding="utf8")
        self.assertIn("Old Alpha（并入前）", current)
        self.assertIn("历史权益调整", current)
        directory = (self.docs / "vendors" / "index.html").read_text(encoding="utf8")
        self.assertNotIn('href="old_alpha/"', directory)
        self.assertIn("2 家收录平台档案", directory)
        sitemap = (self.docs / "sitemap.xml").read_text(encoding="utf8")
        self.assertNotIn("/vendors/old_alpha/", sitemap)
        changes = (self.docs / "changes" / "index.html").read_text(encoding="utf8")
        self.assertIn('href="../vendors/old_alpha/"', changes)
        self.assertIn("Old Alpha", changes)
        self.assertEqual(article.read_text(encoding="utf8"), "historical article")
        self.assertEqual(self._run_build(merged=True)["static_changed"], 0)

    def test_chinese_only_rss_does_not_claim_bilingual_feed(self):
        (self.docs / "feeds" / "llm-news-alpha.en.xml").unlink()
        self._run_build()
        current = (self.docs / "vendors" / "alpha" / "index.html").read_text(encoding="utf8")
        self.assertIn("自建 RSS（中文）", current)
        self.assertNotIn('rss-en-alpha', current)

    def test_failed_index_update_keeps_manual_content(self):
        path = self.docs / "index.html"
        original = path.read_bytes()
        kwargs = dict(site_base="https://site.test", intel_list=[], quotas={}, releases=[],
                      changes=[], all_issues=[], site_updated="2026-12-05")
        with mock.patch("atomic_io.replace_with_retry", side_effect=PermissionError), \
                self.assertRaises(PermissionError):
            site_builder._update_index_html_markers(self.docs, **kwargs)
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(list(self.docs.glob("*.tmp")))
        self.assertTrue(site_builder._update_index_html_markers(self.docs, **kwargs))
        self.assertFalse(site_builder._update_index_html_markers(self.docs, **kwargs))

    def test_interactive_pages_share_static_navigation(self):
        source = Path(site_builder.__file__).parent / "docs"
        for name, active, has_header in (
            ("index.html", "news", True),
            ("read.html", "news", False),
            ("digest.html", "digests", True),
        ):
            with self.subTest(page=name):
                page = (source / name).read_text(encoding="utf-8")
                header, footer = site_builder._site_frame("./", active, follow_controls=(name == "index.html"))
                if name == "index.html":
                    self.assertIn('id="follow-opml"', page)
                    self.assertIn('id="single-rss-actions"', page)
                if has_header:
                    self.assertIn(header, page)
                else:
                    self.assertIn('<header class="reader-topbar">', page)
                self.assertIn(footer, page)
                self.assertIn(site_builder._FRAME_CSS, page)
                self.assertEqual(page.count('id="theme-btn"'), 1)
                (self.docs / name).write_text(page.replace(footer, "stale"), encoding="utf-8")
        self.assertEqual(site_builder._sync_interactive_frames(self.docs), 3)
        self.assertEqual(site_builder._sync_interactive_frames(self.docs), 0)
        for name in ("index.html", "read.html", "digest.html"):
            self.assertEqual((self.docs / name).read_text(encoding="utf-8"),
                             (source / name).read_text(encoding="utf-8"))

    def test_mobile_navigation_and_rss_filters_in_chromium(self):
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError as exc:
            self.skipTest(str(exc))
        self._run_build()

        with sync_playwright() as playwright:
            if not Path(playwright.chromium.executable_path).is_file():
                self.skipTest("Playwright Chromium not installed")
            browser = playwright.chromium.launch()
            rss = self.docs / "rss" / "index.html"

            mobile = browser.new_page(viewport={"width": 360, "height": 740})
            mobile.goto(rss.as_uri())
            nav = mobile.locator(".nav-links")
            expect(nav.get_by_role("link", name="动态")).to_be_visible()
            expect(nav.get_by_role("link", name="免费额度")).to_be_visible()
            expect(nav.get_by_role("link", name="周报")).to_be_visible()
            rss_summary = mobile.locator("#rss-menu summary")
            rss_summary.focus()
            mobile.keyboard.press("Enter")
            expect(mobile.locator("#rss-menu").get_by_role("link", name="所有 RSS")).to_be_visible()
            mobile.keyboard.press("Escape")
            expect(rss_summary).to_be_focused()
            expect(mobile.locator("#rss-menu").get_by_role("link", name="所有 RSS")).to_be_hidden()

            core = mobile.locator("table.data").first
            expect(core.locator(".rss-address-wide").first).to_be_hidden()
            disclosure = core.locator(".rss-address-mobile").first
            expect(disclosure.locator("code")).to_be_hidden()
            disclosure.locator("summary").click()
            expect(disclosure.locator("code")).to_contain_text("llm-news-all.xml")
            expect(core.get_by_role("link", name="打开").first).to_be_visible()
            expect(core.get_by_role("button", name="复制").first).to_have_attribute(
                "data-copy-text", "https://example.test/feeds/llm-news-all.xml"
            )

            rows = mobile.locator("#rss-vendor-rows tr")
            query = mobile.get_by_role("searchbox", name="搜索厂商")
            source = mobile.get_by_label("订阅源来源")
            expect(rows.first).to_be_visible()
            query.fill("ＡＬＰＨＡ ai")
            expect(rows.first).to_be_visible()
            source.select_option("native")
            expect(rows.first).to_be_hidden()
            expect(mobile.get_by_role("status")).to_have_text("未找到匹配的厂商。")
            source.select_option("mirrored")
            expect(rows.first).to_be_visible()
            query.fill("missing")
            expect(rows.first).to_be_hidden()
            query.fill("")
            expect(rows.first).to_be_visible()
            self.assertTrue(mobile.evaluate("document.documentElement.scrollWidth === innerWidth"))

            desktop = browser.new_page(viewport={"width": 1440, "height": 900})
            desktop.goto(rss.as_uri())
            expect(desktop.locator(".nav-links").get_by_role("link", name="免费额度")).to_be_visible()
            expect(desktop.locator(".topbar-tools").get_by_role("link", name="EN")).to_be_visible()
            expect(desktop.locator(".topbar-tools").get_by_role("link", name="GitHub")).to_be_visible()
            self.assertTrue(desktop.evaluate("document.documentElement.scrollWidth === innerWidth"))
            expect(desktop.locator(".rss-address-wide code").first).to_be_visible()

            fallback = browser.new_page(viewport={"width": 360, "height": 740}, java_script_enabled=False)
            fallback.goto(rss.as_uri())
            expect(fallback.get_by_role("searchbox", name="搜索厂商")).to_be_hidden()
            expect(fallback.get_by_role("link", name="Alpha AI")).to_be_visible()
            fallback.locator("#rss-menu summary").click()
            expect(fallback.locator("#rss-menu").get_by_role("link", name="OPML")).to_be_visible()
            fallback.goto((self.docs / "en/free-api/no-card/index.html").as_uri())
            expect(fallback.locator('tr[data-provider="alpha"]')).to_be_visible()
            self.assertTrue(fallback.evaluate("document.documentElement.scrollWidth === innerWidth"))

    def test_change_archive_prioritizes_reviewed_events_and_preserves_original(self):
        common = {"date": "2026-12-21", "vendor_id": "alpha", "brand": "Alpha AI"}
        changes = [
            {**common, "summary": "原始档案差异", "diffs": [("free_quota", "旧值 → 新值")],
             "event_metadata": {
                 "evidence": [{"url": "https://alpha.test/official", "quote": "official"}],
                 "events": [
                     {"type": "usage_terms", "summary": "免费额度调整", "status": "confirmed",
                      "effective": {"text": "through January 7"}, "evidence_refs": [0]},
                     {"type": "service_access", "summary": "接口迁移", "status": "announced",
                      "evidence_refs": [0]},
                 ]}},
            {**common, "summary": "未分类历史", "diffs": []},
        ]
        site_builder._render_changes_page(self.docs, site_base="https://example.test/",
            changes=changes, vendor_names={"alpha": "Alpha AI"}, site_updated="2026-12-21")
        html = (self.docs / "changes" / "index.html").read_text(encoding="utf-8")
        self.assertEqual(html.count("查看完整历史记录"), 1)
        self.assertIn("费用与使用规则", html)
        self.assertIn("模型与接口", html)
        self.assertIn("时间：through January 7", html)
        self.assertIn("免费额度调整", html)
        self.assertIn("接口迁移", html)
        self.assertIn("原始档案差异", html)
        self.assertIn("旧值 → 新值", html)
        self.assertIn("未分类历史", html)
        self.assertEqual(html.count('href="https://alpha.test/official"'), 2)

    def test_generates_seo_and_geo_artifacts_cleanly(self):
        stats = self._run_build()
        self.assertGreater(stats["static_changed"], 0)
        self.assertEqual(stats["site_updated"], "2026-12-06")

        robots = (self.docs / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Disallow: /articles/", robots)
        self.assertIn("Sitemap: https://example.test/sitemap.xml", robots)
        self.assertIn("OAI-SearchBot", robots)
        self.assertIn("Claude-SearchBot", robots)

        sitemap_text = (self.docs / "sitemap.xml").read_text(encoding="utf-8")
        root = ET.fromstring(sitemap_text)
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [el.text for el in root.findall("s:url/s:loc", ns)]
        self.assertIn("https://example.test/", locs)
        self.assertIn("https://example.test/releases/", locs)
        self.assertIn("https://example.test/digests/", locs)
        self.assertIn("https://example.test/digests/weekly/2026-W49/", locs)
        self.assertIn("https://example.test/changes/", locs)
        self.assertIn("https://example.test/vendors/alpha/", locs)
        self.assertIn("https://example.test/rss/", locs)
        self.assertIn("https://example.test/free-api/no-card/", locs)
        self.assertIn("https://example.test/en/free-api/recurring/", locs)
        self.assertIn("https://example.test/methodology/", locs)
        self.assertFalse(any("/articles/" in u or "?" in u for u in locs))

        llms = (self.docs / "llms.txt").read_text(encoding="utf-8")
        llms_full = (self.docs / "llms-full.txt").read_text(encoding="utf-8")
        self.assertIn("https://example.test/llms-full.txt", llms)
        self.assertIn("Alpha-2", llms_full)
        self.assertIn("免费日限提升", llms_full)

        # Verify every generated HTML page has SEO metadata, valid JSON-LD, and no javascript: URLs
        html_files = list(self.docs.rglob("*.html"))
        for p in html_files:
            if p == self.docs / "index.html":
                continue
            txt = p.read_text(encoding="utf-8")
            self.assertIn("<title>", txt, p)
            self.assertIn('<meta name="description"', txt, p)
            self.assertIn('<link rel="canonical"', txt, p)
            self.assertNotIn("javascript:", txt, p)
            scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', txt, re.S)
            self.assertTrue(scripts, f"Missing JSON-LD in {p}")
            for s in scripts:
                json.loads(s.replace("<\\/", "</"))

        # Check index.html markers updated without clobbering outside markup
        idx_html = (self.docs / "index.html").read_text(encoding="utf-8")
        self.assertIn("<noscript>", idx_html)
        self.assertIn("Alpha-2 发布", idx_html)
        self.assertIn('<div id="items"></div>', idx_html)
        self.assertNotIn("<div>old</div>", idx_html)

        rel_html = (self.docs / "releases" / "index.html").read_text(encoding="utf-8")
        ven_html = (self.docs / "vendors" / "alpha" / "index.html").read_text(encoding="utf-8")
        self.assertIn("../read.html?read=alpha/abc123&amp;lang=zh", rel_html)
        self.assertIn("../../read.html?read=alpha/abc123&amp;lang=zh", ven_html)
        self.assertIn(">阅读全文</a>", rel_html)
        self.assertIn(">阅读全文</a>", ven_html)
        self.assertNotIn("站内全文", rel_html)
        self.assertNotIn("站内全文", ven_html)


    def test_free_api_views_require_verified_data(self):
        base = {"id": "alpha", "model_api": True, "no_card": True, "tiers": ["permanent"],
                "reviewed": "2026-12-01", "links": [("Pricing", "https://alpha.test/pricing")],
                "free_quota": "Verified offer", "signup": "email"}
        rows = [base, dict(base, id="unknown", model_api=None), dict(base, id="paid", tiers=[]),
                dict(base, id="selfhost", tiers=["selfhost"]), dict(base, id="no-proof", links=[]),
                dict(base, id="no-date", reviewed=""), dict(base, id="unknown-card", no_card=None),
                dict(base, id="onetime", tiers=["onetime"]), dict(base, id="invalid-url", links=[("unsafe", "javascript:bad")])]
        quotas = {"vendors": rows}
        self.assertEqual([r["id"] for r in site_builder._free_api_rows(quotas)], ["alpha", "unknown-card", "onetime"])
        self.assertEqual([r["id"] for r in site_builder._free_api_rows(quotas, "no-card")], ["alpha", "onetime"])
        self.assertEqual([r["id"] for r in site_builder._free_api_rows(quotas, "recurring")], ["alpha", "unknown-card"])

    def test_recurring_keeps_nonproduction_evaluation_badge(self):
        row = {"id": "eval", "name": "Development API", "model_api": True,
               "tiers": ["permanent", "evaluation"], "reviewed": "2026-12-28",
               "links": [("Official", "https://example.test/free")], "free_quota": "Free development",
               "recurring_summary": {"zh": "开发免费", "en": "Free for development"}}
        trial = dict(row, id="trial", tiers=["evaluation", "onetime"])
        self.assertEqual([x["id"] for x in site_builder._free_api_rows({"vendors": [row, trial]}, "recurring")], ["eval"])
        for lang, badge in (("zh-CN", "非生产评估"), ("en", "Evaluation only")):
            self.assertIn(badge, site_builder._comparison_body([row], "recurring", lang, "../../"))

    def test_official_links_prefer_descriptive_labels_and_disambiguate_evidence(self):
        row = {
            "links": [("定价页", "https://alpha.test/pricing"), ("文档", "https://alpha.test/docs")],
            "evidence_urls": [
                "https://alpha.test/pricing",
                "https://alpha.test/changelog-1",
                "https://alpha.test/changelog-2",
            ],
        }
        self.assertEqual(
            site_builder._official_links(row),
            [
                ("定价页", "https://alpha.test/pricing"),
                ("文档", "https://alpha.test/docs"),
                ("本次档案更新证据 1", "https://alpha.test/changelog-1"),
                ("本次档案更新证据 2", "https://alpha.test/changelog-2"),
            ],
        )

    def test_recurring_view_does_not_leak_unrelated_offers(self):
        row = {"id": "alpha", "name": "Alpha", "model_api": True, "no_card": True,
               "tiers": ["permanent", "onetime"], "reviewed": "2026-12-01",
               "profile_updated": "2026-12-23", "links": [("Pricing", "https://alpha.test/pricing")],
               "summary": "standing + signup bonus", "summary_en": "standing + signup bonus",
               "free_quota": "signup bonus 100", "validity": "signup bonus expires",
               "free_models": ["signup bonus model"], "tier_caveats": ["signup bonus only"],
               "recurring_summary": {"zh": "每天10次", "en": "10/day"}}
        for lang, expected in (("zh-CN", "每天10次"), ("en", "10/day")):
            recurring = site_builder._comparison_body([row], "recurring", lang, "../../")
            self.assertIn(expected, recurring)
            self.assertNotIn("signup bonus", recurring)
            self.assertNotIn("One-time trial", recurring)
            self.assertNotIn("一次性试用", recurring)
            self.assertIn("2026-12-23", recurring)
            all_offers = site_builder._comparison_body([row], "all", lang, "../")
            self.assertIn("signup bonus", all_offers)
            stale = site_builder._comparison_body([dict(row, recurring_summary={})], "recurring", lang, "../../")
            self.assertNotIn("signup bonus", stale)
            self.assertNotIn(expected, stale)


    def test_discovery_pages_have_reciprocal_language_and_visible_evidence(self):
        self._run_build()
        zh = (self.docs / "free-api/no-card/index.html").read_text(encoding="utf-8")
        en = (self.docs / "en/free-api/no-card/index.html").read_text(encoding="utf-8")
        self.assertIn('data-provider="alpha"', zh)
        self.assertNotIn('data-provider="beta"', zh)
        self.assertIn('href="https://alpha.test/pricing"', zh)
        self.assertIn('datetime="2026-12-06"', zh)
        self.assertIn('hreflang="en" href="https://example.test/en/free-api/no-card/"', zh)
        self.assertIn('hreflang="zh-CN" href="https://example.test/free-api/no-card/"', en)
        self.assertIn('<html lang="en">', en)
        self.assertIn('lang="zh-CN"', en)
        self.assertIn('1,000 requests per day', en)
        self.assertNotIn('noindex', en)
        self.assertIn('https://example.test/free-api/', (self.docs / "llms.txt").read_text(encoding="utf-8"))

    def test_sitemap_proof_tracks_same_day_surface_changes(self):
        self._run_build()
        p = self.docs / "sitemap.xml"
        before = p.read_text(encoding="utf-8")
        self.assertRegex(before, r"content-sha256: [0-9a-f]{64}")
        f = self.docs / "feeds/quotas.json"
        f.write_text('{"updated":"same day"}', encoding="utf-8")
        self._run_build()
        self.assertNotEqual(before, p.read_text(encoding="utf-8"))

    def test_second_run_is_idempotent_and_cleans_stale_vendors(self):
        stale_vendor = self.docs / "vendors" / "removed_vendor"
        stale_vendor.mkdir(parents=True)
        (stale_vendor / "index.html").write_text("stale", encoding="utf-8")
        hist_digest = self.docs / "digests" / "weekly" / "2026-W01"
        hist_digest.mkdir(parents=True)
        (hist_digest / "index.html").write_text("old-digest", encoding="utf-8")

        self._run_build(clean_removed=True)
        self.assertFalse(stale_vendor.exists(), "Stale vendor dir should be cleaned")
        self.assertTrue(hist_digest.exists(), "Historical digest dirs must never be deleted")

        before = {
            p.relative_to(self.docs).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.docs.rglob("*") if p.is_file()
        }
        stats2 = self._run_build(clean_removed=True)
        self.assertEqual(stats2["static_changed"], 0)
        after = {
            p.relative_to(self.docs).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.docs.rglob("*") if p.is_file()
        }
        self.assertEqual(before, after)


class TestCheckedInSeoGeoOutputs(unittest.TestCase):
    """Sanity checks on real checked-in docs/ SEO/GEO artifacts."""

    def test_checked_in_artifacts_exist_and_align(self):
        docs = Path(__file__).resolve().parent.parent / "docs"
        for rel in (
            "robots.txt", "sitemap.xml", "llms.txt", "llms-full.txt",
            "releases/index.html", "digests/index.html",
            "changes/index.html", "vendors/index.html", "rss/index.html",
        ):
            self.assertTrue((docs / rel).is_file(), f"Missing generated SEO/GEO file: docs/{rel}")

        robots = (docs / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Disallow: /articles/", robots)

        root = ET.fromstring((docs / "sitemap.xml").read_text(encoding="utf-8"))
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [el.text for el in root.findall("s:url/s:loc", ns)]
        self.assertGreater(len(locs), 100)
        self.assertFalse(any("/articles/" in u for u in locs))

        quotas = json.loads((docs / "feeds" / "quotas.json").read_text(encoding="utf-8"))
        for v in quotas["vendors"]:
            self.assertTrue((docs / "vendors" / v["id"] / "index.html").is_file(), v["id"])

        digests = json.loads((docs / "feeds" / "digests.json").read_text(encoding="utf-8"))
        for d in digests["digests"]:
            self.assertTrue((docs / "digests" / d["kind"] / d["period"] / "index.html").is_file(), d["period"])
