"""Static equivalents for OpenAI's audio quotes and testimonial controls."""
from copy import deepcopy
import html as html_mod
import json
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit


def _locale_path(path):
    return re.sub(r"^/(?:zh-Hans-CN|zh-Hant-CN|zh-CN|zh-TW|en-US|en-GB|ja-JP|ko-KR|fr-FR|de-DE|es-ES|pt-BR|ru-RU|it-IT)(?=/|$)", "", path)


def _flight_payload(html):
    parts = []
    for match in re.finditer(r"<script[^>]*>self\.__next_f\.push\((.*?)\)</script>", html or "", re.S):
        try:
            part = json.loads(match[1])
        except (TypeError, ValueError):
            continue
        if isinstance(part, list) and len(part) > 1 and isinstance(part[1], str):
            parts.append(part[1])
    return "".join(parts)


def _public_video(raw):
    if not isinstance(raw, str):
        return ""
    page = urlsplit(html_mod.unescape(raw))
    if page.scheme != "https":
        return ""
    if page.hostname == "player.vimeo.com" and re.fullmatch(r"/video/[0-9]+", page.path):
        # Vimeo's public unlisted playback hash is required. Remove autoplay,
        # tracking and presentation parameters from the original embed.
        query = urlencode([(k, v) for k, v in parse_qsl(page.query)
                          if k == "h" and re.fullmatch(r"[a-zA-Z0-9]+", v)])
        return urlunsplit((page.scheme, page.netloc, page.path, query, ""))
    if page.hostname in {"www.youtube.com","youtube.com","www.youtube-nocookie.com"}:
        video_id=""
        if page.path=="/watch" and page.hostname!="www.youtube-nocookie.com":
            ids=[v for k,v in parse_qsl(page.query) if k=="v"]
            if len(ids)==1:
                video_id=ids[0]
        elif match:=re.fullmatch(r"/embed/([A-Za-z0-9_-]{11})",page.path):
            video_id=match[1]
        if re.fullmatch(r"[A-Za-z0-9_-]{11}",video_id):
            return "https://www.youtube.com/watch?v="+video_id
    if ((page.hostname == "vimeo.com" and re.fullmatch(r"/event/[0-9]+/embed", page.path))
            or (page.hostname == "youtu.be" and re.fullmatch(r"/[a-zA-Z0-9_-]+", page.path))):
        return urlunsplit((page.scheme, page.netloc, page.path, "", ""))
    return ""


def _video_records(payload):
    # JSON string values, never eval a Next.js script or infer a video ID.
    records = []
    field = r'"((?:[^"\\]|\\.)*)"'
    for match in re.finditer(r'"altText"\s*:\s*' + field + r'\s*,\s*"videoEmbedUrl"\s*:\s*' + field, payload):
        try:
            label, raw = [json.loads('"' + value + '"') for value in match.groups()]
        except ValueError:
            continue
        url = _public_video(raw)
        if url and url not in {u for _, u in records}:
            records.append((label, url))
    return records


def _plain_modal_copy(document):
    # Current customer-card payload is a rich-text document containing
    # paragraphs of unmarked text. Unknown markup fails closed.
    if not isinstance(document, dict) or document.get("nodeType") != "document":
        return None
    paragraphs = []
    for paragraph in document.get("content", []):
        if paragraph.get("nodeType") != "paragraph":
            return None
        texts = []
        for node in paragraph.get("content", []):
            if node.get("nodeType") != "text" or node.get("marks") or not isinstance(node.get("value"), str):
                return None
            texts.append(node["value"])
        if texts:
            paragraphs.append("".join(texts))
    return paragraphs or None


@lru_cache(maxsize=2)
def _flight_rows(payload):
    # Flight text rows are byte-length-framed; the next JSON row can begin
    # immediately after the text, without a newline. Parse framing rather
    # than searching for apparent row IDs inside rich-text HTML.
    data = payload.encode("utf-8")
    rows = {}
    pos = 0
    while pos < len(data):
        if data[pos:pos+1] == b"\n":
            pos += 1
            continue
        match = re.match(rb"([0-9a-f]+):", data[pos:pos+32])
        if not match:
            next_line = data.find(b"\n", pos)
            if next_line < 0:
                break
            pos = next_line+1
            continue
        key = match[1].decode("ascii")
        start = pos+match.end()
        text_frame = re.match(rb"T([0-9a-f]+),",data[start:start+32])
        if text_frame:
            size = int(text_frame[1],16)
            first = start+text_frame.end()
            end = first+size
            if end > len(data):
                break
            try:
                value = data[first:end].decode("utf-8")
            except UnicodeError:
                value = None
            pos=end
        else:
            end=data.find(b"\n",start)
            if end < 0:
                end=len(data)
            try:
                value=json.loads(data[start:end])
            except (UnicodeError,ValueError):
                value=None
            pos=end+1
        rows[key]=value if key not in rows else None
    return rows


