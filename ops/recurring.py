"""Evidence and bilingual scope checks shared by daily review and quota rendering."""
import re
from collections import Counter
from decimal import Decimal
from typing import NamedTuple

from ops.offer_conditions import offer_conditions


_PERIODS = {
    key: re.compile(rf"[每按/]{zh}|\b(?:{adverb}|(?:per|a|each|every) {key})\b|/{key}\b", re.I)
    for key, zh, adverb in (("day", "[天日]", "daily"), ("week", "周", "weekly"),
                            ("month", "月", "monthly"), ("year", "年", "yearly|annually"))
}
_STANDING = re.compile(r"长期|常设|永久|(?<![\d.])0\s*元|\b(?:recurring|permanent(?:ly)?|zero.cost)\b", re.I)
_RESTRICTED_OFFER = re.compile(
    r"一次性|注册赠|新用户|限时|试用|首充|首月|前\s*[\d一二三六十]+\s*(?:个?月|天|周)|"
    r"到期|有效期为|仅限付费|付费套餐|付费订阅|付费账户|付费用户|"
    r"\b(?:trial|signup|sign.up|one.time|new users?|limited.time|first (?:\d+ )?(?:months?|days?|weeks?)|"
    r"expires?|paid plan|paid subscription|paid accounts?)\b", re.I)

# Bind each number to its own magnitude and unit. A set of digits cannot
# distinguish requests from tokens or a daily limit from a monthly one.
_SCALES = {"千": "k", "thousand": "k", "万": "wan", "百万": "m", "million": "m",
           "亿": "yi", "billion": "b"}
_UNITS = {
    "calls": r"次(?:请求|调用)?|请求|calls?\b|requests?\b",
    "tokens": r"tokens?\b|词元|令牌",
    "neurons": r"neurons?\b|神经元",
    "yuan": r"元|人民币|yuan\b|cny\b|rmb\b|[¥￥]",
    "usd": r"美元|usd\b|dollars?\b|\$",
    "credits": r"积分|点数|credits?\b|points?\b",
    "percent": r"[%％]",
    **{unit: unit + r"\b" for unit in ("rps", "rpm", "rpd", "tps", "tpm", "tpd")},
}
_QUANTITY = re.compile(
    r"(?:(?P<prefix>[$¥￥])\s*)?(?P<number>\d+(?:\.\d+)?)\s*"
    r"(?P<scale>百万|千|万|亿|thousand\b|million\b|billion\b|[kmb]\b)?\s*"
    r"(?:free\s+|免费)?(?:API\s*)?"
    r"(?P<unit>" + "|".join(_UNITS.values()) + r")?", re.I)


def _periods(text: str) -> set[str]:
    return {key for key, pattern in _PERIODS.items() if pattern.search(text)}


def _quantities(text: str):
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    start = 0
    for match in _QUANTITY.finditer(text):
        scale = (match["scale"] or "").lower()
        # "$100 credit" is denominated in dollars, unlike "100 credits".
        unit = match["prefix"] or match["unit"] or ""
        name = next((k for k, pattern in _UNITS.items() if re.fullmatch(pattern, unit, re.I)), "")
        yield match["number"], _SCALES.get(scale, scale), name, text[start:match.start()]
        start = match.end()


def _amounts(text: str) -> Counter:
    return Counter((number, scale, unit) for number, scale, unit, _ in _quantities(text))


_FREE = re.compile(r"免费|(?<![\d.])0\s*元|\b(?:free|zero.cost)\b", re.I)
_UNLIMITED = re.compile(r"无限|不限(?:量|次|额|制)|无上限|不限\s*(?:请求|调用|用量)|"
                        r"\b(?:unlimited|unmetered|uncapped|without limits?|no (?:usage )?(?:cap|limit)s?)\b", re.I)
_PERMANENT = re.compile(r"永久|永远|\b(?:permanent(?:ly)?|forever)\b", re.I)
_NON_GRANT = re.compile(r"并无|并非|不提供|不含免费|无免费|不再免费|不免费|非免费|不能用于|失败请求|计入.{0,6}上限|"
                        r"\b(?:no free|not (?:free|included|unlimited)|no longer free|failed requests?)\b", re.I)
