"""Normalize the official public Hunyuan research Markdown, without flattening TeX.

The upstream endpoint supplies author text rather than rendered MathJax glyphs.
Known formatting wrappers are converted; unknown interactive blocks fail closed
so an article is never declared complete while hidden panels are missing.
"""
from __future__ import annotations

import ast
import html
import re
import tomllib
from urllib.parse import urlsplit


def _image(url: str, label: str) -> str:
    url = html.unescape(url).strip()
    if urlsplit(url).scheme != "https" or not urlsplit(url).hostname:
        raise ValueError("unverified image URL")
    return f"![{label}]({url})"


def _compact_callout(match: re.Match) -> str:
    inside = match.group(1)
    items = re.findall(r"<li(?:\s[^>]*)?>([\s\S]*?)</li>", inside)
    if not items:
        raise ValueError("empty callout")
    result = []
    for item in items:
        item = re.sub(r"<strong(?:\s[^>]*)?>|</strong>", "**", item)
        item = re.sub(r"<span(?:\s[^>]*)?>|</span>", "", item)
        if re.search(r"</?(?:div|span|strong|ul|li|img)\b", item, re.I):
            raise ValueError("unknown callout markup")
        result.append("- " + " ".join(html.unescape(item).split()))
    return "\n".join(result)


def _http_link(url: str, label: str) -> str:
    url = url.strip()
    u = urlsplit(url)
    if u.scheme != "https" or not u.hostname or re.search(r"[\s<>)]", url):
        raise ValueError("invalid official resource URL")
    return f"[{label.replace('[', '(').replace(']', ')')}]({url})"


def _fields(value: dict, allowed: set[str], required: set[str] = frozenset()) -> None:
    if not isinstance(value, dict) or set(value) - allowed or required - set(value):
        raise ValueError("unverified component fields")