def _accordion_groups(payload, base_url, node_type, chinese):
    """Decode only recognized static rich text; never execute Flight data."""
    if '"accordionItems"' not in payload:
        return [], set()
    rows = _flight_rows(payload)

    def nodes(value, depth=0):
        if depth > 20:
            raise ValueError("nested Flight content")
        if isinstance(value, str):
            if re.fullmatch(r"\$L[0-9a-f]+", value):
                return nodes(rows[value[2:]], depth + 1)
            if value.startswith("$"):
                raise ValueError("unresolved Flight value")
            return [value]
        if not isinstance(value, list):
            raise ValueError("unsupported Flight value")
        if len(value) == 4 and value[0] == "$":
            _, tag, _, props = value
            if not isinstance(props, dict):
                raise ValueError("invalid component props")
            attrs = {}
            if tag in {"p", "u", "strong", "b", "em", "i", "br", "ul", "ol", "li"}:
                if set(props) - {"children"}:
                    raise ValueError("unknown text props")
            elif isinstance(tag, str) and re.fullmatch(r"\$L[0-9a-f]+", tag) and isinstance(props.get("href"), str):
                if set(props) - {"href", "children", "className", "variant"}:
                    raise ValueError("unknown link props")
                tag = "a"
                raw_href = props["href"]
                href = ("mailto:" + raw_href if re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", raw_href)
                        else urljoin(base_url, raw_href))
                if urlsplit(href).scheme not in {"https", "http", "mailto"}:
                    raise ValueError("unsupported link")
                attrs["href"] = href
            else:
                raise ValueError("unknown text component")
            node = node_type(tag, attrs)
            node.children = nodes(props.get("children", []), depth + 1)
            return [node]
        return [node for child in value for node in nodes(child, depth + 1)]

    def component_links(value, depth=0):
        if depth>35:
            raise ValueError("nested accordion links")
        resolved=_resolve_flight(value,rows)
        if resolved is not value:
            return component_links(resolved,depth+1)
        if value is None or value == "$undefined" or isinstance(value,bool):
            return []
        if not isinstance(value,list):
            raise ValueError("unexpected accordion component text")
        if len(value)==4 and value[0]=="$" and isinstance(value[3],dict):
            props=value[3]
            if "moduleIds" in props and "children" not in props:
                return []
            if isinstance(props.get("href"),str) and props.get("variant") in {"primary-button","secondary-button","inline"} and isinstance(props.get("children"),str):
                href=urljoin(base_url,props["href"])
                if urlsplit(href).scheme!="https":
                    raise ValueError("unsupported source link")
                link=node_type("a",{"href":href});link.children=[props["children"]]
                para=node_type("p");para.children=[link]
                return [para]
            if "children" in props:
                return component_links(props["children"],depth+1)
            raise ValueError("unsupported accordion component")
        return [child for part in value for child in component_links(part,depth+1)]

    result = []
    videos = set()
    for match in re.finditer(r'"accordionItems"\s*:\s*', payload):
        try:
            items = json.JSONDecoder().raw_decode(payload[match.end():])[0]
            if not isinstance(items, list) or not items:
                return [], set()
            group = []
            for item in items:
                if not isinstance(item, dict) or not isinstance(item.get("heading"), str) or not item["heading"]:
                    return [], set()
                if item.get("cta") not in (None,"$undefined"):
                    return [], set()
                heading = node_type("h3"); heading.children = [item["heading"]]
                group.append(heading)
                body = nodes(item["content"])
                if not body:
                    return [], set()
                group.extend(body)
                if item.get("component") not in (None,"$undefined"):
                    group.extend(component_links(item["component"]))
                media = item.get("mediaItem")
                if media in (None, "$undefined"):
                    continue
                if not isinstance(media, dict):
                    return [], set()
                url = _public_video(media.get("videoEmbedUrl"))
                if url:
                    videos.add(url)
                    link = node_type("a", {"href": url})
                    link.children = ["观看原文视频" if chinese else "View original video"]
                    para = node_type("p"); para.children = [link]; group.append(para)
                else:
                    asset = media.get("asset") or {}
                    file = asset.get("file") or {}
                    src = urljoin(base_url, file.get("url") or "")
                    if (urlsplit(src).hostname != "images.ctfassets.net"
                            or not str(file.get("contentType", "")).startswith("image/")):
                        return [], set()
                    group.append(node_type("img", {"src": src, "alt": media.get("altText") or item["heading"]}))
                caption = media.get("caption")
                if caption:
                    if not isinstance(caption, str):
                        return [], set()
                    para = node_type("p"); para.children = [caption]; group.append(para)
            result.append(group)
        except (AttributeError, KeyError, TypeError, ValueError):
            return [], set()
    return result, videos


def _resolve_flight(value, rows):
    """Resolve JSON-only Flight references, including structured field paths."""
    if not isinstance(value, str):
        return value
    match = re.fullmatch(r"\$L?([0-9a-f]+)((?::[A-Za-z0-9_-]+)*)", value)
    if not match:
        return value
    out = rows[match[1]]
    for field in match[2].split(":")[1:]:
        out = out[int(field)] if isinstance(out, list) and field.isdecimal() else out[field]
    return out