_MODEL_ID = re.compile(r"(?<![a-z0-9])[a-z][a-z0-9]*[-.][a-z0-9.-]*\d[a-z0-9.-]*(?<![.-])", re.I)
_USAGE_UNITS = {"calls", "tokens", "credits", "neurons"}
_TOP_UP = re.compile(r"充值(?!手续费)|首充|\btop[ -]?ups?\b", re.I)
_PROMOTION = re.compile(r"(?:另|再|额外|加|同时)(?:赠|送)|赠送|起步价|充值\s*[*$¥￥\d. ]+起|\bbonus\b", re.I)
_PAYMENT_CONDITION = re.compile(
    r"须|需要|需先|仅限|方可|才可|才能|才有|可用|激活|解锁|资格|"
    r"\b(?:require[ds]?|only|must|after|eligible|unlock)\b", re.I)
_WAIVED_SUBSCRIBER = re.compile(r"(?:无需|不需(?:要)?|不用)(?:成为|为)[^。，；,;\n]{0,24}订阅用户")
_WAIVED_PAYMENT = re.compile(
    r"\bno (?:[$¥￥]\d+(?:\.\d+)? )?(?:monthly |annual |paid )*(?:subscription|membership|plan)"
    r"(?: (?:is )?(?:required|needed))?\b|"
    r"\b(?:paid )?(?:plan|subscription|membership) (?:is not|isn't|not) (?:required|needed|mandatory|necessary)\b|"
    r"(?:无需|不需(?:要)?|不用|免)(?:支付|缴纳)?\s*(?:任何|任何形式的|[$¥￥]?\s*\d+(?:\.\d+)?\s*元?)?\s*"
    r"(?:付费(?:订阅|套餐)?|充值|押金|保证金|缴费|购买订阅|订阅费|费用)|"
    r"\b(?:no|without(?: a)?) (?:paid (?:plan|subscription)|deposit|purchase|payment|fees?|charge|top[ -]?up)"
    r"(?: (?:is )?(?:needed|required))?\b", re.I)
_PAID_ACCESS = re.compile(
    r"(?:须|需|必须|仅限|先).{0,12}(?:付费|缴费|购买|订购|押金|保证金|支付|付款|订阅费)|"
    r"(?:购买|支付|付费|订购|押金|保证金).{0,20}(?:方可|才可|才能|激活|解锁)|"
    r"\b(?:requires?|must|after|only with|subject to).{0,24}"
    r"\b(?:deposit|payment|purchase|paid subscription|paid plan|pay)\b|"
    r"\b(?:deposit|payment|purchase|subscription fee|fee) (?:is |will be )?(?:required|mandatory|needed)\b", re.I)
_CHARGED_SUMMARY = re.compile(
    r"付费|收费|扣费|扣款|收取费用|支付费用|缴费|按量计费|另行计费|付款|"
    r"\b(?:paid|billed|charged|payable|payment|charges? apply|costs money|at a cost|"
    r"(?:with|for|subject to) (?:a |an )?(?:\w+ )?(?:fee|charge)|subscribers? only)\b", re.I)
_EXTRA_USAGE = re.compile(r"更高(?:限额|额度|配额)|超额(?:后|部分|每)|超出.{0,12}后|\b(?:higher limits?|overages?)\b", re.I)
_PLAN = re.compile(r"\b(?:subscription|membership|plan)\b|订阅|会员|套餐", re.I)
_SEPARATE = re.compile(r"另有|另提供|可选|独立|另外|\b(?:separate|optional|another|also offer)\b", re.I)
_MANDATORY = re.compile(r"须|需(?:要)?(?:先)?(?:开通|订阅|支付|购买|为|成为)|必要条件|方可|才(?:可|能)|"
                        r"订阅用户专享|仅限(?:已)?订阅|仅限\s*\w*\s*会员|"
                        r"\bonly (?:available )?(?:to|for) subscribers?\b|"
                        r"\b(?:requires?|required|mandatory|must|only with|needed for access|subscribers? only)\b", re.I)
_NEGATED_REQUIREMENT = re.compile(
    r"(?:无需|不需(?:要)?|不用)先?(?=订阅|开通|购买|成为|为)|"
    r"\b(?:not (?:required|needed|mandatory|necessary)|do(?:es)?(?: not|n't) require)\b", re.I)
