"""Digest page: index loading, deep links and markdown rendering."""

import json
import re
import unittest
from pathlib import Path

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError as exc:
    raise unittest.SkipTest("需要 Playwright 才能验证周报浏览页") from exc


HTML = Path(__file__).resolve().parent.parent / "docs/digest.html"
ORIGIN = "https://fixture.test"

WEEKLY_MD = """---
id: weekly-2026-W50
kind: weekly
period: 2026-W50
title: 2026 年第 50 周 LLM 情报周报
---

# 2026 年第 50 周 LLM 情报周报

> 覆盖 2026-12-07 至 2026-12-13。

本周免费额度整体微幅放宽，Demo AI 翻倍免费层配额，开发侧可重点关注新端点的直接替换方案。

## 额度与政策变化

- **2026-12-09 · Demo AI**：免费额度提高（[档案](https://demo.test/profile)）
- **安全拦截**：[点我](javascript:alert(1))

## 本期精选

- `省钱` **2026-12-08 · Demo AI**：[精选文章](https://demo.test/article) — 站内：[中文](/?read=demo/abc&lang=zh) — 推荐理由：直接降低推理调用成本。
"""

MONTHLY_MD = """---
id: monthly-2026-11
kind: monthly
period: 2026-11
title: 2026 年 11 月 LLM 情报月报
---

# 2026 年 11 月 LLM 情报月报

## 额度与政策变化

- **2026-11-30 · Demo AI**：月度汇总

## 本期精选

- **2026-11-20 · Demo AI**：月报精选

## 附录：月内额度与政策记录（按厂商）

### Demo AI（1 条）

- **2026-11-30 · Demo AI**：历史变化原文

## 附录：原厂模型发布记录

- **2026-11-30 · Demo AI**：历史发布公告

订阅：周报 RSS
"""

INDEX = {
    "count": 2,
    "digests": [
        {
            "kind": "weekly", "period": "2026-W50",
            "title": "2026 年第 50 周 LLM 情报周报",
            "start": "2026-12-07", "end": "2026-12-13", "updated": "2026-12-09",
            "status": "closed", "path": "digests/weekly/2026-W50.md",
            "summary": "2 条额度变化；1 个模型发布；3 篇精选",
            "counts": {"changes": 2, "releases": 1, "articles": 10, "selected": 3},
        },
        {
            "kind": "monthly", "period": "2026-11",
            "title": "2026 年 11 月 LLM 情报月报",
            "start": "2026-11-01", "end": "2026-11-30", "updated": "2026-11-30",
            "status": "closed", "path": "digests/monthly/2026-11.md",
            "summary": "1 条额度变化；4 篇精选",
            "counts": {"changes": 1, "releases": 0, "articles": 80, "selected": 4},
        },
    ],
}


class TestDigestPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        if not Path(playwright.chromium.executable_path).is_file():
            raise unittest.SkipTest("需要 Playwright Chromium 才能验证周报浏览页")
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)
        cls.html = HTML.read_text(encoding="utf-8")

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(15_000)

        def route(r):
            url = r.request.url
            if r.request.is_navigation_request() and url.startswith(ORIGIN + "/digest.html"):
                r.fulfill(content_type="text/html; charset=utf-8", body=self.html)
            elif url.endswith("/feeds/digests.json"):
                r.fulfill(content_type="application/json", body=json.dumps(INDEX, ensure_ascii=False))
            elif url.endswith("/digests/weekly/2026-W50.md"):
                r.fulfill(content_type="text/markdown; charset=utf-8", body=WEEKLY_MD)
            elif url.endswith("/digests/monthly/2026-11.md"):
                r.fulfill(content_type="text/markdown; charset=utf-8", body=MONTHLY_MD)
            else:
                r.abort()

        self.page.route(ORIGIN + "/**", route)

    def _open_digest(self, query=""):
        response = self.page.goto(ORIGIN + "/digest.html" + query, wait_until="load")
        self.assertIsNotNone(response)
        self.assertEqual(response.status, 200)
        # Wait for the asynchronous issue render and the fonts/layout it uses,
        # rather than clicking as soon as its details elements enter the DOM.
        expect(self.page.locator("#raw-link")).to_have_attribute(
            "href", re.compile(r"^digests/(weekly|monthly)/.*\.md$"), timeout=20_000)
        self.page.evaluate("() => document.fonts.ready.then(() => true)")

    def test_deep_link_renders_issue_and_hides_duplicate_h1(self):
        self._open_digest("?kind=weekly&period=2026-W50")
        expect(self.page.locator("#issue-title")).to_have_text("2026 年第 50 周 LLM 情报周报")
        expect(self.page.locator("#issue-body h2").first).to_have_text("额度与政策变化")
        expect(self.page.locator("#issue-body > h1")).to_be_hidden()
        expect(self.page.locator("#raw-link")).to_have_attribute(
            "href", "digests/weekly/2026-W50.md")
        expect(self.page.locator("#issues .issue")).to_have_count(1)
        expect(self.page.locator("#issue-body")).to_contain_text("本周免费额度整体微幅放宽")
        expect(self.page.locator("#issue-body li > code").first).to_have_text("省钱")
        # 站内深链的 & 只能转义一次，否则 lang 参数会变成 amp;lang。
        expect(self.page.locator("#issue-body a", has_text="中文")).to_have_attribute(
            "href", "/?read=demo/abc&lang=zh")
        # 危险协议（javascript:）必须被剥离，不得生成可执行链接。
        self.assertEqual(
            self.page.locator('#issue-body a[href^="javascript:"]').count(), 0)

    def test_tab_switch_updates_url_and_content(self):
        self._open_digest()
        expect(self.page.locator("#issue-title")).to_have_text("2026 年第 50 周 LLM 情报周报")
        self.page.get_by_role("button", name="月报", exact=True).click()
        expect(self.page.locator("#issue-title")).to_have_text("2026 年 11 月 LLM 情报月报")
        expect(self.page.locator("#issue-body")).to_contain_text("月度汇总")
        self.assertIn("kind=monthly", self.page.url)
        self.assertIn("period=2026-11", self.page.url)
        self.assertIn("2026 年 11 月 LLM 情报月报", self.page.title())
        expect(self.page.locator("#issues .issue")).to_have_count(1)

    def test_monthly_appendices_are_collapsed_and_individually_expandable(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self._open_digest("?kind=monthly&period=2026-11")
        details = self.page.locator("#issue-body details.digest-appendix")
        expect(details).to_have_count(2)
        expect(details.first.locator("li")).to_be_hidden()
        details.first.locator("summary").click()
        expect(details.first.locator("li")).to_be_visible()
        expect(details.last.locator("li")).to_be_hidden()
        expect(self.page.locator("#issue-body > p", has_text="订阅：")).to_be_visible()

    def test_rss_popover_copy_button_gives_feedback(self):
        self.page.add_init_script("""
            window.__copied = [];
            Object.defineProperty(navigator, 'clipboard', {
                value: { writeText: (t) => { window.__copied.push(t); return Promise.resolve(); } },
                configurable: true,
            });
        """)
        self._open_digest()
        expect(self.page.locator("#issue-title")).to_have_text("2026 年第 50 周 LLM 情报周报")
        self.page.locator("#rss-toggle").click()
        copy_btn = self.page.locator("#copy-btn")
        copy_btn.click()
        expect(copy_btn).to_have_text("已复制")
        self.assertTrue(
            any("llm-news-all.xml" in s for s in self.page.evaluate("window.__copied")),
            "RSS popover copy button should copy feed URL",
        )
