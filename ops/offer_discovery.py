"""Discover entitlement evidence inside an explicitly scoped official docs index.

Discovery is a candidate generator, never a grant/eligibility classifier.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

_LINK = re.compile(r"\]\((https://[^\s)]+)\)")
_AMOUNT = re.compile(r"(?:[¥￥$]\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:元|美元|美金|(?:万\s*)?tokens?\b|credits?\b))", re.I)
_OFFER = re.compile(r"赠送|赠额|代金券|体验金|优惠券|免费额度|免费试用|邀请奖励|\bvouchers?\b|\btrial credits?\b|\bfree credits?\b|\bbonus credits?\b", re.I)


def in_scope(url: str, prefix: str) -> bool:
    """Only the configured HTTPS host and directory (not a similar hostname/path)."""
    try:
        u, p = urlsplit(url), urlsplit(prefix)
        return (u.scheme == p.scheme == "https" and u.netloc == p.netloc
                and u.username is None and not u.query and not u.fragment
                and p.path.endswith("/") and u.path.startswith(p.path)
                and not any(x in u.path for x in ("%", "\\", "/../", "/./"))
                and u.path != p.path)
    except ValueError:
        return False


def doc_urls(index: str, prefix: str) -> list[str]:
    """Read real Markdown link targets, not descriptions or inferred paths."""
    return sorted({url for url in _LINK.findall(index)
                   if in_scope(url, prefix) and urlsplit(url).path.endswith(".md")})


def offer_line_positions(lines: list[str]) -> set[int]:
    """Find candidate windows in original source coordinates."""
    selected = set()
    for i, line in enumerate(lines):
        if _OFFER.search(line) and _AMOUNT.search(" ".join(lines[max(0, i - 1):i + 2])):
            selected.update(range(max(0, i - 1), min(len(lines), i + 4)))
    return selected


def offer_excerpt(text: str) -> str:
    """Candidate-only excerpts; never use stitched text as quotable evidence."""
    lines = text.splitlines()
    return "\n".join(lines[i] for i in sorted(offer_line_positions(lines)))


def claim_urls(excerpt: str, prefix: str) -> list[str]:
    return sorted({url for url in _LINK.findall(excerpt) if in_scope(url, prefix)})


def claim_review_state(guide: str, landing: str) -> str:
    """HTTP 200 or even matching amounts are insufficient to verify terms."""
    def amounts(text: str) -> set[str]:
        from decimal import Decimal
        result = set()
        for m in _AMOUNT.finditer(offer_excerpt(text)):
            raw = re.sub(r"\s+", "", m.group()).lower()
            number = re.search(r"\d+(?:\.\d+)?", raw)
            unit = raw[:number.start()] + raw[number.end():]
            unit = {"¥": "cny", "￥": "cny", "元": "cny", "$": "usd", "美元": "usd",
                    "美金": "usd", "tokens": "token", "credits": "credit"}.get(unit, unit)
            result.add((Decimal(number.group()), unit))
        return result
    advertised, displayed = amounts(guide), amounts(landing)
    if not advertised or not displayed or advertised.isdisjoint(displayed):
        return "hold"
    return "review"