_PLAN_PRONOUN = re.compile(r"\b(?:requires? it|must (?:have it|subscribe)|it (?:is )?(?:required|mandatory|needed))\b", re.I)
_PLAN_PREDICATE = re.compile(
    r"^(?:(?:is |remains )?(?:required|mandatory|necessary|needed)\b|"
    r"(?:必须|须|需要?)先?(?:开通|购买|订阅)(?!账[号户]))", re.I)
_PLAN_REFERENCE = re.compile(
    r"^(?:该(?:套餐|订阅|会员)|此(?:套餐|订阅)|\b(?:it|(?:this|that|the) (?:plan|subscription|membership))\b)", re.I)
_FREE_SUBJECT = re.compile(
    r"(?:但|而|其中|不过)?\s*(?:免费(?:额度|用量|档|层|配额|权益|套餐)|"
    r"(?:(?:but|while|and) )?(?:the )?free (?:tier|plan|allowance|quota|access)\b)", re.I)


def _has_price(text: str) -> bool:
    return any(unit in {"usd", "yuan"} and float(number) > 0 for number, _, unit in _amounts(text))


def _payment_terms(text: str) -> str:
    return _NEGATED_REQUIREMENT.sub("", _WAIVED_PAYMENT.sub("", text))


def _requires_plan(text: str) -> bool:
    # Keep the obligation with its object. Registration may be required
    # even when the very next condition explicitly waives a subscription.
    # A conjunction can introduce a second predicate of the same plan.
    # Only inherit the subject for a bare predicate, never for a new noun.
    previous_plan = False
    for part in re.split(r"但是?|而|(?=免订阅|无需|不用|不需|do(?:es)?(?: not|n't) require)|\b(?:but|while)\b", text, flags=re.I):
        terms = _payment_terms(part.strip())
        plan = _PLAN.search(terms) or re.search(r"\bsubscribers?\b", terms, re.I)
        if (_PLAN_PRONOUN.search(terms) or (plan and _MANDATORY.search(terms))
                or (previous_plan and _PLAN_PREDICATE.match(terms))):
            return True
        previous_plan = bool(plan)
    return False


def _requires_payment(clause: str) -> bool:
    # Different units (a price vs a request count) do not imply separate
    # offers. Only an explicit independent bonus or price can be ignored.
    # Adding a payment method is an eligibility condition, not a charge.
    text = _CARD.sub("", _payment_terms(clause))
    # A price and an access condition can be separated by the billing
    # period. A standalone price or an optional upgrade is not a prerequisite.
    if _PLAN.search(text) and _has_price(text) and _requires_plan(clause):
        return True
    return bool(_PAID_ACCESS.search(text) or
                (_TOP_UP.search(text) and (_PAYMENT_CONDITION.search(text) or not _PROMOTION.search(text))))


def _offer_clauses(text: str):
    # Keep comma-delimited conditions with the grant. A separately priced
    # top-up or bonus is a new offer even when written on the same line.
    for clause in re.split(r"(?<=[。！？!?；;])|(?<=\.)\s+|\n+", text):
        # Only split a model list when a new named subject follows an
        # independent statement. A trailing "仅限试用" stays with its model.
        start = 0
        for comma in re.finditer(r"[，,]\s*", clause):
            left = clause[start:comma.start()]
            right = clause[comma.end():].lstrip("*'‘“「\x60")
            if (right.startswith("另赠") or _EXTRA_USAGE.match(right)
                    # A new free-tier subject ends the preceding priced plan.
                    or (_FREE_SUBJECT.match(right) and _PLAN.search(left) and _has_price(left))
                    or (_SEPARATE.match(right) and _PLAN.search(right) and _has_price(right))
                    or (_TOP_UP.match(right) and not _requires_payment(right))
                    or (_MODEL_ID.search(left) and (_FREE.search(left) or _RESTRICTED_OFFER.search(left))
                        and _MODEL_ID.match(right))):
                yield left.strip()
                start = comma.end()
        if clause[start:].strip():
            yield clause[start:].strip()


def _field_clauses(value):
    """Join a plan to its explicit continuation, including adjacent list items."""
    previous = ""
    for text in value if isinstance(value, list) else [value]:
        if not isinstance(text, str):
            continue
        for clause in _offer_clauses(text):
            # A change of subject does not end a price condition when the
            # free allowance explicitly requires the preceding plan. Exclude
            # the subject itself ("free plan") from the reference check.
            subject = _FREE_SUBJECT.match(clause)
            refers_back = _PLAN_REFERENCE.match(clause) or (subject and _requires_plan(clause[subject.end():]))
            if (_PLAN.search(previous) and refers_back and _requires_payment(previous + " " + clause)):
                previous += " " + clause
            else:
                if previous:
                    yield previous
                previous = clause
    if previous:
        yield previous


