"""Read-only proposals for compacting archived Cohere recommendation cards.

Official North 2 and Embed 5 pages place "Read this next" in a sibling
section outside <article>. Do not use headings, image hashes or English
footer presence alone to infer a Chinese article's footer.
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

_ARTICLE = r"https://cohere\.com/blog/(?!tag/)[a-zA-Z0-9][a-zA-Z0-9-]*/?"
_FINAL = re.compile(r"\[([^\[\]\n]+)\]\((" + _ARTICLE + r")\)$")
_IMAGE = re.compile(
    r"\[!\[[^\[\]\n]*\]\((https://(?:cdn\.sanity\.io|storage\.ghost\.io)/[^\s)]+)\)\]\(("
    + _ARTICLE + r")\)"
)
_TAG = re.compile(r"\[[^\[\]\n]+\]\(https://cohere\.com/blog/tag/[a-zA-Z0-9-]+/?\)")
_DATE_TIME = re.compile(
    r"\s*(?:(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},\s+\d{4}"
    r"|\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)\s*\d+\s*"
    r"(?:min read|分钟阅读|分钟读完|分钟读|分钟)$", re.IGNORECASE
)
_ZH_HEADINGS = frozenset(("延伸阅读", "接下来阅读", "接下来读这些", "继续阅读", "接着读这些",
                          "接下来阅读此内容", "相关阅读", "推荐阅读", "阅读下一篇", "阅读推荐",
                          "接下来读什么", "接下来读", "下一篇", "后续阅读"))


@dataclass(frozen=True)
class Proposal:
    body: str
    links: tuple[str, ...]
    thumbnails: int


def _card(line: str) -> tuple[str, str, bool] | None:
    if not line.startswith("- "):
        return None
    value = line[2:]
    link = _FINAL.search(value)
    if link is None:
        return None
    label, target = link.groups()
    title, count = _DATE_TIME.subn("", label)
    title = title.strip()
    if count != 1 or not title:
        return None
    prefix = value[:link.start()]
    image = _IMAGE.match(prefix)
    if image:
        if image[2] != target:
            return None
        prefix = prefix[image.end():]
    pos = 0
    while tag := _TAG.match(prefix, pos):
        pos = tag.end()
    if not pos or pos != len(prefix):
        return None
    return title, target, bool(image)


def _inside_fence(lines: list[str]) -> bool:
    fence = ""
    for line in lines:
        mark = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", line.rstrip("\r\n"))
        if not mark:
            continue
        run, rest = mark.groups()
        if fence:
            if run[0] == fence[0] and len(run) >= len(fence) and not rest.strip():
                fence = ""
        elif run[0] == "~" or chr(96) not in rest:
            fence = run
    return bool(fence)


def compact_footer(body: str, *, lang: str, expected_links: tuple[str, ...] = ()) -> Proposal | None:
    """Propose changing one proven terminal three-card footer. Never edit input."""
    if lang not in ("en", "zh") or (lang == "zh" and len(expected_links) != 3):
        return None
    lines = body.splitlines(keepends=True)
    nonblank = [i for i, line in enumerate(lines) if line.strip()]
    if len(nonblank) < 5:
        return None
    heading_idx, *card_indexes = nonblank[-4:]
    heading = lines[heading_idx].rstrip("\r\n")
    if not heading.startswith("## ") or _inside_fence(lines[:heading_idx]):
        return None
    title = heading[3:]
    if (lang == "en" and title != "Read this next") or (lang == "zh" and title not in _ZH_HEADINGS):
        return None
    cards = [_card(lines[idx].rstrip("\r\n")) for idx in card_indexes]
    if any(card is None for card in cards):
        return None
    cards = [card for card in cards if card is not None]
    links = tuple(card[1] for card in cards)
    thumbnails = sum(card[2] for card in cards)
    if len(set(links)) != 3 or not thumbnails:
        return None
    if lang == "zh" and links != expected_links:
        return None
    # Only replace the proven three card lines, retaining the surrounding article
    # exactly, including the heading, existing blank lines and line endings.
    for idx, (title, url, _) in zip(card_indexes, cards, strict=True):
        old = lines[idx]
        eol = "\r\n" if old.endswith("\r\n") else "\n" if old.endswith("\n") else ""
        lines[idx] = f"- [{title}]({url}){eol}"
    return Proposal("".join(lines), links, thumbnails)


def _snapshot(path: Path) -> str:
    text = path.read_bytes().decode("utf-8")
    boundary = re.search(r"\r?\n---\r?\n", text)
    if not text.startswith("---") or not boundary:
        raise ValueError(f"Invalid frontmatter: {path}")
    meta = text[:boundary.start()]
    if not re.search(r"^vendor: cohere\r?$", meta, re.M):
        raise ValueError(f"Unexpected vendor: {path}")
    return text[boundary.end():]


def _verify(archive: Path) -> dict:
    en, zh, thumbs = [], [], 0
    for path in sorted(archive.glob("*.en.md")):
        english = compact_footer(_snapshot(path), lang="en")
        if not english:
            continue
        en.append(path.name)
        thumbs += english.thumbnails
        assert compact_footer(english.body, lang="en") is None
        assert tuple(_FINAL.search(line)[2] for line in english.body.strip().splitlines()[-3:]) == english.links
        sibling = path.with_name(path.name.removesuffix(".en.md") + ".md")
        if sibling.exists():
            chinese = compact_footer(_snapshot(sibling), lang="zh", expected_links=english.links)
            if chinese:
                zh.append(sibling.name)
                assert compact_footer(chinese.body, lang="zh", expected_links=english.links) is None
    return {"english_candidates": len(en), "chinese_candidates": len(zh),
            "english_thumbnails": thumbs, "english_files": en, "chinese_files": zh}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, default=Path("docs/articles/cohere"))
    args = parser.parse_args()
    print(json.dumps(_verify(args.archive), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
