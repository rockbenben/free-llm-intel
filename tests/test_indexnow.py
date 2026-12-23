"""Regression coverage for post-deployment IndexNow notifications (no network)."""
import io
import json
import tempfile
import zipfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from ops import indexnow as idx


def sitemap(*urls):
    return ("<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>"
            + "".join(f"<url><loc>{url}</loc></url>" for url in urls)
            + "</urlset>").encode()


def proof_sitemap():
    return b"<!-- content-sha256: " + b"a" * 64 + b" -->\n" + sitemap(idx.SITE + "/")


def event(state="success", ref="main", environment="github-pages"):
    return {"deployment": {"id": 30, "sha": "a" * 40, "ref": ref,
                           "environment": environment},
            "deployment_status": {"state": state, "created_at": "2026-12-22T22:50:08Z"}}


class TestIndexNow(unittest.TestCase):
    def test_sitemap_only_canonical_directory_routes(self):
        root = idx.SITE + "/"
        vendor = root + "vendors/openai/"
        weekly = root + "digests/weekly/2026-W51/"
        raw = sitemap(
            root, vendor, weekly, root + "articles/openai/",
            root + "read.html", root + "read/", root + "index.html",
            root + "vendors/openai/?lang=en", root + "vendors/openai/#x",
            root + "%2e%2e/", "https://example.com/vendors/openai/",
            "http://" + idx.HOST + "/",
        )
        self.assertEqual(idx.sitemap_pages(raw), {
            root: "docs/index.html",
            vendor: "docs/vendors/openai/index.html",
            weekly: "docs/digests/weekly/2026-W51/index.html",
        })

    def test_delta_tracks_added_deleted_modified_but_not_sitemap_metadata(self):
        root = idx.SITE + "/"
        old = idx.sitemap_pages(sitemap(root, root + "vendors/a/", root + "vendors/b/"))
        new = idx.sitemap_pages(sitemap(root, root + "vendors/a/", root + "vendors/c/"))
        changed = {"docs/vendors/a/index.html", "docs/sitemap.xml", "docs/read.html",
                   "docs/articles/a/a.md"}
        self.assertEqual(idx.changed_urls(old, new, changed),
                         [root + "vendors/a/", root + "vendors/b/", root + "vendors/c/"])
        self.assertEqual(idx.changed_urls(new, new, {"docs/sitemap.xml"}), [])

    def test_home_dynamic_data_counts_as_change_without_html_rebuild(self):
        root = idx.SITE + "/"
        pages = idx.sitemap_pages(sitemap(root, root + "vendors/a/"))
        self.assertEqual(idx.changed_urls(pages, pages, {"docs/feeds/articles.json"}), [root])
        self.assertEqual(idx.changed_urls(pages, pages, {"docs/articles/a/a.md",
                                                        "docs/feeds/bodies.json"}), [])

    def test_previous_successful_deployment_ignores_unsuccessful_and_inactive_latest_status(self):
        def deployment(n, date, sha, ref="main"):
            return {"id": n, "environment": "github-pages", "created_at": date,
                    "sha": sha * 40, "ref": ref}

        get = Mock(side_effect=[
            [deployment(31, "2026-12-22T22:51:00Z", "f"),
             deployment(30, "2026-12-22T22:49:44Z", "a"),
             deployment(29, "2026-12-22T22:40:00Z", "b"),
             deployment(28, "2026-12-22T22:35:00Z", "c", ref="preview"),
             deployment(27, "2026-12-22T22:32:03Z", "d")],
            [{"state": "failure", "created_at": "2026-12-22T22:42:00Z"}],
            [{"state": "inactive", "created_at": "2026-12-22T22:50:10Z"},
             {"state": "success", "created_at": "2026-12-22T22:32:53Z"}],
        ])
        self.assertEqual(idx.previous_deployment(event(), get), "d" * 40)
        self.assertEqual(get.call_count, 3)

    def test_only_successful_main_pages_deploy_and_configured_key_can_proceed(self):
        for ev, key in [(event(state="failure"), "Key12345"),
                        (event(ref="preview"), "Key12345"),
                        (event(environment="other"), "Key12345"),
                        (event(), "")]:
            with (patch.object(idx, "previous_deployment") as previous,
                  patch.object(idx, "notify") as notify):
                self.assertEqual(idx.run_deployment(ev, key), 0)
                previous.assert_not_called()
                notify.assert_not_called()

    def test_no_baseline_is_not_full_site_submission(self):
        with (patch.object(idx, "previous_deployment", return_value=None),
              patch.object(idx, "ensure_commit") as fetch,
              patch.object(idx, "notify") as notify):
            self.assertEqual(idx.run_deployment(event(), "Key12345"), 0)
            fetch.assert_not_called()
            notify.assert_not_called()

    def test_no_changes_does_not_verify_key_or_notify(self):
        with (patch.object(idx, "previous_deployment", return_value="b" * 40),
              patch.object(idx, "ensure_commit"),
              patch.object(idx, "changes_between", return_value=[]),
              patch.object(idx, "verify_key") as verify,
              patch.object(idx, "notify") as notify):
            self.assertEqual(idx.run_deployment(event(), "Key12345"), 0)
            verify.assert_not_called()
            notify.assert_not_called()

    def test_public_key_file_failure_blocks_submission(self):
        with (patch.object(idx, "previous_deployment", return_value="b" * 40),
              patch.object(idx, "ensure_commit"),
              patch.object(idx, "changes_between", return_value=[idx.SITE + "/"]),
              patch.object(idx, "git", return_value=proof_sitemap()),
              patch.object(idx, "wait_for_live_sitemap"),
              patch.object(idx, "verify_key", side_effect=ValueError("wrong key")),
              patch.object(idx, "notify") as notify):
            with self.assertRaises(ValueError):
                idx.run_deployment(event(), "Key12345")
            notify.assert_not_called()

    def test_key_file_and_post_use_correct_endpoint_and_payload(self):
        key = "Key12345"
        location = f"{idx.SITE}/{key}.txt"
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.geturl.return_value = location
        response.status = 200
        response.read.return_value = (key + "\n").encode("utf-8")
        with patch.object(idx.urllib.request, "urlopen", return_value=response) as open_url:
            self.assertEqual(idx.verify_key(key), location)
            open_url.assert_called_once_with(location, timeout=30)
            urls = [idx.SITE + "/vendors/openai/"]
            response.status = 202
            idx.notify(urls, key, location)
            req = open_url.call_args.args[0]
            self.assertEqual(req.full_url, idx.ENDPOINT)
            self.assertEqual(req.get_method(), "POST")
            self.assertEqual(json.loads(req.data),
                             {"host": idx.HOST, "key": key,
                              "keyLocation": location, "urlList": urls})

    def test_manual_retry_requires_successful_main_pages_deployment_for_exact_sha(self):
        target = "a" * 40
        actual = event()
        dep = actual["deployment"]
        get = Mock(side_effect=[
            [{**dep, "sha": "b" * 40}, {**dep, "ref": "preview"}, dep],
            [{"state": "inactive"}, actual["deployment_status"]],
        ])
        self.assertEqual(idx.successful_deployment(target, get), actual)
        self.assertEqual(idx.successful_deployment(target, Mock(return_value=[])), None)

    def test_live_sitemap_waits_for_exact_deployed_proof_and_normalizes_lf(self):
        expected = proof_sitemap()
        with (patch.object(idx, "fetch_live_sitemap",
                           side_effect=[expected.replace(b"a" * 64, b"b" * 64),
                                        expected.replace(b"\n", b"\r\n")]) as fetch,
              patch.object(idx.time, "sleep") as sleep):
            idx.wait_for_live_sitemap(expected)
            self.assertEqual(fetch.call_count, 2)
            sleep.assert_called_once_with(20)

    def test_live_sitemap_without_proof_is_rejected_before_network(self):
        with patch.object(idx, "fetch_live_sitemap") as fetch:
            with self.assertRaisesRegex(ValueError, "no content-sha256 proof"):
                idx.wait_for_live_sitemap(sitemap(idx.SITE + "/"))
            fetch.assert_not_called()

    def test_stale_sitemap_never_reaches_key_or_indexnow(self):
        with (patch.object(idx, "previous_deployment", return_value="b" * 40),
              patch.object(idx, "ensure_commit"),
              patch.object(idx, "changes_between", return_value=[idx.SITE + "/"]),
              patch.object(idx, "git", return_value=proof_sitemap()),
              patch.object(idx, "fetch_live_sitemap", return_value=b"stale") as fetch,
              patch.object(idx.time, "sleep") as sleep,
              patch.object(idx, "verify_key") as verify,
              patch.object(idx, "notify") as notify):
            with self.assertRaisesRegex(RuntimeError, "no URLs submitted"):
                idx.run_deployment(event(), "Key12345")
            self.assertEqual(fetch.call_count, 6)
            self.assertEqual(sleep.call_count, 5)
            verify.assert_not_called()
            notify.assert_not_called()

    def test_matching_sitemap_checked_before_key_and_notification(self):
        expected = proof_sitemap()
        key = "Key12345"
        location = f"{idx.SITE}/{key}.txt"
        trace = Mock()
        with (patch.object(idx, "previous_deployment", return_value="b" * 40),
              patch.object(idx, "ensure_commit"),
              patch.object(idx, "changes_between", return_value=[idx.SITE + "/"]),
              patch.object(idx, "git", return_value=expected),
              patch.object(idx, "wait_for_live_sitemap", trace.wait),
              patch.object(idx, "verify_key", trace.verify),
              patch.object(idx, "notify", trace.notify)):
            trace.verify.return_value = location
            self.assertEqual(idx.run_deployment(event(), key), 0)
            self.assertEqual([m[0] for m in trace.mock_calls], ["wait", "verify", "notify"])
            trace.wait.assert_called_once_with(expected)
            trace.notify.assert_called_once_with([idx.SITE + "/"], key, location)

    def test_sitemap_redirect_outside_https_origin_rejected_before_following(self):
        handler = idx.SitemapRedirectHandler()
        for url in ("https://example.com/sitemap.xml", "http://" + idx.HOST + "/sitemap.xml"):
            with self.assertRaisesRegex(ValueError, "outside its HTTPS origin"):
                handler.redirect_request(Mock(), Mock(), 302, "redirect", {}, url)

    def test_latest_checkpoint_ignores_failed_runs_and_other_workflows(self):
        def artifact(n, run_id, date, expired=False):
            return {"id": n, "workflow_run": {"id": run_id}, "created_at": date,
                    "name": idx.CHECKPOINT_ARTIFACT, "expired": expired}
        good = {"sha": "b" * 40, "deployment_id": 20}
        get = Mock(side_effect=[
            {"workflow_id": 123},
            {"artifacts": [
                artifact(1, 20, "2026-12-22T01:00:00Z"),
                artifact(4, 40, "2026-12-22T04:00:00Z"),
                artifact(3, 30, "2026-12-22T03:00:00Z"),
                artifact(5, 50, "2026-12-22T05:00:00Z", expired=True),
                artifact(6, 60, "2026-12-22T06:00:00Z")]},
            {"workflow_id": 123, "status": "completed", "conclusion": "failure"},
            {"workflow_id": 999, "status": "completed", "conclusion": "success"},
            {"workflow_id": 123, "status": "completed", "conclusion": "success"},
        ])
        download = Mock(return_value=good)
        self.assertEqual(idx.latest_checkpoint(60, get, download), good)
        download.assert_called_once_with(1)

    def test_checkpoint_covers_skipped_intermediate_deployment_and_zero_delta(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.dict(idx.os.environ, {"GITHUB_RUN_ID": "100"}),
              patch.object(idx, "latest_checkpoint",
                           return_value={"sha": "b" * 40, "deployment_id": 20}),
              patch.object(idx, "previous_deployment") as fallback,
              patch.object(idx, "newer_successful_deployment", return_value=False),
              patch.object(idx, "ensure_commit"),
              patch.object(idx, "changes_between", return_value=[]) as delta,
              patch.object(idx, "git", return_value=proof_sitemap()),
              patch.object(idx, "wait_for_live_sitemap") as wait,
              patch.object(idx, "notify") as notify):
            output = Path(tmp) / idx.CHECKPOINT_FILENAME
            self.assertEqual(idx.run_deployment(event(), "Key12345", output), 0)
            delta.assert_called_once_with("b" * 40, "a" * 40)
            fallback.assert_not_called()
            wait.assert_called_once_with(proof_sitemap())
            notify.assert_not_called()
            self.assertEqual(json.loads(output.read_text("utf-8")),
                             {"sha": "a" * 40, "deployment_id": 30})

    def test_checkpoint_not_written_when_submission_fails(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.dict(idx.os.environ, {"GITHUB_RUN_ID": "100"}),
              patch.object(idx, "latest_checkpoint", return_value=None),
              patch.object(idx, "previous_deployment", return_value="b" * 40),
              patch.object(idx, "newer_successful_deployment", return_value=False),
              patch.object(idx, "ensure_commit"),
              patch.object(idx, "changes_between", return_value=[idx.SITE + "/"]) as delta,
              patch.object(idx, "git", return_value=proof_sitemap()),
              patch.object(idx, "wait_for_live_sitemap"),
              patch.object(idx, "verify_key", return_value="key location"),
              patch.object(idx, "notify", side_effect=RuntimeError("POST failed")) as notify):
            output = Path(tmp) / idx.CHECKPOINT_FILENAME
            with self.assertRaisesRegex(RuntimeError, "POST failed"):
                idx.run_deployment(event(), "Key12345", output)
            delta.assert_called_once_with("b" * 40, "a" * 40)
            notify.assert_called_once()
            self.assertFalse(output.exists())

    def test_stale_target_after_wait_never_advances_checkpoint(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.dict(idx.os.environ, {"GITHUB_RUN_ID": "100"}),
              patch.object(idx, "latest_checkpoint", return_value=None),
              patch.object(idx, "previous_deployment", return_value="b" * 40),
              patch.object(idx, "newer_successful_deployment", side_effect=[False, True]),
              patch.object(idx, "ensure_commit"),
              patch.object(idx, "changes_between", return_value=[idx.SITE + "/"]),
              patch.object(idx, "git", return_value=proof_sitemap()),
              patch.object(idx, "wait_for_live_sitemap"),
              patch.object(idx, "verify_key") as verify,
              patch.object(idx, "notify") as notify):
            output = Path(tmp) / idx.CHECKPOINT_FILENAME
            self.assertEqual(idx.run_deployment(event(), "Key12345", output), 0)
            self.assertFalse(output.exists())
            verify.assert_not_called()
            notify.assert_not_called()

    def test_successful_post_advances_checkpoint(self):
        with (tempfile.TemporaryDirectory() as tmp,
              patch.dict(idx.os.environ, {"GITHUB_RUN_ID": "100"}),
              patch.object(idx, "latest_checkpoint",
                           return_value={"sha": "b" * 40, "deployment_id": 20}),
              patch.object(idx, "newer_successful_deployment", return_value=False),
              patch.object(idx, "ensure_commit"),
              patch.object(idx, "changes_between", return_value=[idx.SITE + "/"]),
              patch.object(idx, "git", return_value=proof_sitemap()),
              patch.object(idx, "wait_for_live_sitemap"),
              patch.object(idx, "verify_key", return_value="key location"),
              patch.object(idx, "notify")):
            output = Path(tmp) / idx.CHECKPOINT_FILENAME
            self.assertEqual(idx.run_deployment(event(), "Key12345", output), 0)
            self.assertEqual(json.loads(output.read_text("utf-8")),
                             {"sha": "a" * 40, "deployment_id": 30})

    def test_checkpoint_download_uses_small_archive_and_no_external_token(self):
        expected = {"sha": "b" * 40, "deployment_id": 20}
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, mode="w") as zf:
            zf.writestr(idx.CHECKPOINT_FILENAME, json.dumps(expected))
        handler = idx.ArtifactRedirectHandler()
        with patch.dict(idx.os.environ, {"GH_TOKEN": "SECRET", "GITHUB_REPOSITORY": "owner/repo"}):
            req = idx.api_request("actions/artifacts/1/zip")
            redirect = handler.redirect_request(req, Mock(), 302, "redirect", {},
                                                "https://artifact-storage.example/checkpoint.zip")
            self.assertIsNone(redirect.get_header("Authorization"))
            response = Mock()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            response.read.return_value = raw.getvalue()
            with patch.object(idx.urllib.request, "build_opener") as build:
                build.return_value.open.return_value = response
                self.assertEqual(idx.download_checkpoint(1), expected)

    def test_invalid_key_does_not_request_remote_file(self):
        with patch.object(idx.urllib.request, "urlopen") as open_url:
            with self.assertRaises(ValueError):
                idx.verify_key("../invalid")
            open_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
