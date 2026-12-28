"""Static SEO & GEO site builder for free-llm-intel.

Generates pure static HTML intelligence pages, machine-readable GEO briefs
(`llms.txt`, `llms-full.txt`), `robots.txt`, `sitemap.xml`, and updates the
marker-bounded briefing blocks in `docs/index.html`.

All outputs are deterministic (zero wall-clock timestamps) and written only
when file content changes, preserving `--render-only` idempotency (G5) and
never touching source-layer files (G6).
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote

from atomic_io import atomic_write_text

REPO_URL = "https://github.com/rockbenben/free-llm-intel"
DEFAULT_SITE_BASE = "https://free-llm-intel.aishort.top/"
SITE_NAME = "LLM 情报聚合台 · free-llm-intel"
OG_IMAGE_PATH = "images/social-preview.png"

PART_NAMES = {
    1: "国内大模型平台",
    2: "国际大模型与推理平台",
    3: "云平台与 AI 算力",
    4: "AI 编程与开发工具",
    0: "其他平台",
}

SIGNUP_LABELS = {
    "card": "需绑卡 / 付款方式",
    "phone": "需手机号 / 实名",
    "email": "邮箱 / OAuth 注册",
    "": "见官方说明",
}

_SAFE_HREF_RE = re.compile(r"^(?:https?://|/|\./|\.\./|\?|#)", re.I)
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_LIST_ITEM_RE = re.compile(r"^[-*]\s+(.*)$")
_ORDERED_ITEM_RE = re.compile(r"^\d+\.\s+(.*)$")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(((?:[^()\s]+|\([^()\s]*\))+)(?:\s+\"[^\"]*\")?\)")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_BOLD_RE = re.compile(r"\*\*([^*\n]+)\*\*")
_FRONTMATTER_RE = re.compile(r"^---\r?\n([\s\S]*?)\r?\n---\r?\n?")

JSONLD_BEGIN = "<!-- SEO-JSONLD:BEGIN -->"
JSONLD_END = "<!-- SEO-JSONLD:END -->"
SNAPSHOT_BEGIN = "<!-- SEO-SNAPSHOT:BEGIN -->"
SNAPSHOT_END = "<!-- SEO-SNAPSHOT:END -->"


def _write_if_changed(path: Path, text: str) -> bool:
    """Write UTF-8 text with LF newlines only if content differs."""
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return False
        except OSError:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, text)
    return True


def _esc(text: object) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _safe_href(url: object, fallback: str = "") -> str:
    href = str(url if url is not None else "").strip()
    if not href:
        return fallback
    if href.startswith("./") or href.startswith("../") or _SAFE_HREF_RE.match(href):
        return href
    return fallback


def _plain(text: object) -> str:
    s = str(text if text is not None else "")
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return s.replace("**", "").replace("`", "").strip()


def _truncate(text: str, limit: int = 160) -> str:
    s = " ".join(text.split())
    if len(s) <= limit:
        return s
    return s[: max(0, limit - 1)].rstrip() + "…"


def _inline_html(text: object) -> str:
    """Render safe Markdown links, inline code, and bold spans."""
    raw = str(text if text is not None else "")

    def _escape_span(chunk: str) -> str:
        out = _esc(chunk)
        out = _INLINE_CODE_RE.sub(lambda m: f"<code>{m.group(1)}</code>", out)
        out = _BOLD_RE.sub(lambda m: f"<strong>{m.group(1)}</strong>", out)
        return out

    parts: list[str] = []
    last = 0
    for m in _MD_LINK_RE.finditer(raw):
        parts.append(_escape_span(raw[last:m.start()]))
        label = _escape_span(m.group(1))
        href = _safe_href(m.group(2))
        if href:
            attrs = ' target="_blank" rel="noopener noreferrer"' if href.startswith(("http://", "https://")) else ""
            parts.append(f'<a href="{_esc(href)}"{attrs}>{label}</a>')
        else:
            parts.append(label)
        last = m.end()
    parts.append(_escape_span(raw[last:]))
    return "".join(parts)


def _markdown_to_html(md: str, *, skip_first_h1: bool = True) -> str:
    """Convert digest-style Markdown into clean semantic HTML."""
    body = _FRONTMATTER_RE.sub("", md or "", count=1)
    lines = body.splitlines()
    out: list[str] = []
    i = 0
    skipped_h1 = False
    while i < len(lines):
        trimmed = lines[i].strip()
        if not trimmed:
            i += 1
            continue
        hm = _HEADING_RE.match(trimmed)
        if hm:
            level = len(hm.group(1))
            if level == 1 and skip_first_h1 and not skipped_h1:
                skipped_h1 = True
                i += 1
                continue
            out.append(f"<h{level}>{_inline_html(hm.group(2))}</h{level}>")
            i += 1
            continue
        if trimmed == "---":
            out.append("<hr>")
            i += 1
            continue
        if trimmed.startswith(">"):
            quote: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote><p>" + "<br>".join(_inline_html(q) for q in quote) + "</p></blockquote>")
            continue
        if _LIST_ITEM_RE.match(trimmed):
            items: list[str] = []
            while i < len(lines):
                lm = _LIST_ITEM_RE.match(lines[i].strip())
                if not lm:
                    break
                items.append(f"<li>{_inline_html(lm.group(1))}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        if _ORDERED_ITEM_RE.match(trimmed):
            items = []
            while i < len(lines):
                om = _ORDERED_ITEM_RE.match(lines[i].strip())
                if not om:
                    break
                items.append(f"<li>{_inline_html(om.group(1))}</li>")
                i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
            continue
        para: list[str] = []
        while i < len(lines):
            cur = lines[i].strip()
            if (not cur or _HEADING_RE.match(cur) or _LIST_ITEM_RE.match(cur)
                    or _ORDERED_ITEM_RE.match(cur) or cur.startswith(">") or cur == "---"):
                break
            para.append(cur)
            i += 1
        out.append(f"<p>{_inline_html(' '.join(para))}</p>")
    return "\n".join(out)


def _json_ld_tag(data: object) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/ld+json">{payload}</script>'


def _normalize_site_base(site_base: str) -> str:
    base = (site_base or "").strip()
    if not base:
        return ""
    return base if base.endswith("/") else (base + "/")


def _abs_url(site_base: str, rel_path: str) -> str:
    base = _normalize_site_base(site_base) or DEFAULT_SITE_BASE
    rel = rel_path.lstrip("/")
    return base + rel


def _is_iso_date(val: object) -> bool:
    return bool(isinstance(val, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", val))


def _compute_site_updated(
    intel_list: list,
    quotas: dict,
    releases: list[dict],
    changes: list[dict],
    digest_issues: list[dict],
) -> str:
    dates: list[str] = []
    for d in digest_issues:
        if _is_iso_date(d.get("updated")):
            dates.append(d["updated"])
    for r in releases:
        if _is_iso_date(r.get("date")):
            dates.append(r["date"])
    for c in changes:
        if _is_iso_date(c.get("date")):
            dates.append(c["date"])
    for v in quotas.get("vendors") or []:
        for field in ("reviewed", "profile_updated"):
            if _is_iso_date(v.get(field)):
                dates.append(v[field])
    for intel in intel_list:
        for art in getattr(intel, "all_news_articles", []) or []:
            if _is_iso_date(getattr(art, "date", "")):
                dates.append(art.date)
    return max(dates) if dates else ""


def _load_article_reader_map(
    docs_dir: Path,
    intel_list: list,
    provided: dict[tuple[str, str], tuple[str, str]] | None = None,
) -> dict[tuple[str, str], tuple[str, str]]:
    if provided is not None:
        return provided
    mapping: dict[tuple[str, str], tuple[str, str]] = {}
    articles_json = docs_dir / "feeds" / "articles.json"
    if articles_json.exists():
        try:
            data = json.loads(articles_json.read_text(encoding="utf-8"))
            fields = data.get("fields") or []
            idx = {name: i for i, name in enumerate(fields)}
            i_url = idx.get("url", 1)
            i_vid = idx.get("vendor", 2)
            i_slug = idx.get("slug", 5)
            i_read = idx.get("readable", 6)
            i_langs = idx.get("langs", 7)
            i_link = idx.get("link", 8)
            for row in data.get("articles") or []:
                if not isinstance(row, list) or len(row) <= i_langs:
                    continue
                if str(row[i_read]) != "1":
                    continue
                vid = str(row[i_vid] or "")
                slug = str(row[i_slug] or "")
                langs = str(row[i_langs] or "")
                url = str(row[i_url] or "")
                link = str(row[i_link] or "") if len(row) > i_link else ""
                if vid and slug and url:
                    mapping[(vid, url)] = (slug, langs)
                if vid and slug and link:
                    mapping[(vid, link)] = (slug, langs)
        except (OSError, ValueError, TypeError):
            pass
    return mapping


def _reader_href(
    root_rel: str,
    reader_map: dict[tuple[str, str], tuple[str, str]],
    vendor_id: str,
    url: str,
    prefer_lang: str = "zh",
) -> tuple[str, str]:
    info = reader_map.get((vendor_id, url))
    if not info:
        return "", ""
    slug, langs = info
    has_zh = langs in ("zh", "both", "")
    has_en = langs in ("en", "both")
    lang = prefer_lang
    if lang == "zh" and not has_zh and has_en:
        lang = "en"
    elif lang == "en" and not has_en and has_zh:
        lang = "zh"
    href = f"{root_rel}read.html?read={quote(vendor_id + '/' + slug, safe='/')}&lang={lang}"
    return href, langs


_FRAME_CSS = """
.site-width {
  max-width: 1120px; margin-inline: auto;
  padding-inline: max(var(--sp-20), env(safe-area-inset-left)) max(var(--sp-20), env(safe-area-inset-right));
}
.skip-link {
  position: fixed; inset-block-start: var(--sp-8); inset-inline-start: var(--sp-8); z-index: 100;
  padding: var(--sp-8) var(--sp-12); border-radius: var(--rd-control);
  background: var(--chip-active-bg); color: var(--chip-active-fg);
  font-size: var(--fs-sm); font-weight: 600; text-decoration: none;
  box-shadow: var(--shadow-popover, 0 10px 28px rgba(15, 23, 42, 0.14));
}
.skip-link:not(:focus):not(:focus-visible) {
  position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px;
  overflow: hidden; clip-path: inset(50%); white-space: nowrap; border: 0; box-shadow: none;
}
.skip-link:hover { color: var(--chip-active-fg); text-decoration: none; }
#main-content:focus:not(:focus-visible) { outline: none; }
.topbar, .site-footer { line-height: 1.5; }
.topbar a, .footer-links a { text-decoration: none; }
.footer-links a:hover { text-decoration: underline; }
.topbar {
  position: sticky; top: 0; z-index: 20;
  border-bottom: 1px solid var(--line);
  background: var(--surface);
  padding-top: env(safe-area-inset-top, 0px);
}
.topbar-inner {
  position: relative;
  display: flex; align-items: center; gap: var(--sp-12);
  min-height: 52px; padding-block: var(--sp-6);
}
.brand-link {
  display: inline-flex; align-items: center; justify-content: center; gap: var(--sp-8);
  min-width: 34px; min-height: 34px;
  color: var(--fg); font-weight: 700; font-size: var(--fs-base);
  letter-spacing: -0.015em; white-space: nowrap; flex: 0 0 auto;
  touch-action: manipulation; transition: color 140ms ease;
}
.brand-link:hover { text-decoration: none; color: var(--accent); }
.nav-links {
  display: flex; align-items: center; gap: var(--sp-4);
  min-width: 0; flex: 1 1 auto;
}
.nav-links a {
  display: inline-flex; align-items: center; min-height: 34px;
  padding: var(--sp-4) var(--sp-10); border-radius: var(--rd-control);
  font-size: var(--fs-md); color: var(--muted); font-weight: 500;
  white-space: nowrap; touch-action: manipulation;
  transition: background-color 140ms ease, color 140ms ease;
}
.nav-links a:hover { background: var(--surface-subtle); color: var(--fg); text-decoration: none; }
.nav-links a[aria-current="page"] {
  background: var(--accent-soft); color: var(--accent); font-weight: 600;
  box-shadow: inset 0 0 0 1px var(--accent-line);
}
.topbar-tools {
  display: flex; align-items: center; gap: var(--sp-4);
  margin-left: auto; flex: 0 0 auto;
}
.icon-btn {
  appearance: none; display: inline-flex; align-items: center; justify-content: center;
  min-width: 34px; min-height: 34px; padding: var(--sp-6);
  border: 1px solid transparent; border-radius: var(--rd-control);
  background: transparent; color: var(--muted); font: inherit; font-size: var(--fs-xs);
  font-weight: 600; cursor: pointer; text-decoration: none; white-space: nowrap;
  touch-action: manipulation;
  transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease;
}
.icon-btn:hover { background: var(--surface-subtle); color: var(--fg); text-decoration: none; }
.theme-icon-sun { display: none; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) .theme-icon-moon { display: none; }
  :root:not([data-theme="light"]) .theme-icon-sun { display: inline; }
}
:root[data-theme="dark"] .theme-icon-moon { display: none; }
:root[data-theme="dark"] .theme-icon-sun { display: inline; }
.nav-rss { position: relative; }
.nav-rss > summary { list-style: none; }
.nav-rss > summary::-webkit-details-marker { display: none; }
.nav-rss[open] > summary { background: var(--accent-soft); color: var(--accent); }
.nav-rss-panel {
  position: absolute; inset-inline-end: 0; top: calc(100% + var(--sp-6)); z-index: 30;
  width: min(21rem, calc(100vw - 24px));
  display: grid; gap: var(--sp-8);
  background: var(--surface); border: 1px solid var(--line-strong);
  border-radius: var(--rd-surface); padding: var(--sp-12);
  box-shadow: var(--shadow-popover, 0 10px 28px rgba(15, 23, 42, 0.14));
  overscroll-behavior: contain;
}
.nav-rss:not([open]) .nav-rss-panel { display: none; }
.nav-rss-title { font-size: var(--fs-xs); font-weight: 600; color: var(--muted); }
.nav-rss-url {
  display: block; font: var(--fs-xs)/1.5 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  background: var(--surface-subtle); color: var(--fg);
  border: 1px solid var(--line); border-radius: var(--rd-control);
  padding: var(--sp-6) var(--sp-8); word-break: break-all;
}
.nav-rss-actions { display: flex; flex-wrap: wrap; gap: var(--sp-6); }
.nav-rss-links {
  display: flex; flex-wrap: wrap; gap: var(--sp-6) var(--sp-12);
  padding-top: var(--sp-8); border-top: 1px solid var(--line);
  font-size: var(--fs-xs);
}
.nav-rss-links a { color: var(--muted); }
.nav-rss-links a:hover { color: var(--accent); text-decoration: underline; }
footer.site-footer {
  margin-top: var(--sp-32); border-top: 1px solid var(--line);
  padding: var(--sp-20) 0 var(--sp-32); font-size: var(--fs-xs); color: var(--muted);
}
footer.site-footer .footer-links {
  display: flex; flex-wrap: wrap; gap: var(--sp-6) var(--sp-16); margin-top: var(--sp-8);
}
footer.site-footer .footer-links a { color: var(--muted); }
footer.site-footer .footer-links a:hover { color: var(--accent); }
@media (max-width: 640px) {
  .site-width {
    padding-inline: max(var(--sp-12), env(safe-area-inset-left)) max(var(--sp-12), env(safe-area-inset-right));
  }
  .topbar-inner { gap: var(--sp-6); min-height: 48px; padding-block: var(--sp-4); }
  .brand-name { display: none; }
  .nav-links { gap: var(--sp-2); }
  .nav-links a { padding: var(--sp-4) var(--sp-6); font-size: var(--fs-sm); min-height: 36px; }
  .topbar-tools { gap: var(--sp-2); }
  .icon-btn { min-width: 30px; min-height: 36px; padding: var(--sp-4); }
  .nav-rss { position: static; }
  .nav-rss-panel {
    inset-inline: max(var(--sp-12), env(safe-area-inset-left)) max(var(--sp-12), env(safe-area-inset-right));
    top: calc(100% + var(--sp-4));
    width: auto;
  }
  .footer-links a { display: inline-flex; align-items: center; min-height: 34px; }
}
@media (prefers-reduced-motion: no-preference) {
  table.data td details::details-content, .rss-address-mobile::details-content {
    block-size: 0; overflow: clip;
    transition-property: block-size, content-visibility;
    transition-duration: 180ms;
    transition-timing-function: ease-out;
    transition-behavior: allow-discrete;
  }
  table.data td details[open]::details-content, .rss-address-mobile[open]::details-content {
    block-size: auto;
  }
}
@media (prefers-reduced-motion: reduce) {
  .brand-link, .nav-links a, .icon-btn { transition: none; }
}
@media (forced-colors: active) {
  .nav-links a[aria-current="page"] { outline: 2px solid Highlight; outline-offset: -2px; }
  .nav-rss-panel { border: 2px solid CanvasText; }
}
""".strip()


_SHARED_CSS = """
:root {
  color-scheme: light dark;
  accent-color: var(--accent);
  interpolate-size: allow-keywords;
  --bg: #f6f7f9;
  --surface: #ffffff;
  --surface-subtle: #f1f4f7;
  --fg: #18212b;
  --muted: #556270;
  --line: #e2e7ee;
  --line-strong: #cdd5df;
  --card: #ffffff;
  --card-hover: #f3f6f9;
  --accent: #0f766e;
  --accent-hover: #115e59;
  --accent-soft: #ecfdf5;
  --accent-line: #99d5cc;
  --chip-bg: #eef2f6;
  --chip-fg: #364152;
  --chip-active-bg: #0f766e;
  --chip-active-hover-bg: #115e59;
  --chip-active-fg: #ffffff;
  --ok-bg: #ecfdf5;
  --ok-fg: #065f46;
  --ok-line: #a7f3d0;
  --warn-bg: #fffbeb;
  --warn-fg: #92400e;
  --warn-line: #f59e0b;
  --fs-xs: 0.75rem;
  --fs-sm: 0.8125rem;
  --fs-md: 0.875rem;
  --fs-base: 0.9375rem;
  --fs-lg: 1.0625rem;
  --fs-xl: 1.375rem;
  --fs-2xl: 1.625rem;
  --sp-2: 2px;
  --sp-4: 4px;
  --sp-6: 6px;
  --sp-8: 8px;
  --sp-10: 10px;
  --sp-12: 12px;
  --sp-16: 16px;
  --sp-20: 20px;
  --sp-24: 24px;
  --sp-32: 32px;
  --rd-control: 8px;
  --rd-surface: 12px;
  --rd-pill: 999px;
  --shadow-card: 0 1px 2px rgba(15, 23, 42, 0.04), 0 6px 20px rgba(15, 23, 42, 0.04);
  --shadow-popover: 0 10px 28px rgba(15, 23, 42, 0.14);
}
:root[data-theme="light"] { color-scheme: light; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #0e1319;
    --surface: #151c24;
    --surface-subtle: #1b242f;
    --fg: #e7edf4;
    --muted: #93a1b2;
    --line: #25303e;
    --line-strong: #334154;
    --card: #151c24;
    --card-hover: #1d2733;
    --accent: #2dd4bf;
    --accent-hover: #5eead4;
    --accent-soft: #122b2b;
    --accent-line: #1f5c58;
    --chip-bg: #1c2530;
    --chip-fg: #cbd5e1;
    --chip-active-bg: #0f766e;
    --chip-active-hover-bg: #137f76;
    --chip-active-fg: #ffffff;
    --ok-bg: #102a25;
    --ok-fg: #6ee7b7;
    --ok-line: #1f5c4d;
    --warn-bg: #2b2110;
    --warn-fg: #fcd34d;
    --warn-line: #a16207;
    --shadow-card: none;
    --shadow-popover: 0 12px 32px rgba(0, 0, 0, 0.56);
  }
}
:root[data-theme="dark"] {
  color-scheme: dark;
  --bg: #0e1319;
  --surface: #151c24;
  --surface-subtle: #1b242f;
  --fg: #e7edf4;
  --muted: #93a1b2;
  --line: #25303e;
  --line-strong: #334154;
  --card: #151c24;
  --card-hover: #1d2733;
  --accent: #2dd4bf;
  --accent-hover: #5eead4;
  --accent-soft: #122b2b;
  --accent-line: #1f5c58;
  --chip-bg: #1c2530;
  --chip-fg: #cbd5e1;
  --chip-active-bg: #0f766e;
  --chip-active-hover-bg: #137f76;
  --chip-active-fg: #ffffff;
  --ok-bg: #102a25;
  --ok-fg: #6ee7b7;
  --ok-line: #1f5c4d;
  --warn-bg: #2b2110;
  --warn-fg: #fcd34d;
  --warn-line: #a16207;
  --shadow-card: none;
  --shadow-popover: 0 12px 32px rgba(0, 0, 0, 0.56);
}
* { box-sizing: border-box; }
html { scroll-padding-top: 64px; }
@media (prefers-reduced-motion: no-preference) { html { scroll-behavior: smooth; } }
body {
  margin: 0;
  background: var(--bg);
  color: var(--fg);
  font: var(--fs-base)/1.68 -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
        "Hiragino Sans GB", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--accent); text-decoration: none; }
