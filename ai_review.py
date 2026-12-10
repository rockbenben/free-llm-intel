# -*- coding: utf-8 -*-
"""
ai_review.py —— 变化触发式 AI 档案核查。

每日巡检发现某厂商的官方页面文本相对上次快照发生变化时，由 crawler 调用本模块：
把该厂商全部情报页正文 + 当前生效档案发给 LLM，要求只依据页面原文输出严格 JSON：
哪些事实字段变化、攻略元数据是否要调整、以及逐条「页面原文证据」。证据必须能在
送模时标明的来源页原文中逐字定位（防幻觉闸门），校验通过后才允许写入 profile_overrides.json。

调用后端（AI_REVIEW_BACKEND=auto|opencode-go|gemini|anthropic，默认 auto）：
- opencode-go：显式启用且未到期时优先；瞬时错误（429/5xx/网络）先短退避重试一次，
  仍失败才熔断，核查/标题回退 Gemini，正文交机翻；熔断原因与每次计入额度
  （usage.opencode.allowance）都写日志，便于区分限流、额度与服务故障。
- gemini（默认）：Google AI Studio 的 Gemini API（generativelanguage.googleapis.com），
  用免费层 API Key（环境变量 GEMINI_API_KEY，兼容 GOOGLE_API_KEY），默认模型
  gemini-3.8-flash；本模块不读 AI_REVIEW_MODEL，首选模型由 crawler 读取后经 model 参数传入；
- anthropic（可选）：直连 Anthropic Messages API（ANTHROPIC_API_KEY）。

auto 规则：有效 Go 配置优先，否则沿用 Gemini / Anthropic 的 Key 选择顺序。

免费层回退（主要使用场景即 AI Studio 免费层，具体限额只在 AI Studio 控制台公布、
RPD 太平洋时间午夜重置）：429 当日额度（RPD，按项目共享）耗尽即整批终止、保留旧快照；
短期限流（RPM/TPM，按模型独立计量，各模型额度桶可能独立）先退避再换备选；首选模型
404/不可用按 GEMINI_FALLBACK_MODELS 顺序回退。完整策略见 call_llm_gemini 的 docstring，
备选链排列与不纳 preview 的理由见常量注释。Key 无效等 400/401/403 立即失败不浪费配额；
单厂商核查还受 MAX_REVIEW_WALL_SECONDS 墙钟预算约束（理由见常量注释）；crawler
对连续失败另有熔断。

后端不可用 / 无网络时调用方应跳过核查并保留旧快照，下次巡检自动重试。
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from concurrent.futures import Future, TimeoutError as FutureTimeout
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread

import requests

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_DECISIONS_URL = f"{GEMINI_BASE_URL}/decisions"
GEMINI_DECISION_MODEL = "gemini-decision-1"
DECISION_MAX_RETRIES = 3
DECISION_TIMEOUT_SECONDS = 30.0
GEMINI_DEFAULT_MODEL = "gemini-3.8-flash"   # AI Studio 免费层可用；本模块不读 AI_REVIEW_MODEL，首选由 crawler 传入
# 首选模型不可用 / 限流时的免费层备选链。每个模型都在
# https://ai.google.dev/pricing 免费层标注 "Free of charge"（2026-09-15 核实）。
# 排列原则：完整 Flash 系按新到旧（能力优先，兜底时才让位），Lite 系垫底
# （能力更弱但免费层限额更宽松，最可能还余有额度）；不纳入 preview 模型
# （官方仅保证约两周弃用通知，不适合长期兜底）。
GEMINI_FALLBACK_MODELS = [
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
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
GO_BODY_MAX_TOKENS = 32_768
GO_BODY_TIMEOUT_SECONDS = 360
PAGE_CHAR_BUDGET = 18_000      # 单个来源页送给模型的最大字符数
TOTAL_CHAR_BUDGET = 60_000     # 单厂商总预算

BACKEND_GEMINI = "gemini"
BACKEND_ANTHROPIC = "anthropic"
BACKEND_GO = "opencode-go"
GO_API_URL = "https://opencode.ai/inference/go/openai/v1/chat/completions"
GO_DEFAULT_MODEL = "deepseek-v4.1-flash"
#: Go 的瞬时错误：先短退避重试一次，仍失败才熔断。整进程「一次失败即熔断」会把
#: 同一轮里剩下的待译正文全部推给机翻（实测 2026-11-17：前 3 篇译成后第 4 篇
#: HTTP 失败，其余 17 篇全落到 mt）；一次重试足以把限流/抖动挡在熔断之外。
GO_TRANSIENT_STATUSES = {408, 425, 429, 500, 502, 503, 504}
GO_MAX_RETRIES = 1
GO_RETRY_BASE_SECONDS = 5
GO_RETRY_WAIT_CAP_SECONDS = 30
_go_disabled = False  # 单进程熔断；正文步骤是另一进程，会重新探测一次。
_go_session = str(uuid.uuid4())
_go_requests = 0            # 本进程实际发起的 Go 请求数（含重试），诊断用
_go_allowance_total = 0.0   # 本进程计入额度的美元数累计（usage.opencode.allowance）
_go_allowance_calls = 0     # 带 allowance 读数的响应数
_go_last_failure = ""       # 最近一次熔断原因（HTTP 状态 / finish_reason / 异常类型）


def go_available() -> bool:
    """显式启用且有 Key 即优先使用；可选截止时间须带时区，错误或到期时回退。"""
    if (_go_disabled or os.environ.get("OPENCODE_GO_ENABLED", "").lower() != "true"
            or not os.environ.get("OPENCODE_GO_API_KEY")):
        return False
    deadline = os.environ.get("OPENCODE_GO_UNTIL", "").strip()
    if not deadline:
        return True
    try:
        until = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        return until.tzinfo is not None and datetime.now(timezone.utc) < until
    except ValueError:
        return False


def _gemini_key() -> str:
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""


def _anthropic_key() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "")


def backend_api_key(backend: str) -> str:
    if backend == BACKEND_GO:
        return os.environ.get("OPENCODE_GO_API_KEY", "")
    if backend == BACKEND_GEMINI:
        return _gemini_key()
    if backend == BACKEND_ANTHROPIC:
        return _anthropic_key()
    return ""


def backend_config_error(backend: str) -> str:
    """返回该后端当前不可用的中文原因；可用时返回空串。"""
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
        if go_available():
            return BACKEND_GO
        if _gemini_key():
            return BACKEND_GEMINI
        if _anthropic_key():
            return BACKEND_ANTHROPIC
        return BACKEND_GEMINI  # 无 key 时仍按默认后端报缺 key（错误提示含申请地址）
    if name in (BACKEND_GEMINI, BACKEND_ANTHROPIC, BACKEND_GO):
        return name
    raise AiReviewError(f"未知 AI_REVIEW_BACKEND：{name}（可选 auto/opencode-go/gemini/anthropic）")


def default_model(backend: str) -> str:
    if backend == BACKEND_GO:
        return os.environ.get("OPENCODE_GO_MODEL") or GO_DEFAULT_MODEL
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
新闻文章、导航噪音不构成事实变化 → changed=false。
3. changed=true 时：fields 只放发生变化的字段，且列表/多句字段（如 free_models）必须给出\
该字段的完整新内容（不是只给差异行）；每条 free_models 字符串格式为「模型名 —— 内联额度/限速」，\
可使用 Markdown 加粗与反引号，中文撰写。
4. evidence 给出 1-6 条页面原文逐字摘录（不要翻译、不要改写、不要省略号拼接），\
   url 必须使用该引文所在页面的来源地址，按来源栏逐字填写。\
每条必须能在给定页面文本中连续找到；所有数字、模型名必须与原文一致。
5. 攻略归类 guide_meta 仅在归类确实需要变化时给出：tiers 取值 permanent（当前常设的免费用量）、onetime（一次性赠额或试用）、recurring（常设免费额度按周期刷新）、limited（限时免费或公测）、evaluation（专供非生产评估或研究的额度）、selfhost（开源权重自托管）。按已证实的具体权益归类，short 写清适用产品、档位和门槛。限时活动、试用、仅存量用户可用或非生产评估的额度即使周期发放，也不能归入 permanent 或 recurring。付费订阅、首充、申请制扶持的福利写入 promotions，不算普遍可领的额度。自带 API Key 免费、费率表写 0 元、套餐名为 Free 均不足以证明新用户能免费使用托管模型；需核实账号能否调用及是否要先付费。\
signup 取值 email/phone/card（email=邮箱或 OAuth、或邮箱与手机号并列可选；phone=中国大陆账号以手机号为必需/主注册通道（+86 短信验证码、常伴随实名），邮箱仅为可选绑定或海外入口；card=需绑卡），scenarios 取值 code/flagship/longctx/multimodal/image/embed/deploy/credit/referral/student，\
short 是一句话额度摘要，tip 是一句话防扣费提示；注册页 / 官方文档证明手机号是必需或主注册通道时 signup 取 phone，邮箱与手机号真正并列可选时仍取 email。
6. 输出只能是一个 JSON 对象，不要输出解释、Markdown 代码块或多余文字。"""


