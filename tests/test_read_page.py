"""Tests for the standalone article reader page (docs/read.html)."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
READ_HTML = ROOT / "docs" / "read.html"
INDEX_HTML = ROOT / "docs" / "index.html"
ORIGIN = "https://fixture.test"


class TestReadPagePureLogic(unittest.TestCase):
    """Node-based pure logic & mdToHtml parity tests for docs/read.html."""

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_formula_image_alt_with_escaped_brackets_and_stars(self):
        script = r"""
const fs = require('fs'), assert = require('assert');
for (const [path,id,name] of [['docs/index.html','fli-core','FLI'],['docs/read.html','fli-read-core','FLI_READ']]) {
 const source = fs.readFileSync(path,'utf8');
 const code = source.split('<script id="' + id + '">')[1].split('</script>')[0];
 const api = new Function(code + ';return ' + name + ';')();
 const md = String.raw`Cost: ![\[ input tokens / 1000 \]*price + \[ output tokens / 1000 \]*price](https://x.test/formula.png).`;
 const html = api.mdToHtml(md);
 assert(html.includes('<img src="https://x.test/formula.png" alt="[ input tokens / 1000 ]*price + [ output tokens / 1000 ]*price"'),html);
 assert(!html.includes('<em>'),html);
 const linked = api.mdToHtml(String.raw`[![a \[b\] *c*](https://x.test/a.png)](https://x.test/full)`);
 assert(linked.includes('href="https://x.test/full"'),linked);
 assert(linked.includes('alt="a [b] *c*"'),linked);
}
"""
        proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    @unittest.skipUnless(shutil.which("node"), "Node required")
    def test_quoted_list_is_structural_in_both_readers(self):
        script = """
const fs = require('fs'), assert = require('assert');
for (const [path,id,name] of [['docs/index.html','fli-core','FLI'],['docs/read.html','fli-read-core','FLI_READ']]) {
 const source = fs.readFileSync(path,'utf8');
 const code = source.split('<script id="' + id + '">')[1].split('</script>')[0];
 const api = new Function(code + ';return ' + name + ';')();
 const html = api.mdToHtml('> Rules:\\n>\\n> - First\\n>     2. Nested\\n> - Return `null`.\\n>\\n> End.');
 assert(html.includes('<blockquote><p>Rules:</p><ul><li>First<ol start="2"><li>Nested</li></ol></li><li>Return <code>null</code>.</li></ul><p>End.</p></blockquote>'), html);
 assert(api.mdToHtml('> plain\\n> quote').includes('<blockquote>plain<br>quote</blockquote>'));
}
"""
        proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    @unittest.skipUnless(shutil.which("node"), "需要 node 验证嵌套列表")
    def test_nested_lists_preserve_parent_numbering_in_both_readers(self):
        script = """
const fs = require('fs'), assert = require('assert');
for (const [path,id,name] of [['docs/index.html','fli-core','FLI'],['docs/read.html','fli-read-core','FLI_READ']]) {
 const source = fs.readFileSync(path,'utf8');
 const code = source.split('<script id="' + id + '">')[1].split('</script>')[0];
 const api = new Function(code + ';return ' + name + ';')();
 const html = api.mdToHtml('3. Checks\\n    - Unit\\n    - Integration\\n        2. Case A\\n4. Ship\\n\\n- Independent');
 assert(html.includes('<ol start="3"><li>Checks<ul><li>Unit</li><li>Integration<ol start="2"><li>Case A</li></ol></li></ul></li><li>Ship</li></ol>'), html);
 assert(html.includes('<ul><li>Independent</li></ul>'), html);
}
"""
        proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    @unittest.skipUnless(shutil.which("node"), "需要 node 验证阅读页下划线")
    def test_underline_only_in_text_not_code_links_or_image_attributes(self):
        script = """