a:hover { color: var(--accent-hover); text-decoration: underline; }
::selection { background: var(--accent-soft); color: var(--fg); }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.wrap { max-width: 1120px; margin: 0 auto; padding: 0 var(--sp-20); }
.icon { width: 15px; height: 15px; flex: 0 0 auto; }
.rss-address-mobile { display: none; }
.breadcrumb {
  margin: var(--sp-16) 0 var(--sp-8);
  font-size: var(--fs-xs); color: var(--muted);
  display: flex; flex-wrap: wrap; gap: var(--sp-6); align-items: center;
}
.hero {
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--rd-surface); box-shadow: var(--shadow-card);
  padding: var(--sp-24) var(--sp-32); margin: var(--sp-16) 0;
}
.hero h1 { margin: 0 0 var(--sp-8); font-size: var(--fs-2xl); line-height: 1.28; letter-spacing: -0.2px; text-wrap: balance; }
.hero .lede { margin: 0; color: var(--muted); font-size: var(--fs-md); text-wrap: pretty; }
.meta-row {
  margin-top: var(--sp-12); display: flex; flex-wrap: wrap;
  gap: var(--sp-8); align-items: center; font-size: var(--fs-xs); color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.actions-row {
  margin-top: var(--sp-12); display: flex; flex-wrap: wrap; gap: var(--sp-8); align-items: center;
}
.btn {
  appearance: none; display: inline-flex; align-items: center; justify-content: center;
  gap: var(--sp-6); padding: var(--sp-6) var(--sp-12);
  border: 1px solid var(--line-strong); border-radius: var(--rd-control);
  background: var(--card); color: var(--fg); font: inherit; font-size: var(--fs-sm);
  font-weight: 500; cursor: pointer; text-decoration: none; white-space: nowrap;
  touch-action: manipulation;
  transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease;
}
.btn:hover { background: var(--card-hover); border-color: var(--accent); text-decoration: none; color: var(--fg); }
.btn.primary { background: var(--chip-active-bg); border-color: transparent; color: var(--chip-active-fg); }
.btn.primary:hover { background: var(--chip-active-hover-bg); border-color: transparent; color: var(--chip-active-fg); }
.pill {
  display: inline-flex; align-items: center; gap: var(--sp-4);
  padding: 1px var(--sp-8); border-radius: var(--rd-pill);
  border: 1px solid var(--line); background: var(--chip-bg); color: var(--chip-fg);
  font-size: var(--fs-xs);
}
.pill.ok { background: var(--ok-bg); border-color: var(--ok-line); color: var(--ok-fg); }
.pill.warn { background: var(--warn-bg); border-color: var(--warn-line); color: var(--warn-fg); }
.card {
  background: var(--surface); border: 1px solid var(--line);
  border-radius: var(--rd-surface); box-shadow: var(--shadow-card);
  padding: var(--sp-24) var(--sp-32); margin: var(--sp-16) 0;
}
main > section.card:nth-of-type(n + 4) {
  content-visibility: auto;
  contain-intrinsic-block-size: auto 20rem;
}
.card h2 { margin: 0 0 var(--sp-12); font-size: var(--fs-lg); line-height: 1.35; text-wrap: balance; }
.card h3 { margin: var(--sp-16) 0 var(--sp-8); font-size: var(--fs-base); }
.grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(320px, 100%), 1fr)); gap: var(--sp-16); }
.grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(280px, 100%), 1fr)); gap: var(--sp-16); }
.item-list { list-style: none; margin: 0; padding: 0; }
.item-list li {
  padding: var(--sp-10) 0;
}
.item-list li:not(:last-child) { border-bottom: 1px solid var(--line); }
.item-list li:last-child { padding-bottom: 0; }
.item-title { font-weight: 600; font-size: var(--fs-base); overflow-wrap: anywhere; }
.item-sub { font-size: var(--fs-sm); color: var(--muted); margin-top: var(--sp-4); display: flex; flex-wrap: wrap; gap: var(--sp-8); align-items: center; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.prose { font-size: 1rem; line-height: 1.85; }
.prose, .card p, .card li { overflow-wrap: anywhere; }
.prose h2 { margin: var(--sp-24) 0 var(--sp-12); padding-bottom: var(--sp-8); border-bottom: 1px solid var(--line); font-size: var(--fs-lg); text-wrap: balance; }
.prose h3 { margin: var(--sp-16) 0 var(--sp-8); font-size: var(--fs-base); }
.prose p { margin: 0 0 var(--sp-16); text-wrap: pretty; }
.prose ul, .prose ol { margin: 0 0 var(--sp-16); padding-left: var(--sp-20); }
.prose li { margin: var(--sp-6) 0; text-wrap: pretty; }
.prose blockquote {
  margin: 0 0 var(--sp-16); padding: var(--sp-12) var(--sp-20);
  border-left: 3px solid var(--accent); background: var(--surface-subtle);
  color: var(--fg); border-radius: 0 var(--rd-control) var(--rd-control) 0;
}
.prose a { text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 1px; }
.prose blockquote p { margin: 0; }
.prose code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: var(--fs-xs); background: var(--surface-subtle);
  border: 1px solid var(--line); border-radius: 4px; padding: 1px var(--sp-6);
}
.prose li > code:first-child {
  background: var(--accent-soft); border-color: var(--accent-line);
  color: var(--accent); font-weight: 600;
}
.code-box {
  display: flex; align-items: center; gap: var(--sp-8); flex-wrap: wrap;
  background: var(--surface-subtle); border: 1px solid var(--line);
  border-radius: var(--rd-control); padding: var(--sp-8) var(--sp-12);
  margin: var(--sp-8) 0;
}
.code-box code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: var(--fs-xs); word-break: break-all; flex: 1 1 220px;
}
.table-wrap { overflow-x: auto; }
.rss-filters:not([hidden]) { display: flex; flex-wrap: wrap; gap: var(--sp-12); align-items: end; margin-bottom: var(--sp-12); }
.rss-filters label { display: grid; gap: var(--sp-4); min-width: 0; flex: 1 1 12rem; font-size: var(--fs-sm); color: var(--muted); }
.rss-filters label:first-child { flex: 1.4 1 14rem; }
.rss-filters input, .rss-filters select {
  width: 100%; max-width: 100%; min-width: 0; min-height: 38px; padding: var(--sp-6) var(--sp-10);
  color: var(--fg); background: var(--surface); border: 1px solid var(--line-strong);
  border-radius: var(--rd-control); font: inherit; font-size: var(--fs-md);
}
.rss-filters option { background: var(--surface); color: var(--fg); }
.rss-results { color: var(--muted); font-size: var(--fs-sm); margin: 0 0 var(--sp-8); }
#rss-vendor-rows tr[hidden] { display: none; }
.cell-actions { display: flex; flex-wrap: wrap; gap: var(--sp-8); align-items: center; }
.actions-row .btn { max-width: 100%; white-space: normal; overflow-wrap: anywhere; }
.btn.compact { padding: var(--sp-4) var(--sp-8); font-size: var(--fs-xs); }
table.data { width: 100%; border-collapse: collapse; font-size: var(--fs-sm); font-variant-numeric: tabular-nums; }
table.data th, table.data td {
  border-bottom: 1px solid var(--line); padding: var(--sp-12);
  text-align: left; vertical-align: top;
}
table.data th { font-weight: 600; color: var(--muted); background: var(--surface-subtle); text-wrap: balance; }
table.data td p { margin: 0 0 var(--sp-6); line-height: 1.6; }
table.data td p:last-child { margin-bottom: 0; }
table.data td .meta-row { margin-top: var(--sp-6); }
table.data td details { margin-top: var(--sp-8); }
table.data td details > summary {
  cursor: pointer; color: var(--accent); font-weight: 500; padding: var(--sp-4) 0;
  touch-action: manipulation;
}
table.data td details > summary:hover { color: var(--accent-hover); }
table.data td ul { margin: var(--sp-4) 0 var(--sp-8); padding-left: var(--sp-20); }
table.data td li { margin: var(--sp-4) 0; }
table.data td code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: var(--fs-xs); background: var(--surface-subtle);
  border: 1px solid var(--line); border-radius: 4px; padding: 1px var(--sp-6);
  word-break: break-all;
}
.cta-strip {
  background: var(--accent-soft); border: 1px solid var(--accent-line);
  border-radius: var(--rd-surface); padding: var(--sp-16) var(--sp-20);
  margin: var(--sp-24) 0; display: flex; align-items: center;
  justify-content: space-between; gap: var(--sp-12); flex-wrap: wrap;
}
.cta-strip strong { display: block; font-size: var(--fs-base); }
.cta-strip span { font-size: var(--fs-sm); color: var(--muted); }
.jump-pills { display: flex; flex-wrap: wrap; gap: var(--sp-6); margin-top: var(--sp-12); }
.jump-pills a {
  padding: var(--sp-4) var(--sp-10); border-radius: var(--rd-pill);
  border: 1px solid var(--line); background: var(--surface-subtle);
  color: var(--fg); font-size: var(--fs-xs);
}
.jump-pills a:hover { border-color: var(--accent); color: var(--accent); text-decoration: none; }
.diff-list { margin: var(--sp-6) 0 0; padding-left: var(--sp-16); font-size: var(--fs-sm); color: var(--muted); overflow-wrap: anywhere; }
@media (max-width: 640px) {
  .wrap { padding: 0 var(--sp-12); }
  table.data .rss-address-wide { display: none; }
  .rss-address-mobile { display: block; color: var(--muted); margin-top: var(--sp-4); }
  .rss-address-mobile summary {
    cursor: pointer; padding: var(--sp-6) 0; line-height: 1.5;
    color: var(--accent); font-weight: 500; touch-action: manipulation;
  }
  .hero, .card { padding: var(--sp-16); box-shadow: none; }
  .hero h1 { font-size: var(--fs-xl); }
  .cta-strip { padding: var(--sp-16); }
  .code-box code { flex: 1 0 100%; }
  .jump-pills {
    flex-wrap: nowrap; overflow-x: auto;
    -webkit-overflow-scrolling: touch; scrollbar-width: none; padding-bottom: 2px;
  }
  .jump-pills::-webkit-scrollbar { display: none; }
  .jump-pills a { white-space: nowrap; flex: 0 0 auto; padding: var(--sp-6) var(--sp-10); }
  table.data thead { display: none; }
  table.data, table.data tbody, table.data tr, table.data td { display: block; width: 100%; }
  table.data tr {
    border: 1px solid var(--line); border-radius: var(--rd-control);
    padding: var(--sp-12); margin-bottom: var(--sp-10); background: var(--surface-subtle);
  }
  table.data td { border: 0; padding: var(--sp-4) 0; }
  table.data td code { display: block; word-break: break-all; font-size: var(--fs-xs); }
}
@media (pointer: coarse) {
  .btn { padding: var(--sp-8) var(--sp-12); min-height: 38px; }
  .jump-pills a { padding: var(--sp-6) var(--sp-10); min-height: 34px; display: inline-flex; align-items: center; }
}
@media (prefers-reduced-motion: no-preference) {
  table.data td details::details-content, .rss-address-mobile::details-content {
    block-size: 0; overflow: clip;
    transition-property: block-size, content-visibility;
    transition-duration: 180ms;
    transition-timing-function: ease-out;
    transition-behavior: allow-discrete;
  }
  table.data td details[open]::details-content, .rss-address-mobile[open]::details-content {
    block-size: auto;
  }
}
@media (prefers-reduced-motion: reduce) {
  .btn { transition: none; }
}
@media (forced-colors: active) {
  .btn, .card, .hero { border-color: CanvasText; }
}
""".strip()

_THEME_SCRIPT = (
    "<script>"
    "function applyTheme(theme){"
    "var o=theme==='light'||theme==='dark';"
    "var m=document.querySelector('meta[name=\"color-scheme\"]');if(m)m.content=o?theme:'light dark';"
    "var tc=document.getElementById('theme-color-override');"
    "if(tc){tc.content=theme==='dark'?'#0e1319':'#f6f7f9';tc.media=o?'all':'not all';}"
    "if(o)document.documentElement.setAttribute('data-theme',theme);"
    "else document.documentElement.removeAttribute('data-theme');"
    "}"
    "try{applyTheme(localStorage.getItem('fli-theme'));}catch(e){}"
    "</script>"
)

_COPY_SCRIPT = """
<script>
(function(){
  var btn=document.getElementById('theme-btn');
  var media=window.matchMedia('(prefers-color-scheme: dark)');
  function sys(){return media.matches?'dark':'light';}
  function eff(){return document.documentElement.getAttribute('data-theme')||sys();}
  function paint(){
    if(!btn)return;
    var toDark=eff()==='light';
    btn.setAttribute('aria-label',toDark?'当前浅色主题，点击切换深色':'当前深色主题，点击切换浅色');
    btn.title=toDark?'切换深色主题':'切换浅色主题';
  }
  paint();
  if(btn){
    btn.addEventListener('click',function(){
      var next=eff()==='light'?'dark':'light';
      var ov=next===sys()?null:next;
      applyTheme(ov);
      try{if(ov)localStorage.setItem('fli-theme',ov);else localStorage.removeItem('fli-theme');}catch(e){}
      paint();
    });
  }
  media.addEventListener('change',paint);
  window.addEventListener('storage',function(e){
    if(e.storageArea!==localStorage||(e.key!=='fli-theme'&&e.key!==null))return;
    applyTheme(e.newValue);paint();
  });
})();
(function(){
  var copyTimers=new WeakMap();
  function flashCopied(btn,origLabel){
    clearTimeout(copyTimers.get(btn));
    btn.textContent='已复制';
    copyTimers.set(btn,setTimeout(function(){btn.textContent=origLabel;},1500));
  }
  function copyText(value,done){
    if(navigator.clipboard&&navigator.clipboard.writeText){
      navigator.clipboard.writeText(value).then(done,function(){fallback(value,done);});
    }else{
      fallback(value,done);
    }
  }
  function fallback(value,done){
    var prev=document.activeElement;
    var a=document.createElement('textarea');
    a.value=value;a.setAttribute('readonly','');
    a.style.cssText='position:fixed;inset-block-start:0;opacity:0';
    document.body.append(a);a.select();
    try{if(document.execCommand('copy'))done();}catch(err){}
    a.remove();
    if(prev&&typeof prev.focus==='function')prev.focus({preventScroll:true});
  }
  document.addEventListener('click',function(e){
    var btn=e.target.closest('[data-copy-target],[data-copy-text],[data-copy-md]');
    if(!btn)return;
    if(!btn.dataset.copyDefault)btn.dataset.copyDefault=btn.textContent;
    var origLabel=btn.dataset.copyDefault;
    var mdUrl=btn.getAttribute('data-copy-md');
    if(mdUrl){
      fetch(mdUrl,{cache:'no-cache'}).then(function(r){
        if(!r.ok)throw new Error('HTTP '+r.status);
        return r.text();
      }).then(function(raw){
        var body=raw.replace(/^---\\r?\\n[\\s\\S]*?\\r?\\n---\\r?\\n?/,'');
        copyText(body,function(){flashCopied(btn,origLabel);});
      }).catch(function(){});
      return;
    }
    var text=btn.getAttribute('data-copy-text')||'';
    if(!text){
      var id=btn.getAttribute('data-copy-target');
      var el=id&&document.getElementById(id);
      if(el)text=('value' in el?el.value:el.textContent)||'';
    }
    if(!text)return;
    copyText(text,function(){flashCopied(btn,origLabel);});
  });
})();
</script>
""".strip()


def _site_frame(
    root_rel: str, active_nav: str, language: str = "zh-CN",
    alternates: dict[str, str] | None = None, *, follow_controls: bool = False,
) -> tuple[str, str]:
    en = language == "en"

    def tr(zh, english):
        return english if en else zh

    home = f"{root_rel}en/" if en else root_rel
    free_api = f"{home}free-api/"
    digests_href = f"{root_rel}digests/" if en else f"{root_rel}digest.html"
    # Map legacy secondary active_nav keys onto the 3 primary user mental models.
    primary_active = (
        "news" if active_nav in ("news", "releases", "changes", "vendors")
        else "free-api" if active_nav == "free-api"
        else "digests" if active_nav == "digests"
        else ""
    )
    nav_items = [
        ("news", tr("动态", "News"), home, "news"),
        ("free-api", tr("免费额度", "Free APIs"), free_api, "quotas"),
        ("digests", tr("周报", "Digests"), digests_href, ""),
    ]
    nav_html = "".join(
        f'<a href="{_esc(href)}"'
        + (f' data-nav-view="{view}"' if view and not en else "")
        + (' aria-current="page"' if key == primary_active else "")
        + f">{_esc(label)}</a>"
        for key, label, href, view in nav_items
    )
    lang_href = (alternates or {}).get("zh-CN" if en else "en", root_rel if en else f"{root_rel}en/")
    lang_label = "中文" if en else "EN"
    lang_aria = "切换到中文版" if en else "Switch to English"
    feed_href = f"{root_rel}feeds/llm-news-all.en.xml" if en else f"{root_rel}feeds/llm-news-all.xml"
    opml_href = f"{REPO_URL}/blob/main/llm-news-feeds.opml"
    rss_actions_id = ' id="single-rss-actions"' if follow_controls else ""
    follow_opml = ('          <button type="button" class="btn" id="follow-opml" hidden>导出关注厂商 OPML</button>\n'
                   if follow_controls else "")

    header = f"""<a class="skip-link" href="#main-content">{tr("跳到正文", "Skip to main content")}</a>
