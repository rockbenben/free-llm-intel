"""Offline editorial classification review. Rules propose; Agent verifies new/changed articles.

python -m ops.news_kind_review --base <pre-crawl SHA> [--limit 0]
Record only explicitly reviewed decisions in ops/news-kinds.json. Neither listing nor
rendering marks a candidate reviewed. Decisions become stale when source bodies change.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path

from ops.article_review import fingerprint
import fulltext

STATE = Path("ops/news-kinds.json")
KINDS = {"news", "service", "company"}


def body_paths(root: Path, vendor: str, source: str) -> tuple[Path, Path]:
    base = root / "docs" / "articles" / vendor / fulltext.url_hash(source)
    return base.with_suffix(".md"), base.with_suffix(".en.md")


def revision(root: Path, vendor: str, source: str) -> str:
    return fingerprint(*body_paths(root, vendor, source))


def valid_decision(key: str, item: dict) -> bool:
    vendor, sep, source = key.partition("\t")
    return bool(sep and re.fullmatch(r"[a-zA-Z0-9_-]+", vendor)
                and source.startswith("https://") and item.get("evidence") == source
                and isinstance(item.get("kind"), str) and item["kind"] in KINDS and isinstance(item.get("note"), str) and item["note"].strip()
                and isinstance(item.get("revision"), str) and re.fullmatch(r"[0-9a-f]{64}", item["revision"]))


@lru_cache(maxsize=8)
def _load(path: Path, mtime_ns: int, size: int) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or any(not isinstance(item, dict) or not valid_decision(key, item)
                                         for key, item in data.items()):
        raise ValueError(f"Invalid editorial classification ledger: {path}")
    return data


def load_decisions(root: Path) -> dict:
    path = root / STATE
    try:
        stat = path.stat()
    except FileNotFoundError:
        return {}
    return _load(path.resolve(), stat.st_mtime_ns, stat.st_size)


def reviewed_kind(root: Path, vendor: str, source: str) -> str | None:
    item = load_decisions(root).get(vendor + "\t" + source)
    if item and item["revision"] == revision(root, vendor, source):
        return item["kind"]
    return None


def queue(root: Path, base_rows: list, rows: list, changed_files: set[str]) -> list[dict]:
    """Return actual new or changed identities and stale decisions, not date guesses."""
    from crawler_llm_intel import article_news_kind
    old = {(r[2], r[1]): r for r in base_rows}
    decisions = load_decisions(root)
    result = []
    for r in rows:
        title, source, vendor, day, original = r[:5]
        prior = old.get((vendor, source))
        paths = [p.relative_to(root).as_posix() for p in body_paths(root, vendor, source)]
        item = decisions.get(vendor + "\t" + source)
        if prior is not None and r[:5] == prior[:5] and not any(p in changed_files for p in paths) and not item:
            continue
        rev = revision(root, vendor, source)
        if item and item["revision"] == rev:
            continue
        result.append(dict(vendor=vendor, url=source, title=title, original_title=original, date=day,
                           paths=paths, proposed_kind=article_news_kind(root, vendor, source, title, original),
                           revision=rev, status="stale" if item else "pending"))
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True, help="verified pre-crawl commit SHA")
    ap.add_argument("--limit", type=int, default=0, help="0 shows all candidates")
    args = ap.parse_args()
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", args.base) or args.limit < 0:
        ap.error("Provide a commit SHA and nonnegative limit")
    root = Path(__file__).resolve().parents[1]
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root).decode("utf-8")
    old = json.loads(git("show", args.base + ":docs/feeds/articles.json"))["articles"]
    rows = json.loads((root / "docs/feeds/articles.json").read_text(encoding="utf-8"))["articles"]
    changed = set(git("diff", "--name-only", args.base, "--", "docs/articles").splitlines())
    changed.update(git("ls-files", "--others", "--exclude-standard", "--", "docs/articles").splitlines())
    result = queue(root, old, rows, changed)
    print(json.dumps({"count": len(result), "articles": result[:args.limit] if args.limit else result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
