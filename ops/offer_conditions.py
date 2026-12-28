"""Bilingual eligibility, usage and delivery conditions for free offers."""
import re


_ACCESS = re.compile(
    r"(?P<card>信用卡|绑卡|\b(?:credit|payment) card\b)|"
    r"(?P<method>付款方式|\bpayment method\b)|"
    r"(?P<identity>实名(?:认证)?|身份(?:验证|认证)|\b(?:(?:id|identity|real[ -]name)[ -]"
    r"(?:verification|authentication|verified)|verified identit(?:y|ies))\b)", re.I)
_WAIVER_BEFORE = re.compile(
    r"(?:免|无需|不用|不需(?:要)?)(?:绑(?:定)?|提供|添加|进行|完成)?\s*$|"
    r"\b(?:no|without|optional|no need to|(?:do|does)(?: not|n't) (?:require|need|add|provide|link))\s+"
    r"(?:adding |providing |linking |completing |to (?:add|provide|link) )?(?:an? )?$", re.I)
_NEGATED = re.compile(
    r"未(?:完成)?\s*$|\b(?:not|haven't|hasn't|never|don't|doesn't)\s+"
    r"(?:(?:yet|completed|passed|undergone|need to|required to|have to)\s+)*(?:an? )?$", re.I)
_WAIVER_AFTER = re.compile(
    r"^\s*(?:可选|非必需|(?:(?:is|are) )?(?:optional|unnecessary|"
    r"(?:not|isn't|aren't) (?:required|needed|mandatory|necessary))\b)", re.I)
_ALTERNATIVE = re.compile(r"或|\bor\b", re.I)


def _access_conditions(text: str) -> set:
    """Scope a waiver to its own requirement and preserve alternative routes."""
    conditions = set()
    previous = None
    for match in _ACCESS.finditer(text):
        between = text[previous.end() if previous else 0:match.start()]
        if previous and _ALTERNATIVE.search(between):
            conditions.add(("either", frozenset((previous.lastgroup, match.lastgroup))))
        if _NEGATED.search(between):
            state = "negated"
        elif _WAIVER_BEFORE.search(between) or _WAIVER_AFTER.match(text[match.end():]):
            state = "waived"
        else:
            state = "required"
        conditions.add((match.lastgroup, state))
        previous = match
    return conditions


# Match the restriction, not an isolated keyword such as "Developer Program".
_PURPOSES = {
    "development": r"开发(?!者)|\bdevelopment\b",
    "testing": r"测试|\btesting\b",
    "evaluation": r"评估|\bevaluation\b",
    "basic_inference": r"基础模型推理|\b(?:basic model inference|inference (?:on|with) basic models)\b",
    "production": r"生产用途|生产环境|\bproduction\b",
}
_EXCLUSIVE = re.compile(r"(?<!不)(?:仅|只)(?:供|限|用于)?|(?<!not )\b(?:only|solely|exclusively|(?:limited|restricted) to)\b", re.I)
_REGIONS = {"北京": "Beijing", "上海": "Shanghai", "广州": "Guangzhou", "深圳": "Shenzhen", "杭州": "Hangzhou"}
_OUTSIDE = re.compile(r"(?:除|不在|非|\b(?:outside|except|excluding|not in)(?: of)?(?: the)?)\s*$", re.I)
_CONDITIONS = {
    "other_regions_excluded": r"其他地[域区]不适用|\bother regions (?:are )?(?:excluded|not (?:eligible|supported))\b|"
                              r"\b(?:excludes?|not (?:available|applicable|apply) (?:in|to)) other regions\b",
    "primary_shared": r"主账[号户]共享|\bshared (?:across|by|under|within|at) (?:the |a )?(?:primary|main) account\b",
    "per_subaccount": r"每个子账[号户]|\b(?:per|each) sub[ -]?account\b",
    "manual_claim": r"手动领取|\b(?:manually claim(?:able|ed)?|claim(?:ed)? (?:manually|by hand)|manual claim)\b",
    "automatic": r"自动(?:发放|领取|到账)|\bautomatic(?:ally)? (?:grant|credit|issu|award)",
    "batches": r"分批|\bin (?:multiple )?batches\b",
    "new_customer": r"新客|新用户|新号|新账[号户]|\bnew (?:[\w-]+ ){0,4}(?:customers?|users?|accounts?)\b",
    "activation": r"注册开通后|\b(?:(?:registration|sign[ -]?up) and activation|activating (?:your|the) (?:account|service))\b",
}


