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
BLOCKED_REASONS = {"source-identity", "missing-material", "scope"}


def valid_decision(item: dict) -> bool:
    """Reviewed/excluded/blocked are explicit decisions, never inferred from HTTP status."""
    evidence = urlsplit(item.get("evidence", ""))
    status = item.get("status")
    reason = item.get("reason", "")
    return (bool(item.get("note", "").strip())
            and evidence.scheme == "https" and bool(evidence.netloc)
            and bool(re.fullmatch(r"[0-9a-f]{64}", item.get("revision", "")))
            and ((status == "reviewed" and not reason)
                 or (status == "blocked" and reason in BLOCKED_REASONS)
                 or (status == "excluded" and reason == "non-article")))


def fingerprint(*files: Path) -> str:
    """Tie the decision to both texts, metadata and English-snapshot presence."""
    return fingerprint_bytes(*(path.read_bytes() if path.is_file() else None for path in files))


def fingerprint_bytes(*files: bytes | None) -> str:
    """Same evidence fingerprint for disk contents and immutable Git blobs."""
    digest = hashlib.sha256()
    for data in files:
        if data is not None:
            data = data.replace(b"\r\n", b"\n")
            digest.update(b"file" + len(data).to_bytes(8, "big") + data)
        else:
            digest.update(b"missing")
    return digest.hexdigest()


def _looks_like_duplicated_chinese(path: Path, body: str) -> bool:
    if not path.is_file() or not body:
        return False
    prose = fulltext._qc_without_code(body)
    cjk = len(re.findall(r"[\u3400-\u9fff]", prose))
    if cjk < 30 or cjk * 4 < sum(ch.isalpha() for ch in prose):
        return False
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---\n"):
        return False
    fm, original = fulltext.parse_body_doc(raw, path)
    return fm.get("lang") == "en" and original == body


def build_queue(root: Path, decisions: dict, *, vendor: str = "", include_native: bool = False) -> list[dict]:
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
        if native and not conflict and not old and not include_native:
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
        elif _looks_like_duplicated_chinese(en, body):
            marks.append("duplicated-chinese-snapshot")
        if missing:
            marks.append("missing-zh")
        elif not body.strip():
            marks.append("empty")
        elif re.search(r"!\[[^]\n]*\]\(\)", fulltext._qc_without_code(body)):
            marks.append("missing-image-url")
        rows.append(dict(path=path, source=source, reference=en.relative_to(root).as_posix() if en.is_file() else "",
                         revision=rev, status=status, signals=marks,
                         reason=(old or {}).get("reason", "") if status in {"blocked", "excluded"} else "",
                         evidence=(old or {}).get("evidence", ""),
                         note=(old or {}).get("note", "")))
    return sorted(rows, key=lambda r: (not bool(r["signals"]), r["path"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--vendor", default="")
    ap.add_argument("--limit", type=int, default=25, help="0 prints the entire selected queue")
    selection = ap.add_mutually_exclusive_group()
    selection.add_argument("--all", action="store_true", help="show every status including excluded rows")
    selection.add_argument("--blocked", action="store_true", help="show only unresolved held rows, with evidence-gap reasons")
    ap.add_argument("--include-native", action="store_true", help="queue correctly marked Chinese originals for media and layout review too")
    ap.add_argument("--json", action="store_true", help="print structured data rather than text")
    args = ap.parse_args(argv)
    if args.limit < 0:
        ap.error("--limit cannot be negative")
    root = Path(__file__).resolve().parents[1]
    state = root / STATE
    decisions = json.loads(state.read_text(encoding="utf-8")) if state.is_file() else {}
    for path, item in decisions.items():
        if not valid_decision(item):
            ap.error(f"incomplete review record: {path}")
    rows = build_queue(root, decisions, vendor=args.vendor, include_native=args.include_native)
    counts = dict(Counter(row["status"] for row in rows))
    blocked_reasons = dict(Counter(row["reason"] for row in rows if row["status"] == "blocked"))
    selected = [row for row in rows if args.all or row["status"] in (
        ("blocked",) if args.blocked else ("pending", "stale"))]
    if args.blocked:
        selected.sort(key=lambda row: (row["reason"] == "scope", row["reason"] != "missing-material", row["path"]))
    if args.limit:
        selected = selected[:args.limit]
    if args.json:
        print(json.dumps({"counts": counts, "blocked_reasons": blocked_reasons, "articles": selected}, ensure_ascii=False, indent=2))
    else:
        print(" | ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "No review candidates.")
        if blocked_reasons:
            print("Blocked: " + " | ".join(f"{k}={v}" for k, v in sorted(blocked_reasons.items())))
        for row in selected:
            marks = ", ".join(filter(None, [row["reason"], *row["signals"]]))
            print(f"{row['status']} {row['path']} {row['source']}" + (f" [{marks}]" if marks else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