def _independent_plan(clause: str, quote: str) -> bool:
    """A separate priced allocation does not constrain the free allowance."""
    if (not _PLAN.search(clause) or not _has_price(clause) or _requires_payment(clause)
            or _SCOPE_LIMIT.search(clause)):
        return False
    own_usage = {q for q in _amounts(clause) if q[2] in _USAGE_UNITS}
    return bool(_SEPARATE.match(clause) or
                (own_usage and own_usage.isdisjoint(_amounts(quote))))


def _grant(field: str, text: str) -> bool:
    """A reset time, rate limit or usage policy is not itself an allocation."""
    periods = _periods(text)
    terms = _WAIVED_PAYMENT.sub("", text)
    if (len(periods) > 1 or _RESTRICTED_OFFER.search(terms) or _NON_GRANT.search(terms)
            or (not _FREE.search(text) and _CHARGED_SUMMARY.search(terms))):
        return False
    usage = any(unit in _USAGE_UNITS for _, _, unit in _amounts(text))
    if usage and periods and (field == "free_quota" or _FREE.search(text)):
        return True
    if not _FREE.search(text):
        return False
    if _UNLIMITED.search(text) or _STANDING.search(text):
        return True
    # A named free tier/model may be offered without a published quota.
    return bool(re.search(r"免费层可用|免费领取|免费档可用|本身免费|标(?:明|注)?[“「]?免费|"
                          r"(?:free tier|免费层).{0,20}(?:available|includes|可用|提供)", text, re.I))


def _restricts_grant(field: str, clause: str, quote: str) -> bool:
    payment = _requires_payment(clause)
    if not payment and not _RESTRICTED_OFFER.search(_WAIVED_PAYMENT.sub("", clause)):
        return False
    if field in ("validity", "preconditions"):
        return True
    # Restrictions on a different named model or a distinct promotional
    # allocation do not invalidate the quoted entitlement.
    models = set(_MODEL_ID.findall(clause.lower()))
    quoted_models = set(_MODEL_ID.findall(quote.lower()))
    if models and quoted_models and models.isdisjoint(quoted_models):
        return False
    if payment and quote not in clause and not models & quoted_models:
        # The charge must explicitly belong to usage outside the grant.
        if _EXTRA_USAGE.search(clause) and not _EXTRA_USAGE.search(quote):
            return False
        if (models and not quoted_models and re.search(r"模型需付费|models? require payment", clause, re.I)
                and re.search(r"共享|账号级|\b(?:shared|account-wide)\b", quote, re.I)):
            return False
    if payment or models & quoted_models:
        return True
    if field == "free_models" and quote not in clause:
        # Individual model entries do not qualify a different grant unless
        # they refer to the same named model or the same rate.
        if (_periods(clause) != _periods(quote) or not (_amounts(clause) & _amounts(quote))):
            return False
    if re.search(r"(?:历史|此前|无独立).{0,14}注册(?:赠|专享)", clause):
        return False
    amounts = {v for v in _amounts(clause) if v[2] in _USAGE_UNITS | {"yuan", "usd"}}
    if amounts and amounts.isdisjoint(_amounts(quote)) and re.search(
            r"赠|首充|试用|充值|代金券|trial|bonus|top.up|signup", clause, re.I):
        return False
    return True


class _GrantScope(NamedTuple):
    audience: set[str]
    required: set
    optional: set


