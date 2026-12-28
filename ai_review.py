# -*- coding: utf-8 -*-
"""
ai_review.py —— 变化触发式 AI 档案核查。

每日巡检发现某厂商的官方页面文本相对上次快照发生变化时，由 crawler 调用本模块：
把该厂商全部情报页正文 + 当前生效档案发给 LLM，要求只依据页面原文输出严格 JSON：
哪些事实字段变化、攻略元数据是否要调整、以及逐条「页面原文证据」。证据必须能在
送模时标明的来源页原文中逐字定位（防幻觉闸门），校验通过后才允许写入 profile_overrides.json。

调用后端（AI_REVIEW_BACKEND=auto|luna|gemini|anthropic，默认 auto）：
- luna：OpenAI Chat Completions API（OPENAI_API_KEY），仅用 gpt-6-luna；
- gemini：Google AI Studio 的 Gemini API（generativelanguage.googleapis.com），
  用免费层 API Key（环境变量 GEMINI_API_KEY，兼容 GOOGLE_API_KEY），默认模型
  gemini-3.1-flash-lite，可用 AI_REVIEW_MODEL 指定首选；
- anthropic（可选）：直连 Anthropic Messages API（ANTHROPIC_API_KEY）。

auto 配置 OPENAI_API_KEY 后优先调用 Luna，不可用时回退 Gemini。

免费层回退（主要使用场景即 AI Studio 免费层，具体限额只在 AI Studio 控制台公布、
RPD 太平洋时间午夜重置）：429 当日额度（RPD，按项目共享）耗尽即整批终止、保留旧快照；
短期限流（RPM/TPM，按模型独立计量，各模型额度桶可能独立）先退避再换备选；首选模型
404/不可用按 GEMINI_FALLBACK_MODELS 顺序回退。完整策略见 _gemini_with_model 的 docstring。
Key 无效等 400/401/403 立即失败不浪费配额；
单厂商核查还受 MAX_REVIEW_WALL_SECONDS 墙钟预算约束（理由见常量注释）；crawler
对连续失败另有熔断。

后端不可用 / 无网络时调用方应跳过核查并保留旧快照，下次巡检自动重试。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

from atomic_io import atomic_write_text, backup_corrupt
from ops import intel_events, review_material

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_DECISIONS_URL = f"{GEMINI_BASE_URL}/decisions"
GEMINI_DECISION_MODEL = "gemini-decision-1"
DECISION_MAX_RETRIES = 3
DECISION_TIMEOUT_SECONDS = 30.0
GEMINI_DEFAULT_MODEL = "gemini-3.1-flash-lite"
# 核查、标题与策展首选低成本模型，备选按完整 Flash、Lite 各自从新到旧排列。
# 正文仅走 Luna，失败留给机翻。
GEMINI_FALLBACK_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
]
MAX_RATE_RETRIES = 4            # 429 短期限流（RPM/TPM）：按 RATE_RETRY_BASE_SECONDS 指数翻倍，封顶见 RETRY_WAIT_CAP_SECONDS
RATE_RETRY_BASE_SECONDS = 5
MAX_TRANSIENT_RETRIES = 2       # 500/503/504 同模型重试次数
RETRY_WAIT_CAP_SECONDS = 90
TRANSIENT_STATUSES = {500, 503, 504}
# 单厂商核查的墙钟预算：备选链变长后，超时重试（单次请求 timeout=180s）与
# 限流退避叠加可能耗掉整轮巡检时间，超预算即放弃该厂商并保留旧快照。
MAX_REVIEW_WALL_SECONDS = 900
ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_DEFAULT_MODEL = "claude-sonnet-5"
MAX_TOKENS = 4096
# 正文翻译（--ai-bodies）走纯文本通路，输出是整篇中文 markdown，比 JSON 结构化
# 结果长得多，单独放宽输出上限；仍受免费层单次响应体量约束。
BODY_MAX_TOKENS = 8192
# https://developers.openai.com/api/docs/models/gpt-6-luna (2026-12-26)
LUNA_MAX_OUTPUT_TOKENS = 128_000
PAGE_CHAR_BUDGET = 18_000      # 单个来源页送给模型的最大字符数
TOTAL_CHAR_BUDGET = 60_000     # 单厂商总预算

BACKEND_LUNA = "luna"
LUNA_MODEL = "gpt-6-luna"
LUNA_URL = "https://api.openai.com/v1/chat/completions"
_luna_disabled = False
BACKEND_GEMINI = "gemini"
BACKEND_ANTHROPIC = "anthropic"


def luna_available() -> bool:
    return not _luna_disabled and bool(os.environ.get("OPENAI_API_KEY", "").strip())


def _gemini_key() -> str:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""


def _anthropic_key() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "")


def backend_api_key(backend: str) -> str:
    if backend == BACKEND_LUNA:
        return os.environ.get("OPENAI_API_KEY", "")
    if backend == BACKEND_GEMINI:
        return _gemini_key()
    if backend == BACKEND_ANTHROPIC:
        return _anthropic_key()
    return ""


def backend_config_error(backend: str) -> str:
    """返回该后端当前不可用的中文原因；可用时返回空串。"""
    if backend == BACKEND_LUNA and not luna_available():
        backend = BACKEND_GEMINI
    if backend == BACKEND_GEMINI and not _gemini_key():
        return ("未设置 GEMINI_API_KEY（Google AI Studio 免费层 Key，"
                "申请：https://aistudio.google.com/apikey）：跳过 AI 核查，"
                "变化厂商保留旧快照，下次巡检重试。")
    if backend == BACKEND_ANTHROPIC and not _anthropic_key():
        return ("未设置 ANTHROPIC_API_KEY：跳过 AI 核查，变化厂商保留旧快照，"
                "下次巡检将继续标记为变化。")
    return ""


def resolve_backend(backend: str | None = None) -> str:
    """决定 LLM 后端：显式参数 > AI_REVIEW_BACKEND 环境变量 > auto（有哪个 key 用哪个）。"""
    name = (backend or os.environ.get("AI_REVIEW_BACKEND") or "auto").strip().lower()
    if name == "auto":
        if luna_available():
            return BACKEND_LUNA
        if _gemini_key():
            return BACKEND_GEMINI
        if _anthropic_key():
            return BACKEND_ANTHROPIC
        return BACKEND_GEMINI  # 无 key 时仍按默认后端报缺 key（错误提示含申请地址）
    if name in (BACKEND_LUNA, BACKEND_GEMINI, BACKEND_ANTHROPIC):
        return name
    raise AiReviewError(f"未知 AI_REVIEW_BACKEND：{name}（可选 auto/luna/gemini/anthropic）")


def configured_model(backend: str) -> str:
    if backend != BACKEND_LUNA and os.environ.get("AI_REVIEW_MODEL"):
        return os.environ["AI_REVIEW_MODEL"]
    return default_model(backend)


def default_model(backend: str) -> str:
    if backend == BACKEND_LUNA:
        return LUNA_MODEL
    return GEMINI_DEFAULT_MODEL if backend == BACKEND_GEMINI else ANTHROPIC_DEFAULT_MODEL


#: 允许 AI 补丁覆写的字段集与类型。必须与 provider_profiles._OVERLAY_FIELDS
#: 保持一致（那边多出的字段若这里没有，AI 产出它时整个补丁会被 validate_patch 拒掉）。
FIELD_TYPES = {
    "category": str,
    "display_name": str,
    "free_quota": str,
    "validity": str,
    "free_models": list,
    "tier_caveats": list,
    "preconditions": str,
    "promotions": str,
    "notes": str,
    "invite_reward": str,
    "student_benefit": str,
    "openai_compat": dict,
}
ALLOWED_TIERS = {"permanent", "onetime", "recurring", "limited", "evaluation", "selfhost"}
# signup 是「注册通道 / 门槛」枚举：email=邮箱 / OAuth 为主，或邮箱与手机号并列可选；
# phone=中国大陆账号以手机号为必需 / 主注册通道（+86 短信验证码、常伴随实名），
#       邮箱仅为可选绑定或海外入口；card=需绑卡。
# 只有 card 是真门槛；phone 与 email 同属免卡常规注册，改值需注册页 / 官方文档的一手证据。
ALLOWED_SIGNUP = {"email", "phone", "card"}
ALLOWED_SCENARIOS = {"code", "flagship", "longctx", "image", "embed", "deploy", "credit",
                     "referral", "student", "multimodal"}

SYSTEM_PROMPT = """你是「免费 LLM API 情报」核查员，服务于一个只采信官方页面的开源项目。\
你的任务：对比「当前档案」与「官方页面原文」，判断免费模型、额度、限速、注册门槛、限时活动等\
事实是否发生变化，并输出严格 JSON。