def _media_text(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("structured media text needs explicit conversion")
    if not value.lstrip().startswith("[{type:"):
        return value.strip()
    # Publisher serializes a text/link array in JavaScript-literal notation.
    # Quote only known object keys outside quoted strings; literal_eval never executes code.
    tokens = re.compile(r"('(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\")|\b(type|content|url)\s*:")
    if len(value) > 50000:
        raise ValueError("oversized structured media text")
    literal = tokens.sub(lambda m: m[1] if m[1] is not None else repr(m[2]) + ":", value)
    pieces = ast.literal_eval(literal)
    if not isinstance(pieces, list) or not pieces or len(pieces) > 100:
        raise ValueError("invalid media text array")
    result = []
    for part in pieces:
        if isinstance(part, dict) and part.get("type") == "text":
            _fields(part, {"type", "content"}, {"type", "content"})
            result.append(part["content"])
        elif isinstance(part, dict) and part.get("type") == "link":
            _fields(part, {"type", "content", "url"}, {"type", "content", "url"})
            result.append(_http_link(part["url"], part["content"]))
        else:
            raise ValueError("unknown media text item")
    return "".join(result).strip()


def _media(item: dict) -> str:
    _fields(item, {"type", "media_src", "poster", "description", "title", "href", "footer", "alt"}, {"media_src"})
    url = item["media_src"]
    kind = item.get("type")
    suffix = urlsplit(url).path.lower().rsplit(".", 1)[-1]
    if not kind:
        kind = "video" if suffix in {"mp4", "webm", "mov"} else "image" if suffix in {"png", "jpg", "jpeg", "webp", "svg", "gif"} else ""
    title = item.get("title", "").strip()
    parts = [f"**{title}**"] if title else []
    if kind == "video":
        if item.get("poster"):
            parts.append(_image(item["poster"], (title or "官方演示") + "预览图"))
        parts.append(_http_link(url, "观看原始视频"))
    elif kind == "image":
        parts.append(_image(url, title or item.get("alt", "").strip() or "官方图表"))
    else:
        raise ValueError("unknown media type")
    for key in ("description", "footer"):
        if item.get(key):
            text = _media_text(item[key])
            if re.match(r"(?i)^Prompt\s*[:：]", text):
                # Keep example prompts author-visible, not article-level headings.
                text = "\n".join("> " + line if line else ">" for line in text.splitlines())
            parts.append(text)
    if item.get("href"):
        parts.append(_http_link(item["href"], "打开官方演示"))
    return "\n\n".join(parts)


def _quote_prompt(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("unexpected example prompt type")
    return "\n".join("> " + line if line else ">" for line in value.strip().splitlines())


def expand_interactive_source(source: str, *, title: str, date: str) -> str:
    """Expand verified author panels into ordinary Markdown, never execute their contents.

    All tabs and media items are included, not just the interactive component's
    default active panel. New component names or fields require explicit review.
    """
    def replace(m):
        name, data = m[1], tomllib.loads(m[2])
        if name == "space":
            _fields(data, {"height"}, {"height"})
            return ""
        if name == "coverCard":
            _fields(data, {"date", "title", "type", "media_src", "poster", "image_alt", "imageMarginTop", "imageMarginBottom", "imageWidth", "aspectRatio", "mediaWidth", "mediaMarginTop", "mediaMarginBottom", "videoLoop"}, {"date", "title", "media_src"})
            match = re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日", data["date"])
            if not match or f"{int(match[1]):04d}-{int(match[2]):02d}-{int(match[3]):02d}" != date or re.sub(r"\s+", "", data["title"]).replace("：", ":") != re.sub(r"\s+", "", title).replace("：", ":"):
                raise ValueError("cover article identity differs")
            item = {k: data[k] for k in ("type", "media_src", "poster") if k in data}
            item["title"] = ""  # reader already displays verified title and date
            result = _media(item)
            if result.startswith("![官方图表]"):
                result = result.replace("![官方图表]", "![" + title.replace('[', '(').replace(']', ')') + "封面]", 1)
            return "\n\n" + result + "\n\n"
        if name == "buttonGroupCard":
            _fields(data, {"buttons", "style"}, {"buttons"})
            if "style" in data:
                _fields(data["style"], {"margin"})
            links = []
            for b in data["buttons"]:
                _fields(b, {"text", "icon", "url"}, {"text", "url"})
                links.append("- " + _http_link(b["url"], b["text"]))
            return "\n\n" + "\n".join(links) + "\n\n"
        if name == "tabContentCard":
            _fields(data, {"tabs", "buttonType"}, {"tabs"})
            result = []
            for tab in data["tabs"]:
                _fields(tab, {"label", "name", "data", "description"}, {"label", "name", "data"})
                value = tab["data"]
                result.append("**" + tab["label"].strip() + "**")
                if tab.get("description"):
                    result.append(_media_text(tab["description"]))
                if tab["name"] == "VideoList":
                    _fields(value, {"items", "footer"}, {"items"})
                    result.extend(_media(item) for item in value["items"])
                    if value.get("footer"):
                        if not isinstance(value["footer"], str):
                            raise ValueError("structured footer needs explicit conversion")
                        result.append(_quote_prompt(value["footer"]))
                elif tab["name"] == "TabInfoCard":
                    _fields(value, {"logo", "label", "nickname", "role", "content"}, {"content"})
                    attribution = " · ".join(value.get(k, "").strip() for k in ("label", "role", "nickname") if value.get(k, "").strip())
                    if attribution:
                        result.append(attribution)
                    result.append(value["content"].strip())
                elif tab["name"] == "TranslationEvaluation":
                    _fields(value, {"content"}, {"content"})
                    result.append(value["content"].strip())
                elif tab["name"] == "ModelCompareCard":
                    _fields(value, {"systemPrompt", "userInput", "models"}, {"systemPrompt", "userInput", "models"})
                    result.extend(("**系统提示词**", _quote_prompt(value["systemPrompt"]), "**用户输入**", _quote_prompt(value["userInput"])))
                    for model in value["models"]:
                        _fields(model, {"name", "logo", "content"}, {"name", "content"})
                        result.extend(("**" + model["name"].strip() + "**", model["content"].strip()))
                elif tab["name"] == "DocChatCard":
                    _fields(value, {"files", "userInput", "model"}, {"files", "userInput", "model"})
                    result.append("**示例文件**")
                    files = []
                    for file in value["files"]:
                        _fields(file, {"name", "type", "file_src"}, {"name", "file_src"})
                        files.append("- " + _http_link(file["file_src"], file["name"]))
                    result.append("\n".join(files))
                    model = value["model"]
                    _fields(model, {"name", "logo", "content"}, {"name", "content"})
                    result.extend(("**用户输入**", _quote_prompt(value["userInput"]), "**" + model["name"].strip() + "**", model["content"].strip()))
                elif tab["name"] == "TabCompareCard":
                    _fields(value, {"prompt", "panels"}, {"prompt", "panels"})
                    result.extend(("**示例问题**", _quote_prompt(value["prompt"])))
                    for panel in value["panels"]:
                        _fields(panel, {"title", "logo", "content"}, {"title", "content"})
                        result.extend(("**" + panel["title"].strip() + "**", panel["content"].strip()))
                else:
                    raise ValueError("unverified tab component: " + tab["name"])
            return "\n\n" + "\n\n".join(result) + "\n\n"
        if name == "testimonialSlider":
            _fields(data, {"ariaLabel", "contentEmptyText", "countLabelTemplate", "countMinDigits", "countSeparator", "defaultActivePage", "emptyText", "items", "itemsPerPage", "loop", "mobileItemsPerPage", "nextLabel", "previousLabel", "showCount"}, {"items"})
            result = []
            for item in data["items"]:
                _fields(item, {"logo", "brandName", "content", "authorName", "authorTitle"}, {"brandName", "content"})
                brand = item["brandName"].strip()
                attribution = " · ".join(dict.fromkeys(item.get(k, "").strip() for k in ("authorName", "authorTitle") if item.get(k, "").strip() and item[k].strip() != brand))
                result.append("**" + brand + "**" + (" · " + attribution if attribution else ""))
                result.append(item["content"].strip())
            return "\n\n" + "\n\n".join(result) + "\n\n"
        if name == "tabChartCard":
            _fields(data, {"buttonType", "chartHeight", "tabs"}, {"tabs"})
            result = []
            for tab in data["tabs"]:
                _fields(tab, {"label", "content"}, {"label", "content"})
                code = tab["content"]
                if not re.fullmatch(r'(?s)```echarts\s+.*\n```\s*', code):
                    raise ValueError("unverified chart format")
                # ECharts includes executable callbacks; never evaluate them. Extract only
                # independently verifiable numeric point pairs and named axes from the source.
                axes = [re.findall(r"\b" + axis + r"\s*:\s*\{[^{}]*?\bname\s*:\s*'([^']+)'", code, re.S) for axis in ("xAxis", "yAxis")]
                points = re.findall(r"\bname\s*:\s*'([^']+)'\s*,\s*value\s*:\s*\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]", code)
                if any(len(a) != 1 for a in axes) or not points or len(points) != len(re.findall(r'\bvalue\s*:\s*\[', code)) or len({p[0] for p in points}) != len(points):
                    raise ValueError("chart point/axis completeness not established")
                cell = lambda text: text.replace("|", "\\|")
                result.append("**" + tab["label"].strip() + "**")
                result.append("| 模型 | " + cell(axes[0][0]) + " | " + cell(axes[1][0]) + " |\n| --- | --- | --- |\n" + "\n".join("| " + " | ".join(cell(x) for x in point) + " |" for point in points))
            return "\n\n" + "\n\n".join(result) + "\n\n"
        if name == "imageGroup":
            _fields(data, {"align", "aspectRatio", "direction", "gap", "imageWidth", "images", "justify", "wrap"}, {"images"})
            result = []
            for item in data["images"]:
                _fields(item, {"alt", "image_src"}, {"image_src"})
                result.append(_image(item["image_src"], item.get("alt", "").strip() or "官方图表"))
            return "\n\n" + "\n\n".join(result) + "\n\n"
        if name == "videoList":
            _fields(data, {"title", "description", "footer", "items"}, {"items"})
            result = [str(data[k]).strip() for k in ("title", "description") if data.get(k)]
            result.extend(_media(item) for item in data["items"])
            if data.get("footer"):
                result.append(_media_text(data["footer"]))
            return "\n\n" + "\n\n".join(result) + "\n\n"
        if name == "videoSwiper":
            _fields(data, {"items"}, {"items"})
            return "\n\n" + "\n\n".join(_media(item) for item in data["items"]) + "\n\n"
        if name == "scenePillBar":
            _fields(data, {"defaultActiveIndex", "items"}, {"items"})
            result = []
            for item in data["items"]:
                _fields(item, {"label", "logo_src", "headline", "scene"}, {"headline", "scene"})
                value = item["scene"]
                _fields(value, {"question", "images", "content"}, {"question", "images", "content"})
                result.extend(("**" + item["headline"].strip() + "**", _quote_prompt(value["question"])))
                for i, image in enumerate(value["images"], 1):
                    _fields(image, {"media_src"}, {"media_src"})
                    result.append(_image(image["media_src"], f"参考图 {i}"))
                for piece in value["content"]:
                    _fields(piece, {"type", "content"}, {"type", "content"})
                    if piece["type"] != "text":
                        raise ValueError("unverified scene output type")
                    result.append(piece["content"].strip())
            return "\n\n" + "\n\n".join(result) + "\n\n"
        if name == "mediaGallerySwiper":
            _fields(data, {"items"}, {"items"})
            return "\n\n" + "\n\n".join(_media(item) for item in data["items"]) + "\n\n"
        raise ValueError("unverified interactive component: " + name)

    expanded = re.sub(r'(?ms)^@@@\s*(\w+)\s*\n(.*?)^@@@\s*$', replace, source)
    if re.search(r'(?m)^@@@', expanded):
        raise ValueError("unclosed interactive component")
    return expanded


def normalize_research_markdown(source: str) -> str:
    if re.search(r"(?m)^@@@", source):
        raise ValueError("interactive source needs explicit component conversion")
    # The official callout is a div wrapped list; its heading already exists in Markdown.
    source = re.sub(r'(?s)<div style="background-color:[^\"]*">\s*<div[^>]*>.*?</div>\s*</div>\s*<ul[^>]*>(.*?)</ul>\s*</div>', _compact_callout, source)
    # Centering div surrounds a caption, not additional prose or program code.
    source = re.sub(r'(?m)^<div style="width:\s*\d+px;[^\"]*">\s*\n(\*!\d+[^\n]+!\*)\s*\n</div>\s*$', r'\1', source)
    # Pure presentation wrappers, not title or result changes.
    source = re.sub(r"!!#[0-9A-Fa-f]{6}\s+([^\n]+?)!!", r"\1", source)
    source = re.sub(r'(?m)^\*!\d+\s+(.+?)\s*!\*$', r'\1', source)
    source = re.sub(r'(?m)^<img\b[^>]*\bsrc="([^"]+)"[^>]*>\s*$', lambda m: _image(m[1], "官方图表"), source)
    source = re.sub(r'!\[([^\]]*)\]\((https?://[^)\s]+)\)', lambda m: _image(m[2], re.sub(r'#(?:\d+(?:%|px)|S|R)(?:\s*#|#).*$', '', m[1]) or "官方图表"), source)
    # ELR author callouts use this verified pair of styling wrappers. Retain the
    # inner conclusions in full and remove only the rounded decorative box.
    source = re.sub(r'(?s)<div style="margin: 24px 0;[^\"]+">\s*<div style="padding: 12px 20px;[^\"]+">(.*?)</div>\s*</div>', lambda m: "\n\n" + m[1].strip() + "\n\n", source)
    # Hyra's verified flex rows and two layout-only tables are not scientific
    # data tables. Stack their media cells so portrait readers have readable size.
    def static_layout_table(m):
        inner = m[1]
        cells = re.findall(r'(?is)<td(?:\s[^>]*)?>(.*?)</td>', inner)
        residue = re.sub(r'(?is)<td(?:\s[^>]*)?>.*?</td>|</?tr(?:\s[^>]*)?>', '', inner)
        if not cells or residue.strip():
            raise ValueError("unverified layout table content")
        return "\n\n".join(c.strip() for c in cells)
    source = re.sub(r'(?is)<table style="width: 100%; border-collapse: separate; border-spacing: 12px 0; table-layout: fixed; margin: (?:0 0 12px|24px 0 28px);">(.*?)</table>', static_layout_table, source)
    def static_audio(m):
        inner = m[1]
        match = re.search(r'<source\s+src="(https://[^"<>]+)"\s+type="audio/mpeg"\s*/?>', inner)
        if not match or re.sub(r'<source\s+[^>]+>', '', inner).strip() not in ("", "你的浏览器暂不支持音频播放。"):
            raise ValueError("unverified audio element")
        return "\n\n" + _http_link(html.unescape(match[1]), "试听原始音频") + "\n\n"
    source = re.sub(r'(?is)<audio controls preload="none" style="display: block; width: 100%;">(.*?)</audio>', static_audio, source)
    def static_video(m):
        if m[2].strip():
            raise ValueError("video fallback needs explicit review")
        return "\n\n" + _http_link(html.unescape(m[1]), "观看原始视频") + "\n\n"
    source = re.sub(r'(?is)<video src="(https://[^"<>]+)" controls playsinline style="display: block; width: 100%; height: auto; object-fit: contain;">(.*?)</video>', static_video, source)
    source = re.sub(r'(?is)<img src="(https://[^"<>]+)" alt="([^"<>]*)" style="display: block; width: 100%; height: auto; object-fit: contain;(?: border-radius: 16px;)?"\s*/?>', lambda m: "\n\n" + _image(m[1], html.unescape(m[2]).strip() or "官方图表") + "\n\n", source)
    allowed_div = re.compile(r'<div style="(?:display: flex; gap: 16px; align-items: center;(?: width: 100%; flex-wrap: nowrap;)?|flex: 1(?: 1 420px)?; min-width: 0;|margin: 0 0 28px; text-align: center; font-size: 14px; line-height: 1\.7; opacity: 0\.68;|font-weight: 650; margin-bottom: 6px;|margin-bottom: 8px; font-size: 13px; line-height: 1\.65; opacity: 0\.68;)">')
    opening = re.findall(r'<div\b[^>]*>', source)
    if opening and len(opening) == source.count("</div>") and all(allowed_div.fullmatch(tag) for tag in opening):
        source = allowed_div.sub("\n\n", source).replace("</div>", "\n\n")
    # Remaining known presentation HTML would silently render as literal tags. Stop instead.
    if re.search(r'(?im)<\/?(?:div|img|span|ul|li|strong)\b', source):
        raise ValueError("unsupported presentation HTML")
    # Definitions in this source are single-line terminal footnotes. Keep every reference
    # explicit and clickable via numbered bibliography (static reader and RSS do not run JS for footnotes).
    # ELR references are official HTML anchor nodes; one link label wraps over
    # a newline. Normalize only the reference tail before enforcing definitions.
    first_def = re.search(r'(?m)^\[\^[^\]]+\]:', source)
    if first_def:
        head, tail = source[:first_def.start()], source[first_def.start():]
        tail = re.sub(r'(?s)<a href="(https://[^"<>]+)">([^<>]+)</a>', lambda m: _http_link(html.unescape(m[1]), " ".join(html.unescape(m[2]).split())), tail)
        source = head + tail
    definitions = re.findall(r'(?m)^\[\^([^\]]+)\]:\s*([^\n]+)$', source)
    if definitions:
        first = re.search(r'(?m)^\[\^[^\]]+\]:', source).start()
        tail = source[first:]
        if any(l.strip() and not re.match(r'^\[\^[^\]]+\]:', l) for l in tail.splitlines()):
            raise ValueError("multiline or non-terminal footnote requires review")
        lookup = {key: i for i, (key, _) in enumerate(definitions, 1)}
        if len(lookup) != len(definitions):
            raise ValueError("duplicate footnote")
        def reference(m):
            if m[1] not in lookup:
                raise ValueError("unresolved footnote: " + m[1])
            return f"〔{lookup[m[1]]}〕"
        prose = re.sub(r'\[\^([^\]]+)\]', reference, source[:first]).rstrip()
        def clickable(m):
            return f"[{m[1]}]({m[1]})"
        bibliography = [f"{n}. " + re.sub(r'<(https?://[^>\s]+)>', clickable, re.sub(r'\[\^([^\]]+)\]', reference, text.strip()))
                        for n, (_, text) in enumerate(definitions, 1)]
        source = prose + "\n\n## 参考资料\n\n" + "\n".join(bibliography)
    # Preserve author's section hierarchy; reader already shows the article H1.
    has_h1 = bool(re.search(r'(?m)^#\s', source))
    if has_h1:
        lines, fence = [], None
        for line in source.splitlines():
            mark = re.match(r'^(`{3,}|~{3,})', line)
            if mark:
                if fence is None:
                    fence = mark[1]
                elif line.strip() == fence:
                    fence = None
            # Bibliography generated above already has correct level.
            if fence is None and line != "## 参考资料":
                line = re.sub(r'^(#{1,5})(?=\s)', r'#\1', line)
            lines.append(line)
        source = "\n".join(lines)
    # Official TeX is authoritative. Normalize delimiter-adjacent whitespace so
    # prices and ordinary prose can keep the reader's deliberately strict rule.
    # Display formulas that share a source line with prose become independent blocks.
    math_source = re.compile(r'(?<!\\)\$\$([\s\S]+?)(?<!\\)\$\$|(?<![\\$])\$([^$\n]+?)(?<!\\)\$(?!\$)')
    def normalize_math(m):
        if m[1] is not None:
            return "\n\n$$\n" + m[1].strip() + "\n$$\n\n"
        return "$" + m[2].strip() + "$"
    # Do not interpret literal dollars inside fenced examples.
    fenced = re.compile(r'(?ms)(^(`{3,}|~{3,})[^\n]*\n.*?^\2[ \t]*(?:\n|$))')
    def normalize_segment(text):
        return re.sub(r'\\\$(?=\d)', '$', math_source.sub(normalize_math, text))
    parts = []
    cursor = 0
    for m in fenced.finditer(source):
        parts.extend((normalize_segment(source[cursor:m.start()]), m[1]))
        cursor = m.end()
    parts.append(normalize_segment(source[cursor:]))
    source = "".join(parts)
    # Publisher filename alt values are not useful accessibility labels. Use the
    # actual adjacent caption when it is clearly the figure/table caption.
    lines = source.splitlines()
    for i, line in enumerate(lines):
        img = re.match(r'^!\[([^\]]*)\]\((https?://[^)\s]+)\)$', line)
        if not img or not re.fullmatch(r'(?:image|intro|官方图表|图\d*|\w+\.(?:png|jpg|jpeg|svg|webp))', img[1], re.I):
            continue
        caption = next((x.strip().strip('*') for x in lines[i+1:i+4] if x.strip()), "")
        if re.match(r'(?i)^(?:图|表|figure|table)\s*[0-9一二三四五六七八九十]', caption):
            label = re.split(r'[。；;]', caption, maxsplit=1)[0][:100].replace('[', '(').replace(']', ')')
            lines[i] = _image(img[2], label)
    fence = None
    for i, line in enumerate(lines):
        mark = re.match(r'^(`{3,}|~{3,})', line)
        if mark:
            if fence is None:
                fence = mark[1]
            elif line.strip() == fence:
                fence = None
        if fence is None:
            lines[i] = line.rstrip()
    return "\n".join(lines).strip()
