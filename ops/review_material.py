"""Stable source text for change detection, review excerpts and packet rechecks."""
import re

# This boundary is never presented as part of a quotable source fragment.
OMITTED = "\0"
RATE_HEADER = re.compile(
    r"限速|速率限制|请求上限|频率限制|每(?:个)?(?:账户|账号|用户)|吞吐上限|配额|限额|"
    r"\b(?:rate[ -]?limits?|quotas?|allowances?|per (?:account|user|key)|max(?:imum)? throughput)\b", re.I)
ELIGIBILITY = re.compile(
    r"仅限|仅适用|适用范围|专享|资格|学生|前置条件|受邀|邀请制|"
    r"(?:全体|所有|任何|企业|个人|付费|认证)(?:用户|客户|账[户号])|(?:需要?|须|无需)订阅|"
    r"\b(?:eligib(?:le|ility)|available to|open to|everyone|anyone|students?|"
    r"(?:all|any|verified|enterprise|paid) (?:customers?|accounts?|users?|organizations?)|"
    r"(?:invite|invitation|subscribers?|accounts?|users?|customers?|organizations?)[ -]only|"
    r"(?:subscription|membership) (?:is )?(?:not )?(?:needed|required|optional)|"
    r"only (?:for|available|on)|requires? (?:a )?(?:paid|subscription))\b", re.I)
_LIVE_HEADER = re.compile(
    r"(?:live|current|real[ -]?time)\s+(?:metrics?|performance|throughput|statistics)"
    r"(?:\s*\(live\))?|throughput\s*\(live\)|实时(?:指标|吞吐量?|性能)|当前在线|在线用户", re.I)
_PLAN_HEADER = re.compile(
    r"(?:[\w.-]+\s+){0,4}(?:tiers?|plans?|pricing|limits?|caps?)\b(?:\s+.*)?|"
    r"free|pro|(?:fixed|standard) rates|[\w.-]{0,16}(?:档位?|套餐|定价|限额|配额)", re.I)
_RATE = re.compile(
    r"(?:(?P<label>throughput|吞吐量?)[ \t:：]*)?[\d.,]+\s*"
    r"(?:(?P<seconds>tokens?|req(?:uest)?s?)\s*/\s*s(?:ec)?|"
    r"[rt]p[smhd]|qps|(?:tokens?|req(?:uest)?s?)\s*(?:/|per\s+)\s*"
    r"(?:seconds?|min(?:ute)?s?|hours?|days?|months?))", re.I)
_LIVE = re.compile(
    r"(?:live throughput|current throughput|实时吞吐量?|当前在线|在线用户)[ \t:：]*[\d.,]+"
    r"\s*(?:(?:tokens?|req(?:uest)?s?)\s*/\s*s(?:ec)?|ms|人)?|[\d.,]+\s*ms", re.I)


_REQUEST_DIAGNOSTIC = re.compile(
    r"This is the Trace Id: [0-9a-f]{32}|"
    r"Data fetched \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC\. Click to refresh\.",
    re.I)


def stable_lines(text: str, *, rate_rows: set[int] | None = None) -> list[str]:
    """Keep fixed table values with their headings, omitting volatile readings only."""
    lines = text.splitlines()
    # Flattened tables can contain several model names and column labels
    # between a heading and its values. Keep those rows with the policy.
    header = None
    live = False
    for i, raw in enumerate(lines):
        value = raw.strip()
        if not value:
            continue
        if _REQUEST_DIAGNOSTIC.fullmatch(value):
            lines[i] = OMITTED
            continue
        title = value.strip("# :：")
        # Explicit live sections end a preceding table. An unqualified
        # "Throughput" label can instead be a column in that table.
        if _LIVE_HEADER.fullmatch(title):
            header, live = None, True
        elif _LIVE.fullmatch(value):
            lines[i] = OMITTED
            if _LIVE_HEADER.match(value):
                header, live = None, True
        elif rate := _RATE.fullmatch(value):
            if header is not None:
                if rate_rows is not None:
                    rate_rows.update(range(header, i + 1))
                header = i + 1
            elif live or (rate["seconds"] and (rate["label"] or "token" in value.lower())):
                lines[i] = OMITTED
        # Policy markers anywhere in a composite heading take precedence
        # over the last table's live state, even in plain extracted text.
        elif RATE_HEADER.search(value) or _PLAN_HEADER.fullmatch(title) or (live and ELIGIBILITY.search(value)):
            header, live = i, False
        elif title.lower() in ("throughput", "吞吐量", "吞吐"):
            live = header is None
        # Flattening a live table can insert blank lines before model names
        # and readings. Only a new heading or prose ends that section.
        elif value.startswith("#") or len(value) > 200 or value.endswith(("。", ".", "！", "!")):
            header, live = None, False
    return lines
