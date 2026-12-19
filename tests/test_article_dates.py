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
        self.assertIn("无效日期：ZH", warning)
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