<header class="topbar">
  <div class="site-width topbar-inner">
    <a class="brand-link" href="{_esc(home)}" aria-label="{tr("LLM 情报聚合台首页", "Free LLM Intel Home")}">
      <img src="{_esc(root_rel)}favicon.svg" width="22" height="22" alt="" aria-hidden="true">
      <span class="brand-name">{tr("LLM 情报", "Free LLM Intel")}</span>
    </a>
    <nav class="nav-links" aria-label="{tr("主导航", "Primary")}">{nav_html}</nav>
    <div class="topbar-tools">
      <details class="nav-rss" id="rss-menu">
        <summary class="icon-btn" id="rss-toggle" aria-label="{tr("RSS 订阅", "RSS feeds")}" title="{tr("RSS 订阅", "RSS feeds")}">
          <svg class="icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
            <path d="M3 11a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z" fill="currentColor" stroke="none"/>
            <path d="M2 7a7 7 0 0 1 7 7" stroke-linecap="round"/>
            <path d="M2 3a11 11 0 0 1 11 11" stroke-linecap="round"/>
          </svg>
        </summary>
        <div class="nav-rss-panel" id="subscribe-panel">
          <div class="nav-rss-title" id="sub-label">{tr("全厂商精选资讯", "Selected English RSS")}</div>
          <code class="nav-rss-url" id="feed-url">{_esc(feed_href)}</code>
          <div class="nav-rss-actions"{rss_actions_id}>
            <button type="button" class="btn primary" id="copy-btn" data-copy-target="feed-url">{tr("复制地址", "Copy URL")}</button>
            <a class="btn" id="subscribe-link" href="{_esc(feed_href)}">{tr("打开 RSS", "Open RSS")}</a>
          </div>
{follow_opml}          <div class="nav-rss-links">
            <a href="{_esc(root_rel)}rss/">{tr("所有 RSS", "All RSS feeds")}</a>
            <a href="{_esc(opml_href)}" target="_blank" rel="noopener noreferrer">OPML</a>
            <a href="{_esc(root_rel)}feeds/llm-weekly.xml">{tr("周报 RSS", "Weekly RSS")}</a>
          </div>
        </div>
      </details>
      <a class="icon-btn" href="{_esc(lang_href)}" lang="{("zh-CN" if en else "en")}" aria-label="{_esc(lang_aria)}" title="{_esc(lang_aria)}">{lang_label}</a>
      <a class="icon-btn" href="{REPO_URL}" target="_blank" rel="noopener noreferrer" aria-label="GitHub" title="GitHub">
        <svg class="icon" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
          <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z"/>
        </svg>
      </a>
      <button type="button" class="icon-btn theme-btn" id="theme-btn" aria-label="{tr("切换浅色或深色主题", "Switch theme")}" title="{tr("切换浅色或深色主题", "Switch theme")}">
        <svg class="icon" id="theme-icon" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">
          <g class="theme-icon-moon"><path d="M13.5 10.2A5.5 5.5 0 0 1 5.8 2.5a5.5 5.5 0 1 0 7.7 7.7Z" stroke-linejoin="round"/></g>
          <g class="theme-icon-sun"><circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1" stroke-linecap="round"/></g>
        </svg>
      </button>
    </div>
  </div>
</header>
<script>
(function () {{
  var menu = document.getElementById('rss-menu');
  if (!menu) return;
  var fu = document.getElementById('feed-url');
  if (fu && !/^https?:\\/\\//i.test(fu.textContent)) {{
    try {{ fu.textContent = new URL(fu.textContent, location.href).href; }} catch (e) {{}}
  }}
  document.addEventListener('click', function (event) {{
    if (!menu.contains(event.target)) menu.open = false;
  }});
  menu.addEventListener('focusout', function (event) {{
    if (menu.open && event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false;
  }});
  document.addEventListener('keydown', function (event) {{
    if (menu.open && event.key === 'Escape') {{
      menu.open = false;
      menu.querySelector('summary').focus();
      event.stopImmediatePropagation();
    }}
  }});
}})();
</script>"""
    footer = f"""<footer class="site-footer">
  <div class="site-width">
    <div>{tr("free-llm-intel · 每日自动巡检官方页的中文 LLM 情报站（官方来源可复核，不提供或分发 API Key）", "Free LLM Intel · daily monitoring of official provider sources; no API keys distributed.")}</div>
    <div class="footer-links">
      <a href="{_esc(home)}">{tr("动态", "News")}</a>
      <a href="{_esc(free_api)}">{tr("免费 API 对比", "Free API comparison")}</a>
      <a href="{_esc(root_rel)}releases/">{tr("模型发布雷达", "Model releases (中文)")}</a>
      <a href="{_esc(root_rel)}digests/">{tr("周报与月报", "Digests (中文)")}</a>
      <a href="{_esc(root_rel)}changes/">{tr("额度与接入变化", "Access and pricing changes (中文)")}</a>
      <a href="{_esc(root_rel)}vendors/">{tr("厂商情报档案", "Provider profiles (中文)")}</a>
      <a href="{_esc(root_rel)}rss/">{tr("RSS 订阅中心", "RSS feeds")}</a>
      <a href="{_esc(home)}methodology/">{tr("数据与核查方法", "Methodology")}</a>
      <a href="{REPO_URL}" target="_blank" rel="noopener noreferrer">GitHub</a>
      <a href="{_esc(root_rel)}llms.txt">llms.txt</a>
      <a href="{_esc(root_rel)}llms-full.txt">llms-full.txt</a>
      <a href="{_esc(root_rel)}sitemap.xml">sitemap.xml</a>
    </div>
  </div>
</footer>"""
    return header, footer


def _sync_interactive_frames(docs_dir: Path) -> int:
    """Keep the standalone apps navigable without client-side includes."""
    changed = 0
    for name, active, sync_header in (
        ("index.html", "news", True),
        ("read.html", "news", False),
        ("digest.html", "digests", True),
    ):
        path = docs_dir / name
        if not path.exists():
            continue
        header, footer = _site_frame("./", active, follow_controls=(name == "index.html"))
        text = path.read_text(encoding="utf-8")
        blocks = [("STYLE", f"<style>\n{_FRAME_CSS}\n</style>"), ("FOOTER", footer)]
        if sync_header:
            blocks.append(("HEADER", header))
        for key, block in blocks:
            text = _replace_marker_block(text, f"<!-- FRAME-{key}:BEGIN -->", f"<!-- FRAME-{key}:END -->", block)
        changed += int(_write_if_changed(path, text))
    return changed


def _render_shell(
    *,
    title: str,
    description: str,
    canonical_url: str,
    root_rel: str,
    active_nav: str,
    breadcrumbs: list[tuple[str, str]],
    body_html: str,
    json_ld: object,
    og_type: str = "website",
    site_base: str = "",
    extra_scripts: str = "",
    language: str = "zh-CN",
    alternates: dict[str, str] | None = None,
) -> str:
    og_image = _abs_url(site_base, OG_IMAGE_PATH)
    en = language == "en"
    def tr(zh, english):
        return english if en else zh

    header, footer = _site_frame(root_rel, active_nav, language, alternates)
    crumb_parts: list[str] = []
    for idx, (label, href) in enumerate(breadcrumbs):
        if idx > 0:
            crumb_parts.append('<span aria-hidden="true">/</span>')
        if href:
            crumb_parts.append(f'<a href="{_esc(href)}">{_esc(label)}</a>')
        else:
            crumb_parts.append(f"<span>{_esc(label)}</span>")

    alternate_tags = "\n".join(
        f' <link rel="alternate" hreflang="{_esc(lang)}" href="{_esc(url)}">'
        for lang, url in (alternates or {}).items()
    )
    copy_script = _COPY_SCRIPT
    if en:
        copy_script = (
            copy_script.replace("已复制", "Copied")
            .replace("当前浅色主题，点击切换深色", "Light theme; switch to dark")
            .replace("当前深色主题，点击切换浅色", "Dark theme; switch to light")
            .replace("切换深色主题", "Switch to dark theme")
            .replace("切换浅色主题", "Switch to light theme")
        )
    return f"""<!DOCTYPE html>
<html lang="{_esc(language)}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="text-scale" content="scale">
<meta id="theme-color-override" name="theme-color" content="#f6f7f9" media="not all">
{_THEME_SCRIPT}
<meta name="theme-color" content="#f6f7f9" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0e1319" media="(prefers-color-scheme: dark)">
<title>{_esc(title)}</title>
<meta name="description" content="{_esc(description)}">
<link rel="canonical" href="{_esc(canonical_url)}">
{alternate_tags}
<link rel="icon" href="{_esc(root_rel)}favicon.ico" sizes="any">
<link rel="icon" href="{_esc(root_rel)}favicon.svg" type="image/svg+xml">
<meta property="og:type" content="{_esc(og_type)}">
<meta property="og:site_name" content="{_esc("Free LLM Intel" if en else SITE_NAME)}">
<meta property="og:title" content="{_esc(title)}">
<meta property="og:description" content="{_esc(description)}">
<meta property="og:url" content="{_esc(canonical_url)}">
<meta property="og:image" content="{_esc(og_image)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_esc(title)}">
<meta name="twitter:description" content="{_esc(description)}">
<meta name="twitter:image" content="{_esc(og_image)}">
<link rel="alternate" type="application/rss+xml" title="LLM 厂商精选资讯（合并流）" href="{_esc(root_rel)}feeds/llm-news-all.xml">
<link rel="alternate" type="application/rss+xml" title="LLM 情报周报" href="{_esc(root_rel)}feeds/llm-weekly.xml">
<link rel="alternate" type="application/rss+xml" title="LLM 免费额度 · 政策变化" href="{_esc(root_rel)}feeds/llm-intel-changes.xml">
{_json_ld_tag(json_ld)}
<style>
{_SHARED_CSS}
{_FRAME_CSS}
</style>
</head>
<body>
{header}
<main class="wrap" id="main-content" tabindex="-1">
  <nav class="breadcrumb" aria-label="{tr("面包屑", "Breadcrumb")}">{"".join(crumb_parts)}</nav>
{body_html}
  <section class="cta-strip" aria-label="{tr("订阅与支持", "Subscribe and support")}">
    <div>
      <strong>{tr("持续追踪大模型官方一手情报", "Track official LLM updates")}</strong>
      <span>{tr("支持自建单厂商 RSS / OPML 订阅、周报外发与 AI 检索直读。", "Subscribe to source-linked news in English or Chinese via RSS and OPML.")}</span>
    </div>
    <div class="actions-row" style="margin-top:0">
      <a class="btn primary" href="{_esc(root_rel)}rss/">📡 {tr("订阅 RSS / OPML", "RSS / OPML")}</a>
      <a class="btn" href="{_esc(root_rel)}digests/">🗓 {tr("周报 · 月报", "Digests (中文)")}</a>
      <a class="btn" href="{REPO_URL}" target="_blank" rel="noopener noreferrer">⭐ Star GitHub</a>
    </div>
  </section>
</main>
{footer}
{copy_script}
{extra_scripts}
</body>
</html>
"""


def _release_articles(releases: list[dict]) -> list[dict]:
    """Reader-facing announcement rows; the machine index still has one row per model.

    Full URL (including fragment), vendor and date identify the same announcement.
    Missing URLs are not enough evidence for merging unrelated records.
    """
    grouped = {}
    for i, r in enumerate(releases):
        url = r.get("url")
        key = (r.get("date"), r.get("vendor_id"), url) if url else (i,)
        article = grouped.setdefault(key, {**r, "models": []})
        model = r.get("model")
        if model and model not in article["models"]:
            article["models"].append(model)
        if not article.get("title") and r.get("title"):
            article["title"] = r["title"]
    return list(grouped.values())


def _render_releases_page(
    docs_dir: Path,
    *,
    site_base: str,
    releases: list[dict],
    vendor_names: dict[str, str],
    reader_map: dict[tuple[str, str], tuple[str, str]],
    site_updated: str,
) -> dict:
    rel_path = "releases/"
    canonical = _abs_url(site_base, rel_path)
    by_month: dict[str, list[dict]] = {}
    vendor_counts: dict[str, int] = {}
    articles = _release_articles(releases)
    for r in articles:
        month = (r.get("date") or "")[:7] or "未知日期"
        by_month.setdefault(month, []).append(r)
        vid = r.get("vendor_id", "")
        if vid:
            vendor_counts[vid] = vendor_counts.get(vid, 0) + 1

    months = sorted(by_month.keys(), reverse=True)
    month_pills = "".join(
        f'<a href="#m-{_esc(m)}">{_esc(m)}（{len(by_month[m])}）</a>'
        for m in months[:14]
    )

    sections_html: list[str] = []
    for m in months:
        rows_html: list[str] = []
        for r in by_month[m]:
            vid = r.get("vendor_id", "")
            brand = r.get("brand") or vendor_names.get(vid, vid)
            models = r["models"]
            title = r.get("title", "") or "、".join(models)
            url = _safe_href(r.get("url", ""))
            r_href, _langs = _reader_href("../", reader_map, vid, r.get("url", ""))
            title_link = (
                f'<a href="{_esc(url)}" target="_blank" rel="noopener noreferrer">{_esc(title)}</a>'
                if url else _esc(title)
            )
            sub_parts = [
                f'<span>{_esc(r.get("date", ""))}</span>',
                f'<a href="../vendors/{_esc(vid)}/">{_esc(brand)}</a>' if vid else f'<span>{_esc(brand)}</span>',
            ]
            if len(models) != 1 or models[0].strip() != title.strip():
                sub_parts.extend(f'<span class="pill ok">{_esc(model)}</span>' for model in models)
            if r_href:
                sub_parts.append(f'<a href="{_esc(r_href)}">阅读全文</a>')
            rows_html.append(
                f'<li><div class="item-title">{title_link}</div>'
                f'<div class="item-sub">{" ".join(sub_parts)}</div></li>'
            )
        sections_html.append(
            f'<section class="card" id="m-{_esc(m)}">'
            f'<h2>{_esc(m)}（{len(by_month[m])} 篇发布公告）</h2>'
            f'<ul class="item-list" role="list">{"".join(rows_html)}</ul>'
            f'</section>'
        )

    latest_date = releases[0]["date"] if releases else site_updated
    desc = (
        f"持续追踪第一方原厂大模型发布时间线（共 {len(releases)} 个模型、{len(articles)} 篇发布公告，覆盖 {len(vendor_counts)} 家原厂，"
        "严格排除云/推理平台第三方托管上新与下线弃用公告），附官方原文直链与双语全文阅读。"
    )
    body = f"""