class AiReviewError(RuntimeError):
    """AI 核查失败（网络、格式或证据校验不过）；调用方应保留旧快照以便下次重试。"""


class AiReviewAbort(AiReviewError):
    """整批终止信号：调用方应立即停止调用其余厂商、整体保留旧快照（不计入单厂商失败次数）。"""


class AiQuotaExhausted(AiReviewAbort):
    """免费层当日额度耗尽（RPD）或持续限流。"""


class AiServiceOutage(AiReviewAbort):
    """多个模型连续 5xx：Google 侧整体故障，换厂商标重试无意义。"""


class GoBodyTruncated(AiReviewError):
    """仅当前正文输出截断，可用较短的块重试。"""


class GoBodyBudgetExpired(AiReviewAbort):
    """本轮 Go 正文预算耗尽，剩余交给机翻。"""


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


def build_user_prompt(
        vendor_id: str, brand: str, profile: dict, guide_meta: dict,
        pages: list[dict], char_budget: int = TOTAL_CHAR_BUDGET,
        focus: list[dict] | None = None, *,
        evidence_by_url: dict[str, list[str]] | None = None) -> str:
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
    page_urls = {page["url"] for page in pages}
    page_budget_cap = PAGE_CHAR_BUDGET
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
                if evidence_by_url is not None and f.get("url") in page_urls:
                    evidence_by_url.setdefault(f["url"], []).append(line)
        parts.append("")
    parts.append("【官方页面原文】")
    total = 0
    page_budget = min(page_budget_cap, char_budget)
    for page in pages:
        header = f"\n===== 来源类型 {page['stype']}｜{page['url']}｜{page.get('title','')} ====="
        body = page["text"][:page_budget]
        if total + len(header) + len(body) > char_budget:
            body = body[:max(0, char_budget - total - len(header))]
        parts.append(header)
        parts.append(body)
        if evidence_by_url is not None and body:
            evidence_by_url.setdefault(page["url"], []).append(body)
        total += len(header) + len(body)
        if total >= char_budget:
            break
    parts.append("")
    parts.append("【输出格式】")
    parts.append(json.dumps({
        "changed": True,
        "summary": "一句话说明变化（中文）",
        "fields": {"free_quota": "…", "free_models": ["模型 —— 额度"]},
        "guide_meta": {"tiers": ["permanent"], "signup": "email",
                       "scenarios": ["code"], "short": "…", "tip": "…"},
        "evidence": [{"url": "https://…", "quote": "页面原文逐字片段"}],
    }, ensure_ascii=False, indent=2))
    parts.append("无事实变化时输出：" + json.dumps({"changed": False}, ensure_ascii=False))
    return "\n".join(parts)


