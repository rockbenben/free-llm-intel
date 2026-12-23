"""Notify IndexNow of changed canonical pages after a successful Pages deployment."""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

HOST = "free-llm-intel.aishort.top"
SITE = f"https://{HOST}"
ENDPOINT = "https://api.indexnow.org/indexnow"
SITEMAP = "docs/sitemap.xml"
LIVE_SITEMAP = f"{SITE}/sitemap.xml"
CHECKPOINT_ARTIFACT = "indexnow-checkpoint"
CHECKPOINT_FILENAME = "indexnow-checkpoint.json"
NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
# The home route loads these JSON data sources without altering index.html.
HOME_DATA = {
    "docs/feeds/articles.json",
    "docs/feeds/vendors.json",
    "docs/feeds/intel-changes.json",
    "docs/feeds/quotas.json",
}
SHA = re.compile(r"[0-9a-f]{40}")
KEY = re.compile(r"[A-Za-z0-9-]{8,128}")


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args])


def valid_sha(value: str) -> str:
    if not SHA.fullmatch(value):
        raise ValueError("Invalid deployment commit SHA")
    return value


def sitemap_pages(raw: bytes) -> dict[str, str]:
    """Sitemap lists canonical directory URLs; reject unrelated/non-indexable routes."""
    pages = {}
    root = ET.fromstring(raw)
    if root.tag != f"{{{NS['sm']}}}urlset":
        raise ValueError("Expected a sitemap urlset")
    for loc in root.findall("sm:url/sm:loc", NS):
        url = (loc.text or "").strip()
        parsed = urlsplit(url)
        # Explicitly exclude noindex readers/raw articles, even if mistakenly
        # added to the sitemap. Only same-host HTTPS directory pages qualify.
        if (parsed.scheme != "https" or parsed.netloc != HOST or parsed.query
                or parsed.fragment or not re.fullmatch(r"/(?:[A-Za-z0-9_-]+/)*", parsed.path)
                or parsed.path.startswith(("/articles/", "/read/"))):
            continue
        pages[url] = "docs" + parsed.path + "index.html"
    return pages


def changed_urls(old: dict[str, str], new: dict[str, str],
                 changed_paths: set[str]) -> list[str]:
    # Sitemap membership changes include newly indexable, deleted, redirected
    # or no-longer-indexable pages. Ignore mere lastmod edits in sitemap.xml.
    urls = old.keys() ^ new.keys()
    urls.update(url for url in old.keys() & new.keys()
                if old[url] in changed_paths or new[url] in changed_paths)
    if SITE + "/" in new and changed_paths & HOME_DATA:
        urls.add(SITE + "/")
    return sorted(urls)


def git_pages(commit: str) -> dict[str, str]:
    pages = sitemap_pages(git("show", f"{valid_sha(commit)}:{SITEMAP}"))
    paths = set(git("ls-tree", "-r", "--name-only", "-z", commit, "--", "docs")
                .decode("utf-8").split("\0"))
    return {url: path for url, path in pages.items() if path in paths}


def changes_between(base: str, head: str) -> list[str]:
    base, head = valid_sha(base), valid_sha(head)
    changed = set(git("diff", "--name-only", "--no-renames", "-z", base, head,
                      "--", "docs").decode("utf-8").split("\0"))
    return changed_urls(git_pages(base), git_pages(head), changed)


def api_request(path: str) -> urllib.request.Request:
    repo = os.environ["GITHUB_REPOSITORY"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Invalid GitHub repository")
    return urllib.request.Request(
        f"https://api.github.com/repos/{repo}/{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "free-llm-intel-indexnow",
        },
    )


def api_json(path: str):
    with urllib.request.urlopen(api_request(path), timeout=30) as response:
        return json.load(response)