<section class="hero">
  <h1>第一方原厂大模型发布雷达</h1>
  <p class="lede">仅收录模型原厂官方首发公告，排除云平台/推理服务第三方上新、客座博客与竞品对比文章，并按时间正序去重保留首发日期。</p>
  <div class="meta-row">
    <span class="pill ok">共 {len(articles)} 篇发布公告 · {len(releases)} 个模型</span>
    <span class="pill">覆盖 {len(vendor_counts)} 家厂商</span>
    <span>最近发布：{ _esc(latest_date or '暂无') }</span>
  </div>
  <div class="jump-pills">{month_pills}</div>
</section>
{"".join(sections_html) or '<section class="card"><p>暂无原厂模型发布记录。</p></section>'}
"""
    item_list = [
        {
            "@type": "ListItem",
            "position": idx,
            "name": f"{r.get('brand', '')} {'、'.join(r['models'])} - {r.get('title', '')}".strip(" -"),
            "url": _safe_href(r.get("url", ""), canonical),
        }
        for idx, r in enumerate(articles[:30], 1)
    ]
    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": "第一方原厂大模型发布雷达",
            "description": desc,
            "url": canonical,
            "inLanguage": "zh-CN",
            **({"dateModified": site_updated} if site_updated else {}),
            "mainEntity": {"@type": "ItemList", "itemListElement": item_list},
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首页", "item": _abs_url(site_base, "")},
                {"@type": "ListItem", "position": 2, "name": "模型发布雷达", "item": canonical},
            ],
        },
    ]
    html_text = _render_shell(
        title="第一方原厂大模型发布时间线（2026 LLM 发布雷达）· free-llm-intel",
        description=desc,
        canonical_url=canonical,
        root_rel="../",
        active_nav="releases",
        breadcrumbs=[("首页", "../"), ("模型发布雷达", "")],
        body_html=body,
        json_ld=json_ld,
        site_base=site_base,
    )
    changed = _write_if_changed(docs_dir / "releases" / "index.html", html_text)
    return {
        "files": 1,
        "changed": int(changed),
        "sitemap": [{"loc": canonical, "lastmod": latest_date, "priority": "0.9"}],
    }


def _parse_frontmatter_dict(md: str) -> dict[str, str]:
    m = _FRONTMATTER_RE.match(md or "")
    if not m:
        return {}
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        out[k.strip()] = v.strip()
    return out


def _collect_all_digests(docs_dir: Path, digest_issues: list[dict]) -> list[dict]:
    """Combine active digest_issues with any older historical .md files on disk."""
    by_key: dict[tuple[str, str], dict] = {}
    for issue in digest_issues:
        key = (issue["kind"], issue["period"])
        by_key[key] = dict(issue)

    digests_root = docs_dir / "digests"
    for kind in ("weekly", "monthly"):
        kdir = digests_root / kind
        if not kdir.is_dir():
            continue
        for md_path in sorted(kdir.glob("*.md")):
            period = md_path.stem
            if (kind, period) in by_key:
                continue
            md_text = md_path.read_text(encoding="utf-8")
            fm = _parse_frontmatter_dict(md_text)
            title = fm.get("title") or f"{period} LLM 情报{'周报' if kind == 'weekly' else '月报'}"
            by_key[(kind, period)] = {
                "kind": kind,
                "period": period,
                "title": title,
                "start": fm.get("start", ""),
                "end": fm.get("end", ""),
                "updated": fm.get("updated", fm.get("end", "")),
                "status": fm.get("status", "closed"),
                "curator": fm.get("curator", "none"),
                "counts": {
                    "changes": int(fm.get("changes", 0) or 0),
                    "releases": int(fm.get("releases", 0) or 0),
                    "articles": int(fm.get("articles", 0) or 0),
                    "selected": int(fm.get("selected", 0) or 0),
                },
                "path": f"digests/{kind}/{period}.md",
                "summary": "",
                "markdown": md_text,
            }

    issues = list(by_key.values())
    issues.sort(key=lambda i: (0 if i["kind"] == "weekly" else 1, i["period"]), reverse=True)
    return issues


def _render_digests_pages(
    docs_dir: Path,
    *,
    site_base: str,
    digest_issues: list[dict],
    site_updated: str,
) -> dict:
    all_issues = _collect_all_digests(docs_dir, digest_issues)
    weekly = sorted([i for i in all_issues if i["kind"] == "weekly"], key=lambda i: i["period"], reverse=True)
    monthly = sorted([i for i in all_issues if i["kind"] == "monthly"], key=lambda i: i["period"], reverse=True)

    changed = 0
    files = 0
    sitemap_entries: list[dict] = []

    def _issue_list_html(rows: list[dict]) -> str:
        items: list[str] = []
        for r in rows:
            c = r.get("counts") or {}
            stats_bits = []
            if c.get("changes"):
                stats_bits.append(f"{c['changes']} 条额度与政策变化")
            if c.get("releases"):
                stats_bits.append(f"{c['releases']} 条发布公告")
            if c.get("selected"):
                stats_bits.append(f"{c['selected']} 篇精选")
            stats = " · ".join(stats_bits) or "动态速览"
            href = f"{r['kind']}/{r['period']}/"
            summary = r.get("summary") or _truncate(_plain(_FRONTMATTER_RE.sub("", r.get("markdown", ""))), 120)
            items.append(
                f'<li><div class="item-title"><a href="{_esc(href)}">{_esc(r["title"])}</a></div>'
                f'<div class="item-sub"><span>{_esc(r.get("start", ""))} 至 {_esc(r.get("end", ""))}</span>'
                f'<span class="pill">{_esc(stats)}</span></div>'
                f'<div class="item-sub">{_esc(summary)}</div></li>'
            )
        return f'<ul class="item-list" role="list">{"".join(items)}</ul>' if items else "<p>暂无归档。</p>"

    idx_canonical = _abs_url(site_base, "digests/")
    idx_desc = (
        f"LLM 周报与月报（周报 {len(weekly)} 期、月报 {len(monthly)} 期）："
        "记录额度与政策变化、模型发布和实用文章。"
    )
    idx_body = f"""
<section class="hero">
  <h1>LLM 情报周报 / 月报归档</h1>
  <p class="lede">每周一更新上周周报，每月 1 日更新上月月报。</p>
  <div class="actions-row">
    <a class="btn primary" href="../feeds/llm-weekly.xml">周报 RSS</a>
    <a class="btn" href="../feeds/llm-monthly.xml">月报 RSS</a>
    <a class="btn" href="../digest.html">浏览各期</a>
  </div>
</section>
<section class="card">
  <h2>周报归档（{len(weekly)} 期）</h2>
  {_issue_list_html(weekly)}
</section>
<section class="card">
  <h2>月报归档（{len(monthly)} 期）</h2>
  {_issue_list_html(monthly)}
</section>
"""
    idx_json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": "LLM 情报周报 / 月报归档",
            "description": idx_desc,
            "url": idx_canonical,
            "inLanguage": "zh-CN",
            **({"dateModified": site_updated} if site_updated else {}),
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首页", "item": _abs_url(site_base, "")},
                {"@type": "ListItem", "position": 2, "name": "周报与月报", "item": idx_canonical},
            ],
        },
    ]
    idx_html = _render_shell(
        title="LLM 情报周报与月报归档 · free-llm-intel",
        description=idx_desc,
        canonical_url=idx_canonical,
        root_rel="../",
        active_nav="digests",
        breadcrumbs=[("首页", "../"), ("周报与月报", "")],
        body_html=idx_body,
        json_ld=idx_json_ld,
        site_base=site_base,
    )
    if _write_if_changed(docs_dir / "digests" / "index.html", idx_html):
        changed += 1
    files += 1
    sitemap_entries.append({"loc": idx_canonical, "lastmod": site_updated, "priority": "0.9"})

    for group in (weekly, monthly):
        for idx, issue in enumerate(group):
            kind = issue["kind"]
            period = issue["period"]
            rel_path = f"digests/{kind}/{period}/"
            canonical = _abs_url(site_base, rel_path)
            raw_md = _FRONTMATTER_RE.sub("", issue.get("markdown") or "", count=1).lstrip()
            body_rendered = _markdown_to_html(issue.get("markdown") or "", skip_first_h1=True)
            if kind == "monthly":
                body_rendered = re.sub(
                    r"<h2>(附录：[^<]+)</h2>([\s\S]*?)(?=<h2>|<p>订阅：|$)",
                    r'<details class="digest-appendix"><summary>\1</summary>\2</details>',
                    body_rendered)

            prev_issue = group[idx + 1] if idx + 1 < len(group) else None
            next_issue = group[idx - 1] if idx > 0 else None
            nav_bits = []
            if prev_issue:
                nav_bits.append(f'<a class="btn" href="../{ _esc(prev_issue["period"]) }/">← 上一期：{ _esc(prev_issue["period"]) }</a>')
            if next_issue:
                nav_bits.append(f'<a class="btn" href="../{ _esc(next_issue["period"]) }/">下一期：{ _esc(next_issue["period"]) } →</a>')
            nav_bits.append('<a class="btn" href="../../">全部期数</a>')

            desc = issue.get("summary") or _truncate(_plain(raw_md), 150) or issue["title"]
            md_filename = f"../{period}.md"

            page_body = f"""
<article class="card">
  <header>
    <h1 style="margin:0 0 var(--sp-8);font-size:var(--fs-2xl);line-height:1.28">{_esc(issue["title"])}</h1>
    <div class="actions-row">
      <button type="button" class="btn primary" data-copy-md="{_esc(md_filename)}">复制 Markdown</button>
      <a class="btn" href="{_esc(md_filename)}" target="_blank" rel="noopener noreferrer">打开 Markdown</a>
      <a class="btn" href="../../../digest.html?kind={_esc(kind)}&amp;period={_esc(period)}">浏览各期</a>
      <a class="btn" href="../../../feeds/llm-{_esc(kind)}.xml">{"周报" if kind == "weekly" else "月报"} RSS</a>
    </div>
  </header>
  <hr style="border:0;border-top:1px solid var(--line);margin:var(--sp-16) 0">
  <div class="prose">
    {body_rendered}
  </div>
  <div class="actions-row" style="margin-top:var(--sp-24);padding-top:var(--sp-16);border-top:1px solid var(--line)">
    {"".join(nav_bits)}
  </div>
</article>
"""
            json_ld = [
                {
                    "@context": "https://schema.org",
                    "@type": "Article",
                    "headline": issue["title"],
                    "description": desc,
                    "url": canonical,
                    "inLanguage": "zh-CN",
                    **({"datePublished": issue["end"]} if _is_iso_date(issue.get("end")) else {}),
                    **({"dateModified": issue["updated"]} if _is_iso_date(issue.get("updated")) else {}),
                    "author": {"@type": "Organization", "name": "free-llm-intel"},
                    "publisher": {"@type": "Organization", "name": SITE_NAME, "url": _abs_url(site_base, "")},
                    "mainEntityOfPage": canonical,
                },
                {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "首页", "item": _abs_url(site_base, "")},
                        {"@type": "ListItem", "position": 2, "name": "周报与月报", "item": idx_canonical},
                        {"@type": "ListItem", "position": 3, "name": issue["title"], "item": canonical},
                    ],
                },
            ]
            page_html = _render_shell(
                title=f"{issue['title']} · free-llm-intel",
                description=desc,
                canonical_url=canonical,
                root_rel="../../../",
                active_nav="digests",
                breadcrumbs=[("首页", "../../../"), ("周报与月报", "../../"), (issue["title"], "")],
                body_html=page_body,
                json_ld=json_ld,
                og_type="article",
                site_base=site_base,
            )
            if _write_if_changed(docs_dir / "digests" / kind / period / "index.html", page_html):
                changed += 1
            files += 1
            sitemap_entries.append({
                "loc": canonical,
                "lastmod": issue.get("updated") or site_updated,
                "priority": "0.8",
            })

    return {"files": files, "changed": changed, "sitemap": sitemap_entries, "all_issues": all_issues}


def _render_changes_page(
    docs_dir: Path,
    *,
    site_base: str,
    changes: list[dict],
    vendor_names: dict[str, str],
    site_updated: str,
) -> dict:
    canonical = _abs_url(site_base, "changes/")
    sorted_changes = sorted(changes, key=lambda c: (c.get("date", ""), c.get("vendor_id", "")), reverse=True)
    rows_html: list[str] = []
    for e in sorted_changes:
        vid = e.get("vendor_id", "")
        brand = e.get("brand") or vendor_names.get(vid, vid)
        summary = e.get("summary") or "政策 / 额度调整"
        diffs = e.get("diffs") or []
        diff_html = ""
        if diffs:
            diff_items = "".join(
                f"<li><code>{_esc(field)}</code>：{_esc(_plain(change))}</li>"
                for field, change in diffs
            )
            diff_html = f'<ul class="diff-list">{diff_items}</ul>'
        meta = e.get("event_metadata") or {}
        events = meta.get("events") or []
        labels = {"usage_terms": "费用与使用规则", "service_access": "模型与接口"}
        event_items = []
        for event in events:
            label = labels.get(event.get("type"))
            if not label:
                continue
            effective = event.get("effective") or {}
            when = effective.get("text") or " ".join(
                effective.get(k, "") for k in ("date", "time", "timezone") if effective.get(k)
            )
            timing = f" · 时间：{_esc(when)}" if when else ""
            status = {"announced": " · 当次已公告", "uncertain": " · 待核实"}.get(event.get("status"), "")
            sources = list(dict.fromkeys(meta["evidence"][i]["url"] for i in event["evidence_refs"]))
            links = " ".join(
                f'<a href="{_esc(url)}" rel="noopener noreferrer">官方依据{(" " + str(i + 1)) if i else ""} ↗</a>'
                for i, url in enumerate(sources)
            )
            event_items.append(
                f'<div style="margin-block:var(--sp-6)">'
                f'<div style="color:var(--fg);overflow-wrap:anywhere">{_esc(event["summary"])}</div>'
                f'<div class="item-sub">{_esc(label)}{timing}{status} {links}</div></div>'
            )
        original = f'<div class="item-sub" style="color:var(--fg)">{_esc(summary)}</div>{diff_html}'
        content = (
            '<div>' + "".join(event_items) + '</div>'
            '<details><summary>查看完整历史记录</summary>' + original + '</details>'
            if event_items else original
        )
        v_link = f'<a href="../vendors/{_esc(vid)}/">{_esc(brand)}</a>' if vid else _esc(brand)
        rows_html.append(
            f'<li>'
            f'<div class="item-title">{_esc(e.get("date", ""))} · {v_link}</div>'
            f'{content}'
            f'</li>'
        )
    latest = sorted_changes[0]["date"] if sorted_changes else site_updated
    desc = (
        f"汇总每日自动巡检核实的大模型厂商政策、定价、限速与免费额度异动记录（共 {len(sorted_changes)} 条），"
        "按费用与使用规则、模型与接口分类，展示核实结果和官方依据，保留原来的字段对比。"
    )
    body = f"""
<section class="hero">
  <h1>LLM 厂商额度与接入变化</h1>
  <p class="lede">每日自动比对各厂商官方定价页、限速文档与活动页快照，经逐字证据核验的价格、额度、限速、模型及接口变化；历史观察不表示当前仍有效。</p>
  <div class="meta-row">
    <span class="pill warn">共 {len(sorted_changes)} 条核实异动</span>
    <span>最近变化：{_esc(latest or '暂无')}</span>
  </div>
  <div class="actions-row">
    <a class="btn primary" href="../feeds/llm-intel-changes.xml">订阅政策变化 RSS</a>
    <a class="btn" href="../?tab=changes">筛选费用规则或模型接口</a>
  </div>