def _static_tabs(payload, base_url, node_type, chinese):
    """Static equivalents of source tabs, preserving only visible content.

    Unknown executable/interactive components fail closed for that tab group.
    Flight data is parsed as JSON, never passed to React or evaluated.
    """
    if '"tabs"' not in payload:
        return []
    rows = _flight_rows(payload)
    groups = []
    embedded_charts = None
    for match in re.finditer(r'"tabs"\s*:\s*', payload):
        video_urls = set()
        allowed = {"p", "div", "section", "span", "h2", "h3", "h4", "h5", "h6",
                   "strong", "b", "em", "i", "u", "br", "hr", "ul", "ol", "li",
                   "blockquote", "pre", "code", "table", "thead", "tbody", "tr", "th", "td",
                   "figure", "figcaption", "a"}

        def item(tag, content, attrs=None):
            node = node_type(tag, attrs or {})
            node.children = content
            return node

        def public_media(raw, alt, kind):
            src = urljoin(base_url, raw)
            address = urlsplit(src)
            if address.scheme != "https" or address.hostname not in {
                    "images.ctfassets.net", "assets.ctfassets.net", "videos.ctfassets.net",
                    "cdn.openai.com", "openai.com"}:
                raise ValueError("unknown public media")
            if not address.path.isascii():
                src=urlunsplit(address._replace(path=quote(address.path,safe="/%:@!$&'()*+,;=-._~")))
            if kind.startswith("image/"):
                return item("img", [], {"src": src, "alt": alt or ""})
            if kind.startswith(("video/", "audio/")):
                label = alt or ("观看原文媒体" if chinese else "View original media")
                return item("p", [item("a", [label], {"href": src})])
            raise ValueError("unsupported media type")

        def visible_messages(messages, depth):
            messages = _resolve_flight(messages, rows)
            if not isinstance(messages, list) or not messages:
                raise ValueError("invalid conversation")
            result = []
            for message in messages:
                message = _resolve_flight(message, rows)
                if not isinstance(message, dict) or message.get("variant") not in {"input", "response", "context"}:
                    raise ValueError("unknown message variant")
                label = ({"input": "用户", "response": "ChatGPT", "context": "原文示例"} if chinese else
                         {"input": "User", "response": "ChatGPT", "context": "Example"})[message["variant"]]
                result.append(item("p", [item("strong", [label])]))
                body = walk(message.get("body"), depth+1)
                if not body:
                    raise ValueError("empty conversation body")
                result.extend(body)
            return result

        def walk(value, depth=0):
            nonlocal embedded_charts
            if depth > 50:
                raise ValueError("nested tab content")
            resolved = _resolve_flight(value, rows)
            if resolved is not value:
                return walk(resolved, depth+1)
            if value is None or isinstance(value,bool) or value == "$undefined":
                return []
            if isinstance(value, str):
                if value.startswith("$$"):
                    return [value[1:]]
                if value.startswith("$"):
                    raise ValueError("unknown Flight reference")
                return [value]
            if not isinstance(value, list):
                raise ValueError("unsupported tab value")
            if len(value) != 4 or value[0] != "$" or not isinstance(value[3], dict):
                return [child for entry in value for child in walk(entry, depth+1)]
            tag, props = value[1], value[3]
            if tag in {"svg", "path", "button"}:
                return []
            if "moduleIds" in props and "children" not in props:
                return []
            kind=props.get("reactComponent")
            if kind in {"VegaChart","DotcomChart","SignalsCombinerCharts"}:
                if embedded_charts is None:
                    embedded_charts=_raw_chart_tables(payload,node_type,base_url,chinese)
                data=_resolve_flight(props.get("data"),rows)
                link_id=data.get("dotcomConfig",{}).get("linkId") if isinstance(data,dict) else None
                chart_id=link_id or ("chart-"+str(props.get("id","")))
                if chart_id not in embedded_charts:
                    raise ValueError("missing structured tab chart")
                return deepcopy(embedded_charts[chart_id])
            if kind=="PDFEmbed":
                data=_resolve_flight(props.get("data"),rows)
                url=urlsplit(data.get("sourceUrl","") if isinstance(data,dict) else "")
                if (url.scheme!="https" or url.hostname not in {"assets.ctfassets.net","cdn.openai.com","openai.com"}
                        or not url.path.lower().endswith(".pdf")):
                    raise ValueError("unknown source PDF")
                label="查看原文 PDF" if chinese else "View original PDF"
                result=[item("p",[item("a",[label],{"href":url.geturl()})])]
                for media in _resolve_flight(props.get("media",[]),rows) or []:
                    if not isinstance(media,dict):
                        raise ValueError("unknown PDF preview")
                    alt=media.get("altText")
                    if isinstance(alt,str) and alt not in {"","$undefined"}:
                        result.append(item("p",[alt]))
                return result
            if "videoEmbedUrl" in props:
                url = _public_video(_resolve_flight(props["videoEmbedUrl"], rows))
                if not url:
                    raise ValueError("unknown video URL")
                video_urls.add(url)
                label = str(props.get("altText") or "").strip().strip('"')
                if "[FPO]" in label.upper() or label == "$undefined":
                    label = ""
                label = (label or ("观看原文视频" if chinese else "View original video")).replace("[","［").replace("]","］")
                result = [item("p", [item("a", [label], {"href": url})])]
                if props.get("caption") not in (None, "", "$undefined"):
                    caption=walk(props["caption"], depth+1)
                    # Video captions use a decorative italic wrapper around
                    # embedded bold and link nodes; Markdown delimiters can
                    # collide at their boundaries. Preserve the words/links.
                    def plain_caption(nodes):
                        for n in nodes:
                            if isinstance(n,node_type):
                                if n.tag in {"i","em"}:
                                    n.tag="span"
                                plain_caption(n.children)
                    plain_caption(caption)
                    result.extend(caption)
                return result
            if "asset" in props:
                asset = _resolve_flight(props["asset"], rows)
                if not isinstance(asset, dict):
                    raise ValueError("unknown tab asset")
                file = _resolve_flight(asset.get("file"), rows)
                if not isinstance(file, dict):
                    raise ValueError("unknown asset file")
                alt = props.get("altText")
                result = [public_media(file.get("url", ""), alt if isinstance(alt, str) and alt != "$undefined" else "", file.get("contentType", ""))]
                if props.get("caption") not in (None, "", "$undefined"):
                    result.extend(walk(props["caption"], depth+1))
                return result
            if isinstance(props.get("src"), str) and "alt" in props:
                return [public_media(props["src"], props.get("alt") or "", "image/")]
            def conversation(conv):
                # Source authors distinguish model/comparison variants in the
                # visible headline and caption. They are essential context,
                # especially when an example intentionally shows a bad answer.
                result=[]
                headline=conv.get("headline")
                if isinstance(headline,str) and headline.strip() and headline!="$undefined":
                    result.append(item("p",[item("strong",[headline])]))
                description=conv.get("description")
                if isinstance(description,str) and description.strip() and description!="$undefined":
                    result.append(item("p",[description]))
                caption=[]
                if conv.get("caption") not in (None,"","$undefined"):
                    try:
                        caption=walk(conv["caption"],depth+1)
                    except (AttributeError,IndexError,KeyError,TypeError,ValueError):
                        # A comparison without its authored explanation can
                        # misrepresent the result. Link the original instead.
                        label="查看原文对话及说明" if chinese else "View the original conversation and commentary"
                        return [*result,item("p",[item("a",[label],{"href":base_url})])]
                result.extend(visible_messages(conv.get("messages"),depth+1))
                result.extend(caption)
                return result
            if "messages" in props:
                # Only visible text, not hidden cotSidebarMessages,
                # animation state or private context metadata.
                return conversation(props)
            if "conversations" in props:
                conversations = _resolve_flight(props["conversations"], rows)
                if not isinstance(conversations, list):
                    raise ValueError("unknown conversation structure")
                result = []
                for entry in conversations:
                    conv = _resolve_flight(entry, rows)
                    if not isinstance(conv, dict):
                        raise ValueError("unknown conversation")
                    result.extend(conversation(conv))
                return result
            if isinstance(props.get("code"), str):
                return [item("pre", [props["code"]])]
            if "href" in props and isinstance(props["href"], str):
                href = urljoin(base_url, props["href"])
                if urlsplit(href).scheme not in {"https","http","mailto"}:
                    raise ValueError("unsafe tab link")
                return [item("a",walk(props.get("children"),depth+1),{"href":href})]
            if tag in allowed:
                # Keep readable levels below the article's tab heading.
                if tag in {"h2","h3"}:
                    tag="h4"
                return [item(tag, walk(props.get("children"),depth+1))]
            if isinstance(tag,str) and tag.startswith("$") and "children" in props:
                return walk(props["children"],depth+1)
            if props.get("children") in (None,"$undefined") and not set(props)-{"children","className","style","id","moduleIds","value","aria-hidden"}:
                return []
            raise ValueError("unrendered interactive component")

        identities=[]
        try:
            tabs=json.JSONDecoder().raw_decode(payload[match.end():])[0]
            if not isinstance(tabs,list) or len(tabs)<2:
                raise ValueError("invalid tab group")
            for tab in tabs:
                if (not isinstance(tab,dict) or not isinstance(tab.get("label"),str) or
                        not tab["label"].strip() or not isinstance(tab.get("id"),str) or not tab["id"]):
                    raise ValueError("unknown tab identity")
                identities.append((tab["id"],tab["label"].strip()))
            result=[]
            for tab in tabs:
                body=walk(tab.get("content"))
                if not body:
                    raise ValueError("empty tab")
                result.append(item("h4",[tab["label"].strip()]))
                result.extend(body)
            groups.append((result,video_urls,identities))
        except (AttributeError, IndexError, KeyError, TypeError, ValueError):
            groups.append(([],set(),identities))
    return groups


