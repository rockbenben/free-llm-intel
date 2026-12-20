"""Offline, resumable queue for article-by-article editorial review.

Run from the repository with python -m ops.article_review.
A machine candidate is never marked reviewed by this command.
"""
from __future__ import annotations

from collections import Counter
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

import fulltext


STATE = Path("ops/article-reviews.json")


def fingerprint(*files: Path) -> str:
    """Tie the decision to both texts, metadata and English-snapshot presence."""
    digest = hashlib.sha256()
    for path in files:
        if path.is_file():
            data = path.read_bytes().replace(b"\r\n", b"\n")
            digest.update(b"file" + len(data).to_bytes(8, "big") + data)
        else:
            digest.update(b"missing")
    return digest.hexdigest()


def build_queue(root: Path, decisions: dict, *, vendor: str = "") -> list[dict]:
    entries = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    rows = []
    for key, entry in entries.items():
        group, _, source = key.partition(chr(9))
        path = entry.get("zh_path")
        if not path or (vendor and group != vendor) or entry.get("zh_status") != "translated":
            continue
        current = root / path
        missing = not current.is_file()
        fm, body = ({}, "") if missing else fulltext.read_body_doc(current)
        en = current.with_suffix(".en.md")
        old = decisions.get(path)
        native = entry.get("translator") == "native"
        conflict = native and fm.get("translator") != "native"
        if native and not conflict and not old:
            continue  # No bilingual review required for correctly marked official Chinese.
        rev = fingerprint(current, en)
        if old and old.get("revision") != rev:
            status = "stale"
        elif old:
            status = old["status"]
        else:
            status = "pending"
        marks = []
        if conflict:
            marks.append("provenance-conflict")
        if not native and not en.is_file():
            marks.append("no-reference")
        if missing:
            marks.append("missing-zh")
        elif not body.strip():
            marks.append("empty")
        elif re.search(r"!\[[^]\n]*\]\(\)", fulltext._qc_without_code(body)):
            marks.append("missing-image-url")
        rows.append(dict(path=path, source=source, reference=en.relative_to(root).as_posix() if en.is_file() else "",
                         revision=rev, status=status, signals=marks, evidence=(old or {}).get("evidence", ""),
                         note=(old or {}).get("note", "")))
    return sorted(rows, key=lambda r: (not bool(r["signals"]), r["path"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vendor", default="")
    ap.add_argument("--limit", type=int, default=25, help="0 prints the entire selected queue")
    ap.add_argument("--all", action="store_true", help="also show reviewed and blocked rows")
    ap.add_argument("--json", action="store_true", help="print structured data rather than text")
    args = ap.parse_args(argv)
    if args.limit < 0:
        ap.error("--limit cannot be negative")
    root = Path(__file__).resolve().parents[1]
    state = root / STATE
    decisions = json.loads(state.read_text(encoding="utf-8")) if state.is_file() else {}
    for path, item in decisions.items():
        evidence = urlsplit(item.get("evidence", ""))
        if (item.get("status") not in {"reviewed", "blocked"} or not item.get("note", "").strip()
                or evidence.scheme != "https" or not evidence.netloc
                or len(item.get("revision", "")) != 64):
            ap.error(f"incomplete review record: {path}")
    rows = build_queue(root, decisions, vendor=args.vendor)
    counts = dict(Counter(row["status"] for row in rows))
    selected = [row for row in rows if args.all or row["status"] in ("pending", "stale")]
    if args.limit:
        selected = selected[:args.limit]
    if args.json:
        print(json.dumps({"counts": counts, "articles": selected}, ensure_ascii=False, indent=2))
    else:
        print(" | ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "No review candidates.")
        for row in selected:
            marks = ", ".join(row["signals"])
            print(f"{row['status']} {row['path']} {row['source']}" + (f" [{marks}]" if marks else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