</section>
<section class="card">
  <h2>完整变化时间线</h2>
  <ul class="item-list" role="list">{"".join(rows_html) or '<li>暂无记录。</li>'}</ul>
</section>
"""
    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": "LLM 厂商额度与接入变化",
            "description": desc,
            "url": canonical,
            "inLanguage": "zh-CN",
            **({"dateModified": latest} if latest else {}),
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首页", "item": _abs_url(site_base, "")},
                {"@type": "ListItem", "position": 2, "name": "额度与接入变化", "item": canonical},
            ],
        },
    ]
    html_text = _render_shell(
        title="LLM 厂商政策、定价与免费额度异动时间线 · free-llm-intel",
        description=desc,
        canonical_url=canonical,
        root_rel="../",
        active_nav="changes",
        breadcrumbs=[("首页", "../"), ("额度与接入变化", "")],
        body_html=body,
        json_ld=json_ld,
        site_base=site_base,
    )
    changed = _write_if_changed(docs_dir / "changes" / "index.html", html_text)
    return {
        "files": 1,
        "changed": int(changed),
        "sitemap": [{"loc": canonical, "lastmod": latest, "priority": "0.9"}],
    }


def _dated_articles(intel) -> list:
    arts = [a for a in (getattr(intel, "all_news_articles", []) or []) if getattr(a, "date", "")]
    arts.sort(key=lambda a: (getattr(a, "date", ""), getattr(a, "url", "")), reverse=True)
    return arts


def _render_vendor_pages(
    docs_dir: Path,
    *,
    site_base: str,
    feeds_base: str,
    intel_list: list,
    quotas: dict,
    releases: list[dict],
    changes: list[dict],
    native_feed_vendors: set[str],
    reader_map: dict[tuple[str, str], tuple[str, str]],
    site_updated: str,
    clean_removed: bool,
) -> dict:
    intel_by_id = {intel.vendor_id: intel for intel in intel_list if getattr(intel, "vendor_id", "")}
    quota_rows = list(quotas.get("vendors") or [])
    quota_by_id = {row["id"]: row for row in quota_rows if row.get("id")}

    all_ids: list[str] = [row["id"] for row in quota_rows if row.get("id")]
    for intel in intel_list:
        vid = getattr(intel, "vendor_id", "")
        if vid and vid not in quota_by_id and vid not in all_ids:
            all_ids.append(vid)

    releases_by_vid: dict[str, list[dict]] = {}
    for r in releases:
        releases_by_vid.setdefault(r.get("vendor_id", ""), []).append(r)

    changes_by_vid: dict[str, list[dict]] = {}
    for c in sorted(changes, key=lambda x: x.get("date", ""), reverse=True):
        changes_by_vid.setdefault(c.get("vendor_id", ""), []).append(c)

    part_groups: dict[int, list[dict]] = {}
    for row in quota_rows:
        part_groups.setdefault(int(row.get("part", 0) or 0), []).append(row)

    news_tracked_cards: list[str] = []
    tracked_count = 0
    for vid in all_ids:
        intel = intel_by_id.get(vid)
        dated = _dated_articles(intel) if intel else []
        if not dated:
            continue
        tracked_count += 1
        qrow = quota_by_id.get(vid, {})
        name = qrow.get("name") or (getattr(intel, "brand", "") if intel else vid)
        latest = dated[0].date
        is_native = vid in native_feed_vendors
        badge = '<span class="pill">官网有 RSS</span>' if is_native else '<span class="pill ok">本站自建 RSS</span>'
        rss_file = docs_dir / "feeds" / f"llm-news-{vid}.xml"
        rss_link = f' · <a href="../feeds/llm-news-{_esc(vid)}.xml">RSS</a>' if rss_file.exists() else ""
        news_tracked_cards.append(
            f'<div class="card" style="margin:0;padding:var(--sp-16)">'
            f'<div style="display:flex;justify-content:space-between;gap:var(--sp-8);align-items:center">'
            f'<a class="item-title" href="{_esc(vid)}/">{_esc(name)}</a>{badge}'
            f'</div>'
            f'<div class="item-sub"><span>{len(dated)} 篇归档</span><span>最新 {_esc(latest)}</span>{rss_link}</div>'
            f'</div>'
        )

    part_sections: list[str] = []
    for part_no in (1, 2, 3, 4, 0):
        rows = part_groups.get(part_no) or []
        if not rows:
            continue
        items = []
        for row in rows:
            vid = row["id"]
            intel = intel_by_id.get(vid)
            dated = _dated_articles(intel) if intel else []
            extra = []
            if dated:
                extra.append(f"{len(dated)} 篇动态")
            if row.get("openai_compat") and (row["openai_compat"] or {}).get("base_url"):
                extra.append("OpenAI 兼容")
            if row.get("reviewed"):
                extra.append(f"核查 {row['reviewed']}")
            meta = f'<span class="pill">{" · ".join(extra)}</span>' if extra else ""
            items.append(
                f'<li><div class="item-title"><a href="{_esc(vid)}/">{_esc(row["name"])}</a> {meta}</div>'
                f'<div class="item-sub">{_esc(_truncate(_plain(row.get("free_quota") or "见厂商档案"), 110))}</div></li>'
            )
        part_sections.append(
            f'<section class="card">'
            f'<h2>{PART_NAMES.get(part_no, "其他")}（{len(rows)} 家）</h2>'
            f'<ul class="item-list" role="list">{"".join(items)}</ul>'
            f'</section>'
        )

    idx_canonical = _abs_url(site_base, "vendors/")
    idx_desc = (
        f"收录 {len(all_ids)} 家 LLM 与 AI 开发平台情报档案，其中 {tracked_count} 家持续追踪官方博客/更新日志"
        "（含无官方 RSS 厂商的自建中英订阅源）、第一方发布历史、政策异动与可核实免费额度。"
    )
    idx_body = f"""
<section class="hero">
  <h1>LLM 厂商情报与免费额度档案目录</h1>
  <p class="lede">每家厂商独立汇总官方动态归档、自建 RSS 订阅地址、模型首发时间线、历史政策异动及可核实免费额度快照。</p>
  <div class="meta-row">
    <span class="pill ok">{tracked_count} 家持续追踪官方动态</span>
    <span class="pill">{len(all_ids)} 家收录平台档案</span>
    <span>数据更新：{_esc(site_updated or '暂无')}</span>
  </div>
</section>
<section class="card">
  <h2>持续追踪官方动态与更新日志的厂商（{tracked_count} 家）</h2>
  <div class="grid-3">{"".join(news_tracked_cards) or "<p>暂无动态源。</p>"}</div>
</section>
{"".join(part_sections)}
"""
    idx_json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": "LLM 厂商情报与免费额度档案目录",
            "description": idx_desc,
            "url": idx_canonical,
            "inLanguage": "zh-CN",
            **({"dateModified": site_updated} if site_updated else {}),
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首页", "item": _abs_url(site_base, "")},
                {"@type": "ListItem", "position": 2, "name": "厂商情报", "item": idx_canonical},
            ],
        },
    ]
    idx_html = _render_shell(
        title=f"LLM 厂商情报与官方更新日志档案（{len(all_ids)} 家平台）· free-llm-intel",
        description=idx_desc,
        canonical_url=idx_canonical,
        root_rel="../",
        active_nav="vendors",
        breadcrumbs=[("首页", "../"), ("厂商情报", "")],
        body_html=idx_body,
        json_ld=idx_json_ld,
        site_base=site_base,
    )
    changed = int(_write_if_changed(docs_dir / "vendors" / "index.html", idx_html))
    files = 1
    sitemap_entries: list[dict] = [{"loc": idx_canonical, "lastmod": site_updated, "priority": "0.9"}]

    # A merged vendor remains a compatibility entry, not a tracked vendor or
    # an extra sitemap row. Only retain exact safe historical IDs declared by
    # a current profile. Never re-key the historical event/article data.
    merged_vendors = {}
    for row in quota_rows:
        for legacy in row.get("merged_vendors", []):
            old_id = legacy.get("id", "")
            if re.fullmatch(r"[a-zA-Z0-9_-]+", old_id) and old_id not in all_ids:
                merged_vendors.setdefault(old_id, (row["id"], legacy.get("name") or old_id))
    valid_vendor_dirs = set(all_ids) | set(merged_vendors)
    if clean_removed and (docs_dir / "vendors").is_dir():
        for child in (docs_dir / "vendors").iterdir():
            if child.is_dir() and child.name not in valid_vendor_dirs:
                shutil.rmtree(child)

    feeds_dir = docs_dir / "feeds"
    for vid in all_ids:
        qrow = quota_by_id.get(vid, {})
        intel = intel_by_id.get(vid)
        name = qrow.get("name") or (getattr(intel, "brand", "") if intel else vid)
        homepage = _safe_href(qrow.get("homepage") or (getattr(intel, "homepage", "") if intel else ""))
        part_no = int(qrow.get("part", 0) or 0)
        part_name = PART_NAMES.get(part_no, "LLM 平台")
        dated_arts = _dated_articles(intel) if intel else []
        v_releases = releases_by_vid.get(vid, [])
        legacy_ids = [old_id for old_id, (target, _name) in merged_vendors.items() if target == vid]
        v_changes = sorted([c for old_id in (vid, *legacy_ids)
                            for c in changes_by_vid.get(old_id, [])],
                           key=lambda c: c.get("date", ""), reverse=True)

        rss_zh_exists = (feeds_dir / f"llm-news-{vid}.xml").exists()
        rss_en_exists = (feeds_dir / f"llm-news-{vid}.en.xml").exists()
        is_native = vid in native_feed_vendors

        dates_for_v = [d for d in (
            qrow.get("reviewed", ""),
            qrow.get("profile_updated", ""),
            dated_arts[0].date if dated_arts else "",
            v_releases[0]["date"] if v_releases else "",
            v_changes[0]["date"] if v_changes else "",
        ) if _is_iso_date(d)]
        v_lastmod = max(dates_for_v) if dates_for_v else site_updated

        hero_links: list[str] = []
        if homepage:
            hero_links.append(f'<a class="btn primary" href="{_esc(homepage)}" target="_blank" rel="noopener noreferrer">访问官方网站</a>')
        for label, link_url in (qrow.get("links") or [])[:4]:
            safe_l = _safe_href(link_url)
            if safe_l:
                hero_links.append(f'<a class="btn" href="{_esc(safe_l)}" target="_blank" rel="noopener noreferrer">{_esc(label)}</a>')

        rss_block = ""
        if rss_zh_exists or (intel and getattr(intel, "news_pages", [])):
            rss_lines = []
            if rss_zh_exists:
                zh_abs = f"{feeds_base.rstrip('/')}/llm-news-{vid}.xml" if feeds_base else _abs_url(site_base, f"feeds/llm-news-{vid}.xml")
                rss_lines.append(
                    f'<div class="code-box"><span>中文 RSS</span>'
                    f'<code id="rss-zh-{_esc(vid)}">{_esc(zh_abs)}</code>'
                    f'<button type="button" class="btn" data-copy-target="rss-zh-{_esc(vid)}">复制地址</button>'
                    f'<a class="btn" href="../../feeds/llm-news-{_esc(vid)}.xml">打开 XML</a></div>'
                )
            if rss_en_exists:
                en_abs = f"{feeds_base.rstrip('/')}/llm-news-{vid}.en.xml" if feeds_base else _abs_url(site_base, f"feeds/llm-news-{vid}.en.xml")
                rss_lines.append(
                    f'<div class="code-box"><span>英文 RSS</span>'
                    f'<code id="rss-en-{_esc(vid)}">{_esc(en_abs)}</code>'
                    f'<button type="button" class="btn" data-copy-target="rss-en-{_esc(vid)}">复制地址</button>'
                    f'<a class="btn" href="../../feeds/llm-news-{_esc(vid)}.en.xml">打开 XML</a></div>'
                )
            if is_native:
                rss_note = "官网提供原生 RSS，本站同步提供标题汉化与全文镜像"
            elif rss_zh_exists and rss_en_exists:
                rss_note = "官网未提供 RSS，本站每日自动抓取并自建中英双语 RSS"
            else:
                rss_note = "官网未提供 RSS，本站每日自动抓取并自建 RSS"
                if rss_zh_exists:
                    rss_note += "（中文）"
                elif rss_en_exists:
                    rss_note += "（英文）"
            rss_block = (
                f'<section class="card"><h2>官方动态 RSS 订阅</h2>'
                f'<p style="margin:0 0 var(--sp-8);color:var(--muted);font-size:var(--fs-sm)">{_esc(rss_note)}</p>'
                f'{"".join(rss_lines)}</section>'
            )

        news_block = ""
        if dated_arts:
            art_items = []
            for a in dated_arts[:30]:
                t_zh = getattr(a, "display_title", "") or getattr(a, "zh_title", "") or getattr(a, "title", "")
                t_orig = getattr(a, "title", "")
                a_url = _safe_href(getattr(a, "link", "") or getattr(a, "url", ""))
                r_href, _langs = _reader_href("../../", reader_map, vid, getattr(a, "url", ""))
                link_html = f'<a href="{_esc(a_url)}" target="_blank" rel="noopener noreferrer">{_esc(t_zh)}</a>' if a_url else _esc(t_zh)
                sub = [f"<span>{_esc(a.date)}</span>"]
                if t_orig and t_orig != t_zh:
                    sub.append(f"<span>{_esc(t_orig)}</span>")
                if r_href:
                    sub.append(f'<a href="{_esc(r_href)}">阅读全文</a>')
                art_items.append(
                    f'<li><div class="item-title">{link_html}</div>'
                    f'<div class="item-sub">{" ".join(sub)}</div></li>'
                )
            news_block = (
                f'<section class="card"><h2>最新官方动态与更新日志（共 {len(dated_arts)} 篇，展示最近 {min(len(dated_arts), 30)} 篇）</h2>'
                f'<ul class="item-list" role="list">{"".join(art_items)}</ul></section>'
            )

        rel_block = ""
        if v_releases:
            rel_items = []
            v_articles = _release_articles(v_releases)
            for r in v_articles:
                r_url = _safe_href(r.get("url", ""))
                r_title = r.get("title") or "、".join(r["models"])
                t_html = f'<a href="{_esc(r_url)}" target="_blank" rel="noopener noreferrer">{_esc(r_title)}</a>' if r_url else _esc(r_title)
                rel_items.append(
                    f'<li><div class="item-title">{t_html}</div>'
                    f'<div class="item-sub"><span>{_esc(r.get("date", ""))}</span>'
                    + ("" if len(r["models"]) == 1 and r["models"][0].strip() == r_title.strip()
                       else "".join(f'<span class="pill ok">{_esc(model)}</span>' for model in r["models"]))
                    + '</div></li>'
                )
            rel_block = (
                f'<section class="card"><h2>第一方原厂模型发布记录（{len(v_articles)} 篇公告 · {len(v_releases)} 个模型）</h2>'
                f'<ul class="item-list" role="list">{"".join(rel_items)}</ul></section>'
            )

        chg_block = ""
        if v_changes:
            chg_items = []
            for c in v_changes:
                diffs = c.get("diffs") or []
                diff_html = ""
                if diffs:
                    diff_html = '<ul class="diff-list">' + "".join(
                        f"<li><code>{_esc(f)}</code>：{_esc(_plain(v))}</li>" for f, v in diffs
                    ) + "</ul>"
                original_vendor = c.get("vendor_id", "")
                prefix = f'{_esc(c.get("brand") or original_vendor)}（并入前） · ' if original_vendor != vid else ""
                chg_items.append(
                    f'<li><div class="item-title">{_esc(c.get("date", ""))} · {prefix}{_esc(c.get("summary") or "政策调整")}</div>'
                    f'{diff_html}</li>'
                )
            chg_block = (
                f'<section class="card"><h2>政策与免费额度历史异动（{len(v_changes)} 条）</h2>'
                f'<ul class="item-list" role="list">{"".join(chg_items)}</ul></section>'
            )

        quota_block = ""
        if qrow:
            fm_list = qrow.get("free_models") or []
            if isinstance(fm_list, str):
                fm_list = [fm_list] if fm_list else []
            caveats = qrow.get("tier_caveats") or []
            if isinstance(caveats, str):
                caveats = [caveats] if caveats else []
            compat = qrow.get("openai_compat") or {}
            compat_html = ""
            if isinstance(compat, dict) and compat.get("base_url"):
                compat_html = (
                    f'<h3>OpenAI 兼容接入</h3>'
                    f'<div class="code-box"><span>Base URL</span>'
                    f'<code id="compat-{_esc(vid)}">{_esc(compat["base_url"])}</code>'
                    f'<button type="button" class="btn" data-copy-target="compat-{_esc(vid)}">复制端点</button></div>'
                    + (f'<p style="font-size:var(--fs-sm);color:var(--muted)">推荐模型：<code>{_esc(compat.get("models", ""))}</code></p>' if compat.get("models") else "")
                )
            quota_evidence = " · ".join(f'<a href="{_esc(url)}">{_esc(label)}</a>' for label, url in _official_links(qrow))
            quota_block = f"""