def _grant_scope(facts: dict, quote: str) -> _GrantScope | None:
    """Bind an allocation to its restrictions, even when stored in other fields."""
    if not isinstance(quote, str) or not quote.strip():
        return None
    found = False
    scope = _scope(quote)
    conditions = set(offer_conditions(quote))
    optional = set()
    if facts.get("no_card") is True:
        optional.add(("card", "waived"))
    if not scope and not conditions and _SCOPE_LIMIT.search(quote):
        return None
    named = set(_MODEL_ID.findall(quote.lower()))
    for field in ("summary", "free_quota", "validity", "preconditions", "free_models", "tier_caveats"):
        for clause in _field_clauses(facts.get(field)):
            if quote not in clause and _independent_plan(clause, quote):
                continue
            if _restricts_grant(field, clause, quote):
                return None
            if quote in clause and quote.strip().rstrip("。！？!?.；;") == clause.rstrip("。！？!?.；;"):
                found |= _grant(field, quote)
                continue
            if (field in ("preconditions", "tier_caveats", "validity")
                    or _FREE_SUBJECT.match(clause) or _SCOPE_LIMIT.search(clause)):
                models = set(_MODEL_ID.findall(clause.lower()))
                if models and named and models.isdisjoint(named) and field != "preconditions":
                    continue
                qualifiers = offer_conditions(clause)
                if field == "preconditions" or _SCOPE_LIMIT.search(clause) or any(k == "only" for k, _ in qualifiers):
                    conditions.update(qualifiers)
                elif not _EXTRA_USAGE.search(clause):
                    # A separate caveat may be abbreviated, never inverted.
                    optional.update(qualifiers)
                if field == "preconditions" or _SCOPE_LIMIT.search(clause) or _AUDIENCE.search(clause):
                    required = _scope(clause)
                    if not required and not qualifiers and _SCOPE_LIMIT.search(clause):
                        return None
                    scope.update(required)
    if facts.get("no_card") is True:
        if ("card", "required") in conditions:
            return None
        optional.discard(("card", "required"))
    return _GrantScope(scope, conditions, optional) if found else None


def _quoted_recurring(facts: dict, quote: str) -> bool:
    return _grant_scope(facts, quote) is not None


_SCOPE_LIMIT = re.compile(
    r"(?:仅限|只限|仅适用|只适用|限定|限于)(?!\s*(?:每(?:秒|分钟|小时|日|月)|\d+\s*(?:个|次|请求|tokens?)))|"
    r"[仅只](?:指定|部分|特定|某些)模型|"
    r"\b(?:only (?:available|for|to|on|select(?:ed)?|specific|certain)|(?:limited|restricted) to|"
    r"(?:students?|models?|users?|accounts?) only)\b", re.I)
_SCOPE_MARKERS = {
    "other_models": r"(?:其他|其它|其余|别的)模型|\b(?:other|additional|remaining) models?\b",
    "selected": r"(?:指定|部分|特定|限定|某些)(?:的)?模型|\b(?:select(?:ed)?|specific|some|certain) models?\b",
    "all_models": r"(?:所有|全部|任意|全系|全量|全部的)模型|全模型|\b(?:all|any|every) models?\b",
    "everyone": r"所有用户|全体用户|任何人|\b(?:everyone|anyone|all users?)\b",
    "students": r"学生|\bstudents?\b",
    "teachers": r"教师|老师|\b(?:teachers?|educators?)\b",
    "subscribers": r"订阅用户|订阅者|\bsubscribers?\b",
    "enterprise": r"企业(?:用户|客户|账户|账号)|\benterprise (?:users?|customers?|accounts?)\b",
    "noncommercial": r"非商用|非商业|\bnon[ -]?commercial\b",
    "personal": r"个人用户|个人使用|\b(?:individual users?|personal use)\b",
}
_AUDIENCE = re.compile("|".join(_SCOPE_MARKERS[k] for k in (
    "students", "teachers", "subscribers", "enterprise", "noncommercial", "personal", "selected")), re.I)
_WAIVED_SCOPE = re.compile(
    r"(?:无需|不需(?:要)?|不限于|不局限于|不(?:仅|只)限于?|不要求|"
    r"\bnot (?:(?:limited|restricted) to|only))\s*$", re.I)
_NEGATED_SCOPE = re.compile(
    r"(?:非|不是|排除|不含|\b(?:non[- ]|except |excluding |no |not ))\s*$", re.I)
_EXCLUDED_SCOPE = re.compile(
    r"^\s*(?:(?:用户)?(?:除外|不可用|不适用)|(?:is |are )?not eligible\b)", re.I)
_OPTIONAL_SCOPE = re.compile(
    r"^\s*(?:(?:身份|资格|要求)(?:不限|不受限|非必需|可选)|不限(?=$|[\s，。；,;])|"
    r"(?:status )?(?:is |are )?(?:not required|optional|not necessary)\b)", re.I)


