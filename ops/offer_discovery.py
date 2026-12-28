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

def html_index_urls(raw: str, base: str, prefix: str, heading: str,
                    exclude: list[str] | None = None) -> list[str]:
    """Read only the list under a named official directory heading, not navigation."""
    from html import escape
    from html.parser import HTMLParser
    from urllib.parse import urljoin
    pattern = (r"<(?P<tag>div|h[1-6])(?:\s[^>]*)?>\s*" + re.escape(escape(heading))
               + r"\s*</(?P=tag)>\s*<ul\b[^>]*>(.*?)</ul>")
    matches = list(re.finditer(pattern, raw, re.I | re.S))
    if len(matches) != 1:
        return []
    urls = set()
    class Links(HTMLParser):
        href = ""
        label = ""
        def handle_starttag(self, tag, attrs):
            if tag == "a":
                self.href = dict(attrs).get("href") or ""
                self.label = ""
        def handle_data(self, data):
            if self.href:
                self.label += data
        def handle_endtag(self, tag):
            if tag == "a" and self.href:
                url = urljoin(base, self.href)
                if self.label.strip() not in (exclude or []) and in_scope(url, prefix):
                    urls.add(url)
                self.href = ""
    Links().feed(matches[0].group(2))
    return sorted(urls)


def dated_table_windows(text: str, today=None) -> list[tuple[str, str, str, str]]:
    """Join explicit start/end cells even when Markdown uses a continuation row.

    Only classify complete dated rows. A section heading is not a date.
    Date-only comparison is conservative when the source does not specify timezone.
    """
    from datetime import date, datetime, timedelta, timezone
    now = today or datetime.now(timezone(timedelta(hours=8))).date()
    if isinstance(now, datetime):
        now = now.date()
    rx = re.compile(r"(20\d{2})[年-](\d{1,2})[月-](\d{1,2})日?")
    def day(value):
        m = rx.search(value)
        if not m:
            return None
        try:
            return date(*map(int, m.groups()))
        except ValueError:
            return None
    rows = []
    pending = None
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().rstrip("\\").strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or len(cells) != 4:
            pending = None
            continue
        if cells[2].startswith(("开始：", "开始:")) and cells[1] and cells[1] != "^^":
            pending = (cells[1], day(cells[2]))
            if "结束：" in cells[2]:
                ending = day(cells[2].split("结束：", 1)[1])
                if pending[1] and ending and pending[1] <= ending:
                    state = "expired" if ending < now else "upcoming" if pending[1] > now else "active"
                    rows.append((pending[0], state, pending[1].isoformat(), ending.isoformat()))
                pending = None
        elif pending and not cells[0] and not cells[1] and cells[2].startswith(("结束：", "结束:")):
            ending = day(cells[2])
            if pending[1] and ending and pending[1] <= ending:
                state = "expired" if ending < now else "upcoming" if pending[1] > now else "active"
                rows.append((pending[0], state, pending[1].isoformat(), ending.isoformat()))
            pending = None
        else:
            pending = None
    return rows