<section class="card">
  <h2>当前官方免费额度与计费快照</h2>
  <div class="meta-row" style="margin-top:0;margin-bottom:var(--sp-12)">
    <span class="pill">{_esc(SIGNUP_LABELS.get(qrow.get("signup", ""), "见官方说明"))}</span>
{'<span class="pill ok">已确认免绑卡</span>' if qrow.get("no_card") is True else ""}
{f'<span>档案事实更新：{_esc(qrow["profile_updated"])}</span>' if qrow.get("profile_updated") and qrow["profile_updated"] > qrow.get("reviewed", "") else ""}
    {f'<span>最近核查：{_esc(qrow["reviewed"])}</span>' if qrow.get("reviewed") else ''}
  </div>
  <p><strong>账户额度：</strong>{_inline_html(qrow.get("free_quota") or "见官方页面")}</p>
  {f'<p><strong>官方证据：</strong>{quota_evidence}</p>' if _official_links(qrow) else ""}
  {f'<p><strong>有效期：</strong>{_inline_html(qrow["validity"])}</p>' if qrow.get("validity") else ''}
  {f'<p><strong>前置条件：</strong>{_inline_html(qrow["preconditions"])}</p>' if qrow.get("preconditions") else ''}
  {f'<h3>免费模型与限速</h3><ul>{"".join(f"<li>{_inline_html(m)}</li>" for m in fm_list)}</ul>' if fm_list else ''}
  {f'<h3>防扣费与边界提醒</h3><ul>{"".join(f"<li>{_inline_html(c)}</li>" for c in caveats)}</ul>' if caveats else ''}
  {f'<p><strong>优惠与计费说明：</strong>{_inline_html(qrow["promotions"])}</p>' if qrow.get("promotions") else ''}
  {compat_html}
</section>
"""

        siblings = [r for r in (part_groups.get(part_no) or []) if r["id"] != vid][:8]
        sibling_html = ""
        if siblings:
            sib_links = "".join(f'<a href="../{_esc(r["id"])}/">{_esc(r["name"])}</a>' for r in siblings)
            sibling_html = f'<section class="card"><h2>同分区厂商情报（{_esc(part_name)}）</h2><div class="jump-pills">{sib_links}</div></section>'

        v_canonical = _abs_url(site_base, f"vendors/{vid}/")
        v_desc_bits = [f"{name} 官方情报页"]
        if dated_arts:
            v_desc_bits.append(f"追踪 {len(dated_arts)} 篇官方动态与更新日志")
        if v_releases:
            v_desc_bits.append(f"{len(v_releases)} 个第一方模型发布")
        if qrow.get("free_quota"):
            v_desc_bits.append(_truncate(_plain(qrow["free_quota"]), 90))
        v_desc = "；".join(v_desc_bits)

        v_body = f"""
<section class="hero">
  <h1>{_esc(name)} 官方情报、更新日志与免费额度</h1>
  <p class="lede">{_esc(part_name)} · 由 free-llm-intel 每日巡检官方页面并归档可核实信息。</p>
  <div class="meta-row">
    <span class="pill">{_esc(part_name)}</span>
    {f'<span class="pill ok">{len(dated_arts)} 篇官方动态</span>' if dated_arts else ''}
    {f'<span class="pill">{len(v_releases)} 个模型发布</span>' if v_releases else ''}
    {f'<span class="pill warn">{len(v_changes)} 条政策异动</span>' if v_changes else ''}
  </div>
  <div class="actions-row">{"".join(hero_links)}</div>
</section>
{quota_block}
{rss_block}
{news_block}
{rel_block}
{chg_block}
{sibling_html}
"""
        v_json_ld = [
            {
                "@context": "https://schema.org",
                "@type": "WebPage",
                "name": f"{name} 官方情报、更新日志与免费额度",
                "description": v_desc,
                "url": v_canonical,
                "inLanguage": "zh-CN",
                **({"dateModified": v_lastmod} if v_lastmod else {}),
            },
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "首页", "item": _abs_url(site_base, "")},
                    {"@type": "ListItem", "position": 2, "name": "厂商情报", "item": idx_canonical},
                    {"@type": "ListItem", "position": 3, "name": name, "item": v_canonical},
                ],
            },
        ]
        v_html = _render_shell(
            title=f"{name} 官方更新日志、RSS 订阅与免费 API 额度 · free-llm-intel",
            description=v_desc,
            canonical_url=v_canonical,
            root_rel="../../",
            active_nav="vendors",
            breadcrumbs=[("首页", "../../"), ("厂商情报", "../"), (name, "")],
            body_html=v_body,
            json_ld=v_json_ld,
            site_base=site_base,
        )
        if _write_if_changed(docs_dir / "vendors" / vid / "index.html", v_html):
            changed += 1
        files += 1
        sitemap_entries.append({
            "loc": v_canonical,
            "lastmod": v_lastmod,
            "priority": "0.7" if dated_arts else "0.6",
        })

    for old_id, (target, old_name) in merged_vendors.items():
        new_name = quota_by_id[target].get("name") or target
        target_path = f"../{target}/"
        body = (
            f'<section class="hero"><h1>{_esc(old_name)} 已并入 {_esc(new_name)}</h1>'
            '<p class="lede">旧档案入口保留。最新权益、官方动态与原名历史异动在现行档案统一维护，历史记录仍按当时品牌展示。</p>'
            f'<div class="actions-row"><a class="btn primary" href="{_esc(target_path)}">查看 {_esc(new_name)} 档案</a></div></section>'
        )
        alias_html = _render_shell(
            title=f"{old_name} 已并入 {new_name} · free-llm-intel",
            description=f"{old_name} 的现行档案已并入 {new_name}。", canonical_url=_abs_url(site_base, f"vendors/{target}/"),
            root_rel="../../", active_nav="vendors", breadcrumbs=[("首页", "../../"), ("厂商情报", "../"), (old_name, "")],
            body_html=body, json_ld=[], site_base=site_base,
        )
        if _write_if_changed(docs_dir / "vendors" / old_id / "index.html", alias_html):
            changed += 1
        files += 1
    return {
        "files": files,
        "changed": changed,
        "sitemap": sitemap_entries,
        "tracked_count": tracked_count,
        "total_vendors": len(all_ids),
    }


_RSS_FILTER_SCRIPT = r"""
<script>
(() => {
  const rows = Array.from(document.querySelectorAll("#rss-vendor-rows [data-rss-vendor]"));
  if (!rows.length) return;
  const panel = document.getElementById("rss-filters");
  const query = document.getElementById("rss-vendor-query");
  const source = document.getElementById("rss-source-filter");
  const results = document.getElementById("rss-results");
  const normalize = (value) => value.normalize("NFKC").trim().toLowerCase();
  const haystacks = rows.map((row) =>
    normalize(row.dataset.rssVendor + " " + row.querySelector("strong").textContent));
  function filter() {
    const keywords = normalize(query.value).split(/\s+/).filter(Boolean);
    let matches = 0;
    rows.forEach((row, index) => {
      const show = (!source.value || row.dataset.rssSource === source.value)
        && keywords.every((word) => haystacks[index].includes(word));
      row.hidden = !show;
      if (show) matches++;
    });
    results.textContent = matches ? "显示 " + matches + " 家厂商" : "未找到匹配的厂商。";
  }
  query.addEventListener("input", filter);
  source.addEventListener("change", filter);
  panel.hidden = false;
  results.hidden = false;
  filter();
})();
</script>
""".strip()


def _render_rss_page(
    docs_dir: Path,
    *,
    site_base: str,
    feeds_base: str,
    intel_list: list,
    native_feed_vendors: set[str],
    site_updated: str,
) -> dict:
    canonical = _abs_url(site_base, "rss/")
    feeds_dir = docs_dir / "feeds"
    base_f = feeds_base.rstrip("/") if feeds_base else _abs_url(site_base, "feeds")
    opml_url = f"{REPO_URL}/blob/main/llm-news-feeds.opml"

    core_feeds = [
        ("全厂商精选资讯（中文）", f"{base_f}/llm-news-all.xml", "../feeds/llm-news-all.xml", "只收资讯；完整服务公告和企业动态见单厂商源"),
        ("全厂商精选资讯（英文）", f"{base_f}/llm-news-all.en.xml", "../feeds/llm-news-all.en.xml", "精选资讯的英文镜像；完整动态见单厂商英文源"),
        ("免费额度与政策异动流", f"{base_f}/llm-intel-changes.xml", "../feeds/llm-intel-changes.xml", "仅推送官方页面确认的涨跌价、限流、赠额变化"),
        ("LLM 情报周报 RSS", f"{base_f}/llm-weekly.xml", "../feeds/llm-weekly.xml", "每周一更新上周总结、模型首发与精选文章"),
        ("LLM 情报月报 RSS", f"{base_f}/llm-monthly.xml", "../feeds/llm-monthly.xml", "次月 1 日更新月度全景汇总"),
    ]
    core_rows = "".join(
        f'<tr><td><strong>{_esc(name)}</strong><div style="color:var(--muted);font-size:var(--fs-xs)">{_esc(note)}</div></td>'
        f'<td class="rss-address-wide"><code>{_esc(abs_u)}</code></td>'
        f'<td><div class="cell-actions"><a class="btn" href="{_esc(rel_u)}">打开</a>'
        f'<button type="button" class="btn" data-copy-text="{_esc(abs_u)}">复制</button></div>'
        f'<details class="rss-address-mobile"><summary>查看订阅地址</summary><code>{_esc(abs_u)}</code></details></td></tr>'
        for name, abs_u, rel_u, note in core_feeds
    )

    vendor_rows: list[str] = []
    for intel in sorted(intel_list, key=lambda x: x.vendor_id):
        dated = _dated_articles(intel)
        if not dated:
            continue
        vid = intel.vendor_id
        zh_path = feeds_dir / f"llm-news-{vid}.xml"
        if not zh_path.exists():
            continue
        en_exists = (feeds_dir / f"llm-news-{vid}.en.xml").exists()
        zh_abs = f"{base_f}/llm-news-{vid}.xml"
        tag = '<span class="pill">官网有原生源</span>' if vid in native_feed_vendors else '<span class="pill ok">官网无 RSS · 本站自建</span>'
        en_cell = f' · <a href="../feeds/llm-news-{_esc(vid)}.en.xml">完整 EN</a>' if en_exists else ""
        selected_cell = (f' · <a href="../feeds/selected/llm-news-{_esc(vid)}.xml">精选中文</a>'
                         if (feeds_dir / "selected" / f"llm-news-{vid}.xml").is_file() else "")
        if (feeds_dir / "selected" / f"llm-news-{vid}.en.xml").is_file():
            selected_cell += f' · <a href="../feeds/selected/llm-news-{_esc(vid)}.en.xml">精选 EN</a>'
        source_status = "native" if vid in native_feed_vendors else "mirrored"
        vendor_rows.append(
            f'<tr data-rss-vendor="{_esc(vid)}" data-rss-source="{source_status}"><td><a href="../vendors/{_esc(vid)}/"><strong>{_esc(intel.brand or vid)}</strong></a> {tag}</td>'
            f'<td>{len(dated)} 篇 · {_esc(dated[0].date)}</td>'
            f'<td><div class="cell-actions"><a href="../feeds/llm-news-{_esc(vid)}.xml">完整中文</a>{en_cell}{selected_cell}'
            f'<button type="button" class="btn compact" data-copy-text="{_esc(zh_abs)}">复制地址</button></div></td></tr>'
        )

    desc = (
        f"LLM 厂商官方动态、大模型发布与免费额度变化 RSS 订阅中心（覆盖 {len(vendor_rows)} 家厂商单源与 OPML 一键导入），"
        "官方未提供 RSS 的厂商由本站每日自动抓取并自建全量订阅源。"
    )
    body = f"""
<section class="hero">
  <h1>LLM 官方情报 RSS / OPML 订阅中心</h1>
  <p class="lede">许多大模型厂商官网只放更新日志网页、不提供 RSS。本站每日自动巡检解析，为其补全标准 RSS 2.0 订阅源并附中文译文。</p>
  <div class="actions-row">
    <a class="btn primary" href="{_esc(opml_url)}" target="_blank" rel="noopener noreferrer">下载 OPML 全集</a>
    <a class="btn" href="../vendors/">按厂商浏览档案</a>
  </div>
</section>
<section class="card">
  <h2>核心聚合订阅源</h2>
  <div class="table-wrap" tabindex="0" role="region" aria-label="核心聚合订阅源"><table class="data"><thead><tr><th scope="col">订阅源</th><th scope="col">订阅地址</th><th scope="col">操作</th></tr></thead><tbody>{core_rows}</tbody></table></div>
</section>
<section class="card">
  <h2>单厂商官方动态 RSS（{len(vendor_rows)} 家）</h2>
  <search class="rss-filters" id="rss-filters" hidden>
    <label for="rss-vendor-query">搜索厂商<input id="rss-vendor-query" type="search" aria-controls="rss-vendor-rows" placeholder="输入厂商名称"></label>
    <label for="rss-source-filter">订阅源来源<select id="rss-source-filter" aria-controls="rss-vendor-rows">
      <option value="">全部来源</option>
      <option value="native">官网有原生源</option>
      <option value="mirrored">官网无 RSS · 本站自建</option>
    </select></label>
  </search>
  <p id="rss-results" class="rss-results" role="status" hidden></p>
  <div class="table-wrap" tabindex="0" role="region" aria-label="单厂商官方动态 RSS"><table class="data"><thead><tr><th scope="col">厂商与来源状态</th><th scope="col">归档 / 最新</th><th scope="col">订阅</th></tr></thead><tbody id="rss-vendor-rows">{"".join(vendor_rows) or '<tr><td colspan="3">暂无单厂商 RSS。</td></tr>'}</tbody></table></div>