def _static_vega_charts(payload, node_type, base_url, chinese):
    """Preserve the original chart's monthly series data without running Vega."""
    if '"VegaChart"' not in payload:
        return {}
    charts={}
    def visit(value):
        if isinstance(value,dict):
            if value.get("reactComponent")=="VegaChart" and isinstance(value.get("id"),str):
                charts[value["id"]]=value
            for child in value.values():
                visit(child)
        elif isinstance(value,list):
            for child in value:
                visit(child)
    for value in _flight_rows(payload).values():
        visit(value)
    def node(tag, value=None, attrs=None):
        result=node_type(tag,attrs or {})
        if value is not None:
            result.children=value if isinstance(value,list) else [value]
        return result
    output={}
    for key,chart in charts.items():
        try:
            data=chart["data"]
            spec=data["vegaLiteSpec"]
            values=spec["data"]["values"]
            if not isinstance(values,list) or not values or len(values)>5000:
                continue
            fields=set(values[0])
            if len(fields)!=3 or not {"month","share_of_messages"}.issubset(fields):
                continue
            field=(fields-{"month","share_of_messages"}).pop()
            matrix={}
            for row in values:
                if set(row)!=fields or not isinstance(row[field],str) or not re.fullmatch(r"20[0-9]{2}-(?:0[1-9]|1[0-2])-01",row["month"]):
                    raise ValueError("unrecognized monthly data")
                number=Decimal(str(row["share_of_messages"]))
                if not number.is_finite() or number<0 or number>1:
                    raise ValueError("invalid share")
                k=(row["month"],row[field])
                if k in matrix:
                    raise ValueError("duplicated chart row")
                matrix[k]=number*100
            months=sorted({k[0] for k in matrix})
            series=sorted({k[1] for k in matrix})
            if len(matrix)!=len(months)*len(series):
                continue
            labels={}
            for filt in data.get("dotcomConfig",{}).get("filters",[]):
                for option in filt.get("options",[]):
                    if option.get("value") in series and isinstance(option.get("label"),str):
                        labels[option["value"]]=option["label"]
            # Read literal code-to-label mappings, never evaluate transforms.
            for transform in spec.get("transform",[]):
                expression=transform.get("calculate","") if isinstance(transform,dict) else ""
                for code,label in re.findall(r"datum\."+re.escape(field)+r" === '([^']+)' \? '([^']+)'",expression):
                    if code in series:
                        labels[code]=label
            if len(labels)!=len(series) and field=="iwa_cleaned":
                # Keep explicit category codes when a Vega label is absent.
                pass
            title=spec.get("title",{})
            title=title.get("text") if isinstance(title,dict) else title
            if not isinstance(title,str) or not title:
                continue
            heading=node("h4",title)
            note=node("p","官方图表原始月度消息占比（%）；图表的筛选或增长率效果请查看原文。" if chinese else "Original monthly message shares (%); see the original for filters or growth calculations.")
            href=urlunsplit((*urlsplit(base_url)[:4],"chart-"+key))
            link=node("p",[node("a","查看原文交互图表" if chinese else "View original interactive chart",{"href":href})])
            head=node("thead",[node("tr",[node("th","月份" if chinese else "Month")]+[node("th",labels.get(v,v)) for v in series])])
            body=node("tbody",[node("tr",[node("td",month[:7])]+[node("td",format(matrix[(month,v)].normalize(),"f")) for v in series]) for month in months])
            output["chart-"+key]=[heading,note,link,node("table",[head,body])]
        except (AttributeError,KeyError,TypeError,ValueError,InvalidOperation):
            continue
    return output


def _raw_chart_tables(payload,node_type,base_url,chinese):
    """Offline data tables for verified public chart placeholders.

    Only literal data or explicitly named datasets are read. Vega transforms,
    interpolation and normalized scatter coordinates are never evaluated.
    """
    if not any(name in payload for name in ('"VegaChart"','"DotcomChart"','"SignalsCombinerCharts"')):
        return {}
    charts={}
    def visit(v):
        if isinstance(v,dict):
            if v.get("reactComponent") in {"VegaChart","DotcomChart","SignalsCombinerCharts"} and isinstance(v.get("id"),str):
                key=v["id"]
                if key not in charts:
                    charts[key]=v
                elif charts[key] is None or charts[key].get("data")!=v.get("data") or charts[key].get("reactComponent")!=v.get("reactComponent"):
                    charts[key]=None
            for child in v.values():
                visit(child)
        elif isinstance(v,list):
            for child in v:
                visit(child)
    for value in _flight_rows(payload).values():
        visit(value)
    def node(tag,value=None,attrs=None):
        n=node_type(tag,attrs or {})
        if value is not None:
            n.children=value if isinstance(value,list) else [value]
        return n
    def cell(value):
        if value is None:
            return "—"
        if isinstance(value,bool):
            return str(value).lower()
        if isinstance(value,(int,float)):
            return format(Decimal(str(value)),"f")
        if isinstance(value,str):
            return " ".join(value.split())
        raise ValueError("non-scalar chart cell")
    def table(headers,values):
        return node("table",[node("thead",[node("tr",[node("th",cell(h)) for h in headers])]),
                             node("tbody",[node("tr",[node("td",cell(v)) for v in row]) for row in values])])
    output={}
    for key,chart in charts.items():
        if not isinstance(chart,dict):
            continue
        try:
            data=chart["data"]
            kind=chart["reactComponent"]
            title=""
            description=""
            subtitle=""
            raw_table=None
            display_note=""
            cid="chart-"+key
            if kind=="SignalsCombinerCharts":
                title=data.get("title","")
                subtitle=data.get("subtitle","")
                description=data.get("caption","")
                if data.get("variant")=="scatter":
                    regions=data.get("regions",[])
                    if regions and all(isinstance(v,dict) and isinstance(v.get("label"),str) and isinstance(v.get("share"),(int,float)) for v in regions):
                        raw_table=table(["工作类别","占比（%）","类别数量"],[[v["label"],format(Decimal(str(v["share"]))*100,"f"),v.get("detail","")] for v in regions])
                        display_note="原图的明确分区比例；单点坐标仅用于页面绘图，未推算实际坐标。"
                else:
                    series=data.get("series",[])
                    rows=data.get("rows",[])
                    fmt=data.get("format",{})
                    if (series and rows and all(isinstance(v,dict) and isinstance(v.get("label"),str) for v in series)
                            and all(isinstance(v,dict) and isinstance(v.get("label"),str) and isinstance(v.get("values"),list) and len(v["values"])==len(series) for v in rows)):
                        def display(v):
                            if v is None:
                                return "—"
                            number=Decimal(str(v))
                            if not number.is_finite():
                                raise ValueError("invalid chart number")
                            if fmt.get("style")=="percent":
                                number*=100
                            digits=fmt.get("digits")
                            if isinstance(digits,int) and not isinstance(digits,bool) and 0<=digits<=10:
                                number=number.quantize(Decimal(1).scaleb(-digits),rounding=ROUND_HALF_UP)
                            return format(number,"f")+("%" if fmt.get("style")=="percent" else fmt.get("suffix",""))
                        has_description=any(isinstance(v.get("description"),str) for v in rows)
                        header=[data.get("categoryLabel","类别")]+[v["label"] for v in series]+(["说明"] if has_description else [])
                        values=[[v["label"]]+[display(n) for n in v["values"]]+([v.get("description","")] if has_description else []) for v in rows]
                        raw_table=table(header,values)
                        display_note="官方图表源数据，按原图声明的显示精度呈现。"
            else:
                spec=data["vegaLiteSpec"]
                config=data.get("dotcomConfig",{})
                if kind=="DotcomChart" and isinstance(config.get("linkId"),str) and config["linkId"]:
                    cid=config["linkId"]
                title=spec.get("title","")
                if isinstance(title,dict):
                    subtitle=title.get("subtitle","")
                    title=title.get("text","")
                description=spec.get("description","")
                source=spec.get("data",{})
                values=source.get("values") if isinstance(source,dict) else None
                if values is None and isinstance(source,dict) and isinstance(source.get("name"),str):
                    values=spec.get("datasets",{}).get(source["name"])
                if isinstance(values,list) and values and len(values)<=5000 and isinstance(values[0],dict):
                    fields=list(values[0])
                    if fields and len(fields)<=40 and all(isinstance(row,dict) and set(row)==set(fields) for row in values):
                        raw_table=table(fields,[[row[field] for field in fields] for row in values])
                        display_note="官方图表原始数据，不执行图表变换；轴单位和筛选方式请参阅原图。"
            def label(v):
                if isinstance(v,list) and all(isinstance(s,str) for s in v):
                    return " · ".join(v)
                return v if isinstance(v,str) else ""
            title=label(title) or ("原文图表" if chinese else "Original chart")
            result=[node("h4",title)]
            for detail in [subtitle,description]:
                if label(detail):
                    result.append(node("p",label(detail)))
            href=urlunsplit((*urlsplit(base_url)[:4],cid))
            result.append(node("p",[node("a","查看原文交互图表" if chinese else "View original interactive chart",{"href":href})]))
            if raw_table is not None:
                if display_note:
                    result.append(node("p",display_note if chinese else "Original data, not a recomputed chart."))
                result.append(raw_table)
            output[cid]=result
        except (AttributeError,KeyError,TypeError,ValueError,InvalidOperation):
            # No fabricated numbers or inferred chart coordinates.
            continue
    return output