def call_llm(prompt: str, api_key: str = "", model: str = "",
             timeout: float = 180.0, backend: str | None = None) -> str:
    """按后端分发。prompt 为用户消息（系统提示由各 API 的 system 字段承载）。

    --ai-review 使用核查 system 提示和 JSON 输出。标题润色与正文翻译走 call_llm_text。
    """
    backend = resolve_backend(backend)
    if backend == BACKEND_GO:
        return call_llm_go(prompt, timeout=timeout)
    if not model:
        model = default_model(backend)
    if not api_key:
        api_key = backend_api_key(backend)
    if backend == BACKEND_GEMINI:
        return call_llm_gemini(prompt, api_key=api_key, model=model, timeout=timeout)
    return call_llm_anthropic(prompt, api_key=api_key, model=model, timeout=timeout)


def call_llm_text(prompt: str, *, system: str, api_key: str = "", model: str = "",
                  max_tokens: int = BODY_MAX_TOKENS, timeout: float = 180.0,
                  backend: str | None = None) -> str:
    """纯文本通路：自定义 system、text/plain 输出、更大 max_tokens。

    与 call_llm 共用同一后端解析 / key / 模型回退链，只是不套 JSON 模式、
    不带情报核查 system —— 正文翻译要的是原样 markdown，不是结构化 JSON。
    """
    backend = resolve_backend(backend)
    if backend == BACKEND_GO:
        return call_llm_go(prompt, system=system, max_tokens=max_tokens,
                           timeout=timeout, json_mode=False)
    if not model:
        model = default_model(backend)
    if not api_key:
        api_key = backend_api_key(backend)
    if backend == BACKEND_GEMINI:
        return call_llm_gemini(prompt, api_key=api_key, model=model, timeout=timeout,
                               system=system, max_tokens=max_tokens,
                               response_mime_type="text/plain")
    return call_llm_anthropic(prompt, api_key=api_key, model=model, timeout=timeout,
                              system=system, max_tokens=max_tokens)