def _scope(text: str) -> set[str]:
    text = _WAIVED_SUBSCRIBER.sub("", text)
    result = set()
    for key, pattern in [*_SCOPE_MARKERS.items(), (None, _MODEL_ID.pattern)]:
        for match in re.finditer(pattern, text, re.I):
            before = text[max(0, match.start() - 40):match.start()]
            after = text[match.end():match.end() + 40]
            marker = key or match.group().lower()
            if (_WAIVED_SCOPE.search(before) or _OPTIONAL_SCOPE.match(after)
                    or (re.search(r"\bno\s+$", before, re.I) and re.match(r"\s*status required\b", after, re.I))):
                marker = "optional:" + marker
            elif _NEGATED_SCOPE.search(before) or _EXCLUDED_SCOPE.search(after):
                marker = "selected" if key == "all_models" else "excluded:" + marker
            result.add(marker)
    return result


def _consistent_grant(quote: str, summary: str, scope: _GrantScope | None = None) -> bool:
    # Model version numbers belong to the scope, not the quota.
    if _grant_amounts(summary) != _grant_amounts(quote) or _periods(summary) != _periods(quote):
        return False
    if bool(_UNLIMITED.search(summary)) != bool(_UNLIMITED.search(quote)):
        return False
    if _PERMANENT.search(summary) and not _PERMANENT.search(quote):
        return False
    if scope is None:
        scope = _GrantScope(_scope(quote), set(offer_conditions(quote)), set())
    actual = offer_conditions(summary)
    if _scope(summary) != scope.audience or not scope.required <= actual <= scope.required | scope.optional:
        return False
    terms = _CARD.sub("", _WAIVED_PAYMENT.sub("", summary))
    return not (_NON_GRANT.search(terms) or _CHARGED_SUMMARY.search(terms)
                or _requires_payment(terms) or _RESTRICTED_OFFER.search(terms))


def valid_recurring(facts: dict, entry: dict) -> bool:
    quote = entry.get("quote")
    scope = _grant_scope(facts, quote)
    return scope is not None and all(
        isinstance(s, str) and s.strip() and len(s) <= 1800 and _consistent_grant(quote, s, scope)
        for s in (entry.get("zh"), entry.get("en")))


# Short offers may contain several grants, dates and prices. Compare the
# quantities after translation of scales, preserving multiplicity and units.
_MULTIPLIER = {"": 1, "k": 1000, "wan": 10000, "m": 10**6, "yi": 10**8, "b": 10**9}
_MONTHS = ("January February March April May June July August September October November December").split()
_NUMBER_WORDS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_SIGNUP = re.compile(r"注册(?:开通)?后|注册(?:即|就)?(?:赠|送|领|获)|开户立得|\b(?:sign(?:ing)?[ -]?up|registration|"
                     r"register(?:ing)?|account opening|welcome bonus|new (?:users?|accounts?))\b", re.I)
_LIMITED = re.compile(r"限时|限免|\b(?:limited[ -]time|free until)\b", re.I)
_SHORT_TERMS = (
    _UNLIMITED, _PERMANENT,
    re.compile(r"试用|\b(?:trial|try)\b", re.I),
    re.compile(r"一次性|\b(?:once|one[ -]time|one[ -]off)\b", re.I),
    _LIMITED,
    re.compile(r"首月|前\s*[\d一二三六十]+\s*(?:个?月|天|周)|\bfirst (?:\d+ )?(?:months?|days?|weeks?)\b", re.I),
)
_DURATION = re.compile(r"(\d+)[ -]*(小时|天|个月|年|(?:hours?|days?|months?|years?)\b)", re.I)
_TIME_UNITS = {"小时": "hour", "天": "day", "个月": "month", "年": "year"}
_DAY_FIRST = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(_MONTHS) + r")\b", re.I)
_CALENDAR = re.compile(
    r"(?<!\d)(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日|"
    r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)|"
    r"\b(" + "|".join(_MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(\d{4})\b)?", re.I)
_CARD = re.compile(r"信用卡|绑卡|付款方式|\b(?:(?:credit|payment) card|payment method)\b", re.I)
_MAXIMUM = re.compile(r"最多|最高|上限|不超过|\b(?:up to|maximum|at most|no more than|capped at)\b", re.I)
_MINIMUM = re.compile(r"至少|最低|下限|不少于|\b(?:at least|minimum|no fewer than|no less than)\b", re.I)