def offer_conditions(text: str) -> frozenset:
    conditions = _access_conditions(text)
    for key, pattern in _CONDITIONS.items():
        for match in re.finditer(pattern, text, re.I):
            before = text[:match.start()]
            negated = _NEGATED.search(before) or _WAIVER_BEFORE.search(before)
            conditions.add((key, "negated" if negated else "present"))
    for city, name in _REGIONS.items():
        for match in re.finditer(rf"{city}地[域区]|\b{name}\b(?! (?:time|standard time))", text, re.I):
            outside = (_OUTSIDE.search(text[:match.start()]) or
                       re.match(r"(?:以外|之外|除外|不适用| (?:region )?is excluded)", text[match.end():], re.I))
            conditions.add(("excluded_region" if outside else "region", name))
    for clause in re.split(r"[。；;\n（）()]|(?<=\.)\s+", text):
        if _EXCLUSIVE.search(clause):
            for key, pattern in _PURPOSES.items():
                if re.search(pattern, clause, re.I):
                    conditions.add(("only", key))
    return frozenset(conditions)

def parse_deadline(value: str):
    """An inclusive calendar date, or an exact offset-aware end instant."""
    from datetime import date, datetime
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})", value):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    raise ValueError("deadline must be a date or an offset-aware timestamp")


def deadline_active(value: str, today=None) -> bool:
    from datetime import date, datetime, timezone, timedelta
    deadline = parse_deadline(value)
    if isinstance(deadline, datetime):
        if isinstance(today, date) and not isinstance(today, datetime):
            # A day-only caller cannot determine an intraday boundary.
            return today <= deadline.date()
        now = today or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError("deadline comparison requires an offset-aware timestamp")
        return now < deadline
    now = today or datetime.now(timezone(timedelta(hours=8))).date()
    return (now.date() if isinstance(now, datetime) else now) <= deadline

# Shared display filter: preserve historical source evidence, withdraw expired claims.
_PROMO_END = re.compile(r"截止|截至|到期|结束|止至|限免至|限时免费至|until|end(?:s|ed)?\b", re.I)
_PROMO_ONSET = re.compile(r"将[^。；]{0,60}?(?:起|开始|后)[^。；]{0,24}?(?:收费|计费|扣费|收取|生效)|"
                          r"(?:20\d{2}[^。；]{0,32})(?:开始计费|恢复计费)", re.I)
_PROMO_DATE = re.compile(r"(20\d{2})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})(?:\s*日)?"
                         r"(?:[ T]\s*(\d{1,2}):(\d{2})(?::(\d{2}))?)?")


def promo_fragment_expired(fragment: str, today=None) -> bool:
    from datetime import date
    plain = re.sub(r"[*~]", "", fragment)
    if re.search(r"已(?:经)?过期", plain) and not re.search(
            r"(?:未确认|未核实|不确定|是否|可能|疑似)[^。；]*已(?:经)?过期", plain):
        return True
    if not (_PROMO_END.search(plain) or _PROMO_ONSET.search(plain)):
        return False
    deadlines = []
    for m in _PROMO_DATE.finditer(plain):
        try:
            d = date(int(m[1]), int(m[2]), int(m[3])).isoformat()
            if m[4] and re.search(r"北京时间|UTC\s*\+\s*8", plain, re.I):
                d += f"T{int(m[4]):02d}:{int(m[5]):02d}:{int(m[6] or 0):02d}+08:00"
                parse_deadline(d)
            deadlines.append(d)
        except ValueError:
            continue
    # Date ranges have both a start and end; separately describe earned coupon use.
    return bool(deadlines) and not deadline_active(max(deadlines), today)


def strip_dead_promos(text: str, today=None) -> str:
    if not isinstance(text, str) or not text:
        return text
    parts = re.split(r"([。；;\n])", text)
    out = []
    for i in range(0, len(parts), 2):
        seg = parts[i].strip()
        if seg and not promo_fragment_expired(seg, today):
            out.append(seg + (parts[i + 1] if i + 1 < len(parts) else ""))
    return re.sub(r"[；;，,、\s]+$", "", "".join(out)).strip()