def normalize_openai_media(root, base_url, *, iter_nodes, text_of, node_type, raw_html=""):
    page = urlsplit(base_url)
    if page.hostname != "openai.com" or not _locale_path(page.path).startswith(("/index/","/business/","/global-affairs/","/signals/")):
        return

    def children(node):
        return [child for child in node.children if isinstance(child, node_type)]

    def has_class(node, *tokens):
        return set(tokens).issubset((node.attrs.get("class") or "").split())

    def article_anchor(node):
        for heading in iter_nodes(node):
            anchor = heading.attrs.get("id") or ""
            if (heading.tag == "div" and re.fullmatch(r"[a-zA-Z0-9_-]+", anchor)
                    and any(h.tag in {"h2", "h3", "h4"} and text_of(h).strip()
                            for h in iter_nodes(heading))):
                return anchor
        return ""

    def add_source_link(component, anchor, label):
        source = urlunsplit((page.scheme, page.netloc, page.path, page.query, anchor))
        paragraph = node_type("p")
        link = node_type("a", {"href": source})
        link.children = [label]
        paragraph.children = [link]
        component.children.append(paragraph)

    payload = _flight_payload(raw_html)
    records = _video_records(payload)
    articles = [n for n in iter_nodes(root) if n.tag == "article" and not n.skip]
    chinese = page.path.startswith("/zh-")
    for article in articles:
        # A global, non-article marketing banner may be placed inside a
        # business article's hero. The data attribute identifies it exactly.
        for node in iter_nodes(article):
            if node.tag == "a" and "data-banner-surface" in node.attrs:
                node.skip = True

        # Logo animation layers explicitly hidden from assistive technology
        # and with empty alt are decorative, not 240 distinct illustrations.
        for hidden in iter_nodes(article):
            if hidden.attrs.get("aria-hidden") == "true":
                for image in iter_nodes(hidden):
                    if image.tag=="img" and image.attrs.get("alt") == "":
                        image.skip=True

        # An explicitly decorative icon alongside an actual text list item
        # is redundant in the archival reader. Never drop image-only items.
        for element in iter_nodes(article):
            if element.tag in {"li","p"} and text_of(element).strip():
                for image in children(element):
                    if image.tag=="img" and image.attrs.get("alt")=="":
                        image.skip=True

        # Author-curated series cards are meaningful related links, unlike
        # the global recommendation carousel. Retain their actual titles
        # and destinations without repeated cover thumbnails.
        for card in iter_nodes(article):
            if card.tag!="div" or not has_class(card,"group","relative"):
                continue
            links=[n for n in iter_nodes(card) if n.tag=="a" and "frontier-series-" in n.attrs.get("data-analytics","") and n.attrs.get("aria-label")]
            if len(links)!=1 or text_of(card).strip()!=text_of(links[0]).strip():
                continue
            heading=[n for n in iter_nodes(links[0]) if n.tag in {"h2","h3"} and text_of(n).strip()]
            if len(heading)!=1:
                continue
            link=node_type("a",{"href":links[0].attrs.get("href","")})
            link.children=[text_of(heading[0]).strip()]
            para=node_type("p");para.children=[link]
            card.children=[para]

        # Responsive historical callouts may be duplicated in the SSR tree.
        # Match the real callout component plus exact text and destinations.
        seen_callouts = set()
        for node in iter_nodes(article):
            if node.tag != "div" or not has_class(node, "toc-collision-target", "relative", "z-10", "rounded-md", "bg-primary-4", "backdrop-blur-sm"):
                continue
            links = tuple((text_of(n).strip(), n.attrs.get("href")) for n in iter_nodes(node) if n.tag == "a")
            if not links or not any(n.tag == "h2" for n in iter_nodes(node)):
                continue
            signature = (re.sub(r"\s+", " ", text_of(node)).strip(), links)
            if signature in seen_callouts:
                node.skip = True
                for descendant in iter_nodes(node):
                    descendant.skip = True
            else:
                seen_callouts.add(signature)

        # Equal nested emphasis is redundant. In particular the publisher's
        # localized update callout nests bold/italic markup around its date.
        def clean_emphasis(node, active=frozenset()):
            style = {"b": "bold", "strong": "bold", "i": "italic", "em": "italic"}.get(node.tag)
            if style and (style in active or (style=="italic" and ("bold" in active or any(child.tag in {"b","strong"} for child in iter_nodes(node))))):
                node.tag = "span"
                style=None
            current = active | ({style} if style else set())
            for child in children(node):
                clean_emphasis(child, current)
            merged = []
            for child in node.children:
                prev = merged[-1] if merged else None
                if (isinstance(prev, node_type) and isinstance(child, node_type)
                        and prev.tag == child.tag and child.tag in {"strong", "b", "i", "em"}
                        and prev.attrs == child.attrs and not prev.skip and not child.skip):
                    prev.children.extend(child.children)
                else:
                    merged.append(child)
            node.children = merged
        clean_emphasis(article)
        for node in iter_nodes(article):
            if node.tag != "p":
                continue
            parts = [c for c in node.children if not (isinstance(c, str) and not c.strip())]
            if not parts or not isinstance(parts[0], node_type) or parts[0].tag not in {"b", "strong", "i", "em"}:
                continue
            label = text_of(parts[0]).strip()
            if not re.fullmatch(r"20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日(?:更新|澄清)[:：]?", label):
                continue
            # Preserve all text and link targets; eliminate decorative italics
            # on the adjacent update copy so Markdown delimiters cannot collide.
            parts[0].tag = "strong"
            parts[0].children = [label]
            for remainder in parts[1:]:
                if isinstance(remainder, node_type):
                    for n in [remainder, *iter_nodes(remainder)]:
                        if n.tag in {"i", "em"}:
                            n.tag = "span"
            node.children = [parts[0], " ", *parts[1:]]

        # Taxonomy chips and the default publisher attribution are already
        # represented by the archive metadata. Preserve named authors and
        # citation/footnote prose, including in the older wrapped layout.
        for citations in iter_nodes(article):
            if citations.attrs.get("data-testid") != "citations":
                continue
            for n in iter_nodes(citations):
                if n.tag == "section" and has_class(n, "w-full"):
                    links = [a for a in iter_nodes(n) if a.tag == "a"]
                    if links and all("tags=" in urlsplit(a.attrs.get("href") or "").query for a in links) and re.sub(r"\s+", "", text_of(n)) == re.sub(r"\s+", "", "".join(text_of(a) for a in links)):
                        n.skip = True
                elif n.tag == "div":
                    parts = children(n)
                    if (len(parts) == 2 and parts[0].tag == "h2"
                            and text_of(parts[0]).strip() in {"Authors", "Author", "作者"}
                            and text_of(parts[1]).strip() == "OpenAI"):
                        n.skip = True

        # A legacy authored component may still be a genuine deferred
        # spinner in the server output. The spinner is not article text.
        # Retain a source section link rather than inventing its contents.
        last_anchor=""
        linked_loaders=set()
        for n in list(iter_nodes(article)):
            if n.tag=="div" and n.attrs.get("id") and any(h.tag in {"h2","h3","h4"} and text_of(h).strip() for h in iter_nodes(n)):
                last_anchor=n.attrs["id"]
            if (n.tag=="div" and n.attrs.get("role")=="status" and has_class(n,"animate-pulse","max-w-container")
                    and text_of(n).strip() in {"Loading...","Loading…","加载中……","加载中..."}):
                n.children=[]
                if last_anchor not in linked_loaders:
                    add_source_link(n,last_anchor,"在原文中查看该组件" if chinese else "View this component on the original page")
                    linked_loaders.add(last_anchor)

        # Older code examples wrap each line in a flex row; the number
        # is a separate decorative span, not part of the authored command.
        for pre in iter_nodes(article):
            if pre.tag!="pre":
                continue
            rows=children(pre)
            if not rows or any(r.tag!="div" or not has_class(r,"flex","flex-row","gap-4") for r in rows):
                continue
            code_lines=[]
            for index,row in enumerate(rows,1):
                parts=children(row)
                if (len(parts)!=2 or parts[0].tag!="span" or not has_class(parts[0],"min-w-5","text-end","text-primary-44")
                        or text_of(parts[0]).strip()!=str(index) or parts[1].tag!="div" or not has_class(parts[1],"flex-1")):
                    break
                code_lines.append(text_of(parts[1]))
            if len(code_lines)==len(rows):
                code=node_type("code");code.children=["\n".join(code_lines)];pre.children=[code]

        # Code citation blocks put the decorative line numbers in a
        # sibling span, not in the source code. Match its complete sequence.
        for pre in iter_nodes(article):
            if pre.tag != "pre":
                continue
            parts=children(pre)
            code=[n for n in parts if n.tag=="code"]
            numbers=[n for n in parts if n.tag=="span" and has_class(n,"select-none","text-end")]
            if len(code)==len(numbers)==1:
                values=text_of(numbers[0]).split()
                if values==[str(i) for i in range(1,len(values)+1)]:
                    numbers[0].skip=True
        # Older official chart shells expose only a legend and no series data.
        # Keep the chart title and an honest link; empty legend headings are not
        # independent sections and cannot stand in for the unavailable chart.
        for component in iter_nodes(article):
            if component.tag != "div" or not has_class(component,"max-w-container","aspect-16/9"):
                continue
            nodes=list(iter_nodes(component))
            titles=[n for n in nodes if n.tag=="h2" and has_class(n,"text-chart-title") and n.attrs.get("aria-label")]
            legends=[n for n in nodes if n.tag=="h3" and has_class(n,"text-caption","ms-1")]
            if len(titles)==1 and len(legends)>=2 and not any(n.tag in {"a","img","table","svg","canvas"} for n in nodes):
                title=titles[0]
                if re.sub(r"\s+","",text_of(component))==re.sub(r"\s+","",text_of(title)+"".join(text_of(n) for n in legends)):
                    component.children=[title]
                    add_source_link(component,"","查看原文交互图表" if chinese else "View original interactive chart")

        # Native audio elements may have no controls in the static article.
        # Preserve exact HTTPS audio assets; no URL is synthesized.
        for component in list(iter_nodes(article)):
            direct=children(component)
            audio=[n for n in direct if n.tag=="audio"]
            if len(audio)!=1:
                continue
            raw=audio[0].attrs.get("src")
            sources=[n.attrs.get("src") for n in children(audio[0]) if n.tag=="source" and n.attrs.get("src")]
            raw=raw or (sources[0] if len(sources)==1 else "")
            url=urlsplit(raw)
            if (url.scheme!="https" or not url.path.lower().endswith((".wav",".mp3",".m4a",".ogg"))
                    or not ((url.hostname=="assets.ctfassets.net" and url.path.startswith("/kftzwdyauwt9/"))
                            or (url.hostname=="cdn.openai.com" and url.path.startswith("/ctf-cdn/bidi/")))):
                continue
            label="播放原文音频" if chinese else "Listen to original audio"
            if component.tag=="article" and component.attrs.get("aria-labelledby") and audio[0].attrs.get("preload")=="metadata":
                captions=[n for n in direct if n.attrs.get("aria-live")=="polite"]
                if len(captions)!=1:
                    continue
                # Keep caption text; the animated pipeline has no static meaning.
                caption=captions[0]
                for n in iter_nodes(caption):
                    if n.tag=="button":
                        n.skip=True
                component.children=[caption]
            elif component.tag=="div" and len(direct)==2 and has_class(component,"col-span-full","max-w-none") and direct[0].tag=="div" and has_class(direct[0],"flex","flex-col"):
                component.children=[direct[0]]
            else:
                continue
            link=node_type("a",{"href":raw}); link.children=[label]
            para=node_type("p");para.children=[link];component.children.append(para)

        # The actual chart ID in the article binds the official raw data.
        charts = _raw_chart_tables(payload,node_type,base_url,chinese)
        if _locale_path(page.path).startswith("/signals/"):
            charts.update(_static_vega_charts(payload,node_type,base_url,chinese))
        for holder in iter_nodes(article):
            chart_id=holder.attrs.get("id")
            if holder.tag=="div" and chart_id in charts and not text_of(holder).strip() and not children(holder):
                holder.children=charts[chart_id]
        restored_modal_urls = set()
        modal_matches = list(re.finditer(r'"componentCardsWithModal"\s*:\s*', payload))
        if len(articles) == 1 and len(modal_matches) == 1:
            try:
                cards, _ = json.JSONDecoder().raw_decode(payload[modal_matches[0].end():])
            except ValueError:
                cards = None
            if isinstance(cards, list) and cards:
                groups = []
                for section in children(article):
                    if section.tag != "section" or section.attrs.get("data-layout") != "1-column-grid":
                        continue
                    logos = [n for n in iter_nodes(section) if n.tag == "div" and has_class(n, "group", "relative", "isolate")]
                    if len(logos) == len(cards):
                        groups.append((section, logos))
                if len(groups) == 1:
                    section, logos = groups[0]
                    restored = []
                    urls = set()
                    for card, logo in zip(cards, logos):
                        title = card.get("modalTitle") if isinstance(card, dict) else None
                        copy = _plain_modal_copy(card.get("modalCopy")) if isinstance(card, dict) else None
                        alt = (card.get("mediaBackground") or {}).get("altText") if isinstance(card, dict) else None
                        logo_match = [n for n in iter_nodes(logo) if n.tag == "img" and n.attrs.get("alt") == alt]
                        if not title or not isinstance(title, str) or not copy or len(logo_match) != 1:
                            break
                        heading = node_type("h3"); heading.children = [title]; restored.append(heading)
                        for paragraph in copy:
                            node = node_type("p"); node.children = [paragraph]; restored.append(node)
                        media = card.get("modalBodyMedia") or {}
                        url = _public_video(media.get("videoEmbedUrl"))
                        if url:
                            link = node_type("a", {"href": url})
                            link.children = ["观看原文案例视频" if chinese else "View the case video"]
                            node = node_type("p"); node.children = [link]; restored.append(node); urls.add(url)
                    else:
                        # The logo grid's inert buttons are replaced by the
                        # complete, originally disclosed customer case text.
                        section.children = restored
                        restored_modal_urls = urls

        tab_groups = _static_tabs(payload, base_url, node_type, chinese)
        if len(articles) == 1 and tab_groups:
            shells = [n for n in iter_nodes(article) if n.tag == "div" and has_class(n, "flow-root", "min-w-0")
                      and not text_of(n).strip() and any(c.tag == "template" and (c.attrs.get("id") or "").startswith("B:") for c in children(n))]
            dom_button_ids=[n.attrs.get("id") for n in iter_nodes(article) if n.tag=="button" and n.attrs.get("id")]
            tab_groups=[g for g in tab_groups if g[2] and all(identity in dom_button_ids for identity,_ in g[2])]
            ids=[identity for _,_,identities in tab_groups for identity,_ in identities]
            parents={}
            for parent in [article,*iter_nodes(article)]:
                parents.update({id(child):parent for child in children(parent)})
            matched=[]
            if len(shells)==len(tab_groups) and len(set(ids))==len(ids):
                # Flight groups can be serialized in an order different from
                # their visible article position. Bind each shell to the
                # exact nearest DOM group of matching button identities.
                for shell in shells:
                    ancestor=parents.get(id(shell))
                    selection=None
                    while ancestor is not None:
                        local=[n.attrs.get("id") for n in iter_nodes(ancestor) if n.tag=="button" and n.attrs.get("id") in ids]
                        matches=[g for g in tab_groups if [identity for identity,_ in g[2]]==local]
                        if len(matches)==1:
                            selection=matches[0]
                            break
                        ancestor=parents.get(id(ancestor))
                    if selection is None or any(selection is g for _,g in matched):
                        matched=[]
                        break
                    matched.append((shell,selection))
            if len(matched)==len(shells) and matched:
                last_anchor = ""
                for n in iter_nodes(article):
                    if (n.tag == "div" and not (n.attrs.get("id") or "").startswith("chart-")
                            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]+", n.attrs.get("id") or "")):
                        if any(h.tag in {"h2","h3","h4"} and text_of(h).strip() for h in iter_nodes(n)):
                            last_anchor=n.attrs["id"]
                    for shell, (content, videos, identities) in matched:
                        if n is not shell:
                            continue
                        if content:
                            shell.children = content
                            restored_modal_urls.update(videos)
                        else:
                            # Interactive chart/demo cannot be faithfully
                            # rendered offline; preserve exact labels and
                            # the enclosing verified article anchor.
                            labels="、".join(label for _,label in identities) if chinese else ", ".join(label for _,label in identities)
                            para=node_type("p")
                            para.children=[("互动示例：" if chinese else "Interactive examples: ")+labels]
                            shell.children=[para]
                            add_source_link(shell,last_anchor,"在原文中查看交互示例" if chinese else "View interactive examples on the original page")

        groups, accordion_videos = _accordion_groups(payload, base_url, node_type, chinese)
        if len(articles) == 1 and groups:
            placeholders = []
            for parent in iter_nodes(article):
                if parent.tag not in {"div", "section"} or text_of(parent).strip():
                    continue
                templates = [n for n in children(parent) if n.tag == "template" and re.fullmatch(r"B:[0-9a-f]+", n.attrs.get("id", ""))]
                if len(templates) == 1:
                    placeholders.append((parent, templates[0].attrs["id"]))
            # Only the exact deferred placeholders are replaced, and only
            # when every structured accordion has a matching ordered slot.
            if len(placeholders) == len(groups) and [key for _, key in placeholders] == [f"B:{i:x}" for i in range(len(groups))]:
                for (parent, _), group in zip(placeholders, groups):
                    parent.children = group
                restored_modal_urls.update(accordion_videos)

        # The carousel is a site recommendation widget after citations, not
        # an authored "Keep reading" section in the article's prose.
        sections = children(article)
        if len(sections) >= 2:
            related = sections[-1]
            # Older articles wrap the same carousel in a spacing-only div.
            nested = children(related)
            if len(nested) == 1 and has_class(nested[0], "@container", "w-full") and text_of(nested[0]) == text_of(related):
                related = nested[0]
            parts = children(related)
            if (len(parts) == 1 and has_class(related, "@container", "w-full")
                    and has_class(parts[0], "col-span-full", "min-w-0")
                    and text_of(parts[0]) == text_of(related)):
                parts = children(parts[0])
            if (related.tag == "div" and has_class(related, "@container", "w-full")
                    and len(parts) == 2 and has_class(parts[0], "max-w-container", "mb-8", "justify-between")
                    and any(n.tag in {"h2", "h3"} and text_of(n).strip() in {"Keep reading", "Related articles", "继续阅读", "相关文章"} for n in iter_nodes(parts[0]))
                    and all(_locale_path(urlsplit(n.attrs.get("href") or "").path).rstrip("/") in {"/news", "/stories"}
                            for n in iter_nodes(parts[0]) if n.tag == "a")
                    and any(has_class(n, "snap-x", "snap-mandatory", "overflow-x-auto")
                            for n in iter_nodes(parts[1]))):
                cards = [n for n in iter_nodes(parts[1]) if n.tag == "div" and has_class(n, "snap-start")]
                def is_recommendation(card):
                    nodes = list(iter_nodes(card))
                    links = [n for n in nodes if n.tag == "a" and n.attrs.get("aria-label")]
                    if len(links) != 1:
                        return False
                    try:
                        dest = urlsplit(urljoin(base_url, links[0].attrs.get("href") or ""))
                    except ValueError:
                        return False
                    return (dest.scheme == "https" and dest.hostname == "openai.com"
                            and _locale_path(dest.path).startswith(("/index/","/business/","/global-affairs/","/signals/"))
                            and (any(n.tag == "img" and n.attrs.get("data-nosnippet") == "true" for n in nodes)
                                 or (any(n.attrs.get("data-video-container") == "true" for n in nodes)
                                     and any(n.tag == "button" and n.attrs.get("aria-label") in {"Play video", "播放视频"} for n in nodes)))
                            and re.sub(r"\s+", "", text_of(card)) == re.sub(r"\s+", "", text_of(links[0])))
                # Do not remove any prose that sits outside the two verified
                # carousel header/card regions, even if valid cards are present.
                covered_text = text_of(parts[0]) + "".join(text_of(card) for card in cards)
                if (len(cards) >= 2 and all(is_recommendation(card) for card in cards)
                        and re.sub(r"\s+", "", covered_text) == re.sub(r"\s+", "", text_of(related))):
                    related.skip = True
                    for node in iter_nodes(related):
                        node.skip = True

        actual = [(label, url) for label, url in records if url not in restored_modal_urls]
        containers = [n for n in iter_nodes(root) if n.attrs.get("data-video-container") == "true" and not n.skip]
        article_containers = [n for n in iter_nodes(article) if n.attrs.get("data-video-container") == "true" and not n.skip]
        # An authored standalone player is distinct from recommendation
        # cards. Match its real container class hierarchy, not dimensions.
        primary=[]
        for node in iter_nodes(article):
            if (node.tag=="div" and has_class(node,"max-w-container-desktop","relative","min-h-0","w-full")
                    and not has_class(node,"overflow-hidden")):
                nested=[n for n in iter_nodes(node) if n.attrs.get("data-video-container")=="true" and not n.skip]
                if len(nested)==1:
                    primary.extend(n for n in nested if not any(n is previous for previous in primary))
        actual_video_restored = len(articles) == 1 and bool(actual) and (len(actual) == len(containers)
            or (len(actual)==1 and len(primary)==1)
            or (accordion_videos and accordion_videos.issubset(restored_modal_urls) and len(actual) == len(article_containers)))
        if actual_video_restored:
            heading = node_type("h2")
            heading.children = ["原文视频" if chinese else "Original videos"]
            article.children.append(heading)
            for index, (label, url) in enumerate(actual, 1):
                link = node_type("a", {"href": url})
                clean_label = label.strip().strip('"').strip()
                # Bracketed production placeholders are not useful labels
                # and nested brackets break the offline Markdown reader.
                if "[FPO]" in clean_label.upper():
                    clean_label = ""
                clean_label = clean_label.replace("[", "［").replace("]", "］")
                link.children = [clean_label or (f"观看原文视频 {index}" if chinese else f"View original video {index}")]
                paragraph = node_type("p"); paragraph.children = [link]; article.children.append(paragraph)

        # Preserve source-relative access to unsnapshotable interactive content.
        # The SSR placeholder has no author prose, media, or caption to copy.
        # Require the actual content-column and component-group structure,
        # tab controls plus React's deferred template, never prose keywords.
        for column in (n for n in iter_nodes(article) if n.tag == "div"
                       and (has_class(n, "multi-column") or "data-toc-content" in n.attrs)):
            last_anchor = ""
            linked = set()
            for component in children(column):
                anchor = article_anchor(component)
                if anchor:
                    last_anchor = anchor
                if (component.tag != "div" or not has_class(component, "group", "col-span-full")
                        or text_of(component).strip()):
                    continue
                nodes = list(iter_nodes(component))
                # A video container with a failed/deferred React payload is still
                # identifiable as an authored video, even with no media URL.
                # Link the enclosing section (or the article before its first heading).
                if (not actual_video_restored and any(n.tag == "figure" for n in nodes)
                        and any(n.attrs.get("data-figure-content") == "true" for n in nodes)
                        and any(n.attrs.get("data-video-container") == "true" for n in nodes)
                        and any(n.tag == "template" and "data-dgst" in n.attrs for n in nodes)
                        and not any(n.tag in {"img", "audio", "video", "a"} and not n.skip for n in nodes)):
                    key = ("video", last_anchor)
                    if key not in linked:
                        add_source_link(component, last_anchor, "View the video on the original page")
                        linked.add(key)
                    continue
                if not any(n.tag == "div" and has_class(n, "group/component-group")
                           and n.attrs.get("data-layout") == "1-column-grid" for n in nodes):
                    continue
                # Known embedded page: use the figure's real anchor, not the
                # iframe URL (which would run external HTML in the reader).
                figures = [n for n in nodes if n.tag == "figure"
                           and re.fullmatch(r"[a-zA-Z0-9_-]+", n.attrs.get("id") or "")]
                target = ""
                if len(figures) == 1:
                    embeds = [n for n in iter_nodes(figures[0]) if n.tag == "iframe"
                              and n.attrs.get("title") and n.attrs.get("loading") == "lazy"]
                    if len(embeds) == 1:
                        src = urlsplit(embeds[0].attrs.get("src") or "")
                        if src.scheme == "https" and src.hostname == "cdn.openai.com" and src.path.startswith("/ctf-cdn/"):
                            target = figures[0].attrs["id"]
                if not target and last_anchor:
                    tabs = [n for n in nodes if n.tag == "button" and n.attrs.get("role") == "tab"
                            and n.attrs.get("aria-controls")]
                    if (len(tabs) >= 2 and any(n.tag == "template" and (n.attrs.get("id") or "").startswith("B:") for n in nodes)
                            and not any(n.tag in {"img", "audio", "video", "a"} and not n.skip for n in nodes)):
                        target = last_anchor
                if target and ("interactive", target) not in linked:
                    add_source_link(component, target, "View the interactive example on the original page")
                    linked.add(("interactive", target))

        # Reconstructed tab/accordion content may contain the same redundant
        # emphasis as the server-rendered article.
        clean_emphasis(article)

    for component in list(iter_nodes(root)):
        if component.skip or component.tag != "div":
            continue
        # Testimonial quotes/attribution are outside the controls. Remove only the
        # number next to the two specifically identified carousel buttons.
        if component.attrs.get("data-testid") == "testimonial-carousel-controls":
            direct = children(component)
            controls = {node.attrs.get("aria-label") for node in iter_nodes(component) if node.tag == "button"}
            if {"Previous testimonial", "Next testimonial"} <= controls:
                for node in direct:
                    if node.tag == "span" and has_class(node, "text-meta", "text-primary-60"):
                        count = text_of(node).strip().split()
                        if len(count) == 3 and count[1] == "of" and count[0].isdigit() and count[2].isdigit():
                            node.skip = True
        # The quote's audio player nests the label/button row and media element
        # as siblings. Project its real HTTPS source into a plain Markdown link.
        direct = children(component)
        audio = [node for node in direct if node.tag == "audio"]
        player = [node for node in direct if node.tag == "div"
                  and has_class(node, "flex-col", "items-center")]
        if len(audio) != 1 or len(player) != 1:
            continue
        for row in children(player[0]):
            if row.tag != "div" or not has_class(row, "items-center", "gap-4"):
                continue
            row_children = children(row)
            if not any(n.tag == "button" and n.attrs.get("aria-label") == "Play audio" for n in row_children):
                continue
            labels = [n for n in row_children if n.tag == "span" and has_class(n, "text-meta")
                      and text_of(n).strip() == "Listen"]
            if len(labels) != 1:
                continue
            sources = [n for n in children(audio[0]) if n.tag == "source" and n.attrs.get("src")]
            raw = audio[0].attrs.get("src") or (sources[0].attrs["src"] if len(sources) == 1 else "")
            if not raw:
                continue
            try:
                url = urljoin(base_url, raw)
                source = urlsplit(url)
            except ValueError:
                continue
            if (source.scheme != "https" or source.hostname != "assets.ctfassets.net"
                    or not source.path.startswith("/kftzwdyauwt9/")
                    or not source.path.lower().endswith((".wav", ".mp3", ".m4a", ".ogg", ".webm"))):
                continue
            link = node_type("a", {"href": url})
            link.children = ["Listen to the audio clip"]
            labels[0].children = [link]
