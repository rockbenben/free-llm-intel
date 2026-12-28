"""Responsive layout, mobile above-the-fold, dark-mode contrast, and theme toggle regressions."""

import functools
import http.server
import re
import socketserver
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        pass


class _DocsServer(socketserver.TCPServer):
    """将服务线程的异常交给 unittest 清理阶段报告。"""

    def __init__(self):
        self.error = None
        self.thread = threading.Thread(target=self._serve, name="responsive-http", daemon=True)
        super().__init__(("127.0.0.1", 0), functools.partial(_QuietHandler, directory=str(DOCS)))

    def start(self, add_cleanup):
        add_cleanup(self.stop)
        self.thread.start()

    def _serve(self):
        try:
            self.serve_forever(poll_interval=0.05)
        except BaseException as exc:
            self.error = exc

    def stop(self):
        # shutdown 等待服务循环结束，不能对未启动的线程调用。
        try:
            if self.thread.is_alive():
                self.shutdown()
            if self.thread.ident is not None:
                self.thread.join(timeout=5)
                if self.thread.is_alive():
                    raise TimeoutError("HTTP 服务线程未正常退出")
        finally:
            self.server_close()
        if self.error is not None:
            raise self.error


class TestDocsServer(unittest.TestCase):
    def test_request_and_shutdown_order(self):
        server = _DocsServer()
        calls = mock.Mock()
        calls.shutdown = server.shutdown = mock.Mock(wraps=server.shutdown)
        calls.join = server.thread.join = mock.Mock(wraps=server.thread.join)
        calls.close = server.server_close = mock.Mock(wraps=server.server_close)
        server.start(self.addCleanup)
        with closing(HTTPConnection(*server.server_address, timeout=5)) as conn:
            conn.request("HEAD", "/")
            self.assertEqual(conn.getresponse().status, 200)
        self.doCleanups()
        self.assertEqual(calls.mock_calls, [mock.call.shutdown(), mock.call.join(timeout=5), mock.call.close()])
        self.assertFalse(server.thread.is_alive())
        self.assertEqual(server.fileno(), -1)

    def test_start_failure_closes_socket_without_shutdown(self):
        server = _DocsServer()
        with mock.patch.object(server.thread, "start", side_effect=RuntimeError("start failed")), \
                mock.patch.object(server, "shutdown") as shutdown:
            with self.assertRaisesRegex(RuntimeError, "start failed"):
                server.start(self.addCleanup)
            self.doCleanups()
            shutdown.assert_not_called()
        self.assertEqual(server.fileno(), -1)

    def test_class_setup_failure_stops_idle_server_before_other_cleanup(self):
        server = _DocsServer()
        events = []

        class Interrupted(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                cls.addClassCleanup(lambda: events.append(("playwright", server.fileno())))
                server.start(cls.addClassCleanup)
                cls.addClassCleanup(lambda: events.append(("browser", server.thread.is_alive())))
                raise RuntimeError("setup failed")

            def runTest(self):
                pass

        result = unittest.TestSuite([Interrupted()]).run(unittest.TestResult())
        self.assertEqual(len(result.errors), 1)
        self.assertIn("setup failed", result.errors[0][1])
        self.assertEqual(events, [("browser", True), ("playwright", -1)])
        self.assertFalse(server.thread.is_alive())

    def test_worker_failure_reaches_unittest(self):
        server = _DocsServer()
        server.service_actions = mock.Mock(side_effect=RuntimeError("worker failed"))
        case = unittest.FunctionTestCase(lambda: server.thread.join(timeout=5))
        server.start(case.addCleanup)
        result = case.run()
        self.assertEqual(len(result.errors), 1)
        self.assertIn("RuntimeError: worker failed", result.errors[0][1])
        self.assertFalse(server.thread.is_alive())
        self.assertEqual(server.fileno(), -1)


def _sample_article_ref() -> str:
    articles_dir = DOCS / "articles"
    for vendor_dir in sorted(articles_dir.iterdir()):
        if not vendor_dir.is_dir():
            continue
        for md in sorted(vendor_dir.glob("*.md")):
            if not md.name.endswith(".en.md"):
                return f"{vendor_dir.name}/{md.stem}"
    raise RuntimeError("No sample article markdown found in docs/articles")


def _parse_rgb(color_str: str) -> tuple[int, int, int]:
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", color_str)
    if not m:
        raise ValueError(f"Unsupported color string: {color_str}")
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (chan(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(fg: str, bg: str) -> float:
    l1 = _relative_luminance(_parse_rgb(fg))
    l2 = _relative_luminance(_parse_rgb(bg))
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


class TestResponsiveStyles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise unittest.SkipTest("需要 Playwright 才能验证响应式样式") from exc

        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        if not Path(cls.playwright.chromium.executable_path).is_file():
            raise unittest.SkipTest("需要 Playwright Chromium 才能验证响应式样式")

        server = _DocsServer()
        server.start(cls.addClassCleanup)
        cls.base = f"http://127.0.0.1:{server.server_address[1]}"

        cls.browser = cls.playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)
        cls.sample_article = _sample_article_ref()

    def _new_page(self, **options):
        page = self.browser.new_page(**options)
        local = urlsplit(self.base)

        def offline_route(route):
            remote = urlsplit(route.request.url)
            if (remote.scheme, remote.netloc) == (local.scheme, local.netloc):
                return route.continue_()
            # External media availability is checked separately. Layout tests must
            # not depend on an arbitrary CDN loading within Playwright's timeout.
            if route.request.resource_type == "image":
                return route.fulfill(content_type="image/svg+xml", body=(
                    '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480">'
                    '<rect width="640" height="480" fill="gray"/></svg>'))
            return route.abort()

        page.route("**/*", offline_route)
        return page

    def _goto(self, page, path: str):
        # A network-idle window is not a rendering contract. On cold or busy CI
        # hosts the 5-second action timeout can expire even for valid static pages.
        # Wait for actual HTTP success and the relevant content instead, with a
        # bounded browser readiness budget independent of action timing.
        response = page.goto(self.base + path, wait_until="load", timeout=20000)
        self.assertIsNotNone(response, f"No HTTP response for {path}")
        self.assertTrue(response.ok, f"HTTP {response.status} for {path}")
        route = urlsplit(path)
        if route.path == "/":
            tab = parse_qs(route.query).get("tab", ["news"])[0]
            selector = {"changes": "#changes-list .item", "quotas": "#quotas-list .qrow"}.get(tab, "#items .item")
            page.locator(selector).first.wait_for(state="visible", timeout=20000)
        elif route.path == "/read.html":
            page.locator("#article-foot").wait_for(state="visible", timeout=20000)
        elif route.path == "/digest.html":
            page.wait_for_function("() => document.querySelector('#raw-link').getAttribute('href') !== '#'", timeout=20000)
        page.wait_for_function("() => !document.fonts || document.fonts.status === 'loaded'", timeout=20000)

    def test_zero_horizontal_overflow_desktop_and_mobile(self):
        routes = [
            "/",
            "/?tab=changes",
            "/?tab=quotas",
            f"/read.html?read={self.sample_article}&lang=zh",
            "/digest.html",
            "/releases/",
            "/digests/",
            "/vendors/",
            "/rss/",
        ]
        for label, vp in (("desktop", {"width": 1280, "height": 800}),
                          ("mobile360", {"width": 360, "height": 740})):
            page = self._new_page(viewport=vp)
            try:
                page.set_default_timeout(15000)
                for route in routes:
                    with self.subTest(viewport=label, route=route):
                        self._goto(page, route)
                        metrics = page.evaluate("""() => ({
                            scrollWidth: document.documentElement.scrollWidth,
                            innerWidth: window.innerWidth,
                        })""")
                        self.assertLessEqual(
                            metrics["scrollWidth"],
                            metrics["innerWidth"],
                            f"Horizontal overflow at {label} {route}: {metrics}",
                        )
            finally:
                page.close()

    def test_dark_mode_primary_button_wcag_contrast(self):
        page = self._new_page(
            viewport={"width": 1280, "height": 800},
            color_scheme="dark",
        )
        self.addCleanup(page.close)
        page.set_default_timeout(15000)
        for route in ("/", "/digest.html", "/releases/", "/digests/", "/rss/", "/free-api/"):
            with self.subTest(route=route):
                self._goto(page, route)
                if route == "/":
                    page.locator("#rss-toggle").click()
                    btn = page.locator("#rss-menu .btn.primary").first
                else:
                    btn = page.locator("main .btn.primary").first
                btn.wait_for(state="visible")
                for state in ("rest", "hover"):
                    if state == "hover":
                        btn.hover()
                        page.wait_for_timeout(180)
                    colors = btn.evaluate("""el => {
                        const cs = getComputedStyle(el);
                        return { fg: cs.color, bg: cs.backgroundColor };
                    }""")
                    ratio = _contrast_ratio(colors["fg"], colors["bg"])
                    self.assertGreaterEqual(
                        ratio, 4.5,
                        f"Low dark-mode {state} contrast on {route}: {ratio:.2f} ({colors})",
                    )

    def test_skip_link_and_free_api_table_alignment(self):
        page = self._new_page(viewport={"width": 1280, "height": 800})
        self.addCleanup(page.close)
        page.set_default_timeout(15000)
        for route in ("/", "/read.html?read=" + self.sample_article + "&lang=zh", "/digest.html", "/free-api/"):
            with self.subTest(route=route):
                self._goto(page, route)
                has_skip = page.evaluate("""() => {
                    const link = document.querySelector('a.skip-link[href="#main-content"]');
                    const target = document.getElementById('main-content');
                    return Boolean(link && target);
                }""")
                self.assertTrue(has_skip, f"Missing skip link or #main-content on {route}")

        self._goto(page, "/free-api/")
        delta = page.evaluate("""() => {
            const cells = document.querySelectorAll('table.data tbody tr:first-child td');
            if (cells.length < 3) return 999;
            const firstTop = cells[0].firstElementChild.getBoundingClientRect().top;
            const secondTop = cells[1].firstElementChild.getBoundingClientRect().top;
            const thirdTop = cells[2].firstElementChild.getBoundingClientRect().top;
            return Math.max(Math.abs(firstTop - secondTop), Math.abs(firstTop - thirdTop));
        }""")
        self.assertLessEqual(delta, 4, f"Table columns vertically misaligned by {delta}px")

    def test_phone_news_toolbar_keeps_search_visible(self):
        from playwright.sync_api import expect

        page = self._new_page(viewport={"width": 360, "height": 740}, has_touch=True)
        self.addCleanup(page.close)
        self._goto(page, "/")
        first = page.locator("#items .item").first
        first.wait_for()
        self.assertLess(first.bounding_box()["y"], 190)
        search = page.locator("#q")
        width = search.bounding_box()["width"]
        self.assertGreater(width, 120)
        search.tap()
        expect(search).to_be_focused()
        self.assertAlmostEqual(search.bounding_box()["width"], width, delta=1)
        search.fill("DeepSeek")
        page.locator("#feed-reset").tap()
        expect(search).to_have_value("")
        picker = page.locator("#vendor-picker summary")
        picker.tap()
        extras = page.locator("#include-extras")
        extras.tap()
        expect(extras).to_be_checked()
        expect(page.locator(".vendor-panel")).to_be_hidden()
        page.locator("#tab-releases").tap()
        picker.tap()
        expect(extras).to_be_hidden()
        page.locator("#vendor-done").tap()
        page.locator("#tab-news").tap()
        page.set_viewport_size({"width": 1280, "height": 800})
        expect(page.locator("#notice-filter #include-extras")).to_be_visible()
        expect(extras).to_be_checked()

    def test_mobile_follow_from_a_news_card(self):
        from playwright.sync_api import expect

        page = self._new_page(viewport={"width": 320, "height": 568}, has_touch=True)
        self.addCleanup(page.close)
        self._goto(page, "/")
        vendor = page.locator("#items .row-vendor").nth(8)
        vendor.wait_for()
        weekly = page.locator(".nav-links a").last.bounding_box()
        rss = page.locator("#rss-menu summary").bounding_box()
        self.assertLessEqual(weekly["x"] + weekly["width"], rss["x"])
        name = vendor.inner_text()
        vendor.tap()
        picker = page.locator("#vendor-picker summary")
        expect(picker).to_contain_text(name)
        picker.tap()
        follow = page.get_by_role("button", name="关注 " + name, exact=True)
        expect(follow).to_be_visible()
        # The selected vendor is at the top: no extra action row or deep scrolling.
        expect(page.locator(".vendor-entry").first).to_contain_text(name)
        follow.tap()
        expect(page.get_by_role("button", name="取消关注 " + name, exact=True)).to_be_visible()
        expect(page.locator("#followed-vendors")).to_be_visible()
        expect(page.locator("#vendor-list .vendor-follow[aria-pressed=true]")).to_have_count(1)
        page.get_by_role("button", name="取消关注 " + name, exact=True).tap()
        expect(page.locator("#followed-vendors")).to_be_hidden()
        page.locator("#vendor-done").tap()
        expect(picker).to_contain_text(name)

    def test_mobile_vendor_picker_follow_mode_and_reset(self):
        from playwright.sync_api import expect

        page = self._new_page(viewport={"width": 320, "height": 568}, has_touch=True)
        self.addCleanup(page.close)
        self._goto(page, "/")
        page.locator("#items .item").first.wait_for()
        picker = page.locator("#vendor-picker summary")
        picker.tap()
        expect(page.locator("#vendor-q")).not_to_be_focused()
        page.locator(".vendor-follow").first.tap()
        panel = page.locator(".vendor-panel").bounding_box()
        self.assertLessEqual(panel["x"] + panel["width"], 320)
        self.assertLessEqual(panel["y"] + panel["height"], 568)
        page.locator("#vendor-done").tap()
        expect(picker).to_be_focused()
        expect(page.locator(".vendor-panel")).to_be_hidden()
        picker.tap()
        page.locator("#followed-vendors").tap()
        expect(picker).to_have_accessible_name(re.compile("只看关注"))
        expect(page.locator("#feed-reset")).to_be_enabled()
        picker.tap()
        page.locator("#all-vendors").tap()
        expect(picker).to_contain_text("筛选")
        expect(page.locator("#feed-reset")).to_be_disabled()
        picker.tap()
        page.locator(".vendor-entry .vendor-opt").evaluate_all(
            "buttons => buttons.sort((a,b) => b.innerText.length - a.innerText.length)[0].click()")
        expect(page.locator("#feed-reset")).to_be_enabled()
        self.assertGreater(page.locator("#q").bounding_box()["width"], 120)
        page.locator("#feed-reset").tap()
        expect(page.locator("#q")).not_to_be_focused()

    def test_feed_filter_toolbar_keeps_layout_stable(self):
        from playwright.sync_api import expect

        for width in (320, 360, 640, 768, 901, 1280, 1712):
            page = self._new_page(viewport={"width": width, "height": 800}, has_touch=width <= 640)
            page.set_default_timeout(8000)
            try:
                self._goto(page, "/")
                for scope, stream in (("news", "#items"), ("releases", "#releases-list"), ("changes", "#changes-list")):
                    with self.subTest(width=width, scope=scope):
                        page.locator("#tab-" + scope).click()
                        page.locator(stream + " .item").first.wait_for()
                        reset = page.locator("#feed-reset")
                        expect(reset).to_be_disabled()
                        expect(reset).to_be_hidden()
                        count = page.locator("#count")
                        expect(count).to_have_text(re.compile(r"共 \d+ 条"))
                        search = page.locator("#q")
                        picker = page.locator("#vendor-picker summary")
                        def measure():
                            return page.evaluate("""sel => {
                                const box = e => {const r=e.getBoundingClientRect(); return [r.top+scrollY,r.height,r.width]};
                                return [box(document.querySelector('#view-feed .toolbar')),
                                        box(document.querySelector(sel))[0],
                                        box(document.querySelector('#q')), box(document.querySelector('#feed-reset')),
                                        document.documentElement.scrollWidth <= document.documentElement.clientWidth];
                            }""", stream)
                        before=measure()
                        self.assertTrue(before[-1], 'Horizontal overflow before filtering')
                        picker.click()
                        page.locator(".vendor-entry .vendor-follow[aria-pressed=false]").first.click()
                        page.locator("#followed-vendors").click()
                        expect(reset).to_be_enabled()
                        expect(picker).to_have_accessible_name(re.compile("只看关注"))
                        after=measure()
                        self.assertEqual(before,after)
                        self.assertTrue(page.locator("#vendor-current-label").evaluate(
                            "e => e.scrollWidth <= e.clientWidth+1"))
                        search.fill("nonexistent-search-12345")
                        expect(count).to_have_text("共 0 条")
                        # Empty result still retains the exact toolbar geometry.
                        self.assertEqual(before[0],measure()[0])
                        self.assertEqual(before[2:],measure()[2:])
                        reset.click()
                        expect(reset).to_be_disabled()
                        page.locator(stream + " .item").first.wait_for()
                        self.assertEqual(before,measure())
                        picker.click()
                        page.locator(".vendor-entry .vendor-opt").first.click()
                        expect(reset).to_be_enabled()
                        self.assertEqual(before,measure())
                        reset.click()
                        expect(reset).to_be_disabled()
                        self.assertEqual(before,measure())
                        if scope == "changes":
                            page.locator('[data-change-type="usage_terms"]').click()
                            expect(reset).to_be_enabled()
                            self.assertEqual(before,measure())
                            reset.click()
                            self.assertEqual(before,measure())
            finally:
                page.close()

    def test_mobile_above_the_fold_reachability(self):
        page = self._new_page(viewport={"width": 360, "height": 740})
        self.addCleanup(page.close)
        page.set_default_timeout(15000)

        self._goto(page, "/digest.html")
        page.wait_for_function(
            "() => !document.getElementById('issue-title').textContent.includes('加载中')"
        )
        issue_top = page.locator("#issue-title").bounding_box()["y"]
        self.assertLess(issue_top, 360, f"#issue-title buried at y={issue_top}")

        self._goto(page, "/")
        page.locator("#items .item").first.wait_for(state="visible")
        item_top = page.locator("#items .item").first.bounding_box()["y"]
        self.assertLess(item_top, 220, f"First news item buried at y={item_top}")
        topbar_h = page.locator("header.topbar").bounding_box()["height"]
        self.assertLessEqual(topbar_h, 56, f"Mobile topbar too tall: {topbar_h}px")

        self._goto(page, f"/read.html?read={self.sample_article}&lang=zh")
        reader_bar_h = page.locator("header.reader-topbar").bounding_box()["height"]
        self.assertLessEqual(reader_bar_h, 56, f"Reader topbar too tall: {reader_bar_h}px")

    def test_mobile_rss_popover_stays_within_viewport(self):
        page = self._new_page(viewport={"width": 360, "height": 740})
        self.addCleanup(page.close)
        page.set_default_timeout(15000)
        for route in ("/", "/digest.html", "/rss/"):
            with self.subTest(route=route):
                self._goto(page, route)
                page.locator("#rss-toggle").click()
                panel = page.locator("#subscribe-panel")
                panel.wait_for(state="visible")
                box = panel.bounding_box()
                self.assertGreaterEqual(box["x"], 0, f"RSS popover clipped on left at {route}: {box}")
                self.assertLessEqual(box["x"] + box["width"], 360, f"RSS popover clipped on right at {route}: {box}")

    def test_flagship_simplification_metrics(self):
        page = self._new_page(viewport={"width": 1440, "height": 900})
        self.addCleanup(page.close)
        page.set_default_timeout(15000)

        self._goto(page, "/")
        page.locator("#items .item").first.wait_for(state="visible")
        metrics = page.evaluate("""() => {
            const topbarControls = document.querySelectorAll('.topbar a, .topbar button, .topbar summary').length;
            const firstItemY = document.querySelector('#items .item').getBoundingClientRect().top;
            const visibleControlsAbove = Array.from(document.querySelectorAll('a, button, summary, input')).filter(el => {
                if (!el.offsetParent || getComputedStyle(el).visibility === 'hidden') return false;
                if (el.closest('.nav-rss-panel, .vendor-panel, .skip-link')) return false;
                return el.getBoundingClientRect().bottom <= firstItemY;
            }).length;
            return { topbarControls, firstItemY, visibleControlsAbove };
        }""")
        # Topbar has brand + 3 primary navs + 3 utility controls (RSS, EN, Theme) = 7 top-level triggers
        self.assertLessEqual(metrics["topbarControls"], 14)
        self.assertLessEqual(metrics["visibleControlsAbove"], 14, f"Too many controls above content: {metrics}")
        self.assertLess(metrics["firstItemY"], 180, f"Desktop first item pushed down to y={metrics['firstItemY']}")

        # Quotas view defaults to verified free offers first (never paid-only at #1)
        self._goto(page, "/?tab=quotas")
        page.locator("#quotas-list .qrow").first.wait_for(state="visible")
        first_row = page.locator("#quotas-list .qrow").first.inner_text()
        self.assertNotIn("无公开赠送政策", first_row)
        self.assertIn("常设免费", first_row)

    def test_theme_toggle_persists_across_pages(self):
        from playwright.sync_api import expect

        for route in ("/digest.html", f"/read.html?read={self.sample_article}&lang=zh", "/releases/"):
            with self.subTest(route=route):
                page = self._new_page(
                    viewport={"width": 360, "height": 740},
                    color_scheme="light",
                )
                try:
                    page.set_default_timeout(15000)
                    self._goto(page, route)
                    btn = page.locator("#theme-btn")
                    expect(btn).to_be_visible()
                    btn.click()
                    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                    self.assertEqual(page.evaluate("localStorage.getItem('fli-theme')"), "dark")
                    response = page.reload(wait_until="load", timeout=20000)
                    self.assertIsNotNone(response)
                    self.assertTrue(response.ok)
                    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
                    page.locator("#theme-btn").click()
                    self.assertIsNone(page.evaluate("localStorage.getItem('fli-theme')"))
                finally:
                    page.close()
