"""页面家具清洗（fulltext.strip_page_furniture）。"""

import ast
import contextlib
import re
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import crawler_llm_intel
import fulltext as ft

ROOT = Path(__file__).resolve().parent.parent


def _url_targets(text):
    """正文里所有链接目标 `(url)`，按出现顺序（用来钉「URL 多重集不变」这条不变量）。"""
    import re as _re
    return _re.findall(r"\]\(([^)]*)\)", text)


class TestOpenAIIntelligentUIExtraction(unittest.TestCase):
    URL = "https://openai.com/index/how-we-built-intelligent-ui"
    HTML = """<html><head>
    <meta property="og:title" content="How we built Intelligent UI in ChatGPT">
    <meta name="twitter:title" content="How we built Intelligent UI in ChatGPT">
    </head><body><main><article>
    <section class="-UC1_W_root"><span class="sr-only" role="status">Model output stage</span>
    <div class="-UC1_W_canvas" data-structure="false">
    <p>Response source</p>
    <div data-article-hero-copy-region="meta"><p>December 18, 2026</p><p>Engineering</p></div>
    <h1 data-article-hero-copy-region="headline">How we <span class="-UC1_W_word"></span> Intelligent UI in ChatGPT</h1>
    <div data-article-hero-copy-region="subhead"><p>An official standfirst.</p></div>
    <p data-article-hero-copy-region="support">By Example Author</p>
    <p>Compile animation control</p></div></section>
    <p>The article discusses how user interfaces can express model responses.</p>
    <figure data-updated-ui="true"><div class="rzTn8q_root"><h2>Exposure time</h2>
    <p>Hidden duplicate answer</p><img src="/watch.png" alt="Watch still"></div>
    <div class="mt-3">Made with ChatGPT</div><figcaption>Genuine demo caption</figcaption></figure>
    <figure data-updated-ui="true"><div class="jZau1a_comparison"><table>
    <tr><th>Dimension</th><th>Rating</th></tr>
    <tr><th>Streaming</th><td><span class="jZau1a_mark" role="img" aria-label="Partial"></span></td></tr>
    </table></div><figcaption>Genuine comparison caption</figcaption></figure>
    <figure data-updated-ui="true"><div class="u095Qa_root">
    <pre><code>## Bake sale</code></pre><span class="relative inline-flex min-h-[27px]">Made with <span>ChatGPT</span></span></div><div class="mt-3"><span>Made with ChatGPT</span></div><figcaption>Genuine code caption</figcaption></figure>
    <figure data-updated-ui="true"><div class="unrecognized_widget">
    <p>Keep unrecognized content</p></div><figcaption>Ordinary caption</figcaption></figure>
    <p>Exposure time appears legitimately in authored prose.</p>
    <p>Related item dated <time datetime="2026-08-03T00:00:00">Aug 3</time>.</p>
    </article></main></body></html>"""

    def test_preserve_article_copy_and_include_accessible_ratings_without_demo_state(self):
        result = ft.extract_article_markdown(self.HTML, self.URL)
        self.assertEqual("", result["reason"])
        self.assertEqual("How we built Intelligent UI in ChatGPT", result["title"])
        self.assertEqual("2026-12-18", result["date"])
        markdown = result["markdown"]
        for retained in (
            "# How we built Intelligent UI in ChatGPT", "An official standfirst.", "By Example Author",
            "Genuine demo caption", "Genuine comparison caption", "Genuine code caption",
            "Keep unrecognized content", "Exposure time appears legitimately in authored prose.",
            "![Watch still](https://openai.com/watch.png)", "| Streaming | Partial |",
            "```\n## Bake sale\n```", "[View the interactive figure in the original article](" + self.URL + ")",
        ):
            self.assertIn(retained, markdown)
        for removed in ("Response source", "Compile animation control", "Model output stage",
                        "Hidden duplicate answer", "Made with ChatGPT"):
            self.assertNotIn(removed, markdown)

    def test_original_figure_link_uses_unique_preceding_section_id(self):
        insertion = '<div id="real-section"><div><h2>Real article section</h2></div></div>'
        raw = self.HTML.replace('<figure data-updated-ui="true">', insertion + '<figure data-updated-ui="true">', 1)
        result = ft.extract_article_markdown(raw, self.URL)["markdown"]
        self.assertIn(self.URL + "#real-section", result)
        duplicate = raw.replace('</article>', '<div id="real-section"></div></article>')
        self.assertNotIn(self.URL + "#real-section", ft.extract_article_markdown(duplicate, self.URL)["markdown"])
        control = raw.replace(insertion, '<div id="not-a-heading">A control label</div>')
        self.assertNotIn(self.URL + "#not-a-heading", ft.extract_article_markdown(control, self.URL)["markdown"])

    def test_unrelated_path_and_host_keep_similar_markup(self):
        for url in ("https://openai.com/index/other", "https://example.com/index/how-we-built-intelligent-ui"):
            result = ft.extract_article_markdown(self.HTML, url)
            self.assertIn("Response source", result["markdown"])
            self.assertIn("Hidden duplicate answer", result["markdown"])
            # The only <time> is explicitly about a related item.
            self.assertEqual("", result["date"])


