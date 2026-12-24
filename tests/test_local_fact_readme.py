"""After local fact review, README must not lag approved profiles."""
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import yaml

import crawler_llm_intel as c


class TestLocalFactReadme(unittest.TestCase):
    def test_refresh_updates_changed_fact_and_preserves_unaffected_tables_and_crawl_header(self):
        vendors = [
            {"id": "demo_a", "brand": "A", "homepage": "https://a.example"},
            {"id": "demo_b", "brand": "B", "homepage": "https://b.example"},
        ]
        profiles = {
            "demo_a": {"display_name": "A", "category": "domestic", "free_quota": "Old A", "links": []},
            "demo_b": {"display_name": "B", "category": "international", "free_quota": "Keep B", "links": []},
        }

        def profile(vid, *args):
            return profiles[vid]

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(c, "get_provider_profile", side_effect=profile):
            path = Path(tmp) / "README.md"
            intel = c._stub_intel_list(vendors)
            records = c.order_vendor_records(intel)
            section = c.render_intel_section(intel, 0, records)
            # Recorded previous live snippets, not fabricated during offline rendering.
            section = section.replace("| **官方直达** | [官方主页](https://a.example) |",
                                      "| **实时巡检证据** | A old quote |\n| **官方直达** | [官方主页](https://a.example) |")
            section = section.replace("| **官方直达** | [官方主页](https://b.example) |",
                                      "| **实时巡检证据** | B unchanged quote |\n| **官方直达** | [官方主页](https://b.example) |")
            self.assertIn("A old quote", section)
            self.assertIn("B unchanged quote", section)
            initial = "Manual intro\n" + c.render_guide_block(records) + "\n" + section + "\nManual tail\n"
            path.write_text(initial, encoding="utf-8", newline="\n")
            header = section.split("\n---\n", 1)[0]
            profiles["demo_a"]["free_quota"] = "Verified new A"
            profiles["demo_a"]["display_name"] = "A renamed"
            profiles["demo_a"]["category"] = "tools"
            self.assertTrue(c.render_reviewed_readme(path, vendors))
            output = path.read_text(encoding="utf-8")
            self.assertIn("Verified new A", output)
            self.assertIn("A renamed", output)
            self.assertNotIn("A old quote", output)
            self.assertIn("Keep B", output)
            self.assertIn("B unchanged quote", output)
            self.assertIn(header, output)
            self.assertIn("Manual intro", output)
            self.assertIn("Manual tail", output)
            self.assertFalse(c.render_reviewed_readme(path, vendors))


    def test_cli_review_apply_only_keeps_full_readme_and_refreshes_after_recovery(self):
        vendors = [{"id": "demo_a", "brand": "A", "homepage": "https://a.example"},
                   {"id": "demo_b", "brand": "B", "homepage": "https://b.example"}]
        profiles = {
            "demo_a": {"display_name": "A", "category": "domestic", "free_quota": "Old quota"},
            "demo_b": {"display_name": "B", "category": "international", "free_quota": "Unchanged quota"},
        }
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
                c, "get_provider_profile", side_effect=lambda vid, *_: profiles[vid]):
            root = Path(tmp)
            (root / "llm-intel.yaml").write_text(yaml.safe_dump({"vendors": vendors, "sources": []}),
                                                encoding="utf-8")
            intel = c._stub_intel_list(vendors)
            records = c.order_vendor_records(intel)
            readme = root / "README.md"
            readme.write_text(c.render_guide_block(records) + "\n" +
                              c.render_intel_section(intel, 0, records), encoding="utf-8")
            def adopt(*args):
                self.assertEqual([v["id"] for v in args[2]], ["demo_a"])
                profiles["demo_a"]["free_quota"] = "Verified quota"
                return {"demo_a"}

            argv = ["--review-apply", "--only", "demo_a", "--no-news", "--no-browser"]
            with mock.patch.object(c, "_repo_root", return_value=root), \
                    mock.patch.object(c, "apply_review_packets", side_effect=adopt):
                self.assertEqual(c.main(argv), 0)
            text = readme.read_text(encoding="utf-8")
            self.assertIn("Verified quota", text)
            self.assertIn("Unchanged quota", text)
            self.assertNotIn("Old quota", text)
            # Fact transaction may already be recovered; no pending patch must not leave
            # the published README stale after a crash between state and view refresh.
            profiles["demo_a"]["free_quota"] = "Recovered quota"
            with mock.patch.object(c, "_repo_root", return_value=root), \
                    mock.patch.object(c, "apply_review_packets", return_value=set()):
                self.assertEqual(c.main(argv), 0)
            self.assertIn("Recovered quota", readme.read_text(encoding="utf-8"))