class ArtifactRedirectHandler(urllib.request.HTTPRedirectHandler):
    """GitHub returns a short-lived signed storage URL; never forward GH_TOKEN."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Artifact download redirected outside HTTPS")
        redirect = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirect is not None and urlsplit(newurl).netloc != "api.github.com":
            redirect.remove_header("Authorization")
        return redirect


def download_checkpoint(artifact_id: int) -> dict:
    req = api_request(f"actions/artifacts/{int(artifact_id)}/zip")
    opener = urllib.request.build_opener(ArtifactRedirectHandler())
    with opener.open(req, timeout=30) as response:
        archive = response.read(65537)
    if len(archive) > 65536:
        raise ValueError("Unexpectedly large IndexNow checkpoint")
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        if zf.namelist() != [CHECKPOINT_FILENAME] or zf.getinfo(CHECKPOINT_FILENAME).file_size > 2048:
            raise ValueError("Invalid IndexNow checkpoint artifact")
        return json.loads(zf.read(CHECKPOINT_FILENAME))


def latest_checkpoint(run_id: int, get=api_json, download=download_checkpoint) -> dict | None:
    """Only artifacts from completed successful runs of this exact workflow qualify."""
    workflow_id = get(f"actions/runs/{run_id}")["workflow_id"]
    artifacts = get(f"actions/artifacts?name={CHECKPOINT_ARTIFACT}&per_page=100")["artifacts"]
    for artifact in sorted(artifacts, key=lambda a: (a["created_at"], a["id"]), reverse=True):
        previous_run_id = (artifact.get("workflow_run") or {}).get("id")
        if (artifact["name"] != CHECKPOINT_ARTIFACT or artifact["expired"]
                or not previous_run_id or previous_run_id == run_id):
            continue
        run = get(f"actions/runs/{int(previous_run_id)}")
        if (run["workflow_id"] != workflow_id or run["status"] != "completed"
                or run["conclusion"] != "success"):
            continue
        checkpoint = download(int(artifact["id"]))
        if (not isinstance(checkpoint, dict) or type(checkpoint.get("deployment_id")) is not int
                or checkpoint["deployment_id"] <= 0 or not isinstance(checkpoint.get("sha"), str)):
            raise ValueError("Invalid checkpoint from previous successful run")
        valid_sha(checkpoint["sha"])
        return checkpoint
    return None


def newer_successful_deployment(event: dict, get=api_json) -> bool:
    """Skip superseded events instead of waiting for an obsolete EdgeOne version."""
    current_id = event["deployment"]["id"]
    for dep in get("deployments?environment=github-pages&per_page=100"):
        if dep["id"] <= current_id or dep["environment"] != "github-pages" or dep["ref"] != "main":
            continue
        statuses = get(f"deployments/{int(dep['id'])}/statuses?per_page=100")
        if any(status["state"] == "success" for status in statuses):
            return True
    return False


def previous_deployment(event: dict, get=api_json) -> str | None:
    """Find a prior successful actual Pages deployment, not a commit parent.

    GitHub marks the earlier deployment inactive after a new success; retain
    its historical success status. Never use a failed/queued deployment.
    """
    current = event["deployment"]
    cutoff = event["deployment_status"]["created_at"]
    deployments = get("deployments?environment=github-pages&per_page=100")
    # The Pages deployment job is serialized. Select the most recent
    # successful older deployment. Limit history scans; no baseline => skip.
    for dep in deployments:
        if (dep["id"] == current["id"] or dep["environment"] != "github-pages"
                or dep["ref"] != "main" or dep["created_at"] > cutoff
                or dep["id"] > current["id"]):
            continue
        statuses = get(f"deployments/{int(dep['id'])}/statuses?per_page=100")
        if any(s["state"] == "success" and s["created_at"] < cutoff for s in statuses):
            return valid_sha(dep["sha"])
    return None


def successful_deployment(sha: str, get=api_json) -> dict | None:
    """Resolve manual retry target to an actual successful deployment."""
    sha = valid_sha(sha)
    for dep in get(f"deployments?environment=github-pages&sha={sha}&per_page=100"):
        if dep["environment"] != "github-pages" or dep["ref"] != "main" or dep["sha"] != sha:
            continue
        for status in get(f"deployments/{int(dep['id'])}/statuses?per_page=100"):
            if status["state"] == "success":
                return {"deployment": dep, "deployment_status": status}
    return None


def eligible(event: dict) -> bool:
    dep = event.get("deployment") or {}
    status = event.get("deployment_status") or {}
    return dep.get("environment") == "github-pages" and dep.get("ref") == "main" \
        and status.get("state") == "success"


def ensure_commit(commit: str) -> None:
    commit = valid_sha(commit)
    if subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        # Fetch only the exact prior published commit (public repository).
        subprocess.check_call(["git", "fetch", "--no-tags", "--depth=1", "origin", commit])


class SitemapRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Do not follow a sitemap redirect to any other origin."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlsplit(newurl)
        if parsed.scheme != "https" or parsed.netloc != HOST:
            raise ValueError("Live sitemap redirected outside its HTTPS origin")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def normalize_newlines(raw: bytes) -> bytes:
    return raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def fetch_live_sitemap(max_bytes: int) -> bytes:
    req = urllib.request.Request(LIVE_SITEMAP, headers={
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "User-Agent": "free-llm-intel-indexnow",
    })
    opener = urllib.request.build_opener(SitemapRedirectHandler())
    with opener.open(req, timeout=20) as response:
        final = urlsplit(response.geturl())
        if final.scheme != "https" or final.netloc != HOST or response.status != 200:
            raise ValueError("Live sitemap is not available on the expected HTTPS origin")
        return response.read(max_bytes)


def wait_for_live_sitemap(expected: bytes, attempts: int = 6, interval: int = 20) -> None:
    """GitHub Pages success is only a trigger; EdgeOne must serve this version."""
    expected = normalize_newlines(expected)
    if not re.search(rb"<!-- content-sha256: [0-9a-f]{64} -->", expected):
        raise ValueError("Deployed sitemap has no content-sha256 proof; no URLs submitted.")
    for attempt in range(1, attempts + 1):
        try:
            # Include room for CRLF on the origin; do not read unbounded data.
            if normalize_newlines(fetch_live_sitemap(len(expected) * 2 + 1)) == expected:
                print("Live sitemap matches the deployed commit.")
                return
            print(f"Live sitemap still differs from deployed commit ({attempt}/{attempts}).")
        except (OSError, ValueError) as exc:
            print(f"Live sitemap not verified ({attempt}/{attempts}): {type(exc).__name__}")
        if attempt < attempts:
            time.sleep(interval)
    raise RuntimeError("Live EdgeOne sitemap did not match the successful deployment; "
                       "no URLs submitted. Retry the job or use workflow_dispatch after deployment.")


def verify_key(key: str) -> str:
    if not KEY.fullmatch(key):
        raise ValueError("INDEXNOW_KEY must be 8-128 ASCII letters, digits or hyphens")
    location = f"{SITE}/{key}.txt"
    with urllib.request.urlopen(location, timeout=30) as response:
        if response.geturl() != location or response.status != 200:
            raise ValueError("IndexNow key file is not publicly accessible at the expected URL")
        if response.read(1024).decode("utf-8").strip() != key:
            raise ValueError("IndexNow key file does not contain the configured key")
    return location


def notify(urls: list[str], key: str, location: str) -> None:
    # Official limit: 10,000 URLs per POST. Submit only to the shared endpoint.
    for offset in range(0, len(urls), 10_000):
        batch = urls[offset:offset + 10_000]
        payload = json.dumps({"host": HOST, "key": key, "keyLocation": location,
                              "urlList": batch}).encode("utf-8")
        req = urllib.request.Request(ENDPOINT, data=payload,
                                     headers={"Content-Type": "application/json; charset=utf-8"},
                                     method="POST")
        with urllib.request.urlopen(req, timeout=30) as response:
            if response.status not in (200, 202):
                raise RuntimeError(f"IndexNow returned HTTP {response.status}")
            print(f"IndexNow accepted {len(batch)} URLs (HTTP {response.status}).")


def run_deployment(event: dict, key: str, checkpoint_path: Path | None = None) -> int:
    if not eligible(event):
        print("Not a successful main-branch GitHub Pages deployment; skipped.")
        return 0
    if not key:
        print("INDEXNOW_KEY is not configured; skipped.")
        return 0
    if not KEY.fullmatch(key):
        raise ValueError("Invalid INDEXNOW_KEY")
    head = valid_sha(event["deployment"]["sha"])
    deployment_id = event["deployment"]["id"]
    checkpoint = None
    if checkpoint_path is not None:
        checkpoint = latest_checkpoint(int(os.environ["GITHUB_RUN_ID"]))
        if checkpoint and checkpoint["deployment_id"] >= deployment_id:
            print("Deployment already checkpointed or superseded; skipped.")
            return 0
        if newer_successful_deployment(event):
            print("A newer GitHub Pages deployment has succeeded; outdated target skipped.")
            return 0
    base = checkpoint["sha"] if checkpoint else previous_deployment(event)
    if base is None:
        print("No previous successful deployment found; skipped rather than submitting every URL.")
        return 0
    ensure_commit(head)
    ensure_commit(base)
    urls = changes_between(base, head)
    print(f"Deployed delta: {base[:12]}..{head[:12]}; {len(urls)} changed canonical URLs.")
    # A zero-change deployed version is also a valid checkpoint, but only
    # after actual EdgeOne deployment is proven. Do not advance on a skip.
    if urls or checkpoint_path is not None:
        wait_for_live_sitemap(git("show", f"{head}:{SITEMAP}"))
    if checkpoint_path is not None and newer_successful_deployment(event):
        print("A newer GitHub Pages deployment succeeded while waiting; outdated target skipped.")
        return 0
    if urls:
        notify(urls, key, verify_key(key))
    if checkpoint_path is not None:
        checkpoint_path.write_text(json.dumps({"sha": head, "deployment_id": deployment_id}) + "\n",
                                   encoding="utf-8")
        print(f"Checkpoint ready for upload: {head[:12]}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-event", type=Path,
                        help="GitHub deployment_status payload")
    parser.add_argument("--deployment-sha", help="Manual retry of a verified deployed SHA")
    parser.add_argument("--checkpoint", type=Path, help="Successful submission checkpoint output")
    parser.add_argument("--base", help="Previous deployment SHA for offline dry-run")
    parser.add_argument("--head", help="Current deployment SHA for offline dry-run")
    args = parser.parse_args()
    if args.deployment_event and not (args.base or args.head or args.deployment_sha):
        event = json.loads(args.deployment_event.read_text(encoding="utf-8"))
        if args.checkpoint is None:
            parser.error("Deployment mode requires --checkpoint")
        return run_deployment(event, os.environ.get("INDEXNOW_KEY", ""), args.checkpoint)
    if args.deployment_sha and not (args.base or args.head or args.deployment_event):
        if args.checkpoint is None:
            parser.error("Deployment mode requires --checkpoint")
        key = os.environ.get("INDEXNOW_KEY", "")
        if not key:
            print("INDEXNOW_KEY is not configured; skipped.")
            return 0
        event = successful_deployment(args.deployment_sha)
        if event is None:
            raise RuntimeError("Target SHA has no verified successful main GitHub Pages deployment; no URLs submitted.")
        return run_deployment(event, key, args.checkpoint)
    if args.base and args.head and not (args.deployment_event or args.deployment_sha or args.checkpoint):
        print("\n".join(changes_between(args.base, args.head)))
        return 0
    parser.error("Use --deployment-event, --deployment-sha or both --base and --head")


if __name__ == "__main__":
    sys.exit(main())
