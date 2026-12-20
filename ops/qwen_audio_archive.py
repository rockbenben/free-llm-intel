"""Evidence-only recovery of Qwen audio tables from captured official HTML.

No network calls and no writes. Only a unique, in-order, cell-by-cell match can
supply a replacement to the caller. Playwright capture and media probes are
separate inputs, so a stale snapshot or failed URL cannot overwrite an article.
"""
from __future__ import annotations

import re
from urllib.parse import quote

import fulltext


_LINK = re.compile(r"\[试听\]\((https://[^)\s]+)\)")
_TIME = re.compile(r"\d{2,}:[0-5]\d")


def _cells(line: str) -> list[str]:
    cells = [c.strip() for c in line.strip().removeprefix("|").removesuffix("|").split(" | ")]
    while cells and not cells[-1]:
        cells.pop()
    return cells


def _matches(archive: str, present: str, rows: list[list]) -> bool:
    previous, current = archive.splitlines(), present.splitlines()
    if previous[:2] != current[:2] or len(previous) != len(current):
        return False
    if len(rows) != len(previous) - 1:
        return False
    for actual, original, source in zip(previous[2:], current[2:], rows[1:], strict=True):
        old_cells, source_cells = _cells(actual), _cells(original)
        if len(old_cells) != len(source_cells):
            return False
        for index, (old, latest) in enumerate(zip(old_cells, source_cells, strict=True)):
            if old == latest:
                continue
            if (index >= len(source) or not _LINK.search(fulltext._inline(
                    source[index], inline_render=fulltext._qwen_table_audio))
                    or not _TIME.fullmatch(old) or not _TIME.fullmatch(latest)):
                return False
    return True


def recover_tables(body: str, html_tables: list[str], verified_urls: set[str]) -> tuple[str, int]:
    """Return an evidence-backed edit and link count, or raise before altering any table."""
    if not html_tables:
        raise ValueError("no official audio table")
    blocks = body.split("\n\n")
    fences = {i for r in fulltext._fence_ranges(body.splitlines()) for i in r}
    archive = []
    line = 0
    for i, block in enumerate(blocks):
        if block.startswith("|") and line not in fences:
            archive.append((i, block))
        line += block.count("\n") + 2

    end = -1
    count = 0
    for raw in html_tables:
        tree = fulltext._TreeBuilder()
        tree.feed(raw)
        table, = (n for n in tree.root.children if isinstance(n, fulltext._Node) and n.tag == "table")
        plain = fulltext._table_to_md(table)
        replacement = fulltext._table_to_md(table, inline_render=fulltext._qwen_table_audio)
        links = _LINK.findall(replacement)
        widgets = [n for n in fulltext._iter_nodes(table) if n.tag == "audio" and not n.skip]
        sources = {quote(n.attrs.get("src", ""), safe=":/?#%&=+;,@!$~*'-_") for n in widgets}
        if not links or set(links) != sources or not sources <= verified_urls:
            raise ValueError("missing or unverified official audio")
        rows = [[c for c in row.children if isinstance(c, fulltext._Node)
                 and c.tag in {"th", "td"} and not c.skip]
                for row in fulltext._iter_nodes(table) if row.tag == "tr"]
        rows = [row for row in rows if row]
        matches = [(i, text) for i, text in archive if i > end and _matches(text, plain, rows)]
        if len(matches) != 1:
            raise ValueError("archive table does not uniquely match the official rows")
        end = matches[0][0]
        blocks[end] = replacement
        count += len(links)
    return "\n\n".join(blocks), count