def call_llm_json(prompt: str, *, system: str, api_key: str = "", model: str = "",
                  max_tokens: int = BODY_MAX_TOKENS, timeout: float = 180.0,
                  backend: str | None = None) -> str:
    """自定义 system 的 JSON 通路：供周报/月报策展等结构化任务复用核查后端。"""
    backend = resolve_backend(backend)
    if backend == BACKEND_GO:
        return call_llm_go(prompt, system=system, max_tokens=max_tokens,
                           timeout=timeout, json_mode=True)
    if not model:
        model = default_model(backend)
    if not api_key:
        api_key = backend_api_key(backend)
    if backend == BACKEND_GEMINI:
        return call_llm_gemini(prompt, api_key=api_key, model=model, timeout=timeout,
                               system=system, max_tokens=max_tokens,
                               response_mime_type="application/json")
    return call_llm_anthropic(prompt, api_key=api_key, model=model, timeout=timeout,
                              system=system, max_tokens=max_tokens)


def _fmt_usd(amount: float) -> str:
    """额度读数：便宜的模型单次可能只有 0.0001 美元，4 位小数会显示成 0。"""
    text = f"{amount:.6f}".rstrip("0").rstrip(".")
    return "$" + (text or "0")


def _record_go_allowance(payload: dict) -> None:
    """记录本次 Go 请求计入额度的美元数（Go 官方 usage.opencode.allowance）。

    这个字段是判「是不是撞了 5 小时 / 周 / 月额度」的一手证据：过去日志里只有
    一句「Go 不可用」，429 到底是短期限流、额度用尽还是服务端故障无从区分。
    """
    global _go_allowance_total, _go_allowance_calls
    try:
        raw = payload["usage"]["opencode"].get("allowance")
    except (KeyError, TypeError, AttributeError):
        return
    if raw is None:
        return
    try:
        amount = float(raw)
    except (TypeError, ValueError):
        return
    _go_allowance_total += amount
    _go_allowance_calls += 1
    print(f"      [ai-go] 本次计入额度 {_fmt_usd(amount)}"
          f"（累计 {_fmt_usd(_go_allowance_total)} / {_go_allowance_calls} 次请求）",
          file=sys.stderr)