def _bound(prefix: str) -> str:
    if _MAXIMUM.search(prefix):
        return "maximum"
    if _MINIMUM.search(prefix):
        return "minimum"
    return ""


def _grant_amounts(text: str) -> Counter:
    return Counter((n, scale, unit, _bound(prefix))
                   for n, scale, unit, prefix in _quantities(_MODEL_ID.sub(" ", text)))


_BONUS = re.compile(r"再送|加赠|额外|另赠|赠金|\b(?:bonus|extra|additional)\b", re.I)
# Match complete service names before their component words, e.g.
# "speech-to-text" names one service and does not include a text quota.
_SERVICE = re.compile(
    r"(?P<ocr>文字识别|\b(?:ocr|optical character recognition)\b)|"
    r"(?P<asr>语音识别|\b(?:asr|(?:automatic )?speech recognition|speech[ -]to[ -]text)\b)|"
    r"(?P<tts>语音合成|\b(?:tts|speech synthesis|text[ -]to[ -]speech)\b)|"
    r"(?P<text>文本|\btext\b)", re.I)


class _OfferAmount(NamedTuple):
    value: Decimal
    period: frozenset[str]
    subjects: frozenset[str]
    unit: str
    bound: str


def _money_role(clause: str) -> str:
    if _MAXIMUM.search(clause):
        return "maximum"
    if _SIGNUP.search(clause):
        return "signup"
    # The bonus on a top-up belongs to the grant, not the minimum spend.
    if _TOP_UP.search(clause) and not _BONUS.search(clause):
        return "topup"
    return "grant"


def _short_amounts(text: str) -> Counter:
    text = _MODEL_ID.sub(" ", text)
    text = re.sub(r"\b(" + "|".join(_NUMBER_WORDS) + r")(?=[ -](?:years?|months?|weeks?|days?|hours?|"
                  r"thousand|million|billion|requests?|calls?|tokens?)\b)",
                  lambda m: str(_NUMBER_WORDS.index(m[1].lower())), text, flags=re.I)
    text = re.sub(r"\b(?:CNY|RMB|USD)\s*(?=\d)", lambda m: "$" if m[0].strip().upper() == "USD" else "¥",
                  text, flags=re.I)
    result = Counter()
    for number, unit in _DURATION.findall(text):
        result[Decimal(number), _TIME_UNITS.get(unit, unit.lower().rstrip("s")), ""] += 1
    text = _DURATION.sub(" ", text)
    for number, scale, unit, prefix in _quantities(text):
        value = Decimal(number) * _MULTIPLIER[scale]
        if value == 0 and unit in {"yuan", "usd"}:
            continue  # "0 元" can be expressed as "free".
        # Currency also has a separate role (signup, top-up, bonus or cap).
        result[value, unit, "" if unit in {"usd", "yuan"} else _bound(prefix)] += 1
    return result


def _has_subject(text: str) -> bool:
    return bool(_MODEL_ID.search(text) or _SERVICE.search(text))


def model_offer_facts(prose: str, model_pattern: re.Pattern) -> dict[tuple[str, str], set]:
    """Extract explicit model prices and usage amounts, independent of paragraph order."""
    result = {}
    for clause in re.split(r"[，。；;!?！？\n]|(?<=\.)\s+|,(?!\d)|\s+(?:and|but|while|whereas)\s+", prose, flags=re.I):
        names = {m.lower() for m in model_pattern.findall(clause)}
        if len(names) != 1:
            continue  # A comparison or a shared list has no unique subject.
        name = names.pop()
        terms = model_pattern.sub(" ", clause)
        if _FREE.search(terms) and not _NON_GRANT.search(terms):
            result.setdefault((name, "access"), set()).add("free")
        if _CHARGED_SUMMARY.search(_CARD.sub("", _payment_terms(terms))):
            result.setdefault((name, "access"), set()).add("paid")
        for value, unit, _ in _short_amounts(terms):
            if unit in _USAGE_UNITS or unit in {"rpm", "rps", "rpd", "tpm", "tps", "tpd", "usd", "yuan"}:
                result.setdefault((name, unit), set()).add(value)
    return result