class TestPageFurnitureStrip(unittest.TestCase):
    def test_hf_empty_duplicate_entity_headings_only_at_the_end(self):
        import fulltext
        heading = "## Models mentioned in this article 2"
        source = "https://huggingface.co/blog/example"
        content = heading + "\n\n[Entity](https://huggingface.co/a/b)\n\n### Community\n\nRetained comment."
        old = content + "\n\n" + heading
        self.assertEqual(fulltext.strip_page_furniture(old, source).strip(), content)
        with_following_content = old + "\n\nNot a mobile duplicate alone."
        self.assertEqual(fulltext.strip_page_furniture(with_following_content, source), with_following_content)
        self.assertEqual(fulltext.strip_page_furniture(old, "https://example.test/blog/example"), old)

    def test_jina_removes_decorative_chip_glyph_but_preserves_prose(self):
        from fulltext import extract_article_markdown

        raw = """
        <article><p><i class="q-icon material-symbols q-chip__icon"
         aria-hidden="true" role="presentation">star</i>Press release</p>
        <h1>Jina factual article title</h1>
        <p>The star in the original paragraph refers to an actual star. This
        section is long enough to be treated as the source article body. The
        reference to a star in this ordinary sentence must never be removed.</p>
        </article>
        """
        jina = extract_article_markdown(raw, "https://jina.ai/news/fixture")["markdown"]
        other = extract_article_markdown(raw, "https://example.com/news/fixture")["markdown"]
        self.assertIn("Press release", jina)
        self.assertIn("The star in the original paragraph", jina)
        self.assertNotIn("*star*Press release", jina)
        self.assertIn("*star*Press release", other)
    """中文正文落盘口的页面家具清洗：只删站件，不删正文。

    证人按「该红的红在该处」验：删家具的规则、留文献清单的规则、栅栏内部的豁免，
    各自有独立的断言，放宽任何一条都会有一格变红。
    """

    def test_every_drop_rule_has_a_trigger_and_respects_fences(self):
        hf = "huggingface.co/blog/x"
        cases = {
            "R1": (hf, "返回文章列表\n# 标题"),
            "R2": ("openai.com/x", "联系销售"),
            "R3": ("about.fb.com/news/x", "标签：\nAI\n分享本文"),
            "R5": ("", "点赞\n42"),
            "R6": ("", "•"),
            "R7": ("openai.com/news/x", "- [Research](https://openai.com/news/?tags=research)\n"
                   "- [Company](https://openai.com/news/?tags=company)"),
            "R8": ("openai.com/index/x", "OpenAI\n# 事件与未来之路"),
            "R10": ("about.fb.com/news", "2026年11月17日2026年11月17日"),
            "R11": ("", "## [Artificial Intelligence](https://aws.amazon.com/blogs/machine-learning/)\n# News"),
            "R12": ("deepinfra.com/blog/x", "[返回博客](https://deepinfra.com/blog)"),
            "R14": (hf, "发表于 2026 年 11 月 23 日\n在 GitHub 上更新"),
            "R17": (hf, "### Community\n."),
            "R18": ("openai.com/index/x", "## 作者\nOpenAI"),
            "R19": (hf, "# Title\nMarch 26, 2025\nlvwerra\nopen-r1"),
            "R20": ("mistral.ai/news/x", "0%"),
            "R21": ("www.together.ai/blog/aurora", "- Table of contents[40+ Models Chosen for Production..."
                    "40+ Models Chosen for Production...](https://www.together.ai/blog/aurora#)"),
            "R22": ("www.modular.com/blog/x", "Oops! Something went wrong while submitting the form."),
            "R23": ("inference.net/blog/x", "# Title\nA\nAmar Singh"),
            "R24": ("github.com/groq/groq-changelog/commit/abc123", "## 0 commit comments\nComments\n0\n(\n0\n)"),
            "R25": (hf, "More Articles from our Blog\n"
                    "guide\n## First card\n- ![](https://huggingface.co/avatars/one.svg)\n4\nMarch 1, 2025\n"
                    "guide\n## Second card\n- ![](https://huggingface.co/avatars/two.svg)\n5\nMarch 2, 2025"),
        }
        tree = ast.parse(Path(ft.__file__).read_text(encoding="utf-8"))
        declared = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant)
                    and isinstance(n.value, str) and re.fullmatch(r"R\d+[a-z]?", n.value)}
        self.assertEqual(declared, set(cases))
        for rule, (host, body) in cases.items():
            with self.subTest(rule=rule):
                url = f"https://{host}" if host else ""
                self.assertIn(rule, ft.furniture_drops(body.splitlines(), url).values())
                fenced = f"```md\n{body}\n```"
                self.assertEqual(ft.strip_page_furniture(fenced, url), fenced)

    def test_hf_localized_footer_keeps_discussion_and_real_links(self):
        url = "https://huggingface.co/blog/example"
        cards = ("我们博客的其他文章\n指南\n## 第一篇\n"
                 "- ![](https://huggingface.co/avatars/one.svg)\n4\n2025 年 3 月 1 日\n"
                 "NLP\n## 第二篇\n"
                 "- ![](https://huggingface.co/avatars/two.svg)\n5\n2025年3月2日")
        login = ("· [注册](https://huggingface.co/join?next=%2Fblog%2Fexample)"
                 "或[登录](https://huggingface.co/login?next=%2Fblog%2Fexample)即可评论")
        avatar = "- [![](https://huggingface.co/avatars/three.svg)](https://huggingface.co/test)"
        intro = "正文有[原始引用](https://example.com/paper)。"
        comment = "### 社区\n真实讨论：[资料](https://example.com/discussion)"
        self.assertEqual(ft.strip_page_furniture(
            f"{intro}\n{cards}\n{comment}\n{login}\n{avatar}", url),
            f"{intro}\n{comment}")
        decoy = f"{intro}\n{cards}\n不能作为卡片删除的正文\n{comment}"
        self.assertEqual(ft.strip_page_furniture(decoy, url), decoy)
        wrong_page = f"{login.replace('%2Fexample', '%2Fother')}\n{avatar}"
        self.assertEqual(ft.strip_page_furniture(wrong_page, url), wrong_page)

    def test_count_requires_a_control_and_preserves_table_and_code(self):
        tail = "2026\n| --- | --- |\n```\n收藏\n42\n```"
        for label in ("点赞", "收藏", "关注"):
            body = f"{label}\n42\n{tail}"
            self.assertEqual(ft.furniture_drops(body.splitlines())[1], "R5")
            self.assertEqual(ft.strip_page_furniture(body), tail)

    def test_labels_cta_and_tag_values_gone_prose_untouched(self):
        body = "\n".join([
            "# 推出 Meta VR Glasses",
            "",
            "我们把影院装进了一副 100 克的眼镜里。",
            "",
            "分类",
            "",
            ":",
            "",
            "Meta",
            "",
            "产品新闻",
            "",
            "标签：",
            "",
            "AI",
            "",
            "下载全部图片",
            "",
            "分享本文",
            "",
            "联系销售",
        ])
        out = ft.strip_page_furniture(body, "https://about.fb.com/news/2026/08/vr-glasses/")
        self.assertIn("我们把影院装进了一副 100 克的眼镜里。", out)
        self.assertIn("# 推出 Meta VR Glasses", out)
        for gone in ("分类", "标签：", "下载全部图片", "分享本文", "联系销售", "产品新闻"):
            self.assertNotIn(gone, out, f"{gone} 是站件，该删")
        self.assertNotIn("\nAI\n", out, "标签值也该随标签一起走")

    def test_case_study_metrics_and_unbounded_tags_are_kept(self):
        body = "\n\n".join([
            "# 客户案例", "公司规模:", "大型企业", "区域:", "北美", "行业:", "科技",
            "产品:", "Codex", "10x to 20x", "开发速度提升", "正在加载…", "## 交付结果",
        ])
        out = ft.strip_page_furniture(body, "https://openai.com/index/wasmer/")
        self.assertEqual(out, body.replace("正在加载…\n", ""))

        body = "# 指南\n\n标签：\n\n短段落\n\n## 后续"
        out = ft.strip_page_furniture(body, "https://about.fb.com/news/2026/08/vr-glasses/")
        self.assertIn("短段落", out)

    def test_hf_html_only_skips_identified_template_widgets(self):
        url = "https://huggingface.co/papers/2605.27209"
        widgets = """
          <div class="SVELTE_HYDRATER contents" data-target="UpvoteControl">
            <div>Upvote 12</div><dialog><ul><li><a href="/voter">Voter</a></li></ul></dialog>
          </div>
          <div class="SVELTE_HYDRATER contents" data-target="BlogAuthorsByline">
            <div><a href="/alice"><img alt="Alice's avatar" src="/avatars/a.svg"></a>
            <span class="fullname">Alice</span><span>alice</span></div>
          </div>
          <div class="flex items-center">
            <a href="/login?next=%2Fpapers%2F2605.27209"><div>Upvote <span>12</span></div></a>
            <ul><li><a href="/u1"><img src="/avatars/u1.svg"></a></li></ul>
          </div>
          <label><input type="file"><div>Upload images, audio, and videos by dragging in the
            text input, pasting, or <span>clicking here</span>.</div>
            <div>Tap or paste here to upload images</div></label>
          <p>· <a href="/join?next=%2Fpapers%2F2605.27209">Sign up</a> or
            <a href="/login?next=%2Fpapers%2F2605.27209">log in</a> to comment</p>
        """
        article = ("<h1>Article headline</h1><p>" + "Article prose has technical details. " * 10
                   + "</p><h3>Community</h3><p>Author reply.</p>" + widgets
                   + '<div data-target="UpvoteControl"><p>Example content.</p></div>'
                   + '<div data-target="BlogAuthorsByline"><p>Author bio section.</p></div>'
                   + "<pre>hf papers read 2605.27209</pre><p>Author credit.</p>")
        html = f"<article>{article}</article>"
        out = ft.extract_article_markdown(html, url)["markdown"]
        for removed in ("Upvote 12", "/voter", "/alice", "Alice", "/u1",
                        "dragging in the", "upload images", "to comment"):
            self.assertNotIn(removed, out)
        for kept in ("### Community", "Author reply.", "Example content.", "Author bio section.",
                     "hf papers read 2605.27209", "Author credit."):
            self.assertIn(kept, out)
        self.assertIn("Upvote 12", ft.extract_article_markdown(
            html, "https://example.com/papers/2605.27209")["markdown"])

    def test_preview_detects_non_icon_loss_even_when_line_delta_balances(self):
        url = "https://example.org/x"
        body = f"[文档]({url})\n[]({url})\nProse"
        self.assertEqual(ft.preview_furniture(body, url)[1], [])
        with mock.patch.object(ft, "_strip_inline_junk", return_value=""):
            self.assertTrue(ft.preview_furniture(body, url)[1])

    def test_preview_reports_line_and_inline_link_changes_without_writing(self):
        url = "https://huggingface.co/blog/x"
        body = ("[返回博客](https://huggingface.co/blog)\n\n# 标题\n\n"
                "[文档 (opens in a new window)](https://example.com)\n\n"
                "```text\n[返回博客](https://huggingface.co/blog)\n```")
        changes, errors = ft.preview_furniture(body, url)
        self.assertEqual(errors, [])
        self.assertEqual(changes, [
            (0, "R12", "", ["https://huggingface.co/blog"]),
            (4, "INLINE", "[文档](https://example.com)", []),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = "docs/articles/huggingface/x.md"
            doc = root / rel
            ft.write_body_doc(doc, {"url": url}, body)
            original = doc.read_bytes()
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                rc = crawler_llm_intel.main(["--furniture-preview", "--furniture-path", rel,
                                            "--furniture-rule", "r12"])
            self.assertEqual(rc, 0)
            self.assertEqual(doc.read_bytes(), original)
            self.assertIn("R12:", output.getvalue())
            self.assertNotIn("INLINE", output.getvalue())

    def test_code_fence_interior_never_touched(self):
        body = "\n".join([
            "# 指南",
            "",
            "```text",
            "联系销售",
            "## 继续阅读",
            "分类",
            "```",
        ])
        self.assertEqual(ft.strip_page_furniture(body), body,
                         "代码块里的同样的字串是内容，动一个字都不行")

    def test_category_breadcrumb_heading_before_title_removed(self):
        """AWS 博客的分类面包屑（整行只有一个链接的二级标题）在 H1 之前是站件。

        边界两条：同一形状出现在 H1 之后是正常的小标题链接（实测 CloudWatch 条目），
        以及没有 H1 的文档不猜边界、整块不动。
        """
        crumb = "## [Artificial Intelligence](https://aws.amazon.com/blogs/machine-learning/)"
        body = "\n".join([
            crumb,
            "",
            "# Meta ads is now available in AWS Quick",
            "",
            "Marketers have never had more data to act on.",
        ])
        out = ft.strip_page_furniture(body)
        self.assertNotIn("Artificial Intelligence", out, "分类面包屑该删")
        self.assertIn("# Meta ads is now available in AWS Quick", out)
        self.assertIn("Marketers have never had more data to act on.", out)

        in_body = "\n".join([
            "# 排查日志",
            "",
            "### [Creating a CloudWatch alarm from Logs Insights](https://example.com/a)",
            "",
            "正文段落。",
        ])
        self.assertEqual(ft.strip_page_furniture(in_body), in_body,
                         "H1 之后的标题链接是正文，不能删")

        no_h1 = "\n".join([
            crumb,
            "",
            "没有标题的片段。",
        ])
        self.assertEqual(ft.strip_page_furniture(no_h1), no_h1,
                         "没有 H1 就没有边界，不猜")

    def test_bibliography_under_further_reading_survives(self):
        # 同一个「延伸阅读」标题：文献清单（没有卡片日期）不是推荐区
        body = "\n".join([
            "# 文章",
            "",
            "正文段落，讲清了方法。",
            "",
            "### 延伸阅读",
            "",
            "- Rolnick et al. (2019) - Tidy RLHF",
            "- Strubell et al. (2019) - Energy and Policy",
        ])
        out = ft.strip_page_furniture(body)
        self.assertIn("### 延伸阅读", out)
        self.assertIn("Rolnick et al.", out)

    def test_dated_reading_list_keeps_titles_and_links(self):
        body = "\n".join([
            "# 公告", "", "正文。", "", "## 继续阅读", "",
            "[GPT-6 开发实用指南](https://example.com/guide)",
            "产品2026年10月2日",
            "[DevDay 2026 回顾](https://example.com/devday)",
            "公司2026年9月29日",
        ])
        self.assertEqual(ft.strip_page_furniture(body), body)

    def test_nav_word_only_before_first_heading(self):
        body = "\n".join(["产品", "# 隆重推出 AgentKit", "", "我们把产品交付给你。", "", "产品"])
        out = ft.strip_page_furniture(body)
        self.assertEqual(out.split("\n")[0].strip(), "# 隆重推出 AgentKit",
                         "标题之前的导航词该删")
        self.assertIn("产品", out.split("\n")[-1], "正文里出现的同一个词不许删")

    def test_concatenated_furniture_only_dropped_on_its_site(self):
        for host, line in (
                ("about.fb.com", "November 12, 2026" * 2),
                ("about.fb.com", "2026 年 10 月 28 日" * 2),
                ("about.fb.com", "2026年11月17日" * 2),
                ("about.fb.com", "十一月 18, 2026" * 2),
                ("about.fb.com", "0.25× 0.5× 1× 1.25× 1.5× 2×"),
                ("openai.com", "ChatGPT for Academic Researchers" * 3),
        ):
            with self.subTest(host=host, line=line):
                body = f"# 标题\n\n{line}\n\n正文。"
                self.assertEqual(ft.strip_page_furniture(body, f"https://{host}/news"),
                                 "# 标题\n\n\n正文。")
                self.assertEqual(ft.strip_page_furniture(body, f"https://{host}.example/news"), body)

    def test_repeat_rule_never_eats_separators_or_prose(self):
        body = "\n".join([
            "# 标题",
            "",
            "| a | b |",
            "| --- | --- |",
            "",
            "这句话里同一个词出现两次：very very good。",
            "",
            "2026 年 10 月 28 日",
            "警告：请勿关闭电源。" * 2,
            "这是一段完整的中文译文。" * 10,
            "transformers" * 3,
            "[A](https://x.example/a)" * 2,
            "0.5x 2x",
            "0.5× 2×",
            "我们支持 0.5× 与 2× 两档播放。",
            "",
            "```text",
            "aaaaaaaaaaaaaaaa",
            "```",
        ])
        for host in ("about.fb.com", "openai.com", "example.com"):
            with self.subTest(host=host):
                self.assertEqual(ft.strip_page_furniture(body, f"https://{host}/news"), body)

    def test_strip_is_idempotent(self):
        body = "\n".join(["# 标题", "正文。", "", "分类", "", ":", "", "Meta", "", "联系销售"])
        once = ft.strip_page_furniture(body)
        self.assertEqual(ft.strip_page_furniture(once), once)

    def test_mark_translated_strips_before_sha(self):
        # 落盘口洗过一次：body_sha 必须对得上**洗后**的正文，不然 sha 就成了假账
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key = "openai\thttps://openai.com/x"
            bodies = {key: {"slug": "abc123", "en_status": "ok", "en_path": "",
                           "zh_status": "", "zh_path": ""}}
            ft.mark_translated(root, bodies, key=key,
                                     zh_body_md="# 标题\n\n正文。\n\n联系销售\n",
                                     translator="agent", today="2026-10-10")
            p = root / "docs/articles/openai/abc123.md"
            fm, body = ft.read_body_doc(p)
            self.assertNotIn("联系销售", body)
            import hashlib
            self.assertEqual(fm["body_sha"],
                             hashlib.sha256(body.strip().encode("utf-8")).hexdigest()[:12])


    def test_inline_a11y_hint_gone_url_untouched(self):
        # 站方把无障碍提示塞进每个外链的显示文本里：这类不在「整行匹配」范围内，
        # 必须按链接结构切开处理
        line = ("欢迎获取我们的[微调 API⁠（在新窗口中打开）]"
                "(https://platform.openai.com/docs/guides/fine-tuning)看看")
        out = ft.strip_page_furniture(line)
        self.assertIn("https://platform.openai.com/docs/guides/fine-tuning", out)
        self.assertIn("[微调 API](", out)
        self.assertNotIn("在新窗口中打开", out)
        en = "Read the [report (opens in a new window)](https://a.example/x?q=1) now."
        out_en = ft.strip_page_furniture(en)
        self.assertIn("(https://a.example/x?q=1)", out_en, "URL 段一个字符都不许动")
        self.assertNotIn("opens in a new window", out_en)

    def test_inline_hint_never_touches_fence_or_prose_words(self):
        body = "\n".join([
            "# 标题",
            "",
            "我们建议在新窗口中打开这个页面以便对照。",
            "",
            "```text",
            "[label（在新窗口中打开）](https://x.example/y)",
            "```",
        ])
        out = ft.strip_page_furniture(body)
        self.assertIn("我们建议在新窗口中打开这个页面以便对照。", out, "句子里正常用这个词，不该动")
        self.assertIn("[label（在新窗口中打开）](https://x.example/y)", out, "代码块内的原样")

    # --- 锚点图标（显示文字全是不可见字符的链接）------------------------------
    # 判据只删「删了不减少指向」的那些，所以每条正向夹具都要配一条反向诱饵。

    def test_anchor_icon_gone_heading_text_kept(self):
        # 文档站标题旁的永久链接图标：`## 标题[零宽](本页#锚)`
        zhw = chr(0x200b)
        line = "## 非对称模型结构[%s](https://api-docs.example.com/news/n1#%s)" % (zhw, "标题")
        out = ft.strip_page_furniture(line, "https://api-docs.example.com/news/n1")
        self.assertEqual(out, "## 非对称模型结构")

    def test_invisible_link_kept_when_only_pointer(self):
        # 诱饵：同一条链接指向**别处**且正文里没别人指向它 —— 删了就丢引用，必须留着
        zwc = chr(0x200d)
        line = "- 详见 [%s](https://other.example.com/docs/x)" % zwc
        self.assertEqual(ft.strip_page_furniture(line, "https://page.example.com/y"), line,
                         "唯一指向别处的不可见链接不许删")

    def test_mirror_page_permalink_icon_gone(self):
        # 台账 URL 与图标基址不同站（anthropic 稿子里挂着 code.claude.com 的标题锚点）：
        # 锚点 slug 就等于本行标题文字，按构造就是这条标题的永久链接 → 可删
        zhw = chr(0x200b)
        line = "## [%s](https://code.example.com/docs/en/best-practices#use-cli-tools)" \
               "Use CLI tools" % zhw
        out = ft.strip_page_furniture(line, "https://www.anthropic.com/engineering/x")
        self.assertEqual(out, "## Use CLI tools")
        # 诱饵：锚点指向**别的**标题，就是真引用了，不许删
        decoy = "## [%s](https://code.example.com/docs/en/best-practices#set-up-hooks)" \
                "Use CLI tools" % zhw
        self.assertEqual(ft.strip_page_furniture(decoy,
                                                 "https://www.anthropic.com/engineering/x"),
                         decoy)

    def test_duplicate_icon_removed_without_losing_other_link(self):
        # 同一行里既有「重复目标」的图标（可删）又有「唯一指向别处」的图标（必须留）：
        # 只有这种混排才能单独证人「按 icons 集合逐条判定」那道闸——单条时开头的
        # `_has_inline_junk` 已经把整行挡掉了，判据坏了也测不出来
        zwc = chr(0x200d)
        line = ("- 见 [WGMMA Programming](https://d.example.com/wgmma/)"
                "[%s](https://d.example.com/wgmma/)"
                " 另见 [%s](https://only.example.com/x)" % (zwc, zwc))
        out = ft.strip_page_furniture(line, "https://page.example.com/y")
        self.assertIn("[WGMMA Programming](https://d.example.com/wgmma/)", out, "真链接原样")
        self.assertIn("[%s](https://only.example.com/x)" % zwc, out,
                      "同行里唯一指向别处的那条不许跟着删")
        self.assertNotIn("[%s](https://d.example.com/wgmma/)" % zwc, out, "重复的图标链接该删")
        import collections as _c
        want = _c.Counter(_url_targets(line))
        want["https://d.example.com/wgmma/"] -= 1        # 只少掉图标那一条的重复目标
        self.assertEqual(_c.Counter(_url_targets(out)), want, "只允许少掉那一条重复目标")

    def test_empty_alt_image_never_touched(self):
        # 实测踩过的坑：`![](x.png)` 的 alt 是空的，但它不是家具——曾被啃成 `!https://…`
        for line in ["- ![](https://cdn.example.com/a.png)",
                     "![](https://cdn.example.com/b.jpeg) 配图说明"]:
            self.assertEqual(ft.strip_page_furniture(line, "https://page.example.com/y"), line)

    def test_image_alt_hint_does_not_unimage_the_link(self):
        # 图片的 alt 里塞了无障碍提示：单独证人 `parts[idx-1].endswith("!")` 这道闸——
        # 没有它，摘完提示 alt 变空，会被当成「提示占满显示文字」改写成 `[url](url)`，图片没了
        line = "- ![⁠（在新窗口中打开）](https://cdn.example.com/a.png)"
        self.assertEqual(ft.strip_page_furniture(line, "https://page.example.com/y"), line)

    def test_anchor_icon_inside_fence_untouched(self):
        # 栅栏外也放一条同页图标，让 `icons` 非空、开头那道 early-return 不生效；
        # 这样栅栏豁免一旦失效，块内那行会被改走，证人不会白绿
        zhw = chr(0x200b)
        icon = "[%s](https://page.example.com/y#%s)" % (zhw, "小节")
        body = "\n".join([
            "# 标题",
            "",
            "```markdown",
            "## 小节%s小节" % icon,
            "```",
            "",
            "正文里也有一条%s在这里。" % icon,
        ])
        out = ft.strip_page_furniture(body, "https://page.example.com/y")
        self.assertIn("```markdown\n## 小节%s小节\n```" % icon, out, "代码块内的示例文档原样保留")
        self.assertIn("正文里也有一条在这里。", out, "块外那条按判据删掉")
        self.assertEqual(out.count(zhw), 1, "只剩块内那一个零宽字符")

    def test_hint_only_text_stays_a_link(self):
        # 显示文字被无障碍提示占满：换成 URL 当文字，链接结构保住（相邻几条不会黏成一坨）
        line = "- [⁠⁠(opens in a new window)](https://github.example.com/o/c)"
        out = ft.strip_page_furniture(line)
        self.assertEqual(out, "- [https://github.example.com/o/c]"
                              "(https://github.example.com/o/c)")
        self.assertEqual(_url_targets(line), _url_targets(out), "URL 多重集逐字不变")

    def test_mark_translated_drops_icon_with_page_url(self):
        zhw = chr(0x200b)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key = "deepseek\thttps://api-docs.example.com/news/n1"
            bodies = {key: {"slug": "d1", "en_status": "ok", "en_path": "",
                           "zh_status": "", "zh_path": ""}}
            ft.mark_translated(root, bodies, key=key,
                               zh_body_md="## 缓存说明[%s]"
                                          "(https://api-docs.example.com/news/n1#缓存说明)" % zhw,
                               translator="agent", today="2026-10-10")
            fm, body = ft.read_body_doc(root / "docs/articles/deepseek/d1.md")
            self.assertEqual(body.strip(), "## 缓存说明")
            self.assertNotIn(zhw, fm["body_sha"] + body)

    # --- 站件：品牌字标 / 分隔符行 / 标签筛选链接块 ----------------------------

    def test_brand_wordmark_before_first_heading_gone(self):
        body = "\n".join(["Loading…", "OpenAI", "", "2026年8月26日", "", "# 事件与未来之路", "", "正文。"])
        out = ft.strip_page_furniture(body, "https://openai.com/index/x")
        self.assertNotIn("OpenAI", out, "标题之前的字标该删")
        self.assertIn("# 事件与未来之路", out)
        self.assertIn("2026年8月26日", out, "日期行是正文元信息，不在这一档删")

    def test_openai_footer_author_component_is_removed_as_a_unit(self):
        url = "https://openai.com/index/x"
        body = "# 对比\n\nOpenAI\n\nOpenAI 与 Anthropic 的差别。\n"
        for heading in ("## 作者", "## Author", "## Authors"):
            with self.subTest(heading=heading):
                component = f"{heading}\n\nOpenAI\n"
                tail = "## 参考文献\n\n- [论文](https://example.com/paper)"
                self.assertEqual(ft.strip_page_furniture(body + component, url), body + "\n")
                self.assertEqual(ft.strip_page_furniture(body + component + tail, url),
                                 body + "\n" + tail)

    def test_openai_author_biography_and_ambiguous_sections_are_preserved(self):
        content = (
            "## Authors\n\nOpenAI\n\nJane Doe",
            "## 作者\n\nOpenAI\n\n### Jane Doe\n\n作者简介。",
            "## 作者\n\n[OpenAI](https://openai.com/about/)",
            "## 关于作者\n\nOpenAI",
            "```markdown\n## Author\n\nOpenAI\n```",
        )
        for section in content:
            body = f"# 文章\n\n正文。\n\n{section}"
            self.assertEqual(ft.strip_page_furniture(body, "https://openai.com/index/x"), body)
        other_host = "# 指南\n\n正文。\n\n## Author\n\nOpenAI"
        self.assertEqual(ft.strip_page_furniture(other_host, "https://example.com/index/x"), other_host)

    def test_brand_wordmark_needs_a_host(self):
        # 诱饵：没有 page_url 就没有「本页品牌词」这条依据，一律不删
        body = "OpenAI\n\n# 标题\n\n正文。"
        self.assertEqual(ft.strip_page_furniture(body), body)

    def test_other_vendor_brand_not_dropped(self):
        # 诱饵：品牌词按**本页 host** 判。openai.com 的页脚字标是 OpenAI；
        # 同一判据不许把正文里提到的别家名字删掉
        body = "# 标题\n\nAnthropic\n"
        out = ft.strip_page_furniture(body, "https://openai.com/news/x")
        self.assertIn("Anthropic", out.split("\n"), "别家品牌名不是本页字标")

    def test_separator_only_lines_dropped_but_table_structure_kept(self):
        body = "\n".join([
            "# 标题",
            "",
            "•",
            "·",
            "/",
            "",
            "| 模型 | VQA |",
            "| --- | --- |",
            "| a | 1 |",
        ])
        out = ft.strip_page_furniture(body, "https://x.test/p")
        self.assertNotIn("\n•\n", out, "纯分隔符行该删")
        self.assertIn("| --- | --- |", out, "表格分隔行不是站件，一个字符都不许动")
        self.assertIn("| 模型 | VQA |", out)

    def test_tag_filter_link_block_removed(self):
        body = "\n".join([
            "# 公告",
            "",
            "这是一段真正文，说明本次发布的范围与限制。",
            "",
            "- [2026 年](https://openai.com/news/?tags=2026)",
            "- [Research](https://openai.com/news/?tags=research)",
            "- [Company](https://openai.com/news/?tags=company)",
        ])
        out = ft.strip_page_furniture(body, "https://openai.com/news/x")
        self.assertIn("这是一段真正文", out)
        self.assertNotIn("tags=2026", out, "连续的标签筛选链接块该删")
        self.assertNotIn("tags=company", out)

    def test_single_tag_link_in_prose_survives(self):
        # 诱饵：**单独一行**、形状完全符合标签链接（整行就是 `- [x](…?tags=y)`）——
        # 只有这种夹具才能证人「≥2 行才算块」那道阈值；行尾再带别的文字就不匹配了，
        # 上一版就是这么写导致阈值变异照样绿
        line = "- [全部 2026 年的文章](https://openai.com/news/?tags=2026)"
        body = "\n".join(["# 标题", "", "正文里就列了这一条筛选链接，别的一概没有。", "", line,
                          "", "收尾段落。"])
        out = ft.strip_page_furniture(body, "https://openai.com/news/x")
        self.assertIn(line, out, "孤零零一条不构成筛选块，不许删")

    def test_new_cta_labels_gone_but_sentences_survive(self):
        body = "\n".join([
            "# 标题",
            "",
            "了解更多",
            "我们建议了解更多细节后再决定接入方式。",
            "",
            "Upvote",
        ])
        out = ft.strip_page_furniture(body, "https://x.test/p")
        self.assertNotIn("了解更多\n", out + "\n", "整行 CTA 该删")
        self.assertIn("我们建议了解更多细节后再决定接入方式。", out, "句子里出现同一个词不许删")
        self.assertNotIn("Upvote", out)

    def test_anyscale_footer_keeps_toc_and_recommendations(self):
        body = "\n".join([
            "# 标题", "", "正文。", "", "#### 目录", "",
            "- [调试管道](https://www.anyscale.com/blog/x#pipeline)", "",
            "#### 分享", "", "#### 标签", "", "#### 订阅产品更新", "",
            "#### 推荐内容", "", "#### 推荐文章一", "",
            "[卡片](https://www.anyscale.com/blog/card)", "",
            "## 立即探索 Anyscale", "", "[开始](https://authkit.anyscale.com/)",
        ])
        self.assertEqual(ft.strip_page_furniture(body, "https://www.anyscale.com/blog/x"), body)

    def test_backlinks_are_removed_only_at_edges_without_query_or_fragment(self):
        back = "[ 返回博客](https://huggingface.co/blog/)"
        body = "\n".join([
            back, "# 标题", "", back, "",
            "[查看全部](https://huggingface.co/blog)", "",
            "[返回博客](https://huggingface.co/blog?tag=research)", "",
            "[返回博客](https://huggingface.co/blog#references)", "",
            "[返回博客](https://other.example/blog)", back,
        ])
        out = ft.strip_page_furniture(body, "https://huggingface.co/blog/x")
        self.assertEqual(out, "\n".join(body.splitlines()[1:-1]))

    def test_trailing_cards_and_linked_images_are_kept(self):
        card = ("[![标题](https://cdn.example.com/a.png)](https://deepinfra.com/blog/a)"
                "[标题](https://deepinfra.com/blog/a)<p>摘要内容…</p>")
        body = "\n".join([
            "# 标题", "", "正文。", "", "相关文章", "", card, "",
            "[查看全部](https://deepinfra.com/blog)",
        ])
        self.assertEqual(ft.strip_page_furniture(body, "https://deepinfra.com/blog/x"), body)

        gallery = "\n".join([
            "# 标题", "", "[![图一](a.png)](a.png)", "",
            "[![图二](b.png)](b.png)",
        ])
        back = "[返回博客](https://deepinfra.com/blog)"
        self.assertEqual(ft.strip_page_furniture(f"{gallery}\n{back}", "https://deepinfra.com/blog/x"),
                         gallery)

    def test_hf_avatar_removal_needs_template_control(self):
        url = "https://huggingface.co/blog/x"
        avatars = "\n".join(
            f"- [![](https://cdn-avatars.huggingface.co/v1/production/uploads/{i}.jpeg)]"
            f"(https://huggingface.co/u{i})" for i in range(2))
        authors = f"# 标题\n\n## 作者\n\n33\n\n{avatars}"
        self.assertEqual(ft.strip_page_furniture(authors, url), authors)
        header = "# 标题\n发表于 2026 年 11 月 23 日"
        attribution = "[![Author's avatar](a.jpg)](https://huggingface.co/author)"
        votes = f"在 GitHub 上更新\n\n33\n{avatars}"
        body = f"{header}\n{votes}\n{attribution}"
        self.assertEqual(ft.strip_page_furniture(body, url), f"{header}\n\n{attribution}")
        fenced = f"{header}\n```markdown\n{votes}\n```\n{attribution}"
        self.assertEqual(ft.strip_page_furniture(fenced, url), fenced)
        self.assertEqual(ft.strip_page_furniture(body, "https://example.com/blog/x"), body)

    def test_hf_login_upload_controls_leave_discussion_and_following_sections(self):
        url = "https://huggingface.co/papers/2605.27209"
        before = "# 论文\n\n### 社区\n\nSign up for the event.\n\n作者补充：使用学习率 0.0001。"
        after = "\n".join([
            "在你的 agent 中获取这篇论文：", "hf papers read 2605.27209",
            "## 本文提到的模型 4", "更多来自该作者", "## 读者指南",
        ])
        login = ("· [注册](https://huggingface.co/join?next=%2Fpapers%2F2605.27209)"
                 "或[登录](https://huggingface.co/login?next=%2Fpapers%2F2605.27209)以发表评论")
        upload = "\n".join([
            "将文件拖入文本输入框、粘贴，或", "", "点击此处", "",
            "，即可上传图像、音频和视频。", "", "点击或粘贴此处上传图片",
        ])
        body = f"{before}\n{upload}\n{login}\n{after}"
        out = ft.strip_page_furniture(body, url)
        self.assertEqual([line for line in out.splitlines() if line],
                         [line for line in f"{before}\n{after}".splitlines() if line])
        self.assertEqual(ft.strip_page_furniture(out, url), out)
        self.assertEqual(ft.strip_page_furniture(body, url.replace("2605", "2606")), body)

        upload_en = ("Upload images, audio, and videos by dragging in the text input, pasting, "
                     "or clicking here.\nTap or paste here to upload images")
        login_en = login.replace("注册", "Sign up").replace("或", " or ").replace(
            "登录", "log in").replace("以发表评论", " to comment")
        self.assertEqual(ft.strip_page_furniture(
            f"{before}\n{upload_en}\n{login_en}\n{after}", url), f"{before}\n{after}")

    def test_demo_slash_and_unrelated_blank_lines_survive(self):
        body = "# 标题\n\n\nDemo\n\n1\n\n/\n\n5\n\n加载中…"
        self.assertEqual(ft.strip_page_furniture(body), body.removesuffix("\n加载中…"))

    def test_hf_header_voters_and_byline_cards_removed_while_body_preserved(self):
        url = "https://huggingface.co/blog/x"
        voter1 = "- [![](https://huggingface.co/avatars/u1.svg)](https://huggingface.co/u1)"
        voter2 = "- [![](https://cdn-avatars.huggingface.co/v1/production/uploads/u2.jpeg)](https://huggingface.co/u2)"
        author_card = "\n\n".join([
            "[![Alice's avatar](https://cdn-avatars.huggingface.co/v1/production/uploads/a.jpeg)](https://huggingface.co/alice)",
            "Alice",
            "alice",
            "[![Org's avatar](https://cdn-avatars.huggingface.co/v1/production/uploads/o.png)](https://huggingface.co/org) [org](https://huggingface.co/org)",
            "[![Bob 的头像](https://huggingface.co/avatars/b.svg)](https://huggingface.co/bob)",
            "Bob",
            "bob",
            "guest",
        ])
        body_avatar = "\n\n".join([
            "# Title", "", "March 26, 2025", "", "Update on GitHub", "", "1", "", voter1, "",
            author_card, "", "## Overview", "", "Article prose.",
        ])
        out = ft.strip_page_furniture(body_avatar, url)
        self.assertEqual([ln for ln in out.splitlines() if ln.strip()],
                         ["# Title", "March 26, 2025", "## Overview", "Article prose."])

        # Old crawl plain-text author stack + bare date + no Update on GitHub
        body_plain = "\n\n".join([
            "# Title", "", "Team", "", "Article", "", "March 26, 2025", "", "50", "",
            voter1, voter2, "", "Leandro von Werra", "lvwerra", "open-r1", "",
            "Huang, Tai", "isaacmac", "Intel", "", "Hello, world!", "", "Longer prose paragraph.",
        ])
        out_plain = ft.strip_page_furniture(body_plain, url)
        self.assertNotIn("lvwerra", out_plain)
        self.assertNotIn("isaacmac", out_plain)
        self.assertNotIn("u1.svg", out_plain)
        self.assertIn("Hello, world!", out_plain)
        self.assertIn("Longer prose paragraph.", out_plain)

        # Decoy: same author cards placed inside body prose, code fence, or non-HF host must survive
        decoy_mid = f"# Title\n\nMarch 26, 2025\n\nIntro paragraph.\n\n{author_card}\n\nMore prose."
        self.assertEqual(ft.strip_page_furniture(decoy_mid, url), decoy_mid)
        decoy_fence = f"# Title\n\nMarch 26, 2025\n\n```markdown\n{author_card}\n```\n\nBody."
        self.assertEqual(ft.strip_page_furniture(decoy_fence, url), decoy_fence)
        self.assertEqual(ft.strip_page_furniture(body_avatar, "https://example.com/blog/x"), body_avatar)

        # /papers/ voter block after Submitted by · org badge
        paper_url = "https://huggingface.co/papers/2605.27209"
        paper = "\n\n".join([
            "Papers", "arxiv:2605.27209", "# Paper Title", "Published on May 26",
            "Submitted by", "Yuxin Chen", "on May 27",
            "· [![meituan-longcat](https://cdn-avatars.huggingface.co/v1/production/uploads/o.png) LongCat](https://huggingface.co/meituan-longcat)",
            "12", voter1, voter2, "## Abstract", "Paper prose.",
        ])
        out_paper = ft.strip_page_furniture(paper, paper_url)
        self.assertNotIn("u1.svg", out_paper)
        self.assertIn("Yuxin Chen", out_paper)
        self.assertIn("## Abstract", out_paper)

        # Split upload prompt with whitespace before period (R17) & orphan "." inside Community tail
        upload_spaced = ("Upload images, audio, and videos by dragging in the text input, pasting, or\n"
                         "clicking here\n.\nTap or paste here to upload images\n"
                         "· [Sign up](https://huggingface.co/join?next=%2Fpapers%2F2605.27209) or "
                         "[log in](https://huggingface.co/login?next=%2Fpapers%2F2605.27209) to comment")
        self.assertEqual(ft.strip_page_furniture(f"# Paper\n\n### Community\n\n{upload_spaced}\n\nAfter.", paper_url),
                         "# Paper\n\n### Community\n\n\nAfter.")
        orphan_dot = "# Blog\n\n### Community\n\n.\n\n.\n\n-\n\n## Models mentioned in this article 1"
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(orphan_dot, url).splitlines() if ln],
            ["# Blog", "### Community", "## Models mentioned in this article 1"],
        )
        # Decoy: standalone "." mid-prose before Community must stay untouched
        prose_dot = "# Blog\n\narXiv:2410\n\n.\n\n### Community\n\nReply."
        self.assertEqual(ft.strip_page_furniture(prose_dot, url), prose_dot)

        # Standalone labels in item 2: 返回文章列表 / Blog Detail / 阅读论文 / View all topics
        self.assertEqual(ft.strip_page_furniture("返回文章列表\n\n# 标题\n\n正文", url).lstrip("\n"), "# 标题\n\n正文")
        self.assertEqual(ft.strip_page_furniture("Blog Detail\n\n# Title\n\nBody", "https://www.anyscale.com/blog/x").lstrip("\n"),
                         "# Title\n\nBody")
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture("# 标题\n\n阅读论文\n\n正文\n\nView all topics", "https://openai.com/index/x").splitlines() if ln],
            ["# 标题", "正文"],
        )

    def test_cross_vendor_furniture_rules_and_guards(self):
        # R20 mistral trailing 0% (kept mid-body or on other hosts)
        self.assertEqual(
            ft.strip_page_furniture("# Title\n\nGrowth was 0%\n\n0%", "https://mistral.ai/news/x"),
            "# Title\n\nGrowth was 0%\n",
        )
        self.assertEqual(
            ft.strip_page_furniture("# Title\n\n0%", "https://example.com/news/x"),
            "# Title\n\n0%",
        )

        # R10/R2 about.fb.com standalone 1x and consecutive duplicate date lines
        meta_body = "# Title\n\nMeta\n\nSeptember 24, 2026\n\nSeptember 24, 2026\n\n1×\n\nProse."
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(meta_body, "https://about.fb.com/news/x").splitlines() if ln],
            ["# Title", "Meta", "September 24, 2026", "Prose."],
        )
        self.assertEqual(
            ft.strip_page_furniture("# Title\n\n1×", "https://example.com/news/x"),
            "# Title\n\n1×",
        )

        # R21 together.ai marquee TOC vs real TOC
        t_url = "https://www.together.ai/blog/aurora"
        marquee = ("All blog posts\n\n# Aurora\n\n"
                   "- Table of contents[40+ Models Chosen for Production...40+ Models Chosen for Production...](https://www.together.ai/blog/aurora#)\n\n"
                   "Body.\n\nView All")
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(marquee, t_url).splitlines() if ln],
            ["# Aurora", "Body."],
        )
        real_toc = "# Aurora\n\n- Table of contents[Overview](https://www.together.ai/blog/aurora#overview)\n\nBody."
        self.assertEqual(ft.strip_page_furniture(real_toc, t_url), real_toc)

        # R22 claude.com broken share link + Webflow newsletter form states
        c_url = "https://claude.com/blog/x"
        claude = "\n\n".join([
            "# Title",
            "- Share[Copy link](https://claude.com/blog/x#)https://claude.com/blog/x",
            "Body prose.",
            "See pricing", "See pricing",
            "### Get the developer newsletter",
            "Product updates, how-tos, community spotlights, and more. Delivered monthly to your inbox.",
            "Thank you! You’re subscribed.",
            "Sorry, there was a problem with your submission, please try again later.",
        ])
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(claude, c_url).splitlines() if ln],
            ["# Title", "Body prose."],
        )

        # R22 modular.com Webflow newsletter form states + CTAs
        m_url = "https://www.modular.com/blog/x"
        modular = "\n\n".join([
            "# Title", "Body prose.", "Get started - FREE", "View Editions",
            "## Sign up for our newsletter",
            "Get all our latest news, announcements and updates delivered directly to your inbox. Unsubscribe at anytime.",
            "Thanks for signing up to our newsletter! 🚀", "Thank you,", "Modular Sales Team",
            "Oops! Something went wrong while submitting the form.",
        ])
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(modular, m_url).splitlines() if ln],
            ["# Title", "Body prose."],
        )

        # R23 & heading [#](...) permalink + Back to the blog on inference.net
        i_url = "https://inference.net/blog/x"
        inf = "\n\n".join([
            "Aug 5, 2026", "# Title", "A", "Amar Singh",
            "## [#](https://inference.net/blog/x/#why-it-matters)Why it matters",
            "Prose mentioning [#](https://other.example/tag).",
            "[ Back to the blog](https://inference.net/blog/)",
        ])
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(inf, i_url).splitlines() if ln],
            ["Aug 5, 2026", "# Title", "Amar Singh", "## Why it matters",
             "Prose mentioning [#](https://other.example/tag)."],
        )

        # R24 github.com commit chrome
        g_url = "https://github.com/groq/groq-changelog/commit/abc123"
        gh = "\n\n".join([
            "groq", "groq-changelog", "Public",
            "- [ Fork 0 ](https://github.com/login?return_to=%2Fgroq%2Fgroq-changelog)",
            "## File tree", "Expand file tree",
            "### [`CHANGELOG.md`](https://github.com/groq/groq-changelog/commit/abc123#diff-1)",
            "| `1` | `1` | `+Added model` |",
            "## 0 commit comments", "Comments", "0", "(", "0", ")",
        ])
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(gh, g_url).splitlines() if ln],
            ["### [`CHANGELOG.md`](https://github.com/groq/groq-changelog/commit/abc123#diff-1)",
             "| `1` | `1` | `+Added model` |"],
        )



if __name__ == "__main__":
    unittest.main()
