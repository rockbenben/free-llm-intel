#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
crawler_llm_intel.py — LLM 厂商免费额度 / 活动情报巡检脚本

功能：
  1. 读取并解析项目根目录下的 llm-intel.yaml（yaml.safe_load，只读不写）。
  2. 按 vendor_id 分组巡检 sources：
     - pricing / free_quota / token_plan / free_model / activities 等「情报页」：
       抓取页面文本，按关键词组提取「长期免费 / 注册赠送 / 包月订阅 / 限时活动 /
       限制条件」等证据片段（只摘录页面原文，不做主观推断、不编造使用建议）。
     - rate_limits / billing 等「条件页」：用于补充限制条件证据。
     - blog / engineering / news / updates / v4_news / research 等「动态页」：
       不写入 README，改为单独输出到 llm-news-feeds.md（每家最新若干篇），并把全量
       文章归档到 llm-news/<vendor>.md；同时尝试发现页面中的 RSS / Atom 订阅源，
       汇总生成 llm-news-feeds.opml（可导入 RSS 阅读器）。
     - product 等产品页：仅用于确认产品线，默认不深度抓取。
  3. 巡检结果写入 README.md 的固定章节（标记注释之间，重跑自动重写，不累计）。
     动态类产物由归档再生：docs/feeds/ 下的 RSS XML 与 JSON 索引（vendors /
     articles / model-releases / quotas / intel-changes）；
     AI 核查采纳的事实变化追加进 llm-intel-changelog.md。

运行：
    python crawler_llm_intel.py                 # 完整巡检并刷新 README + 动态订阅文件
    python crawler_llm_intel.py --only deepseek # 只巡检指定 vendor_id（调试用，不覆盖全局文档）
    python crawler_llm_intel.py --no-news       # 跳过博客/RSS 发现，只刷新 README
    python crawler_llm_intel.py --no-browser    # 禁用浏览器兜底，纯 requests 抓取
    python crawler_llm_intel.py --ai-review     # 变化时调用 AI 自动核查并更新 profile_overrides.json
    python crawler_llm_intel.py --ai-titles     # 新收录文章的机翻标题交 LLM 润色一次（结果进归档即冻结）
    python crawler_llm_intel.py --rebuild-only  # 不触网，从 llm-news/ 归档等磁盘产物重建动态类产物
    python crawler_llm_intel.py --backfill-dates # 维护模式：逐篇文章页取元数据，回填归档缺失的发布日期
    python crawler_llm_intel.py --backfill-orig  # 维护模式：逐篇文章页取英文原标题，回填归档缺失的 original 注释

依赖：requests、PyYAML（HTML 解析使用标准库 html.parser，无需 bs4）。
可选：playwright（pip install playwright）。安装后对 403 反爬 / JS 动态渲染页面
自动用真实浏览器兜底渲染；Windows/macOS 直接复用系统 Edge/Chrome，无需额外下载。
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import math
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
import html as html_mod
import re
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from collections import Counter, OrderedDict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import quote, unquote, urljoin, urlparse

import requests
import yaml

from atomic_io import atomic_write_text as _atomic_write_text, backup_corrupt
from state_transaction import Batch, StateError, recover, writer_lock
from ops import daily_facts, intel_events, review_material
from ops.recurring import valid_recurring, valid_short_summary

# Playwright 可选依赖安装细节（用途见模块 docstring）：
#   pip install playwright
# Windows/macOS 直接复用系统 Edge/Chrome（channel=msedge/chrome），无需下载 Chromium；
# 其他环境执行 `playwright install chromium`。
try:
    from playwright.sync_api import sync_playwright  # type: ignore
    HAS_PLAYWRIGHT = True
except Exception:  # pragma: no cover - 未安装时降级为纯 requests
    sync_playwright = None  # type: ignore
    HAS_PLAYWRIGHT = False

# ---------------------------------------------------------------------------
# 常量配置
# ---------------------------------------------------------------------------

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0"
)

#: 按主机覆盖 User-Agent。极少数站点的机器人判据是「UA 与 TLS 指纹是否自洽」，
#: **声明成浏览器反而比老老实实报 python-requests 更容易被拦**。
#: ai.meta.com 实测（同一台机器、同一时段，唯一变量是 UA 字符串）：Chrome 131 /
#: Edge 126（本仓默认）/ Firefox 132 三种浏览器 UA 一律 400 —— 1542 字节的 Facebook
#: 错误页；`python-requests/x.y.z` 与 Safari 17 都是 200（204KB 正常页面）。
#: 结果是 meta 的 41 条归档长期只有 5 条有正文，其余全落 fetch_failed。
#: 只按主机放开这一家：别的站恰好吃浏览器 UA，全局换掉会反过来伤它们。
HOST_USER_AGENT_OVERRIDES = {
    "ai.meta.com": f"python-requests/{requests.__version__}",
}

# 浏览器渲染后仍判定为「被反爬拦截」的页面特征
BLOCK_MARKERS = re.compile(
    r"(you have been blocked|enable cookies|checking your browser|"
    r"attention required|cf-error|access denied|please enable js|"
    r"verify you are human|未启用 ?javascript|请开启 ?javascript)",
    re.I,
)

# SPA 单页外壳标记：正文靠客户端渲染。两种形态——
#   ① 挂载点 div 为空（`<div id="root"></div>`，允许夹杂 noscript/script）；
#   ② 挂载 id 挂在 <html> 上（build.nvidia.com 的 `<html id="app">`）。
# 曾经只匹配 `id="root"` 字样就算外壳，把完全服务端渲染的 CJK 页面误伤
#（trae.cn 定价页正文齐全但中文密集，可见文本仅约 1.5k 字）。挂载点里有
# 服务端渲染内容的，不是外壳。
_SPA_ID = r"""id\s*=\s*["'](?:root|__next|__nuxt|app|app-root|appRoot|react-root)["']"""
SPA_EMPTY_MOUNT = re.compile(
    r"""<div[^>]*""" + _SPA_ID + r"""[^>]*>(?:\s|<noscript>[\s\S]*?</noscript>|<script[\s\S]*?</script>)*</div\s*>""",
    re.I,
)
SPA_HTML_MOUNT = re.compile(r"""<html[^>]*""" + _SPA_ID, re.I)

# 明确的登录认证跳转页（未登录时直接重定向至登录认证页）
LOGIN_PATTERNS = re.compile(
    r"(passport\.|/login\?|/signin\?|/auth/login|cloud\.tencent\.com/login|"
    r"i\.360\.cn/login|auth\.mistral\.ai|accounts\.google\.com)",
    re.I,
)

# 「免费额度 / 活动情报」页：深度抓取并提取证据
INTEL_TYPES = {
    "pricing", "free_quota", "token_plan", "activities", "free_model",
    "license", "free_tier", "trial", "price",
    # 邀请返利与学生扶持是独立情报维度（参考 FreeLLM-API-KeyHub 的
    # 「邀请/拉新奖励」「学生福利」两列）：必须给出官方活动页 URL，否则巡检无从复核
    "referral", "student_program",
}
# 「限制条件」页：速率 / 计费规则，作为条件证据补充
CONDITION_TYPES = {
    "rate_limits", "billing", "billing_rules", "billing_docs",
    "workers_pricing", "serverless_pricing", "tokenhub", "lifecycle",
}
# 「博客 / 动态」页：不进 README，单独输出并发现 RSS
NEWS_TYPES = {
    "blog", "engineering", "news", "updates", "v4_news", "research", "changelog",
    "feed", "article_sitemap",
}
# 产品页及其他入口：不深度抓取
SKIP_TYPES = {"product"}

TYPE_LABELS = {
    "pricing": "定价页",
    "free_quota": "免费额度页",
    "token_plan": "Token Plan 页",
    "activities": "活动页",
    "free_model": "免费模型文档",
    "license": "开源/社区协议",
    "free_tier": "免费层/额度说明",
    "trial": "试用中心",
    "price": "价格详情",
    "referral": "邀请返利 / 拉新页",
    "student_program": "学生 / 高校计划页",
    "rate_limits": "速率限制文档",
    "billing": "计费说明",
    "billing_rules": "计费规则",
    "billing_docs": "计费文档",
    "workers_pricing": "Workers 定价",
    "serverless_pricing": "Serverless 定价",
    "tokenhub": "TokenHub 页",
    "lifecycle": "模型生命周期与服务公告",
    "blog": "官方博客",
    "engineering": "工程博客",
    "news": "新闻 / 更新",
    "updates": "更新日志",
    "v4_news": "版本动态",
    "research": "研究页",
    "changelog": "变更日志",
    "feed": "官方 RSS",
    "article_sitemap": "官方文章索引",
    "product": "产品页",
    "api_docs": "API 文档",
    "docs": "文档页",
    "console": "控制台",
    "discovered": "自动发现的定价/免费页",
    "homepage": "官网首页",
}

# 证据关键词组：(组键, 中文标题, 关键词列表)；关键词匹配规则见 _kw_hit
KEYWORD_GROUPS: list[tuple[str, str, list[str]]] = [
    ("free_tier", "长期免费 / 免费层", [
        "永久免费", "长期免费", "完全免费", "免费层", "免费额度", "免费调用", "免费使用",
        "免费模型", "免费套餐", "免费tokens", "免费 tokens", "免费体验", "免费开放",
        "公测期", "free tier", "free layer", "free of charge", "free plan",
        "free api", "free access", "free credits", "free allocation",
        "free allowance", "at no cost", "no cost", "at no charge", "no charge",
        "for free", "free to use", "free to prototype", "start free",
        "are free", "no per-token billing", "$0 per", "$0+",
        "¥0", "0元", "0 元", "不收费", "免收", "零成本", "免费额度累计",
        "royalty-free", "free for research", "free for commercial", "free to test",
        "open-weight", "open-weights",
    ]),
    ("signup_bonus", "注册赠送 / 新人试用", [
        "注册送", "注册即", "注册就送", "注册领", "新用户", "新人", "赠送", "送你",
        "免费试用", "试用额度", "体验金", "试用金", "首月免费", "新客", "新手福利",
        "开通即送", "登录即送", "免费账户", "免费账号", "迎新赠金", "免费体验额度",
        "sign up", "signup", "sign-up", "free trial", "trial key", "trial api key",
        "trial credit", "free credit", "free tokens", "free account",
        "get a free trial", "with a free trial", "free trial period",
        "starting credit", "credit when you", "get $", "welcome credit",
        "opening credit", "one-time credit", "come with credits",
        "new accounts",
    ]),
    ("subscription", "包月订阅 / Token Plan", [
        "token plan", "tokenplan", "包月", "套餐", "订阅计划", "订阅", "会员",
        "月付", "subscription", "subscribe", "pro plan", "coding plan",
        "monthly plan", "monthly credits", "credits per month",
        "plan includes", "every plan", "轻享包", "保障包", "tpm 保障包",
    ]),
    ("activity", "限时活动 / 优惠", [
        "限时免费", "限时五折", "限时优惠", "限时特惠", "限时两周", "限时抢",
        "活动期间", "促销", "优惠", "福利", "折扣", "打折", "特惠", "返利",
        "邀请有礼", "推荐有奖", "promo", "discount", "limited time",
        "limited-time", "coupon", "立减", "满减", "特惠专区",
        "退款", "余额退还", "降本", "服务调整", "打折版本",
    ]),
    ("referral", "邀请返利 / 拉新奖励", [
        "邀请", "推荐", "拉新", "返券", "返利", "邀请有礼", "推荐官", "老带新",
        "邀请奖励", "邀请好友", "邀请注册", "邀请得", "邀请人", "被邀请",
        "推荐注册", "好友注册", "推广", "返现", "叠加",
        "refer", "referral", "refer a friend", "invite friends",
        "inviting", "invitation", "invite reward", "referral bonus",
        "reward for inviting", "stackable", "unlimited stacking",
    ]),
    ("student", "学生 / 高校扶持", [
        "学生", "高校", "师生", "校园", "大学生", "在校学生", "教育优惠",
        "学生优惠", "学生计划", "学生认证", "学生福利", "学生包", "教育用户",
        "student", "students", "education", "campus", "edu plan",
        "student plan", "student pricing", "student discount", "github pack",
    ]),
    ("condition", "限制条件（绑卡 / 实名 / 速率）", [
        "绑卡", "信用卡", "credit card", "实名", "实名认证", "企业认证",
        "个人认证", "学生优惠", "学生计划", "学生认证", "师生", "高校",
        "student discount", "student plan", "student pricing",
        "仅限个人", "个人用户", "企业实名", "速率", "限流", "限速", "rate limit",
        "rate-limit", "rpm", "tpm", "并发限制", "并发数", "并发上限",
        "并发请求", "默认并发", "quota", "kyc", "备案制", "备案要求",
        "需备案", "完成备案", "需绑定",
        "requires a credit card", "verify your", "concurrent",
        "requests per minute", "req/min", "per minute",
        "monthly active users", "license agreement", "community license",
        "同一用户", "首次使用",
    ]),
]

README_BEGIN = "<!-- LLM-INTEL:BEGIN  本章节由 crawler_llm_intel.py 自动生成，请勿手工修改 -->"
README_END = "<!-- LLM-INTEL:END -->"
# 白嫖攻略独立生成块，位于项目介绍之后、快速开始之前（读者最关心，需置顶）
GUIDE_BEGIN = "<!-- LLM-GUIDE:BEGIN  本章节由 crawler_llm_intel.py 自动生成，请勿手工修改 -->"
GUIDE_END = "<!-- LLM-GUIDE:END -->"
NEWS_BEGIN = "<!-- LLM-NEWS:BEGIN  本章节由 crawler_llm_intel.py 自动生成，请勿手工修改 -->"
NEWS_END = "<!-- LLM-NEWS:END -->"

# 仓库主页：RSS 频道 <link> 指向它（订阅源本身没有对应的 HTML 页面）
REPO_URL = "https://github.com/rockbenben/free-llm-intel"

# 自建 RSS 订阅源（GitHub Pages 托管）
# 存在意义：llm-news-feeds.md 里相当一部分厂商官方**没有** RSS/Atom（只能靠页面
# 提取兜底）。本仓库既然已把这些页面归档成结构化文章，就顺手把它们变成真正可订阅
# 的源——否则「无官方源的厂商」永远只能靠人肉刷页面。
RSS_TITLE_MAX = 60      # 标题超过该长度则截断，完整文本移入 description
#: 合并流最多收录条数；0 = 不限制。策略：feed **保留全文 `<content:encoded>`，
#: 靠「条目数」而非「摘要化」控体积——订阅者要的是全文，砍摘要不如砍数量。
#: 上限由体积预算倒推：实测大陆到 GitHub Pages ~14 KB/s、阅读器 45s 超时 → 未压缩
#: 预算 ≈ 630 KB；全文条目实测均值 ~12 KB（中位 ~6 KB、最长单条 ~130 KB），
#: gzip 后约 1/3，配合 EdgeOne 大陆加速才放得开这条线。
#: 2026-10-12 实测：按日期取最近 100 条 ≈ 1.15 MB（gzip 前），仍低于
#: `RSS_SOFT_CAP`，但余量只剩 ~40%——再往上调要先看那条兜底会不会被触发
#: （触发即整源降级成摘要，用户明确要全文，不该走到那一步）。
#: 想临时拉更多：CLI `--rss-limit N`；完整归档始终在 `docs/articles/**`，
#: 浏览页 reader 也读全文。
#: 历史：200（2026-10-05 全文进 feed 后定）→ 40 → 30 → 50（2026-10-06，配合
#: EdgeOne/gzip 放宽）→ 100（2026-10-12，用户要求合并流放宽）。
RSS_MERGED_LIMIT = 100
#: 单厂商流最多收录条数；0 = 全量归档。够回看一个季度以上。
#: 实测最长的几家全文页（aliyun_qwen / huggingface / openrouter 这类）条目均值
#: ~20–27 KB，按该均值取到这个数约 1.0–1.4 MB，还在 `RSS_SOFT_CAP` 之下。
#: CLI 覆盖：`--rss-limit N` / `--rss-vendor-limit N`。
RSS_VENDOR_LIMIT = 50
#: 英文 feed 的 guid 后缀查询串，让中/英条目 guid 不同、阅读器不 dedup；
#: `<link>` 保持原 URL 干净。中文 feed guid 无后缀（向后兼容旧订阅者）。
RSS_EN_GUID_SUFFIX = "?li=1"
#: **兜底**体积上限（字节）：正常情况下上面的收录数已把 feed 压到几百 KB、全文照给，
#: 这条**不该被触发**。只有极端情况（某厂商正文特别长、30 条仍超 2 MB）才整源降级为
#: 「首段摘要 + 回源链接」，避免产出完全订不动的巨型 feed。2 MB 相对 630 KB 预算是
#: 「宁可偶尔降级也不让订阅彻底失败」的最后一道保险，非常规路径。
#: （曾用 500 KB 作常规降级线 → 合并流被摘要化，用户明确要全文，故改为「收数量 + 高兜底」。）
RSS_SOFT_CAP = 2_000_000
#: 降级后正文摘要长度（HTML 字符串截断，非严格段落边界）。
RSS_SUMMARY_CHARS = 500


def merged_scope_text(merged_limit: int) -> str:
    """合并流收录范围的文案。0 = 不限制。文案要跟着实际上限走，别写死。"""
    return "收录全部有日期的资讯" if not merged_limit else f"最近 {merged_limit} 条"


def vendor_scope_text(vendor_limit: int) -> str:
    """单厂商流收录范围的文案。0 = 全量归档。"""
    return "全量归档" if not vendor_limit else f"最近 {vendor_limit} 条"

BLOCK_TAGS = {
    "p", "div", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6",
    "br", "section", "article", "ul", "ol", "table", "header", "footer",
    "blockquote", "pre", "figure", "figcaption", "dt", "dd", "hr",
}
SKIP_TAGS = {"script", "style", "noscript", "svg", "iframe", "template"}
# 标题元素。卡片式列表页（通义更新日志、MiniMax 发布说明、x.ai/news 等）常把
# 整个卡片包进一个 <a>，锚文本因此是「标题 + 整段描述」拍平后的长串。
# 这些元素是拿回真正标题的结构线索 —— 比事后按标点猜可靠。
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------

@dataclass
class PageResult:
    """单个 URL 的抓取结果。"""
    url: str
    stype: str
    #: 给人看的地址：源是数据接口（如千问官方 JSON 接口）时，两处「订阅入口」
    #: （`llm-news-feeds.md` 与 `llm-news/<vendor>.md`）印这个，而不是印接口长串。
    #: 空则用 `url`。
    display_url: str = ""
    ok: bool = False
    status_code: int | None = None
    final_url: str = ""
    title: str = ""
    text: str = ""
    raw: str = ""  # 原始响应体（RSS/Atom 的 XML、JSON 数据接口保留原文供各自解析）
    feeds: list[str] = field(default_factory=list)
    links: list[tuple[str, str]] = field(default_factory=list)
    #: 与 `links` 逐项对齐：锚内标题元素（HEADING_TAGS）的文本，无则空串。
    #: 卡片式列表页里 `<a>` 会把标题和整段描述一起包住，拍平后粘成长串；
    #: 有了它才能取回真正的标题（见 extract_articles_from_page）。
    link_headings: list[str] = field(default_factory=list)
    error: str = ""
    sparse: bool = False  # 文本过少（可能是 JS 动态渲染 / 需登录）
    is_login: bool = False  # 页面重定向至登录认证页
    rendered_by: str = "requests"  # requests | browser
    discovered: bool = False  # 是否为脚本从首页自动发现的链接
    offer_discovered: bool = False  # scoped official index evidence, tracked on first sight
    offer_hold: bool = False  # incomplete or conflicting claim terms
    offer_windows: list = field(default_factory=list)  # explicit date-window states
    # 仅 requests 原文提取的文本，用于快照哈希：必须与 CI 的 --no-browser 运行
    # 结果一致，浏览器渲染出的额外内容（JS 页面/懒加载）不得进入快照，否则本地与
    # CI 哈希会来回打架、反复误触发 AI。为空表示该页在纯 requests 下不可快照。
    snapshot_text: str = ""
    snapshot_ok: bool = False  # requests 阶段即成功且非稀疏/登录：仅此类页面进入快照
    article_path_prefix: str = ""  # 显式 sitemap 源的文章路径边界


@dataclass
class Snippet:
    text: str
    url: str
    stype: str


@dataclass
class Article:
    """博客 / 更新动态中的一篇文章（RSS item 或页面文章链接提取）。"""
    title: str
    url: str
    date: str = ""        # 归一化为 YYYY-MM-DD；无法解析则为空
    source: str = ""      # 来源标签：RSS / 页面提取
    stype: str = ""
    zh_title: str = ""    # 归档沿用的中文标题；空则现场走 translate_to_zh
    link: str = ""        # **给人点的**链接；空则与 url 相同。见下面「身份与链接要分开」。
    # 本次运行已经决议好的显示标题（归档可见标题 / 索引 / RSS 共用同一份）。
    # 只活在内存里，不落盘；下一轮由归档行的可见标题重新决定（见 rebuild_intel_from_disk）。
    display_title: str = ""

    def __post_init__(self) -> None:
        # 统一在这里洗控制字符：RSS 原始 XML 与页面提取都可能带 \x00，
        # Article(...) 构造点多处，收口在数据类比逐处修补更可靠
        self.title = sanitize_text(self.title)
        self.url = sanitize_text(self.url)
        self.date = sanitize_text(self.date)
        self.source = sanitize_text(self.source)
        self.stype = sanitize_text(self.stype)
        self.zh_title = sanitize_text(self.zh_title)
        self.link = sanitize_text(self.link)
        self.display_title = sanitize_text(self.display_title)


#: 归档标题「已是中文」的判据：含任一 CJK 字符即算（与 translate_to_zh 的整句跳过阈值无关，
#: 这里只需区分「人工/AI 汉化过」与「还是英文原标题」）。
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")


def article_title_zh(art: "Article") -> str:
    """输出用标题：优先本次运行已决议的显示标题，其次归档中文译文，最后现场翻译。

    归档、索引、RSS、README 都从这里取标题；谁先算出显示标题谁回填
    Article.display_title，后来的消费者不再各自重翻一次——否则机翻的
    成败/时序差异会让归档与索引各拿一份不同的标题（实测 CI 因此红过）。
    """
    return art.display_title or art.zh_title or translate_to_zh(art.title)


#: 标题润色批量与单次巡检预算（预算只防一次性大批新收录，不针对日常增量）
TITLE_POLISH_BATCH = 40
TITLE_POLISH_RUN_BUDGET = 300

_POLISH_LINE_RE = re.compile(r"^\s*(\d+)\s*(?:[.、）)]|[：:])?\s*[ \t]*\s*(.+?)\s*$")

#: 提示词要求「原标题本身就是型号标识时原样返回该行」，这类回显是真结果，归档靠它记下
#: 「有意留英文」（见 `_parse_archive_text`）；长句回显则是没翻，不能当成润色成功。
POLISH_ECHO_MAX_WORDS = 4


def space_cjk_latin(text: str) -> str:
    """汉字与拉丁/数字之间补一个空格（中文排版惯例）。

    润色稿偶尔整段不漏空格（实测「GoDaddy如何将OpenAI Daybreak引入日常安全工作」、
    「用AI重构分子结构」），与语料里 agent 精译稿的排版不一致；在解析处统一收口，
    CI 与本地 --repolish-titles 两条路都过这里。
    """
    text = re.sub(r"(?<=[\u4e00-\u9fff])(?=[A-Za-z0-9])", " ", text)
    return re.sub(r"(?<=[A-Za-z0-9])(?=[\u4e00-\u9fff])", " ", text)


def parse_polish_response(text: str, expected: list[str]) -> dict[str, str]:
    """解析「编号<TAB>中文标题」输出为 {英文原标题: 中文标题}。

    宽容排版（编号后可用制表/点/冒号），但内容从严：同一编号取第一个匹配、越界丢弃、
    没有汉字的丢弃（= 没翻出来，回落机翻；提示词要求原样返回的短标签回显除外），
    过长疑似续写解释的丢弃。
    """
    mapping: dict[str, str] = {}
    for line in text.splitlines():
        m = _POLISH_LINE_RE.match(line)
        if not m or len(m.group(1)) > 6:
            continue
        idx = int(m.group(1))
        if not 1 <= idx <= len(expected):
            continue
        orig = expected[idx - 1]
        if orig in mapping:
            continue
        zh = m.group(2).strip().strip("\"'“”「」")
        if not zh or len(zh) > max(120, len(orig) * 2):
            continue
        if not _CJK_CHAR_RE.search(zh):
            # 没有汉字 = 没翻出来。旧判据只在「与原文不同」时才拦，于是懒回显（模型把原文
            # 抄回来）被当成润色成功，把英文标题冻结成「已汉化」，此后永不再翻。
            # 只留「原样回传的短标签」这一种（型号 / 产品名，归档据此标成有意留英文），
            # 其余丢弃，交给调用方回落机翻或下一轮重试。
            if zh != orig.strip() or len(orig.split()) > POLISH_ECHO_MAX_WORDS:
                continue
        mapping[orig] = zh
    return mapping


def make_llm_title_polisher(budget: int = TITLE_POLISH_RUN_BUDGET,
                            batch: int = TITLE_POLISH_BATCH):
    """返回 brand/titles -> {英文: 中文} 的润色回调（LLM 通道与 --ai-review 同源）。

    只应当次运行的**新增**机翻标题；结果写进 Article.zh_title 后随归档冻结，
    一篇只花一次调用。失败不抛异常（调用方回落 Google 机翻）。
    """
    import ai_review
    remaining = budget

    def polish(brand: str, titles: list[str]) -> dict[str, str]:
        nonlocal remaining
        out: dict[str, str] = {}
        for i in range(0, len(titles), batch):
            if remaining <= 0:
                break
            chunk = titles[i:i + min(batch, remaining)]
            remaining -= len(chunk)
            lines = "\n".join(f"{n}\t{t}" for n, t in enumerate(chunk, 1))
            system = (
                "你是科技资讯标题译者。输入每行是「编号<TAB>英文原标题」，请逐行译成中文标题。\n"
                "要求：品牌 / 模型 / 术语保留原文（如 Claude、GPT-6、LoRA、MCP）；忠实原意，"
                "不加原文没有的营销词与感叹号；原标题本身就是型号标识时原样返回该行。\n"
                "输出格式：一行一条「编号<TAB>中文标题」，不要解释、不要引号、不要 Markdown。")
            try:
                reply = ai_review.call_llm_text(lines, system=system, max_tokens=ai_review.MAX_TOKENS,
                                                model=os.environ.get("AI_REVIEW_MODEL", ""))
                out.update(parse_polish_response(reply, chunk))
            except ai_review.AiReviewAbort as exc:
                remaining = 0
                print(f"      [ai-titles] {brand}：{exc}；本轮剩余标题回落机翻。", file=sys.stderr)
                break
            except Exception as exc:
                print(f"      [ai-titles] {brand}：润色失败，回落机翻"
                      f"（{type(exc).__name__}: {exc}）", file=sys.stderr)
        return out

    return polish


#: 正文翻译的 system 提示：口径与标题润色一致（术语/型号保留原文、忠实不加词），
#: 但输出是整篇 markdown，须保住结构与代码块，且绝不补原文没有的内容。
BODY_TRANSLATE_SYSTEM = (
    "你是科技资讯正文译者，把英文技术文章译成简体中文，输出只放译文本身。\n"
    "规则：\n"
    "1. 严格保持 Markdown 结构不变——标题层级、列表、表格、引用、链接 [文字](url)、"
    "行内代码与 ``` 代码块都原样保留；代码块内的代码、URL、参数一律不译不改。\n"
    "2. 品牌 / 模型 / 产品 / 术语保留原文（如 Claude、GPT-6、LoRA、MCP、token、"
    "API、endpoint），不强行音译；首次出现的专有名词可在括号内附中文说明。\n"
    "3. 忠实原意，逐段对应：不增译原文没有的营销词、感叹号、总结或免责声明，"
    "也不漏译段落。原文与译文的空行分段、段落顺序、列表项和表格行必须一一对应。语气与原文一致。\n"
    "4. 数字、单位、日期、价格原样保留。\n"
    "输出：仅中文 Markdown 正文，不要任何前后缀说明、不要「译文：」标签、不要外层代码栅栏。")


def translate_luna_body(title: str, en_body: str) -> str:
    """Translate the entire official article in one request; never accept a partial reply."""
    import ai_review

    user = f"原文标题：{title}\n\n请将以下英文 Markdown 正文译成中文：\n\n{en_body}"
    # Reserve output according to source size instead of always reserving the
    # maximum (which can waste rate-limit capacity on short articles). This is
    # a budget estimate, not a source limit. Only an explicit length response
    # permits a second attempt, with the same full document and model maximum.
    output = min(ai_review.LUNA_MAX_OUTPUT_TOKENS,
                 max(ai_review.BODY_MAX_TOKENS, len(en_body.encode("utf-8"))))
    def translate(max_tokens):
        timeout = max(180.0, min(900.0, max_tokens / 50))
        return ai_review.call_luna(user, system=BODY_TRANSLATE_SYSTEM,
                                   max_tokens=max_tokens, timeout=timeout)
    try:
        return translate(output)
    except ai_review.AiReviewOutputLimit:
        if output == ai_review.LUNA_MAX_OUTPUT_TOKENS:
            raise
        return translate(ai_review.LUNA_MAX_OUTPUT_TOKENS)


@dataclass
class VendorIntel:
    vendor_id: str
    brand: str
    homepage: str
    products: list[str]
    intel_pages: list[PageResult] = field(default_factory=list)   # 情报页 + 条件页
    news_pages: list[PageResult] = field(default_factory=list)    # 博客 / 动态页
    skipped_sources: list[dict] = field(default_factory=list)     # product 等未抓入口
    evidence: dict[str, list[Snippet]] = field(default_factory=dict)
    news_articles: list[Article] = field(default_factory=list)    # 主文档：最新 5 篇
    all_news_articles: list[Article] = field(default_factory=list)  # 子文档：全量文章归档


# ---------------------------------------------------------------------------
# HTML 解析（标准库，无 bs4 依赖）
# ---------------------------------------------------------------------------

class PageParser(HTMLParser):
    """从 HTML 中提取：可见文本（按块级标签换行）、title、RSS/Atom 订阅源链接。"""

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        base = urlparse(base_url)
        self._jina_news_cards = base.hostname == "jina.ai" and base.path.rstrip("/") == "/news"
        self._cohere_blog_cards = base.hostname == "cohere.com" and base.path.rstrip("/") == "/blog"
        self._xai_news_cards = base.hostname in {"spacexsi.com", "grok.com"} and base.path.rstrip("/") == "/news"
        # Exact publisher markup: Mancer's data-tls=1 cells are observed speed
        # readings, unlike data-tls=0 context or unmarked price cells.
        self._mancer_model_table = base.hostname == "mancer.tech" and base.path.rstrip("/") == "/models"
        self._claude_pricing = base.hostname == "claude.com" and base.path.rstrip("/") == "/pricing"
        self._volatile_tag = ""
        self._volatile_depth = 0
        self._a_xai_track = ""
        self._a_xai_title_span_depth = 0
        self._a_card_title_p_depth = 0
        self._a_declared_title = ""
        self._a_card_title_div_depth = 0
        self._chunks: list[str] = []
        self._skip_depth = 0
        self._in_title = False
        self._title_parts: list[str] = []
        self.feeds: list[str] = []
        self.links: list[tuple[str, str]] = []  # (绝对URL, 锚文本)
        # 与 links **逐项对齐**：锚内标题元素（HEADING_TAGS）的文本，无则空串。
        self.link_headings: list[str] = []
        self._a_heading: list[str] = []
        self._a_heading_depth: int = 0
        self.title = ""
        self._a_href: str | None = None
        self._a_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        tag = tag.lower()
        if self._volatile_tag:
            if tag == self._volatile_tag:
                self._volatile_depth += 1
            return
        attr = {k.lower(): (v or "") for k, v in attrs}
        classes = set(attr.get("class", "").split())
        speed = self._mancer_model_table and (
            (tag in {"x-intag", "x-outtag"} and attr.get("data-tls") == "1")
            or (tag == "x-val" and bool(classes & {"m-input_tps", "m-output_tps"})))
        navbar = self._claude_pricing and tag == "header" and any(
            cls.startswith("NavBar-module-") and cls.endswith("__header") for cls in classes)
        if speed or navbar:
            self._volatile_tag, self._volatile_depth = tag, 1
            self._chunks.append("\n")
            return
        if tag in SKIP_TAGS:
            self._skip_depth += 1
            return
        if tag == "title":
            self._in_title = True
        if tag in BLOCK_TAGS:
            self._chunks.append("\n")
        if tag == "a":
            href = attr.get("href", "")
            self._a_href = urljoin(self.base_url, href) if href else None
            self._a_text = []
            self._a_heading = []
            self._a_heading_depth = 0
            self._a_card_title_div_depth = 0
            self._a_card_title_p_depth = 0
            self._a_declared_title = ""
            self._a_xai_title_span_depth = 0
            self._a_xai_track = attr.get("data-track", "") if self._xai_news_cards else ""
            if self._cohere_blog_cards and self._a_href:
                label = attr.get("aria-label", "")
                classes = set(attr.get("class", "").split())
                if "group/article-card" in classes and label.startswith("Read full article: "):
                    self._a_declared_title = label.removeprefix("Read full article: ").strip()
        if tag == "link":
            rel = attr.get("rel", "").lower()
            ltype = attr.get("type", "").lower()
            href = attr.get("href", "")
            if href and "alternate" in rel and ("rss" in ltype or "atom" in ltype or "xml" in ltype):
                feed = urljoin(self.base_url, href)
                # sitemap.xml 不是订阅源，不能当作 RSS/Atom（否则会被写进 OPML）
                if "sitemap" not in feed.lower() and feed not in self.feeds:
                    self.feeds.append(feed)
        if tag == "a" and self._a_href:
            # 仅匹配路径段明确为 rss/atom/feed 的链接，避免 anatomy 等词误报
            feed_pat = re.compile(
                r"((^|[/=.])(rss|atom|feeds?)([/?#]|$))|(\.(rss|xml)([?#]|$))", re.I)
            if (feed_pat.search(self._a_href)
                    and "sitemap" not in self._a_href.lower()
                    and not self._a_href.endswith(
                        (".png", ".jpg", ".jpeg", ".gif", ".css", ".js", ".html"))):
                if self._a_href not in self.feeds:
                    self.feeds.append(self._a_href)
        # 锚内的标题元素：记住进入深度，退出时取文本（见 link_headings）
        if tag in HEADING_TAGS and self._a_href is not None:
            self._a_heading_depth += 1
        # Jina cards expose their heading as a Quasar label, and the next
        # label is the standfirst. Don't flatten them into one archive title.
        if self._jina_news_cards and tag == "div" and self._a_href is not None:
            classes = set(attr.get("class", "").split())
            if self._a_card_title_div_depth or (
                {"q-item__label", "text-h5"} <= classes
                and "q-item__label--caption" not in classes
            ):
                self._a_card_title_div_depth += 1
        if self._cohere_blog_cards and tag == "p" and self._a_href is not None:
            classes = set(attr.get("class", "").split())
            if {"text-balance", "font-body"} <= classes and any(c.startswith("text-web3-") for c in classes):
                self._a_card_title_p_depth += 1
        # SpaceXSI migrated xAI news to cards combining a kicker, time and title.
        # Use the actual title span, never flatten the CTA/date into the title.
        if self._a_xai_track and tag == "span" and self._a_href is not None:
            classes = set(attr.get("class", "").split())
            if (self._a_xai_title_span_depth
                    or (self._a_xai_track.startswith("news.timeline.") and any(c.endswith("_model") for c in classes))
                    or (self._a_xai_track == "news.previous" and {"text-pretty", "row-start-2"} <= classes)
                    or (self._a_xai_track.startswith("news.list.") and {"text-primary", "font-medium", "text-pretty"} <= classes)
                    or (self._a_xai_track in {"news.featured", "news.next"} and "sr-only" in classes)):
                self._a_xai_title_span_depth += 1

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        if self._volatile_tag:
            if tag == self._volatile_tag:
                self._volatile_depth -= 1
                if not self._volatile_depth:
                    self._volatile_tag = ""
                    self._chunks.append("\n")
            return
        if tag in SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if tag == "title":
            self._in_title = False
        if tag in HEADING_TAGS and self._a_heading_depth > 0:
            self._a_heading_depth -= 1
        if tag == "div" and self._a_card_title_div_depth:
            self._a_card_title_div_depth -= 1
        if tag == "p" and self._a_card_title_p_depth:
            self._a_card_title_p_depth -= 1
        if tag == "span" and self._a_xai_title_span_depth:
            self._a_xai_title_span_depth -= 1
        if tag == "a" and self._a_href is not None:
            text = re.sub(r"\s+", " ", "".join(self._a_text)).strip()
            heading = re.sub(r"\s+", " ", "".join(self._a_heading)).strip() or self._a_declared_title
            if self._a_xai_track in {"news.featured", "news.next"}:
                heading = heading.removeprefix(":").strip()
            self.links.append((self._a_href, text))
            self.link_headings.append(heading)
            self._a_href = None
            self._a_text = []
            self._a_heading = []
            self._a_heading_depth = 0
            self._a_card_title_div_depth = 0
            self._a_card_title_p_depth = 0
            self._a_declared_title = ""
            self._a_xai_track = ""
            self._a_xai_title_span_depth = 0
        if tag in BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data: str):
        if self._skip_depth or self._volatile_tag:
            return
        if self._in_title:
            self._title_parts.append(data)
        if self._a_href is not None:
            self._a_text.append(data)
            if (self._a_heading_depth or self._a_card_title_div_depth
                    or self._a_card_title_p_depth or self._a_xai_title_span_depth):
                self._a_heading.append(data)
        self._chunks.append(data)

    def get_text(self) -> str:
        text = "".join(self._chunks)
        text = html_mod.unescape(text)
        lines = []
        for line in text.split("\n"):
            line = re.sub(r"[ \t\r\f\v]+", " ", line).strip()
            if line:
                lines.append(line)
        return sanitize_text("\n".join(lines))

    def get_title(self) -> str:
        return sanitize_text(re.sub(r"\s+", " ", "".join(self._title_parts)).strip())


def parse_html(raw_html: str, base_url: str
               ) -> tuple[str, str, list[str], list[tuple[str, str]], list[str]]:
    """返回 (纯文本, 页面标题, RSS/Atom 链接列表, [(链接URL, 锚文本)], 锚内标题列表)。

    最后一个列表与链接列表**逐项对齐**（无标题元素处为空串），供
    `extract_articles_from_page` 取回卡片式列表页里被 `<a>` 包住的真标题。
    """
    parser = PageParser(base_url)
    try:
        parser.feed(raw_html)
        parser.close()
    except Exception as exc:  # 解析器容错：残缺 HTML 不应导致整体失败
        print(f"  [warn] HTML 解析异常 {base_url}: {type(exc).__name__}: {exc}",
              file=sys.stderr)
    return (parser.get_text(), parser.get_title(), parser.feeds,
            parser.links, parser.link_headings)


# ---------------------------------------------------------------------------
# YAML 解析与分组
# ---------------------------------------------------------------------------

def parse_yaml(path: Path) -> tuple[list[dict], list[dict]]:
    """使用 yaml.safe_load 解析 llm-intel.yaml，返回 (vendors, sources)。"""
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path} 顶层结构不是 mapping")
    vendors = data.get("vendors") or []
    sources = data.get("sources") or []
    if not isinstance(vendors, list) or not isinstance(sources, list):
        raise ValueError(f"{path} 中 vendors / sources 应为列表")
    return vendors, sources


def group_sources_by_vendor(sources: list[dict]) -> dict[str, list[dict]]:
    """按 vendor_id 分组 sources，保持 YAML 中的出现顺序。"""
    grouped: OrderedDict[str, list[dict]] = OrderedDict()
    for item in sources:
        vid = (item or {}).get("vendor_id")
        if not vid:
            continue
        grouped.setdefault(vid, []).append(item)
    return grouped


# ---------------------------------------------------------------------------
# 网络抓取
# ---------------------------------------------------------------------------

#: 动态源的**声明语言**（`llm-intel.yaml` 的 `lang` 字段）决定两件事：
#: 抓取时发哪种 `Accept-Language`、以及这一条能不能进英文镜像 feed。
#: 为什么不让代码「后期判断」：`en_status=="ok"` 量的是「我们有没有留住英文正文」，
#: 而标题里有没有拉丁字母量的是文章标题的形状 —— 两者都不是源的语言。实测正是这两条
#: 造出了僵尸英文镜像（dataeye / sensetime 这种中文站，只因标题含 `GLM`/`SenseNova`
#: 就被当成有英文可镜像），也让 openai 同一条身份 URL 有时存英文、有时存中文。
_LANG_HEADERS = {
    "en": "en-US,en;q=0.9",
    "zh": "zh-CN,zh;q=0.9,en;q=0.8",
}

#: 与上面一一对应的**浏览器上下文 locale**（navigator.language / 站点语言分支）。
#: 只设 Accept-Language 不够：实测 openai 仍会按上下文 locale 302 到 /zh-Hans-CN/，
#: cerebras 的 CMS 在 zh-CN 上下文下直接 500、渲染出 cookie 弹层。
_LANG_LOCALES = {
    "en": "en-US",
    "zh": "zh-CN",
}


def news_source_langs(sources: list[dict]) -> dict[str, str]:
    """`{host+首要路径段: lang}` —— 只收 NEWS_TYPES 且声明了 `lang` 的动态源。

    键取「host + 第一段路径」，够区分同站的中英文 locale 根
    （`openai.com/zh-Hans-CN` vs `openai.com/news`），又不苛求条目路径与源路径一致
    （openai 的文章在 `/index/<slug>`，源在 `/news/`，靠 host 匹配即可）。
    """
    out: dict[str, str] = {}
    for s in sources or []:
        if (s.get("type") or "") not in NEWS_TYPES:
            continue
        lang = (s.get("lang") or "").strip().lower()
        u = (s.get("url") or "").strip()
        if not lang or not u:
            continue
        # `page` 是同一个源的**人类可读地址**（数据接口源必填）。条目正链挂在
        # page 那个 host/路径下（混元：接口在 api.hunyuan.tencent.com，文章在
        # hunyuan.tencent.com/research/<slug>），只登记接口 URL 的话正文抓取与
        # 浏览器兜底都查不到这条源的语言，中文站会被渲染成英文版。
        for candidate in (u, (s.get("page") or "").strip()):
            key = _lang_match_key(candidate)
            if key:
                out[key] = lang
        # Historical official URLs can have a different host without adding a
        # second crawler source. Keep the complete path to avoid teaching the
        # resolver that every repository on a shared host has this language.
        for alias in s.get("archive_lang_urls") or []:
            parsed = urlparse(alias)
            path = parsed.path.rstrip("/")
            host = _lang_match_key(alias).split("/", 1)[0]
            if parsed.scheme in {"http", "https"} and host and path:
                # A single-segment archive prefix still must not enter host fallback.
                # Mark it with a trailing slash to keep it separate from live-source keys.
                key = host + path
                out[key if key.count("/") >= 2 else key + "/"] = lang
    return out


def _lang_match_key(url: str) -> str:
    """源/条目 URL 的语言匹配键：小写 host + 第一段路径。"""
    try:
        parts = urlparse(url)
    except ValueError:
        return ""
    host = (parts.netloc or "").lower().replace("www.", "")
    if not host:
        return ""
    seg = [p for p in (parts.path or "").split("/") if p]
    return f"{host}/{seg[0].lower()}" if seg else host


def declared_source_lang(url: str, langs: dict[str, str]) -> str:
    """这一条属于哪个源、那个源声明什么语言。命中不了返回空串。"""
    parsed = urlparse(url)
    host = _lang_match_key(url).split("/", 1)[0]
    exact = host + parsed.path.rstrip("/")
    for key in sorted((k for k in langs if k.count("/") >= 2), key=len, reverse=True):
        prefix = key.rstrip("/")
        if exact == prefix or exact.startswith(prefix + "/"):
            return langs[key]
    # Narrow archive prefixes are not evidence for the rest of a shared host.
    return _declared_by_host(url, {k: v for k, v in langs.items() if k.count("/") <= 1})


def _declared_by_host(url: str, table: dict[str, str]) -> str:
    """按「host+首段 → 退到 host 级」查源声明值；host 上声明不一致就返回空串（不猜）。

    先按 host+首段精确匹配（区分 locale 根），退到 host 级；host 级只有当该 host 上
    所有已声明同一种值时才敢用。
    """
    if not url or not table:
        return ""
    key = _lang_match_key(url)
    if key in table:
        return table[key]
    host = key.split("/", 1)[0]
    on_host = {v for k, v in table.items() if k.split("/", 1)[0] == host}
    return on_host.pop() if len(on_host) == 1 else ""


def news_source_locale_cookies(sources: list[dict]) -> dict[str, str]:
    """`{host+首要路径段: locale cookie}` —— 只收 NEWS_TYPES 且声明了 `locale_cookie` 的动态源。

    为什么需要它：有些站选语言看的是**会话 cookie**，既不是 URL 也不是 `Accept-Language`。
    siliconflow 文档站（fumadocs）实测：不带 cookie 时按访客出语言（本机中文、CI 海外英文），
    而 `Cookie: FD_LOCALE=cn` 压得过 `Accept-Language: en-US`。后果不是「今天读到哪种语言」
    这么简单 —— 它的**锚点 slug 也随语言变**（同一条公告两种 URL），于是同一页变更日志
    在语料与归档里长成两份（实测 51 条公告攒出 101 行归档），中文那份隔天被英文快照覆盖，
    本地精译白做一遍。源里声明 cookie 是把语言钉死的唯一手段。
    """
    out: dict[str, str] = {}
    for s in sources or []:
        if (s.get("type") or "") not in NEWS_TYPES:
            continue
        cookie = (s.get("locale_cookie") or "").strip()
        u = (s.get("url") or "").strip()
        if not cookie or not u:
            continue
        key = _lang_match_key(u)
        if key:
            out[key] = cookie
    return out


def declared_source_cookie(url: str, cookies: dict[str, str] | None = None) -> str:
    """这一条 URL 该带哪个 locale cookie（源声明，命中不了返回空串）。"""
    table = news_locale_cookie_table() if cookies is None else cookies
    return _declared_by_host(url, table)


def news_source_accept_languages(sources: list[dict]) -> dict[str, str]:
    """`{host+首要路径段: Accept-Language 覆盖值}` —— 只收声明了 `accept_language` 的动态源。

    为什么需要它：腾讯混元官网**只认 `Accept-Language: zh` 这一个值** —— 列表接口与正文页
    同一套判定，换 `zh-CN`、`zh_CN`、`zh-Hans` 或带 q 值的 `zh-CN,zh;q=0.9` 一律回英文版
    （实测正文页 HTML 里连标题都变成 `Introducing Hy4 flash`）。而 `_LANG_HEADERS["zh"]`
    是带 q 值的通用串，不能为一个站点改全局值（openai 靠它做 locale 302）。所以语言头
    跟 `locale_cookie` 一样按源声明、按 host 反查：**正文抓取的两条通路（requests / 浏览器）
    都要带上**，否则同一篇文正会列表拿到中文、正文落到英文。
    """
    out: dict[str, str] = {}
    for s in sources or []:
        if (s.get("type") or "") not in NEWS_TYPES:
            continue
        value = (s.get("accept_language") or "").strip()
        u = (s.get("url") or "").strip()
        if not value or not u:
            continue
        for candidate in (u, (s.get("page") or "").strip()):
            key = _lang_match_key(candidate)
            if key:
                out[key] = value
    return out


def declared_source_accept_language(url: str, table: dict[str, str] | None = None) -> str:
    """这一条 URL 该带哪个 Accept-Language 覆盖值（源声明，命中不了返回空串）。"""
    table = news_accept_language_table() if table is None else table
    return _declared_by_host(url, table)


def build_session() -> requests.Session:
    """巡检用的会话：**只**声明最基本的浏览器身份。

    ⚠ 这里刻意**不发** `Sec-Fetch-Dest/Mode/Site/User` 与 `Upgrade-Insecure-Requests`。
    那四个头是在声称「这是用户点开的一次顶层导航」，而我们只是裸 GET：缺了 cookies、
    Referer、TLS 指纹这些配套证据，越声称越像伪造。实测（2026-11-21）openai.com 对带
    这套头的请求一律回 403（10KB 拦截页），把 `Sec-Fetch-*` 去掉就是 200 / 300KB 正常
    页面 —— 同一台机器、同一秒、唯一变量是这 4 个字符串。代价是整个 openai 渠道：
    31 条被误判成 `unreachable`（当初就是这样「核实」的），另有 3 条 fetch_failed。
    逐厂商抽样（34 家各取一条已抓到的正文）对比两种头：33 家完全一致，只有 openai 反转，
    所以改成**不发**而不是按站点豁免。
    """
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    })
    return session


class BrowserSession:
    """
    可选的 Playwright 真实浏览器后端：当 requests 被反爬拦截（403 等）或抓到
    JS 空壳页面时，用系统 Edge/Chrome（无头）重新渲染并取最终 HTML。
    整个巡检复用一个浏览器实例；未安装 playwright 时安全降级。
    """

    def __init__(self, enabled: bool = True, settle_ms: int = 3000,
                 goto_timeout_ms: int = 45000, locale: str = "zh-CN"):
        self.enabled = enabled and HAS_PLAYWRIGHT
        self.settle_ms = settle_ms
        self.goto_timeout_ms = goto_timeout_ms
        # 上下文 locale 不是装饰：站点按它挑语言版本（openai 会 302 到
        # /zh-Hans-CN/），CMS 的渲染分支也跟着变。英文源拿 zh-CN 上下文时，
        # 实测 cerebras 直接回 500、抽出的是 cookie 同意弹层 —— 抓回一份「ok
        # 但正文是弹层」的垃圾比 fetch_failed 更坏（它骗过了只查长度的闸门）。
        self.locale = locale
        self._pw = None
        self._browser = None
        self._page = None
        self._tried_launch = False

    def __enter__(self) -> "BrowserSession":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _ensure(self) -> bool:
        if not self.enabled or self._page is not None:
            return self._page is not None
        if self._tried_launch:
            return False
        self._tried_launch = True
        try:
            self._pw = sync_playwright().start()
            launch_attempts = [
                ("系统 Edge", {"channel": "msedge"}),
                ("系统 Chrome", {"channel": "chrome"}),
                ("Playwright 内置 Chromium", {}),
            ]
            browser_kind = ""
            for label, kwargs in launch_attempts:
                try:
                    self._browser = self._pw.chromium.launch(
                        headless=True, **kwargs)
                    browser_kind = label
                    break
                except Exception:
                    self._browser = None
                    continue
            if self._browser is None:
                self.enabled = False
                print("  [warn] 浏览器后端启动失败（未找到 Edge/Chrome/Chromium），"
                      "JS 页面将仅标注；可执行 `playwright install chromium`",
                      file=sys.stderr)
                return False
            ctx = self._browser.new_context(
                user_agent=USER_AGENT, locale=self.locale,
                ignore_https_errors=True,
                viewport={"width": 1440, "height": 900},
            )
            self._page = ctx.new_page()
            print(f"  [browser] 已启动真实浏览器后端（{browser_kind}，无头）")
            return True
        except Exception as exc:
            self.enabled = False
            print(f"  [warn] 浏览器后端不可用: {type(exc).__name__}: {str(exc)[:120]}",
                  file=sys.stderr)
            return False

    def _new_page(self):
        ctx = self._browser.new_context(
            user_agent=USER_AGENT, locale=self.locale,
            ignore_https_errors=True,
            viewport={"width": 1440, "height": 900},
        )
        page = ctx.new_page()
        # 关闭旧页面，避免长时间运行后标签页堆积
        try:
            if self._page is not None:
                old_ctx = self._page.context
                self._page.close()
                old_ctx.close()
        except Exception:
            pass
        self._page = page
        return page

    def _render_once(self, url: str) -> tuple[str, str, int | None] | None:
        page = self._page or self._new_page()
        resp = page.goto(url, timeout=self.goto_timeout_ms,
                         wait_until="domcontentloaded")
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        page.wait_for_timeout(self.settle_ms)
        # 滚动以触发懒加载内容
        for y in (600, 1500, 3000):
            try:
                page.mouse.wheel(0, y)
                page.wait_for_timeout(250)
            except Exception:
                pass
        return page.content(), page.url, (resp.status if resp else None)

    def render(self, url: str, lang: str = "",
               locale_cookie: str = "",
               accept_language: str = "") -> tuple[str, str, int | None] | None:
        """返回 (最终HTML, 最终URL, HTTP状态码)；失败时重建页面重试一次，再失败返回 None。

        `lang` 是这条**源声明的语言**：浏览器上下文建好就不能改 locale，但它谈判
        语言实际看的是 `Accept-Language`，所以这里逐页覆盖请求头，跟 requests 通路
        用同一张 `_LANG_HEADERS` 表 —— 两条路子的语言必须一致，否则同一篇文章
        走 requests 拿到中文、走浏览器兜底拿到英文。

        `locale_cookie` 是源声明的**语言 cookie**（只看 cookie 的站，见
        `news_source_locale_cookies`）：浏览器通路要把它写进上下文，光发头没用 ——
        浏览器自己维护 cookie jar，会覆盖手写的 Cookie 头。
        `accept_language` 是源声明的**语言头覆盖值**（只看完整头、`zh-CN` 就当英文的站，
        见 `news_source_accept_languages`）：给了就压过 `_LANG_HEADERS` 那一份。
        """
        if not self._ensure():
            return None
        # 声明语言决定的不只是请求头，还有**上下文 locale**：站点按后者挑语言版本，
        # 且 CMS 的渲染分支跟着变。换了语言就换一个干净上下文（同一浏览器实例复用）。
        want_locale = _LANG_LOCALES.get(lang)
        if want_locale and want_locale != self.locale:
            self.locale = want_locale
            try:
                self._new_page()
            except Exception:
                pass
        want = accept_language or _LANG_HEADERS.get(lang)
        if want and self._page is not None:
            try:
                self._page.set_extra_http_headers({"Accept-Language": want})
            except Exception:
                pass    # 覆盖失败就用上下文默认头，不该让整页渲染因此放弃
        if locale_cookie and self._page is not None:
            pairs = [{"name": kv.split("=", 1)[0].strip(),
                      "value": kv.split("=", 1)[1].strip(), "url": url}
                     for kv in locale_cookie.split(";") if "=" in kv]
            try:
                self._page.context.add_cookies(pairs)
            except Exception:
                pass    # 同上：加不上就退回上下文现状，不因此放弃整页渲染
        for attempt in range(2):
            try:
                return self._render_once(url)
            except Exception as exc:
                if attempt == 0:
                    try:
                        self._new_page()  # 重建干净页面后重试
                    except Exception:
                        pass
                else:
                    print(f"  [warn] 浏览器渲染失败 {url}: {type(exc).__name__}: "
                          f"{str(exc)[:100]}", file=sys.stderr)
        return None

    def close(self) -> None:
        for obj, closer in ((self._browser, "close"),
                           (self._pw, "stop")):
            try:
                if obj is not None:
                    getattr(obj, closer)()
            except Exception:
                pass
        self._browser = None
        self._pw = None
        self._page = None


#: JSON 数据接口作为动态源时保留的响应体上限（千问官方接口实测 4.9MB，且无法瘦身：
#: content=false / fields= / page&size 六种参数全部无效）。只在 stype 属 NEWS_TYPES 时
#: 保留全文，情报页仍按 20000 字符截断，免得把兆级正文常驻内存。
JSON_NEWS_BODY_LIMIT = 8_000_000

#: 正文抓取保留的 HTML 上限。巡检路径 2MB 够用，但正文抓取要交给 readability
#: 抽正文：实测 cerebras 博客渲染后 4.2MB，截到 2MB 时正文正好被切掉、只剩开头
#: 的 cookie 同意弹层 —— 抽出来「有正文」（1623 字）所以闸门全绿，落盘却是弹层。
BODY_RAW_LIMIT = 12_000_000


def request_headers(url: str, *, lang: str = "", locale_cookie: str = "",
                    accept_language: str = "", accept: str = "") -> dict[str, str] | None:
    """这一条请求要带的**非默认**头；空字典返回 None（requests 用会话默认值）。

    优先级从低到高：`lang`（源声明语言）→ `locale_cookie`（只看 cookie 的站）
    → `accept_language`（源级覆盖）→ `HOST_USER_AGENT_OVERRIDES`（主机级 UA）。
    最后一项压过会话默认值，见那里的注释。
    """
    headers: dict[str, str] = {}
    if lang in _LANG_HEADERS:
        headers["Accept-Language"] = _LANG_HEADERS[lang]
    if locale_cookie:
        headers["Cookie"] = locale_cookie
    # 源级覆盖排在语言头之后：覆盖面只到这一条源，别的源照旧按 `lang` 发
    if accept_language:
        headers["Accept-Language"] = accept_language
    if accept:
        headers["Accept"] = accept
    host_ua = HOST_USER_AGENT_OVERRIDES.get(urlparse(url).hostname or "")
    if host_ua:
        headers["User-Agent"] = host_ua
    return headers or None


def _fetch_with_requests(session: requests.Session, url: str, stype: str,
                         timeout: tuple[float, float], retries: int,
                         lang: str = "", locale_cookie: str = "",
                         raw_limit: int = 2_000_000,
                         post: dict | None = None,
                         accept_language: str = "", accept: str = "") -> PageResult:
    """用 requests 抓取，任何异常都封装进 PageResult，不向上抛出。

    `lang` 是这条**源自己声明的语言**：给定就按它发 `Accept-Language`，
    不给则用 session 默认头。语言写进身份的方式只有一种——由源决定，
    不让站点拿我们的请求头猜。
    `locale_cookie` 是源声明的**语言 cookie**（只看 cookie 的站，见
    `news_source_locale_cookies`），与 `lang` 一起发：谁说了算由站点定，我们两边都给。
    `post` 非空时改发 POST JSON：腾讯混元的官方动态接口只收 POST（GET 返回 405），
    且**只认** `Accept-Language: zh` 这一个值（`zh-CN` / `zh_CN` / `zh-Hans` 一律回
    英文那 12 条），所以源还要用 `accept_language` 覆盖语言头 —— `lang` 那张表是
    「声明语言」（正文抓取、英文镜像判据用它），不能为了一个站点改全局值。
    """
    result = PageResult(url=url, stype=stype, final_url=url)
    headers = request_headers(url, lang=lang, locale_cookie=locale_cookie,
                              accept_language=accept_language, accept=accept)
    last_err = ""
    for attempt in range(retries + 1):
        try:
            if post is not None:
                resp = session.post(url, json=post, timeout=timeout,
                                    allow_redirects=True, headers=headers)
            else:
                resp = session.get(url, timeout=timeout, allow_redirects=True,
                                   headers=headers)
            result.status_code = resp.status_code
            result.final_url = resp.url
            if resp.status_code >= 400:
                last_err = f"HTTP {resp.status_code}"
                # 4xx 客户端错误里只有「可能重试就成功」的少数几个值得再试：
                # 404/405/403 这类是源站的明确答复，重试只是白等 1 秒、多打一次
                # 人家的服务器（72 家 × 多源，浪费会放大）。5xx 是服务端临时故障，照旧重试。
                retryable = (resp.status_code >= 500
                             or resp.status_code in (408, 425, 429))
                if retryable and attempt < retries:
                    time.sleep(1.0)
                    continue
                result.error = last_err
                return result
            # 中文站点编码兜底：requests 猜测失败时改用 apparent_encoding
            if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "ascii"):
                resp.encoding = resp.apparent_encoding or resp.encoding
            ctype = resp.headers.get("Content-Type", "").lower()
            if stype in {"feed", "article_sitemap"}:
                # RSS/Atom 与显式文章 sitemap 源：保留原始 XML 正文（feed 解析器直接消费），
                # 不做 HTML 文本提取（标签会被剥掉导致 item 信息丢失）
                result.raw = resp.text[:2_000_000]
                result.ok = True
                result.sparse = len(result.raw) < 200
                return result
            if ((stype in {"offer_index", "offer_guide"} and "html" not in ctype)
                    or (ctype.startswith("text/markdown") and stype in INTEL_TYPES | CONDITION_TYPES)):
                result.raw = resp.text[:raw_limit]
                # Treat truncated/non-text responses as incomplete; no offer inference.
                result.ok = bool(result.raw) and len(resp.text) <= raw_limit and (
                    ctype.startswith("text/plain") or ctype.startswith("text/markdown"))
                result.error = "" if result.ok else "incomplete official text source"
                result.text = result.snapshot_text = result.raw
                result.snapshot_ok = result.ok
                result.sparse = not result.ok
                return result
            if "html" not in ctype and "xml" not in ctype and len(resp.text) > 0:
                # 非 HTML（例如直接的 JSON 接口）——保留原始文本前若干字符
                result.text = resp.text[:20000]
                result.snapshot_text = result.text
                result.ok = True
                result.sparse = len(result.text) < 200
                result.snapshot_ok = not result.sparse
                # 动态源额外保留**全文**：JSON 接口的条目信息（标题/日期/链接）散在
                # 整个响应里，20000 字符截断后一条也提不出来 —— 千问官方接口实测
                # 响应 4.9MB，前 20000 字符里 `"date"` 出现 0 次、只够半篇文章正文，
                # 配好源跑下来是 0 条。快照仍只吃 snapshot_text，且动态页本来就不进
                # 快照（stage_vendor 排除 NEWS_TYPES），所以接口里每次请求都变的
                # `request_id` 不会引发哈希抖动。
                if stype in NEWS_TYPES:
                    result.raw = resp.text[:JSON_NEWS_BODY_LIMIT]
                return result
            result.raw = resp.text[:raw_limit]
            text, title, feeds, links, link_headings = parse_html(resp.text, resp.url)
            result.text = text
            result.snapshot_text = text  # 浏览器兜底不得覆盖此字段（见 PageResult）
            result.title = title
            result.feeds = feeds
            result.links = links
            result.link_headings = link_headings
            result.ok = True
            # 可见文本过少：通常是 SPA 动态渲染或需要登录（阈值放宽到 800，
            # 500~800 字多为导航外壳，正文仍靠浏览器兜底渲染）
            text_len = len(re.sub(r"\s", "", text))
            # 文本不算极少但页面确是 JS 渲染外壳（空挂载点 / <html id> 挂载）：
            # 正文全靠客户端渲染，同样走浏览器兜底
            spa_shell = text_len < 3000 and bool(
                SPA_EMPTY_MOUNT.search(resp.text or "")
                or SPA_HTML_MOUNT.search(resp.text or ""))
            result.sparse = text_len < 800 or spa_shell
            if LOGIN_PATTERNS.search(result.final_url):
                result.is_login = True
            # 仅 requests 阶段即成功且非稀疏/登录的页面可进快照；
            # 浏览器兜底把 sparse 翻转为 False 时不得改变此结论
            result.snapshot_ok = not result.sparse and not result.is_login
            return result
        except requests.RequestException as exc:
            last_err = f"{type(exc).__name__}: {str(exc)[:160]}"
            if attempt < retries:
                time.sleep(1.0)
        except Exception as exc:  # 兜底：单页失败不影响整体
            last_err = f"{type(exc).__name__}: {str(exc)[:160]}"
            break
    result.error = last_err or "未知抓取错误"
    return result


def fetch_url(session: requests.Session, url: str, stype: str,
              browser: "BrowserSession | None" = None,
              timeout: tuple[float, float] = (10.0, 30.0),
              retries: int = 1, lang: str = "",
              locale_cookie: str = "", raw_limit: int = 2_000_000,
              post: dict | None = None,
              accept_language: str = "", accept: str = "") -> PageResult:
    """
    抓取单个 URL：优先 requests；若被反爬拦截（401/403/429 等）或抓到 JS 空壳，
    且提供了 browser，则用真实浏览器重渲染兜底。任何异常都不向上抛出。

    `lang` / `locale_cookie` 是这条源声明的语言与语言 cookie，requests 与浏览器
    **两条通路、每一次重试都要带上**：漏一处，同一篇文章就会在不同通路上拿到
    不同语言（正文与锚点跟着变），这正是 siliconflow 双份条目的来路。
    """
    result = _fetch_with_requests(session, url, stype, timeout, retries, lang,
                                  locale_cookie, raw_limit=raw_limit,
                                  post=post, accept_language=accept_language, accept=accept)

    if LOGIN_PATTERNS.search(result.final_url):
        result.is_login = True

    # 429 速率限制短暂退避重试一次
    if result.status_code == 429:
        time.sleep(2.0)
        was_login = result.is_login
        result = _fetch_with_requests(session, url, stype, timeout, retries=0,
                                              lang=lang, locale_cookie=locale_cookie,
                                              raw_limit=raw_limit, post=post,
                                              accept_language=accept_language, accept=accept)
        # 首抓已判定的登录跳转不得因重试丢失：重试结果若是失败壳（final_url 回落
        # 到原 url），LOGIN_PATTERNS 判不出来，is_login 会静默变回 False
        if was_login or LOGIN_PATTERNS.search(result.final_url):
            result.is_login = True

    # feed 源不走浏览器兜底，直接返回 requests 结果：
    # - requests 已拿到原始 XML（ok + raw）时，浏览器渲染 XML 订阅 URL 得到的是
    #   HTML 树，parse_html 会把 result.raw 覆盖掉，而 parse_feed_xml 消费的正是
    #   raw —— item 会整批丢失；短 XML 被判 sparse（raw<200）误入兜底同样把好源弄坏；
    # - requests 失败时，浏览器渲染仍只给 HTML，feed 解析器无法消费，反而把
    #   「抓取失败」翻成「ok 但空」，掩盖真实失败。
    # 订阅源本就是纯 HTTP 资源，浏览器兜底对它只有坏处。
    if stype in {"feed", "article_sitemap"}:
        return result
    # POST 数据接口不走浏览器兜底：浏览器只会发 GET（实测 405），渲染出来的是错误页，
    # 反而把「接口失败」翻成「ok 但 0 条」。接口成不成都由 requests 的结论说了算。
    if post is not None:
        return result

    blocked_status = result.status_code in (400, 401, 403, 407, 429, 451)
    # requests 返回 200 但正文是反爬拦截 / 验证页（如 Cloudflare "Sorry, blocked"）
    req_blocked = bool(result.ok and BLOCK_MARKERS.search((result.text or "")[:3000]))
    needs_browser = browser is not None and browser.enabled and (
        not result.ok or blocked_status or result.sparse or req_blocked)
    if not needs_browser:
        return result

    rendered = browser.render(url, lang, locale_cookie=locale_cookie,
                              accept_language=accept_language)
    if not rendered:
        if req_blocked:  # requests 拿到的就是拦截页
            result.ok = False
            result.error = "疑似被反爬拦截（HTTP 200 但正文为拦截/验证页）"
        return result  # 浏览器也失败：保留 requests 的结果与标注
    html, final_url, code = rendered
    text, title, feeds, links, link_headings = parse_html(html, final_url or url)
    plain_len = len(re.sub(r"\s", "", text))
    is_block_page = bool(BLOCK_MARKERS.search(text[:3000]))

    if is_block_page:
        # 无头浏览器渲染出来的仍是反爬拦截 / 验证页（多为 IP 信誉级封锁）
        result.ok = False
        result.sparse = True
        result.rendered_by = "browser"
        result.error = ("被反爬拦截（Cloudflare/验证页）：requests 与无头浏览器均未取得正文，"
                        "建议人工访问或使用带住宅代理的有头浏览器")
        return result

    if LOGIN_PATTERNS.search(final_url or result.final_url or url):
        result.is_login = True

    if plain_len < 60 and not result.is_login:
        return result  # 浏览器内容也近乎为空：保留原结果

    result.text = text
    result.title = title or result.title
    result.feeds = sorted(set(result.feeds) | set(feeds))
    result.links = links or result.links
    result.link_headings = link_headings or result.link_headings
    result.final_url = final_url or result.final_url
    result.raw = html[:raw_limit]
    result.status_code = code or result.status_code or 200
    result.ok = True
    result.error = ""
    result.sparse = plain_len < 300 and not result.is_login
    result.rendered_by = "browser"
    # 注意：刻意不更新 snapshot_text / snapshot_ok —— 快照哈希必须保持
    # 与纯 requests（CI --no-browser）一致，避免本地/CI 哈希互相打架。
    return result


# ---------------------------------------------------------------------------
# 证据提取
# ---------------------------------------------------------------------------

def _kw_hit(keyword: str, line_lower: str) -> bool:
    """
    关键词命中判断：纯 ASCII 关键词按词边界匹配（避免 off 命中 office），
    词尾允许常见屈折变化（s/es/ed/ing/d/e，如 rate limit -> rate limited / limits）；
    中文按子串匹配。
    """
    kw = keyword.lower()
    if re.fullmatch(r"[\x20-\x7e]+", kw) and re.search(r"[a-z]", kw):
        return re.search(
            r"(?<![a-z0-9])" + re.escape(kw)
            + r"(?:ing|ies|ied|ered|ed|es|s|d|e)?(?![a-z0-9])",
            line_lower) is not None
    return kw in line_lower


#: 控制字符清洗：除制表符(\x09) / 换行(\x0a) / 回车(\x0d) 外，C0 控制码与 \x7f 一律剔除。
#: 抓到的 HTML 与翻译接口偶发 \x00，若混进 README 会被 git / grep 判为二进制文件。
#: 注意分段写法——\x0d 夹在 \x0b-\x0c 与 \x0e 之间，写成 \x0b-\x1f 会把 \r 一起删掉。
_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]")


def sanitize_text(text: str) -> str:
    """剔除页内文本中的控制字符（保留 \\t \\n \\r），供写入 Markdown 产物使用。"""
    return _CTRL_RE.sub("", text or "")


# 图标字体 / 导航噪声行过滤
NOISE_LINE = re.compile(r"(check_circle|chevron_|arrow_forward|cancel_circle|^menu$)", re.I)



# 页面样板文字：Cookie / 隐私横幅，以及在线体验 / Playground 里的「示例提示词」
# （如“-上下文：我想推广公司的新产品。我的公司名为：智谱…”——曾因含“推广”被
# referral 关键词误选为邀请返利证据）。这些永远不会是免费额度事实。
BOILERPLATE_NOISE = re.compile(
    r"(?:this|these|our)\s+cookie|此 ?cookie|本(?:网站|站).{0,12}cookie|"
    r"我们使用.{0,6}cookie|stripe\.com|cookie 政策|__stripe|"
    r"-?上下文：|我想推广|我的公司名|新产品名[称为]|^你是一[个名]|请扮演|扮演一[个名]",
    re.I)

# 纯导航词拼接行（如“模型Token Plan文档控制台”），不是事实陈述
NAV_CONCAT = re.compile(
    r"^(模型|文档|控制台|首页|定价|价格|平台|官网|博客|新闻|登录|注册|资源|"
    r"产品|服务|中心|开放平台|token ?plan|docs?|console|pricing|home|blog|"
    r"sign|login|register|api|keys?|rate limits?|and|or|the|of|[\s/|·•])+$",
    re.I)

# 即使以 CTA 开头但包含这些词，仍是事实陈述（如 "Get started with a free trial..."）
FREEISH = re.compile(
    r"(free|免费|试用|赠送|额度|credits?|quota|trial|套餐|补贴|不收费|免收|¥0|\$0|0\s*元)",
    re.I,
)

# AI / 大模型相关性：云厂商超大定价页里与 LLM 无关的噪声（SQL Server、TensorBoard、
# SAP 认证、WebSocket 消息等）借此过滤掉；包含高信号免费/套餐词的行也算相关
AI_CONTEXT = re.compile(
    r"(model|token|inferenc|llm|generative|\bai\b|aigc|gpt|gemini|claude|grok|bedrock|"
    r"vertex|agent|neurons?|llama|deepseek|qwen|mistral|yi|glm|hunyuan|doubao|"
    r"sensenova|minimax|laguna|poolside|kimi|spark|tiangong|skywork|"
    r"royalty-free|open[- ]?weight|open[- ]?source|community license|"
    r"模型|大模型|智能|算力|推理|额度|tokens?|api|多模态|语言模型|"
    r"缓存|限流|限速|速率|并发|配额|quota|credits?|免费|套餐|订阅|试用|赠送|"
    r"free[- ]?(tier|plan|credits?|trial|allocation|allowance|quota|to use)|trial key|"
    r"token plan|coding plan|rate[- ]?limits?|concurrent|req/min|"
    r"requests per minute|\$0(?![0-9.])|¥0|0\s*元|不收费|退款|免收|成本|调用)",
    re.I,
)

# 纯导航 / 按钮 / CTA 行（不是事实陈述）
CTA_NAV = re.compile(
    r"^(sign up( for free)?|sign in|log ?in|log out|get started|contact( sales| us)?|"
    r"subscribe( to (emails|our newsletter))?|read more|learn more|view more|"
    r"try (it|for free|now)|buy now|skip to (main )?content|skip to navigation|"
    r"jump to (content|main|navigation)|back to top|立即订阅|立即购买|立即咨询|"
    r"免费试用|免费注册|联系(销售|我们)|了解更多|查看更多|查看详情|阅读更多|开始使用|"
    r"注册|登录|返回顶部|回到顶部|跳至主要内容|跳到主要内容|跳转到主要内容|→|›)",
    re.I,
)

_HAS_QUANTITY = re.compile(
    r"[0-9０-９$¥€元%％]|per month|per ?million|/月|每月|每次|"
    r"per ?1m tokens?|/ ?1m|/ ?m(?= ?tok)|/ ?1k")

# 短到会被长度门槛滤掉、但本身就是高信号免费事实的中文徽标文案
# （如定价页模型卡片上的“限时免费 / 永久免费”角标；“免费领取”是按钮，不在此列）
BADGE_FACTS = {"限时免费", "永久免费", "长期免费", "完全免费", "免费开放"}


def _is_fact_line(line: str) -> bool:
    """判断一行是否为有信息量的事实陈述（过滤问句、按钮、标题、导航）。"""
    s = line.strip()
    # 高信号中文徽标（“限时免费”等）虽短但本身就是事实，优先放行
    if s in BADGE_FACTS:
        return True
    if len(s) < 8 or NOISE_LINE.search(s) or NAV_CONCAT.match(s):
        return False
    if BOILERPLATE_NOISE.search(s):
        return False
    if s.endswith("?") or s.endswith("？"):  # FAQ 问句，答案通常在下一行
        return False
    if CTA_NAV.match(s):
        # “Get started with 25 free credits / a free trial” 这类虽以 CTA 开头，
        # 但自带免费 / 额度语义，才算事实；纯按钮文案与营销口号一律过滤。
        # 判据必须落在 FREEISH 上：型号里的数字（`K8s` / `200K` / `10M`）也会
        # 命中 _HAS_QUANTITY，只认数字会把 "Sign up today and unlock … K8s …"
        # 这种没有任何额度信息的 CTA 当成证据（实测 Akamai 证据行）。
        if not FREEISH.search(s) or len(s) < 30:
            return False
    # 面包屑 / 页面标题，形如 “Token Plan - MiniMax API 平台”“免费额度 - 千问AI平台”，
    # 以及 “API Credit & Rate Limits - Handle 402 and 429 Errors” 这类标题
    # （HTTP 错误码也含数字，故标题过滤不再以“含数字”豁免）
    if (" - " in s and len(s) < 80
            and not re.search(r"[。，,！!：:?？]|[$¥€]\s?[0-9]|[0-9]\s?(元|美元|美金|折|%|％)",
                              s)):
        return False
    if " | " in s and len(s) < 80 and not _HAS_QUANTITY.search(s):
        return False
    # 短且无数字/金额的行多为导航词 / 小标题（如 “Coding Plan”“API Keys and Rate
    # Limits”）；中文短句信息量高（如“公测期完全免费开放”），长度门槛放宽
    has_cjk = bool(re.search(r"[一-鿿]", s))  # CJK 统一汉字区间
    if has_cjk:
        if len(s) < 12 and not (_HAS_QUANTITY.search(s) and FREEISH.search(s)) and s not in BADGE_FACTS:
            return False
    elif not _HAS_QUANTITY.search(s):
        # 英文表格 / 断行残句（小写开头且无句末标点，如 “govern capacity
        # globally. ... rate limits for”），不是完整事实陈述
        if (len(s) < 40
                or (re.match(r"^[a-z]", s)
                    and not re.search(r"[.!?…\"'’”)]$", s))):
            return False
        # 纯英文小标题 / 菜单项（多为 Title Case，如 “Different Types of API Keys
        # and Rate Limits”），不是事实陈述
        if len(s) < 60:
            words = re.findall(r"[A-Za-z][A-Za-z'-]*", s)
            cap = sum(1 for w in words if w[:1].isupper())
            if words and cap / len(words) >= 0.6:
                return False
    # 必须与 AI / 大模型主题相关，剔除云平台无关产品噪声
    if not AI_CONTEXT.search(s):
        return False
    return True


def extract_evidence(pages: Iterable[PageResult]) -> dict[str, list[Snippet]]:
    """
    从已抓取页面文本中按 KEYWORD_GROUPS 提取证据片段。
    只摘录页面原文行（事实陈述、与 AI 相关），不生成主观结论；
    同一条引文跨组不重复；含数字 / 金额的高信号行排在前面。
    """
    evidence: dict[str, list[Snippet]] = {key: [] for key, _, _ in KEYWORD_GROUPS}
    seen: dict[str, set[str]] = {key: set() for key, _, _ in KEYWORD_GROUPS}
    used_globally: set[str] = set()

    for page in pages:
        if not page.ok or not page.text:
            continue
        for raw_line in page.text.split("\n"):
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            if len(raw_line) <= 240:
                line_parts = [raw_line]
            else:
                # 文档站常把多个句子拼在一行：按句末标点切成 ≤240 字的片段，
                # 逐句判定，避免一整段事实因为超长被整体丢弃
                segments = re.split(r"(?<=[。！？!?；;])", raw_line)
                line_parts, buf = [], ""
                for seg in segments:
                    if not seg:
                        continue
                    if len(buf) + len(seg) <= 240:
                        buf += seg
                    else:
                        if buf:
                            line_parts.append(buf)
                        buf = seg[:240]
                if buf:
                    line_parts.append(buf)
            for line in line_parts:
                line = line.strip()
                if not line or not _is_fact_line(line):
                    continue
                low = line.lower()
                for key, _label, keywords in KEYWORD_GROUPS:
                    if len(evidence[key]) >= 6:  # 先多收集，排序后裁剪
                        continue
                    if any(_kw_hit(kw, low) for kw in keywords):
                        sig = re.sub(r"\s+", "", line)[:80]
                        if sig in seen[key] or sig in used_globally:
                            continue
                        seen[key].add(sig)
                        used_globally.add(sig)
                        snippet = line if len(line) <= 180 else line[:177] + "…"
                        evidence[key].append(Snippet(
                            text=snippet, url=page.final_url or page.url,
                            stype=page.stype))

    # 含数量/金额的行优先，每组最多保留 3 条
    for key in evidence:
        evidence[key].sort(
            key=lambda sn: (0 if _HAS_QUANTITY.search(sn.text) else 1, len(sn.text)))
        evidence[key] = evidence[key][:3]
    return evidence


# ---------------------------------------------------------------------------
# 博客 / 动态文章提取（RSS/Atom 解析 + HTML 文章链接启发式提取）
# ---------------------------------------------------------------------------

# 正文 / 锚文本中可能出现的日期写法（ISO、中文、英文月份）
# 日期分隔符片段：单位符号（年 / 月 / 日、-、/、.）**两侧都允许空白** ——
# 「2026 年 7 月 31 日」「2026年7月31日」「2026-07-31」都要认。
# 抽成共享片段是因为此前各处正则写法不一：只有 _PROMO_DATE_PAT 写成 `\s*[-/年.]\s*`，
# 其余写成 `[-/年.]\s?`（只容忍单位**后**的空格），于是带前导空格的写法在别处全部漏判 ——
# MiniMax 发布说明的目录锚点（`<a href="#2026-年-7-月-31-日">2026 年 7 月 31 日</a>`）
# 因此没被「标题就是日期」的守卫拦住，被当成文章收进归档。
_DATE_SEP_YM = r"\s*[-/年.]\s*"   # 年 与 月 之间
_DATE_SEP_MD = r"\s*[-/月.]\s*"   # 月 与 日 之间

_INLINE_DATE_RE = re.compile(
    r"(20\d{2}" + _DATE_SEP_YM + r"\d{1,2}" + _DATE_SEP_MD + r"\d{1,2}\s*日?|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2},?\s+20\d{2}|"
    r"\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+20\d{2})",
    re.I)
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun",
     "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _ymd_or_empty(y: int, m: int, d: int) -> str:
    """月/日范围校验后拼 YYYY-MM-DD；非法返回空串。

    f-string 格式化整数永远不抛错（各处 try/except ValueError 实际是死代码）：
    没有这道闸，`2025.13.1` 这类文本会拼出 2025-13-01 混进归档，
    而字符串比较拦不住它（2025-13-01 < 今天），永不自纠。
    """
    try:
        datetime(y, m, d)
    except ValueError:
        return ""
    return f"{y:04d}-{m:02d}-{d:02d}"


def _drop_future_date(day: str) -> str:
    """丢弃非法与远未来的日期（返回空串）。

    页面卡片上的日期可能是错的（实测见过把已发布的文章印成未来某日的情形），条目因此被
    当作未来日期排到归档 md 与 README 的最前面。归档按 URL 增量合并、**不会自我纠正**，
    所以错误日期一旦写进去就永久留存 —— 必须在入口拦住。

    只丢日期、保留条目：没有日期只是排到末尾，条目本身不该因为卡片印错日期而消失
    （RSS 侧还有一层同样的兜底，两处都不能少：这里是防污染归档，那里是防污染订阅流）。
    """
    if not day:
        return ""
    try:
        datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        # 非法日期（如 2025-13-01）：纯字符串比较防不住，必须按日历校验
        print(f"      [warn] 丢弃非法日期 {day}（源页面日期有误，条目保留为无日期）",
              file=sys.stderr)
        return ""
    # 时区容差放行「本地明天」：全球时区最大跨度 26h（UTC+14 vs UTC-12），
    # 东九区源站凌晨发布而管线跑在 UTC/西半球时，源日期就是本地的明天。
    # 剥掉这类日期对归档的伤害（永久无日期）大于放行一天的排序影响。
    limit = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
    if day > limit:
        print(f"      [warn] 丢弃未来日期 {day}（源页面日期有误，条目保留为无日期）",
              file=sys.stderr)
        return ""
    return day


def normalize_feed_date(raw: str) -> str:
    """把 RSS/Atom 或正文中的日期字符串归一化为 YYYY-MM-DD；失败返回空串。"""
    if not raw:
        return ""
    raw = raw.strip()
    import fulltext
    if day := fulltext._publication_day(raw, display=True):
        return day if day >= "2000-01-01" else ""
    # RSS pubDate（RFC822）："Tue, 08 Sep 2026 12:00:00 GMT"
    try:
        dt = parsedate_to_datetime(raw)
        if dt and dt.year >= 2000:
            return dt.strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        pass
    # Atom updated/published（ISO 8601）："2026-09-08T12:00:00Z"
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.year >= 2000:
            return dt.strftime("%Y-%m-%d")
    except ValueError:
        pass
    m = re.search(r"(20\d{2})" + _DATE_SEP_YM + r"(\d{1,2})" + _DATE_SEP_MD + r"(\d{1,2})", raw)
    if m:
        out = _ymd_or_empty(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if out:
            return out
    m = re.search(
        r"(?i)(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+"
        r"(\d{1,2}),?\s+(20\d{2})", raw)
    if m:
        mon = _MONTHS.get(m.group(1)[:3].lower())
        if mon:
            out = _ymd_or_empty(int(m.group(3)), mon, int(m.group(2)))
            if out:
                return out
    return ""


def parse_feed_xml(raw: str, base_url: str, stype: str = "feed") -> list[Article]:
    """解析 RSS 2.0 / Atom 订阅源，返回文章列表（保持源内顺序，通常最新在前）。"""
    articles: list[Article] = []
    if not raw or "<" not in raw[:500]:
        return articles
    # GitHub 提交式 feed：标题是 commit message，需要另行整理（见 _clean_commit_title）
    commit_feed = "github.com" in (base_url or "") and "/commits/" in (base_url or "")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return articles

    root_tag = root.tag.rsplit("}", 1)[-1].lower()
    if root_tag in ("rss", "rdf"):
        want = "item"
    elif root_tag == "feed":
        want = "entry"
    else:
        want = "item_or_entry"
    items = [e for e in root.iter()
             if e.tag.rsplit("}", 1)[-1].lower()
             in (("item", "entry") if want == "item_or_entry" else (want,))]

    seen: dict[str, Article] = {}
    dates_by_link: dict[str, set[str]] = {}
    for item in items:
        title = ""
        link = ""
        date_fields = {}
        desc_raw = ""
        for child in item:
            tag = child.tag.rsplit("}", 1)[-1].lower()
            if tag == "title" and not title and (child.text or "").strip():
                title = re.sub(r"\s+", " ", html_mod.unescape(child.text)).strip()
            elif tag in ("description", "summary", "content", "encoded") \
                    and not desc_raw:
                desc_raw = child.text or ""
            elif tag == "link":
                href = (child.get("href") or "").strip()
                rel = (child.get("rel") or "alternate").strip()
                if href and rel == "alternate" and not link:
                    link = href
                elif (child.text or "").strip() and not link:
                    link = child.text.strip()
            elif tag in ("pubdate", "published", "updated", "date"):
                if (day := normalize_feed_date((child.text or "").strip())):
                    date_fields.setdefault(tag, set()).add(day)
        # XML 顺序不是优先级。同优先级给两个日期时留空；updated 只兼容旧源。
        published = date_fields.get("pubdate", set()) | date_fields.get("published", set())
        days = published or date_fields.get("date") or date_fields.get("updated") or set()
        date = next(iter(days)) if len(days) == 1 else ""
        if not link:
            for child in item:
                if child.tag.rsplit("}", 1)[-1].lower() == "guid" \
                        and (child.text or "").strip().startswith("http"):
                    link = child.text.strip()
                    break
        link = urljoin(base_url, link) if link else ""
        # 标题写成「日期 + 栏目」时（DigitalOcean 发布记录），真标题在 description 里
        title = _feed_title_from_description(title, desc_raw)
        if commit_feed:
            title = _clean_commit_title(title)
        if not title or not link.startswith("http"):
            continue
        # 拿不到真标题、只剩一个日期的条目直接丢弃 —— 产出纯日期条目等于什么都没说
        if _is_date_only_title(title):
            continue
        if link in seen:
            dates_by_link[link].update(days)
            observed = dates_by_link[link]
            seen[link].date = next(iter(observed)) if len(observed) == 1 else ""
            continue
        article = Article(title=title, url=link, date=date,
                          source="RSS/Atom 订阅源", stype=stype)
        seen[link] = article
        dates_by_link[link] = set(days)
        articles.append(article)
    return articles


def fetch_feed_articles(session: requests.Session, url: str,
                        stype: str = "feed",
                        timeout: tuple[float, float] = (8.0, 20.0)
                        ) -> list[Article]:
    """抓取一个 RSS/Atom 订阅 URL 并解析文章；HTTP >=400 或网络失败返回空列表（不吞其他异常）。"""
    try:
        resp = session.get(url, timeout=timeout, allow_redirects=True)
        if resp.status_code >= 400:
            return []
        if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "ascii"):
            resp.encoding = resp.apparent_encoding or resp.encoding
        return parse_feed_xml(resp.text, resp.url, stype=stype)
    except requests.RequestException:
        return []


#: JSON 数据接口作动态源时的条目上限（千问官方接口一次给 40 篇，留足余量）
JSON_NEWS_MAX_ITEMS = 200

_JSON_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def json_api_body(page: PageResult) -> str:
    """动态源页面是否为 JSON 数据接口：是则返回待解析正文，否则空串。

    判据只看正文首字符（`{` / `[`）—— Content-Type 在抓取阶段就用掉了
    （非 HTML/XML 才走这条分支），到这里已无从区分「接口」与「长得像 JSON 的文本」。
    """
    body = (page.raw or page.text or "").lstrip()
    return body if body[:1] in ("{", "[") else ""


def extract_articles_from_json(page: PageResult,
                               max_items: int = JSON_NEWS_MAX_ITEMS) -> list[Article]:
    """从 JSON 数据接口提取文章条目：页面纯前端渲染、官方又没有 RSS 时的通路。

    目前唯一消费者是千问官方接口（为什么只能走接口，见 llm-intel.yaml 的 research 源
    注释），形状为 `{"data": {"articles": [{"title", "path", "extra": {"date"}}]}}`。
    刻意不做成「通用 JSON 映射框架」：字段名、层级、正链拼法都是站点私有约定，
    抽一层配置只会把约定藏起来，将来接口改版时更难查。

    正链拼 `<origin>/blog?id=<path>`（origin 取自接口 URL，不硬编码域名）——
    这是站点自己的规范地址：在 /research 页点卡片实测跳到这里。
    **不能**用 `page.text` 解析：非 HTML 分支把 text 截到 20000 字符，
    而接口响应 4.9MB、日期全在 extra 里（实测前 20000 字符内 `"date"` 出现 0 次）。
    """
    body = json_api_body(page)
    if not body:
        return []
    try:
        data = json.loads(body)
    except ValueError:
        return []
    payload = data.get("data") if isinstance(data, dict) else None
    items = payload.get("articles") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return []
    parts = urlparse(page.final_url or page.url)
    if not parts.scheme or not parts.netloc:
        return []
    origin = f"{parts.scheme}://{parts.netloc}"
    articles: list[Article] = []
    for item in items[:max_items]:
        if not isinstance(item, dict):
            continue
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        slug = str(item.get("path") or "").strip()
        if len(title) < 4 or not slug:
            continue
        extra = item.get("extra")
        raw_date = str((extra or {}).get("date") or "") if isinstance(extra, dict) else ""
        m = _JSON_DATE_RE.match(raw_date.strip())
        articles.append(Article(
            title=title,
            url=f"{origin}/blog?id={slug}",
            date=_drop_future_date(m.group(1)) if m else "",
            source="官方 JSON 接口", stype=page.stype))
    return articles


#: 混元动态接口的 `displayPublishTime` 是**北京时间零点**：实测 1794758400 = 2026-11-16
#: 00:00 +08:00（UTC 还停在 11-15 16:00）。CI 跑在 UTC，按本机时区换算会把每条都
#: 退一天，所以这里钉死 +08:00，不跟机器时区走。
_HUNYUAN_TZ = timezone(timedelta(hours=8))


def extract_articles_from_hunyuan(page: PageResult,
                                  max_items: int = JSON_NEWS_MAX_ITEMS) -> list[Article]:
    """腾讯混元官网 /research 背后的接口（`{"data": {"list": [...]}}`）。

    这是第三个具体消费者（前两个是千问、WordPress），形状又是全新的：
      - 标题在 `title`，**详情页 slug 在 `customUrl`**，论文类条目 `customUrl` 为空、
        只有数字 `id`（实测 `/research/<id>` 能打开，别的一律「文章不存在」）；
      - 日期在 `displayPublishTime`（北京时间零点的时间戳），`publishedAt` 是精确到秒的
        入库时间、不是展示日期 —— 两个都在时只认前者；
      - 正链的 origin **不能**取接口自己（api.hunyuan.tencent.com），必须取 `page`
        那个给人看的地址，否则条目会指到接口域名上。

    接口还要 POST + `Accept-Language: zh` 才给中文这 14 条（GET 返回 405；语言头换成
    `zh-CN` 就是英文那 12 条），这两件事在 yaml 的 `post` / `accept_language` 里声明。
    """
    body = json_api_body(page)
    if not body:
        return []
    try:
        data = json.loads(body)
    except ValueError:
        return []
    payload = data.get("data") if isinstance(data, dict) else None
    items = payload.get("list") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return []
    parts = urlparse(page.display_url or page.url)
    if not parts.scheme or not parts.netloc:
        return []
    origin = f"{parts.scheme}://{parts.netloc}"
    articles: list[Article] = []
    for item in items[:max_items]:
        if not isinstance(item, dict):
            continue
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        slug = str(item.get("customUrl") or item.get("id") or "").strip()
        if len(title) < 4 or not slug:
            continue
        day = ""
        for raw in (item.get("displayPublishTime"), item.get("publishedAt")):
            try:
                stamp = int(raw)
            except (TypeError, ValueError):
                continue
            if stamp > 0:
                day = _drop_future_date(
                    datetime.fromtimestamp(stamp, _HUNYUAN_TZ).strftime("%Y-%m-%d"))
                break
        articles.append(Article(
            title=title,
            url=f"{origin}/research/{slug}",
            date=day,
            source="官方 JSON 接口", stype=page.stype))
    return articles


#: JSON 内容接口只收最近这么久的条目。AI21 全站 138 篇里 70 篇是 2023 年及更早的旧帖，
#: 一次性灌进归档会把浏览页变成历史存档；本站的主题是「现在能白嫖到什么」，旧帖没有
#: 订阅价值。窗口按抓取日推算 —— 接口侧的 `after=` 写死日期会随时间越放越宽，
#: 等于没有窗口（见 llm-intel.yaml 的 ai21 源注释）。
JSON_NEWS_WINDOW_DAYS = 730


def _wp_field(item: dict, key: str) -> str:
    """WordPress 的 title/excerpt 之类字段是 `{"rendered": "..."}`，且带 HTML 实体。"""
    value = item.get(key)
    if isinstance(value, dict):
        value = value.get("rendered")
    return html_mod.unescape(str(value or ""))


def extract_articles_from_wordpress(page: PageResult,
                                    max_items: int = JSON_NEWS_MAX_ITEMS,
                                    window_days: int = JSON_NEWS_WINDOW_DAYS) -> list[Article]:
    """WordPress `wp-json/wp/v2/posts` 的文章列表（接口返回**裸数组**，不是包在 data 里）。

    与千问那个接口是两种形状，所以是第二个具体消费者而不是「通用映射框架」：
    字段名、`rendered` 包装、正链来源都由这一层自己认，形状不符直接返回空，
    调用方（步骤 3.5）按返回值挑一种。
    """
    body = json_api_body(page)
    if not body:
        return []
    try:
        data = json.loads(body)
    except ValueError:
        return []
    if not isinstance(data, list):
        return []
    cutoff = (datetime.now() - timedelta(days=window_days)).strftime("%Y-%m-%d")
    articles: list[Article] = []
    for item in data[:max_items]:
        if not isinstance(item, dict):
            continue
        title = re.sub(r"\s+", " ", _wp_field(item, "title")).strip()
        url = str(item.get("link") or "").strip()
        if len(title) < 4 or not url:
            continue
        raw_date = str(item.get("date") or "")[:10]
        if raw_date and raw_date < cutoff:
            continue
        articles.append(Article(
            title=title, url=url,
            # 没有日期不影响窗口判断（照收，只是排到末尾），与入口其它通路一致
            date=_drop_future_date(raw_date),
            source="官方内容接口", stype=page.stype))
    return articles


#: Next.js App Router 把页面数据塞进 `self.__next_f.push([1,"…"])` 的 RSC 分片，
#: 每个参数是一个「转义过的 JSON 字符串」，**拼起来**才是完整负载。只认这一种调用形状：
#: 老式 `__NEXT_DATA__` / Nuxt `__NUXT__` 不走这里。
def _next_flight_text(html: str) -> str:
    from fulltext import _next_flight_text as decode
    return decode(html)


def _json_object_at(text: str, start: int) -> str:
    """从 `start`（指向 `{`）起做括号配对，返回这一段 JSON 文本；配不平返回空串。

    只用来从 RSC 文本里切出一个**已知键**后面的对象（`"articleList":{…}`），
    不是通用 JSON 扫描器：字符串里的花括号要按引号状态跳过，否则切出来的片段
    `json.loads` 会炸。"""
    depth = 0
    in_str = False
    escaped = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return ""


def extract_articles_from_kimi_blog(page: PageResult,
                                    max_items: int = JSON_NEWS_MAX_ITEMS) -> list[Article]:
    """Kimi 研究博客列表页（`www.kimi.com/blog/`）—— 取 RSC 流里的 `articleList`。

    为什么单独写：卡片是 `<div class="menu-card">` + 绝对定位的**空锚点**（标题在
    `<h4 class="card-title">`、日期在 `<p class="card-date">`，都是兄弟节点），通用链接
    提取只拿得到页脚那几条「Kimi K3 技术博客」，标题与日期还会被拼成合成的
    `#d-<日期>-<n>` 锚点；实测 19 张卡片里只有前 12 张能按「最近的 href + 标题/日期」
    对上，其余错位或落空。列表数据本身是 RSC 里的
    `"articleList":{"items":[{id,title,href,date,…}]}`，形状稳定。

    正链统一用**中文站**路径 `/blog/<id>`：卡片 href 写的是 `/en/blog/<id>`（服务端默认
    英文），而 `/blog/<id>` 会 302 到 `/en/blog/<id>` —— 文章本身只有英文版，标题与日期
    取自中文列表。"""
    payload = _next_flight_text(page.raw or "")
    if not payload:
        return []
    marker = '"articleList":'
    at = payload.find(marker)
    if at < 0:
        return []
    obj_at = payload.find("{", at + len(marker))
    if obj_at < 0:
        return []
    blob = _json_object_at(payload, obj_at)
    if not blob:
        return []
    try:
        data = json.loads(blob)
    except ValueError:
        return []
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    parts = urlparse(page.display_url or page.url)
    if not parts.scheme or not parts.netloc:
        return []
    origin = f"{parts.scheme}://{parts.netloc}"
    articles: list[Article] = []
    for item in items[:max_items]:
        if not isinstance(item, dict):
            continue
        title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()
        # href 才是正链；`id` 只在本站文章上有 slug 形状，外链条目（GitHub / HuggingFace
        # / 项目页）的 id 拼出来的地址一律 302 回列表页，**不能**拿来拼 URL。
        href = str(item.get("href") or "").strip()
        m = re.match(r"^(?:/en)?(/blog/[A-Za-z0-9._~%/-]+)$", href)
        if len(title) < 4 or not m:
            # 外链（GitHub 仓库 / HF 模型卡 / 项目主页）不是文章：没有正文可抓，
            # 收进来只会变成一条 index_page。研究发布里这 9 条牺牲掉，不污染订阅流。
            continue
        slug = m.group(1)
        day = re.sub(r"[^0-9-]", "", str(item.get("date") or ""))[:10]
        articles.append(Article(
            title=title,
            url=f"{origin}{slug}",
            date=_drop_future_date(day),
            source="官方页面", stype=page.stype))
    return articles


def _anchor_blocks(html: str, class_needle: str):
    """按 class 片段筛出 `(href, inner_html)`：属性顺序无关。

    站点适配器专用 —— 这些站的卡片是**整块 `<a>`**，而各站属性顺序并不统一
    （商汤写 `class` 在前、LongCat 写 `href` 在前），写死一种顺序的正在实测中直接
    匹配到 0 条。"""
    for m in re.finditer(r"<a\b([^>]*)>", html or "", re.I):
        attrs = m.group(1)
        if class_needle not in attrs:
            continue
        hm = re.search(r'href="([^"]+)"', attrs)
        if not hm:
            continue
        end = html.find("</a>", m.end())
        if end < 0:
            continue
        yield hm.group(1).strip(), html[m.end():end]


def extract_articles_from_longcat_home(page: PageResult,
                                    max_items: int = JSON_NEWS_MAX_ITEMS) -> list[Article]:
    """美团 LongCat 官网首页的**最新研究**卡片（`longcat.ai`）—— 每张卡指向真实文章。

    为什么单独写：首页是纯前端渲染（静态 HTML 4KB 只有标题），`最新研究` 区只有三张
    `<a class="research-card" href="…">` 卡片（期刊式列表页不存在：`/blog`、`/research`、
    `/paper` 实测全部 `ResourceNotFoundException`，`查看全部 →` 指向 HuggingFace 论文列表，
    是站外）。通用链接提取在这一页拿不到卡片（锚文本是整块卡片的拼接串），故按卡片解析：
    日期在 `.research-card-date`，标题在 `<h3>`，正链就是卡片自己的 href。

    卡片 href **可以是站外**：第三张卡（Learning to Act under Noise）的「阅读更多」实测
    指向 `huggingface.co/papers/…`，那就是这篇文章真正的落点，照收 —— 换成合成锚点反而
    指回首页。"""
    html = page.raw or ""
    if not html:
        return []
    articles: list[Article] = []
    seen: set[str] = set()
    for href, inner in _anchor_blocks(html, "research-card"):
        m_title = re.search(r"<h3[^>]*>([\s\S]*?)</h3>", inner)
        if not m_title or not href or href.startswith("#"):
            continue
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m_title.group(1))).strip()
        if len(title) < 4:
            continue
        m_date = re.search(r'research-card-date[^"]*"[^>]*>([^<]+)<', inner)
        day = ""
        if m_date:
            raw = re.sub(r"[^0-9]", "-", m_date.group(1).strip()).strip("-")
            nums = [p for p in raw.split("-") if p]
            if len(nums) == 3:
                day = "%04d-%02d-%02d" % (int(nums[0]), int(nums[1]), int(nums[2]))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            day = ""
        if href.startswith("/"):
            parts = urlparse(page.display_url or page.url)
            href = f"{parts.scheme}://{parts.netloc}{href}"
        if href in seen:
            continue
        seen.add(href)
        articles.append(Article(title=title, url=href,
                                date=_drop_future_date(day),
                                source="官方页面", stype=page.stype))
        if len(articles) >= max_items:
            break
    return articles

def extract_articles_from_sensetime_news(page: PageResult) -> list[Article]:
    """提取商汤官网分类和搜索接口返回的独立文章。"""
    if urlparse(page.final_url or page.url).path != "/api/news":
        return []
    try:
        data = json.loads(json_api_body(page))
    except ValueError:
        return []
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    china_tz = timezone(timedelta(hours=8))
    cutoff = (datetime.now(china_tz).date() - timedelta(days=JSON_NEWS_WINDOW_DAYS)).isoformat()
    articles: list[Article] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = " ".join(str(item.get("title") or "").split())
        slug = str(item.get("slug") or "").strip()
        if len(title) < 4 or not re.fullmatch(r"[^/?#\s]+", slug):
            continue
        try:
            published = datetime.fromisoformat(str(item.get("releaseDate") or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        if published.tzinfo is not None:
            published = published.astimezone(china_tz)
        day = published.date().isoformat()
        if day >= cutoff:
            articles.append(Article(title=title, url=f"https://www.sensetime.com/cn/news/{slug}",
                                    date=_drop_future_date(day), source="官方接口", stype=page.stype))
    return articles


#: 站点私有解析器：host → 提取函数。这些站的卡片没有可用锚点（或标题/日期分居兄弟
#: 节点），通用链接提取拿到的不是文章：命中 host 先走专用适配器，**拿到 0 条再退回**
#: 通用逻辑 —— 适配器失败不该让这条源整个空掉。
_SITE_PAGE_EXTRACTORS = {
    "www.kimi.com": extract_articles_from_kimi_blog,
    "www.sensetime.com": extract_articles_from_sensetime_news,
    "longcat.ai": extract_articles_from_longcat_home,
}


def extract_articles_from_site_page(page: PageResult) -> list[Article]:
    """按 host 走站点专用解析器；没有对应适配器返回空列表。"""
    host = urlparse(page.final_url or page.url).netloc.lower()
    fn = _SITE_PAGE_EXTRACTORS.get(host)
    return fn(page) if fn else []


# HTML 博客页文章链接的路径特征：/blog/<slug>、/news/<slug>、/updates/... 等
_ARTICLE_PATH_HINTS = re.compile(
    r"/(blog|blogs|news|updates|changelog|announcements?|posts?|articles?|"
    r"engineering|research|release-notes)(/|$)|/news/news\d{6}", re.I)
_SECTION_ROOT = re.compile(
    r"^/(blog|blogs|news|updates|changelog|announcements?|posts?|articles?|"
    r"engineering|research|release-notes)/?$", re.I)
_BAD_ARTICLE_PATH = re.compile(
    r"/(tag|tags|category|categories|author|authors|page|archive|archives|"
    r"topic|topics|series|search|feed|rss|atom)(/|$)", re.I)
# 博客栏目分类页（非文章详情）：如 /blog/products/api-management
_CATEGORY_PAGE = re.compile(
    r"^/(blog|blogs|news|updates|changelog|announcements?|posts?|articles?|"
    r"engineering|research|release-notes)/(products?|topics?|categories?|"
    r"tags?|industries?)(/[a-z0-9-]+)?/?$", re.I)
# 栏目名与标题粘连时切开（"PartnershipGroq..." / "LearningThe new..."）：
# 信号为「小写/右括号紧跟大写+小写」的词中边界；但驼峰品牌名（GroqCloud/DeepSeek）
# 内部也有该边界，故仅当前缀是已知栏目词/栏目短语或含 & 等标签符号时才切。
_GLUED_LABEL = re.compile(r"[a-z)&][A-Z][a-z]")
# 标题尾部粘连的作者署名（"...this month By Andrea Moran" / "...monthBy Andrea Moran"）
_AUTHOR_SUFFIX = re.compile(r"(?<=[a-z0-9\s])By [A-Z][a-zA-Z.]+(?: [A-Z][a-zA-Z.]+)?$")
# 尾部阅读时长（"• 27-minute read"）与残缺 "By"
_READ_TIME_SUFFIX = re.compile(r"[\s•·|·\-–]*\d+\s*-?\s*min(?:ute)?s?\s*read\s*$", re.I)
_DANGLING_BY = re.compile(r"[\s•·|,\-–]*By\s*$")
# 单词式栏目名（粘连时整体作为前缀出现）
_LABEL_WORDS = {
    "newsroom", "partnership", "partnerships", "platform", "research",
    "blog", "news", "company", "product", "products", "customer", "customers",
    "event", "events", "technical", "engineering", "announcement",
    "announcements", "press", "insights", "technology", "solutions",
}
# 多词式栏目短语（GCP 等博客卡片的分类标签）
_LABEL_PHRASES = {
    "ai & machine learning", "security & identity", "data analytics",
    "smart analytics", "infrastructure modernization", "application development",
    "application modernization", "business application platform",
    "cloud migration", "devops & sre", "storage & data transfer",
    "containers & kubernetes", "management tools", "developers & practitioners",
    "startup ecosystem", "inside google cloud", "google cloud events",
    "training & certifications", "customer stories", "partners & customer stories",
    "global infrastructure", "hybrid & multicloud", "data management & databases",
    "api management & ecosystems", "productivity & collaboration",
    "industries", "networking", "databases", "compute", "serverless",
    "sustainability", "security", "infrastructure",
}


def _strip_glued_label(title: str) -> str:
    """剥离粘在标题前/后的栏目名、作者名、阅读时长等卡片噪声。"""
    title = _READ_TIME_SUFFIX.sub("", title)
    title = _AUTHOR_SUFFIX.sub("", title)
    title = _DANGLING_BY.sub("", title)
    for _ in range(3):
        m = _GLUED_LABEL.search(title)
        if not m or not (4 <= m.start() + 1 <= 40):
            break
        prefix = title[:m.start() + 1].strip()
        if not re.fullmatch(r"[A-Za-z0-9&;,\s\-–|·•.]+", prefix):
            break
        low = prefix.lower()
        cut_ok = (
            "&" in prefix or ";" in prefix
            or low in _LABEL_PHRASES
            or low in _LABEL_WORDS
            or low.rstrip("s") in _LABEL_WORDS
        )
        if not cut_ok:
            break
        title = title[m.start() + 1:]
        title = _READ_TIME_SUFFIX.sub("", title)
        title = _AUTHOR_SUFFIX.sub("", title)
        title = _DANGLING_BY.sub("", title)
    return title.strip(" -–|·•\t")
# 锚文本为通用词（非文章标题）时，需要抓文章页补全标题
_GENERIC_ARTICLE_TITLE = re.compile(
    r"^(this documentation|documentation|docs|learn more|read more|view details|"
    r"see more|more|jump to (content|main|navigation)|查看详情|查看更多|了解更多|"
    r"阅读更多|详情|更多|文档(链接)?|点击查看|详见(文档|链接)?)$", re.I)
# 补全到的标题其实是文档指南页（说明该链接已失效/被站点回退到默认文档），丢弃
_DOCISH_TITLE = re.compile(
    r"^(your first |quick\s?start|getting started|introduction|overview|"
    r"api reference|documentation|docs?\b|readme|authentication|hello world|"
    r"make your first|frequently asked|faq\b|error codes?|rate limits?|"
    r"pricing|contact us|sign in|log in)", re.I)



# 单条变更日志标题上限：官方公告常用一整句话作标题（如 Kimi 模型下线公告达 118
# 字），故放宽到 200；超出时按定长硬切并加省略号（省略号仅标示被截断，不试图避开句中）。
CHANGELOG_TITLE_MAX = 200


def _cap_changelog_title(title: str) -> str:
    """折叠空白并按 CHANGELOG_TITLE_MAX 截长，超长时以省略号收尾。"""
    title = re.sub(r"\s+", " ", title).strip()
    if len(title) > CHANGELOG_TITLE_MAX:
        return title[:CHANGELOG_TITLE_MAX - 1].rstrip() + "…"
    return title


def _is_date_only_title(title: str) -> bool:
    """整条标题就是日期 / 数字的（`2026 年 7 月 31 日`、`2026年9月`、`2026-07-31`）→ 不是标题。

    这类「标题」来自日期分节标题或目录锚点（MiniMax 发布说明的目录、Kimi 的月份分节），
    看着像动态、实际一条内容都没有。链接分支与 changelog 分支都要用，所以抽成一处 ——
    同一个判断分两处写迟早漂移（链接分支先加了这条守卫，changelog 分支漏了，
    于是 Kimi 的月份标题照旧进归档）。
    """
    return bool(re.fullmatch(r"[\d\s\-/.年月日]+", title or ""))


# 分节标题「**以日期开头、且日期之后还有条目名**」（小米 MiMo 更新日志：
# `<h2 id="2026-09-22-…">2026-09-22 MiMo-V2.6 系列发布</h2>`）。
# 与 `_is_date_only_title` 互补：那条判「整串只有日期」，这条判「日期 + 标题」。
# ⚠️ 必须要求**以日期开头**：否则 `时间-2026-09-10`（DeepSeek 中文页的锚点文本）
# 这类「前缀 + 日期」会被误当成条目名，把原本可用的正文首行标题顶掉。
_DATE_LEADING_HEADING = re.compile(
    r"^\s*20[2-3]\d\s*[-/年.]\s*\d{1,2}(?:\s*[-/月.]\s*\d{1,2})?\s*日?\s*\S")

# 表格表头 / 栏目名：本身是「标题」但零信息量。出现在把**表格表头当成正文首行**的
# 页面上（快手 StreamLake「产品更新公告」的正文就是一张表）。
# ⚠️ 表头是**一整行**，拍平后是「更新时间功能模块功能说明」这种拼接串，所以不能只做
# 整串精确匹配（那样一条都拦不住，实测就是这么漏的）—— 按词表逐词剥离，剥空即命中。
_TABLE_HEADER_WORDS = (
    "更新时间", "更新内容", "更新说明", "更新记录", "发布时间", "发布日期", "上线时间",
    "功能模块", "功能说明", "功能描述", "帮助文档", "文档链接",
    "模块", "说明", "备注", "序号", "类型", "名称", "详情", "链接",
)


def _is_table_header_title(title: str) -> bool:
    """标题是否只是**表格表头 / 栏目名**的拼接（`更新时间功能模块功能说明`）。"""
    t = re.sub(r"[\s\u200b]+", "", title or "")
    if not t:
        return False
    for word in _TABLE_HEADER_WORDS:
        t = t.replace(word, "")
    return not t


# RSS 标题实为「日期 + 栏目」的形式（DigitalOcean 发布记录：
# `17 September 2026 (postgresql, mysql)` / `2026 年 9 月 17 日（postgresql、mysql）`）。
_FEED_DATE_META_TITLE = re.compile(
    r"^\s*(?:"
    r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}"
    r"|\d{4}\s*[-/年.]\s*\d{1,2}\s*[-/月.]\s*\d{1,2}\s*日?"
    r"|\d{4}\s*[-/年.]\s*\d{1,2}\s*月?"
    r")\s*(?:[（(][^）)]*[）)])?\s*$",
    re.I)
# 纯 `vendor/model` 形态的模型 ID（PPIO 模型清单页的锚点：`qwen/qwen3-14b`）：
# 那是目录条目而不是动态，且标题本身没有任何可读信息。
_MODEL_ID_TITLE = re.compile(r"^[A-Za-z0-9][\w.\-]*(?:/[A-Za-z0-9][\w.\-]*)+$")


def _feed_title_from_description(title: str, desc: str,
                                 limit: int = 120) -> str:
    """RSS 标题是「日期 + 栏目」时，改用 <description> 的首句当标题。

    DigitalOcean 的发布记录 RSS 把标题写成 `17 September 2026 (postgresql, mysql)`，
    真正的变更说明在 description 里（「PostgreSQL Advanced Edition … are now
    generally available.」）。只取 <title> 会得到 100 条纯日期条目 ——
    看着像动态、实际一条内容都没有。取不到描述时原样返回，交给
    `_is_date_only_title()` 丢弃。
    """
    if not _FEED_DATE_META_TITLE.match(title or ""):
        return title
    text = html_mod.unescape(re.sub(r"<[^>]+>", " ", desc or ""))
    text = re.sub(r"[\u200b\s]+", " ", text).strip()
    if not text:
        return title
    m = re.search(r"^(.{12,}?[。.!?])(?:\s|$)", text)
    picked = (m.group(1) if m else text).strip(" -–|·•。.")
    if len(picked) > limit:
        picked = picked[:limit].rstrip() + "…"
    return picked if len(picked) >= 12 else title


# GitHub 提交式 feed 的标题就是 commit message（Groq 把 changelog 放在
# github.com/groq/groq-changelog，页面上的「RSS」指向 commits/main.atom）：
# `Add Kimi K2 0905 + Compound (#15)` / `chore: GitHub Terraform: …`。
_COMMIT_TITLE_SUFFIX = re.compile(r"\s*\(#\d+\)\s*$")
_COMMIT_PREFIX = re.compile(
    r"^(?:chore|fix|feat|docs|ci|refactor|test|style|build|perf|revert)"
    r"\s*[:：(]\s*", re.I)
# 剥掉前缀后仍然没有实质内容的维护性提交
_COMMIT_NOISE = re.compile(
    r"^(?:add|update|updates?)\s*(?:updates?|changelog)?$|^yay\b|^initial commit$|"
    r"^merge\b|^bump\b|^wip\b|^minor\b|^misc\b|^tweak", re.I)
# 仓库自身的维护提交（改 CI / 依赖 / 发布流程）：不是产品变更，不该进 changelog
_COMMIT_MAINT = re.compile(
    r"github terraform|\.github/|workflows?/|dependabot|renovate|stale\.ya?ml", re.I)


def _clean_commit_title(title: str) -> str:
    """整理 commit message 式标题；纯维护性提交返回空串（由调用方丢弃）。

    Groq 的变更日志托管在 GitHub 仓库，页面上那个「RSS」链接指向
    `github.com/groq/groq-changelog/commits/main.atom`，解析出来的「标题」是
    commit message（`add updates (#17)`、`yay first ever groq changelog entry (#1)`）。
    去掉 PR 编号与 conventional-commit 前缀后仍有内容的才留（如
    `Add prompt caching (#14)` → `Add prompt caching`）。
    """
    t = _COMMIT_TITLE_SUFFIX.sub("", title or "").strip()
    t = _COMMIT_PREFIX.sub("", t).strip()
    if not t or _COMMIT_NOISE.match(t) or _COMMIT_MAINT.search(t):
        return ""
    return t


def _enclosing_anchor_url(html: str, pos: int, base_url: str) -> str:
    """`pos` 处元素所处的 `<a href>` 绝对地址；标题没被链接包住就返回空串。

    卡片式列表页（MiniMax 研究频道实测）把整张卡片包进一个 `<a href="/blog/xxx">`，
    卡片标题 `<h3>` 就在其中。用「取 `pos` 之前最后一个 `<a href>`，且它与 `pos`
    之间没有 `</a>`」判断标题是否真的在链接内 —— 只看前一个 `<a>` 会把已经闭合的
    上一个卡片误当成当前卡片的链接。
    """
    if pos <= 0:
        return ""
    head = html[:pos]
    opens = list(re.finditer(r"<a\s[^>]*?href=[\"']([^\"']+)[\"']", head, re.I))
    if not opens:
        return ""
    last = opens[-1]
    if "</a>" in head[last.end():]:
        return ""
    href = html_mod.unescape(last.group(1)).strip()
    if not href or href.startswith("#"):
        return ""
    return urljoin(base_url, href)


#: `<script>` / `<style>` 的**内容**（不含标签本身）整体抹成等长空白。
#: 保留长度是关键：调用方仍按原串的偏移量定位标题与外层 `<a>`，抹完偏移不变。
_SCRIPT_BODY = re.compile(r"(<(?:script|style)\b[^>]*>)(.*?)(</(?:script|style)\s*>)",
                          re.S | re.I)


def _blank_script_bodies(html: str) -> str:
    """把 script/style 的正文抹成等长空白，偏移量保持不变。

    结构 6 靠「日期 + 紧邻标题」认条目，但页面里的日期未必是条目日期：JSON-LD 的
    `dateModified` 就是典型（MiniMax 研究频道实测——它紧跟着页面 `<h1>`，于是凭空
    造出一条标题为站名、日期等于**当天**的条目）。`dateModified` 每次站点重新构建都
    变，写进归档就是每天一条新条目、快照天天抖动，反复误触发 AI 复核。
    条目日期只可能出现在可见标记里（`<span>2026-08-13</span>`、`<time datetime=…>`），
    所以这里只让结构 6 的日期扫描忽略脚本正文。
    """
    return _SCRIPT_BODY.sub(lambda m: m.group(1) + " " * len(m.group(2)) + m.group(3), html)


def extract_changelog_sections(page: PageResult, max_items: int = 100) -> list[Article]:
    """从单页文档/变更日志中提取文章列表；按识别到的结构分派：
    Mintlify update-container、日期分节 + 子标题、日期分节 + 列表项、
    日期锚点标题、帮助中心表格行（带 <code> 模型 ID）、日期 + 相邻标题元素、
    表格行式发布记录。未命中任一结构时返回空列表。"""
    raw = page.raw or page.text
    if not raw:
        return []
    base_url = page.final_url or page.url
    articles: list[Article] = []
    seen: set[str] = set()

    def _clean_html_text(html_chunk: str) -> list[str]:
        s = re.sub(r"<(?:p|li|h[1-6]|div|br|tr)[^>]*>", "\n", html_chunk, flags=re.I)
        s = re.sub(r"<[^>]+>", "", s)
        lines = []
        for l in s.split("\n"):
            clean = re.sub(r"[\u200b\s]+", " ", l).strip(" \t\n-–|·•")
            if clean and len(clean) >= 3:
                lines.append(clean)
        return lines

    # 结构 1：Mintlify / BigModel 式 update-container（<div class="...update-container" id="2026-08-26">）
    if "update-container" in raw:
        matches = re.findall(
            r"<div[^>]+class=[\"'][^\"']*update-container[^\"']*[\"'][^>]+id=[\"']([^\"']+)[\"'][^>]*>(.*?)(?=<div[^>]+class=[\"'][^\"']*update-container|$)",
            raw, re.S
        )
        for hid, content in matches:
            dm = re.search(r"(\d{4})" + _DATE_SEP_YM + r"(\d{1,2})(?:" + _DATE_SEP_MD + r"(\d{1,2}))?", hid)
            norm_date = _drop_future_date(
                f"{dm.group(1)}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}" if dm and dm.group(3) else "")
            lines = _clean_html_text(content)
            title = lines[0] if lines else hid
            # 第一行是日期分节标题（`2026年9月` 这类**只写年月**的也算 —— 原先的判据
            # `\d{4}年\d{1,2}(月\d{1,2})?` 匹配不上它，于是 Kimi 的标题就停在月份上，
            # 归档 26 条里 24 条是「2026年9月」这种没有内容的月份名）。真标题在下一行。
            if _is_date_only_title(title):
                title = lines[1] if len(lines) > 1 else title
            url = f"{base_url.split('#')[0]}#{quote(hid)}"
            if url not in seen and len(title) >= 3:
                seen.add(url)
                articles.append(Article(title=_cap_changelog_title(title), url=url, date=norm_date, source="官方更新日志", stype=page.stype))
        if articles:
            return articles[:max_items]

    # 结构 4：**日期分节 + 子标题条目**（Kimi 平台发布记录：`<h2 id="2026年9月">2026年9月</h2>`
    # 之下是一串 `<h3>`，每个 h3 才是一条真条目 —— 如「🤖 Kimi 托管智能体（Hosted Agents）Beta 上线」）。
    # 不认这层结构时抓到的是**月份标题**（同结构 1 里踩过的坑），看着像动态、实际一条内容都没有。
    # 放在结构 2 之前：它更具体（要求「日期分节 + 更深的子标题」同时成立），
    # 而 Gemini / MiniMax / PPIO 那些日期标题下面是正文而不是子标题，不会命中。
    if not articles:
        heads = list(re.finditer(
            r"<(h[2-4])[^>]*id=[\"']([^\"']+)[\"'][^>]*>(.*?)</\1>", raw, re.S | re.I))
        sec_date, sec_level = "", 9
        rows4: list[Article] = []
        seen4: set[str] = set()
        for hm in heads:
            level = int(hm.group(1)[1])
            lines4 = _clean_html_text(hm.group(3))
            text = lines4[0] if lines4 else ""
            if not text:
                continue
            # 日期分节标题：`2026年9月` / `2026 年 9 月 17 日` / `2026-09-17` 都算
            dm4 = re.search(
                r"(20[2-3]\d)\s*[-/年.]\s*(\d{1,2})(?:\s*[-/月.]\s*(\d{1,2}))?", text)
            if dm4 and _is_date_only_title(text):
                sec_date = _drop_future_date(
                    f"{dm4.group(1)}-{int(dm4.group(2)):02d}-{int(dm4.group(3)):02d}" if dm4.group(3) else "")
                sec_level = level
                continue
            if level <= sec_level:
                # 与分节同级或更浅的非日期标题：该分节到此结束。不清掉 sec_date 的话，
                # 日期会渗进后面**无日期分节**下的子标题（抓出「2026-09-17｜功能总览」
                # 这类日期与内容错配的条目）。
                sec_date, sec_level = "", 9
                continue
            if sec_level == 9:
                continue
            url4 = f"{base_url.split('#')[0]}#{quote(hm.group(2))}"
            if url4 in seen4:
                continue
            seen4.add(url4)
            rows4.append(Article(title=_cap_changelog_title(text), url=url4, date=sec_date,
                                 source="官方更新日志", stype=page.stype))
        if len(rows4) >= 3:
            return rows4[:max_items]

    # 结构 5：**日期分节 + 列表项条目**（PPIO 发版记录：日期区间标题之下是一组 `<li>`，
    # 每个 li 的**第一个 `<strong>`** 才是条目名 —— 如「部分多模态模型计划下线」。
    # 只取到分节标题旁的栏目名（「模型调整 🔧」）没有信息量，等于把内容丢了。
    # 同样放在结构 2 之前：结构 2 会把这种页面按「一节一条」处理，只留下栏目名。
    if not articles:
        heads5 = list(re.finditer(
            r"<(h[2-4])[^>]*id=[\"']([^\"']+)[\"'][^>]*>(.*?)</\1>", raw, re.S | re.I))
        sec_date5 = ""
        rows5: list[Article] = []
        seen5: set[str] = set()
        for idx5, hm5 in enumerate(heads5):
            lines5 = _clean_html_text(hm5.group(3))
            text5 = lines5[0] if lines5 else ""
            dm5 = re.search(
                r"(20[2-3]\d)\s*[-/年.]\s*(\d{1,2})(?:\s*[-/月.]\s*(\d{1,2}))?", text5)
            if not (dm5 and _is_date_only_title(text5)):
                continue
            sec_date5 = _drop_future_date(
                f"{dm5.group(1)}-{int(dm5.group(2)):02d}-{int(dm5.group(3)):02d}" if dm5.group(3) else "")
            nxt = heads5[idx5 + 1].start() if idx5 + 1 < len(heads5) else len(raw)
            section = raw[hm5.end():nxt]
            for li_idx, li in enumerate(re.findall(r"<li[^>]*>(.*?)</li>", section, re.S | re.I)):
                strong5 = re.search(r"<strong[^>]*>(.*?)</strong>", li, re.S | re.I)
                title5 = re.sub(r"<[^>]+>", "", strong5.group(1)).strip() if strong5 else ""
                title5 = re.sub(r"[\u200b\s]+", " ", title5).strip(" \t\n-–|·•")
                if not title5 or _is_date_only_title(title5) or len(title5) < 4:
                    continue
                # 同一条公告的子要点也是 li：PPIO「Playground 支持 Function Call」
                # 之下还有「智能交互 ：在对话页面…」「三大优势 ： ⚡ 更强时效性」，
                # 特征是**纯中文短词 + <strong> 后紧跟分隔符**（真条目不会这样，
                # 它是「条目名 说明正文」）。不区分的话这些营销短语会各自变成一条。
                after5 = re.sub(r"<[^>]+>", "", li[strong5.end():]) if strong5 else ""
                after5 = re.sub(r"[\u200b\s]+", " ", after5).strip()
                if (len(title5) < 8 and not re.search(r"[A-Za-z0-9]", title5)
                        and re.match(r"^[：:—–\-|·]", after5)):
                    continue
                # li 没有自己的锚点，用「分节 id + 序号」合成一个稳定的 fragment，
                # 保证归档增量合并能认回同一条（改了就变成新增）。
                # **但那个 fragment 在页面上不存在** —— 浏览器找不到对应 id，点了不跳，
                # 只停在版本说明页顶（实测 Gemini `#10-06-2026-1` 不存在，真锚点只有
                # `#10-06-2026`）。所以身份与链接分成两个字段：
                #   url  = 合成 fragment（**身份**，台账 key / slug / 增量合并都认它）
                #   link = 分节 id 原样（**给人点的**；它是从 `<h2 id=…>` 实读的，
                #          页面上必然存在，落到对应日期分节）
                # 实测这类行有 158 条 / 5 个厂商，混用 URL 当身份当链接是根因。
                sec_anchor = f"{base_url.split('#')[0]}#{quote(hm5.group(2))}"
                url5 = f"{sec_anchor}-{li_idx + 1}"
                if url5 in seen5:
                    continue
                seen5.add(url5)
                rows5.append(Article(title=_cap_changelog_title(title5), url=url5,
                                     link=sec_anchor,
                                     date=sec_date5, source="官方更新日志", stype=page.stype))
        if len(rows5) >= 3:
            return rows5[:max_items]

    # 结构 2：标题日期锚点式变更日志（<h2/h3 id="2026...">）。
    # id 允许日期前有短前缀（如 DeepSeek 中文页 h2 id="时间-2026-09-10"），
    # 故不要求 id 以年份开头；年-月、月-日间的非数字分隔限 3 字符以内，
    # 避免把 model-2025-rc1 之类的版本号误解析成日期。
    date_id_pat = r"[^\"']*20[2-3]\d[^\"']*"
    matches_h = list(re.finditer(
        r"<(h[23])[^>]*id=[\"'](" + date_id_pat + r")[\"'][^>]*>(.*?)</\1>"
        r"(.*?)(?=<(?:h[23])[^>]*id=[\"']" + date_id_pat + r"|$)",
        raw, re.S
    ))
    for m in matches_h:
        hid = m.group(2)
        head_html = m.group(3)
        body = m.group(4)
        # id 里的日期有两种写法，都要认：
        #   YYYY-MM-DD / `2026 年 7 月 31 日`（DeepSeek、MiniMax…）
        #   **MM-DD-YYYY**（Mintlify 系文档站：Gemini API changelog 的 `id="09-17-2026"`）
        # 后者原先解析不出日期 → 下面 `if not norm_date: continue` 把条目**全部丢弃**
        # （实测那一页 113 个日期标题一条都没进来）。月份/日做范围校验，避免把
        # `model-2025-rc1` 这类版本号当日期。
        dm = re.search(r"(20[2-3]\d)\D{1,3}(\d{1,2})(?:\D{0,3}(\d{1,2}))?", hid)
        norm_date = ""
        if dm:
            norm_date = _drop_future_date(
                f"{dm.group(1)}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}" if dm.group(3) else "")
        else:
            dm2 = re.search(r"(?<!\d)(\d{1,2})\D{1,3}(\d{1,2})\D{1,3}(20[2-3]\d)(?!\d)", hid)
            if dm2 and 1 <= int(dm2.group(1)) <= 12 and 1 <= int(dm2.group(2)) <= 31:
                norm_date = _drop_future_date(
                    f"{dm2.group(3)}-{int(dm2.group(1)):02d}-{int(dm2.group(2)):02d}")

        # 标题三选一：分节标题自带条目名 > 卡片标题 > 正文首行
        head_lines = _clean_html_text(head_html)
        head_text = head_lines[0] if head_lines else ""
        # 检查卡片标题（MiniMax 等卡片式组件）
        card_m = re.search(r"data-component-part=[\"']card-title[\"'][^>]*>(.*?)</h[23]>", body, re.S)
        if card_m:
            model_name = re.sub(r"<[^>]+>", "", card_m.group(1)).strip(" \u200b\t\n")
            # 标题**只取名称**，卡片正文（data-component-part="card-content"）不再并进来：
            # 拼成的中位标题有 145 字，订阅列表里根本没法扫读；正文点进链接就能看到。
            title = model_name
        elif _DATE_LEADING_HEADING.match(head_text):
            # 分节标题本身就写着条目名时**直接用它** —— 比正文首行准得多。
            # 不认这一层时，标题会变成正文整段（实测小米 MiMo 抓成
            # 「mimo-v2.6-pro： 最强大的旗舰推理模型，全模态、超高性能、万亿参数的旗舰推理模型…」，
            # 其余几条则是没有信息量的「模型简介：」）。
            title = head_text
        else:
            lines = _clean_html_text(body)
            title = lines[0] if lines else hid
            # 同上：首行是日期分节标题时，真标题在下一行
            if _is_date_only_title(title):
                title = lines[1] if len(lines) > 1 else title

        # 正文首行只是**表格表头 / 栏目名**时，它不是标题 —— 跳过这一条，
        # 交给后面的表格结构处理。快手 StreamLake 的「产品更新公告」正文是表格，
        # 不拦的话归档里全是「更新时间功能模块功能说明」这种零信息条目。
        if _is_table_header_title(title):
            continue

        title = re.sub(r"[\u200b\s]+", " ", title).strip(" \t\n-–|·•")
        url = f"{base_url.split('#')[0]}#{quote(hid)}"
        # id 中年份可能只是版本号片段（如 model-2025-rc1）：解析不出完整
        # 年月的标题不是日期锚点，跳过
        if not norm_date and not (dm and not dm.group(3) and _is_date_only_title(head_text)):
            continue
        if url not in seen and len(title) >= 3:
            seen.add(url)
            articles.append(Article(title=_cap_changelog_title(title), url=url, date=norm_date, source="官方更新日志", stype=page.stype))

    # 结构 3：帮助中心表格行式动态（如阿里云百炼「模型上下架与更新」：
    # 每行 = 类型 | 时间(YYYY-MM-DD) | <code>模型ID</code> | 功能说明）。
    # 严格守卫：同行必须同时含 ISO 日期格与 <code> 模型 ID，且全页 ≥3 行
    # 才采用，避免在普通表格页上误报。
    if not articles:
        base_no_frag = base_url.split("#")[0]
        table_rows: list[Article] = []
        row_seen: set[str] = set()
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", raw, re.S | re.I):
            cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)
            if len(cells) < 3:
                continue
            date_m = re.search(r">((20[2-3]\d)-(\d{1,2})-(\d{1,2}))<", tr)
            code_m = re.search(r"<code[^>]*>(.*?)</code>", tr, re.S | re.I)
            if not date_m or not code_m:
                continue
            model_id = re.sub(r"<[^>]+>", "", code_m.group(1))
            model_id = re.sub(r"[​\s]+", "", model_id).strip("`")
            # 功能说明列既用于**校验这是一行真条目**（空说明的行多半是表头残留），
            # 也用来补全标题：整段拼进来太长，只取**首句**。
            desc = re.sub(r"<[^>]+>", "", cells[-1])
            desc = re.sub(r"[​\s]+", " ", desc).strip()
            if not model_id or not desc:
                continue
            norm_date = _drop_future_date(
                f"{int(date_m.group(2)):04d}-"
                f"{int(date_m.group(3)):02d}-{int(date_m.group(4)):02d}")
            # 标题只写模型 ID（`qwen3.8-max-0902`）没有任何信息量：补上说明的首句，
            # 既保留可检索的 ID，又让订阅列表能看出这是什么模型。
            first = re.split(r"[。！？!?]", desc, maxsplit=1)[0].strip()
            title = f"{model_id}：{first}" if first else model_id
            url = f"{base_no_frag}#{quote(model_id)}"
            if url in row_seen:  # 同一模型在多地域表格中重复出现
                continue
            row_seen.add(url)
            table_rows.append(Article(
                title=_cap_changelog_title(title), url=url, date=norm_date,
                source="官方更新日志", stype=page.stype))
        if len(table_rows) >= 3:
            articles = table_rows

    # 结构 7：**表格行式发布记录**（日期列 + 说明列）。
    # 腾讯混元「产品动态」、快手 StreamLake「产品更新公告」都是这种：一行一条更新，
    # 日期与说明各占一列。结构 3 同样处理表格，但它硬性要求行内有 `<code>` 模型 ID
    # （阿里云百炼那种「模型 ID + 功能说明」），这两家没有，于是认不出来。
    # 日期可能只写「8月14日」（无年份）—— 年份从最近的**月份分节标题**
    # （`<h3>发布时间：2026年8月</h3>`）取；取不到年份就丢弃该行，**不猜**。
    if not articles:
        month_marks: list[tuple[int, int]] = []
        for hm in re.finditer(r"<(h[1-4])[^>]*>(.*?)</\1>", raw, re.S | re.I):
            ht = re.sub(r"<[^>]+>", "", hm.group(2))
            ym = re.search(r"(20[2-3]\d)\s*[-/年.]\s*(\d{1,2})", ht)
            # 只认「年 + 月」的分节标题；含完整日期的是条目本身，不是分节
            if ym and not re.search(r"\d{1,2}\s*[-/月.]\s*\d{1,2}", ht):
                month_marks.append((hm.start(), int(ym.group(1))))
        rows7: list[Article] = []
        seen7: set[str] = set()
        for trm in re.finditer(r"<tr[^>]*>(.*?)</tr>", raw, re.S | re.I):
            cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", trm.group(1), re.S | re.I)
            if len(cells) < 2:
                continue
            plain = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).strip(" \u200b")
                     for c in cells]
            norm7 = ""
            for c in plain:
                full = re.search(
                    r"(20[2-3]\d)\s*[-/年.]\s*(\d{1,2})\s*[-/月.]\s*(\d{1,2})", c)
                if full:
                    norm7 = (f"{int(full.group(1)):04d}-{int(full.group(2)):02d}"
                             f"-{int(full.group(3)):02d}")
                    break
                md = re.fullmatch(r"(\d{1,2})\s*[-/月.]\s*(\d{1,2})\s*日?", c)
                if md and 1 <= int(md.group(1)) <= 12 and 1 <= int(md.group(2)) <= 31:
                    year7 = next((y for pos, y in reversed(month_marks)
                                  if pos < trm.start()), 0)
                    if year7:
                        norm7 = (f"{year7:04d}-{int(md.group(1)):02d}"
                                 f"-{int(md.group(2)):02d}")
                        break
            if not norm7:
                continue
            norm7 = _drop_future_date(norm7)
            if not norm7:
                continue
            # 说明列 = 最长的一列（日期列与「功能模块」这类短栏目名都被排除）
            body7 = [c for c in plain
                     if len(c) >= 10 and not re.fullmatch(r"[\d\s\-/月.日]+", c)]
            if not body7:
                continue
            first7 = re.split(r"[。！？!?]", max(body7, key=len), maxsplit=1)[0].strip()
            if len(first7) < 8:
                continue
            url7 = f"{base_url.split('#')[0]}#{quote('t' + norm7 + '-' + str(len(rows7)))}"
            if url7 in seen7:
                continue
            seen7.add(url7)
            rows7.append(Article(title=_cap_changelog_title(first7), url=url7,
                                 date=norm7, source="官方更新日志", stype=page.stype))
        # 同结构 6：规则较宽，至少 3 条才认，免得在普通表格页上误报
        if len(rows7) >= 3:
            articles = rows7

    # 结构 6：**日期 + 其后相邻的标题元素**构成的发布记录。
    # 商汤「发布动态」：`<p><code>2025.07.23</code></p>` 之后紧跟
    # `<h2 id="模型更新…">【模型更新】发布最新版本日日新-融合模态模型…</h2>`
    # （注意 h2 出现在 `<h3>release-202507</h3>` 分节**之后**，层级是倒的，所以
    # 「日期分节 + 更深子标题」的结构 4 认不出来）；
    # 这类页面前几个结构全部落空（结构 3 还要求表格里有 `<code>` 模型 ID）。
    if not articles:
        rows6: list[Article] = []
        seen6: set[str] = set()
        # 日期只在可见标记里找：脚本正文（JSON-LD dateModified、RSC flight 数据等）
        # 里的日期不是条目日期，见 _blank_script_bodies。抹白后偏移不变，下面的
        # 标题定位与 _enclosing_anchor_url 仍按原串偏移取值。
        scan6 = _blank_script_bodies(raw)
        for dm in _INLINE_DATE_RE.finditer(scan6):
            # 日期之后 2000 字符内最近的标题元素 —— 再远就不是同一条了
            hm = re.search(r"<(h[1-4])([^>]*)>(.*?)</\1>", scan6[dm.end():dm.end() + 2000],
                           re.S | re.I)
            if not hm:
                continue
            # 同一标题前有多个日期时只认最近的一处。上一条正文里的生效日
            # 也可能落在 2000 字符内，不能先占住标题、让真正的发布日期被 seen6 丢掉
            # （SiliconFlow 的 11/03 公告曾因此被标成 11/10，从当日索引里消失）。
            # 这也合并了 <time datetime="…">日期文字</time> 的两份日期；按标题关联，
            # 不用字符间距猜重复，以免相邻两条真公告的日期也被 60 字符阈值吃掉。
            if _INLINE_DATE_RE.search(scan6, dm.end(), dm.end() + hm.start()):
                continue
            norm6 = _drop_future_date(normalize_feed_date(dm.group(0)))
            if not norm6:
                continue
            attrs6, inner6 = hm.group(2), hm.group(3)
            title6 = html_mod.unescape(re.sub(r"<[^>]+>", "", inner6))
            title6 = re.sub(r"[\u200b\s]+", " ", title6).strip(" \t\n-–|·•")
            # 标题必须像条目名：够长、且不是又一个日期（`2026年8月` 这类分节标题）
            if len(title6) < 8 or _is_date_only_title(title6):
                continue
            idm6 = re.search(r"id=[\"']([^\"']+)[\"']", attrs6)
            url6 = ""
            if not idm6:
                # 标题**没有 id** 时才合成 `d-<日期>-<序号>` 锚点。但卡片式列表页往往把
                # 整张卡片包进 `<a href="/blog/xxx">`，标题就坐在一条真实文章链接里 ——
                # 合成锚点指回列表页本身，正文抓取会拿到整页目录（MiniMax 研究频道
                # 实测 8 条全指向 `/blog#d-…`，点进去是列表页）。deepseek/x.ai/claude
                # 早已按「只留规范直链」同一口径处理，这里在源头给出直链，
                # 别留给下游 _dedup_same_title 再折叠。
                real6 = _enclosing_anchor_url(raw, dm.end() + hm.start(), base_url)
                if real6 and _same_site(real6, base_url) \
                        and not urlparse(real6).fragment.strip():
                    url6 = real6
            if not url6:
                frag6 = idm6.group(1) if idm6 else f"d-{norm6}-{len(rows6)}"
                url6 = f"{base_url.split('#')[0]}#{quote(frag6)}"
            if url6 in seen6:
                continue
            seen6.add(url6)
            rows6.append(Article(title=_cap_changelog_title(title6), url=url6,
                                 date=norm6, source="官方更新日志", stype=page.stype))
        # 至少 3 条才认 —— 这条规则很宽（任何「日期 + 标题」都算），
        # 没有这个下限就会在普通文档页上误报出一两条假条目。
        if len(rows6) >= 3:
            articles = rows6

    return articles[:max_items]


def _scoped_link_dates(raw_html: str, base: str) -> dict[str, set[str]]:
    """Bind dates to their own anchor or a single-article card, never a neighbor.

    Strict date-only labels and time[datetime] are accepted. Reading-time
    suffixes are allowed, prose and modified-date labels are not. Duplicate
    cards contribute evidence for the same normalized URL.
    """
    import fulltext as ft
    tree = ft._TreeBuilder()
    try:
        tree.feed(raw_html or "")
    except Exception:
        return {}
    dates_by_key = {}

    def article_key(node):
        if node.tag != "a" or not node.attrs.get("href"):
            return ""
        url = urljoin(base, node.attrs["href"])
        path = urlparse(url).path or "/"
        if (not _same_site(url, base) or _BAD_ARTICLE_PATH.search(path)
                or _SECTION_ROOT.fullmatch(path) or _CATEGORY_PAGE.fullmatch(path)
                or not _ARTICLE_PATH_HINTS.search(path)):
            return ""
        return _article_key(url)

    def date_label(node):
        classes = (node.attrs.get("class") or "").lower()
        props = (node.attrs.get("itemprop") or "") + " " + (node.attrs.get("property") or "")
        if "dateModified" in props or re.search(r"(?:^|[\s_-])(?:updated|modified)(?:$|[\s_-])", classes):
            return ""
        if node.tag == "time":
            day = ft._publication_day(node.attrs.get("datetime") or "")
            if day:
                return day
        if node.tag not in {"time", "p", "span", "small", "div"}:
            return ""
        value = ft._text_of(node, include_skip=True).strip()
        if len(value) > 80:
            return ""
        value = re.sub(r"\s*[•·|]\s*\d+\s*(?:min(?:ute)?s?)?\s*read$", "", value, flags=re.I)
        return ft._publication_day(value, display=True)

    def walk(node):
        if (node.tag in {"nav", "aside", "script", "style", "template", "noscript", "svg"}
                or node.attrs.get("aria-hidden") == "true"):
            return set(), set()
        keys, days = set(), set()
        if key := article_key(node):
            keys.add(key)
        if day := date_label(node):
            days.add(day)
        for child in node.children:
            if isinstance(child, ft._Node):
                other_keys, other_days = walk(child)
                keys.update(other_keys)
                days.update(other_days)
        classes = (node.attrs.get("class") or "").lower()
        card = (node.tag in {"article", "li"}
                or (node.tag in {"div", "section"} and re.search(r"(?:\bcard\b|[_-]card|card[_-])", classes)))
        if len(keys) == 1 and (article_key(node) or card) and days:
            dates_by_key.setdefault(next(iter(keys)), set()).update(days)
        return keys, days
    walk(tree.root)
    return dates_by_key



_MD_HEAD_RE = re.compile(r"^(#{2,6})\s+(.*?)\s*#*\s*$")
_MD_ENTRY_RE = re.compile(r"^[A-Za-z]*\[([^\]]{3,})\]\(#([^)]*)\)")
_MD_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_MD_DATE_DATED = re.compile(
    rf"^(?:20\d{{2}}[-/.年]\s*\d{{1,2}}[-/.月]\s*\d{{1,2}}日?"
    rf"|{_MD_MONTH}\s+\d{{1,2}},?\s+20\d{{2}}"
    rf"|\d{{1,2}}\s+(?:st|nd|rd|thin|th)?\s*{_MD_MONTH}\.?,?\s+20\d{{2}})\s*$", re.I)
_MD_DATE_YEARLESS = re.compile(rf"^({_MD_MONTH})\s+(\d{{1,2}})(?:st|nd|rd|th)?$|^\d{{1,2}}\s+{_MD_MONTH}$",
                               re.I)


def _md_changelog_sections(raw: str, today: str | None = None):
    """Parse individual Markdown entries with an exact dated section and anchor.

    Shared by the index crawler and full-text reader; fenced examples never
    supply dates or headings, and duplicate anchors remain visible to callers.
    """
    from fulltext import _visible_lines
    today = today or datetime.now().strftime("%Y-%m-%d")
    lines = raw.splitlines()
    visible = _visible_lines(lines)
    # The source lists sections newest first. Infer the year of a shorthand
    # date only from the next older explicit or already anchored section.
    # Otherwise retain the entry with an unknown date.
    dated_sections = {}
    older_day = ""
    for i in range(len(lines) - 1, -1, -1):
        if not visible[i]:
            continue
        text = lines[i].strip()
        if _MD_DATE_DATED.match(text):
            older_day = _drop_future_date(normalize_feed_date(text))
            dated_sections[i] = older_day
        elif ym := _MD_DATE_YEARLESS.match(text):
            month_txt, day = (ym.group(1), int(ym.group(2))) if ym.group(1) else (text.split()[1], int(text.split()[0]))
            month = _MONTHS.get(month_txt[:3].lower())
            resolved = ""
            if older_day and month:
                year = int(older_day[:4])
                if (month, day) < (int(older_day[5:7]), int(older_day[8:10])):
                    year += 1
                candidate = _ymd_or_empty(year, month, day)
                if candidate and candidate <= today:
                    resolved = candidate
            dated_sections[i] = resolved
            older_day = resolved
    entries = []
    cur = ""
    have_section = False
    for i, line in enumerate(lines):
        if not visible[i]:
            continue
        if i in dated_sections:
            cur = dated_sections[i]
            have_section = True
            continue
        hm = _MD_HEAD_RE.match(line.strip())
        if not hm:
            continue
        em = _MD_ENTRY_RE.match(hm.group(2).strip())
        if em and have_section and len(em.group(1).strip()) >= 3:
            entries.append((i, cur, em.group(1).strip(), em.group(2)))
    boundaries = sorted(set(dated_sections) | {entry[0] for entry in entries})
    ends = {i: j for i, j in zip(boundaries, boundaries[1:] + [len(lines)])}
    for begin, day, title, anchor in entries:
        body = "\n".join(lines[begin + 1:ends[begin]]).strip()
        body = re.sub(r"\n(?:[ \t]*\n)*---[ \t]*$", "", body).strip()
        yield day, title, anchor, body


def extract_md_changelog(raw: str, base_url: str, stype: str = "changelog",
                         max_items: int = 100, today: str | None = None) -> list[Article]:
    """纯 Markdown 变更日志（Mintlify 文档站 `.md` 端点，实测 groq console changelog.md）。

    页面形态：`---` 分隔 + 日期行 + 多条 `### 分类[标题](#锚点)`。最新分节的日期行
    **省略年份**（`Apr 18`）——仅根据倒序相邻明确年份分节推导，不依赖巡检当天年份；
    缺失证据保留条目、日期留空。条目不足 3 条不认（规则宽，防普通 md 文档误报）。
    """
    today = today or datetime.now().strftime("%Y-%m-%d")
    rows: list[Article] = []
    seen: dict[str, tuple[str, str]] = {}

    for cur, title, anchor, _body in _md_changelog_sections(raw, today):
        url = f"{base_url.split('#')[0]}#{quote(anchor or title)}"
        if url in seen:
            if seen[url] != (cur, title):
                previous_day, previous_title = seen[url]
                print(f"  [source-anchor-conflict] {url}: {previous_day or '?'} {previous_title} vs {cur or '?'} {title}; keep the established first URL, require distinct official source evidence for the other event.")
            continue
        seen[url] = (cur, title)
        rows.append(Article(title=_cap_changelog_title(title), url=url,
                            date=cur, source="官方更新日志", stype=stype))
        if len(rows) >= max_items:
            break
    return rows if len(rows) >= 3 else []



def _poolside_articles(raw: str, base: str, stype: str, max_items: int) -> list[Article]:
    parser = PageParser(base)
    parser.feed(raw)
    parser.close()
    cards = {}
    dates_by_key = _scoped_link_dates(raw, base)
    for (url, _), heading in zip(parser.links, parser.link_headings):
        parsed = urlparse(url)
        if (not heading or not _same_site(url, base) or parsed.fragment
                or not re.fullmatch(r"/(?:blog|vision)/[^/]+/?", parsed.path)):
            continue
        key = _article_key(url)
        cards.setdefault(key, (heading, url))
    articles = []
    for key, (title, url) in cards.items():
        days = dates_by_key.get(key, set())
        day = _drop_future_date(next(iter(days))) if len(days) == 1 else ""
        articles.append(Article(title=title, url=url, date=day,
                                source="官方页面文章列表", stype=stype))
    return sorted(articles, key=lambda a: a.date, reverse=True)[:max_items]


def extract_anchored_date_markdown(raw: str, canonical: str, stype: str,
                                   max_items: int = 100) -> list[Article]:
    """A static release log with explicit Markdown heading IDs and dates.

    Bind the publication date to the heading, not the ID (older IDs can
    contain typos or two-digit years). Retain the literal official ID; never
    manufacture an anchor or turn nested headings into separate articles.
    """
    rows: list[Article] = []
    seen: set[str] = set()
    for match in re.finditer(r"(?m)^##[ \t]+([^\n{}]+?)[ \t]+\{#([a-zA-Z0-9-]+)\}[ \t]*$", raw):
        heading, anchor = match.groups()
        day = ""
        for fmt in ("%B %d, %Y", "%B %d %Y"):
            try:
                day = datetime.strptime(heading.strip(), fmt).strftime("%Y-%m-%d")
                break
            except ValueError:
                pass
        if not day or anchor in seen:
            continue
        seen.add(anchor)
        rows.append(Article(title=f"Gemini API release notes — {heading.strip()}",
                            url=f"{canonical}#{anchor}", date=day,
                            source="官方 Markdown 更新日志", stype=stype))
        if len(rows) >= max_items:
            break
    return rows


def extract_articles_from_page(page: PageResult, max_items: int = 8) -> list[Article]:
    """
    从已抓取的博客 / 更新页 HTML 链接中启发式提取文章条目（无 RSS 时的兜底）：
    1) 先尝试从单页文档站的更新日志结构中提取（见 extract_changelog_sections）；
    2) 提取不到时，从 HTML 链接中启发式提取独立文章页面。
    """
    if not page.ok:
        return []
    raw = page.raw or page.text or ""
    base = page.final_url or page.url
    if (urlparse(base).hostname in {"poolside.ai", "www.poolside.ai"}
            and urlparse(base).path.rstrip("/") == "/blog" and page.raw):
        return _poolside_articles(page.raw, base, page.stype, max_items)
    if (page.stype == "changelog" and base == "https://aistudio.google.com/docs/changelog.md"):
        return extract_anchored_date_markdown(raw, "https://aistudio.google.com/docs/changelog",
                                              page.stype, max_items=max_items)
    # 纯 Markdown（docs 站 .md 端点，可能以 front-matter `---` 开头）：
    # HTML 结构全部依赖标签，这里走独立分支
    head = raw.lstrip()[:800].lower()
    if head.startswith(("#", "---")) and "<html" not in head \
            and re.search(r"(?m)^#{2,3} ", raw[:4000]):
        return extract_md_changelog(raw, page.final_url or page.url,
                                    stype=page.stype, max_items=100)[:max_items] \
            if (page.stype or "") in NEWS_TYPES else []
    card_dates = _scoped_link_dates(page.raw or "", base)
    # Actual dated article cards are stronger evidence than a page-wide
    # heading pattern (e.g. the Hugging Face blog index). Real changelogs
    # still use their anchored section structure.
    if not card_dates or page.stype in STRUCTURED_NEWS_TYPES:
        sections = extract_changelog_sections(page, max_items=max_items)
        if len(sections) >= 2:
            return sections

    if not page.links:
        return []
    base = page.final_url or page.url
    articles: list[Article] = []
    seen: set[str] = set()
    by_norm: dict[str, Article] = {}
    seen_titles: set[tuple[str, str]] = set()
    # 长度不一致说明两个列表失配（未来若有人只改一处赋值就会这样）。此时**整体不用**
    # 标题列表、退回原来的锚文本逻辑 —— 宁可少修几条，也不要错位取到别人的标题。
    headings_aligned = page.link_headings if len(page.link_headings) == len(page.links) else []
    for link_idx, (url, anchor) in enumerate(page.links):
        if not url or not url.startswith("http") or not _same_site(url, base):
            continue
        try:
            path = urlparse(url).path or "/"
        except Exception:
            continue
        if _BAD_ARTICLE_PATH.search(path) or _SECTION_ROOT.fullmatch(path):
            continue
        if _CATEGORY_PAGE.fullmatch(path):
            continue
        if not _ARTICLE_PATH_HINTS.search(path):
            continue
        # 卡片式列表页（通义更新日志、MiniMax 发布说明、x.ai/news）把整张卡片包进一个
        # <a>，拍平后的锚文本 = 「标题 + 整段描述」粘成一串（实测通义 100%、xAI 37%、
        # MiniMax 30% 的条目如此）。解析时另存了锚内标题元素（h1-h6）的文本，有就优先用
        # —— 这是结构信息，比事后按标点猜标题可靠。
        # 但标题元素可能过短（如 "Grok 4.6"，会被下面的长度下限滤掉），此时仍退回锚文本，
        # 免得反而把条目丢掉。
        heading = headings_aligned[link_idx] if link_idx < len(headings_aligned) else ""
        # A structurally identified SpaceXSI model name may be short ("Grok 4").
        # Accept it only with the same article's explicit date, not arbitrary nav links.
        news_host = urlparse(base).hostname
        xai_heading = bool(heading and news_host in {"spacexsi.com", "grok.com"}
                           and _xai_news_path(url, news_host)
                           and len(card_dates.get(_article_key(url), set())) == 1)
        source_text = heading if len(heading) >= 10 or xai_heading else (anchor or "")
        title = html_mod.unescape(re.sub(r"\s+", " ", source_text)).strip()
        date = ""
        # DeepSeek 更新日志：URL slug 即日期（/news/news260813 -> 2026-08-13）
        slug_m = re.search(r"/news/news(\d{2})(\d{2})(\d{2})", path, re.I)
        if slug_m:
            date = f"20{slug_m.group(1)}-{slug_m.group(2)}-{slug_m.group(3)}"
        scoped = card_dates.get(_article_key(url), set())
        if not date and len(scoped) == 1:
            date = next(iter(scoped))
        # Grok's featured cards are in the HTML header, with a date span
        # immediately before the real heading. Fulltext deliberately skips header
        # prose, so bind this explicit date only to the same anchor's title prefix.
        if not date and not scoped and news_host == "grok.com" and heading and _xai_news_path(url, news_host):
            prefix, separator, _ = (anchor or "").partition(heading)
            days = {normalize_feed_date(m.group(1)) for m in _INLINE_DATE_RE.finditer(prefix)} if separator else set()
            days.discard("")
            if len(days) == 1:
                date = next(iter(days))
        dm = _INLINE_DATE_RE.search(title)
        if dm:
            if not scoped:
                date = date or normalize_feed_date(dm.group(1))
            title = (title[:dm.start()] + " " + title[dm.end():]).strip(" -–|·•\t")
        date = _drop_future_date(date)
        # 剥掉粘连的栏目名 / 作者名（"PartnershipGroq Among..." -> "Groq Among..."）
        title = _strip_glued_label(title)
        title = re.sub(r"\s+", " ", title).strip(" -–|·•")
        if (len(title) < 10 and not xai_heading) or len(title) > 200:
            continue
        # 整条标题就是日期 / 数字的，不是标题 —— 日期分节 / 目录锚点长啥样见 _DATE_SEP 注释。
        # 只写年月的（`2026 年 4 月`）没有「日」，靠上面的 _INLINE_DATE_RE 剥不干净，这里兜住。
        if _is_date_only_title(title):
            continue
        # 纯模型 ID 形态的锚点（PPIO 模型清单页的 `qwen/qwen3-14b`）是目录条目，丢弃
        if _MODEL_ID_TITLE.match(title):
            continue
        if CTA_NAV.match(title) or NAV_CONCAT.match(title):
            continue
        if not re.search(r"[A-Za-z一-鿿]", title) or title.count("/") >= 3:
            continue
        # 无日期的英文标题需更像标题（首字母大写或含数字），过滤
        # "our latest models" / "jump to content" 这类小写导航残句
        if not date and not re.search(r"[一-鿿]", title):
            if len(title) < 15 or not (title[0].isupper() or re.search(r"[0-9]", title)):
                continue
        norm = _norm_url(url)
        # 单页文档站（如 PPIO 公告页）每条公告是同页 #锚点；_norm_url 会去掉
        # fragment，须把 fragment 纳入去重键，否则同页锚点全被折叠成一个 URL 丢弃
        frag = urlparse(url).fragment.strip().lower()
        if frag:
            norm = norm + "#" + frag
        if norm in seen:
            # 同一个 URL 常在一页里出现两次：首屏 hero 卡片（标题短、无日期）与下方
            # 列表卡片（标题带摘要、有日期）。保留先出现的（标题更干净），但把后来
            # 出现的日期补上 —— 日期决定归档与 RSS 的排序，丢了就再也拿不回来。
            # 实测 cohere 博客页因此有 9 条本可带日期的条目退化成无日期。
            kept = by_norm.get(norm)
            if kept is not None and not kept.date and date:
                kept.date = date
            continue
        # 同页锚点常带 -2/-3 后缀重复同一标题（PPIO 每条公告出现 5 次），按标题去重
        # The date may have been stripped from a changelog title. Distinct
        # dates are distinct entries even when their remaining titles match.
        title_key = (re.sub(r"\s+", "", title).lower(), date)
        if title_key in seen_titles:
            continue
        seen.add(norm)
        seen_titles.add(title_key)
        art = Article(
            title=title, url=url, date=date,
            source="官方页面文章列表", stype=page.stype)
        articles.append(art)
        by_norm[norm] = art
        if len(articles) >= max_items:
            break
    return articles


# ---------------------------------------------------------------------------
# 动态条目不再做「情报过滤」
#
# 此前这里按标题词表剔除客户案例 / 公司新闻 / 营销 / 教程 / 研究论文，只留
# 「看起来像模型发布或 API 变更」的条目（按厂商配信号组，整段已删除）。
# 用户 2026-10-10 定：**这些都是厂商官方发布的内容，本来就该收录**，不再剔除。
#
# 这套判据是编辑口味而不是正确性判断，而且按标题措辞判断本来就不稳 —— 实测它把
# Gemini 版本说明 40 条里的 27 条判成非情报，含「Gemini Robotics ER 2 公开预览版」、
# 「Antigravity Agent 09-2026」、「文件搜索」这些正是本仓库该收录的东西；更糟的是
# 被剔的条目永远进不了 all_news_articles，也就永远不会被重新发现。
#
# 「不是一篇文章」的**正确性**判据仍在别处守着（日期当标题、栏目名当标题、通用锚文本、
# 表格表头、已废弃源前缀），那些是事实判断，与编辑口味无关。



# 已废弃的新闻源：这些 URL 前缀下的条目**不再保留**（含历史归档）。
# 归档是「增量合并、只增不减」的 —— 从 yaml 删掉一个源之后，它的历史条目会一直留在
# `llm-news/*.md` 与单厂商 feed 里，所以这里做一次收口。**新抓取的条目也一并挡掉。**
RETIRED_NEWS_URL_PREFIXES: tuple[str, ...] = (
    # Bedrock 改收独立博文，旧文档更新分条不再当作文章。
    "https://docs.aws.amazon.com/bedrock/latest/userguide/bedrock-ug-doc-history.html#rss-",
    # Google Cloud 的通用 AI 博客（Gartner 魔力象限、印度板球转播、I/O 大会速览…）：
    # 不是 Gemini 的内容，且条目全无日期。该源已于 2026-09-18 从 yaml 移除，
    # 这里清理它的历史残留（实测 11 条）。
    "https://cloud.google.com/blog/products/",
    # 下面四家按「聚合第三方模型的平台不汇聚」的判据，已于 2026-09-22 从 yaml 删掉
    # News 源（baseten 35% 模型相关、modal 16%、ppio 纯聚合、digitalocean 100 条
    # 含模型名 0 条）。它们的归档已被 `write_news_archives` 的 `clean_removed` 清掉
    # （2026-09-23 巡检后 `articles.json` 里这四家均为 0 条）。这里再挡一道是**双保险**：
    # 厂商本体仍留在总表里，万一将来某个源被重新发现、或归档被手工恢复，
    # 条目也不会重新混进 News 端。
    "https://www.baseten.co/",
    "https://modal.com/",
    "https://ppio.com/",
    "https://docs.digitalocean.com/",
    # 阿里云百炼「新发布模型」变更日志：同一条判据（聚合第三方模型的平台不汇聚），
    # 2026-09-30 从 yaml 移除，改用千问官方动态接口（见 llm-intel.yaml 的 research 源）。
    # 实测 109 条里 68 条是第三方模型上架（GLM-5.3 / Kimi-K3 / DeepSeek-V4.1 / 可灵 /
    # Vidu / PixVerse…），含「免费/限免」「下线」「价格/计费」的各 0 条；模型发布雷达里
    # aliyun_qwen 的 94 条有 55 条是第三方模型挂在「通义千问 Qwen」名下（错归属）。
    # 同厂商的 `first-api-call-to-qwen`（first_call_docs，情报页）路径不同，不受影响。
    "https://help.aliyun.com/zh/model-studio/newly-released-models",
    # 内容复核确认「不是文章」的个别条目（非整源退役，而是这两条本身无正文/是表单）：
    #   - poolside 博客列表里的 “Announcements” 是**栏目卡片**（不是某篇帖子），抽出来
    #     正文 0 字（index_page）。整档其它 `#d-` 卡片都是真帖子，只挡这一条。
    #   - openai `Stargate Infrastructure` 是 `/form/` 询价表单页，压根不是 news 文章。
    # 巡检每天从列表页重新解析会把它们再灌回来，故登记前缀（含锚点 id）一并挡掉。
    "https://poolside.ai/blog#d-2025-07-17-17",
    "https://openai.com/form/stargate-infrastructure",
    # 腾讯云文档「混元大模型产品动态」（1729/97765）：2026-11-21 从 yaml 移除，改用
    # 混元官网 research 页背后的官方接口（见 llm-intel.yaml 的 research 源）。那页是
    # **一张表**（日期列 + 一段发布说明），抽出来的条目是「1. 适用场景：AI 数字分身…」
    # 这种表格碎片：95 条里大量重复、最新停在 2026-06-22 —— 混元迁 TokenHub 后旧平台
    # 只留迁移公告，官网 research 才是带日期的真动态（14 篇，含 Hy4 flash 的 API 价目）。
    # ⚠️ 同厂商的计费页（97731）与 TokenHub 说明（111007）是情报页，路径不同，不受影响。
    "https://cloud.tencent.com/document/product/1729/97765",
    # 月之暗面 Kimi 开放平台「更新日志」（platform.kimi.com/docs/changelog）：2026-11-21
    # 从 yaml 移除，改用官网研究博客（见 llm-intel.yaml 的 blog 源）。那页是 API 变更记录，
    # 卡片锚文本把「标题 + 整段说明」粘成一串（27 条里 22 条标题 100+ 字）。
    # ⚠️ 同厂商的账号/模型/定价文档是另外几个路径（docs/guide、docs/models、docs/pricing），
    # 属情报页，不受这条前缀影响。
    "https://platform.kimi.com/docs/changelog",
    # 商汤 SenseCore「模型服务发布记录」：2026-11-21 从 yaml 移除，改用官网新闻中心
    # （见 llm-intel.yaml 的 news 源）。这条线最新一条停在 2025-07-23 —— 落后 16 个月，
    # 商汤的模型发布/合作动态都发在 www.sensetime.com/cn/news。
    "https://www.sensecore.cn/help/docs/model-as-a-service/nova/release",
    # 美团 LongCat 平台 ChangeLog：2026-11-21 从 yaml 移除，改用官网首页「最新研究」的
    # 文章卡（见 llm-intel.yaml 的 news 源）。旧源自带的 15 条是同一页上的版本锚点，
    # 不是文章；Token Pack / 按量计费两个文档是不同路径，属情报页，不受影响。
    "https://longcat.chat/platform/docs/zh/ChangeLog.html",
)


# Claude 的旧博客入口会跳到资源目录；语言切换和栏目页不是文章。
# 完整匹配路径，保留同一语言下带文章 slug 的真实详情页。
_CLAUDE_ARTICLE_INDEX_URL = re.compile(
    r"https?://claude\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?"
    r"(?:blog|resources/articles|blog-category/[a-z0-9-]+)/?(?:[?#].*)?",
    re.IGNORECASE,
)


def _is_retired_news_url(url: str) -> bool:
    """URL 是否属于已废弃的新闻源或已确认的非文章入口。"""
    value = url or ""
    parsed = urlparse(value)
    # DeepSeek exposes a raw Markdown representation of every news page.
    # It is a format alternate, not a second news article.
    deepseek_markdown = (parsed.hostname == "api-docs.deepseek.com"
                         and bool(re.fullmatch(r"/(?:zh-cn/)?news/news[0-9]+\.md", parsed.path)))
    return (deepseek_markdown or bool(_CLAUDE_ARTICLE_INDEX_URL.fullmatch(value))
            or any(value.startswith(p) for p in RETIRED_NEWS_URL_PREFIXES))


_SENSENOVA_NEWS_HISTORY = {
    "looped-mm-di-t-scaling",  # Looped MMDiT 技术博客
    "sensenova-u1-infographics-20260917-1154",  # U1 信息图模型权重与训练代码
    "sensenova-skills-office-ppt-20260917-1049",  # 开源 SenseNova-Skills
    "51170548",  # NEO-unify 技术报告
    "51170250",  # NEO 架构发布与开源
    "51170214",  # Puffin 空间推理论文
    "51169920",  # Claude API 迁移体验包
    "51169448",  # 声网云市场新增 API 接入
}
_SENSENOVA_NEWS_PRODUCT = re.compile(r"SenseNova|日日新", re.I)
_SENSENOVA_NEWS_UPDATE = re.compile(
    r"开源|技术报告|技术博客|正式版|开放(?:体验|商用|测试)|公测|内测|"
    r"全新升级|(?:增强|预览)版|"
    r"(?:发布|推出|上架|上线|下架|退役|停服)\s*[「“]?(?:SenseNova|日日新)|"
    r"(?:SenseNova|日日新)[^，。！？：；]{0,28}(?:发布|推出|上架|下架|退役|停服)|"
    r"API.{0,16}(?:上线|接入|开放|更新|升级|下线|迁移)|"
    r"免费(?:额度|体验|调用|版)|限(?:时免费|免)|计费|降价", re.I)
_SENSENOVA_PLAN = re.compile(r"Token\s+Plan", re.I)
_SENSENOVA_PLAN_UPDATE = re.compile(
    r"开放|接入|上线|下线|新增|升级|再进化|调整|免费|限免|额度|计费|降价|停服")
_SENSENOVA_FREE_MODELS = re.compile(
    r"(?:商汤大装置|SenseCore).*(?:模型|DeepSeek|推理).*(?:免费|限免)", re.I)


def _keeps_sensenova_news(title: str, url: str) -> bool:
    """日日新动态收录模型、技术和开发者服务更新。"""
    parts = urlparse(url)
    if (parts.hostname not in {"www.sensetime.com", "sensetime.com"}
            or parts.fragment or not re.fullmatch(r"/cn/news/[^/]+/?", parts.path)):
        return False
    slug = parts.path.rstrip("/").rsplit("/", 1)[-1]
    return bool(
        slug in _SENSENOVA_NEWS_HISTORY
        or (_SENSENOVA_NEWS_PRODUCT.search(title) and _SENSENOVA_NEWS_UPDATE.search(title))
        or (_SENSENOVA_PLAN.search(title) and _SENSENOVA_PLAN_UPDATE.search(title))
        or _SENSENOVA_FREE_MODELS.search(title)
    )


def articles_from_sitemap(page: PageResult, session: requests.Session,
                          delay: float = 0.0,
                          timeout: tuple[float, float] = (8.0, 20.0)) -> list[Article]:
    """Explicit article sitemap is discovery only: never use lastmod as publication date."""
    prefix = page.article_path_prefix
    origin = urlparse(page.final_url or page.url)
    if not page.ok or not prefix.startswith("/") or not prefix.endswith("/"):
        return []
    try:
        root = ET.fromstring(page.raw)
    except ET.ParseError:
        return []
    if root.tag.rsplit("}", 1)[-1] != "urlset":
        return []
    candidates: list[str] = []
    for node in root:
        loc = next((c.text or "" for c in node if c.tag.rsplit("}", 1)[-1] == "loc"), "").strip()
        target = urlparse(loc)
        if (target.scheme, target.netloc) != (origin.scheme, origin.netloc):
            continue
        if (target.query or target.fragment or not target.path.startswith(prefix)
                or not target.path[len(prefix):].strip("/")
                or "/" in target.path[len(prefix):].strip("/")):
            continue
        if loc not in candidates:
            candidates.append(loc)
    articles: list[Article] = []
    for url in candidates[:100]:
        try:
            resp = session.get(url, headers=request_headers(url),
                               timeout=timeout, allow_redirects=False)
            # External redirects and generic landing pages are not publisher articles.
            if resp.status_code != 200 or _norm_url(resp.url) != _norm_url(url):
                continue
            if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "ascii"):
                resp.encoding = resp.apparent_encoding or resp.encoding
            html = resp.text
            day = resolve_article_date(html, url)
            title = resolve_article_original(html, url)
            if day and not title:
                # The original-title resolver deliberately rejects native Chinese.
                # Sitemap discovery instead needs the article's own visible title.
                import fulltext
                article = fulltext.extract_article_markdown(html, url)
                if not article.get("reason") and _CJK_CHAR_RE.search(article.get("title", "")):
                    title = article["title"]
            # An undated sitemap entry must not fabricate a publication day.
            if day and title:
                articles.append(Article(title, url, day, page.url, stype="article_sitemap"))
        except Exception:
            continue
        finally:
            if delay:
                time.sleep(delay)
    return articles


def collect_news_articles(intel: VendorIntel, session: requests.Session,
                          delay: float = 0.0,
                          timeout: tuple[float, float] = (8.0, 20.0)) -> None:
    """
    汇总一个厂商的最新文章：
      1) YAML 中 type=feed 的源直接解析原始 XML；
      2) 博客 / 新闻 HTML 页自动发现的 RSS/Atom 链接，抓取并解析；
      3) 各 HTML 页没有可用的关联 RSS 时，从该页提取文章卡片；
      3.5) JSON 数据接口的源（页面纯前端渲染、官方又无 RSS）解析接口正文；
      4) 同日锚点与详情页去重（保留详情页）；
      5) 按日期倒序（无日期排后）。
    过滤后的全量列表写进 intel.all_news_articles（供归档与 RSS），
    前 5 篇是 intel.news_articles（供总表展示）。
    delay / timeout 透传自 crawl_vendor（--delay / --timeout）：步骤 2、3 会对
    同一站点连续发多次请求（发现的多个 feed、补全标题的详情页），不设间隔容易触发限流。
    """
    articles: list[Article] = []
    seen_urls: set[str] = set()
    feed_has_articles: dict[str, bool] = {}

    def _add(arts: list[Article]) -> None:
        for art in arts:
            if not art.url or _is_retired_news_url(art.url):
                continue
            key = _norm_url(art.url)
            # 同页 #锚点 文章（单页文档站）须保留 fragment，否则被折叠成一条
            frag = urlparse(art.url).fragment.strip()
            if frag:
                key = key + "#" + frag.lower()
            if key in seen_urls:
                continue
            seen_urls.add(key)
            articles.append(art)

    def _add_feed(feed_articles: list[Article]) -> bool:
        usable = [art for art in feed_articles
                  if art.url and not _is_retired_news_url(art.url)]
        _add(usable)
        return bool(usable)

    # 1) 显式 RSS/Atom 源。记录原 URL 和重定向后的 URL，供声明该 feed 的 HTML 页复用。
    for page in intel.news_pages:
        if page.stype == "feed":
            final_url = page.final_url or page.url
            usable = _add_feed(parse_feed_xml(page.raw, final_url)) if page.ok and page.raw else False
            for key in {_norm_url(page.url), _norm_url(final_url)}:
                feed_has_articles[key] = usable or feed_has_articles.get(key, False)

    # Explicit URL sitemap: visit each same-origin article and require its own publication evidence.
    for page in intel.news_pages:
        if page.stype == "article_sitemap":
            _add(articles_from_sitemap(page, session, delay, timeout))

    # 2) HTML 动态页中发现的 RSS/Atom 链接
    for page in intel.news_pages:
        if not page.ok or page.stype in {"feed", "article_sitemap"}:
            continue
        for feed_url in page.feeds:
            # sitemap.xml 形似 feed 但不是订阅源，跳过（发现端已拦，双保险）
            if "sitemap" in feed_url.lower():
                continue
            key = _norm_url(feed_url)
            if key in feed_has_articles:
                continue
            feed_has_articles[key] = _add_feed(fetch_feed_articles(
                session, feed_url, stype=page.stype, timeout=timeout))
            if delay:
                time.sleep(delay)

    # 3) 只对没有可用关联 RSS 的 HTML 页兜底。JSON 源由下一段专门解析。
    first_html = len(articles)
    for page in intel.news_pages:
        if not page.ok or page.stype in {"feed", "article_sitemap"} or json_api_body(page):
            continue
        if any(feed_has_articles.get(_norm_url(url)) for url in page.feeds):
            continue
        # 站点专用适配器优先（卡片无可用锚点的站，通用提取会造合成锚点/丢条目），
        # 它拿不到东西时再退回通用链接提取
        _add(extract_articles_from_site_page(page)
             or extract_articles_from_page(page, max_items=100))
    # 锚文本是「this documentation / 查看详情」之类通用词时，
    # 抓文章页 <title> 补全标题（限前 5 篇，避免请求过多）；
    # 若补全到的是文档指南页标题，说明链接已失效（站点回退到默认文档），丢弃
    drop_urls: set[str] = set()
    for art in articles[first_html:first_html + 5]:
        if not _GENERIC_ARTICLE_TITLE.match(art.title.strip()):
            continue
        try:
            resp = session.get(art.url, timeout=timeout,
                               allow_redirects=True)
            if delay:
                time.sleep(delay)
            if resp.status_code < 400:
                if not resp.encoding or resp.encoding.lower() in (
                        "iso-8859-1", "ascii"):
                    resp.encoding = resp.apparent_encoding or resp.encoding
                page_title = parse_html(resp.text, resp.url)[1]
                # 去掉站点名后缀（"标题 | 站点名" / "标题 - 站点名"）
                page_title = re.split(r"\s[|\-–—_]\s", page_title)[0].strip()
                if len(page_title) >= 8:
                    if _DOCISH_TITLE.match(page_title):
                        drop_urls.add(_norm_url(art.url))
                    else:
                        art.title = page_title
        except requests.RequestException:
            continue
    if drop_urls:
        articles[first_html:] = [a for a in articles[first_html:] if _norm_url(a.url) not in drop_urls]

    # 3.5) JSON 数据接口（页面纯前端渲染、官方又无 RSS 的站点，如千问 qwen.ai/research、
    #      AI21 的 WordPress wp-json）。
    #      站点适配器排在最后：商汤的分类和搜索接口由站点适配器认领。
    for page in intel.news_pages:
        if page.ok and json_api_body(page):
            # 已知形状各试一次，谁认得出来用谁（形状不符的返回空列表）
            _add(extract_articles_from_json(page)
                 or extract_articles_from_hunyuan(page)
                 or extract_articles_from_wordpress(page)
                 or extract_articles_from_site_page(page))

    if intel.vendor_id == "sensetime_sensenova":
        articles = [a for a in articles if _keeps_sensenova_news(a.title, a.url)]

    # 4) 同日去重：更新日志列表页里的日期锚点（如 DeepSeek /updates/#时间-2026-09-10）
    #    与对应新闻详情页（/news/<slug>）指向同一次发布时，保留详情页、丢弃锚点；
    #    当日没有详情页的历史条目（锚点是唯一记录）仍然保留。
    def _release_core(title: str) -> str:
        core = re.sub(r"[\s:：，,。.()（）\-]+", "", title).lower()
        for verb in ("正式版发布", "正式发布", "发布", "上线", "更新", "正式版"):
            if core.endswith(verb):
                return core[:-len(verb)]
        return core

    def _is_date_anchor(url: str) -> bool:
        p = urlparse(url)
        return ("/updates/" in p.path
                and unquote(p.fragment).startswith("时间-"))

    def _is_news_detail(url: str) -> bool:
        p = urlparse(url)
        return "/news/" in p.path

    drop_anchor_urls: set[str] = set()
    by_date: dict[str, list[Article]] = {}
    for art in articles:
        if art.date:
            by_date.setdefault(art.date, []).append(art)
    for day, items in by_date.items():
        anchors = [a for a in items if _is_date_anchor(a.url)]
        details = [a for a in items if _is_news_detail(a.url)]
        if not anchors or not details:
            continue
        for anc in anchors:
            core_anc = _release_core(anc.title)
            if not core_anc:
                continue
            for det in details:
                core_det = _release_core(det.title)
                if (core_anc == core_det
                        or core_anc in core_det or core_det in core_anc):
                    drop_anchor_urls.add(anc.url)
                    break
    if drop_anchor_urls:
        articles = [a for a in articles if a.url not in drop_anchor_urls]

    dated = sorted((a for a in articles if a.date),
                   key=lambda a: a.date, reverse=True)
    undated = [a for a in articles if not a.date]
    ordered = dated + undated

    # 动态条目**一律收录**（用户 2026-10-10 定）：客户案例 / 公司新闻 / 营销 / 教程 /
    # 研究论文都是厂商官方发布的内容，本来就该收录。此处此前的「情报过滤」是编辑口味
    # 而不是正确性判断，按标题措辞判断本来就不稳（实测把 Gemini 版本说明 40 条里的
    # 27 条判成非情报），已整段移除；「不是一篇文章」的正确性判据在别处守着。
    intel.all_news_articles = ordered         # 全量归档（llm-news/ 子文档）
    intel.news_articles = ordered[:5]         # 主文档仅展示最新 5 篇


# ---------------------------------------------------------------------------
# 链接自动发现：为缺少 pricing/free_quota 入口（或入口指向营销首页）的厂商，
# 从官网首页 / 产品页上的链接中自动找出定价 / 免费额度页
# ---------------------------------------------------------------------------

# ASCII 部分加词边界守卫（避免 trial 命中 industrial 之类误报）；中文按子串匹配
PRICE_LINK_HINTS = re.compile(
    r"(?<![a-z])(pricing|prices?|price|costs?|billing)(?![a-z])"
    r"|计费|定价|价格|收费|资费|费用说明|套餐价格", re.I)
FREE_LINK_HINTS = re.compile(
    r"(?<![a-z])(free[-_ ]?(?:tier|plan|credits?|trial|quota|account|allowance|"
    r"allocation)|rate[-_ ]?limits?|credits?|quota|trial)(?![a-z])"
    r"|免费额度|免费|赠送|试用|权益|福利|资源包|额度|限速|限流|配额", re.I)
# 博客 / 文档 / 控制台 / 法务 / 聊天 App 等导航链接降权（发现目标是定价/免费页本身）
BAD_LINK_HINTS = re.compile(
    r"(blog|news|research|changelog|documentation|developers|api-reference|"
    r"github\.com|careers|/about|contact|legal|privacy|terms|/trust|security|"
    r"status\.|community|forum|discord|twitter|linkedin|youtube|facebook|"
    r"login|signin|sign[-_]?up|signup|console|dashboard|playground|招聘|博客|新闻|"
    r"动态|公告|开发者|法律|隐私|条款|登录|注册|"
    r"chat\.|/chat|sign[_-]?in|/auth|download|/docs?/)", re.I)
# 登录 / 注册 / 找回密码等 URL 直接排除（发现时偶尔会被“免费使用”锚文本带到登录页）
HARD_BAD_URL = re.compile(
    r"(login|log-in|signin|sign-in|signout|sign-out|sign-up|signup|register|"
    r"passport|reset[-_]?password|/auth|auth\.|/u/login|account/login)", re.I)

# 发现候选时按路径直接排除：博客 / 新闻 / 案例 / 招聘 / 社区等永远不会是定价页；
# 控制台内页（settings/account/dashboard 等）需登录，公开抓取只会跳到登录页。
# 仅匹配完整路径段（连字符扩展段如 billing-pricing 不排除，文档站常用）
HARD_BAD_PATH = re.compile(
    r"/(blog|blogs|news|press|press-releases|media|customers|customer-stories|"
    r"case-stud(?:y|ies)|stories|careers?|jobs|community|forums?|events?|webinars?|"
    r"podcasts?|research|changelog|settings|dashboard|admin|console|"
    r"whitepapers?|ebooks?|cookie[-_ ]?policy|privacy[-_ ]?policy)(?=/|$|\?)",
    re.I)


def _norm_url(url: str) -> str:
    """URL 规范化用于去重：小写 scheme/host（二者大小写不敏感）、保留 path 与 query
    的原始大小写（二者大小写敏感）、去末尾斜线、去掉 fragment。

    此前把整条 URL `.lower()` 且丢弃 query：`/blog/Foo` 与 `/blog/foo` 这种大小写
    敏感的路径会被折叠成同一个键、仅靠 `?id=` 区分的文章也会被并掉，去重 / 增量合并
    因此丢掉真实条目。只有 scheme 和 host 大小写不敏感，path/query 必须原样保留。
    """
    try:
        p = urlparse(url)
        norm = p.scheme.lower() + "://" + p.netloc.lower() + p.path.rstrip("/")
        return norm + "?" + p.query if p.query else norm
    except Exception:
        return (url or "").rstrip("/")


def _article_key(url: str) -> str:
    """文章的**身份**键：在 `_norm_url` 基础上**保留 fragment**。

    单页文档站的每条条目是「同页不同 `#锚点`」（阿里云百炼更新日志、MiniMax 发布说明、
    PPIO 公告页…），**fragment 才是它们的身份**。`_norm_url` 会去掉 fragment，于是同一页的
    N 条折叠成一个键：归档增量合并会把历史条目误判成「本次已抓到」而**丢弃**
    （实测：归档 3 条、本次只重抓到 1 条时，合并后只剩 1 条 —— 违反「归档只增不减」）；
    合并流去重也会把同页条目吃掉（通义 100 条在合并流里只剩 1 条）。

    `extract_articles_from_page` 与 `collect_news_articles` 内部各自手写过这条规则，
    本函数把它独立出来供其他调用方使用 —— 同一个判断不要在多处各写一遍。
    """
    key = _norm_url(url)
    frag = urlparse(url).fragment.strip().lower()
    return key + "#" + frag if frag else key


def _title_key(title: str) -> str:
    """标题折叠键：折叠空白 + casefold，用于识别同一厂商内的重复标题条目。"""
    return re.sub(r"\s+", " ", title or "").strip().casefold()


def _prefer_article(a: Article, prev: Article) -> bool:
    """同标题折叠时，`a` 是否应取代已留存的 `prev`。

    规范 URL（不带 `#锚点`）优先：单页新闻列表里每条锚点常常是某篇真实文章的**第二份
    拷贝**（实测 x.ai/news#d-2026-07-16 与 x.ai/news/grok-build-open-source 同一篇），
    保留直链那条读者点进去才是文章本身。同为锚点或同为直链时，保留日期更新的一条。
    """
    a_frag = bool(urlparse(a.url).fragment)
    p_frag = bool(urlparse(prev.url).fragment)
    if a_frag != p_frag:
        return not a_frag          # 无 fragment 的胜出
    return (a.date or "") > (prev.date or "")   # 更新的胜出（同日期保留先到）


def _same_site(u1: str, u2: str) -> bool:
    """同站判断：同域或互为子域（www. 视为同域）。"""
    try:
        h1 = urlparse(u1).netloc.lower().split(":")[0]
        h2 = urlparse(u2).netloc.lower().split(":")[0]
        if h1.startswith("www."):
            h1 = h1[4:]
        if h2.startswith("www."):
            h2 = h2[4:]
        return h1 == h2 or h1.endswith("." + h2) or h2.endswith("." + h1)
    except Exception:
        return False


def score_links(links: list[tuple[str, str]], base_url: str
                ) -> list[tuple[int, str, str]]:
    """
    给页面上的锚链接打分，找出最可能是「定价 / 免费额度」的链接。
    锚文本命中比路径命中权重更高；同站链接才参与；返回降序 [(score, url, anchor)]。
    """
    scored: dict[str, tuple[int, str]] = {}
    for url, anchor in links:
        if not url or not url.startswith("http"):
            continue
        if not _same_site(url, base_url):
            continue
        p = urlparse(url)
        # 登录 / 注册 / SSO 跳转页不可能是定价页，直接排除
        if HARD_BAD_URL.search(p.netloc + p.path):
            continue
        # 博客 / 新闻 / 案例 / 控制台内页等路径，直接排除（避免博客评测文里的
        # cost/trial 词把候选带偏）
        if HARD_BAD_PATH.search(p.path or "/"):
            continue
        anchor_l = (anchor or "").lower()
        path_l = (p.path or "/").lower()
        score = 0
        if PRICE_LINK_HINTS.search(anchor_l):
            score += 6
        if FREE_LINK_HINTS.search(anchor_l):
            score += 5
        if PRICE_LINK_HINTS.search(path_l):
            score += 3
        if FREE_LINK_HINTS.search(path_l):
            score += 3
        if BAD_LINK_HINTS.search(anchor_l):
            score -= 8
        if BAD_LINK_HINTS.search(path_l):
            # 文档站里也常承载定价 / 速率限制页，路径降权不宜过重
            score -= 2
        if score <= 0:
            continue
        prev = scored.get(url)
        if prev is None or score > prev[0]:
            scored[url] = (score, anchor or "")
    return sorted(((s, u, a) for u, (s, a) in scored.items()),
                  key=lambda x: (-x[0], len(x[1])))


def discover_intel_links(seed_pages: list[PageResult], fetched: set[str],
                         max_candidates: int = 3) -> list[str]:
    """从种子页的链接中发现定价 / 免费页候选 URL（排除已抓取过的）。"""
    candidates: list[str] = []
    seen = set(fetched)
    for page in seed_pages:
        if not page.ok or not page.links:
            continue
        for _score, url, _anchor in score_links(page.links,
                                                page.final_url or page.url):
            norm = _norm_url(url)
            if norm in seen:
                continue
            seen.add(norm)
            candidates.append(url)
            if len(candidates) >= max_candidates:
                return candidates
    return candidates


# ---------------------------------------------------------------------------
# 巡检主流程
# ---------------------------------------------------------------------------

def fact_sources(sources: list[dict]) -> list[dict]:
    """Only evidence sources; opt-in dual-role news pages use the lifecycle role."""
    return [({**src, "type": "lifecycle"} if src.get("type") in NEWS_TYPES else src)
            for src in sources if src.get("type") not in NEWS_TYPES or src.get("fact_review") is True]


def discover_index_offers(src: dict, session: requests.Session, *, timeout: tuple[float, float],
                          known_urls: set[str] | None = None) -> list[PageResult]:
    """Read all linked docs within an opt-in official path; retain only offer candidates."""
    from ops import offer_discovery as discovery
    prefix = src["offer_index_prefix"]
    claim_prefix = src.get("offer_claim_prefix") or ""
    lang = src.get("lang") or ""
    cookie = src.get("locale_cookie") or ""
    accept_language = src.get("accept_language") or ""
    index = fetch_url(session, src["url"], "offer_index", browser=None,
                      timeout=timeout, retries=0, lang=lang,
                      locale_cookie=cookie or declared_source_cookie(src["url"]),
                      accept_language=accept_language)
    if not index.ok or not index.raw or not _same_site(index.final_url or index.url, src["url"]):
        print(f"    [offer-index] unavailable: {src['url']}")
        return [PageResult(src["url"], "activities", error="official offer index unavailable")]
    heading = src.get("offer_index_heading") or ""
    urls = (discovery.html_index_urls(index.raw, index.final_url or index.url, prefix,
                                      heading, src.get("offer_index_exclude"))
            if heading else discovery.doc_urls(index.raw, prefix))
    # Bound explicitly configured discovery; never silently treat a partial index as exhaustive.
    if not urls or len(urls) > 200:
        print(f"    [offer-index] cannot scan {len(urls)} scoped entries: {src['url']}")
        return [PageResult(src["url"], "activities", error="missing or oversized offer index scope")]
    # Clear source failures on a successful index fetch without sending the index to AI.
    candidates = [PageResult(src["url"], "activities", ok=True)]
    if heading:
        # Only current direct entry URLs are fingerprinted, so moving an item to
        # history triggers review without mistaking navigation edits for offers.
        links = "\n".join(urls)
        candidates.append(PageResult(src["url"], "lifecycle", ok=True,
                                     title="Official directory links (membership only)",
                                     text=links, snapshot_text=links, snapshot_ok=True,
                                     offer_discovered=True, offer_hold=True))
    claims: dict[str, list[PageResult]] = {}
    known_urls = known_urls or set()
    for url in urls:
        # An explicitly configured official Markdown namespace may mirror the human-readable docs.
        # If unavailable, use the exact link from the index instead of guessing other URLs.
        doc_base = src.get("offer_doc_base") or ""
        target = doc_base + urlparse(url).path.rsplit("/", 1)[-1] + ".md" if heading and doc_base else url
        page = fetch_url(session, target, "offer_guide", browser=None,
                         timeout=timeout, retries=0, lang=lang,
                         locale_cookie=cookie or declared_source_cookie(target),
                         accept_language=accept_language)
        target_scope = doc_base if target != url else prefix
        if target != url and (not page.ok or not discovery.in_scope(page.final_url or target, target_scope)):
            page = fetch_url(session, url, "offer_guide", browser=None,
                             timeout=timeout, retries=0, lang=lang,
                             locale_cookie=cookie or declared_source_cookie(url),
                             accept_language=accept_language)
            target_scope = prefix
        final = page.final_url or page.url
        if not page.ok or not discovery.in_scope(final, target_scope) or page.is_login:
            print(f"    [offer-index] guide unavailable: {url}")
            if url in known_urls:
                candidates.append(PageResult(url, "activities", error="official offer guide unavailable"))
            continue
        excerpt = discovery.offer_excerpt(page.text)
        if not heading and not excerpt and final not in known_urls:
            continue
        page.stype = "lifecycle" if heading else "activities"
        page.offer_discovered = True
        page.display_url = url
        page.offer_windows = discovery.dated_table_windows(page.text)
        if page.offer_windows:
            page.title += " [explicit dated windows: " + ", ".join(
                f"{name} {state} through {end}" for name, state, _, end in page.offer_windows) + "]"
        # Keep original line coordinates; only the snapshot filter selects offer windows.
        candidates.append(page)
        claim_links = discovery.claim_urls(excerpt, claim_prefix)
        # No enrollment evidence is not proof of an expired or available offer.
        page.offer_hold = bool(claim_prefix and not claim_links)
        for claim in claim_links:
            claims.setdefault(claim, []).append(page)
    for url, guides in claims.items():
        landing = fetch_url(session, url, "referral", browser=None,
                            timeout=timeout, retries=0, lang=lang,
                            locale_cookie=cookie or declared_source_cookie(url),
                            accept_language=accept_language)
        if not _same_site(landing.final_url or landing.url, url):
            for guide in guides:
                guide.offer_hold = True
            continue
        landing.offer_discovered = True
        # A short public registration form can be sparse but still contain literal offer evidence.
        excerpt = discovery.offer_excerpt(landing.text)
        if landing.ok and excerpt and not landing.is_login:
            landing.snapshot_text = landing.text
            landing.snapshot_ok = True
        state = discovery.claim_review_state(
            "\n".join(g.text for g in guides), landing.text if landing.ok and not landing.is_login else "")
        landing.offer_hold = state == "hold"
        for guide in guides:
            guide.offer_hold = guide.offer_hold or landing.offer_hold
        landing.title = f"{landing.title} [offer evidence: {state}]".strip()
        candidates.append(landing)
    print(f"    [offer-index] {len(urls)} docs, {len(candidates) - 1 - bool(heading)} offer evidence pages")
    return candidates


def crawl_vendor(vendor: dict, sources: list[dict], session: requests.Session,
                 delay: float, browser: "BrowserSession | None" = None,
                 timeout: tuple[float, float] = (8.0, 20.0),
                 known_offer_urls: set[str] | None = None) -> VendorIntel:
    """抓取单个厂商的全部相关入口并提取证据。

    timeout 透传自 main（--timeout）：此前 --timeout 只作用于 --backfill-dates，
    主巡检路径全程用 fetch_url 的默认值，调大 --timeout 对慢源毫无效果。
    """
    vid = vendor.get("id", "unknown")
    intel = VendorIntel(
        vendor_id=vid,
        brand=vendor.get("brand", vid),
        homepage=vendor.get("homepage", ""),
        products=vendor.get("products") or [],
    )

    for src in sources:
        stype = src.get("type", "")
        url = src.get("url", "")
        if not url:
            continue
        if stype in SKIP_TYPES:
            intel.skipped_sources.append(src)
            continue
        if stype in NEWS_TYPES:
            target = intel.news_pages
        elif stype in INTEL_TYPES or stype in CONDITION_TYPES:
            target = intel.intel_pages
        else:
            # api_docs / docs / console / hf_org 等入口：不深度抓取
            intel.skipped_sources.append(src)
            continue
        if stype == "activities" and src.get("offer_index_prefix"):
            intel.intel_pages.extend(discover_index_offers(
                src, session, timeout=timeout, known_urls=known_offer_urls))
            continue
        post = src.get("post")
        page = fetch_url(session, url, stype, browser=browser, timeout=timeout,
                         lang=src.get("lang") or "",
                         locale_cookie=(src.get("locale_cookie") or "").strip(),
                         post=post if isinstance(post, dict) else None,
                         accept_language=(src.get("accept_language") or "").strip(),
                         accept=(src.get("accept") or "").strip())
        # 源是数据接口时，yaml 的 `page` 给出人类可读地址：产出物（归档 /
        # llm-news-feeds.md 的「订阅入口」）印它，不印接口长串。
        page.display_url = src.get("page") or ""
        page.article_path_prefix = src.get("article_path_prefix") or ""
        target.append(page)
        if stype in NEWS_TYPES and src.get("fact_review") is True:
            intel.intel_pages.append(replace(page, stype="lifecycle"))
        # 列表页若是前端翻页，可用 api 模板和 api_pages 把历史页一起取回来。
        # `{page}` 从 1 开始替换；某一页失败或为空就停（后面的页只会更旧）。
        api_tmpl = (src.get("api") or "").strip()
        try:
            api_pages = int(src.get("api_pages") or 0)
        except (TypeError, ValueError):
            api_pages = 0
        if api_tmpl and api_pages > 0 and "{page}" in api_tmpl and stype in NEWS_TYPES:
            got = 0
            for pno in range(1, api_pages + 1):
                api_url = api_tmpl.replace("{page}", str(pno))
                api_page = page if api_url == url else fetch_url(
                    session, api_url, stype, browser=None, timeout=timeout,
                    lang=src.get("lang") or "",
                    locale_cookie=(src.get("locale_cookie") or "").strip())
                api_page.display_url = src.get("page") or url
                if not api_page.ok or not (api_page.raw or "").strip():
                    break
                if api_page is not page:
                    target.append(api_page)
                    got = pno
                try:
                    data = json.loads(json_api_body(api_page))
                except ValueError:
                    data = None
                page_count = data.get("pageCount") if isinstance(data, dict) else None
                if isinstance(page_count, int) and pno >= page_count:
                    break
                if delay:
                    time.sleep(delay)
            if got:
                print(f"    [{'分页接口':<16}] ok {' ' * 19} {api_tmpl.replace('{page}', '1..%d' % got)}")
        if page.ok:
            via = "🌐browser" if page.rendered_by == "browser" else "ok"
            extra = " (内容过少)" if page.sparse else ""
            status = f"{via}{extra}"
        else:
            status = f"FAIL {page.error}"
        print(f"    [{stype:<16}] {status:<24} {url}")
        if delay:
            time.sleep(delay)

    intel.evidence = extract_evidence(intel.intel_pages)

    # 博客 / 更新动态：解析 RSS/Atom 与页面文章链接，汇总最新文章
    try:
        collect_news_articles(intel, session, delay=delay, timeout=timeout)
    except Exception as exc:  # 文章提取失败不影响情报主流程
        print(f"    [warn] 动态文章提取异常: {type(exc).__name__}: {exc}",
              file=sys.stderr)

    # ---- 自动发现兜底：没有情报页，或抓了但没提取到任何免费 / 活动证据时，
    #      从官网首页 / 产品页等入口的链接里自动找出定价、免费额度页再抓 ----
    has_evidence = any(intel.evidence.get(k) for k, _, _ in KEYWORD_GROUPS)
    if not has_evidence:
        fetched: set[str] = set()
        for p in intel.intel_pages:
            fetched.add(_norm_url(p.url))
            if p.final_url:
                fetched.add(_norm_url(p.final_url))

        seeds: list[PageResult] = [p for p in intel.intel_pages
                                   if p.ok and p.links]

        def _log_page(page: PageResult) -> None:
            if page.ok:
                via = "🌐browser" if page.rendered_by == "browser" else "ok"
                extra = " (内容过少)" if page.sparse else ""
                status = f"{via}{extra}"
            else:
                status = f"FAIL {page.error}"
            print(f"    [{page.stype:<16}] {status:<26} {page.url}")

        def _fetch_seed(url: str, stype: str, into_list: bool):
            if not url or _norm_url(url) in fetched:
                return None
            # 第三方站点（如 HuggingFace 组织页）不作为发现种子，避免把别家的
            # 定价页误当作该厂商的页面
            if intel.homepage and not _same_site(url, intel.homepage):
                return None
            page = fetch_url(session, url, stype, browser=browser, timeout=timeout,
                             locale_cookie=declared_source_cookie(url))
            fetched.add(_norm_url(url))
            if page.final_url:
                fetched.add(_norm_url(page.final_url))
            if into_list:
                intel.intel_pages.append(page)
            _log_page(page)
            if delay:
                time.sleep(delay)
            return page

        # 种子 1：官网首页（纳入巡检列表，首页正文本身也常含免费额度信息）
        home_page = _fetch_seed(intel.homepage, "homepage", True)
        if home_page is not None and home_page.ok:
            seeds.append(home_page)

        candidates = discover_intel_links(seeds, fetched)

        # 种子 2：product / 文档 / 控制台等未深度抓取的入口（首页没发现候选时）。
        # 这类页面不直接列入巡检结果，但正文若含免费/额度事实（常见于 api_docs），
        # 提取到证据后会作为来源补入巡检列表
        extra_seed_pages: list[PageResult] = []
        if not candidates:
            for src in intel.skipped_sources[:4]:
                seed_page = _fetch_seed(src.get("url", ""),
                                        src.get("type", "product"), False)
                if seed_page is not None and seed_page.ok:
                    seeds.append(seed_page)
                    extra_seed_pages.append(seed_page)
            candidates = discover_intel_links(seeds, fetched)

        if candidates:
            print(f"    [discovery] 自动发现 {len(candidates)} 个候选定价/免费页")
        for cu in candidates:
            page = fetch_url(session, cu, "discovered", browser=browser, timeout=timeout,
                             locale_cookie=declared_source_cookie(cu))
            _log_page(page)
            if delay:
                time.sleep(delay)
            if not page.ok:
                continue
            page.discovered = True
            fetched.add(_norm_url(cu))
            if page.final_url:
                fetched.add(_norm_url(page.final_url))
            intel.intel_pages.append(page)
        # 无论是否发现候选页，都基于全部已抓页面重新提取一次
        # （官网首页、api_docs 等种子页正文本身就可能含免费额度事实）
        new_evidence = extract_evidence(intel.intel_pages + extra_seed_pages)
        if any(new_evidence.get(k) for k, _, _ in KEYWORD_GROUPS):
            intel.evidence = new_evidence
            cited = {sn.url for k in new_evidence for sn in new_evidence[k]}
            for seed_page in extra_seed_pages:
                if (seed_page.final_url or seed_page.url) in cited:
                    intel.intel_pages.append(seed_page)

    for k in intel.evidence:
        for sn in intel.evidence[k]:
            try:
                # 证据是整句正文，不套标题的型号 / 专名守卫，否则含 K8s / 200K
                # 之类字母数字组合的句子会整句退回英文。
                sn.text = translate_to_zh(sn.text, protect_titles=False)
            except Exception:
                pass

    return intel


# ---------------------------------------------------------------------------
# README 生成（参考 FreeLLM-API-KeyHub 规格表风格，无状态噪点）
# ---------------------------------------------------------------------------

from provider_profiles import (
    get_provider_profile,
    get_profile_evidence,
    render_freellm_table,
    translate_to_zh,
    _restore_brand_names,
    CATEGORY_TITLES,
    CATEGORY_DESCRIPTIONS,
    get_guide_meta,
    reload_overrides,
    vendor_rank_index,
    feed_alias,
)


def type_label(stype: str) -> str:
    """类型中文名；未在 TYPE_LABELS 登记的类型按 `_` -> 空格兜底（如 `marketing_page` -> `marketing page`）。"""
    if stype in TYPE_LABELS:
        return TYPE_LABELS[stype]
    return stype.replace("_", " ")


#: 时间戳屏蔽正则：无内容变化的巡检不应因「最近更新」时间而产生 diff
_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")


def _mask_ts(text: str) -> str:
    return _TS_RE.sub("__TS__", text)


_README_CATEGORIES = ("domestic", "international", "cloud", "tools")


def bucket_by_readme_order(pairs: list[tuple[Any, dict]]) -> list[tuple[Any, dict]]:
    """按 README 展示顺序（国内 / 国际 / 云 / 工具）重排 `(条目, profile)` 对。

    tools 必须有自己的桶并排最后——否则回落到 domestic 桶，README 里会变成
    「Part 1 → Part 4 → Part 2 → Part 3」的错位章节序。
    每个 Part 桶内再按 `VENDOR_RANK`（模型知名度）排：否则桶内沿用 yaml 定义序，
    自研旗舰厂商（如小米 MiMo）会掉到本 Part 末尾，与胶囊 / 页脚 / vendors.json 的
    知名度排序打架——同一份情报在浏览页不同视图里给出两种顺序，读者会以为是两个维度。
    """
    categories = OrderedDict((c, []) for c in _README_CATEGORIES)
    for item, prof in pairs:
        cat = prof.get("category", "domestic")
        categories[cat if cat in categories else "domestic"].append((item, prof))

    def _rank_key(pair):
        item = pair[0]
        vid = item.get("id", "") if isinstance(item, dict) else getattr(item, "vendor_id", "")
        return (vendor_rank_index(vid), vid)

    return [pair for items in categories.values()
            for pair in sorted(items, key=_rank_key)]


def order_vendor_records(intel_list: list[VendorIntel]) -> list[tuple[int, VendorIntel, dict]]:
    """返回 README 里的 `(序号, intel, profile)`，序号即章节编号（锚点靠它拼）。

    profile 过 `sanitize_profile_view`：过期时效片段不进任何展示产物。
    """
    pairs = [(intel, sanitize_profile_view(
                    get_provider_profile(intel.vendor_id, intel.brand, intel.homepage)))
             for intel in intel_list]
    return [(idx, intel, prof)
            for idx, (intel, prof) in enumerate(bucket_by_readme_order(pairs), 1)]


def _gh_slug(heading: str) -> str:
    """复刻 GitHub 锚点规则：小写、去标点、**每个空格**换成连字符（\\w 含中日韩文字）。

    标点删掉后留下的连续空格在 GitHub 上会变成多个连字符：
    `6. 火山引擎 (火山方舟 / 豆包)` → `6-火山引擎-火山方舟--豆包`。
    早先这里把 `\\s+` 折叠成一个，12 家厂商的档案锚点在 GitHub 上不存在，
    点名字只会停在 README 顶部（已用线上渲染 DOM 的 user-content-* 复核）。
    """
    s = re.sub(r"[^\w\s-]", "", heading.lower()).strip()
    return s.replace(" ", "-")


from ops.offer_conditions import promo_fragment_expired as _promo_fragment_expired, strip_dead_promos

_PROMO_TEXT_FIELDS = ("promotions", "free_quota", "validity", "invite_reward", "student_benefit")


def sanitize_profile_view(prof: dict, today: date | None = None) -> dict:
    """渲染视图：时效字段里已过期的片段不进产物。源（yaml / 档案 / overlay）一个字不动。"""
    cleaned = {key: strip_dead_promos(prof[key], today) for key in _PROMO_TEXT_FIELDS
               if isinstance(prof.get(key), str) and prof[key]}
    if isinstance(prof.get("free_models"), list):
        cleaned["free_models"] = [row for row in prof["free_models"]
                                  if not isinstance(row, str) or not (
                                      re.search(r"限时|限免|活动|赠额|试用|\b(?:limited|promotion|trial)\b", row, re.I)
                                      and _promo_fragment_expired(row, today))]
    if all(cleaned[key] == prof[key] for key in cleaned):
        return prof
    return {**prof, **cleaned}


def _top_picks(records: list[tuple[int, VendorIntel, dict]]) -> list[tuple[int, VendorIntel, dict, str]]:
    """按厂商序号选出仍有常设免费权益的推荐。"""
    picks = []
    for idx, intel, profile in records:
        meta = get_guide_meta(intel.vendor_id)
        reason = meta.get("pick")
        has_standing_tier = bool({"permanent", "recurring"}.intersection(meta.get("tiers", [])))
        if reason and has_standing_tier:
            picks.append((idx, intel, profile, reason))
    return sorted(picks, key=lambda item: item[0])


def render_guide_section(records: list[tuple[int, VendorIntel, dict]]) -> list[str]:
    """白嫖攻略：完全由 provider_profiles.get_guide_meta 与档案字段自动渲染（无时间戳）。"""
    L: list[str] = []
    L.append("---")
    L.append("")
    L.append('<a id="白嫖攻略"></a>')
    L.append("")
    L.append("## 🎯 白嫖攻略")
    L.append("")
    L.append("> 本章节与下方厂商总表同源，每次巡检自动重建；免费政策随时变化（活动到期、限速调整、模型下架），"
             "注册 / 充值前请点进对应厂商的官方链接复核。")
    L.append("")

    def link(idx: int, prof: dict) -> str:
        dname = prof.get("display_name", "")
        name = re.sub(r"[（(][^（）()]*[)）]\s*$", "", dname).strip()
        return f"[{name}](#{_gh_slug(f'{idx}. {dname}')})"

    def with_short(idx: int, intel: VendorIntel, prof: dict) -> str:
        short = get_guide_meta(intel.vendor_id).get("short")
        return f"{link(idx, prof)}（{short}）" if short else link(idx, prof)

    def tier_group(pred) -> tuple[list[str], list[str]]:
        """按「门槛 + 有效期」的价值排序分组（新用户视角），而非按额度机制归类。

        判定用到的三个信号：meta["signup"]（email/phone=免卡常规注册 / card=需绑卡）、
        meta["tiers"]（permanent|recurring=常设 / onetime=一次性 / limited=限时 / selfhost=自托管）、
        prof["category"]（domestic=国内，一律需手机号+实名）；Part 4 工具类不属
        于任何 category 分组，其国内/海外归属看 meta["region"]（"cn"=国内产品）。
        """
        dom, ovs = [], []
        for idx, intel, prof in records:
            meta = get_guide_meta(intel.vendor_id)
            if not meta or not pred(meta, prof):
                continue
            cell = with_short(idx, intel, prof)
            is_cn = (prof.get("category") == "domestic"
                     or (prof.get("category") == "tools" and meta.get("region") == "cn"))
            (dom if is_cn else ovs).append(cell)
        return dom, ovs

    picks = _top_picks(records)
    if picks:
        L.append(f"### 0. 懒人首选：不知道选谁，先注册这 {len(picks)} 个")
        L.append("")
        L.append(f"> 这 {len(picks)} 家都是有成熟行业或开发者生态的知名平台，提供**常设免费 API**，权益来自官方免费模型或定期刷新的免费档。"
                 "常设不等于永远不变，开发／研究评估不等于生产授权。按用途挑选，接入前核对免费模型、限额与使用条款。已核实绑卡条件会单独标注。")
        L.append("")
        for n, (idx, intel, prof, reason) in enumerate(picks, 1):
            meta = get_guide_meta(intel.vendor_id)
            card_label = "（需绑卡）" if meta.get("signup") == "card" else ("（免绑卡）" if meta.get("no_card") is True else "")
            evaluation_label = "（开发／研究评估）" if "evaluation" in (meta.get("tiers") or []) else ""
            L.append(f"{n}. {link(idx, prof)}{card_label}{evaluation_label} —— {reason}")
        L.append("")

    # 1. 按权益期限和付款方式分组。
    #    邮箱注册与手机号实名同属常规注册（人人有手机号），不算门槛。
    L.append("### 1. 免费权益与使用条件")
    L.append("")
    L.append("> 先看是否需要付款方式，再看免费权益的适用范围、使用期限和领取条件。")
    L.append(">")
    L.append("> ⚠️ 表里混着两类完全不同的额度：**大模型开放平台**发 API Key、可在自己程序里调用；"
             "**AI 编程工具**（Trae、Copilot 等，见文末 Part 4）只给编辑器内使用的积分 / Credits，"
             "**不发可外带的 API Key**——想接自己的应用别选它们。")
    L.append("")
    L.append("| 类型 | 特点与正确用法 | 代表平台（点击跳下方档案） |")
    L.append("|---|---|---|")
    tier_defs = [
        ("A. 常设免费权益",
         "现行方案提供常设免费用量，未标注需验证付款方式；具体领取条件和适用范围以官方规则为准",
         lambda m, _p: m.get("signup") != "card"
                       and bool({"permanent", "recurring"} & set(m.get("tiers") or []))),
        ("B. 一次性赠额或试用",
         "未标注需验证付款方式；核对领取资格、有效期和适用范围",
         lambda m, _p: m.get("signup") != "card"
                       and "onetime" in (m.get("tiers") or [])
                       and not ({"permanent", "recurring"} & set(m.get("tiers") or []))),
        ("C. 需绑卡 · 免费额度或试用",
         "需注册付款方式（可能有验证扣款）；按具体免费计划核对用量、到期日和超额计费，"
         "设置预算并避免自动扣款",
         lambda m, _p: m.get("signup") == "card" and bool(m.get("tiers"))),
        ("D. 开源权重 / 自托管",
         "没有「额度」概念，自己出算力；也可走 A 类平台免费托管调用",
         lambda m, _p: "selfhost" in (m.get("tiers") or [])),
        ("E. 限时免费 / 公测",
         "活动或公测期间可用，关注截止时间和资格变更",
         lambda m, _p: "limited" in (m.get("tiers") or [])),
        ("F. 免费评估 / 研究",
         "供开发评估或研究体验，按官方条件使用，生产用途需另行核对授权",
         lambda m, _p: "evaluation" in (m.get("tiers") or [])),
    ]
    for label, desc, pred in tier_defs:
        dom, ovs = tier_group(pred)
        cell = ""
        if dom:
            cell += "国内：" + "、".join(dom)
        if ovs:
            cell += ("<br>" if cell else "") + "海外：" + "、".join(ovs)
        L.append(f"| **{label}** | {desc} | {cell or '—'} |")
    L.append("")

    # 2. 注册门槛：实名/邮箱是常规注册，唯一需要单独列出的是绑卡
    L.append("### 2. 付款方式要求")
    L.append("")
    card, n_domestic = [], 0
    for idx, intel, prof in records:
        meta = get_guide_meta(intel.vendor_id)
        if prof.get("category") == "domestic":
            n_domestic += 1
        if meta.get("signup") == "card":
            card.append(link(idx, prof))
    L.append(f"- 已标注 **{len(card)} 家需验证付款方式**。账号验证、试用资格和额度领取条件见各家档案。")
    L.append("- ⚠️ **需绑卡**（可能有验证扣款或最低首付，赠金到账后也请立即设预算告警）："
             + "、".join(card) + "。")
    L.append("- 邮箱、手机号或实名仅表示注册渠道或身份要求，不代表已确认免绑卡。具体付款方式与免费额度领取条件请核对官方说明。")
    L.append("")

    L.append("### 3. 按场景选")
    L.append("")
    scenario_defs = [
        ("code", "写代码 / 编程 Agent"),
        ("flagship", "免费体验旗舰通用模型"),
        ("longctx", "超长上下文（约 1M tokens）"),
        ("multimodal", "图片 / 视频理解与实时音视频交互"),
        ("image", "图像 / 视频生成"),
        ("embed", "Embedding / Rerank / OCR / 语音"),
        ("deploy", "自建私有端点 / 跑任意开源模型"),
        ("referral", "邀请返利 / 拉新奖励"),
        ("student", "学生 / 高校师生扶持"),
        ("credit", "大额云厂商体验金（海外需绑卡，国内需实名）"),
    ]
    for key, label in scenario_defs:
        hits = []
        for idx, intel, prof in records:
            meta = get_guide_meta(intel.vendor_id)
            if meta.get("tiers") and key in (meta.get("scenarios") or []):
                hits.append(with_short(idx, intel, prof))
        if hits:
            L.append(f"- **{label}**：" + "、".join(hits) + "。")
    L.append("")

    L.append("### 4. 防扣费清单（白嫖最容易翻车的地方）")
    L.append("")
    tip_no = 1
    for idx, intel, prof in records:
        tip = get_guide_meta(intel.vendor_id).get("tip")
        if tip:
            L.append(f"{tip_no}. {link(idx, prof)}：{tip}")
            tip_no += 1
    L.append(f"{tip_no}. 所有绑卡平台（见第 2 节名单）注册后立刻设置 **Budget 预算与用量告警**，"
             "记下赠金到期日，到期前关停资源、删除计费实例。")
    L.append(f"{tip_no + 1}. 使用免费层跑批量任务前，先核对请求频率与额度上限。")
    L.append(f"{tip_no + 2}. 站外遇到的第三方聚合中转（非官方转售平台）存在跑路风险，"
             "只放低敏测试流量，不要充大额余额。")
    L.append("")

    # 5. 限时 / 易变信息（自动扫描档案中的时效字段；写明截止日且已过期的片段直接剔除）
    limited: list[str] = []
    limit_pat = re.compile(r"(截止|限量|限时|爆满|limited time)", re.I)
    today = date.today()
    for idx, intel, prof in records:
        candidates: list[str] = []
        for key in _PROMO_TEXT_FIELDS:
            if isinstance(prof.get(key), str):
                candidates.append(prof[key])
        fm = prof.get("free_models")
        if isinstance(fm, (list, tuple)):
            candidates.extend(fm)
        alive: list[str] = []
        for text in candidates:
            if not limit_pat.search(text):
                continue
            clean = re.sub(r"[*`]", "", text)
            for frag in re.split(r"[。；;\n]", clean):
                frag = frag.strip()
                if limit_pat.search(frag) and not _promo_fragment_expired(frag, today):
                    alive.append(frag)
        if alive:
            frag = alive[0]
            if len(frag) > 120:
                # 在最近的子句边界收尾——旧版 90 字硬截会把半句放出去
                # （「……官方 Events 页，随…」），读起来像坏了。
                cut = frag[:120]
                for boundary in ("，", "、", "（", "(", " "):
                    i = cut.rfind(boundary)
                    if i >= 60:
                        cut = cut[:i]
                        break
                limited.append(f"- {link(idx, prof)}：{cut.rstrip('，、（( ')}…")
            else:
                limited.append(f"- {link(idx, prof)}：{frag}")
    if limited:
        L.append("### 5. 限时 / 易变信息（最容易过期，看到请先核对官方页）")
        L.append("")
        L.extend(limited[:10])
        L.append("")

    # 6. 免费用完之后（通用方法论，不含易过期价格数字）
    L.append("### 6. 免费额度用完之后")
    L.append("")
    L.append("国内厂商的包月「编程套餐」（火山方舟 Coding Plan、智谱 GLM 套餐等）价格与档位调整频繁，"
             "本仓库不转抄未经官方页面核实的价格数字——请从下方对应厂商表格的「官方直达」进入定价页查看现行档位。"
             "挑选时重点对比三点：")
    L.append("")
    L.append("1. **计费方式**：按请求次数（低频友好）还是按 token（长上下文 / 重度使用友好）；")
    L.append("2. **限速与并发**：套餐是否仍保留 RPM 上限，Batch / 夜间折扣是否可用；")
    L.append("3. **工具兼容**：是否支持你在用的 IDE / Agent 与 OpenAI 兼容端点。")
    L.append("")

    # 7. 常用免费 API · OpenAI 兼容端点速查表（开箱即用，避免用户到处搜索）
    L.append('<a id="一键接入"></a>')
    L.append("")
    L.append("### 7. 常见免费 API · OpenAI 兼容端点与申请直达（一键接入）")
    L.append("")
    L.append("> 适用于 NextChat、Cherry Studio、Chatbox、Dify、Cursor、Cline 等几乎所有支持自定义 OpenAI 格式的客户端：")
    L.append("")
    L.append("| 平台名称 | 免费额度简述 | API Key 申请直达 | OpenAI 兼容 Base URL | 推荐填写的免费模型名称 |")
    L.append("|---|---|---|---|---|")
    # 表体来自 provider_profiles 的 openai_compat 字段（与总表同序，含工具桶）
    for idx, intel, prof in records:
        oc = prof.get("openai_compat")
        if not isinstance(oc, dict) or not oc.get("base_url"):
            continue
        name = re.sub(r"[（(][^（）()]*[)）]\s*$", "", prof.get("display_name", intel.brand)).strip()
        key_label = oc.get("api_key_label") or "控制台申请"
        L.append(f"| **{name}** | {oc.get('summary') or '—'} | "
                 f"[{key_label}]({oc.get('api_key_url') or ''}) | `{oc['base_url']}` | "
                 f"{oc.get('models') or '—'} |")
    L.append("")
    return L


def render_guide_block(records: list[tuple[int, VendorIntel, dict]]) -> str:
    """白嫖攻略独立生成块（无时间戳；位置在项目介绍之后、快速开始之前）。"""
    body = "\n".join(render_guide_section(records))
    return f"{GUIDE_BEGIN}\n{body}\n{GUIDE_END}"


# 顶部「懒人首选」速览图：**由 GUIDE_META 生成的 SVG**，不再手绘 PNG。
# 手绘图的维护成本是「改一次名单就要重做题图」，实测改推荐时最容易漏的就是这张图
# （README 正文改了、图还停在旧五家）。SVG 是纯文本、可 diff，跟着巡检一起重生成。
TOP_PICKS_SVG = "docs/images/top-picks.svg"


def _svg_escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _plain_md(text: str) -> str:
    """去掉 Markdown 记号：SVG 里没有行内加粗/代码样式，留着反引号和 ** 只会漏出来。"""
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return s.replace("**", "").replace("`", "")


def _svg_char_width(ch: str, size: float) -> float:
    """粗估字宽：CJK / 全角按 1 em，ASCII 按 0.55 em（无字体度量，够用即可）。"""
    return size if ord(ch) > 0x2E7F else size * 0.55


def _svg_tokens(text: str) -> list[str]:
    """切成可换行单元：CJK 逐字、ASCII 连写词整词不拆（`deepseek-v4.1-flash` 不许断成 fl/ash）。"""
    tokens: list[str] = []
    buf = ""
    for ch in text:
        if ord(ch) > 0x2E7F:
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(ch)
        elif ch == " ":
            if buf:
                tokens.append(buf)
                buf = ""
            tokens.append(" ")
        else:
            buf += ch
    if buf:
        tokens.append(buf)
    return tokens


def _svg_wrap(text: str, size: float, max_w: float) -> list[str]:
    lines: list[str] = []
    cur, width = "", 0.0
    for tok in _svg_tokens(text):
        tw = sum(_svg_char_width(c, size) for c in tok)
        if tok == " ":
            if cur:
                cur += tok
                width += tw
            continue
        if cur and width + tw > max_w:
            lines.append(cur.rstrip())
            cur, width = "", 0.0
        cur += tok
        width += tw
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [""]


def render_picks_svg(records: list[tuple[int, VendorIntel, dict]]) -> str:
    """把「懒人首选」渲染成自包含 SVG（无外部字体/图片依赖，GitHub 可直接显示）。"""
    picks = _top_picks(records)

    W, PAD = 1400, 24
    name_x, name_w = PAD, 266
    quota_x = name_x + name_w + 18
    bind_w = 74
    bind_x = W - PAD - bind_w
    quota_w = bind_x - quota_x - 16

    title = f"懒人首选：先注册这 {len(picks)} 个"
    out: list[str] = []
    y = 44
    out.append(f'<text x="{PAD}" y="{y}" font-size="24" font-weight="700" fill="#1f2328">'
               f'{_svg_escape(title)}</text>')
    title_w = sum(_svg_char_width(c, 24) for c in title)
    out.append(f'<text x="{PAD + title_w + 16}" y="{y - 2}" font-size="14.5" fill="#57606a">'
               f'摘自本仓库「白嫖攻略」· 每次巡检自动生成</text>')

    y = 88
    out.append(f'<text x="{name_x}" y="{y}" font-size="15" font-weight="700" fill="#1f2328">平台</text>')
    out.append(f'<text x="{quota_x}" y="{y}" font-size="15" font-weight="700" fill="#1f2328">免费额度（以官方页为准）</text>')
    out.append(f'<text x="{bind_x}" y="{y}" font-size="15" font-weight="700" fill="#1f2328">绑卡</text>')
    table_top = y + 14
    y = table_top

    rows: list[tuple[int, int]] = []  # (row_top, row_bottom)
    for _idx, intel, prof, reason in picks:
        meta = get_guide_meta(intel.vendor_id)
        dname = re.sub(r"[（(][^（）()]*[)）]\s*$", "", prof.get("display_name", intel.brand)).strip()
        head = _plain_md(f"{dname}")
        quota = _plain_md(reason).strip()
        is_cn = prof.get("category") == "domestic" or meta.get("region") == "cn"
        tag = "国内" if is_cn else "海外"

        head_lines = _svg_wrap(head, 17, name_w - 52)  # 留 pill 的位置
        quota_lines = _svg_wrap(quota, 14.5, quota_w)
        n_lines = max(len(head_lines), len(quota_lines))
        row_h = max(58, 26 + n_lines * 22)

        top = y
        y += row_h
        rows.append((top, y))

        ty = top + 30
        out.append(f'<text x="{name_x}" y="{ty}" font-size="17" font-weight="700" fill="#0969da">'
                   f'{_svg_escape(head_lines[0])}</text>')
        for extra in head_lines[1:]:
            ty += 20
            out.append(f'<text x="{name_x}" y="{ty}" font-size="17" font-weight="700" fill="#0969da">'
                       f'{_svg_escape(extra)}</text>')
        # 「国内 / 海外」小胶囊：只做地区标签，不做「首选」这类编辑判断
        pill_x = name_x + sum(_svg_char_width(c, 17) for c in head_lines[0]) + 10
        pill_w = 40
        pill_fill = "#dafbe1" if is_cn else "#ddf4ff"
        pill_ink = "#116329" if is_cn else "#0550ae"
        out.append(f'<rect x="{pill_x:.0f}" y="{ty - 15}" width="{pill_w}" height="21" rx="10.5" fill="{pill_fill}"/>')
        out.append(f'<text x="{pill_x + pill_w / 2:.0f}" y="{ty}" font-size="12" fill="{pill_ink}" '
                   f'text-anchor="middle">{tag}</text>')

        qy = top + 28
        for line in quota_lines:
            out.append(f'<text x="{quota_x}" y="{qy}" font-size="14.5" fill="#24292f">'
                       f'{_svg_escape(line)}</text>')
            qy += 22
        card_label = "需绑卡" if meta.get("signup") == "card" else "无需"
        out.append(f'<text x="{bind_x}" y="{top + 28}" font-size="15" fill="#24292f">{card_label}</text>')

    footer = "常设免费模型或定期刷新的免费档 · 按用途选用 · 接入前核对官方限额"
    footer_y = y + 30
    height = int(footer_y + 16)
    out.append(f'<text x="{PAD}" y="{footer_y}" font-size="14" fill="#57606a">{_svg_escape(footer)}</text>')

    head_svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" '
        f'viewBox="0 0 {W} {height}" role="img" aria-label="{_svg_escape(title)}">',
        f'<rect x="0" y="0" width="{W}" height="{height}" fill="#ffffff"/>',
        f'<rect x="{PAD - 8}" y="{table_top - 2}" width="{W - 2 * PAD + 16}" height="{y - table_top + 2}" '
        f'fill="none" stroke="#d8dee4"/>',
    ]
    body: list[str] = []
    for top, bottom in rows:
        body.append(f'<line x1="{PAD - 8}" y1="{bottom}" x2="{W - PAD + 8}" y2="{bottom}" '
                    f'stroke="#d8dee4"/>')
    return "\n".join(head_svg + out + body) + "\n</svg>\n"


def _stub_intel_list(vendors: list[dict]) -> list[VendorIntel]:
    """只有 id / brand / homepage 的占位记录：攻略与速览图只看 id 与 profile。"""
    return [VendorIntel(vendor_id=v.get("id", ""), brand=v.get("brand", ""),
                        homepage=v.get("homepage", ""),
                        products=v.get("products") or [])
            for v in vendors]


def render_guide_only(root: Path, vendors: list[dict], readme_path: Path) -> int:
    """`--guide-render`：只重排 README 的攻略生成块与顶部速览图（不联网、不写其他产物）。

    场景：改了 `GUIDE_META` 的 `pick` / `short` / `tip` 或档案文案之后，全量巡检太慢，
    而 `--render-only` 按契约**不碰 README**。这个入口就是补那一格：改完推荐跑一次，
    正文与图一起对齐；同一份源连跑两次零改写。
    """
    records = order_vendor_records(_stub_intel_list(vendors))
    block = render_guide_block(records)

    text = readme_path.read_text(encoding="utf-8")
    if GUIDE_BEGIN not in text or GUIDE_END not in text:
        print(f"[fatal] {readme_path.name} 里找不到攻略生成块标记"
              "（LLM-GUIDE:BEGIN / END），无法重排", file=sys.stderr)
        return 2
    head, rest = text.split(GUIDE_BEGIN, 1)
    _old, tail = rest.split(GUIDE_END, 1)
    new_text = head + block + tail
    readme_changed = new_text != text
    if readme_changed:
        _atomic_write_text(readme_path, new_text, newline=None)

    svg_path = root / TOP_PICKS_SVG
    svg = render_picks_svg(records)
    svg_changed = not svg_path.exists() or svg_path.read_text(encoding="utf-8") != svg
    if svg_changed:
        svg_path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(svg_path, svg, newline=None)

    picks = _top_picks(records)
    print(f"      攻略块 {readme_path.name}：{'已重排' if readme_changed else '无内容变化'}"
          f"（首选 {len(picks)} 家："
          + "、".join(re.sub(r"[（(][^（）()]*[)）]\s*$", "",
                             profile.get("display_name", intel.vendor_id)).strip()
                     for _idx, intel, profile, _reason in picks) + "）")
    print(f"      速览图 {TOP_PICKS_SVG}：{'已刷新' if svg_changed else '无内容变化'}")
    print("      提示：档案字段（free_quota / free_models 等）也改过的话，"
          "再跑 --render-only 同步 quotas.json 与订阅源视图。")
    return 0


#: 审计只挑「额度会不会变」的句子：整页糊进终端看不完，也会淹掉真正的变化。
_AUDIT_LINE_RE = re.compile(
    r"免费|限免|白嫖|额度|定价|价格|费率|限速|并发|试用|到期|"
    r"free plan|free tier|免费层|免费套餐|"
    r"free|pricing|price|quota|rate.?limit|429", re.I)


def _audit_lines(text: str, title: str = "", limit: int = 3, width: int = 220) -> list[str]:
    """从一页里挑「最像额度事实」的几行：带数字/单位/货币的优先，纯导航词降权。"""
    scored: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for raw in (text or "").splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not (8 <= len(line) <= width) or not _AUDIT_LINE_RE.search(line):
            continue
        if title and line == title:
            continue
        # 纯表头 / 栏目名（「输入价格（M Tokens）」这种）既没数字也没额度词，直接跳过：
        # 它们只是价格表的列名，读的人拿不到任何额度事实。
        if not re.search(r"\d", line) and not re.search(r"免费|额度|积分|限免", line) \
                and re.search(r"价格|tokens|定价|pricing", line, re.I):
            continue
        key = line[:60]
        if key in seen:
            continue
        seen.add(key)
        score = 0
        if re.search(r"\d", line):
            score += 2
        if re.search(r"¥|\$|元|积分|token|RPM|RPD|次/|/月|/天|额度|定价", line, re.I):
            score += 2
        if re.fullmatch(r"[^\s]{1,14}", line):  # 纯导航词 / 面包屑
            score -= 3
        scored.append((score, len(scored), line))
    top = sorted(scored, key=lambda t: -t[0])[:limit]
    top.sort(key=lambda t: t[1])
    return [t[2] for t in top]


def run_picks_audit(root: Path, vendors: list[dict], grouped: dict[str, list[dict]],
                    session, *, delay: float, browser=None,
                    timeout: tuple[float, float] = (8.0, 20.0)) -> int:
    """`--picks-audit`：只抓「懒人首选」厂商的官方页，打印一手证据（**不写任何文件**）。

    给本地 coding 工具用的入口：更新推荐时先看这里 —— 每家当前推荐语、官方页新鲜原句、
    与快照是否一致；要改就改 `GUIDE_META` / 档案，再跑 `--guide-render` + `--render-only`。
    """
    state_path = root / SNAPSHOT_STATE
    stored: dict = {}
    if state_path.exists():
        try:
            stored = (json.loads(state_path.read_text(encoding="utf-8")) or {}).get("sources", {})
        except Exception:  # noqa: BLE001 - 审计模式不应因快照损坏而中断
            stored = {}

    records = order_vendor_records(_stub_intel_list(vendors))
    print("=" * 78)
    print("懒人首选 · 官方页审计（只读，不写任何文件）")
    print("=" * 78)
    n_ok = n_fail = n_changed = 0
    for idx, listed_intel, prof, reason in _top_picks(records):
        vid = listed_intel.vendor_id
        meta = get_guide_meta(vid)
        vendor = next((v for v in vendors if v.get("id") == vid), None)
        if vendor is None:
            continue
        print(f"\n[{idx}] {prof.get('display_name', vid)}  ({vid})")
        print(f"    pick: {_plain_md(reason)}")
        print(f"    short: {_plain_md(meta.get('short', '') or '（无）')}")
        # crawl_vendor 会逐源打印抓取行（部分走 stderr）；审计报告自己排版，这里吞掉流水账
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            intel = crawl_vendor(vendor, grouped.get(vid, []), session, delay,
                                 browser=browser, timeout=timeout)
        for page in intel.intel_pages:
            flag = "ok" if page.ok and not page.sparse else ("sparse" if page.ok else "FAIL")
            note = "（JS 渲染壳）" if page.ok and page.sparse else ""
            extra = f"  {page.error}" if page.error else ""
            target = page.final_url or page.url
            moved = f"（请求的 {page.url} 被重定向）" if page.final_url and page.final_url != page.url else ""
            print(f"  - {page.stype:<16} {flag:<6} {target}{note}{moved}{extra}")
            if page.ok:
                n_ok += 1
                for line in _audit_lines(page.text, page.title):
                    print(f"      · {line}")
                key = _snapshot_key(vid, page)
                old = (stored.get(key) or {}).get("sha256")
                if old and page.snapshot_text:
                    same = old == _snapshot_hash(page.snapshot_text, page.stype == "lifecycle")
                    if not same:
                        n_changed += 1
                    print(f"      快照：{'一致' if same else '已变化'}")
                elif page.snapshot_text:
                    print("      快照：无记录（下次巡检建档）")
            else:
                n_fail += 1
    print("\n" + "-" * 78)
    print(f"源页：成功 {n_ok} / 失败 {n_fail}；与快照不一致 {n_changed} 个。")
    print("改完 GUIDE_META / 档案后：--guide-render（攻略块 + 速览图）→ --render-only"
          "（quotas 与订阅源视图）→ python -m unittest -v tests.ci_suite")
    return 0 if n_ok else 2


_LIVE_EVIDENCE_ROW = "| **实时巡检证据** |"


def _profile_rows_signature(lines: Iterable[str]) -> tuple[str, ...]:
    """Preserve only live evidence attached to an otherwise identical fact table."""
    return tuple(line for line in lines if line.startswith("|")
                 and not line.startswith(_LIVE_EVIDENCE_ROW))


def _render_vendor_tables(records, prior_evidence=None) -> list[str]:
    """Shared table renderer for daily crawl and local fact-review refresh."""
    lines: list[str] = []
    last_cat = None
    for idx, intel, prof in records:
        cat = prof.get("category", "domestic")
        if cat != last_cat:
            title = CATEGORY_TITLES.get(cat, cat)
            desc = CATEGORY_DESCRIPTIONS.get(cat, "")
            lines.append("---")
            lines.append("")
            lines.append(title)
            lines.append("")
            if desc:
                lines.append(desc)
                lines.append("")
            lines.append("---")
            lines.append("")
            last_cat = cat
        table = render_freellm_table(intel, prof, idx)
        if prior_evidence:
            row = prior_evidence.get(_profile_rows_signature(table))
            if row:
                at = next(i for i, line in enumerate(table) if line.startswith("| **官方直达** |"))
                table.insert(at, row)
        lines.extend(table)

    return lines


def render_intel_section(intel_list: list[VendorIntel], elapsed: float,
                         records: list[tuple[int, VendorIntel, dict]],
                         feeds_base: str = "") -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    news_vendors = sum(1 for v in intel_list if v.news_pages)
    # 页面数写进生成块而不是手写文档里：手写的那份迟早漂（当初写「约 140 个」时实际
    # 已远超），且没人会记得回来改。这里由 intel_list 现算，永远与本次巡检一致。
    intel_pages = sum(len(v.intel_pages) for v in intel_list)
    news_pages = sum(len(v.news_pages) for v in intel_list)

    lines: list[str] = []
    lines.append(README_BEGIN)
    lines.append("")
    lines.append("> 实时追踪国内外大语言模型（LLM）厂商官方公开的**免费 API 额度**、**永久免费模型**与**限时活动调用**情报。")
    lines.append(f"> 本区块由 `crawler_llm_intel.py` 在**每次运行时**实时巡检官方页面生成（非人工编辑、非服务端持续监控），"
                 f"最近一次巡检：**{now}**；本地手动运行与 GitHub Actions 定时刷新的方法见文首「快速开始 / 更新机制」。")
    lines.append(">")
    lines.append(f"> 💡 **核心特性**：覆盖 **{len(intel_list)} 家厂商**"
                 f"（深度抓取 **{intel_pages} 个情报页 + {news_pages} 个动态页**）；"
                 f"海外一手情报自动汉化（品牌与型号名保留原文）；"
                 f"自动过滤页面抓取状态噪点，直接展示具体额度（Tokens/代金券/免费层）、"
                 f"可用模型、有效期与限制条件。")
    lines.append(f"> 📡 **博客动态订阅**：各厂商官方技术博客与更新日志单独维护至 [`llm-news-feeds.md`](llm-news-feeds.md)（共 {news_vendors} 个厂商），可导入 [`llm-news-feeds.opml`](llm-news-feeds.opml) 至 RSS 阅读器跟踪官方动态。")
    if feeds_base:
        site = _feeds_site_base(feeds_base)
        page_part = f"[网页浏览 / 一键订阅]({site}) ｜ " if site else ""
        lines.append(f"> 📡 **自建 RSS**（官方没有原生订阅源的厂商也能订）："
                     f"{page_part}"
                     f"[全厂商精选资讯（中文）]({feeds_base}/llm-news-all.xml) ｜ "
                     f"[全厂商精选资讯（英文）]({feeds_base}/llm-news-all.en.xml) ｜ "
                     f"单厂商源 `{feeds_base}/llm-news-{{vendor_id}}.xml`（英文加 `.en.xml`）。"
                     "精选资讯排除常规服务公告与企业动态；精选资讯与单厂商完整动态都带 `<content:encoded>` 全文（正文来自 `docs/articles/`），"
                     "阅读器里就地读完；feed 正文顶部也带在线阅读（中 / EN）链接；"
                     "浏览页每条都有独立的中 / EN 深链"
                     "（单语条目只给存在的一版，`?read=` 可分享），"
                     "点开即就地读对应语言正文"
                     "；中英两版按语言偏好**二选一**订阅"
                     "（同订会看到重复条目，`guid` 已用 `?li=1` 区分）。")
        lines.append(f"> 🛰 **额度变化订阅**（新活动 / 额度调整，前值 → 后值）："
                     f"[{INTEL_CHANGES_FEED}]({feeds_base}/{INTEL_CHANGES_FEED})")
        digest_page = f"[往期周报 / 月报]({site}digest.html)" if site else "往期周报 / 月报"
        lines.append(f"> 🗓 **周报 / 月报**：按 ISO 周与自然月收口额度变化、第一方原厂模型发布与策展精选，"
                     f"每期带中英全文阅读链接，可复制 Markdown 外发："
                     f"{digest_page} ｜ [周报 RSS]({feeds_base}/{WEEKLY_FEED})"
                     f" ｜ [月报 RSS]({feeds_base}/{MONTHLY_FEED})")
    lines.append("")

    # 白嫖攻略是独立生成块（GUIDE_BEGIN/END），已由 render_guide_block
    # 渲染到项目介绍之后，不在本情报区块内。
    lines.extend(_render_vendor_tables(records))

    lines.append(README_END)
    lines.append("")
    return "\n".join(lines)


def _replace_marker_block(text: str, begin: str, end: str, block: str) -> str:
    """替换一对 BEGIN/END 标记之间（含标记行）的内容；标记缺失时原样返回。"""
    i, j = text.find(begin), text.find(end)
    if i < 0 or j < i:
        return text
    return text[:i] + block + text[j + len(end):]


def render_reviewed_readme(path: Path, vendors: list[dict]) -> bool:
    """Sync reviewed fact tables and guide without another full crawl or fake crawl timestamp.

    Preserve previous live evidence only when the entire underlying fact table is
    unchanged. A changed fact must never appear next to a stale contradictory quote.
    Render all configured vendors even if review-apply selected only a subset.
    """
    if not path.exists():
        return False
    old = path.read_text(encoding="utf-8")
    begin = old.find(README_BEGIN)
    end = old.find(README_END, begin)
    if begin < 0 or end < 0:
        return False
    section = old[begin:end]
    boundary = section.find("\n---\n")
    if boundary < 0:
        return False
    # The last crawl timestamp and fetched page counters are observations, not
    # configuration counts. Update coverage if a vendor was added/removed, while
    # keeping the previous crawl's page counts clearly labelled as such.
    header = section[:boundary + 1]
    coverage = re.search(r"覆盖 \*\*(\d+) 家厂商\*\*", header)
    if coverage and int(coverage[1]) != len(vendors):
        header = header[:coverage.start(1)] + str(len(vendors)) + header[coverage.end(1):]
        header = header.replace(" 家厂商**（深度抓取", " 家厂商**（上次全量巡检深度抓取", 1)
    config_path = path.parent / "llm-intel.yaml"
    if config_path.is_file():
        configured_vendors, configured_sources = parse_yaml(config_path)
        if {v.get("id") for v in configured_vendors} == {v.get("id") for v in vendors}:
            subscribed = len({s.get("vendor_id") for s in configured_sources if s.get("type") in NEWS_TYPES})
            header = re.sub(r"(博客动态订阅[^\n]*?（共 )\d+( 个厂商）)",
                            lambda match: match[1] + str(subscribed) + match[2], header, count=1)
    evidence: dict[tuple[str, ...], str] = {}
    for match in re.finditer(r"(?m)^\| 字段 \| 详情 \|\n\|------\|------\|\n(?:\|[^\n]*\n)+", section):
        lines = match.group().splitlines()
        row = next((line for line in lines if line.startswith(_LIVE_EVIDENCE_ROW)), "")
        if row:
            evidence[_profile_rows_signature(lines)] = row
    records = order_vendor_records(_stub_intel_list(vendors))
    tables = _render_vendor_tables(records, prior_evidence=evidence)
    new_section = header + "\n".join(tables) + "\n" + README_END + "\n"
    return update_readme(path, new_section, render_guide_block(records))


def update_readme(path: Path, section: str, guide_section: str = "") -> bool:
    """刷新 README 的两个自动生成区块：白嫖攻略（GUIDE）+ 情报总表（INTEL）。

    屏蔽时间戳后比对，内容无变化则不写文件。README 布局为
    「人工头部 → 攻略块 → 快速开始 → 情报总表块 → 人工尾部（仓库结构 /
    更新机制 / 许可证 / 365 页脚）」：INTEL END **之后**的人工尾部原样保留
    （早先版本会丢弃 END 之后的内容，那是为清理 bootstrap 期遗留附录的一次性
    行为，布局调整后已不需要）。README 不存在则新建。返回是否发生写入。
    """
    if path.exists():
        old = path.read_text(encoding="utf-8")
    else:
        old = ("# Free LLM Intel · LLM 免费额度与活动情报\n\n"
               f"{GUIDE_BEGIN}\n{GUIDE_END}\n\n"
               "## 快速开始\n\n")
    if README_BEGIN not in old or README_END not in old:
        sep = "" if old.endswith("\n\n") else ("\n" if old.endswith("\n") else "\n\n")
        new = old.rstrip("\n") + sep + "\n" + section
    else:
        # 1) 先在静态前言区替换攻略块；旧 README 没有 GUIDE 标记时，
        #    退而求其次插到情报块之前（保证正确，位置可能不是最靠前）
        head = old[:old.find(README_BEGIN)]
        if GUIDE_BEGIN in head and GUIDE_END in head:
            head = _replace_marker_block(head, GUIDE_BEGIN, GUIDE_END, guide_section)
        elif guide_section:
            head = head.rstrip("\n") + "\n\n" + guide_section + "\n\n"
        # 2) 情报总表整块替换；END 之后的人工尾部保留
        tail = old[old.find(README_END) + len(README_END):]
        # section 末尾自带 '\n'，而人工尾部 tail 通常以 '\n\n' 开头；
        # 直接拼接每跑一次就会在 END 后多叠一行空行（实测曾滚到 85 行）。
        new = head + (section.rstrip("\n") + tail if tail.startswith("\n") else section + tail)
    if _mask_ts(new) == _mask_ts(old):
        return False
    _atomic_write_text(path, new)
    return True


# ---------------------------------------------------------------------------
# 博客 / 动态（RSS）单独输出
# ---------------------------------------------------------------------------

def _native_feed_vendors(intel_list: list[VendorIntel]) -> set[str]:
    """返回**官网自带** RSS/Atom 的厂商 id 集合。

    OPML 与 `llm-news-feeds.md` 都要用它来区分「官方原生源」与「本仓库自建源」，
    两处各写一遍判断迟早会漂移，所以共用这一个。
    """
    out: set[str] = set()
    for intel in intel_list:
        for page in intel.news_pages:
            if not page.ok:
                continue
            if page.stype == "feed" or page.feeds:
                out.add(intel.vendor_id)
                break
    return out


#: 这几家每条新闻都有规范直链（deepseek `/news/newsXXXXXX`、x.ai `/news/<slug>`、
#: claude.com `/blog/<slug>`、ai21 `/blog/<slug>/`），但动态页是单页列表，变更日志式
#: 提取器会给每个分节**合成**一个 `#d-<日期>-<n>` 锚点条目（见 extract 的 `f"d-{norm}-{n}"`
#: 兜底）。
#: 于是同一篇文章既有直链版又有锚点版，锚点版标题常是页面主标题或分节名，读者看到就是
#: 重复/错配条目（实测 x.ai 半数条目、deepseek 大部分条目是这种合成锚点）。只保留无
#: fragment 的规范直链。其他单页站（MiniMax / PPIO…）锚点**才是**条目身份，
#: 没有独立直链页，不在此列 —— 故按厂商白名单，而非全局去 fragment。
#: ai21_labs 是 2026-09-30 换源时加进来的：它的归档当时**只有**锚点（13 条全是
#: `blog/#d-…`，没有一条能点开的直链），换源后新条目走 wp-json 带规范地址，
#: 这批老锚点就纯剩死链了。
#: meta_llama 是 2026-11-21 加的：`ai.meta.com/blog` 的卡片区里混着**栏目标签**
#: （Open Source / Research / Blog Posts / Computer Vision），抽取器给它们也编了
#: `#d-<日期>-<n>` 锚点，于是归档里 8 条这样的「文章」全部 0 字、或长期 fetch_failed；
#: 真帖子在这页上都有 `/blog/<slug>/` 直链（实测 5 条已抓到正文）。
NEWS_CANONICAL_ONLY_VENDORS = {"deepseek", "xai_grok", "anthropic", "ai21_labs",
                               "meta_llama"}

#: changelog 式抽取给分节现编的锚点（`#d-<日期>-<n>`）：页面上不存在这个 id，
#: 点开只落到列表页顶部。真实页内锚（如 deepseek 的 `#时间-2026-10-17`）不匹配。
_SYNTHETIC_ANCHOR_RE = re.compile(r"^d-\d{4}-\d{2}-\d{2}-\d+$")


#: 归档侧也顺手剔除合成锚点的厂商。**故意比 `NEWS_CANONICAL_ONLY_VENDORS` 窄**：
#: 那个集合管的是「订阅流读什么」，这个管「归档留什么」，两者不能合并。
#: 依据（2026-11-21 实测）：xai / anthropic 的锚点行里仍有**唯一记录** ——
#: 2026-09-01 的 Fable 5.1 / Mythos 5.1、2026-07-31 的 Grok Voice Think Fast 2.0
#: 三条模型发布事件只存在于锚点行，剔掉之后 `model-releases.json` 直接从 229 掉到 226。
#: 归档是 record-of-record，不能因为「链接不好点」就删掉唯一一份记录；订阅流那边
#: 早已不收它们，读者不会看到，也已经够了。
#: meta_llama 不同：它的 8 条锚点标题全是栏目名（Open Source / Research / Blog Posts /
#: Computer Vision），正文 0 字，没有承载任何信息，留着只会每天重试抓正文。
ARCHIVE_DROP_SYNTHETIC_ANCHORS = {"meta_llama"}


# Editorial type is independent of factual verification and archive retention.
# Prefer explicit announcements, not isolated words such as migration or partnership.
_NOTICE_ACTION_RE = re.compile(
    r"下线|退役|弃用|停用|停服|停止(?:服务|支持|提供)|退出免费期|免费期(?:结束|到期|终止)|恢复原价|恢复计费|开始计费|"
    r"(?:折扣|定价|价格|计费|速率限制|限流).{0,12}调整|(?:模型|接口|参数|端点|API|服务|平台|版本|域名|密钥).{0,10}迁移(?:公告|通知)|"
    r"(?:model|api|endpoint|service|version|parameter).{0,45}\b(?:deprecat\w*|retir\w*|sunset|discontinu\w*)\b|"
    r"\b(?:deprecation|retirement|sunset|discontinuation) (?:notice|announcement|of|schedule)|"
    r"(?:end|ending|expiration) of (?:the )?free (?:tier|period|trial)|pricing (?:adjustment|changes?)|"
    r"promotional period over|platform-wide migration", re.I)
_NOTICE_CONTEXT_RE = re.compile(
    r"公告|通知|服务调整|模型|接口|参数|端点|版本|免费期|折扣|计费|价格|停用|"
    r"\b(?:models?|api|endpoint|service|version|parameter|deprecation|retirement|sunset|notice|pricing|migration)\b", re.I)
_NOTICE_LABEL_RE = re.compile(r"^【(?:模型服务调整|接口服务调整|服务调整|模型价格调整|价格调整|平台维护)】")
# A technical guide, a real new capability, or materially expanded free access remains news.
_NEWS_STRONG_RE = re.compile(
    r"教程|指南|实战|基准|评测|如何|架构|研究成果|研究论文|开源|技术报告|正式发布|发布了|推出|上线|新增|治理原则|安全原则|处理.{0,30}合作伙伴关系的策略|构建.{0,15}应用|永久降价|"
    r"\b(?:how to|guide|tutorial|benchmark|research (?:paper|report|results|findings)|open source|open weights|introducing|launch|now available|general availability|building)\b", re.I)
_COMPANY_HARD_RE = re.compile(
    r"(?:[A-ZＡ-Ｚ]\s*轮|种子轮|新一轮|完成.{0,25}|面向.{0,15}的)融资|融资.{0,12}(?:亿|万美元|欧元)|"
    r"(?:宣布|将|完成|正式)?收购.{1,50}|完成.{0,20}(?:业务合并|并购)|(?:出任|任命|加入|组建).{0,30}(?:董事会|董事长|CEO|CTO|总裁|首席)|"
    r"(?:设立|开设|新建).{0,30}(?:办公室|办事处)|^投资.{1,30}$|"
    r"\b(?:raises? \$|fundrais\w*|series [a-z] funding|new funding|acquires?|to acquire|acquisition of|"
    r"appoints? .{0,60} (?:board|officer|CEO|CTO)|joins? .{0,45}board of directors|opening an? .{0,40}office|"
    r"investing in .{1,40}$|business combination)\b", re.I)
_COMPANY_NOTICE_RE = re.compile(
    r"战略合作|达成.{0,8}合作|共建.{0,15}研究院|开幕式主论坛|内容合作|合作伙伴(?:关系|公布)|"
    r"\b(?:strategic partnership|content partnership|announce[s]? partnership|extend partnership|"
    r"partnership with .{1,70}$|partnerships?: .{1,70}$)\b", re.I)
_COMPANY_BODY_NEWS_RE = re.compile(
    r"(?:模型|API|工具|功能|服务|模型目录).{0,32}(?:现已上线|已正式上线|已在.{0,24}上线|现已可用|已开源)|"
    r"推出(?:了)?(?:全新|新的)?.{0,30}(?:容器|SDK|API|开发工具)|"
    r"\b(?:model|API|tool|feature|service).{0,60}(?:is now available|are now available|is live on|is open source)\b", re.I)


def news_kind(title: str, original_title: str = "", body: str = "") -> str:
    """Conservative presentation metadata; never infer from missing bodies."""
    texts = tuple((text or "").strip() for text in (title, original_title))
    if any(re.search(r"^(?:chore[:(]|日常维护[：:])", text, re.I) and re.search(r"\.github/|workflow|Terraform|CI\b", text, re.I) for text in texts):
        return "service"
    # Payment/account administration and support channels are useful to existing customers.
    if any(re.search(r"^(?:服务支持体系升级|企业用户的账户充值|新增对公合作协议|支持撤销退款|(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+)?(?:新增站内信功能|企业实名认证及对公支付功能上线|充值功能上线|计费功能上线)|.{0,35}API 开放平台(?:计费即将启动|充值功能开放通知))", text, re.I) for text in texts):
        return "service"
    if any(re.search(r"签署意向书|首家.{0,12}合作伙伴|视频访谈[：:].{0,60}合作|video interview.{0,60}partner", text, re.I) for text in texts):
        return "company"
    if any(_COMPANY_HARD_RE.search(text) for text in texts):
        if re.search(r"终止向.{0,40}提供.{0,20}模型.{0,50}停止服务", body[:4000]):
            return "service"
        return "company"
    if any(_NEWS_STRONG_RE.search(text) for text in texts):
        return "news"
    if any(_NOTICE_LABEL_RE.search(text) for text in texts):
        return "service"
    combined = " ".join(texts)
    for text in texts:
        if (_NOTICE_ACTION_RE.search(text) and _NOTICE_CONTEXT_RE.search(combined)
                or re.search(r"(?:下线|退役|弃用|停用|停服|停止服务|停止支持|deprecation|retirement)\s*[。！.!]?\s*$", text, re.I)
                or re.search(r"(?:^|[：: ])(?:deprecation|retirement)(?=[:：])", text, re.I)):
            return "service"
        if _COMPANY_NOTICE_RE.search(text):
            # A partnership can also announce an immediately available model/API.
            if _COMPANY_BODY_NEWS_RE.search(body[:4000]):
                return "news"
            return "company"
    return "news"


def article_news_kind(root: Path, vendor_id: str, url: str, title: str, original_title: str = "") -> str:
    """Use verified Agent decisions first, then publisher metadata and archived bodies."""
    return _article_classification(root, vendor_id, url, title, original_title)[0]


def _article_classification(root: Path, vendor_id: str, url: str, title: str, original_title: str) -> tuple[str, bool]:
    """Return the resolved kind and whether review or body evidence decided it."""
    from ops.news_kind_review import reviewed_kind
    verified = reviewed_kind(root, vendor_id, url)
    if verified is not None:
        return verified, True
    kind = news_kind(title, original_title)
    customer_story = bool(re.search(r"/(?:customer[-_]?stor(?:y|ies)|customers|case[-_]?stud(?:y|ies))/", urlparse(url).path, re.I))
    if kind != "company" and not (kind == "news" and customer_story):
        return kind, False
    import fulltext as _ft
    base = root / "docs" / "articles" / vendor_id / _ft.url_hash(url)
    for suffix in (".md", ".en.md"):
        try:
            body = _ft.read_body_doc(base.with_suffix(suffix))[1]
        except (OSError, ValueError):
            continue
        if customer_story and kind == "news":
            # A real implementation example is still useful to everyone. A vendor's
            # customer success story without one belongs in the vendor-specific feed.
            if re.search(r"^```(?:python|javascript|typescript|js|ts|bash|sh|curl|sql|json|go|rust)\b", body, re.M | re.I):
                return "news", True
            continue
        checked = news_kind(title, original_title, body)
        if checked != kind:
            return checked, True
    return ("company" if customer_story and kind == "news" else kind), False


def _drops_news_article(vendor_id: str, url: str, *, title: str = "",
                        in_archive: bool = False) -> bool:
    """按来源、条目身份和厂商收录范围排除文章。

    排除情况：
      * 已退役新闻源的历史残留，或被误认成文章的目录入口；
      * 商汤集团新闻中心里超出日日新订阅范围的稿件；
      * `NEWS_CANONICAL_ONLY_VENDORS` 里由 changelog 式抽取给分节**现编**的
        `#d-<日期>-<n>` 锚点 —— 页面上不存在这个 id，点开只落到列表页顶部。
        真实页内锚不在此列。

    合成锚点规则在 `in_archive=True` 时只对 `ARCHIVE_DROP_SYNTHETIC_ANCHORS` 生效：
    归档要留唯一记录，订阅流只挑能读的，两个判据的代价不一样。
    """
    if _is_retired_news_url(url):
        return True
    if (not in_archive and urlparse(url).fragment and re.fullmatch(
            r"在此页面上|On this page|想找更早的更新日志[？?]?|Looking for older changelogs[?]?",
            title.strip(), re.I)):
        return True
    if vendor_id == "sensetime_sensenova":
        return not _keeps_sensenova_news(title, url)
    if vendor_id not in NEWS_CANONICAL_ONLY_VENDORS:
        return False
    if in_archive and vendor_id not in ARCHIVE_DROP_SYNTHETIC_ANCHORS:
        return False
    return bool(_SYNTHETIC_ANCHOR_RE.match(urlparse(url).fragment))


def _rss_articles(intel: VendorIntel, today: str) -> list[Article]:
    """该厂商**会进订阅源**的文章：排除晚于今天的日期；`NEWS_CANONICAL_ONLY_VENDORS`
    只保留规范直链与**真实页内锚**（丢掉合成 `#d-<日期>-<n>` 锚点条目）；再把同一
    厂商内的重复标题折叠成一条。

    `write_rss_feeds` 只对有此类文章的厂商出源，所以 OPML 与 `llm-news-feeds.md` 里
    「本仓库自建源」的标注必须用**同一个判据** —— 否则当某厂商的文章日期全被误写成
    未来时，文档会给出一个并不存在的订阅地址（死链），而两边各自看都「对」。

    标题折叠是**浏览页去重**：即便去掉了合成锚点，同厂商仍可能有两份真实来源（RSS 与
    页面直链）给出同一句话。折叠时保留规范直链、其次最新日期那条（见 _prefer_article）。

    ⚠ 「归档 `.md` 逐条全量留档」这句**只对了一半**：`write_news_archives` 的增量合并
    同样调 `_dedup_same_title`（见那里的「2) 折叠同一篇的两个入口」），所以**影子行在归档
    里也会被折叠掉**，归档并非绝对只增不减。实测代价：deepseek 4 条 `news260424#d-<日期>-N`
    影子行（标题取自页面 H1、日期取自侧栏）被折叠，其中 3 条的日期由同日期规范行保留、
    1 条（2024-07-25）是该日期唯一记录。判定与边界由
    `TestArchiveShadowFold` 钉住，别把这里当"只增不减"的凭据引用。
    """
    kept: dict[str, Article] = {}
    for a in intel.all_news_articles:
        if a.date > today:
            continue
        # 只丢**合成**锚点：`#d-<日期>-<n>` 是 changelog 式抽取给分节现编的 id，
        # 页面上并不存在，点开只会落到列表页顶部。真实页内锚（deepseek 的
        # `#时间-2026-10-17` 这类）是能点开的条目标识，不能连带丢掉。
        if _drops_news_article(intel.vendor_id, a.url, title=a.title):
            continue
        key = _title_key(a.title)
        prev = kept.get(key)
        if prev is None or _prefer_article(a, prev):
            kept[key] = a
    return list(kept.values())


def _order_by_vendor_rank(intel_list: list[VendorIntel]) -> list[VendorIntel]:
    """按 `VENDOR_RANK`（模型知名度）给厂商排序，与 README 章节序 / quotas 一览 /
    浏览页厂商胶囊同一口径。

    回归：`llm-news-feeds.md` 与 `llm-news-feeds.opml` 曾直接沿用 `intel_list` 的
    抓取序（= yaml 定义序），于是 Anthropic 掉到 OpenAI 之后、被下调排名的硅基流动
    仍压在自研厂商前面——同一份名单在四个出口（README/quotas/浏览页/订阅文档）里
    顺序各不相同。统一走这张表，改排名只需动 `VENDOR_RANK` 一处。
    """
    return sorted(intel_list, key=lambda v: (vendor_rank_index(v.vendor_id), v.vendor_id))


def _news_display_name(intel: VendorIntel) -> str:
    """订阅文档里给读者看的厂商名：用 profile 的 `display_name`（与一览/README 同一
    展示名），未登记档案时回落 yaml 的 `brand`。"""
    prof = get_provider_profile(intel.vendor_id, intel.brand, intel.homepage)
    return prof.get("display_name") or intel.brand


#: 末尾的括号限定（半角/全角都吃）：`通义千问 (阿里云)` / `Modular (原 BentoCloud/BentoML)`。
_PAREN_SUFFIX_RE = re.compile(r"\s*[（(][^（）()]*[)）]\s*$")


def _feed_name(intel: VendorIntel) -> str:
    """feed / 订阅清单里给**普通读者**看的名字。

    优先用 `FEED_ALIASES` 里人工定的产品名（`Anthropic Claude` → `Claude`、
    `Cloudflare Workers AI` → `Cloudflare AI`）；没配的厂商回落到 display_name
    去掉末尾括号限定（`通义千问 (阿里云)` → `通义千问`）。

    README 用完整 display_name 当身份（它解释「这家是谁」），feed 名是读者在阅读器
    侧栏扫一眼要认出来的标签——公司全名、内部项目名、括号限定在这里都是负资产。
    四个出口（RSS 频道标题、OPML 条目、`llm-news-feeds.md` 标题、vendors.json）
    **必须同名**：此前 RSS 用 yaml brand、OPML 用 display_name，同一家厂商在两个
    列表里叫两个名字。
    """
    alias = feed_alias(intel.vendor_id)
    if alias:
        return alias
    name = _news_display_name(intel)
    prev = None
    while prev != name:
        prev = name
        name = _PAREN_SUFFIX_RE.sub("", name).strip()
    return name or prev


def render_news_section(intel_list: list[VendorIntel], feeds_base: str = "",
                        merged_limit: int = RSS_MERGED_LIMIT,
                        vendor_limit: int = RSS_VENDOR_LIMIT) -> str:
    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    today = now.strftime("%Y-%m-%d")
    lines: list[str] = []
    lines.append(NEWS_BEGIN)
    lines.append("")
    lines.append("## 厂商博客 / 更新动态订阅源")
    lines.append("")
    lines.append(f"> 由 `crawler_llm_intel.py` 自动整理，最近整理：**{now_str}**。")
    lines.append(">")
    lines.append("> 各厂商的官方博客、工程文章、更新日志**单独维护在此**，不混入 README 的免费额度情报；")
    lines.append("> 每个厂商下方列出从官方 RSS / 博客页**实际抓取的最新文章**（标题自动汉化、附发布日期与原文链接）。")
    lines.append("> 主文档每家仅展示**最新 5 篇**；**完整文章归档**按厂商拆分到 [`llm-news/`](llm-news/) 子目录"
                 "（每厂商一个 `.md`，全量罗列该来源所有文章）。")
    lines.append("> 可将同目录下的 `llm-news-feeds.opml` 导入任意 RSS 阅读器（如 Feedly / Inoreader / "
                 "NetNewsWire / 本地阅读器）"
                 + ("统一订阅（原生源 + 本仓库自建源 + 英文镜像，OPML 里分组）。"
                    if feeds_base else "订阅**官方原生源**。"))
    if feeds_base:
        site = _feeds_site_base(feeds_base)
        lines.append(">")
        lines.append("> 📡 **本仓库自建 RSS**：把下方归档直接转成订阅源，"
                     "**官方没有原生 RSS 的厂商也能订阅**（标题同样已汉化，每日随巡检刷新）：")
        if site:
            lines.append(f"> - 网页浏览 / 一键订阅：[{site}]({site})"
                         "（可关注多个厂商、只看关注、导出个人 OPML，也可按厂商筛选和搜索）")
        lines.append(f"> - 全厂商精选资讯（覆盖全部有动态源的厂商；不含常规服务公告与企业动态）：[`llm-news-all.xml`]({feeds_base}/llm-news-all.xml)"
                     f"（{merged_scope_text(merged_limit)}，带厂商前缀，可按 `category` 过滤）")
        lines.append(f"> - 英文镜像（全厂商精选资讯 · 英文）：[`llm-news-all.en.xml`]({feeds_base}/llm-news-all.en.xml)"
                     "（源语言标题，中文原生源的厂商不出现在这里）")
        lines.append(f"> - 单厂商源：`{feeds_base}/llm-news-{{vendor_id}}.xml`"
                     f"（{vendor_scope_text(vendor_limit)}；把 `{{vendor_id}}` 换成下方括号里的厂商 id，"
                     "如 `llm-news-openai.xml`；英文镜像同名加 `.en.xml`）")
        lines.append("> - ⚠️ 精选资讯与各厂商完整单源**内容重叠**，二选一订阅即可（都订会出现重复条目）；"
                     "中英两版**同时订**会看到同一份新闻各一条（guid 加了 `?li=1` 后缀区分，"
                     "阅读器不会自动去重）。**建议按语言偏好二选一**。")
        lines.append("> - 精选资讯只收有日期且分类为资讯的条目；服务公告、企业动态保留在单厂商完整源。关注若干厂商可在网页导出个人 OPML。")
        lines.append("> - 每条 feed 的全文顶部都带「在线阅读：中文 / English」链接"
                     "（语料有哪版给哪版）；`<link>` 仍是原文，方便回源核对。")
        if site:
            lines.append(f"> - 周报 / 月报（按 ISO 周与自然月策展）："
                         f"[往期浏览]({site}digest.html) ｜ "
                         f"[周报 RSS]({feeds_base}/{WEEKLY_FEED}) ｜ "
                         f"[月报 RSS]({feeds_base}/{MONTHLY_FEED})")
        else:
            lines.append(f"> - 周报 / 月报：{WEEKLY_FEED} ｜ {MONTHLY_FEED}")
    lines.append("")

    vendors_with_news = _order_by_vendor_rank([v for v in intel_list if v.news_pages])
    # 官网自带 RSS/Atom 的厂商：其余厂商才是自建源的真正用户，逐条标出来，
    # 否则读者看到「未发现 RSS/Atom 链接」会以为这家订不了 —— 而我们其实自建了一个。
    native_ids = _native_feed_vendors(vendors_with_news)
    feed_count = 0
    vendors_with_articles = 0
    for intel in vendors_with_news:
        lines.append(f"### {_feed_name(intel)} ({intel.vendor_id})")
        shown_api_pages = set()
        for page in intel.news_pages:
            label = type_label(page.stype)
            if page.display_url and page.stype != "feed":
                display_key = (page.display_url, label, page.ok, page.error)
                if display_key in shown_api_pages:
                    continue
                shown_api_pages.add(display_key)
            if page.stype == "feed":
                # 显式 RSS/Atom 源：直接列出订阅地址
                lines.append(f"- 📡 [{label}]({page.url})：`{page.final_url or page.url}`")
                feed_count += 1
                continue
            lines.append(f"- 页面：[{label}]({page.display_url or page.url})")
            if not page.ok:
                lines.append(f"  - ❌ 抓取失败：{page.error}（可直接访问页面查看）")
                continue
            if page.feeds:
                for feed in page.feeds:
                    feed_count += 1
                    lines.append(f"  - 📡 RSS/Atom：{feed}")
            elif json_api_body(page) or page.display_url:
                # 数据接口源：印「未发现 RSS」是错话（它本来就没有 HTML 页面可发现），
                # 印「已尝试直接从页面提取文章条目」更是把读者指向抓不出条目的页面。
                # 带上 display_url 是为了 --rebuild-only：重建出的页没有响应体，
                # json_api_body 判不出来，而 yaml 里声明了 `page` 就等价于「这是个数据
                # 接口源」—— 否则同一份产物在实抓与重建之间来回翻这一行。
                # 措辞刻意**不提页面是怎么渲染的**：千问那个站是前端渲染，AI21 是
                # WordPress 服务端渲染（弃用 HTML 是因为列表页只给合成锚点），两家共用的
                # 事实只有「官方没给 RSS，条目来自接口」。
                lines.append("  - 🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口")
            else:
                hint = "页面可见文本过少，可能为动态渲染" if page.sparse else "页面 HTML 中未发现 RSS/Atom 链接"
                lines.append(f"  - ⚠️ {hint}，已尝试直接从页面提取文章条目")
        if feeds_base and intel.vendor_id not in native_ids and _rss_articles(intel, today):
            lines.append(f"- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）："
                         f"[`llm-news-{intel.vendor_id}.xml`]"
                         f"({feeds_base}/llm-news-{intel.vendor_id}.xml)")
        if intel.news_articles:
            vendors_with_articles += 1
            lines.append("- 📰 **最新归档文章**（标题汉化，按发布日期排序）：")
            for idx, art in enumerate(intel.news_articles, 1):
                title_zh = article_title_zh(art)
                date_part = f"（{art.date}）" if art.date else ""
                lines.append(f"  {idx}. [{title_zh}]({art.link or art.url}){date_part}")
            n_all = len(intel.all_news_articles)
            if n_all > len(intel.news_articles):
                lines.append(f"  - 📄 完整文章归档（共 {n_all} 篇）："
                             f"[{intel.vendor_id}.md](llm-news/{intel.vendor_id}.md)")
        else:
            lines.append("- ⚠️ 本次未提取到文章条目，请直接访问上方页面或官方 X / 公众号查看更新")
        lines.append("")

    lines.append(f"---")
    lines.append(f"共整理 {len(vendors_with_news)} 个厂商的动态入口（其中 {vendors_with_articles} 个"
                 f"成功提取最新文章），RSS/Atom 源 {feed_count} 个。")
    lines.append("")
    lines.append(NEWS_END)
    lines.append("")
    return "\n".join(lines)


def update_news_md(path: Path, section: str) -> bool:
    """刷新博客主文档；屏蔽时间戳/抓取日期后无变化则不写文件。返回是否写入。"""
    if path.exists():
        old = path.read_text(encoding="utf-8")
    else:
        old = "# LLM 厂商博客 / 更新动态订阅源\n\n"
    pattern = re.compile(
        re.escape(NEWS_BEGIN) + r".*?" + re.escape(NEWS_END) + r"\n?",
        re.DOTALL,
    )
    if pattern.search(old):
        # 替换串走 lambda：section 是厂商文章标题拼出来的正文，一旦含反斜杠
        # （Windows 路径、LaTeX、正则示例的文章标题都可能出现），re.sub 会把它
        # 当转义序列解释（\g、\1 直接报错，\n 变成换行）——文档被静默改写。
        new = pattern.sub(lambda _m: section, old)
    else:
        new = old.rstrip("\n") + "\n\n" + section

    def mask(s: str) -> str:
        s = _TS_RE.sub("__TS__", s)
        return re.sub(r"抓取于 \d{4}-\d{2}-\d{2}", "抓取于 __DATE__", s)

    if path.exists() and mask(new) == mask(old):
        return False
    _atomic_write_text(path, new)
    return True


def write_opml(path: Path, intel_list: list[VendorIntel], feeds_base: str = "",
               merged_limit: int = RSS_MERGED_LIMIT,
               changes_feed: bool = True,
               feeds_dir: Path | None = None,
               digest_feeds: bool = False) -> int:
    """将发现的 RSS/Atom 源写成 OPML（可导入 RSS 阅读器）。
    返回官方原生源 + 自建源 + 聚合流的行数（情报变化流不计入；自建源为空时聚合流
    成组也未写入，同样不计）。

    OPML 是读者真正会**导入**的那份清单，所以它必须覆盖"我能订到的全部"，而不只是
    "厂商官网自带的那些"：仅少数厂商有原生源，多数官方页面根本没有 feed ——
    而本仓库恰恰为它们自建了订阅源。只列原生源的清单会让人以为其余厂商订不了。

    因此 feeds_base 非空（即线上 / CI）时最多再追加三组：
    - 「自建源」：**只收没有原生源的那几家**。有原生源的厂商不重复收录 —— 自建源内容
      与其原生源重叠，两组都订会在阅读器里出现重复条目。
    - 「聚合流」：合并流，单条订阅即可覆盖全部有动态源的厂商；与上面各组同样重叠，
      单独成组便于读者按需只勾一个。
    - 「情报变化」：本仓库自建的新活动 / 新额度变化流（跟踪白嫖政策变动，与厂商动态无关）。
      changes_feed=False 时不写这一组：该流「两类事件都没有就不产出文件」，
      新 fork 首轮（无变更日志、雷达也可能为空）列出它就是给读者一个 404。
      调用方传入本轮 write_intel_changes_feed 的实际产出（见 main 里的调用顺序）。
    - 「周报 / 月报」：按 ISO 周与自然月策展的两条流；digest_feeds=False 时不写
      （本轮没有产出任何一期时列出就是死链）。

    merged_limit 只影响条目文案里的收录范围（走 `merged_scope_text`：默认 0 = 全量，
    非 0 时显示「最近 N 条」）—— 必须跟 `write_rss_feeds` 实际用的上限一致，
    否则 `--rss-limit` 一改，清单上的文案就是错的。
    """
    outlines: list[tuple[str, str, str, str]] = []  # (brand, title, xmlUrl, htmlUrl)
    seen_feeds: set[str] = set()
    intel_list = _order_by_vendor_rank(intel_list)
    for intel in intel_list:
        for page in intel.news_pages:
            if not page.ok:
                continue
            html_url = page.final_url or page.url
            # 显式 type=feed 的源本身就是订阅地址；其余页面取 HTML 中发现的 feed 链接
            page_feeds = [page.final_url or page.url] if page.stype == "feed" else list(page.feeds)
            for feed in page_feeds:
                if not feed or feed in seen_feeds:
                    continue
                seen_feeds.add(feed)
                label = TYPE_LABELS.get(page.stype, page.stype)
                title = f"{_feed_name(intel)} · {label}"
                outlines.append((_feed_name(intel), title, feed, html_url))

    def esc(s: str) -> str:
        return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace('"', "&quot;"))

    def group(title: str, rows: list[tuple[str, str, str]]) -> list[str]:
        """一组 outline；rows 为 (显示名, xmlUrl, htmlUrl)。"""
        out = [f'    <outline text="{esc(title)}" title="{esc(title)}">']
        for name, xml_url, html_url in rows:
            out.append(
                f'      <outline type="rss" text="{esc(name)}" title="{esc(name)}" '
                f'xmlUrl="{esc(xml_url)}" htmlUrl="{esc(html_url)}"/>'
            )
        out.append("    </outline>")
        return out

    # 自建源：只收官网没有原生 RSS 的厂商（有原生源的不重复收录，避免阅读器里出现重复条目）
    native_ids = _native_feed_vendors(intel_list)
    site = _feeds_site_base(feeds_base)
    today = datetime.now().strftime("%Y-%m-%d")
    self_hosted: list[tuple[str, str, str]] = []
    # 英文镜像自建源：本轮 write_rss_feeds 落盘的 .en.xml 才算（native-only 厂商没有）
    english_self: list[tuple[str, str, str]] = []
    # feeds_dir 由调用方显式传入（OPML 常放在仓库根、feed 文件在 docs/feeds，
    # 用 path.parent 会指错目录）；未传时退回 path.parent 兼容测试
    _feeds_dir = feeds_dir if feeds_dir is not None else (path.parent if path else None)
    if feeds_base:
        for intel in intel_list:
            # 判据与 write_rss_feeds 出源的判据同源（_rss_articles）：否则文章日期全被
            # 误写成未来的厂商会在这里列出、却没有对应的源文件（死链）。
            if intel.vendor_id in native_ids or not _rss_articles(intel, today):
                continue
            self_hosted.append((
                f"{_feed_name(intel)} · 官方动态",
                f"{feeds_base}/llm-news-{intel.vendor_id}.xml",
                site or feeds_base,
            ))
            en_file = _feeds_dir / f"llm-news-{intel.vendor_id}.en.xml" if _feeds_dir else None
            if en_file and en_file.exists():
                english_self.append((
                    f"{_feed_name(intel)} · English",
                    f"{feeds_base}/llm-news-{intel.vendor_id}.en.xml",
                    site or feeds_base,
                ))

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<opml version="2.0">',
        "  <head>",
        "    <title>LLM 厂商博客 / 更新动态订阅源</title>",
        f"    <dateCreated>{esc(now)}</dateCreated>",
        "  </head>",
        "  <body>",
    ]
    lines += group("官方原生源（厂商自带 RSS）", [(t, x, h) for _b, t, x, h in outlines])
    if self_hosted:
        lines += group("自建源（官方没有原生 RSS）", self_hosted)
        lines += group("全部厂商 · 一条订完", [(
            "全部厂商 · 精选资讯（%s，带厂商前缀）" % merged_scope_text(merged_limit),
            f"{feeds_base}/llm-news-all.xml",
            site or feeds_base,
        )])
    if english_self:
        # 英文镜像组：给英语读者；同订中英两条源会看到重复条目（guid 不同，阅读器不去重），
        # 建议读者按语言偏好二选一
        lines += group("英文镜像（源语言，与中文源二选一）", english_self)
        lines += group("英文源 · 一条订完", [(
            "All vendors · selected news (%s)" % merged_scope_text(merged_limit),
            f"{feeds_base}/llm-news-all.en.xml",
            site or feeds_base,
        )])
    if feeds_base and changes_feed:
        # 第四组：不是「厂商动态」而是「本仓库情报台账的变化」——新活动、
        # 额度调整（前值→后值），订阅这一个即可跟踪白嫖政策变动。
        lines += group("额度 / 活动变化（本仓库自建）", [(
            "免费额度 · 新活动与额度变化流",
            f"{feeds_base}/llm-intel-changes.xml",
            site or feeds_base,
        )])
    if feeds_base and digest_feeds:
        # 第五组：按周 / 按月的策展摘要（额度变化 + 模型发布 + 精选文章）。
        # 只有本轮真的产出了期数才列；空库 fork 不写这一组，避免 404。
        lines += group("周报 / 月报（本仓库自建）", [
            ("LLM 情报周报 · 每周",
             f"{feeds_base}/llm-weekly.xml", f"{site}digest.html" if site else feeds_base),
            ("LLM 情报月报 · 每月",
             f"{feeds_base}/llm-monthly.xml", f"{site}digest.html" if site else feeds_base),
        ])
    lines.append("  </body>")
    lines.append("</opml>")
    content = "\n".join(lines) + "\n"
    # 以实际写出的 outline 为准：分组条件（原生源 / 自建源 / 英文镜像 / 变化流 /
    # 周报月报）各自有分支，手写公式曾少算一条、日志与清单对不上。
    total = content.count('type="rss"')
    if path.exists():
        old = path.read_text(encoding="utf-8")
        masked = re.sub(r"<dateCreated>[^<]*</dateCreated>",
                        "<dateCreated>__TS__</dateCreated>", old)
        if masked == re.sub(r"<dateCreated>[^<]*</dateCreated>",
                            "<dateCreated>__TS__</dateCreated>", content):
            return total
    _atomic_write_text(path, content)
    return total


# 标题用贪婪 `(.+)` 而不是 `[^\]]+`：标题里可能出现方括号（实测 huggingface 有 3 篇
# "Director of Machine Learning Insights [Part 4]"），`[^\]]+` 会停在第一个 `]` 上导致
# **整行失配** —— 这些条目既进不了 RSS，又因为增量合并靠这个正则读回旧归档而可能被静默
# 丢掉（归档"只增不减"的保证会被破坏）。贪婪匹配会一直回溯到最后一个 `](http…`，
# 尾部锚定保证不会多吞。
_ARCHIVE_ARTICLE_RE = re.compile(
    r"^\d+\.\s+\[(.+)\]\((https?://[^)]+)\)"
    r"(?:（([^）]+)）)?(?:\s*<!--\s*orig:(.*?)\s*-->)?"
    r"(?:\s*<!--\s*url:(.*?)\s*-->)?\s*$")


def _dedup_same_title(arts: list[Article]) -> list[Article]:
    """折叠「同一篇文章被两个入口各收一次」的重复（同厂商内按标题归组）。

    实测 68 组重复的成因：博客页既有卡片链接（`/blog#d-…` 锚点）又有详情页直链，
    或 changelog 同一条目在页面出现两次（锚点带 `-1` 后缀）。两条规则足够覆盖，
    且不会误伤真同名文章：
    ① 标题+日期完全相同 → 同一篇；
    ② 标题相同、一条是锚点卡一条是直链 → 锚点卡是详情页的索引影子。
    双直链且日期不同（openai 跨年三篇「团队近况」）不动 —— 那是真文章重名。
    保留优先级：直链 > 锚点，其次 URL 更短者。
    """
    def norm_title(s: str) -> str:
        return re.sub(r"\s+", " ", s or "").strip().lower()

    def aliases(a: Article) -> set[str]:
        """一篇文章的标题别名：原文标题 + 显示标题。

        同一篇的两种落盘形态 —— RSS 条目（title=英文、zh_title=译文）与归档条目
        （title 就是当年冻结的中文）—— 措辞可能不同（一次 AI 润色、一次机翻），
        只按显示标题归组会漏；原文标题是稳定锚，两个别名任一命中即同一篇。
        """
        out = set()
        for s in (a.title, a.zh_title):
            n = norm_title(s)
            if n:
                out.add(n)
        return out

    def is_shadow(x: Article, y: Article) -> bool:
        """一条是锚点卡、一条是直链 → 锚点卡是详情页的索引影子。"""
        return ("#" in x.url) != ("#" in y.url)

    def same_day(x: Article, y: Article) -> bool:
        return bool(x.date) and x.date == y.date

    def better(a: Article, b: Article) -> Article:
        af, bf = "#" in a.url, "#" in b.url
        if af != bf:
            return b if af else a
        return a if len(a.url) <= len(b.url) else b

    # 标准并查集：原文标题或显示标题任一相同即同一篇（措辞不同的两种落盘形态
    # 也能合并），合并后按组折叠。
    parent = list(range(len(arts)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[max(ri, rj)] = min(ri, rj)

    owner: dict[str, int] = {}
    for idx, a in enumerate(arts):
        for al in aliases(a):
            if al in owner:
                union(idx, owner[al])
            else:
                owner[al] = idx
    buckets: dict[int, list[tuple[int, Article]]] = {}
    for idx, a in enumerate(arts):
        buckets.setdefault(find(idx), []).append((idx, a))
    kept_pairs: list[tuple[int, Article]] = []
    for group in buckets.values():
        kept: list[list] = []           # [占位下标, 胜出 Article]
        for pos, a in group:            # 按 idx 递增遍历，占位下标即组内最早
            for slot in kept:
                if same_day(a, slot[1]) or is_shadow(a, slot[1]):
                    slot[1] = better(a, slot[1])
                    break
            else:
                kept.append([pos, a])
        kept_pairs.extend(kept)
    return [a for _pos, a in sorted(kept_pairs, key=lambda p: p[0])]


def _read_archive_text(arch_path: Path) -> str:
    """首次收录允许缺文件。其余读取错误须中止，避免新条目覆盖历史归档。"""
    try:
        return arch_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def parse_archived_articles(arch_path: Path) -> list[Article]:
    return _parse_archive_text(_read_archive_text(arch_path))


def _parse_archive_text(text: str) -> list[Article]:
    """从归档 Markdown 中恢复历史文章条目。

    归档里存的就是**汉化后的显示标题**，所以含汉字时必须同时填 `zh_title`：
    输出标题取的是 `zh_title or translate_to_zh(title)`，留空等于把冻结的中文
    再送回机翻一遍——Google 对中文串会把里面原样保留的英文产品名直译掉
    （「Patch Time Series」→「贴片时间序列」），次日就写进归档。
    """
    articles: list[Article] = []
    for line in text.splitlines():
        m = _ARCHIVE_ARTICLE_RE.match(line.strip())
        if m:
            disp, url, date_val, orig, ident = (m.group(i) or "" for i in (1, 2, 3, 4, 5))
            # 归档存的是 HTML 语境的标题，源站常写成实体（`&amp;`）。实抓路径经
            # HTMLParser 已经解码，`--rebuild-only` 直接读 .md，不补解码就会把实体
            # 原样漏进产物（实测 longcat 条目在 model-releases.json 里显示成 `&amp;`）。
            disp = html_mod.unescape(disp)
            orig = html_mod.unescape(orig.strip())
            # `<!--url:…-->` 里是**身份**，可见链接是给人点的那个（见 Article.link）。
            # 旧归档行没有这个注释，可见链接就是身份，两者相同。
            ident = html_mod.unescape(ident.strip())
            link = url if not ident or ident == url else url
            if ident:
                url = ident
            if orig and orig != disp and re.search(r"[A-Za-z]{3}", orig):
                # 带 `<!--orig:…-->` 的新归档行：可见标题是冻结的中文显示，注释里是英文原文。
                # 还原成「title=英文原文 / zh_title=中文显示」这对形态（与实抓 RSS 条目一致），
                # 这样产出层能把 original_title 稳定写进 articles.json，不再只靠上一版快照。
                articles.append(Article(title=orig, url=url, link=link,
                                        zh_title=disp,
                                        date=_drop_future_date(date_val)))
            else:
                # 旧行（无注释）：可见标题即显示标题；含汉字时它是冻结译文，必须填进
                # zh_title，否则输出标题会把它再送回机翻（Google 会直译其中原样保留的产品名）。
                # 「注释与可见标题相同」是另一种冻结：= 看过原文、判定这条就该留英文
                # （产品名，如 `Grok Imagine API`）。不填 zh_title 的话它每轮都被当成
                # 「还没汉化」重送机翻，实测被翻成「Grok 想象 API」写回归档。
                # 判据无歧义：机翻失败留下的英文行**不写注释**（写入条件是译文≠原文）。
                frozen = disp if (_CJK_CHAR_RE.search(disp) or (orig and orig == disp)) else ""
                articles.append(Article(title=disp, url=url, link=link,
                                        zh_title=frozen,
                                        date=_drop_future_date(date_val)))
    return articles


def find_title_drift(root: Path) -> list:
    """归档可见标题一个汉字都没有，而台账里同一 URL 的标题有汉字 → 中文被挡在展示层之外。

    为什么必须反向查：`orig == 可见标题` 在 `parse_archived_articles` 里等于「看过原文、
    判定该留英文」，此后永久不再翻译——可同一个形态也可能是**标题残骸**：抓取或横扫时
    只留下品牌名/锚文本，副标题整段丢了（实测 `BenCzechMark` 丢了 `- Can your LLM
    Understand Czech?`，groq 18 行显示英文锚文本而台账里早有 agent 中文标题）。
    只看归档分不出这两种，只能拿台账对。返回违规描述列表（空=合规）。
    """
    ledger = root / "docs/feeds/bodies.json"
    if not ledger.exists():
        return []
    try:
        bodies = json.loads(ledger.read_text(encoding="utf-8")).get("bodies", {})
    except (ValueError, OSError):
        return []
    by_key = {}
    for key, e in bodies.items():
        vendor, _, url = key.partition("\t")
        by_key[(vendor, url.rstrip("/"))] = e.get("title", "")
    drift = []
    for arch in sorted((root / "llm-news").glob("*.md")):
        for line in arch.read_text(encoding="utf-8").splitlines():
            m = _ARCHIVE_ARTICLE_RE.match(line.strip())
            if not m:
                continue
            disp = m.group(1) or ""
            # join 键必须与 `parse_archived_articles` / `fetch_bodies` **同源**：带
            # `<!--url:-->` 的行里身份是 group(5)，可见链接只是给人点的那个。拿 group(2)
            # 去查台账，实测 54 行 ident≠可见链接、其中 47 行在台账里查不到 —— 全是单页
            # 变更日志的切片行（可见链接被截到 `…`、身份带完整锚点），恰恰是本函数最该
            # 盯的那批，于是这道闸对它们整片失明。
            url = (html_mod.unescape((m.group(5) or "").strip())
                   or (m.group(2) or "").rstrip("/"))
            led = by_key.get((arch.stem, url), "")
            if led and _CJK_CHAR_RE.search(led) and not _CJK_CHAR_RE.search(disp):
                drift.append(f"{arch.stem}: 归档 {disp[:40]!r} 挡住了台账中文 {led[:40]!r}")
    return drift


#: `--repolish-titles` 的默认窗口与批量：只回头收拾**近期**仍是机翻的冻结标题。
REPOLISH_SINCE_DAYS = 30
REPOLISH_LIMIT = 40
REPOLISH_CHECK_LIMIT = 200


def _looks_like_machine_title(disp: str, orig: str, has_orig: bool, translate) -> bool:
    """归档行是否仍是机翻（`--repolish-titles` 的候选判据）。

    两条都能自证，不用人读：
    ① 可见标题是中文，且与「拿英文原题重跑一次机翻」逐字相同 —— Google 对同一条目
       不会隔天给出另一种译法，相同即当年就是它写的（LLM 润色稿撞上的概率可忽略）。
    ② 可见标题一个汉字都没有，又不是「有意留英文」形态（`<!--orig:-->` 与可见标题
       同名，见 `_parse_archive_text`）—— 这种行当天润色没落地，归档里只剩机翻英文。
       纯型号行（不足两个词或短于 24 字）不算：那本来就该是英文标题。
    """
    if _CJK_CHAR_RE.search(disp):
        return bool(orig) and translate(orig).strip() == disp
    if has_orig and orig.strip() == disp.strip():
        return False
    return len(disp) >= 24 and len(disp.split()) >= 2


def repolish_archived_titles(root: Path, *, vendors=(), since: str = "",
                             limit: int = REPOLISH_LIMIT,
                             check_limit: int = REPOLISH_CHECK_LIMIT,
                             dry_run: bool = False, today: str = "",
                             polish=None, translate=None) -> dict:
    """把归档里仍是机翻的冻结标题再过一次 LLM 润色（脚本口径，不手改 llm-news/）。

    `write_news_archives` 的标题润色只在「首次收录当天」跑一次，结果进归档即冻结；
    那天通道不可用，机翻标题就一直挂着（2026-12 实测近期 26 条标题里 22 条是机翻，
    其中 4 条有硬错：agents 译成「客服人员」、Claude Code 拆成「Claude 代码」、
    alignment 译成「一致性」、整条留英文）。这个维护入口只改**标题**：

    * 改写点：`llm-news/<vendor>.md` 行内链接文字；日期、`<!--orig:-->`、
      `<!--url:-->` 与原行其余字节原样保留；
    * 台账 `docs/feeds/bodies.json` 的 `title` 同步（只改与旧可见标题逐字相同的那行）；
    * 视图与语料 frontmatter 不碰：跑完先 `--render-only`，再 `--repair-body-titles`。

    返回统计（含逐条 changes）；`dry_run=True` 只算不写。
    """
    import datetime as _dt
    import fulltext
    today_date = _dt.date.fromisoformat(today) if today else _dt.date.today()
    since = since or (today_date - _dt.timedelta(days=REPOLISH_SINCE_DAYS)).isoformat()
    translate = translate or translate_to_zh
    polish = polish or make_llm_title_polisher()
    wanted = {v for v in vendors if v}
    news_dir = root / "llm-news"
    stats = {"scanned": 0, "checked": 0, "candidates": 0, "rewritten": 0,
             "skipped": 0, "ledger": 0, "changes": [], "dry_run": dry_run}
    rows: list[dict] = []
    for arch in sorted(news_dir.glob("*.md")):
        vendor = arch.stem
        if wanted and vendor not in wanted:
            continue
        for idx, raw in enumerate(arch.read_text(encoding="utf-8").splitlines(keepends=True)):
            body = raw.rstrip("\r\n")
            eol = raw[len(body):]
            lead = len(body) - len(body.lstrip())
            m = _ARCHIVE_ARTICLE_RE.match(body.strip())
            if not m:
                continue
            stats["scanned"] += 1
            date_val = (m.group(3) or "").strip()
            if not date_val or date_val < since:
                continue
            disp = html_mod.unescape(m.group(1) or "")
            orig = html_mod.unescape((m.group(4) or "").strip())
            if not disp:
                continue
            ident = (html_mod.unescape((m.group(5) or "").strip())
                     or html_mod.unescape((m.group(2) or "").strip()))
            # 重写「原本就是英文标题」的行时顺手补 <!--orig:…--> 注释：不补的话，可见标题变
            # 中文而原文没落盘，英文镜像 feed 与 articles.json 的 original_title 就空了
            # （直到下一轮巡检重写整份归档才补上）。
            needs_orig = not orig and not _CJK_CHAR_RE.search(disp)
            rows.append({"arch": arch, "idx": idx, "vendor": vendor, "disp": disp,
                         "orig": orig, "has_orig": bool(orig), "ident": ident,
                         "start": lead + m.start(1), "end": lead + m.end(1),
                         "orig_insert": lead + (m.start(5) if m.group(5) is not None
                                                else m.end()),
                         "needs_orig": needs_orig, "eol": eol})

    candidates: list[dict] = []
    for row in rows:
        if len(candidates) >= limit or stats["checked"] >= check_limit:
            break
        stats["checked"] += 1
        if _looks_like_machine_title(row["disp"], row["orig"], row["has_orig"], translate):
            candidates.append(row)
    stats["candidates"] = len(candidates)

    accepted: list[tuple[dict, str]] = []
    for vendor in sorted({r["vendor"] for r in candidates}):
        group = [r for r in candidates if r["vendor"] == vendor]
        sources: list[str] = []
        for r in group:
            src = r["orig"] if r["has_orig"] else r["disp"]
            if src and src not in sources:
                sources.append(src)
        try:
            mapping = polish(vendor, sources) or {}
        except Exception as exc:          # 与巡检一致：润色失败回落，不中断
            print(f"      [repolish] {vendor}：润色失败（{type(exc).__name__}: {exc}）",
                  file=sys.stderr)
            mapping = {}
        for r in group:
            src = r["orig"] if r["has_orig"] else r["disp"]
            zh = (mapping.get(src) or "").strip()
            zh = space_cjk_latin(zh)
            if not zh or zh == r["disp"] or not _CJK_CHAR_RE.search(zh):
                stats["skipped"] += 1
                continue
            accepted.append((r, zh))

    by_arch: dict[Path, list[tuple[dict, str]]] = {}
    for row, zh in accepted:
        by_arch.setdefault(row["arch"], []).append((row, zh))
    batch = Batch(root, "titles")
    for arch, items in by_arch.items():
        lines = arch.read_text(encoding="utf-8").splitlines(keepends=True)
        for row, zh in items:
            body = lines[row["idx"]].rstrip("\r\n")
            delta = len(zh) - (row["end"] - row["start"])
            new_body = body[:row["start"]] + zh + body[row["end"]:]
            if row["needs_orig"]:
                pos = row["orig_insert"] + delta
                new_body = new_body[:pos] + f" <!--orig:{row['disp']}-->" + new_body[pos:]
            lines[row["idx"]] = new_body + row["eol"]
            stats["changes"].append([row["vendor"], row["disp"], zh])
        if not dry_run:
            # newline="\n"：仓库 .gitattributes 要求 eol=lf，Windows 上默认写出 CRLF
            # 会让整个归档文件在工作区变成「未改内容、行尾不同」的状态。
            batch.put(arch, "".join(lines))
    stats["rewritten"] = len(accepted)

    if accepted and not dry_run:
        ledger = root / "docs/feeds/bodies.json"
        bodies = fulltext.load_bodies(ledger)
        touched = 0
        for row, zh in accepted:
            entry = bodies.get(fulltext.bodies_key(row["vendor"], row["ident"]))
            if entry and (entry.get("title") or "") == row["disp"]:
                entry["title"] = zh
                touched += 1
        if touched:
            fulltext.save_bodies(ledger, bodies, batch=batch)
        batch.commit()
        stats["ledger"] = touched
    return stats


def verify_index_matches_archives(root: Path) -> list:
    """G1/G2：`docs/feeds/articles.json` 的 title / date 必须等于归档行的显示标题与日期。

    索引与 feed 都是归档的**视图**。视图滞后不会让任何 schema 校验变红——实测 34 条
    已在归档里冻成中文的标题，页面上仍显示英文，当天门禁 512 全绿——所以要用
    「源 → 视图」逐条对账来钉。

    只比对**归档有、索引也有**的行：收录口径（合并流截窗、canonical-only 厂商、
    同标题折叠）归 G3 单独管。在这里再实现一遍口径，等于两条闸互相掩盖。

    标题的单一来源是 `Article.display_title`：`write_news_archives` 算出归档可见
    标题后回填，`rebuild_intel_from_disk` 直接取归档可见标题；索引/RSS/README
    都从这里取，不再各自调用机翻。否则同一篇会被两次翻译的成败/时序拆成
    两个不同标题，这条闸只能红。
    返回违规描述列表（空=合规）。
    """
    idx_path = root / "docs" / "feeds" / "articles.json"
    if not idx_path.exists():
        return []
    try:
        data = json.loads(idx_path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        return [f"articles.json 读不回：{type(exc).__name__}: {exc}"]
    fields = data.get("fields", [])
    if "url" not in fields or "title" not in fields:
        return ["articles.json 缺 url/title 列"]
    i_url, i_title = fields.index("url"), fields.index("title")
    i_date = fields.index("date") if "date" in fields else None
    index = {}
    for row in data.get("articles", []):
        if len(row) > i_url:
            index[_article_key(row[i_url])] = row
    errs = []
    for arch in sorted((root / "llm-news").glob("*.md")):
        for art in parse_archived_articles(arch):
            row = index.get(_article_key(art.url))
            if row is None:
                continue                      # 没进索引由 G3 判，这里不重复实现口径
            want = art.zh_title or art.title
            if row[i_title] != want:
                errs.append(f"{arch.stem}: 索引标题 {row[i_title]!r} != "
                            f"归档 {want!r}（{art.url}）")
            if i_date is not None and art.date and row[i_date] != art.date:
                errs.append(f"{arch.stem}: 索引 date {row[i_date]!r} != "
                            f"归档 {art.date!r}（{art.url}）")
    return errs


def verify_feed_bodies(root: Path) -> list:
    """G4：中文源的已译条目必须带非空 content:encoded，摘要也写在该字段。"""
    import fulltext as _ft
    feeds_dir = root / "docs" / "feeds"
    ledger = feeds_dir / "bodies.json"
    if not ledger.exists():
        return []
    bodies = _ft.load_bodies(ledger)
    translated = {_article_key(key.partition("\t")[2]) for key, entry in bodies.items()
                  if entry.get("zh_status") == "translated" and entry.get("zh_path")}
    content_tag = "{http://purl.org/rss/1.0/modules/content/}encoded"
    errs = []
    for xml in sorted([*feeds_dir.glob("llm-news-*.xml"), *(feeds_dir / "selected").glob("llm-news-*.xml")]):
        if xml.name.endswith(".en.xml"):
            continue
        try:
            channel = ET.parse(xml)
        except (ET.ParseError, OSError) as exc:
            errs.append(f"{xml.name}: RSS 无法读取：{exc}")
            continue
        for item in channel.findall("./channel/item"):
            # guid 是正文的身份 URL，link 可能使用实际可跳转的另一个锚点。
            identity = item.findtext("guid") or item.findtext("link") or ""
            if _article_key(identity) in translated and not (item.findtext(content_tag) or "").strip():
                errs.append(f"{xml.name}: 台账已有中文正文，item 却缺 "
                            f"<content:encoded>（{identity}）")
    return errs


# ---------------------------------------------------------------------------
# 归档日期回填（维护模式 --backfill-dates，不参与日常巡检）
# ---------------------------------------------------------------------------

#: 单次回填最多访问的文章页数（礼貌抓取：0.5s 间隔；只补缺日期的历史条目）
DATE_BACKFETCH_LIMIT = 150

#: 归档条目行 = 序号 + 链接 + 可选日期括号 + 行尾可选的 HTML 注释。
#: 行尾注释（`<!--orig:-->` / `<!--url:-->` 等）是标题冻结与展示链接回填的元数据，
#: 不能因为多了它就把整行判成「非条目」：实测 136 条无日期归档里 120 条带 orig 注释，
#: 旧判据结尾写死 `\s*$`，`--backfill-dates` 因此只够得着 16 条。
_ARCHIVE_DATE_LINE_RE = re.compile(
    r"^(?P<head>\d+\.\s+\[.+\]\(https?://[^)]+\))"
    r"(?P<date>（[^）]*）)?"
    r"(?P<tail>\s*(?:<!--.*?-->\s*)*)$")


def resolve_article_date(html: str, url: str) -> str:
    """Use the same article-identity-aware date resolver for manual backfill."""
    import fulltext
    if not html or not url or fulltext.anchor_fragment(url):
        return ""
    day = fulltext.extract_article_markdown(html, url).get("date", "")
    return _drop_future_date(day) if day >= "2000-01-01" else ""


def reconcile_unpublished_article_dates(root: Path, bodies: dict, dates: dict[str, str],
                                       *, published_archive=None) -> int:
    """Synchronize a verified body publication date before first publishing it.

    The committed archive is the historical boundary, not the body ledger:
    an old article may have its first body capture today. Only current direct
    article identities absent from HEAD can be updated automatically. Fulltext
    supplies dates from successful same-identity captures; no extra fetches.
    """
    import fulltext

    def read_published(path):
        rel = path.relative_to(root).as_posix()
        # Missing files in a valid HEAD mean a genuinely new vendor. Any git
        # access failure is not evidence that the article is unpublished.
        listing = _qc_git(root, "ls-tree", "HEAD", "--", rel)
        return _qc_git(root, "show", f"HEAD:{rel}") if listing.strip() else ""

    published_archive = published_archive or read_published
    by_vendor = {}
    for key, day in dates.items():
        entry = bodies.get(key)
        vendor, sep, url = key.partition("\t")
        if (not sep or not re.fullmatch(r"[\w.-]+", vendor) or fulltext.anchor_fragment(url)
                or not entry or day == entry.get("date", "") or not _drop_future_date(day)
                or day < "2000-01-01"):
            continue
        rel = entry.get("en_path") if entry.get("en_status") == "ok" else (
            entry.get("zh_path") if entry.get("translator") == "native" else "")
        if not rel:
            continue
        # The callback is the verified direct-page evidence; stored metadata
        # still uses the archive date until the transaction below commits.
        documents = []
        for body_rel in dict.fromkeys(filter(None, (entry.get("en_path"), entry.get("zh_path")))):
            try:
                fm, body = fulltext.read_body_doc(root / body_rel)
            except (OSError, ValueError):
                break
            if (fm.get("date") != (entry.get("date") or "") or not fm.get("url")
                    or fulltext.bodies_key(vendor, fm["url"]) != key):
                break
            documents.append((root / body_rel, fm, body))
        else:
            if documents:
                by_vendor.setdefault(vendor, {})[key] = (day, documents)
    batch = Batch(root, "article-dates")
    updated = {}
    for vendor, candidates in by_vendor.items():
        path = root / "llm-news" / f"{vendor}.md"
        if not path.is_file():
            continue
        try:
            history = {fulltext.bodies_key(vendor, a.url)
                       for a in _parse_archive_text(published_archive(path))}
        except (OSError, subprocess.SubprocessError, ValueError):
            continue
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        rows = []
        keys = {}
        for i, line in enumerate(lines):
            m = _ARCHIVE_ARTICLE_RE.match(line.rstrip("\r\n"))
            if not m:
                continue
            ident = html_mod.unescape((m.group(5) or "").strip()) or m.group(2)
            key = fulltext.bodies_key(vendor, ident)
            keys[key] = keys.get(key, 0) + 1
            rows.append((i, key, m))
        revised = []
        dirty = False
        for i, key, m in rows:
            line = lines[i]
            day = m.group(3) or ""
            if (key in candidates and key not in history and keys[key] == 1
                    and day == (bodies[key].get("date") or "")):
                new_day, documents = candidates[key]
                token = fulltext._pending_bodies.set(batch)
                try:
                    for body_path, fm, body in documents:
                        fulltext.write_body_doc(body_path, dict(fm, date=new_day), body)
                finally:
                    fulltext._pending_bodies.reset(token)
                if m.group(3):
                    line = line[:m.start(3)] + new_day + line[m.end(3):]
                else:
                    pos = m.end(2) + 1
                    line = line[:pos] + f"（{new_day}）" + line[pos:]
                updated[key] = new_day
                day = new_day
                dirty = True
            revised.append((day, line))
        if not dirty:
            continue
        # Match the existing stable date ordering and preserve titles, links,
        # comments, non-article lines and all other vendors.
        revised.sort(key=lambda row: row[0], reverse=True)
        for number, ((i, _, _), (_, line)) in enumerate(zip(rows, revised), 1):
            lines[i] = re.sub(r"^\d+(?=\.)", str(number), line, count=1)
        batch.put(path, "".join(lines))
    if updated:
        revised_bodies = {k: dict(v, date=updated[k]) if k in updated else v for k, v in bodies.items()}
        fulltext.save_bodies(root / "docs/feeds/bodies.json", revised_bodies, batch=batch)
        batch.commit()
        bodies.update({k: revised_bodies[k] for k in updated})
    return len(updated)


def backfill_archive_dates(news_dir: Path, fetch,
                           limit: int = DATE_BACKFETCH_LIMIT,
                           delay: float = 0.5) -> tuple[int, int]:
    """给归档里无日期的条目回填发布日期（visit 文章页取 meta）。

    fetch: url -> HTML 文本（注入以便测试；网络错误抛异常按「解不出」处理）。
    返回 (访问数, 回填数)。条目按原顺序处理，回填后重写日期括号；行尾的
    `<!--orig:-->` 等注释原样保留（见 _ARCHIVE_DATE_LINE_RE）。
    """
    import time as _time
    visited = fixed = 0
    for arch in sorted(news_dir.glob("*.md")):
        try:
            text = arch.read_text(encoding="utf-8")
        except OSError:
            continue
        lines = text.splitlines(keepends=True)
        dirty = False
        for i, line in enumerate(lines):
            m = _ARCHIVE_DATE_LINE_RE.match(line)
            if not m or m.group("date"):
                continue  # 非条目行 / 已有日期后缀
            if visited >= limit:
                break
            head = m.group("head")
            url = re.search(r"\]\((https?://[^)]+)\)", head).group(1)
            try:
                html = fetch(url)
            except Exception:
                html = ""
            visited += 1
            day = resolve_article_date(html or "", url)
            if not day:
                continue
            # 只重建「链接 + 日期」不够：整行重写会把 <!--orig:--> 一起抹掉，注释丢了
            # 标题冻结就退化成「还没汉化」，下一轮机翻会把中文标题改坏。注释原样拼回。
            tail = (m.group("tail") or "").strip()
            suffix = (" " + tail) if tail else ""
            eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
            lines[i] = head + f"（{day}）" + suffix + eol
            fixed += 1
            dirty = True
            _time.sleep(delay)
        if dirty:
            # 只写日期括号，不在此处重排 —— 顺序规范由 --rebuild-only / 下次巡检的
            # write_news_archives 统一完成（日期倒序 + 重编号），避免两处排序逻辑漂移。
            _atomic_write_text(arch, "".join(lines))
    return visited, fixed


# ---------------------------------------------------------------------------
# 归档展示链接回填（维护模式 --backfill-links，不参与日常巡检）
# ---------------------------------------------------------------------------

#: 单次回填最多访问的**分节页**数。一个厂商的归档只碰它自己的那几个页面，
#: 不是每条一次请求（Gemini 45 条归档 = 1 个页面）。
LINK_BACKFETCH_LIMIT = 60

#: 「`<分节 id>-<序号>`」这种合成 fragment。序号是索引侧编的（见 extract 的结构 5），
#: 分节 id 本身却是从 `<h2 id=…>` 实读的 —— 于是**去掉末段序号就可能是页面上真有的锚点**。
_SYNTH_FRAG_RE = re.compile(r"^(?P<sec>.+)-(?P<ord>\d+)$")
_HTML_ID_RE = re.compile(r'\bid=["\']([^"\']+)["\']')


def backfill_archive_links(news_dir: Path, fetch,
                           limit: int = LINK_BACKFETCH_LIMIT,
                           delay: float = 0.5,
                           vendors: set | None = None) -> tuple[int, int]:
    """把归档里**点不动**的合成锚点换成页面上真有的分节链接（身份不变）。

    起因：单页变更日志里 `<li>` 没有自己的锚点，索引侧用「分节 id + 序号」合成
    `#10-06-2026-1` 当 URL。那条 fragment 在页面上**不存在**，读者点开停在页顶。
    结构 5 现在会把真实的分节 id 另存进 `Article.link`，但**巡检不再重新发现的历史条目**
    （归档只增不减）仍旧是老格式，只能靠这里回填一次。

    做法：每个分节页只抓一次，收集它真实的 id 集合；归档行若满足
    「fragment = `<真实 id>-<序号>` 且尚未带 `<!--url:-->`」，就把可见链接换成
    `#<真实 id>`、把原 URL 挪进 `<!--url:…-->`。**认不出真实 id 就原样不动** ——
    B 类源站（腾讯混元 `t-…`、streamlake、siliconflow、poolside）压根没给锚点，
    连去掉序号的前缀都不存在，改了也是假的，不如留着。

    `fetch: url -> HTML`（注入以便测试）。返回 (访问页数, 修复行数)。
    """
    import time as _time
    visited = fixed = 0
    ids_cache: dict[str, set] = {}
    for arch in sorted(news_dir.glob("*.md")):
        if vendors is not None and arch.stem not in vendors:
            continue
        try:
            text = arch.read_text(encoding="utf-8")
        except OSError:
            continue
        lines = text.splitlines(keepends=True)
        dirty = False
        for i, line in enumerate(lines):
            m = _ARCHIVE_ARTICLE_RE.match(line.strip())
            if not m:
                continue
            if (m.group(5) or "").strip():
                continue                      # 已有身份注释：早就修过了
            shown = m.group(2)
            base, _, frag = shown.partition("#")
            if not frag:
                continue                      # 直链：本来就能点
            sm = _SYNTH_FRAG_RE.match(frag)
            if not sm:
                continue                      # 不是「分节 id + 序号」形状
            if visited >= limit:
                break
            if base not in ids_cache:
                if visited >= limit:
                    break
                try:
                    html = fetch(base)
                except Exception:
                    html = ""
                visited += 1
                ids_cache[base] = set(_HTML_ID_RE.findall(html or ""))
                _time.sleep(delay)
            sec = sm.group("sec")
            if sec not in ids_cache.get(base, set()):
                continue                      # 去掉序号也不是真锚点 → 不动
            date_part = f"（{m.group(3)}）" if m.group(3) else ""
            orig_part = f" <!--orig:{m.group(4)}-->" if m.group(4) else ""
            lines[i] = f"{line.split('](')[0]}]({base}#{sec}){date_part}{orig_part}" \
                       f" <!--url:{shown}-->\n"
            fixed += 1
            dirty = True
        if dirty:
            _atomic_write_text(arch, "".join(lines))
    return visited, fixed


#: 原文回填单次最多访问的文章页数（礼貌抓取；只为「可见标题已汉化且归档尚无 orig 注释」的条目访问）
ORIG_BACKFETCH_LIMIT = 400


#: UTF-8 正文被按 latin-1 解出来的典型痕迹（回填通道实测踩过）：
#: 「」→ `ã`、：→ `ï¼`、非 ASCII 文本里出现 Ã/å/æ/è/Â + 控制区字符。
_MOJIBAKE_RE = re.compile(r"[ÂÃ][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|ã[\x80-\xbf]|ï¼")


def response_text(resp) -> str:
    """取响应正文，并补上 charset 兜底。

    有些站（实测 DeepSeek 文章页）发 `Content-Type: text/html` **不带 charset**，
    requests 按 RFC 回落到 ISO-8859-1，UTF-8 正文于是被解成一串拉丁扩展乱码。
    抓取主路径 `_fetch_with_requests` 有这个兜底，独立入口（`--backfill-orig`
    逐篇访问文章页）以前没有，于是把乱码当英文标题写进了归档的 `<!--orig:-->`。
    """
    if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "ascii"):
        resp.encoding = resp.apparent_encoding or resp.encoding
    return resp.text


def resolve_article_original(html: str, url: str) -> str:
    """从文章页取**英文**原标题（`<title>`/og，去掉站点名后缀）。

    仅当解出的是拉丁文字才返回：中文原生页（deepseek /zh-cn、硅基流动…）返回空串 ——
    它本就没有英文原文，硬塞反而把中文当原文。

    乱码单独挡一道（`_MOJIBAKE_RE`）：编码兜底失效时，中文标题会变成「带重音的拉丁串」，
    既能过 `[A-Za-z]{3}`（模型名部分是真拉丁），也不含 CJK，于是一路畅通地污染归档。
    """
    if not html:
        return ""
    try:
        title = parse_html(html, url)[1] or ""
    except Exception:
        return ""
    title = re.split(r"\s[|\-–—_]\s", title)[0].strip()
    if _MOJIBAKE_RE.search(title):
        return ""
    if len(title) >= 6 and re.search(r"[A-Za-z]{3}", title) and not _CJK_CHAR_RE.search(title):
        return title
    return ""


#: 原文回填台账：`{url: 判定}`，与 `.translate_cache.json` 同类——不进 git，
#: 由 Actions cache 续命。没有它，`--backfill-orig` 每轮都会把「这一轮取不到英文原文」
#: 的行重打一遍：实测第二轮访问 400 页只回填 100 条，配额全被失败项吃掉，
#: `sorted(glob)` 里排在后面的厂商永远轮不到。接进每日巡检前必须先有这层记忆。
BACKFILL_LEDGER_NAME = ".backfill_orig_ledger.json"

#: 每记这么多条就落一次盘（中断的一轮也能留住已判过的账）
LEDGER_FLUSH_EVERY = 25

#: 正文抓取的**失败退避**台账：`{url: {fails, next, days}}`，与上面那份同类——
#: 不进 git、CI 走 Actions cache 续命，删掉即恢复「每天重试」。
#: 为什么需要它：`fetch_failed` 是**语义状态**（这篇正文我们没拿到），不是重试开关；
#: 而 `index_page` 是「这不是文章」的**判定**，拿它当「别抓了」会把真文章说成目录页，
#: 连本地 `--allow-browser` 回捞也会一起跳过。实测 31 条 openai 文章页连续 35 天
#: 每天重打一遍（每天约 10 分钟 + 33 个请求），状态一次都没变过。
#: 退避只改「下次什么时候再试」，不改任何判据。
BODY_RETRY_LEDGER_NAME = ".body_retry_ledger.json"

#: **临时故障**的间隔阶梯（天）：没拿到响应 / 429 / 5xx / 超时才走它，
#: 第 1 次隔 1 天、第 2 次 2 天……封顶 30 天。这类失败下一轮就可能自己好了。
BODY_RETRY_LADDER = (1, 2, 4, 7, 14, 30)

#: **确定性失败**（拿到了页面却没有正文：200 的 JS 壳、403 反爬、目录页判定）
#: 一次就够证明了，不再按天重打 —— 第一次失败直接推后 30 天。
#: 仍留一个回头看的窗口，是因为站点会改版 / 解封，正文可能哪天就回来了。
BODY_STRUCTURAL_RETRY_DAYS = 30

#: 404 / 410 是源站的**终局答复**（页面没了），隔久一点再看一眼；
#: 但不当永久判决 —— 站点回滚或换路径时还能自己恢复。
BODY_GONE_RETRY_DAYS = 180

#: 「这一轮没拿到响应 / 被限流 / 服务端故障」——都算临时，下轮值得再试。
#: 与 `_RETRYABLE_STATUSES` 同源：那边管回填台账，这边管正文台账，判据别漂。
_BODY_TRANSIENT_STATUSES = (0, 408, 425, 429)


def _body_failure_is_transient(http_status: int) -> bool:
    return http_status in _BODY_TRANSIENT_STATUSES or http_status >= 500


def _load_body_retry_ledger(path: Path) -> dict:
    """读退避台账；损坏 / 缺失一律当空账（不因此中断抓取）。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_body_retry_ledger(path: Path, data: dict) -> None:
    try:
        _atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True))
    except OSError as exc:
        print(f"[warn] 写入重试台账 {path} 失败：{exc}", file=sys.stderr)


def mark_unreachable(root: Path, bodies: dict, slugs: list[str], *,
                    note: str = "", today: str = "", save=None) -> tuple[list[str], int]:
    """把**已核实**取不到正文的行标成 `unreachable`（正文清空、退出每日重试）。

    为什么单独一个状态而不是复用 `index_page`：后者是「这不是文章」的判定，
    而这些是真文章、只是这条管线取不到（反爬 / 客户端渲染 / 已下线 / 非文章页面）。
    两个判断混在一个值里，读者和后来维护者都分不清。

    同时清掉这些 URL 的退避账：状态本身已经表达「别再抓」，两份记账会互相打脸。
    返回 (未知 slug 列表, 清掉的退避账条数)。
    整批先校验再写盘：未知 slug 原样返回；已有正文或已登记译文时抛 ValueError。
    """
    import fulltext
    today = today or datetime.now().strftime("%Y-%m-%d")
    by_slug = {e.get("slug"): k for k, e in bodies.items()}
    unknown = [s for s in slugs if s not in by_slug]
    if unknown:
        return unknown, 0
    # 保护已落盘语料，也保护台账已声明可读但文件暂缺的条目。
    # 必须在任何写入之前检查整批，否则后一个拒绝会留下前一个的半成品。
    for slug in slugs:
        e = bodies[by_slug[slug]]
        vendor = by_slug[slug].split("\t", 1)[0]
        paths = {e.get("en_path"), e.get("zh_path"),
                 f"docs/articles/{vendor}/{slug}.en.md",
                 f"docs/articles/{vendor}/{slug}.md"} - {None, ""}
        has_body = any((root / rel).exists()
                       and fulltext.read_body_doc(root / rel)[1].strip()
                       for rel in paths)
        if e.get("en_status") == "ok" or e.get("zh_status") == "translated" or has_body:
            raise ValueError(f"{slug} 已有正文或已登记译文，拒绝标为 unreachable")
    for slug in slugs:
        if slug not in by_slug:
            continue
        key = by_slug[slug]
        e = bodies[key]
        vendor = key.split("\t", 1)[0]
        rel = e.get("en_path") or f"docs/articles/{vendor}/{slug}.en.md"
        enp = root / rel
        fm = {}
        if enp.exists():
            fm, _body = fulltext.read_body_doc(enp)
        fm.update({"vendor": fm.get("vendor") or vendor,
                   "url": fm.get("url") or key.split("\t", 1)[1],
                   "lang": "en", "captured": today,
                   "extractor": fm.get("extractor") or "readability-v1",
                   "status": "unreachable",
                   "body_sha": fulltext.body_sha_of("")})
        if note:
            fm["note"] = note
        fulltext.write_body_doc(enp, fm, "")
        e.update({"en_path": rel, "en_status": "unreachable", "src_lang": "",
                  "captured": today, "body_sha": fm["body_sha"]})
    if save is not None:
        save(bodies)
    retry_path = root / BODY_RETRY_LEDGER_NAME
    state = _load_body_retry_ledger(retry_path)
    dropped = 0
    for slug in slugs:
        if slug not in by_slug:
            continue
        url = by_slug[slug].split("\t", 1)[1]
        if state.pop(url, None) is not None:
            dropped += 1
    if dropped:
        _save_body_retry_ledger(retry_path, state)
    return unknown, dropped


def body_retry_due(entry: dict | None, today: str) -> bool:
    """今天该不该再试这一条：没记录、或 `next` 已到 / 已过，都该试。"""
    nxt = (entry or {}).get("next") or ""
    return not nxt or today >= nxt


def body_retry_after_fail(entry: dict | None, today: str,
                          http_status: int = 0) -> dict:
    """失败一次后的账：`fails` 累加，`next` 按**失败性质**推后。

    分三档，别混：
      * 404/410 —— 页面没了，180 天后再看一眼；
      * 临时故障（没响应 / 429 / 5xx）—— 走 1/2/4/7/14/30 的短阶梯；
      * 确定性失败（拿到 200 却没正文、403 反爬）—— 一次就够证明，直接 30 天。
    三档都是「下次什么时候再试」，不是判决：台账删掉即恢复每天重试。
    """
    fails = int((entry or {}).get("fails", 0)) + 1
    if http_status in (404, 410):
        days = BODY_GONE_RETRY_DAYS
    elif _body_failure_is_transient(http_status):
        days = BODY_RETRY_LADDER[min(fails - 1, len(BODY_RETRY_LADDER) - 1)]
    else:
        days = BODY_STRUCTURAL_RETRY_DAYS
    try:
        base = datetime.strptime(today, "%Y-%m-%d")
    except ValueError:
        base = datetime.now()
    nxt = (base + timedelta(days=days)).strftime("%Y-%m-%d")
    return {"fails": fails, "next": nxt, "days": days}


#: 这些状态是「慢一点再来」而不是「这页不给东西」：与 `_fetch_with_requests` 的
#: 可重试集合保持一致，否则回填会把限流当成永久失败烧进台账。
#: 实测踩过：两轮并发打 huggingface 触发 429，335 条链接被记成 `http-429` 永久跳过。
_RETRYABLE_STATUSES = (408, 425, 429)


def _failure_tag(exc: Exception) -> str:
    """异常 → 台账判定。只有稳定答复才记账，网络抖动 / 限流留着下轮再试。"""
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        code = exc.response.status_code
        if code in _RETRYABLE_STATUSES or code >= 500:
            return ""
        # 其余 4xx 是站方的明确答复（拒绝 / 不存在 / 已删除），重试没有意义
        return f"http-{code}" if 400 <= code < 500 else ""
    return ""


def _load_backfill_ledger(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_backfill_ledger(path: Path, data: dict[str, str]) -> None:
    _atomic_write_text(path, json.dumps(data, ensure_ascii=False, sort_keys=True, indent=1),
                       newline=None)


def backfill_archive_originals(news_dir: Path, fetch,
                               limit: int = ORIG_BACKFETCH_LIMIT,
                               delay: float = 0.0,
                               ledger_path: Path | None = None,
                               vendors: set[str] | None = None,
                               ) -> tuple[int, int, int]:
    """给归档里**可见标题已冻结成中文、但还没存英文原文**的条目回填 `<!--orig:…-->` 注释。

    动因：产出层的 `original_title` 长期只靠「上一版 articles.json」这种会丢的快照，
    历史上被抹掉的英文原文无从恢复。本命令逐篇访问文章页取英文标题，解得出拉丁文字
    才写进注释（中文原生页返回空、跳过），之后 `--rebuild-only` 就能从归档稳定恢复。
    只补注释，不改可见标题 / 顺序 / 日期。

    两类行**不发请求**：
      * URL 带 fragment 的锚点行（`/blog#d-…`）—— 它没有独立文章页，访问它等于访问列表页，
        取回的是列表页标题，写进去就是假原文；
      * 台账里已记过的 URL —— 取不到就是取不到，重打一遍只烧配额（见上）。

    fetch: url -> HTML 文本（注入以便测试）。抛异常时：稳定答复的 4xx 记入台账不再重试，
    限流（408/425/429）、5xx、超时与连接失败视为临时故障、不记账，下一轮再试。
    vendors: 只处理这些归档文件（`--only` 传进来的批次范围），None = 全部。
    台账是**缓存不是判决**：站点日后改版给出英文标题了，删掉这个文件即可重新尝试
    （CI 侧就是 actions/cache，缓存被逐出自然重来）。
    返回 (访问数, 回填数, 新记台账数)。
    """
    import time as _time
    ledger = _load_backfill_ledger(ledger_path) if ledger_path else {}
    visited = fixed = recorded = flushed = 0
    for arch in sorted(news_dir.glob("*.md")):
        # --only 分批用：字母序卡在前面的厂商（openai 整批 403）会吃光单次配额，
        # 让排它后面的厂商永远轮不到，所以维护通道也要能按厂商圈定范围。
        if vendors is not None and arch.stem not in vendors:
            continue
        try:
            text = arch.read_text(encoding="utf-8")
        except OSError:
            continue
        lines = text.splitlines(keepends=True)
        dirty = False
        # 先收集候选（哪些行值得访问），再解析，最后「同一次里同一份原文落在两条不同
        # URL 上」的一律不写。锚点行从不会被访问，所以共用只可能发生在**不同文章**之间
        # ——SPA 外壳页交回的就是站点名（实测小米 MiMo 15 条同一个 `Xiaomi MiMo Home`）。
        # 必须两遍式：一遍式里第一条仍会把外壳标题写进去，只有攒齐全轮才看得出它在复用。
        cands: list[tuple[int, str, str]] = []
        for i, line in enumerate(lines):
            m = re.match(
                r"^(\d+\.\s+\[(.+?)\]\((https?://[^)]+)\)(?:（[^）]*）)?)(\s*<!--.*)?\s*$",
                line)
            if not m or m.group(4):
                continue  # 非条目行 / 已带注释
            disp, url = m.group(2), m.group(3)
            if not _CJK_CHAR_RE.search(disp):
                continue  # 可见标题本就是英文（原文==标题），无需回填
            if "#" in url:
                continue  # 锚点行没有独立文章页
            if url in ledger:
                continue  # 台账判过：这一页给不出英文原文
            if visited + len(cands) >= limit:
                break
            cands.append((i, url, disp))
        resolved: list[tuple[int, str, str, str]] = []   # (行号, url, 可见标题, 原文)
        for i, url, disp in cands:
            orig = ""
            try:
                html = fetch(url)
            except Exception as exc:  # noqa: BLE001
                tag = _failure_tag(exc)
                if tag and ledger_path is not None:
                    ledger[url] = tag
                    recorded += 1
            else:
                orig = resolve_article_original(html or "", url)
                if not orig and ledger_path is not None:
                    ledger[url] = "none"
                    recorded += 1
            visited += 1
            if orig:
                resolved.append((i, url, disp, orig))
            if ledger_path is not None and recorded - flushed >= LEDGER_FLUSH_EVERY:
                # 增量落盘：一次回填要跑几百个请求，中途被 Ctrl-C / CI 取消时，
                # 已经判过的账必须留住（实测整轮白打一次）。
                _save_backfill_ledger(ledger_path, ledger)
                flushed = recorded
            if delay:
                _time.sleep(delay)
        used = Counter(o for _i, _u, _d, o in resolved)
        for i, url, disp, orig in resolved:
            if used[orig] > 1:
                # 同一份原文对上了两条不同文章 → 拿到的不是各自标题，是外壳/列表页标题
                if ledger_path is not None:
                    ledger[url] = "shell"
                    recorded += 1
                continue
            if "-->" in orig or (re.sub(r"\s+", " ", orig).casefold()
                                 == re.sub(r"\s+", " ", disp).casefold()):
                continue
            nl = "\n" if lines[i].endswith("\n") else ""
            lines[i] = re.sub(r"\s+$", "", lines[i][:len(lines[i]) - len(nl)]) \
                + f" <!--orig:{orig}-->" + nl
            fixed += 1
            dirty = True
        if dirty:
            _atomic_write_text(arch, "".join(lines))
    if ledger_path and recorded:
        _save_backfill_ledger(ledger_path, ledger)
    return visited, fixed, recorded


def _parse_news_md_page_states(news_md_text: str) -> dict[str, list[dict]]:
    """为尚无 news_pages 快照的旧数据，从上次的动态总表恢复页面状态。"""
    blocks: dict[str, list[dict]] = {}
    rows: list[dict] | None = None
    pending: dict | None = None
    for line in news_md_text.splitlines():
        m = re.match(r"^### .+ \((\w+)\)\s*$", line)
        if m:
            rows = blocks.setdefault(m.group(1), [])
            pending = None
            continue
        if rows is None:
            continue
        m = re.match(r"^- 📡 \[([^\]]*)\]\((\S+)\)：`(\S+)`", line)
        if m:
            rows.append({"url": m.group(2), "final_url": m.group(3),
                         "label": m.group(1), "feeds": [], "ok": True,
                         "sparse": False})
            pending = None
            continue
        m = re.match(r"^- 页面：\[([^\]]*)\]\((\S+)\)", line)
        if m:
            pending = {"url": m.group(2), "final_url": "",
                       "label": m.group(1), "feeds": [], "ok": True,
                       "sparse": False}
            rows.append(pending)
            continue
        m = re.match(r"^\s+- 📡 RSS/Atom：(\S+)\s*$", line)
        if m and pending is not None:
            pending["feeds"].append(m.group(1))
            continue
        if re.match(r"^\s+- ⚠️ 页面可见文本过少", line) and pending is not None:
            pending["sparse"] = True
            continue
        m = re.match(r"^\s+- ❌ 抓取失败(?::|：)?(.*?)\s*$", line)
        if m and pending is not None:
            pending["ok"] = False
            pending["error"] = m.group(1).removesuffix("（可直接访问页面查看）")
    return blocks


def rebuild_intel_from_disk(vendors: list[dict], grouped: dict[str, list[dict]],
                            page_states: dict[str, list[dict]],
                            news_dir: Path,
                            orig_by_key: dict[tuple[str, str], str] | None = None,
                            ) -> list["VendorIntel"]:
    """不触网，从配置、动态页快照与归档重建 `intel_list`。

    旧归档可用 orig_by_key 回填缺失原文；新归档直接读行尾 orig 注释。
    """
    orig_by_key = orig_by_key or {}
    intel_list: list[VendorIntel] = []
    for vendor in vendors:
        vid = vendor.get("id", "unknown")
        news_urls = grouped.get(vid, [])
        states = page_states.get(vid, [])
        arch_path = news_dir / f"{vid}.md"
        arts = parse_archived_articles(arch_path)
        if not states and not arts:
            continue
        intel = VendorIntel(vendor_id=vid, brand=vendor.get("brand", vid),
                            homepage=vendor.get("homepage", ""),
                            products=vendor.get("products") or [])
        # 页清单以 yaml 为权威、落盘状态只做富化：
        # ① 换源（如 groq `changelog` → `changelog.md`）时产物还记着旧 URL，按去 `.md`
        #    后缀归一匹配上，检测到的原生 feed 不丢；
        # ② 已登记厂商 yaml 新增的源（产物里从没有过）按声明建页，
        #    不必等下一次实抓把 feeds.md 补上（feed 发现留待实抓富化）。
        #    全新的厂商（既无 states 又无归档）上面已 continue 跳过，走不到这里。
        def _n(u: str) -> str:
            return u[:-3] if u.endswith(".md") else u
        state_by_url = {_n(st["url"]): st for st in states}
        for s in news_urls:
            u = s.get("url") or ""
            if (s.get("type") or "") not in NEWS_TYPES or not u:
                continue
            # 数据接口源在产物里印的是 yaml `page` 那个人类可读地址（见
            # PageResult.display_url），所以状态要按两个 URL 都找一次：
            # 只按 `url` 找会匹配不上，把「上一轮接口抓取失败」的 ❌ 标记丢掉，
            # 重建出来的产物于是宣称这个源是健康的。
            st = state_by_url.get(_n(u)) or state_by_url.get(_n(s.get("page") or ""))
            page = PageResult(
                url=u, stype=s.get("type") or "",
                display_url=s.get("page") or "",
                ok=bool(st["ok"]) if st else True,
                final_url=st["final_url"] if st else "",
                feeds=list(st["feeds"]) if st else [],
                error=st.get("error", "") if st else "",
                sparse=bool(st["sparse"]) if st else False)
            intel.news_pages.append(page)
        intel.all_news_articles = arts
        for a in arts:
            # **已经是冻结译文的行不许覆盖**。`parse_archived_articles` 对带
            # `<!--orig:-->` 的新式行给出 `title=原文 / zh_title=显示译文`；此时
            # `_CJK_CHAR_RE.search(a.title)` 常为真（日文标题里也有汉字），下面那行会把
            # 好不容易冻住的译文用 `a.title`（原文）盖掉 —— 归档仍是译文、索引变成原文，
            # G1/G2 当场对不上（实测 huggingface `Nemotron-Personas-Japan`：归档
            # `…主权人工智能的综合数据集`，索引 `…ソブリン AI のための合成データセット`，
            # CI 直接红）。自愈只该发生在**旧式行**（title 与 zh_title 同为冻结中文）上。
            if a.zh_title and a.zh_title != a.title:
                continue                      # 新式行：已有译文，原样带过
            if _CJK_CHAR_RE.search(a.title):
                orig = orig_by_key.get((vid, a.url))
                # 同沿用分支：冻结的坏译文借英文原文自愈（没有原文可对时不动）
                a.zh_title = (orig and _restore_brand_names(a.title, orig)) or a.title
                if orig and orig != a.title:
                    a.title = orig
        # 重建路径不重译：索引/RSS 的显示标题直接取归档行的可见标题，
        # 保证与源文件逐字一致（这正是 --render-only 的职责）。
        for a in arts:
            a.display_title = a.zh_title or a.title
        intel.news_articles = arts[:5]
        intel_list.append(intel)
    return intel_list


def load_original_titles(articles_json_path: Path) -> dict[tuple[str, str], str]:
    """为旧归档读取历史索引中的 {(vendor_id, url): 原文标题}。"""
    out: dict[tuple[str, str], str] = {}
    try:
        data = json.loads(articles_json_path.read_text(encoding="utf-8"))
    except Exception:
        return out
    fields = data.get("fields") or []
    if "original_title" not in fields or "url" not in fields or "vendor" not in fields:
        return out
    ti, ui, vi, oi = (fields.index(k) for k in ("title", "url", "vendor", "original_title"))
    for row in data.get("articles") or []:
        if len(row) <= oi:
            continue
        # 只认**真正的原文列**。旧版在这里拿标题兜底，把冻结的中文显示标题也
        # 当成原文回填进 Article.title，全量索引再把它们写成伪 original_title
        # ——中文「原文」既不是原文，还每轮重建自我复制。缺原文就是空串。
        # 快照可能是**解码之前**写下的（`&amp;` / `&nbsp;` 原样进过 JSON），
        # 所以先还原再比对：还原后与显示标题相等，就说明它只是同一条标题的实体形态，
        # 不该再当原文回填一次（否则注释与 JSON 里的实体每轮自我复制）。
        orig = html_mod.unescape((row[oi] or "")).strip()
        if orig and orig != (row[ti] or "").strip():
            out[(row[vi], row[ui])] = orig
    return out


def _xai_news_path(url: str, host: str) -> str:
    """Recognise only a canonical HTTPS article on the verified migration domains."""
    parsed = urlparse(url)
    if (parsed.scheme != "https" or parsed.netloc != host
            or parsed.query or parsed.fragment):
        return ""
    path = parsed.path.rstrip("/")
    return path if re.fullmatch(r"/news/[a-z0-9]+(?:[.-][a-z0-9]+)*", path) else ""


def _reconcile_xai_news_ids(fresh: list[Article], existing: list[Article]) -> None:
    """Keep x.ai archive IDs stable across the SpaceXSI and Grok news split.

    The path-preserving official redirects to both domains were verified on 2026-12-24.
    This is a vendor-specific identity rule, not a global URL rewrite. A different
    path/date or a missing date is not evidence of identity. New articles retain
    their new domain. Never replace a frozen title with a list card's label.
    """
    prior: dict[tuple[str, str], list[Article]] = {}
    for old in existing:
        path = _xai_news_path(old.url, "x.ai")
        if path and old.date:
            prior.setdefault((path, old.date), []).append(old)
    candidates: dict[tuple[str, str], set[str]] = {}
    for article in fresh:
        host = urlparse(article.url).hostname
        path = _xai_news_path(article.url, host) if host in {"spacexsi.com", "grok.com"} else ""
        if path and article.date:
            candidates.setdefault((path, article.date), set()).add(article.url)
    for article in fresh:
        host = urlparse(article.url).hostname
        path = _xai_news_path(article.url, host) if host in {"spacexsi.com", "grok.com"} else ""
        signature = (path, article.date)
        matches = prior.get(signature, []) if path and article.date else []
        if len(matches) != 1:
            continue
        old = matches[0]
        # Once the archive records a verified actual link, keep that route.
        # Two simultaneous destinations without that evidence cannot be guessed.
        if old.link and old.link != old.url:
            if _article_key(old.link) != _article_key(article.url):
                continue
        elif len(candidates.get(signature, set())) != 1:
            continue
        article.link = article.url
        article.url = old.url
        article.title = old.title
        article.zh_title = old.zh_title or old.title
        article.display_title = old.display_title or article.zh_title


def _reconcile_bigmodel_update_ids(fresh: list[Article], existing: list[Article]) -> None:
    """Separate a Mintlify update's archive identity from its mutable date anchor.

    Inserting a new notice on a date changes the suffixes of later notices.
    Reuse a uniquely matching historical title/date; a new notice that would
    steal an occupied identity receives a deterministic synthetic identity.
    """
    import fulltext
    base = "https://docs.bigmodel.cn/cn/update/new-releases"
    def on_page(a):
        return a.url.split("#", 1)[0].rstrip("/") == base and "#" in a.url
    def signature(a):
        return (a.date, " ".join((a.zh_title or a.title).split()))
    prior = {}
    occupied = set()
    for art in existing:
        if on_page(art):
            occupied.add(_article_key(art.url))
            prior.setdefault(signature(art), []).append(art)
    for art in fresh:
        if not on_page(art) or not art.date or not art.title:
            continue
        actual = art.link or art.url
        matches = prior.get(signature(art), [])
        if len(matches) == 1:
            art.url = matches[0].url
        elif _article_key(art.url) in occupied:
            art.url = base + "#" + art.date + "-item-" + fulltext.url_hash(
                base + "#" + art.date + ":" + art.title)
        art.link = actual


def write_news_archives(out_dir: Path, intel_list: list[VendorIntel],
                       clean_removed: bool = True, title_polish=None) -> tuple[int, int, int]:
    """把每个厂商的全量文章写到 llm-news/<vendor_id>.md 子文档。

    返回 (归档文件数, 文章总数, 实际改写文件数)。自动将新抓取的文章与既有归档增量
    合并（只增不减：`clean_removed` 下已下线厂商会整文件删除、`_drops_news_article`
    命中的历史条目会被剔除，这两类例外）；标题汉化走 translate_to_zh（磁盘缓存 + 并发）。
    title_polish 非空时，对**新收录**（归档里没这个 URL）且仍是英文的标题调用一次润色（brand, titles)
    -> {英文: 中文}，结果写进 zh_title 随归档冻结（见 --ai-titles）。
    屏蔽「抓取于」日期后与旧文件比对，无内容变化则不重写（避免无变化日产生 diff）。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")
    files = 0
    files_changed = 0
    total_articles = 0
    # A previously archived date that agrees with the body ledger must not
    # silently drift when a listing exposes a modified/recommended-card date.
    import fulltext
    body_dates = fulltext.load_bodies(out_dir.parent / "docs/feeds/bodies.json")
    for intel in intel_list:
        arch_path = out_dir / f"{intel.vendor_id}.md"
        # 1) 增量合并既有归档：新抓取排前，历史已有且本次未抓到的条目追加在后
        #    （只增不减：`_drops_news_article` 命中的除外）
        previous_text = _read_archive_text(arch_path)
        existing = _parse_archive_text(previous_text)
        # 新抓的这一批里也可能带合成锚点（栏目卡片），归档同样不收：只挡历史行的话，
        # 每轮巡检都会把同一批栏目名再灌回来（meta 的 8 条就是这么反复长出来的）。
        merged_arts: list[Article] = [
            a for a in intel.all_news_articles
            if not _drops_news_article(intel.vendor_id, a.url, title=a.title, in_archive=True)]
        # Verified aliases share the same publisher content/date. Keep the
        # established archive identity and RSS GUID, even if a new title is
        # used at the alternate URL. Do not infer aliases for unrelated URLs.
        aliases = {
            "xiaomi_mimo": {
                "https://mimo.mi.com/docs/zh-CN/news/previous-news/news20260112":
                    "https://mimo.mi.com/docs/zh-CN/updates/model#2026-01-12-mimo-v2-flash-更新",
                "https://mimo.mi.com/docs/zh-CN/news/previous-news/news20260212":
                    "https://mimo.mi.com/docs/zh-CN/updates/model#2026-02-04-mimo-v2-flash-更新",
            },
            "anthropic": {
                "https://claude.com/resources/articles/claude-marketplace":
                    "https://claude.com/blog/claude-marketplace",
            },
            "aws_bedrock": {
                # 2026-11-18 article renamed by AWS. Both source requests
                # resolve to this same canonical article and publication day.
                "https://aws.amazon.com/blogs/machine-learning/private-certificate-authority-support-in-amazon-bedrock-agentcore-identity/":
                    "https://aws.amazon.com/blogs/machine-learning/custom-tls-trust-store-support-for-private-idps-in-amazon-bedrock-agentcore-identity/",
                "https://aws.amazon.com/blogs/machine-learning/private-certificate-authority-support-in-amazon-bedrock-agentcore-identity":
                    "https://aws.amazon.com/blogs/machine-learning/custom-tls-trust-store-support-for-private-idps-in-amazon-bedrock-agentcore-identity/",
            },
        }.get(intel.vendor_id, {})
        if aliases:
            known = {_article_key(a.url) for a in existing}
            def is_verified_alias(a):
                return a.url in aliases and _article_key(aliases[a.url]) in known
            existing = [a for a in existing if not is_verified_alias(a)]
            merged_arts = [a for a in merged_arts if not is_verified_alias(a)]
        if intel.vendor_id == "zhipu_glm":
            _reconcile_bigmodel_update_ids(merged_arts, existing)
        elif intel.vendor_id == "xai_grok":
            _reconcile_xai_news_ids(merged_arts, existing)
        by_url = {_article_key(a.url): a for a in merged_arts}
        old_urls = {_article_key(o.url) for o in existing}
        for old_art in existing:
            if _drops_news_article(intel.vendor_id, old_art.url, title=old_art.title, in_archive=True):
                continue
            u_norm = _article_key(old_art.url)
            fresh = by_url.get(u_norm)
            if fresh is None:
                by_url[u_norm] = old_art
                merged_arts.append(old_art)
                continue
            body_entry = body_dates.get(fulltext.bodies_key(intel.vendor_id, old_art.url), {})
            if (old_art.date and fresh.date != old_art.date
                    and body_entry.get("date") == old_art.date
                    and (body_entry.get("en_status") == "ok" or body_entry.get("translator") == "native")):
                fresh.date = old_art.date
            if not fresh.date and old_art.date:
                # 本次抓取没拿到日期（页面卡片改版、标题被截断等），沿用归档里已有的：
                # 日期一旦丢失就永久丢失（归档排序、RSS pubDate、README 展示都依赖它），
                # 而且重抓也补不回来 —— 实测 cohere 博客页改版后 9 条会退化成无日期。
                fresh.date = old_art.date
            if (fresh.source == "官方 Markdown 更新日志"
                    and fresh.date == old_art.date):
                fresh.title = old_art.title
                fresh.zh_title = old_art.zh_title
            frozen_zh = (old_art.zh_title
                         or (old_art.title if _CJK_CHAR_RE.search(old_art.title) else ""))
            # Listing/SEO titles and brand-name heuristics cannot replace a
            # verified Agent title pair from the archived original and translation.
            # Read only when a listing or the heuristic would actually change it.
            if (body_entry.get("translator") == "agent"
                    and body_entry.get("en_status") == "ok"
                    and body_entry.get("zh_status") == "translated"
                    and (fresh.title != old_art.title
                         or (fresh.zh_title and fresh.zh_title != frozen_zh)
                         or frozen_zh != body_entry.get("title")
                         or _restore_brand_names(frozen_zh, fresh.title) != frozen_zh)):
                slug = fulltext.url_hash(old_art.url)
                en_rel = f"docs/articles/{intel.vendor_id}/{slug}.en.md"
                zh_rel = f"docs/articles/{intel.vendor_id}/{slug}.md"
                if body_entry.get("en_path") == en_rel and body_entry.get("zh_path") == zh_rel:
                    try:
                        en_fm, en_body = fulltext.read_body_doc(out_dir.parent / en_rel)
                        zh_fm, zh_body = fulltext.read_body_doc(out_dir.parent / zh_rel)
                    except (OSError, ValueError):
                        pass
                    else:
                        original = en_fm.get("original_title") or en_fm.get("title")
                        translated = zh_fm.get("title")
                        if (original and translated and en_body and zh_body
                                and en_fm.get("status") == "ok" and zh_fm.get("status") == "translated"
                                and zh_fm.get("translator") == "agent"
                                and zh_fm.get("original_title") == original
                                and en_fm.get("body_sha") == body_entry.get("body_sha") == fulltext.body_sha_of(en_body)
                                and zh_fm.get("body_sha") == fulltext.body_sha_of(zh_body)
                                and all(fm.get("vendor") == intel.vendor_id and fm.get("url") == old_art.url
                                        for fm in (en_fm, zh_fm))
                                and translated == body_entry.get("title")):
                            fresh.title, fresh.zh_title = original, translated
            # 归档里已有人工/AI 汉化过的中文标题 → 沿用，**包括 changelog / updates
            # 这类结构化发布记录**（2026-10-16 改）。
            #
            # 这里原先对 `STRUCTURED_NEWS_TYPES` 有一条无条件豁免，理由是「条目名就是
            # 模型名，机翻会翻坏（实测 `Antigravity Agent 09-2026` → `Antigravity09-2026`）」。
            # 那条理由只成立于「让机翻去翻标题」：沿用冻结译文时标题根本不再过一次机翻，
            # 而 `_restore_brand_names` 正是拿当次英文原文把冻结译文里的音译复原。
            #
            # 豁免的真实代价在另一头：本地精译过的中文标题**每轮巡检都被退回英文**
            # （实测 groq changelog 18 条跑一次 `--only groq` 全部变回源站英文），台账
            # 因为 ok 行不重抓仍记着中文，于是 `find_title_drift` 当场炸红 —— 页面显示不出
            # 中文，恰恰是精译要解决的问题。
            #
            # 所以豁免收窄成「**没有中文冻结译文可沿用时**」才生效：那种行按原样显示并把
            # `zh_title` 设成 title，归档行因此带上 `<!--orig:…-->` 注释，parse 回来仍判成
            # 「有意留英文」，不会隔天又被机翻盯上。少了这一步，实测 17 行
            # `OpenAI GPT-OSS-Safeguard 20B` 这类纯型号行会丢掉注释、重新变成待翻译状态
            # —— 那正是原豁免要防的事。
            #
            # 「没有中文可沿用」有两种形态：`frozen_zh` 为空（归档里从没译过），以及
            # `frozen_zh == fresh.title`（归档里显示的就是原文，即已判过「有意留英文」）。
            # 只判前者会在后一种上丢掉注释，故两种都要覆盖。
            if (not fresh.zh_title and (fresh.stype or "") in STRUCTURED_NEWS_TYPES
                    and (not frozen_zh or frozen_zh == fresh.title)):
                fresh.zh_title = fresh.title
            if not fresh.zh_title and frozen_zh and frozen_zh != fresh.title:
                # 归档里已有人工/AI 汉化过的中文标题 → 沿用，别让每日重抓把它退回
                # Google 机翻（CI 端 .translate_cache.json 不随仓库走，实测
                # 「GPT-6 的提示缓存全面升级」隔天变「更好的 GPT-6 提示缓存」）。
                # 代价：官方日后改标题会停在旧文案，但这种情况极少且可人工修。
                # 沿用前过一次品牌复原：冻结在归档里的历史坏译文（守卫装好前
                # 音译/直译的）借当次英文原文自愈，不然坏标题靠沿用永生。
                fresh.zh_title = _restore_brand_names(frozen_zh, fresh.title)
        # 2) 折叠「同一篇的两个入口」（锚点卡 + 详情页直链）——必须在按日期排序
        #    **之前**做：直链的真实日期常早于卡片列表日期，先排序再折叠会让赢家
        #    占住卡片的靠后槽位，把日期倒序打乱（实测 anthropic / xai_grok 乱序）。
        merged_arts = _dedup_same_title(merged_arts)
        # 3) 新收录且尚无中文的标题 → 交给 LLM 润色一次（结果进归档即冻结，
        #    次日走上面的沿用分支不再重翻）。polisher 内部分批与预算，异常在此兜底。
        if title_polish is not None:
            new_en = [a.title for a in merged_arts
                      if not a.zh_title and _article_key(a.url) not in old_urls
                      and not _CJK_CHAR_RE.search(a.title)]
            if new_en:
                try:
                    polished = title_polish(intel.brand, new_en) or {}
                except Exception as exc:
                    print(f"      [ai-titles] {intel.brand}：润色整体失败，回落机翻"
                          f"（{type(exc).__name__}: {exc}）", file=sys.stderr)
                    polished = {}
                # 通了几天机翻标题却查不出原因：单厂商一行汇总，让 CI 日志自己说话
                # （2026-12 就是「全量回落机翻」却在 CI 里看不出来）。
                if len(polished) < len(new_en):
                    print(f"      [ai-titles] {intel.brand}：新标题 {len(new_en)} 条，"
                          f"润色 {len(polished)} 条，其余回落机翻", file=sys.stderr)
                for a in merged_arts:
                    zh = polished.get(a.title)
                    if zh and not a.zh_title:
                        a.zh_title = zh
        dated = sorted((a for a in merged_arts if a.date),
                       key=lambda a: a.date, reverse=True)
        undated = [a for a in merged_arts if not a.date]
        arts = dated + undated
        intel.all_news_articles = arts
        intel.news_articles = arts[:5]
        if not arts:
            continue
        with ThreadPoolExecutor(max_workers=6) as pool:
            titles_zh = list(pool.map(article_title_zh, arts))
        # 汉字与拉丁文之间补空格：润色稿偶尔整段不漏（实测「GoDaddy如何将OpenAI
        # Daybreak引入日常安全工作」），机翻稿也会。收口在这一处，归档可见标题与
        # 下游索引/RSS/README 一起是同一个写法。
        titles_zh = [space_cjk_latin(t) for t in titles_zh]
        # 归档可见标题就是本轮决议的显示标题；索引/RSS/README 之后都走
        # article_title_zh 的这个缓存，不再各自重翻一次。
        for art, title_zh in zip(arts, titles_zh):
            art.display_title = title_zh
        lines: list[str] = []
        lines.append(f"# {_news_display_name(intel)} 文章归档")
        lines.append("")
        lines.append(f"> 由 `crawler_llm_intel.py` 自动整理，抓取于 **{today}**"
                     "（标题自动汉化、附发布日期与原文链接）。")
        lines.append(f"> 厂商：{_news_display_name(intel)}（`{intel.vendor_id}`） ｜ "
                     "[返回订阅源总览](../llm-news-feeds.md)")
        lines.append("")
        lines.append("## 订阅入口")
        lines.append("")
        entry_lines: list[str] = []
        for page in intel.news_pages:
            label = type_label(page.stype)
            if page.stype == "feed":
                entry_lines.append(f"- 📡 RSS/Atom：[{label}]({page.final_url or page.url})")
            else:
                entry_lines.append(f"- 页面：[{label}]({page.display_url or page.url})")
        # 分页接口共享列表页地址，归档只展示一次订阅入口。
        lines.extend(dict.fromkeys(entry_lines))
        lines.append("")
        lines.append(f"## 全部文章（共 {len(arts)} 篇，按日期倒序；无日期条目列于最后）")
        lines.append("")
        for art_idx, (art, title_zh) in enumerate(zip(arts, titles_zh), 1):
            date_part = f"（{art.date}）" if art.date else ""
            # 英文原文随归档一并冻结：可见标题是中文译文，原文放进渲染不可见的
            # HTML 注释里，产出层（articles.json 的 original_title）就有了稳定来源，
            # 不再依赖「上一版 articles.json」这种会丢的快照。标题里含 `-->` 会破坏
            # 注释结构，这种极少数直接跳过（宁可少一条原文，不可写出坏行）。
            # 第二个条件写的是「判定保留英文」那类行（可见标题无汉字、且与原文同名）：
            # 注释一旦丢掉，那行就退化成「未汉化」，下一轮又被机翻改写（实测
            # `Grok Imagine API` → 「Grok 想象 API」）。**必须带「无汉字」这一半**：
            # 老归档行 parse 出来 title 与 zh_title 同为冻结中文，只判相等会把中文
            # 当原文写进注释（模拟巡检时实测到 26 行 `<!--orig:中文…-->`）。
            orig_part = ""
            if (re.search(r"[A-Za-z]{3}", art.title) and "-->" not in art.title
                    and (title_zh != art.title
                         or (art.zh_title == art.title
                             and not _CJK_CHAR_RE.search(art.title)))):
                orig_part = f" <!--orig:{art.title}-->"
            # 可见链接用**能跳的那个**（`art.link`），身份（`art.url`，可能带合成的
            # `-N` 序号、页面上并不存在）另存进 `<!--url:…-->`。少了这条注释，
            # `--rebuild-only` 会拿可见链接当身份：同一日期分节十几条塌成同一个 slug，
            # 正文互相覆盖、台账 key 也对不上。旧归档行没有注释，可见链接即身份。
            link_part = ""
            shown = art.link or art.url
            if art.link and art.link != art.url and "-->" not in art.url:
                link_part = f" <!--url:{art.url}-->"
            lines.append(f"{art_idx}. [{title_zh}]({shown}){date_part}{orig_part}{link_part}")
        lines.append("")
        content = "\n".join(lines)
        # 仅屏蔽「抓取于」日期；文章自身的发布日期属于内容，变化必须写入
        mask = lambda s: re.sub(r"抓取于 \*\*\d{4}-\d{2}-\d{2}\*\*",
                                "抓取于 **__DATE__**", s)
        if mask(previous_text) != mask(content):
            _atomic_write_text(arch_path, content)
            files_changed += 1
        files += 1
        total_articles += len(arts)
    if clean_removed:
        # 只清理「确认下线」的厂商归档 = 已从本轮清单整体消失（yaml 里被移除）。
        # 在清单里但本轮 all_news_articles 为空的厂商，多半是动态页临时抓不到
        # （网络 / 反爬 / 页面改版）：归档是只增不减的历史记录，删一次就永久丢失，
        # 绝不能因一轮抓取失败而清理。原判据 `if v.all_news_articles` 把「本轮没抓到」
        # 误当成「厂商下线」，一次源站抖动就能抹掉整份历史归档。
        present = {v.vendor_id for v in intel_list}
        for old in out_dir.glob("*.md"):
            if old.stem not in present:
                old.unlink()
    return files, total_articles, files_changed


# ---------------------------------------------------------------------------
# 自建 RSS 订阅源（llm-news/ 归档 → RSS 2.0，托管在 GitHub Pages）
# ---------------------------------------------------------------------------

def default_feeds_base() -> str:
    """推导订阅源的对外前缀（GitHub Pages 地址）。

    优先读 docs/CNAME：Pages 配了自定义域名后，github.io 地址会 301 跳到自定义域名，
    feed 里的 rel=self 与 <source url> 应直接指向规范地址（省一跳、且阅读器里显示正确）。
    CNAME 文件是 Pages 自定义域名的唯一权威源，比在 Actions vars 里再配一遍 FEEDS_BASE
    更不容易漂——域名换了只会改 CNAME，不会有人记得同步 variable。

    没有 CNAME 时退回 GITHUB_REPOSITORY 推导：Actions 注入 owner/repo，项目页的
    Pages 根是 https://owner.github.io/repo/，而项目主页仓（owner.github.io）本身就是根。
    本地运行两者都拿不到时返回空串——此时省略 <atom:link rel="self">，
    对任何阅读器都没有影响。
    """
    cname_path = _repo_root() / "docs" / "CNAME"
    cname = cname_path.read_text(encoding="utf-8").strip() if cname_path.exists() else ""
    if cname:
        domain = cname.splitlines()[0].strip().rstrip("/")
        domain = re.sub(r"^https?://", "", domain).split("/")[0]
        if domain:
            return f"https://{domain}/feeds"
    slug = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if "/" not in slug:
        return ""
    owner, repo = slug.split("/", 1)
    if not owner or not repo:
        return ""
    if repo.lower() == f"{owner.lower()}.github.io":
        return f"https://{owner}.github.io/feeds"
    return f"https://{owner}.github.io/{repo}/feeds"


def _feeds_site_base(feeds_base: str) -> str:
    """由订阅源前缀反推**浏览页**地址（docs/index.html 的对外 URL）。

    feeds_base 形如 `https://owner.github.io/repo/feeds`，而浏览页在站点根：
    `https://owner.github.io/repo/`。空串（本地运行）时返回空串，调用方据此省略链接
    —— 与 feeds_base 一样，不猜域名。
    """
    if not feeds_base:
        return ""
    if feeds_base.endswith("/feeds"):
        return feeds_base[: -len("/feeds")] + "/"
    return feeds_base.rstrip("/") + "/"


def _rss_esc(text: str) -> str:
    """XML 文本 / 属性转义（与 write_opml 内的 esc 同源，独立出来供 item 复用）。"""
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&apos;"))


def _html_escape(text: str) -> str:
    """HTML 文本节点转义（比 XML 少一个 &apos;，浏览器习惯）。"""
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


# md→html 里需要过滤的危险标签（语料正文可能因源页面残留 <iframe> 之类）
_MD_STRIP_TAG_RE = re.compile(
    r"<\s*(script|iframe|style|link|object|embed|form)\b[^>]*>.*?<\s*/\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
_MD_STRIP_SELF_CLOSE_RE = re.compile(
    r"<\s*(script|iframe|style|link|object|embed|form|input|meta)\b[^>]*/?\s*>",
    re.IGNORECASE,
)


def _md_strip_unsafe(html: str) -> str:
    html = _MD_STRIP_TAG_RE.sub("", html)
    html = _MD_STRIP_SELF_CLOSE_RE.sub("", html)
    return html


# 链接/图片目标的协议白名单（见 _md_url_safe）：显式可点开的形态，
# 或压根不带协议（相对路径 / 锚点）；带别的协议一律不套标签。
_MD_URL_SAFE_RE = re.compile(r"^(?:https?:|mailto:|tel:|#|/)", re.I)
_MD_URL_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9.+-]*:")
# 只有 `data:image/...` 允许进 img src（语料里是内联 logo，实测 8 处）；
# `data:text/html` 之类不放进链接。
_MD_DATA_IMG_RE = re.compile(r"^data:image/", re.I)


def _md_url_safe(url: str, *, image: bool = False) -> bool:
    """markdown 链接/图片目标串的协议白名单。

    语料是**不可信的第三方 HTML**：`javascript:` / `vbscript:` / `data:text/html`
    这类可执行协议一旦进 `href`/`src`，就是点击即执行的存储型 XSS（实测 Hugging Face
    社区评论里就有人专门丢 XSS 探针）。非白名单时不套标签，退化成已转义的纯文本。
    与 docs/index.html 的 fli-core `urlSafe` 对偶，双跑等价由守卫测试钉住。
    """
    if image and _MD_DATA_IMG_RE.match(url):
        return True
    return bool(_MD_URL_SAFE_RE.match(url)) or not _MD_URL_SCHEME_RE.match(url)


# Math source stays readable in RSS; the local web reader upgrades it to MathML.
# TeX typographic opening quotes (\text{``word}) can look like Markdown
# code delimiters. Match the enclosing explicit math span before its quotes.
_MD_MATH_PROTECTED_RE = re.compile(
    r"((?<![\\$])\$(?![$\s])(?=[^$\n]*\\text\{``)[^$\n]+?(?<![\\\s])\$(?![$\d])|"
    r"`[^`\n]+`|!?\[[^\]\n]*\]\([^\n)]*\)|https?://[^\s<>]+)"
)
_MD_MATH_RE = re.compile(
    r"(?<![\\$])\$\$(?!\$)([\s\S]+?)(?<!\\)\$\$(?!\$)|"
    r"(?<![\\$])\$(?![$\s])([^$\n]+?)(?<![\\\s])\$(?![$\d])"
)


def _md_math_span(raw: str, display: bool) -> str:
    cls = "math-source math-display" if display else "math-source"
    kind = "display" if display else "inline"
    return f'<span class="{cls}" data-math="{kind}">{_html_escape(raw)}</span>'


def _md_protect_math(text: str):
    """Match reader protectMath; ignore links, code, ordinary prices and attributes."""
    prefix = "\uE000FLIMATH"
    while prefix in text:
        prefix += "X"
    values: list[tuple[str, bool]] = []
    token = re.compile(re.escape(prefix) + r"(\d+)\uE001")

    def mask(m):
        display, inline = m.groups()
        tex = display if display is not None else inline
        if tex is None or len(tex) > 4096 or not tex.strip():
            return m.group()
        if display is None and re.search(r"\s", tex) and not re.search(r"[\\_^=+*/<>|{}()[\],'-]", tex):
            return m.group()
        values.append((m.group(), display is not None))
        return prefix + str(len(values) - 1) + "\uE001"

    def restore(rendered):
        parts = re.split(r"(<[^>]*>)", rendered)
        for i, part in enumerate(parts):
            is_tag = part.startswith("<")
            def replace(m):
                raw, display = values[int(m[1])]
                return _html_escape(raw) if is_tag else _md_math_span(raw, display)
            parts[i] = token.sub(replace, part)
        return "".join(parts)

    parts = _MD_MATH_PROTECTED_RE.split(text)
    return "".join(part if i % 2 and not part.startswith("$") else _MD_MATH_RE.sub(mask, part)
                   for i, part in enumerate(parts)), restore


def _md_display_math(lines: list[str], i: int):
    first = lines[i].strip()
    if not re.match(r"^\$\$(?!\$)", first):
        return None
    if re.fullmatch(r"\$\$[^$]+\$\$", first):
        return (first, i + 1) if len(first) <= 4096 else None
    if "$$" in first[2:]:
        return None
    parts, size = [first], len(first)
    for j in range(i + 1, len(lines)):
        if size > 4096 or re.match(r"^(?:```|~~~|#{1,6}\s)", lines[j].strip()):
            return None
        parts.append(lines[j])
        size += len(lines[j]) + 1
        if re.search(r"\$\$\s*$", lines[j]) and size <= 4096:
            return "\n".join(parts), j + 1
    return None


def _md_inline(text: str) -> str:
    """一段不含块级标记的 markdown 行 → HTML（先转义，再套 inline 标记）。"""
    # 先转义 —— 之后插入的 HTML 标签由我们自己控制、不会被 escape 掉
    text, restore_math = _md_protect_math(text)
    out = _html_escape(text)
    # images ![alt](src) —— 先处理，避免被 link 规则吞掉
    out = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)",
                 lambda m: f'<img src="{m.group(2)}" alt="{m.group(1)}">'
                 if _md_url_safe(m.group(2), image=True)
                 # src 不在白名单 = 这张图本来就渲染不出来，退化成 alt 文本
                 # （照抄原文会被下面的 link 规则二次命中、拼成 `!x)` 这种残骸）
                 else m.group(1), out)
    # links [text](href)
    out = re.sub(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)",
                 lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>'
                 # 非白名单：只丢链接形态，**显示文字照留**（文字是内容，那个目标本来就点不动，
                 # 留 `[X](about:blank)` 的残骸反而吃掉读者的可读文本）
                 if _md_url_safe(m.group(2)) else m.group(1), out)
    # inline code `x`（非贪婪，不做嵌套）
    out = re.sub(r"`([^`\n]+)`", lambda m: f"<code>{m.group(1)}</code>", out)
    # bold **x**（先于 italic）
    out = re.sub(r"\*\*([^*\n]+)\*\*", lambda m: f"<strong>{m.group(1)}</strong>", out)
    # italic *x*
    out = re.sub(r"(?<![\*])\*([^*\n]+)\*(?!\*)", lambda m: f"<em>{m.group(1)}</em>", out)
    # A policy change can contain meaningful deletions. Interpret only safe,
    # attribute-free tags in prose, never code or generated HTML attributes.
    parts = re.split(r"(<code>[\s\S]*?</code>|<[^>]*>)", out)
    out = "".join(part if i % 2 else re.sub(
        r"&lt;del&gt;((?:(?!&lt;|&gt;)[^\n])+?)&lt;/del&gt;", r"<del>\1</del>", part)
        for i, part in enumerate(parts))
    return restore_math(out)


def _md_to_html(md: str) -> str:
    """语料 markdown → HTML（stdlib 手写、够用即可，不追求 CommonMark 完备）。

    覆盖 `extract_article_markdown` 实际产出的构造：
      * ATX 标题 #/##/###/…
      * fenced code block ```lang\\n...```
      * pipe 表格 | a | b |\\n|---|---|\\n…
      * 引用块 >
      * 无序列表 - / * / +（一层，无嵌套）
      * 有序列表 1. / 2.
      * 段落（空行分隔）
      * inline：链接、图片、粗体、斜体、`code`

    其它 markdown 变体（嵌套列表、行内 HTML、水平线）不额外处理——
    语料正文里没实际用到。危险标签 <script>/<iframe>/<style>/<link>/… 一律剥除。
    """
    if not md:
        return ""
    from fulltext import _MARKDOWN_FENCE_RE, _closes_fence, _opening_fence
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i]
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        # fenced code block
        if marker := _opening_fence(stripped):
            lang = marker[2].strip()
            body_lines: list[str] = []
            i += 1
            while i < n and not _closes_fence(_MARKDOWN_FENCE_RE.match(lines[i]), marker[1]):
                body_lines.append(lines[i])
                i += 1
            i += 1  # 跳过闭合 ```
            code_body = _html_escape("\n".join(body_lines))
            # 围栏说明来自语料。只接受单个语言标识，与浏览页使用相同的字符集。
            cls = (f' class="language-{_html_escape(lang)}"'
                   if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_+.#-]*", lang) else "")
            out.append(f"<pre><code{cls}>{code_body}</code></pre>")
            continue
        if equation := _md_display_math(lines, i):
            raw_math, i = equation
            out.append(_md_math_span(raw_math, True))
            continue
        # ATX heading
        hm = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", stripped)
        if hm:
            level = len(hm.group(1))
            out.append(f"<h{level}>{_md_inline(hm.group(2))}</h{level}>")
            i += 1
            continue
        # pipe table：当前行含 | 且下一行是 |---| 分隔
        if stripped.startswith("|") and i + 1 < n and re.match(r"^\s*\|?[\s\-:|]+\|?\s*$", lines[i + 1]):
            header_cells = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2  # 跳过表头 + 分隔
            body_rows: list[list[str]] = []
            while i < n and lines[i].strip().startswith("|"):
                row = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                body_rows.append(row)
                i += 1
            ths = "".join(f"<th>{_md_inline(c)}</th>" for c in header_cells)
            trs = "".join(
                "<tr>" + "".join(f"<td>{_md_inline(c)}</td>" for c in row) + "</tr>"
                for row in body_rows
            )
            out.append(f"<table><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table>")
            continue
        # blockquote（连续 > 行合并成一个 <blockquote>）
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            inner = "<br>".join(_md_inline(q) for q in quote_lines if q)
            out.append(f"<blockquote>{inner}</blockquote>")
            continue
        # 无序列表（连续同类行合并成一个 <ul>）
        if re.match(r"^[-*+]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*+]\s+", lines[i].strip()):
                items.append(re.sub(r"^[-*+]\s+", "", lines[i].strip()))
                i += 1
            lis = "".join(f"<li>{_md_inline(x)}</li>" for x in items)
            out.append(f"<ul>{lis}</ul>")
            continue
        # 有序列表
        if re.match(r"^\d+\.\s+", stripped):
            start = re.match(r"^\d+", stripped).group().lstrip("0") or "0"
            oitems: list[str] = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                oitems.append(re.sub(r"^\d+\.\s+", "", lines[i].strip()))
                i += 1
            ols = "".join(f"<li>{_md_inline(x)}</li>" for x in oitems)
            start_attr = "" if start == "1" else f' start="{start}"'
            out.append(f"<ol{start_attr}>{ols}</ol>")
            continue
        # 段落：连续非空、非其他块级标记的行合并
        para: list[str] = []
        while i < n:
            cur = lines[i].strip()
            if not cur:
                break
            if (cur.startswith("#") or cur.startswith(">") or _opening_fence(cur)
                    or re.match(r"^[-*+]\s+", cur) or re.match(r"^\d+\.\s+", cur)
                    or cur.startswith("|") or _md_display_math(lines, i)):
                break
            para.append(cur)
            i += 1
        if para:
            out.append(f"<p>{_md_inline(' '.join(para))}</p>")
            continue
        # 兜底：单行也当段落（防死循环）
        out.append(f"<p>{_md_inline(stripped)}</p>")
        i += 1
    return _md_strip_unsafe("\n".join(out))


def _rss_cdata(text: str) -> str:
    """包 CDATA；内部 `]]>` 拆分成 `]]]]><![CDATA[>` 保持字面。"""
    if not text:
        return ""
    safe = text.replace("]]>", "]]]]><![CDATA[>")
    return f"<![CDATA[{safe}]]>"


def _summarize_html(html: str, url: str, limit: int = RSS_SUMMARY_CHARS) -> str:
    """合并流超阈值降级：正文截到 limit 字 + 一段"阅读完整文章"回源链接。

    截断按 HTML 字符串长度做（不追求段落边界），够"预览一眼 + 跳回原文"
    这个语义即可。
    """
    if not html:
        return ""
    if len(html) <= limit:
        return html
    head = html[:limit].rstrip()
    # 截半开的标签：last `<` 若无配对 `>`，去掉这段
    lt = head.rfind("<")
    if lt != -1 and ">" not in head[lt:]:
        head = head[:lt].rstrip()
    tail_label = "阅读完整文章 →" if "阅读" not in head else "Read full article →"
    return f"{head}\n<p><a href=\"{url}\">{tail_label}</a></p>"


def _rss_pubdate(day: str) -> str:
    """YYYY-MM-DD → RFC 822（RSS pubDate 要求的格式），按当天 UTC 00:00 解释。"""
    try:
        dt = datetime.strptime(day, "%Y-%m-%d")
    except (TypeError, ValueError):
        return ""
    return format_datetime(dt.replace(tzinfo=timezone.utc))


def _rss_title(title: str) -> tuple[str, str]:
    """返回 (订阅源里的标题, 需要移入 description 的完整原文)。

    归档里有一批「标题其实是整段正文」的脏数据（页面锚文本提取所致），
    另有以 … 结尾的截断标题。原样塞进阅读器会撑爆列表，因此超长标题截断、
    完整文本改放 description——信息不丢，列表可读。
    """
    text = title.strip()
    if len(text) <= RSS_TITLE_MAX and not text.endswith("…"):
        return text, ""
    return text[:RSS_TITLE_MAX].rstrip() + "…", text


def _rss_item(art: Article, title_zh: str, brand: str = "",
              source_url: str = "", lang: str = "zh",
              content_html: str = "", read_html: str = "", kind: str | None = None) -> str:
    """单条 <item>；合并流传 brand 以加厂商前缀与 <category>，便于阅读器过滤。

    source_url 非空时额外写 <source url>：RSS 2.0 用它标注"这条来自哪个源"。
    这里指向该厂商的单厂商订阅源，于是合并流**自描述**了厂商→源的映射 ——
    docs/index.html 的浏览页据此生成「按厂商订阅」链接，无需硬编码厂商清单
    （硬编码会随厂商增删而漂移）。

    lang='en'：标题走 art.title（原文），description 只保留"完整标题"截断说明
    （不再列"原文标题"，title 本身就是原文）；guid 加 `?li=1` 后缀避免中英两条
    被阅读器 dedup。

    **`<link>` 与 `<guid>` 分工不同**：`<link>` 是给人点的，用 `art.link or art.url`
    （单页变更日志里 `<li>` 没有自己的锚点，`art.url` 带的是合成的 `-N` 序号、
    页面上并不存在，点了不跳）；`<guid>` 是**身份**，必须用 `art.url` 原样，
    否则阅读器会把同一分节的十几条当新条目重复推送。

    content_html 非空 → 写 `<content:encoded>` 用 CDATA 包裹；正文里已剥危险标签，
    markdown 已转 HTML。抓不到正文的条目传空串（不编造、也不塞空字段）。
    read_html 非空 → 把「在线阅读：中文 / English」放在正文最前面；`<link>` 仍是
    原文（订阅者的既有习惯），但点正文里的本地链接就能进入对应语言页面。
    """
    if lang == "en":
        display_title = art.title.strip() or title_zh
        short, truncated_from = _rss_title(display_title)
        if brand:
            short = f"[{brand}] {short}"
        notes: list[str] = []
        if truncated_from:
            notes.append(f"Full title: {truncated_from}")
        guid_url = art.url + RSS_EN_GUID_SUFFIX
    else:
        short, truncated_from = _rss_title(title_zh)
        if brand:
            short = f"[{brand}] {short}"
        notes = []
        if truncated_from:
            notes.append(f"完整标题：{truncated_from}")
        if art.title.strip() and art.title.strip() != title_zh.strip():
            notes.append(f"原文标题：{art.title.strip()}")
        guid_url = art.url
    lines = [
        "    <item>",
        f"      <title>{_rss_esc(short)}</title>",
        f"      <link>{_rss_esc(art.link or art.url)}</link>",
        f'      <guid isPermaLink="{str(lang != "en").lower()}">{_rss_esc(guid_url)}</guid>',
    ]
    pub = _rss_pubdate(art.date)
    if pub:
        lines.append(f"      <pubDate>{pub}</pubDate>")
    if brand:
        lines.append(f"      <category>{_rss_esc(brand)}</category>")
    kind = kind or news_kind(title_zh, art.title)
    if kind != "news":
        label = {"service": "Service notices" if lang == "en" else "服务公告",
                 "company": "Company notices" if lang == "en" else "企业动态"}[kind]
        lines.append(f"      <category domain=\"news-kind\">{_rss_esc(label)}</category>")
    if brand and source_url:
        lines.append(f'      <source url="{_rss_esc(source_url)}">{_rss_esc(brand)}</source>')
    if notes:
        lines.append(f"      <description>{_rss_esc(' | '.join(notes))}</description>")
    if content_html:
        body_html = f"{read_html}\n{content_html}" if read_html else content_html
        lines.append(f"      <content:encoded>{_rss_cdata(body_html)}</content:encoded>")
    lines.append("    </item>")
    return "\n".join(lines)


def _rss_read_links(art: Article, vendor_id: str, corpus_root: Path,
                    site_base: str, lang: str = "zh") -> str:
    """feed 正文顶部的站内中 / EN 深链；磁盘上没有正文的语言不出现。"""
    import fulltext as _ft
    slug = _ft.url_hash(art.url)
    langs = body_langs(corpus_root, vendor_id, slug)
    if not langs:
        return ""
    base = f"{site_base.rstrip('/')}/" if site_base else "/"
    links: list[str] = []
    if langs in ("zh", "both"):
        links.append(f'<a href="{base}read.html?read={vendor_id}/{slug}&amp;lang=zh">中文</a>')
    if langs in ("en", "both"):
        links.append(f'<a href="{base}read.html?read={vendor_id}/{slug}&amp;lang=en">English</a>')
    if not links:
        return ""
    prefix = "Read online: " if lang == "en" else "在线阅读："
    return ('<p class="fli-read">' + prefix + " · ".join(links) + "</p>")


def _rss_channel(title: str, description: str, items: list[str], self_url: str,
                 build_date: str, site_url: str = REPO_URL,
                 lang: str = "zh-cn", *, selected: bool = False) -> str:
    head = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"'
        ' xmlns:content="http://purl.org/rss/1.0/modules/content/">',
        "  <channel>",
        f"    <title>{_rss_esc(title)}</title>",
        f"    <link>{_rss_esc(site_url)}</link>",
        f"    <description>{_rss_esc(description)}</description>",
        f"    <language>{_rss_esc(lang)}</language>",
        "    <generator>crawler_llm_intel.py (free-llm-intel)</generator>",
    ]
    if selected:
        head.append('    <category domain="feed-scope">selected-v1</category>')
    if self_url:
        head.append(f'    <atom:link href="{_rss_esc(self_url)}" rel="self"'
                    ' type="application/rss+xml"/>')
    # lastBuildDate 取最新文章日期而不是当前时间：产物因此是确定性的，
    # 内容没变时不会因为「又跑了一次」而改写文件（同 write_opml 的 dateCreated 屏蔽）。
    pub = _rss_pubdate(build_date)
    if pub:
        head.append(f"    <lastBuildDate>{pub}</lastBuildDate>")
    return "\n".join(head + items + ["  </channel>", "</rss>", ""])


def _rss_mask_builddate(text: str) -> str:
    return re.sub(r"<lastBuildDate>[^<]*</lastBuildDate>",
                  "<lastBuildDate>__T__</lastBuildDate>", text)


def _write_json(path: Path, payload: dict) -> bool:
    """确定性 JSON 落盘：键序固定、不含时间戳，内容无变化则不重写。

    与 `_rss_write` 同一套约定 —— 否则每天巡检都会因为「又跑了一次」刷出无意义 diff。
    换行显式写 `\n`：Windows 上 `write_text` 默认转 CRLF，会让整个文件看起来全改了。
    """
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return False
        except Exception:
            pass
    _atomic_write_text(path, text)
    return True


def _rss_write(path: Path, content: str) -> bool:
    """内容无变化则不重写（屏蔽 lastBuildDate 后比对）。返回是否实际改写。"""
    if path.exists():
        try:
            old = _rss_mask_builddate(path.read_text(encoding="utf-8"))
            if old == _rss_mask_builddate(content):
                return False
        except Exception:
            pass
    _atomic_write_text(path, content)
    return True


def _load_bodies_for_feed(feeds_dir: Path) -> dict:
    """读 docs/feeds/bodies.json → {key: entry}；缺文件/解析失败一律返回 {}（不阻断 feed）。"""
    p = feeds_dir / "bodies.json"
    if not p.exists():
        return {}
    try:
        import fulltext as _ft
        return _ft.load_bodies(p)
    except Exception:
        return {}


_NEWS_LANG_CACHE: dict | None = None


def news_lang_table(path: Path | None = None) -> dict[str, str]:
    """读 `llm-intel.yaml` 里动态源声明的语言（进程内缓存；给 path 则强制重读）。"""
    global _NEWS_LANG_CACHE
    if _NEWS_LANG_CACHE is None or path is not None:
        p = path or (_repo_root() / "llm-intel.yaml")
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            _NEWS_LANG_CACHE = news_source_langs(data.get("sources") or [])
        except Exception:
            _NEWS_LANG_CACHE = {}
    return _NEWS_LANG_CACHE


_NEWS_COOKIE_CACHE: dict | None = None


def news_locale_cookie_table(path: Path | None = None) -> dict[str, str]:
    """读 `llm-intel.yaml` 里动态源声明的 locale cookie（进程内缓存；给 path 则强制重读）。"""
    global _NEWS_COOKIE_CACHE
    if _NEWS_COOKIE_CACHE is None or path is not None:
        p = path or (_repo_root() / "llm-intel.yaml")
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            _NEWS_COOKIE_CACHE = news_source_locale_cookies(data.get("sources") or [])
        except Exception:
            _NEWS_COOKIE_CACHE = {}
    return _NEWS_COOKIE_CACHE

_NEWS_ACCEPT_LANGUAGE_CACHE: dict | None = None


def news_accept_language_table(path: Path | None = None) -> dict[str, str]:
    """读 `llm-intel.yaml` 里动态源声明的 Accept-Language 覆盖值（进程内缓存；给 path 则强制重读）。"""
    global _NEWS_ACCEPT_LANGUAGE_CACHE
    if _NEWS_ACCEPT_LANGUAGE_CACHE is None or path is not None:
        p = path or (_repo_root() / "llm-intel.yaml")
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
            _NEWS_ACCEPT_LANGUAGE_CACHE = news_source_accept_languages(
                data.get("sources") or [])
        except Exception:
            _NEWS_ACCEPT_LANGUAGE_CACHE = {}
    return _NEWS_ACCEPT_LANGUAGE_CACHE


def _english_eligible(art: Article, bodies: dict, vendor: str,
                      langs: dict[str, str] | None = None) -> bool:
    """这条文章能不能进英文 feed —— **只看它所属源声明的语言**。

    旧判据两条都错过：`en_status=="ok"` 量的是「我们有没有留住英文正文」，正文被判成
    整页复制时它一起变假，feed 就凭空消失；标题启发式（含 ≥4 拉丁字母）量的是标题
    形状，中文站只要标题里带 `GLM`/`SenseNova` 就能骗出一个英文镜像（dataeye、
    sensetime 实测如此）。源没声明、或声明命中不了这条 URL，就不出英文镜像 ——
    宁缺不猜。
    """
    return declared_source_lang(art.url, langs if langs is not None else news_lang_table()) == "en"


def _body_html_for(art: Article, vendor: str, bodies: dict, feeds_dir: Path,
                   lang: str) -> str:
    """按 (vendor,url) 从 bodies.json 定位正文文件 → markdown → HTML；缺文件返空串。

    lang='zh' 读 zh_path（.md）；lang='en' 读 en_path（.en.md）。entries 里的路径
    相对仓库根（`docs/articles/...`），所以 root 是 feeds_dir 的上两级。文件不存在 /
    正文为空 / 解析异常都返 ""，让 `_rss_item` 不写 `<content:encoded>`
    （不编造、不塞空字段）。
    """
    try:
        import fulltext as _ft
        key = _ft.bodies_key(vendor, art.url)
        entry = bodies.get(key)
        if not entry:
            return ""
        rel = entry.get("zh_path" if lang == "zh" else "en_path", "")
        if not rel:
            return ""
        root = feeds_dir.parent.parent
        p = root / rel
        if not p.exists():
            return ""
        _fm, body = _ft.read_body_doc(p)
        body = (body or "").strip()
        if not body:
            return ""
        return _md_to_html(body)
    except Exception:
        return ""


#: 「进了列表就得有可读的东西」这条不变量的单一实现（守卫测试与本地体检都调它）。
#: readable 的 '' 原意是「还没轮到正文抓取」，可它一旦落进已提交产物，读者点开的就是
#: 「这篇正文还没落到语料里」——所以 '' 不许停留在发布产物里：要么磁盘上有正文文件，
#: 要么台账写明读不到的原因。
UNREADABLE_STATUSES = ("fetch_failed", "index_page", "paywall", "unreachable")

#: 正文抓取专用：这些文档页的 HTML 版是 JS 渲染壳（实测 aistudio changelog 返回
#: 136KB HTML、`extract_article_markdown` 却抽出 0 字），官方同路径 `.md` 端点返回
#: 纯 markdown、内容同源且静态可读（changelog.md 实测 68,216 字正文）。
#: **只重写正文抓取的请求 URL**：台账 key / 归档 URL / slug 一律不动，文章身份不能
#: 因为换了个可读端点而漂移。yaml 里的 changelog 情报源也不在此列 —— 它靠 HTML +
#: 浏览器拆条目，换成 `.md` 会抽出 0 条（markdown 版只有「日期 → 无序列表」）。
_MD_BODY_URLS = {
    "https://aistudio.google.com/docs/changelog": "https://aistudio.google.com/docs/changelog.md",
}


def markdown_body_url(url: str) -> str:
    """正文抓取时把文档页换成官方 `.md` 端点，保留 fragment；其余 URL 原样返回。"""
    base, sep, frag = url.partition("#")
    md = _MD_BODY_URLS.get(base.rstrip("/"))
    if not md:
        return url
    return md + (sep + frag if sep else "")


def _markdown_body_text(raw: str) -> str:
    """`.md` 端点返回的是纯 markdown，交给 HTML 解析器前先把 `<` 转成实体。

    不转义就会被当成标签：实测 aistudio changelog 里行内代码 `<text>` 一出现，
    `_TreeBuilder` 就把其后 72KB 全挂进一个「纯行内容器」，整页塌成一行，
    `{% id=… %}` 标题断点随之全部失效 —— 一篇「12 月 8 日」条目切出来是 2024 年以来
    的全部更新（74,680 字）。`HTMLParser(convert_charrefs=True)` 会把实体还原成原字符，
    所以正文文本逐字不变，只是不再被解析成标签。
    """
    return (raw or "").replace("<", "&lt;")


def _has_body_text(root: Path, vendor: str, slug: str, name: str) -> bool:
    """单个正文文件在盘上、且 frontmatter 之后还有字。

    读法不认识（缺 frontmatter）时**当它有正文**——宁可放过，别把真文章判成空。
    """
    import fulltext as _ft
    p = root / "docs" / "articles" / vendor / name
    if not p.is_file():
        return False
    try:
        body = _ft.read_body_doc(p)[1]
    except Exception:
        return True
    return bool((body or "").strip())


def body_langs(root: Path, vendor: str, slug: str) -> str:
    """这一篇磁盘上有哪些语言的正文：`both` / `zh` / `en` / `''`（都没有）。

    浏览页的「中 / EN」页签据此点亮，不再靠「先发一个必然 404 的探测请求」猜另一种
    语言在不在——那个 404 会在语言回退里抢赢正文请求，只有单语正文的行点开就成了
    空白或「这篇正文还没落到语料里」的假报错。
    """
    zh = _has_body_text(root, vendor, slug, f"{slug}.md")
    en = _has_body_text(root, vendor, slug, f"{slug}.en.md")
    if zh and en:
        return "both"
    if zh:
        return "zh"
    if en:
        return "en"
    return ""


def has_readable_body(root: Path, vendor: str, slug: str) -> bool:
    """盘上**读不读得出东西**：文件在，且 frontmatter 之后还有字。

    只看文件在不在会被骗：`reclassify_bodies` 判成目录页时清空正文却留着文件，
    于是一篇空文让「进了列表就得有可读的东西」这条不变量报绿。
    """
    return body_langs(root, vendor, slug) != ""


def corpus_gaps(index_payload: dict, body_entries: dict, root: Path) -> list[list[str]]:
    """列出「读不出正文、台账也没记不可读原因」的行：[[vendor, slug, url], ...]。

    `body_entries` 是 `bodies.json` 里的 `bodies` 那层（键为 `vendor\\t身份URL`）。
    """
    fields = (index_payload or {}).get("fields") or []
    need = ("vendor", "slug", "url")
    if any(k not in fields for k in need):
        return []
    i_v, i_s, i_u = (fields.index("vendor"), fields.index("slug"), fields.index("url"))
    import fulltext as _ft
    gaps = []
    for row in (index_payload or {}).get("articles") or []:
        if len(row) <= max(i_v, i_s, i_u):
            continue
        vendor, slug, url = row[i_v], row[i_s], row[i_u]
        if not slug or not vendor:
            continue
        if has_readable_body(root, vendor, slug):
            continue
        rec = (body_entries or {}).get(_ft.bodies_key(vendor, url))
        if rec and rec.get("en_status") in UNREADABLE_STATUSES:
            continue          # 记了原因：按钮不亮，读者不会被骗
        gaps.append([vendor, slug, url])
    return gaps


def duplicate_body_groups(index_payload: dict, root: Path,
                          min_chars: int = 200) -> list[list[str]]:
    """列出「不同条目行共用同一份正文」的组：[["vendor/slug", ...], ...]。

    单页变更日志的每条条目应当只拿到「这一条」。切片失败时整页会被复制 N 份，
    读者点任何一条看到的都是同一张全表（实测 12 组 129 行、约 2.5 MB 重复正文）。
    短于 `min_chars` 的正文不参与：几条本来就极短的更新撞车不是复制整页。
    **同一行的原文与中文内容相同不算**（源站本来就是中文，两侧本是同一份）。

    文件按 `vendor/slug` 直接取，**不走台账的 en_path/zh_path**：丢过台账键的行
    照样在盘上、照样发给读者，只查台账就会漏（实测 3 行整页正文因此隐身）。
    """
    fields = (index_payload or {}).get("fields") or []
    if any(k not in fields for k in ("vendor", "slug")):
        return []
    i_v, i_s = fields.index("vendor"), fields.index("slug")
    import hashlib
    import fulltext as _ft
    by_hash: dict[str, set] = {}
    for row in (index_payload or {}).get("articles") or []:
        if len(row) <= max(i_v, i_s):
            continue
        vendor, slug = row[i_v], row[i_s]
        if not slug or not vendor:
            continue
        base = root / "docs" / "articles" / vendor
        for name in (f"{slug}.en.md", f"{slug}.md"):
            p = base / name
            if not p.is_file():
                continue
            try:
                body = (_ft.read_body_doc(p)[1] or "").strip()
            except Exception:
                continue
            if len(body) < min_chars:
                continue
            by_hash.setdefault(hashlib.sha256(body.encode("utf-8")).hexdigest(), set()) \
                .add(f"{vendor}/{slug}")
    return [sorted(rows) for rows in by_hash.values() if len(rows) > 1]


def unledgered_body_files(index_payload: dict, body_entries: dict, root: Path) -> list[str]:
    """列出「盘上有正文文件、台账却没这一键」的索引行：["vendor/slug", ...]。

    正文按 `vendor\\t身份URL` 记账。重键（身份开始认 fragment）之后，文件跟着新
    slug 落了盘、台账键却没跟上，这种行对所有「只看台账」的扫描**完全隐身**——
    实测 3 行因此一直装着整页正文发给读者，重复检查与缺口检查都没报。
    """
    fields = (index_payload or {}).get("fields") or []
    if any(k not in fields for k in ("vendor", "slug", "url")):
        return []
    i_v, i_s, i_u = fields.index("vendor"), fields.index("slug"), fields.index("url")
    import fulltext as _ft
    out = []
    for row in (index_payload or {}).get("articles") or []:
        if len(row) <= max(i_v, i_s, i_u):
            continue
        vendor, slug, url = row[i_v], row[i_s], row[i_u]
        if not slug or not vendor:
            continue
        if (body_entries or {}).get(_ft.bodies_key(vendor, url)) is not None:
            continue
        if has_readable_body(root, vendor, slug):
            out.append(f"{vendor}/{slug}")
    return out


def select_body_rows(rows: list[dict], vendors: list[str], limit: int = 0) -> list[dict]:
    """筛选正文抓取的厂商；可选 limit 仅对返回行切片。

    `vendors` 为空 = 不限厂商；传多家 = **几家都收**（这个参数一度是单值，
    传 5 家只有最后一家被抓，实测把一整轮白跑）。
    """
    if vendors:
        want = set(vendors)
        rows = [r for r in rows if r.get("vendor") in want]
    if limit:
        rows = rows[:limit]
    return rows


def write_rss_feeds(out_dir: Path, intel_list: list[VendorIntel], base_url: str = "",
                    merged_limit: int = RSS_MERGED_LIMIT,
                    vendor_limit: int = RSS_VENDOR_LIMIT,
                    clean_removed: bool = True,
                    lang_table: dict | None = None,
                    legacy_original_titles: dict[tuple[str, str], str] | None = None,
                    corpus_feeds_dir: Path | None = None,
                    ) -> tuple[int, int, int, int]:
    """把各厂商归档文章写成 RSS 2.0 订阅源（GitHub Pages 托管），**每源出中/英双版**。

    产出：
      * `llm-news-all.xml` / `llm-news-all.en.xml` — 合并流（中英各 merged_limit 条）
      * `llm-news-<vid>.xml` / `llm-news-<vid>.en.xml` — 单厂商（各 vendor_limit 条）
      * 该厂商全无英文正文时不出 `.en.xml`（英文 feed 空文件是负担）
      * `vendors.json` — 加 `feed_en` 字段（无英文 feed 时空串）
      * `articles.json` — 浏览页索引，中英共用（不含 description、体量最小）

    日期规则（中英一致）：晚于今天排除；无日期只进单厂商、排末尾。

    英文 feed 判定见 `_english_eligible`。

    返回 (源文件数, 中文条目数, 实际改写文件数, 没进订阅流的条数)。最后一项是
    `_rss_articles` 的全部剔除：晚于今天的日期、canonical-only 厂商的合成 `#锚点`
    行、同标题影子折叠都算在里面，**不等于「未来日期条数」**（调用方要单列日期问题
    就自己按 `a.date > today` 数一遍，`render_outputs` 就是这么分的）。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    base = base_url.rstrip("/")
    site_base = _feeds_site_base(base)
    today = datetime.now().strftime("%Y-%m-%d")
    # 预览只改变产物落点；RSS 全文和浏览页的可读状态须使用同一份正文台账。
    corpus_feeds_dir = corpus_feeds_dir or out_dir
    corpus_root = corpus_feeds_dir.parent.parent
    if legacy_original_titles is None:
        legacy_original_titles = load_original_titles(out_dir / "articles.json")

    def resolved_original_title(vendor_id: str, art: Article) -> str:
        orig = art.title.strip()
        if not re.search(r"[A-Za-z]{4}", orig):
            prev = legacy_original_titles.get((vendor_id, art.url), "")
            if prev and re.search(r"[A-Za-z]{4}", prev):
                return prev
        return orig

    kinds: dict[tuple[str, str], str] = {}

    def kind_for(vendor_id: str, art: Article, title: str) -> str:
        key = (vendor_id, art.url)
        if key not in kinds:
            kinds[key] = article_news_kind(corpus_root, vendor_id, art.url, title,
                                            resolved_original_title(vendor_id, art))
        return kinds[key]
    bodies = _load_bodies_for_feed(corpus_feeds_dir)
    langs = news_lang_table() if lang_table is None else lang_table

    per_vendor: list[tuple[str, str, list[Article], list[str]]] = []
    skipped = 0
    for intel in intel_list:
        arts = _rss_articles(intel, today)
        skipped += len(intel.all_news_articles) - len(arts)
        if not arts:
            continue
        with ThreadPoolExecutor(max_workers=6) as pool:
            titles_zh = list(pool.map(article_title_zh, arts))
        per_vendor.append((_feed_name(intel), intel.vendor_id, arts, titles_zh))

    if clean_removed:
        present = {v.vendor_id for v in intel_list}
        for old in out_dir.glob("llm-news-*.xml"):
            name = old.name
            if name in ("llm-news-all.xml", "llm-news-all.en.xml"):
                continue
            body = name[len("llm-news-"):-len(".xml")]
            vid = body[:-3] if body.endswith(".en") else body
            if vid not in present:
                old.unlink()

    files = items = changed = 0

    # ---------- 中文侧 ----------
    merged: list[tuple[str, str, Article, str]] = []
    for brand, vid, arts, titles_zh in per_vendor:
        merged.extend((brand, vid, art, t) for art, t in zip(arts, titles_zh) if art.date and kind_for(vid, art, t) == "news")
    merged.sort(key=lambda row: row[2].date, reverse=True)
    seen: set[str] = set()
    picked: list[tuple[str, str, Article, str]] = []
    for row in merged:
        key = _article_key(row[2].url)
        if key in seen:
            continue
        seen.add(key)
        picked.append(row)
        if merged_limit and len(picked) >= merged_limit:
            break

    picked_en: list[tuple[str, str, Article, str]] = []

    def _emit_channel(fname: str, title: str, desc: str, self_url: str,
                      build_date: str, chan_lang: str, build_items, count_items: bool = True) -> None:
        """写一个 feed：先出全文版，超 RSS_SOFT_CAP 则整源降级重建成摘要版。

        `build_items(degrade: bool) -> list[str]` 由调用方给（决定条目怎么拼、
        降级时正文怎么截断）。合并流与单厂商流都走这里——体积上限对**所有** feed
        生效，不再是「单厂商不降级」（那条让大厂商流长到 2–3 MB 同样订不动）。
        """
        nonlocal files, items, changed
        items_xml = build_items(False)
        selected = fname in ("llm-news-all.xml", "llm-news-all.en.xml")
        text = _rss_channel(title, desc, items_xml, self_url, build_date, lang=chan_lang, selected=selected)
        if len(text.encode("utf-8")) > RSS_SOFT_CAP:
            items_xml = build_items(True)
            suffix = ("（正文降级为首段摘要 + 回源链接）" if chan_lang != "en"
                      else " (articles truncated to preview + link)")
            text = _rss_channel(title, desc + suffix, items_xml, self_url,
                                build_date, lang=chan_lang, selected=selected)
        files += 1
        if count_items:
            items += len(items_xml)
        changed += _rss_write(out_dir / fname, text)

    def _emit_merged(zh: bool) -> None:
        """合并流（中/英）生成，超 RSS_SOFT_CAP 自动降级为首段摘要 + 回源链接。"""
        rows = picked if zh else picked_en
        # A feed must be rewritten even if every recent item is an announcement.
        if not per_vendor:
            return

        def _build(degrade: bool) -> list[str]:
            out: list[str] = []
            for brand, vid, art, title_zh in rows:
                body = _body_html_for(art, vid, bodies, corpus_feeds_dir, "zh" if zh else "en")
                if degrade and body:
                    body = _summarize_html(body, art.url)
                if zh:
                    out.append(_rss_item(art, title_zh, brand,
                                        f"{base}/llm-news-{vid}.xml" if base else "",
                                        content_html=body, kind=kind_for(vid, art, title_zh),
                                        read_html=_rss_read_links(art, vid, corpus_root, site_base)))
                else:
                    out.append(_rss_item(art, title_zh, brand,
                                        f"{base}/llm-news-{vid}.en.xml" if base else "",
                                        lang="en", content_html=body, kind=kind_for(vid, art, title_zh),
                                        read_html=_rss_read_links(art, vid, corpus_root, site_base, lang="en")))
            return out

        if zh:
            title = "全部厂商 · 精选资讯"
            desc = (f"汇总 {len(per_vendor)} 家 LLM 厂商官方博客 / 更新日志的精选资讯，标题已汉化；服务公告和企业动态请订阅单厂商源。"
                    "官方没有 RSS 的厂商也在这里（由 free-llm-intel 定时巡检官方页面归档生成）。")
            fname = "llm-news-all.xml"
            chan_lang = "zh-cn"
        else:
            title = "All Vendors · Selected News"
            desc = ("Selected news from official blogs / changelogs of "
                    f"{len(per_vendor)} LLM vendors, kept in the source language. "
                    "Service and company notices are available in individual vendor feeds. Chinese-native articles are excluded here. "
                    "Generated by free-llm-intel.")
            fname = "llm-news-all.en.xml"
            chan_lang = "en"
        self_url = f"{base}/{fname}" if base else ""
        _emit_channel(fname, title, desc, self_url, rows[0][2].date if rows else "", chan_lang,
                      _build, count_items=zh)

    _emit_merged(zh=True)

    # Individual selected feeds support OPML without generating one feed per user.
    # Reuse summaries + canonical reading links rather than duplicating all full bodies.
    selected_dir = out_dir / "selected"
    selected_dir.mkdir(exist_ok=True)
    selected_names: set[str] = set()

    def _emit_selected_vendor(brand: str, vid: str, pairs: list[tuple[Article, str]], lang: str) -> None:
        suffix = ".en.xml" if lang == "en" else ".xml"
        name = f"llm-news-{vid}{suffix}"
        selected_names.add(name)
        eligible = [(a, t) for a, t in pairs if kind_for(vid, a, t) == "news"]
        cut = eligible[:vendor_limit] if vendor_limit else eligible
        def _build(_degrade: bool) -> list[str]:
            result = []
            for a, t in cut:
                html = _body_html_for(a, vid, bodies, corpus_feeds_dir, lang)
                preview = _summarize_html(html, a.url) if html else ""
                result.append(_rss_item(a, t, lang=lang, kind="news", content_html=preview,
                                        read_html=_rss_read_links(a, vid, corpus_root, site_base, lang=lang)))
            return result
        title = f"{brand} · {'Selected News (English)' if lang == 'en' else '精选资讯'}"
        desc = ("Selected official news, with summaries and reading links; excludes service and company notices."
                if lang == "en" else "仅收录该厂商精选资讯；摘要、站内全文及原文链接，不含服务公告和企业动态。")
        _emit_channel(f"selected/{name}", title, desc, f"{base}/selected/{name}" if base else "",
                      next((a.date for a, _t in cut if a.date), ""), "en" if lang == "en" else "zh-cn", _build, count_items=(lang == "zh"))

    for brand, vendor_id, arts, titles_zh in per_vendor:
        cut = arts[:vendor_limit] if vendor_limit else arts
        cut_zh = titles_zh[:vendor_limit] if vendor_limit else titles_zh

        def _build(degrade: bool, cut=cut, cut_zh=cut_zh, vendor_id=vendor_id) -> list[str]:
            out: list[str] = []
            for art, t in zip(cut, cut_zh):
                body = _body_html_for(art, vendor_id, bodies, corpus_feeds_dir, "zh")
                if degrade and body:
                    body = _summarize_html(body, art.url)
                out.append(_rss_item(art, t, content_html=body, kind=kind_for(vendor_id, art, t),
                                     read_html=_rss_read_links(art, vendor_id, corpus_root, site_base)))
            return out

        _emit_channel(
            f"llm-news-{vendor_id}.xml",
            f"{brand} · 官方动态",
            f"{brand} 官方博客 / 更新日志归档（{vendor_scope_text(vendor_limit)}，"
            f"共 {len(cut)} 篇，标题汉化），由 free-llm-intel 定时巡检官方页面生成。",
            f"{base}/llm-news-{vendor_id}.xml" if base else "",
            arts[0].date, "zh-cn", _build)
        _emit_selected_vendor(brand, vendor_id, list(zip(arts, titles_zh)), "zh")

    # ---------- 英文侧 ----------
    merged_en: list[tuple[str, str, Article, str]] = []
    has_eligible_en = False
    for brand, vid, arts, titles_zh in per_vendor:
        for art, t in zip(arts, titles_zh):
            if not art.date or not _english_eligible(art, bodies, vid, langs):
                continue
            has_eligible_en = True
            if kind_for(vid, art, t) == "news":
                merged_en.append((brand, vid, art, t))
    merged_en.sort(key=lambda row: row[2].date, reverse=True)
    seen_en: set[str] = set()
    picked_en: list[tuple[str, str, Article, str]] = []
    for row in merged_en:
        key = _article_key(row[2].url)
        if key in seen_en:
            continue
        seen_en.add(key)
        picked_en.append(row)
        if merged_limit and len(picked_en) >= merged_limit:
            break
    if has_eligible_en:
        _emit_merged(zh=False)

    # 每厂商英文 feed；全无英文正文则跳过
    vendor_en_emitted: set[str] = set()
    for brand, vendor_id, arts, titles_zh in per_vendor:
        pairs = [(a, t) for a, t in zip(arts, titles_zh)
                 if _english_eligible(a, bodies, vendor_id, langs)]
        if not pairs:
            continue
        cut = pairs[:vendor_limit] if vendor_limit else pairs

        def _build(degrade: bool, cut=cut, vendor_id=vendor_id) -> list[str]:
            out: list[str] = []
            for a, t in cut:
                body = _body_html_for(a, vendor_id, bodies, corpus_feeds_dir, "en")
                if degrade and body:
                    body = _summarize_html(body, a.url)
                out.append(_rss_item(a, t, lang="en", content_html=body, kind=kind_for(vendor_id, a, t),
                                     read_html=_rss_read_links(a, vendor_id, corpus_root, site_base, lang="en")))
            return out

        vendor_en_emitted.add(vendor_id)
        _emit_channel(
            f"llm-news-{vendor_id}.en.xml",
            f"{brand} · News (English)",
            f"{brand} official blog / changelog in English "
            f"({vendor_scope_text(vendor_limit)}, {len(cut)} items). "
            "Generated by free-llm-intel.",
            f"{base}/llm-news-{vendor_id}.en.xml" if base else "",
            pairs[0][0].date, "en", _build, count_items=False)
        _emit_selected_vendor(brand, vendor_id, pairs, "en")

    # 本轮这一家已经没有英文正文了，就把它上一轮的 `.en.xml` 收掉。
    # 不这么做会留下「文件还在、没人再写」的僵尸源：`write_opml` 按**文件是否存在**
    # 决定列不列英文镜像，于是 OPML 继续把一份永远不再更新的旧快照指给读者
    # （实测三家厂商的英文镜像正文被判定为整页复制后，vendors.json 已经不再引用，
    # OPML 里却还挂着）。只动本轮参与统计的厂商，`--only` 局部跑不会牵连别人。
    if clean_removed:
        for _b, vid, _a, _t in per_vendor:
            if vid in vendor_en_emitted:
                continue
            stale = out_dir / f"llm-news-{vid}.en.xml"
            if stale.is_file():
                stale.unlink()

    if clean_removed:
        for old in selected_dir.glob("llm-news-*.xml"):
            if old.name not in selected_names:
                old.unlink()

    # ---------- vendors.json 索引 ----------
    _ordered = sorted(
        (
            {
                "id": vendor_id,
                "brand": brand,
                "feed": f"{base}/llm-news-{vendor_id}.xml" if base
                        else f"llm-news-{vendor_id}.xml",
                "feed_selected": f"{base}/selected/llm-news-{vendor_id}.xml" if base else f"selected/llm-news-{vendor_id}.xml",
                "feed_selected_en": (f"{base}/selected/llm-news-{vendor_id}.en.xml" if base else f"selected/llm-news-{vendor_id}.en.xml") if vendor_id in vendor_en_emitted else "",
                "feed_en": (f"{base}/llm-news-{vendor_id}.en.xml" if base
                            else f"llm-news-{vendor_id}.en.xml")
                         if vendor_id in vendor_en_emitted else "",
                "articles": len(arts),
                "latest": next((a.date for a in arts if a.date), ""),
            }
            for brand, vendor_id, arts, _t in per_vendor
        ),
        key=lambda v: (vendor_rank_index(v["id"]), v["id"]),
    )
    changed += _write_json(out_dir / "vendors.json", {
        "vendors": [{**item, "rank": i} for i, item in enumerate(_ordered)]
    })

    # 4) 全量文章索引：供浏览页列出**全部**条目，不受合并流收录上限约束。
    #    合并流是给**订阅者**的：全量条目喂给阅读器，每次轮询都要重下重解析，
    #    而不少阅读器有体积上限 —— 所以「feed 限量、页面全量」。
    #    只放浏览必需的字段，不带描述，明显小于同条数的 XML。
    #    原文列（`original_title`）是**原文标题**（与汉化标题不同时才有值），页面用它做
    #    副标题 —— feed 里那一栏来自 `<description>`，索引不带 description，所以单独带上，
    #    免得页面功能倒退。
    #    标题用汉化后的 `titles_zh` 且**不截断**（feed 里按 RSS_TITLE_MAX 截断是为了
    #    列表可读，页面上可以完整显示）。
    #    `slug` = `fulltext.url_hash(url)`（12 字符），前端 reader 用它拼
    #    `articles/<vendor>/<slug>.md` 就地读全文（见 CONTRIBUTING.md「订阅与阅读」）；
    #    与 bodies.json 里的 slug 同一份实现，避免 normalize/hash 两处漂移。
    index_rows: list[list[str]] = []
    import fulltext as _ft
    # 正文可读性（浏览页「读全文」按钮的判据）。三态：
    #   "1" 磁盘上已有中文或英文正文 → 一定能读
    #   "0" ledger 已判定抓不到（fetch_failed / index_page）→ 一定读不出来，别给按钮
    #   ""  还没轮到正文步骤（新收录、或仍在待译）→ 照旧给按钮，让它去试
    # 只藏「已知打不开」的，不提前藏「还没抓」的：否则新文章当天永远点不开。
    def _readable(vendor_id: str, url: str, langs: str) -> str:
        if langs:
            return "1"
        rec = bodies.get(_ft.bodies_key(vendor_id, url))
        if rec and rec.get("en_status") in UNREADABLE_STATUSES:
            return "0"
        return ""

    for _brand, vendor_id, arts, titles_zh in per_vendor:
        for art, t in zip(arts, titles_zh):
            orig = resolved_original_title(vendor_id, art)
            slug = _ft.url_hash(art.url)
            langs = body_langs(corpus_root, vendor_id, slug)
            index_rows.append([t, art.url, vendor_id, art.date,
                               orig if orig != t.strip() else "",
                               slug, _readable(vendor_id, art.url, langs), langs,
                               # `link` 追加在**最后**一列：前八列的位置被页面按
                               # 下标取（readable / langs / slug），插中间会整体错位。
                               # 与 url 不同才写，空串表示「链接就是 url」。
                               art.link if art.link and art.link != art.url else "",
                               kind_for(vendor_id, art, t)])
    # 有日期的按日期倒序在前，无日期的排后（与页面/feed 的排序约定一致）。
    # sort 稳定 + 输入顺序确定 → 同样内容每次产出的字节一致，`_write_json` 才不会误判「变了」。
    dated_rows = sorted((r for r in index_rows if r[3]), key=lambda r: r[3], reverse=True)
    undated_rows = [r for r in index_rows if not r[3]]
    index_rows = dated_rows + undated_rows
    files += 1
    changed += _write_json(out_dir / "articles.json", {
        "fields": ["title", "url", "vendor", "date", "original_title", "slug",
                   "readable", "langs", "link", "kind"],
        "count": len(index_rows),
        "articles": index_rows,
    })
    return files, items, changed, skipped


# ---------------------------------------------------------------------------
# 情报变更日志：AI 核查采纳的「前值 → 后值」历史（最新在前，逐日追加，保留完整证据）
# ---------------------------------------------------------------------------

CHANGELOG_MD = "llm-intel-changelog.md"


def _changelog_fmt(value) -> str:
    """档案字段值 → 日志一行的完整字符串，共同上下文由浏览页折叠。"""
    if value is None:
        return "（原无此项）"
    if isinstance(value, (list, tuple)):
        text = "、".join(str(v) for v in value)
    elif isinstance(value, dict):
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value)
    return " ".join(text.split())


def append_intel_changelog(path: Path, run_date: str, entries: list[dict], *, batch=None) -> int:
    """把本批采纳的变化写进变更日志：同日并入同一日块，新日块置顶。

    entries: [{vendor_id, brand, summary, diffs: [(field, 前值串, 后值串), ...]}]
    （前值由调用方在**应用补丁前**取生效档案格式化，后值取 patch.fields。）
    """
    header = ("# 情报变更日志\n\n"
              "> **产物**（逐日追加）：AI 核查每日采纳的免费额度事实变化，"
              "带前值 → 后值，最新在前。\n"
              "> 保留完整事实历史，周报和月报引用不随 RSS 展示上限裁剪；人工修订请直接改本文件"
              "（格式合法的改动会随重写保留）。\n")
    try:
        existing = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        existing = ""
    tail = existing[existing.find("\n## "):] if "\n## " in existing else ""
    day_blocks: list[list[str]] = []   # 每块 = [日期, *行]
    for b in re.split(r"(?m)^## ", tail)[1:]:
        lines = b.rstrip("\n").splitlines()
        day_blocks.append([lines[0].strip(), *lines[1:]])
    chunks: list[str] = []
    for e in entries:
        chunks.append(f"### {e['brand']}（`{e['vendor_id']}`）")
        chunks.append(f"- 摘要：{e['summary']}")
        diffs = []
        for field, old, new in e["diffs"]:
            # 保留字段内箭头的可读性，同时给改前 / 改后分隔符留出唯一匹配。
            old = old.replace(" → ", "\u00a0→\u00a0")
            new = new.replace(" → ", "\u00a0→\u00a0")
            change = f"{old} → {new}"
            diffs.append((field, change))
            chunks.append(f"- `{field}`：{change}")
        annotation = intel_events.metadata_line(
            {**e, "date": run_date, "diffs": diffs}, e.get("events", []), e.get("evidence", []))
        if annotation:
            chunks.append(annotation)
    idx = next((i for i, blk in enumerate(day_blocks)
                if blk[0] == run_date), None)
    if idx is None:
        day_blocks.insert(0, [run_date, *chunks])
    else:
        # 同日重跑（CI 手动重跑 / 本地 --review-apply 两次）会把同一批变化再追加一遍，
        # 变更日志出现重复厂商块、变化流出现重复 guid（阅读器会当两条新消息推给用户）。
        # 只去「逐字相同」的块：同日对同一厂商的**再次**真实变更（后值不同）照常追加。
        def _vendor_blocks(lines: list[str]) -> set[str]:
            blocks: list[list[str]] = []
            for line in lines:
                if line.startswith("### "):
                    blocks.append([line])
                elif blocks:
                    blocks[-1].append(line)
            return {"\n".join(line for line in b if not line.startswith(intel_events.PREFIX)).strip()
                    for b in blocks}

        existing_blocks = _vendor_blocks(day_blocks[idx][1:])
        deduped: list[str] = []
        for chunk in re.split(r"(?m)^(?=### )", "\n".join(chunks)):
            key = "\n".join(line for line in chunk.splitlines()
                            if not line.startswith(intel_events.PREFIX)).strip()
            if key and key in existing_blocks:
                continue
            deduped.append(chunk)
        day_blocks[idx].extend(
            "".join(deduped).splitlines() if any(c.strip() for c in deduped) else [])
    # A closed digest references these immutable day/vendor identities.
    # Cap the derived RSS, never the evidence ledger that it is based on.
    body = "".join(f"\n## {blk[0]}\n" + "".join(l + "\n" for l in blk[1:])
                   for blk in day_blocks)
    if batch is None:
        _atomic_write_text(path, header + body)
    else:
        batch.put(path, header + body)
    return len(entries)


# ---------------------------------------------------------------------------
# 模型发布雷达：从动态归档标题抽**第一方原厂** (厂商, 模型, 日期) 事件（宁可漏不可错）
# ---------------------------------------------------------------------------

#: 纯托管 / 推理云 / 聚合网关 / 基础设施厂商：只做第三方模型上架，不产出原厂发布。
THIRD_PARTY_HOST_VENDORS = frozenset({
    "together_ai", "deepinfra", "siliconflow", "streamlake",
    "cloudflare_workers_ai", "groq", "fireworks_ai", "openrouter",
    "cerebras", "modular_cloud", "anyscale", "inference_net",
})

#: 已知模型原厂及其自有模型家族前缀（大小写不敏感，仅在 token 开头匹配）。
#: 混合型厂商（如 Mistral Cloud 也会发 GLM-5.4、Bedrock 会发 Claude/Kimi、
#: Hugging Face 会发社区客座博客）必须靠本表收口，只保留自家模型。
FIRST_PARTY_MODEL_FAMILIES: dict[str, re.Pattern[str]] = {
    vid: re.compile(rf"^(?:{'|'.join(pats)})", re.I)
    for vid, pats in {
        "openai": (r"GPT\b", r"GPT-", r"o[134](?:\b|-)", r"Sora\b",
                   r"DALL[·-]E\b", r"Whisper\b", r"ChatGPT\s+Images\b", r"Images\s+\d"),
        "anthropic": (r"Claude\b",),
        "google_gemini": (r"Gemini\b", r"Gemma\b", r"Genie\b", r"Veo\b",
                          r"Imagen\b", r"Lyria\b", r"Nano\s+Banana\b"),
        "deepseek": (r"DeepSeek", r"V[34](?:-|\b)", r"R1(?:-|\b)"),
        "aliyun_qwen": (r"Qwen", r"QwQ", r"QVQ", r"Wan\b"),
        "zhipu_glm": (r"GLM\b", r"GLM-", r"CogVideo", r"CogView", r"AutoGLM"),
        "moonshot_kimi": (r"Kimi\b",),
        "xai_grok": (r"Grok\b",),
        "minimax": (r"MiniMax", r"Hailuo", r"Music-\d", r"ABAB"),
        "mistral": (r"Mistral\b", r"Mixtral\b", r"Codestral\b", r"Devstral\b",
                    r"Pixtral\b", r"Ministral\b", r"Voxtral\b", r"Magistral\b",
                    r"Mathstral\b", r"Clipstral\b", r"Timestral\b"),
        "xiaomi_mimo": (r"MiMo",),
        "tencent_hunyuan": (r"Hunyuan", r"Hy(?:\d|\s+Image|-MT)"),
        "cohere": (r"Command\b", r"Embed\b", r"Rerank\b", r"Aya\b"),
        "sensetime_sensenova": (r"SenseNova",),
        "meta_llama": (r"Llama\b",),
        "longcat_meituan": (r"LongCat",),
        "inception_labs": (r"Mercury\b",),
        "ai21_labs": (r"Jamba",),
        "jina_ai": (r"jina[- ]",),
        "poolside": (r"Laguna\b", r"Malibu\b"),
        "huggingface": (r"SmolLM", r"SmolVLM", r"Smol2", r"Idefics",
                        r"StarCoder", r"Zephyr"),
        "aws_bedrock": (r"(?:Amazon\s+)?Nova\b", r"(?:Amazon\s+)?Titan\b"),
    }.items()
}

_HF_BLOG_ORG_RE = re.compile(r"huggingface\.co/blog/([^/]+)/[^/]+", re.I)
_HF_FIRST_PARTY_ORGS = frozenset({
    "huggingface", "huggingfacetb", "huggingfaceh4", "huggingfacem4",
})

#: 明确不是「新模型发布」的标题：弃用 / 下线 / 限速 / 第三方平台上线 / 硬件工具基准。
_RADAR_EXCLUDE_TITLE_RE = re.compile(
    r"弃用|下线|停服|停用|deprecat|retire|sunset|速率限制|限速"
    r"|现已在.{1,30}(?:上线|提供|可用)|(?:已)?(?:上线|登陆)\s*(?:Workers AI|Bedrock|Mistral Cloud|Together|DeepInfra|OpenRouter|Arena|Azure)"
    r"|(?:now )?available on (?:Amazon Bedrock|AWS|Mistral Cloud|Together|DeepInfra|Workers AI|Groq|Fireworks|OpenRouter|Vertex|Azure)"
    r"|on (?:Amazon Bedrock|AWS|Mistral Cloud|Together AI|DeepInfra|Azure Foundry)"
    r"|VR Glasses|API CLI|Dashboard|仪表板|语音混音|语音编辑|Voice remixing|Voice editing"
    r"|Access update|访问更新|存储功能|评测基准|benchmark|leaderboard"
    r"|malware|恶意软件|threat actor|for Teachers|K-12|隐式缓存|implicit caching|关联计费|linked billing"
    r"|技术内幕|under the hood|deep dive|年度最佳发明|Best Inventions",
    re.I,
)

#: 竞品对比分句：截掉「超越 GPT-X / vs X」后半段，防止把竞品名抽成自家发布。
_RADAR_COMPETITOR_SPLIT_RE = re.compile(
    r"(?:超越|优于|对比|对标|\bvs\.?\b|outperforms?|beats?|surpass(?:es|ing)?)",
    re.I,
)

_RADAR_VARIANT_WORDS = (
    r"Pro|Max|Mini|Nano|Flash|Lite|Ultra|Turbo|Plus|Fast|Live|Omni|"
    r"Think|Thinking|Reasoning|Preview|Exp|Coder|Vision|Audio|Voice|"
    r"TTS|ASR|OCR|Embed|Image|Video|Instruct|Chat|Base|Next|Spark|Codex|"
    r"Neon|Carbon|Hydrogen|Argon|Astra|Sol|Terra|Luna|Bot|Decision|"
    r"Transcribe|Robotics|ER|Edit|Clone|Super|Small|Medium|Large|Loop|Standard"
)

#: A 类：`model-id：描述` 结构（更新日志页逐行「新模型上架」的形态）
_RADAR_STRUCT_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+._/-]{1,48})[：:]")
#: B 类：含发布动词的标题里的「品牌词串 + 版本号」token
_RADAR_VERB_RE = re.compile(
    r"发布|上线|推出|新增|添加|登陆|正式版|预览版"
    r"|introducing|now available|released|launches|general availability|\(GA\)",
    re.I,
)
_RADAR_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])((?:[A-Z][A-Za-z0-9·]*|mimo|qwen|jina|gemini|glm)"
    r"(?:[ \-](?!and\b|or\b|with\b|for\b|of\b|the\b|to\b|in\b|on\b|from\b)[A-Za-z0-9·]+){0,2}"
    r"[ \-]?[Vv]?\d+(?:\.\d+){0,3}(?:[BMKTVx](?![A-Za-z]))?(?:[-][A-Za-z0-9.]+)*"
    rf"(?:[ \-]+(?i:{_RADAR_VARIANT_WORDS})(?![A-Za-z])){{0,2}})"
)
#: 无版本号但带明确模态/系列尾词的原厂模型（如 Mistral Multimodal Embed / GLM-Image）
_RADAR_NAMED_MODEL_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9·-]*(?:[ \-][A-Za-z][A-Za-z0-9·-]*){0,2}"
    r"(?:[ \-](?:Multimodal[ \-]+Embed|Embed|Voice|Image|OCR|TTS|ASR|TTS-Clone|Timestral|Voxtral))\b)",
    re.I,
)
#: 公司 / 活动名前缀：型号常挂在它们后面（「Google Gemma 4」的型号是 Gemma 4）
_RADAR_STRIP_PREFIXES = ("Google ", "NVIDIA ", "Meta ", "Microsoft ", "Amazon ",
                         "OpenAI ", "IBM ", "Apple ")
#: 英文标题里的发布引导词，绝不能落在型号开头（「Introducing GPT-X」→ GPT-X）
_RADAR_INTRO_HEADS = {"Introducing", "Announcing", "Meet", "Launching",
                      "Releasing", "Released", "Release", "Adding",
                      "Now", "Say", "Unveiling", "Presenting"}
_RADAR_MONTH_DATE_RE = re.compile(
    r"^(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+\d{1,2}$",
    re.I,
)
_RADAR_NOISE_CODES = frozenset({"a2a", "k-12", "i2v", "t2v", "a4b"})


def _radar_clean(token: str) -> str:
    # 去掉抓站粘在标题末尾的 Read story / Read the blog 噪声
    token = re.sub(r"(?:Read\s+(?:the\s+)?(?:story|blog))$", "", token, flags=re.I).strip()
    for p in _RADAR_STRIP_PREFIXES:
        if token.startswith(p):
            token = token[len(p):]
    words = token.split()
    while words and words[0].title() in _RADAR_INTRO_HEADS:
        words = words[1:]
    return " ".join(words).strip(" -_.+")


def _radar_bad_model(token: str) -> bool:
    """排除裸年份会议名、英文月日、以及非模型缩写。"""
    if token.lower() in _RADAR_NOISE_CODES:
        return True
    if _RADAR_MONTH_DATE_RE.match(token):
        return True
    if re.search(r"(?:^|[ \-])(?:19|20)\d\d(?:$|[ \-]|\b)", token):
        return "." not in token
    return False


def _radar_first_party_ok(model: str, vendor_id: str) -> bool:
    """校验抽出的型号归属该厂商自有模型家族（未知测试厂商跳过家族白名单）。"""
    if vendor_id in THIRD_PARTY_HOST_VENDORS:
        return False
    pat = FIRST_PARTY_MODEL_FAMILIES.get(vendor_id)
    if pat is None:
        return True
    return bool(pat.match(model))


def _radar_models_from_title(title: str, vendor_id: str = "", url: str = "") -> list[str]:
    """从单条标题抽第一方原厂发布型号；A 类命中即止（A 优先，避免同行 B 类重复）。"""
    if vendor_id in THIRD_PARTY_HOST_VENDORS:
        return []
    if vendor_id == "huggingface" and url:
        m_hf = _HF_BLOG_ORG_RE.search(url)
        if m_hf and m_hf.group(1).lower() not in _HF_FIRST_PARTY_ORGS:
            return []
    cleaned = re.sub(r"^\d{4}-\d{1,2}-\d{1,2}\s+", "", title or "").strip()
    cleaned = re.sub(r"Read\s+(?:the\s+)?(?:story|blog)\s*$", "", cleaned, flags=re.I).strip()
    if not cleaned or _RADAR_EXCLUDE_TITLE_RE.search(cleaned):
        return []
    # 截掉竞品对比分句，避免把「超越 GPT-6-Astra」算成自家发布
    cleaned = _RADAR_COMPETITOR_SPLIT_RE.split(cleaned, maxsplit=1)[0].strip()
    if not cleaned:
        return []

    is_known_lab = vendor_id in FIRST_PARTY_MODEL_FAMILIES
    m = _RADAR_STRUCT_RE.match(cleaned)
    if m and any(c.isdigit() for c in m.group(1)):
        model = m.group(1).rstrip("-_.:")
        if not _radar_bad_model(model) and _radar_first_party_ok(model, vendor_id):
            return [model]

    # 裸标题（无发布动词）：仅限纯型号名（Kimi K3.1 Pro / MiniMax M4 / Voxtral 3）
    # 或「型号：短描述」形态（Hy4 flash：日常工作的极致性价比模型），不抓普通文章。
    pure_model = bool(is_known_lab and len(cleaned) <= 45
                      and re.fullmatch(r"[A-Za-z0-9·._/ -]+", cleaned))
    colon_model = False
    if is_known_lab:
        m_col = re.match(r"^([A-Za-z][A-Za-z0-9· ._-]{2,40})[：:]", cleaned)
        if m_col and _radar_first_party_ok(m_col.group(1), vendor_id):
            colon_model = not re.search(
                r"研究|research|指南|guide|tutorial|安全|safety|对齐|alignment|系统卡|system card",
                cleaned, re.I)
    bare_model = pure_model or colon_model
    has_verb = bool(_RADAR_VERB_RE.search(cleaned))
    if not has_verb and not bare_model:
        return []

    out: list[str] = []
    seen_tok: set[str] = set()
    for tm in _RADAR_TOKEN_RE.finditer(cleaned):
        raw = tm.group(1)
        # 未知厂商（含单测夹具）要求首字母大写开头，避免普通英文词误抽
        if not is_known_lab and not raw[0].isupper():
            continue
        tok = _radar_clean(raw)
        if len(tok) < 3 or not any(c.isdigit() for c in tok):
            continue
        if _radar_bad_model(tok) or not _radar_first_party_ok(tok, vendor_id):
            continue
        key = re.sub(r"[ \-]+", " ", tok.lower())
        if key not in seen_tok:
            seen_tok.add(key)
            out.append(tok)

    # 仅在没抽到带版本号型号且明确有发布动词时，补抓无版本号的原厂命名模型（如 Mistral Multimodal Embed）
    if not out and is_known_lab and has_verb:
        for tm in _RADAR_NAMED_MODEL_RE.finditer(cleaned):
            tok = _radar_clean(tm.group(1))
            if len(tok) < 4 or _radar_bad_model(tok) or not _radar_first_party_ok(tok, vendor_id):
                continue
            key = re.sub(r"[ \-]+", " ", tok.lower())
            if key not in seen_tok:
                seen_tok.add(key)
                out.append(tok)
    return out


def extract_model_releases(intel_list: list["VendorIntel"]) -> list[dict]:
    """全量归档标题 → 按日期倒序的第一方原厂模型发布事件（时间正序去重，保住首发）。"""
    candidates: list[tuple[str, str, str, VendorIntel, Article]] = []
    for intel in intel_list:
        if intel.vendor_id in THIRD_PARTY_HOST_VENDORS:
            continue
        for art in intel.all_news_articles:
            if not art.date:
                continue
            candidates.append((art.date, intel.vendor_id, "#" in art.url, _article_key(art.url), intel, art))
    # 时间正序去重：同型号保留**首次发布**记录，且同日优先直链而非 #锚点行。
    candidates.sort(key=lambda row: (row[0], row[1], row[2], row[3]))

    events: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for day, vid, _is_anchor, _ukey, intel, art in candidates:
        models = _radar_models_from_title(art.title, vid, art.url)
        if not models:
            alt = (art.zh_title or art.display_title or "").strip()
            if alt and alt != art.title:
                models = _radar_models_from_title(alt, vid, art.url)
        for model in models:
            key = (vid, re.sub(r"[ \-]+", " ", model.lower()))
            if key in seen:
                continue
            seen.add(key)
            events.append({"date": day, "vendor_id": vid,
                           "brand": _feed_name(intel), "model": model,
                           "url": art.url, "title": article_title_zh(art)})
    events.sort(key=lambda e: (e["date"], e["vendor_id"], e["model"]), reverse=True)
    return events


def write_model_releases(path: Path, events: list[dict]) -> bool:
    """模型发布雷达索引（无时间戳：输入不变产物字节不变）。"""
    payload = json.dumps({
        "fields": ["date", "vendor", "brand", "model", "title", "url"],
        "count": len(events),
        "releases": [[e["date"], e["vendor_id"], e["brand"], e["model"],
                      e["title"], e["url"]] for e in events],
    }, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if payload == old:
        return False
    _atomic_write_text(path, payload)
    return True


#: 「新活动 / 新额度」变化流的订阅源文件名（docs/feeds/ 下随 Pages 发布）
INTEL_CHANGES_FEED = "llm-intel-changes.xml"
INTEL_CHANGES_LIMIT = 250


def parse_intel_changelog(text: str) -> list[dict]:
    """变更日志 Markdown → 结构化条目（喂给额度变化流）。

    与 append_intel_changelog 的写法严格对齐：日块 `## 日期`、厂商块
    ``### 品牌（`vid`）``、`- 摘要：`、``- `字段`：前值 → 后值``。
    容忍手工编辑产生的缺块（缺摘要 / 缺字段行）；厂商块必须落在某个日块之下，
    出现在首个 `## 日期` 之前的块会被整块跳过。
    """
    entries: list[dict] = []
    day = ""
    cur: dict | None = None
    annotation = ""

    def finish():
        if cur is not None:
            if annotation:
                meta = intel_events.parse_metadata(cur, annotation)
                if meta:
                    cur["event_metadata"] = meta
            entries.append(cur)

    for line in text.splitlines():
        m = re.match(r"^## (\d{4}-\d{2}-\d{2})", line)
        if m:
            day = m.group(1)
            continue
        m = re.match(r"^### (.+?)（`([^`]+)`）", line)
        if m and day:
            finish()
            annotation = ""
            cur = {"date": day, "brand": m.group(1), "vendor_id": m.group(2),
                   "summary": "", "diffs": []}
            continue
        if cur is None:
            continue
        if line.startswith(intel_events.PREFIX):
            annotation = line if not annotation else "invalid duplicate annotation"
        elif line.startswith("- 摘要："):
            cur["summary"] = line.removeprefix("- 摘要：").strip()
        else:
            m = re.match(r"^- `([^`]+)`：(.*)$", line)
            if m:
                cur["diffs"].append((m.group(1), m.group(2)))
    finish()
    return entries


def vendor_anchor(idx: int, prof: dict) -> str:
    """README 厂商档案的 GitHub 锚点（与攻略跳转链接同一套 slug 规则）。"""
    return _gh_slug(f"{idx}. {prof.get('display_name', '')}")


#: Part 编号口径与 README 章节标题一致（国内 1 / 国际 2 / 云 3 / 工具 4）
_PART_BY_CATEGORY = {"domestic": 1, "international": 2, "cloud": 3, "tools": 4}


def verified_english_summary(translations: dict, vendor_id: str, source: str) -> str:
    """Use a local precision translation only while its exact source still matches."""
    entry = translations.get(vendor_id)
    if not isinstance(entry, dict) or not source or entry.get("source") != source:
        return ""
    en = entry.get("en")
    return en.strip() if valid_short_summary(source, en) else ""


def recurring_source_sha(row: dict) -> str:
    """Bind scoped recurring summaries to the currently effective offer facts."""
    import hashlib
    fields = ("tiers", "summary", "free_quota", "validity", "preconditions",
              "free_models", "tier_caveats", "promotions", "no_card", "signup", "openai_compat")
    raw = json.dumps({key: row.get(key) for key in fields}, ensure_ascii=False,
                     sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verified_recurring_summary(translations: dict, row: dict) -> dict:
    saved = translations.get(row["id"])
    entry = saved.get("recurring", {}) if isinstance(saved, dict) else {}
    if (not set(row.get("tiers") or ()) & {"permanent", "recurring"}
            or not isinstance(entry, dict) or entry.get("source_sha256") != recurring_source_sha(row)):
        return {}
    # Legacy entries lack quotes. The daily gate limits this fallback to
    # entries already effective at the base commit.
    if "quote" in entry and not valid_recurring(row, entry):
        return {}
    if all(isinstance(entry.get(k), str) and entry[k].strip() for k in ("zh", "en")):
        return {k: entry[k].strip() for k in ("zh", "en")}
    return {}


def build_quotas_payload(vendors: list[dict], reviews: dict[str, str]) -> dict:
    """「免费额度与活动一览」的机读版（quotas.json）：README Part 1–4 的结构化镜像。

    存在理由：情报本体此前只有 Markdown 出口，脚本 / 浏览页无法消费。
    数据源是 **yaml 厂商全集 + 生效档案**（含 AI overlay），而不是当轮抓取结果：
    `--rebuild-only`、`--only` 与本地核查应用后重建出的 intel_list 只含有博客归档的厂商，
    跟着它走会让一览凭空少掉一批厂商、序号与锚点一起错位（2026-09 实测产物在
    全集数与那个子集之间来回抖）。序号取全集桶序，与全量巡检写出的 README 章节编号一致。
    `reviewed` 取例行复查日期，让机器读者也能判断「这条情报多久没核过了」。
    确定性：无时间戳、键序固定。
    """
    summary_path = Path(__file__).with_name("free_api_summaries_en.json")
    english_summaries = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else {}
    pairs = [(vendor, sanitize_profile_view(
                       get_provider_profile(vendor.get("id", "unknown"),
                                           vendor.get("brand", ""),
                                           vendor.get("homepage", ""))))
             for vendor in vendors]
    rows = []
    for idx, (vendor, prof) in enumerate(bucket_by_readme_order(pairs), 1):
        vid = vendor.get("id", "unknown")
        meta = get_guide_meta(vid)
        profile_updated, evidence_urls = get_profile_evidence(vid)
        rows.append({
            "rank": idx,
            "id": vid,
            "name": prof.get("display_name", vendor.get("brand", vid)),
            "part": _PART_BY_CATEGORY.get(prof.get("category", "domestic"), 0),
            "homepage": vendor.get("homepage", ""),
            "anchor": vendor_anchor(idx, prof),
            **({"merged_vendors": prof["merged_vendors"]} if prof.get("merged_vendors") else {}),
            "signup": meta.get("signup", ""),
            "tiers": meta.get("tiers", []),
            "model_api": meta.get("model_api") is True,
            "summary": meta.get("short", ""),
            "summary_en": verified_english_summary(english_summaries, vid, meta.get("short", "")),
            "no_card": meta.get("no_card") is True,
            "in_guide": bool(meta.get("tiers")),
            "free_quota": prof.get("free_quota", ""),
            "validity": prof.get("validity", ""),
            "free_models": prof.get("free_models", []),
            "tier_caveats": prof.get("tier_caveats", []),
            "preconditions": prof.get("preconditions", ""),
            "promotions": prof.get("promotions", ""),
            "openai_compat": prof.get("openai_compat"),
            "links": prof.get("links", []),
            "reviewed": reviews.get(vid, ""),
            "profile_updated": profile_updated,
            "evidence_urls": evidence_urls,
        })
    for row in rows:
        scoped = verified_recurring_summary(english_summaries, row)
        if scoped:
            row["recurring_summary"] = scoped
    return {"count": len(rows), "vendors": rows}


def write_intel_changes_feed(out_dir: Path, changelog_text: str,
                             base_url: str = "",
                             anchors: dict[str, str] | None = None) -> int:
    """额度 / 活动变化流（RSS）：读者订阅它来知道「哪家的免费政策刚变了」。

    只收录 **额度/活动变化**——`llm-intel-changelog.md` 里 AI 采纳的前值 → 后值。
    模型发布雷达（新模型上架）不再进这条流：绝大多数本就重复出现在厂商动态订阅流
    （llm-news-all），雷达全量另存 model-releases.json。变化流名副其实只讲「额度变了」。
    变化日志在 CI 首次采纳前不存在是常态，此时这条流不产出（无条目即不写文件）。
    确定性产物：lastBuildDate 取最新事件日期（同其余自建源）。
    返回收录条数。
    """
    entries = sorted(parse_intel_changelog(changelog_text), key=lambda e: e["date"], reverse=True)[:INTEL_CHANGES_LIMIT]
    items: list[dict] = []  # {date,kind,vendor,brand,title,text,url,guid}
    for e in entries:
        anchor = (anchors or {}).get(e["vendor_id"], "")
        items.append({
            "date": e["date"], "kind": "quota", "vendor": e["vendor_id"],
            "brand": e["brand"],
            "title": f"额度变化 · {e['brand']}：{e['summary'] or '（无摘要）'}",
            "text": "\n".join(f"{f}：{change}" for f, change in e["diffs"]) or e["brand"],
            "url": f"{REPO_URL}#{anchor}" if anchor else REPO_URL,
            "guid": f"changelog-{e['date']}-{e['vendor_id']}",
        })
    if not items:
        return 0
    xml_items = []
    for it in items:
        pub = _rss_pubdate(it["date"])
        chunk = ["    <item>",
                 f"      <title>{_rss_esc(it['title'])}</title>",
                 f"      <link>{_rss_esc(it['url'])}</link>",
                 f"      <description>{_rss_esc(it['text'])}</description>",
                 f'      <guid isPermaLink="false">{_rss_esc(it["guid"])}</guid>']
        if pub:
            chunk.append(f"      <pubDate>{pub}</pubDate>")
        chunk.append("    </item>")
        xml_items.append("\n".join(chunk))
    base = base_url.rstrip("/")
    _rss_write(out_dir / INTEL_CHANGES_FEED, _rss_channel(
        "LLM 免费额度 · 新活动与新额度变化",
        "free-llm-intel 巡检采纳的免费额度 / 活动变化（前值 → 后值）——"
        "订阅这一个，哪家的白嫖政策刚变了即刻可见。",
        xml_items, f"{base}/{INTEL_CHANGES_FEED}" if base else "", items[0]["date"]))
    # 网页端伴生 JSON（浏览页「变化」页签消费，免去 XML 解析）：同一批条目，无时间戳。
    _write_json(out_dir / "intel-changes.json",
                {"count": len(items),
                 "fields": ["date", "kind", "vendor", "brand", "title", "text", "url"],
                 "items": [[it["date"], it["kind"], it["vendor"], it["brand"],
                            it["title"], it["text"], it["url"]] for it in items],
                 **intel_events.event_index(entries)})
    return len(items)


# ---------------------------------------------------------------------------
# 周报 / 月报：把「本期总结 + 额度变化 + 原厂模型发布 + 实用精选」按 ISO 周 / 自然月收口
#
# 策展与冻结原则：
#   - 「本期总结」与「本期精选」必须由 AI / Agent 基于本期真实候选生成，
#     并经引用/URL/标签硬校验后落盘冻结在 `digest_curations.json`；
#   - 未经策展的期数不猜测总结，只输出严格清洗去重后的事实清单；
#   - 历史已结束期数的 Markdown 永久保留（仅 RSS 限制最近 N 期），外发链接不 404。
# ---------------------------------------------------------------------------

DIGESTS_DIR = "digests"
DIGEST_CURATIONS_FILE = "digest_curations.json"
DIGEST_SCORES_FILE = "digest_scores.json"
DIGEST_SCORE_RUBRIC_VERSION = 1
DIGEST_TAG_RULE_VERSION = 2       # 标签更新不使已有价值评分失效
DIGEST_TAG_MIN_CONFIDENCE = 0.70  # 只过滤提示，不用它过滤已入选的文章
DIGEST_DECISION_INPUT_CHARS = 1500
DIGEST_DECISION_EXCLUDE_THRESHOLD = 0.65
DIGEST_INDEX = "digests.json"
WEEKLY_FEED = "llm-weekly.xml"
MONTHLY_FEED = "llm-monthly.xml"
DIGEST_WEEKLY_COUNT = 12          # 常规滚动生成最近 12 个已结束的 ISO 周（历史更早期数永久保留）
DIGEST_MONTHLY_COUNT = 6          # 常规滚动生成最近 6 个已结束的自然月（历史更早期数永久保留）
DIGEST_FEED_LIMIT = 12            # 每条 RSS 订阅流最多收录几期
DIGEST_WEEKLY_ARTICLES = 5        # 周报精选 / 速览文章上限（宁缺毋滥）
DIGEST_MONTHLY_ARTICLES = 8       # 月报精选 / 速览文章上限（宁缺毋滥）
DIGEST_WEEKLY_PER_VENDOR = 2      # 周报每家最多几篇（防止一家刷屏）
DIGEST_MONTHLY_PER_VENDOR = 2
DIGEST_CHANGES_LIMIT = 12         # 单期最多列几条额度变化
DIGEST_RELEASES_LIMIT = 10        # 单期最多列几个模型发布
DIGEST_CANDIDATE_PACKET_LIMIT = 36
DIGEST_CANDIDATE_PACKET_PER_VENDOR = 6
DIGEST_ARTICLE_MIN_SCORE = 60     # 候选预排信号门槛（不再用于宣称「本期精选」）
DIGEST_TAG_RULES = {
    "省钱": "主要回答如何少付费：计费、额度、缓存折扣或批处理优惠。有价格数字的模型/端点横评仍是实测。",
    "避坑": "主要回答如何处理明确风险：退役、限流、权限、许可证、安全或配额中断。重点是规避或应对，不是一般做法。",
    "实测": "原文以可核对的实测结果为主：交代比较对象和测试条件，并报告结果。仅引用榜单、报价或厂商口号不算。",
    "工程": "主要交付可复用的做法：架构、实现、训练、迁移、运维或评估流程。提到 CLI、SDK、MCP 或几个指标不会改变主旨。",
    "工具": "主要介绍可直接试用的新工具、API、SDK、集成或开放权重，且给出入口。工具综述和用现有工具做工程教程不算。",
}
DIGEST_SELECTED_TAGS = tuple(DIGEST_TAG_RULES)
DIGEST_TAG_TIE_BREAK = (
    "全篇只选一个标签，看读者读完得到的主要东西，不按标题关键词。"
    "结果为主选实测，步骤为主选工程，可用入口为主选工具；明确的避险动作选避坑，"
    "账单方案为主才选省钱。无法用原文支撑主类就不贴标签，也不要强凑精选。"
)
DIGEST_DECISION_TAG_MAP = {
    "save_cost": "省钱",
    "pitfall": "避坑",
    "benchmark": "实测",
    "engineering": "工程",
    "tooling": "工具",
    "other": "",
}
DIGEST_DECISION_QUESTIONS = {
    "should_exclude": {
        "type": "noul",
        "instructions": (
            "Should this article be excluded from a practical LLM developer digest? "
            "Answer true for pure PR/corporate news, customer case studies, funding/partnerships/awards, "
            "SEO comparison guides, third-party hosting announcements of other vendors' models, "
            "routine minor single-model deprecation notices, or brief teasers with no actionable developer detail."
        ),
        "criteria": {
            "true_description": (
                "PR fluff, customer story, funding/partnership/award, SEO guide, third-party hosting news, "
                "minor deprecation notice, or thin announcement lacking actionable developer value."
            ),
            "false_description": (
                "Contains concrete cost/quota impact, breaking migration warning, original benchmark/evaluation data, "
                "reusable engineering tutorial/pattern, or directly usable developer tool/open-weight release."
            ),
        },
    },
    "practical_value": {
        "type": "score",
        "instructions": (
            "Rate the substantive, actionable value of this article for hands-on LLM developers "
            "(saving money, avoiding production pitfalls, learning from empirical evaluations, "
            "reusing engineering techniques, or adopting practical tools/open models)."
        ),
        "criteria": [
            "0: No actionable developer value (PR, marketing, event recap, vague announcement).",
            "1: Minor routine update or reference note with limited immediate actionability.",
            "2: Clearly useful cost/rate-limit update, breaking-change notice, reproducible engineering post, or usable tool.",
            "3: Must-read original empirical benchmark, reusable engineering deep dive, major cost/quota shift, or critical breaking migration.",
        ],
    },
    "primary_tag": {
        "type": "choice",
        "instructions": DIGEST_TAG_TIE_BREAK,
        "criteria": {
            key: DIGEST_TAG_RULES[label] if label else "原文不足以确认主类，或没有可操作的内容。"
            for key, label in DIGEST_DECISION_TAG_MAP.items()
        },
    },
}

#: 标题里的「高价值」信号：免费 / 定价 / 政策 / 缓存变化（候选预排用）。
_DIGEST_HIGH_RE = re.compile(
    r"免费|(?<![\w-])free\b|额度|quota|定价|pricing|价格|计费|billing|降价|涨价|"
    r"缓存|cache|批处理|batch|弃用|下线|deprecat|retire|限速|rate.?limit|服务变更",
    re.I)
#: 工程与实用信号：实测 / 评测 / 量化 / 微调 / 开源权重 / CLI / SDK / 避坑合规。
_DIGEST_PRACTICAL_RE = re.compile(
    r"实测|基准|评测|benchmark|eval|量化|quantiz|微调|fine.?tun|后训练|post.?train|"
    r"开源|open.?weight|open.?source|Apache\s*2|\bMIT\b|本地|端侧|on.?device|单卡|"
    r"教程|实战|最佳实践|how\s+to|tutorial|deep\s+dive|原理|调优|优化|optimi[sz]|"
    r"\bCLI\b|\bSDK\b|插件|plugin|许可证|licen[cs]e|合规|隐私|privacy|安全|security|"
    r"429|重试|retry|故障转移|fallback|结构化|structured|上下文腐坏|context\s+rot",
    re.I)
#: 发布信号：新模型 / 新功能 / 新版本。
_DIGEST_RELEASE_RE = re.compile(
    r"发布|推出|上线|新增|introduc|launch|release|now available|"
    r"general availability|\bGA\b|正式版|预览版",
    re.I)
#: 主题信号：与「能不能用、怎么用」相关。
_DIGEST_TOPIC_RE = re.compile(
    r"模型|(?<![A-Za-z])model(?![A-Za-z])|(?<![A-Za-z])API(?![A-Za-z])|"
    r"(?<![A-Za-z])agent(?![A-Za-z])|(?<![A-Za-z])MCP(?![A-Za-z])|上下文|"
    r"(?<![A-Za-z])context(?![A-Za-z])|推理|(?<![A-Za-z])reasoning(?![A-Za-z])|"
    r"多模态|(?<![A-Za-z])multimodal(?![A-Za-z])|(?<![A-Za-z])embedding(?![A-Za-z])|"
    r"(?<![A-Za-z])OCR(?![A-Za-z])|语音|(?<![A-Za-z])voice(?![A-Za-z])|视频|"
    r"(?<![A-Za-z])video(?![A-Za-z])|代码|(?<![A-Za-z])coding(?![A-Za-z])",
    re.I)
#: 降权信号：客户案例 / 活动 / 招聘 / 会议 / 融资财报，通常不是「情报」。
_DIGEST_DEMOTE_RE = re.compile(
    r"客户案例|customer stor|case study|webinar|活动回顾|播客|podcast|"
    r"招聘|hiring|赞助|sponsor|会议|conference|survey|调查|榜单|roundup|"
    r"融资|series\s+[a-e]|财报|earnings|战略合作|签约|获奖|award",
    re.I)
#: 中文标题会遮住英文 URL 里的栏目名；客户案例 / 活动 / 招聘页一律不进候选。
_DIGEST_DEMOTE_URL_RE = re.compile(
    r"/(?:customer[-_]?stor(?:y|ies)|case[-_]?stud(?:y|ies)|webinars?|"
    r"events?|podcasts?|careers?|partners?)/",
    re.I)
#: SEO 导流指南 / 比价软文 / 替代方案清单：绝不能刷屏精选。
_DIGEST_SEO_URL_RE = re.compile(
    r"/(?:guides?|comparisons?|alternatives?)/"
    r"|/best-[a-z0-9-]+-(?:llm|api|models?|providers?)"
    r"|[-/](?:pricing-guide|alternatives)\b",
    re.I)
_DIGEST_SEO_TITLE_RE = re.compile(
    r"(?:最佳|最便宜|\bBest\b|\bCheapest\b|\bTop\s+\d+\b).*(?:LLM|API|提供商|Providers?|Models?|开源|Open-Source|Alternatives?)"
    r"|替代方案|\bAlternatives?\b|\bvs\.?\b.*(?:Coding|Agents?|API|Pricing|Model)"
    r"|API\s*(?:定价|Pricing|费率|Rates?)(?:\s*[：:]|.*202\d)"
    r"|API\s*[：:]\s*(?:定价|pricing|上下文|成本|费率)"
    r"|定价[：:]\s*API\s*成本|模型文档与集成指南|模型概览与集成",
    re.I)
#: 第三方平台模型上架 / 托管软文：模型上线在「原厂」有意义，在第三方托管商处不进精选。
_DIGEST_THIRD_PARTY_HOST_RE = re.compile(
    r"现已在.{1,30}(?:上线|提供|可用)"
    r"|(?:now )?available on (?:Amazon Bedrock|AWS|Mistral Cloud|Together|DeepInfra|Workers AI|Groq|Fireworks|OpenRouter)"
    r"|(?:DeepInfra|Together AI|Fireworks|Groq)\s*上?的\s*[A-Z][A-Za-z0-9. -]{2,35}(?:[：:]|\s+(?:定价|API|基准))",
    re.I)


def _digest_short(text: str, limit: int) -> str:
    """单行化并截断：摘要 / 变更值在周报里只留可读的一小段。"""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _digest_link_text(text: str) -> str:
    """链接文字里不能出现 Markdown 括号；换成全角括号，不丢字。"""
    return re.sub(r"\[", "（", re.sub(r"\]", "）", str(text or ""))).strip() or "（无标题）"


def _digest_md_link(text: str, url: str) -> str:
    """Markdown 行内链接；文字与目标都先洗一遍，避免括号截断。"""
    return f"[{_digest_link_text(text)}]({_digest_url(url)})"


def _digest_url(url: str) -> str:
    """链接目标里裸的 ) 和空格会截断 Markdown / HTML 链接。"""
    return str(url or "").replace(")", "%29").replace(" ", "%20")


def _digest_vendor_name(vendor_id: str, fallback: str = "",
                        intel_by_id: dict[str, "VendorIntel"] | None = None) -> str:
    """统一周报/月报各栏的厂商显示名：与 `_feed_name` 同源。"""
    if intel_by_id and vendor_id in intel_by_id:
        return _feed_name(intel_by_id[vendor_id])
    alias = feed_alias(vendor_id)
    if alias:
        return alias
    prof = get_provider_profile(vendor_id, fallback or vendor_id, "")
    name = (prof.get("display_name") or fallback or vendor_id).strip()
    return _PAREN_SUFFIX_RE.sub("", name).strip() or (fallback or vendor_id)


def iso_week_period(day: date) -> tuple[str, str, str]:
    """返回 (ISO 周标识, 周一, 周日)。跨年时用 ISO 周年，不用日历年。"""
    year, week, _ = day.isocalendar()
    start = day - timedelta(days=day.weekday())
    end = start + timedelta(days=6)
    return f"{year}-W{week:02d}", start.isoformat(), end.isoformat()


def month_period(day: date) -> tuple[str, str, str]:
    """返回 (YYYY-MM, 月初, 月末)。"""
    first = day.replace(day=1)
    nxt = (first + timedelta(days=32)).replace(day=1)
    return first.strftime("%Y-%m"), first.isoformat(), (nxt - timedelta(days=1)).isoformat()


def _parse_period_spec(kind: str, period: str) -> dict | None:
    """把 weekly/2026-W49 或 monthly/2026-11 还原成 {kind, period, start, end}。"""
    if kind == "weekly":
        m = re.fullmatch(r"(\d{4})-W(\d{2})", period)
        if not m:
            return None
        try:
            d = date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
        except ValueError:
            return None
        p, start, end = iso_week_period(d)
        return {"kind": "weekly", "period": p, "start": start, "end": end}
    if kind == "monthly":
        m = re.fullmatch(r"(\d{4})-(\d{2})", period)
        if not m:
            return None
        try:
            d = date(int(m.group(1)), int(m.group(2)), 1)
        except ValueError:
            return None
        p, start, end = month_period(d)
        return {"kind": "monthly", "period": p, "start": start, "end": end}
    return None


def digest_periods(today: date, *, weeks: int = DIGEST_WEEKLY_COUNT,
                   months: int = DIGEST_MONTHLY_COUNT,
                   include_current: bool = False) -> list[dict]:
    """最近 N 个**已结束**的 ISO 周 + N 个自然月，新的在前。

    默认不含当前周 / 当前月：12 月 10 日不能先发一份「12 月月报」，
    周一也不能发一份还没过完的本周周报。include_current=True 只给预览 / 测试用。
    """
    out: list[dict] = []
    if include_current:
        monday = today - timedelta(days=today.weekday())
        first = today.replace(day=1)
    else:
        monday = today - timedelta(days=today.weekday() + 7)
        first = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
    for i in range(max(0, weeks)):
        d = monday - timedelta(weeks=i)
        period, start, end = iso_week_period(d)
        out.append({"kind": "weekly", "period": period, "start": start, "end": end})
    for i in range(max(0, months)):
        year, month = first.year, first.month - i
        while month <= 0:
            month += 12
            year -= 1
        period, start, end = month_period(date(year, month, 1))
        out.append({"kind": "monthly", "period": period, "start": start, "end": end})
    return out


def _digest_news_eligible(root: Path, vendor: str, art: Article, title: str) -> bool:
    """Only apply generic PR filters when neither review nor body settled the question."""
    kind, confirmed = _article_classification(root, vendor, art.url, title, art.title)
    if kind != "news" or confirmed:
        return kind == "news"
    return not (_DIGEST_DEMOTE_RE.search(f"{title} {art.title}") or _DIGEST_DEMOTE_URL_RE.search(art.url))


def _digest_article_score(title: str, vendor_id: str, url: str = "", *, eligible: bool = False) -> int:
    """标题信号 + 厂商权重（无 Decision 分数时的候选预排兜底）；负数 = 明确排除。"""
    score = 10
    if _DIGEST_HIGH_RE.search(title):
        score += 60
    if _DIGEST_PRACTICAL_RE.search(title):
        score += 45
    if _DIGEST_RELEASE_RE.search(title):
        score += 25
    if _DIGEST_TOPIC_RE.search(title):
        score += 20
    if not eligible and _DIGEST_DEMOTE_RE.search(title):
        score -= 80
    if not eligible and url and _DIGEST_DEMOTE_URL_RE.search(url):
        score -= 100
    if _DIGEST_SEO_TITLE_RE.search(title) or (url and _DIGEST_SEO_URL_RE.search(url)):
        score -= 120
    if _DIGEST_THIRD_PARTY_HOST_RE.search(title):
        score -= 100
    if url and "#" in url:
        score -= 15
    kind = "news" if eligible else news_kind(title)
    if kind == "company":
        return -1
    rank = vendor_rank_index(vendor_id)
    if rank < 8:
        score += 20
    elif rank < 20:
        score += 10
    return min(score, DIGEST_ARTICLE_MIN_SCORE - 1) if kind == "service" else score


def _digest_reader_links(root: Path, vendor_id: str, url: str, site_base: str) -> list[str]:
    """站内中/英全文链接；磁盘上没有正文的语言不出现（不让读者点进 404）。"""
    import fulltext as _ft
    slug = _ft.url_hash(url)
    langs = body_langs(root, vendor_id, slug)
    if not langs:
        return []
    base = f"{site_base.rstrip('/')}/" if site_base else "/"
    links: list[str] = []
    if langs in ("zh", "both"):
        links.append(f"[中文]({base}read.html?read={vendor_id}/{slug}&lang=zh)")
    if langs in ("en", "both"):
        links.append(f"[English]({base}read.html?read={vendor_id}/{slug}&lang=en)")
    return links


#: 正文第一段常见的页眉 / 署名 / 纯日期行，不能当作「摘录」。
_DIGEST_BYLINE_RE = re.compile(
    r"^[\w .&+()/-]{1,40}\s*[·•]\s*\d{1,2}/\d{1,2}/\d{4}$"
    r"|^\d{4}-\d{2}-\d{2}$"
    r"|^(published|posted|updated|by)\b",
    re.I)


def _digest_excerpt(root: Path, vendor_id: str, url: str, limit: int = 180) -> str:
    """从已落盘中文稿（没有就英文稿）取第一段可读正文，失败返回空串。"""
    try:
        import fulltext as _ft
        slug = _ft.url_hash(url)
        for name in (f"{slug}.md", f"{slug}.en.md"):
            path = root / "docs" / "articles" / vendor_id / name
            if not path.exists():
                continue
            _fm, body = _ft.read_body_doc(path)
            in_fence = False
            for line in (body or "").splitlines():
                text = line.strip()
                if text.startswith(("```", "~~~")):
                    in_fence = not in_fence
                    continue
                if in_fence or not text:
                    continue
                if text.startswith(("#", "|", "-", "*", "+", ">",
                                    chr(96), "!", "<")):
                    continue
                text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
                text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
                text = re.sub(r"[*_]+", "", text)
                text = re.sub(r"\s+", " ", text).strip()
                # 拒收以括号/标点或小写残句开头的片段（如 `（gemini-4-argon）的...` 或 `available to...`）
                if not text or text[0] in "（(）)，。：:、;；]":
                    continue
                if re.match(r"^[a-z]", text) and not _CJK_CHAR_RE.search(text[:20]):
                    continue
                if len(text) < 30 or _DIGEST_BYLINE_RE.search(text):
                    continue
                if len(text) < 60 and not re.search(r"[。！？!?]", text):
                    continue
                if re.search(r"封面图|配图|题图|示意图|图片：|^Image:|^Figure", text, re.I):
                    continue
                if len(re.findall(r"[$¥]", text)) >= 2 and not re.search(
                        r"[。！？!?]|\.(?:\s|$)", text):
                    continue
                if not _CJK_CHAR_RE.search(text) and " " not in text and len(text) < 80:
                    continue
                if not _CJK_CHAR_RE.search(text) and not re.search(r"[.!?]", text):
                    continue
                return _digest_short(text, limit)
    except Exception:
        pass
    return ""


def _digest_article_title(art: Article) -> str:
    """展示标题：已决议的中文 > 归档中文 > 原标题（这里不联网翻译）。"""
    return (art.display_title or art.zh_title or art.title or "").strip()


def _digest_title_tokens(title: str) -> set[str]:
    """提取标题用于近重复合并的词/字二元组集合。"""
    s = re.sub(r"【[^】]*】", " ", title or "").lower()
    s = re.sub(r"[^\w\u4e00-\u9fff]+", " ", s).strip()
    tokens: set[str] = set()
    for word in s.split():
        if _CJK_CHAR_RE.search(word):
            if len(word) <= 2:
                tokens.add(word)
            else:
                tokens.update(word[i:i + 2] for i in range(len(word) - 1))
        elif len(word) >= 2:
            tokens.add(word)
    return tokens


def _digest_near_dup(t1: str, t2: str) -> bool:
    """同厂商 ±1 天内同事件判重（如 DeepSeek `/news/` 与 `/updates/#`、双模型下线公告）。"""
    n1 = re.sub(r"[\W_]+", "", re.sub(r"【[^】]*】", "", t1 or "")).lower()
    n2 = re.sub(r"[\W_]+", "", re.sub(r"【[^】]*】", "", t2 or "")).lower()
    if not n1 or not n2:
        return False
    if min(len(n1), len(n2)) >= 6 and (n1 in n2 or n2 in n1):
        return True
    s1, s2 = _digest_title_tokens(t1), _digest_title_tokens(t2)
    if not s1 or not s2:
        return False
    inter = len(s1 & s2)
    union = len(s1 | s2)
    return (inter / union) >= 0.55 if union else False


def _digest_candidate_articles(root: Path, intel_list: list[VendorIntel], start: str, end: str,
                               used_urls: set[str], *, site_base: str,
                               intel_by_id: dict[str, VendorIntel] | None = None,
                               exclude_seo: bool = True,
                               frozen_keys: frozenset[str] = frozenset(),
                               decision_scores: dict[str, dict] | None = None) -> tuple[list[dict], int, str]:
    """清洗、去重、预排期内的候选文章（供策展输入与未策展速览共用）。

    返回 (清洗后候选列表, 期内总篇数, 期内最新日期)。
    """
    raw_rows: list[tuple[float, str, int, VendorIntel, Article, str, dict | None]] = []
    total = 0
    latest = ""
    scores_map = decision_scores or {}
    for intel in intel_list:
        for art in intel.all_news_articles:
            if not art.date or not (start <= art.date <= end):
                continue
            total += 1
            if art.date > latest:
                latest = art.date
            if _article_key(art.url) in used_urls:
                continue
            title = _digest_article_title(art)
            combined = f"{title} {art.title}".strip()
            if (_article_key(art.link or art.url) not in frozen_keys
                    and not _digest_news_eligible(root, intel.vendor_id, art, title)):
                continue
            if exclude_seo and (_DIGEST_SEO_TITLE_RE.search(combined)
                                or (art.url and _DIGEST_SEO_URL_RE.search(art.url))):
                continue
            if _DIGEST_THIRD_PARTY_HOST_RE.search(combined):
                continue
            if (intel.vendor_id in THIRD_PARTY_HOST_VENDORS
                    and re.search(r"上线|发布|可用|now available|introducing", combined, re.I)
                    and re.search(r"\b(?:GPT|Claude|Gemini|Gemma|Qwen|Kimi|GLM|DeepSeek|Llama|MiniMax|Mistral|Step)\b",
                                  combined, re.I)):
                continue
            dscore = scores_map.get(_digest_score_key(intel.vendor_id, art.url))
            decision_info: dict | None = None
            if isinstance(dscore, dict) and dscore.get("rubric_version") == DIGEST_SCORE_RUBRIC_VERSION:
                # 仅历史重排传入已冻结的精选。评分可影响新策展，不能撤销已选文章。
                if dscore.get("excluded") and _article_key(art.link or art.url) not in frozen_keys:
                    continue
                score: float = round(float(dscore.get("rank", 0.0)) * 60.0, 2)
                decision_info = {
                    "value": dscore.get("value", 0.0),
                    "rank": dscore.get("rank", 0.0),
                    "exclude_prob": dscore.get("exclude_prob", 0.0),
                }
                # 老标签不进入新策展提示，但保留旧分数以免全库重复计费。
                if (dscore.get("tag_rule_version") == DIGEST_TAG_RULE_VERSION
                        and dscore.get("tag") in DIGEST_SELECTED_TAGS):
                    decision_info["tag"] = dscore["tag"]
            else:
                score = float(_digest_article_score(combined, intel.vendor_id, art.url, eligible=True))
                if score < 0:
                    continue
            raw_rows.append((score, art.date, vendor_rank_index(intel.vendor_id),
                             intel, art, title, decision_info))

    # 近重复合并时先保留已选的代表文章，避免重评分后被同一事件的另一篇挤掉。
    def _sort_key(row):
        score, day, rank, intel, art, _title, _dinfo = row
        is_anchor = 1 if "#" in (art.link or art.url) else 0
        langs = body_langs(root, intel.vendor_id, _fulltext_url_hash(art.url))
        has_zh = 0 if langs in ("zh", "both") else 1
        frozen = _article_key(art.link or art.url) in frozen_keys
        return (not frozen, is_anchor, has_zh, -score, -int(day.replace("-", "")), rank, _article_key(art.url))

    raw_rows.sort(key=_sort_key)

    kept: list[dict] = []
    seen_urls: set[str] = set()
    by_vendor: dict[str, list[dict]] = {}
    for score, day, _rank, intel, art, title, decision_info in raw_rows:
        ukey = _article_key(art.url)
        if ukey in seen_urls:
            continue
        vid = intel.vendor_id
        d_day = date.fromisoformat(day)
        dup = False
        for prev in by_vendor.get(vid, []):
            if abs((d_day - date.fromisoformat(prev["date"])).days) <= 1:
                if _digest_near_dup(title, prev["title"]) or (
                        art.title != title and _digest_near_dup(art.title, prev["original_title"] or prev["title"])):
                    dup = True
                    break
        if dup:
            continue
        seen_urls.add(ukey)
        reader = _digest_reader_links(root, vid, art.url, site_base)
        item = {
            "date": day,
            "vendor_id": vid,
            "brand": _digest_vendor_name(vid, intel.brand, intel_by_id),
            "title": title,
            "original_title": art.title.strip() if art.title.strip() != title else "",
            "url": art.link or art.url,
            "raw_url": art.url,
            "reader": reader,
            "excerpt": _digest_excerpt(root, vid, art.url),
            "score": score,
        }
        if decision_info is not None:
            item["decision"] = decision_info
        kept.append(item)
        by_vendor.setdefault(vid, []).append(item)

    # 最终展示按 (score, date, vendor_rank) 降序排列
    kept.sort(key=lambda a: (a["score"], a["date"], -vendor_rank_index(a["vendor_id"]), _article_key(a["url"])),
              reverse=True)
    return kept, total, latest


def _fulltext_url_hash(url: str) -> str:
    import fulltext as _ft
    return _ft.url_hash(url)


def _digest_pick_fallback_articles(candidates: list[dict], *, limit: int, per_vendor: int) -> list[dict]:
    """未策展期的事实速览：只收高信号候选（score >= DIGEST_ARTICLE_MIN_SCORE），每家限流。"""
    picked: list[dict] = []
    counts: Counter = Counter()
    for item in candidates:
        if item["score"] < DIGEST_ARTICLE_MIN_SCORE:
            continue
        if counts[item["vendor_id"]] >= per_vendor:
            continue
        picked.append(item)
        counts[item["vendor_id"]] += 1
        if len(picked) >= limit:
            break
    return picked


def _digest_releases_for(releases: list[dict], start: str, end: str,
                         intel_by_id: dict[str, VendorIntel] | None = None) -> list[dict]:
    """同一条 URL 可能抽到多个型号（Fable + Mythos 同文），合并成一条（仅第一方原厂）。"""
    groups: dict[tuple[str, str], dict] = {}
    for e in releases:
        vid = e.get("vendor_id", "")
        if vid in THIRD_PARTY_HOST_VENDORS:
            continue
        day = e.get("date", "")
        if not day or not (start <= day <= end):
            continue
        key = (vid, _article_key(e.get("url", "")))
        row = groups.get(key)
        if row is None:
            row = {
                "date": day,
                "vendor_id": vid,
                "brand": _digest_vendor_name(vid, e.get("brand", ""), intel_by_id),
                "title": e.get("title", ""),
                "url": e.get("url", ""),
                "models": [],
            }
            groups[key] = row
        model = (e.get("model") or "").strip()
        if model and model not in row["models"]:
            row["models"].append(model)
    rows = list(groups.values())
    rows.sort(key=lambda r: (r["date"], -vendor_rank_index(r["vendor_id"]), r["vendor_id"], _article_key(r["url"])),
              reverse=True)
    return rows


def _digest_change_priority(entry: dict) -> int:
    """额度变化重要度：优先免费层 / 赠额 / 可用模型 / 门槛变化，其次纯付费或细节微调。"""
    fields = {f for f, _chg in (entry.get("diffs") or [])}
    summary = entry.get("summary") or ""
    score = 0
    if "free_quota" in fields:
        score += 4
    if "free_models" in fields:
        score += 3
    if fields & {"preconditions", "validity"}:
        score += 2
    if re.search(r"免费|(?<![\w-])free\b|限免|赠送|credits|tokens|下线|停止|取消|新增|降价", summary, re.I):
        score += 2
    if re.search(r"只涉及付费|付费层|未变|无免费", summary) and not (fields & {"free_quota", "free_models", "preconditions"}):
        score -= 3
    return score


def _digest_changes_for(changelog_text: str, start: str, end: str,
                        intel_by_id: dict[str, VendorIntel] | None = None) -> list[dict]:
    """返回期内完整的不重复记录；展示上限由报告版面独立指定。"""
    seen: set[tuple] = set()
    rows: list[dict] = []
    for e in parse_intel_changelog(changelog_text):
        day = e.get("date", "")
        if not day or not (start <= day <= end):
            continue
        vid = e.get("vendor_id", "")
        key = (day, vid, e.get("summary", ""), tuple(e.get("diffs") or []))
        if key in seen:
            continue
        seen.add(key)
        item = dict(e)
        item["brand"] = _digest_vendor_name(vid, e.get("brand", ""), intel_by_id)
        item["ref"] = f"change:{vid}:{day}"
        rows.append(item)
    ref_counts = Counter(e["ref"] for e in rows)
    for e in rows:
        if ref_counts[e["ref"]] > 1:
            key = json.dumps([e["summary"], e.get("diffs") or []], ensure_ascii=False, sort_keys=True)
            # Hash the content itself, not a normalized URL (it may contain #).
            e["ref"] += ":" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    rows.sort(key=lambda e: (e["date"], _digest_change_priority(e), e.get("vendor_id", "")),
              reverse=True)
    return rows


def _digest_changes_preview(rows: list[dict], *, limit: int = DIGEST_CHANGES_LIMIT) -> list[dict]:
    """只取各厂商最新记录进入首页，优先需行动的条目；历史完整保留。"""
    latest, seen = [], set()
    for e in sorted(rows, key=lambda e: (e["date"], _digest_change_priority(e)), reverse=True):
        vendor = e["vendor_id"]
        if vendor not in seen:
            latest.append(e)
            seen.add(vendor)

    def priority(e):
        summary = e.get("summary") or ""
        # 只影响顺序，不将词面命中视为有已核实的生效日期或停服状态。
        action = bool(re.search(r"关停|停服|下线|停用|停发|取消|到期|截止|开始计费|恢复收费|用尽即停|门槛", summary))
        return (action, _digest_change_priority(e), e["date"])

    # 较旧的同厂商变化放完整记录，避免读者把被替换的价格或政策当作两种现行选项。
    return sorted(latest, key=priority, reverse=True)[:limit]


def _digest_monthly_changes(rows: list[dict]) -> list[dict]:
    """Group each vendor's history; derive net endpoints only for continuous field chains."""
    groups: dict[str, list[dict]] = {}
    for row in sorted(rows, key=lambda e: e["date"]):
        groups.setdefault(row["vendor_id"], []).append(row)
    result = []
    for vendor, events in groups.items():
        fields: dict[str, list[tuple[str, str, str] | None]] = {}
        for event in events:
            for field, diff in event.get("diffs") or []:
                parts = diff.split(" → ", 1)
                fields.setdefault(field, []).append((event["date"], *parts) if len(parts) == 2 else None)
        net = {}
        for field, steps in fields.items():
            if (len(steps) >= 2 and all(steps)
                    and len({step[0] for step in steps}) == len(steps)
                    and all(a[2].strip() == b[1].strip() for a, b in zip(steps, steps[1:]))):
                net[field] = {"before": steps[0][1], "after": steps[-1][2],
                              "unchanged": steps[0][1].strip() == steps[-1][2].strip()}
        result.append({"vendor_id": vendor, "brand": events[-1]["brand"],
                       "events": events, "net": net})
    return sorted(result, key=lambda g: (-len(g["events"]), g["vendor_id"]))


def _digest_monthly_evidence(changes, releases, candidates):
    """Only period-local, known facts are eligible evidence."""
    result = {e["ref"]: ("change", e) for e in changes}
    for kind, rows in (("article", candidates), ("release", releases)):
        for row in rows:
            if row.get("url"):
                result[row["url"]] = (kind, row)
    return result


def _digest_site_url(site_base: str, path: str) -> str:
    """站内绝对地址；本地（site_base 为空）用根相对路径，页面与 raw Markdown 都能点。"""
    if site_base:
        return f"{site_base.rstrip('/')}/{path.lstrip('/')}"
    return f"/{path.lstrip('/')}"


def _digest_score_key(vendor_id: str, url: str) -> str:
    return f"{vendor_id}/{_fulltext_url_hash(url)}"


def load_digest_scores(path: Path) -> dict[str, dict]:
    """读取文章价值增量评分缓存（`digest_scores.json`）；缺失或损坏返回空表。"""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"  [warn] 评分缓存 {path.name} 解析失败，将回退规则排序：{exc}", file=sys.stderr)
        return {}
    if isinstance(data, dict) and isinstance(data.get("scores"), dict):
        return {str(k): dict(v) for k, v in data["scores"].items() if isinstance(v, dict)}
    return {}


def save_digest_scores(path: Path, scores: dict[str, dict]) -> None:
    """确定性落盘文章价值评分缓存（无运行时间戳、键序固定）。"""
    payload = json.dumps(
        {"version": 1, "rubric_version": DIGEST_SCORE_RUBRIC_VERSION, "scores": scores},
        ensure_ascii=False, indent=2, sort_keys=True,
    ) + "\n"
    old = path.read_text(encoding="utf-8") if path.exists() else None
    if old != payload:
        _atomic_write_text(path, payload)


def _digest_decision_input(root: Path, vendor_id: str, brand: str, art: Article,
                           *, max_chars: int = DIGEST_DECISION_INPUT_CHARS) -> str:
    """组装送给 Gemini Decisions API 的紧凑文章输入（标题 + 元信息 + 清洗后正文前段）。"""
    title = _digest_article_title(art)
    header_lines = [
        f"Vendor: {brand} ({vendor_id})",
        f"Date: {art.date}",
        f"Title: {title}",
    ]
    orig = (art.title or "").strip()
    if orig and orig != title:
        header_lines.append(f"Original Title: {orig}")
    header_lines.append(f"URL: {art.link or art.url}")

    body_text = ""
    try:
        import fulltext as _ft
        slug = _ft.url_hash(art.url)
        for name in (f"{slug}.md", f"{slug}.en.md"):
            path = root / "docs" / "articles" / vendor_id / name
            if not path.exists():
                continue
            _fm, body = _ft.read_body_doc(path)
            cleaned_lines: list[str] = []
            in_fence = False
            for line in (body or "").splitlines():
                st = line.strip()
                if st.startswith(("```", "~~~")):
                    in_fence = not in_fence
                    continue
                if in_fence or not st:
                    continue
                st = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", st)
                st = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", st)
                st = re.sub(r"\s+", " ", st).strip()
                if st:
                    cleaned_lines.append(st)
            if cleaned_lines:
                body_text = "\n".join(cleaned_lines)
                break
    except Exception:
        body_text = ""

    header = "\n".join(header_lines)
    if not body_text:
        return header[:max_chars]
    remaining = max_chars - len(header) - 8
    if remaining <= 40:
        return header[:max_chars]
    return f"{header}\n\nBody:\n{body_text[:remaining].rstrip()}"


def _parse_decision_result(raw: dict, *, model: str = "") -> dict:
    """解析 Gemini Decisions API 的 answers 并计算连续排序分与推荐标签。"""
    answers = raw.get("answers") if isinstance(raw, dict) else None
    if not isinstance(answers, dict):
        raise ValueError("Decisions API 响应缺少 answers")

    exc_ans = answers.get("should_exclude") or {}
    try:
        exclude_prob = float(exc_ans.get("noul", 0.0))
    except (TypeError, ValueError):
        exclude_prob = 0.0
    exclude_prob = round(min(1.0, max(0.0, exclude_prob)), 4)

    val_ans = answers.get("practical_value") or {}
    value: float | None = None
    if val_ans.get("score") is not None:
        try:
            value = float(val_ans["score"])
        except (TypeError, ValueError):
            value = None
    if value is None:
        probs = val_ans.get("probabilities")
        if isinstance(probs, dict) and probs:
            total_val = 0.0
            for k, p in probs.items():
                try:
                    total_val += float(k) * float(p)
                except (TypeError, ValueError):
                    continue
            value = total_val
        else:
            value = 0.0
    value = round(min(3.0, max(0.0, value)), 4)
    try:
        value_conf = round(min(1.0, max(0.0, float(val_ans.get("confidence", 0.0)))), 4)
    except (TypeError, ValueError):
        value_conf = 0.0

    tag_ans = answers.get("primary_tag") or {}
    choice_key = str(tag_ans.get("choice") or "other").strip()
    tag = DIGEST_DECISION_TAG_MAP.get(choice_key, "")
    try:
        tag_conf = round(min(1.0, max(0.0, float(tag_ans.get("confidence", 0.0)))), 4)
    except (TypeError, ValueError):
        tag_conf = 0.0

    excluded = bool(exclude_prob >= DIGEST_DECISION_EXCLUDE_THRESHOLD or (not tag and value < 1.2))
    rank = -1.0 if excluded else round(value * (1.0 - exclude_prob), 4)
    return {
        "rubric_version": DIGEST_SCORE_RUBRIC_VERSION,
        "model": model or "gemini-decision-1",
        "exclude_prob": exclude_prob,
        "excluded": excluded,
        "value": value,
        "value_conf": value_conf,
        "rank": rank,
        "tag": tag if tag_conf >= DIGEST_TAG_MIN_CONFIDENCE else "",
        "tag_conf": tag_conf,
        "tag_rule_version": DIGEST_TAG_RULE_VERSION,
    }


def _digest_is_frozen(curations: dict, period: dict) -> bool:
    """The same freeze condition used by automatic curation and daily scoring."""
    entry = curations.get(f"{period['kind']}:{period['period']}")
    return entry is not None and (period["kind"] == "weekly" or bool(entry.get("monthly_analysis")))


def _daily_score_periods(root: Path, today: date) -> list[dict]:
    # Current periods and every closed period the curator would still process.
    # A frozen period can overlap an open month/week: include that overlap.
    current = digest_periods(today, weeks=1, months=1, include_current=True)
    curations = load_digest_curations(root / DIGEST_CURATIONS_FILE)
    # A ledger entry alone is not enough: malformed/stale entries may render
    # as uncurated. Keep these periods eligible instead of reducing quality.
    try:
        index = json.loads((root / "docs/feeds/digests.json").read_text(encoding="utf-8"))
        verified = {(row["kind"], row["period"]) for row in index.get("digests", [])
                    if row.get("status") == "closed" and row.get("curator") in ("agent", "llm")}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        verified = set()
    return current + [p for p in digest_periods(today)
                      if not _digest_is_frozen(curations, p) or (p["kind"], p["period"]) not in verified]


def score_articles_with_decision(root: Path, intel_list: list[VendorIntel], *,
                                 limit: int = 0, days: int = 0, period: str = "",
                                 force: bool = False, today: date | None = None,
                                 call_decision_fn=None, daily: bool = False) -> tuple[int, int, int]:
    """用 Gemini Decision 1 对期内新增文章做增量价值预评分并落盘到 `digest_scores.json`。

    返回 (本次新评分篇数, 命中缓存跳过篇数, 失败篇数)。
    """
    import ai_review
    today = today or date.today()
    today_s = today.isoformat()
    active_periods = _daily_score_periods(root, today) if daily and not period and not days and not force else []
    if active_periods:
        start_s = min(p["start"] for p in active_periods)
        end_s = today_s
    elif period:
        spec = _resolve_period_arg(period)
        if not spec:
            raise ValueError(f"无法识别周期：{period}")
        start_s, end_s = spec["start"], min(spec["end"], today_s)
    elif days > 0:
        start_s = (today - timedelta(days=days)).isoformat()
        end_s = today_s
    else:
        periods = digest_periods(today, include_current=True)
        start_s = min((p["start"] for p in periods), default=today_s)
        end_s = today_s

    scores_path = root / DIGEST_SCORES_FILE
    scores = load_digest_scores(scores_path)
    intel_by_id = {v.vendor_id: v for v in intel_list}

    seen_keys: set[str] = set()
    todo: list[tuple[str, VendorIntel, Article]] = []
    skipped = 0
    for intel in intel_list:
        for art in intel.all_news_articles:
            if not art.date or not (start_s <= art.date <= end_s):
                continue
            if active_periods and not any(p["start"] <= art.date <= p["end"] for p in active_periods):
                continue
            title = _digest_article_title(art)
            combined = f"{title} {art.title}".strip()
            # Routine service and corporate notices retain their archive/RSS and factual route.
            # Do not spend new AI scoring calls on them; frozen selections / existing scores stay intact.
            if not _digest_news_eligible(root, intel.vendor_id, art, title):
                continue
            if _DIGEST_SEO_TITLE_RE.search(combined) or (art.url and _DIGEST_SEO_URL_RE.search(art.url)):
                continue
            if _DIGEST_THIRD_PARTY_HOST_RE.search(combined):
                continue
            if (intel.vendor_id in THIRD_PARTY_HOST_VENDORS
                    and re.search(r"上线|发布|可用|now available|introducing", combined, re.I)
                    and re.search(r"\b(?:GPT|Claude|Gemini|Gemma|Qwen|Kimi|GLM|DeepSeek|Llama|MiniMax|Mistral|Step)\b",
                                  combined, re.I)):
                continue
            key = _digest_score_key(intel.vendor_id, art.url)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            cached = scores.get(key)
            if (not force and isinstance(cached, dict)
                    and cached.get("rubric_version") == DIGEST_SCORE_RUBRIC_VERSION):
                skipped += 1
                continue
            todo.append((key, intel, art))

    todo.sort(key=lambda row: (row[2].date, row[0]), reverse=True)
    if not todo:
        return 0, skipped, 0

    if call_decision_fn is None:
        if not ai_review._gemini_key():
            print("  [score-articles] 已跳过：未设置 GEMINI_API_KEY。", file=sys.stderr)
            return 0, skipped, 0
        call_decision_fn = lambda text: ai_review.call_gemini_decision(text, DIGEST_DECISION_QUESTIONS)

    scored = failed = 0
    model_name = ai_review.GEMINI_DECISION_MODEL
    for key, intel, art in todo:
        if limit and scored >= limit:
            break
        brand = _digest_vendor_name(intel.vendor_id, intel.brand, intel_by_id)
        input_text = _digest_decision_input(root, intel.vendor_id, brand, art)
        try:
            raw = call_decision_fn(input_text)
            entry = _parse_decision_result(raw, model=model_name)
        except ai_review.AiReviewAbort as exc:
            print(f"  [score-articles] 中止：{exc}", file=sys.stderr)
            break
        except Exception as exc:
            failed += 1
            print(f"  [score-articles] {key} 评分失败：{type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        scores[key] = entry
        scored += 1
        if scored % 20 == 0:
            save_digest_scores(scores_path, scores)
    if scored:
        save_digest_scores(scores_path, scores)
    return scored, skipped, failed


def load_digest_curations(path: Path) -> dict[str, dict]:
    """读取冻结的周报 / 月报策展台账（`digest_curations.json`）；缺失返回空表。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    entries = data.get("curations") if isinstance(data, dict) else None
    if not isinstance(entries, dict) or not all(isinstance(v, dict) for v in entries.values()):
        raise ValueError(f"冻结策展台账结构异常：{path}")
    return entries


def save_digest_curations(path: Path, curations: dict[str, dict]) -> None:
    """确定性落盘策展台账（无时间戳字段、键序固定）。"""
    payload = json.dumps({"version": 1, "curations": curations},
                         ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    old = path.read_text(encoding="utf-8") if path.exists() else None
    if old != payload:
        _atomic_write_text(path, payload)


def _is_v2_curation(entry: dict | None) -> bool:
    """判断一条策展记录是否已升级到 v2（单段 summary、无 highlights、selected 每条带合法标签）。"""
    if not isinstance(entry, dict):
        return False
    if entry.get("highlights"):
        return False
    if not str(entry.get("summary") or "").strip():
        return False
    sel = entry.get("selected")
    if sel is None:
        return True
    if not isinstance(sel, list):
        return False
    return all(
        isinstance(item, dict) and str(item.get("tag") or "").strip() in DIGEST_SELECTED_TAGS
        for item in sel
    )


def validate_digest_curation(
    data: dict,
    changes: list[dict],
    releases: list[dict],
    candidates: list[dict],
    *,
    kind: str,
    period: str,
    limit: int,
    per_vendor: int,
    default_curator: str = "agent",
    default_model: str = "agent",
    today_str: str = "",
    allow_legacy: bool = False,
    require_monthly_analysis: bool = False,
) -> tuple[dict | None, list[str]]:
    """严格校验周报/月报策展输出，拦截幻觉引用、越权 URL、非法标签与超限选文。"""
    errors: list[str] = []
    if not isinstance(data, dict):
        return None, ["策展条目必须是 JSON 对象"]

    rel_by_key: dict[str, dict] = {_article_key(r["url"]): r for r in releases if r.get("url")}
    cand_by_key: dict[str, dict] = {}
    for a in candidates:
        for u in (a.get("url"), a.get("raw_url")):
            if u:
                cand_by_key[_article_key(u)] = a

    has_content = bool(changes or releases or candidates)

    if allow_legacy:
        summary = re.sub(r"\s+", " ", str(data.get("summary") or "")).strip()
        raw_selected = data.get("selected") or []
        if not isinstance(raw_selected, list):
            raw_selected = []
        clean_selected: list[dict] = []
        seen_sel_keys: set[str] = set()
        vendor_counts: Counter = Counter()
        for item in raw_selected:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            reason = re.sub(r"\s+", " ", str(item.get("reason") or "")).strip()
            tag = str(item.get("tag") or "").strip()
            if tag not in DIGEST_SELECTED_TAGS:
                tag = ""
            if not url or len(reason) < 8 or len(reason) > 200:
                continue
            ukey = _article_key(url)
            if ukey in rel_by_key:
                continue
            cand = cand_by_key.get(ukey)
            if cand is None:
                continue
            canon_key = _article_key(cand["url"])
            if canon_key in seen_sel_keys or vendor_counts[cand["vendor_id"]] >= per_vendor:
                continue
            seen_sel_keys.add(canon_key)
            vendor_counts[cand["vendor_id"]] += 1
            row = {"url": cand["url"], "reason": reason}
            if tag:
                row["tag"] = tag
            clean_selected.append(row)
            if len(clean_selected) >= limit:
                break
        curator = str(data.get("curator") or default_curator).strip() or default_curator
        if curator not in ("agent", "llm"):
            curator = default_curator
        model = str(data.get("model") or default_model).strip() or default_model
        curated_at = str(data.get("curated_at") or today_str or date.today().isoformat()).strip()
        return {
            "kind": kind,
            "period": period,
            "curator": curator,
            "model": model,
            "curated_at": curated_at,
            "summary": summary,
            "selected": clean_selected,
        }, []

    if data.get("highlights"):
        errors.append("新口径已取消 highlights，请改用单段 summary 本期总结")

    raw_summary = str(data.get("summary") or "").strip()
    if raw_summary and re.search(r"(?:^|\n)\s*(?:[-*•]|\d+[.)、])\s+", raw_summary):
        errors.append("summary 必须是单段连贯文字，不要写成项目符号或编号清单")
    summary = re.sub(r"\s+", " ", raw_summary).strip()
    if has_content and not summary:
        errors.append("缺少 summary 本期总结")
    elif summary and (len(summary) < 30 or len(summary) > 260):
        errors.append(f"summary 长度不合规（{len(summary)} 字，需 30~260 字）")

    raw_selected = data.get("selected")
    if raw_selected is None:
        raw_selected = []
    if not isinstance(raw_selected, list):
        errors.append("selected 必须是列表")
        raw_selected = []

    clean_selected = []
    seen_sel_keys = set()
    vendor_counts = Counter()
    for idx, item in enumerate(raw_selected, 1):
        if not isinstance(item, dict):
            errors.append(f"selected[{idx}] 不是对象")
            continue
        url = str(item.get("url") or "").strip()
        tag = str(item.get("tag") or "").strip()
        reason = re.sub(r"\s+", " ", str(item.get("reason") or "")).strip()
        if not url:
            errors.append(f"selected[{idx}] 缺少 url")
            continue
        if tag not in DIGEST_SELECTED_TAGS:
            errors.append(
                f"selected[{idx}] tag 非法：{tag!r}（仅允许 {' / '.join(DIGEST_SELECTED_TAGS)}）")
            continue
        ukey = _article_key(url)
        if ukey in rel_by_key:
            errors.append(f"selected[{idx}] 与本期模型发布重复：{url}")
            continue
        cand = cand_by_key.get(ukey)
        if cand is None:
            errors.append(f"selected[{idx}] url 不在本期清洗后候选中：{url}")
            continue
        canon_key = _article_key(cand["url"])
        if canon_key in seen_sel_keys:
            continue
        if len(clean_selected) >= limit:
            errors.append(f"selected[{idx}] 超过单期上限（最多 {limit} 篇）")
            continue
        if vendor_counts[cand["vendor_id"]] >= per_vendor:
            errors.append(f"selected[{idx}] 超过单厂商上限（{cand['vendor_id']} > {per_vendor}）")
            continue
        if not 15 <= len(reason) <= 120:
            errors.append(f"selected[{idx}] reason 长度不合规（{len(reason)} 字，需 15~120 字）")
            continue
        seen_sel_keys.add(canon_key)
        vendor_counts[cand["vendor_id"]] += 1
        clean_selected.append({"tag": tag, "url": cand["url"], "reason": reason})

    monthly_analysis = []
    if kind == "monthly" and (require_monthly_analysis or data.get("monthly_analysis") is not None):
        evidence = _digest_monthly_evidence(changes, releases, candidates)
        raw = data.get("monthly_analysis")
        if not isinstance(raw, list) or (has_content and not raw) or len(raw) > 4:
            errors.append("月报 monthly_analysis 必须是 1~4 个有证据的独立主题")
        else:
            topics = set()
            for item in raw:
                if not isinstance(item, dict):
                    errors.append("月报主题必须是对象")
                    continue
                topic = str(item.get("topic") or "").strip()
                insight = re.sub(r"\\s+", " ", str(item.get("insight") or "")).strip()
                refs = item.get("refs")
                if (topic not in {"额度与成本", "模型与能力", "工程趋势", "下月关注"}
                        or topic in topics or not 25 <= len(insight) <= 240
                        or not isinstance(refs, list) or not 1 <= len(refs) <= 6
                        or any(not isinstance(ref, str) or ref not in evidence for ref in refs)):
                    errors.append(f"月报主题 {topic!r} 内容或证据不合规")
                    continue
                topics.add(topic)
                monthly_analysis.append({"topic": topic, "insight": insight, "refs": list(dict.fromkeys(refs))})
            if has_content and "下月关注" not in topics:
                errors.append("月报缺少基于本月证据的下月关注")
    elif kind == "weekly" and data.get("monthly_analysis"):
        errors.append("周报不得使用月度分析结构")

    if errors:
        return None, errors

    curator = str(data.get("curator") or default_curator).strip() or default_curator
    if curator not in ("agent", "llm"):
        curator = default_curator
    model = str(data.get("model") or default_model).strip() or default_model
    curated_at = str(data.get("curated_at") or today_str or date.today().isoformat()).strip()
    return {
        "schema_version": 2,
        "kind": kind,
        "period": period,
        "curator": curator,
        "model": model,
        "curated_at": curated_at,
        "summary": summary,
        "selected": clean_selected,
        **({"monthly_analysis": monthly_analysis} if monthly_analysis else {}),
    }, []


def _digest_policy_copy(summary: str) -> str:
    """报告只呈现政策事实；维护备注仍保留在原始变更日志。"""
    summary = re.sub(
        r"[，；。](?:因此需更新[ a-z_]+示例并说明下架状态|导航栏调整不构成事实变化|"
        r"免费模型清单需补充这两款|档案与攻略中“\$100\+最高 \$200/合计 \$300”的数字与官方页不符)[。！]?$",
        "", summary).strip()
    summary = summary.replace("列表已包含档案中作为示例的 ", "列表已包含 ")
    return summary.rstrip("。") + "。" if summary else ""


def _digest_render_md(issue: dict, site_base: str) -> str:
    """单期 Markdown。结构固定，浏览页 / RSS / 复制外发共用这一份。"""
    kind = issue["kind"]
    period = issue["period"]
    start, end = issue["start"], issue["end"]
    title = issue["title"]
    counts = issue["counts"]
    curator = issue.get("curator", "none")
    curated = curator in ("agent", "llm")
    summary_text = (issue.get("summary_text") or "").strip()
    lines = [
        "---",
        f"id: {kind}-{period}",
        f"kind: {kind}",
        f"period: {period}",
        f"title: {title}",
        f"start: {start}",
        f"end: {end}",
        f"updated: {issue['updated']}",
        f"status: {issue['status']}",
        f"curator: {curator}",
        f"changes: {counts['changes']}",
        f"releases: {counts['releases']}",
        f"shown_changes: {counts['shown_changes']}",
        f"shown_releases: {counts['shown_releases']}",
        f"articles: {counts['articles']}",
        f"selected: {counts['selected']}",
        "---",
        "",
        f"# {title}",
        "",
        f"> {start} 至 {end}：{counts['articles']} 篇厂商动态、"
        f"{counts['changes']} 条额度与政策变化、{counts['releases']} 条模型发布公告。",
        "",
    ]

    if curated and summary_text:
        lines += ["## 本周要点" if kind == "weekly" else "## 本月要点", "", summary_text, ""]

    def change_md(e):
        vid = e.get("vendor_id", "")
        anchor = (issue.get("anchors") or {}).get(vid, "")
        if site_base and vid:
            link = _digest_site_url(site_base, f"vendors/{vid}/")
        elif anchor:
            link = f"{REPO_URL}#{anchor}"
        else:
            link = _digest_site_url(site_base, "?tab=quotas")
        summary = _digest_policy_copy(e.get("summary") or "")
        return (f"- **{e['date']} · {e.get('brand', '')}**：{summary}"
                f" [厂商档案]({_digest_url(link)})")

    def release_md(r):
        # 公告标题已写明的型号不再抄一遍。
        title_lower = r["title"].casefold()
        models = " / ".join(m for m in r["models"] if m.casefold() not in title_lower)
        suffix = f"（{_digest_link_text(models)}）" if models else ""
        row = (f"- **{r['date']} · {r['brand']}**："
               f"{_digest_md_link(r['title'], _digest_url(r['url']))}{suffix}")
        reader = _digest_reader_links(issue["root"], r["vendor_id"], r["url"], site_base)
        if reader:
            row += f" · {' · '.join(reader)}"
        return row

    if kind == "monthly" and issue.get("monthly_analysis"):
        lines += ["## 月度趋势与决策", ""]
        evidence = _digest_monthly_evidence(issue["changes"], issue["releases"], issue.get("candidates", []))
        for item in issue["monthly_analysis"]:
            refs = []
            for ref in item["refs"]:
                source = evidence.get(ref)
                if not source:
                    continue
                source_kind, row = source
                if source_kind == "change":
                    label = f"{row['date']} {row['brand']}"
                    url = f"{REPO_URL}/blob/main/{CHANGELOG_MD}#{row['date']}"
                else:
                    label, url = row["title"], row["url"]
                refs.append(_digest_md_link(label, _digest_url(url)))
            lines += [f"### {item['topic']}", "", item["insight"], "",
                      "依据：" + " · ".join(refs), ""]
    if issue["changes"] and kind == "weekly":
        heading = "## 额度与政策变化"
        if counts["shown_changes"] < counts["changes"]:
            heading += f"（{counts['shown_changes']} / {counts['changes']} 条）"
        lines += [heading, ""]

        shown_changes = issue["shown_changes"]
        lines.extend(change_md(e) for e in shown_changes)
        lines.append("")

    if issue["releases"] and kind == "weekly":
        heading = "## 原厂新模型发布"
        if counts["shown_releases"] < counts["releases"]:
            heading += f"（{counts['shown_releases']} / {counts['releases']} 条）"
        lines += [heading, ""]

        lines.extend(release_md(r) for r in issue["shown_releases"])
        lines.append("")

    if issue["selected"]:
        lines += ["## 本期精选" if curated else "## 官方动态速览", ""]
        for a in issue["selected"]:
            tag_prefix = f"`{a['tag']}` " if a.get("tag") else ""
            row = (f"- {tag_prefix}**{a['date']} · {a['brand']}**："
                   f"{_digest_md_link(a['title'], _digest_url(a['url']))}")
            if a.get("reader"):
                row += f" · {' · '.join(a['reader'])}"
            if a.get("reason"):
                row += f"。{a['reason']}"
            elif a.get("excerpt"):
                row += f"。{a['excerpt']}"
            lines.append(row)
        lines.append("")

    if kind == "monthly":
        if issue["changes"]:
            lines += ["## 附录：月内额度与政策记录（按厂商）", "",
                      "保留公告顺序与原始变化；同一字段有后续调整时，不把旧值当作期末状态。", ""]
            for group in _digest_monthly_changes(issue["changes"]):
                lines += [f"### {group['brand']}（{len(group['events'])} 条）", ""]
                lines.extend(change_md(e) for e in group["events"])
                lines.append("")
        if issue["releases"]:
            lines += ["## 附录：原厂模型发布记录", ""]
            lines.extend(release_md(r) for r in issue["releases"])
            lines.append("")
    else:
        shown_ids = {id(e) for e in issue["shown_changes"]}
        remaining_changes = [e for e in issue["changes"] if id(e) not in shown_ids]
        if remaining_changes:
            lines += ["## 其他额度与政策记录", "", "部分方案后来已有调整。", ""]
            lines.extend(change_md(e) for e in remaining_changes)
            lines.append("")
        remaining_releases = issue["releases"][len(issue["shown_releases"]):]
        if remaining_releases:
            lines += ["## 其他原厂发布公告", ""]
            lines.extend(release_md(r) for r in remaining_releases)
            lines.append("")

    lines += [
        f"订阅：[周报 RSS]({_digest_url(_digest_site_url(site_base, 'feeds/llm-weekly.xml'))})"
        f" · [月报 RSS]({_digest_url(_digest_site_url(site_base, 'feeds/llm-monthly.xml'))})"
        f" · [全部动态]({_digest_url(_digest_site_url(site_base, ''))})",
        "",
    ]
    return "\n".join(lines)


def _digest_feed(kind: str, issues: list[dict], out_dir: Path, base_url: str,
                 site_base: str) -> bool:
    """把某一类周报 / 月报写成 RSS；无期数时删除旧文件（避免订阅者看到空源）。"""
    fname = WEEKLY_FEED if kind == "weekly" else MONTHLY_FEED
    rows = [i for i in issues if i["kind"] == kind][:DIGEST_FEED_LIMIT]
    if not rows:
        old = out_dir / fname
        if old.exists():
            old.unlink()
        return False
    items: list[str] = []
    for issue in rows:
        link = _digest_site_url(site_base, f"digest.html?kind={kind}&period={issue['period']}")
        item_xml = [
            "    <item>",
            f"      <title>{_rss_esc(issue['title'])}</title>",
            f"      <link>{_rss_esc(link)}</link>",
            f'      <guid isPermaLink="true">{_rss_esc(link)}</guid>',
        ]
        pub = _rss_pubdate(issue["updated"])
        if pub:
            item_xml.append(f"      <pubDate>{pub}</pubDate>")
        item_xml.append(f"      <description>{_rss_esc(issue['summary'])}</description>")
        item_xml.append(f"      <content:encoded>{_rss_cdata(issue['html'])}</content:encoded>")
        item_xml.append("    </item>")
        items.append("\n".join(item_xml))
    channel = _rss_channel(
        "LLM 情报周报" if kind == "weekly" else "LLM 情报月报",
        ("每周一更新上周周报。" if kind == "weekly" else "每月 1 日更新上月月报。")
        + "包含额度与政策变化、模型发布和技术文章。",
        items,
        f"{base_url.rstrip('/')}/{fname}" if base_url else "",
        rows[0]["updated"],
        site_url=_digest_site_url(site_base, "digest.html") if site_base else REPO_URL,
    )
    return _rss_write(out_dir / fname, channel)


def _digest_target_periods(root: Path, today: date, curations: dict[str, dict]) -> list[dict]:
    """合并常规窗口、冻结台账与磁盘已有历史期数（只收已结束周期，永久保留不删旧）。"""
    today_s = today.isoformat()
    by_key: dict[tuple[str, str], dict] = {}
    for p in digest_periods(today):
        by_key[(p["kind"], p["period"])] = p
    for key in curations:
        if ":" not in key:
            continue
        kind, period = key.split(":", 1)
        spec = _parse_period_spec(kind, period)
        if spec and spec["end"] < today_s:
            by_key.setdefault((kind, period), spec)
    out_root = root / "docs" / DIGESTS_DIR
    for kind in ("weekly", "monthly"):
        kdir = out_root / kind
        if not kdir.is_dir():
            continue
        for md_path in kdir.glob("*.md"):
            spec = _parse_period_spec(kind, md_path.stem)
            if spec and spec["end"] < today_s:
                by_key.setdefault((kind, spec["period"]), spec)
    weekly = sorted((p for (k, _per), p in by_key.items() if k == "weekly"),
                    key=lambda p: p["period"], reverse=True)
    monthly = sorted((p for (k, _per), p in by_key.items() if k == "monthly"),
                     key=lambda p: p["period"], reverse=True)
    return weekly + monthly


def _digest_collect_period_inputs(
    root: Path,
    intel_list: list[VendorIntel],
    changelog_text: str,
    releases: list[dict],
    period_spec: dict,
    *,
    site_base: str = "",
    today_s: str = "",
    decision_scores: dict[str, dict] | None = None,
    frozen_keys: frozenset[str] = frozenset(),
) -> dict:
    """收集单期策展与渲染所需的全部事实输入（changes / first-party releases / cleaned candidates）。"""
    intel_by_id = {v.vendor_id: v for v in intel_list}
    data_end = min(period_spec["end"], today_s) if today_s else period_spec["end"]
    changes = _digest_changes_for(changelog_text, period_spec["start"], data_end, intel_by_id)
    rel = _digest_releases_for(releases, period_spec["start"], data_end, intel_by_id)
    used = {_article_key(r["url"]) for r in rel}
    per_vendor = (DIGEST_WEEKLY_PER_VENDOR if period_spec["kind"] == "weekly"
                  else DIGEST_MONTHLY_PER_VENDOR)
    limit = (DIGEST_WEEKLY_ARTICLES if period_spec["kind"] == "weekly"
             else DIGEST_MONTHLY_ARTICLES)
    if decision_scores is None:
        decision_scores = load_digest_scores(root / DIGEST_SCORES_FILE)
    candidates, total, latest_article = _digest_candidate_articles(
        root, intel_list, period_spec["start"], data_end, used,
        site_base=site_base, intel_by_id=intel_by_id,
        decision_scores=decision_scores, frozen_keys=frozen_keys)
    return {
        "changes": changes,
        "releases": rel,
        "candidates": candidates,
        "total": total,
        "latest_article": latest_article,
        "limit": limit,
        "per_vendor": per_vendor,
        "intel_by_id": intel_by_id,
    }


def write_digests(root: Path, intel_list: list[VendorIntel], changelog_text: str,
                  releases: list[dict], anchors: dict[str, str], *,
                  feeds_dir: Path, feeds_base: str = "",
                  today: date | None = None,
                  curations: dict[str, dict] | None = None) -> tuple[list[dict], dict]:
    """生成周报 / 月报：Markdown 语料 + JSON 索引 + 两条 RSS（不改写策展台账）。"""
    today = today or date.today()
    today_s = today.isoformat()
    site_base = _feeds_site_base(feeds_base)
    if curations is None:
        curations = load_digest_curations(root / DIGEST_CURATIONS_FILE)
    decision_scores = load_digest_scores(root / DIGEST_SCORES_FILE)
    issues: list[dict] = []
    for p in _digest_target_periods(root, today, curations):
        ckey = f"{p['kind']}:{p['period']}"
        raw_cur = curations.get(ckey)
        is_legacy = raw_cur is not None and not _is_v2_curation(raw_cur)
        picks = raw_cur.get("selected") if raw_cur and not is_legacy else None
        evidence_refs = [ref for theme in (raw_cur or {}).get("monthly_analysis", []) or []
                         if isinstance(theme, dict) for ref in theme.get("refs", []) or []
                         if isinstance(ref, str) and ref.startswith(("http://", "https://"))]
        frozen_keys = frozenset([_article_key(str(item.get("url") or "")) for item in picks or []]
                                + [_article_key(ref) for ref in evidence_refs])
        bundle = _digest_collect_period_inputs(
            root, intel_list, changelog_text, releases, p,
            site_base=site_base, today_s=today_s,
            decision_scores=decision_scores, frozen_keys=frozen_keys)
        changes = bundle["changes"]
        rel = bundle["releases"]
        candidates = bundle["candidates"]
        total = bundle["total"]
        latest_article = bundle["latest_article"]
        if not changes and not rel and not total:
            continue

        validated_cur = None
        if raw_cur is not None:
            validated_cur, errs = validate_digest_curation(
                raw_cur, changes, rel, candidates,
                kind=p["kind"], period=p["period"],
                limit=bundle["limit"], per_vendor=bundle["per_vendor"],
                default_curator=str(raw_cur.get("curator") or "agent"),
                default_model=str(raw_cur.get("model") or "agent"),
                today_str=today_s,
                allow_legacy=is_legacy)
            if errs:
                print(f"  [warn] 策展条目 {ckey} 校验未通过（将按未策展渲染）：{'; '.join(errs)}",
                      file=sys.stderr)

        if validated_cur is not None:
            cand_map = {_article_key(a["url"]): a for a in candidates}
            selected = []
            for sel in validated_cur["selected"]:
                base_art = dict(cand_map[_article_key(sel["url"])])
                base_art["reason"] = sel["reason"]
                if sel.get("tag"):
                    base_art["tag"] = sel["tag"]
                selected.append(base_art)
            selected.sort(key=lambda a: (a.get("date", ""), a.get("brand", "")),
                          reverse=True)
            summary_text = validated_cur.get("summary", "")
            curator = validated_cur["curator"]
            curated_model = validated_cur["model"]
        else:
            if frozen_keys:
                # 仍有失效引用时，速览必须使用正常预筛，不能沿用冻结豁免。
                candidates = _digest_collect_period_inputs(
                    root, intel_list, changelog_text, releases, p, site_base=site_base,
                    today_s=today_s, decision_scores=decision_scores)["candidates"]
            selected = _digest_pick_fallback_articles(
                candidates, limit=bundle["limit"], per_vendor=bundle["per_vendor"])
            summary_text = ""
            curator = "none"
            curated_model = ""
            is_legacy = False

        dates = ([e["date"] for e in changes]
                 + [r["date"] for r in rel]
                 + [a["date"] for a in selected]
                 + ([latest_article] if latest_article else []))
        updated = max(dates) if dates else p["end"]
        status = "open" if p["end"] >= today_s else "closed"
        period = p["period"]
        title = (f"{period.split('-')[0]} 年第 {int(period.split('-W')[1])} 周 LLM 情报周报"
                 if p["kind"] == "weekly" else
                 f"{period.split('-')[0]} 年 {int(period.split('-')[1])} 月 LLM 情报月报")
        shown_changes = _digest_changes_preview(changes) if p["kind"] == "weekly" else []
        shown_releases = rel[:DIGEST_RELEASES_LIMIT] if p["kind"] == "weekly" else []
        counts = {"changes": len(changes), "releases": len(rel),
                  "shown_changes": len(shown_changes), "shown_releases": len(shown_releases),
                  "articles": total, "selected": len(selected)}
        issue = {
            "kind": p["kind"], "period": period, "title": title,
            "start": p["start"], "end": p["end"], "updated": updated,
            "status": status, "curator": curator, "curated_model": curated_model,
            "summary_text": summary_text, "legacy_curation": is_legacy,
            "monthly_analysis": (validated_cur or {}).get("monthly_analysis", []),
            "candidates": candidates,
            "changes": changes, "releases": rel,
            "shown_changes": shown_changes,
            "shown_releases": shown_releases,
            "selected": selected, "counts": counts, "anchors": anchors,
            "intel_by_id": bundle["intel_by_id"],
            "root": root, "site_base": site_base,
        }
        issue["path"] = f"{DIGESTS_DIR}/{p['kind']}/{period}.md"
        sel_label = "篇精选" if curator != "none" else "篇速览"
        fallback_summary = _digest_short(
            "；".join(
                ([f"{len(changes)} 条额度/政策变化"] if changes else [])
                + ([f"{len(rel)} 个原厂模型发布"] if rel else [])
                + ([f"{len(selected)} {sel_label}"] if selected else [])
            ) or "本期暂无条目", 120)
        issue["summary"] = _digest_short(summary_text, 140) if summary_text else fallback_summary
        issue["markdown"] = _digest_render_md(issue, site_base)
        html_body = issue["markdown"].split("---\n", 2)[-1] \
            if issue["markdown"].startswith("---\n") else issue["markdown"]
        issue["html"] = _md_to_html(html_body)
        issues.append(issue)

    docs = root / "docs"
    written = 0
    for issue in issues:
        path = docs / issue["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        text = issue["markdown"]
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if old != text:
            _atomic_write_text(path, text)
            written += 1
    feeds_dir.mkdir(parents=True, exist_ok=True)
    index = {
        "fields": ["kind", "period", "title", "start", "end", "updated", "status",
                   "curator", "path", "summary", "counts"],
        "count": len(issues),
        "digests": [
            {"kind": i["kind"], "period": i["period"], "title": i["title"],
             "start": i["start"], "end": i["end"], "updated": i["updated"],
             "status": i["status"], "curator": i["curator"],
             "path": i["path"], "summary": i["summary"],
             "counts": i["counts"]}
            for i in issues
        ],
    }
    wrote_index = _write_json(feeds_dir / DIGEST_INDEX, index)
    wrote_weekly = _digest_feed("weekly", issues, feeds_dir, feeds_base, site_base)
    wrote_monthly = _digest_feed("monthly", issues, feeds_dir, feeds_base, site_base)
    return issues, {"written": written, "index": wrote_index,
                    "weekly": wrote_weekly, "monthly": wrote_monthly}


DIGEST_CURATE_SYSTEM = """你是开源情报站 free-llm-intel 的编辑，负责把本周期清洗后的「额度/政策变化、第一方原厂模型发布、官方动态候选」提炼成周报/月报策展 JSON。

硬性规则（违反任一条都会被程序拒收）：
1. 只输出严格 JSON，不要 Markdown 围栏或额外解释；不得输出已取消的 `highlights` 字段。
2. `summary`（单段连贯中文总结，30~260 字，建议 80~160 字）：
   - 做跨条目的整体态势收口（例如免费层整体收紧还是放宽、哪类模型/能力发布集中、开发者最需留意的动向）；
   - 周报写最先要做的动作（迁移、续用、重算费用或限流），月报串联有事实支撑的趋势与例外，不拼接周报。
   - 明确是当期状态；同一方案以期内最新记录为准，分开公告日和生效日，不把过期活动、试用、赠额、充值抵扣或付费优惠说成常驻免费。
   - 登记册没有某类记录不等于厂商没有变化。个别厂商案例不代表行业；不推断未证实的截止时间、适用资格或实际收益。
   - 不复述下方列表，不写生成方式、模型、内部校验、读者已经知道的栏目含义；不要写成列表。
3. `selected`（最多 `limit` 篇，周报 ≤5、月报 ≤8；同一 `vendor_id` 不超过 `per_vendor` 篇；只从 `candidates` 挑选，不得与 `releases` 同 URL 重复；没有值得推荐的干货时允许输出 `[]`，宁缺毋滥）：
   - 每条结构：`{"tag": "省钱|避坑|实测|工程|工具", "url": "原样复制 candidates 中的 url", "reason": "一句中文推荐理由（15~120字，直接说具体用处，不复述标题，不用「读完能」等套话；厂商实测不写成收益保证）"}`。
   - 只选对开发者有实质帮助的文章。每篇按主要用途贴一个标签；下列标签判据另附。
   - 明确排除：与 `releases` 同事件或跨周重复的新模型二次通稿、冷门单模型常规下线、纯企业大客户案例或无实质动作的公关通稿。
   - published_tag 已在其他期采用，同一 URL 沿用它，不能改贴。decision 中的建议不是判定，不确定时直接读正文，不靠标题或分数猜。"""
DIGEST_CURATE_SYSTEM += "\n\n" + DIGEST_TAG_TIE_BREAK + "\n" + "\n".join(
    f"- {tag}：{rule}" for tag, rule in DIGEST_TAG_RULES.items())



def _resolve_period_arg(target: str) -> dict | None:
    """把 `weekly:2026-W49` / `2026-W49` / `monthly:2026-11` / `2026-11` 解析为周期字典。"""
    raw = (target or "").strip()
    if ":" in raw:
        kind, period = raw.split(":", 1)
        return _parse_period_spec(kind.strip(), period.strip())
    if "-W" in raw.upper():
        return _parse_period_spec("weekly", raw.upper())
    return _parse_period_spec("monthly", raw)


def _load_digest_disk_context(root: Path, args) -> tuple[list[VendorIntel], str, list[dict]]:
    """离线加载周报/月报策展所需的归档、变更日志与原厂发布雷达（只读，不触网）。"""
    yaml_path = (root / args.yaml).resolve() if not Path(args.yaml).is_absolute() else Path(args.yaml)
    vendors, sources = parse_yaml(yaml_path)
    grouped = group_sources_by_vendor(sources)
    snapshots = SnapshotState(root)
    news_md_path = (root / args.news_md) if not Path(args.news_md).is_absolute() else Path(args.news_md)
    feeds_dir = (root / args.feeds_dir) if not Path(args.feeds_dir).is_absolute() else Path(args.feeds_dir)
    page_states = snapshots.news_pages
    legacy_orig = None
    if page_states is None:
        news_text = news_md_path.read_text(encoding="utf-8") if news_md_path.exists() else ""
        page_states = _parse_news_md_page_states(news_text)
        legacy_orig = load_original_titles(feeds_dir / "articles.json")
    intel_list = rebuild_intel_from_disk(
        vendors, grouped, page_states, news_md_path.parent / "llm-news", legacy_orig)
    cl_path = root / CHANGELOG_MD
    changelog_text = cl_path.read_text(encoding="utf-8") if cl_path.exists() else ""
    releases = extract_model_releases(intel_list)
    return intel_list, changelog_text, releases


def _digest_packet_candidates(candidates: list[dict], *,
                              limit: int = DIGEST_CANDIDATE_PACKET_LIMIT,
                              per_vendor: int = DIGEST_CANDIDATE_PACKET_PER_VENDOR) -> list[dict]:
    """候选包限流切片：首轮单厂商最多收 per_vendor 篇，余量再按总分补齐到 limit。"""
    picked: list[dict] = []
    picked_keys: set[str] = set()
    counts: Counter = Counter()
    for a in candidates:
        if counts[a["vendor_id"]] >= per_vendor:
            continue
        picked.append(a)
        picked_keys.add(_article_key(a["url"]))
        counts[a["vendor_id"]] += 1
        if len(picked) >= limit:
            return picked
    for a in candidates:
        key = _article_key(a["url"])
        if key in picked_keys:
            continue
        picked.append(a)
        picked_keys.add(key)
        if len(picked) >= limit:
            break
    return picked


def _digest_published_tags(curations: dict, *, except_period: str = "") -> dict[str, dict[str, str]]:
    """跨期标签只用获选文章 URL，保留片段以区分同页不同文章。"""
    tags: dict[str, dict[str, str]] = {}
    for period, curation in curations.items():
        if period == except_period or not isinstance(curation, dict):
            continue
        rows = curation.get("selected")
        if not isinstance(rows, list):
            continue
        for row in rows:
            if (not isinstance(row, dict) or not isinstance(row.get("url"), str) or not row["url"]
                    or row.get("tag") not in DIGEST_SELECTED_TAGS):
                continue
            tags.setdefault(_article_key(row["url"]), {})[period] = row["tag"]
    return tags


def _digest_conflicting_tags(curations: dict, urls: set[str]) -> list[str]:
    index = _digest_published_tags(curations)
    return [f"同一篇精选的标签不一致：{url}（"
            + "，".join(f"{period}={tag}" for period, tag in sorted(index[url].items()))
            + "）；请同批更新相关期数"
            for url in sorted(urls & index.keys()) if len(set(index[url].values())) > 1]


def build_digest_packet(root: Path, intel_list: list[VendorIntel], changelog_text: str,
                        releases: list[dict], period_spec: dict, *,
                        today: date | None = None) -> dict:
    """导出单期策展数据包（供本地 agent 或 --ai-digests 消费）。"""
    today = today or date.today()
    bundle = _digest_collect_period_inputs(
        root, intel_list, changelog_text, releases, period_spec,
        site_base="", today_s=today.isoformat())
    ckey = f"{period_spec['kind']}:{period_spec['period']}"
    published = _digest_published_tags(load_digest_curations(root / DIGEST_CURATIONS_FILE),
                                      except_period=ckey)
    packet_cands: list[dict] = []
    weekly_picks = set()
    if period_spec["kind"] == "monthly":
        for key, edition in load_digest_curations(root / DIGEST_CURATIONS_FILE).items():
            if not key.startswith("weekly:"):
                continue
            week = _parse_period_spec("weekly", edition.get("period", ""))
            if week and week["start"] <= period_spec["end"] and week["end"] >= period_spec["start"]:
                weekly_picks.update(_article_key(item["url"]) for item in edition.get("selected", []) if item.get("url"))
    for a in _digest_packet_candidates(bundle["candidates"]):
        row = {
            "date": a["date"],
            "vendor_id": a["vendor_id"],
            "brand": a["brand"],
            "title": a["title"],
            "original_title": a["original_title"],
            "url": a["url"],
            "preview": _digest_excerpt(root, a["vendor_id"], a["raw_url"], limit=450),
        }
        prior = set(published.get(_article_key(a["url"]), {}).values())
        if len(prior) == 1:
            row["published_tag"] = next(iter(prior))
        if "decision" in a:
            row["decision"] = a["decision"]
        if period_spec["kind"] == "monthly":
            row["already_in_weekly"] = _article_key(row["url"]) in weekly_picks
        packet_cands.append(row)
    return {
        "kind": period_spec["kind"],
        "period": period_spec["period"],
        "start": period_spec["start"],
        "end": period_spec["end"],
        "limit": bundle["limit"],
        "per_vendor": bundle["per_vendor"],
        "selected_tags": list(DIGEST_SELECTED_TAGS),
        "total_articles": bundle["total"],
        "changes": [
            {
                "ref": e["ref"],
                "date": e["date"],
                "vendor_id": e["vendor_id"],
                "brand": e["brand"],
                "summary": e["summary"],
                "fields": [f for f, _chg in (e.get("diffs") or [])],
            }
            for e in bundle["changes"]
        ],
        "releases": [
            {
                "date": r["date"],
                "vendor_id": r["vendor_id"],
                "brand": r["brand"],
                "models": r["models"],
                "title": r["title"],
                "url": r["url"],
            }
            for r in bundle["releases"]
        ],
        "candidates": packet_cands,
        **({"monthly_change_groups": [
            {"vendor_id": g["vendor_id"], "brand": g["brand"],
             "refs": [e["ref"] for e in g["events"]],
             "net": {field: values for field, values in g["net"].items()
                     if len(values["before"]) + len(values["after"]) <= 1200}}
            for g in _digest_monthly_changes(bundle["changes"])]}
           if period_spec["kind"] == "monthly" else {}),
        "_bundle": bundle,
    }


def apply_digest_curations(root: Path, payload: dict, intel_list: list[VendorIntel],
                           changelog_text: str, releases: list[dict], *,
                           today: date | None = None,
                           keep_frozen: bool = False) -> tuple[list[str], list[str]]:
    """校验并写入单条或批量策展 JSON 到 `digest_curations.json`。"""
    today = today or date.today()
    today_s = today.isoformat()
    if isinstance(payload, dict) and isinstance(payload.get("curations"), dict):
        items = list(payload["curations"].values())
    elif isinstance(payload, dict):
        items = [payload]
    else:
        return [], ["输入必须是 JSON 对象"]

    cur_path = root / DIGEST_CURATIONS_FILE
    curations = load_digest_curations(cur_path)
    saved: list[str] = []
    errors: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            errors.append("存在非对象的策展条目")
            continue
        kind = str(item.get("kind") or "").strip()
        period = str(item.get("period") or "").strip()
        spec = _parse_period_spec(kind, period)
        if not spec:
            errors.append(f"非法周期标识：{kind!r} / {period!r}")
            continue
        if spec["end"] >= today_s:
            errors.append(f"进行中的周期不允许冻结策展：{kind}:{period}")
            continue
        # 编辑旧报时只为同一期已有选文保留评分豁免；日期与发布去重仍照常校验。
        old_picks = (curations.get(f"{kind}:{period}", {}).get("selected") or []) if keep_frozen else []
        prior = curations.get(f"{kind}:{period}", {}) if keep_frozen else {}
        old_refs = [ref for theme in prior.get("monthly_analysis", []) or []
                    if isinstance(theme, dict) for ref in theme.get("refs", []) or []
                    if isinstance(ref, str) and ref.startswith(("http://", "https://"))]
        frozen_keys = frozenset([_article_key(x["url"]) for x in old_picks
                                if isinstance(x, dict) and isinstance(x.get("url"), str) and x["url"]]
                                + [_article_key(ref) for ref in old_refs])
        bundle = _digest_collect_period_inputs(
            root, intel_list, changelog_text, releases, spec, today_s=today_s,
            frozen_keys=frozen_keys)
        cleaned, errs = validate_digest_curation(
            item, bundle["changes"], bundle["releases"], bundle["candidates"],
            kind=spec["kind"], period=spec["period"],
            limit=bundle["limit"], per_vendor=bundle["per_vendor"],
            default_curator=str(item.get("curator") or "agent"),
            default_model=str(item.get("model") or "agent"),
            today_str=today_s, require_monthly_analysis=kind == "monthly")
        if errs or cleaned is None:
            errors.extend(f"{kind}:{period}: {e}" for e in errs)
            continue
        ckey = f"{spec['kind']}:{spec['period']}"
        curations[ckey] = cleaned
        saved.append(ckey)
    if saved and not errors:
        touched = {_article_key(pick["url"]) for key in saved for pick in curations[key]["selected"]}
        conflicts = _digest_conflicting_tags(curations, touched)
        if conflicts:
            return [], conflicts
        save_digest_curations(cur_path, curations)
    return saved, errors


def curate_digests_with_llm(root: Path, intel_list: list[VendorIntel],
                            changelog_text: str, releases: list[dict], *,
                            limit: int = 0, force_periods: set[str] | None = None,
                            today: date | None = None,
                            call_llm_fn=None) -> tuple[int, int]:
    """用现有 LLM 通道为未冻结的已结束周期生成并冻结策展条目。返回 (成功数, 失败数)。"""
    import os
    import ai_review
    today = today or date.today()
    today_s = today.isoformat()
    force = set(force_periods or ())
    cur_path = root / DIGEST_CURATIONS_FILE
    curations = load_digest_curations(cur_path)

    todo: list[dict] = []
    for p in digest_periods(today):
        ckey = f"{p['kind']}:{p['period']}"
        if (_digest_is_frozen(curations, p) and ckey not in force and p["period"] not in force):
            continue
        todo.append(p)
    if not todo:
        print("  [ai-digests] 所有最近已结束周期均已冻结策展，无需调用模型。")
        return 0, 0

    model = ""
    backend = "llm"
    if call_llm_fn is None:
        try:
            backend = ai_review.resolve_backend()
            backend_err = ai_review.backend_config_error(backend)
        except ai_review.AiReviewError as exc:
            backend, backend_err = "", str(exc)
        if backend_err:
            print(f"  [ai-digests] 已跳过：{backend_err}", file=sys.stderr)
            return 0, 0

        def call_llm_fn(prompt):
            nonlocal model
            text, model = ai_review.generate_json_with_model(
                prompt, system=DIGEST_CURATE_SYSTEM, model=ai_review.configured_model(backend),
                backend=backend)
            return text

    done = failed = 0
    for p in todo:
        if limit and done >= limit:
            break
        packet = build_digest_packet(root, intel_list, changelog_text, releases, p, today=today)
        bundle = packet.pop("_bundle")
        if not packet["changes"] and not packet["releases"] and not packet["candidates"]:
            continue
        ckey = f"{p['kind']}:{p['period']}"
        prompt = (
            f"请为 {ckey}（{p['start']} 至 {p['end']}）生成周报/月报策展 JSON。\n"
            f"limit={packet['limit']}, per_vendor={packet['per_vendor']}\n\n"
            + json.dumps(packet, ensure_ascii=False, indent=2)
        )
        try:
            raw = call_llm_fn(prompt)
            parsed = ai_review.parse_json_loose(raw)
        except ai_review.AiReviewAbort as exc:
            print(f"  [ai-digests] 中止：{exc}", file=sys.stderr)
            break
        except Exception as exc:
            failed += 1
            print(f"  [ai-digests] {ckey} 调用/解析失败：{type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        cleaned, errs = validate_digest_curation(
            parsed, bundle["changes"], bundle["releases"], bundle["candidates"],
            kind=p["kind"], period=p["period"],
            limit=bundle["limit"], per_vendor=bundle["per_vendor"],
            default_curator="llm", default_model=model or backend, today_str=today_s,
            require_monthly_analysis=p["kind"] == "monthly")
        if errs or cleaned is None:
            failed += 1
            print(f"  [ai-digests] {ckey} 校验未通过：{'; '.join(errs)}", file=sys.stderr)
            continue
        touched = {_article_key(pick["url"]) for pick in cleaned["selected"]}
        updated = {**curations, ckey: cleaned}
        conflicts = _digest_conflicting_tags(updated, touched)
        if conflicts:
            failed += 1
            print(f"  [ai-digests] {ckey} 校验未通过：{'; '.join(conflicts)}", file=sys.stderr)
            continue
        curations = updated
        save_digest_curations(cur_path, curations)
        done += 1
        print(f"  [ai-digests] 已冻结策展 {ckey}（{len(cleaned['selected'])} 篇精选）")
    return done, failed


# ---------------------------------------------------------------------------
# 页面快照变化检测（仅快照、不理解语义；语义判断由 ai_review 的 LLM 完成）
# ---------------------------------------------------------------------------

SNAPSHOT_STATE = "llm-intel-state.json"

#: 例行复查：每次巡检最多顺带核查几家长期未变的厂商（分批轮完存量，控免费层 RPD）
STALE_REVIEW_PER_RUN = 4
#: 默认例行复查周期（天）：超过这个周期没核查过的厂商进核查队列。
#: 每轮只顺带核查 STALE_REVIEW_PER_RUN 家，存量积压时实际间隔会长于此。
STALE_REVIEW_DAYS = 45
REVIEW_CONTEXT_CHARS = 2_000  # 每侧相邻背景上限，不裁剪变化行本身
#: 情报源连续抓取失败达该次数（每轮巡检记 1 次）后进入跳过窗口，
#: 冷却 SOURCE_RETRY_DAYS 天后放行重试一次；期间成功即清零
SOURCE_SKIP_FAILS = 7
SOURCE_RETRY_DAYS = 7

# 只对「含事实信号的行」做快照：整页文本会混入 A/B 版位、CSRF token、时间等噪音，
# 让一批页面天天「假性变化」，核查队列被噪声填满。额度政策变动一定落在含下列关键词的行上。
_SNAPSHOT_LINE_RE = re.compile(
    r"免费|额度|限速|速率|频率|配额|计费|收费|价格|定价|赠送|试用|体验金|代金券|实名|信用卡|"
    r"有效期|每月|每日|每周|每 ?\d+ ?小时|滚动重置|永久|限时|积分|"
    r"\d[\d, .]*\s*(万?\s*tokens?|次|积分|小时|元|美元|美金|RPM|RPD|TPM|QPS|CUH|credits?|neurons?|"
    r"requests?(?:\s*/\s*(?:min(?:ute)?|hour|day|month))?|"
    r"requests?\s+per\s+(?:minute|hour|day|month))|"
    r"free|freemium|no credit card|rate ?limit|per month|per day|per minute|per hour|"
    r"\$\s?\d|trial|quota|allowance|monthly|daily|forever|royalty-?free|"
    r"unused (?:balance|credits?)|billed to your card|"
    r"\b\d[\d,]*\s+[\w -]+ API (?:requests|runs|executions)\b|"
    # Markdown 模型档位表的勾选行可能没有 free、额度等关键词。
    r"^\|(?:[^|]*\|){4}.*✓",
    re.I,
)

def _snapshot_key(vendor_id: str, page: PageResult) -> str:
    return f"{vendor_id}|{page.stype}|{page.final_url or page.url}"


def vendor_snapshot_digest(entries: dict, vid: str) -> str:
    """记录导包时的本地情报和条件页快照，供追溯。"""
    import hashlib
    prefix = f"{vid}|"
    kept = {}
    for k, v in sorted(entries.items()):
        if not k.startswith(prefix):
            continue
        stype = k[len(prefix):].split("|", 1)[0]
        if stype in INTEL_TYPES or stype in CONDITION_TYPES:
            # 只取内容字段：ai_attempts / ai_retry_after 等退避簿记会随失败
            # 计数变化，混进指纹会让「导包后 bump 过一次」被误判为页面又变了。
            kept[k] = ({kk: vv for kk, vv in v.items()
                        if kk in ("sha256", "fact")}
                       if isinstance(v, dict) else v)
    payload = json.dumps(kept, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _snapshot_fact_text(text: str, lifecycle: bool = False, *, positions: list[int] | None = None,
                        offer_discovered: bool = False) -> str:
    kept = []
    rate_rows = set()
    lines = review_material.stable_lines(text or "", rate_rows=rate_rows)
    offer_positions = None
    if offer_discovered and not lifecycle:
        from ops.offer_discovery import offer_line_positions
        offer_positions = offer_line_positions(lines)
    for i, line in enumerate(lines):
        line = re.sub(r"\s+", " ", line).strip()
        if not line or line == review_material.OMITTED:
            continue
        if offer_positions is not None:
            if i not in offer_positions:
                continue
        elif lifecycle:
            # Tables are flattened to one cell per line. Keep IDs, replacements,
            # dates and their order, even for short model names like "o1".
            if line in {"导航", "Skip to content", "Skip to main content"}:
                continue
        elif not (i in rate_rows or review_material.ELIGIBILITY.search(line) or review_material.RATE_HEADER.search(line)
                  or (4 <= len(line) <= 2000 and _SNAPSHOT_LINE_RE.search(line))):
            continue
        kept.append(line)
        if positions is not None:
            positions.append(i)
    return "\n".join(kept)



#: **结构化发布记录**形状的动态源：条目本身就是一条变更（模型名 / 功能名），不是一篇
#: 有标题、有导语的文章。没有冻结译文可沿用时按页面原样显示（见归档合并的沿用分支）。
STRUCTURED_NEWS_TYPES = {'updates', 'changelog'}


def _snapshot_hash(text: str, lifecycle: bool = False) -> str:
    import hashlib
    norm = _snapshot_fact_text(text, lifecycle)
    return hashlib.sha256(norm.encode("utf-8", "ignore")).hexdigest()


class SnapshotState:
    """来源页文本哈希快照。基线运行（状态文件不存在）只建档、不报变化。"""

    def __init__(self, root: Path):
        self.path = root / SNAPSHOT_STATE
        self.baseline = True
        # 损坏的 state 在**构造期绝不动磁盘**，只把内存态按基线重建。存档改名是破坏性
        # 的，而 `--render-only` / `--rebuild-only` 根本不调 `save()` —— 在这里就改名，
        # 等于让「只重排视图」的维护模式把源文件删掉：实测构造期改名 + 不落盘 = state
        # 被改名后永远不再重建，CI 照常 exit 0 提交。改名与重建必须成对，都归 `save()`。
        self.corrupt = False
        self.news_pages: dict[str, list[dict]] | None = None
        try:
            # `utf-8-sig`：BOM 前缀在 UTF-8 下合法解码但会让 `json.loads` 直接抛
            # "Unexpected UTF-8 BOM"。这不是理论——Windows PowerShell 5.1 的
            # `Set-Content -Encoding UTF8` 默认就写 BOM（本仓库实测踩到过），手改
            # state 或坏合并也常见。带不带 BOM 的内容是同一份 JSON，用 sig 读两边都收，
            # 省得为一个编码前缀把当天巡检卡在 exit 2 上。写出一律无 BOM（普通 utf-8）。
            try:
                data = json.loads(self.path.read_text(encoding="utf-8-sig"))
            except FileNotFoundError:
                data = {}
            else:
                self.baseline = False
            if not isinstance(data, dict) or any(not isinstance(data.get(k, {}), dict)
                                                 for k in ("sources", "reviews", "failures")):
                raise StateError(f"快照结构异常：{self.path}")
            self.entries: dict[str, dict] = data.get("sources", {}) or {}
            self.reviews: dict[str, str] = data.get("reviews", {}) or {}
            self.failures: dict[str, dict] = data.get("failures", {}) or {}
            self.news_pages = data.get("news_pages")
        except ValueError as exc:
            # 损坏的 state 绝不能静默清空：空表 + 非基线会让全部厂商误判「变化」，
            # 一夜灌爆核查队列 / AI 免费额度。备份留证后按基线重建（只建档不报变化）。
            if self.path.exists():
                print(f"    [warn] {SNAPSHOT_STATE} 解析失败（{exc}），按基线重建"
                      "（原文件将在落盘时存档为 .corrupt 备份）", file=sys.stderr)
                self.corrupt = True
                self.baseline = True
            self.entries = {}
            self.reviews = {}
            self.failures = {}
        self._staged: dict[str, dict[str, dict]] = {}
        self.changed_pages: dict[str, list[PageResult]] = {}
        # diff 导向核查：vid -> [{url, stype, removed[], added[]}]（本次 stage 时计算）
        self.focus: dict[str, list[dict]] = {}
        # 冷却中的厂商：vid -> (可重试日期, 已失败次数, 最近错误)
        self.cooldown: dict[str, tuple[str, int, str]] = {}

    def stage_vendor(self, vendor_id: str, intel: VendorIntel,
                     ai_enabled: bool = False) -> list[PageResult]:
        self.focus.pop(vendor_id, None)
        # 快照资格只认 requests 阶段的结论（snapshot_ok/snapshot_text），
        # 保证本地带浏览器与 CI --no-browser 两种运行产生完全一致的哈希。
        pages = [p for p in intel.intel_pages
                 if p.ok and p.snapshot_ok and not p.is_login and not p.discovered
                 and p.stype not in NEWS_TYPES and (p.snapshot_text or "").strip()]
        staged: dict[str, dict] = {}
        changed: list[PageResult] = []
        for page in pages:
            key = _snapshot_key(vendor_id, page)
            lifecycle = page.stype == "lifecycle"
            positions = []
            fact = _snapshot_fact_text(page.snapshot_text, lifecycle, positions=positions,
                                       offer_discovered=page.offer_discovered)
            # A claim page becoming inaccessible changes the evidence disposition even
            # if the official guide text itself remains identical.
            fingerprint = fact
            if page.offer_discovered:
                fingerprint += "\n[offer-hold=" + str(page.offer_hold) + "]"
                if page.offer_windows:
                    fingerprint += json.dumps(page.offer_windows, ensure_ascii=False)
            entry = {"sha256": hashlib.sha256(fingerprint.encode("utf-8", "ignore")).hexdigest(), "fact": fact}
            staged[key] = entry
            old = self.entries.get(key)
            # 手填新源仅建基线；官方索引自动发现且命中候选的源首次也须核查。
            # 没有旧事实就没有 diff 可核；把它算成变化的话，AI 一旦失败（免费层限流、
            # 厂商整体跳过），这条源的快照连同该厂商其它变化一起被回滚，下一轮又从头
            # 重来——新源会长期进不了 entries，等于加了源也没开变化检测。
            if not self.baseline and (old is not None or page.offer_discovered) \
                    and (old or {}).get("sha256") != entry["sha256"]:
                changed.append(page)
                self._record_focus(vendor_id, page, (old or {}).get("fact", ""), fact, positions)
        # AI 失败退避：变化条目全部仍在冷却期内时，本次不触发 AI（旧哈希保留），
        # 避免同一批顽固变化每天都消耗免费层 RPD。
        if changed and ai_enabled and not self.baseline:
            today = date.today().isoformat()
            waiting = []
            attempts_seen = 0
            last_err = ""
            for page in changed:
                old = self.entries.get(_snapshot_key(vendor_id, page)) or {}
                retry_after = old.get("ai_retry_after", "")
                if retry_after and retry_after > today:
                    waiting.append(retry_after)
                    attempts_seen = max(attempts_seen, int(old.get("ai_attempts", 0)))
                    last_err = old.get("ai_last_error", "") or last_err
            if len(waiting) == len(changed):
                self._staged.pop(vendor_id, None)
                self.cooldown[vendor_id] = (max(waiting), attempts_seen, last_err[:120])
                return []
        self._staged[vendor_id] = staged
        if changed:
            self.changed_pages[vendor_id] = changed
        return changed

    def _record_focus(self, vendor_id: str, page: PageResult,
                      old_fact: str, new_fact: str, positions: list[int]) -> None:
        """按顺序比较完整事实行，保留移位、重复行和变化位置附近的原文。"""
        from difflib import SequenceMatcher
        before, after = old_fact.splitlines(), new_fact.splitlines()
        # Map filtered fact rows back to actual contiguous source lines. Joining
        # non-adjacent facts could manufacture a quote across an omitted condition.
        raw = review_material.stable_lines(page.snapshot_text)
        source = "\n".join(raw)
        offsets = [0]
        for line in raw:
            offsets.append(offsets[-1] + len(line) + 1)
        removed, added, windows = [], [], []
        # Relevant conditions can be outside both the raw change window and
        # the page prefix. Keep them visible even when only the amount changed.
        anchors = {pos for pos in positions if review_material.ELIGIBILITY.search(raw[pos])
                   or review_material.RATE_HEADER.search(raw[pos])}
        for tag, i, j, a, b in SequenceMatcher(None, before, after).get_opcodes():
            if tag == "equal":
                continue
            removed.extend(before[i:j])
            added.extend(after[a:b])
            # Neighbouring facts may be thousands of source lines apart.
            # Window each change in raw coordinates, anchoring a deletion on
            # the surviving rows on either side. Merge only contiguous ranges.
            anchors.update(positions[a:b] if a < b else positions[max(0, a - 1):a + 1])
        for pos in sorted(anchors):
            # Even a single neighbouring line can be a whole CMS page.
            start = max(offsets[max(0, pos - 2)], offsets[pos] - REVIEW_CONTEXT_CHARS)
            end = min(offsets[min(len(raw), pos + 3)], offsets[pos + 1] + REVIEW_CONTEXT_CHARS) - 1
            if windows and start <= windows[-1][1] + 1:
                windows[-1] = (windows[-1][0], max(windows[-1][1], end))
            else:
                windows.append((start, end))
        if removed or added:
            self.focus.setdefault(vendor_id, []).append(
                {"url": page.final_url or page.url, "stype": page.stype,
                 "removed": removed, "added": added,
                 "contexts": [source[start:end] for start, end in windows]})

    def record_failure(self, key: str, today: str) -> None:
        """情报源抓取失败计数；连续达阈值后进入跳过窗口（到期自动放行重试一次）。"""
        f = self.failures.setdefault(key, {"fails": 0, "next_try": ""})
        f["fails"] = int(f.get("fails", 0)) + 1
        if f["fails"] >= SOURCE_SKIP_FAILS:
            f["next_try"] = (date.fromisoformat(today)
                             + timedelta(days=SOURCE_RETRY_DAYS)).isoformat()

    def clear_failure(self, key: str) -> None:
        self.failures.pop(key, None)

    def should_skip_source(self, key: str, today: str) -> bool:
        f = self.failures.get(key) or {}
        if int(f.get("fails", 0)) < SOURCE_SKIP_FAILS:
            return False
        next_try = f.get("next_try", "")
        return bool(next_try) and today < next_try

    def commit_vendor(self, vendor_id: str) -> None:
        # 新条目覆盖旧条目（含 sha256/fact），同时清除 ai_attempts / ai_retry_after
        self.entries.update(self._staged.pop(vendor_id, {}))

    def known_offer_urls(self, vendor_id: str) -> set[str]:
        return {k.split("|", 2)[-1] for k in self.entries
                if k.startswith((f"{vendor_id}|activities|", f"{vendor_id}|lifecycle|"))}

    def staged_snapshot(self, vendor_id: str) -> dict:
        """本轮实抓快照，供导包和重验时对照。"""
        return self._staged.get(vendor_id, {})

    def rollback_vendor(self, vendor_id: str, bump: bool = False,
                        error: str = "") -> None:
        """AI 核查未通过：保留旧哈希，使下次巡检继续把该厂商标记为变化。

        bump=True 时给变化条目累加失败次数并设置指数退避（1/2/4/7 天），
        防止同一批变化在 AI 持续失败时每天消耗免费层额度。
        """
        staged = self._staged.pop(vendor_id, None)
        self.changed_pages.pop(vendor_id, None)
        if bump and staged:
            today = date.today()
            for key, new_entry in staged.items():
                old = self.entries.get(key)
                if old and old.get("sha256") == new_entry.get("sha256"):
                    continue  # 未变化条目不计数
                if old is None:
                    # 新增来源页首次核查即失败：造占位条目承载冷却状态
                    old = {"sha256": ""}
                    self.entries[key] = old
                n = int(old.get("ai_attempts", 0)) + 1
                wait_days = (1, 2, 4, 7)[min(n - 1, 3)]
                old["ai_attempts"] = n
                old["ai_retry_after"] = (today + timedelta(days=wait_days)).isoformat()
                if error:
                    old["ai_last_error"] = error[:160]

    def mark_reviewed(self, vendor_id: str, when: str | None = None) -> None:
        """记一次 AI 实际核查（页面变了也好、没变也好）——例行复查的时钟从这里走。"""
        self.reviews[vendor_id] = when or date.today().isoformat()

    def stale_vendors(self, vendor_ids: list[str], days: int, today: str) -> list[str]:
        """距上次核查超过 days 天的厂商，最久未查的在前（从未核查视为最久）。"""
        cutoff = (date.fromisoformat(today) - timedelta(days=days)).isoformat()
        stale = [v for v in vendor_ids if self.reviews.get(v, "") <= cutoff]
        stale.sort(key=lambda v: self.reviews.get(v, ""))
        return stale

    def update_news_pages(self, intel_list: list[VendorIntel], *, full_run: bool) -> None:
        """保存可重放订阅入口和页面诊断所需的抓取结果。"""
        pages = {} if full_run else dict(self.news_pages or {})
        for intel in intel_list:
            if intel.news_pages:
                pages[intel.vendor_id] = [
                    {"url": page.url, "final_url": page.final_url, "feeds": list(page.feeds),
                     "ok": page.ok, "sparse": page.sparse, "error": page.error}
                    for page in intel.news_pages
                ]
            else:
                pages.pop(intel.vendor_id, None)
        self.news_pages = pages

    def save(self, crawled_ids: set[str], full_run: bool, *, batch=None) -> bool:
        # AI 未处理 / 失败的厂商保持旧哈希（未 stage 即自然保留）
        for staged in self._staged.values():
            self.entries.update(staged)
        self._staged.clear()
        if full_run:
            prefixes = tuple(f"{vid}|" for vid in crawled_ids)
            self.entries = {k: v for k, v in self.entries.items()
                            if k.startswith(prefixes)}
        state = {"sources": self.entries, "reviews": self.reviews, "failures": self.failures}
        if self.news_pages is not None:
            state["news_pages"] = self.news_pages
        payload = json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        old = self.path.read_text(encoding="utf-8-sig") if self.path.exists() else ""
        if payload == old:
            return False
        # 先留存字节副本，备份或重建失败都保留原件。
        if self.corrupt and self.path.exists():
            backup_corrupt(self.path)
        if batch is None:
            _atomic_write_text(self.path, payload)
        else:
            batch.put(self.path, payload)
        self.corrupt = False
        return True


#: 本地 AI 核查通道（无 API Key 时）：导出核查包 → 本地 agent 填补丁 → 同一证据闸门入库
REVIEW_PACKET_DIR = ".ai-review"
#: 包清单：记录导包日期、本地快照指纹及当轮实抓快照，供重验与追溯。
REVIEW_MANIFEST = "manifest.json"
#: 包内页头：export 写入，apply 复用包内语料时据此确认「这是一份完整核查包」
#: 而不是被截断/手改过的半成品（真实 prompt 永远以它开头，测试不得自己补）
PACKET_HEADER = "[本地 AI 核查包]"


def packet_header(vid: str, revision: str) -> str:
    return (f"{PACKET_HEADER} vendor={vid} ｜ 证据引文必须逐字出自本文件"
            "「【官方页面原文】」区。无论是否变更，都必须在答复 JSON 顶层加入 "
            f'"packet_revision": "{revision}"。无变化时另填 "changed": false。')


def build_review_prompt(intel: VendorIntel, focus: list | None = None, *,
                        evidence_by_url: dict[str, list[str]] | None = None) -> str:
    """复用远端核查的档案、原文和输出格式，本地包另附完整材料指纹。

    它同时就是**校验语料**：证据闸门只认这份文本里的逐字原文，
    本地 AI 与远端模型走的是同一道闸，没有第二套信任标准。
    focus 为 diff 导向区块（SnapshotState.focus），两条通道同样受益。
    """
    import ai_review
    payload = [{"url": p.final_url or p.url, "stype": p.stype,
                "title": p.title, "text": p.text, "offer_hold": p.offer_hold}
               for p in intel.intel_pages
               if p.ok and p.text.strip() and p.stype not in NEWS_TYPES]
    if not payload:
        return ""
    prof = get_provider_profile(intel.vendor_id, intel.brand, intel.homepage)
    return ai_review.build_user_prompt(intel.vendor_id, intel.brand, prof,
                                       get_guide_meta(intel.vendor_id), payload,
                                       focus=focus, evidence_by_url=evidence_by_url, local_packet=True)


def export_review_packets(root: Path, prompts: dict[str, str],
                          snapshots: "SnapshotState | None" = None, *, owner: dict | None = None) -> int:
    """把待核查厂商写成 .ai-review/packets/<vid>.prompt.md，返回份数。

    每次导出都生成新的材料版本，保留旧答复供核对，但不能再次应用。
    """
    if not prompts:
        return 0
    out = root / REVIEW_PACKET_DIR / "packets"
    out.mkdir(parents=True, exist_ok=True)
    manifest = read_packet_manifest(root)
    batch = Batch(root, "review-export")
    if snapshots is None:
        snapshots = SnapshotState(root)
    for vid, prompt in prompts.items():
        previous = manifest.get(vid, {})
        entry = manifest[vid] = {
            "digest": vendor_snapshot_digest(snapshots.entries, vid),
            "exported": date.today().isoformat(),
            "staged": snapshots.staged_snapshot(vid),
        }
        if owner or previous.get("owner"):
            entry["owner"] = owner or previous["owner"]
            if not owner:
                entry["initial_revision"] = daily_facts.initial_revision(previous)
        revision = daily_facts.fingerprint({"vendor": vid, "entry": entry, "prompt": prompt,
                                            "export_id": uuid.uuid4().hex})
        content = packet_header(vid, revision) + "\n\n" + prompt + "\n"
        entry.update(packet_revision=revision, prompt_sha256=hashlib.sha256(content.encode()).hexdigest())
        batch.put(out / f"{vid}.prompt.md", content)
    mpath = root / REVIEW_PACKET_DIR / REVIEW_MANIFEST
    batch.put(mpath, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    batch.commit()
    return len(prompts)


def read_packet_manifest(root: Path) -> dict:
    mpath = root / REVIEW_PACKET_DIR / REVIEW_MANIFEST
    try:
        data = json.loads(mpath.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or not all(isinstance(v, dict) for v in data.values()):
        raise ValueError(f"核查清单结构异常：{mpath}")
    return data


def apply_review_packets(root: Path, snapshots: SnapshotState, vendors: list[dict],
                         grouped: dict,
                         refresh_vendor: Callable[[dict, list[dict]], VendorIntel]) -> set[str]:
    """只重抓有待应用补丁的厂商情报页，用当次原文过闸。"""
    packet_dir = root / REVIEW_PACKET_DIR / "packets"
    pending = [v for v in vendors if (packet_dir / f"{v['id']}.json").is_file()]
    if not pending:
        print("      [local-review] 无待应用的核查补丁。")
        return set()

    intel_by_id = {}
    for vendor in pending:
        vid = vendor["id"]
        sources = fact_sources(grouped.get(vid, []))
        try:
            intel = refresh_vendor(vendor, sources)
        except Exception as exc:  # 单厂商重验失败，保留补丁供重试
            print(f"      [local-reject] {vid}: {type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        intel_by_id[vid] = intel
        snapshots.stage_vendor(vid, intel)

    applied = set()
    run_local_review(root, dict.fromkeys(intel_by_id), intel_by_id, snapshots, applied=applied)
    return applied


def run_local_review(root: Path, changed_map: dict, intel_by_id: dict,
                     snapshots: SnapshotState, *, applied=None) -> dict:
    """用当次官方页校验补丁，采纳成功后推进快照、登记已应用。"""
    import ai_review
    originals = {}
    accepted: dict[str, dict] = {}
    pdir = root / REVIEW_PACKET_DIR / "packets"
    manifest = read_packet_manifest(root)
    daily = (root / daily_facts.START).is_file() or any("owner" in entry for entry in manifest.values())
    if daily:
        owner = daily_facts.read_owner(root, None, "agent")
        report = daily_facts.read_report(root, owner)
    for vid in sorted(changed_map):
        patch_file = pdir / f"{vid}.json"
        intel = intel_by_id.get(vid)
        if not patch_file.exists():
            print(f"      [local-pending] {vid}：核查包还没有补丁，继续排队", file=sys.stderr)
            snapshots.rollback_vendor(vid)
            continue
        try:
            if daily and not daily_facts.matches(manifest.get(vid, {}), vid, owner, report, pdir):
                raise ai_review.AiReviewError("核查包与本轮任务或原文不匹配")
            if intel is None:
                raise ai_review.AiReviewError(f"{vid} 不在本次巡检清单")
            evidence_by_url = ai_review.EvidenceCorpus()
            prompt = build_review_prompt(intel, snapshots.focus.get(vid),
                                         evidence_by_url=evidence_by_url)
            if not prompt:
                raise ai_review.AiReviewError("无可用官方页正文")
            originals[vid] = patch_file.read_bytes()
            data = ai_review.parse_json_loose(originals[vid].decode("utf-8"))
            exported_state = manifest.get(vid, {})
            revision = exported_state.get("packet_revision")
            if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{64}", revision) or data.get("packet_revision") != revision:
                raise ai_review.AiReviewError("答复缺少当前 packet_revision，请按最新核查包重新核查")
            exported = (pdir / f"{vid}.prompt.md").read_bytes()
            header, _, exported_prompt = exported.decode("utf-8").partition("\n\n")
            if (hashlib.sha256(exported).hexdigest() != exported_state.get("prompt_sha256")
                    or header != packet_header(vid, revision)):
                raise ai_review.AiReviewError("核查包与导出材料不一致")
            patch = ai_review.validate_patch(data, evidence_by_url)
            # commit_vendor advances every page, including those not cited in the patch.
            if (exported_prompt.rstrip("\n") != prompt.rstrip("\n")
                    or exported_state.get("staged") != snapshots.staged_snapshot(vid)):
                raise ai_review.AiReviewError("核查材料已有变化，请重新导包核查")
            accepted[vid] = patch
        except (ai_review.AiReviewError, OSError, ValueError) as exc:
            print(f"      [local-reject] {vid}: {exc}", file=sys.stderr)
            snapshots.rollback_vendor(vid)

    patches = {vid: patch for vid, patch in accepted.items() if patch["changed"]}
    if not accepted:
        return {}
    batch = Batch(root, "review-apply")
    prepared = {} if patches else None
    if patches:
        adopt_patches(root, patches, intel_by_id, batch=batch, prepared=prepared)
    for vid in accepted:
        snapshots.commit_vendor(vid)
        snapshots.mark_reviewed(vid)
        snapshots.changed_pages.pop(vid, None)
    snapshots.save(set(accepted), full_run=False, batch=batch)
    if daily:
        results = daily_facts.result_digests(root, snapshots, accepted, prepared)
    if set(accepted).intersection(manifest):
        for vid in accepted:
            manifest.pop(vid, None)
        batch.put(root / REVIEW_PACKET_DIR / REVIEW_MANIFEST,
                  json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    for vid in accepted:
        patch_file = pdir / f"{vid}.json"
        batch.put(patch_file.with_suffix(".json.applied"), originals[vid])
        if daily:
            receipt = daily_facts.receipt(owner, report["packets"][vid], originals[vid], results[vid])
            batch.put(patch_file.with_suffix(".receipt"), json.dumps(receipt, sort_keys=True) + "\n")
        batch.remove(patch_file, expected=originals[vid])
    batch.commit()
    if patches:
        reload_overrides()
    if applied is not None:
        applied.update(accepted)
    for vid, patch in accepted.items():
        if patch["changed"]:
            print(f"      [local-update] {intel_by_id[vid].brand}：{patch['summary']}")
        else:
            print(f"      [local-ok] {intel_by_id[vid].brand}：页面变化不构成事实更新")
    return patches


def adopt_patches(root: Path, ai_patches: dict, intel_by_id: dict, *, batch=None, prepared=None) -> int:
    """把过闸补丁写入 overlay、标记变更、追加变更日志（远端与本地核查共用）。

    原样从 main 的 Gemini 分支抽出——两条通道若各写一份，漂移只是时间问题。
    """
    import ai_review
    overlay_path = root / "profile_overrides.json"
    # 变更日志的「前值」必须在**应用前**取生效档案（含既有覆写）
    changelog_entries = []
    for vid, p in ai_patches.items():
        intel = intel_by_id[vid]
        base = get_provider_profile(vid, intel.brand, intel.homepage)
        fields = p.get("fields") or {}
        evidence = p.get("evidence") or []
        events = list(p.get("events") or [])
        migration = intel_events.exact_base_url_event(base.get("openai_compat"), fields.get("openai_compat"), evidence)
        if migration and not any(e.get("type") == "service_access" and
                                 e.get("scope", {}).get("endpoint") == migration["scope"]["endpoint"]
                                 for e in events):
            events.append(migration)
        changelog_entries.append({
            "vendor_id": vid, "brand": intel.brand,
            "summary": p.get("summary") or "官方页面事实变化",
            "diffs": [(f, _changelog_fmt(base.get(f)), _changelog_fmt(v))
                      for f, v in fields.items()],
            "events": events, "evidence": evidence,
        })
    own_batch = batch is None
    if own_batch:
        batch = Batch(root, "review")
    payload = ai_review.prepare_patches(overlay_path, ai_patches)
    batch.put(overlay_path, payload)
    if prepared is not None:
        prepared.update(json.loads(payload))
    n_cl = append_intel_changelog(root / CHANGELOG_MD, datetime.now().strftime("%Y-%m-%d"),
                                  changelog_entries, batch=batch)
    report = [f"{vid}: {p['summary']}" for vid, p in ai_patches.items()]
    batch.put(root / ".ai-changed", "\n".join(report) + "\n")
    if own_batch:
        batch.commit()
    return n_cl


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

#: 完整巡检的「灾难性失败」护栏：情报页失败占比达此阈值即判定为系统性故障，
#: main() 以非零码退出，让 CI 在提交前停下（见 refresh-intel.yml 抓取步骤）。
#: 阈值取高（多数失败）：健康巡检失败率近零（当前产物实测情报 / 动态失败均为 0），
#: 偶发单源反爬远够不着这条线；只有 runner 出口被墙 / 源站整体改版才会触发。
INTEL_FAIL_ABORT_RATIO = 0.5
#: 小样本轮（--only 单厂商调试、多数源进冷却）不套用比例阈值，避免一两个页面失败就误判。
INTEL_FAIL_ABORT_MIN_TOTAL = 10


def intel_failure_abort(total: int, ok: int) -> bool:
    """完整巡检的情报页失败是否已达「该中止提交」的程度（纯函数，供 main 与单测共用）。"""
    return (total >= INTEL_FAIL_ABORT_MIN_TOTAL
            and (total - ok) / total >= INTEL_FAIL_ABORT_RATIO)


def _repo_root() -> Path:
    """仓库根目录（所有产物的落点）。

    独立成函数是为了**可注入**：`.ai-changed` 与 README 等都写在仓库根，而
    `TestCrawlerCleanup` 要验证「启动时清理历史残留的 `.ai-changed`」——若它只能对着真实
    仓库根跑，就会删掉 workflow「Decide commit path」的判据，CI 里不能跑（此前只能把它
    排除在 CI 之外）。测试改为把本函数 patch 到临时目录，就能在 CI 里跑同一个代码路径。
    """
    return Path(__file__).resolve().parent


def build_arg_parser() -> argparse.ArgumentParser:
    """命令行定义。抽成函数是为了能被测试直接 parse_args（main 里只剩一行调用）。"""
    parser = argparse.ArgumentParser(description="LLM 厂商免费额度 / 活动情报巡检脚本")
    parser.add_argument("--yaml", default="llm-intel.yaml", help="情报 YAML 路径（默认 ./llm-intel.yaml）")
    parser.add_argument("--readme", default="README.md", help="输出 README 路径（默认 ./README.md）")
    parser.add_argument("--news-md", default="llm-news-feeds.md", help="博客/动态清单输出路径")
    parser.add_argument("--news-opml", default="llm-news-feeds.opml", help="RSS OPML 输出路径")
    parser.add_argument("--feeds-dir", default="docs/feeds",
                        help="自建 RSS 输出目录（默认 ./docs/feeds，即 GitHub Pages 的发布目录）")
    parser.add_argument("--feeds-base", default="",
                        help="自建 RSS 的对外前缀；默认优先读 docs/CNAME（自定义域名），"
                             "其次按 GITHUB_REPOSITORY 推导 GitHub Pages 地址。"
                             "本地刷新产物请显式传入")
    parser.add_argument("--rss-limit", type=int, default=RSS_MERGED_LIMIT,
                        help=f"合并流最多收录条数（默认 {RSS_MERGED_LIMIT}；"
                             "传 0 = 不限制）")
    parser.add_argument("--rss-vendor-limit", type=int, default=RSS_VENDOR_LIMIT,
                        help=f"单厂商流最多收录条数（默认 {RSS_VENDOR_LIMIT}；"
                             "传 0 = 全量归档）")
    parser.add_argument("--delay", type=float, default=0.3, help="每次请求间隔秒数（默认 0.3）")
    parser.add_argument("--timeout", type=float, default=20.0, help="读取超时秒数（默认 20）")
    parser.add_argument("--only", action="append", default=[],
                        help="只巡检指定 vendor_id（可多次使用，调试用；不覆盖全局 README 与新闻总表）")
    parser.add_argument("--no-news", action="store_true", help="跳过博客 / RSS 发现")
    parser.add_argument("--guide-render", action="store_true",
                        help="维护模式（不联网）：只按 GUIDE_META 重排 README 的「白嫖攻略」生成块"
                             "与顶部速览图 docs/images/top-picks.svg。改完 pick / 档案文案后本地用"
                             "（--render-only 按契约不碰 README，缺的就是这一格）。")
    parser.add_argument("--picks-audit", action="store_true",
                        help="只抓「懒人首选」厂商的官方页，打印额度相关原句与快照一致性"
                             "（**只读，不写任何文件**）；本地 coding 工具更新推荐前用它取一手证据。"
                             "与 --only / --no-news / --render-only / --rebuild-only / --guide-render 互斥")
    parser.add_argument("--render-only", action="store_true",
                        help="维护模式（不联网）：只重排**产出层**——docs/feeds/*.xml、"
                             "articles.json、vendors.json、model-releases.json、"
                             "intel-changes.json、quotas.json、llm-news-feeds.md/.opml。"
                             "与 --rebuild-only 的差别是**绝不写归档与语料**，因此改完源随时可安全重跑。")
    parser.add_argument("--rebuild-only", action="store_true",
                        help="不做页面抓取，从磁盘产物（llm-news/*.md 归档 + llm-news-feeds.md）"
                             "重建动态类产物：归档、llm-news-feeds.md、OPML、docs/feeds/*.xml 与索引 JSON。"
                             "改了归档标题后本地刷新产物用这个；README 情报区需要实抓，不会被触碰。"
                             "（标题翻译缓存未命中时仍可能请求翻译接口。）"
                             "与 --only / --no-news / --review-export / --review-apply 互斥")
    parser.add_argument("--no-browser", action="store_true",
                        help="禁用 Playwright 浏览器兜底（默认启用，需 pip install playwright）")
    parser.add_argument("--force-sources", action="store_true",
                        help=f"强制抓取已达跳过阈值的连续失败源（只关闭**情报源抓取冷却**，"
                             f"AI 核查失败的退避不受影响；"
                             f"默认连续 {SOURCE_SKIP_FAILS} 次失败后冷却 {SOURCE_RETRY_DAYS} 天）")
    parser.add_argument("--ai-review", action="store_true",
                        help="检测到官方页面变化时调用 LLM 核查并更新 profile_overrides.json"
                             "（后端 AI_REVIEW_BACKEND=auto|luna|gemini|anthropic，默认 auto："
                             "优先 Luna，其次 Gemini 或 Anthropic；"
                             "可用 AI_REVIEW_MODEL 覆盖模型）")
    parser.add_argument("--ai-titles", action="store_true",
                        help="新收录文章的机翻标题交给 LLM 润色一次（与 --ai-review 同后端；"
                             "润色结果写进 llm-news/ 归档后随 zh_title 机制冻结，不逐日重翻）。"
                             "缺 key 时自动跳过并回落 Google 机翻")
    parser.add_argument("--stale-review-days", type=int, default=STALE_REVIEW_DAYS,
                        help=f"页面长期不变时的例行复查周期：距上次 AI 核查超过 N 天的厂商"
                             f"即使哈希未变也进核查队列（每次最多 {STALE_REVIEW_PER_RUN} 家，"
                             f"配合免费层 RPD）。0 = 关闭，只按页面变化核查。默认 {STALE_REVIEW_DAYS}")
    parser.add_argument("--review-export", action="store_true",
                        help="实抓组卷并把待核查厂商导出为 .ai-review/packets/*.prompt.md"
                             "（供本地 AI agent 填包；本通道不需要 API Key）")
    parser.add_argument("--review-apply", action="store_true",
                        help="校验并采纳 .ai-review/packets/<vid>.json"
                             "（只抓补丁涉及厂商的情报页，与远端共用证据闸门）")
    parser.add_argument("--backfill-dates", action="store_true",
                        help="维护模式（不巡检）：逐篇访问归档中**缺发布日期**的文章页，"
                             "从 JSON-LD datePublished / OG / <time> 元数据回填日期；"
                             f"单次上限 {DATE_BACKFETCH_LIMIT} 页礼貌抓取。回填后跑 --rebuild-only 刷新产物")
    parser.add_argument("--backfill-links", action="store_true",
                        help="维护模式（不巡检）：把归档里**点不动**的合成锚点（`<分节id>-<序号>`）"
                             "换成页面上真有的分节链接，原 URL 挪进 `<!--url:…-->` 注释保住身份。"
                             "每个分节页只抓一次并核对其真实 id 集合，认不出的原样不动"
                             f"（腾讯混元/streamlake/siliconflow/poolside 那些源站压根没给锚点）。"
                             f"单次上限 {LINK_BACKFETCH_LIMIT} 页。可用 --only 分批指定厂商。"
                             "回填后跑 --rebuild-only 刷新产物")
    parser.add_argument("--backfill-orig", action="store_true",
                        help="维护模式（不巡检）：逐篇访问**可见标题已汉化、但归档未存英文原文**的"
                             "文章页，取英文 <title> 回填进 `<!--orig:…-->` 注释（中文原生页跳过）；"
                             f"只补原文不改可见标题/顺序。单次上限 {ORIG_BACKFETCH_LIMIT} 页，"
                             "取不到原文的 URL 记入台账（.backfill_orig_ledger.json，与翻译缓存同类）"
                             "以免每轮重打；锚点行（URL 带 #）不发请求。"
                             "可用 --only 分批指定厂商。回填后跑 --rebuild-only 刷新产物")
    parser.add_argument("--fetch-bodies", action="store_true",
                        help="维护模式（不巡检）：逐篇访问 docs/feeds/articles.json 里的文章 URL，"
                             "readability 抽正文写 docs/articles/<vendor>/<urlhash>.en.md，"
                             "并 upsert docs/feeds/bodies.json。默认只补缺失；--refresh 重抓未译正文。"
                             "SPA/反爬取不到记 fetch_failed、正文留空。用 --fetch-vendor/--fetch-limit 分批。")
    parser.add_argument("--fetch-vendor", action="append", default=[],
                        help="只抓这些 vendor_id 的正文（配合 --fetch-bodies；可重复传，"
                             "传多次即多厂商一批跑完）")
    parser.add_argument("--fetch-limit", type=int, default=0, help="本次最多抓多少篇正文（0=不限）")
    parser.add_argument("--fetch-keys-file", default="", help="只抓 JSON 数组指定的完整 vendor\\tURL 台账键；每日新增失败重试用，空数组不抓")
    parser.add_argument("--refresh", action="store_true", help="正文抓取：重抓未译条目，含已有英文正文")
    parser.add_argument("--retry-unreadable", action="store_true",
                        help="正文抓取：已标 index_page / paywall 的行也重抓（判定可能被源站改版推翻），"
                             "但不碰已有真实中文译文的行；比 --refresh 窄得多")
    parser.add_argument("--ignore-body-retry", action="store_true",
                        help="正文抓取：忽略失败退避台账，本轮把 fetch_failed 全部重试一遍"
                             f"（台账 {BODY_RETRY_LEDGER_NAME}，与翻译缓存同类、不进 git；"
                             "确定性失败一次退 "
                             f"{BODY_STRUCTURAL_RETRY_DAYS} 天，临时故障走 1/2/4/7/14/30，"
                             f"404/410 隔 {BODY_GONE_RETRY_DAYS} 天）")
    parser.add_argument("--allow-browser", action="store_true",
                        help="正文抓取：requests 取不到时启用无头浏览器兜底（仅本地；CI 勿加）")
    parser.add_argument("--mark-unreachable", action="append", default=[], metavar="SLUG",
                        help="维护模式（不巡检、不联网）：把**已核实**取不到正文的 slug 标成 "
                             "`unreachable`（反爬 / 客户端渲染 / 已下线 / 非文章）。正文清空、"
                             "此后默认不再重抓（`--retry-unreadable` 可重看），并清掉它的退避账。"
                             "可重复传。核实结论用 --unreachable-note 记进 frontmatter。")
    parser.add_argument("--unreachable-note", default="",
                        help="配合 --mark-unreachable：写进 .en.md frontmatter 的 note 行（为什么取不到）")
    parser.add_argument("--mark-translated", metavar="KEY", default="",
                        help="把 --zh-file 指定的中文正文登记为 key 的译文（agent 回充译道，只改 ledger）")
    parser.add_argument("--zh-file", default="", help="配合 --mark-translated：中文正文 Markdown 文件路径")
    parser.add_argument("--repair-body-titles", action="store_true",
                        help="维护模式（不巡检、不联网）：把语料 frontmatter 的 `title` 对齐到"
                             " articles.json 那一行（中文文件→展示标题，英文文件→原文标题）。"
                             "只动这一行，正文与 body_sha 逐字保全；幂等。")
    parser.add_argument("--repair-original-titles", action="store_true",
                        help="离线补译文中缺失但已有可靠证据的 original_title；不改正文、日期或台账。")
    parser.add_argument("--repair-body-sha", action="store_true",
                        help="维护模式（不巡检、不联网）：把每个 .md/.en.md 的 frontmatter "
                             "`body_sha` 修成与磁盘正文一致（缺则补、错则改）。只动这一行，"
                             "正文与其他字段逐字保全；幂等。台账那份 body_sha 跟英文侧，不回写。")
    parser.add_argument("--repolish-titles", action="store_true",
                        help="维护模式（不巡检页面，只走翻译接口）：把 `llm-news/` 归档里**仍是机翻**的"
                             "冻结标题再过一次 LLM 润色，改归档行与台账 title。机翻判据见 "
                             "_looks_like_machine_title（重跑机翻逐字相同，或英文残留且非有意留英文）。"
                             f"默认只看最近 {REPOLISH_SINCE_DAYS} 天、最多改 {REPOLISH_LIMIT} 条；"
                             "可用 --only / --title-since / --repolish-limit 调整，--repolish-dry-run 只打印。"
                             "跑完先 --render-only 再 --repair-body-titles")
    parser.add_argument("--title-since", default="",
                        help="配合 --repolish-titles：只看该日期（YYYY-MM-DD）及之后的行")
    parser.add_argument("--repolish-limit", type=int, default=REPOLISH_LIMIT,
                        help=f"配合 --repolish-titles：本次最多改写多少条标题（默认 {REPOLISH_LIMIT}）")
    parser.add_argument("--repolish-dry-run", action="store_true",
                        help="配合 --repolish-titles：只打印将会怎么改，不写归档与台账")
    parser.add_argument("--furniture-preview", action="store_true",
                        help="只读预览中英文语料的页面家具清洗，按规则统计并检查不变量")
    parser.add_argument("--furniture-path", action="append", default=[],
                        help="预览指定 Markdown 文件（可重复，缺省扫描 docs/articles）")
    parser.add_argument("--furniture-rule", type=str.upper,
                        help="只展示指定规则的统计与样本，例如 R3、R8 或 INLINE")
    parser.add_argument("--qc-article-dates-all", action="store_true",
                        help="离线全量核对正文发布日期（只报告，不改历史日期或 RSS）")
    parser.add_argument("--translation-qc", action="store_true",
                        help="只读 QC（不巡检、不联网）：检查本批中文译文与同名 .en.md 的"
                             "代码块逐字、URL 多重集与 U+FFFD；"
                             "默认检查中英文任一侧有 Git 改动的译稿（含未跟踪文件），可用 --qc-path 点名")
    parser.add_argument("--qc-all", action="store_true",
                        help="配合 --translation-qc：离线扫描全部中英对照存档，可按厂商筛选；"
                             "不用 Git 增量，日期另用 --qc-article-dates-all")
    parser.add_argument("--qc-path", action="append", default=[],
                        help="配合 --translation-qc：点名要检查的中文 .md（可重复）")
    parser.add_argument("--qc-base", default="HEAD",
                        help="配合 --translation-qc：以此 Git 提交作为增量对照，默认 HEAD")
    parser.add_argument("--qc-batch", action="store_true",
                        help="配合 --translation-qc：验收本地批次台账，--fetch-vendor 可限定厂商")
    parser.add_argument("--qc-links-advisory", action="store_true",
                        help="配合 --translation-qc：链接差异只提示，仍拦截代码块等硬性问题")
    parser.add_argument("--ai-bodies", action="store_true",
                        help="维护模式（不巡检）：把 bodies.json 里「英文已抓到、中文待译」的条目"
                             "仅用 GPT-6 Luna 译成中文，写 docs/articles/<vendor>/<urlhash>.md"
                             "（translator=llm）。只译待译项，长文分块，任一块失败整篇留 pending。")
    parser.add_argument("--ai-bodies-limit", type=int, default=0,
                        help="本次最多开译多少篇正文（0=不限）")
    parser.add_argument("--ai-bodies-budget-seconds", type=float, default=None,
                        help="--ai-bodies 与 --mt-bodies 共用的单轮墙钟预算"
                             "（秒，默认 900，0=不限）。篇与块之间检查，剩余留 pending。")
    parser.add_argument("--mt-bodies", action="store_true",
                        help="维护模式（不巡检）：把 bodies.json 里待译英文正文走 Google 机器翻译"
                             "（provider_profiles.translate_body_to_zh，按块处理、代码块原样保留）"
                             "译成中文，写 docs/articles/<vendor>/<urlhash>.md（translator=mt）。"
                             "不卡 LLM 额度；mt 是糙覆盖，重点篇之后本地 agent 重译升级。")
    parser.add_argument("--mt-bodies-limit", type=int, default=0,
                        help="本次最多机翻多少篇正文（0=不限；CI 用它控单日请求量）")
    parser.add_argument("--digest-packet", metavar="TARGET", default="",
                        help="只读维护模式（不巡检、不联网）：传入 `pending` 列出尚未升级到新版口径的已结束周期，"
                             "或传入 `weekly:2026-W49` / `2026-11` 导出该期清洗后的 JSON 候选包")
    parser.add_argument("--apply-digest-curation", metavar="PATH", default="",
                        help="维护模式（不巡检、不联网）：校验并把单期或批量策展 JSON（可传 `-` 读 stdin）"
                             f"写入冻结台账 {DIGEST_CURATIONS_FILE}")
    parser.add_argument("--digest-keep-frozen", action="store_true",
                        help="配合 --apply-digest-curation 重编历史，保留已经冻结选文的评分豁免")
    parser.add_argument("--ai-digests", action="store_true",
                        help="维护模式（不巡检，仅调用 LLM）：为尚未冻结策展的已结束周报/月报"
                             f"生成本期总结与带标签精选，校验通过后写入 {DIGEST_CURATIONS_FILE}")
    parser.add_argument("--ai-digests-limit", type=int, default=0,
                        help="配合 --ai-digests：本次最多策展多少期（0=不限）")
    parser.add_argument("--ai-digests-force", action="append", default=[],
                        help="配合 --ai-digests：强制重新策展指定期数（如 weekly:2026-W49，可重复）")
    parser.add_argument("--score-articles", action="store_true",
                        help="维护模式（不巡检）：用 Gemini Decision 1 对期内新增文章做增量价值预评分并写入 "
                             f"{DIGEST_SCORES_FILE}")
    parser.add_argument("--score-limit", type=int, default=0,
                        help="配合 --score-articles：本次最多新评分多少篇（0=不限）")
    parser.add_argument("--score-days", type=int, default=0,
                        help="配合 --score-articles：只评最近 N 天文章（0=按周报/月报常规窗口）")
    parser.add_argument("--score-period", metavar="TARGET", default="",
                        help="配合 --score-articles：只评指定周期（如 weekly:2026-W49 / 2026-11）")
    parser.add_argument("--score-daily", action="store_true",
                        help="配合 --score-articles：只评当前及尚未冻结的周期，避免无用途的重复评分")
    parser.add_argument("--score-force", action="store_true",
                        help="配合 --score-articles：忽略缓存重评窗口内文章")
    return parser

def render_outputs(root: Path, intel_list: list[VendorIntel], *, feeds_base: str,
                   all_vendors: list[dict], reviews: dict,
                   news_md_path: Path | None = None, opml_path: Path | None = None,
                   feeds_dir: Path | None = None, changelog_path: Path | None = None,
                   picks_svg_path: Path | None = None,
                   rss_limit: int = 0, rss_vendor_limit: int = 0,
                   feeds_dir_label: str = "docs/feeds",
                   clean_removed: bool = True,
                   legacy_original_titles: dict[tuple[str, str], str] | None = None) -> dict:
    """产出层：从 `intel_list` 重排全部**视图**文件。

    渲染边界见 CONTRIBUTING.md「生成与验证」。
    **只写视图，绝不写源** —— `llm-news/*.md`、`docs/articles/**`、
    `docs/feeds/bodies.json`、`llm-intel-state.json`、`README.md` 一律不碰。
    G6 守卫按调用前后的源层哈希集合钉住这条；G5 要求同一份源连跑两次零改写。

    `intel_list` 的来源不限：完整巡检的实抓结果，或 `rebuild_intel_from_disk`
    从归档重建的结果 —— 对产出层是同一个输入契约。
    """
    news_md_path = news_md_path or (root / "llm-news-feeds.md")
    opml_path = opml_path or (root / "llm-news-feeds.opml")
    feeds_dir = feeds_dir or (root / "docs" / "feeds")


    news_changed = update_news_md(
        news_md_path,
        render_news_section(intel_list, feeds_base, merged_limit=rss_limit,
                            vendor_limit=rss_vendor_limit))
    print(f"      {news_md_path.name} {'已刷新' if news_changed else '无内容变化，未改写'}")
    # 前置条件（调用方负责）：`intel_list` 必须已经过 `write_news_archives` 的合并 ——
    # RSS 要用的正是那份「新抓取 + 历史归档」合并后、按日期排序的全量列表。
    n_rss, n_rss_items, n_rss_changed, n_rss_skipped = write_rss_feeds(
        feeds_dir, intel_list, feeds_base, merged_limit=rss_limit,
        vendor_limit=rss_vendor_limit, clean_removed=clean_removed,
        corpus_feeds_dir=root / "docs" / "feeds",
        legacy_original_titles=legacy_original_titles)
    print(f"      {feeds_dir_label} 自建 RSS {n_rss} 个源、{n_rss_items} 条"
          f"（本次实际改写 {n_rss_changed} 个文件）")
    # 「没进订阅流」有三类成因，只有第一类值得人去查：晚于今天的日期（源页面把已发布的
    # 文章印成未来某日）、canonical-only 厂商的合成 `#锚点` 行、同标题影子折叠。后两类是
    # 判据本身要的，混进同一个数里喊「日期提取有误，建议核查」会把每轮巡检的人（和 agent）
    # 派去查一个不存在的队列 —— 2026-10-15 实测那 77 条里未来日期是 0 条。
    feed_today = datetime.now().strftime("%Y-%m-%d")
    n_future_excluded = sum(1 for it in intel_list
                            for a in it.all_news_articles if a.date > feed_today)
    n_other_excluded = n_rss_skipped - n_future_excluded
    if n_future_excluded:
        print(f"      [warn] {n_future_excluded} 条因发布日期晚于今天被排除在订阅流之外"
              "（归档 .md 中仍保留）——多为源页面日期提取有误，建议核查。")
    elif n_other_excluded:
        print(f"      {n_other_excluded} 条按判据本身不进订阅流（无效导航、canonical-only 厂商的合成"
              " #锚点 条目、同标题影子折叠），归档 .md 中仍全量保留，无需核查。")
    # 模型发布雷达：同一份「归档合并后」全量列表的免费衍生（确定性、无时间戳）
    releases = extract_model_releases(intel_list)
    wrote_rel = write_model_releases(feeds_dir / "model-releases.json", releases)
    print(f"      模型发布雷达 {len(releases)} 个事件"
          f"（{('已刷新 ' + 'model-releases.json') if wrote_rel else '无内容变化，未改写'}）")
    # 额度/活动变化流：只收变更日志（AI 采纳记录）里的额度/活动变化；日志文件在
    # 首次采纳前不存在是常态（含 --rebuild-only，本仓库根可能还没有它），此时不产出。
    # 模型发布雷达全量已存 model-releases.json，不再混进这条流。
    # 额度变化条目直接链到 README 里该厂商的档案锚点，阅读器一点即达。
    changelog_text = ""
    cl_path = changelog_path or (root / CHANGELOG_MD)
    if cl_path.exists():
        changelog_text = cl_path.read_text(encoding="utf-8")
    # 一览与档案锚点都按 yaml 全集出（序号 = 全量巡检写出的 README 章节号）
    quotas = build_quotas_payload(all_vendors, reviews)
    anchors = {row["id"]: row["anchor"] for row in quotas["vendors"]}
    # A merged vendor's old RSS item and historical README anchor remain stable.
    for row in quotas["vendors"]:
        for legacy in row.get("merged_vendors", []):
            anchors.setdefault(legacy["id"], legacy["readme_anchor"])
    n_changes = write_intel_changes_feed(
        feeds_dir, changelog_text, feeds_base, anchors)
    if n_changes:
        print(f"      额度/活动变化流 {n_changes} 条（{INTEL_CHANGES_FEED} + intel-changes.json）")
    # 周报 / 月报：同一批「归档 + 变化日志 + 发布雷达」的策展视图。必须排在
    # model-releases 与变化日志之后（它们就是输入），OPML 之前（订阅清单要知道
    # 两条流是否真的存在）。
    digest_issues, digest_stats = write_digests(
        root, intel_list, changelog_text, releases, anchors,
        feeds_dir=feeds_dir, feeds_base=feeds_base)
    n_weekly = sum(1 for i in digest_issues if i["kind"] == "weekly")
    n_monthly = sum(1 for i in digest_issues if i["kind"] == "monthly")
    print(f"      周报/月报 {len(digest_issues)} 期（周 {n_weekly} / 月 {n_monthly}；"
          f"本次改写 {digest_stats['written']} 个 Markdown"
          f"{'，索引已刷新' if digest_stats['index'] else '，索引无变化'}）")
    # OPML 放在变化流之后：清单里的「情报变化」组必须指向**真实存在**的文件
    # （两类事件都没有时该流不产出，新 fork 首轮列出就是 404）。
    # 「本轮产出 or 磁盘已有」：旧文件已随 Pages 发布时，本轮零事件不该把
    # 一个还能订的源从清单里摘掉。
    n_feeds = write_opml(opml_path, intel_list, feeds_base,
                         merged_limit=rss_limit,
                         changes_feed=bool(n_changes)
                         or (feeds_dir / INTEL_CHANGES_FEED).exists(),
                         feeds_dir=feeds_dir,
                         digest_feeds=bool(digest_issues))
    print(f"      {opml_path.name}（{n_feeds} 个订阅源"
          f"{'：官方原生 + 自建源 + 聚合流 + 英文镜像 + 英文聚合流 + 周报月报' if feeds_base else '（仅官方原生源，未推导出 Pages 前缀）'}）")
    wrote_q = _write_json(feeds_dir / "quotas.json", quotas)
    print(f"      额度快照 quotas.json {quotas['count']} 家"
        f"（{'已刷新' if wrote_q else '无内容变化，未改写'}）")

    # 顶部「懒人首选」速览图：GUIDE_META 的视图，跟巡检一起重生成（不再手绘 PNG）。
    # 写成「同内容不落盘」以满足 G5（同一份源连跑两次零改写）。
    picks_svg_path = picks_svg_path or root / TOP_PICKS_SVG
    # 磁盘重排的 intel_list 仅含有动态源的厂商；首选图须使用 yaml 全集。
    picks_svg = render_picks_svg(order_vendor_records(_stub_intel_list(all_vendors)))
    wrote_picks = not picks_svg_path.exists() or \
        picks_svg_path.read_text(encoding="utf-8") != picks_svg
    if wrote_picks:
        picks_svg_path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(picks_svg_path, picks_svg, newline=None)
    print(f"      懒人首选速览图 {TOP_PICKS_SVG}"
          f"（{'已刷新' if wrote_picks else '无内容变化，未改写'}）")

    import site_builder
    site_dir = feeds_dir.parent if feeds_dir.name == "feeds" else (root / "docs")
    site_stats = site_builder.build_static_site(
        site_dir,
        site_base=_feeds_site_base(feeds_base),
        feeds_base=feeds_base,
        intel_list=intel_list,
        quotas=quotas,
        releases=releases,
        changes=parse_intel_changelog(changelog_text),
        digest_issues=digest_issues,
        native_feed_vendors=_native_feed_vendors(intel_list),
        clean_removed=clean_removed,
    )
    print(f"      静态情报页 {site_stats['static_pages']} 页"
          f"（本次改写 {site_stats['static_changed']} 个文件，sitemap {site_stats['sitemap_urls']} 条 URL）")

    return {"news_md_changed": bool(news_changed), "rss_files": n_rss,
            "rss_items": n_rss_items, "rss_changed": n_rss_changed,
            "rss_future_excluded": n_future_excluded,
            "rss_other_excluded": n_other_excluded,
            "releases": len(releases),
            "releases_changed": bool(wrote_rel), "changes": n_changes,
            "digests": len(digest_issues), "digests_changed": digest_stats["written"],
            "opml_feeds": n_feeds, "quotas_count": quotas["count"],
            "quotas_changed": bool(wrote_q),
            "picks_svg_changed": bool(wrote_picks),
            "static_pages": site_stats["static_pages"],
            "static_changed": site_stats["static_changed"]}


def _qc_git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], timeout=30,
                                   stderr=subprocess.PIPE, encoding="utf-8")


def _corpus_changes(root: Path, base: str) -> tuple[str, set[str]]:
    revision = _qc_git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").strip()
    scope = ("docs/articles", "docs/feeds/bodies.json", "llm-news")
    changed = _qc_git(root, "diff", "--name-only", "-z", revision, "--", *scope)
    untracked = _qc_git(root, "ls-files", "-z", "--others", "--exclude-standard", "--", *scope)
    return revision, set((changed + untracked).split("\0")) - {""}


def _translation_content_changes(root: Path, revision: str, changed: set[str]) -> set[str]:
    """Publication-date edits do not modify translations; keep every other change."""
    from ops.corpus_audit import read_baseline_articles

    articles = sorted(path for path in changed if path.startswith("docs/articles/")
                      and path.endswith(".md") and (root / path).is_file())
    baseline = read_baseline_articles(root, revision, [root / path for path in articles])

    def without_publication_date(text: str) -> str | None:
        # Remove only the single date field in the opening frontmatter, never a
        # similarly named line in the article or any other metadata.
        text = text.replace("\r\n", "\n")
        if not text.startswith("---\n"):
            return None
        parts = text.split("---\n", 2)
        if len(parts) != 3:
            return None
        meta, count = re.subn(r"(?m)^date:[^\n]*\n", "", parts[1])
        return meta + "---\n" + parts[2] if count == 1 else None

    relevant = set(changed)
    for path in articles:
        if path not in baseline:
            continue
        prior = without_publication_date(baseline[path])
        current = without_publication_date((root / path).read_text(encoding="utf-8"))
        if prior is not None and current is not None and prior == current:
            relevant.discard(path)
    return relevant


def _changed_corpus_paths(root: Path, base: str = "HEAD") -> list[str]:
    revision, changed = _corpus_changes(root, base)
    return _translation_paths(root, _translation_content_changes(root, revision, changed))


def _translation_paths(root: Path, changed: set[str]) -> list[str]:
    """中英文任一侧有改动时，选择对应的现存中文稿，含尚未跟踪的文件。"""
    translations = set()
    for path in changed:
        if not path.startswith("docs/articles/") or not path.endswith(".md"):
            continue
        if path.endswith(".en.md"):
            path = path.removesuffix(".en.md") + ".md"
        if (root / path).is_file():
            translations.add(path)
    return sorted(translations)


def _ledger_delta(root: Path, revision: str, changed: set[str]) -> tuple[list[str], set[str]]:
    """返回新增台账偏差及需重检的译稿。已有的旧哈希偏差仍可保留。"""
    import fulltext
    ledger = "docs/feeds/bodies.json"
    if ledger not in changed and not any(p.endswith(".md") for p in changed):
        return [], set()

    previous = {}
    if _qc_git(root, "ls-tree", revision, "--", ledger):
        previous = json.loads(_qc_git(root, "show", f"{revision}:{ledger}"))["bodies"]
    current = fulltext.load_bodies(root / ledger)
    if previous and not current:
        return ["正文台账被清空或删除"], set()
    issues = []
    recheck = set()
    if ledger in changed:
        # 按路径比较，允许换键、迁移和连同文件一起删除。
        def linked_paths(rows):
            return {row[field] for row in rows.values()
                    for field in ("en_path", "zh_path") if row.get(field)}

        for path in sorted(linked_paths(previous) - linked_paths(current)):
            if re.fullmatch(r"docs/articles/[a-z0-9_]+/[\w-]+(?:\.en)?\.md", path) and (root / path).is_file():
                issues.append(f"{path}: 正文失去台账关联")
    for key, row in current.items():
        old = previous.get(key, {})
        zh = row.get("zh_path")
        if zh and (zh in changed or row != old):
            if not re.fullmatch(r"docs/articles/[a-z0-9_]+/[\w-]+\.md", zh):
                issues.append(f"{key}: 非法中文路径 {zh}")
                continue
            if any(row.get(f) != old.get(f) for f in ("zh_path", "en_path", "translator", "zh_status")):
                recheck.add(zh)
            fm, _ = fulltext.read_body_doc(root / zh)
            fields = {"status": "zh_status", "translator": "translator"}
            drift = [f for f, column in fields.items() if fm.get(f) != row.get(column)]
            if drift and old.get("zh_path") == zh:
                prior, _ = fulltext.parse_body_doc(_qc_git(root, "show", f"{revision}:{zh}"), Path(zh))
                drift = [f for f in drift if fm.get(f) != prior.get(f)
                         or row.get(fields[f]) != old.get(fields[f])]
            if drift:
                issues.append(f"{zh}: 译文与台账不一致 {', '.join(drift)}")
        path = row.get("en_path")
        if not path or (path not in changed and row == old):
            continue
        if not re.fullmatch(r"docs/articles/[a-z0-9_]+/[\w-]+\.en\.md", path):
            issues.append(f"{key}: 非法英文路径 {path}")
            continue
        if not (root / path).is_file():
            issues.append(f"{key}: 缺英文文件 {path}")
            continue
        _, body = fulltext.read_body_doc(root / path)
        sha = row.get("body_sha")
        if sha == fulltext.body_sha_of(body):
            continue
        if old.get("en_path") == path and old.get("body_sha") == sha:
            original = _qc_git(root, "show", f"{revision}:{path}")
            _, old_body = fulltext.parse_body_doc(original, Path(path))
            if fulltext.body_sha_of(old_body) != sha:
                continue
        issues.append(f"{path}: 台账 body_sha 与英文正文不一致")
    return issues, recheck


def _furniture_preview(root: Path, selected: list[str], only_rule: str | None) -> int:
    import fulltext

    paths = sorted({root / path for path in selected}) if selected else sorted(
        (root / "docs/articles").glob("*/*.md"))
    totals, files, links = Counter(), Counter(), Counter()
    issues = 0
    print(f"[furniture-preview] 扫描 {len(paths)} 个 Markdown 文件")
    for path in paths:
        name = path.relative_to(root) if path.is_relative_to(root) else path
        try:
            fm, body = fulltext.read_body_doc(path)
            changes, errors = fulltext.preview_furniture(body, fm.get("url", ""))
        except (OSError, ValueError) as exc:
            issues += 1
            print(f"  {name}：{exc}", file=sys.stderr)
            continue
        for error in errors:
            issues += 1
            print(f"  {name}：{error}", file=sys.stderr)
        lines = body.split("\n")
        seen = set()
        for i, rule, new, removed in changes:
            if only_rule and rule != only_rule:
                continue
            totals[rule] += 1
            links[rule] += len(removed)
            seen.add(rule)
            if selected or totals[rule] <= 3:
                print(f"  {rule} {name} 正文第 {i + 1} 行")
                prev = next((line for line in reversed(lines[:i]) if line.strip()), "")
                following = next((line for line in lines[i + 1:] if line.strip()), "")
                if prev:
                    print(f"      {prev[:200]}")
                print(f"    - {lines[i][:300]}")
                if new:
                    print(f"    + {new[:300]}")
                if following:
                    print(f"      {following[:200]}")
                if removed:
                    print(f"      移除链接目标：{', '.join(removed)}")
        files.update(seen)
    for rule in sorted(totals):
        print(f"  {rule}: {files[rule]} 篇，{totals[rule]} 行，{links[rule]} 个移除链接目标")
    print(f"  合计 {sum(totals.values())} 行，{issues} 项检查异常")
    return 1 if issues else 0


def resolve_bodies_budget(parser: argparse.ArgumentParser, args) -> float:
    """正文单轮墙钟预算（秒）：`--ai-bodies` 与 `--mt-bodies` 共用同一个开关与默认值。"""
    import fulltext
    budget = (args.ai_bodies_budget_seconds
              if args.ai_bodies_budget_seconds is not None
              else fulltext.BODY_TRANSLATE_BUDGET_SECONDS)
    if not math.isfinite(budget) or budget < 0:
        parser.error("--ai-bodies-budget-seconds 必须是有限的非负秒数")
    return budget


def _cmd_furniture_preview(args, root) -> int:
    return _furniture_preview(root, args.furniture_path, args.furniture_rule)


def _cmd_digest_packet(args, root) -> int:
    today_d = date.today()
    intel_list, changelog_text, releases = _load_digest_disk_context(root, args)
    curations = load_digest_curations(root / DIGEST_CURATIONS_FILE)
    if args.digest_packet.strip().lower() == "pending":
        pending_rows = []
        for p in _digest_target_periods(root, today_d, curations):
            ckey = f"{p['kind']}:{p['period']}"
            if _is_v2_curation(curations.get(ckey)) and (p["kind"] == "weekly" or curations[ckey].get("monthly_analysis")):
                continue
            pkt = build_digest_packet(root, intel_list, changelog_text, releases, p, today=today_d)
            pkt.pop("_bundle", None)
            if not pkt["changes"] and not pkt["releases"] and not pkt["candidates"]:
                continue
            pending_rows.append({
                "key": ckey,
                "kind": p["kind"],
                "period": p["period"],
                "start": p["start"],
                "end": p["end"],
                "state": "legacy_v1" if ckey in curations else "uncurated",
                "changes": len(pkt["changes"]),
                "releases": len(pkt["releases"]),
                "candidates": len(pkt["candidates"]),
            })
        print(json.dumps({"pending": pending_rows}, ensure_ascii=False, indent=2))
        return 0
    spec = _resolve_period_arg(args.digest_packet)
    if not spec:
        print(f"  [digest-packet] 无法识别周期：{args.digest_packet}", file=sys.stderr)
        return 2
    pkt = build_digest_packet(root, intel_list, changelog_text, releases, spec, today=today_d)
    pkt.pop("_bundle", None)
    print(json.dumps(pkt, ensure_ascii=False, indent=2))
    return 0


def _cmd_score_articles(args, root) -> int:
    if args.score_period and not _resolve_period_arg(args.score_period):
        print(f"  [score-articles] 无法识别周期：{args.score_period}", file=sys.stderr)
        return 2
    intel_list, _changelog_text, _releases = _load_digest_disk_context(root, args)
    scored, skipped, failed = score_articles_with_decision(
        root, intel_list, limit=args.score_limit, days=args.score_days,
        period=args.score_period, force=args.score_force, daily=getattr(args, "score_daily", False))
    print(f"  [score-articles] 新增评分 {scored} 篇，缓存跳过 {skipped} 篇，失败 {failed} 篇。")
    return 0


def _cmd_apply_digest_curation(args, root) -> int:
    raw_text = (sys.stdin.read() if args.apply_digest_curation == "-"
                else Path(args.apply_digest_curation).read_text(encoding="utf-8"))
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        print(f"  [apply-digest-curation] JSON 解析失败：{exc}", file=sys.stderr)
        return 2
    intel_list, changelog_text, releases = _load_digest_disk_context(root, args)
    saved, errs = apply_digest_curations(root, payload, intel_list, changelog_text, releases,
                                         keep_frozen=args.digest_keep_frozen)
    if errs:
        for e in errs:
            print(f"  [apply-digest-curation] 校验失败：{e}", file=sys.stderr)
        return 1
    print(f"  [apply-digest-curation] 已校验并冻结 {len(saved)} 期：{', '.join(saved)}。"
          " 请随后运行 --render-only 刷新周报/月报产物。")
    return 0


def _cmd_ai_digests(args, root) -> int:
    intel_list, changelog_text, releases = _load_digest_disk_context(root, args)
    done, failed = curate_digests_with_llm(
        root, intel_list, changelog_text, releases,
        limit=args.ai_digests_limit, force_periods=set(args.ai_digests_force))
    print(f"  [ai-digests] 完成 {done} 期策展，失败 {failed} 期。")
    return 0


def _cmd_mark_translated(args, root) -> int:
    import fulltext
    bodies = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    key = args.mark_translated
    if key not in bodies:
        print(f"  [mark-translated] 未知 ledger key：{key}", file=sys.stderr)
        return 2
    zh = (Path(args.zh_file).read_text(encoding="utf-8")
          if args.zh_file else sys.stdin.read())
    try:
        fulltext.mark_translated(root, bodies, key=key, zh_body_md=zh.strip("\n"),
                                 translator="agent", today=datetime.now().strftime("%Y-%m-%d"))
    except (fulltext.EmptyTranslationError, fulltext.TranslationAlignmentError) as exc:
        print(f"  [mark-translated] {exc}", file=sys.stderr)
        return 2
    fulltext.save_bodies(root / "docs/feeds/bodies.json", bodies)
    errs = fulltext.validate_bodies(root, bodies)
    for e in errs:
        print(f"  [fulltext-guard] {e}", file=sys.stderr)
    print(f"  [mark-translated] 已记译文：{key}")
    return 1 if errs else 0


def _cmd_mark_unreachable(args, root) -> int:
    import fulltext
    bodies = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    try:
        unknown, dropped = mark_unreachable(root, bodies, args.mark_unreachable,
                                            note=args.unreachable_note,
                                            save=lambda b: fulltext.save_bodies(root / "docs/feeds/bodies.json", b))
    except ValueError as exc:
        print(f"  [mark-unreachable] {exc}", file=sys.stderr)
        return 2
    if unknown:
        print(f"  [mark-unreachable] 未知 slug：{', '.join(unknown)}", file=sys.stderr)
        return 2
    for slug in args.mark_unreachable:
        print(f"  [mark-unreachable] {slug} → unreachable")
    errs = fulltext.validate_bodies(root, bodies)
    for msg in errs:
        print(f"  [fulltext-guard] {msg}", file=sys.stderr)
    print(f"  [mark-unreachable] 共 {len(args.mark_unreachable)} 条；退避账清掉 {dropped} 条")
    return 1 if errs else 0


def _cmd_repolish_titles(args, root) -> int:
    stats = repolish_archived_titles(
        root, vendors=args.only, since=args.title_since,
        limit=args.repolish_limit,
        check_limit=max(args.repolish_limit * 5, 100),
        dry_run=args.repolish_dry_run)
    tag = "[repolish-titles:dry-run]" if stats["dry_run"] else "[repolish-titles]"
    print(f"  {tag} 扫过 {stats['scanned']} 行、机翻复核 {stats['checked']} 条、"
          f"候选 {stats['candidates']} 条；改写 {stats['rewritten']} 条"
          f"（无合格译文 {stats['skipped']} 条、台账同步 {stats['ledger']} 条）")
    for vendor, old, new in stats["changes"]:
        print(f"   - {vendor}：{old[:44]} → {new[:44]}")
    if stats["rewritten"] and not stats["dry_run"]:
        print("  下一步：--render-only 刷新视图 → --repair-body-titles 对齐语料 frontmatter")
    return 0


def _cmd_repair_body_titles(args, root) -> int:
    import fulltext
    rows = fulltext.iter_article_rows(root / "docs/feeds/articles.json")
    stats = fulltext.repair_body_titles(root, rows)
    print(f"  [repair-body-titles] 查过 {stats['checked']} 个文件："
          f"纠正 {stats['fixed']} 个（第二次跑应为 0）")
    return 0


def _cmd_repair_original_titles(args, root) -> int:
    import fulltext
    bodies = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    fixed = fulltext.repair_original_titles(root, bodies)
    print(f"  [repair-original-titles] 回填 {fixed} 篇译文的原题；未改正文、日期或台账。")
    return 0


def _cmd_repair_body_sha(args, root) -> int:
    import fulltext
    bodies = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    stats = fulltext.repair_body_sha(root, bodies)
    left = fulltext.corpus_body_sha_mismatches(root, bodies)
    print(f"  [repair-body-sha] 查过 {stats['checked']} 个文件："
          f"补 {stats['added']} 个、纠正 {stats['fixed']} 个、残留对不上 {len(left)} 个")
    for e in left[:8]:
        print(f"  [fulltext-guard] {e}", file=sys.stderr)
    errs = fulltext.validate_bodies(root, bodies)
    for e in errs[:8]:
        print(f"  [fulltext-guard] {e}", file=sys.stderr)
    return 1 if (left or errs) else 0


def _batch_issues(root: Path, vendors: list[str]) -> list[str]:
    """只读验收。日常 CI 允许增量积压，本地批次须单独列出未完成项。"""
    import fulltext
    bodies = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    scope = {k: e for k, e in bodies.items() if not vendors or k.partition("\t")[0] in vendors}
    if not scope:
        return ["批次范围内没有台账记录"]
    missing = set(vendors) - {k.partition("\t")[0] for k in scope}
    issues = [f"未知厂商 {v}" for v in sorted(missing)]
    issues.extend(fulltext.validate_bodies(root, scope))
    issues.extend(f"pending: {key}" for key in fulltext.pending_translation_keys(scope))
    issues.extend(f"fetch_failed: {key}" for key, row in scope.items()
                  if row.get("en_status") == "fetch_failed")
    return issues


def _qc_article_date(raw) -> tuple[str, datetime | None]:
    """严格识别日期字段，另保留能够证明为同一时刻的时区信息。"""
    text = str(raw or "").strip()
    if not text:
        return "", None
    if re.fullmatch(r"\d{1,2}/\d{1,2}/20\d{2}", text):
        m, day, year = map(int, text.split("/"))
        if m <= 12 and day <= 12 and m != day:
            return "", None
        if m > 12:
            day, m = m, day
        return _ymd_or_empty(year, m, day), None
    if re.fullmatch(r"(?:20\d{2}\d{2}\d{2}|20\d{2}[-/.年]\s*\d{1,2}[-/.月]\s*\d{1,2}日?)", text):
        return normalize_feed_date(text), None
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        if re.fullmatch(r"[A-Za-z]+\.?\s+\d{1,2},?\s+20\d{2}", text):
            return normalize_feed_date(text), None
        if not re.fullmatch(r"(?:[A-Za-z]{3},\s+)?\d{1,2}\s+[A-Za-z]{3}\s+20\d{2}\s+"
                            r"\d{2}:\d{2}(?::\d{2})?\s+(?:[+-]\d{4}|UT|UTC|GMT)", text):
            return "", None
        try:
            stamp = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return "", None
    if stamp.year < 2000:
        return "", None
    return stamp.date().isoformat(), stamp if stamp.utcoffset() is not None else None


def _article_date_warning(row: dict, read_meta, archive_date=None) -> tuple | None:
    """比较发布日期声明，不把抓取日期当成发布日期证据。"""
    if row.get("en_status") in {"fetch_failed", "paywall", "index_page", "unreachable"} and row.get("zh_status") != "translated":
        return None
    values = {}
    captures = {}
    for label, field in (("EN", "en_path"), ("ZH", "zh_path")):
        path = row.get(field, "")
        if not re.fullmatch(r"docs/articles/[a-z0-9_]+/[\w-]+(?:\.en)?\.md", path):
            continue
        meta = read_meta(path)
        if meta is not None:
            values[label] = meta.get("date", "")
            captures[label] = meta.get("captured", "")
    if not values:  # 缺文件、无效 frontmatter 仍由原来的语料校验负责
        return None
    values["ledger"] = row.get("date", "")
    captures["ledger"] = row.get("captured", "")
    if archive_date is not None:
        values["archive"] = archive_date
    dates = {label: _qc_article_date(value) for label, value in values.items()}
    norm = {label: date[0] for label, date in dates.items()}
    invalid = tuple(label for label, value in values.items() if str(value or "").strip() and not norm[label])
    missing = tuple(label for label, value in values.items() if not str(value or "").strip())
    valid = [(day, stamp) for day, stamp in dates.values() if day]
    reasons = []
    if any(a_day != b_day and (a_stamp is None or b_stamp is None or a_stamp != b_stamp)
           for i, (a_day, a_stamp) in enumerate(valid) for b_day, b_stamp in valid[i + 1:]):
        reasons.append("日期冲突")
    if invalid:
        reasons.append("无效或有歧义的日期：" + ", ".join(invalid))
    if missing and len(missing) < len(values):
        reasons.append("日期缺失：" + ", ".join(missing))
    if not reasons:
        return None
    fallback = tuple(label for label, value in norm.items()
                     if value and value == _qc_article_date(captures.get(label))[0])
    # 指纹不含标题、正文、抓取时间或同一天的不同日期格式。
    signature = (tuple((label, norm[label] or str(value or "").strip()) for label, value in values.items()),
                 tuple(reasons))
    details = "; ".join(f"{label}={value or '（空）'}" for label, value in values.items())
    hint = f"；{', '.join(fallback)} 与抓取日相同，可能是回退值，不能据此确认发布日期" if fallback else ""
    return signature, f"{' / '.join(reasons)}：{details}{hint}"


def _article_date_warnings(root: Path, *, revision: str | None = None,
                           changed: set[str] | None = None, paths=(), all_articles=False) -> list[str]:
    """增量模式比对基线警告指纹；显式路径则展示当前问题。"""
    import fulltext
    ledger = "docs/feeds/bodies.json"
    current = fulltext.load_bodies(root / ledger)
    if revision is not None:
        if not changed:
            return []
        previous = (json.loads(_qc_git(root, "show", f"{revision}:{ledger}"))["bodies"]
                    if _qc_git(root, "ls-tree", revision, "--", ledger) else {})
    else:
        previous = {}
    selected = {Path(path).as_posix() for path in paths}

    def archive_dates(vendor, raw):
        dates = {}
        duplicates = set()
        for article in _parse_archive_text(raw):
            key = fulltext.bodies_key(vendor, article.url)
            if key in dates:
                duplicates.add(key)
            dates[key] = article.date
        return {key: day for key, day in dates.items() if key not in duplicates}

    archived, prior_archived = {}, {}
    for path in sorted((root / "llm-news").glob("*.md")):
        rel = path.relative_to(root).as_posix()
        current_dates = archive_dates(path.stem, _read_archive_text(path))
        archived.update(current_dates)
        if revision is not None and rel in changed:
            raw = _qc_git(root, "show", f"{revision}:{rel}") if _qc_git(root, "ls-tree", revision, "--", rel) else ""
            prior_archived.update(archive_dates(path.stem, raw))
        else:
            prior_archived.update(current_dates)

    def read(path, *, old=False):
        try:
            if old and path in changed:
                return fulltext.parse_body_doc(_qc_git(root, "show", f"{revision}:{path}"), Path(path))[0]
            return fulltext.read_body_doc(root / path)[0]
        except (OSError, ValueError, subprocess.CalledProcessError):
            return None

    warnings = []
    for key, row in sorted(current.items()):
        old = previous.get(key, {})
        row_paths = {row.get("en_path"), row.get("zh_path")}
        if revision is None:
            if not all_articles and not selected.intersection(row_paths):
                continue
        elif (not row_paths.intersection(changed)
              and archived.get(key) == prior_archived.get(key)
              and all(row.get(field) == old.get(field) for field in ("date", "en_path", "zh_path"))):
            continue
        result = _article_date_warning(row, read, archived.get(key))
        if not result:
            continue
        prior = _article_date_warning(old, lambda path: read(path, old=True), prior_archived.get(key)) if old else None
        if prior and prior[0] == result[0]:
            continue
        warnings.append(f"{key.replace(chr(9), ' ')}：{result[1]}")
    return warnings


def _cmd_article_dates_all(args, root) -> int:
    warnings = _article_date_warnings(root, all_articles=True)
    for warning in warnings:
        print(f"  WARN [article-date] {warning}")
    print(f"  [article-date] 全量扫描：{len(warnings)} 篇存在日期疑点。未修改历史日期。")
    return 0


def _cmd_translation_qc(args, root) -> int:
    import fulltext
    try:
        issues = _batch_issues(root, args.fetch_vendor) if args.qc_batch else []
        paths = args.qc_path
        if args.qc_all:
            vendors = set(args.fetch_vendor or ())
            paths = [p.relative_to(root).as_posix() for p in sorted((root / "docs/articles").glob("*/*.md"))
                     if not p.name.endswith(".en.md") and (not vendors or p.parent.name in vendors)]
            date_warnings = []
        elif not paths:
            revision, changed = _corpus_changes(root, args.qc_base)
            drift, recheck = _ledger_delta(root, revision, changed)
            issues.extend(drift)
            paths = _translation_paths(root, _translation_content_changes(root, revision, changed) | recheck)
            date_warnings = _article_date_warnings(root, revision=revision, changed=changed)
        else:
            date_warnings = _article_date_warnings(root, paths=paths)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"  [translation-qc] 无法读取增量或台账：{exc}", file=sys.stderr)
        return 2
    for issue in issues:
        print(f"  HARD {issue}")
    for warning in date_warnings:
        print(f"  WARN [article-date] {warning}")
    if args.qc_batch:
        print(f"  [qc-batch] 台账验收发现 {len(issues)} 项问题。")
    if not paths:
        print("  [translation-qc] 本次改动没有对应的中文译稿；可用 --qc-path 指定。")
        return int(bool(issues))
    res = fulltext.translation_qc(
        root, paths, links_advisory=args.qc_links_advisory)
    res["hard"] += len(issues)
    by_tr = " / ".join(f"{k} {v}" for k, v in sorted(res["by_translator"].items()))
    print(f"  [translation-qc] 检查 {res['checked']} 篇（{by_tr or '无'}）；"
          f"跳过无英文源 {res['skipped']} 篇。")
    for r in res["files"]:
        if not r["hard"] and not r["warn"]:
            continue
        print(f"  [{r['path']}]")
        for msg in r["hard"]:
            print(f"    HARD {msg}")
        for msg in r["warn"]:
            print(f"    warn {msg}")
    print(f"  结论：HARD {res['hard']} / WARN {res['warn'] + len(date_warnings)}。"
          f"{'有硬性问题，退出码 1。' if res['hard'] else '无硬性问题。'}")
    return 1 if res["hard"] else 0


def source_body_browser_urls(articles: list[dict], sources: list[dict]) -> set[str]:
    """Opt-in by official source origin/path; default requests-only for all other articles."""
    scopes = [(src.get("vendor_id"), urlparse(src.get("page") or src.get("url", "")))
              for src in sources if src.get("type") in NEWS_TYPES and src.get("body_browser") is True]
    result = set()
    for article in articles:
        url = article.get("url", "")
        parsed = urlparse(url)
        for vendor, scope in scopes:
            if (article.get("vendor") == vendor and parsed.hostname == scope.hostname
                    and parsed.path.startswith(scope.path.rstrip("/") + "/")):
                result.add(url)
                break
    return result


def _cmd_fetch_bodies(args, root) -> int:
    import fulltext
    articles = fulltext.iter_article_rows(root / "docs/feeds/articles.json")
    articles = select_body_rows(articles, args.fetch_vendor)
    keys = None
    targets = articles
    if getattr(args, "fetch_keys_file", ""):
        keys = json.loads(Path(args.fetch_keys_file).read_text(encoding="utf-8"))
        if not isinstance(keys, list) or not all(isinstance(key, str) and "\t" in key for key in keys):
            raise ValueError("fetch-keys-file must contain an array of complete ledger keys")
        keys = set(keys)
        targets = [row for row in articles if fulltext.bodies_key(row["vendor"], row["url"]) in keys]
    config_path = root / "llm-intel.yaml"
    configured_sources = parse_yaml(config_path)[1] if config_path.is_file() else []
    browser_urls = source_body_browser_urls(targets, configured_sources)
    def _body_browser_allowed(url: str) -> bool:
        return not args.no_browser and (args.allow_browser or url in browser_urls)
    bodies = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    # 自愈：把任何旧逻辑误存成 .en.md 的中文原生正文重分类到 .md（幂等、复用缓存、不重抓）
    moved = 0 if getattr(args, "fetch_keys_file", "") else fulltext.reclassify_bodies(root, bodies, vendors=args.fetch_vendor)
    if moved:
        fulltext.save_bodies(root / "docs/feeds/bodies.json", bodies)
        print(f"  [reclassify] {moved} 条按源语言重分类（中文原生 → .md native）。")
    session = build_session()
    timeout = (10.0, args.timeout)
    today = datetime.now().strftime("%Y-%m-%d")
    # 失败退避台账：连续抓不到的行隔几天再试（阶梯见 BODY_RETRY_LADDER）。
    # `--refresh` / `--ignore-body-retry` 都绕过它（要的就是「现在全试一遍」）。
    retry_path = root / BODY_RETRY_LEDGER_NAME
    retry_state = _load_body_retry_ledger(retry_path)
    # 任何「现在就重试」的显式旗标都绕过退避（--retry-unreadable 是窄口重看，
    # 若还被退避挡住，就等于旗标没生效）。
    use_retry = not (args.refresh or args.retry_unreadable
                     or args.ignore_body_retry)
    last_status: dict[str, int] = {}

    def _skip_row(u: str) -> bool:
        return use_retry and not body_retry_due(retry_state.get(u), today)

    def _on_result(u: str, en_status: str) -> None:
        if en_status == "ok":
            retry_state.pop(u, None)
            return
        retry_state[u] = body_retry_after_fail(
            retry_state.get(u), today, last_status.get(u, 0))

    def _flush(b: dict) -> None:
        """每 20 篇的增量落盘：正文台账与退避台账一起写（中断的一轮也留得住）。"""
        fulltext.save_bodies(root / "docs/feeds/bodies.json", b)
        _save_body_retry_ledger(retry_path, retry_state)

    def _fetch_body(u: str):
        # 正文抓取按 URL 反查源声明的语言与 locale cookie：CI 与本机跑的必须是
        # **同一种语言**的页面，否则同一条公告按锚点各存一份（见 news_source_locale_cookies）。
        # 语言同样要往下传：漏了它，requests 用会话默认的 zh-CN 头、浏览器用
        # zh-CN 上下文，英文源会被站点 302 到本地化页（openai）或直接 500
        # （cerebras 的 CMS），抓回来的是 cookie 弹层而不是正文。
        # 文档站 HTML 是 JS 壳时改抓官方 `.md` 端点（见 markdown_body_url）；
        # 台账仍按原 URL 记，身份不漂移。
        target = markdown_body_url(u)
        page = fetch_url(session, target, "news", browser=browser if _body_browser_allowed(u) else None,
                         timeout=timeout,
                         lang=declared_source_lang(u, news_lang_table()),
                         locale_cookie=declared_source_cookie(u),
                         accept_language=declared_source_accept_language(u),
                         raw_limit=BODY_RAW_LIMIT)
        last_status[u] = page.status_code or 0
        raw = _markdown_body_text(page.raw or "") if target != u else (page.raw or "")
        return (raw, page.ok, page.status_code or 0, page.final_url or u)

    def _refetch_body(u: str):
        """`fetch_url` 的浏览器兜底只在 not ok / 4xx / sparse / 拦截标记时触发，
        覆盖不到「200 + 大量 HTML、但正文是前端渲染的」这一档 —— 实测
        cohere.com/research/* 有 500KB+ HTML 却抽不出 0 字，渲染后是 6000+ 字正文。
        这里直接调 `browser.render` 补上那一档，只在真的读不出来时才多付这一次渲染。"""
        if not browser.enabled or not _body_browser_allowed(u):
            return ("", False, 0, u)
        rendered = browser.render(u, declared_source_lang(u, news_lang_table()),
                                   locale_cookie=declared_source_cookie(u),
                                   accept_language=declared_source_accept_language(u))
        if not rendered:
            return ("", False, 0, u)
        html, final_url, code = rendered
        return (html, True, code or 200, final_url or u)

    print(f"[维护] 正文抓取：{len(targets)} 篇（{'重抓未译条目' if args.refresh else '只补缺失'}，"
          f"浏览器兜底{'开' if (not args.no_browser and (args.allow_browser or browser_urls)) else '关'}）...")
    skipped = sum(1 for r in targets if _skip_row(r.get("url") or ""))
    if skipped:
        print(f"  [body-retry] {skipped} 篇在退避窗口内（连续抓不到，隔几天再试）；"
              f"要立刻重试用 --ignore-body-retry。")
    publication_dates: dict[str, str] = {}
    with BrowserSession(enabled=not args.no_browser and bool(args.allow_browser or browser_urls)) as browser:
        written = fulltext.fetch_bodies(root, articles, bodies, fetch=_fetch_body,
                                        today=today, only_missing=not args.refresh,
                                        retry_unreadable=args.retry_unreadable,
                                        limit=args.fetch_limit, save=_flush, fetch_keys=keys,
                                        refetch=_refetch_body,
                                        skip=_skip_row, on_result=_on_result,
                                        on_publication_date=publication_dates.__setitem__)
    # 吸收子代理/人工写到磁盘的中文译文（单点写 ledger）
    scope = bodies if keys is None else {k: bodies[k] for k in keys if k in bodies}
    rec = fulltext.reconcile_translations(root, scope)
    if rec:
        print(f"  [reconcile] {rec} 篇磁盘上已有中文译文，标记 translated。")
    fulltext.save_bodies(root / "docs/feeds/bodies.json", bodies)
    synced = reconcile_unpublished_article_dates(root, bodies, publication_dates)
    if synced:
        print(f"  [article-date] 首次发布前统一 {synced} 篇官方正文发布日期。")
    _save_body_retry_ledger(retry_path, retry_state)
    errs = fulltext.validate_bodies(root, bodies)
    for e in errs:
        print(f"  [fulltext-guard] {e}", file=sys.stderr)
    ok = sum(1 for e in bodies.values() if e.get("en_status") == "ok")
    failed = sum(1 for e in bodies.values()
                 if e.get("en_status") in ("fetch_failed", "paywall", "unreachable"))
    print(f"  本轮写 {written} 篇；ledger 共 {len(bodies)} 条（ok {ok} / 抓不到 {failed}）。")
    return 1 if errs else 0


def _cmd_ai_bodies(args, root, parser) -> int:
    import fulltext
    import ai_review
    fallback_path = os.environ.get("MT_FALLBACK_PATH")
    bodies = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    if not ai_review.luna_available():
        if fallback_path:
            _atomic_write_text(Path(fallback_path), json.dumps(fulltext.pending_translation_keys(bodies)))
        handoff = "待译项已登记到机翻清单" if fallback_path else "正文保留待译"
        print(f"  [ai-bodies] Luna 未配置或本轮不可用，{handoff}。")
        return 0
    pending = len(fulltext.pending_translation_keys(bodies))
    today = datetime.now().strftime("%Y-%m-%d")
    budget = resolve_bodies_budget(parser, args)
    chunk_desc = "整篇原文单次翻译，不按字符数拆分"
    budget_desc = f"{budget:g}s" if budget else "不限"
    print(f"  [ai-bodies] 待译 {pending} 篇，经 {ai_review.LUNA_MODEL} 逐篇译"
          f"（本次上限 {args.ai_bodies_limit or '不限'}；{chunk_desc}；"
          f"墙钟预算 {budget_desc}）...")
    stats = {}
    done = fulltext.translate_bodies_llm(
        root, bodies, translate_luna_body, today=today, limit=args.ai_bodies_limit,
        char_cap=0,
        budget_seconds=budget, stats=stats, flush_every=1,
        save=lambda b: fulltext.save_bodies(root / "docs/feeds/bodies.json", b))
    fulltext.save_bodies(root / "docs/feeds/bodies.json", bodies)
    if fallback_path:
        _atomic_write_text(Path(fallback_path), json.dumps(stats["failed_keys"]))
    errs = fulltext.validate_bodies(root, bodies)
    for e in errs:
        print(f"  [fulltext-guard] {e}", file=sys.stderr)
    left = len(fulltext.pending_translation_keys(bodies))
    print(f"  本轮译 {done} 篇；待译从 {pending} 降到 {left}"
          f"（{pending - left} 已译，{left} 仍 pending）。")
    # 归类读数：专治「译了 0 篇却看不出为什么」——每篇去哪一类都摊开。
    print(f"  [ai-bodies] 归类：考虑 {stats.get('considered', 0)}｜整篇译成 {stats.get('translated', 0)}"
          f"｜无正文 {stats.get('no_en', 0)}｜校验不过 {stats.get('rejected', 0)}"
          f"｜调用报错 {stats.get('errored', 0)}｜墙钟到点 {stats.get('budget', 0)}")
    for msg in stats.get("errors", []):
        print(f"  [ai-bodies] 调用异常样本：{msg}", file=sys.stderr)
    return 1 if errs else 0


def _cmd_mt_bodies(args, root, parser) -> int:
    import fulltext
    import provider_profiles
    # MT 走 Google gtx（无 key、无 LLM 额度墙），按块译、代码块原样保留。
    # char_cap 放宽：分块已消化长度问题，长文也能覆盖（不像 LLM 会截断产半成品）。
    bodies = fulltext.load_bodies(root / "docs/feeds/bodies.json")
    pending = len(fulltext.pending_translation_keys(bodies))
    # CI 只接手本轮确认失败的项。Luna 步骤被跳过或硬超时时不能把整个队列转机翻。
    only_keys = None
    if fallback_path := os.environ.get("MT_FALLBACK_PATH"):
        path = Path(fallback_path)
        only_keys = set(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else set()
        if not only_keys:
            print("  [mt-bodies] 本轮无需要机翻的失败项。")
            return 0
    today = datetime.now().strftime("%Y-%m-%d")
    # 机翻同样吃墙钟预算：gtx 没有额度墙，但不该无限跑——到点剩余留 pending 给下一轮。
    budget = resolve_bodies_budget(parser, args)
    deadline = time.monotonic() + budget if budget else None

    def translate(_title: str, en_body: str) -> str:
        return provider_profiles.translate_body_to_zh(en_body, deadline=deadline, require_complete=True)

    budget_desc = f"{budget:g}s" if budget else "不限"
    print(f"  [mt-bodies] 待译 {pending} 篇，走 Google 机翻（按块、代码块原样保留；"
          f"本次上限 {args.mt_bodies_limit or '不限'}；墙钟预算 {budget_desc}）...")
    stats = {}
    done = fulltext.translate_bodies_llm(
        root, bodies, translate, today=today, limit=args.mt_bodies_limit,
        char_cap=60_000, translator="mt", stats=stats, budget_seconds=budget, only_keys=only_keys,
        save=lambda b: fulltext.save_bodies(root / "docs/feeds/bodies.json", b))
    fulltext.save_bodies(root / "docs/feeds/bodies.json", bodies)
    errs = fulltext.validate_bodies(root, bodies)
    for e in errs:
        print(f"  [fulltext-guard] {e}", file=sys.stderr)
    left = len(fulltext.pending_translation_keys(bodies))
    print(f"  [mt-bodies] 归类：考虑 {stats.get('considered', 0)}｜译成 {stats.get('translated', 0)}"
          f"｜无正文 {stats.get('no_en', 0)}｜校验不过 {stats.get('rejected', 0)}"
          f"｜调用报错 {stats.get('errored', 0)}｜墙钟到点 {stats.get('budget', 0)}"
          f"｜本轮未轮到 {stats.get('deferred', 0)}")
    print(f"  本轮机翻 {done} 篇；待译从 {pending} 降到 {left}"
          f"（mt 是糙覆盖，重点篇之后本地 agent 重译升级）。")
    return 1 if errs else 0


def _cmd_backfill(args, root) -> int:
    session = build_session()

    def _fetch_article(u: str) -> str:
        rr = session.get(u, timeout=(8.0, args.timeout))
        rr.raise_for_status()
        return response_text(rr)
    news_md = (root / args.news_md) if not Path(args.news_md).is_absolute() else Path(args.news_md)
    llm_news = news_md.parent / "llm-news"
    if args.backfill_dates:
        print(f"[维护] 归档日期回填（只访问缺日期条目的文章页，≤{DATE_BACKFETCH_LIMIT} 页）...")
        visited, filled = backfill_archive_dates(llm_news, _fetch_article)
    elif args.backfill_links:
        only = set(args.only) or None
        scope = f"（仅 {','.join(sorted(only))}）" if only else ""
        print(f"[维护] 归档展示链接回填{scope}（每个分节页只抓一次并核对其真实 id，"
              f"≤{LINK_BACKFETCH_LIMIT} 页；认不出真实锚点的原样不动）...")
        visited, filled = backfill_archive_links(
            llm_news, _fetch_article, vendors=only)
        print(f"      访问 {visited} 页，修复 {filled} 行。")
    else:
        ledger = root / BACKFILL_LEDGER_NAME
        only = set(args.only) or None
        scope = f"（仅 {','.join(sorted(only))}）" if only else ""
        print(f"[维护] 归档英文原文回填{scope}（只访问已汉化且缺原文的条目，"
              f"≤{ORIG_BACKFETCH_LIMIT} 页；台账 {ledger.name} 已记 "
              f"{len(_load_backfill_ledger(ledger))} 条）...")
        visited, filled, recorded = backfill_archive_originals(
            llm_news, _fetch_article, ledger_path=ledger, vendors=only)
        print(f"      访问 {visited} 页，回填 {filled} 条，台账新增 {recorded} 条；"
              "锚点行与台账已记过的 URL 不发请求。")
    print("      请随后运行 --rebuild-only 重排归档并刷新产物。")
    return 0


def _dispatch(run, argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # Windows 控制台中文输出
    except Exception:
        pass

    parser = build_arg_parser()
    args = parser.parse_args(argv)
    if args.qc_batch and not args.translation_qc:
        parser.error("--qc-batch 须配合 --translation-qc 使用")
    if args.qc_all and (not args.translation_qc or args.qc_path):
        parser.error("--qc-all 须配合 --translation-qc，不能同时指定 --qc-path")
    root = _repo_root()
    # 按 CLI 原有优先级选定唯一入口，再决定是否需要写锁和正文批次。
    commands = (
        (args.qc_article_dates_all, _cmd_article_dates_all),
        (args.furniture_preview, _cmd_furniture_preview),
        (args.digest_packet, _cmd_digest_packet),
        (args.score_articles, _cmd_score_articles),
        (args.apply_digest_curation, _cmd_apply_digest_curation),
        (args.ai_digests, _cmd_ai_digests),
        (args.mark_translated, _cmd_mark_translated),
        (args.mark_unreachable, _cmd_mark_unreachable),
        (args.repair_body_titles, _cmd_repair_body_titles),
        (args.repair_original_titles, _cmd_repair_original_titles),
        (args.repolish_titles, _cmd_repolish_titles),
        (args.repair_body_sha, _cmd_repair_body_sha),
        (args.translation_qc, _cmd_translation_qc),
        (args.fetch_bodies, _cmd_fetch_bodies),
        (args.ai_bodies, _cmd_ai_bodies),
        (args.mt_bodies, _cmd_mt_bodies),
        (args.backfill_dates or args.backfill_links or args.backfill_orig, _cmd_backfill),
    )
    command = next((fn for enabled, fn in commands if enabled), run)
    if (command in (_cmd_furniture_preview, _cmd_digest_packet, _cmd_translation_qc, _cmd_article_dates_all)
            or (command is _cmd_repolish_titles and args.repolish_dry_run)
            or (command is run and args.picks_audit)):
        return command(args, root)
    try:
        with writer_lock(root):
            recover(root)
            reload_overrides()
            if command in (_cmd_mark_translated, _cmd_mark_unreachable, _cmd_fetch_bodies,
                           _cmd_ai_bodies, _cmd_mt_bodies):
                import fulltext
                with fulltext.body_batches(root):
                    if command in (_cmd_ai_bodies, _cmd_mt_bodies):
                        return command(args, root, parser)
                    return command(args, root)
            return command(args, root)
    except StateError as exc:
        print(f"[fatal] {exc}", file=sys.stderr)
        return 1


def _cli_entry(run):
    """保留 main(argv) 接口，所有维护入口在分派时按读写类型获取锁。"""
    def entry(argv: list[str] | None = None) -> int:
        return _dispatch(run, argv)
    return entry


@_cli_entry
def main(args, root):
    disk_only = args.rebuild_only or args.render_only
    # 正文维护与视图渲染接在巡检之后，必须保留本轮档案更新的提交标记。
    if not disk_only and not args.guide_render and not args.picks_audit:
        (root / ".ai-changed").unlink(missing_ok=True)
    yaml_path = (root / args.yaml).resolve() if not Path(args.yaml).is_absolute() else Path(args.yaml)
    if not yaml_path.exists():
        print(f"[fatal] 找不到 {yaml_path}", file=sys.stderr)
        return 1

    print(f"[1/4] 解析 {yaml_path.name} ...")
    vendors, sources = parse_yaml(yaml_path)
    grouped = group_sources_by_vendor(sources)
    # 一览（quotas.json）永远按全集出：--only 只是本轮少抓几家，
    # 不该让机读快照跟着缩水（详见 build_quotas_payload docstring）。
    all_vendors = list(vendors)
    print(f"      vendors={len(vendors)}  sources={len(sources)}  "
          f"覆盖厂商={len(grouped)}")

    if args.only:
        wanted = set(args.only)
        vendors = [v for v in vendors if v.get("id") in wanted]
        missing = wanted - {v.get("id") for v in vendors}
        if missing:
            print(f"[warn] --only 指定的 vendor_id 不存在: {sorted(missing)}", file=sys.stderr)

    # 两个「本地更新推荐」专用入口（不跑全量巡检）：
    #   --guide-render  改完 GUIDE_META 后重排 README 攻略块 + 速览图（不联网）
    #   --picks-audit   只抓首选厂商的官方页，打印一手证据（只读）
    if args.guide_render:
        if args.only or args.no_news or disk_only or args.picks_audit:
            print("[fatal] --guide-render 与 --only / --no-news / --render-only / --rebuild-only"
                  " / --picks-audit 互斥（它只重排 README 攻略块与速览图）", file=sys.stderr)
            return 2
        return render_guide_only(
            root, vendors,
            (root / args.readme) if not Path(args.readme).is_absolute() else Path(args.readme))
    if args.picks_audit:
        if args.only or args.no_news or disk_only:
            print("[fatal] --picks-audit 与 --only / --no-news / --render-only / --rebuild-only 互斥"
                  "（它只抓首选厂商的官方页，只读）", file=sys.stderr)
            return 2
        use_browser = not args.no_browser
        with BrowserSession(enabled=use_browser) as browser:
            return run_picks_audit(root, vendors, grouped, build_session(),
                                   delay=args.delay, browser=browser,
                                   timeout=(8.0, args.timeout))

    if disk_only and (args.only or args.no_news):
        print("[fatal] --rebuild-only / --render-only 与 --only / --no-news 互斥"
              "（两者重排的都是全局动态产物）",
              file=sys.stderr)
        return 2
    if args.review_export and args.review_apply:
        print("[fatal] --review-export 与 --review-apply 互斥（先导出后应用）",
              file=sys.stderr)
        return 2
    if disk_only and args.review_export:
        print("[fatal] --review-export 需要实抓组卷（导出的是当次页面构成的核查语料），"
              "与 --rebuild-only / --render-only 互斥", file=sys.stderr)
        return 2
    if disk_only and args.review_apply:
        print("[fatal] --review-apply 需要重验官方页，与 --rebuild-only / --render-only 互斥",
              file=sys.stderr)
        return 2

    session = build_session()
    timeout = (8.0, args.timeout)
    use_browser = not args.no_browser
    if use_browser and not HAS_PLAYWRIGHT and not disk_only:
        print("[info] 未安装 playwright，禁用浏览器兜底（JS/403 页面将仅标注）。"
              "安装后可自动用真实浏览器渲染：pip install playwright")
    intel_list: list[VendorIntel] = []
    snapshots = SnapshotState(root)
    if snapshots.baseline and not disk_only and not args.review_apply:
        print("[info] 快照状态文件不存在：本次为基线建档，只记录页面哈希，不触发 AI 核查。")
    if disk_only and snapshots.corrupt:
        # 损坏的 state 在磁盘重建模式下**修不好**：本模式不落盘快照，`reviews` 只能读到
        # 空表。继续下去会把 quotas.json 里全部厂商的核查日期抹成空并「已刷新」，而 CI 的
        # 重排步骤照常 exit 0、照常提交 —— 一夜之间把 70 家的复查节奏清零（实测 56/70 → 0/70）。
        # 源层坏了就停下来报，不要拿空态重排视图。
        print(f"    [error] {SNAPSHOT_STATE} 解析失败，而本模式不会重建它"
              "（--render-only / --rebuild-only 不落盘快照）。继续会用空 reviews 重排"
              "产物，把 quotas.json 的核查日期全清空。请先修复或删除该文件后重跑。",
              file=sys.stderr)
        return 2
    started = time.time()

    news_md_path = (root / args.news_md) if not Path(args.news_md).is_absolute() else Path(args.news_md)
    feeds_dir = (root / args.feeds_dir) if not Path(args.feeds_dir).is_absolute() else Path(args.feeds_dir)
    # 迁移后的主归档和快照已包含重建数据；独立预览仍使用自己的磁盘输入。
    canonical_news = news_md_path.parent.resolve() == root.resolve()
    page_states = snapshots.news_pages if canonical_news else None
    legacy_original_titles: dict[tuple[str, str], str] | None = {} if page_states is not None else None

    if args.review_apply:
        with BrowserSession(enabled=use_browser) as browser:
            applied = apply_review_packets(
                root, snapshots, vendors, grouped,
                lambda vendor, sources: crawl_vendor(
                    vendor, sources, session, args.delay, browser=browser, timeout=timeout,
                    known_offer_urls=snapshots.known_offer_urls(vendor["id"])),
            )
        # The local patch advances the facts without crawling other vendors.
        # Rebuild the complete README from accepted profiles, including on a retry
        # after the atomic review transaction has already completed.
        if canonical_news:
            readme_path = (root / args.readme) if not Path(args.readme).is_absolute() else Path(args.readme)
            if render_reviewed_readme(readme_path, all_vendors):
                print(f"      [local-review] 已同步 {readme_path.name} 厂商档案与攻略（未重跑巡检）。")
        if not applied:
            return 0
        if args.only or args.no_news:
            return 0
        # 后续只用完整磁盘归档重排视图，避免用局部重验结果覆盖全站。
        disk_only = True

    if disk_only:
        mode = "--review-apply" if args.review_apply else ("--rebuild-only" if args.rebuild_only else "--render-only")
        print(f"[2/4] {mode}："
              "跳过抓取，从磁盘重建 ...")
        if page_states is None:
            news_text = news_md_path.read_text(encoding="utf-8") if news_md_path.exists() else ""
            page_states = _parse_news_md_page_states(news_text)
            legacy_original_titles = load_original_titles(feeds_dir / "articles.json")
        intel_list = rebuild_intel_from_disk(
            vendors, grouped, page_states, news_md_path.parent / "llm-news",
            legacy_original_titles)
        n_arts = sum(len(v.all_news_articles) for v in intel_list)
        print(f"      重建 {len(intel_list)} 个厂商、{n_arts} 篇归档文章（未发起网络请求）。")
    else:
        print(f"[2/4] 开始巡检（{'含博客/RSS 发现' if not args.no_news else '跳过博客/RSS'}；"
              f"浏览器兜底 {'开' if use_browser and HAS_PLAYWRIGHT else '关'}）...")
        with BrowserSession(enabled=use_browser) as browser:
            today_s = date.today().isoformat()
            for idx, vendor in enumerate(vendors, 1):
                vid = vendor.get("id", "unknown")
                brand = vendor.get("brand", vid)
                v_sources = grouped.get(vid, [])
                if args.no_news:
                    v_sources = fact_sources(v_sources)
                # 连续失败自动降级：跳过阈值内的情报源不再拖慢每轮巡检；
                # 到期自动放行重试一次，抓取成功即清零（--force-sources 关闭本机制）。
                skipped_src: list[str] = []
                if not args.force_sources and not snapshots.baseline:
                    usable = []
                    for src in v_sources:
                        stype = src.get("type", "")
                        skey = f"{vid}|{stype}|{src.get('url', '')}"
                        if ((stype in INTEL_TYPES or stype in CONDITION_TYPES)
                                and snapshots.should_skip_source(skey, today_s)):
                            skipped_src.append(skey)
                            continue
                        usable.append(src)
                    v_sources = usable
                if skipped_src:
                    print(f"    [source-skip] 跳过 {len(skipped_src)} 个连续失败源"
                          f"（{SOURCE_SKIP_FAILS} 次失败后冷却 {SOURCE_RETRY_DAYS} 天）："
                          + "、".join(k.split('|')[1] + ":" + k.split('|')[2]
                                      for k in skipped_src[:3])
                          + ("…" if len(skipped_src) > 3 else ""))
                print(f"  [{idx}/{len(vendors)}] {brand} ({vid}) — {len(v_sources)} 个入口")
                try:
                    known_offer_urls = snapshots.known_offer_urls(vid)
                    intel = crawl_vendor(vendor, v_sources, session, args.delay,
                                         browser=browser, timeout=timeout,
                                         known_offer_urls=known_offer_urls)
                except Exception as exc:  # 单厂商失败不终止整体
                    print(f"    [error] 厂商巡检异常，已跳过: {type(exc).__name__}: {exc}",
                          file=sys.stderr)
                    intel = VendorIntel(vendor_id=vid, brand=brand,
                                        homepage=vendor.get("homepage", ""),
                                        products=vendor.get("products") or [])
                if not snapshots.baseline:
                    for p in intel.intel_pages:
                        stype = p.stype or ""
                        if stype not in INTEL_TYPES and stype not in CONDITION_TYPES:
                            continue
                        skey = f"{vid}|{stype}|{p.url}"
                        if p.ok:
                            snapshots.clear_failure(skey)
                        else:
                            snapshots.record_failure(skey, today_s)
                intel_list.append(intel)
                changed_pages = snapshots.stage_vendor(
                    vid, intel,
                    ai_enabled=args.ai_review or args.review_export)
                if changed_pages:
                    labels = ", ".join(sorted({p.stype for p in changed_pages}))
                    print(f"    [change] {len(changed_pages)} 个官方页面文本变化（{labels}）")

    if snapshots.cooldown:
        for cid, (retry_after, n, last_err) in sorted(snapshots.cooldown.items()):
            print(f"    [ai-cooldown] {cid}：AI 已连续失败 {n} 次，{retry_after} 前不再重试"
                  f"（免费层额度保护；最近原因：{last_err or '未知'}）", file=sys.stderr)

    elapsed = time.time() - started
    print(f"[3/4] 巡检完成，耗时 {elapsed:.0f} 秒。")

    # ---- 变化触发式 AI 核查 ----
    changed_map = snapshots.changed_pages
    # 例行复查：页面文本长期不变 ≠ 事实不变（限时活动到期、赠金过期都不改版面）。
    # 超过 N 天没被 AI 真正核查过的厂商也进队列；每次巡检限量，让存量厂商分批轮完。
    forced_review: set[str] = set()
    if ((args.ai_review or args.review_export)
            and not disk_only and not snapshots.baseline
            and args.stale_review_days > 0):
        candidates = [v.vendor_id for v in intel_list
                      if v.vendor_id not in changed_map
                      and any(p.ok and p.text.strip() and p.stype not in NEWS_TYPES
                              for p in v.intel_pages)]
        batch = snapshots.stale_vendors(candidates, args.stale_review_days,
                                        date.today().isoformat())
        for vid in batch[:STALE_REVIEW_PER_RUN]:
            changed_map[vid] = []
            forced_review.add(vid)
    ai_patches: dict[str, dict] = {}
    ai_aborted = False
    fact_requested = set(changed_map)
    daily_owner = None
    if not disk_only and os.environ.get("DAILY_FACT_REPORT_PATH"):
        daily_owner = daily_facts.read_owner(root, os.environ.get("REFRESH_BASE", ""),
                                             "agent" if args.review_export else "ci")
        if not daily_owner:
            raise ValueError("巡检起始记录与当前运行不匹配")
    fact_reviewed: set[str] = set()
    fact_held: set[str] = set()
    if changed_map:
        n_change = len(changed_map) - len(forced_review)
        bits = []
        if n_change:
            bits.append(f"{n_change} 家页面变化")
        if forced_review:
            bits.append(f"{len(forced_review)} 家例行复查（超 {args.stale_review_days} 天）")
        print(f"      待 AI 核查：{'；'.join(bits)}。")
        if args.review_export:
            intel_by_id = {v.vendor_id: v for v in intel_list}
            prompts: dict[str, str] = {}
            for vid in changed_map:
                intel = intel_by_id.get(vid)
                prompt = build_review_prompt(intel, snapshots.focus.get(vid)) if intel else ""
                if prompt:
                    prompts[vid] = prompt
            n = export_review_packets(root, prompts, snapshots, owner=daily_owner)
            fact_held.update(set(changed_map) - set(prompts))
            # 导出 ≠ 核查：全部排队厂商保留旧快照，核查入库后哈希才前进，
            # 否则队列会静默溜走。
            for vid in list(changed_map):
                snapshots.rollback_vendor(vid)
            if n:
                print(f"      [local-review] 已导出 {n} 个核查包到 "
                      f"{REVIEW_PACKET_DIR}/packets/*.prompt.md；"
                      "本地 AI 按包尾输出格式填 <vid>.json 后，"
                      "运行 --review-apply 重验来源后入库。")
            else:
                print("      [local-review] 无厂商有可用页面正文，导出为空。")
        elif not args.ai_review:
            print("      未启用 --ai-review：仅更新快照（AI 核查需在 CI 或本地带该参数运行）。")
            for intel in intel_list:
                snapshots.commit_vendor(intel.vendor_id)
        else:
            import ai_review
            try:
                backend = ai_review.resolve_backend()
                backend_err = ""
            except ai_review.AiReviewError as exc:
                backend, backend_err = "", str(exc)
            model = ai_review.configured_model(backend) if backend else ""
            not_ready = backend_err or (ai_review.backend_config_error(backend)
                                        if backend else "")
            if not_ready:
                print(f"      [warn] {not_ready}", file=sys.stderr)
                for vid in list(changed_map):
                    snapshots.rollback_vendor(vid)
            else:
                api_key = ai_review.backend_api_key(backend)
                print(f"      AI 核查后端：{backend}（模型 {model}）")
                intel_by_id = {v.vendor_id: v for v in intel_list}
                pending = list(changed_map.items())
                consecutive_errors = 0
                reviewed = []
                ai_max_consecutive_errors = 3
                for pos, (vid, changed_pages) in enumerate(pending):
                    intel = intel_by_id[vid]
                    prof = get_provider_profile(vid, intel.brand, intel.homepage)
                    payload = [
                        {"url": p.final_url or p.url, "stype": p.stype,
                         "title": p.title, "text": p.text, "offer_hold": p.offer_hold}
                        for p in intel.intel_pages
                        if p.ok and p.text.strip() and p.stype not in NEWS_TYPES
                    ]
                    if not payload:
                        fact_held.add(vid)
                        snapshots.rollback_vendor(vid)
                        continue

                    def _abort_ai(reason: str) -> None:
                        """停止本次剩余 AI 调用：当前 + 未处理厂商一律保留旧快照。"""
                        nonlocal ai_aborted
                        print(reason, file=sys.stderr)
                        snapshots.rollback_vendor(vid)
                        for rest_vid, _pages in pending[pos + 1:]:
                            snapshots.rollback_vendor(rest_vid)
                        ai_aborted = True

                    try:
                        patch = ai_review.review_vendor(
                            vid, intel.brand, prof, get_guide_meta(vid),
                            payload, api_key=api_key, model=model, backend=backend,
                            focus=snapshots.focus.get(vid))
                    except ai_review.AiReviewAbort as exc:
                        # 当日额度耗尽 / 持续限流 / 服务整体故障：不再调用任何厂商
                        tag = ("[ai-outage]" if isinstance(exc, ai_review.AiServiceOutage)
                               else "[ai-quota]")
                        _abort_ai(f"      {tag} {exc}")
                        break
                    except Exception as exc:  # 单厂商失败不阻断；退避后再试，保留旧快照
                        consecutive_errors += 1
                        print(f"      [ai-error] {vid}: {type(exc).__name__}: {exc}",
                              file=sys.stderr)
                        snapshots.rollback_vendor(
                            vid, bump=True, error=f"{type(exc).__name__}: {exc}")
                        if consecutive_errors >= ai_max_consecutive_errors:
                            _abort_ai(
                                "      [ai-abort] AI 连续失败已达 "
                                f"{ai_max_consecutive_errors} 次（Key 无效 / 网络或服务异常？），"
                                "停止本次 AI 核查，其余变化厂商保留旧快照下次重试。")
                            break
                        continue
                    consecutive_errors = 0
                    reviewed.append(vid)
                    fact_reviewed.add(vid)
                    if patch.get("changed"):
                        ai_patches[vid] = patch
                        print(f"      [ai-update] {intel.brand}：{patch['summary']}")
                    else:
                        print(f"      [ai-ok] {intel.brand}：页面变化不构成事实更新")
                if ai_aborted:
                    print("      AI 核查提前终止，未完成核查的厂商保留旧快照。")
                for vid in reviewed:
                    snapshots.commit_vendor(vid)
                    snapshots.mark_reviewed(vid)
        # 兜底提交本轮已 stage 的厂商；重复调用幂等（无变化厂商 commit 不产生内容差异）
        for intel in intel_list:
            snapshots.commit_vendor(intel.vendor_id)
    if not disk_only:
        if canonical_news and not args.no_news:
            if args.only and snapshots.news_pages is None and news_md_path.exists():
                snapshots.news_pages = _parse_news_md_page_states(
                    news_md_path.read_text(encoding="utf-8"))
            snapshots.update_news_pages(intel_list, full_run=not args.only)
        batch = Batch(root, "review-auto") if ai_patches else None
        prepared = {} if ai_patches else None
        if ai_patches:
            adopt_patches(root, ai_patches, intel_by_id, batch=batch, prepared=prepared)
        state_changed = snapshots.save({v.vendor_id for v in intel_list},
                                       full_run=not args.only, batch=batch)
        if batch is not None:
            batch.commit()
            reload_overrides()
        if state_changed:
            print(f"      快照状态已更新：{SNAPSHOT_STATE}")
        if daily_owner:
            report = {**daily_owner,
                      "requested": sorted(fact_requested), "reviewed": sorted(fact_reviewed),
                      "held": sorted(fact_held),
                      "unresolved": sorted(fact_requested - fact_reviewed - fact_held)}
            if args.review_export:
                manifest = read_packet_manifest(root)
                report["packets"] = {vid: daily_facts.fingerprint(manifest[vid]) for vid in report["unresolved"]}
            else:
                report["results"] = daily_facts.result_digests(root, snapshots, fact_reviewed, prepared)
            path = Path(os.environ["DAILY_FACT_REPORT_PATH"])
            path.parent.mkdir(parents=True, exist_ok=True)
            _atomic_write_text(path, json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    # 自建 RSS 的对外前缀：README 与博客总表都要引用订阅地址，必须在渲染之前解析
    # （CI 里由 GITHUB_REPOSITORY 推导 Pages 地址）。feeds_dir 已在 [2/4] 前算好。
    feeds_base = args.feeds_base.strip() or default_feeds_base()
    if disk_only:
        print("      [info] 磁盘重建模式：跳过 README 渲染与快照落盘（情报区需要实抓页面）。")
    else:
        print("      开始渲染 README ...")
        records = order_vendor_records(intel_list)
        guide_section = render_guide_block(records)
        section = render_intel_section(intel_list, elapsed, records, feeds_base)
        readme_path = (root / args.readme) if not Path(args.readme).is_absolute() else Path(args.readme)
        if args.only and readme_path.resolve() == (root / "README.md").resolve():
            print("      [info] 当前为 --only 局部调试运行：跳过全局 README.md 覆盖重写（防止清除其他厂商档案）。"
                  "提交前请运行完整巡检以全量生成文档。")
        else:
            readme_changed = update_readme(readme_path, section, guide_section)
            print(f"      {'已刷新' if readme_changed else '无内容变化，未改写'} {readme_path.name}")

    print(f"[4/4] 整理博客 / 动态订阅源 ...")
    opml_path = (root / args.news_opml) if not Path(args.news_opml).is_absolute() else Path(args.news_opml)
    title_polish = None
    if args.ai_titles and ai_aborted:
        print("      [ai-titles] 本轮 AI 核查已熔断，新增标题回落机翻。", file=sys.stderr)
    elif args.ai_titles and not args.review_apply:
        import ai_review
        try:
            polish_backend = ai_review.resolve_backend()
            polish_err = ai_review.backend_config_error(polish_backend)
        except ai_review.AiReviewError as exc:
            polish_backend, polish_err = "", str(exc)
        if polish_err:
            print(f"      [ai-titles] 已禁用：{polish_err}", file=sys.stderr)
        else:
            title_polish = make_llm_title_polisher()
            print(f"      [ai-titles] 新收录标题将经 {polish_backend} 润色一次（结果进归档即冻结）")
    news_dir = news_md_path.parent / "llm-news"
    preview_dir = news_md_path.parent.resolve()
    # 预览需要一套独立的输出目录；单独改总表文件名不能扩大局部巡检的写入范围。
    isolated_preview = args.only and (
        preview_dir != root.resolve()
        and not preview_dir.is_relative_to((root / "docs").resolve())
        and not preview_dir.is_relative_to((root / "llm-news").resolve())
        and news_md_path.resolve().parent == preview_dir
        and opml_path.resolve().parent == preview_dir
        and news_dir.resolve().parent == preview_dir
        and feeds_dir.resolve().parent == preview_dir
        and feeds_dir.resolve() != news_dir.resolve()
    )
    if args.no_news:
        print("      已跳过（--no-news）")
    elif args.only and not isolated_preview:
        news_dir = root / "llm-news"
        n_arch, n_arch_arts, n_arch_changed = write_news_archives(
            news_dir, intel_list, clean_removed=False, title_polish=title_polish)
        print("      [info] 当前为 --only 局部调试运行：跳过全局 llm-news-feeds.md、opml 与自建 RSS "
              "覆盖重写；"
              f"llm-news/ 已更新 {n_arch} 个对应厂商归档文件（共 {n_arch_arts} 篇文章，改写 {n_arch_changed} 个）。")
        if news_md_path.resolve() != (root / "llm-news-feeds.md").resolve():
            print("      [info] 局部预览请将 --news-md、--news-opml 和 --feeds-dir 指向同一独立目录下的输出。")
    else:
        # write_news_archives 会把「新抓取 + 历史归档」的合并结果写回 intel.all_news_articles
        # 与 intel.news_articles，而总表的「共 N 篇」和「最新 5 篇」都取自这两个字段 ——
        # 因此它必须排在 render_outputs 之前：否则总表用的是合并前计数，会比归档文件少
        # （归档保留了页面已不再链接的历史文章，总表计数取自合并后字段，故必须后置）。
        # --render-only 到此为止不写源：归档是源层，重排视图不需要（也不允许）改它。
        # 少了这道护栏，「重排产物」就会顺带折叠影子行（实测 deepseek 46→42），
        # 每次本地渲染都得人工判断那几行 diff 是折叠还是丢数据。
        if not (args.render_only or args.review_apply):
            n_arch, n_arch_arts, n_arch_changed = write_news_archives(
                news_dir, intel_list, clean_removed=not args.only, title_polish=title_polish)
            print(f"      llm-news/ 归档 {n_arch} 个厂商文件、共 {n_arch_arts} 篇文章"
                  f"（本次实际改写 {n_arch_changed} 个文件）")
        render_outputs(root, intel_list, feeds_base=feeds_base,
                       all_vendors=all_vendors, reviews=snapshots.reviews,
                       news_md_path=news_md_path, opml_path=opml_path,
                       feeds_dir=feeds_dir,
                       picks_svg_path=preview_dir / TOP_PICKS_SVG if isolated_preview else None,
                       rss_limit=args.rss_limit,
                       rss_vendor_limit=args.rss_vendor_limit,
                       feeds_dir_label=args.feeds_dir,
                       clean_removed=not args.only,
                       legacy_original_titles=legacy_original_titles)

    total = sum(len(v.intel_pages) for v in intel_list)
    ok = sum(1 for v in intel_list for p in v.intel_pages if p.ok)
    fail = total - ok
    news_total = sum(len(v.news_pages) for v in intel_list)
    print("-" * 60)
    print(f"完成：厂商 {len(intel_list)} 个；情报页 {total}（成功 {ok} / 失败 {fail}）；"
          f"动态页 {news_total}。")
    if fail:
        print("失败页面已在 README 中标注「解析失败」，可重跑或人工核查。")
    # 灾难性失败护栏：只对「完整巡检的实抓」生效。离线重建没有实抓情报页
    # （total 为 0 或磁盘重建），--only 是小样本调试轮，三者都不该被比例阈值拦截。
    # 触发时以非零码退出：CI 抓取步骤随即失败，后面的 Verify / Commit 都不执行，
    # 宁可不提交当天产物，也不拿大面积「解析失败」的 README 覆盖上一轮健康产物。
    if (not disk_only and not args.only
            and intel_failure_abort(total, ok)):
        print(f"::error::情报页 {fail}/{total} 抓取失败（≥{INTEL_FAIL_ABORT_RATIO:.0%}），"
              "疑似系统性故障（runner 出口被墙 / 源站整体改版），本次以失败退出、"
              "不提交产物，请人工核查后重跑。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