def _split_subjects(clause: str):
    """A slash can separate offers, a model list, rates or a unit like tokens/day."""
    parts = re.split(r"([/／|])", clause)
    if len(parts) == 1:
        yield clause
        return
    last_amount = next((i for i in range(len(parts) - 1, 0, -2) if _short_amounts(parts[i])), 0)
    group = parts[0]
    for i in range(2, len(parts), 2):
        # A second bare rate still belongs to the previous subject. Wait
        # for an explicit new subject with a quantity of its own.
        part = parts[i]
        if i <= last_amount and _has_subject(part) and _has_subject(group) and _short_amounts(group):
            yield group.strip()
            group = part
        else:
            group += parts[i - 1] + part
    yield group.strip()


def _short_clauses(text: str):
    """Split coordinated offers but keep a list of models with its predicate."""
    # An additional offer starts a new group. Unpriced service names in
    # the preceding list cannot qualify a separate signup voucher.
    for sentence in re.split(r"[。；;\n（）()+]|(?<=\.)\s+|\bplus\b", text, flags=re.I):
        pending = ""
        # A minimum spend and its reward can share one sentence. Keep the
        # amount before the purpose clause with the payment, not the bonus.
        for part in re.split(r"[，,、与和]|\s+(?:and|while|whereas|but|to (?:get|receive|earn))\s+",
                             sentence, flags=re.I):
            clause = (pending + " " + part).strip()
            if (_has_subject(clause)
                    and not (_FREE.search(clause) or _LIMITED.search(clause)
                             or _CHARGED_SUMMARY.search(clause) or _short_amounts(clause))):
                pending = clause
                continue
            if clause:
                yield from _split_subjects(clause)
            pending = ""
        if pending:
            yield pending


def _short_facts(text: str) -> tuple[Counter, Counter]:
    """Keep dates intact and bind quantities and model terms within each offer."""
    facts, amounts = Counter(), Counter()

    def calendar(match):
        if match[7]:
            year, month, day = match[9], _MONTHS.index(match[7].title()) + 1, match[8]
        else:
            year, month, day = match.groups()[:3] if match[2] else match.groups()[3:6]
        facts["date", int(year or 0), int(month), int(day)] += 1
        return " "

    text = _CALENDAR.sub(calendar, _DAY_FIRST.sub(r"\2 \1", text))
    facts["conditions", offer_conditions(text)] = 1
    # Split coordinated offers, keeping thousands separators and model lists.
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    for clause in _short_clauses(text):
        values = _short_amounts(clause)
        periods = frozenset(_periods(clause))
        models = [name.lower() for name in _MODEL_ID.findall(clause)]
        services = {match.lastgroup for match in _SERVICE.finditer(clause)}
        subjects = frozenset(models).union(services)
        for (value, unit, bound), count in values.items():
            period = periods if unit in _USAGE_UNITS or not unit else frozenset()
            amounts[_OfferAmount(value, period, subjects, unit, bound)] += count
            if unit in {"usd", "yuan"}:
                facts["money", _money_role(clause), unit, value] += count
        terms = _CARD.sub("", _payment_terms(clause))
        paid = bool(_CHARGED_SUMMARY.search(terms))
        if paid:
            facts["paid"] = 1
        for model in models:
            facts["model", model, paid, bool(_LIMITED.search(clause))] += 1
    return amounts, facts


def valid_short_summary(source: str, en: str) -> bool:
    """Check the same short translation on model output, manual edits and render."""
    if (not isinstance(source, str) or not source.strip() or not isinstance(en, str)
            or not en.strip() or len(en) > 1800):
        return False
    if _periods(source) != _periods(en) or _scope(source) != _scope(en):
        return False
    if any(bool(p.search(source)) != bool(p.search(en)) for p in _SHORT_TERMS):
        return False
    if _FREE.search(source) and not re.search(r"\b(?:free|no cost|no charge|zero.cost)\b", en, re.I):
        return False
    terms = re.sub(r"\bpayment (?:card|method)\b", "", _payment_terms(en), flags=re.I)
    if _NON_GRANT.search(terms) and not _NON_GRANT.search(source):
        return False
    if _SIGNUP.search(source) and not _SIGNUP.search(en):
        return False
    original, source_facts = _short_facts(source)
    translated, target_facts = _short_facts(en)
    if source_facts != target_facts:
        return False
    # An implicit unit in "各 100 万" can be made explicit in English.
    # An explicit source unit must never disappear or change.
    missing, added = original - translated, translated - original
    if any(amount.unit for amount in missing):
        return False
    return missing == Counter(amount._replace(unit="") for amount in added.elements())
