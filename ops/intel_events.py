"""Evidence-bound, additive metadata for the existing provider-change feed.

The human changelog/RSS is authoritative for history. A missing event is not a
negative finding: only explicitly reviewed facts can enter the new index.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, time
from urllib.parse import urlsplit

VERSION = 1
PREFIX = "<!-- intel-events:v1 "
SUFFIX = " -->"
TYPES = frozenset({"usage_terms", "service_access"})
CAPABILITIES = frozenset({"chat", "embeddings", "rerank", "audio_transcription", "audio_generation",
                          "video_generation", "image_generation", "reader", "training",
                          "coding_assistant", "model_api"})
FREE_ACCESS = frozenset({"affected", "unchanged", "paid_only", "unknown"})
STATUSES = frozenset({"confirmed", "announced", "uncertain"})
SCOPE_STRINGS = frozenset({"product", "plan", "region", "endpoint"})


REVIEW_RULES = """7. changed=true 时可同时输出 events：把本次已核实的独立事实拆开，不重复整段档案。   类型只分 2 类：usage_terms（使用条件：免费/付费额度、价格、限速、资格、活动、套餐等），service_access（接入变化：模型或服务上线/下线、API 端点/协议、Key 轮转等技术接入）。同一事实只归一类；价格、额度和限速影响使用条件而不是技术接入，不增加细分类别。 原厂模型首发只归模型发布雷达，不以单纯发布作为 service_access；同一公告若另有独立证实的价格、额度、限速、服务下线或接入迁移等变化，才按对应类别记录该独立事实。第三方托管上新不属于原厂首发，可记录实际接入变化。   scope 仅填原文明确的 product、plan、region、endpoint、models（原样模型 ID）和 capabilities（chat/embeddings/rerank/audio_transcription/audio_generation/video_generation/image_generation/reader/training/coding_assistant/model_api）。不知范围就省略；不能因出现 Free、模型或 API 字样推断免费 Chat。   free_access=affected（涉及已证实免费权益）、unchanged（明确不变）、paid_only（付费条件）、unknown；status=confirmed/announced/uncertain。uncertain 只配 unknown，不填生效日期。   effective 仅填写证据明确的 date（YYYY-MM-DD，必须有年份）、time（HH:mm）、timezone（明确 UTC 或偏移）、text（逐字时间片段，如无年份）；没有就 {}。   evidence_refs 是本次 evidence 数组从 0 开始的索引，至少一条直接证实该项的来源原文。before/after 可选，只填确证的变化，不能把已存在的权益当新增或把未知当取消。   事件没有充分证据就不输出（原档案核查照常），不要添加未变化字段或调用其他模型补全。"""

def _hash(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def record_id(entry: dict) -> str:
    # Same day/vendor may have several distinct records. Never key on RSS GUID alone.
    return _hash([entry["date"], entry["vendor_id"], entry["brand"], entry["summary"], entry["diffs"]])


def _text(value, limit=300) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= limit


def _https(value) -> bool:
    if not _text(value, 2048):
        return False
    try:
        u = urlsplit(value)
        return u.scheme == "https" and bool(u.hostname) and not u.username and not u.password
    except ValueError:
        return False


def _compact(value: str) -> str:
    return re.sub(r"\s+", "", value)


def _literal_identifier(value: str, evidence: list[dict]) -> bool:
    token = r"[A-Za-z0-9._/-]"
    pattern = rf"(?<!{token}){re.escape(value)}(?![A-Za-z0-9_/-]|\.[A-Za-z0-9])"
    return any(re.search(pattern, source["quote"]) for source in evidence)


def _date_supported(value: str, quotes: str) -> bool:
    try:
        d = date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    if d.isoformat() != value:
        return False
    # Full year required: an observation date is not an effective date.
    month = ("January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December")[d.month - 1]
    forms = [d.isoformat(), f"{d.year}年{d.month}月{d.day}日", f"{d.year}年{d.month:02}月{d.day:02}日",
             f"{d.year}.{d.month}.{d.day}", f"{d.year}.{d.month:02}.{d.day:02}",
             f"{d.year}/{d.month}/{d.day}", f"{d.year}/{d.month:02}/{d.day:02}",
             f"{month}{d.day},{d.year}", f"{d.day}{month}{d.year}"]
    # A numeric month/day/year is only accepted if it is unambiguous.
    if d.day > 12:
        forms.append(f"{d.month}/{d.day}/{d.year}")
    return any(form.casefold() in quotes.casefold() for form in forms)


def _effective(raw, quotes: str) -> dict | None:
    if raw is None:
        return {}
    if not isinstance(raw, dict) or set(raw) - {"date", "time", "timezone", "text"}:
        return None
    out = {}
    if "text" in raw:
        if not _text(raw["text"]) or _compact(raw["text"]) not in quotes:
            return None
        out["text"] = raw["text"]
    if "date" in raw:
        if not _date_supported(raw["date"], quotes):
            return None
        out["date"] = raw["date"]
    if "time" in raw:
        value = raw["time"]
        if not isinstance(value, str) or not re.fullmatch(r"\d{2}:\d{2}(?::\d{2})?", value):
            return None
        try:
            time.fromisoformat(value)
        except ValueError:
            return None
        if not out.get("date") or value not in quotes:
            return None
        out["time"] = value
    if "timezone" in raw:
        zone = raw["timezone"]
        if (not isinstance(zone, str) or not out.get("date") or not re.fullmatch(r"(?:UTC|[+-](?:0\d|1[0-4]):[0-5]\d)", zone)
                or not ((re.search(r"UTC(?![+-])", quotes) if zone == "UTC" else zone in quotes)
                        or (zone == "+08:00" and "北京时间" in quotes))):
            return None
        out["timezone"] = zone
    return out


def validate_events(raw, evidence: list[dict]) -> list[dict]:
    """Accept optional annotations only with valid enums, scope, and exact quoted evidence.

    Evidence has already passed the normal review corpus verifier. Invalid annotations
    are omitted, not used to veto the independently validated profile patch. No
    text/keyword classifier manufactures a fact from a broad profile field.
    """
    if not isinstance(raw, list) or len(raw) > 20:
        return []
    clean = []
    for event in raw:
        if not isinstance(event, dict) or set(event) - {"type", "scope", "free_access", "status", "effective", "summary", "evidence_refs", "before", "after"}:
            continue
        kind, status, free = event.get("type"), event.get("status"), event.get("free_access")
        if not all(isinstance(x, str) for x in (kind, status, free)) or kind not in TYPES or status not in STATUSES or free not in FREE_ACCESS:
            continue
        if status == "uncertain" and free != "unknown":
            continue
        if not _text(event.get("summary"), 500):
            continue
        refs = event.get("evidence_refs")
        if (not isinstance(refs, list) or not refs or len(refs) > 6 or
                any(type(i) is not int or not 0 <= i < len(evidence) for i in refs) or len(set(refs)) != len(refs)):
            continue
        sources = [evidence[i] for i in refs]
        if any(not isinstance(e, dict) or not _https(e.get("url")) or not _text(e.get("quote"), 10000) for e in sources):
            continue
        quotes = "\n".join(_compact(e["quote"]) for e in sources)
        scope = event.get("scope")
        if not isinstance(scope, dict) or set(scope) - SCOPE_STRINGS - {"models", "capabilities"}:
            continue
        if any(not _text(v) or _compact(v) not in quotes for k, v in scope.items() if k in SCOPE_STRINGS):
            continue
        # Exact API model identifiers and endpoint strings must be located in the cited source.
        models = scope.get("models", [])
        capabilities = scope.get("capabilities", [])
        if (not isinstance(models, list) or len(models) > 40 or any(not _text(m) or not _literal_identifier(m, sources) for m in models)
                or not isinstance(capabilities, list) or any(not isinstance(c, str) or c not in CAPABILITIES for c in capabilities)
                or len(set(models)) != len(models) or len(set(capabilities)) != len(capabilities)):
            continue
        if "endpoint" in scope and not _literal_identifier(scope["endpoint"], sources):
            continue
        effective = _effective(event.get("effective"), quotes)
        if effective is None or (status == "uncertain" and effective):
            continue
        values = {k: event[k] for k in ("before", "after") if k in event}
        if any(not _text(v, 1000) for v in values.values()):
            continue
        clean.append({"type": kind, "scope": scope, "free_access": free, "status": status,
                      "effective": effective, "summary": event["summary"], **values,
                      "evidence_refs": refs})
    return clean


def exact_base_url_event(old: dict, new: dict, evidence: list[dict]) -> dict | None:
    """Script-only case: actual structured old/new URL and a literal new URL in evidence.

    A profile correction or additional endpoint is not automatically a migration;
    require the old/new comparison *and* explicit migration wording in the same
    already-vetted quotation. The semantic event can otherwise be reviewed normally.
    """
    if not isinstance(old, dict) or not isinstance(new, dict):
        return None
    before, after = old.get("base_url"), new.get("base_url")
    if not _https(before) or not _https(after) or before == after:
        return None
    for i, item in enumerate(evidence):
        quote = item.get("quote", "")
        if (after in quote and before in quote and re.search(r"迁移至|更换为|更新为|migrat(?:e|ed|ion) (?:to|from)|replaced (?:by|with)", quote, re.I)):
            return {"type": "service_access", "scope": {"endpoint": after, "capabilities": ["model_api"]},
                    "free_access": "unknown", "status": "confirmed", "summary": "OpenAI-compatible API base URL migration",
                    "before": before, "after": after, "evidence_refs": [i]}
    return None


def metadata_line(entry: dict, events: list[dict], evidence: list[dict]) -> str:
    events = validate_events(events, evidence)
    if not events:
        return ""
    used = sorted({i for e in events for i in e["evidence_refs"]})
    remap = {i: j for j, i in enumerate(used)}
    payload = {"record_id": record_id(entry), "evidence": [evidence[i] for i in used],
               "events": [{**e, "evidence_refs": [remap[i] for i in e["evidence_refs"]]} for e in events]}
    # Prevent HTML comment terminators inside quoted text; JSON decodes unchanged.
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c").replace(">", r"\u003e")
    return PREFIX + encoded + SUFFIX


def parse_metadata(entry: dict, line: str) -> dict | None:
    if not line.startswith(PREFIX) or not line.endswith(SUFFIX):
        return None
    try:
        payload = json.loads(line[len(PREFIX):-len(SUFFIX)])
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or payload.get("record_id") != record_id(entry):
        return None
    evidence = payload.get("evidence")
    if not isinstance(evidence, list):
        return None
    events = validate_events(payload.get("events"), evidence)
    if not events:
        return None
    return {"events": events, "evidence": evidence}


def event_index(entries: list[dict]) -> dict:
    records, events = [], []
    seen = set()
    for index, entry in enumerate(entries):
        rid = record_id(entry)
        parent = f"changelog-{entry['date']}-{entry['vendor_id']}"
        meta = entry.get("event_metadata") or {}
        reviewed = meta.get("events", [])
        records.append({"record_id": rid, "parent_guid": parent, "item_index": index,
                        "status": "reviewed" if reviewed else "unclassified"})
        for event in reviewed:
            refs = event["evidence_refs"]
            facts = {k: v for k, v in event.items() if k != "evidence_refs"}
            eid = _hash([rid, facts])
            if eid in seen:
                continue
            seen.add(eid)
            events.append({"id": eid, "record_id": rid, "parent_guid": parent,
                           "observed_on": entry["date"], "vendor": entry["vendor_id"], **facts,
                           "evidence": [meta["evidence"][i] for i in refs]})
    return {"event_schema_version": VERSION, "event_records": records, "events": events}