铁律：
1. 只能依据本次给出的官方页面文本，禁止使用你的记忆或外部知识；页面没写的内容一律视为未知。
2. 只有当页面原文能证明事实相对当前档案发生变化时才输出 changed=true；措辞重排、营销内容、\
一般新闻宣传、导航噪音不构成事实变化 → changed=false。明确的模型下线、免费期终止、计费或端点迁移公告是独立事实证据：须交叉核对定价、可用目录和同一模型 ID，区分生效时间、接口、地区和账号范围；已生效的具体公告优先于旧 FAQ 示例。若仅有标题、相似型号或证据冲突，保留待核，不以缺失推断已下线或整个平台免费。 官方合作教程的赠额与领取入口必须按同一活动、产品、账号地区核对；领取页仅展示通用邀请码金额、缺少期限/范围、HTTP 200 或登录墙不证明渠道券可领、已过期或可叠加。将冲突标为待核，不升为免费攻略档位。付费推广佣金、套餐首单折扣及首充赠券不得混作无门槛免费 API。活动领取截止与已发券有效期分别记录，活动到期不等于已发券作废。表格中的明确开始/结束时间优先于「进行中的活动」等栏目标题；跨行表格按同一活动关联，不能把下一条活动的日期套用到上一条。
3. changed=true 时：fields 只放发生变化的字段，且列表/多句字段（如 free_models）必须给出\
该字段的完整新内容（不是只给差异行）；每条 free_models 字符串格式为「模型名 —— 内联额度/限速」，\
可使用 Markdown 加粗与反引号，中文撰写。
4. evidence 给出 1-6 条页面原文逐字摘录（不要翻译、不要改写、不要省略号拼接），\
   url 必须使用该引文所在页面的来源地址，按来源栏逐字填写。\