def go_usage_snapshot() -> dict:
    """本进程 Go 通道的用量读数（诊断用；只读，不发请求、不改状态）。"""
    return {"requests": _go_requests,
            "allowance": round(_go_allowance_total, 6),
            "allowance_text": _fmt_usd(_go_allowance_total),
            "allowance_calls": _go_allowance_calls,
            "last_failure": _go_last_failure}


def _go_remaining(deadline: float, *, wait: float = 0) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= wait:
        raise GoBodyBudgetExpired("Go 正文墙钟预算不足")
    return remaining


def _post_go(body: dict, headers: dict, timeout: float, deadline: float | None):
    if deadline is None:
        return requests.post(GO_API_URL, headers=headers, json=body, timeout=timeout)

    reply = Future()

    def post():
        try:
            response = requests.post(GO_API_URL, headers=headers, json=body,
                                     timeout=min(timeout, _go_remaining(deadline)))
        except Exception as exc:
            reply.set_exception(exc)
        else:
            reply.set_result(response)

    # requests 的 timeout 是连接/读等待上限。用独立等待限制总时长，包括慢速响应和 DNS。
    Thread(target=post, daemon=True).start()
    try:
        response = reply.result(timeout=_go_remaining(deadline))
    except FutureTimeout as exc:
        raise GoBodyBudgetExpired("等待 Go 正文响应时墙钟预算耗尽") from exc
    _go_remaining(deadline)
    return response


def call_llm_go(prompt: str, *, system: str = SYSTEM_PROMPT,
                max_tokens: int = MAX_TOKENS, timeout: float = 180.0,
                json_mode: bool = True, fallback_to_gemini: bool = True,
                body_translation: bool = False, deadline: float | None = None) -> str:
    """Go 通道：瞬时错误（429/5xx/网络）先短退避重试一次，仍失败才熔断本进程。

    熔断原因（HTTP 状态 / finish_reason / 异常类型）写进日志与异常文本，每次请求
    计入的额度也逐条打印——过去这些被压成一句「Go 不可用」，出事时无法区分
    限流、额度、服务故障还是输出截断。凭证与模型始终按后端隔离。
    正文的截断或预算耗尽由调用方处理，不触发通道熔断。
    """
    global _go_disabled, _go_requests, _go_last_failure
    reason = "Go 未启用、已到期或已熔断"
    suffix = ""
    retried = False
    if go_available():
        body = {"model": default_model(BACKEND_GO), "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": prompt}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": "Bearer " + backend_api_key(BACKEND_GO),
                   "User-Agent": "free-llm-intel/1.0",
                   "x-opencode-session": str(uuid.uuid5(uuid.UUID(_go_session), prompt))}
        resp = None
        for attempt in range(GO_MAX_RETRIES + 1):
            if deadline is not None:
                _go_remaining(deadline)
            _go_requests += 1
            wait = GO_RETRY_BASE_SECONDS
            try:
                resp = _post_go(body, headers, timeout, deadline)
            except requests.RequestException as exc:
                reason = f"网络异常 {type(exc).__name__}: {str(exc)[:120]}"
            else:
                if resp.status_code == 200:
                    break
                # 不记录服务端响应体，避免错误回显 Key 或请求正文。
                reason = f"HTTP {resp.status_code}"
                if resp.status_code not in GO_TRANSIENT_STATUSES:
                    break
                wait = _retry_after_seconds(resp, GO_RETRY_BASE_SECONDS, cap=GO_RETRY_WAIT_CAP_SECONDS)
            if attempt == GO_MAX_RETRIES:
                break
            if deadline is not None:
                _go_remaining(deadline, wait=wait)
            retried = True
            print(f"      [ai-go-retry] Go 请求失败（{reason}），{wait:.0f}s 后重试"
                  f"（{attempt + 1}/{GO_MAX_RETRIES}）", file=sys.stderr)
            time.sleep(wait)

        if resp is not None and resp.status_code == 200:
            try:
                payload = resp.json()
                choice = payload["choices"][0]
                content = choice["message"]["content"]
                finish = choice.get("finish_reason")
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                reason = f"响应结构异常 {type(exc).__name__}: {str(exc)[:120]}"
            else:
                _record_go_allowance(payload)
                if deadline is not None:
                    _go_remaining(deadline)
                if finish != "stop":
                    reason = f"响应未完整结束（finish_reason={finish}）"
                    if body_translation and finish == "length":
                        raise GoBodyTruncated(reason)
                elif not isinstance(content, str) or not content.strip():
                    reason = "空内容"
                    if body_translation:
                        raise AiReviewError(reason)
                elif not json_mode:
                    return content
                else:
                    try:
                        parse_json_loose(content)
                    except AiReviewError as exc:
                        reason = f"输出不是合法 JSON：{str(exc)[:120]}"
                    else:
                        return content
        _go_disabled = True
        _go_last_failure = reason
        suffix = f"，已重试 {GO_MAX_RETRIES} 次仍失败" if retried else ""
        print(f"      [ai-go-fallback] Go 不可用（{reason}{suffix}），"
              "本进程停止使用 Go。", file=sys.stderr)
    else:
        _go_last_failure = reason
    if not fallback_to_gemini:
        raise AiReviewError(f"Go 不可用（{reason}{suffix}），正文留 pending 交给后续机翻")
    return call_llm_gemini(
        prompt, api_key=_gemini_key(),
        model=os.environ.get("AI_REVIEW_MODEL") or GEMINI_DEFAULT_MODEL,
        timeout=timeout, system=system, max_tokens=max_tokens,
        response_mime_type="application/json" if json_mode else "text/plain")


