"""Article dates are advisory and scoped to date changes or selected articles."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock


import crawler_llm_intel as crawler


class TestArticleDates(TestCase):
    en = "docs/articles/vendor/abc.en.md"
    zh = "docs/articles/vendor/abc.md"
    key = "vendor\thttps://example.com/article"

    def test_normalized_timestamp_stays_on_source_calendar_day(self):
        row = {"date": "2026-12-18", "en_path": self.en, "zh_path": self.zh}
        values = {self.en: {"date": "2026-12-18T23:30:00-08:00"},
                  self.zh: {"date": "2026年12月18日"}}
        self.assertIsNone(crawler._article_date_warning(row, values.get))

    def test_missing_invalid_and_conflicting_values_are_distinct(self):
        row = {"date": "2026-12-19", "captured": "2026-12-19",
               "en_path": self.en, "zh_path": self.zh}
        values = {self.en: {"date": "2026-12-18"}, self.zh: {"date": ""}}
        _, warning = crawler._article_date_warning(row, values.get)
        self.assertIn("日期冲突", warning)
        self.assertIn("日期缺失：ZH", warning)
        self.assertIn("ledger 与抓取日相同，可能是回退值", warning)
        values[self.zh]["date"] = "2026-02-31"
        _, warning = crawler._article_date_warning(row, values.get)
        self.assertIn("无效或有歧义的日期：ZH", warning)
        self.assertNotIn("日期缺失", warning)

    def test_all_missing_or_pending_zh_does_not_invent_conflict(self):
        row = {"date": "", "en_path": self.en, "zh_path": self.zh}
        self.assertIsNone(crawler._article_date_warning(row, lambda _: {"date": ""}))
        row["date"] = "2026-12-18"
        self.assertIsNone(crawler._article_date_warning(
            row, {self.en: {"date": "2026-12-18"}}.get))

    def test_batch_dedup_baseline_and_explicit_selection_without_writes(self):
        import json
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / self.en
            target.parent.mkdir(parents=True)
            old_text = "---\ndate: 2026-12-18\nstatus: ok\n---\n\nOriginal.\n"
            target.write_text(old_text + "Expanded.\n", encoding="utf-8")
            row = {"date": "2026-12-19", "en_path": self.en, "en_status": "ok"}
            marker = {"date": "2026-12-20", "en_path": self.en, "en_status": "index_page"}
            payload = {"bodies": {self.key: row, "vendor\tmarker": marker}}
            ledger = root / "docs/feeds/bodies.json"
            ledger.parent.mkdir(parents=True)
            ledger.write_text(json.dumps(payload), encoding="utf-8")
            original = target.read_bytes(), ledger.read_bytes()

            def git(_root, command, *args):
                if command == "ls-tree":
                    return "exists"
                if args[0].endswith("bodies.json"):
                    return json.dumps(payload)
                if args[0].endswith(self.en):
                    return old_text
                raise AssertionError(args)

            with mock.patch.object(crawler, "_qc_git", side_effect=git):
                self.assertEqual(crawler._article_date_warnings(
                    root, revision="base", changed={self.en}), [])
                warning, = crawler._article_date_warnings(root, paths=[self.en, self.en])
                self.assertIn("日期冲突", warning)
                self.assertEqual(crawler._article_date_warnings(root, all_articles=True), [warning])
                self.assertEqual((target.read_bytes(), ledger.read_bytes()), original)
                target.write_text(old_text.replace("2026-12-18", ""), encoding="utf-8")
                warning, = crawler._article_date_warnings(
                    root, revision="base", changed={self.en})
                self.assertIn("日期缺失：EN", warning)
                self.assertIn("ledger=2026-12-19", warning)


    def test_archive_date_drift_is_detected_even_when_only_archive_changes(self):
        import json
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / self.en
            target.parent.mkdir(parents=True)
            target.write_text("---\ndate: 2026-12-18\nstatus: ok\n---\n\nOriginal.\n", encoding="utf-8")
            row = {"date": "2026-12-18", "en_path": self.en, "en_status": "ok"}
            payload = {"bodies": {self.key: row}}
            ledger = root / "docs/feeds/bodies.json"
            ledger.parent.mkdir(parents=True)
            ledger.write_text(json.dumps(payload), encoding="utf-8")
            archive = root / "llm-news/vendor.md"
            archive.parent.mkdir()
            original = "1. [Article](https://example.com/article)（2026-12-18）\n"
            archive.write_text(original.replace("12-18", "12-19"), encoding="utf-8")
            def git(_root, command, *args):
                if command == "ls-tree":
                    return "exists"
                if args[0].endswith("bodies.json"):
                    return json.dumps(payload)
                if args[0].endswith("llm-news/vendor.md"):
                    return original
                raise AssertionError(args)
            with mock.patch.object(crawler, "_qc_git", side_effect=git):
                warning, = crawler._article_date_warnings(root, revision="base", changed={"llm-news/vendor.md"})
                self.assertIn("archive=2026-12-19", warning)
                self.assertEqual(crawler._translation_paths(root, {"llm-news/vendor.md"}), [])

    def test_offset_equivalence_requires_the_same_instant(self):
        row = {"date": "2026-12-19T07:30:00Z", "en_path": self.en, "zh_path": self.zh}
        values = {self.en: {"date": "2026-12-18T23:30:00-08:00"}}
        self.assertIsNone(crawler._article_date_warning(row, values.get))
        values[self.zh] = {"date": "2026-12-18"}
        self.assertIn("日期冲突", crawler._article_date_warning(row, values.get)[1])

    def test_rejects_embedded_or_ambiguous_dates_without_guessing(self):
        for value in ("updated 2026-12-18", "2026-12-18 garbage", "8/5/2026", "2026-02-30"):
            with self.subTest(value=value):
                self.assertEqual(crawler._qc_article_date(value), ("", None))
        self.assertEqual(crawler._qc_article_date("9/17/2026"), ("2026-09-17", None))

    def test_atom_publication_wins_over_updated_and_conflicts_are_not_guessed(self):
        def date(fields):
            raw = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Actual announcement</title>
            <link href="https://example.com/news/real"/>{fields}</entry></feed>"""
            return crawler.parse_feed_xml(raw, "https://example.com")[0].date
        updated = "<updated>2026-12-19T12:00:00Z</updated>"
        published = "<published>2026-12-18T12:00:00Z</published>"
        self.assertEqual(date(updated + published), "2026-12-18")
        self.assertEqual(date(published + updated), "2026-12-18")
        self.assertEqual(date(updated + published + published.replace("12-18", "12-17")), "")

    def test_feed_reused_permalink_does_not_pick_a_new_publication_day(self):
        raw = """<rss><channel>
        <item><title>Existing story</title><link>https://example.com/a</link><pubDate>2026-12-19</pubDate></item>
        <item><title>Same story</title><link>https://example.com/a</link><pubDate>2025-06-26</pubDate></item>
        <item><title>Duplicate of first</title><link>https://example.com/a</link><pubDate>2026-12-19</pubDate></item>
        </channel></rss>"""
        article, = crawler.parse_feed_xml(raw, "https://example.com")
        self.assertEqual((article.url, article.date), ("https://example.com/a", ""))

    def test_poolside_dates_stay_with_their_own_card_including_undated_featured(self):
        raw = """
        <a href="/blog/release-one"><h3>Release One</h3></a>
        <a href="/blog/release-two"><h3>Release Two</h3><time datetime="2026-12-16">Dec 16</time></a>
        <a href="/blog/release-one"><h3>Release One</h3><time datetime="2026-12-17">Dec 17</time></a>
        <time datetime="2026-12-18">Section date</time>
        <a href="/blog/release-three"><h3>Release Three</h3></a>
        <a href="/vision/purpose"><h3>Our Purpose</h3><time datetime="2026-12-15"></time>
          <time datetime="2026-12-14"></time></a>
        """
        page = crawler.PageResult(url="https://poolside.ai/blog", stype="blog", ok=True, raw=raw)
        cards = crawler.extract_articles_from_page(page)
        self.assertEqual([(a.title, a.date) for a in cards], [
            ("Release One", "2026-12-17"), ("Release Two", "2026-12-16"),
            ("Release Three", ""), ("Our Purpose", "")])


    def test_unpublished_dates_sync_body_ledger_archive_and_keep_historical(self):
        import fulltext as ft
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "llm-news/demo.md"
            archive.parent.mkdir()
            previous = "1. [历史](https://example.com/old)（2026-12-04） <!--orig:Old-->\n"
            archive.write_text(
                previous + "2. [新文章](https://example.com/new) <!--orig:New-->\n"
                "3. [列表日期冲突](https://example.com/conflict)（2026-12-03）\n"
                "4. [带锚点](https://example.com/news#one)（2026-12-02）\n",
                encoding="utf-8")
            rows = [
                {"vendor": "demo", "url": "https://example.com/old", "title": "历史", "date": "2026-12-04"},
                {"vendor": "demo", "url": "https://example.com/new", "title": "新文章", "date": ""},
                {"vendor": "demo", "url": "https://example.com/conflict", "title": "列表日期冲突", "date": "2026-12-03"},
            ]
            def fetch(url):
                page = ('<script type="application/ld+json">' +
                        '{"@type":"BlogPosting","url":"' + url + '","datePublished":"2026-12-22"}'
                        '</script><article><h1>Article</h1><p>' + ("Actual article " + url + ". ") * 40 + '</p></article>')
                return page, True, 200, url
            dates, bodies = {}, {}
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-12-23",
                            on_publication_date=dates.__setitem__)
            ft.save_bodies(root / "docs/feeds/bodies.json", bodies)
            self.assertEqual(len(dates), 3)
            count = crawler.reconcile_unpublished_article_dates(
                root, bodies, dates, published_archive=lambda _: previous)
            self.assertEqual(count, 2)
            text = archive.read_text(encoding="utf-8")
            self.assertIn("1. [新文章](https://example.com/new)（2026-12-22） <!--orig:New-->", text)
            self.assertIn("[列表日期冲突](https://example.com/conflict)（2026-12-22）", text)
            self.assertIn("[历史](https://example.com/old)（2026-12-04） <!--orig:Old-->", text)
            self.assertIn("[带锚点](https://example.com/news#one)（2026-12-02）", text)
            for slug in ("new", "conflict"):
                key = ft.bodies_key("demo", "https://example.com/" + slug)
                entry = bodies[key]
                self.assertEqual(entry["date"], "2026-12-22")
                ft.mark_translated(root, bodies, key=key, translator="agent", today="2026-12-23",
                                   zh_body_md="正文内容。" * 50)
                self.assertEqual(ft.read_body_doc(root / entry["zh_path"])[0]["date"], "2026-12-22")
            old = bodies[ft.bodies_key("demo", "https://example.com/old")]
            self.assertEqual(old["date"], "2026-12-04")
            self.assertEqual(ft.read_body_doc(root / old["en_path"])[0]["date"], "2026-12-04")
            self.assertEqual(crawler.reconcile_unpublished_article_dates(root, bodies, dates,
                            published_archive=lambda _: previous), 0)

    def test_body_date_callback_does_not_promote_unrelated_redirect(self):
        import fulltext as ft
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.com/story"
            final = "https://example.com/different"
            html = ('<script type="application/ld+json">'
                    '{"@type":"BlogPosting","url":"https://example.com/different","datePublished":"2026-12-22"}'
                    '</script><article><h1>Other article</h1><p>' + "Real content. " * 40 + '</p></article>')
            dates, bodies = {}, {}
            ft.fetch_bodies(root, [{"vendor": "demo", "url": url, "title": "Article", "date": "2026-12-01"}], bodies,
                            fetch=lambda _: (html, True, 200, final), today="2026-12-23",
                            on_publication_date=dates.__setitem__)
            self.assertEqual(dates, {})
            entry = next(iter(bodies.values()))
            self.assertEqual(entry["date"], "2026-12-01")
            self.assertEqual(ft.read_body_doc(root / entry["en_path"])[0]["date"], "2026-12-01")

    def test_direct_native_date_is_atomic_with_index_and_archive(self):
        import fulltext as ft
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            url = "https://example.com/native"
            archive = root / "llm-news/demo.md"
            archive.parent.mkdir()
            archive.write_text(f"1. [中文]({url})（2026-12-01）\n", encoding="utf-8")
            html = ('<script type="application/ld+json">'
                    '{"@type":"BlogPosting","url":"' + url + '","datePublished":"2026-12-22"}'
                    '</script><article><h1>中文文章</h1><p>' + "这是中文文章的真实正文。" * 80 + '</p></article>')
            row = {"vendor": "demo", "url": url, "title": "中文", "date": "2026-12-01"}
            dates, bodies = {}, {}
            ft.fetch_bodies(root, [row], bodies, fetch=lambda _: (html, True, 200, url),
                            today="2026-12-23", on_publication_date=dates.__setitem__)
            entry = next(iter(bodies.values()))
            self.assertEqual(entry["translator"], "native")
            self.assertEqual(entry["date"], "2026-12-01")
            self.assertEqual(ft.read_body_doc(root / entry["zh_path"])[0]["date"], entry["date"])
            self.assertEqual(crawler.reconcile_unpublished_article_dates(root, bodies, dates,
                            published_archive=lambda _: ""), 1)
            revised = next(iter(bodies.values()))
            self.assertEqual(revised["date"], "2026-12-22")
            self.assertEqual(ft.read_body_doc(root / revised["zh_path"])[0]["date"], revised["date"])
            self.assertIn("（2026-12-22）", archive.read_text(encoding="utf8"))
            bare = {}
            ft.fetch_bodies(root, [dict(row, date="")], bare, fetch=lambda _: (html, True, 200, url),
                            today="2026-12-23")
            entry = next(iter(bare.values()))
            self.assertEqual(entry["date"], "2026-12-22")
            self.assertEqual(ft.read_body_doc(root / entry["zh_path"])[0]["date"], entry["date"])

    def test_mimo_news_press_release_dateline_not_later_event_date(self):
        import fulltext as ft
        url = "https://mimo.mi.com/docs/zh-CN/news/latest/announcement"
        text = ("<article><h1>和记电讯香港与小米开展 AI 合作</h1>"
                "<p><strong>官方新闻稿副标题</strong></p>"
                "<p><strong>2026 年 12 月 18 日，</strong> 和记电讯香港宣布合作。" +
                "正文内容说明该合作。 " * 30 + "</p>"
                "<p>后续活动日期：2026 年 12 月 23 日。</p></article>")
        self.assertEqual(ft.extract_article_markdown(text, url)["date"], "2026-12-18")
        self.assertEqual(ft.extract_article_markdown(text, "https://example.com/news/announcement")["date"], "")
        self.assertEqual(ft.extract_article_markdown(text.replace("宣布合作", "回顾合作"), url)["date"], "")
        self.assertEqual(ft.extract_article_markdown(text.replace("12 月 18 日", "02 月 31 日"), url)["date"], "")


    def test_subsequent_listing_cannot_overwrite_aligned_body_archive_date(self):
        import fulltext as ft
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "llm-news/demo.md"
            archive.parent.mkdir()
            url = "https://example.com/news/article"
            archive.write_text("1. [已发布](https://example.com/news/article)（2026-12-18）\n",
                               encoding="utf-8")
            key = ft.bodies_key("demo", url)
            ft.save_bodies(root / "docs/feeds/bodies.json",
                           {key: {"en_status": "ok", "date": "2026-12-18"}})
            intel = crawler.VendorIntel(vendor_id="demo", brand="Demo", homepage="https://example.com",
                                       products=[], all_news_articles=[
                                           crawler.Article(title="已发布", url=url, date="2026-12-22")])
            crawler.write_news_archives(archive.parent, [intel])
            self.assertEqual(intel.all_news_articles[0].date, "2026-12-18")
            self.assertIn("（2026-12-18）", archive.read_text(encoding="utf-8"))
            self.assertNotIn("（2026-12-22）", archive.read_text(encoding="utf-8"))


    def test_publication_fields_and_equivalent_timezone_days(self):
        import fulltext as ft
        url = "https://example.com/blog/story"
        html = ('<head><link rel="canonical" href="' + url + '">'
                '<meta property="og:url" content="' + url + '">'
                '<meta property="article:published_time" content="2026-09-29T17:13:14-08:00">'
                '<meta property="article:modified_time" content="2026-12-20"></head>'
                '<article><header><h1>Article</h1>'
                '<time property="datePublished" datetime="2026-09-29T17:13:14-08:00">Sep 29</time>'
                '</header><p>' + "Real article text. " * 30 + '</p>'
                '<a href="/another"><time itemprop="datePublished" datetime="2026-12-22">Related</time></a></article>')
        actual = ft.extract_article_markdown(html, url)
        self.assertEqual(actual["date"], "2026-09-29")
        self.assertEqual(set(actual["date_aliases"]), {"2026-09-29", "2026-09-30"})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = {"vendor": "demo", "url": url, "title": "Article", "date": "2026-09-30"}
            bodies, collected = {}, {}
            ft.fetch_bodies(root, [row], bodies, fetch=lambda _: (html, True, 200, url),
                            today="2026-12-23", on_publication_date=collected.__setitem__)
            entry = next(iter(bodies.values()))
            self.assertEqual(ft.read_body_doc(root / entry["en_path"])[0]["date"], "2026-09-30")
            self.assertEqual(next(iter(collected.values())), "2026-09-30")
        self.assertEqual(ft._publication_day("2026-12-22Tgarbage"), "")
        self.assertEqual(ft._publication_day("22 DEC, 2026", display=True), "2026-12-22")
        self.assertEqual(ft._publication_day("14 Dec 2026", display=True), "2026-12-14")
        self.assertEqual(ft._publication_day("December 14, 2026", display=True), "2026-12-14")
        self.assertEqual(ft._publication_evidence({"2026-12-22", "2026-12-21"}, url), ("", ()))

    def test_publication_head_identity_and_unique_unidentified_article(self):
        import fulltext as ft
        url = "https://example.com/blog/story"
        head = ('<head><link rel="canonical" href="' + url + '">'
                '<meta property="og:url" content="' + url + '">'
                '<script type="application/ld+json">'
                '{"@type":"NewsArticle","headline":"True article","datePublished":"2026-12-22",'
                '"dateModified":"2026-12-23"}</script></head>')
        body = '<article><header><h1>True article</h1></header><p>' + "Real article text. " * 30 + '</p></article>'
        self.assertEqual(ft.extract_article_markdown(head + body, url)["date"], "2026-12-22")
        self.assertEqual(ft.extract_article_markdown(head + body, url + "-other")["date"], "")
        self.assertEqual(ft.extract_article_markdown(head + body.replace("True article", "Other"), url)["date"], "")
        conflict = head.replace("</head>", '<script type="application/ld+json">'
              '{"@type":"NewsArticle","headline":"Other","datePublished":"2026-12-21"}</script></head>')
        self.assertEqual(ft.extract_article_markdown(conflict + body, url)["date"], "")

    def test_huggingface_community_headline_date_ignores_discussion(self):
        import fulltext as ft
        url = "https://huggingface.co/blog/team/story"
        head = '<head><link rel="canonical" href="' + url + '"></head>'
        body = ('<article><h1>Team article</h1><div><div><span>Published\n August 14, 2025</span></div></div>'
                '<p>' + "Article content. " * 40 + '</p><section><span>Published July 10, 2025</span>'
                '<time datetime="2025-07-10T12:00:00">Comment date</time></section></article>')
        self.assertEqual(ft.extract_article_markdown(head + body, url)["date"], "2025-08-14")
        self.assertEqual(ft.extract_article_markdown(head + body, url + "-other")["date"], "")
        self.assertEqual(ft.extract_article_markdown(head + body.replace("Published\n August", "Updated August"), url)["date"], "")
        conflict = body.replace("August 14, 2025</span>", "August 14, 2025</span><span>Published August 15, 2025</span>")
        self.assertEqual(ft.extract_article_markdown(head + conflict, url)["date"], "")

    def test_anthropic_launch_date_definition_not_navigation(self):
        import fulltext as ft
        url = "https://www.anthropic.com/claude-sonnet-5-5"
        head = '<head><link rel="canonical" href="' + url + '"></head>'
        body = ('<article><h1>Claude Sonnet 5.5</h1><div data-launch-metadata="true"><dl>'
                '<div><dt>Published</dt><dd><time datetime="2026-09-28">Sep 28, 2026</time></dd></div>'
                '<div><dt>Updated</dt><dd><time datetime="2026-10-07">Oct 7, 2026</time></dd></div></dl>'
                '</div><p>' + "Article content. " * 40 + '</p></article>')
        self.assertEqual(ft.extract_article_markdown(head + body, url)["date"], "2026-09-28")
        self.assertEqual(ft.extract_article_markdown(head + body.replace("Published", "Updated"), url)["date"], "")
        self.assertEqual(ft.extract_article_markdown(head + body, url + "-different")["date"], "")

    def test_china_site_timezone_scoped_not_global(self):
        import fulltext as ft
        stamp = {"2026-11-16T16:00:00.000Z"}
        self.assertEqual(ft._publication_evidence(stamp, "https://www.sensetime.com/cn/news/story")[0], "2026-11-17")
        self.assertEqual(ft._publication_evidence(stamp, "https://example.com/news/story")[0], "2026-11-16")
        self.assertEqual(ft._publication_evidence({"2026-05-31T17:31:18.000Z"}, "https://www.minimax.cn/blog/minimax-m3"),
                         ("2026-06-01", ("2026-05-31", "2026-06-01")))


    def test_identity_guard_rejects_crossed_translation_and_explicit_anchor(self):
        import fulltext as ft
        url = "https://example.com/blog/article"
        self.assertTrue(ft._body_identity_matches("demo\t" + url + "#a", {"url": url}))
        self.assertFalse(ft._body_identity_matches("demo\t" + url + "#a", {"url": url + "#b"}))
        self.assertFalse(ft._body_identity_matches("demo\t" + url, {"url": "https://example.com/another"}))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            key = ft.bodies_key("demo", url)
            slug = ft.url_hash(url)
            en = f"docs/articles/demo/{slug}.en.md"
            zh = f"docs/articles/demo/{slug}.md"
            ft.write_body_doc(root / en, {"status":"ok","url":url}, "Real article. " * 50)
            ft.write_body_doc(root / zh, {"url":"https://example.com/another","translator":"agent"}, "其他文章。" * 30)
            row = {"slug":slug,"en_path":en,"en_status":"ok","zh_path":zh,"zh_status":"translated","translator":"agent"}
            self.assertTrue(any("文章身份不一致" in e for e in ft.validate_bodies(root, {key:row})))
            row["zh_status"] = ""
            self.assertEqual(ft.reconcile_translations(root, {key:row}), 0)

    def test_pubdate_in_unique_article_hero_and_modified_rejected(self):
        import fulltext as ft
        url = "https://poolside.ai/blog/story"
        head = '<head><link rel="canonical" href="' + url + '"></head>'
        body = ('<header class="article-hero"><h1>Article</h1>'
                '<time pubdate="true" datetime="2026-07-28">Jul 28</time></header>'
                '<main><article><p>' + "Actual body. " * 40 + '</p></article></main>')
        self.assertEqual(ft.extract_article_markdown(head + body, url)["date"], "2026-07-28")
        self.assertEqual(ft.extract_article_markdown(head + body.replace('pubdate="true"', 'itemprop="dateModified"'), url)["date"], "")