</section>
"""
    json_ld = [
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": "LLM 官方情报 RSS / OPML 订阅中心",
            "description": desc,
            "url": canonical,
            "inLanguage": "zh-CN",
            **({"dateModified": site_updated} if site_updated else {}),
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首页", "item": _abs_url(site_base, "")},
                {"@type": "ListItem", "position": 2, "name": "RSS 订阅中心", "item": canonical},
            ],
        },
    ]
    html_text = _render_shell(
        title="LLM 官方博客与更新日志 RSS / OPML 订阅中心 · free-llm-intel",
        description=desc,
        canonical_url=canonical,
        root_rel="../",
        active_nav="rss",
        breadcrumbs=[("首页", "../"), ("RSS 订阅中心", "")],
        body_html=body,
        json_ld=json_ld,
        site_base=site_base,
        extra_scripts=_RSS_FILTER_SCRIPT,
    )
    changed = _write_if_changed(docs_dir / "rss" / "index.html", html_text)
    return {
        "files": 1,
        "changed": int(changed),
        "sitemap": [{"loc": canonical, "lastmod": site_updated, "priority": "0.9"}],
    }



_FREE_TIERS = frozenset({"permanent", "recurring", "onetime", "limited", "evaluation"})
_TIER_LABELS = {
    "permanent": ("常设免费层", "Standing free tier"),
    "recurring": ("周期免费额度", "Recurring free allowance"),
    "onetime": ("一次性试用", "One-time trial"),
    "limited": ("限时免费", "Limited-time offer"),
    "evaluation": ("非生产评估", "Evaluation only"),
}


def _official_links(row: dict) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    seen_urls: set[str] = set()
    for pair in list(row.get("links") or []):
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            continue
        label, url = pair
        if isinstance(url, str) and re.match(r"^https?://[^/\s]+", url, re.I) and url not in seen_urls:
            seen_urls.add(url)
            result.append((str(label), url))
    extra_evidence = [
        url for url in (row.get("evidence_urls") or [])
        if isinstance(url, str) and re.match(r"^https?://[^/\s]+", url, re.I) and url not in seen_urls
    ]
    for idx, url in enumerate(extra_evidence, 1):
        seen_urls.add(url)
        label = "本次档案更新证据" if len(extra_evidence) == 1 else f"本次档案更新证据 {idx}"
        result.append((label, url))
    return result


def _free_api_rows(quotas: dict, view: str = "all") -> list[dict]:
    """Fail closed: hosted model capability, free offer and source must all be verified."""
    result = []
    for row in quotas.get("vendors") or []:
        tiers = frozenset(row.get("tiers") or ()) & _FREE_TIERS
        if (row.get("model_api") is not True or not tiers
                or not _is_iso_date(row.get("reviewed"))
                or not row.get("free_quota") or not _official_links(row)):
            continue
        if view == "no-card" and row.get("no_card") is not True:
            continue
        if view == "recurring" and not tiers.intersection({"permanent", "recurring"}):
            continue
        result.append(row)
    return result


def _comparison_body(rows: list[dict], view: str, language: str, root_rel: str) -> str:
    en = language == "en"
    def tr(zh, english):
        return english if en else zh
    labels = {
        "all": tr("免费大模型 API 对比", "Free LLM API comparison"),
        "no-card": tr("免绑卡免费大模型 API", "Free LLM APIs without a credit card"),
        "recurring": tr("常设免费大模型 API", "LLM APIs with standing or recurring free tiers"),
    }
    prefix = f"{root_rel}en/" if en else root_rel
    tab_labels = {"all": tr("全部免费 API", "All free APIs"), "no-card": tr("免绑卡", "No credit card"), "recurring": tr("常设免费", "Recurring free tiers")}
    tabs = "".join(
        f'<a class="btn{" primary" if key == view else ""}"'
        + (' aria-current="page"' if key == view else "")
        + f' href="{_esc(prefix)}free-api/{suffix}">{_esc(tab_labels[key])}</a>'
        for key, suffix in (("all", ""), ("no-card", "no-card/"), ("recurring", "recurring/"))
    )
    descriptions = {
        "all": tr("仅比较已核实的托管模型推理 API 免费权益，包含常设、周期、试用、限免和非生产评估。",
                  "Compare hosted model inference APIs with documented free access: standing and recurring allowances, trials, limited-time offers and evaluation-only access."),
        "no-card": tr("仅列经官方证据明确不要求绑定付款方式的免费权益；仍可能需要账号、手机号或实名。",
                      "Only documented free access that does not require a payment method. An account, phone number or identity verification may still be required."),
        "recurring": tr("仅列常设免费层和真正免费的周期额度；开发评估限制单独标明，不将一次性赠金、限时活动或付费订阅附带额度算作常设免费。",
                        "Only standing free tiers or genuinely free recurring allowances. Evaluation-only access is explicitly labeled. Excludes one-time credits, short promotions and paid subscription allowances."),
    }
    cells = []
    for row in rows:
        vid, name, date = row["id"], row.get("name") or row["id"], row["reviewed"]
        tiers = [tier for tier in _TIER_LABELS if tier in (row.get("tiers") or ())
                 and (view != "recurring" or tier in {"permanent", "recurring", "evaluation"})]
        badges = "".join(f'<span class="pill ok">{_esc(_TIER_LABELS[tier][int(en)])}</span>' for tier in tiers)
        payment = (tr("确认免绑卡", "No payment method required") if row.get("no_card") is True else
                   tr("需绑卡 / 付款方式", "Payment method required") if row.get("signup") == "card" else
                   tr("绑卡条件见官方说明", "Payment method: check provider"))
        sources = " · ".join(
            f'<a href="{_esc(url)}" rel="noopener noreferrer">{_esc(tr(label, f"Official source {i}"))}</a>'
            for i, (label, url) in enumerate(_official_links(row), 1)
        )
        updated = row.get("profile_updated", "")
        updated_note = (f'<p>{tr("档案事实更新", "Profile facts updated")}: <time datetime="{_esc(updated)}">{_esc(updated)}</time></p>'
                        if _is_iso_date(updated) and updated > date else "")
        notes_lang = ' lang="zh-CN"' if en else ''
        notes = ""
        for field, label in (("validity", tr("有效期", "Validity")), ("preconditions", tr("前置条件", "Conditions"))):
            if row.get(field):
                notes += f'<p><strong>{label}:</strong> <span{notes_lang}>{_inline_html(row[field])}</span></p>'
        details = []
        for field, title in (("free_models", tr("模型与限速说明", "Model and rate-limit notes")),
                             ("tier_caveats", tr("计费与使用边界", "Billing and usage constraints"))):
            values = row.get(field) or []
            if isinstance(values, str):
                values = [values]
            if values:
                details.append(f'<p><strong>{title}</strong></p><ul{notes_lang}>' +
                               "".join(f"<li>{_inline_html(v)}</li>" for v in values) + "</ul>")
        if details:
            notes += f'<details><summary>{tr("展开模型、限速与计费说明", "Model, rate and billing details")}</summary>{"".join(details)}</details>'
        endpoint = (row.get("openai_compat") or {}).get("base_url")
        summary_value = row.get("summary_en") if en and row.get("summary_en") else row.get("summary")
        summary_lang = "" if en and row.get("summary_en") else notes_lang
        summary = (f'<p{summary_lang} class="item-title">{_inline_html(summary_value)}</p>'
                   if summary_value and summary_value != row["free_quota"] else "")
        compat = f'<p>{tr("OpenAI 兼容端点", "OpenAI-compatible endpoint")}: <code>{_esc(endpoint)}</code></p>' if endpoint else ""
        if view == "recurring":
            # A provider may have several kinds of offers. Never copy the full
            # profile into a view that promises only standing/recurring access.
            scoped = (row.get("recurring_summary") or {}).get("en" if en else "zh")
            offer = (f'<p class="item-title">{_inline_html(scoped)}</p>' if scoped else
                     f'<p>{tr("常设权益细节待复核，见官方来源。", "Standing offer details await verification; see official sources.")}</p>')
            details_html = (f'{offer}<p><a href="{_esc(root_rel)}vendors/{_esc(vid)}/">'
                            f'{tr("完整厂商档案与其他权益", "Full provider profile and other offers")}</a></p>{compat}')
        else:
            details_html = f'{summary}<p{notes_lang}>{_inline_html(row["free_quota"])}</p>{notes}{compat}'
        cells.append(f"""
<tr data-provider="{_esc(vid)}">
<td><strong><a href="{_esc(root_rel)}vendors/{_esc(vid)}/">{_esc(name)}</a></strong><div class="meta-row">{badges}</div></td>
<td><p>{payment}</p><p>{tr("最近核查", "Verified")}: <time datetime="{_esc(date)}">{_esc(date)}</time></p>{updated_note}{sources}</td>
<td>{details_html}</td></tr>""")
    note = tr("模型、地区、账户与用途可能有不同条件。免费不等于永久免费或无限量，不代表实际调用实测；使用前查看官方定价及账户限额。",
              "Limits depend on model, region, account and use case. Free does not mean unlimited or guaranteed forever. These are documented terms, not live inference tests. Check the provider pricing and account limits before use.")
    if en:
        note += " English summaries are source-matched; detailed notes are maintained in Chinese. If a source changes before its summary is retranslated, the original Chinese note is shown rather than stale English."
    empty = tr("暂无满足条件且证据充分的记录。", "No records currently meet the evidence and eligibility requirements.")
    table = "".join(cells) or f'<tr><td colspan="3">{empty}</td></tr>'
    return f"""
<section class="hero"><h1>{labels[view]}</h1><p class="lede">{descriptions[view]}</p>
<div class="meta-row"><span class="pill ok">{len(rows)} {tr("家符合条件", "eligible providers")}</span></div>
<div class="actions-row">{tabs}</div></section>
<section class="card"><h2>{tr("当前可核实权益", "Documented free access")}</h2>
<p>{note} <a href="{_esc(prefix)}methodology/">{tr("核查方法", "Methodology")}</a></p>
<div class="table-wrap" tabindex="0" role="region" aria-label="{_esc(tr("当前可核实权益", "Documented free access"))}"><table class="data"><thead><tr>
<th scope="col">{tr("平台与免费类型", "Provider and offer type")}</th>
<th scope="col">{tr("付款条件与证据", "Payment and evidence")}</th>
<th scope="col">{tr("权益、限额与适用条件", "Allowance, limits and conditions")}</th>
</tr></thead><tbody>{table}</tbody></table></div>
<p><a href="{_esc(root_rel)}?tab=quotas">{tr("查看全部平台与交互筛选", "Full provider catalogue and filters (中文)")}</a></p></section>"""


def _render_discovery_pages(
    docs_dir: Path, *, site_base: str, quotas: dict, intel_list: list,
    releases: list[dict], changes: list[dict], all_issues: list[dict],
) -> dict:
    """Source-linked entry points, not query-string SEO pages."""
    entries = []
    changed = 0
    def emit(rel, title, description, body, language, pair, lastmod="", active="free-api"):
        nonlocal changed
        canonical = _abs_url(site_base, rel)
        other = _abs_url(site_base, pair)
        lang_urls = {"zh-CN": other if language == "en" else canonical,
                     "en": canonical if language == "en" else other}
        lang_urls["x-default"] = lang_urls["zh-CN"]
        root_rel = "../" * rel.count("/")
        heading = title.split(" · ")[0]
        crumb = [("Home" if language == "en" else "首页", f"{root_rel}en/" if language == "en" else root_rel), (heading, "")]
        schema = {
            "@context": "https://schema.org", "@type": "CollectionPage" if active != "method" else "WebPage",
            "name": heading, "description": description, "url": canonical, "inLanguage": language,
            **({"dateModified": lastmod} if _is_iso_date(lastmod) else {}),
        }
        text = _render_shell(title=title, description=description, canonical_url=canonical,
            root_rel=root_rel, active_nav=active, breadcrumbs=crumb, body_html=body, json_ld=schema,
            site_base=site_base, language=language, alternates=lang_urls)
        changed += int(_write_if_changed(docs_dir / rel / "index.html", text))
        entries.append({"loc": canonical, "lastmod": lastmod})
    titles = {
        "all": ("免费大模型 API 对比：额度、限速与官方证据", "Free LLM API comparison: limits, trials and official sources"),
        "no-card": ("免绑卡免费大模型 API", "Free LLM APIs without a credit card"),
        "recurring": ("常设免费大模型 API 与周期额度", "LLM APIs with standing and recurring free tiers"),
    }
    for view, suffix in (("all", ""), ("no-card", "no-card/"), ("recurring", "recurring/")):
        rows = _free_api_rows(quotas, view)
        lastmod = max((max(r["reviewed"], r.get("profile_updated") or "") for r in rows), default="")
        zh_rel = f"free-api/{suffix}"
        en_rel = f"en/{zh_rel}"
        for language, rel, pair, title in (("zh-CN", zh_rel, en_rel, titles[view][0]),
                                            ("en", en_rel, zh_rel, titles[view][1])):
            desc = (f"{title}。{len(rows)} 家符合条件；附核查日期、适用条件及可复核的官方来源。"
                    if language == "zh-CN" else
                    f"{title}. {len(rows)} eligible providers, verification dates, conditions and official documentation.")
            emit(rel, f"{title} · Free LLM Intel", desc,
                 _comparison_body(rows, view, language, "../" * rel.count("/")), language, pair, lastmod)
    method_zh = """
<section class="hero"><h1>数据来源与核查方法</h1><p class="lede">Free LLM Intel 是独立开源情报项目，不是模型厂商或 API 转售商。</p></section>
<section class="card"><h2>如何巡检和核验</h2><ul class="item-list" role="list">
<li>每日巡检厂商官方博客、更新日志、产品与定价文档。官方 RSS 优先，无 RSS 的来源提供自建订阅。</li>
<li>免费额度依据官方公布的权益、期限、付款条件和适用模型；最近核查日和局部事实更新日分别记录。最近核查日不等于文章发布日期，也不代表实际模型调用测试。</li>
<li>仅列可核实的托管模型 API 权益。付费订阅的额度不属于免费；自托管权重、开发工具订阅和非模型服务另在厂商档案展示。</li>
<li>免绑卡和模型 API 能力使用明确确认的字段；缺证据不作肯定推断。未知期限不视为永久，账户和地区差异以官方控制台为准。</li>
<li>发布雷达区分原厂模型首发与第三方托管；历史政策变更保留原始时间和前后值。来源冲突或改版时保留不确定性，不用当日信息覆盖旧版本。</li>
</ul><h2>使用、纠错和来源</h2><p>中文精译和精选报告以官方原文为据，翻译可能存在误差。发现错漏请附官方链接通过 <a href="https://github.com/rockbenben/free-llm-intel/issues">GitHub Issues</a> 报告；源代码、数据和变更记录见 <a href="https://github.com/rockbenben/free-llm-intel">项目仓库</a>。项目不发行 API Key，不保证厂商免费权益持续存在。</p></section>"""
    method_en = """
<section class="hero"><h1>Sources and verification methodology</h1><p class="lede">Free LLM Intel is an independent open-source monitoring project, not an API provider or reseller.</p></section>
<section class="card"><h2>How we check the data</h2><ul class="item-list" role="list">
<li>Daily monitoring of official provider blogs, changelogs, product pages and pricing documentation. Prefer official RSS; supply a feed when a source has none.</li>
<li>Free-access records reflect documented allowance terms, expiry, payment conditions and model eligibility. A full review date and a factual patch date are tracked separately. A verification date is not the publication date or proof of a live inference test.</li>
<li>Compare documented hosted model inference API access. Paid subscription allowances are not free. Self-hosted weights, developer tools and non-model services remain in provider profiles.</li>
<li>No-card and hosted-model API eligibility require affirmative evidence; unknown is not yes. Unknown expiry is not permanent. Check your account for geographic and account-specific limits.</li>
<li>The release radar distinguishes first-party announcements from third-party hosting; historical policy changes keep their original dates and before/after values. Conflicting or revised sources are not silently retroactively rewritten.</li>
</ul><h2>Corrections and attribution</h2><p>Chinese translations and digests refer to linked original sources. Report errors with a source URL through <a href="https://github.com/rockbenben/free-llm-intel/issues">GitHub Issues</a>. Source code, data and change history are in the <a href="https://github.com/rockbenben/free-llm-intel">repository</a>. No API keys are distributed and free access is not guaranteed to continue.</p></section>"""
    emit("methodology/", "数据来源与核查方法 · Free LLM Intel", "官方来源、免费额度分类、时间核验与纠错方法。", method_zh, "zh-CN", "en/methodology/", active="method")
    emit("en/methodology/", "Sources and verification methodology · Free LLM Intel", "Official sources, free-tier eligibility, date verification and corrections.", method_en, "en", "methodology/", active="method")
    tracked = sum(bool(_dated_articles(i)) for i in intel_list)
    eligible = len(_free_api_rows(quotas))
    en_body = f"""
<section class="hero"><h1>Free LLM Intel: official AI news, model releases and free APIs</h1>
<p class="lede">An open-source project monitoring official provider sources daily. Find documented free model API access, follow first-party releases and policy changes, and subscribe to English RSS.</p>
<div class="meta-row"><span class="pill ok">{eligible} eligible free API providers</span><span class="pill">{tracked} monitored news sources</span><span class="pill">{len(releases)} first-party releases</span><span class="pill">{len(changes)} policy changes</span></div>
<div class="actions-row"><a class="btn primary" href="free-api/">Compare free APIs</a><a class="btn" href="../feeds/llm-news-all.en.xml">Subscribe to English RSS</a></div></section>
<section class="card"><h2>Find the right API or follow the ecosystem</h2><ul class="item-list" role="list">
<li><a href="free-api/">Free LLM APIs</a>: model inference access with verification dates, offer types and source links.</li>
<li><a href="free-api/no-card/">No-credit-card APIs</a>: only offers explicitly documented as not requiring payment details.</li>
<li><a href="free-api/recurring/">Standing and recurring free tiers</a>: excludes paid subscriptions and one-time trials.</li>
<li><a href="../releases/">First-party release timeline (中文)</a>: original announcement links.</li>
<li><a href="../changes/">Policy, rate and pricing changes (中文)</a>: historical before/after records.</li>
<li><a href="../digests/">{len(all_issues)} weekly and monthly digests (中文)</a> · <a href="../rss/">RSS subscription directory</a></li>
<li><a href="methodology/">Sources and verification methodology</a> · <a href="{REPO_URL}">GitHub repository</a> · <a href="../">中文站点</a></li></ul></section>
<section class="card"><h2>Data for developers and research tools</h2>
<p><a href="../feeds/quotas.json">Provider quota JSON</a> · <a href="../feeds/model-releases.json">Model release JSON</a> · <a href="../feeds/intel-changes.json">Policy changes JSON</a> · <a href="../llms.txt">Machine-readable navigation</a></p>
<p>Data is source-linked; detailed Chinese notes retain verification and caveats. We do not distribute API keys or claim that free tiers guarantee unlimited access.</p></section>"""
    emit("en/", "Free LLM Intel · Official AI news, model releases and free APIs", "Daily official LLM provider news, source-linked free API comparison, model release and policy history, English RSS.", en_body, "en", "", active="news")
    return {"files": len(entries), "changed": changed, "sitemap": entries}



def _render_geo_files(
    docs_dir: Path,
    *,
    site_base: str,
    intel_list: list,
    quotas: dict,
    releases: list[dict],
    changes: list[dict],
    all_issues: list[dict],
    native_feed_vendors: set[str],
    site_updated: str,
) -> dict:
    base = _abs_url(site_base, "")
    tracked_vendors = [i for i in intel_list if _dated_articles(i)]
    llms_txt = f"""# free-llm-intel · 中文 LLM 官方一手情报台

> 每日自动巡检各 LLM 厂商官方页面，提供可核实的官方动态归档、第一方原厂模型发布雷达、免费额度与政策异动时间线、精编周报/月报以及为无官方 RSS 厂商补全的自建双语订阅源。数据最新核实日期：{site_updated or 'unknown'}。

## 核心情报入口

- [免费大模型 API 对比]({base}free-api/): 仅收录有证据的托管模型 API 免费权益，区分常设、试用、评估和限免。
- [免绑卡 API]({base}free-api/no-card/): 仅收录明确不要求付款方式的免费权益。
- [常设免费 API]({base}free-api/recurring/): 排除付费订阅、一次性试用和限时活动。
- [核查方法与数据边界]({base}methodology/) · [English]({base}en/)
- [第一方原厂模型发布雷达]({base}releases/): 共 {len(releases)} 条原厂首发模型发布记录（严格排除第三方托管与下线公告）。
- [LLM 情报周报 / 月报]({base}digests/): 共 {len(all_issues)} 期，按 ISO 周与自然月收口的趋势总结、发布与工程精选。
- [政策与免费额度异动日志]({base}changes/): 共 {len(changes)} 条官方页核实的涨跌价、限速与免费层变化（改前 → 改后）。
- [厂商情报与额度档案（{quotas.get('count', len(tracked_vendors))} 家）]({base}vendors/): 每家厂商独立情报页（官方动态 + RSS + 发布记录 + 免费额度快照）。
- [RSS / OPML 订阅中心]({base}rss/): 覆盖 {len(tracked_vendors)} 家持续追踪厂商的中文/英文单源与聚合流。
- [交互式动态台与额度筛选器]({base}): 全量搜索厂商动态、异动字段与免绑卡/OpenAI 兼容筛选。