const fs = require('fs'), assert = require('assert');
for (const [path,id,name] of [['docs/index.html','fli-core','FLI'],['docs/read.html','fli-read-core','FLI_READ']]) {
 const source = fs.readFileSync(path,'utf8');
 const code = source.split('<script id="' + id + '">')[1].split('</script>')[0];
 const api = new Function(code + ';return ' + name + ';')();
 const md = '| A | B |\\n| --- | --- |\\n| Old | <u>New</u> |\\n\\n'
 + '`<u>literal</u>` [link](https://x.test/<u>path</u>) ![<u>alt</u>](https://x.test/a.png) <u onclick="alert(1)">bad</u> &lt;u&gt;literal&lt;/u&gt;';
 const html = api.mdToHtml(md);
 assert(html.includes('<td><u>New</u></td>'), html);
 assert(html.includes('<code>&lt;u&gt;literal&lt;/u&gt;</code>'), html);
 assert(html.includes('href="https://x.test/&lt;u&gt;path&lt;/u&gt;"'), html);
 assert(html.includes('alt="&lt;u&gt;alt&lt;/u&gt;"'), html);
 assert(!html.includes('<u onclick'), html);
 assert.strictEqual((html.match(/<u>/g)||[]).length,1,html);
 const deleted = api.mdToHtml('<del>old</del> `<del>literal</del>` [x](https://x.test/<del>path</del>) ![<del>alt</del>](https://x.test/a.png) <del onclick="alert(1)">bad</del>');
 assert(deleted.includes('<del>old</del>'), deleted);
 assert(deleted.includes('<code>&lt;del&gt;literal&lt;/del&gt;</code>'), deleted);
 assert.strictEqual((deleted.match(/<del>/g)||[]).length,1,deleted);

}
"""
        proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    @unittest.skipUnless(shutil.which("node"), "需要 node 才能运行独立阅读页核心逻辑测试")
    def test_md_to_html_matches_index_page(self):
        fixtures = [
            "# Title\n\nHello **world** and `code`.\n",
            "See [docs](https://x.test/a) and ![alt](https://x.test/p.png).\n",
            "[js](javascript:alert(1)) ![x](javascript:alert(1)) ![ok](data:image/png;base64,AAAA)\n",
            "| Model | Score |\n|---|---|\n| A | 1 |\n",
            "- a\n- b\n\n1. one\n2. two\n\n> quoted\n\n```py\nprint(1)\n```\n",
            "![a](https://x.test/1.png)\n\n95%\n\n准确率\n\n![b](https://x.test/2.png)\n\n2x\n\n速度\n",
        ]
        script = (
            "const fs = require('fs');"
            "const assert = require('assert');"
            "const idxHtml = fs.readFileSync('docs/index.html', 'utf8');"
            "const readHtml = fs.readFileSync('docs/read.html', 'utf8');"
            "const m1 = idxHtml.match(/<script id=\"fli-core\">([\\s\\S]*?)<\\/script>/);"
            "const m2 = readHtml.match(/<script id=\"fli-read-core\">([\\s\\S]*?)<\\/script>/);"
            "if (!m1 || !m2) throw new Error('missing core script');"
            "const FLI = new Function(m1[1] + '\\n;return FLI;')();"
            "const FLI_READ = new Function(m2[1] + '\\n;return FLI_READ;')();"
            "const image = (n) => '[![figure ' + n + '](https://example.test/' + n + '.png)](https://example.test/view/' + n + ')';"
            "const gallery = image(1) + '\\n\\n' + image(2);"
            "const stats = image(1) + '\\n\\n95%\\n\\nAccuracy\\n\\n' + image(2) + '\\n\\n2x\\n\\nSpeed';"
            "for (const [kind, md] of [['media-grid', gallery], ['stat-grid', stats]]) {"
            "  const html = FLI_READ.mdToHtml(md);"
            "  assert.strictEqual(html, FLI.mdToHtml(md));"
            "  assert(html.includes(kind));"
            "  for (const id of [1, 2]) {"
            "    assert(html.includes('<a href=\"https://example.test/view/' + id + '\"><img '));"
            "  }"
            "}"
            "const fixtures = JSON.parse(fs.readFileSync(0, 'utf8'));"
            "const longTable = '| A | B |\\n| --- | --- |\\n' + Array.from({length: 41},(_,i)=>'| '+i+' | 1 |').join('\\n');"
            "for (const lang of ['zh','en']) {"
            " const output=FLI_READ.mdToHtml(longTable,lang);"
            " assert.strictEqual(output,FLI.mdToHtml(longTable,lang));"
            " assert(output.includes('<details class=\"reader-data-table\">'));"
            " assert(output.includes(lang==='en'?'41 rows':'41 行'));"
            " assert.strictEqual((output.match(/<tr>/g)||[]).length,42);"
            "}"
            "assert(!FLI_READ.mdToHtml('| A |\\n| --- |\\n| 1 |','zh').includes('<details'));"
            "for (const md of fixtures) {"
            "  assert.strictEqual(FLI_READ.mdToHtml(md), FLI.mdToHtml(md));"
            "}"
            "assert.deepStrictEqual(FLI_READ.parseTarget('?read=demo/abc_1-2&lang=en'),"
            "  { vendor: 'demo', slug: 'abc_1-2', lang: 'en' });"
            "assert.strictEqual(FLI_READ.parseTarget('?read=../secret/x'), null);"
            "assert.strictEqual(FLI_READ.parseTarget('?read=demo/a/b'), null);"
            "assert.strictEqual(FLI_READ.parseTarget(''), null);"
            "const fm = FLI_READ.parseFrontmatter('---\\ntitle: A: B\\nurl: https://x.test/p\\n---\\n\\nBody');"
            "assert.strictEqual(fm.meta.title, 'A: B');"
            "assert.strictEqual(fm.meta.url, 'https://x.test/p');"
            "assert.strictEqual(fm.body.trim(), 'Body');"
            "assert.strictEqual(FLI_READ.safeHttpUrl('javascript:alert(1)'), '');"
            "assert.strictEqual(FLI_READ.safeHttpUrl('https://demo.test/a'), 'https://demo.test/a');"
        )
        proc = subprocess.run(
            ["node", "-e", script],
            input=json.dumps(fixtures),
            capture_output=True,
            text=True,
            encoding="utf-8",
            cwd=str(ROOT),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)


class TestReadPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise unittest.SkipTest("需要 Playwright 才能验证独立阅读页") from exc
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        if not Path(cls.playwright.chromium.executable_path).is_file():
            raise unittest.SkipTest("需要 Playwright Chromium 才能验证独立阅读页")
        cls.browser = cls.playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)
        cls.read_html = READ_HTML.read_text(encoding="utf-8")
        cls.index_html = INDEX_HTML.read_text(encoding="utf-8")

    def test_authored_icons_stay_inline_with_prose_without_shrinking_figures(self):
        import re
        for source, core_id, name in (
            (self.read_html, "fli-read-core", "FLI_READ"),
            (self.index_html, "fli-core", "FLI"),
        ):
            with self.subTest(reader=name):
                page = self.browser.new_page(viewport={"width": 390, "height": 844})
                try:
                    styles = "\n".join(re.findall(r"<style[^>]*>([\s\S]*?)</style>", source))
                    js = re.search(r'<script id="' + core_id + r'">([\s\S]*?)</script>', source).group(1)
                    page.set_content("<style>" + styles + "</style><div class='reader-body'></div>")
                    page.evaluate("""({js, name}) => {
                      const api = new Function(js + ';return ' + name + ';')();
                      const wrap = document.querySelector('.reader-body');
                      const data = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+i7f8AAAAASUVORK5CYII=';
                      const md = '![A icon](' + data + ') Model A\\n\\n'
                        + '| Model | Result |\\n| --- | --- |\\n| ![B 图标](' + data + ') Model B | 42 |\\n\\n'
                        + '![Architecture icon](' + data + ')\\n\\n'
                        + '![Performance chart](' + data + ')';
                      wrap.innerHTML = api.mdToHtml(md);
                      api.prepareMedia(wrap, '', true);
                    }""", {"js": js, "name": name})
                    self.assertEqual(page.locator("img.inline-icon").count(), 2)
                    self.assertEqual(page.locator("img.inline-icon").first.evaluate(
                        "(el) => getComputedStyle(el).display"), "inline-block")
                    self.assertEqual(page.locator("img:not(.inline-icon)").count(), 2)
                finally:
                    page.close()

    def test_logo_matte_keeps_white_and_black_logos_visible_in_both_readers(self):
        import re
        for source in (self.read_html, self.index_html):
            with self.subTest(reader="standalone" if source == self.read_html else "embedded"):
                page = self.browser.new_page()
                try:
                    styles = "\n".join(re.findall(r"<style[^>]*>([\s\S]*?)</style>", source))
                    page.set_content("<style>" + styles + "</style><div class='reader-body'>"
                                     "<img alt='Partner Logo'><img alt='Partners logos'>"
                                     "<img alt='合作伙伴标志'><img alt='Vault diagram' src='/step.svg'>"
                                     "<img alt='流程示意图' src='/step2.svg'><img alt='Performance chart'></div>")
                    colors = page.locator(".reader-body img").evaluate_all(
                        "(imgs) => imgs.map(i => getComputedStyle(i).backgroundColor)")
                    self.assertEqual(colors[:5], ["rgb(118, 118, 118)"] * 5)
                    self.assertEqual(colors[5], "rgba(0, 0, 0, 0)")
                finally:
                    page.close()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.set_default_timeout(5000)

        self.vendors_payload = {"vendors": [
            {"id": "demo", "brand": "Demo AI", "feed": ORIGIN + "/feeds/llm-news-demo.xml", "rank": 0},
        ]}
        self.articles_payload = {
            "fields": ["title", "url", "vendor", "date", "original_title", "slug", "readable", "langs", "link", "kind"],
            "articles": [
                ["第一篇文章", "https://demo.test/first", "demo", "2026-12-10", "First Article", "first", "1", "both", "", "news"],
                ["缺失正文文章", "https://demo.test/missing", "demo", "2026-12-09", "Missing Article", "missing", "1", "both", "", "news"],
            ],
        }
        self.bodies = {
            "/articles/demo/first.md": (
                "---\n"
                "vendor: demo\n"
                "title: 第一篇文章\n"
                "original_title: First Article\n"
                "url: https://demo.test/first\n"
                "date: 2026-12-10\n"
                "lang: zh\n"
                "translator: agent\n"
                "---\n\n"
                "# 第一篇文章\n\n"
                "这是中文正文内容。\n"
            ),
            "/articles/demo/first.en.md": (
                "---\n"
                "vendor: demo\n"
                "title: First Article\n"
                "original_title: First Article\n"
                "url: https://demo.test/first\n"
                "date: 2026-12-10\n"
                "lang: en\n"
                "---\n\n"
                "# First Article\n\n"
                "This is the English body.\n"
            ),
            "/articles/demo/only_en.en.md": (
                "---\n"
                "vendor: demo\n"
                "title: English Only Post\n"
                "url: https://demo.test/only-en\n"
                "date: 2026-12-08\n"
                "lang: en\n"
                "---\n\n"
                "Only English exists.\n"
            ),
            "/articles/demo/xss.md": (
                "---\n"
                "vendor: demo\n"
                "title: 安全测试\n"
                "url: javascript:alert(1)\n"
                "date: 2026-12-07\n"
                "---\n\n"
                "点击 [危险链接](javascript:alert(1)) 查看。\n"
            ),
            "/articles/demo/long.md": (
                "---\n"
                "vendor: demo\n"
                "title: QVAC TranscribePsy2: More Accurate Multilingual Speech Recognition, from Phone to GPU\n"
                "url: https://demo.test/long\n"
                "date: 2026-12-10\n"
                "translator: llm\n"
                "---\n\n"
                "正文内容。\n"
            ),
            "/articles/demo/structured.md": (
                "---\n"
                "vendor: demo\n"
                "title: 结构化长文测试\n"
                "url: https://demo.test/structured\n"
                "date: 2026-12-12\n"
                "translator: agent\n"
                "---\n\n"
                "导语段落。\n\n"
                "## 背景与目标\n\n"
                "第一节内容。\n\n"
                "### 关键指标\n\n"
                "细节说明。\n\n"
                "## 架构实现\n\n"
                "第二节内容。\n"
            ),
        }

        def handle_route(route):
            req = route.request
            path = req.url.split("?", 1)[0]
            if path.startswith(ORIGIN):
                path = path[len(ORIGIN):]
            if req.is_navigation_request():
                if path == "/read.html":
                    route.fulfill(content_type="text/html; charset=utf-8", body=self.read_html)
                    return
                if path == "/" or path == "/index.html":
                    route.fulfill(content_type="text/html; charset=utf-8", body=self.index_html)
                    return
            if path == "/feeds/vendors.json":
                route.fulfill(content_type="application/json; charset=utf-8",
                              body=json.dumps(self.vendors_payload, ensure_ascii=False))
                return
            if path == "/feeds/articles.json":
                route.fulfill(content_type="application/json; charset=utf-8",
                              body=json.dumps(self.articles_payload, ensure_ascii=False))
                return
            if path in ("/assets/math-render.js", "/assets/katex-0.19.1.min.js"):
                route.fulfill(content_type="application/javascript", body=(ROOT / "docs" / path.lstrip("/")).read_bytes())
                return
            if path in self.bodies:
                if req.method == "HEAD":
                    route.fulfill(status=200, content_type="text/markdown; charset=utf-8", body="")
                else:
                    route.fulfill(status=200, content_type="text/markdown; charset=utf-8", body=self.bodies[path])
                return
            if path.startswith("/articles/"):
                route.fulfill(status=404, content_type="text/plain; charset=utf-8", body="Not Found")
                return
            route.abort()

        self.page.route(f"{ORIGIN}/**", handle_route)

    def test_linked_gallery_keeps_clickable_images_on_a_narrow_dark_reader(self):
        from playwright.sync_api import expect

        pixel = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
                 "AAAAC0lEQVR42mP8/x8AAwMCAO+aBGkAAAAASUVORK5CYII=")
        self.bodies["/articles/demo/first.en.md"] += (
            f"\n\n[![First figure]({pixel})](https://demo.test/original/1)"
            f"\n\n[![Second figure]({pixel})](https://demo.test/original/2)\n"
        )
        self.page.set_viewport_size({"width": 360, "height": 740})
        self.page.emulate_media(color_scheme="dark")
        self.page.goto(ORIGIN + "/read.html?read=demo/first&lang=en")
        links = self.page.locator(".reader-prose .media-grid > a")
        expect(links).to_have_count(2)
        for index, label in enumerate(("First figure", "Second figure")):
            link = links.nth(index)
            expect(link).to_have_attribute("href", f"https://demo.test/original/{index + 1}")
            expect(link.get_by_alt_text(label)).to_be_visible()
        self.page.wait_for_function(
            "Array.from(document.querySelectorAll('.media-grid img')).every(img => img.naturalWidth > 0)"
        )
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_math_loads_locally_on_demand_and_rejects_untrusted_tex(self):
        from playwright.sync_api import expect
        requests = []
        self.page.on("request", lambda req: requests.append(req.url))
        url = ORIGIN + "/read.html?read=demo/first&lang=zh"
        self.page.set_viewport_size({"width": 360, "height": 740})
        self.page.goto(url)
        expect(self.page.locator("#reader-body")).to_contain_text("这是中文正文内容")
        self.assertFalse(any("/assets/" in u for u in requests))
        self.bodies["/articles/demo/first.md"] += (
            "\n\n公式 $x^2$，价格 $5 和 $10。\n\n$$\n" + r"\frac{a}{b}" + "\n$$\n\n"
            + r"`$x$` $\href{javascript:alert(1)}{click}$ $\notACommandZ$" + "\n\n3. 第三\n4. 第四"
        )
        self.page.reload()
        expect(self.page.locator("#reader-body math")).to_have_count(3)
        expect(self.page.locator("#reader-body .math-source[data-rendered='fallback']")).to_have_count(1)
        self.assertEqual(self.page.locator("#reader-body math annotation").all_text_contents(), ["x^2", r"\frac{a}{b}", r"\href{javascript:alert(1)}{click}"])
        expect(self.page.locator("#reader-body a[href^='javascript:']")).to_have_count(0)
        expect(self.page.locator("#reader-body ol")).to_have_attribute("start", "3")
        expect(self.page.locator("#reader-body code")).to_have_text("$x$")
        expect(self.page.locator("#reader-body")).to_contain_text("价格 $5 和 $10")
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.assertEqual([u for u in requests if "/assets/" in u], [ORIGIN + "/assets/math-render.js", ORIGIN + "/assets/katex-0.19.1.min.js"])

    def test_long_inline_math_scrolls_locally_in_both_reader_views(self):
        from playwright.sync_api import expect
        # A long unbreakable MathML expression must not increase the viewport width.
        formula = r"\sum_{i=1}^{G}\sum_{t=1}^{|y_i|}\operatorname{sg}\left[\min(r_{i,t}(\theta),c)\right] A_{i,t}\log\pi_\theta(y_{i,t}\mid x,y_{i,<t})"
        self.bodies["/articles/demo/first.md"] += "\n\n公式 $" + formula + "+" + formula + "$，正文继续。"
        self.page.set_viewport_size({"width": 360, "height": 740})
        for path in ("/read.html?read=demo/first&lang=zh", "/?read=demo/first&lang=zh"):
            with self.subTest(path=path):
                self.page.goto(ORIGIN + path)
                math = self.page.locator("#reader-body .math-source[data-rendered='1']")
                expect(math).to_have_count(1)
                self.assertTrue(math.evaluate("el => el.scrollWidth > el.clientWidth"))
                self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                self.assertTrue(self.page.locator("#reader-body").evaluate("el => el.scrollWidth <= el.clientWidth + 1"))


    def test_adjacent_figures_missing_images_and_literal_table_pipes(self):
        from playwright.sync_api import expect

        pixel = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
                 "AAAAC0lEQVR42mP8/x8AAwMCAO+aBGkAAAAASUVORK5CYII=")
        self.bodies["/articles/demo/first.md"] += (
            f"\n\n![第一张]({pixel})![第二张]({pixel})"
            "\n\n这是一条独立图注。"
            "\n\n![无图片地址]()"
            "\n\n[![暂时无法加载](https://fixture.test/unavailable.png)](https://demo.test/figure)"
            "\n\n| 条件 | 结果 |\n|---|---|\n| `a \\| b` | 正常 |\n"
        )
        self.page.set_viewport_size({"width": 360, "height": 740})
        self.page.goto(ORIGIN + "/read.html?read=demo/first&lang=zh")
        prose = self.page.locator(".reader-prose")
        expect(prose.locator(".media-grid img")).to_have_count(2)
        expect(prose.locator(".media-grid + p")).to_have_text("这是一条独立图注。")
        bad = prose.locator(".media-unavailable")
        expect(bad).to_have_count(2)
        expect(bad.first.get_by_role("link")).to_have_attribute("href", "https://demo.test/first")
        expect(bad.last).to_have_text("暂时无法加载：媒体暂不可用。")
        expect(bad.last.locator("xpath=..")).to_have_attribute("href", "https://demo.test/figure")
        expect(prose.get_by_role("cell")).to_have_count(2)
        expect(prose.get_by_role("cell").first).to_have_text("a | b")
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_remote_gallery_bare_images_open_full_size(self):
        import base64
        from playwright.sync_api import expect

        image = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aBGkAAAAASUVORK5CYII="
        )
        self.page.route(ORIGIN + "/gallery-*.png",
                        lambda route: route.fulfill(content_type="image/png", body=image))
        self.bodies["/articles/demo/first.en.md"] += (
            f"\n\n![First]({ORIGIN}/gallery-1.png)![Second]({ORIGIN}/gallery-2.png)\n"
        )
        self.page.goto(ORIGIN + "/read.html?read=demo/first&lang=en")
        links = self.page.locator(".media-grid").get_by_role("link")
        expect(links).to_have_count(2)
        for i, label in enumerate(("First", "Second"), 1):
            link = links.get_by_alt_text(label)
            expect(link).to_be_visible()
            expect(links.nth(i - 1)).to_have_attribute("href", f"{ORIGIN}/gallery-{i}.png")

    def test_adjacent_action_links_wrap_without_reformatting_prose(self):
        from playwright.sync_api import expect

        self.bodies["/articles/demo/first.md"] += (
            "\n\n[Hugging Face](https://demo.test/hf)[ModelScope](https://demo.test/ms)"
            "\n\n详见[官方文档](https://demo.test/docs)[API](https://demo.test/api)。\n"
        )
        self.page.set_viewport_size({"width": 360, "height": 740})
        self.page.goto(ORIGIN + "/read.html?read=demo/first&lang=zh")
        group = self.page.locator(".article-link-row")
        expect(group).to_have_count(1)
        expect(group.get_by_role("link")).to_have_count(2)
        expect(group.get_by_role("link", name="Hugging Face")).to_have_attribute("href", "https://demo.test/hf")
        expect(self.page.locator(".reader-prose p").filter(has_text="详见")).to_have_count(1)

    def test_standalone_rendering_without_modal_dialog(self):
        from playwright.sync_api import expect

        self.page.goto(ORIGIN + "/read.html?read=demo/first&lang=zh")
        self.assertEqual(self.page.locator("dialog").count(), 0)
        self.assertEqual(self.page.locator(":modal").count(), 0)
        expect(self.page.locator("#article-title")).to_have_text("第一篇文章")
        expect(self.page.locator("#article-orig-title")).to_have_text("原文：First Article")
        expect(self.page.locator("#article-date")).to_have_text("2026-12-10")
        expect(self.page.locator("#article-vendor")).to_have_text("Demo AI")
        expect(self.page.locator("#article-vendor")).to_have_attribute("href", "vendors/demo/")
        expect(self.page.locator("#article-badge")).to_have_text("Agent 精译")
        expect(self.page.locator("#orig-link")).to_have_attribute("href", "https://demo.test/first")
        expect(self.page.locator(".reader-prose")).to_have_attribute("lang", "zh-CN")
        expect(self.page.locator(".reader-prose")).to_contain_text("这是中文正文内容。")
        self.assertEqual(self.page.locator(".reader-prose h1").count(), 0, "重复首行 H1 应去重")
        self.assertIn("第一篇文章", self.page.title())
        self.assertIn("Demo AI", self.page.title())

    def test_duplicate_h1_after_leading_date_line_is_removed(self):
        from playwright.sync_api import expect

        self.bodies["/articles/demo/dated_h1.md"] = (
            "---\n"
            "vendor: demo\n"
            "title: 新模型发布说明\n"
            "url: https://demo.test/dated\n"
            "date: 2026-12-22\n"
            "lang: zh\n"
            "---\n\n"
            "2026 年 12 月 22 日\n\n"
            "# 新模型发布说明\n\n"
            "正文第一段。\n"
        )
        self.page.goto(ORIGIN + "/read.html?read=demo/dated_h1&lang=zh")
        expect(self.page.locator("#article-title")).to_have_text("新模型发布说明")
        expect(self.page.locator(".reader-prose")).to_contain_text("正文第一段。")
        self.assertEqual(self.page.locator(".reader-prose h1").count(), 0, "日期短行之后的同名 H1 也应去重")

    def test_language_toggle_and_out_of_order_race_guard(self):
        from playwright.sync_api import expect

        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.set_default_timeout(5000)
        page.route(f"{ORIGIN}/**", lambda r: r.fulfill(
            content_type="text/html; charset=utf-8", body=self.read_html
        ) if r.request.is_navigation_request() else r.abort())
        page.add_init_script("""
            const pending = new Map();
            window.fetch = (url, options = {}) => new Promise(resolve => {
              const key = (options.method || 'GET') + ' ' + new URL(url, location.href).pathname;
              pending.set(key, resolve);
            });
            window.fixture = { pending, async resolve(key, value, status = 200) {
              const resolve = pending.get(key);
              if (!resolve) throw new Error('Unexpected response: ' + key);
              pending.delete(key);
              resolve({ ok: status < 400, status, json: async () => value, text: async () => value });
              await new Promise(done => setTimeout(done, 0));
            }};
        """)
        page.goto(ORIGIN + "/read.html?read=demo/first&lang=zh")
        page.wait_for_function("() => fixture.pending.has('GET /articles/demo/first.md')")
        page.locator("#lang-en").click()
        page.wait_for_function("() => fixture.pending.has('GET /articles/demo/first.en.md')")
        page.evaluate("fixture.resolve('GET /articles/demo/first.en.md', 'Selected English body.')")
        page.evaluate("fixture.resolve('GET /articles/demo/first.md', '迟到的中文正文。')")
        expect(page.locator("#reader-body")).to_have_text("Selected English body.")
        expect(page.locator(".reader-prose")).to_have_attribute("lang", "en")
        expect(page.locator("#lang-en")).to_have_attribute("aria-pressed", "true")
        self.assertEqual(page.evaluate("new URL(location.href).searchParams.get('lang')"), "en")

    def test_single_language_fallback_to_english(self):
        from playwright.sync_api import expect

        self.page.goto(ORIGIN + "/read.html?read=demo/only_en&lang=zh")
        expect(self.page.locator("#article-title")).to_have_text("English Only Post")
        expect(self.page.locator(".reader-prose")).to_have_attribute("lang", "en")
        expect(self.page.locator("#reader-body")).to_contain_text("Only English exists.")
        expect(self.page.locator("#lang-zh")).to_be_disabled()
        expect(self.page.locator("#lang-en")).to_be_enabled()
        expect(self.page.locator("#lang-en")).to_have_attribute("aria-pressed", "true")
        self.assertEqual(self.page.evaluate("new URL(location.href).searchParams.get('lang')"), "en")

    def test_invalid_targets_and_xss_neutralization(self):
        from playwright.sync_api import expect

        for bad in ("?read=../secret/x", ""):
            self.page.goto(ORIGIN + "/read.html" + bad)
            expect(self.page.locator("#reader-body")).to_contain_text("缺少或无效的文章地址")
            expect(self.page.locator("#lang-zh")).to_be_disabled()
            expect(self.page.locator("#lang-en")).to_be_disabled()

        self.page.goto(ORIGIN + "/read.html?read=demo/xss&lang=zh")
        expect(self.page.locator("#article-title")).to_have_text("安全测试")
        expect(self.page.locator("#orig-link")).to_be_hidden()
        self.assertEqual(self.page.locator('.reader-prose a[href^="javascript:"]').count(), 0)

    def test_both_languages_missing_falls_back_to_articles_json(self):
        from playwright.sync_api import expect

        self.page.goto(ORIGIN + "/read.html?read=demo/missing&lang=zh")
        expect(self.page.locator("#reader-body")).to_contain_text("这篇正文还没落到语料里")
        expect(self.page.locator("#article-title")).to_have_text("缺失正文文章")
        expect(self.page.locator("#reader-error-link")).to_have_attribute("href", "https://demo.test/missing")
        expect(self.page.locator("#lang-zh")).to_be_disabled()
        expect(self.page.locator("#lang-en")).to_be_disabled()

    def test_legacy_index_read_query_redirects_to_standalone_page(self):
        from playwright.sync_api import expect

        self.page.goto(ORIGIN + "/?read=demo/first&lang=zh")
        self.page.wait_for_url(ORIGIN + "/read.html?read=demo/first&lang=zh")
        self.assertEqual(self.page.locator("dialog").count(), 0)
        expect(self.page.locator("#article-title")).to_have_text("第一篇文章")
        expect(self.page.locator(".reader-prose")).to_contain_text("这是中文正文内容。")

    def test_mobile_reader_steps_skip_external_links_and_notices(self):
        from playwright.sync_api import expect

        self.page.set_viewport_size({"width": 320, "height": 568})
        self.articles_payload["articles"][1:] = [
            ["外链", "", "demo", "", "", "external", "0", "zh", "", "news"],
            ["公告", "", "demo", "", "", "notice", "1", "zh", "", "service"],
            ["English", "", "demo", "", "", "only_en", "1", "en", "", "news"],
        ]
        self.page.goto(ORIGIN + "/read.html?read=demo/first&lang=zh")
        expect(self.page.locator("#article-next")).to_be_visible()
        expect(self.page.locator("#article-orig-title")).to_be_hidden()
        self.assertIsNone(self.page.locator("#article-prev").get_attribute("href"))
        self.assertLessEqual(self.page.locator(".tools-inner").evaluate("el => el.scrollWidth"), 320)
        self.page.locator("#article-next").click()
        expect(self.page.locator("#article-title")).to_have_text("English Only Post")
        expect(self.page.locator(".reader-lang")).to_be_hidden()
        self.page.locator("#article-prev").click()
        expect(self.page.locator("#article-title")).to_have_text("First Article")

    def test_mobile_reader_returns_to_notice_after_stepping_into_news(self):
        from playwright.sync_api import expect

        self.page.set_viewport_size({"width": 360, "height": 740})
        self.articles_payload["articles"] = [
            ["公告", "", "demo", "", "", "notice", "1", "zh", "", "service"],
            ["资讯", "", "demo", "", "", "first", "1", "both", "", "news"],
        ]
        self.bodies["/articles/demo/notice.md"] = "# 公告\n\n服务变更。"
        self.page.goto(ORIGIN + "/read.html?read=demo/notice&lang=zh")
        self.page.locator("#article-next").click()
        expect(self.page.locator("#article-title")).to_have_text("第一篇文章")
        self.page.locator("#article-prev").click(timeout=3000)
        expect(self.page.locator(".reader-prose")).to_contain_text("服务变更。")

    def test_mobile_viewport_no_overflow_and_buttons_visible(self):
        from playwright.sync_api import expect

        self.page.set_viewport_size({"width": 360, "height": 740})
        self.page.goto(ORIGIN + "/read.html?read=demo/long&lang=zh")
        expect(self.page.locator("#article-title")).to_contain_text("QVAC TranscribePsy2")
        metrics = self.page.evaluate("""() => {
            const rect = id => {
                const r = document.getElementById(id).getBoundingClientRect();
                return { left: r.left, right: r.right, width: r.width };
            };
            return {
                scrollWidth: document.documentElement.scrollWidth,
                innerWidth: window.innerWidth,
                zh: rect('lang-zh'),
                en: rect('lang-en'),
            };
        }""")
        self.assertLessEqual(metrics["scrollWidth"], metrics["innerWidth"])
        self.assertGreaterEqual(metrics["zh"]["left"], 0)
        self.assertLessEqual(metrics["en"]["right"], 360)
        self.assertLessEqual(metrics["zh"]["right"], metrics["en"]["left"] + 1)

    def test_desktop_viewport_comfortable_reading_width(self):
        from playwright.sync_api import expect

        self.page.set_viewport_size({"width": 1440, "height": 900})
        self.page.goto(ORIGIN + "/read.html?read=demo/first&lang=zh")
        expect(self.page.locator(".reader-prose")).to_contain_text("这是中文正文内容。")
        metrics = self.page.evaluate("""() => ({
            scrollWidth: document.documentElement.scrollWidth,
            innerWidth: window.innerWidth,
            cardWidth: document.querySelector('.article-card').getBoundingClientRect().width,
            proseWidth: document.querySelector('.reader-prose').getBoundingClientRect().width,
            headWidth: document.querySelector('.article-head').getBoundingClientRect().width,
        })""")
        self.assertLessEqual(metrics["scrollWidth"], metrics["innerWidth"])
        self.assertGreaterEqual(metrics["cardWidth"], 900)
        self.assertGreaterEqual(metrics["proseWidth"], 800)
        self.assertAlmostEqual(metrics["headWidth"], metrics["proseWidth"], delta=2)

    def test_desktop_toc_renders_for_multi_heading_article_and_hides_on_mobile(self):
        from playwright.sync_api import expect

        self.page.set_viewport_size({"width": 1440, "height": 900})
        self.page.goto(ORIGIN + "/read.html?read=demo/structured&lang=zh")
        expect(self.page.locator("#article-toc")).to_be_visible()
        toc_links = self.page.locator("#toc-list .toc-link")
        self.assertEqual(toc_links.count(), 3)
        expect(toc_links.nth(0)).to_have_text("背景与目标")
        expect(toc_links.nth(1)).to_have_text("关键指标")
        expect(toc_links.nth(2)).to_have_text("架构实现")
        metrics = self.page.evaluate("""() => ({
            scrollWidth: document.documentElement.scrollWidth,
            innerWidth: window.innerWidth,
            proseWidth: document.querySelector('.reader-prose').getBoundingClientRect().width,
            hasSec1: Boolean(document.getElementById('sec-1')),
        })""")
        self.assertLessEqual(metrics["scrollWidth"], metrics["innerWidth"])
        self.assertTrue(metrics["hasSec1"])
        self.assertGreaterEqual(metrics["proseWidth"], 700)
        self.assertLessEqual(metrics["proseWidth"], 820)

        self.page.set_viewport_size({"width": 360, "height": 740})
        expect(self.page.locator("#article-toc")).to_be_hidden()
        mobile = self.page.evaluate("""() => ({
            scrollWidth: document.documentElement.scrollWidth,
            innerWidth: window.innerWidth,
        })""")
        self.assertLessEqual(mobile["scrollWidth"], mobile["innerWidth"])
    def test_large_data_tables_collapse_and_expand_on_mobile_and_desktop(self):
        from playwright.sync_api import expect
        self.bodies["/articles/demo/structured.md"] += ("\n| Model | Score |\n| --- | --- |\n"
            + "\n".join(f"| row {i} | {i} |" for i in range(80)))
        for width in (390,1280):
            self.page.set_viewport_size({"width":width,"height":850})
            self.page.goto(ORIGIN+"/read.html?read=demo/structured&lang=zh")
            details=self.page.locator(".reader-data-table")
            expect(details).to_be_visible()
            expect(details.locator("summary")).to_contain_text("80 行")
            expect(details.locator("table")).not_to_be_visible()
            details.locator("summary").click()
            expect(details.locator("table")).to_be_visible()
            self.assertEqual(details.locator("tr").count(),81)
            self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"),
                                 self.page.evaluate("window.innerWidth"))
            details.locator("summary").click()
            expect(details.locator("table")).not_to_be_visible()
