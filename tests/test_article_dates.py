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