## 给 AI 检索与 Agent 的完整简报

- [完整结构化文本简报（llms-full.txt）]({base}llms-full.txt): 单次读取即可获取最新周报/月报、近期原厂模型首发、近期政策异动与常设免费 API 清单。

## 机器可读 JSON / RSS 数据源

- [第一方模型发布 JSON]({base}feeds/model-releases.json)
- [政策与额度异动 JSON]({base}feeds/intel-changes.json)
- [免费额度快照 JSON]({base}feeds/quotas.json)
- [周报 / 月报索引 JSON]({base}feeds/digests.json)
- [厂商索引 JSON]({base}feeds/vendors.json)
- [情报周报 RSS]({base}feeds/llm-weekly.xml)
- [政策异动 RSS]({base}feeds/llm-intel-changes.xml)
- [全厂商精选资讯 RSS]({base}feeds/llm-news-all.xml)
"""

    full_lines = [
        "# free-llm-intel · LLM 官方一手情报简报（GEO Full Context）",
        "",
        f"- 站点地址：{base}",
        f"- 最新数据日期：{site_updated or 'unknown'}",
        f"- 收录规模：{quotas.get('count', 0)} 家平台档案 / {len(tracked_vendors)} 家持续追踪官方动态 / {len(releases)} 条第一方模型首发 / {len(changes)} 条政策异动 / {len(all_issues)} 期周报月报",
        "- 核实原则：仅采信官方页面可复核事实；模型发布雷达严格只收第一方原厂首发。",
        "",
        "## 一、最新周报与月报摘要",
        "",
    ]
    recent_weekly = [i for i in all_issues if i["kind"] == "weekly"][:2]
    recent_monthly = [i for i in all_issues if i["kind"] == "monthly"][:1]
    for issue in recent_weekly + recent_monthly:
        issue_url = f"{base}digests/{issue['kind']}/{issue['period']}/"
        full_lines.append(f"### {issue['title']}（{issue.get('start', '')} ~ {issue.get('end', '')}）")
        full_lines.append(f"链接：{issue_url}")
        raw_body = _FRONTMATTER_RE.sub("", issue.get("markdown") or "", count=1).strip()
        for ln in raw_body.splitlines():
            if ln.startswith("# "):
                continue
            full_lines.append(ln)
        full_lines.append("")

    full_lines += ["## 二、近期第一方原厂模型发布（最新 40 篇公告）", ""]
    for r in _release_articles(releases)[:40]:
        vid = r.get("vendor_id", "")
        full_lines.append(
            f"- {r.get('date', '')} | {r.get('brand', vid)} | {'、'.join(r['models'])} | "
            f"{r.get('title', '')} | 官方：{r.get('url', '')} | 厂商档案：{base}vendors/{vid}/"
        )
    full_lines.append("")

    full_lines += ["## 三、近期政策、定价与免费额度异动（最新 30 条）", ""]
    sorted_changes = sorted(changes, key=lambda c: (c.get("date", ""), c.get("vendor_id", "")), reverse=True)
    for c in sorted_changes[:30]:
        vid = c.get("vendor_id", "")
        fields = "、".join(f for f, _v in (c.get("diffs") or [])[:5])
        suffix = f"（变更：{fields}）" if fields else ""
        full_lines.append(
            f"- {c.get('date', '')} | {c.get('brand', vid)}：{c.get('summary', '')}{suffix} | 档案：{base}vendors/{vid}/"
        )
    full_lines.append("")

    full_lines += ["## 四、常设免费模型 API 摘要（不含一次性赠额与付费订阅）", ""]
    for row in _free_api_rows(quotas, "recurring"):
        vid = row["id"]
        compat = (row.get("openai_compat") or {}).get("base_url") or ""
        compat_note = f" | OpenAI兼容: {compat}" if compat else ""
        summary = (row.get("recurring_summary") or {}).get("zh") or "常设权益细节待复核，见官方来源。"
        date_note = f"最近核查 {row['reviewed']}"
        updated = row.get("profile_updated", "")
        if _is_iso_date(updated) and updated > row["reviewed"]:
            date_note += f" | 档案事实更新 {updated}"
        full_lines.append(
            f"- {row['name']}（{SIGNUP_LABELS.get(row.get('signup', ''), '')}）："
            f"{_plain(summary)}{compat_note} | {date_note} | {base}vendors/{vid}/"
        )
    full_lines.append("")

    full_lines += ["## 五、持续追踪官方动态厂商与自建 RSS 清单", ""]
    for intel in sorted(tracked_vendors, key=lambda x: x.vendor_id):
        vid = intel.vendor_id
        arts = _dated_articles(intel)
        mode = "官网有RSS(本站镜像)" if vid in native_feed_vendors else "官网无RSS(本站自建)"
        full_lines.append(
            f"- {intel.brand or vid}（{vid}，{mode}，{len(arts)}篇，最新 {arts[0].date}）："
            f"档案 {base}vendors/{vid}/ | RSS {base}feeds/llm-news-{vid}.xml"
        )

    llms_full_txt = "\n".join(full_lines).rstrip() + "\n"
    c1 = _write_if_changed(docs_dir / "llms.txt", llms_txt)
    c2 = _write_if_changed(docs_dir / "llms-full.txt", llms_full_txt)
    return {"files": 2, "changed": int(c1) + int(c2)}


def _render_robots_and_sitemap(
    docs_dir: Path,
    *,
    site_base: str,
    sitemap_entries: list[dict],
) -> dict:
    sitemap_url = _abs_url(site_base, "sitemap.xml") if _normalize_site_base(site_base) else ""
    robots_lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: Googlebot",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: Bingbot",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: OAI-SearchBot",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: GPTBot",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: Claude-SearchBot",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: ClaudeBot",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: ChatGPT-User",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: Claude-User",
        "Allow: /",
        "Disallow: /articles/",
        "",
        "User-agent: PerplexityBot",
        "Allow: /",
        "Disallow: /articles/",
    ]
    if sitemap_url:
        robots_lines += ["", f"Sitemap: {sitemap_url}"]
    robots_txt = "\n".join(robots_lines) + "\n"

    urlset = ET.Element("urlset", {"xmlns": "http://www.sitemaps.org/schemas/sitemap/0.9"})
    seen_locs: set[str] = set()
    for entry in sitemap_entries:
        loc = entry["loc"]
        if loc in seen_locs or "/articles/" in loc or "?" in loc:
            continue
        seen_locs.add(loc)
        url_el = ET.SubElement(urlset, "url")
        ET.SubElement(url_el, "loc").text = loc
        if _is_iso_date(entry.get("lastmod")):
            ET.SubElement(url_el, "lastmod").text = entry["lastmod"]
        if entry.get("priority"):
            ET.SubElement(url_el, "priority").text = entry["priority"]
    ET.indent(urlset, space="  ")
    # The custom hostname is served by a separate EdgeOne deployment. Bind
    # the sitemap to the exact static pages and home view data, so a notifier
    # can prove the live origin has caught up even on same-day edits.
    from urllib.parse import urlsplit
    base_path = urlsplit(_abs_url(site_base, "")).path
    proof_paths = set()
    for loc in seen_locs:
        path = urlsplit(loc).path
        if path.startswith(base_path):
            rel = path[len(base_path):].strip("/")
            proof_paths.add(f"{rel}/index.html" if rel else "index.html")
    proof_paths.update(f"feeds/{name}" for name in ("articles.json", "vendors.json", "intel-changes.json", "quotas.json"))
    digest = hashlib.sha256()
    for rel in sorted(proof_paths):
        file = docs_dir / rel
        if file.is_file():
            digest.update(rel.encode("utf-8") + b"\0" + file.read_text(encoding="utf-8").encode("utf-8") + b"\0")
    sitemap_xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                   + f'<!-- content-sha256: {digest.hexdigest()} -->\n'
                   + ET.tostring(urlset, encoding="unicode") + "\n")

    c1 = _write_if_changed(docs_dir / "robots.txt", robots_txt)
    c2 = _write_if_changed(docs_dir / "sitemap.xml", sitemap_xml)
    return {"files": 2, "changed": int(c1) + int(c2), "sitemap_urls": len(seen_locs)}


def _replace_marker_block(text: str, begin_marker: str, end_marker: str, replacement: str) -> str:
    b_idx = text.find(begin_marker)
    e_idx = text.find(end_marker)
    if b_idx < 0 or e_idx < 0 or e_idx <= b_idx:
        return text
    after_begin = b_idx + len(begin_marker)
    return text[:after_begin] + "\n" + replacement + "\n" + text[e_idx:]


def _update_index_html_markers(
    docs_dir: Path,
    *,
    site_base: str,
    intel_list: list,
    quotas: dict,
    releases: list[dict],
    changes: list[dict],
    all_issues: list[dict],
    site_updated: str,
) -> bool:
    index_path = docs_dir / "index.html"
    if not index_path.exists():
        return False
    original = index_path.read_text(encoding="utf-8")
    if JSONLD_BEGIN not in original and SNAPSHOT_BEGIN not in original:
        return False

    canonical = _abs_url(site_base, "")
    tracked_count = sum(1 for i in intel_list if _dated_articles(i))
    json_ld = _json_ld_tag([
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": SITE_NAME,
            "url": canonical,
            "inLanguage": "zh-CN",
            "description": "每日自动巡检官方页的中文 LLM 一手情报台：官方动态聚合、第一方原厂模型发布雷达、政策与免费额度异动、周报月报与自建 RSS。",
        },
        {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": "LLM 厂商动态 · 模型发布 · 免费额度情报台",
            "url": canonical,
            "inLanguage": "zh-CN",
            **({"dateModified": site_updated} if site_updated else {}),
        },
    ])

    # Match the default interactive news view; full vendor archives retain every item.
    hidden_notices: set[tuple[str, str]] = set()
    try:
        index = json.loads((docs_dir / "feeds" / "articles.json").read_text(encoding="utf-8"))
        fields = index.get("fields", [])
        if all(field in fields for field in ("vendor", "url", "kind")):
            vendor_i, url_i, kind_i = (fields.index(field) for field in ("vendor", "url", "kind"))
            hidden_notices = {(row[vendor_i], row[url_i]) for row in index.get("articles", [])
                              if len(row) > max(vendor_i, url_i, kind_i) and row[kind_i] in ("service", "company")}
    except (OSError, ValueError, TypeError):
        pass
    recent_articles: list[tuple[str, str, str, str, str]] = []
    for intel in intel_list:
        vid = getattr(intel, "vendor_id", "")
        brand = getattr(intel, "brand", "") or vid
        for a in _dated_articles(intel):
            if (vid, getattr(a, "url", "")) in hidden_notices:
                continue
            title = getattr(a, "display_title", "") or getattr(a, "zh_title", "") or getattr(a, "title", "")
            a_url = _safe_href(getattr(a, "link", "") or getattr(a, "url", ""))
            recent_articles.append((a.date, vid, brand, title, a_url))
    recent_articles.sort(key=lambda row: (row[0], row[1], row[4]), reverse=True)

    article_lis = "".join(
        f'<li><span>{_esc(day)}</span> · '
        f'<a href="vendors/{_esc(vid)}/">{_esc(brand)}</a>：'
        + (f'<a href="{_esc(a_url)}" rel="noopener noreferrer">{_esc(title)}</a>' if a_url else _esc(title))
        + "</li>"
        for day, vid, brand, title, a_url in recent_articles[:20]
    ) or "<li>暂无动态条目</li>"

    snapshot_html = (
        "<noscript>\n"
        f'  <section aria-label="最新厂商动态">\n'
        f"    <p>最新厂商动态（核实截至 {_esc(site_updated or '最新')} · "
        f"{tracked_count} 家官方动态 · {len(releases)} 个原厂发布 · "
        f"{len(changes)} 条政策异动 · {quotas.get('count', 0)} 家档案）：</p>\n"
        f"    <ul>{article_lis}</ul>\n"
        '    <p>静态情报入口：<a href="releases/">模型发布雷达</a> · '
        '<a href="digests/">周报与月报</a> · '
        '<a href="changes/">政策异动</a> · '
        '<a href="vendors/">厂商档案</a> · '
        '<a href="rss/">RSS 中心</a> · '
        '<a href="free-api/">免费 API 对比</a> · <a href="methodology/">核查方法</a> · <a href="en/" lang="en">English</a> · '
        '<a href="llms.txt">llms.txt</a></p>\n'
        "  </section>\n"
        "</noscript>"
    )

    updated = _replace_marker_block(original, JSONLD_BEGIN, JSONLD_END, json_ld)
    updated = _replace_marker_block(updated, SNAPSHOT_BEGIN, SNAPSHOT_END, snapshot_html)
    return _write_if_changed(index_path, updated)


def build_static_site(
    docs_dir: Path,
    *,
    site_base: str,
    feeds_base: str,
    intel_list: list,
    quotas: dict,
    releases: list[dict],
    changes: list[dict],
    digest_issues: list[dict],
    native_feed_vendors: set[str] | None = None,
    article_reader_map: dict[tuple[str, str], tuple[str, str]] | None = None,
    clean_removed: bool = True,
) -> dict:
    """Build all static SEO/GEO pages and artifacts inside `docs_dir`."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    native_set = set(native_feed_vendors or ())
    reader_map = _load_article_reader_map(docs_dir, intel_list, article_reader_map)
    site_updated = _compute_site_updated(intel_list, quotas, releases, changes, digest_issues)
    vendor_names = {row["id"]: row.get("name", row["id"]) for row in (quotas.get("vendors") or []) if row.get("id")}
    for intel in intel_list:
        if getattr(intel, "vendor_id", "") and intel.vendor_id not in vendor_names:
            vendor_names[intel.vendor_id] = getattr(intel, "brand", "") or intel.vendor_id

    rel_res = _render_releases_page(
        docs_dir, site_base=site_base, releases=releases,
        vendor_names=vendor_names, reader_map=reader_map, site_updated=site_updated,
    )
    dig_res = _render_digests_pages(
        docs_dir, site_base=site_base, digest_issues=digest_issues, site_updated=site_updated,
    )
    chg_res = _render_changes_page(
        docs_dir, site_base=site_base, changes=changes,
        vendor_names=vendor_names, site_updated=site_updated,
    )
    ven_res = _render_vendor_pages(
        docs_dir, site_base=site_base, feeds_base=feeds_base,
        intel_list=intel_list, quotas=quotas, releases=releases,
        changes=changes, native_feed_vendors=native_set,
        reader_map=reader_map, site_updated=site_updated,
        clean_removed=clean_removed,
    )
    rss_res = _render_rss_page(
        docs_dir, site_base=site_base, feeds_base=feeds_base,
        intel_list=intel_list, native_feed_vendors=native_set, site_updated=site_updated,
    )
    geo_res = _render_geo_files(
        docs_dir, site_base=site_base, intel_list=intel_list, quotas=quotas,
        releases=releases, changes=changes, all_issues=dig_res["all_issues"],
        native_feed_vendors=native_set, site_updated=site_updated,
    )

    comparison_res = _render_discovery_pages(
        docs_dir, site_base=site_base, quotas=quotas, intel_list=intel_list,
        releases=releases, changes=changes, all_issues=dig_res["all_issues"],
    )
    sitemap_entries = (
        [{"loc": _abs_url(site_base, ""), "lastmod": site_updated, "priority": "1.0"}]
        + rel_res["sitemap"]
        + dig_res["sitemap"]
        + chg_res["sitemap"]
        + ven_res["sitemap"]
        + rss_res["sitemap"]
        + comparison_res["sitemap"]
    )
    idx_changed = _update_index_html_markers(
        docs_dir, site_base=site_base, intel_list=intel_list, quotas=quotas,
        releases=releases, changes=changes, all_issues=dig_res["all_issues"],
        site_updated=site_updated,
    )
    frame_changes = _sync_interactive_frames(docs_dir)
    crawl_res = _render_robots_and_sitemap(
        docs_dir, site_base=site_base, sitemap_entries=sitemap_entries,
    )

    total_files = (
        rel_res["files"] + dig_res["files"] + chg_res["files"]
        + ven_res["files"] + rss_res["files"] + geo_res["files"] + crawl_res["files"] + comparison_res["files"]
    )
    total_changed = (
        rel_res["changed"] + dig_res["changed"] + chg_res["changed"]
        + ven_res["changed"] + rss_res["changed"] + geo_res["changed"] + comparison_res["changed"]
        + crawl_res["changed"] + int(idx_changed) + frame_changes
    )
    return {
        "static_pages": total_files,
        "static_changed": total_changed,
        "sitemap_urls": crawl_res["sitemap_urls"],
        "site_updated": site_updated,
    }