每条必须能在给定页面文本中连续找到；所有数字、模型名必须与原文一致。
5. 攻略归类 guide_meta 仅在归类确实需要变化时给出：tiers 取值 permanent（当前常设的免费用量）、onetime（一次性赠额或试用）、recurring（常设免费额度按周期刷新）、limited（限时免费或公测）、evaluation（专供非生产评估或研究的额度）、selfhost（开源权重自托管）。按已证实的具体权益归类；如一次性或限时权益有官方明确的领取截止日期，可通过 tier_deadlines（如 {"limited":"2026-12-31"}）独立设置到期退出；明确精确时间和时区时使用 ISO 8601（如 2027-01-04T10:00:00+08:00），不明确时不要猜。延期或取消时同时更新该映射，空对象表示不再保留旧截止日期。short 写清适用产品、档位和门槛，避免将临时权益写成常设。有固定活动或试用截止日、仅存量用户可用的额度即使周期发放，也不能归入 permanent 或 recurring。evaluation 表示非生产评估/研究用途，与持续性独立：官方对一般新账号提供无固定截止日的免费评估服务或周期刷新额度时，可同时标记 permanent 或 recurring 与 evaluation，保留非生产限制；有限期试用或申请制评估不得据此升为常设。付费订阅、首充、申请制扶持的福利写入 promotions，不算普遍可领的额度。 已明确提供托管文本模型推理 API 才设置 model_api=true，只有经官方证据确认免费模型 API 无需付款方式时才设置 no_card=true；付费订阅、BYOK、自托管、网页聊天、工具调用、嵌入/语音专用 API 不能证明免费文本模型 API。未知不填，官方明确取消或不适用时设 false。自带 API Key 免费、费率表写 0 元、套餐名为 Free 均不足以证明新用户能免费使用托管模型；需核实账号能否调用及是否要先付费。\
signup 取值 email/phone/card（email=邮箱或 OAuth、或邮箱与手机号并列可选；phone=中国大陆账号以手机号为必需/主注册通道（+86 短信验证码、常伴随实名），邮箱仅为可选绑定或海外入口；card=需绑卡），scenarios 取值 code/flagship/longctx/multimodal/image/embed/deploy/credit/referral/student，\
首选推荐 pick 由人工策展，只面向知名成熟平台，和免费权益分类独立；自动核查不得生成或修改 pick。short 是一句话额度摘要，tip 是一句话防扣费提示；注册页 / 官方文档证明手机号是必需或主注册通道时 signup 取 phone，邮箱与手机号真正并列可选时仍取 email。
6. 输出只能是一个 JSON 对象，不要输出解释、Markdown 代码块或多余文字。""" + "\n\n" + intel_events.REVIEW_RULES


class AiReviewError(RuntimeError):
    """AI 核查失败（网络、格式或证据校验不过）；调用方应保留旧快照以便下次重试。"""


class AiReviewOutputLimit(AiReviewError):
    """The API explicitly stopped at its output token limit; no partial result."""


class AiReviewAbort(AiReviewError):
    """整批终止信号：调用方应立即停止调用其余厂商、整体保留旧快照（不计入单厂商失败次数）。"""


class AiQuotaExhausted(AiReviewAbort):
    """免费层当日额度耗尽（RPD）或持续限流。"""


class AiServiceOutage(AiReviewAbort):
    """多个模型连续 5xx：Google 侧整体故障，换厂商标重试无意义。"""


# 429 错误体中识别「当日额度」（太平洋时间午夜重置，重试无意义）
_DAILY_QUOTA_RE = re.compile(
    r"per[_\s-]*day|\bRPD\b|RequestsPer\w*PerDay|每天|每日|日配额|日额度", re.I)
# 400/404 错误体中识别「模型在当前项目不可用 / 已下线」→ 回退备选模型
_MODEL_MISSING_RE = re.compile(
    r"not found|not supported|no version|deprecated|not a valid model|no.*found for model",
    re.I)


def gemini_candidate_models(preferred: str = "") -> list[str]:
    """首选模型 + 免费层备选链（去重保序）。"""
    out: list[str] = []
    for cand in [preferred or GEMINI_DEFAULT_MODEL, GEMINI_DEFAULT_MODEL,
                 *GEMINI_FALLBACK_MODELS]:
        if cand and cand not in out:
            out.append(cand)
    return out


def _retry_after_seconds(resp, default: float,
                        cap: float = RETRY_WAIT_CAP_SECONDS) -> float:
    """尊重 Retry-After（秒数形式），其余回退到给定退避值，统一按 cap 封顶。"""
    raw = resp.headers.get("retry-after") if getattr(resp, "headers", None) else None
    if raw and raw.strip().isdigit():
        return min(int(raw.strip()), cap)
    return min(default, cap)


def _gemini_error(resp) -> tuple[dict, str]:
    try:
        err = resp.json().get("error", {}) or {}
    except ValueError:
        return {}, resp.text[:300]
    return err, str(err.get("message") or resp.text[:300])


def _is_daily_quota(err: dict, msg: str) -> bool:
    details = json.dumps(err.get("details", []), ensure_ascii=False)
    return bool(_DAILY_QUOTA_RE.search(f"{details} {msg}"))


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "").lower()


class EvidenceCorpus(dict):
    """Literal evidence slices plus script-derived offer holds, not quotable text."""
    def __init__(self):
        super().__init__()
        self.held_offer_urls: set[str] = set()


def build_user_prompt(
        vendor_id: str, brand: str, profile: dict, guide_meta: dict,
        pages: list[dict], char_budget: int = TOTAL_CHAR_BUDGET,
        focus: list[dict] | None = None, *,
        evidence_by_url: dict[str, list[str]] | None = None, local_packet: bool = False) -> str:
    """pages: [{"url","stype","title","text"}]，按 char_budget 截断。

    focus（diff 导向核查）：[{"url","stype","removed":[...],"added":[...]}]。
    提供时先给「本次页面变化行」区块，让模型把注意力放在真正变化的事实上，
    并把每页原文预算减半（证据引文仍须在 prompt 内逐字命中，闸门语义不变）。
    """
    profile_view = {k: profile.get(k) for k in FIELD_TYPES if k in profile}
    parts = [
        f"厂商：{brand}（id: {vendor_id}）",
        "",
        "【当前生效档案】",
        json.dumps(profile_view, ensure_ascii=False, indent=2),
        "",
        "【当前攻略元数据】",
        json.dumps(guide_meta or {}, ensure_ascii=False),
        "",
    ]
    # focus 时最贵的整页原文预算减半（diff 已把注意力指到变化行）；
    # 同步记录送模的证据片段，按来源页隔离，避免从拼接后的 prompt 反解析。
    pages = [dict(page, text="\n".join(review_material.stable_lines(page["text"]))) for page in pages]
    if local_packet:
        # The reviewer sees budgeted excerpts. Rebuilding the packet on apply
        # must still catch changes outside every excerpt and on later pages.
        material = json.dumps([(p["url"], p["stype"], p["text"]) for p in pages], ensure_ascii=False)
        parts.append("完整核查材料指纹：" + hashlib.sha256(material.encode()).hexdigest())
    page_urls = {page["url"] for page in pages}
    held = sorted({page["url"] for page in pages if page.get("offer_hold")})
    if held:
        parts.append("【权益证据暂缓】以下来源的领取证据缺失或金额冲突，不可单凭其更新已确认权益：")
        parts.extend(held)
        if isinstance(evidence_by_url, EvidenceCorpus):
            evidence_by_url.held_offer_urls.update(held)

    def source_excerpt(url: str, text: str, limit: int | None = None) -> str:
        # Never make the two sides of a discarded row one quotable fragment.
        fragments = []
        separator = "\n[…]\n"
        for fragment in text.split(review_material.OMITTED):
            if limit is not None:
                if limit <= 0:
                    break
                fragment = fragment[:limit]
                limit -= len(fragment) + len(separator)
            fragments.append(fragment)
            if evidence_by_url is not None and fragment:
                evidence_by_url.setdefault(url, []).append(fragment)
        return separator.join(fragments)

    page_budget_cap = PAGE_CHAR_BUDGET
    evidence_start = len(parts)
    if focus:
        page_budget_cap //= 2
        parts.append("【本次页面变化行】（- 为旧文本删除行，+ 为新增行；"
                     "判断是否构成事实变化以这些行为主，证据引文仍须能在下方页面原文中逐字定位）")
        for f in focus:
            parts.append(f"--- {f.get('url', '')}（{f.get('stype', '')}）")
            for line in f.get("removed", []):
                parts.append("- " + line)
            for line in f.get("added", []):
                parts.append("+ " + line)
                if evidence_by_url is not None and f.get("url") in page_urls and not f.get("contexts"):
                    evidence_by_url.setdefault(f["url"], []).append(line)
        parts.append("")
    parts.append("【官方页面原文】")
    # Changed rows take priority over page prefixes, including later sources.
    # Never certify a snapshot if the complete diff will not fit.
    for f in focus or ():
        for context in f.get("contexts", []):
            if f["url"] not in page_urls:
                raise AiReviewError("变更来源不在本次官方页面中")
            parts.extend([f"===== 变化处原文｜{f['url']} =====", source_excerpt(f["url"], context)])
    total = sum(len(part) + 1 for part in parts[evidence_start:]) if focus else 0
    # A local file can carry the full diff even for a legacy truncated baseline.
    if total > char_budget and not local_packet:
        raise AiReviewError("变更及上下文超出核查预算，请导出完整核查包复核")
    page_budget = min(page_budget_cap, char_budget)
    for page in pages:
        header = f"\n===== 来源类型 {page['stype']}｜{page['url']}｜{page.get('title','')} ====="
        if total + len(header) >= char_budget:
            break
        body = source_excerpt(page["url"], page["text"], min(page_budget, char_budget - total - len(header)))
        parts.append(header)
        parts.append(body)
        total += len(header) + len(body)
        if total >= char_budget:
            break
    parts.append("")
    if local_packet:
        parts.append(intel_events.REVIEW_RULES)
    parts.append("【输出格式】")
    parts.append(json.dumps({
        "changed": True,
        "summary": "一句话说明变化（中文）",
        "fields": {"free_quota": "…", "free_models": ["模型 —— 额度"]},
        "guide_meta": {"tiers": ["permanent"], "signup": "email",
                       "scenarios": ["code"], "short": "…", "tip": "…"},
        "evidence": [{"url": "https://…", "quote": "页面原文逐字片段"}],
        "events": [{"type": "usage_terms", "scope": {"capabilities": ["audio_transcription"]},
                    "free_access": "affected", "status": "confirmed", "effective": {},
                    "summary": "本次独立变化", "evidence_refs": [0]}],
    }, ensure_ascii=False, indent=2))
    parts.append("无事实变化时输出：" + json.dumps({"changed": False}, ensure_ascii=False))
    return "\n".join(parts)


def call_luna(prompt: str, *, system: str, max_tokens: int = BODY_MAX_TOKENS,
              timeout: float = 180.0, json_mode: bool = False) -> str:
    """账号或服务不可用时停止本进程的 Luna 请求，新进程自动重试。"""
    global _luna_disabled
    if not luna_available():
        raise AiReviewAbort("Luna 未配置或本轮不可用")
    payload = {
        "model": LUNA_MODEL, "reasoning_effort": "none", "store": False,
        "max_completion_tokens": max_tokens,
        "messages": [{"role": "developer", "content": system},
                     {"role": "user", "content": prompt}],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    try:
        resp = requests.post(
            LUNA_URL, headers={"Authorization": "Bearer " + backend_api_key(BACKEND_LUNA)},
            json=payload, timeout=timeout, allow_redirects=False)
    except requests.RequestException as exc:
        _luna_disabled = True
        raise AiReviewAbort(f"Luna 网络异常：{type(exc).__name__}") from exc
    if resp.status_code != 200:
        detail = f"Luna HTTP {resp.status_code}"
        if resp.status_code in (401, 403, 404, 429) or resp.status_code >= 500:
            _luna_disabled = True
            raise AiReviewAbort(detail)
        raise AiReviewError(detail)
    try:
        choice = resp.json()["choices"][0]
        text = choice["message"]["content"]
        if choice["finish_reason"] == "length":
            raise AiReviewOutputLimit("Luna 输出达到 token 上限，未完成")
        if choice["finish_reason"] != "stop" or not isinstance(text, str) or not text.strip():
            raise AiReviewError("Luna 输出为空或未完成")
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise AiReviewError("Luna 响应无效") from exc
    if json_mode:
        parse_json_loose(text)
    return text


def _generate(prompt: str, *, system: str, api_key: str, model: str, max_tokens: int,
              timeout: float, backend: str | None, json_mode: bool) -> tuple[str, str]:
    """核查、标题与策展共用。正文直接调用 call_luna，永不进入 Gemini。"""
    backend = resolve_backend(backend)
    if backend == BACKEND_LUNA:
        try:
            return call_luna(prompt, system=system, max_tokens=max_tokens,
                             timeout=timeout, json_mode=json_mode), LUNA_MODEL
        except AiReviewError as exc:
            if not _gemini_key():
                raise
            print(f"      [ai-fallback] {exc}，改用 {GEMINI_DEFAULT_MODEL}", file=sys.stderr)
            # 调用方可能缓存了 Luna 的密钥和模型，切换时必须一起替换。
            backend, api_key, model = BACKEND_GEMINI, _gemini_key(), GEMINI_DEFAULT_MODEL
    opts = dict(api_key=api_key or backend_api_key(backend), model=model or default_model(backend),
                system=system, max_tokens=max_tokens, timeout=timeout)
    if backend == BACKEND_GEMINI:
        mime = "application/json" if json_mode else "text/plain"
        return _gemini_with_model(prompt, **opts, response_mime_type=mime)
    return call_llm_anthropic(prompt, **opts), opts["model"]


def call_llm(prompt: str, api_key: str = "", model: str = "",
             timeout: float = 180.0, backend: str | None = None) -> str:
    return call_llm_json(prompt, system=SYSTEM_PROMPT, api_key=api_key, model=model,
                         timeout=timeout, backend=backend, max_tokens=MAX_TOKENS)


def call_llm_text(prompt: str, *, system: str, api_key: str = "", model: str = "",
                  max_tokens: int = BODY_MAX_TOKENS, timeout: float = 180.0,
                  backend: str | None = None) -> str:
    return _generate(prompt, system=system, api_key=api_key, model=model, timeout=timeout,
                     max_tokens=max_tokens, backend=backend, json_mode=False)[0]


def call_llm_json(prompt: str, *, system: str, api_key: str = "", model: str = "",
                  max_tokens: int = BODY_MAX_TOKENS, timeout: float = 180.0,
                  backend: str | None = None) -> str:
    return generate_json_with_model(prompt, system=system, api_key=api_key, model=model,
                                    max_tokens=max_tokens, timeout=timeout, backend=backend)[0]


def generate_json_with_model(prompt: str, *, system: str, api_key: str = "", model: str = "",
                             max_tokens: int = BODY_MAX_TOKENS, timeout: float = 180.0,
                             backend: str | None = None) -> tuple[str, str]:
    return _generate(prompt, system=system, api_key=api_key, model=model, timeout=timeout,
                     max_tokens=max_tokens, backend=backend, json_mode=True)


def _parse_gemini_response(resp) -> str:
    try:
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        finish = candidates[0].get("finishReason") if candidates else None
        if text.strip() and finish and finish != "STOP":
            raise AiReviewError(f"Gemini 输出未完成（finishReason={finish}）")
        if not text.strip():
            block = (data.get("promptFeedback") or {}).get("blockReason")
            raise AiReviewError(
                f"Gemini 返回空内容（finishReason={finish}, blockReason={block}）")
        return text
    except AiReviewError:
        raise
    except (KeyError, IndexError, ValueError) as exc:
        raise AiReviewError(f"Gemini 响应结构异常：{resp.text[:300]}") from exc


def call_llm_gemini(prompt: str, api_key: str, model: str = GEMINI_DEFAULT_MODEL,
                    timeout: float = 180.0, *, system: str = SYSTEM_PROMPT,
                    max_tokens: int = MAX_TOKENS,
                    response_mime_type: str = "application/json") -> str:
    return _gemini_with_model(prompt, api_key, model, timeout, system=system,
                              max_tokens=max_tokens, response_mime_type=response_mime_type)[0]


def _gemini_with_model(prompt: str, api_key: str, model: str, timeout: float, *,
                        system: str, max_tokens: int, response_mime_type: str) -> tuple[str, str]:
    """通过 Gemini generateContent 调用模型，按调用方指定的 MIME 类型返回内容。

    免费层回退策略：
    - 429 且判定为当日额度（RPD，按项目共享，太平洋时间午夜重置）→ AiQuotaExhausted，
      不浪费调用、不再尝试其他模型；
    - 429 短期限流（RPM/TPM，按模型独立计量）→ 先尊重 Retry-After 指数退避，
      退避仍不缓解则换下一个备选模型；备选链全部限流才按额度耗尽整批终止；
    - 404 / 400 模型不可用（下线、免费层未开放）→ 按 GEMINI_FALLBACK_MODELS 顺序回退；
    - 400/401/403 配置错误（Key 无效等）→ 立即报错，换模型无意义；
    - 5xx / 网络抖动 → 同模型短重试后再回退备选模型；
    - 单厂商墙钟预算 MAX_REVIEW_WALL_SECONDS 兜住最坏情况（备选 × 超时重试叠加）。
    """
    if not api_key:
        raise AiReviewError("gemini 后端需要 GEMINI_API_KEY（https://aistudio.google.com/apikey）")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": max_tokens,
            "responseMimeType": response_mime_type,
        },
    }
    candidates = gemini_candidate_models(model)
    last_detail = ""
    server_outage = False   # 上一个模型已因 5xx 退出；新模型首次再遇 5xx 即判定整体故障
    rate_limited = 0        # 退避仍不缓解而放弃的备选模型数
    deadline = time.monotonic() + MAX_REVIEW_WALL_SECONDS
    for mi, cand in enumerate(candidates):
        url = f"{GEMINI_BASE_URL}/models/{cand}:generateContent"
        rate_try = transient_try = net_try = 0
        while True:
            if time.monotonic() >= deadline:
                raise AiReviewError(
                    f"AI 核查单厂商耗时超过 {MAX_REVIEW_WALL_SECONDS}s 墙钟预算，"
                    "本次保留该厂商旧快照，下次巡检重试。")
            try:
                resp = requests.post(
                    url,
                    headers={"x-goog-api-key": api_key, "content-type": "application/json"},
                    json=body,
                    timeout=timeout,
                )
            except requests.RequestException as exc:
                if net_try < 1:
                    net_try += 1
                    time.sleep(3)
                    continue
                raise AiReviewError(f"Gemini 请求连续失败：{exc}") from exc
            if resp.status_code == 200:
                if mi > 0:
                    print(f"      [warn] 首选模型不可用，Gemini 已回退到 {cand}",
                          file=sys.stderr)
                return _parse_gemini_response(resp), cand
            err, msg = _gemini_error(resp)
            last_detail = f"{cand} HTTP {resp.status_code}：{msg[:200]}"
            if resp.status_code == 429:
                if _is_daily_quota(err, msg):
                    raise AiQuotaExhausted(
                        "Gemini 免费层当日调用额度（RPD）已用尽（太平洋时间午夜重置），"
                        f"本次跳过 AI 核查、保留旧快照。接口信息：{msg[:160]}")
                if rate_try < MAX_RATE_RETRIES:
                    wait = _retry_after_seconds(
                        resp, RATE_RETRY_BASE_SECONDS * 2 ** rate_try)
                    print(f"      [warn] Gemini 触发短期限流（429），{wait:.0f}s 后重试"
                          f"（{rate_try + 1}/{MAX_RATE_RETRIES}）",
                          file=sys.stderr)
                    time.sleep(wait)
                    rate_try += 1
                    continue
                # RPM/TPM 按模型独立计量，退避不缓解即换下一个备选；仅当整条链都限流
                # 才按额度耗尽整批终止（循环末尾统一抛出 AiQuotaExhausted）。
                rate_limited += 1
                left = len(candidates) - 1 - mi
                print(f"      [warn] Gemini 模型 {cand} 短期限流未缓解"
                      f"（{msg[:100]}），"
                      + (f"尝试剩余 {left} 个备选模型…" if left > 0
                         else "备选模型已用尽，本次跳过其余厂商…"),
                      file=sys.stderr)
                break
            if resp.status_code in TRANSIENT_STATUSES:
                if server_outage:
                    # 上一个模型也在 5xx：不是单模型问题，换厂商也会失败 → 整批终止
                    raise AiServiceOutage(
                        f"Gemini 多个模型连续返回 HTTP {resp.status_code}，"
                        "疑似 Google 侧整体故障，本次跳过 AI 核查、保留旧快照。")
                if transient_try < MAX_TRANSIENT_RETRIES:
                    wait = _retry_after_seconds(resp, 3 * 2 ** transient_try)
                    time.sleep(wait)
                    transient_try += 1
                    continue
                print(f"      [warn] Gemini 模型 {cand} 服务暂不可用"
                      f"（HTTP {resp.status_code}），尝试备选模型…",
                      file=sys.stderr)
                server_outage = True
                break
            if resp.status_code == 404 or (
                    resp.status_code == 400 and _MODEL_MISSING_RE.search(msg)):
                print(f"      [warn] Gemini 模型 {cand} 在当前项目不可用"
                      f"（{msg[:100]}），回退备选模型…",
                      file=sys.stderr)
                break
            # 400/401/403 等配置类错误：重试与换模型都无意义
            raise AiReviewError(f"Gemini 返回 HTTP {resp.status_code}：{msg[:300]}")
    if rate_limited:
        # 至少有一个备选是因持续限流放弃的：额度信号优先于「模型不可用」表述
        raise AiQuotaExhausted(
            f"Gemini 免费层备选链中有 {rate_limited}/{len(candidates)} 个模型"
            "在多次退避后仍持续限流，本次跳过其余厂商、保留旧快照，下次巡检重试。"
            f"接口信息：{last_detail[:160]}")
    raise AiReviewError(f"Gemini 全部备选模型均不可用：{last_detail}")


def call_gemini_decision(input_text: str, questions: dict, *, api_key: str = "",
                         model: str = GEMINI_DECISION_MODEL,
                         timeout: float = DECISION_TIMEOUT_SECONDS) -> dict:
    """调用 Gemini Decisions API（零输出 token，返回结构化概率与分数）。

    用于文章价值的增量预评分：
    - 429 当日额度耗尽或多次退避仍限流 → AiQuotaExhausted（整批停止并保住已评缓存）；
    - 401/403/404 → AiReviewAbort；
    - 400 → AiReviewError；
    - 500/503/504 / 网络异常 → 短退避重试后仍失败抛 AiReviewError。
    """
    api_key = api_key or _gemini_key()
    if not api_key:
        raise AiReviewError("Gemini Decisions API 需要 GEMINI_API_KEY（https://aistudio.google.com/apikey）")
    payload = {
        "model": model,
        "input": input_text,
        "questions": questions,
    }
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    rate_try = transient_try = 0
    while True:
        try:
            resp = requests.post(
                GEMINI_DECISIONS_URL,
                headers=headers,
                json=payload,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            if transient_try < MAX_TRANSIENT_RETRIES:
                transient_try += 1
                time.sleep(2 * transient_try)
                continue
            raise AiReviewError(f"Gemini Decisions API 请求失败：{type(exc).__name__}: {str(exc)[:160]}") from exc

        if resp.status_code == 200:
            try:
                data = resp.json()
            except ValueError as exc:
                raise AiReviewError(f"Gemini Decisions API 返回非 JSON：{resp.text[:200]}") from exc
            if not isinstance(data, dict) or not isinstance(data.get("answers"), dict):
                raise AiReviewError(f"Gemini Decisions API 响应缺少 answers：{resp.text[:200]}")
            return data

        err, msg = _gemini_error(resp)
        if resp.status_code == 429:
            if _is_daily_quota(err, msg):
                raise AiQuotaExhausted(f"Gemini Decision 当日额度耗尽：{msg[:200]}")
            if rate_try < DECISION_MAX_RETRIES:
                wait = _retry_after_seconds(
                    resp, RATE_RETRY_BASE_SECONDS * (2 ** rate_try), cap=RETRY_WAIT_CAP_SECONDS)
                time.sleep(wait)
                rate_try += 1
                continue
            raise AiQuotaExhausted(f"Gemini Decision 多次退避仍限流：{msg[:200]}")

        if resp.status_code in (401, 403, 404):
            raise AiReviewAbort(f"Gemini Decisions API HTTP {resp.status_code}：{msg[:200]}")
        if resp.status_code == 400:
            raise AiReviewError(f"Gemini Decisions API 请求无效 HTTP 400：{msg[:200]}")
        if resp.status_code in TRANSIENT_STATUSES:
            if transient_try < MAX_TRANSIENT_RETRIES:
                transient_try += 1
                time.sleep(2 * transient_try)
                continue
            raise AiReviewError(f"Gemini Decisions API 服务端错误 HTTP {resp.status_code}：{msg[:200]}")
        raise AiReviewError(f"Gemini Decisions API HTTP {resp.status_code}：{msg[:200]}")


def call_llm_anthropic(prompt: str, api_key: str, model: str = ANTHROPIC_DEFAULT_MODEL,
                       timeout: float = 180.0, *, system: str = SYSTEM_PROMPT,
                       max_tokens: int = MAX_TOKENS) -> str:
    """Anthropic Messages API（可选后端）。"""
    if not api_key:
        raise AiReviewError("anthropic 后端需要 ANTHROPIC_API_KEY")
    try:
        resp = requests.post(
            ANTHROPIC_API_URL,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": max_tokens,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise AiReviewError(f"LLM 请求失败：{exc}") from exc
    if resp.status_code != 200:
        raise AiReviewError(f"LLM 返回 HTTP {resp.status_code}：{resp.text[:300]}")
    try:
        blocks = resp.json()["content"]
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    except (KeyError, ValueError) as exc:
        raise AiReviewError(f"LLM 响应结构异常：{resp.text[:300]}") from exc


def parse_json_loose(text: str) -> dict:
    """容忍模型偶发的 ```json 包裹或前后缀文字。"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fence:
        text = fence.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            text = text[start:end + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AiReviewError(f"模型输出不是合法 JSON：{exc}") from exc
    if not isinstance(data, dict):
        raise AiReviewError("模型输出的 JSON 不是对象")
    return data


def validate_patch(data: dict, evidence_by_url: dict[str, list[str]]) -> dict:
    """校验 AI 补丁，证据必须出现在其 URL 对应的一段官方原文中。"""
    changed = data.get("changed")
    if not isinstance(changed, bool):
        raise AiReviewError("changed 必须是布尔值")
    if not changed:
        return {"changed": False}

    fields = data.get("fields") or {}
    if not isinstance(fields, dict) or not fields:
        raise AiReviewError("changed=true 但 fields 为空")
    clean_fields: dict = {}
    for key, val in fields.items():
        if key not in FIELD_TYPES:
            raise AiReviewError(f"fields 含非法字段：{key}")
        if not isinstance(val, FIELD_TYPES[key]):
            raise AiReviewError(f"字段 {key} 类型错误")
        if isinstance(val, list):
            if not val or not all(isinstance(x, str) and x.strip() for x in val):
                raise AiReviewError(f"字段 {key} 必须是非空字符串列表")
            if len(val) > 12:
                raise AiReviewError(f"字段 {key} 条目过多（>12），疑似异常输出")
        elif isinstance(val, dict):
            # openai_compat 等结构体：整体覆盖生效，键值都必须是非空字符串
            if not val or len(val) > 12 \
                    or not all(isinstance(k, str) and k.strip()
                               and isinstance(v, str) and v.strip()
                               for k, v in val.items()):
                raise AiReviewError(f"字段 {key} 必须是非空的「字符串: 字符串」映射（≤12 键）")
        elif not val.strip():
            raise AiReviewError(f"字段 {key} 为空字符串")
        clean_fields[key] = val

    guide_meta = None
    gm = data.get("guide_meta")
    if gm is not None:
        if not isinstance(gm, dict):
            raise AiReviewError("guide_meta 不是对象")
        guide_meta = {}
        if "tiers" in gm:
            tiers = gm["tiers"]
            if not isinstance(tiers, list) or not all(
                    isinstance(tier, str) and tier in ALLOWED_TIERS for tier in tiers):
                raise AiReviewError("guide_meta.tiers 非法")
            guide_meta["tiers"] = tiers
        if "tier_deadlines" in gm:
            from ops.offer_conditions import parse_deadline
            deadlines = gm["tier_deadlines"]
            if not isinstance(deadlines, dict) or not all(
                    key in {"onetime", "limited"} and isinstance(value, str)
                    for key, value in deadlines.items()):
                raise AiReviewError("guide_meta.tier_deadlines 非法")
            try:
                for value in deadlines.values():
                    parse_deadline(value)
            except ValueError as exc:
                raise AiReviewError("guide_meta.tier_deadlines 日期非法") from exc
            guide_meta["tier_deadlines"] = deadlines
        if "signup" in gm:
            if not isinstance(gm["signup"], str) or gm["signup"] not in ALLOWED_SIGNUP:
                raise AiReviewError("guide_meta.signup 非法")
            guide_meta["signup"] = gm["signup"]
        if "scenarios" in gm:
            sc = gm["scenarios"]
            if not isinstance(sc, list) or not all(
                    isinstance(scenario, str) and scenario in ALLOWED_SCENARIOS for scenario in sc):
                raise AiReviewError("guide_meta.scenarios 非法")
            guide_meta["scenarios"] = sc
        for key in ("model_api", "no_card"):
            if key in gm:
                if not isinstance(gm[key], bool):
                    raise AiReviewError(f"guide_meta.{key} 非布尔值")
                guide_meta[key] = gm[key]
        for key in ("short", "tip"):
            if key in gm:
                if not isinstance(gm[key], str) or not gm[key].strip():
                    raise AiReviewError(f"guide_meta.{key} 必须是非空字符串")
                guide_meta[key] = gm[key].strip()
        if not guide_meta:
            guide_meta = None

    evidence = data.get("evidence") or []
    if not isinstance(evidence, list) or not evidence:
        raise AiReviewError("changed=true 但缺少 evidence")
    clean_evidence = []
    for item in evidence[:6]:
        if not isinstance(item, dict):
            raise AiReviewError("evidence 条目不是对象")
        quote, url = item.get("quote"), item.get("url")
        if not isinstance(quote, str) or not isinstance(url, str) or not url.strip():
            raise AiReviewError("证据必须含非空来源 URL 和字符串引文")
        url = url.strip()
        quote_norm = _norm(quote)
        if len(quote_norm) < 6:
            raise AiReviewError("证据过短（<6 字符），拒绝采信")
        if not any(quote_norm in _norm(fragment) for fragment in evidence_by_url.get(url, [])):
            raise AiReviewError(f"证据无法在页面原文中逐字定位，疑似臆造：{quote[:60]}")
        clean_evidence.append({"url": url, "quote": quote})
    if not clean_evidence:
        raise AiReviewError("没有有效证据")
    held = getattr(evidence_by_url, "held_offer_urls", set())
    if held and all(item["url"] in held for item in clean_evidence):
        if (set(clean_fields) & {"free_quota", "free_models", "validity", "invite_reward", "student_benefit"}
                or guide_meta and (guide_meta.get("tiers") or "short" in guide_meta)):
            raise AiReviewError("候选活动缺乏匹配的领取证据，不得仅据暂缓来源更新确定权益")

    summary = str(data.get("summary", "")).strip() or "官方页面事实变化"
    events = intel_events.validate_events(data.get("events"), clean_evidence)
    # Held sources cannot independently establish verified events even when another
    # part of the same patch cites a valid source.
    events = [event for event in events if not held or
              event["status"] == "uncertain" or
              all(clean_evidence[i]["url"] not in held for i in event["evidence_refs"])]
    return {
        "changed": True,
        "summary": summary[:200],
        "fields": clean_fields,
        "guide_meta": guide_meta,
        "evidence": clean_evidence,
        **({"events": events} if events else {}),
    }


def review_vendor(vendor_id: str, brand: str, profile: dict, guide_meta: dict,
                  pages: list[dict], api_key: str = "", model: str | None = None,
                  backend: str | None = None,
                  focus: list[dict] | None = None) -> dict:
    """完整流程：组 prompt → 调模型 → 解析 → 校验。返回归一化补丁 dict。"""
    backend = resolve_backend(backend)
    if not model:
        model = default_model(backend)
    evidence_by_url = EvidenceCorpus()
    prompt = build_user_prompt(vendor_id, brand, profile, guide_meta, pages,
                               char_budget=TOTAL_CHAR_BUDGET, focus=focus,
                               evidence_by_url=evidence_by_url)
    raw = call_llm(prompt, api_key=api_key, model=model, backend=backend)
    data = parse_json_loose(raw)
    return validate_patch(data, evidence_by_url)


def apply_patches(overlay_path: Path, patches: dict[str, dict]) -> None:
    atomic_write_text(overlay_path, prepare_patches(overlay_path, patches))


def prepare_patches(overlay_path: Path, patches: dict[str, dict]) -> str:
    """生成覆盖层目标内容，攻略元数据逐键合并。"""
    try:
        overlay = json.loads(overlay_path.read_text(encoding="utf-8"))
        if not isinstance(overlay, dict) or not all(isinstance(v, dict) for v in overlay.values()):
            raise ValueError(f"覆写档案结构异常：{overlay_path}")
    except FileNotFoundError:
        overlay = {}
    except json.JSONDecodeError as exc:
        # 损坏的覆写文件不能静默当空表覆盖：先存档留证，避免既有补丁无痕丢失
        backup = backup_corrupt(overlay_path)
        print(f"    [warn] {overlay_path.name} 解析失败（{exc}），已备份到 {backup.name}", file=sys.stderr)
        raise ValueError(f"已保留损坏的覆写档案：{overlay_path}") from exc
    from datetime import datetime
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for vendor_id, patch in patches.items():
        if not patch.get("changed"):
            continue
        entry = overlay.setdefault(vendor_id, {})
        entry.update(patch["fields"])
        if patch.get("guide_meta"):
            previous = entry.get("guide_meta")
            entry["guide_meta"] = {
                **(previous if isinstance(previous, dict) else {}), **patch["guide_meta"],
            }
        entry["_updated"] = now
        entry["_summary"] = patch["summary"]
        # 累积证据只保留最近若干条，防止无限增长，便于事后追溯
        old_ev = entry.get("_evidence", [])
        if not isinstance(old_ev, list):
            old_ev = []
        entry["_evidence"] = (old_ev + patch["evidence"])[-20:]
    return json.dumps(overlay, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
