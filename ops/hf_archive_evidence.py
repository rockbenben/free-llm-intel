"""Read-only evidence for duplicate, empty Hugging Face responsive entity headings.

The public BlogPage serves these entity lists twice (xl:hidden mobile copy and
max-xl:hidden desktop sidebar). Keep the first copy, recommendations, model
links and discussions: this only previews deleting a repeated *empty* suffix.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

HEADING = re.compile(rb"## (?:Models|Datasets|Spaces) mentioned in this article [1-9][0-9]*")
FENCE = re.compile(rb" {0,3}(`{3,}|~{3,})(.*)")


def preview(raw: bytes) -> tuple[bytes, list[int]]:
    lines = raw.splitlines(keepends=True)
    if not lines or lines[0].strip() != b"---":
        return raw, []
    start = next((i + 1 for i in range(1, len(lines)) if lines[i].strip() == b"---"), None)
    if start is None:
        return raw, []
    fenced = None
    visible = []
    for i in range(start, len(lines)):
        line = lines[i].rstrip(b"\r\n")
        m = FENCE.fullmatch(line)
        if fenced is not None:
            if m and m[1][0] == fenced[0] and len(m[1]) >= len(fenced) and not m[2].strip():
                fenced = None
                visible.append((i, None))
        elif m:
            fenced = m[1]
            visible.append((i, None))
        elif line.strip():
            visible.append((i, line))
    if fenced is not None:
        return raw, []
    pos = len(visible)
    while pos and visible[pos - 1][1] and HEADING.fullmatch(visible[pos - 1][1]):
        pos -= 1
    suffix = visible[pos:]
    earlier = {line for _, line in visible[:pos]}
    if not suffix or not all(line in earlier for _, line in suffix):
        return raw, []
    # Delete only candidate heading lines. Even newline/encoding stays in the preview.
    remove = {i for i, _ in suffix}
    return b"".join(line for i, line in enumerate(lines) if i not in remove), [i + 1 for i, _ in suffix]


def self_test():
    h = b"## Models mentioned in this article 2"
    f = b"---\nurl: https://huggingface.co/blog/example\n---\n"
    first = f + h + b"\n\n[Model](https://huggingface.co/a/b)\n\n### Community\n\nRetained comment.\n\n"
    raw = first + h + b"\n"
    assert preview(raw) == (first, [12])
    assert preview(raw + b"\nReal discussion beyond this heading.\n") == (raw + b"\nReal discussion beyond this heading.\n", [])
    assert preview(first + h.replace(b"2", b"3") + b"\n")[1] == []
    assert preview(first + b"```md\n" + h + b"\n```\n")[1] == []
    lonely = f + b"Article text.\n" + h + b"\n"
    assert preview(lonely) == (lonely, [])
    assert preview(raw.replace(b"\n", b"\r\n"))[0] == first.replace(b"\n", b"\r\n")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args.add_argument("--limit", type=int, default=10, help="Max evidence rows; 0 means all.")
    args.add_argument("--self-test", action="store_true")
    ns = args.parse_args()
    if ns.self_test:
        self_test()
        print("HF evidence checks passed")
        return
    rows = []
    files = sorted((ns.root / "docs/articles/huggingface").glob("*.en.md"))
    for path in files:
        raw = path.read_bytes()
        candidate, lines = preview(raw)
        if lines:
            rows.append({
                "path": path.relative_to(ns.root).as_posix(),
                "lines": lines,
                "sha256_before": hashlib.sha256(raw).hexdigest(),
                "sha256_preview": hashlib.sha256(candidate).hexdigest(),
            })
    print(json.dumps({"files": len(files), "candidates": len(rows),
                      "examples": rows[:ns.limit] if ns.limit else rows}, indent=2))


if __name__ == "__main__":
    main()
