"""Backfill only archived code text exactly matched to a Modular source HTML snapshot."""
from __future__ import annotations

import argparse
from pathlib import Path
import re

import fulltext


def restore(body: str, html: str) -> tuple[str, int, int]:
    tree = fulltext._TreeBuilder()
    tree.feed(html)
    nodes = [p for n in fulltext._iter_nodes(fulltext._find_main(tree.root))
             if not n.skip and (p := fulltext._modular_code_parts(n))]
    changed = 0
    for label, lang, raw in nodes:
        # Exact text tokens in source order, permitting old HTML whitespace
        # normalization only. Never replace existing fenced code or prose.
        contents = re.split(r"(\s+)", raw.strip())
        expr = "".join(r"\s+" if part.isspace() else re.escape(part) for part in contents)
        rule = re.compile(r"(?m)^" + re.escape(label) + r"[ \t]*\n[ \t]*\n[^\S\n]*"
                          + expr + r"[^\S\n]*(?=\n\n|\Z)")
        out = list(rule.finditer(body))
        if len(out) != 1:
            continue
        match = out[0]
        lines = body.splitlines()
        fenced, _ = fulltext._fence_mask(lines)
        a, z = body.count("\n", 0, match.start()), body.count("\n", 0, match.end())
        if any(i in fenced for i in range(a, z + 1)):
            continue
        replacement = fulltext._fenced_code(raw.replace("\u00a0", " "), lang)
        body = body[:match.start()] + replacement + body[match.end():]
        changed += 1
    return body, changed, len(nodes)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("html", type=Path, help="official saved HTML (not a URL)")
    ap.add_argument("archive", type=Path, help="article Markdown")
    args = ap.parse_args(argv)
    fm, body = fulltext.read_body_doc(args.archive)
    u = fulltext.urlsplit(fm.get("url", ""))
    if u.hostname not in {"www.modular.com", "modular.com"} or not u.path.startswith("/blog/"):
        ap.error("expected a Modular article archive")
    new, n, total = restore(body, args.html.read_text(encoding="utf-8"))
    print(f"{n}/{total} widgets matched in {args.archive.name}; no writes.")
    if n:
        print(new)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