def _parse_gemini_response(resp) -> str:
    try:
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if not text.strip():
            block = (data.get("promptFeedback") or {}).get("blockReason")
            finish = candidates[0].get("finishReason") if candidates else None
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
                return _parse_gemini_response(resp)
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

    summary = str(data.get("summary", "")).strip() or "官方页面事实变化"
    return {
        "changed": True,
        "summary": summary[:200],
        "fields": clean_fields,
        "guide_meta": guide_meta,
        "evidence": clean_evidence,
    }


def review_vendor(vendor_id: str, brand: str, profile: dict, guide_meta: dict,
                  pages: list[dict], api_key: str = "", model: str | None = None,
                  backend: str | None = None,
                  focus: list[dict] | None = None) -> dict:
    """完整流程：组 prompt → 调模型 → 解析 → 校验。返回归一化补丁 dict。"""
    backend = resolve_backend(backend)
    if not model:
        model = default_model(backend)
    evidence_by_url: dict[str, list[str]] = {}
    prompt = build_user_prompt(vendor_id, brand, profile, guide_meta, pages,
                               char_budget=TOTAL_CHAR_BUDGET, focus=focus,
                               evidence_by_url=evidence_by_url)
    raw = call_llm(prompt, api_key=api_key, model=model, backend=backend)
    data = parse_json_loose(raw)
    return validate_patch(data, evidence_by_url)


def apply_patches(overlay_path: Path, patches: dict[str, dict]) -> None:
    """把通过校验的补丁写入覆盖层，攻略元数据逐键合并。"""
    try:
        overlay = json.loads(overlay_path.read_text(encoding="utf-8"))
        if not isinstance(overlay, dict):
            overlay = {}
    except FileNotFoundError:
        overlay = {}
    except json.JSONDecodeError as exc:
        # 损坏的覆写文件不能静默当空表覆盖：先存档留证，避免既有补丁无痕丢失
        overlay = {}
        print(f"    [warn] {overlay_path.name} 解析失败（{exc}），"
              "已存档 .corrupt 备份后重建", file=sys.stderr)
        try:
            from datetime import date as _date
            overlay_path.replace(overlay_path.with_name(
                f"{overlay_path.name}.corrupt-{_date.today().isoformat()}"))
        except OSError:
            pass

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
    # tmp + os.replace 原子写：写一半崩溃不会把覆写文件整个打坏
    tmp = overlay_path.with_name(overlay_path.name + ".tmp")
    tmp.write_text(
        json.dumps(overlay, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    os.replace(tmp, overlay_path)
