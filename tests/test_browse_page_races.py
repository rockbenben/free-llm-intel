"""Browser regressions for out-of-order index and reader responses."""

import unittest
from pathlib import Path

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError as exc:
    raise unittest.SkipTest("需要 Playwright 才能验证页面请求时序") from exc


HTML = Path(__file__).resolve().parent.parent / "docs/index.html"
ORIGIN = "https://fixture.test"
ARTICLES_PATH = "/feeds/articles.json"
VENDORS_PATH = "/feeds/vendors.json"
DEMO_FEED = ORIGIN + "/feeds/llm-news-demo.xml"
DEMO_SELECTED = ORIGIN + "/feeds/selected/llm-news-demo.xml"
OTHER_SELECTED = ORIGIN + "/feeds/selected/other.xml"
VENDORS = {"vendors": [
    {"id": "demo", "brand": "Demo AI", "feed": DEMO_FEED, "feed_selected": DEMO_SELECTED, "rank": 0},
    {"id": "other", "brand": "Other AI", "feed": ORIGIN + "/feeds/other.xml", "feed_selected": OTHER_SELECTED, "rank": 1},
]}


class TestBrowsePageRaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        if not Path(playwright.chromium.executable_path).is_file():
            raise unittest.SkipTest("需要 Playwright Chromium 才能验证页面请求时序")
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(5000)
        html = HTML.read_text(encoding="utf-8")
        self.page.route(f"{ORIGIN}/**", lambda route: route.fulfill(
            content_type="text/html; charset=utf-8", body=html,
        ) if route.request.is_navigation_request() else route.abort())
        self.page.add_init_script("""
            const pending = new Map();
            const seen = [];
            window.fetch = (url, options = {}) => new Promise(resolve => {
              const key = (options.method || 'GET') + ' ' + new URL(url, location.href).pathname;
              seen.push(key);
              pending.set(key, resolve);
            });
            window.fixture = { pending, seen, async resolve(key, value, status) {
              const resolve = pending.get(key);
              if (!resolve) throw new Error('Unexpected response: ' + key);
              pending.delete(key);
              resolve({ ok: status < 400, status, json: async () => value, text: async () => value });
              await new Promise(done => setTimeout(done, 0));
            }};
        """)
        self.page.goto(ORIGIN + "/")

    def respond(self, path, value="", *, method="GET", status=200):
        key = f"{method} {path}"
        self.page.wait_for_function("key => fixture.pending.has(key)", arg=key)
        self.page.evaluate("args => fixture.resolve(...args)", [key, value, status])

    def article_index(self, *, first_langs="both"):
        return {"articles": [
            ["文章甲", ORIGIN + "/a", "demo", "2026-11-19", "", "first", "1", first_langs, "", "news"],
            ["文章乙", ORIGIN + "/b", "other", "2026-11-18", "", "second", "1", "both", "", "news"],
        ]}

    def open_article(self, title):
        self.page.get_by_role("link", name=f"读中文全文：{title}", exact=True).click()

    def test_legacy_cache_cannot_present_notices_as_selected(self):
        old = ["模型下线通知", ORIGIN + "/notice", "demo", "2026-11-20", "", "note", "1", "zh", ""]
        self.page.evaluate("""row => localStorage.setItem('fli-index:articles',
            JSON.stringify({taken: Date.now(), data: {articles:[row]}}))""", old)
        self.page.reload()
        expect(self.page.locator("#items .item")).to_have_count(0)
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, status=503)
        self.respond("/feeds/llm-news-all.xml", '<rss><channel><category domain="feed-scope">selected-v1</category></channel></rss>')
        expect(self.page.locator("#items .item")).to_have_count(0)
        self.page.reload()
        index = self.article_index()
        index["articles"].append(old + ["service"])
        self.respond(ARTICLES_PATH, index)
        self.page.reload()
        self.respond(ARTICLES_PATH, status=503)
        expect(self.page.locator("#items .item")).to_have_count(2)
        expect(self.page.locator("#notice-count")).to_contain_text("（1 条）")

    def test_tapping_the_vendor_again_restores_all_news(self):
        self.page.set_viewport_size({"width": 360, "height": 740})
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        rows = self.page.locator("#items .item")
        vendor = rows.locator(".row-vendor").filter(has_text="Demo AI")
        vendor.click()
        expect(rows).to_have_count(1)
        expect(vendor).to_have_attribute("aria-pressed", "true")
        expect(self.page.locator("#vendor-picker-label")).to_contain_text("Demo AI")
        vendor.click()
        expect(rows).to_have_count(2)
        expect(vendor).to_have_attribute("aria-pressed", "false")
        expect(self.page.locator("#feed-reset")).to_be_disabled()

    def test_follow_picker_preserves_search_and_recovers_after_last_unfollow(self):
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        picker = self.page.locator("#vendor-picker summary")
        items = self.page.locator("#items .item")
        expect(self.page.locator("#followed-vendors")).to_be_hidden()
        expect(picker).to_contain_text("厂商与关注")
        picker.click()
        vendor_search = self.page.locator("#vendor-q")
        expect(vendor_search).to_be_visible()
        vendor_search.fill("missing")
        expect(self.page.locator("#vendor-list")).to_contain_text("未找到厂商")
        vendor_search.fill("Demo")
        self.page.get_by_role("button", name="关注 Demo AI", exact=True).click()
        picker.click()
        self.page.locator("#q").fill("文章")
        expect(self.page.locator("#feed-reset")).to_be_enabled()
        picker.click()
        expect(self.page.locator("#followed-vendors")).to_have_text("只看关注（1 家）")
        self.page.locator("#followed-vendors").click()
        expect(picker).to_contain_text("只看关注")
        expect(self.page.locator("#count")).to_have_text("共 1 条")
        expect(self.page.locator("#feed-reset")).to_have_accessible_name("清除搜索和筛选")
        expect(items).to_have_count(1)
        expect(items).to_contain_text("文章甲")
        picker.click()
        self.page.locator("#all-vendors").click()
        expect(items).to_have_count(2)
        expect(self.page.locator("#q")).to_have_value("文章")
        picker.click()
        self.page.locator("#followed-vendors").click()
        picker.click()
        expect(vendor_search).to_have_value("")
        expect(self.page.get_by_role("button", name="取消关注 Demo AI", exact=True)).to_have_attribute("aria-pressed", "true")
        self.page.get_by_role("button", name="取消关注 Demo AI", exact=True).click()
        expect(self.page.locator("#followed-vendors")).to_be_hidden()
        expect(picker).to_contain_text("厂商与关注")
        expect(items).to_have_count(2)

    def test_every_pane_has_its_own_empty_state_copy(self):
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, {"articles": []})
        expect(self.page.locator("#msg")).to_have_text("暂无资讯。")
        self.page.locator("#tab-releases").click()
        self.respond("/feeds/model-releases.json", {"releases": []})
        expect(self.page.locator("#releases-msg")).to_have_text("暂无模型发布。")
        self.page.locator("#tab-changes").click()
        self.respond("/feeds/intel-changes.json", {"items": []})
        expect(self.page.locator("#changes-msg")).to_have_text("暂无额度与接入。")
        self.page.locator('.nav-links a[data-nav-view="quotas"]').click()
        self.respond("/feeds/quotas.json", {"vendors": []})
        expect(self.page.locator("#quotas-msg")).to_have_text("暂无免费额度信息。")

    def test_change_categories_group_by_record_and_filter_actual_facts(self):
        self.page.set_viewport_size({"width": 360, "height": 740})
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        self.page.locator("#tab-changes").click()
        def item(vendor, summary):
            return ["2026-12-21", "quota", vendor, vendor.title(), summary,
                    "free_quota：原值 → 新值", ORIGIN + "/profile"]
        def event(record, vendor, kind, summary):
            return {"record_id": record, "vendor": vendor, "observed_on": "2026-12-21",
                    "type": kind, "summary": summary, "status": "confirmed",
                    "evidence": [{"url": ORIGIN + "/official", "quote": "official evidence"}]}
        self.respond("/feeds/intel-changes.json", {
            "items": [item("demo", "合并原记录"), item("demo", "同日不同记录"),
                      item("other", "另一厂商"), item("demo", "未分类旧记录")],
            "event_schema_version": 1,
            "event_records": [{"item_index": i, "record_id": rid,
                               "parent_guid": "same-guid", "status": "reviewed"}
                              for i, rid in enumerate(["first", "second", "third"])],
            "events": [event("first", "demo", "usage_terms", "新免费额度"),
                       event("first", "demo", "service_access", "API 接口迁移"),
                       event("second", "demo", "usage_terms", "费率调整"),
                       event("third", "other", "service_access", "第三方模型上线")],
        })
        rows = self.page.locator("#changes-list .item")
        expect(rows).to_have_count(4)
        expect(rows.first.locator(".change-event")).to_have_count(2)
        expect(rows.first.locator(".change-source").first).to_have_attribute("href", ORIGIN + "/official")
        expect(rows.first.get_by_text("合并原记录", exact=False)).to_be_hidden()
        history = rows.first.locator(".change-history-toggle")
        expect(history).to_have_attribute("aria-expanded", "false")
        history.click()
        expect(history).to_have_attribute("aria-expanded", "true")
        expect(rows.first.get_by_text("合并原记录", exact=False)).to_be_visible()
        rows.first.get_by_role("button", name="收起对比", exact=True).click()
        expect(rows.first.get_by_text("合并原记录", exact=False)).to_be_hidden()
        expect(rows.last).to_contain_text("尚未分类")
        usage = self.page.get_by_role("button", name="费用与使用规则")
        access = self.page.get_by_role("button", name="模型与接口")
        usage.click()
        expect(rows).to_have_count(2)
        expect(rows.first.locator(".change-event")).to_have_count(1)
        expect(rows.locator(".change-kind")).to_have_count(0)
        expect(rows.first.locator(".change-events")).not_to_contain_text("API 接口迁移")
        expect(usage).to_have_attribute("aria-pressed", "true")
        expect(self.page.locator("#count")).to_have_text("共 2 条")
        self.page.locator("#q").fill("API 接口迁移")
        expect(rows).to_have_count(0)
        access.click()
        expect(rows).to_have_count(1)
        expect(rows.first.locator(".change-events")).to_contain_text("API 接口迁移")
        self.page.locator("#q").fill("")
        expect(rows).to_have_count(2)
        rows.first.locator(".row-vendor").click()
        expect(rows).to_have_count(1)
        self.page.locator("#feed-reset").click()
        expect(rows).to_have_count(4)
        expect(self.page.get_by_role("button", name="全部", exact=True)).to_have_attribute("aria-pressed", "true")
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))

    def test_change_timeline_compact_desktop_and_full_vendor_label(self):
        self.page.set_viewport_size({"width": 1280, "height": 800})
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        self.page.locator("#tab-changes").click()
        brand = "火山引擎（火山方舟 / 豆包）完整厂商名称"
        self.respond("/feeds/intel-changes.json", {
            "items": [["2026-12-21", "quota", "demo", brand, "历史摘要",
                       "free_quota：原值 → 新值", ORIGIN + "/profile"]],
            "event_schema_version": 1,
            "event_records": [{"item_index": 0, "record_id": "first", "status": "reviewed"}],
            "events": [{"record_id": "first", "vendor": "demo", "observed_on": "2026-12-21",
                        "type": "usage_terms", "summary": "免费额度调整", "status": "confirmed",
                        "evidence": [{"url": ORIGIN + "/official", "quote": "official"}]}],
        })
        row = self.page.locator("#changes-list .item").first
        expect(row.locator(".change-summary")).to_have_text("免费额度调整")
        expect(row.locator(".change-kind")).to_have_text("费用规则")
        expect(row.locator(".row-vendor")).to_have_text(brand)
        self.assertTrue(row.locator(".row-vendor").evaluate(
            "e => e.scrollWidth <= e.clientWidth+1 && e.scrollHeight <= e.clientHeight+1 && getComputedStyle(e).whiteSpace === 'normal'"))
        # A single short fact should occupy two compact lines, not a three-line
        # card with an entire extra disclosure row. Check the rendered box.
        self.assertLessEqual(row.bounding_box()["height"], 90)
        self.assertLess(row.locator(".change-summary").bounding_box()["y"],
                        row.locator(".change-meta").bounding_box()["y"])
        self.assertEqual(row.locator(".change-history-toggle").count(), 1)
        expect(row.locator(".change-history")).to_be_hidden()
        self.page.set_viewport_size({"width": 360, "height": 740})
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))
        self.assertTrue(row.locator(".row-vendor").evaluate(
            "e => e.scrollWidth <= e.clientWidth+1 && e.scrollHeight <= e.clientHeight+1"))

    def test_legacy_changes_remain_visible_without_guessed_categories(self):
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        self.page.locator("#tab-changes").click()
        self.respond("/feeds/intel-changes.json", {"items": [
            ["2026-12-21", "quota", "demo", "Demo AI", "旧记录", "notes：迁移", ORIGIN + "/profile"]
        ]})
        expect(self.page.locator("#changes-list .item")).to_have_count(1)
        expect(self.page.locator("#changes-list .item")).to_contain_text("旧记录")
        expect(self.page.locator("#change-filters")).to_be_hidden()

    def test_quota_details_share_summary_row_and_hide_empty_disclosures(self):
        self.page.set_viewport_size({"width": 1280, "height": 800})
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        self.page.locator('.nav-links a[data-nav-view="quotas"]').click()
        self.respond("/feeds/quotas.json", {"vendors": [
            {"id": "demo", "name": "Demo AI", "part": 1, "tiers": ["permanent"],
             "summary": "免费额度摘要", "reviewed": "2026-12-21",
             "free_models": ["Demo model"], "links": [["官方定价", ORIGIN + "/pricing"]]},
            {"id": "other", "name": "Other AI", "part": 1, "tiers": ["permanent"],
             "summary": "暂无额外信息"},
        ]})
        rows = self.page.locator("#quotas-list .qrow")
        expect(rows).to_have_count(2)
        row = rows.filter(has_text="Demo AI")
        toggle = row.locator(".qsub .quota-details-toggle")
        expect(toggle).to_have_attribute("aria-expanded", "false")
        expect(row.locator(".qdetails")).to_be_hidden()
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        expect(row.get_by_text("Demo model", exact=True)).to_be_visible()
        expect(row.get_by_role("link", name="官方定价")).to_have_attribute("href", ORIGIN + "/pricing")
        toggle.click()
        expect(row.locator(".qdetails")).to_be_hidden()
        expect(rows.filter(has_text="Other AI").locator(".quota-details-toggle")).to_have_count(0)

    def test_release_announcements_group_models_without_merging_distinct_links(self):
        self.page.set_viewport_size({"width": 360, "height": 740})
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        self.page.locator("#tab-releases").click()
        self.respond("/feeds/model-releases.json", {"releases": [
            ["2026-12-21", "demo", "Demo AI", "Opus 5.6", "Joint release", ORIGIN + "/a"],
            ["2026-12-21", "demo", "Demo AI", "Sonnet 5.6", "Joint release", ORIGIN + "/a"],
            ["2026-12-21", "demo", "Demo AI", "Opus 5.6", "Joint release", ORIGIN + "/a"],
            ["2026-12-21", "demo", "Demo AI", "Other 1", "Joint release", ORIGIN + "/a#other"],
            ["2026-12-20", "demo", "Demo AI", "Previous 1", "Joint release", ORIGIN + "/a"],
            ["2026-12-21", "other", "Other AI", "Another 1", "Joint release", ORIGIN + "/a"],
            ["2026-12-21", "demo", "Demo AI", "Solo 1", "Solo 1", ORIGIN + "/solo"],
            ["2026-12-21", "demo", "Demo AI", "VeryLongModelIdentifierWithoutSpaces" * 4, "Long model release", ORIGIN + "/long"],
        ]})
        rows = self.page.locator("#releases-list .item")
        expect(rows).to_have_count(6)
        expect(rows.first.locator(".model-tag")).to_have_text(["Opus 5.6", "Sonnet 5.6"])
        expect(rows.first.locator(".row-title")).to_have_count(1)
        solo = rows.filter(has=self.page.get_by_role("link", name="Solo 1", exact=False))
        expect(solo.locator(".model-tag")).to_have_count(0)
        expect(solo.locator(".row-title")).to_have_count(1)
        long_tag = rows.filter(has_text="Long model release").locator(".model-tag")
        expect(long_tag).to_have_count(1)
        self.assertTrue(long_tag.evaluate("e => e.scrollWidth <= e.clientWidth+1 && parseFloat(getComputedStyle(e).paddingLeft) >= 6"))
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"))
        self.page.locator("#q").fill("Sonnet 5.6")
        expect(rows).to_have_count(1)
        expect(rows.first.locator(".model-tag")).to_have_text(["Opus 5.6", "Sonnet 5.6"])
        expect(self.page.locator("#count")).to_have_text("共 1 条")
        self.page.locator("#q").fill("")
        expect(rows).to_have_count(6)

    def test_search_guidance_matches_the_active_tab(self):
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        search = self.page.locator("#q")
        expect(search).to_have_accessible_name("搜索资讯")
        search.fill("没有这个词")
        expect(self.page.locator("#msg")).to_contain_text("其他关键词")
        reset = self.page.locator("#feed-reset")
        expect(reset).to_have_accessible_name("清空搜索")
        reset.click()
        expect(search).to_have_value("")
        expect(self.page.locator("#items .item")).to_have_count(2)
        self.page.locator("#tab-changes").click()
        self.respond("/feeds/intel-changes.json", {"items": []})
        expect(search).to_have_accessible_name("搜索额度与接入")
        expect(self.page.locator("#changes-msg")).to_have_text("暂无额度与接入。")
        self.page.locator("#tab-releases").click()
        expect(search).to_have_accessible_name("搜索模型发布")

    def test_news_followed_vendor_preferences_and_search(self):
        import xml.etree.ElementTree as ET
        article_index = self.article_index()
        article_index["articles"].extend([
            ["模型下线通知", ORIGIN + "/notice", "demo", "2026-11-20", "", "notice", "1", "zh", "", "service"],
            ["战略合作", ORIGIN + "/company", "demo", "2026-11-20", "", "company", "1", "zh", "", "company"],
            ["另一个维护公告", ORIGIN + "/other-notice", "other", "2026-11-20", "", "othernotice", "1", "zh", "", "service"],
        ])
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, article_index)
        items = self.page.locator("#items .item")
        extras = self.page.locator("#include-extras")
        expect(items).to_have_count(2)
        count = self.page.locator("#notice-count")
        expect(extras).to_be_enabled()
        expect(extras).to_have_accessible_name("显示公告和案例")
        expect(count).to_have_text("（3 条）")
        count.click()
        expect(extras).to_be_checked()
        expect(items).to_have_count(5)
        expect(count).to_have_text("（3 条）")
        self.page.locator("#q").fill("下线")
        expect(items).to_have_count(1)
        expect(count).to_have_text("（1 条）")
        extras.uncheck()
        expect(items).to_have_count(0)
        expect(count).to_have_text("（1 条）")
        self.page.get_by_role("button", name="查看 1 条公告和案例").click()
        expect(items).to_have_count(1)
        expect(extras).to_be_checked()
        extras.uncheck()
        self.page.locator("#q").fill("")
        expect(items).to_have_count(2)
        self.page.locator("#vendor-picker summary").click()
        expect(self.page.get_by_role("button", name="关闭厂商列表")).to_be_visible()
        self.page.get_by_role("button", name="关注 Demo AI", exact=True).click()
        expect(items).to_have_count(2)
        expect(count).to_have_text("（3 条）")
        self.page.locator("#followed-vendors").click()
        expect(items).to_have_count(1)
        extras.check()
        expect(items).to_have_count(3)
        expect(count).to_have_text("（2 条）")
        self.page.locator("#vendor-picker summary").click()
        self.page.get_by_role("button", name="关注 Other AI", exact=True).click()
        expect(items).to_have_count(5)
        self.page.locator("#followed-vendors").click()
        self.page.locator("#rss-menu summary").click()
        expect(self.page.locator("#single-rss-actions")).to_be_hidden()
        with self.page.expect_download() as info:
            self.page.locator("#follow-opml").click()
        opml = ET.parse(info.value.path()).getroot()
        self.assertEqual({r.get("xmlUrl") for r in opml.findall("./body/outline")}, {DEMO_FEED, ORIGIN + "/feeds/other.xml"})
        self.page.locator("#rss-menu summary").click()
        extras.uncheck()
        expect(items).to_have_count(2)
        self.page.locator("#rss-menu summary").click()
        with self.page.expect_download() as info:
            self.page.locator("#follow-opml").click()
        opml = ET.parse(info.value.path()).getroot()
        self.assertEqual({r.get("xmlUrl") for r in opml.findall("./body/outline")}, {DEMO_SELECTED, OTHER_SELECTED})
        self.page.reload()
        expect(self.page.locator("#vendor-picker-label")).to_contain_text("只看关注（2 家）")
        expect(extras).not_to_be_checked()
        expect(items).to_have_count(2)
        self.page.locator("#vendor-picker summary").click()
        self.page.get_by_role("button", name="取消关注 Other AI", exact=True).click()
        expect(items).to_have_count(1)
        self.page.locator("#all-vendors").click()
        expect(items).to_have_count(2)
        extras.check()
        expect(items).to_have_count(5)
        self.page.locator("#vendor-picker summary").click()
        self.page.locator("#vendor-list .vendor-opt").filter(has_text="Other AI").click()
        expect(items).to_have_count(2)
        expect(self.page.locator("#subscribe-link")).to_have_attribute("href", ORIGIN + "/feeds/other.xml")
        extras.uncheck()
        expect(items).to_have_count(1)
        expect(self.page.locator("#subscribe-link")).to_have_attribute("href", OTHER_SELECTED)

    def test_late_vendor_index_updates_an_active_filter_and_subscription(self):
        self.respond(ARTICLES_PATH, self.article_index())
        self.page.locator(".item button.row-vendor").get_by_text("demo", exact=True).click()
        expect(self.page.locator("#items .item")).to_have_count(1)
        self.respond(VENDORS_PATH, VENDORS)
        expect(self.page.locator(".item button.row-vendor")).to_have_text("Demo AI")
        expect(self.page.locator("#vendor-picker-label")).to_contain_text("Demo AI")
        expect(self.page.locator("#subscribe-link")).to_have_attribute("href", DEMO_SELECTED)
        expect(self.page.locator("#items .item")).to_have_count(1)

    def test_vendor_index_first_still_offers_the_single_vendor_feed(self):
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, self.article_index())
        self.page.locator("#vendor-picker summary").click()
        self.page.locator("#vendor-list button").filter(has_text="Demo AI").click()
        expect(self.page.locator("#subscribe-link")).to_have_attribute("href", DEMO_SELECTED)

    def test_unversioned_merged_feed_is_not_a_selected_fallback(self):
        self.respond(ARTICLES_PATH, {"articles": [self.article_index()["articles"][0][:9]]})
        self.respond("/feeds/llm-news-all.xml", (
            '<rss><channel><item><title>旧版服务公告</title><category domain="feed-scope">selected-v1</category>'
            f'<link>{ORIGIN}/a</link><source url="{DEMO_FEED}">Demo AI</source></item></channel></rss>'
        ))
        expect(self.page.locator("#items .item")).to_have_count(0, timeout=1000)
        expect(self.page.locator("#msg")).to_contain_text("版本")
        expect(self.page.locator("#notice-count")).not_to_contain_text("仅加载精选 RSS")
        failure = self.page.locator("#msg").inner_text()
        self.page.locator("#tab-changes").click()
        self.respond("/feeds/intel-changes.json", {"items": []})
        self.page.locator("#tab-news").click()
        expect(self.page.locator("#msg")).to_have_text(failure, timeout=1000)
        self.page.locator("#q").fill("测试")
        self.respond(VENDORS_PATH, VENDORS)
        expect(self.page.locator("#msg")).to_have_text(failure)
        self.page.reload()
        self.respond(ARTICLES_PATH, self.article_index())
        expect(self.page.locator("#items .item")).to_have_count(2)
        expect(self.page.locator("#msg")).to_be_hidden()

    def test_relative_feed_paths_resolve_under_feed_index_for_opml_and_single_vendor(self):
        import xml.etree.ElementTree as ET
        self.page.evaluate("""() => {
            localStorage.setItem('fli-followed-vendors', '["demo"]');
            localStorage.setItem('fli-follow-only', '1');
        }""")
        self.page.goto(ORIGIN + "/project/")
        vendor = dict(VENDORS["vendors"][0], feed="llm-news-demo.xml", feed_selected="selected/llm-news-demo.xml")
        self.respond("/project" + VENDORS_PATH, {"vendors": [vendor]})
        self.respond("/project" + ARTICLES_PATH, self.article_index())
        for complete, path in [(False, vendor["feed_selected"]), (True, vendor["feed"])]:
            self.page.locator("#include-extras").set_checked(complete)
            self.page.locator("#rss-menu summary").click()
            with self.page.expect_download() as info:
                self.page.locator("#follow-opml").click()
            url = ET.parse(info.value.path()).getroot().find("./body/outline").get("xmlUrl")
            self.assertEqual(url, ORIGIN + "/project/feeds/" + path)
            self.page.keyboard.press("Escape")
        self.page.locator("#vendor-picker summary").click()
        self.page.locator('.vendor-opt[data-vendor="demo"]').click()
        self.page.locator("#rss-menu summary").click()
        expect(self.page.locator("#feed-url")).to_have_text(ORIGIN + "/project/feeds/" + vendor["feed"])

    def test_followed_rss_works_without_either_index(self):
        for cached, mirror in ((False, False), (True, False), (False, True)):
            with self.subTest(cached=cached, mirror=mirror):
                feed = ORIGIN + "/feeds/legacy.xml" if cached else DEMO_FEED
                channel_link = ""
                if mirror:
                    feed = "https://canonical.example/feeds/llm-news-demo.xml"
                    channel_link = ('<atom:link xmlns:atom="http://www.w3.org/2005/Atom" rel="self" '
                                    'href="https://canonical.example/feeds/llm-news-all.xml"/>')
                vendors = {"vendors": [{**VENDORS["vendors"][0], "feed": feed}]}
                self.page.evaluate("""([vendors, cached]) => {
                    localStorage.clear();
                    localStorage.setItem('fli-followed-vendors', '["demo"]');
                    localStorage.setItem('fli-follow-only', '1');
                    if (cached) localStorage.setItem('fli-index:vendors',
                        JSON.stringify({taken: Date.now(), schema: 2, data:vendors}));
                }""", [vendors, cached])
                self.page.reload()
                self.respond(VENDORS_PATH, status=503)
                self.respond(ARTICLES_PATH, status=503)
                self.respond("/feeds/llm-news-all.xml", (
                    '<rss><channel><category domain="feed-scope">selected-v1</category>'
                    f'{channel_link}<item><title>关注动态</title><source url="{feed}">Demo AI</source></item>'
                    f'<item><title>其他动态</title><source url="{ORIGIN}/feeds/llm-news-other.xml">Other</source></item>'
                    '<item><title>异站同名</title><source url="https://elsewhere.example/feeds/llm-news-demo.xml">demo</source></item>'
                    '<item><title>缺来源</title><category>demo</category></item>'
                    '</channel></rss>'))
                expect(self.page.locator("#notice-count")).to_contain_text("仅加载精选 RSS")
                expect(self.page.locator("#include-extras")).to_be_disabled()
                expect(self.page.locator("#items .item")).to_have_count(1, timeout=1000)
                expect(self.page.locator("#items .item")).to_contain_text("关注动态")

    def test_merged_feed_fallback_can_still_select_a_vendor_by_name(self):
        self.respond(ARTICLES_PATH, status=404)
        self.respond("/feeds/llm-news-all.xml", (
            '<rss><channel><category domain="feed-scope">selected-v1</category><item><title>[Demo AI] 动态</title>'
            f'<link>{ORIGIN}/a</link><source url="{DEMO_FEED}">Demo AI</source>'
            '</item></channel></rss>'
        ))
        self.respond(VENDORS_PATH, VENDORS)
        self.page.locator("#vendor-picker summary").click()
        self.page.locator("#vendor-list button").filter(has_text="Demo AI").click()
        expect(self.page.locator("#subscribe-link")).to_have_attribute("href", DEMO_SELECTED)
        expect(self.page.locator("#items .item")).to_have_count(1)

    def test_late_chinese_body_cannot_overwrite_english_selection(self):
        self.respond(ARTICLES_PATH, self.article_index())
        self.open_article("文章甲")
        self.page.locator("#reader-lang-en").click()
        self.respond("/articles/demo/first.en.md", "Selected English body.")
        self.respond("/articles/demo/first.md", "迟到的中文正文。")
        expect(self.page.locator("#reader-body .reader-prose")).to_have_text("Selected English body.")
        expect(self.page.locator(".reader-prose")).to_have_attribute("lang", "en")
        expect(self.page.locator("#reader-lang-en")).to_have_attribute("aria-pressed", "true")
        self.assertEqual(self.page.evaluate("new URL(location.href).searchParams.get('lang')"), "en")

    def close_article(self):
        self.page.locator("#reader-close").click()
        self.page.wait_for_function("!new URL(location.href).searchParams.has('read')")

    def test_compact_news_rows_wrap_titles_and_keep_actions_separate(self):
        self.page.set_viewport_size({"width": 320, "height": 568})
        data = self.article_index()
        title = "模型更新与兼容性说明 " + "LongModelName" * 5 + " 迁移指南"
        data["articles"][1][0] = title
        self.respond(VENDORS_PATH, VENDORS)
        self.respond(ARTICLES_PATH, data)
        items = self.page.locator("#items .item")
        expect(items).to_have_count(2)
        short = items.first.bounding_box()
        self.assertGreaterEqual(short["height"], 48)
        self.assertLess(short["height"], 60)
        long_title = items.last.locator(".row-title")
        expect(long_title).to_have_text(title)
        self.assertTrue(long_title.evaluate("""link => {
            const lines = Array.from(link.getClientRects());
            const actions = link.closest('.item').querySelector('.row-actions').getBoundingClientRect();
            return lines.length > 1 && lines.every(line =>
                line.right <= actions.left && document.elementFromPoint(
                    line.x + line.width / 2, line.y + line.height / 2) === link);
        }"""))
        self.open_article("文章甲")
        self.respond("/articles/demo/first.md", "中文正文")
        expect(self.page.locator(".reader-prose")).to_have_text("中文正文")
        self.close_article()
        items.first.locator('[lang="en"]').click()
        self.respond("/articles/demo/first.en.md", "English body")
        expect(self.page.locator(".reader-prose")).to_have_text("English body")

    def test_chinese_and_english_have_separate_links(self):
        self.respond(ARTICLES_PATH, self.article_index())
        zh = self.page.get_by_role("link", name="读中文全文：文章甲", exact=True)
        en = self.page.get_by_role("link", name="读英文全文：文章甲", exact=True)
        expect(zh).to_have_attribute("href", "read.html?read=demo%2Ffirst&lang=zh")
        expect(en).to_have_attribute("href", "read.html?read=demo%2Ffirst&lang=en")
        en.click()
        self.respond("/articles/demo/first.en.md", "Selected English body.")
        expect(self.page.locator("#reader-body .reader-prose")).to_have_text("Selected English body.")
        expect(self.page.locator("#reader-lang-en")).to_have_attribute("aria-pressed", "true")
        self.assertEqual(
            self.page.evaluate("new URL(location.href).searchParams.get('lang')"), "en")

    def test_single_language_article_only_offers_that_language(self):
        self.respond(ARTICLES_PATH, self.article_index(first_langs="zh"))
        expect(self.page.get_by_role("link", name="读中文全文：文章甲", exact=True)).to_be_visible()
        expect(self.page.get_by_role("link", name="读英文全文：文章甲", exact=True)).to_have_count(0)

    def test_stale_failed_request_cannot_fall_back_into_another_article(self):
        self.respond(ARTICLES_PATH, self.article_index())
        self.open_article("文章甲")
        self.close_article()
        self.open_article("文章乙")
        self.respond("/articles/other/second.md", "当前正文。")
        self.respond("/articles/demo/first.md", status=404)
        expect(self.page.locator("#reader-body .reader-prose")).to_have_text("当前正文。")
        self.assertNotIn("GET /articles/other/second.en.md", self.page.evaluate("fixture.seen"))

    def test_stale_language_probe_cannot_disable_another_articles_language(self):
        self.respond(ARTICLES_PATH, self.article_index(first_langs=""))
        self.open_article("文章甲")
        self.respond("/articles/demo/first.md", "第一篇正文。")
        self.close_article()
        self.open_article("文章乙")
        self.respond("/articles/other/second.md", "第二篇正文。")
        self.respond("/articles/demo/first.en.md", method="HEAD", status=404)
        expect(self.page.locator("#reader-lang-en")).to_be_enabled()
        expect(self.page.locator("#reader-body .reader-prose")).to_have_text("第二篇正文。")

    def test_popstate_switches_article_title_and_discards_previous_body(self):
        self.respond(ARTICLES_PATH, self.article_index())
        self.open_article("文章甲")
        self.page.evaluate("""() => {
            history.pushState({ fliPushed: true }, '', '?read=other/second&lang=zh');
            window.dispatchEvent(new PopStateEvent('popstate'));
        }""")
        self.respond("/articles/other/second.md", "第二篇正文。")
        self.respond("/articles/demo/first.md", "第一篇正文。")
        expect(self.page.locator("#reader-title-text")).to_have_text("文章乙")
        expect(self.page.locator("#reader-body .reader-prose")).to_have_text("第二篇正文。")

    def test_reader_is_modal_and_escape_restores_focus_and_history(self):
        self.respond(ARTICLES_PATH, self.article_index())
        trigger = self.page.get_by_role("link", name="读中文全文：文章甲", exact=True)
        trigger.press("Enter")
        dialog = self.page.locator("#reader-drawer:modal")
        expect(dialog).to_be_visible()
        expect(self.page.locator("#reader-close")).to_be_focused()
        self.page.locator("#q").focus()
        expect(self.page.locator("#reader-close")).to_be_focused()
        self.respond("/articles/demo/first.md", "第一篇正文。")
        self.page.keyboard.press("Escape")
        self.page.wait_for_function("!new URL(location.href).searchParams.has('read')")
        expect(dialog).to_have_count(0)
        expect(trigger).to_be_focused()
        self.page.go_forward()
        expect(dialog).to_be_visible()
        self.page.mouse.click(10, 100)
        self.page.wait_for_function("!new URL(location.href).searchParams.has('read')")
        expect(trigger).to_be_focused()

    def test_delayed_close_event_does_not_close_reopened_reader(self):
        self.respond(ARTICLES_PATH, self.article_index())
        trigger = self.page.get_by_role("link", name="读中文全文：文章甲", exact=True)
        trigger.press("Enter")
        dialog = self.page.locator("#reader-drawer:modal")
        expect(dialog).to_be_visible()
        self.respond("/articles/demo/first.md", "第一篇正文。")
        # A native close event is queued separately from the history traversal.
        # Hold the first event until Forward has reopened the same dialog.
        self.page.evaluate("""() => {
            const drawer = document.getElementById('reader-drawer');
            drawer.addEventListener('close', event => {
                event.stopImmediatePropagation();
                window.heldReaderClose = event;
            }, {capture: true, once: true});
        }""")
        self.page.keyboard.press("Escape")
        self.page.wait_for_function("!new URL(location.href).searchParams.has('read')")
        self.page.wait_for_function("!!window.heldReaderClose")
        expect(trigger).to_be_focused()
        self.page.go_forward()
        expect(dialog).to_be_visible()
        self.page.evaluate("document.getElementById('reader-drawer').dispatchEvent(window.heldReaderClose)")
        expect(dialog).to_be_visible()
        expect(self.page.locator("#reader-close")).to_be_focused()
        self.assertEqual(self.page.evaluate("new URL(location.href).searchParams.get('read')"), "demo/first")
        # A genuine native close is still reconciled with history and focus.
        self.page.evaluate("document.getElementById('reader-drawer').close()")
        self.page.wait_for_function("!new URL(location.href).searchParams.has('read')")
        expect(dialog).to_have_count(0)
        expect(trigger).to_be_focused()

    def test_filter_and_load_more_keep_keyboard_position(self):
        rows = [[f"文章 {i}", f"{ORIGIN}/{i}", "demo", "2026-11-19", "", "", "", "", "", "news"] for i in range(325)]
        self.respond(ARTICLES_PATH, {"articles": rows})
        self.page.locator("#vendor-picker summary").click()
        self.page.locator('#vendor-list button[data-vendor="demo"]').click()
        expect(self.page.locator("#vendor-picker-label")).to_contain_text("demo")
        self.respond(VENDORS_PATH, VENDORS)
        expect(self.page.locator("#vendor-picker-label")).to_contain_text("Demo AI")
        expect(self.page.locator("#feed-reset")).to_have_accessible_name("清除筛选")
        expect(self.page.locator("#more-btn")).to_have_text("再显示 160 条（还有 165 条未显示）")
        self.page.locator("#more-btn").press("Enter")
        expect(self.page.get_by_role("link", name="文章 160")).to_be_focused()
        expect(self.page.locator("#more-btn")).to_have_text("显示剩余 5 条")

        self.page.locator('.nav-links a[data-nav-view="quotas"]').click()
        self.respond("/feeds/quotas.json", {"vendors": [{"id": "demo", "name": "Demo AI", "part": 1, "tiers": ["permanent"]}]})
        self.page.locator("#qq").fill("demo")
        self.page.locator("#q-reset").press("Enter")
        expect(self.page.locator("#qq")).to_be_focused()

    def test_theme_override_persists_and_can_return_to_system(self):
        self.page.emulate_media(color_scheme="light")
        scheme = self.page.locator('meta[name="color-scheme"]')
        button = self.page.locator("#theme-btn")
        expect(scheme).to_have_attribute("content", "light dark")
        button.click()
        expect(scheme).to_have_attribute("content", "dark")
        expect(self.page.locator("html")).to_have_css("color-scheme", "dark")
        expect(self.page.locator("body")).to_have_css("background-color", "rgb(14, 19, 25)")
        self.page.reload()
        expect(scheme).to_have_attribute("content", "dark")
        self.page.emulate_media(color_scheme="dark")
        expect(scheme).to_have_attribute("content", "dark")
        self.page.emulate_media(color_scheme="light")
        button.click()
        expect(scheme).to_have_attribute("content", "light dark")
        self.assertIsNone(self.page.evaluate("localStorage.getItem('fli-theme')"))
        self.page.emulate_media(color_scheme="dark")
        expect(self.page.locator("body")).to_have_css("background-color", "rgb(14, 19, 25)")

    def test_switching_tabs_does_not_restart_pending_feed_loads(self):
        self.page.locator("#tab-changes").click()
        self.page.locator("#tab-news").click()
        self.page.locator("#tab-changes").click()
        self.assertEqual(self.page.evaluate("fixture.seen").count("GET /feeds/intel-changes.json"), 1)
        self.respond("/feeds/intel-changes.json", {"items": []})

        self.page.locator('.nav-links a[data-nav-view="quotas"]').click()
        self.page.locator('.nav-links a[data-nav-view="news"]').click()
        self.page.locator('.nav-links a[data-nav-view="quotas"]').click()
        self.assertEqual(self.page.evaluate("fixture.seen").count("GET /feeds/quotas.json"), 1)
        self.respond("/feeds/quotas.json", {"vendors": []})

    def test_mobile_reader_steps_follow_results_and_remember_language(self):
        self.page.set_viewport_size({"width": 320, "height": 568})
        data = self.article_index()
        data["articles"][1][7] = "zh"
        data["articles"].insert(1, ["文章外链", ORIGIN + "/out", "demo", "2026-11-19", "", "", "0", "", "", "news"])
        data["articles"].append(["其他结果", ORIGIN + "/c", "demo", "2026-11-17", "", "third", "1", "both", "", "news"])
        self.respond(ARTICLES_PATH, data)
        self.page.locator("#q").fill("文章")
        expect(self.page.locator("#items .item")).to_have_count(3)
        self.page.get_by_role("link", name="读英文全文：文章甲").click()
        self.respond("/articles/demo/first.en.md", "First paragraph.\n\n" * 60)
        body = self.page.locator("#reader-body")
        prev = self.page.locator("#reader-prev")
        nxt = self.page.locator("#reader-next")
        expect(prev).to_be_disabled()
        body.evaluate("node => node.scrollTop = 400")
        expect(nxt).to_be_in_viewport()
        nxt.click()
        self.respond("/articles/other/second.md", "第二篇正文。")
        expect(body.locator(".reader-prose")).to_have_text("第二篇正文。")
        self.assertEqual(body.evaluate("node => node.scrollTop"), 0)
        expect(nxt).to_be_disabled()
        expect(self.page.locator(".reader-lang")).to_be_hidden()
        prev.click()
        self.respond("/articles/demo/first.en.md", "First paragraph.")
        expect(body.locator(".reader-prose")).to_have_text("First paragraph.")
        expect(self.page.locator("#reader-lang-zh")).to_be_visible()
        expect(self.page.locator("#reader-lang-en")).to_be_hidden()
        self.close_article()
        expect(self.page.locator("#q")).to_have_value("文章")
        expect(self.page.locator("#items .item")).to_have_count(3)

    def test_mobile_reader_header_never_clips_language_toggle(self):
        self.page.set_viewport_size({"width": 360, "height": 740})
        long_title = "QVAC TranscribePsy2: More Accurate Multilingual Speech Recognition, from Phone to GPU"
        self.respond(ARTICLES_PATH, {"articles": [
            [long_title, ORIGIN + "/long", "demo", "2026-12-10", long_title, "long", "1", "both", "", "news"],
        ]})
        self.open_article(long_title)
        self.respond("/articles/demo/long.md", "# " + long_title + "\n\n正文。")
        metrics = self.page.evaluate("""() => {
            const box = document.querySelector('.reader-lang');
            const rect = id => {
                const r = document.getElementById(id).getBoundingClientRect();
                return { left: r.left, right: r.right, width: r.width };
            };
            return {
                boxClientW: box.clientWidth,
                boxScrollW: box.scrollWidth,
                close: rect('reader-close'),
                zh: rect('reader-lang-zh'),
                en: rect('reader-lang-en'),
                orig: rect('reader-orig'),
            };
        }""")
        self.assertLessEqual(metrics["boxScrollW"], metrics["boxClientW"] + 1)
        self.assertGreaterEqual(metrics["close"]["left"], 0)
        self.assertLessEqual(metrics["zh"]["right"], metrics["en"]["left"] + 1)
        self.assertLessEqual(metrics["en"]["right"], metrics["orig"]["left"] + 1)
        self.assertLessEqual(metrics["orig"]["right"], 360)
