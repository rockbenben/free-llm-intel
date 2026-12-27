"""全文语料库（article bodies + bilingual storage）的独立模块。

与 `crawler_llm_intel` 解耦：本模块**不 import** 主爬取器（避免循环），
所有外部依赖（HTTP 抓取 `fetch(url) -> (html, ok, status, final_url)`、
LLM 翻译 `call_llm(prompt) -> str`）由调用方注入。CI 只走「增量、requests-only」，
本地回充可用 `--allow-browser` 兜底 SPA/反爬。

语料身份和维护流程见 CONTRIBUTING.md「正文与翻译」。
"""
from __future__ import annotations

import ast
import io
import tokenize
import hashlib
import json
import re
import sys
import time
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Iterable, Sequence, Tuple
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

from atomic_io import atomic_write_bytes, atomic_write_text
from state_transaction import Batch

# ---------------------------------------------------------------------------
# URL 规范化与稳定 slug
# ---------------------------------------------------------------------------

# 只剥明确的营销/追踪参数；`ref` / `source` 常是合法链接来源，保留。
_TRACKING_PREFIXES = ("utm_", "mc_cid", "mc_eid")
_TRACKING_EXACT = {"fbclid", "gclid", "igshid"}


def _is_tracking(name: str) -> bool:
    n = name.lower()
    return n in _TRACKING_EXACT or any(n.startswith(p) for p in _TRACKING_PREFIXES)


def anchor_fragment(url: str) -> str:
    """URL 的 fragment（percent-decoded，空则空串）。

    单页变更日志的每条条目都是「同页不同 #锚点」（MiniMax 发布说明、Kimi 发布记录、
    poolside / inference.net 的博客卡片）。这类页面**抓回来的 HTML 永远是整页**，
    条目之间的区别只存在于 fragment 里 —— 所以 fragment 是条目身份的一部分。
    """
    return unquote(urlsplit(url.strip()).fragment).strip()


#: 有些站点把界面语言放在**路径首段**（openai 的中文新闻页 canonical 是
#: `openai.com/zh-Hans-CN/news/`，可它列出的条目链接却混着 `/index/x` 与
#: `/zh-Hans-CN/index/x` 两种写法）。不剥掉就会同一篇文章两个身份、两份语料。
#: 只对**明确按此模式做 locale 路由**的域名生效：deepseek 的 `api-docs.deepseek.com/zh-cn/…`
#: 里那段路径是它真正的中文版页面（没有等价的不带 locale 路径），剥掉会把它的
#: 身份与源声明一起弄错 —— 所以按域名白名单，不搞全局正则。
PATH_LOCALE_HOSTS = frozenset({"openai.com"})
_PATH_LOCALE_RE = re.compile(
    r"^(zh-Hans-CN|zh-Hant-CN|zh-CN|zh-TW|en-US|en-GB|ja-JP|ko-KR|fr-FR|de-DE|es-ES|pt-BR|ru-RU|it-IT)(?=/|$)",
    re.I)


def _strip_path_locale(host: str, path: str) -> str:
    """按域名白名单剥掉路径首段的 BCP-47 locale（openai 这类同页混链的站点）。"""
    if host.split("://")[-1].split("/")[0].lower().replace("www.", "") not in PATH_LOCALE_HOSTS:
        return path
    seg = path.lstrip("/").split("/", 1)
    if not _PATH_LOCALE_RE.match(seg[0] or ""):
        return path
    rest = seg[1] if len(seg) > 1 else ""
    return "/" + rest


def normalize_url(url: str) -> str:
    """去 fragment、去已知跟踪参数、host 小写、剥路径尾斜杠（除根路径）。

    确定性：同一 URL 多次运行得同一形态，即便 fragment / utm 变。
    白名单域名还会剥掉路径里的 locale 段（见 `PATH_LOCALE_HOSTS`）。
    """
    parts = urlsplit(url.strip())
    host = parts.netloc.lower()
    path = _strip_path_locale(host, parts.path)
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/") or "/"
    pairs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not _is_tracking(k)]
    query = urlencode(pairs)
    return urlunsplit((parts.scheme.lower(), host, path or "/", query, ""))


def _identity_url(url: str) -> str:
    """条目的**身份** URL = `normalize_url` 的结果 + 原 fragment（小写）。

    与 `normalize_url` 的差别只体现在带 fragment 的 URL 上：无 fragment 的条目两者
    完全一致，slug 与既有语料文件一一对应，不会有任何迁移。
    """
    base = normalize_url(url)
    frag = anchor_fragment(url).lower()
    return base + "#" + frag if frag else base


def url_hash(url: str) -> str:
    """身份 URL 的 sha256 前 12 hex；用作文件名 slug（天然按 URL 去重）。

    **认 fragment**：否则单页变更日志上的 N 条条目会塌成同一个 slug、共用一份
    「整页」正文 —— 实测 MiniMax 发布说明 21 条条目 → 1 个文件，点开任一条看到的都是
    整页目录。
    """
    return hashlib.sha256(_identity_url(url).encode("utf-8")).hexdigest()[:12]


def bodies_key(vendor_id: str, url: str) -> str:
    """`bodies.json` 的键：厂商 + 身份 URL，tab 分隔。

    同样认 fragment —— 否则同页 N 条锚点条目共用一行 ledger，第二条会被判成
    「已有正文」直接跳过，正文也就永远只有整页那一份。
    """
    return f"{vendor_id}\t{_identity_url(url)}"


# ---------------------------------------------------------------------------
# frontmatter：扁平 key: value + 原子落盘（不引 PyYAML）
# ---------------------------------------------------------------------------

_pending_bodies = ContextVar("pending_bodies", default=None)


@contextmanager
def body_batches(root: Path):
    """CLI 按原来的台账保存频率提交正文。异常时放弃尚未准备好的内存批次。"""
    batch = Batch(root, "bodies")
    token = _pending_bodies.set(batch)
    try:
        yield
        if batch.files:
            raise RuntimeError("正文变更未提交台账")
    finally:
        _pending_bodies.reset(token)


def _remove_english(path: Path):
    batch = _pending_bodies.get()
    if batch is None:
        path.unlink()
    else:
        batch.remove(path)


def write_body_doc(path: Path, fm: dict, body: str) -> None:
    """原子写「--- frontmatter --- 正文」。值原样存（允许含冒号），键顺序即传入顺序。

    正文里的换行由 `read_body_doc` 的 `strip("\\n")` 在读回时归一，所以 frontmatter
    的 `body_sha` 要用 `body_sha_of()` 算（它按同一条规则归一）——写入点别自己
    `sha256(body)`，那是 2026-10-16 之前每轮 CI 都红的那一处。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["---"]
    for k, v in fm.items():
        lines.append(f"{k}: {v}" if v != "" else f"{k}:")
    lines += ["---", "", (body or "").rstrip("\n"), ""]
    text = "\n".join(lines)
    batch = _pending_bodies.get()
    if batch is None:
        atomic_write_text(path, text)
    else:
        batch.put(path, text)


def read_body_doc(path: Path) -> Tuple[dict, str]:
    """读回 (frontmatter dict, 正文)。缺 frontmatter 抛 ValueError。"""
    return parse_body_doc(path.read_text(encoding="utf-8"), path)


def parse_body_doc(text: str, path: Path) -> Tuple[dict, str]:
    if not text.startswith("---\n"):
        raise ValueError(f"{path}: 缺 frontmatter")
    _open, fm_block, rest = text.split("---\n", 2)
    fm: dict = {}
    for ln in fm_block.splitlines():
        if ":" in ln:
            k, v = ln.split(":", 1)
            fm[k.strip()] = v.strip()
    return fm, rest.strip("\n")


# ---------------------------------------------------------------------------
# 页面家具清洗：站点自己的导航/页脚/推荐区组件不该进正文
# ---------------------------------------------------------------------------
# 为什么要有这一步：readability 抽出来的正文里常混着站点的栏目标签、CTA、分类标签、
# 播放器控件和文末的「继续阅读/相关文章」推荐卡。逐条靠词表打地鼠不够，也不该由
# 仓库外的脚本各写一套判据——判据在此为唯一正本，中英文落盘都走它。
#
# 规则采用**整行精确匹配**或**结构块**判据，绝不猜形状，且绝不碰 ``` 代码块内部：
#   R1 第一条标题之前的导航词 / 头图裸媒体链接行
#   R2 任意位置的家具标签行（分类、标签：、分享本文、下载全部图片、联系销售、
#      试用 ChatGPT、阅读更多、返回博客、播放器倍速、加载占位…）
#   R3 Meta 新闻页里由模板标签包围的分类与标签值
#   R5 「点赞/收藏/关注」之后紧跟的纯数字计数行
_FURN_ANYWHERE = {
    "分类", "标签：", "标签:", "Categories", "Tags:",
    "分享本文", "分享此文章", "Share this article", "Share this post",
    "下载全部图片", "DOWNLOAD ALL IMAGES", "Download all images",
    "相关新闻", "## 相关新闻", "## Related News", "Related News",
    "阅读更多", "Read more", "READ MORE", "阅读全文", "继续探索", "探索更多",
    "联系销售", "Contact sales", "CONTACT SALES", "联系专家", "与专家交流",
    "联系销售团队", "试用 ChatGPT", "Try ChatGPT",
    "返回博客", "返回新闻编辑室", "返回文章", "返回首页",
    "Back to Blog", "Back to Newsroom", "Back to Articles", "Back to Home",
    "浏览全部论文", "Browse all papers", "查看全部", "View all", "View All",
    "已复制", "Copied", "复制链接到剪贴板", "Copy url to clipboard",
    "暂无相关文章", "暂无相关内容", "No related articles",
    "正在加载…", "正在加载...", "加载中…", "Loading…", "Loading...",
    "（在新窗口中打开）", "（在新标签页打开）", "（在新窗口打开）",
    "点赞", "关注", "收藏", "复制链接",
    "0.25×", "0.5×", "1.25×", "1.5×", "2×", ":",
    # 实测语料里「整行等于它、且从不出现在句子里」的站件（次数/文件数见注释）
    "Upvote",            # Hugging Face 投票按钮（1755 次 / 879 文件）
    "Published",         # 日期标签（878 / 878）
    "Read paper", "阅读论文", "View all topics", "查看所有主题", "查看全部主题",  # CTA/分类导航
    "Home",              # 页脚导航（88 / 86）
    "00:00", "0:00",     # 播放器时长占位
    "了解更多", "加入社区", "开始构建", "立即体验", "订阅更新",
    "阅读技术报告", "阅读报告", "查看报告", "查看完整报告",
    "Learn more", "Get started", "Read the report", "Subscribe",
}

# 独立的回链只在正文边界匹配。目录、筛选与锚点链接保留。
_FURN_BACK_LINK_RE = re.compile(
    r"\[\s*(?:返回文章(?:列表)?|返回博客|返回新闻(?:中心|动态)?|返回首页|"
    r"Back to Articles|Back to the blog|Back to Blog|Back to Newsroom|Back to News|Back to Home)\s*\]\((https?://[^)\s]+)\)",
    re.I,
)
_LIST_PAGE_PATHS = {"", "/blog", "/news", "/articles", "/newsroom", "/blog/index.html"}
_OPENAI_AUTHOR_HEADINGS = {"## Author", "## Authors", "## 作者"}
_SAME_OR_HIGHER_THAN_H2_RE = re.compile(r"^#{1,2}\s")

# Hugging Face 的评论表单与投票组件。只删能确认是控件的行，讨论和后续区块照常保留。
_HF_COMMENT_LOGIN_RE = re.compile(
    r"·?\s*\[(?:Sign up|注册)\]\(https://huggingface\.co/join\?next=([^)]*)\)"
    r"\s*(?:or|或)\s*\[(?:log in|登录)\]\(https://huggingface\.co/login\?next=([^)]*)\)"
    r"\s*(?:to comment|(?:以|来|后(?:即可|可)?|即可)?\s*(?:发表)?评论)[。.]?", re.I)
_HF_UPLOAD_IMAGE_RE = re.compile(
    r"(?:Tap or paste here to upload images|Click or paste here to upload images|"
    r"(?:点击|点按)或(?:在此)?粘贴(?:此处)?(?:以)?(?:即可)?上传(?:图片|图像))[。.]?", re.I)
# Additional translated labels only recognised next to the verified same-page
# comment login and inside Community. This is not a global prose matcher.
_HF_LOCAL_UPLOAD_IMAGE_RE = re.compile(
    r"(?:点击|点按|轻点|点此|在此轻点)(?:此处)?或(?:在此)?粘贴(?:到(?:这里|此处)|此处)?"
    r"(?:以|即可)?上传(?:图片|图像)[。.]?")
_HF_UPLOAD_MEDIA_RE = re.compile(
    r"(?:Upload images, audio, and videos by dragging in the text input, pasting, or clicking here"
    r"|(?:将|把)(?:文件|图像、音频和视频)拖(?:入|进)文本输入框[、,，]粘贴[、,，]\s*或\s*点击此处"
    r"\s*[，,]?\s*(?:即可|以)?上传(?:图像、音频和视频)?)\s*[。.]?", re.I)
_HF_AVATAR_ITEM_RE = re.compile(
    r"- \[!\[\]\(https://(?:cdn-avatars\.huggingface\.co/v1/production/uploads|"
    r"huggingface\.co/avatars)/[^)\s]+\)\]\(https://huggingface\.co/[\w.-]+\)")
_HF_UPDATE_LABELS = {"在 GitHub 上更新", "在 GitHub 上更新此内容", "Update on GitHub"}
_HF_VOTE_LABELS = {"Upvote", "点赞", "投票"}
_HF_ROLE_BADGES = {"guest", "huggingface"}
_HF_INTRO_WORDS = {
    "Introduction", "Overview", "Abstract", "Summary", "Background",
    "Motivation", "Conclusion", "Prerequisites", "Setup", "Installation",
    "Usage", "Demo", "Results", "Acknowledgements", "References", "Note",
}
_HF_HANDLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,49}$")
_HF_AUTHOR_AVATAR_RE = re.compile(
    r"^\[!\[([^\]]*?)(?:'s avatar| ?的头像)\]"
    r"\(https://(?:cdn-avatars\.huggingface\.co/v1/production/uploads|huggingface\.co/avatars)/[^)\s]+\)\]"
    r"\(https://huggingface\.co/([^)\s/]+)\)"
    r"(?:\s+\[[^\]]+\]\(https://huggingface\.co/\2\))?$"
)
_HF_PAPER_BY_ORG_RE = re.compile(
    r"^·\s*\[!\[[^\]]+\]\(https://(?:cdn-avatars\.huggingface\.co/v1/production/uploads|"
    r"huggingface\.co/avatars)/[^)\s]+\)[^\]]*\]\(https://huggingface\.co/[^)\s/]+\)$"
)
#: 只由「项目符号 / 间隔号 / 斜杠 / 不可见字符」组成的整行：零信息量
#: （实测 `•` 478、`·` 428、`\u200b` 214、`⋅` 110、`/` 471 处）。
#: **故意不含 `|` `-` `_` `\`**：`| --- | --- |` 是我们自己生成的表格分隔行，
#: 把它们收进来等于拆表格（写第一版时就踩到了，靠表格守卫测试拦下）。
_FURN_SEPARATOR_RE = re.compile(r"^[\s•·⋅/⁠​‌‍﻿ ]+$")
#: 标签/年份筛选链接：`- [Community](https://openai.com/news/?tags=community)`
_TAG_LINK_RE = re.compile(r"^- \[[^\]]*\]\((?:[^)]*[?&](?:tags?|label)=)[^)]*\)$")
_FURN_NAV_BEFORE_HEAD = {
    "产品", "研究", "博客", "公告", "首页", "发布", "刊发", "新闻中心", "返回新闻",
    "返回文章列表", "所有博客文章", "全部博客文章",
    "News", "Newsroom", "Products", "Research", "Blog", "Announcements", "Featured",
    "All blog posts", "Back to news", "Back to News", "Blog Detail",
}
_META_CATEGORY_LABELS = {"分类", "Categories"}
_META_TAG_LABELS = {"标签：", "标签:", "Tags:"}
_META_TAG_END_LABELS = {"下载全部图片", "DOWNLOAD ALL IMAGES", "Download all images",
                        "分享本文", "分享此文章", "Share this article"}
_FURN_COUNT_LABELS = {"点赞", "关注", "收藏"}
_MARKDOWN_FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
_HEAD_RE = re.compile(r"^\s*#{1,6}\s")
# 文章标题（H1）：面包屑判定要用「第一个 H1」，不是「第一个标题」——面包屑自己就是个
# 二级标题，拿 _HEAD_RE 当边界就永远删不到它（实测 AWS 博客 144 篇）。
_H1_RE = re.compile(r"^#\s+\S")
# 整行只有一个链接的标题行，且显示文字是**分类名**（闭集）：形如
# "## [Artificial Intelligence](https://…/blogs/machine-learning/)"。站在 H1 之前就是
# 站点的分类面包屑（导航）。显示文字必须整行等于闭集里的词 —— 放宽成「任意链接标题」
# 会误删 groq changelog 那种**条目标题本身**也是链接的正文（实测 105 行）。
_HEAD_LINK_LABELS = {"Artificial Intelligence", "Machine Learning", "Generative AI",
                     "Amazon Web Services", "Analytics"}
_HEAD_LINK_ONLY_RE = re.compile(r"^#{2,6}\s+\[([^\]]*)\]\([^)\s]+\)\s*$")
_MONTHS = (r"(?:January|February|March|April|May|June|July|August|September|October"
           r"|November|December|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)")
_HF_HEADER_DATE_RE = re.compile(
    r"^(?:Published(?:\s+on)?\s+|(?:发布于|发表于|发布)\s*)?"
    r"(?:" + _MONTHS + r"\s+\d{1,2}(?:,\s*\d{4})?|\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日|\d{1,2}\s*月\s*\d{1,2}\s*日)$",
    re.I,
)
_BARE_MEDIA_RE = re.compile(
    r"^https?://\S+\.(mp4|mp3|webm|mov|m4v|ogg|gif|png|jpe?g|webp)(\?\S*)?$")
# about.fb.com 把六档倍速或两枚相同的日期胶囊拼成一行（或连排成两行）。
_META_PLAYER_SPEEDS = ("0.25×", "0.5×", "1×", "1.25×", "1.5×", "2×")
_META_SINGLE_DATE_PAT = (
    r"(?:" + _MONTHS + r"|[一二三四五六七八九十]{1,3}月)\s+\d{1,2},\s+\d{4}"
    r"|\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日"
)
_META_SINGLE_DATE_RE = re.compile(_META_SINGLE_DATE_PAT)
_META_DUPLICATE_DATE_RE = re.compile(
    r"(?P<date>" + _META_SINGLE_DATE_PAT + r")\s*(?P=date)")
# together.ai 侧栏跑马灯混入「目录」列表项
_TOGETHER_MARQUEE_TOC_RE = re.compile(
    r"^-\s*(?:Table of contents|目录)\[(.+?)\]\((https?://[^)\s]+)\)$")
# claude.com 断链分享条与隐藏的 Webflow 表单状态
_CLAUDE_SHARE_LINK_RE = re.compile(
    r"^-\s*(?:Share|分享[:：]?)\[(?:Copy link|复制链接)\]\((https://claude\.com/[^)\s]+#)\)"
    r"https://claude\.com/\S+$")
_CLAUDE_SUBSCRIBED = {"Thank you! You’re subscribed.", "Thank you! You're subscribed."}
_CLAUDE_FORM_ERROR = "Sorry, there was a problem with your submission, please try again later."
_CLAUDE_NEWSLETTER_HEADS = {
    "Get the developer newsletter", "## Get the developer newsletter",
    "### Get the developer newsletter",
}
_CLAUDE_NEWSLETTER_DESC = "Product updates, how-tos, community spotlights, and more. Delivered monthly to your inbox."
# modular.com 隐藏的 Webflow 表单状态与 CTA
_MODULAR_FORM_CTAS = {"Get started - FREE", "View Editions"}
_MODULAR_FORM_ERRORS = {
    "Oops! Something went wrong while submitting the form.",
    "哎呀！提交表单时出了点问题。",
    "糟糕！提交表单时出了点问题。",
}
_MODULAR_FORM_THANKS_RE = re.compile(
    r"^(?:Thanks for signing up to our newsletter! 🚀|"
    r"感谢订阅我们的\s*(?:newsletter|通讯|新闻邮件)[！!]🚀)$")
_MODULAR_FORM_SIGN_OFF = {"Thank you,", "谢谢，", "谢谢你，"}
_MODULAR_FORM_TEAM = {"Modular Sales Team", "Modular 销售团队"}
_MODULAR_NEWSLETTER_HEADS = {
    "## Sign up for our newsletter", "## 订阅我们的 newsletter",
    "## 订阅我们的通讯", "## 订阅我们的新闻邮件",
}
_MODULAR_NEWSLETTER_DESCS = {
    "Get all our latest news, announcements and updates delivered directly to your inbox. Unsubscribe at anytime.",
    "获取我们最新的新闻、公告和动态，直接送达你的收件箱。可随时退订。",
    "把我们最新的新闻、公告和更新直接送达你的收件箱。随时可以退订。",
    "获取我们最新的新闻、公告和更新，直接送达你的邮箱。随时可退订。",
}
# github.com commit 页面 UI 框（如 groq/groq-changelog）
_GITHUB_COMMIT_CHROME_EXACT = {
    "Public", "## File tree", "Expand file tree", "Collapse file tree",
    "Open diff view settings", "Filter options", "Collapse file",
    "Copy file name to clipboard", "- Display the source diff", "- Display the rich diff",
    "| Original file line number | Diff line number | Diff line change |",
}
_GITHUB_COMMIT_CHROME_RE = re.compile(
    r"^(?:- \[\s*(?:Notifications|Fork\s+\d+|Star\s+\d+)\s*\]\(https://github\.com/login\?return_to=[^)]+\).*"
    r"|- \[[^\]]+\]\(https://github\.com/[^/]+/[^/]+/commit/[^)#]+#diff-[0-9a-f]+\)"
    r"|Expand all lines: .+|Lines changed: \d+ additions? & \d+ deletions?)$"
)
# OpenAI 装饰画的三个同文本 span 被拼成一行。
_OPENAI_DECORATIVE_WORDMARK = "ChatGPT for Academic Researchers" * 3
_VALUE_MAX = 24
# 行内无障碍提示：站方把它塞进**每个外链的显示文本**里，readability 连链接文字一起收了。
# 它不是"没加载完"，是抽取噪声；独立成行的那档走 R2，句中这一大坨（实测 4290 处）走这里。
# 只吃显示文本里的这一小截，URL 一个字符都不动。
_INLINE_HINT_RES = (
    re.compile(r"[⁠​ ]*[（(]\s*(?:在新窗口中打开|在新窗口打开|在新标签页中打开|在新标签页打开|打开新窗口)\s*[)）]"),
    re.compile(r"[⁠​ ]*\(\s*opens? in a new (?:window|tab)\s*\)", re.I),
)
# 锚点图标链接：文档站的标题会挂一个「显示文字全是不可见字符」的自链接（`## [​](…#节)标题`），
# readability 把它连同真标题一起收了进来。本语料逐行扫出 323 处：删 256 处（判据见
# `_droppable_icon_targets`），留 43 处「唯一指向别处」不敢删、24 处在代码块内豁免。
# 空 alt 的**图片**（`![](x.png)`，实测 5359 处）不是家具，一律不动。
# EN 页签同样会渲染出来，所以中英两侧都洗。
_INVISIBLE_CHARS = ''.join(chr(c) for c in (0x20, 0x09, 0xa0, 0x180e, 0x200b, 0x200c,
                                           0x200d, 0x2060, 0xfeff))
_EMPTY_TEXT_LINK_RE = re.compile(
    r"\[(?:[" + re.escape(_INVISIBLE_CHARS) + r"]*)\]\(([^)]*)\)")
_HASH_ICON_LINK_RE = re.compile(
    r"\[[" + re.escape(_INVISIBLE_CHARS) + r"]*#[" + re.escape(_INVISIBLE_CHARS) + r"]*\]\(([^)]*)\)")
_VALUE_WALK_MAX = 8


def _closes_fence(marker, fence: str) -> bool:
    return bool(marker and marker[1].startswith(fence) and not marker[2].strip())


def _opening_fence(line: str):
    marker = _MARKDOWN_FENCE_RE.match(line)
    return marker if marker and (marker[1][0] == "~" or "`" not in marker[2]) else None


def _fence_ranges(lines: Sequence[str]) -> Iterable[range]:
    """返回每个围栏的行范围（含标记行及未闭合的末块）。"""
    fence, start = "", 0
    for i, line in enumerate(lines):
        if fence:
            if _closes_fence(_MARKDOWN_FENCE_RE.match(line), fence):
                yield range(start, i + 1)
                fence = ""
        elif marker := _opening_fence(line):
            fence = marker[1]
            start = i
    if fence:
        yield range(start, len(lines))


def _fence_mask(lines: Sequence[str]) -> tuple[set[int], int | None]:
    """(栅栏内行号集合（含栅栏行本身）, 第一条标题的行号)。"""
    fenced = {i for block in _fence_ranges(lines) for i in block}
    first_head = next((i for i, line in enumerate(lines)
                       if i not in fenced and _HEAD_RE.match(line)), None)
    return fenced, first_head


def _is_tag_value(s):
    """标签值：短、没有句子标点、不是列表/标题/链接/代码。"""
    if not s or len(s) > _VALUE_MAX:
        return False
    if any(ch in s for ch in "。！？；，、…"):
        return False
    if re.search(r"[.!?;,]\s", s):
        return False
    if s[0] in "-#!>|*[`" or s.startswith("http"):
        return False
    return True


def _brand_of(url: str) -> str:
    """页面 host 的品牌词：`www.anthropic.com` → `anthropic`，`huggingface.co` → `huggingface`。"""
    host = (urlsplit(url).netloc or "").lower().split(":")[0]
    host = re.sub(r"^www\.", "", host)
    return host.split(".")[0] if host else ""


def _is_list_backlink(line: str, host: str) -> bool:
    match = _FURN_BACK_LINK_RE.fullmatch(line)
    if not match or not host:
        return False
    try:
        target = urlsplit(match[1])
        return ((target.hostname or "").removeprefix("www.") == host
                and not target.query and not target.fragment
                and target.path.rstrip("/") in _LIST_PAGE_PATHS)
    except ValueError:
        return False


def _hf_login_matches(line: str, page_path: str) -> bool:
    auth = _HF_COMMENT_LOGIN_RE.fullmatch(line)
    return bool(auth and unquote(auth[1]) == unquote(auth[2]) == unquote(page_path))


def _hf_is_author_name(line: str) -> bool:
    """Hugging Face BlogAuthorsByline 中的纯文本作者名（排除正文句子与 Markdown 块）。"""
    if not line or len(line) > 60 or line[0] in "#![]*-*>|`":
        return False
    if line.isdigit():
        return False
    if re.search(r"[!?。！？；：:]", line):
        return False
    if re.search(r"\b[A-Za-z]{2,}\.$", line):
        return False
    if line.count(", ") > 1:
        return False
    return True


def _hf_author_drops(text: Sequence[str], visible: Sequence[int], drop: dict[int, str],
                     start: int, *, allow_plain: bool) -> dict[int, str]:
    """识别紧跟在 Hugging Face 页头后的 BlogAuthorsByline 作者卡片堆栈（R19）。"""
    out: dict[int, str] = {}
    j = start
    if j < len(text) and _HF_AUTHOR_AVATAR_RE.fullmatch(text[j]):
        while j < len(text):
            m = _HF_AUTHOR_AVATAR_RE.fullmatch(text[j])
            if not m:
                break
            alt_name, slug = m.group(1), m.group(2)
            has_org_link = f"](https://huggingface.co/{slug}) [" in text[j]
            out[visible[j]] = "R19"
            j += 1
            if has_org_link:
                continue
            if j < len(text) and not _HF_AUTHOR_AVATAR_RE.fullmatch(text[j]):
                if text[j] == alt_name or (
                        j + 1 < len(text) and text[j + 1].lower() == slug.lower()
                        and _hf_is_author_name(text[j])):
                    out[visible[j]] = "R19"
                    j += 1
            if j < len(text) and text[j].lower() == slug.lower():
                out[visible[j]] = "R19"
                j += 1
            if j < len(text) and not _HF_AUTHOR_AVATAR_RE.fullmatch(text[j]):
                if text[j] in _HF_ROLE_BADGES or (
                        _HF_HANDLE_RE.fullmatch(text[j]) and not text[j].isdigit()
                        and j + 1 < len(text) and _HF_AUTHOR_AVATAR_RE.fullmatch(text[j + 1])):
                    out[visible[j]] = "R19"
                    j += 1
        return out
    if not allow_plain:
        return out
    while j + 1 < len(text):
        name, handle = text[j], text[j + 1]
        if (not _hf_is_author_name(name)
                or not _HF_HANDLE_RE.fullmatch(handle) or handle.isdigit()
                or (handle in _HF_INTRO_WORDS and name == handle)):
            break
        out[visible[j]] = "R19"
        out[visible[j + 1]] = "R19"
        j += 2
        if j < len(text):
            cand = text[j]
            cand_is_next = (
                _hf_is_author_name(cand)
                and j + 1 < len(text)
                and _HF_HANDLE_RE.fullmatch(text[j + 1])
                and not text[j + 1].isdigit()
            )
            if (not cand_is_next
                    and (cand in _HF_ROLE_BADGES
                         or (_HF_HANDLE_RE.fullmatch(cand) and len(cand) <= 45
                             and not cand.isdigit() and cand not in _HF_INTRO_WORDS))):
                out[visible[j]] = "R19"
                j += 1
    return out


_HF_RELATED_LABELS = {
    "More Articles from our Blog", "博客里的更多文章", "来自我们博客的更多文章",
    "我们博客的更多文章", "博客更多文章", "博客中的更多文章", "更多博客文章",
    "本博客的更多文章", "博客上的更多文章", "我们博客中的更多文章",
    "来自我们博客的其他文章", "我们博客的其他文章", "更多来自我们博客的文章",
}
# Local archive translations of the same author-card header. The complete
# card grammar (at least two titles, avatars and dates) remains mandatory.
_HF_AUTHOR_RELATED_LABELS = {
    "More from this author", "该作者的更多文章", "更多来自该作者",
    "这位作者的其他文章", "来自该作者的更多文章", "该作者的更多内容",
    "该作者的其他文章", "更多来自该作者的内容", "更多来自该作者的文章",
    "更多该作者文章", "作者的其他文章", "更多该作者的文章",
    "来自该作者的更多内容", "来自这位作者的更多内容", "作者的更多文章",
    "来自同一作者", "更多该作者的内容",
}
_HF_COMMUNITY_LABELS = {"### Community", "### 社区", "### 社区讨论"}
# "Hot" is a separate BlogThumbnail badge. Some historical translations
# collapsed the template's simple tag chips into a single enumeration.
_HF_TAG_WORD = r"(?:[a-z0-9]+(?:[-_.][a-z0-9]+)*|研究|指南|音频|语音|排行榜|评测|基准|安全|热门)"
_HF_RELATED_TAG = re.compile(rf"{_HF_TAG_WORD}(?:、{_HF_TAG_WORD}){{0,5}}", re.I)
_HF_RELATED_DATE = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r" (?:[1-9]|[12][0-9]|3[01]), 20[0-9]{2}"
    r"|20[0-9]{2}\s*年\s*(?:[1-9]|1[0-2])\s*月\s*(?:[1-9]|[12][0-9]|3[01])\s*日")
_HF_RELATED_AVATAR = re.compile(
    r"- !\[\]\(https://(?:cdn-avatars\.huggingface\.co/|huggingface\.co/avatars/)[^)\s]+\)")
_HF_RELATED_ENTITY = re.compile(
    r"## (?:(?:Models|Datasets|Spaces|Papers|Collections) mentioned in this article"
    r"|本文(?:提到|提及)的\s*(?:模型|数据集|Spaces?|论文|合集|集合|Collections?))\s+[1-9][0-9]*")


def _hf_related_card_drops(text: Sequence[str], visible: list[int]) -> dict[int, str]:
    """Recognise a complete BlogThumbnail footer, never an isolated label.

    Each card looks like tags, an H2 headline, author avatar(s), optional
    overflow count, reaction count, and date. If any tail content cannot
    be classified, leave the whole block unchanged.
    """
    labels = [j for j, line in enumerate(text)
              if line in _HF_RELATED_LABELS or line in _HF_AUTHOR_RELATED_LABELS]
    if len(labels) != 1:
        return {}
    start = labels[0]
    author_cards = text[start] in _HF_AUTHOR_RELATED_LABELS
    end = next((i for i in range(start + 1, len(text))
                if text[i] in _HF_COMMUNITY_LABELS), len(text))
    i, cards = start + 1, 0
    while i < end:
        tag = i
        while i < end and _HF_RELATED_TAG.fullmatch(text[i]) and i - tag < 12:
            i += 1
        if (i == tag and not author_cards) or i >= end or not re.fullmatch(r"## [^#].*", text[i]):
            return {}
        i += 1
        first = i
        while i < end and _HF_RELATED_AVATAR.fullmatch(text[i]):
            i += 1
        if i == first:
            return {}
        if i < end and re.fullmatch(r"- \+[1-9][0-9]*", text[i]):
            i += 1
        # Author cards may have no tags, and a card with no reactions may
        # omit the reaction count. A date and avatar are still mandatory.
        if i < end and re.fullmatch(r"[0-9]{1,6}", text[i]):
            i += 1
        if i >= end or not _HF_RELATED_DATE.fullmatch(text[i]):
            return {}
        i += 1
        cards += 1
    if cards < 2:
        return {}
    while start > 0 and _HF_RELATED_ENTITY.fullmatch(text[start - 1]):
        start -= 1
    return {visible[j]: "R25" for j in range(start, end)}


def _hf_widget_drops(lines: Sequence[str], visible: list[int], fenced: set[int],
                     page_path: str) -> dict[int, str]:
    """围栏行作为匹配边界保留，围栏中的文本不参与识别。"""
    drop = {}
    text = ["`" if i in fenced else lines[i].strip() for i in visible]
    first_h1_j = next((j for j, line in enumerate(text[:6]) if _H1_RE.match(line)), None)
    header_date_j = None
    if first_h1_j is not None:
        header_date_j = next(
            (j for j in range(first_h1_j + 1, min(len(text), first_h1_j + 8))
             if _HF_HEADER_DATE_RE.fullmatch(text[j])),
            None,
        )

    explicit_controls = set()
    header_anchors = set()
    comm_pos = next((j for j, ln in enumerate(text) if ln in _HF_COMMUNITY_LABELS), None)
    for j, line in enumerate(text):
        if _hf_login_matches(line, page_path):
            drop[visible[j]] = "R17"
            explicit_controls.add(j)
            end = j
            is_community_form = comm_pos is not None and j > comm_pos
            if j and (_HF_UPLOAD_IMAGE_RE.fullmatch(text[j - 1])
                      or (is_community_form and _HF_LOCAL_UPLOAD_IMAGE_RE.fullmatch(text[j - 1]))):
                end -= 1
                drop[visible[end]] = "R17"
            # 表单说明在有些快照里拆成三行，逐段合起来仍需完整匹配模板。
            for start in range(end - 1, max(-1, end - 4), -1):
                caption = " ".join(text[start:end])
                localized_form = (
                    is_community_form and end < j and start > comm_pos
                    and len(caption) <= 100 and not any(c in caption for c in "[]#`")
                    and all(word in caption for word in ("音频", "视频", "粘贴", "上传"))
                    and any(word in caption for word in ("图片", "图像", "文件"))
                    and "拖" in caption and any(word in caption for word in ("点击", "点此", "点按", "点这里"))
                    and any(word in caption for word in ("文本输入框", "文本框", "输入框"))
                )
                if _HF_UPLOAD_MEDIA_RE.fullmatch(caption) or localized_form:
                    drop.update((visible[k], "R17") for k in range(start, end))
                    break
        elif line in _HF_VOTE_LABELS:
            explicit_controls.add(j)
        elif line in _HF_UPDATE_LABELS and any(
                _HF_HEADER_DATE_RE.fullmatch(label)
                or re.match(r"^(?:Published(?: on)?(?:$|\s)|(?:发布于|发表于)(?:$|\s|\d))", label)
                for label in text[max(0, j - 2):j]):
            drop[visible[j]] = "R14"
            explicit_controls.add(j)

    # 兼容登录行已在旧轮被清掉、但因英文 "." 分行残留下来的上传控件提示及孤立 "." / "-"
    for j in range(len(text)):
        if visible[j] in drop:
            continue
        for span in range(min(3, len(text) - j), 0, -1):
            if _HF_UPLOAD_MEDIA_RE.fullmatch(" ".join(text[j:j + span])):
                after_j = j + span
                if after_j < len(text) and _HF_UPLOAD_IMAGE_RE.fullmatch(text[after_j]):
                    after_j += 1
                has_mismatched_login = (
                    after_j < len(text)
                    and _HF_COMMENT_LOGIN_RE.fullmatch(text[after_j])
                    and not _hf_login_matches(text[after_j], page_path)
                )
                if not has_mismatched_login:
                    drop.update((visible[k], "R17") for k in range(j, j + span))
                break
        if (comm_pos is not None and j > comm_pos and text[j] == "."
                and visible[j] not in drop):
            nxt_j = j + 1
            while nxt_j < len(text) and text[nxt_j] == ".":
                nxt_j += 1
            if nxt_j < len(text) and text[nxt_j] == "-":
                nxt_j += 1
            if (nxt_j == len(text) or text[nxt_j] in _HF_RELATED_LABELS
                    or _HF_RELATED_ENTITY.fullmatch(text[nxt_j])):
                for k in range(j, nxt_j):
                    drop[visible[k]] = "R17"

    if header_date_j is not None:
        header_anchors.add(header_date_j)
        if page_path.startswith("/papers/"):
            for j in range(header_date_j + 1, min(len(text), header_date_j + 8)):
                if _HF_PAPER_BY_ORG_RE.fullmatch(text[j]):
                    header_anchors.add(j)

    for pos in explicit_controls | header_anchors:
        start = pos + 1
        has_count = start < len(text) and re.fullmatch(r"\d{1,6}", text[start])
        first_avatar = start + bool(has_count)
        end = first_avatar
        while end < len(text) and _HF_AVATAR_ITEM_RE.fullmatch(text[end]):
            end += 1
        if end - first_avatar >= 1:
            drop.update((visible[k], "R14") for k in range(start, end))

    if first_h1_j is not None:
        cursor = (header_date_j + 1) if header_date_j is not None else (first_h1_j + 1)
        while cursor < len(text) and visible[cursor] in drop:
            cursor += 1
        bare_dash = None
        if (header_date_j is not None and cursor < len(text) and text[cursor] == "-"
                and cursor <= header_date_j + 4):
            bare_dash = cursor
            cursor += 1
        authors = _hf_author_drops(
            text, visible, drop, cursor,
            allow_plain=(page_path.startswith("/blog/") and header_date_j is not None),
        )
        if authors:
            if bare_dash is not None:
                drop[visible[bare_dash]] = "R14"
            drop.update(authors)
    if page_path.startswith("/blog/"):
        drop.update(_hf_related_card_drops(text, visible))
        # HF renders entity navigation for mobile and desktop. Keep the first
        # occurrence and every actual entity link/comment. Only remove an empty
        # terminal run whose headings repeat the exact earlier title and count.
        end = len(text)
        while end and _HF_RELATED_ENTITY.fullmatch(text[end - 1]):
            end -= 1
        if end < len(text) and all(line in text[:end] for line in text[end:]):
            drop.update((visible[j], "R22") for j in range(end, len(text)))
    return drop


def furniture_drops(lines, page_url: str = ""):
    """返回 {行号: 规则名}。行号按传入的 lines 计。

    R1 第一条标题之前的导航词 / 头图裸媒体链接
    R2 任意位置的家具标签行
    R3 Meta 新闻页里由模板标签包围的分类与标签值
    R5 点赞/收藏/关注后的纯数字计数行
    R6 只由分隔符或不可见字符组成的整行（`•`、`·`、`\u200b`…，零信息量）
    R7 连续的标签/年份筛选链接块（`- [x](…?tags=y)` ≥2 行，实测 804 个文件各一段）
    R8 第一条标题之前、位于正文开头的站点字标
    R10 about.fb.com 重复日期行与 OpenAI 的三连装饰字标
    R11 第一个 H1 之前、「整行只有一个链接 + 显示文字是分类名（闭集）」的标题行：分类面包屑
        （如 "## [Artificial Intelligence](https://aws.amazon.com/blogs/machine-learning/)"）。
        只在 H1 之前成立 —— 同一形状出现在正文里是正常的小标题链接（实测 3 处，如
        CloudWatch 日志条目），H1 之后一律不动。
    R12 正文边界上指向站内列表页的独立返回链接。
    R14 Hugging Face 页头的更新控件与紧跟已识别控件的投票者头像列表。
    R17 Hugging Face 评论区的登录/注册与上传控件。
    R18 OpenAI 文章中只有机构名、在文末或同级章节前的作者组件。
    R19 Hugging Face 页头的作者头像、姓名与机构卡片列表（BlogAuthorsByline）。
    R20 mistral.ai 文末阅读进度占位（0%）。
    R21 together.ai 侧栏跑马灯混入「目录」的重复链接项。
    R22 Hugging Face 响应式导航在正文末尾重复且无内容的实体标题。
    R22 claude.com / modular.com 的断链分享条与隐藏 Webflow 表单状态反馈。
    R23 inference.net 标题后与作者同首字母的纯字母头像占位。
    R24 github.com commit 页面的仓库头部与末尾评论计数 UI 框。
    R25 Hugging Face 博客末尾结构完整的推荐卡片。
    """
    fenced, first_head = _fence_mask(lines)
    first_h1 = next((i for i, l in enumerate(lines)
                     if i not in fenced and _H1_RE.match(l)), None)
    brand = _brand_of(page_url)
    page = urlsplit(page_url)
    host = (page.hostname or "").removeprefix("www.")
    visible = [i for i, line in enumerate(lines) if line.strip()]
    demo_separators = {i for prev, i, nxt in zip(visible, visible[1:], visible[2:])
                       if lines[i].strip() == "/"
                       and lines[prev].strip().isdecimal() and lines[nxt].strip().isdecimal()}
    drop = {}
    for i, l in enumerate(lines):
        if i in fenced:
            continue
        s = l.strip()
        if not s:
            continue
        if s in _FURN_ANYWHERE or (
                host == "about.fb.com" and (s == "1×" or tuple(s.split()) == _META_PLAYER_SPEEDS)):
            drop[i] = "R2"
        elif i not in demo_separators and _FURN_SEPARATOR_RE.match(s):
            drop[i] = "R6"
        elif ((host == "about.fb.com" and _META_DUPLICATE_DATE_RE.fullmatch(s))
              or (host == "openai.com" and s == _OPENAI_DECORATIVE_WORDMARK)):
            drop[i] = "R10"
        elif host == "together.ai" and (m := _TOGETHER_MARQUEE_TOC_RE.match(s)):
            link_text, link_url = m.group(1), m.group(2)
            if (normalize_url(link_url) == normalize_url(page_url)
                    and re.search(r"(.{10,80}?)\1", link_text)):
                drop[i] = "R21"
        elif host in ("claude.com", "anthropic.com") and _CLAUDE_SHARE_LINK_RE.fullmatch(s):
            drop[i] = "R22"
        elif first_head is not None and i < first_head and (
                s in _FURN_NAV_BEFORE_HEAD or _BARE_MEDIA_RE.match(s)):
            drop[i] = "R1"
        elif (first_h1 is not None and i < first_h1
              and (m := _HEAD_LINK_ONLY_RE.match(s))
              and m.group(1).strip() in _HEAD_LINK_LABELS):
            drop[i] = "R11"
    run = []
    for i, l in enumerate(lines):
        if i not in fenced and _TAG_LINK_RE.match(l.strip()):
            run.append(i)
            continue
        if len(run) >= 2:
            for x in run:
                drop[x] = "R7"
        run = []
    if len(run) >= 2:
        for x in run:
            drop[x] = "R7"
    if host == "about.fb.com" and page.path.startswith("/news/"):
        for pos, i in enumerate(visible):
            if drop.get(i) != "R2":
                continue
            label = lines[i].strip()
            if label in _META_CATEGORY_LABELS:
                end_labels = _META_TAG_LABELS
            elif label in _META_TAG_LABELS:
                end_labels = _META_TAG_END_LABELS
            else:
                continue
            values = []
            for j in visible[pos + 1:pos + _VALUE_WALK_MAX + 2]:
                if j in fenced:
                    break
                value = lines[j].strip()
                if value in end_labels:
                    for k in values:
                        drop[k] = "R3"
                    break
                if value == ":":
                    continue
                if j in drop or not _is_tag_value(value):
                    break
                values.append(j)
    for k in [i for i, v in drop.items() if v == "R2" and lines[i].strip() in _FURN_COUNT_LABELS]:
        j = k + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and j not in fenced and re.fullmatch(r"\d{1,6}", lines[j].strip()):
            drop[j] = "R5"
    if host == "about.fb.com":
        for prev, cur in zip(visible, visible[1:]):
            if prev in fenced or cur in fenced:
                continue
            ps, cs = lines[prev].strip(), lines[cur].strip()
            if ps == cs and _META_SINGLE_DATE_RE.fullmatch(cs):
                drop[cur] = "R10"
    if host == "mistral.ai" and visible:
        last = visible[-1]
        if last not in fenced and lines[last].strip() == "0%":
            drop[last] = "R20"
    if host in ("claude.com", "anthropic.com"):
        for pos, cur in enumerate(visible):
            if cur in fenced or lines[cur].strip() != _CLAUDE_FORM_ERROR or pos == 0:
                continue
            prev = visible[pos - 1]
            if prev not in fenced and lines[prev].strip() in _CLAUDE_SUBSCRIBED:
                drop[prev] = drop[cur] = "R22"
                k = pos - 2
                if k >= 0 and visible[k] not in fenced and lines[visible[k]].strip() == _CLAUDE_NEWSLETTER_DESC:
                    drop[visible[k]] = "R22"
                    k -= 1
                if k >= 0 and visible[k] not in fenced and lines[visible[k]].strip() in _CLAUDE_NEWSLETTER_HEADS:
                    drop[visible[k]] = "R22"
                    k -= 1
                if (k >= 1 and visible[k] not in fenced and visible[k - 1] not in fenced
                        and lines[visible[k]].strip() == "See pricing"
                        and lines[visible[k - 1]].strip() == "See pricing"):
                    drop[visible[k]] = drop[visible[k - 1]] = "R22"
    if host == "modular.com":
        err_pos = next((pos for pos in range(len(visible) - 1, max(-1, len(visible) - 12), -1)
                        if visible[pos] not in fenced
                        and lines[visible[pos]].strip() in _MODULAR_FORM_ERRORS), None)
        if err_pos is not None:
            for pos in range(err_pos, max(-1, err_pos - 7), -1):
                idx = visible[pos]
                if idx in fenced:
                    break
                val = lines[idx].strip()
                if (val in _MODULAR_FORM_ERRORS or _MODULAR_FORM_THANKS_RE.fullmatch(val)
                        or val in _MODULAR_FORM_SIGN_OFF or val in _MODULAR_FORM_TEAM
                        or val in _MODULAR_NEWSLETTER_DESCS or val in _MODULAR_NEWSLETTER_HEADS):
                    drop[idx] = "R22"
        for idx in visible:
            if idx not in fenced and lines[idx].strip() in _MODULAR_FORM_CTAS:
                drop[idx] = "R22"
    if host == "inference.net" and first_h1 is not None:
        h1_pos = visible.index(first_h1) if first_h1 in visible else None
        if h1_pos is not None and h1_pos + 2 < len(visible):
            i1, i2 = visible[h1_pos + 1], visible[h1_pos + 2]
            if i1 not in fenced and i2 not in fenced:
                s1, s2 = lines[i1].strip(), lines[i2].strip()
                if re.fullmatch(r"[A-Z]", s1) and _hf_is_author_name(s2) and s2.startswith(s1):
                    drop[i1] = "R23"
    if host == "github.com" and "/commit/" in page.path:
        parts = [seg for seg in page.path.split("/") if seg]
        owner_repo = set(parts[:2])
        diff_idx = next((pos for pos, idx in enumerate(visible)
                         if idx not in fenced and lines[idx].strip().startswith("### [")), None)
        if diff_idx is not None:
            for pos in range(diff_idx):
                idx = visible[pos]
                if idx in fenced:
                    continue
                val = lines[idx].strip()
                if (val in owner_repo or val in _GITHUB_COMMIT_CHROME_EXACT
                        or _GITHUB_COMMIT_CHROME_RE.fullmatch(val)):
                    drop[idx] = "R24"
                elif (pos >= 2 and lines[visible[pos - 1]].strip() in ("+", "")
                      and lines[visible[pos - 2]].strip().startswith("Expand all lines: ")
                      and pos + 1 < diff_idx and lines[visible[pos + 1]].strip().startswith("Lines changed: ")):
                    drop[idx] = "R24"
                elif (val == "+" and pos >= 1 and lines[visible[pos - 1]].strip().startswith("Expand all lines: ")):
                    drop[idx] = "R24"
        tail_idx = [visible[p] for p in range(max(0, len(visible) - 6), len(visible)) if visible[p] not in fenced]
        tail_vals = [lines[idx].strip() for idx in tail_idx]
        if (len(tail_vals) == 6 and re.fullmatch(r"## \d+ commit comments?", tail_vals[0])
                and tail_vals[1] == "Comments" and tail_vals[2].isdigit()
                and tail_vals[3] == "(" and tail_vals[4].isdigit() and tail_vals[5] == ")"):
            for idx in tail_idx:
                drop[idx] = "R24"
    if host == "ai.meta.com" and page.path.startswith("/blog/"):
        # Research blog template: standalone newsletter and recruiting banner
        # at the end, not article-specific resources immediately before it.
        if len(visible) >= 4:
            tail = visible[-4:]
            vals = [lines[i].strip() for i in tail]
            if (not any(i in fenced for i in tail)
                    and vals[0] == "Our latest updates delivered to your inbox"
                    and vals[1] == "[Subscribe](https://ai.facebook.com/subscribe/) to our newsletter to keep up with Meta AI news, events, research breakthroughs, and more."
                    and vals[2] == "## Join us in the pursuit of what’s possible with AI."
                    and re.fullmatch(r"\[See all open positions\]\(https://www\.metacareers\.com/jobs/[^)]*\)|See all open positions", vals[3])):
                drop.update({i: "R22" for i in tail})
        if first_h1 in visible:
            p = visible.index(first_h1)
            prior = visible[:p]
            following = visible[p+1:p+4]
            if all(lines[i].strip() in {"FEATURED", "Research", "Open Source"} for i in prior) and not any(i in fenced for i in prior + following):
                if following and _publication_day(lines[following[0]].strip(), display=True):
                    stamp = following[0]
                    candidate = following[1:] # optional separator plus reading time
                    if candidate and lines[candidate[0]].strip() == "•":
                        candidate = candidate[1:]
                    if candidate and re.fullmatch(r"\d+ minute read", lines[candidate[0]].strip()):
                        drop.update({i: "R2" for i in prior + [stamp] + following[:following.index(candidate[0])+1]})
    if host == "huggingface.co" and page.path.startswith(("/blog/", "/papers/")):
        drop.update(_hf_widget_drops(lines, visible, fenced, page.path))
    if host == "openai.com" and page.path.startswith(("/index/", "/global-affairs/", "/business/")):
        # OpenAI 的机构署名组件只有标题和品牌名。若下面仍有内容，保留整个作者区块。
        for pos, (heading, author) in enumerate(zip(visible, visible[1:])):
            if (heading in fenced or author in fenced
                    or lines[heading].strip() not in _OPENAI_AUTHOR_HEADINGS
                    or lines[author].strip() != "OpenAI"):
                continue
            if (pos + 2 == len(visible)
                    or _SAME_OR_HIGHER_THAN_H2_RE.match(lines[visible[pos + 2]].strip())):
                drop[heading] = drop[author] = "R18"
    for leading, edge in ((True, visible), (False, reversed(visible))):
        for i in edge:
            if i in drop:
                continue
            if i in fenced:
                break
            line = lines[i].strip()
            if _is_list_backlink(line, host):
                drop[i] = "R12"
            elif (leading and brand and first_head is not None and i < first_head
                  and line[0].isalnum() and line.lower().replace(" ", "").replace("-", "") == brand):
                drop[i] = "R8"
            else:
                break
    return drop


def _is_icon_link_text(text: str, is_heading: bool) -> bool:
    stripped = text.strip(_INVISIBLE_CHARS)
    return not stripped or (is_heading and stripped == "#")


def _droppable_icon_targets(lines, fenced, page_url):
    """可以被整条删掉的「不可见文字链接」或标题 `#` 永久链接目标集合。

    只认三种，删完不减少任何指向（本次语料 256 处删除的归因）：
      1) 同页锚点 —— 基址就是本页且带 fragment（文档站标题旁的永久链接图标；164 处）；
      2) 同一目标在本文里**另有出现** —— 图标只是重复链接（50 处）；
      3) 本行自己的永久链接 —— 锚点 slug 就等于这一行（标题）的文本 slug。补的是
         「镜像页」那一档：anthropic 工程文章的标题图标指向
         `code.claude.com/docs/…#该标题`，基址不等于台账 URL、目标也没有第二次出现，
         但它按构造就是这条标题的锚点（42 处）。
         比对复用切片器已有的 `_slug` / `_line_anchor_keys`，不再造一套归一化。
    其余（唯一指向别处）一律留着：宁可渲染出一个空文字链接，也不丢一个唯一引用。
    已知差一档的形状：站方把标题里的 `.` 当分隔符（`CLAUDE.md` → `#…-claude-md`），
    `_slug` 却把点号丢掉，这一处（实测 1 例）匹配不上就保留——不为它单独放宽归一化。
    """
    counts = {}
    for i, l in enumerate(lines):
        if i in fenced:
            continue
        for m in re.finditer(r"(?<!!)\[([^\]]*)\]\(([^)]*)\)", l):
            counts[m.group(2)] = counts.get(m.group(2), 0) + 1
    base = normalize_url(page_url) if page_url else ""
    out = set()
    for i, l in enumerate(lines):
        if i in fenced:
            continue
        is_heading = bool(_HEAD_RE.match(l))
        _frags, text_keys = _line_anchor_keys(l)
        for m in re.finditer(r"(?<!!)\[([^\]]*)\]\(([^)]*)\)", l):
            u = m.group(2)
            if not _is_icon_link_text(m.group(1), is_heading) or u in out:
                continue
            frag = urlsplit(u).fragment
            if (base and frag and normalize_url(u) == base) or counts.get(u, 0) > 1:
                out.add(u)
            elif frag and text_keys and _slug(unquote(frag)) in text_keys:
                out.add(u)
    return out


def strip_inline_junk(body: str, page_url: str = "") -> str:
    """串级清洗：句内无障碍提示 + 锚点图标链接。中英两侧落盘口都走它。

    这两档是 readability 连**链接显示文字**一起收进来的抽取噪声，不是「还没加载」，
    也不是正文；且 EN 页签同样会渲染出来，所以两侧都洗。
    ``` 代码块内部一个字不动；链接目标 `(url)` 的**多重集**逐字不变——整条删除图标链接
    也只删 `_droppable_icon_targets` 认定「删了不减少指向」的那些。
    `page_url` 供同页锚点判定；缺省时图标只按「本文另有出现」这一条删。
    """
    lines = (body or "").split("\n")
    fenced, _ = _fence_mask(lines)
    icons = _droppable_icon_targets(lines, fenced, page_url)
    if not any(_has_inline_junk(l, icons) for l in lines):
        return body
    return "\n".join(l if i in fenced else _strip_inline_junk(l, icons)
                     for i, l in enumerate(lines))


def strip_page_furniture(body: str, page_url: str = "") -> str:
    """整行页面家具 + 串级噪声，一次洗全。**中英两侧的落盘口都走它**。

    行级判据见 `furniture_drops`，句内判据见 `strip_inline_junk`。
    """
    lines = (body or "").split("\n")
    drop = furniture_drops(lines, page_url)
    if drop:
        body = "\n".join(line for i, line in enumerate(lines) if i not in drop)
    return strip_inline_junk(body, page_url)


def _has_inline_junk(line: str, icons=frozenset()) -> bool:
    if any(rx.search(line) for rx in _INLINE_HINT_RES):
        return True
    if any(m.group(1) in icons for m in _EMPTY_TEXT_LINK_RE.finditer(line)):
        return True
    return bool(_HEAD_RE.match(line)) and any(
        m.group(1) in icons for m in _HASH_ICON_LINK_RE.finditer(line))


def _strip_inline_junk(line: str, icons=frozenset()) -> str:
    """按 `[文字](url)` 结构切开，只改「文字」段与链接外的裸文本，URL 段原样拼回。

    这样 `(opens in a new window)` 不可能被当成 URL 的括号误删——它只会出现在文字段。
    三种处理：文字里嵌着无障碍提示就摘提示、保住链接；文字**只剩不可见字符**（或标题里的 `#` 锚点图标）
    且该目标在 `icons` 里（同页锚点或本文另有出现）才整条删；提示占满了显示文字则把显示
    文字换成 URL 本身，**链接结构保住**——塌成裸 URL 会让相邻几条黏成 `https://ahttps://b`，
    还会让「URL 多重集不变」这条不变量没法检查。
    只删该删的串，不做额外瘦身（多删一个空格就会让「唯一改动=删提示串」这条不变量失真）。
    """
    if not _has_inline_junk(line, icons):
        return line
    is_heading = bool(_HEAD_RE.match(line))
    parts = re.split(r"(\[[^\]]*\]\([^)]*\))", line)
    for idx, seg in enumerate(parts):
        if idx % 2 == 1:                       # 一整段就是一个链接
            m = re.match(r"^\[([^\]]*)\]\(([^)]*)\)$", seg)
            if not m:
                continue
            if parts[idx - 1].endswith("!"):
                continue                        # 图片语法 `![alt](src)`：alt 空不是家具，整段不动
            text, url = m.group(1), m.group(2)
            # 先判定「显示文字本来就全是不可见字符（或标题 `#` 图标）」（锚点图标）；摘完提示才空的是无障碍提示
            # 占满了显示文字，那是另一档。
            icon = _is_icon_link_text(text, is_heading)
            if icon and url not in icons:
                continue                        # 唯一指向别处：留着，不丢引用
            for rx in _INLINE_HINT_RES:
                text = rx.sub("", text)
            if icon:
                parts[idx] = ""                 # 锚点图标：整条删
            elif not text.strip():
                parts[idx] = "[%s](%s)" % (url, url)   # 显示文字只剩提示：拿 URL 当文字
            else:
                # 只删提示串本身，不做任何额外瘦身
                parts[idx] = "[%s](%s)" % (text, url)
            continue
        for rx in _INLINE_HINT_RES:
            parts[idx] = rx.sub("", parts[idx])
    return "".join(parts)


# ---------------------------------------------------------------------------
# 正文抽取：标准库 HTMLParser → 密度选主块 → Markdown（readability-v1）
# ---------------------------------------------------------------------------

# 自身不 import crawler，自带一份反爬/SPA 判定正则（判据同源、耦合为零）。
_BLOCKED_RE = re.compile(
    r"(you have been blocked|enable cookies|checking your browser|access denied|are you a robot)", re.I)
_PAYWALL_RE = re.compile(
    r"(subscribe to (read|continue)|members[\s-]?only|paywall|sign in to read|log in to read)", re.I)
_SPA_SHELL_RE = re.compile(r"<div[^>]*id=[\"']?(?:root|app|__next|main)[\"'][^>]*>\s*</div>", re.I)

_DROP_TAGS = {"script", "style", "nav", "header", "footer", "aside", "form",
              "noscript", "svg", "iframe", "button", "head", "title", "template"}
_BLOCK_TAGS = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote"}
_INLINE_MARK = {"strong", "b", "em", "i", "code", "a", "img", "br"}
_MIN_BODY_CHARS = 200
# 「前台只剩残段」的判据：付费墙闸门与备用源触发共用这一个数。**不要为了多兜住某
# 一页而把它抬高** —— 2026-10-15 曾把它从 400 抬到 1500 去兜 ai21 那个引导页，事后
# 证明那一页根本不是付费墙（见 `_wprest_markdown` 注释），抬闸门只剩下副作用：把
# 149 篇 `[400,1500)` 的正常短文挪进风险区（实测 mistral 一篇活抽 1506 字符，离
# 新闸门只差 6 个字符），而判据搜的是**整页 HTML**（含 nav/footer），站点框架里挂
# 一句 `Subscribe to read` 就能把该站所有短文一次性判成付费墙并丢掉正文。
_STUB_BODY_CHARS = 400
# 「这页只给了残段」的补判上限：正文短于此才值得再找一次备用源。
# 与 `_STUB_BODY_CHARS` 分开是有意的 —— 那个是**定罪**闸门（判付费墙/壳），放宽它会
# 误伤 149 篇 `[400,1500)` 的正常短文；这个只是**多读一次**的触发上限，最坏后果是白花
# 一次请求，不采纳就不会动语料。**CTA 分支不设上限才是真隐患**：判据搜的是整页 HTML
# （含 nav/footer），站点框架里挂一句 `Sign in to read`，该站每一篇长文都会去试 REST，
# 而 REST 抽出来只要更长就被采纳 —— 一次 `--refresh` 就能把整个 WordPress 语料的
# `body_sha` 全换一遍。1500 的来历：真例（ai21 引导页）473 字符，离它还有 3 倍空隙。
_TEASER_CEILING_CHARS = 1500
_HEADINGS = {"h1": "#", "h2": "##", "h3": "###", "h4": "####", "h5": "#####", "h6": "######"}


class _Node:
    __slots__ = ("tag", "attrs", "children", "skip")

    def __init__(self, tag, attrs=None, skip=False):
        self.tag = tag
        self.attrs = dict(attrs or {})
        self.children = []          # _Node | str
        self.skip = skip


class _TreeBuilder(HTMLParser):
    """宽松建树：void 标签不入栈；endtag 弹到最近同名；drop/嵌套子树标 skip。"""

    _VOID = {"img", "br", "hr", "meta", "link", "input", "area", "base", "col", "source"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node("root")
        self.stack = [self.root]
        self.title_parts = []
        self._in_title = False
        self.github_payload = ""
        self.jsonld_payloads = []
        self.h1_parts = []
        self.hero_date_parts = []

    def handle_starttag(self, tag, attrs):
        # Legacy Webflow CUDA examples contain literal launch brackets rather
        # than escaped HTML. The parser sees the third '<' as a tag; keep the
        # exact raw two-identifier launch expression, not guessed arguments.
        parent = self.stack[-1]
        if (len(self.stack) > 2 and parent.tag == "div"
                and {"code", "language-cpp"} <= set((parent.attrs.get("class") or "").split())
                and self.stack[-2].tag == "div" and "code-container" in (self.stack[-2].attrs.get("class") or "").split()
                and any(n.tag == "figure" and {"text-rich-text", "w-richtext"} <= set((n.attrs.get("class") or "").split()) for n in self.stack)
                and len(parent.children) >= 2 and all(isinstance(c, str) for c in parent.children[-2:])
                and "".join(parent.children[-2:]).endswith("<<")
                and re.fullmatch(r"<[A-Za-z_][A-Za-z0-9_]*\s*,\s*[A-Za-z_][A-Za-z0-9_]*>", self.get_starttag_text() or "")):
            parent.children.append(self.get_starttag_text())
            return
        # Authored CMS callouts are not editorial sidebars. Allow parsing
        # only inside the verified article rich-text container; the content
        # selector below still verifies the exact callout structure.
        authored_tip = (tag == "aside" and any(c.startswith("ArticleBlocks-module-") and c.endswith("__tip")
                         for c in (dict(attrs).get("class") or "").split())
                        and any(n.tag == "article" and any(c.startswith("BlogPostDetail-module-") and c.endswith("__article")
                                for c in (n.attrs.get("class") or "").split()) for n in self.stack)
                        and any(n.tag == "div" and {"text-rich-text", "text-rich-text--article", "w-richtext"}
                                <= set((n.attrs.get("class") or "").split()) for n in self.stack))
        skip = self.stack[-1].skip or (tag in _DROP_TAGS and not authored_tip)
        node = _Node(tag, attrs, skip)
        if tag == "title":
            self._in_title = True
        if tag == "h1":
            self.h1_parts.append([])
        if tag == "p" and "hero-date" in (node.attrs.get("class") or "").split():
            self.hero_date_parts.append([])
        if tag in self._VOID:
            self.stack[-1].children.append(node)
            return
        self.stack[-1].children.append(node)
        self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = _Node(tag, attrs, self.stack[-1].skip or tag in _DROP_TAGS)
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self._VOID:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if self._in_title and not any(n.tag == "svg" for n in self.stack):
            self.title_parts.append(data)
        # Metadata-only text: header is removed from the body, but its H1
        # and explicit date label must remain available for identity checks.
        if not any(n.tag in {"script", "style", "svg"} or n.attrs.get("aria-hidden") == "true" for n in self.stack):
            if self.h1_parts and any(n.tag == "h1" for n in self.stack):
                self.h1_parts[-1].append(data)
            if self.hero_date_parts and any(n.tag == "p" and "hero-date" in (n.attrs.get("class") or "").split() for n in self.stack):
                self.hero_date_parts[-1].append(data)
        node = self.stack[-1]
        if (node.tag == "script" and node.attrs.get("type") == "application/json"
                and node.attrs.get("data-target") == "react-app.embeddedData"):
            self.github_payload += data
        if node.tag == "script" and node.attrs.get("type") == "application/ld+json":
            self.jsonld_payloads.append(data)
        # Mistral publishes exact chart data next to the server-rendered
        # chart. Retain only that inert JSON inside its authored component.
        if (node.tag == "script" and node.attrs.get("type") == "application/json"
                and "data-chart-spec" in node.attrs
                and len(self.stack) >= 2
                and self.stack[-2].tag in {"mistral-block-chart", "mistral-block-chart-table"}
                and any(n.tag == "article" and n.attrs.get("id") == "blogpost" for n in self.stack)):
            node.children.append(data)
        if (node.tag == "script" and node.attrs.get("type") == "application/json"
                and "js-speakers-data" in node.attrs.get("class", "").split()
                and len(self.stack) >= 2 and self.stack[-2].tag == "mistral-block-speech-emulation"
                and any(n.tag == "article" and n.attrs.get("id") == "blogpost" for n in self.stack)):
            node.children.append(data)
        # SVG graphics stay skipped, but explicitly authored accessible
        # title/description text is useful for static interactive-figure summaries.
        article_deck = (node.tag == "p" and len(self.stack) >= 3 and self.stack[-2].tag == "header"
                        and "text-secondary" in (node.attrs.get("class") or "").split()
                        and "mt-5" in (node.attrs.get("class") or "").split()
                        and any(n.tag == "article" for n in self.stack))
        # Claude's authored deck sits inside the deliberately skipped article
        # header. Unlike category/navigation metadata it can state plan
        # eligibility and other facts not repeated in the rich-text body.
        claude_deck = (node.skip and any(n.tag == "article" and any(c.startswith("BlogPostDetail-module-") and c.endswith("__article")
                                for c in n.attrs.get("class", "").split()) for n in self.stack)
                       and any(n.tag == "div" and any(c.startswith("BlogPostDetail-module-") and c.endswith("__subheading")
                                for c in n.attrs.get("class", "").split()) for n in self.stack)
                       and not any(n.tag in {"script", "style", "svg"} or n.attrs.get("aria-hidden") == "true" for n in self.stack))
        install_copy = (node.tag == "span" and "break-words" in (node.attrs.get("class") or "").split()
                        and any(n.tag == "button" and n.attrs.get("aria-label") == "Copy the install command"
                                for n in self.stack))
        # AWS author cards are part of the article footer. Capture only the
        # explicit author heading for compact attribution, not bios or photos.
        aws_author_name = (node.skip and any(n.tag == "h3" for n in self.stack)
                           and any(n.tag == "div" and "blog-author-box" in n.attrs.get("class", "").split() for n in self.stack)
                           and any(n.tag == "section" and "blog-post-content" in n.attrs.get("class", "").split() for n in self.stack)
                           and any(n.tag == "article" and n.attrs.get("typeof") == "TechArticle" and "blog-post" in n.attrs.get("class", "").split() for n in self.stack)
                           and not any(n.tag in {"script", "style", "svg"} or n.attrs.get("aria-hidden") == "true" for n in self.stack))
        if data and (not self.stack[-1].skip or article_deck or claude_deck or install_copy or aws_author_name or
                (node.tag in {"title", "desc"} and any(n.tag == "svg" for n in self.stack)
                 and any("cb-fig" in (n.attrs.get("class") or "").split() for n in self.stack))):
            self.stack[-1].children.append(data)


def _text_of(node, include_skip=False) -> str:
    out = []
    for ch in node.children:
        if isinstance(ch, str):
            out.append(ch)
        elif include_skip or not ch.skip:
            out.append(_text_of(ch, include_skip))
    return "".join(out)


def _link_text_len(node) -> int:
    if node.tag == "a":
        return len(_text_of(node).strip())
    return sum(_link_text_len(c) for c in node.children if isinstance(c, _Node))


def _subtree_text_len(node) -> int:
    if node.skip:
        return 0
    if node.tag in _DROP_TAGS:
        return 0
    total = 0
    for ch in node.children:
        if isinstance(ch, str):
            total += len(ch.strip())
        elif not ch.skip and ch.tag not in _DROP_TAGS:
            total += _subtree_text_len(ch)
    return total


def _find_main(root) -> _Node:
    """优先最大的 <article>/<main>（不设字数门槛——空判定交给调用方）；否则取正文密度
    最高、非链接密集的块容器。"""
    articles = []

    def walk(n):
        for c in n.children:
            if isinstance(c, _Node) and not c.skip:
                if c.tag in ("article", "main"):
                    articles.append((_subtree_text_len(c), c))
                walk(c)
    walk(root)
    if articles:
        articles.sort(key=lambda x: x[0], reverse=True)
        # 空壳 <article>/<main> 不能当「选到主容器」的结论：Framer 一类站点拿
        # <article> 当布局容器（实测 inceptionlabs 两篇 subtree_text=0，正文其实在
        # 兄弟 div 里，页面去标签后有 6,378 / 6,616 字）。旧逻辑「有 article 就直接
        # 返回」会把这些页面抽成 0 字 → fetch_failed。非空时行为不变。
        if articles[0][0] > 0:
            return articles[0][1]
    # 退化：挑正文最长、非链接密集的 div/section（排除 body/root：整站文本必然最长，
    # 会连导航页脚一起吞掉；真正文块总在某个子 div 里）。
    best, best_score = root, 0
    pool = []

    def collect(n):
        for c in n.children:
            if isinstance(c, _Node) and not c.skip:
                if c.tag in ("div", "section"):
                    pool.append(c)
                collect(c)
    collect(root)
    for n in pool:
        t = _subtree_text_len(n)
        score = t - 2 * _link_text_len(n)      # 链接多 = 导航/列表页，降权
        if score > best_score:
            best, best_score = n, score
    return best


def _image_md(node) -> str:
    # Some non-JS pictures only populate data-src, e.g. lazy-loaded figures.
    # Do not guess a filename or pull in other media sources.
    src = node.attrs.get("src") or node.attrs.get("data-src") or ""
    alt = re.sub(r"\s+", " ", node.attrs.get("alt") or "").strip()
    # Escaped labels preserve literal brackets and backslashes in Markdown.
    alt = re.sub(r"([\\\[\]])", r"\\\1", alt)
    return f"![{alt}]({src})" if src or alt else ""


def _escape_literal_emphasis_edges(node, text: str) -> str:
    """Keep authored literal edge asterisks separate from generated emphasis.

    Only direct text edges are escaped; a nested <strong>/<em> contributes
    its own intentional Markdown delimiters and must be left intact.
    """
    visible = [c for c in node.children
               if not (isinstance(c, str) and not c.strip())
               and not (isinstance(c, _Node) and c.skip)]
    if not visible:
        return text
    if isinstance(visible[0], str) and visible[0].lstrip().startswith("*"):
        text = re.sub(r"^\*+", lambda m: r"\*" * len(m[0]), text)
    if isinstance(visible[-1], str) and visible[-1].rstrip().endswith("*"):
        text = re.sub(r"(?<!\\)\*+$", lambda m: r"\*" * len(m[0]), text)
    return text


def _inline(node, *, inline_render=None) -> str:
    parts = []
    for ch in node.children:
        if isinstance(ch, str):
            parts.append(re.sub(r"\s+", " ", ch))
            continue
        if ch.skip:
            continue
        if _is_math_container(ch):
            # 句内公式同样只取一份表示，否则 `_inline` 会把 MathML 字形与
            # aria-hidden 的逐字 HTML 都拼进句子
            parts.append(_math_md(ch))
            continue
        if inline_render and (rendered := inline_render(ch)) is not None:
            parts.append(rendered)
            continue
        inner = _inline(ch, inline_render=inline_render)
        if ch.tag in ("strong", "b"):
            visible = [c for c in ch.children if not (isinstance(c, str) and not c.strip())
                       and not (isinstance(c, _Node) and c.skip)]
            nested = (len(visible) == 1 and isinstance(visible[0], _Node)
                      and visible[0].tag in {"strong", "b"})
            # A formatting span containing only a sentence-ending punctuation
            # mark is typographic chrome, not meaningful emphasis.
            punctuation_only = re.fullmatch(r"[\s.,;:!?，。；：！？]+", inner)
            # A leading/trailing <br> belongs outside Markdown emphasis, not
            # between its delimiters and the caption text.
            stripped = inner.strip()
            if nested or punctuation_only or not stripped:
                parts.append(inner)
            else:
                stripped = _escape_literal_emphasis_edges(ch, stripped)
                parts.append(inner[:len(inner) - len(inner.lstrip())] + f"**{stripped}**" + inner[len(inner.rstrip()):])
        elif ch.tag in ("em", "i"):
            stripped = _escape_literal_emphasis_edges(ch, inner.strip())
            parts.append(inner[:len(inner) - len(inner.lstrip())] + f"*{stripped}*" + inner[len(inner.rstrip()):] if stripped else inner)
        elif ch.tag in {"u", "del", "s", "strike"}:
            # Semantic formatting can carry facts (e.g. new languages or
            # explicitly deleted words in a policy revision). No attributes.
            stripped = inner.strip()
            tag = "u" if ch.tag == "u" else "del"
            parts.append(f"<{tag}>{stripped}</{tag}>" if stripped else inner)
        elif ch.tag == "code":
            # Inline code is literal: styling descendants must not add Markdown markers.
            raw_code = _text_of(ch)
            # Whitespace can itself be a literal delimiter (e.g. DROP normalization).
            if re.fullmatch(r" +", raw_code):
                parts.append(f"`{raw_code}`")
                continue
            literal = re.sub(r"\s+", " ", raw_code)
            visible = [c for c in ch.children if not (isinstance(c, str) and not c.strip())]
            # A publisher can wrap a linked filename in code instead of the
            # reverse. Preserve the actual link without treating Markdown as code.
            if (len(visible) == 1 and isinstance(visible[0], _Node)
                    and visible[0].tag == "a" and not visible[0].skip
                    and all(isinstance(c, str) for c in visible[0].children)
                    and urlsplit(visible[0].attrs.get("href", "")).scheme in {"http", "https"}
                    and literal.strip() and "`" not in literal):
                parts.append(f"[`{literal}`]({visible[0].attrs['href']})")
            else:
                parts.append(f"`{literal}`" if literal.strip() else literal)
        elif ch.tag == "a":
            href = ch.attrs.get("href", "")
            # Heading permalink icons may be represented by zero-width
            # characters only. They have no authored label or media.
            if urlsplit(href).fragment and re.fullmatch(r"[\s\u200b\u2060\ufeff]+", inner):
                continue
            # Named anchors can be labels, not hyperlinks; an empty target is not clickable.
            # WordPress sometimes emits an anchor wrapping a bold copy of itself.
            # Only collapse a sole nested anchor with the exact same destination.
            candidate = ch
            while True:
                children = [c for c in candidate.children
                            if not (isinstance(c, str) and not c.strip())
                            and not (isinstance(c, _Node) and c.skip)]
                if len(children) != 1 or not isinstance(children[0], _Node):
                    break
                candidate = children[0]
                if candidate.tag == "a":
                    break
                if candidate.tag not in {"strong", "b", "em", "i"}:
                    break
            duplicate = candidate is not ch and candidate.tag == "a" and candidate.attrs.get("href") == href
            if href.strip() and inner.strip() and not duplicate:
                label = inner.strip()
                leading = inner[:len(inner) - len(inner.lstrip())]
                trailing = inner[len(inner.rstrip()):]
                # A terminal HTML br belongs outside the Markdown link label.
                # Preserve the author's line break and don't alter interior markup.
                if "\n" in leading or "\n" in trailing:
                    parts.append(f"{leading}[{label}]({href}){trailing}")
                else:
                    parts.append(f"[{inner}]({href})")
            else:
                parts.append(inner)
        elif ch.tag == "img":
            parts.append(_image_md(ch))
        elif ch.tag == "br":
            parts.append("\n")
        else:
            parts.append(inner)
    return "".join(parts)


def _expand_sample_table(source: list[list], rows: list[list[str]]) -> list[list[str]]:
    """Flatten HTML spans for Markdown; repeat row labels and reserve merged columns."""
    grid: dict[tuple[int, int], str] = {}

    def span(node, attr, available):
        raw = node.attrs.get(attr) or ""
        if not re.fullmatch(r"[0-9]{1,3}", raw):
            return 1
        value = int(raw)
        if value == 0 and attr == "rowspan":
            return available
        return max(1, min(available, value))

    limit = 64
    for i, cells in enumerate(source):
        col = 0
        for node, value in zip(cells, rows[i]):
            while (i, col) in grid:
                col += 1
            wide = span(node, "colspan", limit)
            down = span(node, "rowspan", len(source) - i)
            if col + wide > limit or any((r, c) in grid
                    for r in range(i, i + down) for c in range(col, col + wide)):
                return rows  # Malformed spans: preserve the cell text without guessing.
            # A spanning figure is one original object, not a repeated row label.
            # Keep its first cell and reserve the subsequent cells; otherwise a
            # screenshot is rendered once per row. Literal text remains repeated
            # for correctly aligned benchmark/category labels.
            has_image = "![" in value and any(
                item.tag == "img" and not item.skip for item in _iter_nodes(node))
            for r in range(i, i + down):
                for c in range(col, col + wide):
                    grid[r, c] = value if c == col and (r == i or not has_image) else ""
            col += wide
    width = 1 + max((c for _, c in grid), default=-1)
    return [[grid.get((i, c), "") for c in range(width)] for i in range(len(source))]


def _table_row_cells(row):
    # MDX can wrap cells in an invalid <p> or <div>. Browsers repair this
    # markup; the lightweight HTML parser must still keep the original cells.
    # Never traverse nested table/row elements or descend inside a cell.
    for child in row.children:
        if not isinstance(child, _Node) or child.skip:
            continue
        if child.tag in ("td", "th"):
            yield child
        elif child.tag in ("p", "div", "span"):
            yield from _table_row_cells(child)


def _single_cell_python_code(cell) -> str | None:
    """Recover code from a CMS layout table, not an actual data table.

    Some older CMS articles put a multiline Python example in one td with
    br separators and typographic quotes. Require multiple physical lines
    and a valid Python syntax tree with statements before treating it as code.
    This is syntax-only; never execute the example.
    """
    if cell.tag != "td" or cell.attrs.get("rowspan") not in (None, "", "1") or cell.attrs.get("colspan") not in (None, "", "1"):
        return None
    if any(isinstance(c, _Node) and c.tag != "br" for c in cell.children):
        return None
    if sum(isinstance(c, _Node) and c.tag == "br" for c in cell.children) < 3:
        return None
    raw = "".join(c if isinstance(c, str) else "\n" for c in cell.children)
    raw = re.sub(r"(?m)^[ \t\u00a0]+", lambda m: m[0].replace("\u00a0", " "), raw).strip()
    for code in (raw, raw.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"}))):
        try:
            tree = ast.parse(code)
        except (SyntaxError, ValueError, RecursionError):
            continue
        if len(tree.body) >= 2 and any(isinstance(n, (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign,
                                                     ast.If, ast.For, ast.While, ast.FunctionDef))
                                       for n in tree.body):
            return _fenced_code(code, "python")
    return None


def _self_linked_static_image(node) -> bool:
    """Identify an author's single static figure linked to the same image."""
    if not isinstance(node, _Node) or node.tag != "a" or node.skip:
        return False
    parts = [c for c in node.children if not isinstance(c, str) or c.strip()]
    if len(parts) != 1 or not isinstance(parts[0], _Node) or parts[0].tag != "img":
        return False
    src = parts[0].attrs.get("src", "")
    if not src or node.attrs.get("href") != src:
        return False
    path = urlsplit(src).path.lower()
    return path.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".avif"))


def _figure_layout_caption(rows) -> bool:
    """Old Markdown centered the image and its attribution in a 1-column table.

    Restrict this to a single, self-linked static image header and a centered
    attribution or prose caption; data tables and image links to other pages
    remain tables.
    """
    if len(rows) != 2 or any(len(row) != 1 for row in rows):
        return False
    image, caption = rows[0][0], rows[1][0]
    if image.tag != "th" or caption.tag != "td":
        return False
    if any(c.attrs.get("align") != "center" or
           c.attrs.get("rowspan") not in (None, "", "1") or
           c.attrs.get("colspan") not in (None, "", "1") for c in (image, caption)):
        return False
    children = lambda node: [c for c in node.children if not isinstance(c, str) or c.strip()]
    visual, label = children(image), children(caption)
    if len(visual) != 1 or not _self_linked_static_image(visual[0]):
        return False
    if any(n.tag in {"img", "audio", "video", "table", "pre", "code", "button", "input", "iframe"}
           for n in _iter_nodes(caption)):
        return False
    text = _text_of(caption).strip()
    if not text:
        return False
    # Both bold attribution and unstyled sentence captions occur in authored
    # Markdown. A value/cell label (e.g. 42, OK) does not identify a caption.
    if (len(label) == 1 and isinstance(label[0], _Node) and label[0].tag in {"b", "strong"}
            and any(n.tag == "a" and n.attrs.get("href") for n in _iter_nodes(label[0]))):
        return True
    return (len(text) >= 16 and any(c.isalpha() for c in text)
            and (text.endswith((".", "。", ")", "）", "!", "！"))
                 or any(n.tag == "a" and n.attrs.get("href") for n in _iter_nodes(caption))))


def _orphan_figure_pipe(paragraph) -> str | None:
    """A malformed one-row Markdown image table can arrive as a paragraph."""
    parts = [c for c in paragraph.children if not isinstance(c, str) or c.strip()]
    if (len(parts) == 3 and isinstance(parts[0], str) and parts[0].strip() == "|"
            and isinstance(parts[2], str) and parts[2].strip() == "|"
            and _self_linked_static_image(parts[1])):
        image = _inline(parts[1]).strip()
        return f"[{image}]({parts[1].attrs['href']})" if image else None
    return None


def _table_to_md(tbl, *, inline_render=None) -> str:
    """把 <table> 渲染为 Markdown 管道表（首行作表头；带官方试听的表格保留跨行分组）。"""
    raw_rows = [(tr, list(_table_row_cells(tr))) for tr in _iter_nodes(tbl)
                if tr.tag == "tr" and not tr.skip]
    raw_rows = [(tr, row) for tr, row in raw_rows if row]
    source_rows = []
    for i, (tr, row) in enumerate(raw_rows):
        # Responsive benchmark tables repeat a heading-only row for phones.
        # Suppress only the explicit hidden mirror of the following data row.
        following_tr, following = raw_rows[i + 1] if i + 1 < len(raw_rows) else (None, [])
        mirror = tr.attrs.get("aria-hidden") == "true" or (
            following_tr is not None and any(c.endswith("_under-label") for c in following_tr.attrs.get("class", "").split()))
        if (mirror and any(c.endswith("_label-row") for c in tr.attrs.get("class", "").split())
                and following and _text_of(row[0]).strip() == _text_of(following[0]).strip()
                and not any(_text_of(c).strip() for c in row[1:])
                and any(_text_of(c).strip() for c in following[1:])):
            continue
        source_rows.append([cell for cell in row if not (
            cell.attrs.get("aria-hidden") == "true"
            and any(c.endswith("_gap") for c in cell.attrs.get("class", "").split())
            and not _text_of(cell).strip()
            and cell.attrs.get("rowspan") in (None, "", "1")
            and cell.attrs.get("colspan") in (None, "", "1"))])
    if inline_render is None and len(source_rows) == 1 and len(source_rows[0]) == 1:
        if code := _single_cell_python_code(source_rows[0][0]):
            return code
    has_sample = False

    def render_inline(node):
        nonlocal has_sample
        fragment = inline_render(node)
        has_sample = has_sample or fragment is not None
        return fragment

    render = render_inline if inline_render is not None else None
    def render_cell(td):
        children = [c for c in td.children if not isinstance(c, str) or c.strip()]
        if len(children) == 2 and all(isinstance(c, _Node) and c.tag == "span" for c in children):
            first, second = children
            has = lambda n, suffix: any(c.endswith(suffix) for c in n.attrs.get("class", "").split())
            if has(first, "_category") and has(second, "_benchmark"):
                return _inline(first, inline_render=render).strip() + " — " + _inline(second, inline_render=render).strip()
            if (has(first, "_value") and has(second, "_qualifier")) or (td.tag == "th" and has(second, "_reference-note")):
                return _inline(first, inline_render=render).strip() + " (" + _inline(second, inline_render=render).strip() + ")"
        return _inline(td, inline_render=render).strip().replace("\n", " ")
    rows = [[render_cell(td) for td in row] for row in source_rows]
    if not has_sample and _figure_layout_caption(source_rows):
        return "\n\n".join((rows[0][0], rows[1][0]))
    # Explicit row spans also occur in ordinary benchmark tables: without
    # expansion the second model's cells shift one column to the left.
    # Only apply the established span grid when a rowspan is actually present
    # (or to media tables that already relied on it).
    if has_sample or any(td.attrs.get("rowspan") not in (None, "", "1")
                         for row in source_rows for td in row):
        rows = _expand_sample_table(source_rows, rows)
    if not rows:
        return ""
    # A two-tier grouped header with explicit row/column spans becomes one
    # rectangular Markdown header. Require all source labels to be headers or
    # wholly bold and every expanded child header to be nonempty; never treat
    # an ordinary bold data row as a header. Keep the group's actual labels.
    def explicit_header(cell):
        if cell.tag == "th":
            return bool(_text_of(cell).strip())
        # CMS tables often wrap a wholly bold label in a paragraph and/or
        # a styling span. Only descend a single-child transparent chain;
        # mixed plain text, links and sibling content are still not headers.
        parts = [c for c in cell.children if not isinstance(c, str) or c.strip()]
        while len(parts) == 1 and isinstance(parts[0], _Node) and parts[0].tag in {"p", "span", "div"}:
            parts = [c for c in parts[0].children if not isinstance(c, str) or c.strip()]
        return (len(parts) == 1 and isinstance(parts[0], _Node)
                and parts[0].tag in {"b", "strong"} and bool(_text_of(parts[0]).strip()))
    if len(source_rows) >= 3 and len(source_rows[0]) >= 2:
        top, sub = source_rows[:2]
        fixed, group = top[:-1], top[-1]
        group_width = group.attrs.get("colspan", "1")
        if (group_width.isdigit() and int(group_width) == len(sub) >= 2
                and group.attrs.get("rowspan", "1") == "1"
                and all(c.attrs.get("rowspan") == "2" and c.attrs.get("colspan", "1") == "1" for c in fixed)
                and all(c.attrs.get("rowspan", "1") == c.attrs.get("colspan", "1") == "1" for c in sub)
                and all(explicit_header(c) for c in top + sub)
                and len(rows[0]) == len(rows[1]) == len(fixed) + len(sub)
                and rows[0][:len(fixed)] == rows[1][:len(fixed)]
                and all(rows[1]) and all(len(row) == len(rows[1]) for row in rows[2:])):
            # The group label is the concise provenance for the adjacent child
            # labels. Put it once above the table, rather than turning it into
            # a fake data row or duplicating a heading per column.
            group_label = rows[0][len(fixed)]
            rows = rows[1:]
        else:
            group_label = ""
    else:
        group_label = ""
    # Some CMS tables use a full-width group row of plain td labels above
    # a second row of explicitly bold column headers, with no rowspans.
    # Expand only a complete, unambiguous group grid; a plain colspan in
    # ordinary data or a caption is not a grouped header.
    if not group_label and len(source_rows) >= 3 and all(
            c.attrs.get("rowspan", "1") == "1" for row in source_rows for c in row):
        top, sub = source_rows[:2]
        spans = [c.attrs.get("colspan", "1") for c in top]
        if (all(v.isdigit() and 1 <= int(v) <= 64 for v in spans)
                and any(int(v) > 1 for v in spans)
                and sum(map(int, spans)) == len(sub)
                and all(explicit_header(c) and c.attrs.get("colspan", "1") == "1" for c in sub)
                and all(len(row) == len(sub) and all(c.attrs.get("colspan", "1") == "1" for c in row)
                        for row in source_rows[2:])
                and all(rows[1]) and any(rows[0])):
            groups = [label for label, span in zip(rows[0], spans) for _ in range(int(span))]
            rows = [[f"{group} — {label}" if group else label
                     for group, label in zip(groups, rows[1])], *rows[2:]]
    # Some Markdown CMS renderers incorrectly split an escaped pipe inside an
    # inline-code cell into two HTML cells, padding unaffected rows with an
    # empty final cell. Repair only the explicit split-code signature and an
    # otherwise rectangular table with an empty final header. Preserve a
    # deliberate empty column, genuine spans, or any ambiguous row unchanged.
    if (not has_sample and not group_label and len(rows) >= 3
            and len(rows[0]) >= 3 and not rows[0][-1]
            and all(rows[0][:-1]) and all(len(r) == len(rows[0]) for r in rows)
            and all(c.attrs.get("rowspan", "1") == "1"
                    and c.attrs.get("colspan", "1") == "1"
                    for row in source_rows for c in row)):
        repaired = [rows[0][:-1]]
        repairs = 0
        for row in rows[1:]:
            splits = [i for i in range(len(row) - 1)
                      if re.fullmatch(r"`[^`\\\n]+\\", row[i])
                      and re.fullmatch(r"[^`\\\n]+`", row[i + 1])]
            if len(splits) == 1 and row[-1]:
                i = splits[0]
                repaired.append(row[:i] + [row[i][:-1].rstrip() + " | " +
                                           row[i + 1].lstrip()] + row[i + 2:])
                repairs += 1
            elif not splits and not row[-1]:
                repaired.append(row[:-1])
            else:
                break
        if len(repaired) == len(rows) and repairs:
            rows = repaired
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    esc = lambda c: c.replace("|", "\\|")
    lines = ["| " + " | ".join(esc(c) for c in rows[0]) + " |",
             "| " + " | ".join("---" for _ in rows[0]) + " |"]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows[1:]]
    return ((group_label + "\n\n") if group_label else "") + "\n".join(lines)


def _aria_table_to_md(node) -> str:
    """Render strictly rectangular, explicitly assigned ARIA table roles."""
    if node.attrs.get("role") != "table":
        return ""
    def children(n):
        return [c for c in n.children if not (isinstance(c, str) and not c.strip())
                and not (isinstance(c, _Node) and c.skip)]
    rows = children(node)
    if len(rows) < 2 or any(not isinstance(r, _Node) or r.attrs.get("role") != "row" for r in rows):
        return ""
    cells = [children(r) for r in rows]
    width = len(cells[0])
    if not 2 <= width <= 64 or any(len(r) != width for r in cells):
        return ""
    def bold_header(cell):
        # Some CMS ARIA tables omit columnheader roles but wrap the entire
        # first-row cell value in one explicit strong element. Never promote
        # an arbitrary data row, mixed prose, or partial emphasis.
        if not isinstance(cell, _Node) or cell.attrs.get("role") != "cell":
            return False
        n = cell
        while n.tag in {"div", "p", "span"}:
            c = children(n)
            if len(c) != 1 or not isinstance(c[0], _Node):
                return False
            n = c[0]
        return n.tag in {"strong", "b"} and bool(_text_of(n).strip())
    def empty_corner(n):
        # An empty corner can contain only layout wrappers, not hidden media,
        # links, or actual data whose text just happens to be absent.
        return (isinstance(n, _Node) and n.tag in {"div", "p", "span"}
                and all((isinstance(c, str) and not c.strip()) or empty_corner(c)
                        for c in children(n)))

    def labeled_header(cell):
        # A row-label matrix may have an empty top-left corner and labels
        # with a second, plain-text line (e.g. a sample count). Only accept
        # an explicit bold first line separated by a real line break.
        if bold_header(cell):
            return True
        if not isinstance(cell, _Node) or cell.attrs.get("role") != "cell":
            return False
        n = cell
        while n.tag in {"div", "p", "span"}:
            c = [x for x in children(n) if not empty_corner(x)]
            if len(c) == 1 and isinstance(c[0], _Node):
                n = c[0]
                continue
            if not c or not isinstance(c[0], _Node) or c[0].tag not in {"strong", "b"}:
                return False
            label, *rest = c
            if not _text_of(label).strip():
                return False
            label_children = children(label)
            if rest and isinstance(rest[0], _Node) and rest[0].tag == "br":
                rest = rest[1:]
            elif not (label_children and isinstance(label_children[-1], _Node)
                      and label_children[-1].tag == "br"):
                return False
            return bool(rest) and all(isinstance(x, str) for x in rest) and any(x.strip() for x in rest)
        return False

    all_bold_header = all(bold_header(c) for c in cells[0])
    row_label_header = (width >= 3 and empty_corner(cells[0][0])
                        and all(labeled_header(c) for c in cells[0][1:])
                        and all(isinstance(row[0], _Node) and _text_of(row[0]).strip() for row in cells[1:]))
    for i, row in enumerate(cells):
        role = "columnheader" if i == 0 and not (all_bold_header or row_label_header) else "cell"
        if any(not isinstance(c, _Node) or c.attrs.get("role") != role
               or c.attrs.get("aria-colspan") not in (None, "1") or c.attrs.get("aria-rowspan") not in (None, "1")
               or any(n.attrs.get("role") == "table" or n.tag == "table" for n in _iter_nodes(c)) for c in row):
            return ""
    table = _Node("table")
    for i, row in enumerate(cells):
        tr = _Node("tr")
        for cell in row:
            element = _Node("th" if i == 0 else "td")
            element.children = cell.children
            tr.children.append(element)
        table.children.append(tr)
    return _table_to_md(table)


def _css_table_to_md(node) -> str:
    """Preserve explicit CSS table structure, never infer rows from a card grid."""
    def has_class(n, name):
        return isinstance(n, _Node) and not n.skip and n.tag == "div" and name in (n.attrs.get("class") or "").split()

    def children(n):
        return [ch for ch in n.children if not (isinstance(ch, str) and not ch.strip())
                and not (isinstance(ch, _Node) and ch.skip)]

    if not has_class(node, "table"):
        return ""
    groups = children(node)
    if len(groups) < 2 or not has_class(groups[0], "table-header-group"):
        return ""
    if any(not (has_class(g, "table-row-group") or has_class(g, "table-footer-group"))
           for g in groups[1:]):
        return ""
    if len(children(groups[0])) != 1:
        return ""
    rows = []
    for group in groups:
        for row in children(group):
            if not has_class(row, "table-row"):
                return ""
            cells = children(row)
            if not cells or any(not has_class(cell, "table-cell") for cell in cells):
                return ""
            # Nested tables or spans cannot be safely mapped without a real grid.
            if any(n is not cell and has_class(n, "table") for cell in cells for n in _iter_nodes(cell)):
                return ""
            rows.append([_inline(cell).strip().replace("\n", " ") for cell in cells])
    if len(rows) < 2 or not 2 <= len(rows[0]) <= 64 or any(len(row) != len(rows[0]) for row in rows):
        return ""  # malformed layout: fall through and keep original prose.
    escape = lambda text: text.replace("|", "\\|")
    lines = ["| " + " | ".join(escape(cell) for cell in rows[0]) + " |",
             "| " + " | ".join("---" for _ in rows[0]) + " |"]
    lines.extend("| " + " | ".join(escape(cell) for cell in row) + " |" for row in rows[1:])
    return "\n".join(lines)


#: 公式排版容器的类名：KaTeX 是 `.katex` / `.katex-display`，MathJax 是 `mjx-container`。
#: 只认这三类**加上 `<math>` 本身**——判据宽一寸就吃正文：曾经写成「子树里有 `<math>`
#: 就算公式容器」，于是包着整篇文章的 `<article>` 也被当成一个公式，整篇正文塌成一行 TeX。
_MATH_CLASS_RE = re.compile(r"(?:^|[\s-])(katex|katex-display|mjx-container)(?:$|[\s-])")


def _is_math_container(node) -> bool:
    """公式排版容器：`<math>` 本身，或 KaTeX/MathJax 的那层 wrapper。

    这类 DOM 是「一个符号一个 span」的排版结构，逐字下去就变成一个字一段——
    实测 poolside/modular/minimax 三页 212/285/389 个单字符行就是这么来的。
    """
    if node.tag == "math":
        return True
    return bool(_MATH_CLASS_RE.search(node.attrs.get("class") or ""))


def _math_md(node) -> str:
    """公式容器 → **一份**文本表示。

    KaTeX 与 MathJax 都把原文放在 `<annotation encoding="application/x-tex">` 里，
    优先取它包成 `$TeX$`（信息最全，也是 markdown 的数学惯例）。取不到就退化成
    「只读 `<math>` 那一棵子树、压成一行」——同一公式在 KaTeX 里有三份表示
    （MathML 字形、TeX 源、`aria-hidden` 的逐字 HTML），只取一份才不会重复三遍。
    一个容器里有多条公式时逐条都收，不丢。
    """
    texes = [_text_of(n).strip() for n in _iter_nodes(node)
             if n.tag == "annotation" and "x-tex" in (n.attrs.get("encoding") or "")]
    texes = [t for t in texes if t]
    if texes:
        delimiter = "$$" if node.attrs.get("display") == "block" else "$"
        return " ".join(delimiter + t + delimiter for t in texes)
    maths = [node] if node.tag == "math" else [c for c in _iter_nodes(node) if c.tag == "math"]
    # HF's older KaTeX sanitizer strips annotation tags but preserves the literal
    # TeX as the one trailing text child of <math>, after its rendered mrow.
    # Match this precise structure rather than concatenate glyphs and TeX.
    if {"katex", "katex-display"} & set((node.attrs.get("class") or "").split()) and maths:
        restored = []
        for math in maths:
            children = [c for c in math.children if not isinstance(c, str) or c.strip()]
            if (len(children) != 2 or not isinstance(children[0], _Node)
                    or not isinstance(children[1], str) or "$" in children[1]
                    or not children[1].strip()):
                break
            literal = children[1].strip()
            if children[0].tag == "mrow":
                delimiter = "$$" if math.attrs.get("display") == "block" and "\n" in literal else "$"
                restored.append(delimiter + literal + delimiter)
            elif (children[0].tag == "mtable" and math.attrs.get("display") == "block"
                  and re.fullmatch(r"\\begin\{(align\*?|aligned|alignedat|gathered|matrix|pmatrix|bmatrix|cases)\}.*\\end\{\1\}", literal, re.S)):
                # Older HF renderer also exposes the exact original TeX after
                # the rendered MathML table for aligned display equations.
                restored.append("$$%s$$" % literal)
            else:
                break
        if len(restored) == len(maths):
            return " ".join(restored)
    return re.sub(r"\s+", " ", "".join(_text_of(m) for m in maths)).strip()


#: 结构上算「块」的标签：容器里有它们就说明里面是真·多段结构，不能整块并成一行。
#: 复用 `_BLOCK_TAGS` 再补上布局类标签；`_BLOCK_TAGS` 单独用不够——`<table>`/`<ul>`
#: 里的 `<p>` 之外还有 `<tr>`，只认 p 会把表格判成「纯行内」。
_STRUCT_BLOCK_TAGS = _BLOCK_TAGS | {"div", "section", "article", "main", "aside", "table",
                                    "thead", "tbody", "tfoot", "tr", "td", "th", "ul", "ol",
                                    "figure", "figcaption", "hr", "dl", "dd", "dt"}


def _has_struct_block(node) -> bool:
    for c in _iter_nodes(node):
        if c.tag in _STRUCT_BLOCK_TAGS:
            return True
    return False


def _fenced_code(text: str, language: str = "") -> str:
    runs = re.findall(r"`+", text)
    fence = "`" * max(3, 1 + max(map(len, runs), default=0))
    return f"{fence}{language}\n{text}\n{fence}"


def _qwen_chroma_code(pre) -> str | None:
    """Convert Qwen's explicit code lines, not surrounding language/copy UI."""
    def cls(n, token):
        return isinstance(n, _Node) and token in (n.attrs.get("class") or "").split()

    if not cls(pre, "chroma"):
        return None
    blocks = [n for n in pre.children if cls(n, "html-code-block")]
    if len(blocks) != 1:
        return None
    inside = list(_iter_nodes(blocks[0]))
    codes = [n for n in inside if n.tag == "code" and not n.skip]
    labels = [n for n in inside if cls(n, "code-block-header-text") and not n.skip]
    if len(codes) != 1 or len(labels) != 1:
        return None
    lang = _text_of(labels[0]).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_+.#-]*", lang):
        return None
    lines = []
    for child in codes[0].children:
        if cls(child, "line") and child.tag == "span":
            lines.append(_text_of(child).removesuffix("\n"))
        elif isinstance(child, _Node) and child.tag == "br":
            lines.append("")
        elif not isinstance(child, str) or child.strip():
            return None
    text = "\n".join(lines)
    return _fenced_code(text, lang) if text.strip() else None


def _qwen_part(node, prefix: str) -> bool:
    return isinstance(node, _Node) and any(
        c.startswith(prefix + "--") for c in (node.attrs.get("class") or "").split()
    )


def _qwen_table_audio(node) -> str | None:
    """Retain a source sample in its original cell, without player status/time labels."""
    if node.tag != "div" or not all(_qwen_part(node, part) for part in ("AudioPlayer", "TableAudioPlayer")):
        return None
    media = []
    ui_parts = ("audioFileContent", "audioFileContentLeft", "audioFileContentInfo",
                "audioFileContentInfoTime", "audioFileContentSwitch", "audioProgressContent",
                "audioProgressContainer", "audioProgressBar")

    def ui_only(parent, *, time=False):
        for child in parent.children:
            if isinstance(child, str):
                if child.strip() and not (time and re.fullmatch(r"[0-9]{2,}:[0-5][0-9]", child.strip())):
                    return False
                continue
            if child.tag == "audio":
                if (child.children or "audioFileItem-player" not in (child.attrs.get("class") or "").split()
                        or not _qwen_part(parent, "audioFileContentSwitch")):
                    return False
                media.append(child)
            elif child.tag == "div":
                classes = (child.attrs.get("class") or "").split()
                if classes and not any(_qwen_part(child, part) for part in ui_parts):
                    return False
                if not ui_only(child, time=time or _qwen_part(child, "audioFileContentInfoTime")):
                    return False
            elif child.tag != "i" or child.children or not _qwen_part(parent, "audioFileContentSwitch"):
                return False
        return True

    if not ui_only(node) or len(media) != 1:
        return None
    src = media[0].attrs.get("src", "")
    if re.search(r"[\x00-\x1f\x7f<>\\]", src):
        return None
    try:
        url = urlsplit(src)
    except ValueError:
        return None
    if (url.scheme != "https" or url.netloc not in {"qianwen-res.oss-cn-beijing.aliyuncs.com",
            "qianwen-res.oss-accelerate.aliyuncs.com", "qianwen-res.oss-accelerate-overseas.aliyuncs.com"}
            or not url.path.lower().endswith((".wav", ".mp3", ".m4a", ".ogg", ".flac"))):
        return None
    # Leave any pre-escaped octets intact; encode whitespace and parentheses for Markdown.
    return f'[试听]({quote(src, safe=":/?#%&=+;,@!$~*\'-_")})'


def _qwen_blog_widget(node) -> str | None:
    """Keep links to Qwen's own demos, never its player or an embedded frame."""
    is_part = _qwen_part
    if node.tag != "div" or any(isinstance(x, str) and x.strip() for x in node.children):
        return None
    children = [x for x in node.children if isinstance(x, _Node)]
    if is_part(node, "BlogVideoPlayer"):
        media = [x for x in children if x.tag == "video" and is_part(x, "BlogVideoPlayer__Ele")]
        if len(media) != 1 or any(x is not media[0] and not any(
                is_part(x, part) for part in ("BlogVideoPlayer__Poster", "BlogVideo__PlayMask", "BlogVideo__PlayController"))
                for x in children):
            return None
        src = media[0].attrs.get("src", "")
        allowed = {"cloud.video.taobao.com", "qianwen-res.oss-cn-beijing.aliyuncs.com",
                   "qianwen-res.oss-accelerate.aliyuncs.com", "qianwen-res.oss-accelerate-overseas.aliyuncs.com"}
        prefix, suffix, label = "/", ".mp4", "观看视频"
    elif is_part(node, "container") and len(children) == 2:
        head, frame = children
        if not is_part(head, "header") or frame.tag != "iframe":
            return None
        parts = [x for x in head.children if isinstance(x, _Node)]
        if (any(isinstance(x, str) and x.strip() for x in head.children)
                or sum(is_part(x, "toggleBtn") for x in parts) != 1
                or sum(is_part(x, "headerTitle") for x in parts) > 1
                or any(not (is_part(x, "headerTitle") or is_part(x, "toggleBtn")) for x in parts)):
            return None
        src = frame.attrs.get("src", "")
        allowed = {"docs.qwenlm.ai"}
        prefix, suffix = "/resources/", ".html"
        label = next((_text_of(x).strip() for x in parts if is_part(x, "headerTitle")), "")
        label = label or (frame.attrs.get("title") or "").strip() or "查看互动演示"
    else:
        return None
    if not src or re.search(r"[()\s<>\\]", src):
        return None
    try:
        address = urlsplit(src)
    except ValueError:
        return None
    if (address.scheme != "https" or address.netloc not in allowed
            or not address.path.startswith(prefix) or not address.path.lower().endswith(suffix)):
        return None
    label = " ".join(label.split()).replace("[", r"\[").replace("]", r"\]")
    return f"[{label}]({src})"


def _normalize_modular_python_whitespace(text: str) -> str:
    """Remove Webflow nonbreaking spaces only when Python confirms the repair."""
    # Avoid changing multiline string contents. The tokenizer distinguishes
    # invalid inter-token NBSP from literal strings and comments.
    if '"' * 3 in text or "'" * 3 in text or "\u00a0" not in text:
        return text
    try:
        ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        pass
    else:
        return text
    # Tokenize a same-length shadow, then restore every NBSP inside
    # literal strings and comments before checking actual syntax.
    candidate = text.replace("\u00a0", " ")
    original = text.split("\n")
    lines = [list(line) for line in candidate.split("\n")]
    try:
        for token in tokenize.generate_tokens(io.StringIO(candidate).readline):
            if token.type not in {tokenize.STRING, tokenize.COMMENT} and not tokenize.tok_name[token.type].endswith("STRING_MIDDLE"):
                continue
            start_line, start_col = token.start
            end_line, end_col = token.end
            if start_line != end_line:
                return text
            for col in range(start_col, end_col):
                if original[start_line - 1][col] == "\u00a0":
                    lines[start_line - 1][col] = "\u00a0"
        lines = ["".join(line) for line in lines]
        repaired = "\n".join(lines)
        parsed = ast.parse(repaired)
        trimmed = "\n".join(line.rstrip(" \t") for line in lines)
        if ast.dump(parsed) == ast.dump(ast.parse(trimmed)):
            return trimmed
        return repaired
    except (SyntaxError, ValueError, RecursionError, tokenize.TokenError):
        return text


def _modular_code_parts(node) -> tuple[str, str, str] | None:
    """Read the separate language label and code content of Modular's Webflow component."""
    def tokens(ch):
        return set((ch.attrs.get("class") or "").split())

    if node.tag != "div" or "code-container" not in tokens(node):
        return None
    children = [ch for ch in node.children if isinstance(ch, _Node)
                and not (ch.tag == "style" and ch.skip)
                and not (ch.tag == "div" and ch.attrs == {"data-rt-embed-type": "true"}
                         and all(isinstance(c, str) and not c.strip() for c in ch.children))]
    labels = [ch for ch in children if ch.tag == "span" and "label" in tokens(ch)]
    code = [ch for ch in children if ch.tag == "div" and "code" in tokens(ch)]
    shiki_content = None
    if not code:
        # The newer Webflow component uses a Shiki pre within language-*,
        # without the legacy `code` class. Only accept the exact structure.
        for child in children:
            if child.tag != "div" or not any(t.startswith("language-") for t in tokens(child)):
                continue
            parts = [c for c in child.children if not isinstance(c, str) or c.strip()]
            if len(parts) != 1 or not isinstance(parts[0], _Node) or parts[0].tag != "pre" or "shiki" not in tokens(parts[0]):
                continue
            inner = [c for c in parts[0].children if not isinstance(c, str) or c.strip()]
            if len(inner) == 1 and isinstance(inner[0], _Node) and inner[0].tag == "code" and "no-highlight" in tokens(inner[0]):
                code.append(child)
                shiki_content = inner[0]
    if (len(labels) != 1 or len(code) != 1
            or any(n not in labels and n not in code and n.tag != "button" for n in children)
            or any(isinstance(txt, str) and txt.strip() not in {"", "Copy"} for txt in node.children)):
        return None
    marker = _text_of(labels[0]).strip()
    langs = sorted(t.removeprefix("language-") for t in tokens(code[0]) if t.startswith("language-"))
    if len(langs) != 1:
        return None
    # Bash examples are sometimes tagged plaintext, despite the site's Bash label.
    lang = marker.lower() if langs[0] == "plaintext" else langs[0]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_+.#-]*", lang):
        return None
    # Shiki wrapper indentation is HTML formatting, not part of the code.
    text = _text_of(shiki_content if shiki_content is not None else code[0]).strip("\n")
    # Claude Code terminal transcript snapshots contain column-fill padding.
    # Do not trim arbitrary source code, shell commands, or string literals.
    if lang == "bash" and text.startswith("⏺ ") and "⎿" in text:
        text = "\n".join(line.rstrip(" \t") for line in text.split("\n"))
    if lang.lower() == "python":
        text = _normalize_modular_python_whitespace(text)
    # Legacy Webflow code uses NBSP in indentation. For JSON only, prove
    # this is formatting via a parse failure followed by a valid parse;
    # do not touch NBSP inside quoted strings or arbitrary code examples.
    if lang.lower() == "json" and "\u00a0" in text:
        try:
            json.loads(text)
        except ValueError:
            normalized = re.sub(r"(?m)^[ \t\u00a0]+", lambda m: m[0].replace("\u00a0", " "), text)
            try:
                json.loads(normalized)
            except ValueError:
                pass
            else:
                text = normalized
    return (marker, lang, text) if text.strip() else None


def _modular_numbered_pr_links(main) -> None:
    """Normalize the newsletter's exact contributor/ordinal PR link rows."""
    for item in _iter_nodes(main):
        if item.tag != "li" or item.skip:
            continue
        parts = [c for c in item.children if not isinstance(c, _Node) or not c.skip]
        links = [c for c in parts if isinstance(c, _Node)]
        if (len(links) < 2 or any(c.tag != "a" for c in links)
                or any(isinstance(c, str) and re.search(r"[^\s\[\]\u200d\u200b]", c) for c in parts)):
            continue
        profile = urlsplit(links[0].attrs.get("href") or "")
        if (profile.scheme != "https" or profile.netloc != "github.com"
                or not re.fullmatch(r"[A-Za-z0-9-]+", _text_of(links[0]).strip())
                or not (re.fullmatch(r"/[A-Za-z0-9-]+", profile.path)
                        or re.fullmatch(r"/(?:modular/modular|modular/mojo|modularml/mojo|modular/max|modularml/max)/(?:pulls|issues)", profile.path))):
            continue
        labels = [re.fullmatch(r"\[?([1-9][0-9]*)\]?", _text_of(c).strip()) for c in links[1:]]
        if (any(not m or int(m[1]) != i for i, m in enumerate(labels, 1))
                or any(not re.fullmatch(r"https://github\.com/(?:modular/modular|modular/mojo|modularml/mojo|modular/max|modularml/max)/pull/[1-9][0-9]*", c.attrs.get("href") or "") for c in links[1:])):
            continue
        item.children = [links[0]]
        for i, link in enumerate(links[1:], 1):
            link.children = [str(i)]
            item.children.extend([" ", link])


def _modular_video_reference(node) -> str | None:
    """Retain the original video link, not third-party embedded playback."""
    if node.tag == "video" and "controls" in node.attrs and not ({"autoplay", "loop"} & node.attrs.keys()):
        # Some migrated articles put a YouTube share URL directly in a video
        # src. It is a reference, not a playable media resource.
        url = urlsplit(node.attrs.get("src") or "")
        if url.scheme == "https" and url.netloc == "youtu.be" and (match := re.fullmatch(r"/([A-Za-z0-9_-]{11})", url.path)):
            return "[Watch the original video on YouTube](https://www.youtube.com/watch?v=" + match[1] + ")"
    classes = set((node.attrs.get("class") or "").split())
    if node.tag != "div" or not ({"w-embed", "w-iframe"} <= classes or "video-wrapper" in classes):
        return None
    parts = [c for c in node.children if not isinstance(c, str) or c.strip()]
    if len(parts) != 1 or not isinstance(parts[0], _Node) or parts[0].tag != "iframe":
        return None
    frame = parts[0]
    if "allowfullscreen" not in frame.attrs:
        return None
    url = urlsplit(frame.attrs.get("src") or "")
    if url.scheme != "https" or url.netloc not in {"www.youtube.com", "www.youtube-nocookie.com"}:
        return None
    if match := re.fullmatch(r"/embed/([A-Za-z0-9_-]{11})", url.path):
        return "[Watch the original video on YouTube](https://www.youtube.com/watch?v=" + match[1] + ")"
    return None


def _modular_code_widget(node) -> str | None:
    parts = _modular_code_parts(node)
    return _fenced_code(parts[2], parts[1]) if parts else None


def _collapse_theme_image_pairs(content) -> None:
    """A static archive needs only the light asset of explicit complementary theme images."""
    for parent in _iter_nodes(content):
        if parent.tag != "div" or "images" not in (parent.attrs.get("class") or "").split():
            continue
        children = [c for c in parent.children if not (isinstance(c, str) and not c.strip())]
        if len(children) != 2 or any(not isinstance(c, _Node) or c.tag != "img" or c.skip
                                      for c in children):
            continue
        dark, light = [], []
        for image in children:
            tokens = set((image.attrs.get("class") or "").split())
            if "not-dark:hidden" in tokens and "dark:hidden" not in tokens:
                dark.append(image)
            elif "dark:hidden" in tokens and "not-dark:hidden" not in tokens:
                light.append(image)
        if len(dark) != 1 or len(light) != 1:
            continue
        if not _image_md(light[0]):
            continue
        dark[0].skip = True


_NEXT_FLIGHT_PUSH = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')


def _next_flight_text(html: str) -> str:
    """把 Next.js App Router 的 RSC 分片拼回一段文本；不是这种站返回空串。"""
    chunks = _NEXT_FLIGHT_PUSH.findall(html or "")
    if not chunks:
        return ""
    parts = []
    for chunk in chunks:
        try:
            parts.append(json.loads(chunk))
        except ValueError:
            continue
    return "".join(parts)


def _cerebras_interactive_figure(node, source_url):
    """Render authored figure semantics, not controls or animated matrix cells."""
    if "cb-fig" not in (node.attrs.get("class") or "").split():
        return None

    def has(n, name):
        return name in (n.attrs.get("class") or "").split()

    def text(n, skipped=False):
        return " ".join(_text_of(n, skipped).split())

    descendants = list(_iter_nodes(node))
    lines = []
    for prefix, header in (("ps", "Provider | Output tokens/s"), ("mb", "Processor and memory tier | Peak TB/s")):
        rows = [n for n in descendants if has(n, prefix + "-row")]
        if not rows:
            continue
        values = []
        for row in rows:
            providers = [n for n in _iter_nodes(row) if has(n, prefix + "-provider")]
            nums = [n for n in _iter_nodes(row) if has(n, prefix + "-value")]
            if len(providers) != 1 or len(nums) != 1:
                break
            label, value = text(providers[0]), text(nums[0])
            m = re.fullmatch(r"([0-9][0-9,.]*) (?:output tokens|terabytes) per second", value)
            if not label or not m:
                break
            links = [n.attrs.get("href", "") for n in _iter_nodes(providers[0]) if n.tag == "a"]
            # Some rows keep source links in a sibling anchor; preserve the real
            # URL only if there is exactly one link in that row.
            links = links or [n.attrs.get("href", "") for n in _iter_nodes(row) if n.tag == "a"]
            if len(links) == 1 and urlsplit(links[0]).scheme in {"http", "https"}:
                label = f"[{label}]({links[0]})"
            values.append((label.replace("|","\\|"), m[1]))
        else:
            title = " · ".join(text(n) for n in descendants if has(n, prefix + "-title") or has(n, prefix + "-workload"))
            if title:
                lines.append("**" + title + "**")
            lines.append("| " + header + " |\n| --- | ---: |\n" +
                         "\n".join(f"| {label} | {value} |" for label, value in values))
            for n in descendants:
                if has(n, prefix + "-note") and text(n):
                    lines.append(text(n))
                if has(n, prefix + "-foot") and text(n):
                    lines.append(_inline(n).strip())
            sources = []
            for n in descendants:
                if n.tag != "a" or not text(n):
                    continue
                href = n.attrs.get("href", "")
                if urlsplit(href).scheme in {"http", "https"}:
                    link = f"[{text(n).rstrip(' ↗')}]({href})"
                    if link not in sources and not any(href in line for line in lines):
                        sources.append(link)
            if sources:
                lines.append("Sources: " + " · ".join(sources))
            return "\n\n".join(lines)

    # SVG captions and meaningful accessibility descriptions are authored
    # representations of the figure; labels of buttons, meters, grid cells,
    # slider marks and raw line numbers are not standalone article prose.
    descriptions = []
    for n in descendants:
        value = ""
        if n.tag in {"title", "desc"}:
            value = text(n, True)
        elif n.tag in {"section", "fieldset"} or n.attrs.get("role") == "img":
            value = n.attrs.get("aria-label", "").strip()
        elif n.tag == "p" and not n.skip:
            value = text(n)
        elif any(c in {"ai-accessible", "ma-sr", "mm-sr", "ms-sr"} for c in (n.attrs.get("class") or "").split()):
            value = text(n)
            # These are instructions for interacting with a matrix widget,
            # not part of the operation's explanatory accessible description.
            value = re.split(r"(?<=[.!?]) (?:Hover or tap|Use arrow keys)", value, maxsplit=1)[0]
        value = re.sub(r"^Processing element [0-9]+:", "Processing elements:", value)
        value = re.split(r"(?<=[.!?]) Use arrow keys", value, maxsplit=1)[0]
        if value and value not in descriptions and len(value) <= 1800:
            descriptions.append(value)
    # A page can contain repeated DOM representations of one interactive state.
    # Keep unique textual descriptions; do not execute the original script.
    if descriptions:
        return "**Interactive illustration**\n\n" + "\n".join("- " + d for d in descriptions) + "\n\n[View the original interactive figure](" + source_url + ")"
    return "[View the original interactive figure](" + source_url + ")"


def _cerebras_series_links(root):
    """Keep article-series destinations, not repeated carousel images or labels."""
    for node in list(_iter_nodes(root)):
        if (node.skip or node.tag != "div" or
                not {"cursor-grab", "active:cursor-grabbing"} <= set((node.attrs.get("class") or "").split())):
            continue
        anchors = [n for n in _iter_nodes(node) if n.tag == "a" and not n.skip]
        if len(anchors) < 2:
            continue
        links = []
        for anchor in anchors:
            href = anchor.attrs.get("href", "")
            u = urlsplit(href)
            headings = [n for n in _iter_nodes(anchor) if n.tag == "h3"]
            if (u.hostname not in {"cerebras.ai", "www.cerebras.ai", None}
                    or not re.fullmatch(r"/(?:moe-guide|blog/moe-guide-[a-z-]+)", u.path)
                    or len(headings) != 1 or not _text_of(headings[0]).strip()):
                break
            links.append((href, _text_of(headings[0]).strip()))
        else:
            inside = set(_iter_nodes(node))
            outside_paths = {urlsplit(n.attrs.get("href", "")).path
                             for n in _iter_nodes(root) if n.tag == "a" and n not in inside and not n.skip
                             and urlsplit(n.attrs.get("href", "")).hostname in {"cerebras.ai", "www.cerebras.ai", None}}
            children = []
            for href, label in links:
                if urlsplit(href).path in outside_paths:
                    continue
                a = _Node("a", {"href": href})
                a.children = [label]
                if children:
                    children.append(" | ")
                children.append(a)
            node.tag, node.attrs, node.children = "p", {}, children


def _cerebras_restore_pending_blocks(root, html):
    """Restore failed SSR widgets only from a matching article-body Flight array.

    The original CMS prose and all placeholder positions must match, not merely
    a nearby title or a global list of assets. Hydrated content is left alone.
    """
    flight = _next_flight_text(html)
    if not flight or 'data-dgst=""' not in html:
        return
    decoder = json.JSONDecoder()
    candidates = []
    for m in re.finditer(r'"blocks"\s*:\s*\[(?=\{)', flight):
        try:
            value, _ = decoder.raw_decode(flight, m.end() - 1)
        except ValueError:
            continue
        if (isinstance(value, list) and value and
                all(isinstance(item, dict) for item in value)):
            candidates.append(value)

    def resolve(value):
        if not isinstance(value, str):
            return None
        if not re.fullmatch(r"\$[0-9a-f]+", value):
            return value
        matches = list(re.finditer(r"(?<![0-9a-f])" + re.escape(value[1:]) + r":T([0-9a-f]+),", flight))
        if len(matches) != 1:
            return None
        m = matches[0]
        try:
            return flight[m.end():].encode("utf-8")[:int(m[1], 16)].decode("utf-8")
        except (ValueError, UnicodeError):
            return None

    def pending(node):
        return node.tag == "template" and node.attrs.get("data-dgst") == ""

    def normalize(text):
        return re.sub(r"\s+", "", text)

    def dom_segments(node):
        segments = [""]
        placeholders = []
        def visit(n):
            for c in n.children:
                if isinstance(c, str):
                    segments[-1] += c
                elif pending(c):
                    placeholders.append(c)
                    segments.append("")
                elif not c.skip:
                    visit(c)
        visit(node)
        return segments, placeholders

    def formula(value, display=False):
        raw = resolve(value)
        if raw is None:
            return None
        raw = raw.strip()
        # Sanity's author sometimes included a triple-dollar typo at the
        # beginning; keep the formula itself and one display delimiter.
        if re.fullmatch(r"[$]{2,3}[\s\S]+?[$][$]", raw):
            raw = re.sub(r"^[$]{2,3}\s*|\s*[$][$]$", "", raw).strip()
        if not raw or len(raw) > 4096 or "$" in raw:
            return None
        math = _Node("math", {"display": "block"} if display else {})
        annotation = _Node("annotation", {"encoding": "application/x-tex"})
        annotation.children = [raw]
        math.children = [annotation]
        return math

    def replacement(item):
        kind = item.get("_type")
        if kind == "latex":
            return formula(item.get("body"), True)
        if kind == "codeDisplay":
            code = resolve(item.get("code"))
            if not code or len(code) > 100000:
                return None
            node = _Node("pre")
            node.children = [code]
            return node
        if kind == "imageBlock":
            img = item.get("image")
            asset = img.get("asset") if isinstance(img, dict) else None
            if not isinstance(asset, dict) or asset.get("_type") != "sanity.imageAsset":
                return None
            m = re.fullmatch(r"image-([0-9a-f]{40}-[1-9][0-9]*x[1-9][0-9]*)-(png|jpg|jpeg|svg|webp|gif)", str(asset.get("_id", "")))
            if not m or "https://cdn.sanity.io/images/e4qjo92p/production/" not in html:
                return None
            src = "https://cdn.sanity.io/images/e4qjo92p/production/" + m[1] + "." + m[2]
            alt = img.get("altText") or asset.get("altText") or ""
            if not isinstance(alt, str):
                return None
            figure = _Node("figure")
            figure.children = [_Node("img", {"src": src, "alt": alt})]
            caption = item.get("caption")
            if isinstance(caption, str) and caption.strip():
                p = _Node("p")
                p.children = [caption]
                figure.children.append(p)
            return figure
        return None

    def plan(items, nodes):
        if len(items) != len(nodes):
            return None
        patches = []
        for item, node in zip(items, nodes):
            if item.get("_type") == "block":
                parts = [""]
                maths = []
                for child in item.get("children") or []:
                    if child.get("_type") == "span":
                        value = resolve(child.get("text"))
                        if value is None:
                            return None
                        parts[-1] += value
                    elif child.get("_type") == "latex":
                        new = formula(child.get("body"))
                        if new is None:
                            return None
                        maths.append(new)
                        parts.append("")
                    else:
                        return None
                segments, placeholders = dom_segments(node)
                if ([normalize(x) for x in parts] != [normalize(x) for x in segments] or
                        len(maths) != len(placeholders)):
                    return None
                patches.extend(zip(placeholders, maths))
            elif pending(node):
                new = replacement(item)
                if new is None:
                    return None
                patches.append((node, new))
            elif item.get("_type") == "buttonsBlock" and node.tag == "div":
                # The buttons are already rendered; no replacement required.
                continue
            else:
                return None
        return patches

    for container in list(_iter_nodes(root)):
        if (container.tag != "div" or container.skip or
                not {"[&>*:first-child]:mt-0", "[&>*:last-child]:mb-0"} <=
                set((container.attrs.get("class") or "").split())):
            continue
        nodes = []
        for child in container.children:
            if isinstance(child, _Node):
                if child.tag in ("ul", "ol"):
                    nodes.extend(c for c in child.children if isinstance(c, _Node) and c.tag == "li")
                else:
                    nodes.append(child)
        if not any(pending(n) or any(pending(c) for c in _iter_nodes(n)) for n in nodes):
            continue
        plans = [p for items in candidates if (p := plan(items, nodes))]
        if len(plans) != 1:
            continue
        for old, new in plans[0]:
            old.tag, old.attrs, old.children, old.skip = new.tag, new.attrs, new.children, False


def _kimi_structured_code_blocks(flight: str, kinds: set[str]) -> list[tuple[int, str, object]]:
    """Read explicit structured code props, resolving only exact Flight text references."""
    out = []
    seen = set()
    marker = r'"node":(\{"type":"element","tagName":"code","properties":\{"className":\["language-([^"]+)"\]\})'
    decoder = json.JSONDecoder()
    for m in re.finditer(marker, flight):
        kind = m[2]
        if kind not in kinds:
            continue
        try:
            node, _ = decoder.raw_decode(flight, m.start(1))
            value = node["children"][0]["value"]
            if re.fullmatch(r"\$[0-9a-f]+", value):
                loc = re.search(r"(?<![0-9a-f])" + re.escape(value[1:]) + r":T([0-9a-f]+),", flight)
                if not loc:
                    continue
                value = flight[loc.end():].encode("utf-8")[:int(loc[1], 16)].decode("utf-8")
            data = json.loads(value)
            position = node["position"]["start"]["line"]
            key = (position, kind)
            if key not in seen:
                seen.add(key)
                out.append((position, kind, data))
        except (KeyError, IndexError, TypeError, ValueError, UnicodeError):
            continue
    return sorted(out, key=lambda b: b[0])


def _kimi_article_media_groups(flight: str) -> list[dict]:
    """Read explicitly typed official article media, not arbitrary URLs or JavaScript."""
    groups = []
    seen = set()
    for position, kind, data in _kimi_structured_code_blocks(flight, {"videoList", "codeDemo", "chatExamples", "singleChat", "chatCompare"}):
        try:
            if kind in {"chatExamples", "singleChat", "chatCompare"}:
                if not isinstance(data, dict) or not isinstance(data.get("src"), str):
                    continue
                items = [{"type": "example", "url": data["src"], "title": "Original example data"}]
                group = {"title": "", "caption": ""}
            elif isinstance(data, dict):
                items = data["list"]
                group = {k: data.get(k, "") for k in ("title", "caption")}
            elif kind == "codeDemo" and isinstance(data, list):
                items = data
                group = {"title": "", "caption": ""}
            else:
                continue
            accepted = []
            for item in items:
                media_kind = item.get("type")
                if media_kind not in {"video", "pdf", "html", "example"}:
                    continue
                url = item.get("url") or item.get("result") or ""
                parsed = urlsplit(url)
                file_asset = (parsed.hostname == "kimi-file.kimi.ai" and
                              parsed.path.startswith("/prod-chat-kimi/kfs/"))
                typed_cdn = (parsed.hostname in {"statics.kimi.ai", "kimi-img.kimi.ai"} and
                             parsed.path.lower().endswith({"video": ".mp4", "pdf": ".pdf", "html": ".html", "example": ".json"}[media_kind]))
                if parsed.scheme != "https" or not (file_asset or typed_cdn) or url in seen:
                    continue
                seen.add(url)
                accepted.append({"type": media_kind, "url": url, **{k: item.get(k, "") for k in
                                ("title", "desc", "caption", "disclaimer", "intro")}})
            if accepted:
                group["items"] = accepted
                group["line"] = position
                groups.append(group)
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return groups


def _kimi_cell(value):
    if value is None:
        return "—"
    return " ".join(str(value).split()).replace("|", r"\|") or "—"


def _kimi_score_table(rows, *, chinese=False) -> str:
    """Preserve source row labels, settings, missing data, values and footnote markers."""
    if not isinstance(rows, list) or not rows:
        return ""
    models = list(dict.fromkeys(str(s["model"]) for r in rows for s in r.get("scores", [])
                               if isinstance(s, dict) and s.get("model")))
    if not models:
        return ""
    header = (["类别", "基准", "指标/设置"] if chinese else ["Category", "Benchmark", "Metric / setup"]) + [_kimi_cell(m) for m in models]
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
    for row in rows:
        if not row.get("benchmark"):
            return ""
        score = {}
        for entry in row.get("scores", []):
            if entry.get("model") in score:
                return ""  # ambiguous duplicate model on one row
            value = _kimi_cell(entry.get("value"))
            footnote = str(entry.get("footnote") or "").strip()
            if footnote:
                value += " " + _kimi_cell(footnote)
            score[str(entry["model"])] = value
        setup = " · ".join(str(row[k]) for k in ("metric", "comment") if row.get(k))
        if row.get("shot") is not None:
            setup += (" · " if setup else "") + f"{row['shot']}-shot"
        category = row.get("type") or ""
        if chinese:
            category = {"Overall results":"总体结果","Reasoning Tasks":"推理任务","Coding Tasks":"编程任务",
                        "Agentic Tasks":"智能体任务","General Tasks":"通用任务","Closed":"闭源","Open":"开放权重",
                        "Coding":"编程","Agentic":"智能体","Reasoning & Knowledge":"推理与知识",
                        "Visual Reasoning":"视觉推理"}.get(category, category)
        out.append("| " + " | ".join([_kimi_cell(category), _kimi_cell(row["benchmark"]), _kimi_cell(setup),
                                      *[score.get(m, "—") for m in models]]) + " |")
    return "\n".join(out)


def _kimi_benchmark_sections(flight: str, *, chinese=False) -> list[str]:
    """Extract source benchmark matrices and labelled cost/score points; no inferred values."""
    out = []
    allowed = {"benchmarkTable", "k2BenchmarkTable", "benchmarkTabs", "benchmarkSheet", "benchmarkChart"}
    for _, kind, data in _kimi_structured_code_blocks(flight, allowed):
        try:
            if not isinstance(data, dict):
                continue
            if kind in {"benchmarkTable", "k2BenchmarkTable"}:
                if table := _kimi_score_table(data.get("data"), chinese=chinese):
                    out.append(table)
            elif kind == "benchmarkTabs":
                for tab in data.get("tabs", []):
                    if table := _kimi_score_table(tab.get("table", {}).get("data"), chinese=chinese):
                        out.append(f"### {_kimi_cell(tab['title'])}")
                        if tab.get("intro") and not chinese:
                            out.append(str(tab["intro"]))
                        out.append(table)
            elif kind == "benchmarkSheet":
                columns = data["columns"]
                rows = data["rows"]
                heads = ["Benchmark" if not chinese else "基准", *[_kimi_cell(c["label"]) for c in columns]]
                lines = ["| " + " | ".join(heads) + " |", "| " + " | ".join(["---"] * len(heads)) + " |"]
                for r in rows:
                    if r.get("type") == "section":
                        continue
                    cells = []
                    for c in columns:
                        val = r.get("values", {}).get(c["key"])
                        cells.append(_kimi_cell(val.get("value") if isinstance(val, dict) else val))
                    lines.append("| " + " | ".join([_kimi_cell(r["label"]), *cells]) + " |")
                if len(lines) > 2:
                    out.append("\n".join(lines))
            elif kind == "benchmarkChart":
                for chart in data.get("charts", []):
                    if chart.get("variant") != "pareto":
                        continue
                    rows = []
                    for series in chart.get("series", []):
                        points = series.get("points", [])
                        labels = series.get("pointLabels") or ["—"] * len(points)
                        if len(labels) != len(points) or any(len(p) != 2 for p in points):
                            rows = []
                            break
                        rows.extend([[_kimi_cell(series["name"]), _kimi_cell(label), _kimi_cell(p[0]), _kimi_cell(p[1])]
                                     for label, p in zip(labels, points)])
                    if rows:
                        heads = ["Model", "Setting", chart["xAxisLabel"], chart["yAxisLabel"]]
                        if chinese:
                            heads = ["模型", "设置", chart["xAxisLabel"], chart["yAxisLabel"]]
                        lines = ["| " + " | ".join(heads) + " |", "| " + " | ".join(["---"] * 4) + " |"]
                        lines.extend("| " + " | ".join(r) + " |" for r in rows)
                        out.extend([f"### {chart['title']}", "\n".join(lines), *chart.get("sourceLines", [])])
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return out


def _kimi_chart_sections(flight: str, *, chinese=False) -> list[str]:
    """Recover source-labelled chart values not fully duplicated by a benchmark table."""
    def norm(value):
        return re.sub(r"[^a-z0-9]+", "", str(value).lower())
    def number(value):
        try:
            return float(str(value).rstrip("%*"))
        except (ValueError, TypeError):
            return None
    def key(a, b, value):
        return norm(a), norm(b), number(value)
    covered = set()
    for _, kind, data in _kimi_structured_code_blocks(flight, {"benchmarkTable", "k2BenchmarkTable", "benchmarkTabs"}):
        if not isinstance(data, dict):
            continue
        matrices = [data.get("data", [])] if kind != "benchmarkTabs" else [
            t.get("table", {}).get("data", []) for t in data.get("tabs", [])]
        for matrix in matrices:
            for row in matrix:
                for score in row.get("scores", []):
                    if number(score.get("value")) is not None:
                        covered.add(key(row.get("benchmark"), score.get("model"), score["value"]))
                        # Some tables put models on rows and benchmark tasks in columns.
                        covered.add(key(score.get("model"), row.get("benchmark"), score["value"]))
    out = []
    for _, kind, data in _kimi_structured_code_blocks(flight, {"chartCompare", "k2ChartCompare"}):
        if not isinstance(data, dict):
            continue
        source = data.get("compareData", data)
        groups = [(name, group) for name, group in source.items() if isinstance(group, list)
                  and name not in {"descriptions", "stackBar"}]
        if isinstance(data.get("stackBar"), list):
            groups.append(("Additional comparison", data["stackBar"]))
        for group, charts in groups:
            rows = []
            for chart in charts:
                if not isinstance(chart, dict) or not chart.get("name") or not isinstance(chart.get("data"), list):
                    continue
                pts = chart["data"]
                if not pts or any(not isinstance(pt, dict) or not pt.get("name") or "value" not in pt for pt in pts):
                    continue
                # Require all points to match the exact normalized task, model and value.
                if all(number(pt["value"]) is not None and key(chart["name"], pt["name"], pt["value"]) in covered
                       for pt in pts):
                    continue
                rows.extend([[_kimi_cell(chart["name"]), _kimi_cell(pt["name"]), _kimi_cell(pt["value"])] for pt in pts])
            if rows:
                heads = ["评测", "模型", "得分"] if chinese else ["Benchmark", "Model", "Score"]
                table = ["| " + " | ".join(heads) + " |", "| --- | --- | --- |"]
                table.extend("| " + " | ".join(r) + " |" for r in rows)
                if group != "all":
                    out.append("### " + _kimi_cell(group))
                out.append("\n".join(table))
        if data.get("descriptions"):
            out.extend(str(t) for t in data["descriptions"] if isinstance(t, str))
    return out


def _kimi_media_markdown(groups: list[dict], current: str) -> str:
    """Keep source captions and direct non-autoplay links; omit player chrome."""
    out = []
    for group in groups:
        links = []
        for item in group["items"]:
            if item["url"] in current:
                continue
            title = item["desc"] or item["title"] or ({"video": "Watch the original video", "pdf": "View the original PDF", "html": "Open original demo", "example": "Original example data"}[item["type"]])
            title = str(title).replace("[", r"\[").replace("]", r"\]")
            links.append(f"[{title}]({item['url']})")
            for key in ("caption", "intro", "disclaimer"):
                if item[key]:
                    # Inline HTML formatting is source presentation, not executable content.
                    links.append(re.sub(r"</?strong>", "", str(item[key])))
        if links:
            out.extend([str(group[k]) for k in ("title", "caption") if group[k]])
            out.extend(links)
    return "\n\n".join(["## Original media", *out]) if out else ""


def _kimi_testimonial_attributions(markdown: str, flight: str) -> str:
    """Recover omitted speaker credits only when the exact source quote and logo match."""
    paragraphs = markdown.split("\n\n")
    for _, _, data in _kimi_structured_code_blocks(flight, {"testimonialCarousel"}):
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            continue
        found = []
        for item in data["items"]:
            if not isinstance(item, dict):
                continue
            logo, url, quote = (item.get(k) for k in ("logo", "url", "quote"))
            if not all(isinstance(v, str) and v for v in (logo, url, quote)):
                continue
            for i in range(len(paragraphs) - 1):
                if f"]({logo})]({url})" not in paragraphs[i]:
                    continue
                # Bold highlights are presentation, not different quotation text.
                if " ".join(paragraphs[i + 1].replace("**", "").split()) != " ".join(quote.split()):
                    continue
                name = item.get("author") or ""
                role = item.get("role") or ""
                if not isinstance(name, str) or not isinstance(role, str):
                    break
                credit = "— " + ", ".join(v for v in (name, role) if v)
                if name or role:
                    if i + 2 == len(paragraphs) or paragraphs[i + 2] != credit:
                        found.append((i + 2, credit))
                break
        # Remove only the explicit carousel page indicator immediately after the last verified quote.
        if found and len(found) == len(data["items"]):
            end = max(i for i, _ in found)
            if end < len(paragraphs) and re.fullmatch(r"\d{2} / \d{2}", paragraphs[end]):
                paragraphs.pop(end)
        for i, credit in sorted(found, reverse=True):
            paragraphs.insert(i, credit)
    return "\n\n".join(paragraphs)


def _kimi_dedup_identical_images(markdown: str) -> str:
    """Strip an adjacent empty-alt duplicate of the exact same source image."""
    return re.sub(r"(!\[[^\]]*\]\((https?://[^)]+)\))[ \t]*!\[\]\(\2\)", r"\1", markdown)


def _kimi_iframe_tabs_markdown(flight: str, current: str) -> str:
    """Preserve typed demo panels as direct links with their source captions."""
    out = []
    seen = set()
    labels = {"iframe": "Open original interactive demo", "video": "Watch original video",
              "pptx": "View original presentation", "pdf": "View original PDF",
              "download": "Download original file"}
    for _, _, data in _kimi_structured_code_blocks(flight, {"blogIframeTabs"}):
        if not isinstance(data, dict) or not isinstance(data.get("tabs"), list):
            continue
        for tab in data["tabs"]:
            if not isinstance(tab, dict):
                continue
            refs = [(tab.get("type") or "iframe", tab.get("url")), ("video", tab.get("videoUrl"))]
            panels = tab.get("panels")
            if isinstance(panels, list):
                refs.extend((p.get("type"), p.get("src")) for p in panels if isinstance(p, dict))
            cta = tab.get("cta")
            if isinstance(cta, dict):
                refs.append(("download", cta.get("url")))
            links = []
            for kind, url in refs:
                if kind not in labels or not isinstance(url, str) or url in seen or url in current:
                    continue
                try:
                    parsed = urlsplit(url)
                    host = parsed.hostname or ""
                    port = parsed.port
                except ValueError:
                    continue
                if parsed.scheme != "https" or parsed.username or parsed.password or port:
                    continue
                file_asset = host == "kimi-file.kimi.ai" and parsed.path.startswith("/prod-chat-kimi/kfs/")
                cdn = host in {"statics.kimi.ai", "kimi-img.kimi.ai"}
                extension = {"video": (".mp4",), "pptx": (".pptx",), "pdf": (".pdf",),
                             "download": (".xlsx", ".pptx", ".pdf", ".zip", ".docx")}.get(kind, ())
                typed = cdn and bool(extension) and parsed.path.lower().endswith(extension)
                demo = kind == "iframe" and host.endswith(".ok.kimi.link")
                if not (file_asset or typed or demo):
                    continue
                seen.add(url)
                links.append(f"[{labels[kind]}]({url})")
            if links:
                title = tab.get("captionTitle") or tab.get("title") or tab.get("label")
                if isinstance(title, str) and title:
                    out.append("**" + title + "**")
                desc = tab.get("captionDescription")
                if isinstance(desc, str) and desc:
                    out.append(desc)
                out.extend(links)
    return "\n\n".join(["## Original interactive examples", *out]) if out else ""


def _kimi_kvv_tabs(markdown: str, flight: str) -> str:
    """Keep the two exact benchmark tabs, including the unmounted non-thinking table."""
    matches = list(re.finditer(r'::: tab "(Think|Non-Think)"\s*```kvvTable\s*(\{.*?\})\s*```',
                               flight, re.S))
    if len(matches) != 2 or {m[1] for m in matches} != {"Think", "Non-Think"}:
        return markdown
    tables = {}
    header = ["| Benchmark | Metric | Temperature | TopP | MaxTokens | Kimi API |",
              "| --- | --- | --- | --- | --- | --- |"]
    for m in matches:
        try:
            obj = json.loads(m[2])
            rows = obj["data"]
            if not isinstance(rows, list) or not rows:
                return markdown
            values = []
            for item in rows:
                scores = item["scores"]
                if len(scores) != 1 or scores[0]["model"] != "Kimi API":
                    return markdown
                cells = [str(item[k]) for k in ("benchmark", "metric", "temperature", "top_p", "max_tokens")]
                cells.append(str(scores[0]["value"]))
                if any(not c or re.search(r"[|\n\r]", c) for c in cells):
                    return markdown
                values.append("| " + " | ".join(cells) + " |")
            tables[m[1]] = "\n".join(header + values)
        except (ValueError, KeyError, TypeError, IndexError):
            return markdown
    visible = tables["Think"].splitlines()
    active = "\n".join(visible[:2] + ["|  |  |  |  |  |  |"] + visible[2:])
    needle = "Think\n\nNon-Think\n\n" + active
    # Only replace the exact source-rendered active table, never a nearby table.
    if markdown.count(needle) != 1:
        return markdown
    return markdown.replace(needle, "### Think\n\n" + tables["Think"] +
                            "\n\n### Non-Think\n\n" + tables["Non-Think"], 1)


def _jina_news_card(node) -> str | None:
    """Render authored Ghost links and native videos without preview/player chrome."""
    if node.tag != "figure":
        return None
    classes = set((node.attrs.get("class") or "").split())
    if "kg-bookmark-card" in classes:
        links = [n for n in _iter_nodes(node) if n.tag == "a" and
                 "kg-bookmark-container" in (n.attrs.get("class") or "").split() and not n.skip]
        if len(links) != 1:
            return None
        target = links[0].attrs.get("href", "")
        if urlsplit(target).scheme not in {"https", "http"} or not urlsplit(target).netloc:
            return None
        def part(token):
            items = [n for n in _iter_nodes(links[0]) if token in (n.attrs.get("class") or "").split()
                     and not n.skip]
            return _text_of(items[0]).strip() if len(items) == 1 else ""
        title, desc = part("kg-bookmark-title"), part("kg-bookmark-description")
        if not title:
            return None
        title = title.replace("[", r"\[").replace("]", r"\]")
        captions = [_inline(n).strip() for n in _iter_nodes(node) if n.tag == "figcaption" and not n.skip]
        return "\n\n".join([f"[{title}]({target})", *([desc] if desc else []),
                            *[c for c in captions if c]])
    if "kg-video-card" in classes:
        videos = [n for n in _iter_nodes(node) if n.tag == "video" and not n.skip]
        if len(videos) != 1:
            return None
        url = videos[0].attrs.get("src", "")
        addr = urlsplit(url)
        if (addr.scheme != "https" or addr.hostname != "cms.jina.ai" or
                not addr.path.startswith("/content/media/") or
                not re.search(r"\.(?:mp4|webm|mov)$", addr.path, re.I)):
            return None
        captions = [_inline(n).strip() for n in _iter_nodes(node)
                    if n.tag == "figcaption" and not n.skip]
        return "\n\n".join([f"[Watch the original video]({url})", *[c for c in captions if c]])
    return None


def _poolside_visual_points(node) -> str | None:
    """Recover the publisher-provided accessible data points, not SVG pixel coordinates."""
    if node.tag != "figure" or not (set((node.attrs.get("class") or "").split()) &
                                    {"scatter-plot", "article-visual"}):
        return None
    svgs = [n for n in _iter_nodes(node) if n.tag == "svg" and n.attrs.get("role") == "img"]
    if len(svgs) != 1 or not svgs[0].attrs.get("aria-label"):
        return None
    rows = []
    for n in _iter_nodes(svgs[0]):
        if n.attrs.get("role") != "img":
            continue
        value = re.fullmatch(r"([^|]+?): (-?\d+(?:\.\d+)?) at (\d+(?:\.\d+)?[Bk]?)(?:, (thinking|no-thinking))?",
                             n.attrs.get("aria-label", ""))
        if not value:
            return None
        series, y, x, mode = value.groups()
        row = (series, y, x, mode or "")
        if row in rows:
            return None
        rows.append(row)
    if not rows:
        return None
    with_mode = any(r[3] for r in rows)
    if with_mode and not all(r[3] for r in rows):
        return None
    headings = ["Series", "Value (source label)", "Position (source label)"]
    if with_mode:
        headings.append("Mode")
    table = ["| " + " | ".join(headings) + " |",
             "| " + " | ".join(["---"] * len(headings)) + " |"]
    table.extend("| " + " | ".join(r if with_mode else r[:3]) + " |" for r in rows)
    captions = [_text_of(n).strip() for n in _iter_nodes(node) if n.tag == "figcaption" and not n.skip]
    return "\n\n".join([svgs[0].attrs["aria-label"], "\n".join(table), *[c for c in captions if c]])


def _poolside_eval_chart(node) -> str | None:
    """Use the publisher's accessible labels and print values, never animation placeholders."""
    if node.tag != "section" or "evals-item" not in (node.attrs.get("class") or "").split():
        return None
    headings = [n for n in _iter_nodes(node) if n.tag == "h3" and not n.skip]
    figures = [n for n in _iter_nodes(node) if n.attrs.get("role") == "figure" and
               "pooleval" in (n.attrs.get("class") or "").split()]
    if len(headings) != 1 or len(figures) != 1:
        return None
    rows = []
    for n in _iter_nodes(figures[0]):
        if n.tag != "button" or "pooleval__col" not in (n.attrs.get("class") or "").split():
            continue
        label = re.fullmatch(r"(.+): (-?\d+(?:\.\d+)?)(?:, highlighted)?", n.attrs.get("aria-label", ""))
        vals = [c.attrs["data-print-value"] for c in _iter_nodes(n) if "data-print-value" in c.attrs]
        if not label or n.attrs.get("data-tip") != label[1] or vals != [label[2]]:
            return None  # stacked/ambiguous or disagreeing values cannot be guessed
        name, value = label.groups()
        if "|" in name or any(name == row[0] for row in rows):
            return None
        rows.append((name, value))
    title = _text_of(headings[0]).strip()
    if not rows or not title:
        return None
    table = ["| Model | Score (%) |", "| --- | --- |"] + [f"| {n} | {v} |" for n, v in rows]
    return f"### {title}\n\n" + "\n".join(table)


def _poolside_footnotes(content, html: str, base_url: str) -> list[str]:
    """Rejoin actual numbered footnotes skipped with the page footer."""
    markers = {n.attrs.get("id", "").removeprefix("mark-"): n for n in _iter_nodes(content)
               if n.tag == "a" and not n.skip and n.attrs.get("aria-label") == "view footnote"
               and n.attrs.get("id", "").startswith("mark-")}
    if not markers:
        return []
    result = []
    refs = {}
    for raw in re.findall(r"<li\b[^>]*>.*?</li>", html, re.I | re.S):
        if not re.match(r'<li\b[^>]*class="[^"]*\bfootnote\b', raw, re.I):
            continue
        tree = _TreeBuilder()
        tree.feed(raw)
        _absolutize(tree.root, base_url)
        anchors = [n for n in _iter_nodes(tree.root) if n.tag == "a" and n.attrs.get("id") in markers]
        paras = [n for n in _iter_nodes(tree.root) if n.tag == "p" and not n.skip]
        if len(anchors) != 1 or not paras:
            continue
        link = anchors[0]
        key = link.attrs["id"]
        marker = markers[key]
        if (urlsplit(link.attrs.get("href", "")).fragment != "mark-" + key
                or urlsplit(marker.attrs.get("href", "")).fragment != key):
            continue
        number = re.fullmatch(r"\[(\d+)\]", _text_of(link).strip())
        text = " ".join(_inline(p).strip() for p in paras).strip()
        if not number or not text or key in refs:
            continue
        refs[key] = (number[1], text)
    for key, marker in markers.items():
        if key in refs:
            number, text = refs[key]
            marker.children = [number]
            result.append(f"{number}. {text}")
    return result


def _openai_resource_card(node) -> str | None:
    """Preserve the click target of an Academy resource card, not its layout."""
    if node.tag != "a" or node.attrs.get("target") != "_blank":
        return None
    href = node.attrs.get("href", "")
    if not re.fullmatch(r"https://[^\s<>\\()]+", href):
        return None
    if any(n is not node and n.tag in {"a", "img", "picture", "button"}
           and not n.skip for n in _iter_nodes(node)):
        return None
    blocks = []
    _blocks(node, blocks)
    if blocks and blocks[-1] == "(opens in a new window)":
        blocks.pop()
    if (len(blocks) != 3 or not re.fullmatch(r"#{2,6} .+", blocks[0])
            or blocks[2] not in {"Watch now", "Read whitepaper"}):
        return None
    return "\n\n".join((blocks[0], blocks[1], f"[{blocks[2]}]({href})"))


def _list_to_md(node, indent=0) -> list[str]:
    """Keep authored nested list boundaries instead of concatenating substeps."""
    ordered = node.tag == "ol"
    start = node.attrs.get("start") or "1"
    number = int(start) if re.fullmatch(r"[1-9][0-9]{0,8}", start) else 1
    items = []
    for li in node.children:
        if not isinstance(li, _Node) or li.tag != "li" or li.skip:
            continue
        nested = [c for c in li.children if isinstance(c, _Node) and not c.skip and c.tag in {"ul", "ol"}]
        code_blocks = [c for c in li.children if isinstance(c, _Node) and not c.skip and c.tag == "pre"]
        figures = [c for c in li.children if isinstance(c, _Node) and not c.skip
                   and c.tag == "figure" and any(n.tag == "img" and not n.skip for n in _iter_nodes(c))]
        structured = nested + code_blocks + figures
        lead = _Node("li")
        lead.children = [c for c in li.children if c not in structured]
        first = next((c for c in lead.children if not isinstance(c, str) or c.strip()), None)
        if (ordered and li.attrs.get("data-footnote") == str(number)
                and isinstance(first, _Node) and first.tag == "span"
                and any(c.endswith("_number") for c in first.attrs.get("class", "").split())
                and re.fullmatch(r"0*[1-9][0-9]*", _text_of(first).strip())
                and int(_text_of(first).strip()) == number):
            lead.children.remove(first)
        # A citation list may have a separate visible label (A, B, or 1).
        # Keep it distinct from the body, and only trust a matching citation ID.
        citation = re.fullmatch(r"citation-bottom-([A-Za-z]|[1-9][0-9]{0,8})", li.attrs.get("id") or "")
        citation_label = ""
        visible = [c for c in lead.children if not isinstance(c, str) or c.strip()]
        if (citation and ordered and not structured and len(visible) == 2
                and isinstance(first, _Node) and first.tag == "span"
                and _text_of(first).strip() == citation.group(1)
                and isinstance(visible[1], _Node) and visible[1].tag == "div"):
            lead.children.remove(first)
            citation_label = citation.group(1)
        text = _inline(lead).strip()
        marker = f"{number}. " if ordered else "- "
        if citation_label and citation_label != str(number):
            marker = f"- **{citation_label}.** "
        # A nested list may be followed by examples or prose in the same
        # authored list item. Keep those siblings after the nested steps.
        first_nested = next((i for i, c in enumerate(li.children) if c in nested), -1)
        tail = _Node("li")
        tail.children = [c for c in li.children[first_nested + 1:] if c not in nested] if first_nested >= 0 else []
        interleaved = bool(code_blocks or figures) or (first_nested >= 0 and bool(_inline(tail).strip()))
        if interleaved:
            offset = max(4, len(marker))
            fragments = []
            pending = []
            def flush():
                fragment = _Node("li")
                fragment.children = pending.copy()
                rendered = _inline(fragment).strip()
                if rendered:
                    fragments.append(("text", rendered))
                pending.clear()
            for child in li.children:
                if child is first and child not in lead.children:
                    continue
                if child in nested:
                    flush()
                    fragments.append(("list", child))
                elif child in code_blocks:
                    flush()
                    literal = _text_of(child).strip("\n")
                    if literal.strip():
                        fragments.append(("code", _fenced_code(literal)))
                elif child in figures:
                    flush()
                    figure_parts = []
                    _blocks(child, figure_parts)
                    fragments.append(("figure", "\n\n".join(figure_parts)))
                elif isinstance(child, _Node) and child.tag == "p":
                    flush()
                    pending.append(child)
                    flush()
                else:
                    pending.append(child)
            flush()
            started = False
            for kind, value in fragments:
                if kind == "list":
                    items.extend(_list_to_md(value, indent + (offset if started else 0)))
                elif kind in {"code", "figure"}:
                    if not started:
                        items.append(" " * indent + marker.rstrip())
                        started = True
                    items.append("")
                    items.extend(" " * (indent + offset) + line if line else "" for line in value.splitlines())
                elif not started:
                    first_line, *continuations = value.splitlines()
                    items.append(" " * indent + marker + first_line.rstrip())
                    items.extend(" " * (indent + offset) + line.strip() for line in continuations if line.strip())
                    started = True
                else:
                    items.append("")
                    items.extend(" " * (indent + offset) + line.strip() for line in value.splitlines() if line.strip())
        else:
            if text:
                items.append(" " * indent + marker + text)
            for child in nested:
                items.extend(_list_to_md(child, indent + (max(4, len(marker)) if text else 0)))
        number += 1
    return items


def _labeled_dash_paragraph(node) -> str | None:
    """Preserve a manually authored list in a paragraph before whitespace collapse.

    Require an explicit standalone bold heading and at least two
    physical lines starting with an en dash. Ordinary prose stays prose.
    """
    groups = [[]]
    for child in node.children:
        if isinstance(child, str):
            pieces = re.split(r"\r?\n[ \t]*–[ \t]+", child)
            groups[-1].append(pieces[0])
            for part in pieces[1:]:
                groups.append([part])
        else:
            groups[-1].append(child)
    if len(groups) < 3:
        return None

    def render(parts):
        fragment = _Node("p")
        fragment.children = parts
        return _inline(fragment).strip()

    lead = render(groups[0])
    if not re.fullmatch(r"\*\*[^*\n]{1,100}\*\*", lead):
        return None
    rows = [render(parts) for parts in groups[1:]]
    if not all(rows):
        return None
    return lead + "\n\n" + "\n".join("- " + row for row in rows)


def _grok_news_video_cards(main, html: str, base_url: str) -> None:
    """Restore the exact publisher clip from authored component props."""
    flight = _next_flight_text(html)
    candidates = []

    def publisher_media(raw: str, *, video: bool = False) -> str:
        """Resolve only the publisher's known CDNs or the same site's news assets."""
        if not isinstance(raw, str) or not raw:
            return ""
        base = urlsplit(base_url)
        resolved = urljoin(base_url, raw)
        parts = urlsplit(resolved)
        if parts.scheme != "https" or (video and not parts.path.endswith(".mp4")):
            return ""
        if parts.hostname in {"data.x.ai", "media.x.ai"}:
            return resolved
        if (base.hostname in {"grok.com", "www.grok.com"}
                and parts.netloc == base.netloc
                and parts.path.startswith("/grok-marketing-site/images/news/")
                and ".." not in parts.path.split("/")):
            return resolved
        return ""

    # The product site also serializes relative same-origin MP4 assets in Flight.
    # Match exact component labels below; do not infer a URL from a poster/name.
    src_prefix = r'(?:https://(?:media|data)\.x\.ai/|(?:https://(?:www\.)?grok\.com)?/grok-marketing-site/images/news/)'
    for match in re.finditer(r'\{"src":"' + src_prefix + r'[^"]+?\.mp4"', flight):
        try:
            record, _ = json.JSONDecoder().raw_decode(flight[match.start():])
        except ValueError:
            continue
        if isinstance(record, dict):
            candidates.append(record)
    # A carousel may label each clip by index instead of a title. Match
    # only the exact publisher-provided label and count in its media array.
    for match in re.finditer(r'\{"media":\[\{"src":"' + src_prefix, flight):
        try:
            group, _ = json.JSONDecoder().raw_decode(flight[match.start():])
        except ValueError:
            continue
        media, label = group.get("media"), group.get("label")
        if not isinstance(label, str) or not label or not isinstance(media, list) or not 1 <= len(media) <= 50:
            continue
        for index, item in enumerate(media, 1):
            if isinstance(item, dict) and isinstance(item.get("src"), str):
                candidates.append({**item, "title": f"{label}, {index} of {len(media)}"})
    labels = {}
    for record in candidates:
        title = record.get("title") or record.get("prompt")
        if not isinstance(title, str):
            continue
        if ref := re.fullmatch(r"\$([0-9a-f]+)", title):
            # React Flight may place a long prompt in a length-prefixed
            # text record. Use only an exact reference and exact label.
            texts = list(re.finditer(r"(?m)^" + ref[1] + r":T([0-9a-f]+),", flight))
            title = ""
            if len(texts) == 1:
                size = int(texts[0][1], 16)
                if 0 < size <= 20000:
                    try:
                        title = flight[texts[0].end():].encode("utf-8")[:size].decode("utf-8")
                    except UnicodeDecodeError:
                        pass
        src = publisher_media(record.get("src", ""), video=True)
        if title and src:
            labels.setdefault(title, []).append({**record, "src": src})
    for parent in list(_iter_nodes(main)):
        children = [n for n in parent.children if isinstance(n, _Node)]
        video = [n for n in children if n.tag == "video" and not n.skip]
        if (len(video) != 1 or not {"bg-card", "overflow-hidden"} <= set((parent.attrs.get("class") or "").split())
                or _text_of(parent).strip() not in {"", "0:00 / 0:00"}):
            continue
        video = video[0]
        label = video.attrs.get("aria-label", "").strip()
        if not label:
            continue
        records = labels.get(label, [])
        urls = {r["src"] for r in records}
        src = publisher_media(video.attrs.get("src", "") or (next(iter(urls)) if len(urls) == 1 else ""), video=True)
        if not src:
            # A descriptive accessibility label is better than a broken
            # player. Long prompts are separately authored in the page.
            parent.tag, parent.attrs, parent.children = "p", {}, ["Video demo: " + label] if len(label) <= 120 else []
            continue
        anchor = _Node("a", {"href": src})
        name = label if len(label) <= 120 else "Watch the original video"
        anchor.children = [name]
        para = _Node("p")
        para.children = [anchor]
        poster = publisher_media(video.attrs.get("poster", ""))
        if poster:
            img = _Node("img", {"src": poster, "alt": name})
            parent.tag, parent.attrs, parent.children = "div", {}, [img, para]
        else:
            parent.tag, parent.attrs, parent.children = "p", {}, [anchor]
    audio = [n for n in _iter_nodes(main) if n.tag == "audio" and not n.skip and not n.attrs.get("src")]
    audio_urls = set(re.findall(r'\{"src":"(https://(?:media|data)\.x\.ai/[^"<>]+?\.(?:mp3|wav))"\}', flight))
    if len(audio) == len(audio_urls) == 1 and not any(n.tag == "audio" and n.attrs.get("src") in audio_urls for n in _iter_nodes(main)):
        audio[0].attrs["src"] = next(iter(audio_urls))
    _restore_article_media_links(main, base_url, {"media.x.ai", "data.x.ai"}, source_labels=True)


def _grok_eval_grid(node) -> str | None:
    """Recover the explicit column boundaries of the vendor's eval grid."""
    classes = set((node.attrs.get("class") or "").split())
    if node.tag != "div" or not {"not-prose", "overflow-x-auto"} <= classes:
        return None
    rows = []
    for row in _iter_nodes(node):
        styles = (row.attrs.get("class") or "").split()
        if row.tag != "div" or "grid" not in styles or not any("var(--evals-cols)" in c for c in styles):
            continue
        cells = []
        for cell in [c for c in row.children if isinstance(c, _Node) and not c.skip]:
            fragments = [_text_of(c).strip() for c in cell.children if isinstance(c, _Node) and not c.skip]
            value = " — ".join(v for v in fragments if v) or _text_of(cell).strip()
            cells.append(value)
        rows.append(cells)
    if (len(rows) < 2 or len(rows[0]) < 3 or rows[0][0] or not all(rows[0][1:])
            or any(len(row) != len(rows[0]) or not all(row) for row in rows[1:])
            or any("|" in value or "\n" in value for row in rows for value in row)):
        return None
    rows[0][0] = "Benchmark"
    return "\n".join(["| " + " | ".join(rows[0]) + " |",
                      "| " + " | ".join("---" for _ in rows[0]) + " |",
                      *["| " + " | ".join(row) + " |" for row in rows[1:]]])


def _grok_cursorbench_chart(node) -> str | None:
    if node.tag != "figure" or "cursorbench-chart" not in (node.attrs.get("class") or "").split():
        return None
    heading = node.attrs.get("aria-label", "").strip()
    if not heading:
        return None
    rows = []
    for point in _iter_nodes(node):
        if point.tag != "g" or point.attrs.get("role") != "button":
            continue
        match = re.fullmatch(r"(.+): (\d+(?:\.\d+)?%), (\$\d+(?:\.\d+)?) avg cost per task",
                            point.attrs.get("aria-label", ""))
        if not match or "|" in match[1]:
            return None
        rows.append(match.groups())
    if len(rows) < 2 or len({row[0] for row in rows}) != len(rows):
        return None
    return ("### " + heading + "\n\n| Model and effort | Score | Average cost per task |"
            "\n| --- | --- | --- |\n" + "\n".join("| " + " | ".join(row) + " |" for row in rows))


def _grok_news_chart(node) -> str | None:
    """Use exact chart labels and scores, never infer values from CSS widths."""
    if node.tag != "figure" or "bg-card" not in (node.attrs.get("class") or "").split():
        return None
    caption = [c for c in node.children if isinstance(c, _Node) and c.tag == "figcaption"]
    if len(caption) != 1:
        return None
    parts = [c for c in caption[0].children if isinstance(c, _Node)]
    if not parts:
        return None
    heading_parts = [c for c in parts[0].children if isinstance(c, _Node)]
    heading = _text_of(heading_parts[0] if heading_parts else parts[0]).strip()
    subtitle = _text_of(heading_parts[1]).strip() if len(heading_parts) == 2 else ""
    lists = [n for n in _iter_nodes(node) if n.tag == "ol" and not n.skip]
    if len(lists) != 1 or not heading:
        return None
    rows = []
    models = []
    mode = ""
    for row in [n for n in lists[0].children if isinstance(n, _Node) and n.tag == "li"]:
        cells = [c for c in row.children if isinstance(c, _Node) and not c.skip]
        if len(cells) == 4:
            left, first_value, graph, last_value = cells
            label = _text_of(left).strip()
            values = [_text_of(first_value).strip(), _text_of(last_value).strip()]
            pairs = [re.fullmatch(r"(.+) (\d+(?:\.\d+)?%)", v.strip())
                     for v in graph.attrs.get("aria-label", "").split(",")]
            if not label or len(pairs) != 2 or not all(pairs) or [m[2] for m in pairs] != values:
                return None
            fields = [m[1] for m in pairs]
            if (models and models != fields) or mode not in {"", "paired"}:
                return None
            models, mode = fields, "paired"
            rows.append([label, *values])
            continue
        if len(cells) != 3:
            return None
        left, graph, right = cells
        score = _text_of(right).strip()
        if graph.attrs.get("role") == "img" and graph.attrs.get("aria-label"):
            label = _text_of(left).strip()
            pairs = [re.fullmatch(r"(.+) (\d+(?:\.\d+)?%)", v.strip())
                     for v in graph.attrs["aria-label"].split(",")]
            if not label or not pairs or not all(pairs):
                return None
            fields = [m[1] for m in pairs]
            values = [m[2] for m in pairs]
            if values[0] != score or (models and models != fields) or mode not in {"", "percentage"}:
                return None
            models, mode = fields, "percentage"
            rows.append([label, *values])
        elif graph.attrs.get("aria-hidden") == "true" and "tabular-nums" in (right.attrs.get("class") or "").split():
            fields = [_text_of(c).strip() for c in left.children if isinstance(c, _Node)]
            if len(fields) == 2 and all(fields) and re.fullmatch(r"\d+", score) and mode in {"", "elo"}:
                mode = "elo"
                rows.append([str(len(rows) + 1), *fields, score])
            elif re.fullmatch(r"(?:\$\d+(?:\.\d+)?|\d+(?:\.\d+)?%)", score) and mode in {"", "scalar"}:
                label = _text_of(left).strip()
                if not label:
                    return None
                mode = "scalar"
                rows.append([label, score])
            else:
                return None
        else:
            return None
    if len(rows) < 2:
        return None
    columns = (["Language", *models] if mode in {"percentage", "paired"} else
               ["Model", "Score"] if mode == "scalar" else ["Rank", "Model", "Provider", "Elo"])
    if any("|" in v or "\n" in v for row in [columns, *rows] for v in row):
        return None
    result = "### " + heading + "\n\n"
    if subtitle:
        result += subtitle + "\n\n"
    if len(parts) > 1 and (unit := _text_of(parts[1]).strip()):
        result += unit + "\n\n"
    result += "| " + " | ".join(columns) + " |\n| " + " | ".join("---" for _ in columns) + " |"
    result += "\n" + "\n".join("| " + " | ".join(row) + " |" for row in rows)
    return result


def _grok_benchmark_shot(node) -> str | None:
    if (node.tag == "span" and {"text-primary/50", "block"} <= set((node.attrs.get("class") or "").split())
            and (label := re.fullmatch(r"\d+-shot(?: CoT)?", _text_of(node).strip()))):
        return " " + label[0]
    return None


def _grok_news_gallery(node, html: str) -> str | None:
    """Recover all explicit carousel slides tied to the visible authored prompts."""
    if "not-prose" not in (node.attrs.get("class") or "").split():
        return None
    seen_images = {n.attrs.get("src") for n in _iter_nodes(node)
                   if n.tag == "img" and not n.skip and n.attrs.get("src")}
    if not seen_images or any(n.tag in {"pre", "video", "audio"} for n in _iter_nodes(node)):
        return None
    text = " ".join(_text_of(node).split())
    flight = _next_flight_text(html)
    cards = {}
    for m in re.finditer(r'\{"(?:title|label)":"[^"]+","prompt":', flight):
        try:
            record, _ = json.JSONDecoder().raw_decode(flight[m.start():])
        except ValueError:
            continue
        prompt = record.get("prompt")
        title = record.get("title") or record.get("label")
        if not isinstance(prompt, str) or not isinstance(title, str) or not record.get("outputs"):
            continue
        prompt = " ".join(prompt.split())
        if prompt not in text:
            continue
        if prompt in cards and cards[prompt] != record:
            return None
        cards[prompt] = record
    if len(cards) < 2:
        return None
    urls = set()
    blocks = []
    remainder = text
    for prompt, record in sorted(cards.items(), key=lambda p: text.index(p[0])):
        remainder = remainder.replace(prompt, "", 1)
        title = record.get("title") or record["label"]
        images = []
        for kind in ("references", "outputs"):
            for photo in record.get(kind, []):
                if not isinstance(photo, dict):
                    return None
                src, alt = photo.get("url", ""), photo.get("alt", "")
                url = urlsplit(src)
                if (url.scheme != "https" or url.hostname not in {"media.x.ai", "data.x.ai"}
                        or not re.search(r"\.(?:png|jpe?g|webp)$", url.path, re.I)
                        or not isinstance(alt, str) or not alt):
                    return None
                urls.add(src)
                images.append("![" + alt.replace("[", "").replace("]", "") + "](" + src + ")")
        if not images:
            return None
        blocks.append("**" + title + "**\n\n" + "\n\n".join(images) + "\n\n> " + record["prompt"])
    # Do not replace an authored paragraph or link with a gallery; only
    # accept residual UI labels rather than unrelated prose.
    if not seen_images <= urls or re.sub(r"References?|Outputs?|Prompt|[0-9“”'\s]", "", remainder):
        return None
    if any(n.tag == "a" and n.attrs.get("href") for n in _iter_nodes(node)):
        return None
    return "\n\n".join(blocks)


def _grok_accessible_score_table(label: str) -> str | None:
    """Render explicit score rows from a complete chart accessibility label."""
    title, sep, body = label.partition(": ")
    if not sep or not title or "|" in title or "\n" in title:
        return None
    pieces = body.split(", ")
    if len(pieces) < 2:
        return None
    patterns = (
        (r"(.+?) (\d+(?:\.\d+)?) \((\d+(?:\.\d+)?) to (\d+(?:\.\d+)?)\)", ["Model", "Elo", "Lower bound", "Upper bound"]),
        (r"(.+?) (\d+(?:\.\d+)?)(?: \((\d+(?:\.\d+)?) cons@64\))?", ["Model", "Score", "cons@64"]),
        (r"(.+?) (\d+(?:\.\d+)?%?)", ["Model", "Score"]),
    )
    for pattern, columns in patterns:
        parsed = [re.fullmatch(pattern, part) for part in pieces]
        if not all(parsed):
            continue
        rows = [[v or "—" for v in match.groups()] for match in parsed]
        if columns[-1] == "cons@64" and all(row[-1] == "—" for row in rows):
            continue
        standard_benchmark = re.fullmatch(r"(?:GPQA|USAMO|HMMT|AIME|ARC-AGI)(?:[ ’'\-]?[0-9]{1,4})?", title, re.I)
        if len(columns) == 2 and not (standard_benchmark or re.search(r"score|rate|bench|elo|writing", title, re.I)):
            continue
        if any(not row[0] or "|" in row[0] or "\n" in row[0] for row in rows):
            return None
        return ("### " + title + "\n\n| " + " | ".join(columns) + " |\n| "
                + " | ".join("---" for _ in columns) + " |\n"
                + "\n".join("| " + " | ".join(row) + " |" for row in rows))
    return None


def _grok_redundant_mockups(main) -> None:
    """Discard decorative product mockups only when their facts are in adjacent prose."""
    cls = lambda node, token: token in node.attrs.get("class", "").split()
    normalize = lambda text: " ".join(re.findall(r"[a-z0-9]+", text.lower()))
    for parent in [main, *_iter_nodes(main)]:
        children = [n for n in parent.children if isinstance(n, _Node) and not n.skip]
        for index, figure in enumerate(children):
            if figure.tag != "figure" or not all(cls(figure, token) for token in ("post-figure", "not-prose")):
                continue
            nodes = list(_iter_nodes(figure))
            if any(n.tag in {"a", "video", "audio", "pre", "table", "figcaption"} and not n.skip for n in nodes):
                continue
            # Blank-alt avatar thumbnails inside the decorative card mockups
            # are not article illustrations. Keep any other image/figure.
            if any(n.tag == "img" and not n.skip and
                   (n.attrs.get("alt", "").strip() or
                    not re.fullmatch(r"(?:https://grok\.com)?/grok-marketing-site/_next/static/media/[A-Za-z0-9_.-]+\.jpg(?:\?[^\s()<>]*)?", n.attrs.get("src", "")))
                   for n in nodes):
                continue
            if (any(cls(n, "gc-tui") for n in nodes) and not any(n.tag == "li" for n in nodes)
                    and index > 0 and children[index - 1].tag in _HEADINGS
                    and index + 1 < len(children) and children[index + 1].tag == "p"):
                # A terminal mockup is visual chrome, not an authored code block.
                figure.skip = True
                continue
            if index == 0 or children[index - 1].tag != "ul":
                continue
            if not any(cls(n, "gc-ide") or cls(n, "bg-[var(--gc-card-surface)]") for n in nodes):
                continue
            prior = []
            for li in children[index - 1].children:
                if isinstance(li, _Node) and li.tag == "li":
                    strong = [n for n in _iter_nodes(li) if n.tag in {"strong", "b"} and not n.skip]
                    if len(strong) == 1:
                        prior.append(normalize(_text_of(strong[0])))
            items = [n for n in nodes if n.tag == "li" and not n.skip]
            if len(items) < 2 or len(prior) < len(items):
                continue
            names = []
            for item in items:
                # Brand list: label + description direct spans. Feature
                # card: two text spans inside its z-indexed heading, then mock UI.
                spans = [n for n in item.children if isinstance(n, _Node) and n.tag == "span"]
                if len(spans) != 2:
                    hats = [n for n in _iter_nodes(item) if n.tag == "span" and cls(n, "z-[1]")]
                    spans = [n for n in hats[0].children if isinstance(n, _Node) and n.tag == "span"] if len(hats) == 1 else []
                if len(spans) != 2 or not _text_of(spans[1]).strip():
                    break
                names.append(normalize(_text_of(spans[0])))
            if (len(names) == len(items) and all(names) and len(set(names)) == len(names)
                    and all((prior.count(name) == 1 if name in prior else
                             sum(p.startswith(name + " ") for p in prior) == 1) for name in names)):
                figure.skip = True


def _grok_news_widget(node, html: str) -> str | None:
    """Keep authored code/media from Grok news MDX widgets; drop UI chrome."""
    if (chart := _grok_eval_grid(node) or _grok_cursorbench_chart(node) or _grok_news_chart(node)) is not None:
        return chart
    if "not-prose" not in (node.attrs.get("class") or "").split():
        return None
    if (gallery := _grok_news_gallery(node, html)) is not None:
        return gallery
    descendants = list(_iter_nodes(node))
    cls = lambda n, c: c in (n.attrs.get("class") or "").split()
    pres = [n for n in descendants if n.tag == "pre" and not n.skip]
    if len(pres) == 1 and cls(pres[0], "shiki") and not any(n.tag in {"img", "video", "audio"} for n in descendants):
        langs = [_text_of(n).strip() for n in descendants if n.tag == "span" and cls(n, "sr-only")]
        if len(langs) == 1 and re.fullmatch(r"[A-Za-z0-9_+-]{1,24}", langs[0]):
            return _fenced_code(_text_of(pres[0]).strip("\n"), langs[0])
    buttons = [n for n in descendants if n.tag == "button"
               and n.attrs.get("aria-label") == "Copy the install command"
               and n.attrs.get("data-track", "").startswith("news.")
               and n.attrs.get("data-track", "").endswith(".callout.install")]
    if len(buttons) == 1:
        commands = [_text_of(n, include_skip=True).strip() for n in _iter_nodes(buttons[0])
                    if n.tag == "span" and cls(n, "break-words")]
        if len(commands) == 1 and commands[0] and "\n" not in commands[0] and len(commands[0]) <= 2000:
            return _fenced_code(commands[0], "bash")
    videos = [n for n in descendants if n.tag == "video" and not n.skip]
    if len(videos) == 1:
        video = videos[0]
        poster = video.attrs.get("poster", "")
        label = video.attrs.get("aria-label", "").strip()
        # The Next.js component stores the source URL in serialized component
        # props rather than the initial video element. Match exact poster and
        # label to avoid attaching another clip from adjacent cards.
        if poster and label and urlsplit(poster).hostname == "media.x.ai":
            unescaped = html.replace(chr(92) + chr(34), chr(34))
            matches = re.findall(r'"src":"(https://media\.x\.ai/[^"\\<>]+?\.mp4)","poster":"'
                                 + re.escape(poster) + r'","title":"'+re.escape(label)+r'"', unescaped)
            src = video.attrs.get("src", "") or (matches[0] if len(set(matches)) == 1 else "")
            if urlsplit(src).scheme == "https" and urlsplit(src).hostname == "media.x.ai" and urlsplit(src).path.endswith(".mp4"):
                safe_label = label.replace("[", "").replace("]", "")
                return f"![{safe_label}]({poster})\n\n[{safe_label}]({src})"
    illustrations = [n for n in descendants if n.attrs.get("role") == "img" and n.attrs.get("aria-label")
                     and not n.skip and not any(c.tag in {"img", "video"} for c in _iter_nodes(n))]
    if len(illustrations) == 1 and not pres and not videos:
        label = illustrations[0].attrs["aria-label"].strip()
        # Office demos expose the spreadsheet itself as a hidden HTML table
        # beneath the accessible illustration. Preserve real cell values but
        # never copy the surrounding ribbon, tabs or unrelated sibling tables.
        tables = [n for n in _iter_nodes(illustrations[0]) if n.tag == "table"]
        if len(tables) == 1:
            rows = [list(_table_row_cells(n)) for n in _iter_nodes(tables[0]) if n.tag == "tr"]
            rows = [[_text_of(c, include_skip=True).strip() for c in row] for row in rows if row]
            if (len(rows) >= 3 and len(rows[0]) >= 3 and rows[0][0] == ""
                    and rows[0][1:] == [chr(65 + i) for i in range(len(rows[0]) - 1)]
                    and all(row and row[0] == str(i) for i, row in enumerate(rows[1:], 1))):
                if table := _table_to_md(tables[0]):
                    return "Demo: " + label + "\n\n" + table
        # Some tabbed benchmark charts render only the active tab as an
        # accessible image while the figcaption contains every measured result.
        captions = [_text_of(n, include_skip=True).strip() for n in descendants
                    if n.tag == "figcaption" and "sr-only" in (n.attrs.get("class") or "").split()]
        scores = re.findall(r"\d+(?:\.\d+)?%", label)
        if len(captions) == 1 and len(scores) >= 2 and all(score in captions[0] for score in scores) and len(captions[0]) > len(label):
            return captions[0]
        return _grok_accessible_score_table(label) or "Demo: " + label
    anchors = [n for n in descendants if n.tag == "a" and not n.skip and n.attrs.get("href")]
    if anchors and not pres and not videos and not any(n.tag == "img" for n in descendants):
        if all(n.attrs.get("data-track", "").endswith("-top") for n in anchors):
            return ""
    return None


def _grok_news_deck(root) -> str:
    # Dear reader-facing standfirst, not navigation, date badges or CTA buttons.
    decks = []
    for article in [n for n in _iter_nodes(root) if n.tag == "article"]:
        for header in [n for n in article.children if isinstance(n, _Node) and n.tag == "header"]:
            for item in header.children:
                if isinstance(item, _Node) and item.tag == "p" and {"text-secondary", "mt-5"} <= set((item.attrs.get("class") or "").split()):
                    value = _text_of(item, include_skip=True).strip()
                    if value:
                        decks.append(value)
    return decks[0] if len(decks) == 1 else ""


def _deepinfra_code_glyphs(blocks: list[str]) -> list[str]:
    """Remove the site's pasted U+E907 copy icon at block and code boundaries."""
    icon = "\ue907"
    out = []
    for block in blocks:
        if block.strip() == icon:
            continue
        # The copy icon occasionally becomes an isolated paragraph containing
        # the first import line of the next Python sample.
        match = re.fullmatch(r"(`{3,})([^\n]*)\n([\s\S]*?)\n\1", block)
        if match:
            fence, language, body = match.groups()
            body = body.removeprefix(icon)
            if out and out[-1].startswith(icon):
                prefix = out[-1][len(icon):].strip()
                try:
                    tree = ast.parse(prefix)
                    ast.parse(prefix + "\n" + body)
                except (SyntaxError, ValueError, RecursionError):
                    pass
                else:
                    if len(tree.body) == 1 and isinstance(tree.body[0], (ast.Import, ast.ImportFrom)):
                        out.pop()
                        body = prefix + "\n\n" + body
            out.append(_fenced_code(body, language))
        else:
            block = re.sub(r"^(#{1,6}\s+)"+icon, r"\1", block)
            # Keep a prefixed import until we see the next fenced block.
            out.append(block)
    return [block.removeprefix(icon) for block in out if block.removeprefix(icon).strip()]


def _numbered_footnote(node) -> str:
    """Normalize an explicitly numbered standalone CMS footnote, not ordinary prose."""
    number = re.fullmatch(r"footnote-([1-9][0-9]{0,8})", node.attrs.get("id") or "")
    if not number or not any(c.endswith("_FootnoteItem") for c in (node.attrs.get("class") or "").split()):
        return ""
    lead = next((c for c in node.children if not isinstance(c, str) or c.strip()), None)
    if (not isinstance(lead, _Node) or lead.tag != "span"
            or not any(c.endswith("_Sup") for c in lead.attrs.get("class", "").split())
            or _text_of(lead).strip().lstrip("0") != number.group(1)):
        return ""
    body = _Node("p")
    body.children = [c for c in node.children if c is not lead]
    text = _inline(body).strip()
    return f"{number.group(1)}. {text}" if text else ""


def _single_paragraph_link(node) -> bool:
    """A CTA may be an actual hyperlink wrapping one plain paragraph and decorative SVG."""
    children = [c for c in node.children if not (isinstance(c, str) and not c.strip())
                and not (isinstance(c, _Node) and c.skip)]
    return (len(children) == 1 and isinstance(children[0], _Node) and children[0].tag == "p"
            and bool(_text_of(children[0]).strip()) and bool(node.attrs.get("href"))
            and not any(n.tag in {"a", "img", "picture", "table", "ul", "ol"} for n in _iter_nodes(children[0])))


def _standalone_code_lines(node) -> str:
    """Preserve an explicit multiline code-only paragraph with HTML br separators."""
    children = [c for c in node.children if not (isinstance(c, str) and not c.strip())]
    if not children or not isinstance(children[-1], _Node) or children[-1].tag != "code" or children[-1].skip:
        return ""
    prefix = ""
    if len(children) != 1:
        if len(children) < 3 or not isinstance(children[-2], _Node) or children[-2].tag != "br":
            return ""
        lead = _Node("p")
        lead.children = children[:-2]
        prefix = _inline(lead).strip()
        if not prefix:
            return ""
    code = children[-1]
    if sum(isinstance(c, _Node) and c.tag == "br" and not c.skip for c in code.children) < 2:
        return ""
    lines = [""]
    for child in code.children:
        if isinstance(child, str):
            # A formatted HTML source may indent after BR; only remove layout
            # whitespace around an actual source newline, not code spaces.
            child = re.sub(r"^[\r\n]+[ \t]*", "", child)
            child = re.sub(r"[\r\n]+[ \t]*$", "", child)
            if "\n" in child or "\r" in child:
                return ""
            lines[-1] += child
        elif child.tag == "br" and not child.skip and not child.children:
            lines.append("")
        else:
            return ""
    return (prefix + "\n\n" if prefix else "") + _fenced_code("\n".join(lines)) if all(line.strip() for line in lines) else ""


def _mistral_theme_assets(main) -> None:
    """Keep useful visuals once; labeled connector logos are redundant."""
    canon = lambda value: re.sub(r"[^a-z0-9]", "", value.casefold())
    # An authored testimonial carousel gives each quote one organization
    # logo, optionally with explicit light/dark alternatives. Keep the
    # light-theme variant and the entire quote/attribution, including logos
    # whose company name is not repeated in the caption.
    for slide in _iter_nodes(main):
        if (slide.tag != "figure" or slide.skip or "quote-carousel__slide" not in slide.attrs.get("class", "").split()
                or slide.attrs.get("role") != "group" or slide.attrs.get("aria-roledescription") != "slide"):
            continue
        captions = [c for c in slide.children if isinstance(c, _Node) and c.tag == "figcaption" and _text_of(c).strip()]
        quotes = [c for c in slide.children if isinstance(c, _Node) and c.tag == "blockquote" and _text_of(c).strip()]
        logos = [c for c in slide.children if isinstance(c, _Node) and c.tag == "div"
                 and {"flex", "items-center"} <= set(c.attrs.get("class", "").split())]
        if len(captions) != 1 or len(quotes) != 1 or len(logos) != 1:
            continue
        imgs = [c for c in logos[0].children if isinstance(c, _Node) and c.tag == "img" and not c.skip]
        light = [c for c in imgs if "dark:hidden" in c.attrs.get("class", "").split()]
        dark = [c for c in imgs if {"hidden", "dark:block"} <= set(c.attrs.get("class", "").split())]
        if len(imgs) == 2 and len(light) == len(dark) == 1 and light[0] is not dark[0]:
            dark[0].skip = True
    for node in _iter_nodes(main):
        if node.tag not in {"div", "figure"} or node.skip:
            continue
        imgs = [c for c in node.children if isinstance(c, _Node) and c.tag == "img" and not c.skip]
        if len(imgs) != 2:
            continue
        light = [c for c in imgs if "dark:hidden" in c.attrs.get("class", "").split()]
        dark = [c for c in imgs if {"hidden", "dark:block"} <= set(c.attrs.get("class", "").split())]
        if len(light) != 1 or len(dark) != 1 or light[0] is dark[0]:
            continue
        label = _text_of(node).strip()
        if node.tag == "div" and {"aspect-square", "flex", "flex-col", "text-center"} <= set(node.attrs.get("class", "").split()) and label:
            names = [re.fullmatch(r"connector-(.*?)\s*\((black|white)\)", c.attrs.get("alt") or "", re.I) for c in (light[0], dark[0])]
            if all(names) and names[0][2].casefold() == "black" and names[1][2].casefold() == "white" and all(canon(m[1]) == canon(label) for m in names):
                light[0].skip = dark[0].skip = True
        elif node.tag == "figure" and not label:
            parts = [c for c in node.children if not isinstance(c, str) or c.strip()]
            if len(parts) != 2 or any(c not in imgs for c in parts):
                continue
            light_name, dark_name = [urlsplit(c.attrs.get("src", "")).path.rsplit("/", 1)[-1].rsplit("_", 1)[0] for c in (light[0], dark[0])]
            if (light_name and dark_name == light_name + "-white"
                    and light[0].attrs.get("width") == dark[0].attrs.get("width")
                    and light[0].attrs.get("height") == dark[0].attrs.get("height")
                    and light[0].attrs.get("alt") == dark[0].attrs.get("alt")):
                dark[0].skip = True


def _mistral_restore_list_structure(main) -> None:
    """Recover the CMS's nested-list-only item and heading-in-paragraph markup."""
    # The legacy CMS nests block figures inside paragraphs. Lift these into
    # sibling blocks without dropping adjacent prose or captions.
    for parent in [main, *_iter_nodes(main)]:
        children = []
        for child in parent.children:
            if (not isinstance(child, _Node) or child.tag != "p" or child.skip
                    or not any(isinstance(c, _Node) and c.tag == "figure" and not c.skip
                               for c in child.children)):
                children.append(child)
                continue
            paragraph = _Node("p", child.attrs)
            for part in child.children:
                if isinstance(part, _Node) and part.tag == "figure" and not part.skip:
                    if paragraph.children:
                        children.append(paragraph)
                    children.append(part)
                    paragraph = _Node("p", child.attrs)
                else:
                    paragraph.children.append(part)
            if paragraph.children:
                children.append(paragraph)
        parent.children = children
    for node in list(_iter_nodes(main)):
        if node.tag not in {"ul", "ol"} or node.skip:
            continue
        previous = None
        children = []
        for child in node.children:
            if not isinstance(child, _Node) or child.tag != "li" or child.skip:
                children.append(child)
                continue
            parts = [c for c in child.children if not isinstance(c, str) or c.strip()]
            # The CMS emits a separate numbered <li><p><ul>…</ul></p></li>
            # immediately after its lead prose. There is no independent item
            # text, so retain the explicit nested list beneath that lead.
            if (previous is not None and len(parts) == 1 and isinstance(parts[0], _Node)
                    and parts[0].tag == "p"):
                inner = [c for c in parts[0].children if not isinstance(c, str) or c.strip()]
                if (len(inner) == 1 and isinstance(inner[0], _Node) and inner[0].tag in {"ul", "ol"}
                        and not inner[0].skip and _text_of(previous).strip()
                        and not any(isinstance(c, _Node) and c.tag in {"ul", "ol"} for c in previous.children)):
                    previous.children.append(inner[0])
                    continue
            for para in parts:
                if not isinstance(para, _Node) or para.tag != "p":
                    continue
                meaningful = [c for c in para.children if not isinstance(c, str) or c.strip()]
                if (len(meaningful) >= 2 and isinstance(meaningful[0], _Node) and meaningful[0].tag == "h5"
                        and {"text-h6", "font-mistral"} <= set(meaningful[0].attrs.get("class", "").split())
                        and isinstance(meaningful[1], str) and meaningful[1].strip()):
                    heading = meaningful[0]
                    heading.tag = "strong"
                    pos = para.children.index(heading) + 1
                    para.children.insert(pos, ": " if not meaningful[1].lstrip().startswith((":", "：")) else " ")
            children.append(child)
            previous = child
        node.children = children


def _mistral_speech_demo(node) -> str | None:
    """Keep authored speech demo transcripts and reported data without audio playback."""
    def cls(n, name):
        return name in n.attrs.get("class", "").split()
    def nodes(root, name):
        return [n for n in _iter_nodes(root) if cls(n, name)]
    def clean(text):
        return " ".join(text.split())
    def table(headers, rows):
        esc = lambda x: clean(x).replace("|", "\\|")
        return "\n".join(["| " + " | ".join(map(esc, headers)) + " |",
                          "| " + " | ".join("---" for _ in headers) + " |"] +
                         ["| " + " | ".join(map(esc, row)) + " |" for row in rows])
    if node.tag == "mistral-block-speech-workflows":
        blocks = []
        panels = nodes(node, "js-workflow-panel")
        if not panels or [x.attrs.get("data-index") for x in panels] != [str(i) for i in range(len(panels))]:
            return None
        for panel in panels:
            headings = [n for n in _iter_nodes(panel) if n.tag == "h3" and not n.skip]
            desc = [n for n in _iter_nodes(panel) if n.tag == "p" and cls(n, "text-body-small") and not n.skip]
            texts, speakers = nodes(panel, "js-text-container"), nodes(panel, "js-speaker-wave")
            if not len(headings) == len(desc) == len(texts) == len(speakers) == 1:
                return None
            words = [c for c in texts[0].children if isinstance(c, _Node) and cls(c, "js-word")]
            if not words or [w.attrs.get("data-index") for w in words] != [str(i) for i in range(len(words))]:
                return None
            text, speaker = clean("".join(_text_of(w) for w in words)), clean(_text_of(speakers[0]))
            if not text or not speaker:
                return None
            blocks.extend(["### " + clean(_text_of(headings[0])), clean(_text_of(desc[0])),
                           f"Example ({speaker}): {text}"])
        return "\n\n".join(blocks)
    if node.tag == "mistral-block-speech-emulation":
        scripts = [c for c in node.children if isinstance(c, _Node) and c.tag == "script" and cls(c, "js-speakers-data")]
        if len(scripts) != 1:
            return None
        try:
            data = json.loads(_text_of(scripts[0], include_skip=True))
            if not isinstance(data, list) or not data or any(not isinstance(d, dict) for d in data):
                return None
            rows = [[d[k] for k in ("name", "title", "dialect", "prompt")] for d in data]
            if any(not all(isinstance(x, str) and x.strip() for x in row) for row in rows):
                return None
        except (ValueError, TypeError, KeyError):
            return None
        blocks = ["### Original voice prompts", table(["Speaker", "Role", "Dialect", "Prompt"], rows)]
        results = nodes(node, "js-winrate")
        if len(results) == 1:
            result = results[0]
            bars = [n for n in _iter_nodes(result) if n.tag == "div" and re.fullmatch(r"width: \d+(?:\.\d+)?%;", n.attrs.get("style", ""))]
            labels = [n for n in _iter_nodes(result) if n.tag == "span" and cls(n, "text-sm")]
            names, values = [clean(_text_of(n)) for n in labels], [clean(_text_of(n)) for n in bars]
            if len(names) == len(values) == 2 and all(names) and all(re.fullmatch(r"\d+(?:\.\d+)?%", v) for v in values):
                if all(b.attrs["style"] == "width: " + v + ";" for b, v in zip(bars, values)):
                    blocks.extend(["### Win-rate (voice customization)", table(["Model", "Average listener preference"], list(zip(names, values)))])
        return "\n\n".join(blocks)
    if node.tag == "mistral-block-speech-cascade":
        languages = [n for n in _iter_nodes(node) if n.tag == "button" and cls(n, "js-lang") and n.attrs.get("data-lang") and n.attrs.get("data-prompt")]
        if not languages or len({n.attrs["data-lang"] for n in languages}) != len(languages):
            return None
        return "### Cascaded speech translation examples (Voxtral TTS)\n\n" + table(["Language", "Prompt"], [[n.attrs["data-lang"], n.attrs["data-prompt"]] for n in languages])
    return None


def _mistral_video_reference(node) -> str | None:
    """Preserve an authored YouTube reference as a link, never an autoplay embed."""
    classes = set(node.attrs.get("class", "").split())
    tab_video = ({"overflow-hidden", "[&_iframe]:w-full", "[&_iframe]:h-full"} <= classes
                 and "aspect-ratio:" in node.attrs.get("style", ""))
    if node.tag != "div" or ("iframe-wrapper" not in classes and not tab_video):
        return None
    frames = [c for c in node.children if isinstance(c, _Node) and c.tag == "iframe"]
    if len(frames) != 1:
        return None
    frame = frames[0]
    legacy = frame.attrs.get("title") == "YouTube video player"
    current = (not frame.attrs.get("title") and frame.attrs.get("loading") == "lazy"
               and frame.attrs.get("referrerpolicy") == "strict-origin-when-cross-origin"
               and "allowfullscreen" in frame.attrs and "aspect-ratio:" in node.attrs.get("style", ""))
    if not (legacy or current):
        return None
    url = urlsplit(frame.attrs.get("src", ""))
    if url.scheme != "https" or url.hostname not in {"www.youtube.com", "youtube.com", "www.youtube-nocookie.com"}:
        return None
    match = re.fullmatch(r"/embed/([A-Za-z0-9_-]{11})", url.path)
    if not match:
        return None
    return "[Watch the original video on YouTube](https://www.youtube.com/watch?v=" + match[1] + ")"


def _mistral_chart_figure(node) -> str | None:
    """Render exact values from a first-party, explicitly scoped chart spec."""
    if node.tag != "figure" or "chart" not in node.attrs.get("class", "").split():
        return None
    components = [n for n in _iter_nodes(node) if not n.skip
                  and n.tag in {"mistral-block-chart", "mistral-block-chart-table"}]
    if len(components) != 1:
        return None
    component = components[0]
    scripts = [c for c in component.children if isinstance(c, _Node) and c.tag == "script"
               and c.attrs.get("type") == "application/json" and "data-chart-spec" in c.attrs]
    titles = [_text_of(n).strip() for n in _iter_nodes(node) if not n.skip and "data-chart-title" in n.attrs]
    if len(scripts) != 1 or len(titles) != 1:
        return None
    try:
        spec = json.loads(_text_of(scripts[0], include_skip=True))
        if not isinstance(spec, dict) or spec.get("title") != titles[0]:
            return None
        typ = spec.get("type")
        if (component.tag == "mistral-block-chart-table") != (typ == "table"):
            return None
        def cell(value, axis=None):
            if value is None:
                return "—"
            if isinstance(value, bool):
                return "Yes" if value else "No"
            if isinstance(value, list):
                if not value or any(type(v) not in (int, float) for v in value):
                    raise ValueError("unsupported range")
                return ", ".join(cell(v, axis) for v in value)
            if type(value) in (int, float):
                return str((axis or {}).get("prefix", "")) + str(value) + str((axis or {}).get("suffix", ""))
            if not isinstance(value, str):
                raise ValueError("unsupported cell")
            return " ".join(value.split()).replace("|", "\\|")
        def axis_label(axis, fallback):
            return axis.get("label") or fallback
        def table(headers, rows):
            if not headers or not rows or any(len(r) != len(headers) for r in rows):
                raise ValueError("non-rectangular chart")
            return "\n".join(["| " + " | ".join(cell(x) for x in headers) + " |",
                              "| " + " | ".join("---" for _ in headers) + " |"] +
                             ["| " + " | ".join(r) + " |" for r in rows])
        xaxis = spec.get("x") or {}
        yaxis = spec.get("y") or spec.get("value") or {}
        if typ == "table":
            columns, entries = spec["columns"], spec["rows"]
            if any(len(r["values"]) != len(columns) for r in entries):
                return None
            def row_label(r):
                return r["label"] + (" · " + r["sublabel"] if r.get("sublabel") else "")
            best = spec.get("best")
            def score_cell(value, i):
                rendered = cell(value, yaxis)
                scores = [r["values"][i] for r in entries if type(r["values"][i]) in (int, float)]
                if (best in ("min", "max") and type(value) in (int, float) and scores
                        and all(r["values"][i] is None or type(r["values"][i]) in (int, float) for r in entries)
                        and value == (min(scores) if best == "min" else max(scores))):
                    return "**" + rendered + "**"
                return rendered
            if all(isinstance(col, dict) and isinstance(col.get("label"), str) for col in columns):
                # A paginated benchmark may have dozens of language columns.
                # Use the explicit structured labels/metrics, not the viewport
                # subset or flattened pill text. Transpose to keep it readable.
                headers = ["Column", "Group", "Metric", *[row_label(r) for r in entries]]
                rows = [[cell(col["label"]), cell(col.get("group")), cell(col.get("sublabel")),
                         *[score_cell(r["values"][i], i) for r in entries]] for i, col in enumerate(columns)]
            elif all(isinstance(col, str) for col in columns):
                headers = [spec["rowLabel"], *columns]
                rows = [[cell(row_label(r)), *[score_cell(v, i) for i, v in enumerate(r["values"])]] for r in entries]
            else:
                return None
        elif typ == "comparison":
            data = spec["data"]
            keys = [key for key in ("against", "tie") if any(key in r for r in data)]
            headers = [spec["opponent"], spec["subject"], *["Opponent" if k == "against" else "Tie" for k in keys]]
            rows = [[cell(r["label"]), cell(r["value"]), *[cell(r.get(k)) for k in keys]] for r in data]
        elif typ == "bar" and "data" in spec:
            data = spec["data"]
            error = any("error" in r for r in data)
            headers = ["Model", axis_label(yaxis, "Value")] + (["Error"] if error else [])
            rows = [[cell(r["label"]), cell(r["value"], yaxis)] + ([cell(r.get("error"), yaxis)] if error else []) for r in data]
        elif typ in {"bar", "line"} and "categories" in spec:
            categories, series = spec["categories"], spec["series"]
            if any(len(v["values"]) != len(categories) for v in series):
                return None
            headers = [axis_label(xaxis, "Category"), *[v["name"] for v in series]]
            rows = [[cell(label), *[cell(v["values"][i], yaxis) for v in series]] for i, label in enumerate(categories)]
        elif typ in {"scatter", "line"}:
            points = [(v.get("name"), point) for v in spec.get("series", []) for point in v["points"]]
            if "points" in spec:
                if points:
                    return None
                points = [(point.get("series"), point) for point in spec["points"]]
            error = any("error" in point for _, point in points)
            headers = ["Series", "Label", axis_label(xaxis, "X"), axis_label(yaxis, "Y")] + (["Error"] if error else [])
            rows = [[cell(series), cell(point.get("label")), cell(point["x"], xaxis), cell(point["y"], yaxis)]
                    + ([cell(point.get("error"), yaxis)] if error else []) for series, point in points]
        else:
            return None
        blocks = ["### " + spec["title"]]
        if spec.get("subtitle"):
            blocks.append(spec["subtitle"])
        blocks.append(table(headers, rows))
        if spec.get("referenceLines"):
            blocks.append(table(["Reference", axis_label(yaxis, "Value")],
                                [[cell(r["label"]), cell(r["value"], yaxis)] for r in spec["referenceLines"]]))
        if spec.get("caption"):
            blocks.append(spec["caption"])
        if spec.get("source"):
            blocks.append("Source: " + spec["source"])
        return "\n\n".join(blocks)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        return None


def _mistral_code_widget(node) -> str | None:
    """Preserve the authored code and its explicit language, not the copy UI."""
    if node.tag != "mistral-atom-code-block":
        return None
    pres = [n for n in _iter_nodes(node) if n.tag == "pre" and not n.skip]
    labels = [_text_of(n).strip().lower() for n in _iter_nodes(node) if n.tag == "span" and not n.skip
              and {"truncate", "font-code"} <= set(n.attrs.get("class", "").split())]
    if len(pres) != 1 or len(labels) != 1 or not re.fullmatch(r"[a-z0-9_+.-]{1,24}", labels[0]):
        return None
    code = _text_of(pres[0]).strip("\n")
    # A publisher may wrap a displayed Markdown table in a plain-text code
    # widget. Promote only a complete rectangular pipe table, never a code
    # sample containing other text or partial data.
    if labels[0] in {"text", "markdown", "md"}:
        lines = [line.strip() for line in code.splitlines() if line.strip()]
        if len(lines) >= 3 and all(line.startswith("|") and line.endswith("|") for line in lines):
            cells = [[c.strip() for c in line[1:-1].split("|")] for line in lines]
            if len(cells[0]) >= 2 and all(len(row) == len(cells[0]) for row in cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells[1]):
                return "\n".join("| " + " | ".join(row) + " |" for row in cells)
    return _fenced_code(code, labels[0]) if code.strip() else None


def _blocks(node, out: list, *, block_render=None, table_inline=None) -> None:
    for ch in node.children:
        if isinstance(ch, str):
            stripped = ch.strip()
            if stripped:
                out.append(stripped)
            continue
        if ch.skip or ch.tag in _DROP_TAGS:
            continue
        if block_render and (block := block_render(ch)) is not None:
            out.append(block)
            continue
        if ch.tag in _HEADINGS:
            txt = _inline(ch).strip()
            if txt:
                out.append(f"{_HEADINGS[ch.tag]} {txt}")
        elif ch.tag == "p":
            txt = (_standalone_code_lines(ch) or _numbered_footnote(ch) or _labeled_dash_paragraph(ch)
                   or _orphan_figure_pipe(ch) or _inline(ch).strip())
            if txt:
                out.append(txt)
        elif (ch.tag in ("img", "picture") or
              (ch.tag == "a" and (not _has_struct_block(ch) or _single_paragraph_link(ch)))):
            # Standalone media or anchors are not visited via a <p>; retain their destinations.
            txt = (_image_md(ch) if ch.tag == "img" else _inline(ch)).strip()
            if ch.tag == "a" and txt and ch.attrs.get("href"):
                txt = f"[{txt}]({ch.attrs['href']})"
            if txt:
                out.append(txt)
        elif ch.tag == "table":
            tmd = _table_to_md(ch, inline_render=table_inline)
            if tmd:
                out.append(tmd)
        elif ch.tag == "div" and (tmd := _aria_table_to_md(ch) or _css_table_to_md(ch)):
            out.append(tmd)
        elif ch.tag in ("ul", "ol"):
            items = _list_to_md(ch)
            if items:
                out.append("\n".join(items))
        elif ch.tag == "blockquote":
            if (any(isinstance(c, _Node) and not c.skip and c.tag in {"ul", "ol"}
                    for c in ch.children)
                    or any(not n.skip and ((n.tag == "a" and n.attrs.get("href"))
                                            or n.tag == "img" or _is_math_container(n)) for n in _iter_nodes(ch))):
                # Preserve lists, authored links, figures, and formulas within
                # quotes. Plain text duplicates KaTeX's glyphs and source TeX.
                quoted_blocks = []
                _blocks(ch, quoted_blocks, block_render=block_render,
                        table_inline=table_inline)
                t = "\n\n".join(block for block in quoted_blocks if block.strip())
                if t:
                    out.append("\n".join(f"> {ln}" if ln else ">" for ln in t.splitlines()))
            else:
                t = _text_of(ch).strip()
                if t:
                    out.append("\n".join(f"> {ln.rstrip()}" if ln.strip() else ">" for ln in t.splitlines()))
        elif ch.tag == "pre":
            t = _text_of(ch).strip("\n")
            if t.strip():
                # CMS rich text occasionally uses NBSP indentation. Repair
                # leading whitespace only if the result parses as Python.
                # Do not change spaces inside string literals.
                if "\x22" * 3 not in t and "\x27" * 3 not in t and re.search(r"(?m)^[ \t]*\u00a0", t):
                    normalized = re.sub(r"(?m)^[ \t\u00a0]+", lambda m: m[0].replace("\u00a0", " "), t)
                    try:
                        ast.parse(normalized)
                    except (SyntaxError, ValueError, RecursionError):
                        pass
                    else:
                        t = normalized
                out.append(_fenced_code(t))
        elif _is_math_container(ch):
            t = _math_md(ch)
            if t:
                out.append(t)
        elif not _has_struct_block(ch):
            # 纯行内容器（一层层 span 的排版结构）整块收成一行，不再逐字成段
            t = _inline(ch).strip()
            if t:
                out.append(t)
        elif ch.tag in ("div", "section", "article", "main", "figure", "span"):
            _blocks(ch, out, block_render=block_render, table_inline=table_inline)
        else:
            _blocks(ch, out, block_render=block_render, table_inline=table_inline)


def _publication_day(value: str, *, display=False) -> str:
    """Strict calendar-day parsing; never find a date inside arbitrary prose."""
    value = " ".join(value.split())
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return datetime.fromisoformat(value).date().isoformat()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?", value):
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
        if display:
            if m := re.fullmatch(r"(\d{4})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})日?", value):
                return datetime(*(int(x) for x in m.groups())).date().isoformat()
            for fmt in ("%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y",
                        "%d %B, %Y", "%d %b, %Y", "%d %B %Y", "%d %b %Y"):
                try:
                    return datetime.strptime(value, fmt).date().isoformat()
                except ValueError:
                    pass
    except ValueError:
        pass
    return ""


def _head_publication_meta(tree, base_url: str) -> tuple[bool, bool, set[str]]:
    identity = normalize_url(base_url)
    canonical, og, dates = set(), set(), set()
    for head in (n for n in _iter_nodes(tree.root) if n.tag == "head"):
        for n in _iter_nodes(head):
            if n.tag == "link" and "canonical" in (n.attrs.get("rel") or "").lower().split():
                if n.attrs.get("href"):
                    canonical.add(normalize_url(urljoin(base_url, n.attrs["href"])))
            if n.tag != "meta":
                continue
            prop = (n.attrs.get("property") or n.attrs.get("name") or "").lower()
            if prop == "og:url" and n.attrs.get("content"):
                og.add(normalize_url(urljoin(base_url, n.attrs["content"])))
            if prop in {"article:published_time", "og:article_published_time"}:
                if _publication_day(n.attrs.get("content") or ""):
                    dates.add(n.attrs["content"])
    matched = canonical | og == {identity}
    return matched, canonical == og == {identity}, dates if matched else set()


def _matching_publication_values(tree, base_url: str) -> set[str]:
    """Explicit publication metadata of this canonical article, never modified dates."""
    types = {"Article", "NewsArticle", "BlogPosting", "TechArticle", "SocialMediaPosting"}
    identity = normalize_url(base_url)
    _, double_match, values = _head_publication_meta(tree, base_url)
    unidentified = []
    article_count = 0
    for raw in tree.jsonld_payloads:
        try:
            objects = json.loads(raw)
        except (ValueError, RecursionError):
            continue
        pending = list(objects) if isinstance(objects, list) else [objects]
        while pending:
            item = pending.pop()
            if not isinstance(item, dict):
                continue
            if isinstance(item.get("@graph"), list):
                pending.extend(item["@graph"])
            kind = item.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if not any(isinstance(k, str) and k.rsplit("/", 1)[-1] in types for k in kinds):
                continue
            article_count += 1
            entity = item.get("mainEntityOfPage")
            if isinstance(entity, dict):
                entity = entity.get("@id") or entity.get("url")
            identifiers = (item.get("url"), entity, item.get("@id"))
            explicit = next((v for v in identifiers if isinstance(v, str) and v.strip()), "")
            value = item.get("datePublished")
            if not isinstance(value, str) or not _publication_day(value):
                continue
            if explicit and normalize_url(urljoin(base_url, explicit)) == identity:
                values.add(value)
            elif not explicit:
                unidentified.append((item.get("headline"), value))
    # Grok and other article templates may omit URL in the typed object. Only
    # accept a unique object with exact canonical + OG identity and matching H1.
    if double_match and article_count == 1 and len(unidentified) == 1:
        heading = unidentified[0][0]
        h1s = {" ".join("".join(parts).split()) for parts in tree.h1_parts}
        if isinstance(heading, str) and heading.strip() and h1s == {" ".join(heading.split())}:
            values.add(unidentified[0][1])
    return values


def _article_publication_times(root, base_url: str) -> set[str]:
    """Explicit time semantics within the primary article only."""
    primary = _find_main(root)
    identity = normalize_url(base_url)
    values = set()
    def walk(node):
        if node.tag in {"nav", "aside", "footer", "script", "style", "form", "template"}:
            return
        if node is not primary and node.tag == "article":
            return
        if node.tag == "a" and node.attrs.get("href") and normalize_url(
                urljoin(base_url, node.attrs["href"])) != identity:
            return
        if node.tag == "time":
            props = set((node.attrs.get("itemprop") or "").split()) | set((node.attrs.get("property") or "").split())
            semantic = "datePublished" in props or "pubdate" in node.attrs
            if semantic and "dateModified" not in props:
                if _publication_day(node.attrs.get("datetime") or ""):
                    values.add(node.attrs["datetime"])
        for child in node.children:
            if isinstance(child, _Node):
                walk(child)
    walk(primary)
    return values


def _publication_evidence(values: set[str], base_url: str) -> tuple[str, tuple[str, ...]]:
    """Return a single consistent day and equivalent days proven by timezones."""
    days, equivalents, instants = set(), [], set()
    page = urlsplit(base_url)
    for value in values:
        day = _publication_day(value)
        if not day:
            continue
        aliases = {day}
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if dt.tzinfo is not None:
                utc = dt.astimezone(timezone.utc)
                aliases.add(utc.date().isoformat())
                instants.add(utc)
                # Mainland Chinese article templates render publication dates
                # in UTC+08 while JSON-LD serializes the same instant in UTC.
                china_publication = (
                    page.hostname in {"sensetime.com", "www.sensetime.com"} and page.path.startswith("/cn/news/")
                    or page.hostname in {"minimax.cn", "www.minimax.cn"} and page.path.startswith("/blog/")
                    or page.hostname in {"siliconflow.cn", "www.siliconflow.cn"} and page.path.startswith(("/developer-talk/", "/news/"))
                )
                if china_publication:
                    day = dt.astimezone(timezone(timedelta(hours=8))).date().isoformat()
                    aliases.add(day)
        except ValueError:
            pass
        days.add(day)
        equivalents.append(aliases)
    if not equivalents:
        return "", ()
    common = set.intersection(*equivalents)
    if not common or (len(days) > 1 and len(instants) > 1):
        return "", ()
    if len(days) == 1:
        return next(iter(days)), tuple(sorted(common))
    if len(common) == 1:
        return next(iter(common)), tuple(common)
    return "", ()


def _headline_publication_label(root, tree, base_url: str) -> set[str]:
    """Explicit Published label in the immediate headline metadata block.

    Hugging Face team/community articles place this label after H1, while
    discussion posts have their own time elements. Never inspect those.
    """
    page = urlsplit(base_url)
    matched, _, _ = _head_publication_meta(tree, base_url)
    if not matched or len(tree.h1_parts) != 1:
        return set()
    candidates = set()
    # Anthropic launch pages use a labelled article metadata rail, not a
    # blog-header time element. Only the Published definition is authoritative.
    if page.hostname in {"anthropic.com", "www.anthropic.com"}:
        rails = [n for n in _iter_nodes(root) if n.attrs.get("data-launch-metadata") == "true" and not n.skip]
        if len(rails) != 1:
            return set()
        for parent in _iter_nodes(rails[0]):
            children = [c for c in parent.children if isinstance(c, _Node) and not c.skip]
            for label, value in zip(children, children[1:]):
                if label.tag != "dt" or value.tag != "dd" or _text_of(label).strip().casefold() != "published":
                    continue
                for node in _iter_nodes(value):
                    if node.tag == "time":
                        stamp = node.attrs.get("datetime") or ""
                        if _publication_day(stamp):
                            candidates.add(stamp)
        return candidates
    if page.hostname != "huggingface.co" or not page.path.startswith("/blog/"):
        return set()
    for parent in _iter_nodes(root):
        children = [c for c in parent.children if isinstance(c, _Node) and not c.skip]
        for i, node in enumerate(children[:-1]):
            if node.tag != "h1":
                continue
            metadata = children[i + 1]
            if metadata.tag not in {"div", "p", "span"}:
                continue
            def visit(n):
                if n.skip or n.tag in {"a", "article", "aside", "nav", "footer", "section", "time"}:
                    return
                if n.tag in {"span", "p"}:
                    match = re.fullmatch(r"Published\s+(.+)", " ".join(_text_of(n).split()), re.I)
                    if match:
                        day = _publication_day(match[1], display=True)
                        if day:
                            candidates.add(day)
                for child in n.children:
                    if isinstance(child, _Node):
                        visit(child)
            visit(metadata)
    return candidates


def _dtmaas_publication_day(root, tree, page) -> str:
    """DTMaaS announcements put a labelled publication day directly after H1.

    Sidebar notices and the effective date in the same paragraph are not publication
    dates. The live Dumi template has no canonical tag, so require its exact route,
    unique markdown article container and matching document title.
    """
    if (page.hostname != "maas.antdigital.com"
            or not re.fullmatch(r"/dt-maas-docs/updates/[a-z0-9-]+/?", page.path)
            or len(tree.h1_parts) != 1):
        return ""
    containers = [n for n in _iter_nodes(root) if not n.skip and n.tag == "div"
                  and "markdown" in (n.attrs.get("class") or "").split()
                  and any(isinstance(ch, _Node) and ch.tag == "h1" and not ch.skip for ch in n.children)]
    if len(containers) != 1:
        return ""
    children = [n for n in containers[0].children if isinstance(n, _Node) and not n.skip]
    if len(children) < 2 or children[0].tag != "h1" or children[1].tag != "p":
        return ""
    title = re.sub(r"\s+", "", _text_of(children[0]))
    if not title or title != re.sub(r"\s+", "", "".join(tree.title_parts)):
        return ""
    metadata = _text_of(children[1]).strip()
    if metadata.count("发布时间") != 1:
        return ""
    match = re.match(r"^发布时间\s*[:：]\s*(\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日)(?=\s*(?:影响产品\s*[:：]|$))", metadata)
    return _publication_day(re.sub(r"\s+", "", match[1]), display=True) if match else ""


def _extract_meta(root, tree, base_url: str) -> tuple[str, str, str, tuple[str, ...]]:
    title = ""
    for n in _iter_nodes(root):
        if n.tag == "h1" and not n.skip:
            title = _text_of(n).strip()
            break
    if not title:
        title = "".join(tree.title_parts).strip()
    values = _matching_publication_values(tree, base_url)
    values.update(_article_publication_times(root, base_url))
    values.update(_headline_publication_label(root, tree, base_url))
    # A page can place its article hero before the primary content container.
    # Only the unique headline header of a canonical article may supply a
    # time explicitly marked pubdate/datePublished.
    matched, _, _ = _head_publication_meta(tree, base_url)
    headers = [n for n in _iter_nodes(root) if n.tag == "header"
               and any(child.tag == "h1" for child in _iter_nodes(n))]
    if matched and len(headers) == 1 and len(tree.h1_parts) == 1:
        for node in _iter_nodes(headers[0]):
            if node.tag != "time":
                continue
            props = set((node.attrs.get("itemprop") or "").split()) | set((node.attrs.get("property") or "").split())
            if ("datePublished" in props or "pubdate" in node.attrs) and "dateModified" not in props:
                if _publication_day(node.attrs.get("datetime") or ""):
                    values.add(node.attrs["datetime"])
    page = urlsplit(base_url)
    if dtmaas_day := _dtmaas_publication_day(root, tree, page):
        values.add(dtmaas_day)
    if not values and matched and page.hostname == "ai.meta.com" and page.path.startswith("/blog/"):
        # Legacy Meta research articles expose the publication day in a unique
        # headline date row, not in JSON-LD; require canonical page identity.
        labels = []
        for row in _iter_nodes(root):
            if row.tag != "div" or "_amge" not in (row.attrs.get("class") or "").split():
                continue
            for child in row.children:
                if isinstance(child, _Node) and child.tag == "span" and "_amum" in (child.attrs.get("class") or "").split():
                    labels.append(_publication_day(_text_of(child), display=True))
        if len(labels) == 1 and labels[0]:
            values.add(labels[0])
    if not values and page.hostname in {"longcat.ai", "www.longcat.ai"} and page.path.startswith("/blog/"):
        labels = {_publication_day("".join(parts), display=True) for parts in tree.hero_date_parts}
        if len(labels) == 1 and "" not in labels:
            values.update(labels)
    date, aliases = _publication_evidence(values, base_url)
    return title, "", date, aliases


def _iter_nodes(node):
    for ch in node.children:
        if isinstance(ch, _Node):
            yield ch
            yield from _iter_nodes(ch)


def _absolutize(root, base_url: str) -> None:
    """把 a[href]/img[src] 按 base_url 绝对化（图片保留远程 URL，不下载）。"""
    for n in _iter_nodes(root):
        if n.tag == "a" and (href := n.attrs.get("href", "").strip()):
            address = urlsplit(urljoin(base_url, href))
            # Legacy HF blog markup sometimes embeds an entire Markdown link in
            # href, under /blog/. Recover only an exact repeated absolute target;
            # an ambiguous or ordinary relative link must remain unchanged.
            if (urlsplit(base_url).hostname == "huggingface.co"
                    and urlsplit(base_url).path.startswith("/blog/")
                    and address.hostname == "huggingface.co"
                    and not address.query and not address.fragment):
                nested = re.fullmatch(r"/blog/%5[Bb](https?://[^()\[\]\s]+)%5[Dd]\(\1\)", address.path)
                if nested:
                    target = urlsplit(nested[1])
                    if target.hostname and not target.username and not target.password:
                        address = target
            if (address.scheme in {"http","https"} and not address.path.isascii()
                    and address.hostname in {"images.ctfassets.net","assets.ctfassets.net","cdn.openai.com"}):
                address=address._replace(path=quote(address.path,safe="/%:@!$&'()*+,;=-._~"))
            # Linked HF image zoom targets can contain literal parentheses,
            # just like the corresponding img src. Encode the same path so
            # Markdown cannot truncate the image destination at the first ')'.
            if (urlsplit(base_url).hostname == "huggingface.co"
                    and urlsplit(base_url).path.startswith("/blog/")
                    and address.scheme == "https" and address.hostname == "huggingface.co"
                    and re.fullmatch(r"/datasets/[^/]+/[^/]+/resolve/[^/]+/.+\.(?:png|jpe?g|webp|gif|svg)", address.path, re.I)
                    and ("(" in address.path or ")" in address.path)):
                address = address._replace(path=quote(address.path, safe="/%:@!$&'*+,;=-._~"))
            n.attrs["href"] = urlunsplit(address)
        elif n.tag == "img":
            for attr in ("src", "data-src"):
                if n.attrs.get(attr):
                    address = urlsplit(urljoin(base_url, n.attrs[attr]))
                    # HTML may contain an unescaped Unicode CDN filename.
                    # Encode the actual path bytes, never guess a new name.
                    if address.scheme in {"http", "https"} and (not address.path.isascii() or "(" in address.path or ")" in address.path):
                        # A raw parenthesis closes Markdown's image destination.
                        # Encode actual path characters; leave query/signature intact.
                        address = address._replace(path=quote(address.path, safe="/%:@!$&'*+,;=-._~"))
                    # A legacy HF blog image may repeat the literal download
                    # query separator. HF returns 400 for this malformed URL;
                    # the single download flag preserves the exact image path.
                    if (urlsplit(base_url).hostname == "huggingface.co"
                            and urlsplit(base_url).path.startswith("/blog/")
                            and address.scheme == "https" and address.hostname == "huggingface.co"
                            and re.fullmatch(r"/datasets/[^/]+/[^/]+/resolve/[^/]+/.+\.(?:png|jpe?g|webp|gif|svg)", address.path, re.I)
                            and re.fullmatch(r"download=true(?:\?download=true)+", address.query)):
                        address = address._replace(query="download=true")
                    # Contentful vector assets are already scalable. The raster
                    # width/quality pair can make a valid raw SVG return HTTP 400.
                    # Strip only that exact numeric pair; retain width-only, format,
                    # signatures, and arbitrary query parameters unchanged.
                    parameters = parse_qsl(address.query, keep_blank_values=True)
                    if (address.scheme == "https" and address.hostname == "images.ctfassets.net"
                            and address.path.lower().endswith(".svg") and len(parameters) == 2
                            and {key for key, _ in parameters} == {"w", "q"}
                            and all(value.isdecimal() for _, value in parameters)):
                        address = address._replace(query="")
                    n.attrs[attr] = urlunsplit(address)


def _hf_author_video(root, base_url: str) -> None:
    """Preserve authored HF videos, audio, and interactive demos as static links."""
    def media_url(video):
        fallbacks = {
            "Your browser does not support the video tag.",
            "Your browser does not support the audio tag.",
            "Your browser does not support the audio element.",
            "Your browser does not support the video element.",
        }
        # Older HF articles supply a single source plus a literal fallback
        # repeating the video's own title. Preserve the source as a static
        # link, not an embedded/autoplaying player; unrelated text is not
        # treated as a fallback.
        title = (video.attrs.get("title") or "").strip()
        if video.tag == "video" and title:
            fallbacks.add("Video: " + title)
        children = [x for x in video.children if not isinstance(x, str) or
                    (x.strip() and x.strip() not in fallbacks)]
        if video.attrs.get("src") and not children:
            src = video.attrs["src"]
        elif not video.attrs.get("src") and len(children) == 1 and isinstance(children[0], _Node):
            node = children[0]
            if node.tag != "source":
                return None
            src = node.attrs.get("src", "")
        else:
            return None
        if not src or src != src.strip() or re.search(r"[()\\\t\r\n\f\v<>]", src):
            return None
        # Older authored media filenames include literal ASCII spaces. Encode
        # path spaces only; do not normalize credentials, queries or fragments.
        # The exact public asset host/path and extension checks below still apply.
        if " " in src:
            try:
                literal = urlsplit(src)
            except ValueError:
                return None
            if " " in literal.netloc or literal.query or literal.fragment:
                return None
            src = src.replace(" ", "%20")
        if re.search(r"\s", src):
            return None
        try:
            res = urlsplit(urljoin(base_url, src))
        except ValueError:
            return None
        extensions = ((".mp4", ".webm", ".mov") if video.tag == "video" else
                      (".wav", ".mp3", ".ogg", ".flac", ".m4a", ".opus"))
        if res.scheme != "https" or not res.path.lower().endswith(extensions):
            return None
        if res.netloc == "huggingface.co" and (re.match(r"^/(?:(?:spaces|datasets)/[^/]+/.+|buckets/[^/]+/[^/]+)/resolve/", res.path)
                                             or res.path.startswith("/blog/assets/")):
            return res.geturl()
        if res.netloc == "cdn-uploads.huggingface.co" and res.path.startswith("/production/uploads/"):
            return res.geturl()
        # Ai2 official HF articles reuse their own public Datocms author
        # assets. Only the documented video element and publisher's asset
        # namespace qualify; no remote player or media is loaded.
        origin = urlsplit(base_url)
        if (video.tag == "video" and video.attrs.get("src") == src
                and "controls" in video.attrs and video.attrs.get("preload") == "metadata"
                and origin.netloc == "huggingface.co" and origin.path.startswith("/blog/allenai/")
                and res.netloc == "www.datocms-assets.com" and not res.query and not res.fragment
                and re.fullmatch(r"/64837/[0-9]{10}-[A-Za-z0-9_.-]+\.(?:mp4|webm|mov)", res.path)):
            return res.geturl()
        # Model repositories also publish author-provided demo assets. Preserve
        # the literal public asset reference, never load the player or media.
        if (res.netloc == "huggingface.co" and not res.query and not res.fragment
                and re.fullmatch(r"/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+/resolve/[A-Za-z0-9_.-]+/"
                                 r"assets/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.[A-Za-z0-9]+", res.path)):
            return res.geturl()
        return None

    converted = set()
    themed_spaces = set()

    def theme(node):
        tokens = set((node.attrs.get("class") or "").split())
        if "dark:hidden" in tokens and "dark:block" not in tokens:
            return "light"
        if {"hidden", "dark:block"} <= tokens and "dark:hidden" not in tokens:
            return "dark"
        return None

    def theme_asset(node):
        mode = theme(node)
        if not mode:
            return None
        if node.tag == "video":
            u = media_url(node)
            if u and re.search(rf"-{mode}\.(?:mp4|webm|mov)$", u):
                return mode, ("video", re.sub(rf"-{mode}(?=\.)", "", u)), node
        if node.tag == "img":
            src = node.attrs.get("src", "")
            alt = (node.attrs.get("alt") or "").strip()
            # The Hub emits separate images for dark/light themes. Collapse
            # only a matching public bucket pair with an identical caption and
            # filename stem; other images continue through the normal parser.
            if alt and re.fullmatch(rf"https://huggingface\.co/buckets/[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+/"
                                    rf"resolve/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+-{mode}\.(?:png|jpe?g|webp)", src):
                return mode, ("img", re.sub(rf"-{mode}(?=\.)", "", src), alt), node
            # Official documentation figures use the unsuffixed light image
            # and its -dark counterpart, with identical alt text and dimensions.
            suffix = "-dark" if mode == "dark" else ""
            if alt and re.fullmatch(rf"https://huggingface\.co/datasets/huggingface/documentation-images/"
                                    rf"resolve/main/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+{suffix}\.(?:png|jpe?g|webp)", src):
                stem = re.sub(r"-dark(?=\.)", "", src) if mode == "dark" else src
                return mode, ("img-docs", stem, alt, node.attrs.get("width"), node.attrs.get("height")), node
        if node.tag == "div":
            children = [x for x in node.children if not isinstance(x, str) or x.strip()]
            if len(children) == 1 and isinstance(children[0], _Node):
                frame = children[0]
                src = frame.attrs.get("src", "")
                if (frame.tag == "iframe" and frame.attrs.get("sandbox") == "allow-scripts"
                        and re.fullmatch(rf"https://[a-z0-9-]+\.static\.hf\.space/?\?theme={mode}", src)):
                    return mode, ("iframe", src.split("?")[0].rstrip("/")), frame
        return None

    def pair_themes(node):
        pairs = {}
        for child in node.children:
            if not isinstance(child, _Node):
                continue
            asset = theme_asset(child)
            if not asset:
                continue
            mode, key, media = asset
            pairs.setdefault(key, {}).setdefault(mode, []).append((child, media))
        for modes in pairs.values():
            if len(modes.get("light", [])) != 1 or len(modes.get("dark", [])) != 1:
                continue
            light, lmedia = modes["light"][0]
            dark, dmedia = modes["dark"][0]
            if lmedia.tag == "iframe":
                themed_spaces.add(lmedia)
            dark.skip = True

    def restricted_image_ref(src):
        try:
            u = urlsplit(src)
        except ValueError:
            return False
        return (u.scheme == "https"
                and u.netloc == "internal-api-drive-stream.feishu.cn"
                and u.path.rstrip("/") == "/space/api/box/stream/download/authcode"
                and bool(u.query))

    def walk(node):
        if node.tag in {"pre", "code"}:
            return
        pair_themes(node)
        for i, child in enumerate(node.children):
            if not isinstance(child, _Node):
                continue
            # Long figure descriptions sometimes end with a literal Markdown
            # source URL inside an HTML alt attribute. Keep the figure's actual
            # image target and make the authored citation a normal text link.
            # Limit this to a standalone zoomable image and matching URLs.
            if child.tag == "p":
                parts = [c for c in child.children if not isinstance(c, str) or c.strip()]
                if len(parts) == 1 and isinstance(parts[0], _Node) and parts[0].tag == "a":
                    anchor = parts[0]
                    inner = [c for c in anchor.children if not isinstance(c, str) or c.strip()]
                    if (len(inner) == 1 and isinstance(inner[0], _Node) and inner[0].tag == "img"
                            and anchor.attrs.get("href") == inner[0].attrs.get("src")
                            and re.fullmatch(r"https://[^\s()]+", anchor.attrs.get("href", ""))):
                        image = inner[0]
                        alt = image.attrs.get("alt", "")
                        match = re.fullmatch(r"(.+?)\s*\((?:src|source):\s*\[(https://[^\s()\[\]]+)\]\(\2\)\)", alt, re.I | re.S)
                        if match:
                            description, source = match.groups()
                            if len(description.split()) >= 12 and not restricted_image_ref(image.attrs.get("src", "")):
                                image.attrs["alt"] = description.strip()
                                figure = _Node("p"); figure.children = [anchor]
                                caption = _Node("p")
                                citation = _Node("a", {"href": source}); citation.children = ["Original source"]
                                caption.children = [description.strip(), " (", citation, ")"]
                                child.tag, child.attrs, child.children = "div", {}, [figure, caption]
                                continue
            # Tokenized document-drive image URLs are not durable public assets.
            # Keep the position and explain the omission, without archiving a
            # bearer-style authorization query or attempting to resolve it.
            images = [c for c in child.children if isinstance(c, _Node) and c.tag == "img"]
            restricted_image = (child.tag == "img" and restricted_image_ref(child.attrs.get("src", "")))
            restricted_wrapper = (child.tag == "a" and len(images) == 1
                and restricted_image_ref(child.attrs.get("href", ""))
                and restricted_image_ref(images[0].attrs.get("src", "")))
            if restricted_image or restricted_wrapper:
                text = "[Original image omitted: authorization link]"
                child.tag = "span" if node.tag in {"p", "span", "li"} else "p"
                child.attrs, child.children, child.skip = {}, [text], False
                continue
            if child.tag == "iframe":
                # An iframe is skipped by the generic parser. Only the exact
                # authored privacy-enhanced YouTube player shape may become a
                # static link within the previously identified article body.
                src = child.attrs.get("src", "")
                youtube = (child.attrs.get("title") == "YouTube video player"
                           and re.fullmatch(r"https://www\.youtube-nocookie\.com/embed/[A-Za-z0-9_-]{11}", src))
                static_space = (node.tag == "figure"
                                and "image" in (node.attrs.get("class") or "").split()
                                and re.fullmatch(r"https://[a-z0-9-]+\.static\.hf\.space/?", src)
                                and child.attrs.get("sandbox") == "allow-scripts")
                dataset_view = (child.attrs.get("sandbox") == "allow-scripts"
                                and re.fullmatch(r"https://huggingface\.co/datasets/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/embed/viewer/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", src))
                # HF authors also publish standalone static demos between an
                # explanatory paragraph and a caption. Preserve a link only;
                # never load or embed the frame in the reader.
                prev = next((c for c in reversed(node.children[:i])
                             if not isinstance(c, str) or c.strip()), None)
                nxt = next((c for c in node.children[i + 1:]
                            if not isinstance(c, str) or c.strip()), None)
                # Versioned static charts retain their exact authored URL.
                # A numbered figure/table caption and a public HTML asset with
                # a content-version hash distinguish them from arbitrary embeds.
                versioned_chart = (
                    re.fullmatch(r"https://[a-z0-9-]+\.static\.hf\.space/"
                                 r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.html\?v=[0-9a-f]{8,64}", src)
                    and isinstance(nxt, _Node)
                    and re.match(r"^(?:Figure|Table) [1-9][0-9]*\.\s", _text_of(nxt).strip())
                    and child.attrs.get("frameborder") == "0"
                    and not child.attrs.get("srcdoc")
                )
                standalone_space = (
                    node.tag == "div"
                    and isinstance(prev, _Node)
                    and (prev.tag == "p" or (versioned_chart and prev.tag in {"h2", "h3", "h4"}))
                    and bool(_text_of(prev).strip())
                    and isinstance(nxt, _Node) and nxt.tag == "p"
                    and any(isinstance(c, _Node) and c.tag == "em" for c in nxt.children)
                    and (versioned_chart or re.fullmatch(r"https://[a-z0-9-]+\.static\.hf\.space/?", src))
                    and child.attrs.get("sandbox") == "allow-scripts"
                    and child.attrs.get("referrerpolicy") == "same-origin"
                    and child.attrs.get("width") == "100%"
                    and re.fullmatch(r"[1-9][0-9]{1,4}", child.attrs.get("height", ""))
                )
                # Published static chart pages also appear as named figure
                # assets without version hashes. Accept only the exact static
                # figure host shape and sandbox/size attributes; preserve an
                # inert source link rather than loading the chart application.
                named_chart = (
                    re.fullmatch(r"https://[a-z0-9-]+-figures\.static\.hf\.space/[A-Za-z0-9_-]+\.html", src)
                    and child.attrs.get("sandbox") == "allow-scripts"
                    and child.attrs.get("referrerpolicy") == "same-origin"
                    and child.attrs.get("frameborder") == "0"
                    and child.attrs.get("width") == "100%"
                    and re.fullmatch(r"[1-9][0-9]{1,4}", child.attrs.get("height", ""))
                    and not child.attrs.get("srcdoc")
                    and ((node.tag == "figure" and "image" in (node.attrs.get("class") or "").split()
                          and isinstance(nxt, _Node) and nxt.tag == "figcaption"
                          and re.match(r"^Figure [1-9][0-9]*\.", _text_of(nxt).strip()))
                         or (node.tag == "div" and isinstance(prev, _Node) and prev.tag == "p"
                             and bool(_text_of(prev).strip()) and isinstance(nxt, _Node)
                             and nxt.tag == "p" and bool(_text_of(nxt).strip())))
                )
                # Older authored HF Space calculators use a bare, sandboxed
                # dynamic Space between explanatory prose and a section heading.
                # Restrict this to the observed author-body shape and keep an
                # inert link, without loading the application or its resources.
                legacy_space = (
                    node.tag == "div"
                    and isinstance(prev, _Node) and prev.tag == "p"
                    and bool(_text_of(prev).strip())
                    and isinstance(nxt, _Node) and nxt.tag in {"h2", "h3", "h4"}
                    and bool(_text_of(nxt).strip())
                    and re.fullmatch(r"https://[a-z0-9-]+\.hf\.space/?", src)
                    and child.attrs.get("sandbox") == "allow-scripts"
                    and child.attrs.get("referrerpolicy") == "same-origin"
                    and child.attrs.get("frameborder") == "0"
                    and re.fullmatch(r"[1-9][0-9]{1,4}", child.attrs.get("width", ""))
                    and re.fullmatch(r"[1-9][0-9]{1,4}", child.attrs.get("height", ""))
                    and not child.attrs.get("srcdoc")
                )
                if youtube or static_space or standalone_space or named_chart or legacy_space or dataset_view or child in themed_spaces:
                    href = src.replace("/embed/viewer/", "/viewer/", 1) if dataset_view else src
                    link = _Node("a", {"href": href})
                    link.children = ["Watch video" if youtube else "View original dataset" if dataset_view else "Open original interactive demo"]
                    if node.tag in {"p", "span", "li"}:
                        node.children[i] = link
                    else:
                        node.children[i] = _Node("p")
                        node.children[i].children = [link]
                continue
            if child.skip:
                continue
            if child.tag in {"video", "audio"}:
                if url := media_url(child):
                    # An authored download link immediately preceding its exact
                    # player already preserves access to the original media.
                    # Ignore players already represented by that paragraph.
                    # Do not produce a second redundant link in the reader.
                    prev = next((c for c in reversed(node.children[:i])
                                 if (isinstance(c, _Node) and not c.skip)
                                 or (isinstance(c, str) and c.strip())), None)
                    if isinstance(prev, _Node) and prev.tag == "p" and any(
                            n.tag == "a" and n.attrs.get("href") == url and not n.skip
                            for n in _iter_nodes(prev)):
                        child.skip = True
                        continue
                    link = _Node("a", {"href": url})
                    link.children = ["Watch video" if child.tag == "video" else "Listen to original audio"]
                    converted.add(link)
                    if node.tag in {"p", "span", "li"}:
                        node.children[i] = link
                    else:
                        child.tag, child.attrs, child.children = "p", {}, [link]
                continue
            walk(child)
        # HF's markdown rendering can split a literal HTML player around the real
        # CDN player. Drop only the two exact shells adjacent to a recognized link.
        for i in range(1, len(node.children) - 1):
            lead, middle, tail = node.children[i - 1:i + 2]
            if (isinstance(lead, _Node) and lead.tag == "p"
                    and lead.children == ['<video autoplay loop muted playsinline width="100%" src="']
                    and isinstance(middle, _Node) and middle.tag == "p"
                    and len(middle.children) == 1 and isinstance(middle.children[0], _Node)
                    and middle.children[0] in converted
                    and tail == '">'):
                lead.skip = True
                node.children[i + 1] = ""

    for content in _iter_nodes(root):
        if (content.tag == "div" and not content.skip
                and {"blog-content", "copiable-code-container"} <= set((content.attrs.get("class") or "").split())):
            walk(content)


def _hf_raw_zoom_asset(node):
    """Literal authored asset URL from the official HF blog Markdown."""
    if node.tag != "medium-zoom" or _text_of(node).strip():
        return None
    src = node.attrs.get("src", "")
    if re.search(r"[()\\\s<>]", src):
        return None
    try:
        u = urlsplit(urljoin("https://huggingface.co/blog/", src))
    except ValueError:
        return None
    if (u.scheme != "https" or u.netloc != "huggingface.co" or u.query or u.fragment
            or not u.path.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"))
            or not (u.path.startswith("/blog/assets/") or
                    u.path.startswith("/datasets/huggingface/documentation-images/resolve/main/blog/"))):
        return None
    # Do not accept authored references outside the exact HF asset namespaces.
    if any(x == ".." for x in unquote(src).split("/")):
        return None
    return u.geturl()


def _hf_restore_raw_zoom(markdown: str, raw: str) -> str:
    """Restore only exact missing image cells/figures from the source's own Markdown.

    The SSR page contains empty medium-zoom figures. Require unique literal table
    or caption matches in the unaffected current article and preserve its prose.
    """
    lines = raw.splitlines()
    fenced, _ = _fence_mask(lines)
    tree = _TreeBuilder()
    tree.feed("\n".join(line for i, line in enumerate(lines) if i not in fenced))
    for table in _iter_nodes(tree.root):
        if table.tag != "table":
            continue
        rows = [list(_table_row_cells(r)) for r in _iter_nodes(table) if r.tag == "tr"]
        if len(rows) != 2 or not rows[0] or len(rows[1]) != 1:
            continue
        assets = []
        for cell in rows[0]:
            images = [n for n in _iter_nodes(cell) if n.tag == "medium-zoom"]
            if len(images) != 1 or not (url := _hf_raw_zoom_asset(images[0])):
                assets = []
                break
            caption = (images[0].attrs.get("alt") or _text_of(cell)).strip()
            if not caption or re.search(r"[\[\]()\r\n|]", caption):
                assets = []
                break
            assets.append((caption, url))
        if not assets or any(u in markdown for _, u in assets):
            continue
        plain = _table_to_md(table)
        raw_lines = plain.splitlines()
        if len(raw_lines) != 3 or markdown.count(plain) != 1:
            continue
        image_row = "| " + " | ".join(f"[![{label}]({u})]({u})" for label, u in assets) + " |"
        markdown = markdown.replace(plain, "\n".join([*raw_lines[:2], image_row, raw_lines[2]]), 1)
    for figure in _iter_nodes(tree.root):
        if figure.tag != "figure":
            continue
        children = [c for c in figure.children if isinstance(c, _Node)]
        if len(children) != 2 or children[0].tag != "medium-zoom" or children[1].tag != "figcaption":
            continue
        url = _hf_raw_zoom_asset(children[0])
        caption = _inline(children[1]).strip()
        if not url or url in markdown or not caption:
            continue
        target = "\n\n" + caption + "\n\n"
        if markdown.count(target) == 1:
            label = (children[0].attrs.get("alt") or caption).strip()
            if re.search(r"[\[\]()\r\n|]", label):
                label = "Original figure"
            markdown = markdown.replace(target, f"\n\n![{label}]({url})" + target, 1)
    # Old notebook articles also emit uncaptioned medium-zoom output figures
    # immediately after a code fence. SSR strips the entire figure content.
    # Match the complete ordered code bodies and section headings, not a
    # guessed ordinal of missing figures or an isolated repeated code cell.
    current = markdown.splitlines()
    raw_blocks = list(_fence_ranges(lines))
    md_blocks = list(_fence_ranges(current))

    def closed_body(seq, block):
        opening = _opening_fence(seq[block.start])
        if not opening or len(block) < 2 or not _closes_fence(
                _MARKDOWN_FENCE_RE.match(seq[block.stop - 1]), opening[1]):
            return None
        return tuple(seq[block.start + 1:block.stop - 1])

    def headings(seq):
        fenced_lines, _ = _fence_mask(seq)
        return [line for i, line in enumerate(seq)
                if i not in fenced_lines and re.match(r"^#{2,6} ", line)]

    rb = [closed_body(lines, block) for block in raw_blocks]
    mb = [closed_body(current, block) for block in md_blocks]
    if rb and None not in rb and rb == mb and headings(lines) == headings(current):
        insertions = []
        for raw_block, md_block in zip(raw_blocks, md_blocks):
            pos = raw_block.stop
            while pos < len(lines) and not lines[pos].strip():
                pos += 1
            if pos >= len(lines) or not lines[pos].lstrip().startswith("<figure "):
                continue
            # Exactly one short authored figure, not adjacent prose or code.
            end = next((i for i in range(pos, min(pos + 8, len(lines)))
                        if lines[i].strip().endswith("</figure>")), None)
            if end is None or any(i in fenced for i in range(pos, end + 1)):
                continue
            snippet = _TreeBuilder()
            snippet.feed("\n".join(lines[pos:end + 1]))
            trees = [n for n in snippet.root.children if isinstance(n, _Node)]
            if len(trees) != 1 or trees[0].tag != "figure":
                continue
            fig = trees[0]
            nodes = [n for n in fig.children if not isinstance(n, str) or n.strip()]
            if ("image" not in (fig.attrs.get("class") or "").split()
                    or len(nodes) != 1 or not isinstance(nodes[0], _Node)):
                continue
            image = nodes[0]
            url = _hf_raw_zoom_asset(image)
            label = (image.attrs.get("alt") or "").strip()
            if (not url or not label or re.search(r"[\[\]()\r\n|]", label)
                    or url in markdown or raw.count(image.attrs.get("src", "")) != 1):
                continue
            after = next((line.strip() for line in current[md_block.stop:] if line.strip()), "")
            # Do not insert alongside an already-rendered output figure.
            if after.startswith(("![", "[![")):
                continue
            insertions.append((md_block.stop, f"![{label}]({url})"))
        for pos, image in reversed(insertions):
            current[pos:pos] = ["", image]
        markdown = "\n".join(current)
    return markdown


def _hf_raw_zoom_url(html: str, page_url: str) -> str:
    """One optional public source request when a HF team article has empty zoom figures."""
    p = urlsplit(page_url)
    match = re.fullmatch(r"/blog/([a-zA-Z0-9_-]+)/?", p.path)
    if p.netloc != "huggingface.co" or not match or not re.search(
            r'<figure\b[^>]*class="[^"]*\bimage\b[^"]*"[^>]*>\s*'
            r'(?:<figcaption\b[^>]*>[^<]*</figcaption>\s*)?</figure>', html):
        return ""
    slug = match[1]
    source = f"https://github.com/huggingface/blog/blob/main/{slug}.md"
    if source not in html:
        return ""
    return f"https://raw.githubusercontent.com/huggingface/blog/main/{slug}.md"


def _ai21_article_widgets(root, base_url: str) -> None:
    """Keep authored WordPress media and normalize observed article markup."""
    def destination(src):
        if not src or re.search(r"[()\\\s<>]", src):
            return None
        try:
            url = urlsplit(src)
            params = parse_qsl(url.query, strict_parsing=True)
        except ValueError:
            return None
        if url.scheme != "https" or url.fragment or len(dict(params)) != len(params):
            return None
        if url.netloc == "player.vimeo.com" and re.fullmatch(r"/video/[0-9]+", url.path):
            if any(k not in {"h", "dnt", "app_id", "autoplay", "muted", "loop", "badge", "autopause", "player_id"}
                   or not re.fullmatch(r"[0-9a-f]+" if k == "h" else r"[0-9]+", v) for k, v in params):
                return None
            # Preserve the private-video access hash and source privacy flag,
            # but never turn a reader's click into an autoplay/loop request.
            query = urlencode([(k, v) for k, v in params if k == "h" or (k == "dnt" and v == "1")])
            return urlunsplit((url.scheme, url.netloc, url.path, query, ""))
        if (url.netloc == "www.youtube.com" and re.fullmatch(r"/embed/[A-Za-z0-9_-]{11}", url.path)
                and all((k == "feature" and v == "oembed") or (k == "start" and re.fullmatch(r"[0-9]+", v))
                        for k, v in params)):
            return urlunsplit((url.scheme, url.netloc, url.path,
                               urlencode([(k, v) for k, v in params if k == "start"]), ""))
        return None

    def card_link(card):
        # A button-card has navigational icon artwork and a single real label.
        def has(node, tag, name):
            return node.tag == tag and name in (node.attrs.get("class") or "").split()
        def elements(node):
            return [c for c in node.children if isinstance(c, _Node) and not c.skip]
        def only_elements(node):
            return not any(isinstance(c, str) and c.strip() for c in node.children)
        href = card.attrs.get("href", "")
        if not has(card, "a", "card") or not only_elements(card) or not re.fullmatch(r"https://[^\s()<>]+", href):
            return None
        parts = elements(card)
        if (len(parts) != 2 or not has(parts[0], "div", "card__grid") or _text_of(parts[0]).strip()
                or elements(parts[0]) or not has(parts[1], "div", "card__body") or not only_elements(parts[1])):
            return None
        body = elements(parts[1])
        if (len(body) != 3 or not has(body[0], "figure", "card__image") or not has(body[1], "div", "card__text")
                or not has(body[2], "div", "card__link") or _text_of(body[2]).strip() or elements(body[2])):
            return None
        pictures = elements(body[0])
        label = " ".join(_text_of(body[1]).split())
        if (len(pictures) != 1 or pictures[0].tag != "img" or not only_elements(body[0]) or elements(body[1])
                or not label or pictures[0].attrs.get("alt") != label + " icon"):
            return None
        link = _Node("a", {"href": href})
        link.children = [label]
        p = _Node("p")
        p.children = [link]
        return p

    def is_promo_figure(node):
        if (node.tag != "figure" or "post-content-cta" not in (node.attrs.get("class") or "").split()
                or _text_of(node).strip()):
            return False
        children = [c for c in node.children if isinstance(c, _Node) and not c.skip]
        if len(children) != 1 or children[0].tag != "a":
            return False
        link = children[0]
        images = [c for c in link.children if isinstance(c, _Node) and not c.skip]
        return (len(images) == 1 and images[0].tag == "img"
                and (link.attrs.get("href") or "").startswith("https://www.ai21.com/")
                and (images[0].attrs.get("src") or "").startswith("https://www.ai21.com/wp-content/uploads/")
                and ((images[0].attrs.get("alt") or "").startswith("Learn more")
                     or ((link.attrs.get("href") or "").rstrip("/") == "https://www.ai21.com/contact-sales"
                         and (images[0].attrs.get("alt") or "").endswith("Book a demo"))))

    def responsive_figure(node, role):
        # WordPress can publish a desktop overview and several mobile detail charts.
        # Require the publisher's explicit viewport classes and a single image shape.
        def elements(value):
            if any(isinstance(c, str) and c.strip() for c in value.children):
                return None
            return [c for c in value.children if isinstance(c, _Node) and not c.skip]
        if node.tag != "div" or not {"wp-block-image", role} <= set((node.attrs.get("class") or "").split()):
            return None
        children = elements(node)
        if children is None or len(children) != 1 or children[0].tag != "figure":
            return None
        children = elements(children[0])
        if not children or len(children) > 2 or (len(children) == 2 and children[1].tag != "figcaption"):
            return None
        caption = " ".join(_text_of(children[1]).split()) if len(children) == 2 else ""
        picture = children[0]
        href = ""
        if picture.tag == "a":
            href = picture.attrs.get("href", "")
            child = elements(picture)
            if child is None or len(child) != 1:
                return None
            picture = child[0]
        src = picture.attrs.get("src", "")
        if picture.tag != "img" or not src.startswith("https://www.ai21.com/wp-content/uploads/"):
            return None
        if href and not href.startswith("https://www.ai21.com/wp-content/uploads/"):
            return None
        return href or src, caption

    def normalize_responsive_groups(node):
        # Mobile images are readable at all widths. Keep them once and make the
        # overview a link only when the last mobile caption exactly matches the
        # desktop caption, with no other content or captions intervening.
        parts = node.children
        for i, child in enumerate(parts):
            if not isinstance(child, _Node) or child.skip or not (desktop := responsive_figure(child, "hidden-mobile")):
                continue
            if not desktop[1]:
                continue
            j = i + 1
            mobile = []
            while j < len(parts):
                item = parts[j]
                j += 1
                if isinstance(item, str) and not item.strip():
                    continue
                if not isinstance(item, _Node) or item.skip or not (info := responsive_figure(item, "hidden-desktop")):
                    break
                mobile.append(info)
            if not mobile or mobile[-1][1] != desktop[1] or any(x[1] for x in mobile[:-1]):
                continue
            link = _Node("a", {"href": desktop[0]})
            link.children = ["View desktop overview"]
            p = _Node("p")
            p.children = [link]
            parts[i] = p

    def static_code_grid(node):
        # Render the author's paired key/comment rows, never the embedded copy JS.
        def has(n, tag, cls):
            return n.tag == tag and cls in (n.attrs.get("class") or "").split()
        def elements(n):
            if any(isinstance(c, str) and c.strip() for c in n.children):
                return None
            return [c for c in n.children if isinstance(c, _Node) and not c.skip]
        if not has(node, "div", "ai21-wrap"):
            return None
        children = elements(node)
        if children is None or len(children) != 2 or not has(children[0], "div", "ai21-copy-wrap") or not has(children[1], "div", "ai21-grid"):
            return None
        # The parser already drops button labels and marks the button skipped.
        copy = [c for c in children[0].children if isinstance(c, _Node)]
        if (len(copy) != 1 or not has(copy[0], "button", "ai21-cbtn") or not copy[0].skip
                or any(isinstance(c, str) and c.strip() for c in children[0].children)):
            return None
        cells = elements(children[1])
        if not cells or len(cells) % 2:
            return None
        out = _Node("ul")
        for key, comment in zip(cells[::2], cells[1::2]):
            if not has(key, "div", "ai21-col-code") or not has(comment, "div", "ai21-col-comment"):
                return None
            if any(n.tag != "span" or any(isinstance(c, _Node) for c in n.children)
                   for cell in (key, comment) for n in cell.children if isinstance(n, _Node)):
                return None
            value = _text_of(key).strip()
            note = " ".join(_text_of(comment).split())
            if not re.fullmatch(r"[A-Za-z0-9_(),]+", value) or not note.startswith("# "):
                return None
            code = _Node("code")
            code.children = [value]
            li = _Node("li")
            li.children = [code, " — " + note[2:]]
            out.children.append(li)
        return out

    def numbered_code(node):
        # AI21 author code cards use <i class="n"> for line numbers (not source code).
        if node.tag != "div" or "ai21c" not in (node.attrs.get("class") or "").split():
            return None
        parts = [c for c in node.children if isinstance(c, _Node) and not c.skip]
        if (len(parts) != 2 or parts[0].tag != "div" or "h" not in (parts[0].attrs.get("class") or "").split()
                or _text_of(parts[0]).strip() or parts[1].tag != "pre"
                or any(isinstance(c, str) and c.strip() for c in node.children)):
            return None
        pre = parts[1]
        kids = [c for c in pre.children if isinstance(c, _Node) and not c.skip]
        if len(kids) != 1 or kids[0].tag != "code" or any(isinstance(c, str) and c.strip() for c in pre.children):
            return None
        code = kids[0]
        # Require one consecutive explicit index per source line, at column zero.
        count = 0
        beginning = True
        keep = []
        for c in code.children:
            if isinstance(c, _Node) and c.tag == "i" and (c.attrs.get("class") or "").split() == ["n"]:
                if not beginning or _text_of(c) != str(count + 1):
                    return None
                count += 1
                beginning = False
                continue
            if beginning:
                return None
            raw = c if isinstance(c, str) else _text_of(c)
            if "\n" in raw:
                if not isinstance(c, str) or raw.count("\n") != 1 or not raw.endswith("\n"):
                    return None
                beginning = True
            keep.append(c)
        if count < 2 or beginning:
            return None
        code.children = keep
        return pre

    def interactive_figure(node):
        """Known author charts: static accessible data and an original figure link."""
        def elements(n):
            if any(isinstance(c, str) and c.strip() for c in n.children):
                return []
            return [c for c in n.children if isinstance(c, _Node)]

        def cls(n, tag, name):
            return n.tag == tag and name in (n.attrs.get("class") or "").split()

        def label(n):
            return (n.attrs.get("aria-label") or "").strip() if n.tag == "svg" and n.attrs.get("role") == "img" else ""

        def paragraph(text):
            p = _Node("p")
            p.children = [text]
            return p

        ident = node.attrs.get("id")
        parts = elements(node)
        if node.tag != "div" or len(parts) != 1:
            return None
        card = parts[0]
        children = elements(card)
        out = _Node("div")
        if ident == "aoa-dither" and cls(card, "div", "dth-card") and len(children) == 6:
            title, pitch, controls, drawing, timeline, chart = children
            if (title.tag != "h2" or not cls(pitch, "p", "dth-pitch") or not cls(controls, "div", "dth-ctl")
                    or not cls(timeline, "div", "dth-title") or not label(drawing) or not label(chart)
                    or drawing.attrs.get("id") != ident + "-svg" or chart.attrs.get("id") != ident + "-chart"
                    or not any(c.tag == "input" and c.attrs.get("type") == "range" for c in elements(controls))):
                return None
            out.children = [title, pitch]
        elif (ident == "aoa-fd3" and node.attrs.get("role") == "group" and node.attrs.get("aria-label")
                and cls(card, "div", "fd3-card") and len(children) == 4):
            head, legend, grid, note = children
            graphs = elements(grid)
            if (not cls(head, "div", "fd3-head") or not cls(legend, "div", "fd3-key")
                    or not cls(grid, "div", "fd3-grid") or not cls(note, "div", "fd3-note")
                    or len(graphs) != 4 or not all(label(g) for g in graphs)
                    or [g.attrs.get("id") for g in graphs] != ["fd3-TL", "fd3-TR", "fd3-BL", "fd3-BR"]
                    or not any(cls(c, "button", "fd3-replay") for c in elements(head))):
                return None
            out.children = [paragraph(node.attrs["aria-label"])]
            rows = _Node("ul")
            for g in graphs:
                li = _Node("li")
                li.children = [label(g)]
                rows.children.append(li)
            out.children.extend([rows, note])
        else:
            return None
        link = _Node("a", {"href": urljoin(base_url, "#" + ident)})
        link.children = ["View original interactive figure"]
        p = _Node("p")
        p.children = [link]
        out.children.append(p)
        return out

    def walk(node):
        if node.tag in {"pre", "code"}:
            return
        normalize_responsive_groups(node)
        for i, child in enumerate(node.children):
            if not isinstance(child, _Node):
                continue
            if not child.skip and (pre := numbered_code(child)) is not None:
                node.children[i] = pre
                continue
            if not child.skip and (figure := interactive_figure(child)) is not None:
                node.children[i] = figure
                continue
            if not child.skip and (grid := static_code_grid(child)) is not None:
                node.children[i] = grid
                continue
            if not child.skip and is_promo_figure(child):
                child.skip = True
                continue
            if (node.tag == "div" and "cards-list" in (node.attrs.get("class") or "").split()
                    and not child.skip and (link := card_link(child)) is not None):
                node.children[i] = link
                continue
            if child.tag == "strong" and not child.skip:
                # WP list labels wrap a terminating <br> inside <strong>.
                # Move only that exact delimiter outside emphasis, retaining prose.
                if (node.tag == "li" and child.children and isinstance(child.children[-1], _Node)
                        and child.children[-1].tag == "br" and _text_of(child).strip()
                        and i + 1 < len(node.children) and isinstance(node.children[i + 1], str)
                        and node.children[i + 1].strip()):
                    child.children.pop()
                    node.children[i + 1] = ": " + node.children[i + 1].lstrip()
                elif _text_of(child) == "\u200d":
                    child.skip = True
                    continue
            if child.tag == "iframe":
                url = destination(child.attrs.get("src", ""))
                if url and ("allowfullscreen" in child.attrs or "fullscreen" in (child.attrs.get("allow") or "").split("; ")):
                    link = _Node("a", {"href": url})
                    link.children = ["Watch video"]
                    if node.tag in {"p", "span", "li"}:
                        node.children[i] = link
                    else:
                        paragraph = _Node("p")
                        paragraph.children = [link]
                        node.children[i] = paragraph
                continue
            if not child.skip:
                walk(child)

    for article in _iter_nodes(root):
        classes = set((article.attrs.get("class") or "").split())
        if (article.tag == "article" and not article.skip
                and ({"post-content", "c-content"} <= classes or classes == {"entry-content"})):
            walk(article)


def _hf_repair_setext_metadata_fence(body) -> None:
    """Repair a model-card YAML example misparsed as two setext headings.

    HF Markdown rendering can consume the two YAML `---` lines as h2
    underlines when the opening fence is swallowed by a preceding paragraph.
    The closing fence then becomes the start of a pre containing the authored
    Markdown following the example. Require the exact structural evidence;
    never reinterpret ordinary headings or arbitrary preformatted content.
    """
    for parent in [body, *list(_iter_nodes(body))]:
        items = [(i, c) for i, c in enumerate(parent.children)
                 if not isinstance(c, str) or c.strip()]
        for (i, a), (_, b), (j, c) in zip(items, items[1:], items[2:]):
            if not all(isinstance(n, _Node) and not n.skip for n in (a, b, c)):
                continue
            if (a.tag, b.tag, c.tag) != ('h2', 'h2', 'pre'):
                continue
            spans = [[v for v in n.children if isinstance(v, _Node)
                      and v.tag == 'span' and not v.skip] for n in (a, b)]
            if any(len(v) != 1 for v in spans):
                continue
            label = _text_of(spans[0][0]).strip()
            match = re.search(r'\n```(sh|yaml|yml)$', label)
            metadata = _text_of(spans[1][0]).strip()
            tail = _text_of(c).strip()
            if (not match or '.md' not in label or not metadata.startswith('tags:\n- ')
                    or not re.search(r'(?m)^model-index:\n- name: ', metadata)
                    or not re.search(r'(?m)^  results:\s*$', metadata)
                    or '```' in metadata or not re.search(r'(?m)^## \S', tail)
                    or '```' in tail or not tail.startswith(('Now ', 'Then ', 'Add ', 'Next '))):
                continue
            intro = _inline(spans[0][0]).rsplit('```', 1)[0].strip()
            if not intro:
                continue
            markdown = intro + '\n\n```' + match[1] + '\n---\n' + metadata + '\n---\n```\n\n' + tail
            parent.children[i:j+1] = [markdown]
            break


def _skip_hf_html_widgets(root, page_path: str) -> None:
    """Hugging Face 文章模板的投票组件、作者卡片、评论登录提示与文件上传控件。"""
    for node in _iter_nodes(root):
        if node.skip:
            continue
        classes = (node.attrs.get("class") or "").split()
        target = node.attrs.get("data-target")
        if (page_path.startswith("/blog/") and node.tag == "div"
                and {"mx-auto", "border-t", "max-w-7xl"} <= set(classes)
                and any(c.tag == "p" and _text_of(c).strip() in
                        {"More Articles from our Blog", "More from this author"} for c in _iter_nodes(node))
                and any(c.attrs.get("data-target") == "BlogThumbnail" for c in _iter_nodes(node))):
            # The whole sibling recommendation grid is UI, not authored prose.
            # Require its exact template markers; never discard an ordinary heading.
            node.skip = True
        elif (page_path.startswith("/blog/") and node.tag == "div"
              and any(isinstance(c, _Node) and c.tag == "h2"
                      and re.fullmatch(r"(?:Models|Datasets|Spaces) mentioned in this article\s+\d+",
                                       " ".join(_text_of(c).split())) for c in node.children)
              and any(isinstance(c, _Node) and c.tag == "nav"
                      and (any(n.tag == "article" and "overview-card-wrapper" in
                               (n.attrs.get("class") or "").split() for n in _iter_nodes(c))
                           or ({"flex-col", "space-y-3", "pb-1.5"} <= set((c.attrs.get("class") or "").split())
                               and any(n.tag == "article" and any(a.tag == "a" and
                                       re.fullmatch(r"(?:https://huggingface\.co)?/spaces/[^/]+/[^/?#]+",
                                                    a.attrs.get("href") or "") for a in _iter_nodes(n))
                                       for n in _iter_nodes(c))))
                      for c in node.children)
              and all(not isinstance(c, _Node) or c.tag in {"h2", "nav"} for c in node.children)):
            # Automatically generated model/index cards duplicate the author's links.
            # Their nav is normally skipped, leaving a misleading empty heading.
            node.skip = True
        elif page_path.startswith("/blog/") and node.tag == "div" and target == "InferenceWidget":
            # The embedded live inference control is not archival article prose.
            # Preserve only the model explicitly identified by its structured payload.
            try:
                props = json.loads(node.attrs.get("data-props") or "{}")
                model = props.get("model")
                model_id = model.get("id") if isinstance(model, dict) else None
                # Legacy table-QA widgets omit modelId but retain an independently
                # checkable author, public model flags, the exact old HF API origin,
                # and an authored example in structured widgetData. Archive the
                # fixed example, never the live control or its status.
                if (isinstance(model_id, str)
                        and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", model_id)
                        and not any(part in {".", ".."} for part in model_id.split("/"))
                        and "modelId" not in model
                        and model.get("author") == model_id.split("/")[0]
                        and model.get("private") is False and model.get("gated") is False
                        and model.get("cardExists") is True
                        and model.get("pipeline_tag") == "table-question-answering"
                        and props.get("apiUrl") == "https://api-inference.huggingface.co"):
                    examples = model.get("widgetData")
                    if isinstance(examples, list) and len(examples) == 1 and isinstance(examples[0], dict):
                        example = examples[0]
                        question, columns = example.get("text"), example.get("table")
                        def cell(v):
                            return isinstance(v, (str, int, float)) and len(str(v)) <= 500 and "\n" not in str(v)
                        if (isinstance(question, str) and 0 < len(question) <= 1000
                                and "\n" not in question
                                and isinstance(columns, dict) and 1 <= len(columns) <= 20
                                and all(isinstance(k, str) and cell(k) and isinstance(v, list)
                                        and 1 <= len(v) <= 100 and all(cell(x) for x in v)
                                        for k, v in columns.items())
                                and len({len(v) for v in columns.values()}) == 1):
                            link = _Node("a", {"href": "https://huggingface.co/" + model_id})
                            code = _Node("code", {})
                            code.children = [model_id]
                            link.children = [code]
                            ref, prompt = _Node("p"), _Node("p")
                            ref.children = [link]
                            prompt.children = ["Example question: " + question]
                            table, header, tbody = _Node("table"), _Node("thead"), _Node("tbody")
                            row = _Node("tr")
                            for k in columns:
                                th = _Node("th")
                                th.children = [k]
                                row.children.append(th)
                            header.children = [row]
                            for values in zip(*columns.values()):
                                row = _Node("tr")
                                for value in values:
                                    td = _Node("td")
                                    td.children = [str(value)]
                                    row.children.append(td)
                                tbody.children.append(row)
                            table.children = [header, tbody]
                            node.tag, node.attrs, node.children = "div", {}, [ref, prompt, table]
                            continue
                if (isinstance(model_id, str) and model_id == model.get("modelId")
                        and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", model_id)
                        and not any(part in {".", ".."} for part in model_id.split("/"))):
                    # The template often renders the author's model link immediately
                    # before the widget. Do not emit a second identical link.
                    has_link = any(
                        isinstance(prior, _Node) and prior.tag == "a" and current is node
                        and urljoin("https://huggingface.co/", prior.attrs.get("href") or "")
                            == "https://huggingface.co/" + model_id
                        for parent in _iter_nodes(root)
                        for prior, current in zip(
                            [c for c in parent.children if not isinstance(c, str) or c.strip()],
                            [c for c in parent.children if not isinstance(c, str) or c.strip()][1:]))
                    if has_link:
                        node.skip = True
                        continue
                    link = _Node("a", {"href": "https://huggingface.co/" + model_id})
                    code = _Node("code", {})
                    code.children = [model_id]
                    link.children = [code]
                    node.tag, node.attrs, node.children = "p", {}, [link]
            except (ValueError, AttributeError, TypeError):
                pass
        elif (node.tag == "div" and target == "UpvoteControl"
                and "SVELTE_HYDRATER" in classes
                and any(isinstance(child, _Node) and child.tag == "dialog" for child in node.children)):
            node.skip = True
        elif (node.tag == "div" and target == "BlogAuthorsByline"
                and "SVELTE_HYDRATER" in classes
                and any((c.tag == "span" and "fullname" in (c.attrs.get("class") or "").split())
                        or (c.tag == "img" and (c.attrs.get("alt") or "").endswith("'s avatar"))
                        for c in _iter_nodes(node))):
            node.skip = True
        elif (page_path.startswith("/papers/") and node.tag == "div"
                and any(isinstance(c, _Node) and c.tag == "a"
                        and f"login?next={page_path}" in unquote(c.attrs.get("href") or "")
                        and "Upvote" in _text_of(c)
                        for c in node.children)
                and any(isinstance(c, _Node) and c.tag == "ul" for c in node.children)):
            node.skip = True
        elif node.tag == "p" and _hf_login_matches(_inline(node).strip(), page_path):
            node.skip = True
        elif node.tag == "label" and any(
                child.tag == "input" and child.attrs.get("type") == "file"
                for child in _iter_nodes(node)):
            label = " ".join(_text_of(node).split())
            desktop, _, mobile = label.partition(".")
            if (_HF_UPLOAD_MEDIA_RE.fullmatch(desktop)
                    and (not mobile.strip() or _HF_UPLOAD_IMAGE_RE.fullmatch(mobile.strip()))):
                node.skip = True


def _groq_commit(page) -> bool:
    return (page.hostname == "github.com"
            and bool(re.fullmatch(r"/groq/groq-changelog/commit/[0-9a-f]{40}", page.path)))


def _groq_file_excerpt(entry: dict) -> str:
    """Use the post-change Markdown in a contiguous excerpt. Keep ambiguous edits as a diff."""
    rows = entry["diffLines"]
    if (not rows or entry.get("truncatedReason") or entry.get("collapsed")
            or entry.get("isBinary") or entry.get("isTooBig")):
        raise ValueError("incomplete diff")
    prefixes = {"HUNK": "@@ ", "ADDITION": "+", "DELETION": "-", "CONTEXT": " "}
    for row in rows:
        if not row["text"].startswith(prefixes[row["type"]]):
            raise ValueError("invalid diff line")
    kinds = Counter(row["type"] for row in rows)
    if (rows[0]["type"] != "HUNK" or kinds["ADDITION"] != entry["linesAdded"]
            or kinds["DELETION"] != entry["linesDeleted"]):
        raise ValueError("incomplete diff lines")

    if entry["path"].endswith(".md") and kinds["HUNK"] == 1 and kinds["ADDITION"]:
        after = [row["text"][1:] for row in rows if row["type"] in ("ADDITION", "CONTEXT")]
        hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", rows[0]["text"])
        if not hunk or len(after) != int(hunk[2] or 1):
            raise ValueError("incomplete Markdown hunk")
        text = "\n".join(after).strip("\n")
        # A hunk may start/end inside a code sample. Only unwrap from a recognizable
        # document boundary and when every opening fence has its own closing line.
        starts_at_section = hunk[1] == "1" or re.match(r"^(?:#{1,6} |\*\*[^\n]+\*\*\s*\n)", text)
        if starts_at_section and all(
            len(block) > 1 and _closes_fence(_MARKDOWN_FENCE_RE.match(after[block.stop - 1]),
                                              _MARKDOWN_FENCE_RE.match(after[block.start])[1])
            for block in _fence_ranges(after)
        ):
            return text
    return _fenced_code("\n".join(row["text"] for row in rows), "diff")


def _groq_console_changelog(raw: str, requested_url: str, final_url: str,
                            expected_date: str, today: str | None = None) -> str | None:
    """An official .md section must match both its anchor and publication date."""
    page = urlsplit(requested_url)
    if page.hostname != "console.groq.com" or page.path != "/docs/changelog.md" or not page.fragment:
        return None
    final = urlsplit(final_url or requested_url)
    if final.hostname != page.hostname or final.path != page.path or not expected_date:
        return ""
    from crawler_llm_intel import _md_changelog_sections
    matches = [body for day, _title, anchor, body in _md_changelog_sections(raw, today)
               if day == expected_date and unquote(anchor) == unquote(page.fragment)]
    if len(matches) != 1:
        return ""
    body = matches[0]
    # Mintlify emits a separate code-copy label. Retain the actual curl source
    # unchanged and set the fence language only when the next line is curl.
    return re.sub(r"(?m)^curl\n\n```\n(?=curl\s)", "```bash\n", body)


def _groq_blob_changelog(payload, page, fragment="", expected_date=""):
    """Use the official immutable GitHub Markdown section, not a guessed anchor.

    Returns None for unrelated URLs; empty fields denote an unverified match
    so callers cannot fall back to a whole changelog under the wrong heading.
    """
    match = re.fullmatch(r"/groq/groq-changelog/blob/([0-9a-f]{40})/CHANGELOG\.md", page.path)
    if page.hostname != "github.com" or not match:
        return None
    try:
        data = json.loads(payload)["payload"]
        layout, route = data["codeViewLayoutRoute"], data["codeViewBlobRoute"]
        ref, repo = layout["refInfo"], layout["repo"]
        if (ref["currentOid"] != match[1] or ref["name"] != match[1] or
                layout["path"] != "CHANGELOG.md" or repo["ownerLogin"] != "groq" or
                repo["name"] != "groq-changelog" or route["richTextTruncated"]):
            return "", "", ""
        lines = data["codeViewBlobLayoutRoute.StyledBlob"]["rawLines"]
        if not isinstance(lines, list) or not all(isinstance(line, str) for line in lines):
            return "", "", ""
        if not fragment:
            return "Groq Changelog", "", "\n".join(lines).strip()
        entries = [x for x in route["headerInfo"]["toc"]
                   if x.get("level") == 3 and x.get("anchor") == fragment]
        if len(entries) != 1:
            return "", "", ""
        title = entries[0]["text"]
        start = [i for i, line in enumerate(lines) if line.strip() == "### " + title]
        if len(start) != 1:
            return "", "", ""
        begin = start[0]
        day = ""
        for line in reversed(lines[:begin]):
            if line.startswith("## "):
                m = re.match(r"^## (\d{4}-\d{2}-\d{2})(?:\s|$)", line)
                day = _publication_day(m[1], display=True) if m else ""
                break
        if not day or (expected_date and expected_date != day):
            return "", "", ""
        end = next((j for j in range(begin+1, len(lines))
                    if re.match(r"^#{1,3}\s", lines[j])), len(lines))
        body = "\n".join(lines[begin:end]).strip()
        if len(lines[begin:end]) < 2 or not body:
            return "", "", ""
        return title, day, body
    except (ValueError, TypeError, KeyError, AttributeError):
        return "", "", ""


def _groq_commit_date(payload: str, url: str) -> tuple[str, tuple[str, ...]]:
    """GitHub commit Atom dates use UTC; retain the explicit offset day as an alias."""
    try:
        commit = json.loads(payload)["payload"]["commitRoute"]["commit"]
        if commit["oid"] != url.rsplit("/", 1)[-1] or urljoin(url, commit["url"]) != url:
            return "", ()
        stamp = datetime.fromisoformat(commit["committedDate"])
        if stamp.tzinfo is None:
            return "", ()
        utc = stamp.astimezone(timezone.utc).date().isoformat()
        local = stamp.date().isoformat()
        return utc, tuple(dict.fromkeys((utc, local)))
    except (ValueError, TypeError, KeyError):
        return "", ()


def _groq_blog_date(root, page) -> str:
    """Select the Groq article header date, never a nearby recommendation."""
    if page.hostname not in {"groq.com", "www.groq.com"} or not page.path.startswith("/blog/"):
        return ""
    canonical = [n.attrs.get("href", "") for n in _iter_nodes(root)
                 if n.tag == "link" and n.attrs.get("rel") == "canonical"]
    og = [n.attrs.get("content", "") for n in _iter_nodes(root)
          if n.tag == "meta" and n.attrs.get("property") == "og:url"]
    def matches(url, paths):
        actual = urlsplit(url)
        return actual.hostname in {"groq.com", "www.groq.com"} and actual.path.rstrip("/") in paths
    path = page.path.rstrip("/")
    if len(canonical) > 1 or len(og) > 1:
        return ""
    if og and not matches(og[0], {path}):
        return ""
    if canonical:
        # Older URLs are still listed without /blog in the canonical tag;
        # require the exact current og:url for that legacy alias.
        if not matches(canonical[0], {path} | ({path.removeprefix("/blog")} if og else set())):
            return ""
    elif not og:
        return ""
    times = [n.attrs.get("datetime", "") for n in _iter_nodes(root)
             if n.tag == "time" and any(c.startswith("ArticleLayout_date__")
                                        for c in (n.attrs.get("class") or "").split())]
    if len(times) != 1:
        return ""
    return _publication_day(times[0], display=True)


def _groq_commit_markdown(payload: str, url: str) -> str:
    """Read GitHub's original diff lines. A partial payload must never fall back to its UI table."""
    try:
        route = json.loads(payload)["payload"]["commitRoute"]
        if (route["commit"]["oid"] != url.rsplit("/", 1)[-1] or route["moreDiffsToLoad"]
                or route["asyncDiffLoadInfo"]["truncated"]
                or route["headerInfo"]["filesChanged"] != len(route["diffEntryData"])):
            return ""
        sections = []
        for entry in route["diffEntryData"]:
            path = entry["path"]
            digest = hashlib.sha256(path.encode("utf-8")).hexdigest()
            sections.extend((f"### [{path}]({url}#diff-{digest})",
                             f"Lines changed: {entry['linesAdded']} additions & {entry['linesDeleted']} deletions",
                             _groq_file_excerpt(entry)))
        return "\n\n".join(sections)
    except (KeyError, TypeError, ValueError, AttributeError):
        return ""


def _openai_intelligent_ui(root, page, title: str, date: str) -> Tuple[str, str]:
    """Normalize the article's animated hero and interactive figures, not body prose."""
    if (page.hostname != "openai.com"
            or page.path.rstrip("/") != "/index/how-we-built-intelligent-ui"):
        return title, date

    def token(node, name):
        return name in (node.attrs.get("class") or "").split()

    def children(node):
        return (item for item in node.children if isinstance(item, _Node) and not item.skip)

    nodes = [node for node in _iter_nodes(root) if not node.skip]
    metadata = {}
    # Head/meta nodes inherit skip; read their attributes without exposing them as prose.
    for node in _iter_nodes(root):
        if node.tag == "meta":
            key = node.attrs.get("property") or node.attrs.get("name")
            if key in {"og:title", "twitter:title"}:
                metadata[key] = (node.attrs.get("content") or "").strip()

    for hero in nodes:
        if hero.tag != "section" or not token(hero, "-UC1_W_root"):
            continue
        # The article copy itself lives inside the animated canvas. Promote its
        # explicit content regions before dropping the layout and live controls.
        hero_nodes = list(_iter_nodes(hero))
        for item in hero_nodes:
            if item.tag == "div" and "data-structure" in item.attrs and token(item, "-UC1_W_canvas"):
                copy = [part for part in _iter_nodes(item) if not part.skip and (
                    part.attrs.get("data-article-hero-copy-region") in {"meta", "headline", "subhead"}
                    or (part.attrs.get("data-article-hero-copy-region") == "support" and part.tag == "p")
                )]
                if [part.attrs["data-article-hero-copy-region"] for part in copy] == [
                        "meta", "headline", "subhead", "support"]:
                    item.children = copy
                    published = next((child for child in children(copy[0])
                                      if child.tag == "p"), None)
                    if published is not None:
                        try:
                            date = datetime.strptime(_text_of(published).strip(), "%B %d, %Y").date().isoformat()
                        except ValueError:
                            pass
            elif item.tag == "span" and item.attrs.get("role") == "status" and token(item, "sr-only"):
                item.skip = True
            elif item.tag == "h1" and any(
                    token(child, "-UC1_W_word") and not _text_of(child).strip()
                    for child in children(item)):
                restored = metadata.get("og:title")
                if restored and restored == metadata.get("twitter:title"):
                    item.children = [restored]
                    title = restored

    widgets = {
        # The bake-sale widget intentionally stays intact: it contains the
        # authored Markdown/JavaScript/JSX examples, not just live demo output.
        "rzTn8q_root", "k0QfKa_comparison", "jpIxlW_responses",
        "sULh4q_root", "Sv7QHW_root", "FnjH1q_root", "YHZc8q_root",
    }
    url = page._replace(query="", fragment="").geturl()
    # The article has genuine section-heading IDs, but interactive figures have
    # no IDs of their own. Link the nearest preceding uniquely identified
    # heading, never an inferred slug or an unrelated UI control ID.
    id_counts = Counter(node.attrs.get("id") for node in nodes if node.attrs.get("id"))
    section_anchor = ""
    for figure in nodes:
        anchor = figure.attrs.get("id") or ""
        if anchor and re.fullmatch(r"[a-zA-Z0-9_-]+", anchor) and figure.tag in {"div", "h2", "h3"}:
            headings = [node for node in [figure, *_iter_nodes(figure)] if not node.skip and node.tag in {"h2", "h3"}]
            if len(headings) == 1 and _text_of(figure).strip() == _text_of(headings[0]).strip():
                section_anchor = anchor if id_counts[anchor] == 1 else ""
        if figure.tag != "figure" or figure.attrs.get("data-updated-ui") != "true":
            continue
        parts = list(children(figure))
        captions = [part for part in parts if part.tag == "figcaption"]
        if len(captions) != 1:
            continue
        comparison = next((part for part in parts if token(part, "jZau1a_comparison")
                           and any(child.tag == "table" for child in _iter_nodes(part))), None)
        if comparison is not None:
            # The colored dots are ratings, not blank data cells. The page provides
            # the complete values alongside the marks as their accessible names.
            for cell in _iter_nodes(comparison):
                if cell.tag != "td" or _text_of(cell).strip():
                    continue
                marks = [mark for mark in children(cell) if mark.tag == "span"
                         and token(mark, "jZau1a_mark") and mark.attrs.get("role") == "img"]
                if len(marks) == 1 and marks[0].attrs.get("aria-label") in {"Limited", "Partial", "Strong"}:
                    cell.children = [marks[0].attrs["aria-label"]]
            # The visual legend is redundant once the values are in the Markdown table.
            figure.children = [part for part in parts if part is comparison or part is captions[0]]
            continue
        demo = next((part for part in parts if widgets.intersection(
            (part.attrs.get("class") or "").split())), None)
        if demo is None:
            # The code example is authored content. Its nested decorative
            # attribution badge is not an additional code example or result.
            bake = next((part for part in parts if token(part, "u095Qa_root")), None)
            if bake is not None:
                for sibling in parts:
                    if (sibling.tag == "div" and sibling is not bake and token(sibling, "mt-3")
                            and _text_of(sibling).strip() == "Made with ChatGPT"):
                        sibling.skip = True
                for badge in _iter_nodes(bake):
                    if (badge.tag == "span" and token(badge, "min-h-[27px]")
                            and token(badge, "inline-flex") and _text_of(badge).strip() == "Made with ChatGPT"):
                        badge.skip = True
            continue
        # Keep static stills and the source caption. The live component's duplicate
        # states, simulated answers and controls cannot be represented by a text scrape.
        stills = {}
        wrappers = {}
        for anchor in _iter_nodes(demo):
            if anchor.skip or anchor.tag != "a" or not anchor.attrs.get("href"):
                continue
            content = [child for child in anchor.children
                       if isinstance(child, _Node) or child.strip()]
            if len(content) == 1 and isinstance(content[0], _Node) and content[0].tag == "img":
                wrappers[content[0]] = anchor
        for image in _iter_nodes(demo):
            if image.tag == "img" and not image.skip and image.attrs.get("src"):
                stills.setdefault(image.attrs["src"], wrappers.get(image, image))
        images = [_Node("p") for _ in stills]
        for block, image in zip(images, stills.values()):
            block.children = [image]
        link = _Node("a", {"href": url + ("#" + section_anchor if section_anchor else "")})
        link.children = ["View the interactive figure in the original article"]
        fallback = _Node("p")
        fallback.children = [link]
        # Replace only the verified component, retaining sibling source material.
        i = figure.children.index(demo)
        figure.children[i:i + 1] = [*images, fallback]
        for badge in parts:
            if badge.tag == "div" and badge is not demo and token(badge, "mt-3") \
                    and _text_of(badge).strip() == "Made with ChatGPT":
                badge.skip = True
    return title, date


def _openai_structured_article_date(root, page, html: str) -> str:
    """Read an exact canonical Article record when an older case study hides its date."""
    if page.hostname != "openai.com" or not page.path.strip("/") or page.fragment:
        return ""
    try:
        canonical = [urlsplit(n.attrs.get("href", "")) for n in _iter_nodes(root)
                     if n.tag == "link" and n.attrs.get("rel") == "canonical"]
    except ValueError:
        return ""
    if (len(canonical) != 1 or canonical[0].scheme != "https"
            or canonical[0].netloc != "openai.com"
            or canonical[0].path.rstrip("/") != page.path.rstrip("/")):
        return ""
    from ops.openai_article_media import _flight_payload
    slug = page.path.strip("/")
    pattern = (r'"slug"\s*:\s*"' + re.escape(slug)
               + r'"\s*,\s*"publicationDateText"\s*:\s*"([^"\\]+)"\s*,\s*"pageType"\s*:\s*"Article"')
    labels = re.findall(pattern, _flight_payload(html))
    days = {_publication_day(label, display=True) for label in labels}
    return next(iter(days)) if len(days) == 1 and "" not in days else ""


def _openai_article_hero(root) -> str | None:
    """Return the hero's publication date, never another article's card date."""
    headings = [n for n in _iter_nodes(root)
                if n.tag == "h1" and n.attrs.get("data-article-hero-copy-region") == "headline" and not n.skip]
    if len(headings) != 1:
        return None
    for parent in (headings[0], *_iter_nodes(headings[0])):
        if parent.skip:
            continue
        for child in parent.children:
            if (not isinstance(child, _Node) or child.attrs.get("aria-hidden") != "true"
                    or not any({"data-hit-index", "data-letter-index", "data-flare-letter"} & n.attrs.keys()
                               for n in _iter_nodes(child))):
                continue
            if any((isinstance(s, str) and s.strip()) or (s is not child and isinstance(s, _Node)
                    and not s.skip and s.attrs.get("aria-hidden") != "true" and _text_of(s).strip())
                   for s in parent.children):
                child.skip = True
    dates = set()
    found_publication_label = False
    for node in _iter_nodes(root):
        if node.attrs.get("data-article-hero-copy-region") != "meta" or node.skip:
            continue
        for p in node.children:
            if not isinstance(p, _Node) or p.skip:
                continue
            classes = set((p.attrs.get("class") or "").split())
            if not ((p.tag == "p" and {"text-meta", "text-primary-100"} <= classes)
                    or (p.tag == "span" and {"text-meta", "text-primary-60"} <= classes)):
                continue
            found_publication_label = True
            if day := _publication_day(_text_of(p), display=True):
                dates.add(day)
    return (dates.pop() if len(dates) == 1 else "") if found_publication_label else None


def _anthropic_feature_hero(root) -> None:
    """Omit only the decorative letter art and inaccessible progress UI."""
    def part(node, tag, suffix):
        return isinstance(node, _Node) and node.tag == tag and any(
            c.endswith("_" + suffix) for c in (node.attrs.get("class") or "").split()
        )

    for hero in _iter_nodes(root):
        if hero.skip or not part(hero, "section", "hero"):
            continue
        headings = [x for x in hero.children if part(x, "h1", "textTitle")]
        if len(headings) != 1:
            continue
        heading = headings[0]
        letters = [x for x in heading.children if part(x, "span", "letterSpan")]
        if not letters or not _text_of(heading).strip():
            continue
        for letter in letters:
            if not _text_of(letter).strip():
                continue
            for child in letter.children:
                if part(child, "img", "letterImg") and child.attrs.get("alt") == "":
                    child.skip = True
        for child in hero.children:
            if (part(child, "div", "loadingBar") and child.attrs.get("aria-hidden") == "true"
                    and all(any(part(x, "div", token) or part(x, "span", token) for x in _iter_nodes(child))
                            for token in ("loadingTrack", "loadingText"))):
                child.skip = True


def _kimi_docs_content(root, base_url: str):
    """Select the authored Mintlify MDX block, excluding feedback and side UI."""
    page = urlsplit(base_url)
    if page.hostname != "platform.kimi.com" or not page.path.startswith("/docs/"):
        return None
    contents = [n for n in _iter_nodes(root) if n.tag == "div" and not n.skip
                and n.attrs.get("id") == "content"
                and "mdx-content" in (n.attrs.get("class") or "").split()]
    return contents[0] if len(contents) == 1 else None


def _kimi_update_section(html: str, base_url: str, frag: str):
    """Exact Mintlify Update identity; None means another source, '' a missing anchor."""
    page = urlsplit(base_url)
    if page.hostname != "platform.kimi.com" or page.path.rstrip("/") != "/docs/changelog":
        return None
    if not re.fullmatch(r"20[0-9]{2}年[0-9]{1,2}月(?:[0-9]{1,2}日)?", frag):
        return None
    tree = _TreeBuilder()
    tree.feed(html)
    _absolutize(tree.root, base_url)
    content = _kimi_docs_content(tree.root, base_url)
    if content is None:
        return ""
    updates = [n for n in content.children if isinstance(n, _Node) and n.tag == "div"
               and not n.skip and n.attrs.get("id") == frag
               and "update" in (n.attrs.get("class") or "").split()]
    if len(updates) != 1:
        return ""
    blocks = []
    _blocks(updates[0], blocks)
    body = "\n\n".join(blocks).strip()
    return "## " + frag + "\n\n" + body if body else ""


def _nested_release_list(node, depth=0):
    """Keep each release-note list item and its nested details distinct."""
    if node.tag not in ("ul", "ol"):
        return None
    start = node.attrs.get("start") or "1"
    number = int(start) if re.fullmatch(r"[1-9][0-9]{0,8}", start) else 1
    lines = []
    for li in node.children:
        if not isinstance(li, _Node) or li.tag != "li" or li.skip:
            continue
        inline = _Node("span")
        inline.children = [ch for ch in li.children
                           if not isinstance(ch, _Node) or ch.tag not in ("ul", "ol")]
        value = _inline(inline).strip()
        if value:
            marker = f"{number}." if node.tag == "ol" else "-"
            lines.append("    " * depth + marker + " " + value)
        for ch in li.children:
            if isinstance(ch, _Node) and ch.tag in ("ul", "ol"):
                nested = _nested_release_list(ch, depth + 1)
                if nested:
                    lines.append(nested)
        number += 1
    return "\n".join(lines)


def _siliconflow_release_section(html: str, base_url: str, frag: str, date="", title=""):
    """Match a single Chinese release card by anchor, title and calendar date."""
    page = urlsplit(base_url)
    if page.hostname != "docs.siliconflow.cn" or page.path.rstrip("/") != "/docs/release-notes/overview":
        return None
    tree = _TreeBuilder()
    tree.feed(html)
    _absolutize(tree.root, base_url)
    matches = []
    for article in _iter_nodes(tree.root):
        if article.tag != "article" or article.skip:
            continue
        for content in _iter_nodes(article):
            if content.tag != "div" or content.skip or "prose" not in content.attrs.get("class", "").split():
                continue
            for card in content.children:
                if not isinstance(card, _Node) or card.tag != "div" or card.skip:
                    continue
                if not {"flex", "gap-4"} <= set(card.attrs.get("class", "").split()):
                    continue
                children = [ch for ch in card.children if isinstance(ch, _Node)]
                if len(children) != 2 or any(ch.tag != "div" for ch in children):
                    continue
                date_node, body_node = children
                body_children = [ch for ch in body_node.children if isinstance(ch, _Node)]
                if not body_children or body_children[0].tag != "h3":
                    continue
                heading = body_children[0]
                if heading.attrs.get("id") != frag:
                    continue
                actual_date = _publication_day(_text_of(date_node).strip(), display=True)
                if not actual_date or (date and actual_date != date):
                    continue
                if title and " ".join(_text_of(heading).split()) != " ".join(title.split()):
                    continue
                partial = _Node("div")
                partial.children = [ch for ch in body_node.children if ch is not heading]
                # The source sometimes leaves literal, unmatched Markdown bold
                # markers in HTML text, and uses strikeout for superseded prices.
                for item in [partial, *_iter_nodes(partial)]:
                    if item.tag in ("s", "del", "strike"):
                        item.children = ["（原价 " + _text_of(item).strip() + "）"]
                        # This adapter already converted strikeout to explicit
                        # original-price prose; do not apply styling twice.
                        item.tag = "span"
                    elif item.tag != "code":
                        item.children = [re.sub(r"(?<!\*)\*\*(?!\*)", "", ch)
                                         if isinstance(ch, str) and ch.count("**") % 2 else ch
                                         for ch in item.children]
                blocks = []
                _blocks(partial, blocks, block_render=_nested_release_list)
                body = "\n\n".join(blocks).strip()
                if body:
                    matches.append(body)
    if len(matches) != 1:
        return ""
    return matches[0]


def _exact_heading_release_section(html: str, base_url: str, frag: str, date="", title=""):
    """Isolate a native release section by its exact DOM id, never prefix."""
    page = urlsplit(base_url)
    path = page.path.rstrip("/")
    mini = page.hostname in ("platform.minimax.cn", "platform.minimaxi.com") and path in (
        "/docs/release-notes/models", "/docs/release-notes/apis")
    mimo = page.hostname == "mimo.mi.com" and path in (
        "/docs/zh-CN/updates/model", "/docs/zh-CN/updates/feature/platform")
    if not mini and not mimo:
        return None
    tree = _TreeBuilder()
    tree.feed(html)
    _absolutize(tree.root, base_url)
    containers = [n for n in _iter_nodes(tree.root) if not n.skip and n.tag == "div" and
                  ((mini and n.attrs.get("id") == "content" and
                    n.attrs.get("data-page-href") == path.removeprefix("/docs")) or
                   (mimo and "mdx-content-body" in n.attrs.get("class", "").split()))]
    if len(containers) != 1:
        return ""
    children = containers[0].children
    level = "h3" if mini and path.endswith("/apis") else "h2"
    headings = [i for i, node in enumerate(children) if isinstance(node, _Node) and
                node.tag == level and not node.skip and node.attrs.get("id")]
    matches = [i for i in headings if children[i].attrs.get("id") == frag]
    if len(matches) != 1:
        return ""
    start = matches[0]
    heading = _text_of(children[start]).strip()
    dm = re.search(r"(20\d{2})\D{1,4}(\d{1,2})(?:\D{1,4}(\d{1,2}))?", heading)
    if not dm:
        return ""
    official = f"{dm[1]}-{int(dm[2]):02d}" + (f"-{int(dm[3]):02d}" if dm[3] else "")
    if date and not (date == official or (len(official) == 7 and date.startswith(official + "-"))):
        return ""
    end = next((i for i in headings if i > start), len(children))
    partial = _Node("div")
    partial.children = children[start + 1:end]
    if mini and path.endswith("/models"):
        titles = [n for n in _iter_nodes(partial) if n.attrs.get("data-component-part") == "card-title"]
        cards = [n for n in _iter_nodes(partial) if n.attrs.get("data-component-part") == "card-content"]
        if len(titles) != 1 or len(cards) != 1 or (title and _norm_text(_text_of(titles[0])) != _norm_text(title)):
            return ""
        partial = cards[0]
    elif title:
        # The date title itself may name the update, or the first body line
        # may name it (MiMo versions, MiniMax API dates).
        first = next((n for n in partial.children if isinstance(n, _Node) and not n.skip), None)
        first_text = _text_of(first).strip() if first is not None else ""
        if _norm_text(title) != _norm_text(heading) and not _norm_text(first_text).startswith(_norm_text(title)):
            return ""
    blocks = []
    _blocks(partial, blocks, block_render=_nested_release_list)
    return "\n\n".join(blocks).strip()


def _bigmodel_update_section(html: str, base_url: str, frag: str, date="", title=""):
    """Resolve a Mintlify update by its visible date and title, not mutable suffix."""
    page = urlsplit(base_url)
    if page.hostname != "docs.bigmodel.cn" or page.path.rstrip("/") != "/cn/update/new-releases":
        return None
    if not date or not title:
        return ""
    tree = _TreeBuilder()
    tree.feed(html)
    _absolutize(tree.root, base_url)
    matches = []
    for node in _iter_nodes(tree.root):
        if node.skip or "update-container" not in node.attrs.get("class", "").split():
            continue
        children = [c for c in node.children if isinstance(c, _Node) and not c.skip]
        if len(children) != 2:
            continue
        meta, content = children
        anchors = [c for c in _iter_nodes(meta) if c.tag == "a" and
                   "anchor-link" in c.attrs.get("class", "").split()]
        labels = [c for c in _iter_nodes(meta) if c.attrs.get("data-component-part") == "update-description" and not c.skip]
        if len(anchors) != 1 or len(labels) != 1 or content.attrs.get("data-toc-measure") != "true":
            continue
        raw_date = anchors[0].attrs.get("aria-label", "").removeprefix("Navigate to changelog: ")
        actual_date = _publication_day(raw_date, display=True)
        actual_frag = node.attrs.get("id", "")
        if actual_date != date or _norm_text(_text_of(labels[0])) != _norm_text(title):
            continue
        if not actual_frag or anchor_fragment(anchors[0].attrs.get("href","")) != actual_frag:
            continue
        blocks = []
        _blocks(content, blocks, block_render=_nested_release_list)
        body = "\n\n".join(blocks).strip()
        if body:
            matches.append((body, actual_frag))
    if len(matches) != 1:
        return ""
    body, anchor = matches[0]
    # Preserve the archive identity, but always point to the current exact card.
    return body + "\n\n[官方更新记录](" + base_url.split("#",1)[0] + "#" + quote(anchor) + ")"


def _hf_paper_body(root, base_url: str):
    """PaperContent's own public metadata preserves author buttons as names."""
    page = urlsplit(base_url)
    identity = re.fullmatch(r"/papers/([0-9]{4}\.[0-9]{4,5})/?", page.path)
    if page.hostname != "huggingface.co" or not identity:
        return None, ""
    cards = [n for n in _iter_nodes(root) if n.tag == "div" and not n.skip
             and n.attrs.get("data-target") == "PaperContent"]
    if len(cards) != 1:
        return None, ""
    card = cards[0]
    try:
        paper = json.loads(card.attrs.get("data-props", "{}")).get("paper", {})
    except (ValueError, TypeError, AttributeError):
        return None, ""
    if not isinstance(paper, dict) or paper.get("id") != identity[1]:
        return None, ""
    authors = paper.get("authors")
    if not isinstance(authors, list) or not authors:
        return None, ""
    visible = [item for item in authors if isinstance(item, dict) and not item.get("hidden")]
    if not visible or any(not isinstance(a.get("name"), str) or not a["name"].strip()
                          or len(a["name"]) > 150 or re.search(r"[\r\n\[\]<>]", a["name"]) for a in visible):
        return None, ""
    author_rows = [n for n in _iter_nodes(card) if n.tag == "div" and not n.skip
                   and {"flex", "flex-wrap", "items-center", "leading-tight"} <= set((n.attrs.get("class") or "").split())
                   and any(isinstance(ch, _Node) and ch.tag == "span"
                           and _text_of(ch).strip() == "Authors:" for ch in n.children)]
    if len(author_rows) != 1:
        return None, ""
    author = author_rows[0]
    items = ["Authors: "]
    for i, entry in enumerate(visible):
        if i:
            items.append(", ")
        label = entry["name"].strip()
        user = entry.get("user") or {}
        slug = user.get("name", "") if isinstance(user, dict) else ""
        if isinstance(slug, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", slug):
            link = _Node("a", {"href": "https://huggingface.co/" + slug})
            link.children = [label]
            items.append(link)
        else:
            items.append(label)
    author.tag, author.attrs, author.children = "p", {}, items
    # The right-hand panel is a site-level install/citation UI, not paper
    # content. The PaperContent element retains the genuine discussion.
    for n in _iter_nodes(card):
        if n.tag == "a" and _text_of(n).strip() == "Add to collection":
            link = urlsplit(n.attrs.get("href", ""))
            if link.netloc == "huggingface.co" and link.path == "/login" and dict(parse_qsl(link.query)).get("next") == "/papers/" + identity[1]:
                n.skip = True
        if n.tag == "img":
            link = urlsplit(n.attrs.get("src", ""))
            classes = set((n.attrs.get("class") or "").split())
            if (("rounded-full" in classes or {"size-3", "rounded-sm"} <= classes)
                    and ((link.netloc == "huggingface.co" and link.path.startswith("/avatars/"))
                         or (link.netloc == "cdn-avatars.huggingface.co" and link.path.startswith("/v1/production/uploads/")))):
                n.skip = True
    return card, _publication_day(str(paper.get("publishedAt", "")))


def _longcat_blog_page(root, base_url: str):
    """LongCat's rendered article has authored figures inside zoom buttons."""
    apps = [n for n in _iter_nodes(root) if n.tag == "div" and n.attrs.get("id") == "app"]
    if len(apps) != 1:
        return None, ""
    pages = [n for n in apps[0].children if isinstance(n, _Node) and n.tag == "div"
             and "page-root" in (n.attrs.get("class") or "").split()]
    if len(pages) != 1:
        return None, ""
    page = pages[0]
    headings = [n for n in _iter_nodes(page) if n.tag == "h1" and not n.skip]
    sections = [n for n in page.children if isinstance(n, _Node) and n.tag == "section"]
    if len(headings) != 1 or len(sections) < 2:
        return None, ""
    for n in page.children:
        if isinstance(n, _Node) and n.tag == "a" and "site-logo" in (n.attrs.get("class") or "").split():
            n.skip = True
    hero = next((n for n in sections if headings[0] in list(_iter_nodes(n))), None)
    date = ""
    if hero is not None:
        labels = [_publication_day(_text_of(n), display=True) for n in _iter_nodes(hero)
                  if n.tag == "p" and {"text-sm", "text-gray-500", "mb-4"}
                  <= set((n.attrs.get("class") or "").split())]
        if len(labels) == 1 and labels[0]:
            date = labels[0]
    def asset(src, extensions):
        u = urlsplit(urljoin(base_url, src or ""))
        if u.scheme != "https":
            return ""
        official = (u.netloc == "s3.meituan.net"
                    and re.fullmatch(r"/static-prod01/com\.sankuai\.friday\.longcat\.next2p?/assets/[A-Za-z0-9_.-]+", u.path))
        special = (u.netloc == "s3plus-bj02.meituan.net"
                   and re.fullmatch(r"/xiaomei-execute-result/0blogvideo/[A-Za-z0-9_.-]+", u.path))
        return u.geturl() if (official or special) and u.path.lower().endswith(extensions) else ""
    for n in _iter_nodes(page):
        classes = set((n.attrs.get("class") or "").split())
        if n.tag == "figure" and classes & {"figure", "dash-figure"}:
            for i, button in enumerate(n.children):
                if not isinstance(button, _Node) or button.tag != "button":
                    continue
                if not set((button.attrs.get("class") or "").split()) & {"figure-btn", "dash-figure__btn"}:
                    continue
                images = [c for c in button.children if isinstance(c, _Node) and c.tag == "img"]
                if len(images) == 1 and asset(images[0].attrs.get("src"), (".png", ".gif", ".jpg", ".svg", ".webp")):
                    img = _Node("img", images[0].attrs)
                    n.children[i] = img
        if n.tag == "div" and "chart-section" in classes:
            for item in _iter_nodes(n):
                if item.tag == "img" and "legend-logo" in (item.attrs.get("class") or "").split():
                    item.skip = True
        if (n.tag == "div" and classes & {"stage-media", "panel-video"}
                and len([c for c in n.children if isinstance(c, _Node) and c.tag == "video"]) == 1):
            video = next(c for c in n.children if isinstance(c, _Node) and c.tag == "video")
            if src := asset(video.attrs.get("src"), (".mp4", ".mov")):
                link = _Node("a", {"href": src})
                link.children = ["观看原视频"]
                n.children = [link]
    for section in sections:
        sid = section.attrs.get("id", "")
        widget = {"showcases": "filmstrip", "method": "demo-tabs"}.get(sid)
        if widget and any(widget in (n.attrs.get("class") or "").split() for n in _iter_nodes(section)):
            # Other cases are loaded interactively, not inferable from the
            # active panel alone. Preserve the official interactive entry.
            link = _Node("a", {"href": urljoin(base_url, "#" + sid)})
            link.children = ["查看原文全部演示"]
            paragraph = _Node("p")
            paragraph.children = [link]
            section.children.append(paragraph)
    return page, date


def _claude_article_content(root):
    """Select the single authored rich-text body, not the recommendation grid."""
    articles = [n for n in _iter_nodes(root) if n.tag == "article" and not n.skip
                and any(c.startswith("BlogPostDetail-module-") and c.endswith("__article")
                        for c in (n.attrs.get("class") or "").split())]
    if len(articles) != 1:
        return None
    bodies = [n for n in _iter_nodes(articles[0]) if n.tag == "div" and not n.skip
              and {"text-rich-text", "text-rich-text--article", "w-richtext"}
              <= set((n.attrs.get("class") or "").split())]
    if not bodies or any(not _subtree_text_len(n) for n in bodies):
        return None
    # An authored testimonial interlude may divide two rich-text sections or
    # follow the only section. Select the exact layout, never the enclosing
    # article's recommendation grid or unrelated testimonial widgets.
    layouts = [n for n in _iter_nodes(articles[0]) if n.tag == "div" and not n.skip
               and any(c.startswith("ArticleLayout-module-") and c.endswith("__wrap")
                       for c in n.attrs.get("class", "").split())]
    layout = layouts[0] if len(layouts) == 1 and all(
        any(n is b for n in _iter_nodes(layouts[0])) for b in bodies) else None
    authored_interlude = layout is not None and any(
        isinstance(n, _Node) and not n.skip and any(
            c.startswith("ArticleLayout-module-") and c.endswith("__interlude")
            for c in n.attrs.get("class", "").split()) and any(
                any(c.startswith("BlogPostDetail-module-") and c.endswith("__testimonials")
                    for c in t.attrs.get("class", "").split())
                for t in _iter_nodes(n)) for n in layout.children)
    if len(bodies) == 1 and not authored_interlude:
        body = bodies[0]
    elif layout is not None:
        body = layout
    else:
        return None
    decks = [n for n in _iter_nodes(articles[0]) if n.tag == "div"
             and any(c.startswith("BlogPostDetail-module-") and c.endswith("__subheading")
                     for c in n.attrs.get("class", "").split())]
    if len(decks) == 1:
        deck = re.sub(r"\s+", " ", _text_of(decks[0], include_skip=True)).strip()
        deck = re.sub(r"(?<=[.!?。！？])\u200d$", "", deck)
        if deck and not re.sub(r"\s+", " ", _text_of(body)).strip().startswith(deck):
            lead = _Node("p")
            lead.children = [deck]
            body.children.insert(0, lead)
    # The authored HTML embeds used for the SDLC guide contain explicit
    # two-column comparisons, named metric fields and document references.
    # Translate their structural markup into semantic blocks instead of
    # letting inline flattening merge labels or erase short values.
    def direct_nodes(n):
        return [c for c in n.children if isinstance(c, _Node) and not c.skip]

    def labeled_text(label, value):
        strong = _Node("strong")
        strong.children = [label]
        para = _Node("p")
        para.children = [strong, ": ", *value]
        return para

    for embed in _iter_nodes(body):
        if (embed.tag != "div" or "data-html-embed" not in embed.attrs
                or not any(c.startswith("HtmlEmbed-module-") and c.endswith("__embed")
                           for c in (embed.attrs.get("class") or "").split())):
            continue
        for n in direct_nodes(embed):
            classes = set((n.attrs.get("class") or "").split())
            if classes == {"sd-k"} and _text_of(n).strip():
                n.tag = "h4"
            elif classes == {"sd-vs"}:
                parts = direct_nodes(n)
                if len(parts) != 2 or [c.attrs.get("class") for c in parts] != ["sd-old", "sd-new"]:
                    continue
                rows = []
                for part in parts:
                    children = [c for c in part.children if not isinstance(c, str) or c.strip()]
                    if not children or not isinstance(children[0], _Node) or children[0].tag != "small" or not _text_of(children[0]).strip():
                        break
                    value = children[1:]
                    if any(isinstance(c, _Node) and _has_struct_block(c) for c in value):
                        break
                    rows.append(labeled_text(_text_of(children[0]).strip(), value))
                if len(rows) == 2:
                    n.children = rows
            elif classes == {"sd-kv"}:
                rows = []
                parts = direct_nodes(n)
                for part in parts:
                    fields = direct_nodes(part)
                    if (part.tag != "div" or len(fields) != 2 or fields[0].tag != "b" or fields[1].tag != "div"
                            or not _text_of(fields[0]).strip() or not _text_of(fields[1]).strip()
                            or any(isinstance(c, _Node) and _has_struct_block(c) for c in fields[1].children)):
                        break
                    rows.append(labeled_text(_text_of(fields[0]).strip(), fields[1].children))
                if rows and len(rows) == len(parts):
                    n.children = rows
            elif classes == {"sd-res"}:
                links = direct_nodes(n)
                if not links or any(a.tag != "a" or not a.attrs.get("href") or not _text_of(a).strip() for a in links):
                    continue
                ul = _Node("ul")
                for a in links:
                    li = _Node("li")
                    # Keep the source's actual URL. Do not concatenate the
                    # redundant visible URL label to the descriptive title.
                    target = urlsplit(a.attrs["href"])
                    a.children = [c for c in a.children if not (isinstance(c, _Node) and c.tag == "small"
                                  and _text_of(c).strip() == target.netloc + target.path)]
                    li.children = [a]
                    ul.children.append(li)
                n.children = [ul]
            elif classes == {"sd-side", "sd-ex"}:
                for code in _iter_nodes(n):
                    if code.tag != "div" or any(isinstance(c, _Node) for c in code.children):
                        continue
                    style = dict(item.split(":", 1) for item in code.attrs.get("style", "").split(";") if ":" in item)
                    raw = _text_of(code)
                    if style.get("white-space", "").strip() != "pre" or "monospace" not in style.get("font-family", ""):
                        continue
                    try:
                        value = json.loads(raw)
                    except (ValueError, TypeError):
                        continue
                    if not isinstance(value, dict):
                        continue
                    code.tag = "pre"
    # Authored case studies and tips are inside the rich-text section, with
    # explicit CMS title and paragraph roles. Other asides remain excluded.
    def article_block(n, suffix):
        return any(c.startswith("ArticleBlocks-module-") and c.endswith(suffix)
                   for c in (n.attrs.get("class") or "").split())
    for n in _iter_nodes(body):
        if n.tag == "aside" and not n.skip:
            titles = [c for c in _iter_nodes(n) if c.tag in _HEADINGS and article_block(c, "__tipTitle") and _text_of(c).strip()]
            prose = [c for c in _iter_nodes(n) if c.tag == "p" and article_block(c, "__tipParagraph") and _text_of(c).strip()]
            if not article_block(n, "__tip") or len(titles) != 1 or not prose:
                n.skip = True
            else:
                # Normalize only the verified authored case to a regular
                # content block; the generic renderer still drops all asides.
                n.tag = "div"
        # Only a source-declared YouTube ID and matching iframe in a captioned
        # figure qualify for a static source thumbnail/link; never fetch video.
        if n.tag == "figure" and not n.skip:
            captions = [c for c in n.children if isinstance(c, _Node) and c.tag == "figcaption" and _text_of(c).strip()]
            players = [c for c in n.children if isinstance(c, _Node) and c.tag == "div"
                       and any(k.startswith("Video-module-") and k.endswith("__youtubeEmbed") for k in (c.attrs.get("class") or "").split())]
            if len(captions) != 1 or len(players) != 1:
                continue
            player = players[0]
            vid = player.attrs.get("data-youtube-id", "")
            frames = [c for c in player.children if isinstance(c, _Node) and c.tag == "iframe"]
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) or len(frames) != 1:
                continue
            frame = urlsplit(frames[0].attrs.get("src", ""))
            if frame.scheme != "https" or frame.hostname not in {"www.youtube.com", "www.youtube-nocookie.com"} or frame.path != "/embed/" + vid:
                continue
            poster = _Node("img", {"src": "https://i.ytimg.com/vi/" + vid + "/maxresdefault.jpg", "alt": "Video thumbnail"})
            link = _Node("a", {"href": "https://www.youtube.com/watch?v=" + vid})
            link.children = ["Watch the original video"]
            para = _Node("p")
            para.children = [link]
            n.children[n.children.index(player):n.children.index(player)+1] = [poster, para]
    # Responsive testimonial carousels use aria-hidden clones to loop. Only
    # drop a clone if its full quotation, attribution and image match an
    # authored visible card; preserve unique hidden slides.
    for track in _iter_nodes(body):
        if track.tag != "div" or not any(c.startswith("Testimonials-module-") and c.endswith("__carouselTrack")
                                           for c in track.attrs.get("class", "").split()):
            continue
        cards = [n for n in track.children if isinstance(n, _Node)
                 and any(c.startswith("Testimonials-module-") and c.endswith("__carouselItem")
                         for c in n.attrs.get("class", "").split())]
        def signature(n):
            return (re.sub(r"\s+", " ", _text_of(n)).strip(),
                    tuple((c.attrs.get("src"), c.attrs.get("alt")) for c in _iter_nodes(n) if c.tag == "img"))
        visible = {signature(n) for n in cards if n.attrs.get("aria-hidden") != "true"}
        for n in cards:
            if n.attrs.get("aria-hidden") == "true" and signature(n) in visible:
                n.skip = True
    for n in _iter_nodes(body):
        if n.tag == "div" and any(c.startswith("Testimonials-module-") and c.endswith(("__carouselNav", "__carouselDesktopNav"))
                                 for c in n.attrs.get("class", "").split()):
            n.skip = True
        # Rich text sometimes ends a paragraph with a break and an isolated
        # editor placeholder. Remove only that trailing marker, never a
        # joiner inside substantive text (e.g. emoji or other scripts).
        if (n.tag == "p" and len(n.children) >= 2 and isinstance(n.children[-1], str)
                and n.children[-1].strip() == "\u200d" and isinstance(n.children[-2], _Node)
                and n.children[-2].tag == "br"):
            del n.children[-2:]
        # An italic footnote can start with a literal '*' reference marker;
        # escape it so the Markdown emphasis does not become an unclosed bold.
        if (n.tag == "em" and n.children and isinstance(n.children[0], str)
                and n.children[0].startswith("*") and not _text_of(n).endswith("*")):
            n.children[0] = "\\" + n.children[0]
        if (n.tag in {"p", "strong", "em", "span"} and _text_of(n).strip() == "\u200d"
                and not any(isinstance(ch, _Node) and ch.tag != "span" for ch in n.children)):
            n.skip = True
        if (n.tag == "video" and not n.children
                and any(c.startswith("Video-module-") and c.endswith("__player")
                        for c in (n.attrs.get("class") or "").split())
                and re.fullmatch(r"https://assets\.claude\.com/[0-9a-f]{40}\.mp4", n.attrs.get("src", ""))):
            label = n.attrs.get("aria-label", "").strip()
            link = _Node("a", {"href": n.attrs["src"]})
            link.children = ["Watch original video" + (": " + label if label else "")]
            n.tag, n.attrs, n.children, n.skip = "p", {}, [link], False
    return body


def _anthropic_article_cover(main):
    """A single first-party cover inside the authored news/research header."""
    if main.tag != "main" or main.attrs.get("id") != "main-content":
        return ""
    headers = [n for n in _iter_nodes(main) if n.tag == "header"
               and any(c.endswith("_Header") for c in (n.attrs.get("class") or "").split())]
    if len(headers) != 1:
        return ""
    cover = [n for n in _iter_nodes(headers[0]) if n.tag == "div"
             and any(c.endswith("_Cover") for c in (n.attrs.get("class") or "").split())]
    if len(cover) != 1:
        return ""
    images = [n for n in _iter_nodes(cover[0]) if n.tag == "img"
              and any(c.endswith("_CoverImage") for c in (n.attrs.get("class") or "").split())
              and re.fullmatch(r"https://assets\.claude\.com/[0-9a-f]{40}\.(?:jpg|jpeg|png|webp)(?:\?[^\s()<>]*)?",
                               n.attrs.get("src", ""))]
    return _image_md(images[0]) if len(images) == 1 else ""


def _inference_code_widget(node) -> str | None:
    """Use the actual displayed code language, not the copy-button header."""
    if node.tag != "div" or "docs-code-block" not in node.attrs.get("class", "").split():
        return None
    visible = [n for n in node.children if isinstance(n, _Node) and not n.skip]
    if [n.tag for n in visible] != ["div", "pre"]:
        return None
    label = _text_of(visible[0]).strip()
    if not re.fullmatch(r"[A-Za-z0-9_+.-]{1,24}", label):
        return None
    body = _text_of(visible[1]).strip("\n")
    return _fenced_code(body, label) if body.strip() else None


def _inference_article_content(root, base_url: str):
    """Select the authored Inference.net article, not its live recommendation rail."""
    page = urlsplit(base_url)
    if page.hostname not in {"inference.net", "www.inference.net"} or not re.fullmatch(r"/(?:blog|case-study|guides|content)/[^/]+/?", page.path):
        return None
    articles = [n for n in _iter_nodes(root) if n.tag == "article" and not n.skip
                and "docs-prose" in n.attrs.get("class", "").split()]
    if len(articles) != 1:
        return None
    article = articles[0]
    for heading in _iter_nodes(article):
        if (heading.tag == "div" and heading.attrs.get("aria-live") == "polite"
                and _text_of(heading).strip() == "Rendering diagram…"
                and not any(n.tag in {"img", "svg", "canvas", "iframe", "table", "video", "audio"} for n in _iter_nodes(heading))):
            heading.skip = True
        identifier = heading.attrs.get("id")
        if heading.tag in _HEADINGS and identifier:
            for child in heading.children:
                if (isinstance(child, _Node) and child.tag == "a"
                        and child.attrs.get("aria-hidden") == "true" and child.attrs.get("tabindex") == "-1"
                        and (target := urlsplit(urljoin(base_url, child.attrs.get("href", "")))).scheme == page.scheme
                        and target.netloc == page.netloc and target.path.rstrip("/") == page.path.rstrip("/")
                        and unquote(target.fragment) == identifier and _text_of(child).strip() == "#"):
                    child.skip = True
    # Case-study header contains one light/dark SVG pair with the same dimensions
    # and alt, and a semantic dl of measured results. Keep both content types.
    for parent in list(_iter_nodes(article)):
        visible = [n for n in parent.children if isinstance(n, _Node) and not n.skip]
        if len(visible) == 2 and all(n.tag == "span" for n in visible):
            images = [[n for n in _iter_nodes(w) if n.tag == "img" and not n.skip] for w in visible]
            if all(len(group) == 1 for group in images):
                a, b = images[0][0], images[1][0]
                pattern = r"/assets/([a-zA-Z0-9_-]+)-(light|dark)-cropped-[A-Za-z0-9_-]+\.svg"
                x, y = (re.fullmatch(pattern, urlsplit(n.attrs.get("src", "")).path) for n in (a, b))
                same_identity = (all(a.attrs.get(k) and a.attrs.get(k) == b.attrs.get(k) for k in ("alt", "width", "height"))
                                 and all(urlsplit(urljoin(base_url, n.attrs.get("src", ""))).hostname == page.hostname for n in (a, b)))
                if same_identity:
                    if x and y and x[1] == y[1] and {x[2], y[2]} == {"light", "dark"}:
                        (a if x[2] == "dark" else b).skip = True
                    elif a.attrs.get("src") == b.attrs.get("src"):
                        b.skip = True
                    else:
                        variant = r"/assets/(black|white)-([a-zA-Z0-9_-]+)-[A-Za-z0-9_-]+\.png"
                        x, y = (re.fullmatch(variant, urlsplit(n.attrs.get("src", "")).path) for n in (a, b))
                        if x and y and x[2] == y[2] and {x[1], y[1]} == {"black", "white"}:
                            (a if x[1] == "white" else b).skip = True
        if parent.tag != "dl" or len(visible) < 2 or not all(n.tag == "div" for n in visible):
            continue
        pairs = []
        for wrapper in visible:
            nodes = [n for n in wrapper.children if isinstance(n, _Node) and not n.skip]
            if [n.tag for n in nodes] != ["dt", "dd"] or not all(_text_of(n).strip() for n in nodes):
                break
            if any(n.tag in {"a", "img", "video", "audio", "pre", "table"} for node in nodes for n in _iter_nodes(node)):
                break
            pairs.append([_text_of(nodes[1]).strip(), _text_of(nodes[0]).strip()])
        if len(pairs) != len(visible):
            continue
        table = _Node("table")
        for i, values in enumerate([["Metric", "Reported result"]] + pairs):
            tr = _Node("tr")
            for value in values:
                cell = _Node("th" if i == 0 else "td")
                cell.children = [value]
                tr.children.append(cell)
            table.children.append(tr)
        parent.tag, parent.attrs, parent.children = table.tag, table.attrs, table.children
    authors = {n.attrs.get("content", "").strip() for n in _iter_nodes(root)
               if n.tag == "meta" and n.attrs.get("property") == "article:author"}
    authors.discard("")
    if len(authors) == 1:
        author = next(iter(authors))
        if author != "Inference.net" and len(author) <= 100 and author not in _text_of(article)[:200]:
            para = _Node("p")
            para.children = [author]
            article.children.insert(0, para)
    return article


def _sensetime_article_content(root, base_url: str):
    """Select the authored SenseTime news body and keep original video links."""
    page = urlsplit(base_url)
    if page.hostname not in {"sensetime.com", "www.sensetime.com"} or not page.path.startswith("/cn/news/"):
        return None
    articles = [n for n in _iter_nodes(root) if n.tag == "article" and not n.skip and
                any(c.startswith("NewsDetail_page__") for c in n.attrs.get("class", "").split())]
    if len(articles) != 1:
        return None
    contents = [n for n in _iter_nodes(articles[0]) if n.tag == "div" and not n.skip and
                any(c.startswith("NewsDetail_content__") for c in n.attrs.get("class", "").split())]
    if len(contents) != 1:
        return None
    content = contents[0]
    _restore_article_media_links(content, base_url, {"oss.sensetime.com"})
    return content


def _dedupe_framer_code_variants(content):
    """Collapse identical adjacent responsive code widgets, not authored repeated examples."""
    for parent in (content, *_iter_nodes(content)):
        previous = None
        for node in parent.children:
            if isinstance(node, str) and not node.strip():
                continue
            if not isinstance(node, _Node) or node.skip:
                previous = None
                continue
            classes = set((node.attrs.get("class") or "").split())
            wrappers = [n for n in _iter_nodes(node) if "framer-cb" in (n.attrs.get("class") or "").split()]
            pre = [n for n in _iter_nodes(node) if n.tag == "pre" and not n.skip]
            if ("ssr-variant" not in classes or not any(c.startswith("hidden-") for c in classes)
                    or len(wrappers) != 1 or len(pre) != 1):
                previous = None
                continue
            key = (_text_of(pre[0]), _text_of(node))
            if previous == key:
                node.skip = True
            else:
                previous = key


def _restore_framer_video_links(content):
    """An embedded YouTube player and its poster share an exact video ID."""
    for node in _iter_nodes(content):
        if node.tag != "article" or node.skip:
            continue
        # Framer renders the poster and hidden iframe as siblings in an article.
        # Do not infer a video from a thumbnail alone or another nearby card.
        thumbs = [c for c in node.children if isinstance(c, _Node) and c.tag == "img" and not c.skip]
        frames = [c for c in node.children if isinstance(c, _Node) and c.tag == "iframe"]
        if len(thumbs) != 1 or len(frames) != 1:
            continue
        poster = re.fullmatch(r"https://i\.ytimg\.com/(?:vi|vi_webp)/([A-Za-z0-9_-]{11})/[^/]+", thumbs[0].attrs.get("src", ""))
        frame = urlsplit(frames[0].attrs.get("src", ""))
        if (not poster or frame.scheme != "https" or frame.hostname not in {"www.youtube.com", "www.youtube-nocookie.com"}
                or frame.path != "/embed/" + poster[1]):
            continue
        link = _Node("a", {"href": "https://www.youtube.com/watch?v=" + poster[1]})
        link.children = ["Watch the original video"]
        para = _Node("p")
        para.children = [link]
        node.children.insert(node.children.index(thumbs[0]) + 1, para)


def _restore_article_media_links(content, base_url: str, allowed_hosts, *, source_labels=False, source_page_only=False):
    """Preserve first-party media as inert links. Some sources require visiting the article."""
    numbers = Counter()
    extensions = {"video": r"\.(?:mp4|mov|webm|quicktime)$",
                  "audio": r"\.(?:mp3|wav|m4a|ogg|flac)$"}

    def restore(parent):
        children = []
        for node in parent.children:
            if not isinstance(node, _Node) or node.skip:
                children.append(node)
                continue
            if node.tag not in extensions:
                restore(node)
                children.append(node)
                continue
            candidates = [node.attrs.get("src", "")] + [
                c.attrs.get("src", "") for c in _iter_nodes(node) if c.tag == "source"]
            source = ""
            for raw in candidates:
                if not raw:
                    continue
                url = urljoin(base_url, raw)
                page = urlsplit(url)
                if (page.scheme == "https" and page.hostname in allowed_hosts and
                        re.search(extensions[node.tag], page.path, re.I)):
                    source = url
                    break
            if not source:
                children.append(node)
                continue
            numbers[node.tag] += 1
            link = _Node("a", {"href": base_url if source_page_only else source})
            label = "观看原文视频" if node.tag == "video" else "试听原文音频"
            if source_page_only:
                # The article is the official player and context; never embed
                # or fetch the underlying demo file, including music examples.
                link.children = [f"{label} {numbers[node.tag]}（在官方页面查看）"]
            elif source_labels:
                label = (node.attrs.get("aria-label") or "").strip()
                if not label or label.lower() == node.tag:
                    label = "Watch the original video" if node.tag == "video" else "Listen to the original audio"
                link.children = [label.replace("[", "").replace("]", "")]
            else:
                link.children = [f"{label} {numbers[node.tag]}"]
            para = _Node("p")
            para.children = [link]
            children.append(para)
        parent.children = children

    restore(content)


def _mimo_news_content(root, base_url: str):
    """The MDX article excludes the adjacent sidebar and previous/next links."""
    page = urlsplit(base_url)
    if page.hostname != "mimo.mi.com" or not page.path.startswith("/docs/zh-CN/news/"):
        return None
    contents = [n for n in _iter_nodes(root) if n.tag == "div" and not n.skip
                and "mdx-content-body" in n.attrs.get("class", "").split()]
    if len(contents) != 1:
        return None
    content = contents[0]
    for node in _iter_nodes(content):
        if "mimo-audio-bar" in node.attrs.get("class", "").split():
            node.skip = True
    _restore_article_media_links(content, base_url, {"aistudio-cdn.xiaomimimo.com"})
    return content


def _mimo_news_block(node):
    if node.tag in ("ul", "ol"):
        return _nested_release_list(node)
    if node.tag == "blockquote" and any(n.tag in ("img", "a") for n in _iter_nodes(node)):
        # Preserve authored media and links inside a quote. A pure textual
        # quote stays on the generic path; no player-control text is emitted.
        blocks = []
        _blocks(node, blocks, block_render=_mimo_news_block)
        return "\n\n".join("\n".join("> " + line for line in block.splitlines()) for block in blocks)
    return None


def _meta_article_media(root) -> None:
    """Recover authored newsroom carousel videos and static Jetpack galleries."""
    def first_party(raw, extensions):
        if not isinstance(raw, str) or re.search(r"[()\\<>\s]", raw):
            return False
        try:
            u = urlsplit(raw)
        except ValueError:
            return False
        return (u.scheme == "https" and u.netloc == "about.fb.com"
                and u.path.startswith("/wp-content/uploads/")
                and u.path.lower().endswith(extensions)
                and not any(part == ".." for part in unquote(u.path).split("/")))

    contents = [node for node in _iter_nodes(root) if node.tag == "div"
                and "entry-content" in (node.attrs.get("class") or "").split() and not node.skip]
    if len(contents) != 1:
        return
    content = contents[0]
    for node in list(_iter_nodes(content)):
        if node.skip:
            continue
        classes = set((node.attrs.get("class") or "").split())
        if (node.tag == "figure" and "fbcorp-mixed-media-carousel__slide" in classes
                and node.attrs.get("data-media-type") == "video"):
            videos = [v for v in _iter_nodes(node) if v.tag == "video"
                      and "fbcorp-mixed-media-carousel__media" in (v.attrs.get("class") or "").split()]
            if len(videos) != 1:
                continue
            video = videos[0]
            urls = {src.attrs["src"] for src in _iter_nodes(video) if src.tag == "source"
                    and src.attrs.get("type") == "video/mp4"
                    and first_party(src.attrs.get("src"), (".mp4",))}
            if len(urls) != 1:
                continue
            link = _Node("a", {"href": urls.pop()})
            link.children = ["Watch the original video"]
            video.tag, video.attrs, video.children = "p", {}, [link]
        elif (node.tag == "div" and {"jetpack-slideshow-window", "jetpack-slideshow"} <= classes
              and node.attrs.get("itemtype") == "https://schema.org/ImageGallery"):
            ids = re.fullmatch(r"gallery-(\d+(?:,\d+)*)-\d+-slideshow", node.attrs.get("id", ""))
            if not ids:
                continue
            try:
                items = json.loads(node.attrs.get("data-gallery", ""))
            except (json.JSONDecodeError, TypeError):
                continue
            if (not isinstance(items, list) or not items or len(items) > 100
                    or not all(isinstance(item, dict) for item in items)
                    or [str(item.get("id")) for item in items] != ids.group(1).split(",")):
                continue
            if not all(first_party(item.get("src"), (".png", ".jpg", ".jpeg", ".webp", ".gif")) for item in items):
                continue
            if len({item["src"] for item in items}) != len(items):
                continue
            children = []
            for item in items:
                alt = item.get("alt") or item.get("title") or ""
                if not isinstance(alt, str):
                    alt = ""
                image = _Node("img", {"src": item["src"], "alt": alt.replace("[", "［").replace("]", "］")})
                block = _Node("p")
                block.children = [image]
                children.append(block)
                caption = item.get("caption")
                if isinstance(caption, str) and caption and "<" not in caption and caption != alt:
                    para = _Node("p"); para.children = [caption]; children.append(para)
            node.children = children


def _fireworks_structured_tables(html: str) -> list[tuple[list[str], list[list[str]]]]:
    """Read exact Sanity table modules serialized in the same article response."""
    if "tableModule" not in html:
        return []
    flight = _next_flight_text(html)
    decoder = json.JSONDecoder()
    tables = []
    for match in re.finditer(r'\{"_key":"[^"]+","_type":"tableModule",', flight):
        try:
            module, _ = decoder.raw_decode(flight, match.start())
            headers = [module["labelColumnHeading"]] + [c["heading"] for c in module["columns"]]
            groups = module["groups"]
            if len(groups) != 1 or groups[0].get("heading") or module.get("variant") != "article":
                continue
            rows = []
            for row in groups[0]["rows"]:
                if not all(c.get("kind") == "text" and isinstance(c.get("text"), str) for c in row["cells"]):
                    break
                rows.append([row["label"], *[c["text"] for c in row["cells"]]])
            else:
                if rows and all(isinstance(v, str) for v in headers) and all(
                    len(row) == len(headers) + 1 and all(isinstance(v, str) for v in row) for row in rows
                ):
                    tables.append((headers, rows))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return tables


def _fireworks_article_widgets(root, html: str = "") -> None:
    """Convert structured CSS-grid benchmark tables, omit article chrome."""
    def children(node):
        return [c for c in node.children if isinstance(c, _Node) and not c.skip]
    def classes(node):
        return set((node.attrs.get("class") or "").split())
    modules = _fireworks_structured_tables(html)
    for node in list(_iter_nodes(root)):
        if node.skip:
            continue
        if (node.tag == "div" and "article-sidebar:hidden" in classes(node)
                and _text_of(node).strip() == "Talk to experts"):
            node.skip = True
        if node.tag == "ul" and {"border-t", "border-stroke-secondary", "pt-8"} <= classes(node):
            links = [a for a in _iter_nodes(node) if a.tag == "a" and not a.skip]
            if links and all(re.fullmatch(r"https://fireworks\.ai/(?:blog|research)\?(?:blogTypes|topics)=[^&#]+", a.attrs.get("href","")) for a in links):
                node.skip = True
        if node.tag == "code" and {"block", "border-dxkit-border", "bg-dxkit-surface"} <= classes(node):
            # The dxkit widget splits line numbers and tokenized code into
            # separate columns. Only recover the explicit, complete line list.
            pre = [c for c in children(node) if c.tag == "pre"]
            if len(pre) == 1:
                columns = children(pre[0])
                if len(columns) == 2 and "text-dxkit-text-dim" in classes(columns[0]):
                    numbers = children(columns[0])
                    lines = children(columns[1])
                    if (lines and len(numbers) == len(lines)
                            and all(n.tag == "span" and _text_of(n).strip() == str(i)
                                    for i, n in enumerate(numbers, 1))
                            and all(line.tag == "div" and "token-line" in classes(line) for line in lines)):
                        node.tag, node.attrs, node.children = "pre", {}, ["\n".join(_text_of(line) for line in lines)]
                        continue
        if node.tag == "figure":
            # The generic HTML parser correctly ignores buttons, but Fireworks
            # wraps authored figures inside a single zoom button. Recover the
            # literal original image URL, not the interactive control.
            buttons = [b for b in _iter_nodes(node) if b.tag == "button"
                       and b.attrs.get("type") == "button" and "cursor-zoom-in" in classes(b)]
            if len(buttons) == 1:
                button = buttons[0]
                images = [im for im in _iter_nodes(button) if im.tag == "img"]
                if len(images) == 1:
                    proxy = urlsplit(images[0].attrs.get("src", ""))
                    values = [v for k,v in parse_qsl(proxy.query) if k == "url"]
                    if (proxy.scheme == "https" and proxy.netloc == "fireworks.ai"
                            and proxy.path == "/_next/image" and len(values) == 1):
                        src = values[0]
                    else:
                        # SVG figures use the literal Sanity URL rather than
                        # the Next image optimizer. Apply the same origin/path guard.
                        src = images[0].attrs.get("src", "")
                    direct = urlsplit(src)
                    if (direct.scheme == "https" and direct.netloc == "cdn.sanity.io"
                            and re.fullmatch(r"/images/pv37i0yn/(?:horizon|production)/[a-f0-9]+-\d+x\d+\.(?:jpg|jpeg|png|webp|gif|svg)", direct.path, re.I)
                            and not re.search(r"[\s()<>]", src)):
                        image = _Node("img", {"src": src, "alt": images[0].attrs.get("alt", "")})
                        button.tag, button.attrs, button.children, button.skip = "div", {}, [image], False
        if node.tag != "div" or not {"min-w-max", "border-stroke-secondary", "bg-white"} <= classes(node):
            continue
        outer = children(node)
        if len(outer) != 2 or any(c.tag != "div" for c in outer):
            continue
        header, body = outer
        grid = header.attrs.get("style", "")
        if not re.fullmatch(r"grid-template-columns:minmax\(220px, 1\.4fr\) repeat\([1-9]\d*, minmax\(120px, 1fr\)\)", grid):
            continue
        rows = [header] + children(body)
        cols = len(children(header))
        if not (2 <= cols <= 25 and len(rows) >= 2):
            continue
        if not all(row.tag == "div" and "grid" in classes(row) and row.attrs.get("style") == grid
                   and len(children(row)) == cols
                   and all(c.tag == "div" and {"border-b", "border-r", "border-stroke-secondary"} <= classes(c)
                           for c in children(row)) for row in rows):
            continue
        # Some migrated article widgets omit the last data cell in every
        # row and shift the headers left. The same response still contains
        # the complete structured table. Restore only when every visible
        # label/value and header matches the unique structured prefix.
        visible = [[_text_of(cell).strip() for cell in children(row)] for row in rows]
        matches = [(header, data) for header, data in modules
                   if [v.strip() for v in header] == visible[0]
                   and [[v.strip() for v in row[:-1]] for row in data] == visible[1:]]
        if len(matches) == 1:
            header, data = matches[0]
            table_rows = []
            for i, values in enumerate([["", *header], *data]):
                tr = _Node("tr")
                for value in values:
                    cell = _Node("th" if i == 0 else "td")
                    cell.children = [value]
                    tr.children.append(cell)
                table_rows.append(tr)
            node.tag, node.attrs, node.children = "table", {}, table_rows
            continue
        table_rows = []
        for i, row in enumerate(rows):
            tr = _Node("tr")
            for cell in children(row):
                c = _Node("th" if i == 0 else "td")
                c.children = cell.children
                tr.children.append(c)
            table_rows.append(tr)
        node.tag, node.attrs, node.children = "table", {}, table_rows


def _flight_text_records(flight: str, limit: int = 200000) -> dict[str, str | None]:
    """Resolve length-prefixed Flight text, including adjacent records without LF."""
    data = flight.encode("utf-8")
    header = re.compile(rb"([0-9a-f]+):T([0-9a-f]+),")
    start_of_line = re.compile(rb"(?m)^([0-9a-f]+):T([0-9a-f]+),")
    records = {}
    end = 0
    while True:
        # A text record ends at the declared byte boundary, not at the next LF.
        # The next record may begin at that exact offset.
        match = header.match(data, end)
        if not match:
            match = start_of_line.search(data, end)
            if not match:
                break
        size = int(match[2], 16)
        stop = match.end() + size
        if size <= 0 or stop > len(data):
            break
        if size <= limit:
            try:
                key, value = match[1].decode("ascii"), data[match.end():stop].decode("utf-8")
                records[key] = None if key in records else value
            except UnicodeDecodeError:
                pass
        end = stop
    return records


def _anthropic_original_videos(root) -> None:
    """Preserve explicitly authored media references and real stills in the main body."""
    mains = [n for n in _iter_nodes(root) if n.tag == "main" and n.attrs.get("id") == "main-content" and not n.skip]
    if len(mains) != 1:
        return
    for node in list(_iter_nodes(mains[0])):
        if node.tag != "video" or node.skip:
            continue
        source = node.attrs.get("src", "")
        poster = node.attrs.get("poster", "")
        if not re.fullmatch(r"https://assets\.claude\.com/[0-9a-f]{40}\.mp4(?:\?[^\s()<>]*)?", source):
            continue
        label = (node.attrs.get("aria-label") or "Watch original video").strip()
        label = label.replace("[", "").replace("]", "")
        link = _Node("a", {"href": source})
        link.children = [label or "Watch original video"]
        para = _Node("p")
        para.children = [link]
        children = []
        if re.fullmatch(r"https://assets\.claude\.com/[0-9a-f]{40}\.(?:jpe?g|png|webp)(?:\?[^\s()<>]*)?", poster):
            children.append(_Node("img", {"src": poster, "alt": label or "Video preview"}))
        children.append(para)
        node.tag, node.attrs, node.children, node.skip = "div", {}, children, False


def _anthropic_chart_tables(root, html: str) -> None:
    """Read authored chart CSV from Flight only when a unique DOM figure matches."""
    import csv
    flight = _next_flight_text(html)
    if not flight:
        return
    charts = {}
    text_records = _flight_text_records(flight)
    for match in re.finditer(r'\{"_key":"[^"]+","_type":"chart",', flight):
        try:
            data, _ = json.JSONDecoder().raw_decode(flight[match.start():])
            kind = data.get("chartType")
            if kind not in {"line", "bar"} or not data.get("title") or not data.get("subtitle"):
                continue
            title, subtitle = data["title"], data["subtitle"]
            axis_y = data["yAxis"]["label"]
            if not all(isinstance(x, str) and x.strip() for x in (title, subtitle, axis_y)):
                continue
            series = {x["id"]: x["name"].strip("*") for x in data["series"]}
            if len(series) != len(data["series"]) or not series or any(not x.strip() for x in series.values()):
                continue
            csv_text = data["data"]
            if isinstance(csv_text, str) and (ref := re.fullmatch(r"\$([0-9a-f]+)", csv_text)):
                csv_text = text_records.get(ref[1])
            if not isinstance(csv_text, str):
                continue
            reader = csv.DictReader(csv_text.splitlines())
            rows = list(reader)
            numeric = lambda value: bool(re.fullmatch(r"-?\d+(?:\.\d+)?", value or ""))
            if not rows or len(rows) > 1000 or any(None in r or any(v is None for v in r.values()) or r["series"] not in series for r in rows):
                continue
            if kind == "line":
                axis_x = data["xAxis"]["label"]
                if not isinstance(axis_x, str) or not axis_x.strip() or reader.fieldnames != ["series", "x", "y", "label", "labelPlacement"]:
                    continue
                if (len({(r["series"], r["label"]) for r in rows}) != len(rows)
                        or any(not r["label"] or not numeric(r["x"]) or not numeric(r["y"]) for r in rows)):
                    continue
                header = ["Model", "Effort", axis_x, axis_y]
                values = [[series[r["series"]], r["label"], r["x"], r["y"]] for r in rows]
            else:
                if reader.fieldnames != ["group", "groupNote", "series", "value", "error"]:
                    continue
                if (len({(r["group"], r["series"]) for r in rows}) != len(rows)
                        or any(not r["group"] or not numeric(r["value"]) or not numeric(r["error"]) for r in rows)):
                    continue
                # The legend is redundant only when the entire bar CSV has validated.
                single_model = all(r["group"] == series[r["series"]] and not r["groupNote"] for r in rows)
                if single_model:
                    header = ["Model", axis_y, "Error bar"]
                    values = [[series[r["series"]], r["value"], r["error"]] for r in rows]
                else:
                    header = ["Group", "Group note", "Series", axis_y, "Error bar"]
                    values = [[r["group"], r["groupNote"], series[r["series"]], r["value"], r["error"]] for r in rows]
            key = re.sub(r"\s+", "", title + subtitle)
            content = (header, values, title, subtitle, kind, set(series.values()))
            if key in charts and charts[key] != content:
                charts[key] = None
            else:
                charts[key] = content
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    figures = []
    for node in _iter_nodes(root):
        if node.skip or node.attrs.get("data-type") != "chart":
            continue
        candidates = [n for n in node.children if isinstance(n, _Node) and n.tag == "figure" and not n.skip]
        if len(candidates) != 1:
            continue
        fig = candidates[0]
        captions = [n for n in _iter_nodes(fig) if n.tag == "figcaption" and not n.skip]
        if len(captions) != 1:
            continue
        cap = captions[0]
        key = re.sub(r"\s+", "", _text_of(cap).strip())
        if key in charts and charts[key] is not None:
            figures.append((key, fig, cap))
    for key, fig, cap in figures:
        if sum(other[0] == key for other in figures) != 1:
            continue
        header, rows, title, subtitle, kind, names = charts[key]
        cap.children = [title + " — " + subtitle]
        table = _Node("table")
        for i, values in enumerate([header] + rows):
            tr = _Node("tr")
            for value in values:
                cell = _Node("th" if i == 0 else "td")
                cell.children = [value]
                tr.children.append(cell)
            table.children.append(tr)
        # Keep the original caption and source footnote in document order.
        fig.children.insert(1, table)
        if kind == "bar":
            for legend in _iter_nodes(fig):
                if legend.tag != "ul" or not any(c.endswith("_legend") for c in legend.attrs.get("class", "").split()):
                    continue
                labels = [_text_of(n).strip() for n in legend.children if isinstance(n, _Node) and n.tag == "li"]
                if len(labels) == len(names) and set(labels) == names:
                    legend.skip = True


def _anthropic_history_markdown(data: dict) -> str:
    """Read the authored interview chapters, including inline archival media."""
    def text(block):
        links = {m["_key"]: m["href"] for m in block.get("markDefs") or [] if m["_type"] == "link"}
        out = []
        for span in block["children"]:
            value = span["text"]
            marks = span.get("marks", [])
            if "code" in marks:
                value = "`" + value + "`"
            elif "em" in marks:
                value = "*" + value + "*"
            for mark in marks:
                if mark in links:
                    value = f"[{value}]({links[mark]})"
            out.append(value)
        return "".join(out)

    def image(asset, caption):
        url = asset["url"]
        if urlsplit(url).hostname != "assets.claude.com" or urlsplit(url).scheme != "https":
            raise ValueError("unverified feature image")
        return f"![{caption}]({url})"

    def media(block):
        kind = block["_type"]
        if kind == "historyPhotoBlock":
            caption = block.get("caption") or block.get("title") or block["photoLinkText"]
            return block["photoLinkText"], image(block["image"], caption) + ("\n\n" + block["caption"] if block.get("caption") else "")
        if kind == "historySlackBlock":
            quote = f"> **{block['user']} — {block['time']}**\n>\n" + "\n".join(
                "> " + line for line in block["message"].splitlines())
            video = (block.get("video") or {}).get("url")
            if video:
                quote += f"\n\n[Original video demo]({video})"
            return block["inlineLinkText"], quote
        if kind == "historyVideoBlock":
            video = block["video"]
            url = video.get("embedUrl") or video.get("url")
            if not url:
                raise ValueError("missing feature video URL")
            preview = video.get("thumbnail")
            result = image(preview, preview["description"]) + "\n\n" if preview else ""
            return block["videoLinkText"], result + f"[Original video]({url})"
        raise ValueError("unknown historical feature block")

    result = []
    for chapter in data["chapters"]:
        result.append("## " + chapter["title"])
        paragraph, assets = "", []
        def flush():
            nonlocal paragraph, assets
            if paragraph.strip():
                result.append(paragraph.strip())
            result.extend(assets)
            paragraph, assets = "", []
        blocks = chapter["content"]
        for i, block in enumerate(blocks):
            kind = block["_type"]
            if kind == "block":
                value = text(block)
                if block["style"] == "h4":
                    flush()
                    name, _, role = value.partition("\n")
                    result.append("### " + name.strip() + ("\n\n" + role.strip() if role.strip() else ""))
                elif block["style"] == "normal":
                    paragraph += value
                else:
                    raise ValueError("unknown feature paragraph style")
            else:
                label, asset = media(block)
                paragraph += label
                assets.append(asset)
            # Media links split an authored sentence into multiple CMS nodes.
            # Keep fragments together; never merge unrelated paragraphs.
            next_block = blocks[i + 1] if i + 1 < len(blocks) else None
            if not next_block or (next_block["_type"] == "block" and
                                  (kind == "block" or next_block.get("style") != "normal")):
                flush()
    footer = (data.get("footer") or {}).get("bodyText")
    if footer:
        result.append(footer)
    return "\n\n".join(result).strip()


def _anthropic_history_article(html: str) -> dict:
    failed = {"title": "", "byline": "", "date": "", "date_aliases": (), "markdown": "", "reason": "scaffold"}
    flight = _next_flight_text(html)
    matches = list(re.finditer(r'\{"_id":"featureClaudeCodeHistory","_type":"featureClaudeCodeHistory"', flight))
    try:
        # Flight may also contain a lightweight reference to this CMS record.
        # Only the complete chapter payload can be the article.
        candidates = [json.JSONDecoder().raw_decode(flight[m.start():])[0] for m in matches]
        candidates = [d for d in candidates if "hero" in d and "chapters" in d]
        if len(candidates) != 1:
            return failed
        data = candidates[0]
        title = data["hero"]["title"]
        if title != "The Making of Claude Code" or not data["chapters"] or not all(c["content"] for c in data["chapters"]):
            return failed
        markdown = _anthropic_history_markdown(data)
    except (ValueError, TypeError, KeyError, AttributeError):
        return failed
    return {"title": title, "byline": "Anthropic", "date": "", "date_aliases": (), "markdown": markdown, "reason": ""}


def _restore_jina_single_tab_bar_tables(article):
    """Use full source-declared accessible bar values, not the active readout."""
    def has(n, name):
        return isinstance(n, _Node) and name in (n.attrs.get("class") or "").split()
    for figure in _iter_nodes(article):
        if (figure.tag != "figure" or figure.attrs.get("data-fig-plate") != "1"
                or figure.attrs.get("data-fig-kind") != "chart" or not has(figure, "fig-plate--rebuilt")):
            continue
        hosts = [n for n in _iter_nodes(figure) if has(n, "fig-chart--bars") and n.attrs.get("role") == "figure"]
        if len(hosts) != 1:
            continue
        host = hosts[0]
        tabs = [n for n in _iter_nodes(host) if n.tag == "button" and has(n, "fig-chart__tab") and n.attrs.get("role") == "tab"]
        row_groups = [n for n in _iter_nodes(host) if has(n, "fig-chart__rows")]
        if len(tabs) != 1 or tabs[0].attrs.get("aria-selected") != "true" or len(row_groups) != 1:
            continue
        rows = [n for n in row_groups[0].children if not (isinstance(n, str) and not n.strip())]
        if not 2 <= len(rows) <= 100 or any(not isinstance(n, _Node) or n.tag != "button" or not has(n, "fig-chart__row") for n in rows):
            continue
        values = [re.fullmatch(r"([^:\n]+): ([+-]?\d+(?:\.\d+)?) ([A-Za-z%]+)", n.attrs.get("aria-label", "")) for n in rows]
        if any(v is None for v in values):
            continue
        data = [v.groups() for v in values]
        units = {v[2] for v in data}
        if len(units) != 1 or len({v[0] for v in data}) != len(data):
            continue
        names = [n for n in _iter_nodes(host) if has(n, "fig-chart__readout-name")]
        readouts = [n for n in _iter_nodes(host) if has(n, "fig-chart__readout-values")]
        if len(names) != 1 or len(readouts) != 1 or not any((_text_of(names[0]).strip(), _text_of(readouts[0]).strip()) == (name, value + " " + unit) for name, value, unit in data):
            continue
        unit = next(iter(units))
        label = "Latency" if "latency" in (figure.attrs.get("aria-label") or "").lower() and unit in {"s", "ms"} else "Value"
        table = _Node("table")
        for i, row in enumerate([("Model", f"{label} ({unit})"), *((name, value) for name, value, _ in data)]):
            tr = _Node("tr")
            for value in row:
                td = _Node("th" if i == 0 else "td")
                td.children = [value]
                tr.children.append(td)
            table.children.append(tr)
        # Keep the original image/caption siblings and remove only the
        # interactive readout whose first value otherwise duplicates data.
        note = _Node("p")
        note.children = [(host.attrs.get("aria-label") or "").strip()]
        host.children = [table, note] if note.children[0] else [table]


def _anyscale_blog_components(root, html: str, base_url: str) -> str:
    """Recover only the current Anyscale blog's authored Contentful body."""
    page = urlsplit(base_url)
    if page.hostname not in {"anyscale.com", "www.anyscale.com"} or not page.path.startswith("/blog/"):
        return ""
    nodes = list(_iter_nodes(root))
    bodies = [n for n in nodes if n.tag == "div" and any(c.startswith("ArticleBody_page-blog-single__") for c in n.attrs.get("class", "").split())]
    if len(bodies) != 1:
        return ""
    body = bodies[0]
    inner = {id(n) for n in _iter_nodes(body)} | {id(body)}
    def classes(n):
        return n.attrs.get("class", "").split()
    def norm(t):
        return re.sub(r"\s+", " ", t).strip()
    for n in nodes:
        if id(n) in inner or n.tag != "div":
            continue
        cs=classes(n)
        if "sticky" in cs and any(c.startswith("top-[") for c in cs):
            headings={norm(_text_of(x)) for x in _iter_nodes(n) if x.tag == "h4"}
            if {"Sharing", "Recommended content"} <= headings and not any(id(x) in inner for x in _iter_nodes(n)):
                n.skip=True
        direct=[x for x in n.children if isinstance(x,_Node)]
        if (len(direct)==3 and [x.tag for x in direct]==["a","a","span"]
                and [urlsplit(x.attrs.get("href", "")).path for x in direct[:2]]==["/","/blog"]
                and norm(_text_of(direct[2]))=="Blog Detail"):
            n.skip=True
    # The CTA has its own component and two specific CTA destinations outside the article.
    ctas=[]
    for n in nodes:
        if n.tag not in {"div","section"} or id(n) in inner or n.skip:
            continue
        descendants=list(_iter_nodes(n))
        if any(id(x) in inner for x in descendants):
            continue
        if not any(x.tag=="h2" and norm(_text_of(x))=="Explore Anyscale today" for x in descendants):
            continue
        links={urlsplit(x.attrs.get("href", "")).hostname or "" for x in descendants if x.tag=="a"}
        paths={urlsplit(x.attrs.get("href", "")).path for x in descendants if x.tag=="a"}
        if "authkit.anyscale.com" in links and "/book/demo" in paths:
            ctas.append((len(descendants),n))
    if ctas:
        min(ctas,key=lambda pair:pair[0])[1].skip=True
    paras=[norm(_text_of(n)) for n in _iter_nodes(body) if n.tag=="p"]
    for n in nodes:
        if id(n) not in inner and n.tag=="div" and "image-intro" in classes(n):
            # A plain-text teaser can repeat the first complete sentence(s) of the authored body.
            # Preserve a distinct intro or one carrying links/media; never trim by fuzzy similarity.
            text=norm(_text_of(n))
            plain = not any(x.tag in {"img", "a", "video", "iframe", "audio"} for x in _iter_nodes(n))
            prefix = bool(paras and text.endswith((".", "!", "?", "。", "！", "？"))
                          and paras[0].startswith(text + " "))
            if text and plain and (text in paras or prefix):
                n.skip=True
    for n in _iter_nodes(body):
        if n.tag in {"h2","h3","h4","h5","h6"} and any(c.startswith("ArticleBody_linked-anchor__") for c in classes(n)):
            for child in n.children:
                if isinstance(child,_Node) and ((child.tag=="span" and "id" in child.attrs and norm(_text_of(child))=="Link") or (child.tag=="a" and "hidden-anchor" in classes(child))):
                    child.skip=True
    # The article's own Next data identifies video and code embeds, separate from sidebar recommendations.
    scripts=re.findall(r'<script\b(?=[^>]*\bid=[\"\']__NEXT_DATA__[\"\'])(?=[^>]*\btype=[\"\']application/json[\"\'])[^>]*>(.*?)</script>',html,re.S|re.I)
    if len(scripts)!=1:
        return ""
    try:
        props=json.loads(scripts[0])["props"]["pageProps"]
        if props.get("slug") != page.path.rstrip("/").rsplit("/",1)[-1] or props["body"]["nodeType"]!="document":
            return ""
        source=props["body"]["content"]
        if not isinstance(source,list):
            return ""
    except (ValueError,KeyError,TypeError,AttributeError):
        return ""
    videos=[];codes=[]
    for entry in source:
        try:
            if entry.get("nodeType")!="embedded-entry-block":
                continue
            target=entry["data"]["target"];kind=target["sys"]["contentType"]["sys"]["id"];fields=target["fields"]
            if kind=="embed" and isinstance(fields.get("videoUrl"),str) and isinstance(fields.get("title"),str):
                address=urlsplit(fields["videoUrl"]);query=dict(parse_qsl(address.query))
                if address.scheme=="https" and not address.username and not address.password and ((address.hostname in {"youtube.com","www.youtube.com"} and address.path=="/watch" and re.fullmatch(r"[A-Za-z0-9_-]{11}",query.get("v",""))) or (address.hostname=="youtu.be" and re.fullmatch(r"/[A-Za-z0-9_-]{11}",address.path))):
                    videos.append((fields["title"],fields["videoUrl"]))
                else:
                    videos.append(None)
            elif kind=="code" and isinstance(fields.get("body"),str) and (fields.get("language") is None or isinstance(fields.get("language"),str)):
                codes.append(((fields.get("language") or "").casefold(),fields["body"]))
        except (KeyError,TypeError,AttributeError):
            continue
    players=[n for n in _iter_nodes(body) if any(c.startswith("YoutubePlayer_container__") for c in classes(n))]
    if len(players)==len(videos) and all(videos):
        for n,(title,url) in zip(players,videos):
            a=_Node("a",{"href":url});a.children=[title];p=_Node("p");p.children=[a];n.children=[p]
    pres=[n for n in _iter_nodes(body) if n.tag=="pre"]
    if len(pres)==len(codes):
        for pre,(language,value) in zip(pres,codes):
            elems=[n for n in _iter_nodes(pre) if n.tag=="code" and
                   ({c.casefold() for c in classes(n) if c.casefold().startswith("language-")}
                    == ({"language-"+language} if language else set()))]
            if len(elems)!=1:
                continue
            code=elems[0];line_numbers=[n for n in _iter_nodes(code) if "react-syntax-highlighter-line-number" in classes(n) and re.fullmatch(r"\d+",norm(_text_of(n)))];
            if not line_numbers:
                continue
            for n in line_numbers:n.skip=True
            if re.sub(r"\s+","",_text_of(code))==re.sub(r"\s+","",value):
                code.children=[value]
            else:
                for n in line_numbers:n.skip=False
    # Contentful embeds inside list items wrap their pre in presentation-only divs.
    # Unwrap only a single-child div chain terminating in one structured code embed;
    # otherwise the list renderer treats the pre as inline and destroys indentation.
    for li in (n for n in _iter_nodes(body) if n.tag == "li"):
        for index, child in enumerate(li.children):
            current = child
            while isinstance(current, _Node) and current.tag == "div" and not current.skip:
                visible = [c for c in current.children if isinstance(c, _Node) and not c.skip
                           or isinstance(c, str) and c.strip()]
                if len(visible) != 1:
                    break
                current = visible[0]
            if (current is not child and isinstance(current, _Node)
                    and current.tag == "pre" and current in pres):
                li.children[index] = current
    published=props.get("publishedDate")
    if isinstance(published,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?",published):
        try:return datetime.fromisoformat(published.replace("Z","+00:00")).date().isoformat()
        except ValueError:pass
    return ""


def _together_blog_components(root, base_url: str) -> None:
    # Remove Together Webflow's proven duplicate layout components, not authored links.
    page = urlsplit(base_url)
    if page.hostname not in {"together.ai", "www.together.ai"} or not page.path.startswith("/blog/"):
        return
    nodes = list(_iter_nodes(root))
    def classes(n):
        return set((n.attrs.get("class") or "").split())
    def norm(n):
        return re.sub(r"\s+", " ", _text_of(n)).strip()
    mains = [n for n in nodes if n.tag == "article" and "blog-detail_main" in classes(n)]
    sidebars = [n for n in nodes if n.tag == "ul" and "blog-detail_sidebar" in classes(n)]
    if len(mains) != 1 or len(sidebars) != 1:
        return
    main, sidebar = mains[0], sidebars[0]
    # Webflow uses this sentinel instead of author-provided alt text.
    for image in _iter_nodes(main):
        if image.tag == "img" and image.attrs.get("alt") == "__wf_reserved_inherit":
            image.attrs["alt"] = ""
    # Webflow occasionally stores an authored Python example as literal text
    # in an embed div instead of a preformatted block. Require the original
    # multiline syntax and an import plus another statement, not arbitrary UI.
    for node in _iter_nodes(main):
        if node.tag == "p" and all(isinstance(c, str) for c in node.children) and not _text_of(node).strip(" \t\r\n\u200b\u200c\u200d\ufeff"):
            node.skip = True
            continue
        if node.tag != "div" or classes(node) != {"w-embed"} or not all(isinstance(c, str) for c in node.children):
            continue
        raw = _text_of(node).strip("\n")
        if len(raw) > 100000 or raw.count("\n") < 3 or not re.match(r"(?:from|import)\s", raw):
            continue
        try:
            program = ast.parse(raw)
        except (SyntaxError, ValueError, RecursionError):
            continue
        if len(program.body) >= 2 and isinstance(program.body[0], (ast.Import, ast.ImportFrom)):
            node.tag = "pre"
            node.children = [raw]
    # Some Webflow rich text uses one inline-code paragraph per physical line.
    # Only combine contiguous authored paragraphs when their indentation and
    # complete Python syntax establish a real multi-line code example.
    def inline_code_line(node):
        if not isinstance(node, _Node) or node.tag != "p" or node.skip:
            return None
        parts = [c for c in node.children if isinstance(c, _Node) or c.strip()]
        if len(parts) != 1 or not isinstance(parts[0], _Node) or parts[0].tag != "code":
            return None
        raw = _text_of(parts[0])
        return re.sub(r"^[ \t\u00a0]+", lambda m: m[0].replace("\u00a0", " "), raw)
    for parent in list(_iter_nodes(main)):
        children = parent.children
        combined = []
        i = 0
        while i < len(children):
            first = inline_code_line(children[i])
            if first is None:
                combined.append(children[i]); i += 1; continue
            j = i + 1
            lines = [first]
            while j < len(children):
                value = inline_code_line(children[j])
                if value is None:
                    break
                lines.append(value); j += 1
            body = "\n".join(lines)
            if len(lines) >= 3 and len(body) <= 100000:
                try:
                    program = ast.parse(body)
                except (SyntaxError, ValueError, RecursionError):
                    pass
                else:
                    if any(isinstance(n, (ast.For, ast.While, ast.If, ast.FunctionDef, ast.AsyncFunctionDef, ast.With)) for n in program.body):
                        pre = _Node("pre"); pre.children = [body]
                        combined.append(pre); i = j; continue
            combined.extend(children[i:j]); i = j
        parent.children = combined
    # Publisher's Webflow editor can split the initial letter of a notebook
    # link onto the preceding destination. Only repair an unambiguous complete
    # label whose second URL names the very same notebook.
    for node in _iter_nodes(main):
        if node.tag != "p":
            continue
        parts = [c for c in node.children if isinstance(c, _Node) or c.strip()]
        if len(parts) != 2 or not all(isinstance(c, _Node) and c.tag == "a" for c in parts):
            continue
        first, second = parts
        a, b = _text_of(first), _text_of(second)
        u, v = urlsplit(first.attrs.get("href", "")), urlsplit(second.attrs.get("href", ""))
        if not re.fullmatch(r"[A-Z]", a) or not re.match(r"[a-z]", b):
            continue
        if u.hostname != "github.com" or v.hostname != "github.com" or u.path.rsplit("/",1)[0] != v.path.rsplit("/",1)[0] or u.path == v.path or not v.path.endswith(".ipynb"):
            continue
        compact = lambda text: re.sub(r"[^a-z0-9]", "", text.lower())
        if compact(a + b) == compact(v.path.rsplit("/",1)[1].removesuffix(".ipynb")):
            second.children = [a] + second.children
            node.children = [second]
    authored = {id(n) for n in _iter_nodes(main)} | {id(main)}
    def resource_key(href):
        # The publisher uses both apex and www for the same official page.
        key = normalize_url(href)
        return re.sub(r"^(https?://)www\.together\.ai(?=/|$)", r"\1together.ai", key)
    authored_links = {resource_key(n.attrs["href"]) for n in _iter_nodes(main)
                      if n.tag == "a" and n.attrs.get("href")}
    authored_figures = {n.attrs.get("src") for n in _iter_nodes(main)
                        if n.tag == "img" and n.attrs.get("src")}
    for n in nodes:
        if id(n) in authored:
            continue
        if (n.tag == "a" and "is-link" in classes(n) and norm(n) == "All blog posts"
                and urlsplit(n.attrs.get("href","")).path.rstrip("/") == "/blog"):
            n.skip = True
        elif n.tag == "figure" and {"blog-detail_main-img","cc-responsive"} <= classes(n):
            imgs = [x for x in _iter_nodes(n) if x.tag=="img" and x.attrs.get("src")]
            if len(imgs) == 1 and imgs[0].attrs["src"] in authored_figures:
                n.skip = True
        elif (n.tag == "section" and "section-100" in classes(n) and "data-overflow-hidden" in n.attrs
              and any(x.tag=="h2" and norm(x)=="Related articles" for x in _iter_nodes(n))
              and any(x.tag=="button" and x.attrs.get("data-swiper-arrow")=="blog-related" for x in _iter_nodes(n))):
            n.skip = True
    # Preserve factual byline and unique publisher-provided resources.
    # A generated TOC link is not an authored source.
    replacements = []
    for item in sidebar.children:
        if not isinstance(item, _Node) or item.tag != "li":
            replacements.append(item)
            continue
        headings = [n for n in _iter_nodes(item) if n.tag=="p" and "caption-m" in classes(n)]
        label = norm(headings[0]) if len(headings)==1 else ""
        if label=="Table of contents" and "data-toc" in item.attrs and any(
                n.tag=="ul" and "blog-toc" in classes(n) for n in _iter_nodes(item)):
            continue
        if label=="Authors":
            names=[norm(n) for n in _iter_nodes(item) if n.tag=="p" and {"body-s","text-weight-medium"} <= classes(n)]
            if len(names)==1 and names[0]:
                author=_Node("p");author.children=["By "+names[0]];replacements.append(author);continue
        if label=="Links in this article" and any("text-rich-articles" in classes(n) for n in _iter_nodes(item)):
            unique=[]
            for a in _iter_nodes(item):
                if a.tag=="a" and a.attrs.get("href") and urlsplit(a.attrs["href"]).scheme in {"https","http"}:
                    href = urlsplit(a.attrs["href"])
                    if not norm(a).strip("\u200b\u200c\u200d\ufeff") or (href.hostname in {"www.together.ai", "together.ai"} and (href.path.rstrip("/") == "/newsletter" or (href.path.rstrip("/") == "/about" and href.fragment == "careers"))) or (href.hostname == "discord.gg" and norm(a) == "Discord"):
                        continue
                    if href.hostname == "x.com" and href.path.rstrip("/") == "/togethercompute" and norm(a) == "X":
                        continue
                    key=resource_key(a.attrs["href"])
                    if key not in authored_links:
                        unique.append(a);authored_links.add(key)
            if unique:
                resource=_Node("p");resource.children=["Related resources: "]
                for i,a in enumerate(unique):
                    if i:resource.children.append("; ")
                    resource.children.append(a)
                replacements.append(resource)
            continue
        replacements.append(item)
    sidebar.tag="div"
    sidebar.children=replacements


def extract_article_markdown(html: str, base_url: str) -> dict:
    """返回 {title, byline, date, markdown, reason}。reason="" 表示成功。"""
    html = html or ""
    page = urlsplit(base_url)
    if page.hostname in {"www.anthropic.com", "anthropic.com"} and page.path.rstrip("/") == "/features/making-of-claude-code":
        return _anthropic_history_article(html)
    if page.hostname == "huggingface.co" and page.path.startswith("/blog/"):
        # Legacy rendered blog markup can swallow closing list tags, a figure
        # caption and source code into an unterminated image URL / heading.
        # Restore only the two explicit malformed boundaries, retaining the
        # exact public image path, authored caption and following text.
        html = re.sub(
            r'(src="https://huggingface\.co/datasets/[^"<>\s]+/resolve/[^"<>\s]+\.(?:png|jpg|jpeg|webp|gif))'
            r'</li>\s*</ul>\s*<p>&quot;\s*></image>\s*</figure>',
            r'\1"></figure></li></ul><p>', html,
        )
        html = re.sub(
            r'<h2 class=">(\s*<a\s+id="([A-Za-z0-9_-]+)"[^>]*href="#\2"[^>]*>.*?</a>\s*<span>[^<>]+</span>)(\s*<p>)',
            r'<h2>\1</h2>\3', html, flags=re.S,
        )
    tree = _TreeBuilder()
    try:
        tree.feed(html)
    except Exception:
        pass
    root = tree.root
    _absolutize(root, base_url)
    anyscale_day = _anyscale_blog_components(root, html, base_url)
    _together_blog_components(root, base_url)
    # Cloudflare's Astro feedback component sits at the end of the main
    # document, after the final changelog entry. Drop the verified widget,
    # not the same phrase if it occurs in authored text.
    if page.hostname == "developers.cloudflare.com":
        for node in _iter_nodes(root):
            if (node.tag == "astro-island" and re.fullmatch(r"/_astro/FeedbackPrompt\.[A-Za-z0-9_-]+\.js", node.attrs.get("component-url", ""))
                    and any(n.attrs.get("id") == "feedback-form-content" for n in _iter_nodes(node))):
                node.skip = True
    # Pure carousel pagination is an interaction control, not an authored
    # numerical datum. Require the explicit accessible control group and
    # its numeric-only contents; ordinary ratios and unique slides stay.
    for node in _iter_nodes(root):
        if (node.attrs.get("role") == "group" and node.attrs.get("aria-label", "").lower() == "carousel controls"
                and "carousel-controls" in node.attrs.get("class", "")
                and re.fullmatch(r"\s*\d+\s*/\s*\d+\s*", _text_of(node))):
            node.skip = True
    # Some authored features render a decorative drop cap and a matching
    # screen-reader initial. Drop only the proven duplicate, not hidden text
    # in general (a hidden carousel slide may contain unique content).
    for node in _iter_nodes(root):
        if node.tag != "p":
            continue
        parts = [c for c in node.children if not isinstance(c, str) or c.strip()]
        if len(parts) >= 2 and all(isinstance(c, _Node) and c.tag == "span" for c in parts[:2]):
            first, accessible = parts[:2]
            if (first.attrs.get("aria-hidden") == "true"
                    and any(c.endswith(("_dropCap", "__dropCap")) for c in first.attrs.get("class", "").split())
                    and any(c.endswith(("_srOnly", "__srOnly")) for c in accessible.attrs.get("class", "").split())
                    and len(_text_of(first).strip()) == 1
                    and _text_of(first).strip() == _text_of(accessible).strip()):
                first.skip = True
    # In stylized headings, word-spans may contain no inter-word whitespace.
    # Restore it only if the complete visible title agrees with both title
    # metadata fields after removing whitespace, without guessing any words.
    headings = [n for n in _iter_nodes(root) if n.tag == "h1" and not n.skip]
    titles = {key: {n.attrs.get("content", "").strip() for n in _iter_nodes(root)
                    if n.tag == "meta" and (n.attrs.get("property") or n.attrs.get("name")) == key}
              for key in ("og:title", "twitter:title")}
    if (len(headings) == 1 and len(tree.h1_parts) == 1 and len(titles["og:title"]) == 1
            and titles["og:title"] == titles["twitter:title"]):
        heading = headings[0]
        metadata_title = next(iter(titles["og:title"]))
        visible_title = _text_of(heading).strip()
        compact = lambda value: re.sub(r"\s+", "", value).casefold()
        if (metadata_title and re.search(r"\s", metadata_title) and not re.search(r"\s", visible_title)
                and compact(visible_title) == compact(metadata_title)
                and len(heading.children) > 1 and all(isinstance(c, _Node) and c.tag == "span" for c in heading.children)):
            heading.children = [metadata_title]
            tree.h1_parts[0] = [metadata_title]
    page = urlsplit(base_url)
    if page.hostname in {"www.anthropic.com", "anthropic.com"}:
        _anthropic_chart_tables(root, html)
        _anthropic_original_videos(root)
        for node in _iter_nodes(root):
            classes = node.attrs.get("class", "").split()
            if node.attrs.get("aria-hidden") == "true" and any(c.endswith("_count") for c in classes) and re.fullmatch(r"\s*\d+\s*/\s*\d+\s*", _text_of(node)):
                node.skip = True
            elif any(isinstance(c, _Node) and c.attrs.get("role") == "tablist" for c in node.children):
                for child in node.children:
                    if isinstance(child, _Node) and child.attrs.get("aria-hidden") == "true" and any(c.endswith("_measure") for c in child.attrs.get("class", "").split()):
                        child.skip = True
    if page.hostname == "fireworks.ai" and page.path.startswith(("/blog/", "/customers/", "/research/")):
        _fireworks_article_widgets(root, html)
    # xAI news now redirects to the publisher's SpaceX Super Intelligence
    # news pages. Its explicit "article-more-title" region is recommendations,
    # not the short authored announcement.
    spacexsi_article = page.hostname=="spacexsi.com" and page.path.startswith("/news/")
    if spacexsi_article:
        for node in _iter_nodes(root):
            if (node.tag=="section" and node.attrs.get("aria-labelledby")=="article-more-title"
                    and "print:hidden" in (node.attrs.get("class") or "").split()):
                node.skip=True
    if page.hostname in {"www.siliconflow.cn", "siliconflow.cn"} and page.path.startswith(("/developer-talk/", "/news/")):
        # Explicit publisher UI containers, not authored paragraphs containing these words.
        for node in _iter_nodes(root):
            classes = node.attrs.get("class", "").split()
            if any(cls.startswith(("ArticlePage_backRow__", "ArticlePage_related__", "markdown_codeHeader__"))
                   for cls in classes) or (
                    node.attrs.get("aria-hidden") == "true"
                    and any(cls.startswith("markdown_codeGutter__") for cls in classes)):
                node.skip = True
    if page.hostname == "deepinfra.com" and page.path.startswith("/blog/"):
        # This MUI container is the rotating recommendation widget, not
        # an authored Related articles paragraph or section.
        for node in list(_iter_nodes(root)):
            children = [c for c in node.children if isinstance(c, _Node)]
            classes = (node.attrs.get("class") or "").split()
            if (node.tag == "div" and "MuiContainer-root" in classes
                    and len(children) == 3
                    and children[0].tag == "span"
                    and _inline(children[0]).strip() == "Related articles"
                    and "MuiGrid-container" in (children[1].attrs.get("class") or "").split()
                    and any(a.tag == "a" and urlsplit(a.attrs.get("href", "")).path == "/blog"
                            and _inline(a).strip() == "View all" for a in _iter_nodes(children[2]))):
                node.skip = True
            if node.tag == "pre" and any(c.tag == "code" for c in children):
                # The copy control appears after the code; it is not code.
                for c in children:
                    if (c.tag == "div" and "copy-button" in (c.attrs.get("class") or "").split()
                            and _inline(c).strip().lower() == "copy"):
                        c.skip = True
    if page.hostname == "cohere.com" and page.path.startswith("/blog/"):
        # The article footer contains rotating site-wide suggestions, not prose.
        for node in list(_iter_nodes(root)):
            if node.tag == "section" and node.attrs.get("aria-label") == "Read this next":
                node.skip = True
        # Sanity's lazy YouTube button only shows a thumbnail until clicked.
        # Match the video ID to the explicit public URL in the same HTML.
        mux_ids = re.findall(r'"_type":"mux\.video","asset":\{"_id":"[^"]+","playbackId":"([A-Za-z0-9]+)"',
                             _next_flight_text(html))
        for article in (n for n in _iter_nodes(root) if n.tag == "article" and not n.skip):
            videos = [n for n in _iter_nodes(article) if n.tag == "video" and not n.skip]
            if (videos and len(videos) == len(mux_ids) == len(set(mux_ids))
                    and all(not v.attrs.get("src") or
                            re.fullmatch(r"https://stream\.mux\.com/" + re.escape(mid) + r"\.m3u8(?:\?[^\s]*)?",
                                         v.attrs["src"])
                            for v, mid in zip(videos, mux_ids))):
                # Public playback IDs supplied by the authored CMS array,
                # confirmed against rendered HLS sources when available.
                for video, mid in zip(videos, mux_ids):
                    link = _Node("a", {"href": "https://player.mux.com/watch/" + mid})
                    link.children = ["Watch the original video demo"]
                    poster = video.attrs.get("poster", "")
                    # An authored poster paired with this exact verified public player
                    # keeps an illustration useful even without loading the video.
                    # Only accept the publisher's first-party image CDN.
                    poster_url = urlsplit(poster)
                    if (poster_url.scheme == "https"
                            and poster_url.hostname == "cdn.sanity.io"
                            and poster_url.path.startswith("/images/")):
                        img = _Node("img", {"src": poster, "alt": "Video preview"})
                        para = _Node("p")
                        para.children = [link]
                        video.tag, video.attrs, video.children, video.skip = "div", {}, [img, para], False
                    else:
                        video.tag, video.attrs, video.children, video.skip = "p", {}, [link], False
            # Cohere's authored speech examples use direct Sanity WAV assets.
            # Reuse the existing first-party media-link handling rather than embedding players.
            _restore_article_media_links(article, base_url, {"cdn.sanity.io"}, source_labels=True)
            for node in list(_iter_nodes(article)):
                if node.tag != "button" or node.attrs.get("aria-label") != "Play video":
                    continue
                matches = []
                for img in _iter_nodes(node):
                    m = re.fullmatch(r"https://img\.youtube\.com/vi/([A-Za-z0-9_-]{11})/maxresdefault\.jpg",
                                     img.attrs.get("src", "")) if img.tag == "img" else None
                    if m:
                        url = "https://www.youtube.com/watch?v=" + m[1]
                        if url in html:
                            matches.append(url)
                if len(set(matches)) == 1:
                    link = _Node("a", {"href": matches[0]})
                    link.children = ["Watch the original video"]
                    node.tag, node.attrs, node.children, node.skip = "p", {}, [link], False
    if page.hostname == "cohere.com" and page.path.startswith("/research/"):
        research_path = page.path.rstrip("/")
        flight = _next_flight_text(html)
        counters: dict[str, set[str]] = {}
        for match in re.finditer(r'"countUpNumber":(\d+),"endCountUpNumber":"\$undefined","staticSymbol":"(\+|\$undefined)","description":("(?:[^"\\]|\\.)*")', flight):
            label = json.loads(match[3])
            value = f"{int(match[1]):,}" + ("+" if match[2] == "+" else "")
            counters.setdefault(label, set()).add(value)
        seen_images = set()
        for node in list(_iter_nodes(root)):
            classes = (node.attrs.get("class") or "").split()
            if node.tag == "img":
                src = node.attrs.get("src", "")
                label = node.attrs.get("alt", "")
                if ("z-background" in classes or
                        (label == "Image for Aesthetics Purposes" and research_path != "/research/aya")
                        or label == "Background image for aesthetic purposes"):
                    node.skip = True
                elif src and (src, label) in seen_images:
                    node.skip = True
                elif src and not node.skip:
                    seen_images.add((src, label))
            if node.tag == "div" and "min-w-[150px]" in classes and not node.skip:
                children = [x for x in node.children if isinstance(x, _Node) and not x.skip]
                if len(children) == 2 and children[0].tag == "div" and children[1].tag == "p":
                    label = _text_of(children[1]).strip()
                    values = counters.get(label, set())
                    if len(values) == 1:
                        node.tag, node.attrs, node.children = "p", {}, [f"{next(iter(values))} — {label}"]
            if node.tag == "li" and {"border-t", "border-neutral-50"} <= set(classes):
                links = [a for a in _iter_nodes(node) if a.tag == "a" and
                         "group/title" in (a.attrs.get("class") or "").split() and
                         urlsplit(urljoin(base_url, a.attrs.get("href", ""))).path.startswith("/research/papers/")]
                days = {_publication_day(_text_of(x).strip(), display=True) for x in _iter_nodes(node)
                        if x.tag == "p" and not x.skip} - {""}
                if len(links) == 1 and len(days) == 1:
                    node.children = [links[0], f" ({next(iter(days))})"]
            if node.tag != "a" or node.skip:
                continue
            href = urljoin(base_url, node.attrs.get("href", ""))
            if urlsplit(href).scheme not in {"https", "http"} or re.search(r"[\s()<>]", href):
                continue
            targets = []
            if "group/calloutCard" in classes:
                targets = [h for h in _iter_nodes(node) if h.tag == "h3" and not h.skip]
                if len(targets) == 1 and research_path == "/research/futures-of-work":
                    for img in _iter_nodes(node):
                        if img.tag == "img" and img.attrs.get("alt") == "Image for Context":
                            img.skip = True
            elif "group/card" in classes:
                targets = [x for x in _iter_nodes(node) if x.tag == "p" and not x.skip and
                           _text_of(x).strip() == "Read the story"]
            elif "group/simpleCalloutCard" in classes:
                targets = [x for x in _iter_nodes(node) if x.tag == "p" and not x.skip and
                           "text-web3-18-heading" in (x.attrs.get("class") or "").split()]
            if len(targets) == 1:
                target = targets[0]
                link = _Node("a", {"href": href}); link.children = target.children
                target.children = [link]
    if page.hostname == "research.meta.ai" and page.path.startswith("/blog/"):
        # Static archive of authored DASH videos. Their original MP4 is in src;
        # player chrome is not prose and must not be reproduced.
        for article in (n for n in _iter_nodes(root) if n.tag == "article" and not n.skip):
            for widget in list(_iter_nodes(article)):
                classes = (widget.attrs.get("class") or "").split()
                if widget.tag != "div" or not any(re.fullmatch(r"dash-video-player-module__[^_]+__player", c) for c in classes):
                    continue
                vids = [v for v in _iter_nodes(widget) if v.tag == "video"
                        and v.attrs.get("data-observability-video-media-key")]
                if len(vids) != 1:
                    continue
                v = vids[0]
                src = v.attrs.get("src", "")
                media = urlsplit(src)
                if (media.scheme != "https" or not re.fullmatch(r"video-[a-z0-9-]+\.xx\.fbcdn\.net", media.netloc)
                        or not media.path.lower().endswith(".mp4") or re.search(r"[\s()<>]", src)):
                    continue
                label = (v.attrs.get("aria-label") or "Watch the original video").replace("[", "［").replace("]", "］")
                link = _Node("a", {"href": src});link.children = [label]
                video_block = _Node("p");video_block.children = [link]
                children = [video_block]
                for track in _iter_nodes(v):
                    href = track.attrs.get("src", "")
                    if (track.tag == "track" and track.attrs.get("kind") == "captions"
                            and re.fullmatch(r"/articles/[a-z0-9-]+/[a-z0-9.-]+\.vtt", href, re.I)):
                        link = _Node("a", {"href": urljoin(base_url,href)})
                        link.children = ["Original captions (" + (track.attrs.get("label") or "VTT") + ")"]
                        block = _Node("p");block.children = [link]
                        children.append(block)
                widget.children = children
    if page.hostname == "ai.meta.com" and page.path.startswith("/blog/"):
        # Related-post cards are page navigation, unlike authored inline links.
        for node in _iter_nodes(root):
            if (node.tag == "div" and "_ampp" in (node.attrs.get("class") or "").split()
                    and _text_of(node).strip().startswith("Related Posts")
                    and sum(1 for a in _iter_nodes(node) if a.tag == "a"
                            and _text_of(a).strip() == "Read post") >= 2):
                node.skip = True
        # Article research CTAs use anchor > layout div > label + SVG.
        # The generic block renderer otherwise preserves only the label.
        for node in _iter_nodes(root):
            classes = set((node.attrs.get("class") or "").split())
            if (node.tag == "a" and node.attrs.get("data-ms-clickable") == "true"
                    and "_a6rw" in classes and not node.skip):
                children = [c for c in node.children if not isinstance(c, str) or c.strip()]
                if len(children) != 1 or not isinstance(children[0], _Node):
                    continue
                label = children[0]
                if label.tag != "div" or "_a6eu" not in (label.attrs.get("class") or "").split():
                    continue
                text = _text_of(label).strip()
                href = node.attrs.get("href", "")
                if text and urlsplit(href).scheme in {"https", "http"} and not re.search(r"[\s()<>]", href):
                    node.children = [text]
    if page.hostname == "about.fb.com" and page.path.startswith("/news/"):
        _meta_article_media(root)
        # Newsroom chrome has exact template classes; preserve the authored
        # post body and hero media even when the headline HTML is malformed.
        for node in _iter_nodes(root):
            classes = set((node.attrs.get("class") or "").split())
            if ((node.tag == "div" and classes & {"back-to-newsroom", "news-label", "speechify-player",
                                                  "entry-taxonomy", "entry-share", "related-posts", "archive-links-column"})
                    or (node.tag == "h2" and "related-posts-title" in classes)
                    or (node.tag == "section" and {"recap-collage", "js-recap-collage"} <= classes)
                    or (node.tag == "img" and "recap-panel__logo" in classes and node.attrs.get("alt") == "")):
                node.skip = True
    if page.hostname == "openai.com":
        from ops.openai_article_media import normalize_openai_media
        normalize_openai_media(root, base_url, iter_nodes=_iter_nodes, text_of=_text_of, node_type=_Node, raw_html=html)
        # A CMS video asset can be exposed through Next Image's thumbnail
        # parameters. A .mp4 source is not a static image; emit only a link.
        for node in _iter_nodes(root):
            if node.tag != "img" or node.skip:
                continue
            try:
                asset = urlsplit(node.attrs.get("src") or "")
            except ValueError:
                node.skip = True
                continue
            if (asset.scheme == "https" and asset.netloc == "cdn.openai.com"
                    and asset.path.startswith("/ctf-cdn/") and asset.path.lower().endswith(".mp4")
                    and not re.search(r"[\s()<>]", asset.path)):
                label = (node.attrs.get("alt") or "").strip() or "View original video"
                node.tag = "a"
                node.attrs = {"href": urlunsplit((asset.scheme, asset.netloc, asset.path, "", ""))}
                node.children = [label.replace("[", "［").replace("]", "］")]
        # Browser-only announcement belongs to the external-link accessibility
        # widget, not the authored link text. Keep meaningful sr-only labels.
        for node in _iter_nodes(root):
            if node.tag != "a" or node.attrs.get("target") != "_blank":
                continue
            for child in node.children:
                if (isinstance(child, _Node) and child.tag == "span"
                        and "sr-only" in child.attrs.get("class", "").split()
                        and _text_of(child).strip() == "(opens in a new window)"
                        and any((isinstance(other, str) and other.strip().strip("\u2060"))
                                or (isinstance(other, _Node) and other is not child
                                    and not other.skip and _text_of(other).strip())
                                for other in node.children)):
                    child.skip = True
    hero_date = None
    if page.hostname == "openai.com":
        hero_date = _openai_article_hero(root)
    if page.hostname == "openai.com" and _strip_path_locale("openai.com", page.path).startswith("/index/"):
        if hero_date is None:
            # The older article template puts the publication label immediately
            # before the headline. Card times elsewhere cannot date this page.
            article = next((n for n in _iter_nodes(root) if n.tag == "article" and not n.skip), None)
            if article is not None:
                headline = next((n for n in _iter_nodes(article) if n.tag == "h1" and not n.skip), None)
                for parent in _iter_nodes(article):
                    if "wrap-break-word" not in (parent.attrs.get("class") or "").split():
                        continue
                    siblings = [n for n in parent.children if isinstance(n, _Node) and not n.skip]
                    if headline not in siblings or siblings.index(headline) == 0:
                        continue
                    label = siblings[siblings.index(headline) - 1]
                    classes = set((label.attrs.get("class") or "").split())
                    if label.tag == "p" and {"mb-6", "text-meta", "text-primary-60"} <= classes:
                        hero_date = _publication_day(_text_of(label), display=True)
                    break
        # Decorative language badges/sprites inside the official headline are
        # distinct from both the headline text and real figures further down.
        for heading in _iter_nodes(root):
            if heading.tag == "h1" and not heading.skip:
                for child in heading.children:
                    if (isinstance(child, _Node) and child.tag == "span"
                            and child.attrs.get("data-language-artwork") == "true"
                            and child.attrs.get("aria-hidden") == "true"):
                        child.skip = True
    if page.hostname in {"www.anthropic.com", "anthropic.com"} and page.path.startswith("/features/"):
        _anthropic_feature_hero(root)
    title, byline, date, date_aliases = _extract_meta(root, tree, base_url)
    if not date and anyscale_day:
        date, date_aliases = anyscale_day, (anyscale_day,)
    if page.hostname in {"www.anthropic.com", "anthropic.com"}:
        # The launch metadata rail is genuine evidence for publication date;
        # hide it from article prose only after extracting that evidence.
        for node in _iter_nodes(root):
            if node.attrs.get("data-launch-metadata") == "true":
                node.skip = True
    if page.hostname == "about.fb.com" and page.path.startswith("/news/"):
        for node in _iter_nodes(root):
            if node.tag == "div" and "post-date" in (node.attrs.get("class") or "").split():
                node.skip = True
    if hero_date is not None:
        date, date_aliases = hero_date, (hero_date,) if hero_date else ()
    elif not date and page.hostname == "openai.com":
        if structured_day := _openai_structured_article_date(root, page, html):
            date, date_aliases = structured_day, (structured_day,)
    previous_day = date
    title, date = _openai_intelligent_ui(root, page, title, date)
    if date != previous_day:
        date_aliases = (date,) if date else ()
    if page.hostname == "jina.ai" and page.path.startswith("/news/"):
        for node in _iter_nodes(root):
            classes = set((node.attrs.get("class") or "").split())
            if (node.tag == "i" and node.attrs.get("aria-hidden") == "true"
                    and node.attrs.get("role") == "presentation"
                    and {"material-symbols", "q-chip__icon"} <= classes):
                node.skip = True
    if page.hostname in {"www.ai21.com", "ai21.com"} and page.path.startswith("/blog/"):
        _ai21_article_widgets(root, base_url)
    if page.hostname == "huggingface.co" and page.path.startswith(("/blog/", "/papers/")):
        _skip_hf_html_widgets(root, page.path)
        if page.path.startswith("/blog/"):
            _hf_author_video(root, base_url)

    def _fail(reason):
        return {"title": title, "byline": byline, "date": date, "markdown": "", "reason": reason}

    blob = _groq_blob_changelog(tree.github_payload, page, page.fragment)
    if blob is not None:
        section_title, section_day, markdown = blob
        if not markdown:
            return _fail("empty")
        return {"title": section_title, "byline": "", "date": section_day,
                "date_aliases": (section_day,) if section_day else (),
                "markdown": markdown, "reason": ""}
    if _groq_commit(page):
        commit_url = f"https://github.com{page.path}"
        exact_date, exact_aliases = _groq_commit_date(tree.github_payload, commit_url)
        if exact_date:
            date, date_aliases = exact_date, exact_aliases
        markdown = _groq_commit_markdown(tree.github_payload, commit_url)
        if not markdown:
            return _fail("blocked" if _BLOCKED_RE.search(title) else "empty")
        return {"title": title, "byline": byline, "date": date,
            "date_aliases": date_aliases or ((date,) if date else ()),
            "markdown": markdown, "reason": ""}

    if not date and (groq_date := _groq_blog_date(root, page)):
        date, date_aliases = groq_date, (groq_date,)
    main = _find_main(root)
    modular_hero_image = None
    if page.hostname in {"www.modular.com", "modular.com"} and page.path.startswith("/blog/"):
        # The migrated Webflow template's JSON-LD can date the migration,
        # while the canonical article hero retains its original publication day.
        # Scope to the unique heading, metadata and rich-text body, not cards.
        def modular_nodes(parent, tag, classes):
            return [n for n in _iter_nodes(parent) if n.tag == tag and not n.skip
                    and set(classes.split()) <= set((n.attrs.get("class") or "").split())]

        matched, _, _ = _head_publication_meta(tree, base_url)
        heroes = modular_nodes(root, "section", "section_blog-detail_hero")
        sections = modular_nodes(root, "section", "section-content-blog-template")
        if matched and len(heroes) == len(sections) == 1:
            headers = modular_nodes(heroes[0], "div", "blog-detail_hero")
            containers = modular_nodes(sections[0], "div", "blog-container")
            if len(headers) == len(containers) == 1:
                headings = modular_nodes(headers[0], "h1", "blog-heading")
                bodies = modular_nodes(containers[0], "figure", "text-rich-text w-richtext")
                if len(headings) == len(bodies) == 1 and _subtree_text_len(bodies[0]) >= _MIN_BODY_CHARS:
                    main = bodies[0]
                    # Webflow's editor inserts invisible spacer paragraphs
                    # and an internal alt-text placeholder, not author text.
                    labeled_links = {n.attrs.get("href") for n in _iter_nodes(main)
                                     if n.tag == "a" and _text_of(n).strip().strip("\u200d").strip()}
                    for node in _iter_nodes(main):
                        if node.tag == "img" and node.attrs.get("alt") == "__wf_reserved_inherit":
                            node.attrs["alt"] = ""
                        if (_text_of(node).strip() == "\u200d" and node.children
                                and all(isinstance(c, str) or c.tag == "br" for c in node.children)
                                and (node.tag in {"p", "code", "strong", "em"}
                                     or (node.tag == "a" and node.attrs.get("href") in labeled_links))):
                            node.skip = True
                    _modular_numbered_pr_links(main)
                    title = _text_of(headings[0]).strip()
                    labels = [child for n in modular_nodes(headers[0], "div", "text-color-twilight60")
                              for child in n.children if isinstance(child, _Node) and not child.skip
                              and child.tag == "p" and {"text-size-accent", "text-weight-medium"}
                              <= set((child.attrs.get("class") or "").split())]
                    if len(labels) == 1 and (day := _publication_day(_text_of(labels[0]), display=True)):
                        date, date_aliases = day, (day,)
                    names = [_text_of(n).strip() for item in modular_nodes(headers[0], "div", "blog-detail_hero-list-item")
                             for n in modular_nodes(item, "p", "text-size-tiny text-style-robotomono text-style-allcaps")]
                    byline = ", ".join(dict.fromkeys(name for name in names if name))
                    pictures = [n for wrapper in modular_nodes(heroes[0], "div", "blog-detail_img")
                                for n in modular_nodes(wrapper, "img", "max-width-full") if n.attrs.get("src")]
                    if len(pictures) == 1 and all(n.attrs.get("src") != pictures[0].attrs["src"]
                                                  for n in modular_nodes(main, "img", "")):
                        modular_hero_image = pictures[0]
    if page.hostname == "huggingface.co" and page.path.startswith("/blog/"):
        # Current published blog layout keeps page navigation, publication
        # metadata and author byline as siblings of the authored rich text.
        # Select the exact uniquely scoped body, not the whole prose wrapper.
        wrappers = [n for n in _iter_nodes(root) if n.tag == "div" and not n.skip
                    and {"blog-content", "copiable-code-container"} <= set(n.attrs.get("class", "").split())]
        if len(wrappers) == 1:
            wrapper = wrappers[0]
            headings = [c for c in wrapper.children if isinstance(c, _Node) and c.tag == "h1" and not c.skip]
            authored = [c for c in wrapper.children if isinstance(c, _Node) and c.tag == "div" and not c.skip
                        and {"relative", "overflow-clip", "[&>:last-child]:mb-0"} <= set(c.attrs.get("class", "").split())]
            if len(headings) == len(authored) == 1 and _subtree_text_len(authored[0]) >= _MIN_BODY_CHARS:
                main = authored[0]
                _hf_repair_setext_metadata_fence(main)
    mistral_notice = mistral_report = None
    if page.hostname in {"mistral.ai", "www.mistral.ai"} and re.match(r"/(?:[a-z]{2}/)?news/", page.path):
        # The article hero and sticky progress footer surround the unique
        # authored section. Use the actual DOM boundary, not text matches
        # (e.g. “Share this post” might be legitimate authored prose).
        articles = [n for n in _iter_nodes(root) if n.tag == "article" and not n.skip
                    and n.attrs.get("id") == "blogpost"]
        if len(articles) == 1:
            article = articles[0]
            headers = [c for c in article.children if isinstance(c, _Node) and not c.skip and
                       (c.tag in {"section", "mistral-section-hero-studio-2"} or re.fullmatch(r"mistral-block-hero-post-[a-z0-9-]+", c.tag))]
            authored = [n for c in article.children if isinstance(c, _Node) and not c.skip and c.tag == "div"
                        for n in _iter_nodes(c) if n.tag == "section" and not n.skip
                        and set(n.attrs.get("class", "").split()) == {"relative", "w-full"}]
            if len(headers) == len(authored) == 1 and _subtree_text_len(authored[0]) >= _STUB_BODY_CHARS:
                main = authored[0]
                _mistral_restore_list_structure(main)
                _mistral_theme_assets(main)
                # Verified product-status notices outside the authored body
                # are valuable, unlike navigation widgets. Keep them clearly
                # separated from the historical publication text.
                body_nodes = {id(n) for n in _iter_nodes(main)}
                notices = [n for n in _iter_nodes(article) if n.tag == "div" and not n.skip
                           and id(n) not in body_nodes and "payload-richtext" in n.attrs.get("class", "").split()
                           and _text_of(n).strip().startswith("Heads up:")
                           and any(c.tag == "strong" and _text_of(c).strip().startswith("Heads up:") for c in _iter_nodes(n))]
                if len(notices) == 1:
                    mistral_notice = notices[0]
                # A research article may include its own technical paper in
                # the sidebar. Retain the actual paper reference, not a CTA
                # duplicate or an unrelated recommendation.
                reports = []
                for node in _iter_nodes(article):
                    if node.tag != "div" or node.skip or id(node) in body_nodes or node.attrs.get("class") != "p-4":
                        continue
                    parts = [c for c in node.children if isinstance(c, _Node) and not c.skip]
                    if (len(parts) == 2 and parts[0].tag == "h2" and _text_of(parts[0]).strip() == "Technical Report"
                            and parts[1].tag == "div" and "prose" in parts[1].attrs.get("class", "").split()):
                        links = [c for c in _iter_nodes(parts[1]) if c.tag == "a" and not c.skip]
                        if len(links) == 1 and re.fullmatch(r"https://arxiv\.org/abs/[0-9.]+(?:v[0-9]+)?", links[0].attrs.get("href", "")):
                            reports.append(node)
                if len(reports) == 1:
                    mistral_report = reports[0]
                # The date and author share the hero's explicit text field
                # style; never infer a date from an unrelated body paragraph.
                meta = [_text_of(n).strip() for n in _iter_nodes(headers[0]) if n.tag == "p"
                        and set(n.attrs.get("class", "").split()) == {"text-body-small", "text-current"}]
                days = [day for value in meta if (day := _publication_day(value, display=True))]
                # The uniquely scoped visible publication date is authoritative
                # for this news template; legacy JSON-LD can contain a stale date.
                if len(days) == 1:
                    date, date_aliases = days[0], (days[0],)
                authors = [value[3:].strip() for value in meta if value.startswith("By ") and value[3:].strip()]
                if len(authors) == 1 and not byline:
                    byline = authors[0]
    if page.hostname == "aws.amazon.com" and page.path.startswith("/blogs/"):
        # The category heading is outside the unique TechArticle wrapper.
        articles = [n for n in _iter_nodes(root) if n.tag == "article" and not n.skip
                    and n.attrs.get("typeof") == "TechArticle" and "blog-post" in n.attrs.get("class", "").split()]
        if len(articles) == 1:
            article = articles[0]
            sections = [n for n in article.children if isinstance(n, _Node) and n.tag == "section"
                        and "blog-post-content" in n.attrs.get("class", "").split() and not n.skip]
            if len(sections) == 1:
                main = article
                # A WordPress centered illustration at the end of a prose
                # paragraph is a block figure, not an inline word or icon.
                # Keep the exact image attributes and source, not a guessed caption.
                for parent in [sections[0], *list(_iter_nodes(sections[0]))]:
                    children = []
                    for child in parent.children:
                        if isinstance(child, _Node) and child.tag == "p" and not child.skip:
                            parts = [c for c in child.children if not isinstance(c, str) or c.strip()]
                            if len(parts) > 1 and isinstance(parts[-1], _Node) and parts[-1].tag == "img":
                                img = parts[-1]
                                classes = img.attrs.get("class", "").split()
                                if ("aligncenter" in classes and any(re.fullmatch(r"wp-image-[0-9]+", c) for c in classes)
                                        and img.attrs.get("src") and _text_of(child).strip()):
                                    child.children.remove(img)
                                    children.extend([child, img])
                                    continue
                        children.append(child)
                    parent.children = children
                # Some WordPress articles keep the author heading and card
                # footer together inside an mceTemp wrapper, rather than
                # directly in the article section. Match that observed layout
                # only when the author heading directly precedes the footer.
                author_footers = [n for n in sections[0].children
                                  if isinstance(n, _Node) and n.tag == "footer"]
                for wrapper in _iter_nodes(sections[0]):
                    if (wrapper.tag != "div" or wrapper.skip
                            or "mceTemp" not in wrapper.attrs.get("class", "").split()):
                        continue
                    blocks = [n for n in wrapper.children if isinstance(n, _Node)]
                    for heading, footer in zip(blocks, blocks[1:]):
                        if (heading.tag == "h2" and not heading.skip
                                and _text_of(heading).strip().casefold() in {"about the authors", "about the author"}
                                and footer.tag == "footer"):
                            author_footers.append(footer)
                for footer in author_footers:
                    cards = [n for n in footer.children if isinstance(n, _Node)]
                    if not cards or not all(n.tag == "div" and "blog-author-box" in n.attrs.get("class", "").split() for n in cards):
                        continue
                    names = []
                    for card in cards:
                        headings = [n for n in card.children if isinstance(n, _Node) and n.tag == "h3"]
                        if len(headings) != 1 or not (name := _text_of(headings[0], include_skip=True).strip()):
                            break
                        names.append(name)
                    if len(names) == len(cards):
                        items = []
                        for name in names:
                            item = _Node("li")
                            item.children = [name]
                            items.append(item)
                        footer.tag, footer.attrs, footer.children, footer.skip = "ul", {}, items, False
    if page.hostname in {"grok.com", "x.ai", "spacexsi.com", "www.grok.com", "www.x.ai", "www.spacexsi.com"} and page.path.startswith("/news/"):
        # The visible headline, not the site-brand suffix of the SEO title.
        if len(tree.h1_parts) == 1 and (headline := "".join(tree.h1_parts[0]).strip()):
            if title in {headline, headline + " | Grok", headline + " | SpaceX Super Intelligence", headline + " | xAI"}:
                title = headline
        # Cloudflare wraps the author's contact link in a reversible hex
        # representation. Recover only a valid same-site protected address.
        for node in _iter_nodes(main):
            if node.tag != "a":
                continue
            target = urlsplit(node.attrs.get("href", ""))
            if (target.hostname != page.hostname or target.path != "/cdn-cgi/l/email-protection"
                    or not re.fullmatch(r"[a-fA-F0-9]{6,512}", target.fragment) or len(target.fragment) % 2):
                continue
            try:
                encoded = bytes.fromhex(target.fragment)
                address = bytes(c ^ encoded[0] for c in encoded[1:]).decode("ascii")
            except (ValueError, UnicodeDecodeError):
                continue
            if re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", address):
                node.attrs["href"] = "mailto:" + address
                if " ".join(_text_of(node).split()) == "[email protected]":
                    node.children = [address]
    if page.hostname == "jina.ai" and page.path.startswith("/news/"):
        authored = [ch for n in _iter_nodes(root) if n.tag == "article" and not n.skip
                    and "article" in (n.attrs.get("class") or "").split()
                    for ch in n.children if isinstance(ch, _Node) and ch.tag == "section"
                    and not ch.skip and "gh-content" in (ch.attrs.get("class") or "").split()]
        if len(authored) == 1:
            main = authored[0]
            _restore_jina_single_tab_bar_tables(main)
            # The headline's dedicated capture excludes decorative SVG text.
            if len(tree.h1_parts) == 1 and (headline := "".join(tree.h1_parts[0]).strip()):
                title = headline
    if page.hostname == "openai.com" and _strip_path_locale("openai.com", page.path).startswith(("/index/", "/business/", "/global-affairs/")):
        authored = [n for n in _iter_nodes(root) if n.tag == "article" and not n.skip
                    and {"flex", "min-w-0", "flex-col"} <= set(n.attrs.get("class", "").split())]
        if len(authored) == 1:
            main = authored[0]
    # MiniMax's page title is an SEO label, sometimes different from the
    # visible article headline. Only use the unique authored article wrapper
    # and captured H1; unmarked time belongs to that same headline header.
    if page.hostname in {"www.minimax.cn", "minimax.cn"} and page.path.startswith(("/blog/", "/news/")):
        # Older news templates put the same headline in the hero and HTML
        # body. Remove only the uniquely matched duplicate and its own
        # publication-date label; actual API/product hyperlinks and cover stay.
        if page.path.startswith("/news/") and len(tree.h1_parts) == 1:
            containers = [n for n in _iter_nodes(root) if n.tag == "main" and not n.skip]
            if len(containers) == 1:
                candidate = containers[0]
                sections = [n for n in candidate.children if isinstance(n, _Node) and n.tag == "div" and not n.skip]
                hero = [n for n in sections if any(isinstance(c, _Node) and c.tag == "h1" and not c.skip for c in n.children)]
                prose = [n for n in sections if {"text-brand-1", "m-0", "p-0", "lg:w-[768px]"} <= set((n.attrs.get("class") or "").split())]
                if len(hero) == len(prose) == 1 and hero[0] is not prose[0]:
                    headlines = [n for n in hero[0].children if isinstance(n, _Node) and n.tag == "h1" and not n.skip]
                    levels = [n for n in _iter_nodes(prose[0]) if n.tag == "h2" and not n.skip]
                    dates = [n for n in hero[0].children if isinstance(n, _Node) and n.tag in {"div", "time", "p"} and _publication_day(_text_of(n))]
                    normalize = lambda t: re.sub(r'[“”"\s]', '', t)
                    if len(headlines) == 1 and levels and len(dates) == 1 and normalize(_text_of(headlines[0])) == normalize(_text_of(levels[0])):
                        day = _publication_day(_text_of(dates[0]))
                        if not date or date == day:
                            title = _text_of(headlines[0]).strip()
                            date, date_aliases = day, (day,)
                            headlines[0].skip = dates[0].skip = True
                            main = candidate
        authored = [n for n in _iter_nodes(root) if n.tag == "div" and not n.skip and
                    any(c.startswith("ArticleBlocks_body__") for c in n.attrs.get("class", "").split())]
        if len(authored) == 1 and len(tree.h1_parts) == 1:
            main = authored[0]
            headline = "".join(tree.h1_parts[0]).strip()
            if headline:
                title = headline
            if not date:
                # Header's own time element is visible but the generic tree
                # drops header children. Require uniquely matching canonical path.
                canonical = re.search(r'<link\b[^>]*rel=["\']canonical["\'][^>]*href=["\']([^"\']+)["\']', html, re.I)
                if canonical and unquote(urlsplit(canonical[1]).path) == unquote(page.path):
                    heads = [h for h in re.findall(r"<header\b[^>]*>(.*?)</header>", html, re.I | re.S)
                             if re.search(r"<h1\b", h, re.I)]
                    if len(heads) == 1:
                        labels = re.findall(r"<time\b[^>]*>\s*(20\d{2}-\d{2}-\d{2})\s*</time>", heads[0], re.I)
                        if len(labels) == 1 and (day := _publication_day(labels[0])):
                            date, date_aliases = day, (day,)
    if page.hostname in {"inceptionlabs.ai", "www.inceptionlabs.ai"} and page.path.startswith("/blog/"):
        _dedupe_framer_code_variants(main)
        _restore_framer_video_links(main)
    article_cover = ""
    if (inference_content := _inference_article_content(root, base_url)) is not None:
        main = inference_content
    if (sensetime_content := _sensetime_article_content(root, base_url)) is not None:
        main = sensetime_content
    if page.hostname == "www.stepfun.com" and re.fullmatch(r"/news/[A-Za-z0-9_-]+/?", page.path):
        # The official news detail publishes a standalone dateline immediately
        # before its only article headline. Do not use dates from later prose.
        articles = [n for n in _iter_nodes(root) if n.tag == "article" and not n.skip]
        if len(articles) == 1:
            article = articles[0]
            lead = [n for n in article.children if isinstance(n, _Node) and not n.skip]
            if (len(lead) >= 3 and lead[0].tag == "p" and lead[1].tag == "h1"
                    and re.fullmatch(r"20\d{2}年\d{1,2}月\d{1,2}日", _text_of(lead[0]).strip())):
                if not date and (day := _publication_day(_text_of(lead[0]).strip(), display=True)):
                    date, date_aliases = day, (day,)
                # Preserve only first-party authored native media in the
                # verified article, with links to the article rather than
                # embedding media or downloading audio/video.
                main = article
                _restore_article_media_links(main, base_url, {"static.stepfun.com"}, source_page_only=True)
    mimo_content = _mimo_news_content(root, base_url)
    if mimo_content is not None:
        main = mimo_content
    if page.hostname == "hunyuan.tencent.com" and re.fullmatch(r"/research/[A-Za-z0-9_-]+/?", page.path):
        # The rendered research detail has an exact authored-content wrapper;
        # its sibling TOC, comment form and recommended cards are not the article.
        wrappers = [n for n in _iter_nodes(root) if n.tag == "div" and not n.skip
                    and "blog-detail-content-wrapper" in (n.attrs.get("class") or "").split()]
        if len(wrappers) == 1:
            main = wrappers[0]
            for node in _iter_nodes(main):
                if set((node.attrs.get("class") or "").split()) & {
                    "cherry-flex-toc", "comment-list-wrapper", "blog-recommend"
                }:
                    node.skip = True
            # Preserve actual public discussion independently of the composer,
            # avatars, IP location and expand/collapse controls. Related cards
            # are retained only as real links, not guessed from a title.
            comments = []
            for node in _iter_nodes(root):
                if not {"t-comment", "hyr-comment-list-item"} <= set((node.attrs.get("class") or "").split()):
                    continue
                def part(token):
                    return next((_text_of(c).strip() for c in _iter_nodes(node)
                                 if token in (c.attrs.get("class") or "").split()), "")
                text = part("expandable-text__content")
                if not text:
                    continue
                author = part("hyr-comment-list-item-author__name")
                day = part("hyr-comment-list-item__datetime")
                comment = _Node("p", {})
                comment.children = [" — ".join(v for v in (author, day) if v) + ": " if author or day else "", text]
                comments.append(comment)
            if comments:
                heading = _Node("h2", {})
                heading.children = ["社区讨论"]
                main.children.extend([heading, *comments])
            related = []
            for node in _iter_nodes(root):
                if "blog-recommend-card" not in (node.attrs.get("class") or "").split():
                    continue
                for link in _iter_nodes(node):
                    if link.tag == "a" and re.fullmatch(r"https://hunyuan\.tencent\.com/research/[A-Za-z0-9_-]+/?", link.attrs.get("href", "")) and _text_of(link).strip():
                        related.append(link)
                        break
            if related:
                heading = _Node("h2", {})
                heading.children = ["相关阅读"]
                main.children.append(heading)
                for link in related:
                    line = _Node("p", {})
                    line.children = [link]
                    main.children.append(line)
    kimi_content = _kimi_docs_content(root, base_url)
    if kimi_content is not None:
        main = kimi_content
        # Some older articles publish the exact day as a leading authored
        # blockquote, not in a metadata field.
        first = next((n for n in main.children if isinstance(n, _Node) and not n.skip), None)
        if not date and first is not None and first.tag == "blockquote":
            if m := re.fullmatch(r"本文发布于\s*(20[0-9]{2}-[0-9]{2}-[0-9]{2})", _text_of(first).strip()):
                date = _publication_day(m[1])
                date_aliases = (date,) if date else ()
    if page.hostname == "huggingface.co" and page.path.startswith("/papers/"):
        paper_content, paper_day = _hf_paper_body(root, base_url)
        if paper_content is not None:
            main = paper_content
            if not date and paper_day:
                date, date_aliases = paper_day, (paper_day,)
    if page.hostname in {"longcat.ai", "www.longcat.ai"} and page.path.startswith("/blog/"):
        longcat_body, hero_day = _longcat_blog_page(root, base_url)
        if longcat_body is not None:
            main = longcat_body
            if not date and hero_day:
                date, date_aliases = hero_day, (hero_day,)
    if page.hostname == "claude.com" and page.path.startswith(("/resources/articles/", "/blog/")):
        if (content := _claude_article_content(root)) is not None:
            main = content
    elif page.hostname in {"www.anthropic.com", "anthropic.com"} and page.path.startswith(("/news/", "/research/")):
        article_cover = _anthropic_article_cover(main)
    if page.hostname in {"www.shuyanai.com", "shuyanai.com"} and re.fullmatch(r"/blogs/[0-9]+/?", page.path):
        # The vendor's detail template puts the editorial content in an
        # article, with a hero and lead, while the recommendation/CTA cards
        # are siblings. Keep those cards out of the archived article.
        articles = [n for n in _iter_nodes(root) if n.tag == "article" and not n.skip
                    and {"flex", "flex-col", "gap-8"} <= set((n.attrs.get("class") or "").split())]
        if len(articles) == 1:
            candidate = articles[0]
            prose = [n for n in candidate.children if isinstance(n, _Node) and n.tag == "div"
                     and {"prose", "prose-stone"} <= set((n.attrs.get("class") or "").split())]
            if len(prose) == 1:
                main = candidate
                for lead in candidate.children:
                    if not isinstance(lead, _Node) or lead.tag != "div" or lead is prose[0]:
                        continue
                    for glyph in lead.children:
                        if (isinstance(glyph, _Node) and glyph.tag == "span"
                                and glyph.attrs.get("aria-hidden") == "true" and _text_of(glyph).strip() == "“"):
                            glyph.skip = True
                for node in _iter_nodes(prose[0]):
                    if node.tag == "a":
                        # The source CMS has occasionally swallowed Chinese
                        # punctuation and adjacent prose into local URLs.
                        # Separate only an unmistakable first-party URL;
                        # visible trailing text stays in the rendered article.
                        href = node.attrs.get("href", "")
                        if match := re.fullmatch(
                                r"(https?://(?:www\.|platform\.)?shuyanai\.com(?:/[A-Za-z0-9/_-]*)?)([。，（），].+)",
                                href):
                            node.attrs["href"] = match[1]
                            if len(node.children) == 1 and isinstance(node.children[0], str):
                                label = node.children[0]
                                if label.endswith(match[2]):
                                    link = _Node("a", {"href": match[1]})
                                    link.children = [label[:-len(match[2])]]
                                    node.tag, node.attrs, node.children = "span", {}, [link, match[2]]
                    # Authored video demos can be opened as static links;
                    # do not embed a third-party player or autoplay.
                    if (node.tag == "video" and node.attrs.get("controls") == "true"
                            and not node.children and re.fullmatch(
                                r"https://ico\.shuyanai\.com/backend/p/[0-9a-f-]{36}\.mp4",
                                node.attrs.get("src", ""))):
                        link = _Node("a", {"href": node.attrs["src"]})
                        link.children = ["观看原视频"]
                        node.tag, node.attrs, node.children, node.skip = "p", {}, [link], False
    if page.hostname == "openrouter.ai" and re.fullmatch(r"/blog/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+/?", page.path):
        # The article shell repeats the metadata title, publisher, dates and
        # mobile contents menu. Retain actual hero and authored prose siblings.
        articles = []
        for node in _iter_nodes(root):
            if node.tag != "article" or node.skip:
                continue
            children = [c for c in node.children if isinstance(c, _Node) and not c.skip]
            prose = [c for c in children if c.tag == "div" and "prose-blog" in (c.attrs.get("class") or "").split()]
            heads = [c for c in children if c.tag == "h1" and " ".join(_text_of(c).split()) == " ".join(title.split())]
            if len(prose) == len(heads) == 1:
                articles.append((node, children, heads[0]))
        if len(articles) == 1:
            main, children, heading = articles[0]
            heading.skip = True
            for c in children:
                if c.tag == "div" and c.attrs.get("id") == "mobile-toc":
                    c.skip = True
                if (c.tag == "p" and {"text-faint", "text-body", "text-center"} <= set((c.attrs.get("class") or "").split())
                        and re.fullmatch(r"OpenRouter\s*·\s*\d+/\d+/\d+(?:\s*·\s*Updated\s+\d+/\d+/\d+)?", _text_of(c).strip())
                        and any(t.tag == "time" and t.attrs.get("datetime") for t in _iter_nodes(c))):
                    published = next(t.attrs["datetime"] for t in _iter_nodes(c)
                                     if t.tag == "time" and t.attrs.get("datetime"))
                    if not date and (day := _publication_day(published)):
                        date, date_aliases = day, (day,)
                    c.skip = True
            # The publisher's muted, authored video demos must not vanish
            # from the offline article. Render only the exact first-party
            # poster and a link; never embed or request the video. If the hero
            # repeats the same clip later in the body, keep the body occurrence.
            def demo_media(video):
                if video.tag != "video" or video.skip or "muted" not in video.attrs:
                    return None
                label = " ".join((video.attrs.get("aria-label") or "").split())
                src, poster = (urlsplit(urljoin(base_url, video.attrs.get(k) or ""))
                               for k in ("src", "poster"))
                if (not label or any(u.scheme != "https" or u.netloc != "openrouter.ai"
                                     or u.query or u.fragment for u in (src, poster))
                        or not re.fullmatch(r"/blog/videos/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.mp4", src.path)
                        or not re.fullmatch(r"/blog/images/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.(?:png|jpe?g|webp)", poster.path)):
                    return None
                return src.geturl(), poster.geturl(), label

            body_videos, hero_videos = [], []
            for section in children:
                if section.skip:
                    continue
                target = body_videos if "prose-blog" in (section.attrs.get("class") or "").split() else hero_videos
                for video in _iter_nodes(section):
                    if media := demo_media(video):
                        target.append((video, media))
            body_urls = {media[0] for _, media in body_videos}
            for video, (src, poster, label) in hero_videos + body_videos:
                if src in body_urls and any(v is video for v, _ in hero_videos):
                    video.skip = True
                    continue
                image = _Node("img", {"src": poster, "alt": label})
                link = _Node("a", {"href": src})
                link.children = ["Watch the original demo"]
                video.tag, video.attrs, video.children = "p", {}, [image, _Node("br"), link]
            # Decorative responsive hero images are alternatives, not two
            # illustrations. Author-selected light and dark comparison figures
            # inside prose-blog stay intact.
            for c in children:
                if c.skip or c.tag != "div" or "prose-blog" in (c.attrs.get("class") or "").split():
                    continue
                for wrapper in _iter_nodes(c):
                    if wrapper.tag != "div" or not {"inline-block", "overflow-hidden", "rounded-md"} <= set((wrapper.attrs.get("class") or "").split()):
                        continue
                    imgs = [v for v in wrapper.children if isinstance(v, _Node) and v.tag == "img" and not v.skip]
                    if len(imgs) != 2:
                        continue
                    light = [v for v in imgs if "dark:hidden" in (v.attrs.get("class") or "").split()]
                    dark = [v for v in imgs if {"hidden", "dark:block"} <= set((v.attrs.get("class") or "").split())]
                    if len(light) != 1 or len(dark) != 1 or light[0] is dark[0]:
                        continue
                    a, b = light[0], dark[0]
                    ua, ub = (urlsplit(urljoin(base_url, v.attrs.get("src") or "")) for v in (a, b))
                    if (ua.hostname == ub.hostname == "openrouter.ai" and not (ua.query or ub.query or ua.fragment or ub.fragment)
                            and re.fullmatch(r"/blog/images/[A-Za-z0-9_-]+\.(?:png|jpe?g|webp)", ua.path)
                            and (ub.path == ua.path or ub.path == re.sub(r"(?:-light)?(?=\.[^.]+$)", "-dark", ua.path, count=1))
                            and all(a.attrs.get(k) and a.attrs.get(k) == b.attrs.get(k) for k in ("alt", "width", "height"))):
                        b.skip = True
                        # Some templates repeat an identical image in both responsive
                        # hero slots and as an authored, captioned body figure. Keep
                        # that body illustration, not a third title illustration.
                        if ua.path == ub.path and any(
                            image.tag == "img" and not image.skip
                            and urljoin(base_url, image.attrs.get("src") or "") == urljoin(base_url, a.attrs["src"])
                            and image.attrs.get("alt") and image.attrs["alt"] != a.attrs["alt"]
                            for body in children if body.tag == "div" and "prose-blog" in (body.attrs.get("class") or "").split()
                            for image in _iter_nodes(body)
                        ):
                            a.skip = True
    if page.hostname == "api-docs.deepseek.com" and re.fullmatch(r"/(?:zh-cn/)?(?:news/news[0-9]+|updates)/?", page.path):
        # Docusaurus's surrounding article/main also contains the Markdown
        # menu and a navigation-only TOC. Read the genuine document container.
        content = [n for n in _iter_nodes(root) if n.tag == "div" and not n.skip
                   and {"theme-doc-markdown", "markdown"} <= set((n.attrs.get("class") or "").split())]
        if len(content) == 1 and _subtree_text_len(content[0]) > 0:
            main = content[0]
            for h in _iter_nodes(main):
                if h.tag not in _HEADINGS or not h.attrs.get("id"):
                    continue
                for a in h.children:
                    if (isinstance(a, _Node) and a.tag == "a"
                            and "hash-link" in (a.attrs.get("class") or "").split()
                            and _text_of(a).strip() == "\u200b"
                            and unquote(urlsplit(a.attrs.get("href", "")).fragment) == h.attrs["id"]):
                        a.skip = True
    blocks: list = []
    block_render = table_inline = None
    if page.hostname == "qwen.ai" and page.path.rstrip("/") == "/blog":
        block_render = lambda n: _qwen_chroma_code(n) if n.tag == "pre" else _qwen_blog_widget(n)
        table_inline = _qwen_table_audio
    elif page.hostname == "openai.com" and _strip_path_locale("openai.com", page.path).startswith("/academy/"):
        block_render = _openai_resource_card
    elif page.hostname in {"grok.com", "x.ai", "spacexsi.com", "www.grok.com", "www.x.ai", "www.spacexsi.com"} and page.path.startswith("/news/"):
        _grok_news_video_cards(main, html, base_url)
        _grok_redundant_mockups(main)
        block_render = lambda n: _grok_news_widget(n, html)
        table_inline = _grok_benchmark_shot
    elif page.hostname in {"mistral.ai", "www.mistral.ai"} and re.match(r"/(?:[a-z]{2}/)?news/", page.path):
        block_render = lambda n: _mistral_chart_figure(n) or _mistral_speech_demo(n) or _mistral_video_reference(n) or _mistral_code_widget(n)
    elif page.hostname in {"www.modular.com", "modular.com"} and page.path.startswith("/blog/"):
        block_render = lambda n: _modular_code_widget(n) or _modular_video_reference(n)
    if mimo_content is not None:
        block_render = _mimo_news_block
    if inference_content is not None:
        block_render = _inference_code_widget
    if page.hostname == "jina.ai" and page.path.startswith("/news/"):
        block_render = _jina_news_card
    footnotes = []
    if page.hostname == "poolside.ai" and page.path.startswith("/blog/"):
        block_render = lambda n: _poolside_eval_chart(n) or _poolside_visual_points(n)
        _collapse_theme_image_pairs(main)
        _restore_article_media_links(main, base_url, {"cdn.sanity.io"}, source_labels=True)
        footnotes = _poolside_footnotes(main, html, base_url)
    if page.hostname in {"cerebras.ai", "www.cerebras.ai"} and page.path.startswith("/blog/"):
        _cerebras_restore_pending_blocks(main, html)
        _cerebras_series_links(main)
        block_render = lambda n: _cerebras_interactive_figure(n, base_url)
    _blocks(main, blocks, block_render=block_render, table_inline=table_inline)
    if modular_hero_image is not None:
        if picture := _image_md(modular_hero_image).strip():
            blocks.insert(0, picture)
    if (page.hostname in {"www.modular.com", "modular.com"} and page.path.startswith("/blog/")
            and byline and byline not in blocks[:3]):
        blocks.insert(0, byline)
    if mistral_report is not None:
        report_blocks = []
        _blocks(mistral_report, report_blocks)
        if report_blocks:
            blocks.extend(report_blocks)
    if mistral_notice is not None:
        notice_blocks = []
        _blocks(mistral_notice, notice_blocks)
        if notice_blocks:
            notice = "\n\n".join(notice_blocks)
            blocks.insert(0, "> **Publisher notice (current page):**\n>\n" +
                          "\n".join("> " + line if line.strip() else ">" for line in notice.splitlines()))
    if page.hostname in {"grok.com", "x.ai", "spacexsi.com", "www.grok.com", "www.x.ai", "www.spacexsi.com"} and page.path.startswith("/news/"):
        deck = _grok_news_deck(root)
        if deck and all(" ".join(b.split()) != " ".join(deck.split()) for b in blocks[:3]):
            blocks.insert(0, deck)
    if page.hostname == "deepinfra.com" and page.path.startswith("/blog/"):
        blocks = _deepinfra_code_glyphs(blocks)
    if (page.hostname == "cohere.com" and page.path.startswith("/blog/") and date
            and len(blocks) >= 4 and _publication_day(blocks[0], display=True) == date
            and re.fullmatch(r"\d+ minute(?:s)? read", blocks[1])
            and blocks[2].startswith("# ")
            and " ".join(blocks[2][2:].split()) == " ".join(title.split())):
        # Date and headline are already in the archive header.
        blocks = blocks[3:]
    # Cerebras puts date and H1 into the article body before the author.
    # Both are already displayed from archive metadata. Remove only the
    # exact leading pair; preserve author links and authored headings.
    if (page.hostname in {"cerebras.ai", "www.cerebras.ai"} and page.path.startswith("/blog/")
            and len(blocks) >= 3 and date and _publication_day(blocks[0], display=True) == date
            and blocks[1].startswith("# ") and " ".join(blocks[1][2:].split()) == " ".join(title.split())):
        blocks = blocks[2:]
    if page.hostname in {"cerebras.ai", "www.cerebras.ai"} and page.path.startswith("/blog/"):
        # An article can open with an authored summary before the byline.
        for i, block in enumerate(blocks[:3]):
            if re.fullmatch(r"(?:\[[^\]\r\n]+\]\(https://(?:www\.)?cerebras\.ai/author/[^)\r\n]+\)){2,}", block):
                blocks[i] = block.replace(")[", ") · [")
        # Reject the exact adjacent copy of a long, multi-section passage
        # seen in the CMS. Compare heading presentation only, not prose.
        keys = [re.sub(r"^(#{2,6}) \*\*(.*?)\*\*$", r"\1 \2", b) for b in blocks]
        for start, key in enumerate(keys):
            if not key.startswith("##"):
                continue
            for end in range(start + 6, len(keys)):
                if keys[end] != key:
                    continue
                size = end - start
                group = keys[start:end]
                if (sum(b.startswith("##") for b in group) >= 3 and
                        sum(len(b) for b in group) >= 600 and
                        group == keys[end:end + size]):
                    del blocks[end:end + size]
                    break
            else:
                continue
            break
    if page.hostname in {"cerebras.ai", "www.cerebras.ai"} and page.path.startswith("/blog/") and "image.mux.com" in html:
        # Cerebras lazy video players expose a poster in HTML and the
        # public playback IDs in their Next.js data. Preserve the poster
        # and link the exact player only when that ID is explicitly public.
        flight = _next_flight_text(html)
        public_ids = set()
        decoder = json.JSONDecoder()
        for match in re.finditer(r'"playback_ids"\s*:\s*(?=\[)', flight):
            try:
                entries, _ = decoder.raw_decode(flight, match.end())
            except ValueError:
                continue
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if (isinstance(entry, dict) and entry.get("policy") == "public"
                        and re.fullmatch(r"[A-Za-z0-9]+", str(entry.get("id", "")))):
                    public_ids.add(entry["id"])
        for i, block in enumerate(blocks):
            m = re.fullmatch(r'!\[[^\]\n]*\]\(https://image\.mux\.com/([A-Za-z0-9]+)/thumbnail\.jpg(?:\?[^)\n]*)?\)', block)
            if m and m[1] in public_ids:
                blocks[i] += "\n\n[Watch video](https://player.mux.com/" + m[1] + ")"
    if footnotes:
        blocks.extend(["## References", *footnotes])
    markdown = "\n\n".join(blocks).strip()
    if page.hostname == "huggingface.co" and page.path.startswith("/blog/"):
        # Keep the code example but do not republish token-shaped literal credentials.
        markdown = re.sub(r"(\bhf_token\s*=\s*[\"'])(hf_[A-Za-z0-9]{20,})(?=[\"'])",
                          r"\1<YOUR_HF_TOKEN>", markdown)
    if page.hostname in {"www.kimi.com", "kimi.com", "www.kimi.ai"} and re.fullmatch(r"/(?:en/)?blog/kimi-vendor-verifier/?", page.path):
        markdown = _kimi_kvv_tabs(markdown, _next_flight_text(html))
    if page.hostname in {"www.kimi.com", "kimi.com", "www.kimi.ai"} and re.match(r"/(?:en/)?blog/", page.path):
        flight = _next_flight_text(html)
        markdown = _kimi_dedup_identical_images(_kimi_testimonial_attributions(markdown, flight))
        if benchmark_sections := _kimi_benchmark_sections(flight) + _kimi_chart_sections(flight):
            markdown += "\n\n## Benchmark data\n\n" + "\n\n".join(benchmark_sections)
        if media := _kimi_media_markdown(_kimi_article_media_groups(flight), markdown):
            markdown += "\n\n" + media
        if demos := _kimi_iframe_tabs_markdown(flight, markdown):
            markdown += "\n\n" + demos
    if (not date and page.hostname == "mimo.mi.com"
            and page.path.startswith(("/docs/zh-CN/news/latest/", "/docs/zh-CN/news/previous-news/"))):
        # Chinese press-release template: title, optional bold subtitle,
        # then an explicit leading announcement dateline. A later event date
        # or a date in a heading is not a publication date.
        prose = next((b.strip() for b in blocks if b.strip()
                      and not b.strip().startswith("#")
                      and not re.fullmatch(r"\*\*[^\n]+\*\*", b.strip())), "")
        if m := re.match(r"^\*\*(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日[，,]\*\*[^\n]{0,150}宣布", prose):
            y, month, day = (int(x) for x in m.groups())
            date = _publication_day(f"{y:04d}-{month:02d}-{day:02d}")
    if not date and mimo_content is not None and len(blocks) >= 2:
        # Signed platform announcements end with their issuance date, unlike
        # earlier billing/start/end dates, which only describe events.
        signature, issued = (b.strip().strip("*").strip() for b in blocks[-2:])
        if signature == "—— Xiaomi MiMo API 开放平台团队":
            if m := re.fullmatch(r"(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", issued):
                y, month, day = (int(x) for x in m.groups())
                date = _publication_day(f"{y:04d}-{month:02d}-{day:02d}")
    if page.hostname == "cohere.com" and page.path.startswith("/blog/"):
        from ops.cohere_archive_cards import compact_footer
        if footer := compact_footer(markdown, lang="en"):
            markdown = footer.body

    # 硬失败判定（抓不到不猜）：反爬 > 付费墙 > SPA 壳 > 正文过短
    # 正常安全文章的示例日志也会写 Access Denied，脚本里也可能有同名字符串。
    # 用页面标题或短正文识别验证页，不能在整份 HTML 中搜到词就拒收全文。
    if _cookie_preference_shell(markdown):
        return _fail("blocked")
    if (_BLOCKED_RE.search(title)
            or (len(markdown) < _STUB_BODY_CHARS and _BLOCKED_RE.search(markdown))):
        return _fail("blocked")
    # 付费墙指纹要「措辞 + 短正文」一起看：光有措辞会吃掉正文里正常提到订阅/登录的句子。
    # 闸门保持 `_STUB_BODY_CHARS`（400），不为单页调高 —— 理由见该常量注释。
    if _PAYWALL_RE.search(html) and len(markdown) < _STUB_BODY_CHARS:
        return _fail("paywall")
    # A verified MDX news article can be an authored poster rather than prose.
    # Its image is the whole announcement; don't classify a valid image as SPA.
    mimo_poster = (mimo_content is not None and title and
                   any(n.tag == "img" and urlsplit(n.attrs.get("src", "")).hostname ==
                       "aistudio-cdn.xiaomimimo.com" for n in _iter_nodes(mimo_content))
                   and "![" in markdown)
    # Some publisher announcements deliberately contain just a factual
    # sentence and a link to the full official update.
    short_spacex_update=(spacexsi_article and bool(title and date)
        and bool(re.search(r"https://spacex\.com/updates#"+re.escape(page.path.rstrip("/").rsplit("/",1)[-1])+r"\)",markdown))
        and len(markdown)>75)
    if len(markdown) < _MIN_BODY_CHARS and not mimo_poster and not short_spacex_update:
        if _SPA_SHELL_RE.search(html):
            return _fail("scaffold")
        return _fail("empty")
    if page.hostname == "deepinfra.com" and page.path.startswith("/blog/"):
        # Once the recommendation grid is removed, the scorer may correctly
        # choose the editorial body rather than its surrounding header.
        # Restore only the visible cover that matches both page title and OG image.
        og = {urljoin(base_url, n.attrs.get("content", "")) for n in _iter_nodes(root)
              if n.tag == "meta" and n.attrs.get("property") == "og:image" and n.attrs.get("content")}
        heroes = [n for n in _iter_nodes(root) if n.tag == "img" and not n.skip
                  and n.attrs.get("alt", "").strip() == title.strip()
                  and n.attrs.get("src") in og]
        if len(heroes) == 1 and heroes[0].attrs["src"] not in markdown:
            article_cover = _image_md(heroes[0])
    if article_cover and markdown and article_cover not in markdown:
        markdown = article_cover + "\n\n" + markdown
    return {"title": title, "byline": byline, "date": date,
            "date_aliases": date_aliases or ((date,) if date else ()),
            "markdown": markdown, "reason": ""}


def status_for_reason(reason: str) -> str:
    if reason == "":
        return "ok"
    if reason == "paywall":
        return "paywall"
    return "fetch_failed"


_LINK_TAG_RE = re.compile(r"(?is)<link\b[^>]*>")
_ATTR_RE = re.compile(r"""([\w:.-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""")
# 「这页还有全文在别处」的 CTA。**只用来触发去找备用源，绝不据此给页面定罪。**
# 2026-10-15 把 `read the full article` 加进 `_PAYWALL_RE` 是个误判：那句话出现的
# ai21 落地页全文就摆在自家 REST 端点上。措辞现在只决定「要不要多读一次」，不决定
# 「算不算付费墙」——找得到全文就写全文，找不到仍走 400 闸门的旧判据，页面的分类
# 不会因为这句话变差。
_GATED_CTA_RE = re.compile(
    r"(read the full (?:article|story)|subscribe to (?:read|continue)|members[\s-]?only"
    r"|sign in to read|log in to read)", re.I)


def alternate_json_urls(html: str, base_url: str) -> list:
    """页面自报的 `rel="alternate" type="application/json"` 里属于 WordPress REST 的那些。

    前台完全可以只放残段、把全文留在自家 API 上。实测 2026-10-15 那个 ai21 落地页
    （`gated-content__form-wrap` + HubSpot 留资表单，原始 HTML 里 form 数为 0）正文
    只有 473 字符引导文案加一句 "Read the full article"，同一篇文章在
    `https://www.ai21.com/wp-json/wp/v2/posts/30488` 无鉴权就返回完整正文
    （7170 字符 HTML / 4455 字符纯文本，标题与前台一致，后半段前台根本没有）。它**不是
    付费墙**：前台要的是留资不是钱，服务器自己就把全文端出来了。所以「残段」的正确
    反应是换个源再读一次，而不是贴一个每天重抓都翻不回来的标签。
    """
    out: list = []
    for m in _LINK_TAG_RE.finditer(html or ""):
        attrs: dict = {}
        for a in _ATTR_RE.finditer(m.group(0)):
            attrs[a.group(1).lower()] = a.group(2) or a.group(3) or a.group(4) or ""
        if "alternate" not in (attrs.get("rel") or "").lower():
            continue
        if (attrs.get("type") or "").lower() != "application/json":
            continue
        href = urljoin(base_url, (attrs.get("href") or "").strip())
        if "/wp-json/" in href and href not in out:
            out.append(href)
    return out


def _wprest_markdown(api_json: str, base_url: str) -> str:
    """把 WordPress REST 的 `content.rendered`（正文 HTML）过同一套抽取，返回 markdown。

    走的是同一个 `extract_article_markdown`，所以 `_DROP_TAGS`、公式收行、站件判据
    一视同仁：备用源不是「另一套清洗」，只是另一份输入。抽不出来就返回空串，调用方
    保留原判据的结果。

    相对地址按**文章永久链接**（REST 的 `link` 字段）解析，不是按 API 端点：正文里
    出现 `href="2026/06/foo"` 这类相对路径时，拿 `/wp-json/wp/v2/posts/30488` 当基准
    会拼出 `…/wp-json/wp/v2/posts/2026/06/foo`。实测那篇文章 11 个链接全是绝对地址，
    这是防患而不是修已观测到的错。`link` 缺失时退回调用方给的基准。
    """
    try:
        data = json.loads(api_json)
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""
    content = data.get("content")
    rendered = content.get("rendered") if isinstance(content, dict) else content
    if not isinstance(rendered, str) or not rendered.strip():
        return ""
    link = data.get("link")
    base = link if isinstance(link, str) and link.strip() else base_url
    wrapped = ("<html><body><article class=\"entry-content\">"
               + rendered + "</article></body></html>")
    ex = extract_article_markdown(wrapped, base)
    return "" if ex["reason"] else ex["markdown"]


# ---------------------------------------------------------------------------
# 源语言判定：中文原生页不该塞进 `.en.md` 等翻译（对齐 --backfill-orig 的中文原生跳过）
# ---------------------------------------------------------------------------

_CJK = re.compile(r"[\u4e00-\u9fff]")
_LATIN = re.compile(r"[A-Za-z]")
ZH_SOURCE_RATIO = 0.4   # 正文里 CJK 占比阈值（代码块/URL 已剔，模型名等拉丁词不致误判）


def _body_text_for_lang(md: str) -> str:
    """剔掉代码块与 URL，只留自然语言文本，再量 CJK/拉丁占比。"""
    lines = md.split("\n")
    fenced, _ = _fence_mask(lines)
    # A long model-ID column (e.g. a retirement notice) is data, not English
    # prose. Ignore only code-formatted ASCII identifiers in table rows;
    # ordinary prose, prompts, and untranslated table-cell sentences stay.
    identifier = re.compile(r"(?<!`)`(?=[A-Za-z0-9_./:-]*[0-9_./:-])[A-Za-z0-9_][A-Za-z0-9_./:-]*`(?!`)")
    prose = "\n".join(identifier.sub(" ", line) if line.lstrip().startswith("|") else line
                      for i, line in enumerate(lines) if i not in fenced)
    # Base64 image payloads are encoded bytes, not natural-language text.
    # Keep the alt text so genuine untranslated labels remain visible to QC.
    prose = re.sub(r"(!\[[^\]\n]*\])\(data:image/[A-Za-z0-9.+-]+;base64,[A-Za-z0-9+/=]+\)", r"\1", prose)
    return re.sub(r"https?://\S+", " ", prose)


def _looks_japanese(md: str) -> bool:
    prose=_body_text_for_lang(md or "")
    kana=len(re.findall(r"[\u3041-\u30ff]",prose))
    han=len(_CJK.findall(prose))
    # Avoid treating short Japanese names in a Chinese article as Japanese.
    return kana>=20 and kana/max(1,han+kana)>=0.20


def _cookie_preference_shell(md: str) -> bool:
    # Require the specific preference-centre heading and multiple actual
    # cookie-category controls. A real article discussing cookies is not a shell.
    text=(md or "").strip()
    if not re.match(r"^#{0,6}\s*(?:隐私偏好中心|Privacy Preference Center)(?:\s|$)",text,re.I):
        return False
    groups=(r"绝对必要|strictly necessary",r"定向 Cookie|targeting cookies",r"功能 Cookie|functional cookies",r"性能 Cookie|performance cookies")
    return sum(bool(re.search(group,text,re.I)) for group in groups)>=3 and not re.search(r"^# (?!隐私偏好中心|Privacy Preference Center).+",text,re.M|re.I)


def detect_source_lang(md: str) -> str:
    """返回 'zh' 或 'en'：CJK/(CJK+拉丁) ≥ ZH_SOURCE_RATIO 判中文原生。"""
    if _looks_japanese(md):
        return "en"  # non-Chinese source follows the translation queue
    t = _body_text_for_lang(md or "")
    cjk = len(_CJK.findall(t))
    latin = len(_LATIN.findall(t))
    if cjk + latin == 0:
        return "en"
    return "zh" if cjk / (cjk + latin) >= ZH_SOURCE_RATIO else "en"


# ---------------------------------------------------------------------------
# 链接目录页判定：poolside 那种「整页都是 - [标题+描述](url)」的 blog index
# 是厂商列表页不是文章；不应进语料，也不应占待译队列（用户 2026-10-05 定）。
# ---------------------------------------------------------------------------

_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_INDEX_LINK_RATIO = 0.7   # 链接文字的字符量 / 正文非空白字符量 ≥ 此值 = 目录页
_INDEX_MIN_BODY = 200


def detect_index_page(md: str) -> bool:
    """正文的「散文」几乎全在链接显示文字里、括号外没什么独立文字 → 判为目录页。

    度量：link 显示文字字符 / (link 显示文字 + 链接外剩余文字)。URL 不计入分母
    （整段 `[text](url)` 被剥掉，只剩 text 计为链接内）。阈值 0.7 取自 poolside
    首页（全是 `- [长描述](url)`，链接外≈空）与正常文章（散文在链接外）的实测余量。
    """
    body = (md or "").strip()
    if len(body) < _INDEX_MIN_BODY:
        return False
    link_chars = sum(len(re.sub(r"[\s\W]+", "", t, flags=re.UNICODE))
                     for t in _LINK_RE.findall(body))
    outside = _LINK_RE.sub("", body)
    outside_chars = len(re.sub(r"[\s\W]+", "", outside, flags=re.UNICODE))
    denom = link_chars + outside_chars
    if denom == 0:
        return False
    return link_chars / denom >= _INDEX_LINK_RATIO

# ---------------------------------------------------------------------------
# 单页变更日志：按 fragment 把「整页正文」切成「这一条的正文」
# ---------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
#: 标题里带**指向锚点的链接**的，视为「一条条目的开头」。
#: 注意目标可能是相对锚点（`[↩](#2026-年7-31-日)`），也可能是带锚点的**完整 URL**
#: （`[](https://x.cn/docs#2026-年-7-月-31-日)`，MiniMax 发布说明实测就是这种，
#: 因为它的回链用的是页面自身的绝对地址）—— 只认 `](#` 会漏掉后一种。
_BACKLINK_RE = re.compile(r"\]\([^)]*#")


#: 变更日志里「一条条目的开头」长这样：`## 2026 年 7 月 31 日`（MiniMax 发布说明）
#: 或 `## 2026年9月`（Kimi 发布记录），通常还带一个指回自身的回链。
#: **判据是日期型标题，不是「同级标题」** —— MiniMax 每条下面紧跟的 `## MiniMax H3`
#: 与日期标题同级，按同级切会把条目正文整段丢掉（实测切出 92 字符、只剩日期行）。
_DATE_HEADING_RE = re.compile(r"20\d{2}\s*[-/.年]\s*\d{1,2}(?:\s*[-/.月]\s*\d{1,2})?")


def _is_entry_heading(line: str) -> bool:
    """该标题是不是「下一条条目的开头」—— 日期型，或带回链。"""
    m = _HEADING_RE.match(line)
    if not m:
        return False
    text = m.group(2)
    return bool(_DATE_HEADING_RE.search(text) or _BACKLINK_RE.search(text))


def _anchor_key(s: str) -> str:
    """锚点的日期形态键：只留数字与 CJK 汉字。

    同一个锚点在 URL 与标题里是**两种写法**：MiniMax 发布说明的条目 URL 形如
    `#2026-年7-月31-日`（slug 规则多插了几个短横），而页面标题里的回链是
    `#2026-年7-31-日`。原样比对永远匹配不上，切片会静默退回整页 —— 实测就是
    「21 条条目共用一份整页正文」。归一到「数字 + 汉字」后两者收敛成同一个键。

    只对**日期型**锚点成立。英文 slug 过这里会退化成纯数字
    （`#python-sdk-v1.2.0-and-typescript-sdk-v1.1.2` → `120112`），互不相干的条目
    会撞成同一个键 —— 实测 groq 有 4 条因此共用同一段错切片。所以它只作兜底档。
    """
    return "".join(ch for ch in unquote(s or "")
                   if ch.isdigit() or "\u4e00" <= ch <= "\u9fff")


#: 锚点归一：空白与下划线变短横，其余非「字母数字 / 汉字」字符一律丢掉。
#: 厂商页面的条目锚点就是这么从标题生成的，比对两侧都先过这一步。
_SLUG_DROP_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff-]")
_SLUG_DASH_RE = re.compile(r"-{2,}")


def _slug(s: str) -> str:
    """标题 → 锚点 slug：`GLM-5.2 now available on Workers AI` → `glm-52-now-available-on-workers-ai`。"""
    t = unquote(s or "").strip().lower()
    t = re.sub(r"[\s_]+", "-", t)
    t = _SLUG_DROP_RE.sub("", t)
    return _SLUG_DASH_RE.sub("-", t).strip("-")


#: 行内链接指向的锚点：相对形式 `](#frag)`，也含绝对地址 `](https://site/page#frag)`
#: （groq 的条目标题用前者，MiniMax / siliconflow 的自链接用后者）。
_ANCHOR_LINK_RE = re.compile(r"\]\((?:[^)#\s]*)#([^)\s]+)\)")
_LINK_TEXT_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
#: 代码栅栏的**标记行**（不含内容）。别名与下方剥译文包裹的 `_FENCE_RE` 区分开：
#: 两处同名会在 import 时静默互相覆盖，实测让「栅栏内不参与定位」从未生效。
_FENCE_MARK_RE = re.compile(r"^\s*(```|~~~)")


def _line_anchor_keys(line: str) -> tuple[set, set]:
    """这一行可匹配的锚点形态：(行内链接的 slug 集合, 行文本的 slug 集合)。"""
    frags = {_slug(f) for f in _ANCHOR_LINK_RE.findall(line)} - {""}
    text = _LINK_TEXT_RE.sub(r"\1", line)
    text = re.sub(r"^#{1,6}\s*", "", text).strip()
    return frags, ({_slug(text)} - {""})


def _visible_lines(lines: list[str]) -> list[bool]:
    """每行是否可见标记（代码栅栏内部不算）。

    groq 页面正文里有 ``` 代码块，块内的 `curl` 之类短行会被「独立短行」误认成
    条目标题，把收尾边界提前。
    """
    flags: list[bool] = []
    in_fence = False
    for line in lines:
        if _FENCE_MARK_RE.match(line):
            in_fence = not in_fence
            flags.append(False)
            continue
        flags.append(not in_fence)
    return flags


def _heading_level(line: str) -> int:
    m = _HEADING_RE.match(line)
    return len(m.group(1)) if m else 0


def _is_entry_start(lines: list[str], i: int, visible: list[bool] | None = None) -> bool:
    """这一行是不是一条条目的开头。两种形状都算：

    1. 标题行且是条目开头（判据见 `_is_entry_heading`）；
    2. **独立成行的短标题，且紧跟 bullet 清单** —— Cloudflare Workers AI changelog
       的条目没有自己的标题：`## 2026-06-16` 下面直接是
       `GLM-5.2 now available on Workers AI`，再跟该条改动清单。只认标题行时这类
       页面定位不到起点，21818 字符的整页被 14 条条目共用（实测）。

    第 2 条的三个附加约束都是被实测逼出来的，缺一个就会把**正文**认成条目标题，
    于是切片在第一条句子处提前收尾（实测 groq `Python SDK v0.30.0` 那条只剩 95
    字符的标题行，正文整段丢了）：
      * `visible`（代码栅栏外）—— 块内的 `curl` 之类短行不是标题；
      * 下一非空行必须是真正的 bullet（`- ` / `* ` 后带空格）——
        `**Key Changes:**` 这类粗体行不算；
      * 本行不能以句末标点收尾 —— 那是句子，不是标题。

    标题行（第 1 条）**不受 `visible` 约束**：栅栏的奇偶配对在真实页面上并不可靠
    （groq changelog 实测有位错的示例块），拿它屏蔽标题会让 20 条条目全部定位不到
    起点、集体退回整页。
    """
    line = lines[i]
    if _HEADING_RE.match(line):
        return _is_entry_heading(line)
    if visible is not None and not visible[i]:
        return False
    if not line.strip() or len(line) > 120:
        return False
    if line.lstrip()[:1] in "-*>|`#":
        return False
    if line.rstrip()[-1:] in (".", "。", "!", "！", "?", "？", ":", "：", ";", "；"):
        return False
    if i > 0 and lines[i - 1].strip():
        return False          # 紧贴上一行 → 是上一段的续行，不是新条目
    j = i + 1
    while j < len(lines) and not lines[j].strip():
        j += 1
    if j >= len(lines):
        return False
    return bool(re.match(r"^\s*[-*]\s+\S", lines[j]))


def _find_entry_start(lines: list[str], frag: str) -> int:
    """按「行内链接锚点精确 → 行文本精确 → 日期键相等」三档定位条目起点；无则 -1。

    分档而不混合打分：高优先档命中过的行不再参与低档，且低档要求**相等**而非
    包含 —— 否则 groq 那种 `v1.2.0 / v1.1.2` 的数字键会把不相干条目吸到一起
    （实测 4 条不同条目错共用 1283 字符）。同档多行命中取第一行：变更日志自上
    而下，页面顶部的目录链接会重复出现同一锚点，正文里那次才是条目本身。
    """
    tslug, tdate = _slug(frag), _anchor_key(frag)
    visible = _visible_lines(lines)
    for tier in ("link", "text", "date"):
        for i, line in enumerate(lines):
            if not line.strip():
                continue
            if tier == "date":
                if tdate and tdate == _anchor_key(_LINK_TEXT_RE.sub(r"\1", line)):
                    if _is_entry_start(lines, i, visible):
                        return i
                continue
            frags, texts = _line_anchor_keys(line)
            if tslug in (frags if tier == "link" else texts) and _is_entry_start(lines, i, visible):
                return i
    return -1


#: 「同页第 N 条」的**合成锚点**：抽取时页面给不出可用链接，锚点按
#: `t<ISO日期>-<序号>`（腾讯混元）或 `d-<ISO日期>-<序号>`（siliconflow）生成。
#:
#: 不解析 `04-09-2025-2` 这类**月日顺序有歧义**的写法：Gemini 版本说明实测是美式
#: MM-DD-YYYY（该行 date 列是 2025-04-09，页面里的标题是「2025 年 4 月 9 日」），
#: 按 DD-MM 读会指到另一天。猜错日期就是切错正文，所以宁可不认。
_SYN_ISO_ORD = re.compile(r"^(?:t|d-)?(\d{4})-(\d{1,2})-(\d{1,2})-(\d+)$")
_TABLE_ONLY = set("|-: ")


def _syn_date_ordinal(frag: str):
    """合成锚点拆成 (ISO 日期, 序号)；不是 ISO 合成锚点返回 None。"""
    s = unquote(frag or "").strip()
    m = _SYN_ISO_ORD.match(s)
    if not m:
        return None
    y, mo, d, n = m.groups()
    return "%04d-%02d-%02d" % (int(y), int(mo), int(d)), int(n)


def _date_variants(iso: str) -> set:
    """同一日期在页面里可能的写法（ISO / 去零 / 中文年月日 / 点分）。"""
    y, mo, d = (int(x) for x in iso.split("-"))
    return {iso, f"{y}-{mo}-{d}", f"{y}年{mo}月{d}日", f"{y}年{mo:02d}月{d:02d}日",
            f"{y}.{mo:02d}.{d:02d}", f"{y}.{mo}.{d}"}


def _norm_text(s: str) -> str:
    return re.sub(r"[\W_]+", "", s or "", flags=re.UNICODE).lower()


def _plain_line_text(line: str) -> str:
    """一行的「纯字面」：脱掉链接壳、去标题井号（比对用，不用于输出）。"""
    text = _LINK_TEXT_RE.sub(r"\1", line)
    return re.sub(r"^#{1,6}\s*", "", text).strip()


def _slice_by_sibling_titles(md: str, title: str, siblings) -> str:
    """起点和终点都只认「这一页自己的那些条目标题」，切出 `title` 那一条。

    整页变更日志里，条目行常常**不是标题语法**：智谱更新日志实测条目名就是一行普通
    文本，下面紧跟 emoji 与型号行，`_is_entry_start` 认不出开头，三种判据全落空，
    于是 21 条条目共用一份整页正文。这里不再猜「哪行像标题」，改用索引里同一页的
    其余条目标题当分界 —— 分界由页面自己认领（那行确实是另一条的标题）。

    命中 0 行或 >1 行、切完只剩标题本身，一律返回空串交给调用方维持现状。
    """
    t = _norm_text(title)
    if len(t) < 4:
        return ""
    lines = md.splitlines()
    starts = [i for i, l in enumerate(lines) if _norm_text(_plain_line_text(l)) == t]
    if len(starts) != 1:
        return ""
    i0 = starts[0]
    others = {_norm_text(s) for s in (siblings or ()) if s} - {t, ""}
    end = len(lines)
    for j in range(i0 + 1, len(lines)):
        key = _norm_text(_plain_line_text(lines[j]))
        if key and key in others:
            end = j
            break
    section = "\n".join(lines[i0:end]).strip()
    if _norm_text(section) == t or len(section) <= len(_plain_line_text(lines[i0])):
        return ""             # 只有标题一行 = 切不出「这一条」
    return section


def _slice_dated_table(md: str, frag: str, title: str):
    """条目是**表格里的一行**时的定位：日期筛出候选行，标题必须选中唯一一行。

    腾讯混元更新日志实测：`## 2025年12月` 小节下面是一张四列表（动态名称 / 动态描述 /
    发布时间 / 相关文档），一条更新就是其中一行 —— 页面上没有任何标题与锚点对得上，
    前三种判据（行内锚点、行文本 slug、汉字日期键）全部落空，80 行因此只有整页可读。

    标题当闸门而不是当线索：选不中、或同日期几行都含该标题（实测 4 行近义重复）时
    **一律不切**，宁缺不错。返回 None 表示交给调用方维持现状。
    """
    got = _syn_date_ordinal(frag)
    if not got:
        return None
    iso, _ordinal = got
    lines = md.splitlines()
    variants = _date_variants(iso)
    cand = [i for i, l in enumerate(lines)
            if l.strip().startswith("|") and not set(l.strip()) <= _TABLE_ONLY
            and any(v in l for v in variants)]
    if not cand:
        return None
    nt = _norm_text(title)
    sel = []
    if nt:
        for i in cand:
            for cell in [c.strip() for c in lines[i].strip().strip("|").split("|")][:2]:
                nc = _norm_text(cell)
                if nc and (nc in nt or nt in nc):
                    sel.append(i)
                    break
        if len(sel) != 1:
            return None            # 0 个或仍多选中：不给错正文
    elif len(cand) != 1:
        return None
    row = sel[0] if sel else cand[0]
    # 所属表格的表头（列名 + 分隔行）：从该行往上走到表格块的开头
    top = row
    while top - 1 >= 0 and lines[top - 1].strip().startswith("|"):
        top -= 1
    header = lines[top:top + 2] if row - top >= 2 else []
    # 所属小节标题：往上第一个标题行
    sec = ""
    for k in range(top - 1, -1, -1):
        if _HEADING_RE.match(lines[k]):
            sec = lines[k]
            break
    # Keep the delimiter and data row contiguous: a blank line ends a Markdown table.
    parts = [p for p in (sec, "\n".join(header + [lines[row]])) if p]
    out = "\n\n".join(parts).strip()
    return out if len(out) >= 80 else None


#: 英文月份名 → 月份号。分节标题除了 `2026 年 10 月 8 日` / `2026-10-08`，还有站点
#: 直接写英文的（Gemini 版本说明是 `October 8, 2026`，groq 那类缩写是 `Oct 8, 2026`
#: —— `_TAIL_DATE_RE` 早就认得缩写月份，标题这里也得认）。
_MONTH_EN = {m: i for i, m in enumerate(
    "january february march april may june july august september october "
    "november december".split(), 1)}
_MONTH_EN.update({m[:3]: i for m, i in list(_MONTH_EN.items())})

_BULLET_RE = re.compile(r"^(\s*)[-*+]\s+")
_BOLD_RUN_RE = re.compile(r"\*\*(.+?)\*\*")


def _bullet_label(line: str) -> str:
    """列表项的**条目名**：行内**第一个** `**粗体**`；一个粗体都没有才退回冒号前的文字。

    只认第一个粗体是关键。条目的说明里还会带一串子项粗体（Gemini 那条
    「Gemini Omni Flash 正式版 (GA)」的说明里就跟着「**视频扩展**」「**分辨率控制**」）。
    把整行拿去比标题时，「分辨率控制」会命中那条的正文，两个不同标题切出同一份内容 ——
    实测 2025-04-09 的 11 个条目因此共用一份，`fetch_bodies` 的 dup-sha 守卫会把后来者
    统统拒收。认「第一个粗体」既能救回条目名写在句中的写法（`更新了**文件搜索**，…`），
    又不会让子项冒名顶替整个条目。

    条目名不一定在行首（`发布了 **Antigravity Agent** 受管代理 …`），所以这里找的是
    行内第一个粗体，而不是行首粗体。
    """
    s = _BULLET_RE.sub("", line or "", count=1).strip()
    m = _BOLD_RUN_RE.search(s)
    return m.group(1) if m else re.split(r"[：:]", s, 1)[0]


def _heading_date_keys(text: str) -> set:
    """标题文字里可能写着的 ISO 日期；认不出返回空集。

    分节标题的日期写法各页不同（`2026 年 10 月 8 日` 带空格、`2026-10-08`、
    `October 8, 2026`），统一收敛成 ISO 供比对。年月日本身要做范围校验，避免把
    `model-2025-rc1` 这类版本号当日期。
    """
    s = (text or "").strip()
    out = set()
    m = re.search(r"(20[2-3]\d)\D{1,4}(\d{1,2})\D{1,4}(\d{1,2})", s)
    if m:
        mo, d = int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            out.add("%s-%02d-%02d" % (m.group(1), mo, d))
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(20[2-3]\d)", s)
    if m and m.group(1).lower() in _MONTH_EN:
        out.add("%s-%02d-%02d" % (m.group(3), _MONTH_EN[m.group(1).lower()], int(m.group(2))))
    return out


def _slice_dated_bullets(md: str, title: str, iso: str) -> str:
    """条目是**日期分节下的一个列表项**时的定位：日期圈分节、标题选中唯一一项。

    Gemini API 版本说明实测形状：`## 2026 年 10 月 8 日` 之下是一组
    `- **条目名**：说明…`。条目既不是标题行、行内也没有锚点（`#10-08-2026-3` 那个 id
    在 HTML 上，readability 抽完就没了）—— 前三种判据（行内锚点、行文本 slug、表格行）
    全部落空，于是整页 44,439 字符被 42 条共用，每条正文都只能留空。

    **不信锚点里的序号**。序号是索引侧数 `<li>` 合成的，厂商往某个日期分节里插一条，
    该分节后面所有条目的序号就整体位移。实测 Gemini 2026-10-08 分节昨天只有 1 条
    （Deep Research = `-1`），今天有 3 条（`-1` 已经变成「Gemini 3.7 Flash 弃用」）；
    按序号取会把**别的条目**的正文挂到这条标题上。这里只用两个稳定量定位：分节标题的
    日期（取自 ledger 的 `date`，不解析锚点）与条目标题（取自索引）。

    标题当闸门：全页命中 0 处或多于 1 处一律不切，返回空串交调用方维持现状
    （整页 → index_page 拒收）。猜错等于给读者一篇张冠李戴的正文，比留空更糟。
    """
    nt = _norm_text(title)
    if not iso or len(nt) < 4:
        return ""
    lines = md.splitlines()
    visible = _visible_lines(lines)
    hits = []
    for i, line in enumerate(lines):
        m = _HEADING_RE.match(line)
        if not m or iso not in _heading_date_keys(_LINK_TEXT_RE.sub(r"\1", line)):
            continue
        # 分节范围：到下一个**同级或更浅**的标题为止（更深的是本节内部结构）
        level = _heading_level(line) or 99
        end = len(lines)
        for j in range(i + 1, len(lines)):
            if (_heading_level(lines[j]) or 99) <= level:
                end = j
                break
        for j in range(i + 1, end):
            bm = _BULLET_RE.match(lines[j])
            if not bm or not visible[j]:
                continue      # 代码块里的 "- xxx" 是 YAML/JSON 示例行，不是条目
            # 条目名必须**以标题开头**：只做包含判断的话，短标题会命中长条目的名字
            # （「Gemini 3.8 Live 扩展思考」落在「Gemini 3.8 Live 和 Gemini 3.8 Live
            # 扩展思考正式版 (GA)」那条里），两条又切出同一份正文。
            # 索引侧标题可能被 `_cap_changelog_title` 截断，故允许标题是条目名的前缀。
            label = _norm_text(_bullet_label(lines[j]))
            if not label.startswith(nt):
                continue
            # 本项的范围：到下一个**同级或更浅**的列表项为止（更深的是它的子要点）
            indent = len(bm.group(1))
            stop = end
            for k in range(j + 1, end):
                bk = _BULLET_RE.match(lines[k])
                if bk and len(bk.group(1)) <= indent:
                    stop = k
                    break
            body = "\n".join(lines[j:stop]).strip()
            if len(body) >= 40:      # 只剩一行标题没有说明，交给调用方维持现状
                hits.append("\n\n".join(p for p in (line.strip(), body) if p))
    return hits[0] if len(hits) == 1 else ""


class _ChangelogLiParser(HTMLParser):
    """把变更日志页拆成「日期分节 → `<li>` 树」。

    一个 `<li>` = 一条：记下它所属分节的**标题文字**、条目名（**自己第一个** `<strong>`）、
    以及**自己那段文字**（不含嵌套 `<ul>` 里的子条目）。文字与行内标签一律只归最内层
    `<li>`，于是父条目的正文天然不含子条目的内容；`<ul>/<ol>/<li>` 的壳不落进正文。

    分节靠**标题文字**认日期，不靠 `id`。`id` 是 `10-08-2026` 这种**月日顺序有歧义**的
    写法，按两种顺序都认会圈错分节、并把**另一天**的条目当成本条返回（实测：ledger
    date=2026-10-08 会切到 `08-10-2026` 那节去）。标题文字是 `2026 年 8 月 10 日` 这类
    年月在前的写法，无歧义，而且 ledger 的 date 本来就是从它解析出来的
    （`crawler_llm_intel.extract_changelog_sections` 的结构 5），拿它比对才对得上。

    **为什么必须回到 HTML**：readability 会把嵌套列表压平成父条目里的一串行内粗体 ——
    Gemini 版本说明 2025-04-09 那 11 条子条目全挤在同一行，嵌套层级在 markdown 里已经
    没了，既认不出子条目、也分不清父子。实测 `分辨率控制`、`Gemini 3.8 Live 扩展思考`
    在 HTML 里都是**独立的** `<li>`，只看 markdown 会把它们误判成别的条目的子项而丢弃。
    """

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items: list = []
        self._sec = ""          # 当前分节的**标题文字**
        self._in_head = False
        self._stack: list = []
        self._skip = 0          # <script>/<style> 内部：内容一个字都不许进正文

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self._skip += 1
            return
        if self._skip:
            return
        if tag in ("h2", "h3", "h4"):
            self._in_head = True
            self._sec = ""
            return
        if tag == "li":
            # HTMLParser **不做隐式闭合**：`<li>a<li>b` 这种漏写 `</li>` 的写法会让
            # 后一条的 frame 压在先一条上，最后一个都不收，整页条目全丢。这里补一刀。
            if self._stack:
                self._close_li()
            self._stack.append({"sec": self._sec, "buf": [], "label": [],
                                "in_strong": False, "strong_n": 0, "hrefs": []})
            return
        if not self._stack:
            return
        f = self._stack[-1]
        # `<b>` 必须与 `strong` 同等对待：只认开始标签会让条目名取不到（该条永远匹配不
        # 上），而结束标签又认 `<b>` 还会留下一对没配平的 `**`。
        if tag in ("strong", "b"):
            f["in_strong"] = True
            f["strong_n"] += 1
            f["buf"].append("**")
        elif tag == "code":
            f["buf"].append("`")
        elif tag == "a":
            f["hrefs"].append(a.get("href") or "")
            f["buf"].append("[")
        elif tag in ("p", "div", "li", "ul", "ol", "tr"):
            f["buf"].append("\n")

    def _close_li(self) -> None:
        f = self._stack.pop()
        # 子条目的文字**不并进父条目**：父条目那条 frame 的 buf 不接收子 frame 的。
        self.items.append({
            "sec": f["sec"],
            "label": re.sub(r"\s+", " ", "".join(f["label"])).strip(),
            "md": re.sub(r"\n{3,}", "\n\n", "".join(f["buf"])).strip(),
        })

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
            return
        if self._skip:
            return
        if tag in ("h2", "h3", "h4"):
            self._in_head = False
            self._sec = re.sub(r"\s+", " ", self._sec).strip()
            return
        if tag == "li":
            if self._stack:
                self._close_li()
            return
        if tag in ("ul", "ol", "body", "html"):
            # 列表收尾时还开着的 `<li>`（漏写 `</li>` 的写法）要补刀，否则它永远不会
            # 落进 items —— 丢一条还算 luck，丢整页就很难察觉了。
            while self._stack:
                self._close_li()
            return
        if not self._stack:
            return
        f = self._stack[-1]
        if tag in ("strong", "b"):
            f["in_strong"] = False
            f["buf"].append("**")
        elif tag == "code":
            f["buf"].append("`")
        elif tag == "a":
            href = f["hrefs"].pop() if f["hrefs"] else ""
            f["buf"].append("](%s)" % href if href else "]")
        elif tag in ("p", "div"):
            f["buf"].append("\n")

    def handle_data(self, d):
        if self._skip:
            return
        if self._in_head:
            self._sec += d
            return
        if not self._stack:
            return
        f = self._stack[-1]
        f["buf"].append(d)
        if f["in_strong"] and f["strong_n"] == 1:
            f["label"].append(d)


def _slice_changelog_html(html: str, title: str, iso: str) -> str:
    """条目是**日期分节下的 `<li>`**、而 markdown 已经丢了嵌套层级时的定位（兜底）。

    markdown 路径（`_slice_anchor_section`）切不出来才走这里，判据与它一致：
    日期圈分节、条目名以标题开头、全页只命中一处。只认条目名**之外**还有实质说明的
    条目 —— 页面本身有些条目就只有一行加粗小标题（「更好地控制互动动态」实测 9 个字），
    那不是切片能补出来的，留空更诚实。返回空串交调用方维持现状。
    """
    nt = _norm_text(title)
    if not html or not iso or len(nt) < 4:
        return ""
    p = _ChangelogLiParser()
    try:
        p.feed(html)
        p.close()
    except Exception:
        return ""       # 解析不了就当没这条，绝不拿半截 HTML 当正文
    hits = []
    for it in p.items:
        if iso not in _heading_date_keys(it["sec"]):
            continue
        if not _norm_text(it["label"]).startswith(nt):
            continue
        # 剥条目名时**两边都要归一**：`label` 入库前已把空白折叠过，而 `md` 没有，
        # 直接 `str.replace` 遇到跨行的 `<strong>` 会静默失配，于是条目名自己被当成
        # 「说明」骗过下面这道下限 —— 页面上只有一行加粗小标题的条目会被当成有正文。
        own = re.sub(r"\s+", " ", it["md"])
        if it["label"]:
            own = own.replace(it["label"], "", 1)
        if len(_norm_text(own)) < 15:
            continue
        hits.append(it["md"])
    return hits[0] if len(hits) == 1 else ""


#: 条目之间的收尾噪声：分隔线，以及**下一条**头顶的裸日期标签
#: （groq changelog 实测 13 条切片结尾挂着 `---` + `Oct 29, 2025`，读者会以为
#: 这条自己就是那个日期）。日期标签只在它后面紧跟边界时才削，正文一律不动。
_TAIL_SEP_RE = re.compile(r"^\s*(?:---+|\*\*\*+|___+)\s*$")
_TAIL_DATE_RE = re.compile(r"^\s*(?:[A-Z][a-z]{2} \d{1,2}(?:, \d{4})?"
                           r"|\d{4}[-/.]\d{1,2}(?:[-/.]\d{1,2})?)\s*$")


def _trim_entry_tail(lines: list[str], end: int) -> int:
    """回退 `end`，剥掉切片尾部的分隔线与紧随其前的裸日期标签。"""
    i = end
    while i - 1 > 0 and (not lines[i - 1].strip() or _TAIL_SEP_RE.match(lines[i - 1])):
        i -= 1
    if i - 1 > 0 and _TAIL_DATE_RE.match(lines[i - 1]):
        j = i - 1
        while j - 1 > 0 and not lines[j - 1].strip():
            j -= 1
        # 日期标签上面就是本条正文（不是另一条标题）→ 它是下一条的抬头，削掉
        if j - 1 > 0 and not _HEADING_RE.match(lines[j - 1]):
            i = j
    return i


#: 页面级「本页目录」标题。fumadocs / GitBook 这类单页文档站把它渲染在 DOM **末尾**，
#: 于是「页面上最后一条」的切片会把整块目录吞进正文：实测 siliconflow 最后一条切出
#: 6,673 字符，其中 6,333 是一行 51 个目录链接 —— 链接密度一起来，`detect_index_page`
#: 就把这一条判成目录页、正文留空，读者点开什么都没有。目录是页面家具而不是条目内容，
#: 所以切片遇到它就收尾。中文 locale 的页面里这个标题也仍是英文（实测 `### On this page`），
#: 两种写法都认；它只在「带 fragment 的单页变更日志」这条路径上生效，普通文章不受影响。
_TOC_HEADING_RE = re.compile(r"^#{1,6}\s*(?:On this page|在此页面上|在本页上|本页目录)\s*$",
                             re.IGNORECASE)


def _slice_mintlify_id_section(md: str, frag: str) -> str:
    """Slice a unique explicit heading anchor in Markdown, not a guessed date.

    Mintlify used `{% id="..." %}`; its current Markdown endpoint uses `{#...}`.
    A heading inside a fenced example cannot define an article boundary.
    """
    if not frag:
        return ""
    needle = re.compile(r"(?:\{%\s*id=[\"']" + re.escape(frag) + r"[\"']\s*%\}|\{#" + re.escape(frag) + r"\})[ \t]*$")
    lines = md.splitlines()
    visible = _visible_lines(lines)
    matches = [(i, needle.search(line)) for i,line in enumerate(lines)
               if visible[i] and _heading_level(line) and needle.search(line)]
    if len(matches) != 1:
        return ""
    start, marker = matches[0]
    level = _heading_level(lines[start])
    end = next((i for i in range(start + 1, len(lines)) if visible[i]
                and 0 < _heading_level(lines[i]) <= level), len(lines))
    return "\n".join([lines[start][:marker.start()].rstrip(), *lines[start+1:end]]).strip()


def _aistudio_release_section(raw: str, url: str, final: str, frag: str, day: str) -> str | None:
    """Use the official static Markdown source before HTML cleanup changes lists."""
    requested, response = urlsplit(url), urlsplit(final)
    if (requested.hostname != "aistudio.google.com" or requested.path != "/docs/changelog"
            or response.scheme != "https" or response.hostname != "aistudio.google.com"
            or response.path != "/docs/changelog.md" or not frag):
        return None
    if "# Release notes" not in raw or not re.search(r"(?m)^## .+?(?:\{#[^}]+\}|\{% id=)", raw):
        return ""
    section = _slice_mintlify_id_section(raw, frag)
    if not section or _heading_date_keys(section.splitlines()[0].lstrip("# ")) != {day}:
        return ""
    lines = section.splitlines()
    # Absolute source links survive offline/archive-reader navigation. Do not
    # rewrite literal examples or inline code spans.
    for i, visible in enumerate(_visible_lines(lines)):
        if not visible:
            continue
        line = lines[i]
        spans = [(m.start(), m.end()) for m in re.finditer(r"(?<!`)(`+)(?!`).*?\1(?!`)", line)]
        lines[i] = re.sub(r"(?<!\\)\]\((/(?!/)[^)\s]+)\)",
                          lambda m: m.group(0) if any(a <= m.start() < b for a,b in spans)
                          else "](" + urljoin("https://aistudio.google.com/", m.group(1)) + ")", line)
    # Source Markdown wraps link labels at a fixed column. Keep each link
    # atomic for the archive reader without altering its target or list layout.
    text = "\n".join(lines)
    visible = _visible_lines(lines)
    def join_label(match):
        first = text.count("\n", 0, match.start())
        last = text.count("\n", 0, match.end())
        if not all(visible[first:last+1]):
            return match.group(0)
        label = re.sub(r"\n[ \t]+", " ", match.group(1))
        return f"[{label}]({match.group(2)})"
    text = re.sub(r"\[([^\[\]\r\n]+(?:\n[ \t]+[^\[\]\r\n]+)+)\]\((https://[^)\s]+)\)",
                  join_label, text)
    # CommonMark treats a line break inside an inline code span as a space.
    # Preserve the semantic code value; never join anything inside fenced code.
    visible = _visible_lines(text.splitlines())
    def join_inline_code(match):
        first = text.count("\n", 0, match.start())
        last = text.count("\n", 0, match.end())
        if not all(visible[first:last+1]):
            return match.group(0)
        return match.group(1) + re.sub(r"\n[ \t]+", " ", match.group(2)) + match.group(1)
    text = re.sub(r"(?<!`)(`+)(?!`)([^`\r\n]+(?:\n[ \t]+(?![-*|#] )[^`\r\n]+)*)\1(?!`)",
                  join_inline_code, text)
    return _join_wrapped_changelog_emphasis(text)


def _join_wrapped_changelog_emphasis(text: str) -> str:
    """Keep source-wrapped strong labels atomic without touching fenced examples."""
    visible = _visible_lines(text.splitlines())
    def join(match):
        first = text.count("\n", 0, match.start())
        last = text.count("\n", 0, match.end())
        if not all(visible[first:last+1]):
            return match.group(0)
        label = re.sub(r"\n[ \t]+", " ", match.group(1))
        return "**" + label + "**"
    return re.sub(r"(?<!\*)\*\*([^*\r\n]+(?:\n[ \t]+(?![-*|#] )[^*\r\n]+)*)\*\*(?!\*)", join, text).strip()


def _slice_anchor_section(md: str, frag: str, title: str = "", siblings=(), date: str = "") -> str:
    """从整页 markdown 里切出 `frag` 锚点那一条的段落；找不到就原样返回整页。

    起点 = `_find_entry_start`（标题行，或 Cloudflare 那种独立成行的条目标题）。
    三种形状都定位不到时，再试 `_slice_dated_table`：条目其实是**表格里的一行**
    （腾讯混元更新日志），靠合成锚点里的日期筛行、用 `title` 选中唯一一行。
    表格也选不中时试 `_slice_by_sibling_titles`：分界用 `siblings`（同一页其余
    条目的标题）认，不猜「哪行像标题」。最后才试 `_slice_dated_bullets`：条目是
    **日期分节下的一个列表项**（Gemini 版本说明），靠 `date` 圈分节、`title` 选中
    那一项。顺序即优先级：靠前的判据更精确，新形状放最后兜底，不改变任何既有源的结果。

    终点 = 其后第一个**同级或更浅的条目起点**；起点是非标题行时，任意条目起点都能收尾。
    标题型起点还要求那个标题是「条目开头」，判据见 `_is_entry_heading`（日期型标题或带锚点链接），
    **不是单纯「下一个同级标题」**：MiniMax 每条下面紧跟的 `## MiniMax H3` 与日期标题同级，
    按同级切会把条目正文整段丢掉（实测只剩 92 字符的日期行）。

    切不到 / 切出来太短都退回整页：宁可给多也不给空 —— 空正文会被 `detect_index_page`
    判掉、正文直接留空，读者那边就变成「点开什么都没有」。
    """
    if not frag and not title:
        return md
    # `.md` 端点把锚点 id 写在标题行属性里，启发式起点找不到时按 id 精确直切。
    # 命中条件极窄，先于其它兜底，不影响既有源。
    if frag:
        id_slice = _slice_mintlify_id_section(md, frag)
        if id_slice:
            return id_slice
    lines = md.splitlines()
    start = _find_entry_start(lines, frag)
    if start < 0:
        table_slice = _slice_dated_table(md, frag, title)
        if table_slice:
            return table_slice
        # 表格也选不中：用「同页其他条目标题」当分界试一次（智谱那种条目行不是标题语法）
        sib = _slice_by_sibling_titles(md, title, siblings)
        if sib:
            return sib
        return _slice_dated_bullets(md, title, date) or md
    level = _heading_level(lines[start]) or 99   # 非标题起点：任何条目起点都算边界
    end = len(lines)
    visible = _visible_lines(lines)
    for j in range(start + 1, len(lines)):
        if _TOC_HEADING_RE.match(lines[j].strip()):
            # 页面级「本页目录」：吞掉它和它下面整块目录链接（见常量注释）
            end = j
            break
        if _heading_level(lines[j]) > level:
            continue     # 更深的标题是本条内部结构
        if _is_entry_start(lines, j, visible):
            end = _trim_entry_tail(lines, j)
            break
    section = "\n".join(lines[start:end]).strip()
    # 切片后太短说明锚点只定位到一个空标题，退回整页（宁可给多也不给空）
    return section if len(section) >= 80 else md.strip()

_ENTRY_FIELDS = ("slug", "en_path", "zh_path", "en_status", "zh_status",
                 "translator", "title", "date", "captured", "body_sha", "src_lang")


def iter_article_rows(articles_json_path: Path) -> list:
    """读 `docs/feeds/articles.json` 的行数组 → [{vendor,url,title,date,original_title}]。"""
    if not articles_json_path.exists():
        return []
    d = json.loads(articles_json_path.read_text(encoding="utf-8"))
    fields = d.get("fields", [])
    if "url" not in fields or "vendor" not in fields:
        return []
    idx = {name: fields.index(name) for name in fields}

    def get(row, name, default=""):
        i = idx.get(name)
        return row[i] if i is not None and i < len(row) else default
    return [{"vendor": get(r, "vendor"), "url": get(r, "url"), "title": get(r, "title"),
             "date": get(r, "date"), "original_title": get(r, "original_title")}
            for r in d.get("articles", [])]


def load_bodies(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    entries = data.get("bodies") if isinstance(data, dict) else None
    if not isinstance(entries, dict) or not all(isinstance(e, dict) for e in entries.values()):
        raise ValueError(f"正文台账结构异常：{path}")
    return entries


def _indexed_body_titles(root: Path) -> dict[tuple[str, str], dict]:
    """按语料身份保留明确的原题列和可用于互证的归档标题。"""
    return {(r["vendor"], url_hash(r["url"])): r
            for r in iter_article_rows(root / "docs/feeds/articles.json") if r["vendor"] and r["url"]}


def _title_text(title: str | None) -> str:
    return " ".join((title or "").split())


def _matching_english_title(source_title: str, archived_title: str) -> str:
    """原题与展示标题相同时索引会省略原题列；此时要求原文快照与归档一致。"""
    candidate = _title_text(source_title)
    if candidate == _title_text(archived_title) and _LATIN.search(candidate) and not _CJK.search(candidate):
        return candidate
    return ""


def _body_original_title(root: Path, zh_path: Path, en_fm: dict,
                         indexed_titles: dict | None) -> str:
    if source_title := _title_text(en_fm.get("original_title")):
        return source_title
    if indexed_titles is None:
        indexed_titles = _indexed_body_titles(root)
    row = indexed_titles.get((zh_path.parent.name, zh_path.stem), {})
    if source_title := _title_text(row.get("original_title")):
        return source_title
    # 单页日志的标题可能是整个页面，或切片直接拿了归档显示标题，不算双重证据。
    if not row or anchor_fragment(row["url"]):
        return ""
    return _matching_english_title(en_fm.get("title", ""), row.get("title", ""))


def _set_original_title_if_blank(path: Path, title: str) -> bool:
    """仅补原题这一行，保留译文、其他字段、指纹及换行字节。"""
    if not title:
        return False
    raw = path.read_bytes()
    fm, _ = parse_body_doc(raw.decode("utf-8").replace("\r\n", "\n"), path)
    if _title_text(fm.get("original_title")):
        return False
    lines = raw.splitlines(keepends=True)
    close = next(i for i, line in enumerate(lines[1:], 1) if line.rstrip(b"\r\n") == b"---")
    matches = [i for i in range(1, close) if lines[i].partition(b":")[0].strip() == b"original_title"]
    if len(matches) > 1:
        raise ValueError(f"{path}: original_title 字段重复")
    at = matches[0] if matches else close
    newline = b"\r\n" if lines[at].endswith(b"\r\n") else b"\n"
    lines[at:at + bool(matches)] = [b"original_title: " + title.encode("utf-8") + newline]
    updated = b"".join(lines)
    batch = _pending_bodies.get()
    if batch is None:
        atomic_write_bytes(path, updated)
    else:
        batch.put(path, updated)
    return True


def _restore_translation_original_title(root: Path, entry: dict, zh_path: Path, indexed_titles: dict) -> bool:
    rel = entry.get("en_path") or ""
    if not rel:
        return False
    en_path = root / rel
    batch = _pending_bodies.get()
    pending = batch.files.get(Path(rel).as_posix()) if batch is not None else None
    if pending is not None:
        # The source capture may be staged in the same body+ledger transaction.
        if pending[1] is None:
            return False
        en_fm, _ = parse_body_doc(pending[1].decode("utf-8"), en_path)
    elif en_path.is_file():
        en_fm, _ = read_body_doc(en_path)
    else:
        return False
    return _set_original_title_if_blank(zh_path, _body_original_title(root, zh_path, en_fm, indexed_titles))


def repair_original_titles(root: Path, bodies: dict) -> int:
    """离线回填译文中后来可证实的原题；保留人工校定与缺证据的空值。"""
    indexed_titles = _indexed_body_titles(root)
    repaired = 0
    for entry in bodies.values():
        if entry.get("en_status") != "ok" or entry.get("zh_status") != "translated" or entry.get("translator") == "native":
            continue
        path = root / (entry.get("zh_path") or "")
        if path.is_file():
            repaired += _restore_translation_original_title(root, entry, path, indexed_titles)
    return repaired


def save_bodies(path: Path, bodies: dict, *, batch=None) -> None:
    """确定性序列化：不含构建时间戳，key 排序，缩进 2，LF，原子写。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"count": len(bodies),
               "bodies": {k: {f: bodies[k].get(f, "") for f in _ENTRY_FIELDS} for k in sorted(bodies)}}
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if batch is not None:
        batch.put(path, text)
        return
    pending = _pending_bodies.get()
    if pending is None or not pending.files:
        atomic_write_text(path, text)
    else:
        # 批次的正文必须由本次台账中同一厂商和 slug 引用。删除只允许已脱离台账的英文稿。
        live = set()
        retired = set()
        for key, entry in bodies.items():
            stem = f"docs/articles/{key.split(chr(9))[0]}/{entry.get('slug', '')}"
            for lang, suffix in (("en", ".en.md"), ("zh", ".md")):
                rel = entry.get(lang + "_path")
                if rel == stem + suffix:
                    live.add(rel)
            if not entry.get("en_path") and entry.get("translator") == "native":
                retired.add(stem + ".en.md")
        retired.difference_update(live)
        for name, (_, data) in pending.files.items():
            if name not in (retired if data is None else live):
                raise ValueError(f"正文事务与台账身份不一致：{name}")
        pending.put(path, text)
        pending.commit()


def _body_identity_matches(key: str, fm: dict) -> bool:
    """Legacy base-only metadata is accepted for historical slices; never cross pages."""
    vendor, sep, url = key.partition("\t")
    actual = fm.get("url") or ""
    if not sep or not actual:
        return True  # old minimal documents without identity evidence
    return (normalize_url(url) == normalize_url(actual)
            and (not anchor_fragment(actual) or bodies_key(vendor, actual) == key))


def validate_bodies(root: Path, bodies: dict) -> list:
    """检查台账状态、正文文件和译者标记，返回违规描述列表。"""
    errs = []
    indexed_titles = _indexed_body_titles(root)
    for key, e in bodies.items():
        en_fm = None
        en, zh = e.get("en_status"), e.get("zh_status")
        if en not in ("ok", "fetch_failed", "paywall", "index_page", "unreachable", ""):
            errs.append(f"{key}: 非法 en_status={en!r}")
        if zh not in ("translated", "pending", "", None):
            errs.append(f"{key}: 非法 zh_status={zh!r}")
        if zh == "translated" and e.get("translator") not in ("agent", "native", "mt", "llm"):
            errs.append(f"{key}: 非法 translator={e.get('translator')!r}")
        enp = root / (e.get("en_path") or "")
        if en == "ok" and not enp.is_file():
            errs.append(f"{key}: en_status=ok 但缺正文文件 {e.get('en_path')!r}")
        elif enp.is_file():
            en_fm, body = read_body_doc(enp)
            if not _body_identity_matches(key, en_fm):
                errs.append(f"{e['en_path']}: 英文正文 URL 与台账文章身份不一致")
            if en_fm.get("status") != en:
                errs.append(f"{key}: 英文 frontmatter status 与 en_status 不一致")
            if en == "ok" and not body.strip():
                errs.append(f"{key}: en_status=ok 但正文为空")
            if en != "ok" and body.strip():
                errs.append(f"{key}: {en} 条目正文非空（疑似编造）")
        if zh == "translated":
            if not e.get("zh_path") or not (root / e.get("zh_path", "")).exists():
                errs.append(f"{key}: zh=translated 但缺 {e.get('zh_path')!r}")
            else:
                zh_path = root / e["zh_path"]
                fm, body = read_body_doc(zh_path)
                if not _body_identity_matches(key, fm):
                    errs.append(f"{e['zh_path']}: 中文正文 URL 与台账文章身份不一致")
                if not body.strip():
                    errs.append(f"{key}: zh=translated 但正文为空")
                elif e.get("translator") == "native" and not _CJK.search(body):
                    errs.append(f"{key}: translator=native 但正文里没有汉字")
                elif e.get("translator") == "native" and (_looks_japanese(body) or _cookie_preference_shell(body)):
                    errs.append(f"{key}: translator=native 但正文不是有效中文原文")
                elif (en == "ok" and en_fm is not None and e.get("translator") != "native"
                      and not _title_text(fm.get("original_title"))
                      and _body_original_title(root, zh_path, en_fm, indexed_titles)):
                    errs.append(f"{e['zh_path']}: 译文缺少已知的 original_title")
    return errs


def body_sha_of(body: str) -> str:
    """语料正文的 sha —— **落盘与校验共用的唯一口径**。

    必须与 `write_body_doc` 写出的那份逐字一致：两端都 `strip("\\n")`
    （`read_body_doc` 读回时同样 `strip("\\n")`）。写入端过去直接 `sha256(body)`，
    正文只要带首/尾换行就与文件对不上 —— 实测 32 个真实页面里 2 个的正文在
    `strip_page_furniture` 之后带换行（about.fb.com 带首尾、anthropic.com 也带首尾），
    记下的指纹永远不可能等于文件里的那份；`en_status=ok` 的行又不重抓，错指纹**永久**
    留在语料里，实产物守卫于是每轮 CI 都红，且报的条数随当天新抓的页面数量浮动
    （实测 2 条 → 4 条）。

    所以别在写入点直接 `hashlib.sha256(...)`：指纹和落盘必须出自同一份字符串。
    """
    return hashlib.sha256((body or "").strip("\n").encode("utf-8")).hexdigest()[:12]


def _fm_close(lines: list) -> int:
    """frontmatter 闭块 `---` 的下标。`read_body_doc` 已保证首行是 `---`。"""
    return lines.index("---", 1)


def corpus_body_sha_mismatches(root: Path, bodies: dict) -> list:
    """每个 `.md` / `.en.md` 的 frontmatter `body_sha` 必须等于磁盘正文的 sha。

    为什么单独一道而不是塞进 `validate_bodies`：那边管的是「抓取/翻译有没有编造」，
    缺 sha 或 sha 是旧版本的不会让产物说谎；而这条不变量一旦没人守，
    「洗稿后重算 sha」就退化成只覆盖新写入的文件（实测 bootstrap 落库的 1649 个
    文件根本没写这一行，另有 452 个的 sha 对不上现存正文）。
    台账那份 `body_sha` 跟的是英文侧，本函数**不碰**它（见 CONTRIBUTING.md「抽取与清洗」）。
    """
    errs = []
    for key, e in bodies.items():
        for rel in (e.get("zh_path"), e.get("en_path")):
            if not rel or not (root / rel).exists():
                continue
            fm, body = read_body_doc(root / rel)
            want = body_sha_of(body)
            if "body_sha" not in fm:
                errs.append(f"{rel}: 缺 frontmatter body_sha（应为 {want}）")
            elif fm["body_sha"] != want:
                errs.append(f"{rel}: body_sha={fm['body_sha']} 与正文对不上（应为 {want}）")
    return errs


def repair_body_sha(root: Path, bodies: dict) -> dict:
    """把语料文件 frontmatter 的 `body_sha` 修成与磁盘正文一致：缺则补、错则改。

    只动这一行，正文与其他字段逐字保全；幂等（第二次跑 `added == fixed == 0`）。
    补上的行插在闭块之前，与 `mark_translated` 等写入口的字段顺序一致（`body_sha` 最后）。
    """
    added = fixed = checked = 0
    for e in bodies.values():
        for rel in (e.get("zh_path"), e.get("en_path")):
            if not rel or not (root / rel).exists():
                continue
            p = root / rel
            fm, body = read_body_doc(p)
            checked += 1
            want = body_sha_of(body)
            if fm.get("body_sha") == want:
                continue
            lines = p.read_text(encoding="utf-8").split("\n")
            close = _fm_close(lines)
            at = [i for i in range(close) if lines[i].startswith("body_sha:")]
            if at:
                lines[at[0]] = f"body_sha: {want}"
                fixed += 1
            else:
                lines.insert(close, f"body_sha: {want}")
                added += 1
            atomic_write_text(p, "\n".join(lines))
    return {"added": added, "fixed": fixed, "checked": checked}


def repair_body_titles(root: Path, rows: list) -> dict:
    """把语料 frontmatter 的 `title` 对齐到索引行：中文文件→展示标题，英文→原文标题。

    为什么需要它：落盘时 `title` 取的是 `fetch` 抽出来的**页面标题**，而页面标题不等于
    文章标题 —— SPA 页面的 `<title>` 常是站点名（实测 `腾讯混元`、`Changelog`、`Blog`），
    readability 也可能抓到小标题（`References`）或片段（`Introducing`）。
    因此从 `articles.json` 取中文展示标题和英文原题，分别写回对应文件。

    只改 `title:` 一行（缺则插在 frontmatter 第一行），正文与 `body_sha` 逐字保全；
    幂等（第二次跑 `fixed == 0`）。英文文件缺 `original_title` 时**不动**：拿中文展示
    标题去覆盖英文侧，等于把译文写成原文。
    """
    checked = fixed = 0
    for r in rows:
        vendor = (r.get("vendor") or "").strip()
        url = (r.get("url") or "").strip()
        if not vendor or not url:
            continue
        slug = url_hash(url)
        want_zh = re.sub(r"\s+", " ", (r.get("title") or "")).strip()
        want_en = re.sub(r"\s+", " ", (r.get("original_title") or "")).strip()
        for rel, want in ((f"docs/articles/{vendor}/{slug}.md", want_zh),
                          (f"docs/articles/{vendor}/{slug}.en.md", want_en)):
            p = root / rel
            if not want or not p.exists():
                continue
            checked += 1
            try:
                fm, _body = read_body_doc(p)
            except (OSError, ValueError):
                continue
            if (fm.get("title") or "").strip() == want:
                continue
            lines = p.read_text(encoding="utf-8").split("\n")
            close = _fm_close(lines)
            at = [i for i in range(close) if lines[i].startswith("title:")]
            if at:
                lines[at[0]] = f"title: {want}"
            else:
                lines.insert(1, f"title: {want}")
            atomic_write_text(p, "\n".join(lines))
            fixed += 1
    return {"checked": checked, "fixed": fixed}


def fetch_bodies(root: Path, rows: list, bodies: dict, *, fetch: Callable,
                 today: str, only_missing: bool = True, retry_unreadable: bool = False,
                 save: Callable[[dict], None] | None = None, flush_every: int = 20,
                 refetch: Callable | None = None,
                 skip: Callable[[str], bool] | None = None,
                 on_result: Callable[[str, str], None] | None = None,
                 on_publication_date: Callable[[str, str], None] | None = None,
                 limit: int = 0, fetch_keys: set[str] | None = None) -> int:
    """逐行抓正文写 `.en.md` 并 upsert `bodies`。`fetch(url)->(html,ok,status,final)` 注入。

    返回本轮新写/更新的条数。幂等：`only_missing` 时已 `en_status=ok` 的行跳过。
    `limit` 为正时限制实际开始抓取的条目数；切片始终保留全部输入行作上下文。
    `retry_unreadable=True` 时连已标 `index_page` / `unreachable` 的行也重抓
    （判定可能被源站改版推翻）；已有真实中文译文（`zh_status=translated`）的行
    **始终**跳过，重抓不许把精译冲掉。`fetch_failed` / `paywall` 本来就每天重试，
    与本旗标无关（它们的重打频率由调用方的退避台账控制）。
    抓不到 → `fetch_failed`，正文留空，绝不编造。给定 `save` 时每 `flush_every` 篇
    增量落盘一次（长批被中断也不丢进度；末尾再落一次由调用方负责）。

    `refetch(url)->(html,ok,status,final)` 可选：页面拿到了却抽不出正文时用它再试一次
    （通常是前端渲染，requests 拿到的是壳）。传了就启用，不传行为不变。

    `skip(url)->bool` 可选：True 就**整行跳过**（不请求、不写文件、不动台账）。
    给按 URL 的失败退避用：连续抓不到的行隔几天再试，别每天重打一遍。
    `on_result(url, en_status)` 可选：每行落定状态后回调一次，调用方据此记退避账。
    """
    def _kept_captured(rel: str, new_body: str) -> str:
        """正文**一个字没变**就沿用旧的 `captured`，别让日期凭空漂一天。

        `captured` 记的是「这篇正文是哪天抓到的」。重抓一遍拿到逐字相同的内容时
        把它改成今天，信息量是零，却让每次 `--retry-unreadable` 都产出一批只差一行的
        无意义改动（实测 moonshot / siliconflow / streamlake 三家 62 个文件只动了这个
        字段），把真改动淹没在噪声里。空正文的墓碑文件尤其如此 —— 它们每次重抓都
        是空，`captured` 却天天往前跳。
        """
        if not rel:
            return today
        old = root / rel
        try:
            fm_old, body_old = read_body_doc(old)
        except Exception:
            return today
        if body_old == new_body and fm_old.get("captured"):
            return fm_old["captured"]
        return today
    # 同一基页（去掉 fragment）的其他条目标题：单页变更日志切片时的分界素材。
    siblings_by_base: dict = {}
    for r in rows:
        u, v = r.get("url"), r.get("vendor")
        t = (r.get("title") or "").strip()
        if not u or not v or not t:
            continue
        siblings_by_base.setdefault((v, u.split("#", 1)[0]), []).append(t)
    written = 0
    attempted = 0
    for r in rows:
        url = r.get("url")
        vendor = r.get("vendor")
        if not url or not vendor:
            continue
        key = bodies_key(vendor, url)
        # Build siblings from the whole index before limiting actual requests.
        if fetch_keys is not None and key not in fetch_keys:
            continue
        prev = bodies.get(key, {})
        if prev.get("zh_status") == "translated":
            continue
        if skip is not None and skip(url):
            continue
        if only_missing:
            done = prev.get("en_status") == "ok"
            # `index_page` 是**判定**而不是事实：标了就没人再看一眼，源站改版或
            # 当初判错都翻不回来。`fetch_failed` / `paywall` 一向每天重试，不变。
            # `unreachable` 与 `index_page` 同理：它是**核实过的结论**（反爬 / 客户端渲染 /
            # 已下线 / 非文章），标上就不再每天重打；要重看用 `--retry-unreadable`。
            if not retry_unreadable:
                done = done or prev.get("en_status") in ("index_page", "unreachable")
            if done:
                continue
        if limit > 0 and attempted >= limit:
            break
        attempted += 1
        html, ok, _status, final = fetch(url)
        # AWS WordPress can double-escape a percent-encoded slug while adding
        # its terminal slash. Retry only that observed redirect, not a guessed slug.
        requested = urlsplit(url)
        redirected = urlsplit(final or url)
        if (not ok and _status == 404 and requested.hostname == redirected.hostname == "aws.amazon.com"
                and requested.path.startswith("/blogs/") and not requested.path.endswith("/")
                and not requested.query and not requested.fragment
                and re.search(r"%[0-9a-fA-F]{2}", requested.path)
                and redirected.path == requested.path.replace("%", "%25") + "/"):
            retry = urlunsplit(requested._replace(path=requested.path + "/"))
            candidate, candidate_ok, candidate_status, candidate_final = fetch(retry)
            recovered = urlsplit(candidate_final or retry)
            if (candidate_ok and recovered.hostname == requested.hostname
                    and recovered.path.rstrip("/") == requested.path and not recovered.query):
                html, ok, _status, final = candidate, candidate_ok, candidate_status, candidate_final
        ex = extract_article_markdown(html or "", final or url)
        # 页面拿到了（200、大量 HTML）却**抽不出正文**时，用 `refetch` 再渲染一次。
        # 这类页面是前端渲染的：requests 拿到的是壳，readability 自然什么都读不到 ——
        # 实测 cohere.com/research/* 有 500KB+ HTML、sparse 判定也不触发浏览器兜底，
        # 结果 0 字。走真实浏览器渲染后是 6000 字以上的正常正文。
        #
        # 只在「页面拿到了但抽不出」时重试：`fetch_url` 自己的浏览器兜底只看
        # `not ok / 4xx / sparse / 拦截标记`，覆盖不到这一档；放到正文抓取路径而不是
        # `fetch_url` 里，是因为巡检路径每页都渲染太贵，而正文抓取是慢路径、且只在
        # 真的读不出来时才多付这一次渲染。
        research_snapshot_incomplete = (
            urlsplit(url).hostname == "cohere.com" and urlsplit(url).path.startswith("/research/")
            and "paperLink" in (html or "") and "Read the papers" in ex.get("markdown", "")
            and not re.search(r"https://cohere\.com/research/papers/[^)\s]+", ex.get("markdown", "")))
        if refetch is not None and ok and (ex["reason"] or research_snapshot_incomplete):
            h2, ok2, _s2, f2 = refetch(url)
            if ok2:
                ex2 = extract_article_markdown(h2 or "", f2 or url)
                if (not ex2["reason"] and len(ex2["markdown"]) > len(ex["markdown"])
                        and (not research_snapshot_incomplete or
                             re.search(r"https://cohere\.com/research/papers/[^)\s]+", ex2["markdown"]))):
                    ex, ok, final, html = ex2, ok2, f2, h2
        # 前台只剩残段、或页面摆着「读全文」CTA 时，去页面自报的备用源再读一次
        # （依据见 `alternate_json_urls` 注释）。三重把关保证它不会变成常态开销：
        # ① 只有 `alternate_json_urls()` 非空才考虑，而那要求页面自报 WP REST 端点，
        #    非 WordPress 站（openai/huggingface…）恒为空；② 每次最多试 2 个端点；
        # ③ 只有抽出来的 markdown 比手上这份更长才采纳，短了/等长/抽不出就原样保留，
        #    页面分类不受影响。`blocked` 是反爬而不是缺正文，不去加倍请求。
        #
        # 三个触发条件是「或」，但**CTA 那一支必须同时短于
        # `_TEASER_CEILING_CHARS`**：CTA 搜的是整页 HTML，站点框架里一句
        # `Sign in to read` 就会命中每一篇长文，不设上限等于让整个 WordPress 语料
        # 每次重抓都被 REST 版本换一遍正文（实测 REST 抽出的正文常常比前台长几个字符，
        # 「更长就采纳」这条守不住）。缺正文（`reason` 非空）与真残段（< 400）不设限。
        if ok and ex["reason"] != "blocked":
            _alts = alternate_json_urls(html or "", final or url)
            _stub = len(ex["markdown"]) < _STUB_BODY_CHARS
            _short = len(ex["markdown"]) < _TEASER_CEILING_CHARS
            if _alts and (ex["reason"] or _stub
                          or (_short and _GATED_CTA_RE.search(html or ""))):
                for _alt in _alts[:2]:
                    a_body, a_ok, _as, _au = fetch(_alt)
                    md = _wprest_markdown(a_body or "", _alt) if a_ok else ""
                    if len(md) > len(ex["markdown"]):
                        ex = dict(ex, markdown=md, reason="")
                        break
        if ok and not ex["reason"] and (raw_url := _hf_raw_zoom_url(html or "", final or url)):
            raw, raw_ok, _, raw_final = fetch(raw_url)
            if raw_ok and (raw_final or raw_url) == raw_url:
                ex = dict(ex, markdown=_hf_restore_raw_zoom(ex["markdown"], raw or ""))
        en_status = "ok" if ex["reason"] == "" and ok else status_for_reason(ex["reason"] or "empty")
        # A removed article can redirect to a parent navigation hub which
        # contains enough text to pass the length and index-link heuristics.
        # Do not mistake that unrelated page for the requested article.
        requested= urlsplit(normalize_url(url))
        redirected=urlsplit(normalize_url(final or url))
        requested_path=requested.path.rstrip("/")
        redirected_path=redirected.path.rstrip("/")
        same_site = (requested.hostname or "").removeprefix("www.") == (redirected.hostname or "").removeprefix("www.")
        if (en_status=="ok" and same_site
                and requested_path!=redirected_path
                and requested_path.startswith(redirected_path+"/")
                and not urlsplit(final or url).fragment and not redirected.query):
            en_status="index_page"
        # A publisher may redirect an old article to a newly published replacement.
        # A different title and a conflicting or absent publication date do
        # not establish that a changed path is the original archived document.
        # Same-title, same-day, direct URL corrections and fragments retain their existing handling.
        archive_day = r.get("date") or ""
        extracted_day = ex.get("date") or ""
        expected_title = _title_text(r.get("original_title") or r.get("title"))
        actual_title = _title_text(ex.get("title"))
        if (en_status == "ok" and requested_path != redirected_path
                and not anchor_fragment(url) and not urlsplit(final or url).fragment
                and archive_day and (not extracted_day or extracted_day != archive_day)
                and archive_day not in ex.get("date_aliases", ())
                and expected_title and actual_title and not _CJK.search(expected_title)
                and expected_title.casefold() != actual_title.casefold()):
            for field in ("en_path", "zh_path"):
                prior = prev.get(field)
                if not prior:
                    continue
                try:
                    prior_fm, prior_body = read_body_doc(root / prior)
                except (OSError, ValueError):
                    continue
                if prior_body and bodies_key(vendor, prior_fm.get("url", "")) == key:
                    if on_result is not None:
                        on_result(url, "fetch_failed")
                    break
            else:
                en_status = "fetch_failed"
            if en_status == "ok":
                continue
        if (en_status == "ok" and requested.hostname == redirected.hostname == "cohere.com"
                and requested_path.startswith("/research/") and redirected_path.startswith("/careers/")):
            # A retired research program now points to the careers portal, which
            # is a different document. Preserve any genuine historical snapshot.
            if prev.get("en_status") == "ok" and prev.get("en_path"):
                prior_path = root / prev["en_path"]
                try:
                    prior_fm, prior_body = read_body_doc(prior_path)
                except (OSError, ValueError):
                    pass
                else:
                    if prior_body and bodies_key(vendor, prior_fm.get("url", "")) == key:
                        if on_result is not None:
                            on_result(url, "index_page")
                        continue
            en_status = "index_page"
        # 单页变更日志（MiniMax 发布说明、Kimi 发布记录）：抓回来的永远是**整页**，
        # 按 fragment 切成「这一条」的段落。顺序不能换 —— 必须先切片再判目录页：
        # 整页本身就是个目录，先判会把其中 N 条真条目统统判成 index_page、正文留空
        # （实测 MiniMax 发布说明 21 条条目因此共用一份整页正文）。
        frag = anchor_fragment(url)
        shrank = True
        page_md = ex["markdown"]      # 切片前的整页，留给中文判定用（见下方 src_lang）
        exact_update = _kimi_update_section(html or "", final or url, frag) if en_status == "ok" and frag else None
        if exact_update is None and en_status == "ok" and frag:
            exact_update = _aistudio_release_section(
                html or "", url, final or url, frag, r.get("date") or "")
        if exact_update is None and en_status == "ok" and frag:
            exact_update = _groq_console_changelog(
                html or "", url, final or url, r.get("date") or "")
        if exact_update is None and en_status == "ok" and frag:
            blob_page = urlsplit(final or url)
            if blob_page.hostname == "github.com" and "/groq/groq-changelog/blob/" in blob_page.path:
                parser = _TreeBuilder()
                parser.feed(html or "")
                blob = _groq_blob_changelog(parser.github_payload, blob_page, frag, r.get("date") or "")
                exact_update = blob[2] if blob is not None else None
        if exact_update is None and en_status == "ok" and frag:
            exact_update = _siliconflow_release_section(
                html or "", final or url, frag, r.get("date") or "",
                r.get("original_title") or r.get("title") or "")
        if exact_update is None and en_status == "ok" and frag:
            exact_update = _exact_heading_release_section(
                html or "", final or url, frag, r.get("date") or "",
                r.get("original_title") or r.get("title") or "")
        if exact_update is None and en_status == "ok" and frag:
            exact_update = _bigmodel_update_section(
                html or "", final or url, frag, r.get("date") or "",
                r.get("original_title") or r.get("title") or "")
        if exact_update is not None:
            if exact_update:
                ex["markdown"] = exact_update
                ex["title"] = r.get("title") or ex["title"]
            else:
                en_status = "index_page"
        elif en_status == "ok" and frag:
            # `date` 传给切片器：条目是「日期分节下的列表项」时（Gemini 版本说明）靠它
            # 圈分节。取自 ledger 的 date，**不解析锚点** —— 锚点里的序号会随厂商往分节
            # 里插条目而整体位移，按序号取会把别的条目正文挂到这条标题上。
            #
            # 闸门用**原文标题**（`original_title`），不是显示标题：整页正文是英文的，
            # 而归档里的显示标题可能是冻结的中文（changelog 条目从 2026-10-16 起也沿用
            # 译文），拿中文去英文正文里找小节必然找不到，只能退回整页 → 同页多条共用
            # 一份正文。锚点对不上时的标题兜底（`_slice_dated_bullets`）同理。
            slice_title = r.get("original_title") or r.get("title") or ""
            sliced = _slice_anchor_section(
                ex["markdown"], frag, slice_title,
                siblings_by_base.get((vendor, url.split("#", 1)[0]), ()),
                r.get("date") or "")
            if len(sliced) < len(ex["markdown"]):
                # 切片后**不设最小长度门槛**：单页 changelog 一天的更新可能只有 88 字，
                # 那是真实正文（2026-11-14 逐条核过 Gemini 105 条，26 条在 88–197 字，
                # 均为 Launched / Deprecation 类真实公告）。`_MIN_BODY_CHARS` 只管
                # **整页抽取**（见 extract_article_markdown），别在这里复用：
                # 放宽整页闸门只会放行 SPA 空壳、反爬页和 404 错误页。
                ex["markdown"] = sliced
                # 整页的 <title> 是页面级的（「模型发布 - MiniMax 开放平台文档中心」），
                # 切片后用它会让每篇正文都顶着同一个标题；条目自己的标题在索引里。
                ex["title"] = r.get("title") or ex["title"]
            else:
                # markdown 切不出来，最后试 HTML 树：readability 会把嵌套列表压平成
                # 父条目里的一串行内粗体，嵌套那层条目在 markdown 里已经找不回来了
                # （详见 `_slice_changelog_html`）。位置同样在最后，只做兜底。
                html_sliced = _slice_changelog_html(
                    html or "", r.get("title") or "", r.get("date") or "")
                if html_sliced:
                    ex["markdown"] = html_sliced
                    ex["title"] = r.get("title") or ex["title"]
                else:
                    shrank = False
        # 拒收整页：条目 URL 带 fragment、这一页在索引里**还有别的条目**，而切片没能
        # 缩小正文 —— 说明我们拿到的是整页而不是「这一条」。存下来就是 N 行共用一份
        # 整页（实测重抓 streamlake 时 3 行各存了同一份 7,100 字整页，把上一轮清理
        # 直接撤销掉）。宁可不给正文，也不给一份冒充条目的整页。
        if (en_status == "ok" and frag and not shrank
                and len(siblings_by_base.get((vendor, url.split("#", 1)[0]), ())) > 1):
            en_status = "index_page"
        # 同形缺陷的另一面：**不同 URL** 抓回来是同一份内容 —— 站点的 JS 空壳或营销
        # 首页回退（实测 modular.com 三篇博客重抓后都落到「Inference reimagined…」首页，
        # 17,209 字逐字相同）。正文一旦与同厂商另一行已记的 `body_sha` 撞上，它就不是
        # 「这一条」的正文，一样拒收。
        # 比对**不看状态**：中文原生的行 `en_status` 是空的，早先只看 `== "ok"` 时这条
        # 守卫对它们完全失明 —— 合成锚点位移（厂商往某个日期分节里插一条，后面序号整体
        # 后移）会让两个标题同时落到同一切片，两份逐字相同的正文都被写进语料，而
        # `validate_bodies` 查不出来。这正是本组守卫要根除的缺陷。
        if en_status == "ok" and len(ex["markdown"]) >= 200:
            # 用与落盘相同的口径（`body_sha_of`）：它比的是台账里已记的 `body_sha`，
            # 两边口径不一致会让带尾部换行的行对不上，这道去重就对它们失明。
            _sha = body_sha_of(ex["markdown"])
            if any(o.get("body_sha") == _sha and (o.get("en_path") or o.get("zh_path"))
                   for kk, o in bodies.items()
                   if kk != key and kk.split("\t", 1)[0] == vendor):
                en_status = "index_page"
        # 链接目录页（blog index / 聚合列表）不是文章：置 index_page、正文留空、不入待译
        if en_status == "ok" and detect_index_page(ex["markdown"]):
            en_status = "index_page"
        norm = normalize_url(url)
        listed_day = r.get("date") or ""
        # Only an explicitly offset timestamp proves that two calendar days
        # refer to the same publication. Never equate dates just because they
        # are one day apart.
        official_day = listed_day if listed_day in ex.get("date_aliases", ()) else ex["date"]
        body = strip_page_furniture(ex["markdown"], norm) if en_status == "ok" else ""
        if en_status == "ok" and not body.strip():
            en_status = "fetch_failed"
            body = ""
        if on_result is not None:
            on_result(url, en_status)
        # Only a successful, same-identity direct article can provide evidence
        # for the unpublished archive date. Changelog slices and redirects
        # may contain a different publication date; never promote those.
        verified_day = (official_day if en_status == "ok" and not frag
                        and normalize_url(final or url) == norm else "")
        # With an archive coordinator, keep the listed identity date in both
        # the body and index until the coordinator can atomically update all
        # three layers. A redirect or empty/index page supplies no date.
        publication_day = listed_day if on_publication_date is not None else (listed_day or verified_day)
        if on_publication_date is not None and verified_day:
            on_publication_date(key, verified_day)
        slug = url_hash(url)
        date = today
        # 中文判定**先看整页、再看切片**，但**切片自己必须真的有汉字**才算数。
        # 单页变更日志的一条正文往往整段都是模型名（Gemini 那条弃用公告 778 字里 425 个
        # 拉丁字符，CJK 只占 18%，单看切片会被判成英文源，白送进翻译队列让 CI 把
        # 已经是中文的正文再机翻一遍）；切片是整页的一部分，不可能换一种语言，
        # 故整页中文可作依据。
        # 反过来，英文页里夹的中文段落仍按切片判（整页英文、切片判中文）。
        # `CJK` 这道闸堵的是另一种情况：中文页上整条是**纯英文**公告。没有它，那条会以
        # `translator: native` / `zh_status: translated` 落盘 —— 等于把一篇英文正文登记成
        # 已完成的汉化，而 `translated` 会让它此后被 `fetch_bodies` 永久跳过、
        # `reclassify_bodies` 又只查 `en_status == "ok"` 的行，没有任何回访路径。
        page_lang = detect_source_lang(page_md) if page_md else ""
        slice_lang = detect_source_lang(ex["markdown"])
        src_lang = ("zh" if (slice_lang == "zh"
                             or (page_lang == "zh" and _CJK.search(ex["markdown"]) and not _looks_japanese(ex["markdown"])))
                    else "en")
        if en_status == "ok" and src_lang == "zh":
            # 中文原生：正文即译文，直接落 `.md`，不留英文侧
            zh_rel = f"docs/articles/{vendor}/{slug}.md"
            cap = _kept_captured(prev.get("zh_path") or "", ex["markdown"])
            zh_md = body.strip()
            fm = {"vendor": vendor, "title": r.get("title") or ex["title"],
                  "original_title": "", "url": _identity_url(url), "date": publication_day,
                  "lang": "zh", "captured": cap, "extractor": "readability-v1",
                  "translator": "native", "status": "translated",
                  "body_sha": body_sha_of(zh_md)}
            write_body_doc(root / zh_rel, fm, zh_md)
            stale_en = f"docs/articles/{vendor}/{slug}.en.md"
            if prev.get("en_path") and (root / prev["en_path"]).exists():
                _remove_english(root / prev["en_path"])
            bodies[key] = {"slug": slug, "en_path": "", "en_status": "", "zh_path": zh_rel,
                           "zh_status": "translated", "translator": "native",
                           "title": r.get("title", ""), "date": publication_day,
                           "captured": cap, "body_sha": fm["body_sha"], "src_lang": "zh"}
            written += 1
            if save is not None and written % flush_every == 0:
                save(bodies)
            continue
        # 英文原文 / 抓取失败：写英文侧，保留已有的真实中文译文
        en_rel = f"docs/articles/{vendor}/{slug}.en.md"
        cap = _kept_captured(prev.get("en_path") or "", body)
        original_title = _title_text(r.get("original_title"))
        if not original_title and en_status == "ok" and not frag:
            original_title = _matching_english_title(ex["title"], r.get("title", ""))
        if not original_title and prev.get("en_path") == en_rel and (root / en_rel).is_file():
            # A refresh with less evidence must not discard the prior original,
            # but a damaged snapshot must not prevent a fresh capture either.
            try:
                prior, _ = read_body_doc(root / en_rel)
            except (OSError, ValueError):
                pass
            else:
                if prior.get("url") and bodies_key(vendor, prior["url"]) == key:
                    original_title = _title_text(prior.get("original_title"))
        fm = {"vendor": vendor, "title": original_title or ex["title"] or r.get("title", ""),
              "original_title": original_title, "url": _identity_url(url),
              "date": publication_day, "lang": "en", "captured": cap,
              "extractor": "readability-v1", "status": en_status,
              "body_sha": body_sha_of(body)}
        write_body_doc(root / en_rel, fm, body)
        bodies[key] = {"slug": slug, "en_path": en_rel, "en_status": en_status,
                       "zh_path": prev.get("zh_path", ""), "zh_status": prev.get("zh_status", ""),
                       "translator": prev.get("translator", ""),
                       "title": r.get("title", ""), "date": publication_day,
                       "captured": cap, "body_sha": fm["body_sha"], "src_lang": "en"}
        written += 1
        if save is not None and written % flush_every == 0:
            save(bodies)
    return written


def reclassify_bodies(root: Path, bodies: dict, *, vendors: Iterable[str] = ()) -> int:
    """一次性、幂等地把已缓存的 `.en.md` 按真实语言重判：中文原生的移到 `.md`（native）
    并删掉误存的 `.en.md`；英文的补 `src_lang=en`。仅处理指定厂商的未译条目。
    厂商列表为空时处理所有厂商。复用磁盘正文，不重新抓取。返回改动数。"""
    changed = 0
    vendor_scope = set(vendors)
    for key, e in list(bodies.items()):
        vendor = key.split("\t", 1)[0]
        if vendor_scope and vendor not in vendor_scope:
            continue
        if (e.get("zh_status") == "translated"
                or e.get("en_status") != "ok" or not e.get("en_path")):
            continue
        enp = root / e["en_path"]
        if not enp.exists():
            continue
        fm, body = read_body_doc(enp)
        if detect_index_page(body):
            # 链接目录页：清空正文、标 index_page、退出待译
            nfm = dict(fm); nfm["status"] = "index_page"
            nfm["body_sha"] = body_sha_of("")
            write_body_doc(enp, nfm, "")
            if e.get("body_sha") == body_sha_of(body):
                e["body_sha"] = nfm["body_sha"]
            e.update({"en_status": "index_page", "src_lang": ""})
            changed += 1
            continue
        if detect_source_lang(body) != "zh":
            if e.get("src_lang") != "en":
                e["src_lang"] = "en"
                changed += 1
            continue
        slug = e["slug"]
        zh_rel = f"docs/articles/{vendor}/{slug}.md"
        body = strip_page_furniture(body, fm.get("url", "")).strip()
        if not body:
            sha = body_sha_of("")
            write_body_doc(enp, {**fm, "status": "fetch_failed", "body_sha": sha}, "")
            e.update({"en_status": "fetch_failed", "src_lang": "", "body_sha": sha})
            changed += 1
            continue
        nfm = {"vendor": vendor, "title": fm.get("title", ""), "original_title": "",
               "url": fm.get("url", ""), "date": fm.get("date", ""), "lang": "zh",
               "captured": fm.get("captured", ""), "extractor": fm.get("extractor", "readability-v1"),
               "translator": "native", "status": "translated",
               "body_sha": body_sha_of(body)}
        write_body_doc(root / zh_rel, nfm, body)
        _remove_english(enp)
        e.update({"en_path": "", "en_status": "", "zh_path": zh_rel,
                  "zh_status": "translated", "translator": "native", "src_lang": "zh"})
        changed += 1
    return changed


def pending_translation_keys(bodies: dict) -> list:
    """需翻译的 ledger 键：英文 ok 且尚未 translated。"""
    return [k for k, e in bodies.items()
            if e.get("en_status") == "ok" and e.get("zh_status") != "translated"]


# ---------------------------------------------------------------------------
# 翻译批次 QC（只读）：代码块逐字 / URL 多重集 / U+FFFD
# ---------------------------------------------------------------------------

_MD_LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
_AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>")
_GITHUB_TABLE_FENCE_RE = re.compile(
    r"^\| *(?:`\d+`)? *\| *(?:`\d+`)? *\| *`[+ -]?[ \t]*(?:`{3,}|~{3,})[^|\n]*` *\| *$", re.M)


def _qc_code_blocks(text: str) -> list[tuple[str, ...]]:
    """比较完整围栏，包括标记行、代码缩进与行尾空白。"""
    lines = text.split("\n")
    return [tuple(lines[block.start:block.stop]) for block in _fence_ranges(lines)]


def _qc_without_code(text: str) -> str:
    lines = text.split("\n")
    fenced = {i for block in _fence_ranges(lines) for i in block}
    return "\n".join(line for i, line in enumerate(lines) if i not in fenced)


def _qc_image_targets(body: str) -> Counter:
    """Match the reader's actual image syntax, including escaped label brackets."""
    return Counter(re.findall(r'!\[(?:\\.|[^\\\]\n])*\]\((https?://[^)\s]+)(?:\s+"[^"\n]*")?\)',
                              _qc_without_code(body)))


def _qc_table_shapes(body: str) -> Counter:
    """Identify explicit multi-column Markdown tables outside fenced examples.

    Compare dimensions rather than translated cell text. Missing shapes flag
    possible flattening or dropped rows for review, not a proven mistranslation.
    """
    def cells(line: str) -> list[str]:
        line = line.strip()
        if not line.startswith("|") or not line.endswith("|"):
            return []
        return [c.strip() for c in re.split(r"(?<!\\)\|", line[1:-1])]

    lines = _qc_without_code(body).splitlines()
    shapes = Counter()
    i = 0
    while i + 2 < len(lines):
        header, separator = cells(lines[i]), cells(lines[i + 1])
        if (len(header) >= 2 and len(header) == len(separator)
                and all(re.fullmatch(r":?-{3,}:?", c) for c in separator)):
            j = i + 2
            while j < len(lines) and len(cells(lines[j])) == len(header):
                j += 1
            if j > i + 2:
                shapes[(len(header), j - i - 2)] += 1
            i = j
        else:
            i += 1
    return shapes


def _translation_inline_code_issues(en: str, zh: str) -> list[str]:
    """Detect a proved literal code delimiter corruption, not ordinary translated words.

    Compare only single-backtick literals from the source, outside fenced examples;
    a typographic closing mark is evidence only when it replaces that literal's
    matching ASCII delimiter. Ordinary quoted prose and multi-backtick code are
    deliberately not a reason to block an article.
    """
    source, target = _qc_without_code(en), _qc_without_code(zh)
    literals = set(re.findall(r"(?<![`\\])`([^`\n]+)`(?!`)", source))
    issues = []
    for literal in sorted(literals):
        pattern = re.compile(r"(?<![`\\])`" + re.escape(literal)
                             + r"[»”’´｀](?!`)")
        if len(pattern.findall(target)) > len(pattern.findall(source)):
            issues.append("行内代码结束标记被替换为排版引号")
            break
    return issues


def _translation_code_issues(en: str, zh: str, url: str) -> list[str]:
    issues = []
    if _groq_commit(urlsplit(url)):
        for label, body in (("英文源", en), ("译文", zh)):
            if _GITHUB_TABLE_FENCE_RE.search(_qc_without_code(body)):
                issues.append(f"{label}的代码围栏被包进 GitHub 差异表")
    en_blocks, zh_blocks = _qc_code_blocks(en), _qc_code_blocks(zh)
    if len(en_blocks) != len(zh_blocks):
        issues.append(f"代码块数量 {len(en_blocks)}→{len(zh_blocks)}")
    else:
        for i, (source, translation) in enumerate(zip(en_blocks, zh_blocks), 1):
            if source != translation:
                issues.append(f"第 {i} 个代码块与英文源不一致")
                break
    return issues


def _qc_url_key(url: str, self_url: str = "") -> str | None:
    """QC 用的链接身份：复用 `normalize_url`，再把 www / 自链接折成同一形态。

    正文里的同页锚点（目录、脚注）normalize 后就是文章自身 URL；不把自链接折掉，
    目录一类的页面结构差异就会把「新增/遗漏链接」淹掉。
    """
    u = url.strip()
    if not u or u.startswith("#") or u.startswith("mailto:"):
        return None
    try:
        n = normalize_url(u)
    except Exception:
        return u
    parts = urlsplit(n)
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    # 只剥 QC 噪声参数；不能改 `normalize_url` 本身——它同时承担文章身份，
    # 改它会平移存量 slug。`__hs*` 是 HubSpot 追踪串，`_gl` 是 Google 的。
    pairs = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not (k.startswith("__hs") or k in ("_gl", "gclid", "fbclid"))]
    n = urlunsplit((parts.scheme, host, parts.path, urlencode(pairs), ""))
    if self_url and n == self_url:
        return None
    return n


def _md_link_targets(text: str) -> list[str]:
    plain = _qc_without_code(text)
    return _MD_LINK_RE.findall(plain) + _AUTOLINK_RE.findall(plain)


def preview_furniture(body: str, page_url: str) -> tuple[list[tuple[int, str, str, list[str]]], list[str]]:
    """返回逐行变更（零基行号、规则、新行、移除目标）及清洗不变量错误。"""
    lines = body.split("\n")
    dropped = furniture_drops(lines, page_url)
    kept = [(i, line) for i, line in enumerate(lines) if i not in dropped]
    inline = strip_inline_junk("\n".join(line for _, line in kept), page_url)
    rewritten = inline.split("\n")
    changes = {i: (rule, "") for i, rule in dropped.items()}
    changes.update((i, ("INLINE", new)) for (i, old), new in zip(kept, rewritten) if old != new)
    details = []
    link_delta = Counter()
    for i, (rule, new) in sorted(changes.items()):
        old_urls = Counter(_md_link_targets(lines[i]))
        new_urls = Counter(_md_link_targets(new))
        link_delta.update(old_urls)
        link_delta.subtract(new_urls)
        details.append((i, rule, new, list((old_urls - new_urls).elements())))

    cleaned = strip_page_furniture(body, page_url)
    errors = []
    kept_lines = [line for _, line in kept]
    fenced, _ = _fence_mask(kept_lines)
    icons = _droppable_icon_targets(kept_lines, fenced, page_url)
    # 逐行差额本身无法证明删除合法，独立统计允许移除的图标（排除图片和代码）。
    expected = Counter(
        url for i, line in enumerate(kept_lines) if i not in fenced
        for text, url in re.findall(r"(?<!!)\[([^\]]*)\]\(([^)]*)\)", line)
        if url in icons and _is_icon_link_text(text, bool(_HEAD_RE.match(line)))
    )
    actual = Counter(_md_link_targets("\n".join(kept_lines)))
    actual.subtract(_md_link_targets(inline))
    if actual != expected:
        errors.append("句内链接差额与可删图标目标不符")
    if inline != cleaned or len(rewritten) != max(1, len(kept)):
        errors.append("逐行预览与清洗结果不一致")
    if _qc_code_blocks(body) != _qc_code_blocks(cleaned):
        errors.append("代码围栏有变化")
    before_urls = Counter(_md_link_targets(body))
    after_urls = Counter(_md_link_targets(cleaned))
    if after_urls - before_urls or before_urls - after_urls != +link_delta:
        errors.append("链接目标增改，或移除目标与逐行记录不一致")
    if strip_page_furniture(cleaned, page_url) != cleaned:
        errors.append("二次清洗仍有变化")
    return details, errors


def _qc_shared_author_prose(en: str, zh: str) -> tuple[str,str]:
    """Exclude only identical, explicitly labelled author lists from prose coverage."""
    def find(text, pattern):
        return list(re.finditer(pattern,text,re.M))
    src=find(en,r"^## (?:Authors?|Report authors)\s*\n\s*([^#\n][^\n]*)")
    dst=find(zh,r"^(?:## (?:作者|报告作者)\s*\n\s*|\*\*作者\*\*[:：]\s*)([^#\n][^\n]*)")
    if not src or not dst:
        return en,zh
    def normalized(matches):
        return re.sub(r"[^\w]+","","".join(m[1] for m in matches),flags=re.UNICODE).casefold()
    if normalized(src)!=normalized(dst):
        return en,zh
    for match in reversed(src):
        en=en[:match.start()]+en[match.end():]
    for match in reversed(dst):
        zh=zh[:match.start()]+zh[match.end():]
    return en,zh


def _qc_shared_bibliography_prose(en: str, zh: str) -> tuple[str, str]:
    """Exclude exact numbered bibliographic entries shared by both languages.

    Limit the exception to explicit reference sections and entries with an
    author-like prefix and publication year. Keep unrelated copied prose and
    any unmatched or changed citation visible to the coverage check.
    """
    def entries(text, heading):
        lines = text.splitlines(keepends=True)
        active = False
        found = []
        for i, line in enumerate(lines):
            stripped = line.strip()
            if re.match(r"^#{1,6} ", stripped):
                active = bool(re.fullmatch(heading, stripped, re.I))
                continue
            if not active:
                continue
            citation = re.match(r"^\s*\d+\.\s+([A-Z][^\n]+)", line)
            if (citation and re.match(r"[A-Z][\w’'-]*(?: [A-Z][\w’'-]*)*,\s+[A-Z]", citation[1])
                    and re.search(r"\b(?:19|20)\d{2}\b", citation[1])):
                found.append((stripped, i))
        return lines, found

    a, aa = entries(en, r"#{2,6} (?:References|Bibliography)")
    b, bb = entries(zh, r"#{2,6} (?:参考文献|参考资料|参考书目)")
    common = Counter(key for key, _ in aa) & Counter(key for key, _ in bb)
    def omit(lines, found):
        wanted = common.copy()
        for key, i in found:
            if wanted[key]:
                lines[i] = ""
                wanted[key] -= 1
        return "".join(lines)
    return omit(a, aa), omit(b, bb)


def _qc_shared_numeric_table_prose(en: str, zh: str) -> tuple[str, str]:
    """Exclude identical numeric benchmark rows, not headers or translated prose."""
    def tables(text):
        result = []
        for match in re.finditer(r"(?m)^(?:[|][^\n]+[|][ \t]*(?:\n|$)){3,}", text):
            lines = match[0].splitlines()
            cells = [tuple(part.strip() for part in line.strip().strip("|").split("|")) for line in lines]
            if not all(len(row) == len(cells[0]) for row in cells):
                continue
            if not all(re.fullmatch(r":?-{3,}:?", c) for c in cells[1]):
                continue
            rows = tuple(cells[2:])
            # Only short identifiers or labels, numerical measurements, and
            # units; sentences, links and ordinary translated tables stay in QC.
            numeric = r"[+-]?(?:\d+(?:[.]\d+)?|[.]\d+)(?:[eE][+-]?\d+)?%?"
            label = r"[A-Za-z0-9_.+#/-]+(?: [A-Za-z0-9_.+#/-]+){0,2}"
            if not all(any(re.fullmatch(numeric, c) for c in row)
                       and all(not c or re.fullmatch(numeric, c) or re.fullmatch(label, c)
                               for c in row) for row in rows):
                continue
            result.append((rows, match.start(), match.end(), "\n".join(lines[:2])+"\n"))
        return result
    a, b = tables(en), tables(zh)
    common = Counter(row[0] for row in a) & Counter(row[0] for row in b)
    def omit(text, found):
        wanted = common.copy()
        edits = []
        for key, start, end, header in found:
            if wanted[key]:
                edits.append((start, end, header))
                wanted[key] -= 1
        for start, end, header in reversed(edits):
            text = text[:start] + header + text[end:]
        return text
    return omit(en, a), omit(zh, b)


def _qc_shared_untranslated_prose(en: str, zh: str) -> int:
    """Count substantial source paragraphs copied verbatim outside protected examples.

    This is an advisory signal, not a language classifier. A copied source
    quotation may be intentional; do not block on one short line or on names,
    URLs, inline/fenced code, image captions, blockquotes, or table data.
    """
    def candidates(body: str) -> Counter:
        result = Counter()
        for line in _qc_without_code(body).splitlines():
            line = line.strip()
            if not line or line.startswith(("|", ">", "#", "`", "~")):
                continue
            unformatted = line.lstrip(" *-")
            # Preserve explicitly quoted examples, bibliographic entries,
            # lists of names, and literal/formula fragments outside fences.
            if re.match(r'^(?:[“"]|\{\s*[“"]|\[\d+\]\s*:)', unformatted):
                continue
            if re.search(r"\\(?:frac|text|mathbf|mathcal|theta|mathrm|left|right|sum|prod|overline)\b", line):
                continue
            if (line.count(",") >= 2 and re.search(
                    r"(?i)\barxiv:\s*\d|https?://arxiv\.org/|https?://doi\.org/", line)):
                continue
            if line.count(",") >= 5 and not re.search(r"[.!?;:]\s*$", line):
                continue
            if unformatted.startswith(("cmd**:", "cmd:")):
                continue
            prose = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", line)
            prose = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", prose)
            prose = re.sub(r"`+[^`]*`+|https?://\S+", "", prose)
            if (not _CJK.search(prose) and len(_LATIN.findall(prose)) >= 110
                    and len(re.findall(r"\b[A-Za-z]{2,}\b", prose)) >= 18):
                result[line] += 1
        return result
    return sum((candidates(en) & candidates(zh)).values())


def translation_qc_pair(root: Path, zh_rel: str, *,
                        links_advisory: bool = False, indexed_titles: dict | None = None) -> dict:
    """检查一篇中文译文与同名 `.en.md` 的机械不变量；只读，不写任何文件。"""
    zh_path = root / zh_rel
    try:
        fm, zh = read_body_doc(zh_path)
    except (ValueError, OSError) as exc:
        return {"path": zh_rel, "translator": "", "hard": [f"读不了译文：{exc}"], "warn": []}
    en_rel = str(Path(zh_rel).with_suffix(".en.md")).replace("\\", "/")
    en_path = root / en_rel
    if not en_path.exists():
        return {"path": zh_rel, "translator": fm.get("translator", ""),
                "skipped": "no_en", "hard": [], "warn": []}
    try:
        en_fm, en = read_body_doc(en_path)
    except (ValueError, OSError) as exc:
        return {"path": zh_rel, "translator": fm.get("translator", ""),
                "hard": [f"读不了英文源：{exc}"], "warn": []}

    hard: list[str] = []
    warn: list[str] = []
    expected = _body_original_title(root, zh_path, en_fm, indexed_titles)
    if expected and not _title_text(fm.get("original_title")):
        hard.append("译文缺少已知的 original_title")
    elif expected and fm.get("translator") in {"mt", "llm"} and _title_text(fm["original_title"]) != expected:
        hard.append("自动译文的 original_title 与原文不一致")
    hard.extend(_translation_code_issues(en, zh, en_fm.get("url", "")))
    hard.extend(_translation_inline_code_issues(en, zh))
    if fm.get("translator") == "llm" and not _whole_translation_complete(en, zh):
        hard.append("自动译文段落、结构、数字或模型权益与原文不对应")
    if fm.get("translator", "agent") == "agent" and not _agent_anchors_aligned(en, zh):
        hard.append("译文的模型 ID、费用、额度、行内代码或链接与原文错位")
    missing_images = _qc_image_targets(en) - _qc_image_targets(zh)
    if missing_images:
        warn.append(f"请复核 {sum(missing_images.values())} 张原图（译文可能缺图、替代文本括号未转义或使用了本地化图片）")
    missing_tables = _qc_table_shapes(en) - _qc_table_shapes(zh)
    if missing_tables:
        shapes = ", ".join(f"{cols} 列×{rows} 行" for cols, rows in list(missing_tables)[:3])
        warn.append(f"请复核 {sum(missing_tables.values())} 个原文表格的结构（{shapes}；可能被展平或缺行）")
    # A malformed nested absolute URL can be identical in both languages and
    # therefore pass ordinary link parity. flag it independently in the source
    # and translation; never guess which destination the author intended.
    for label, body in (("英文源", en), ("译文", zh)):
        if any(re.search(r"/\(https?:/(?!/)", target, flags=re.I)
               for target in _md_link_targets(body)):
            hard.append(f"{label}含错误嵌套的绝对链接地址")
    if fm.get("translator") == "agent":
        source_prose,target_prose=_qc_shared_author_prose(en,zh)
        source_prose,target_prose=_qc_shared_bibliography_prose(source_prose,target_prose)
        coverage_en, coverage_zh = _qc_shared_numeric_table_prose(source_prose, target_prose)
        source, target = _body_text_for_lang(coverage_en), _body_text_for_lang(coverage_zh)
        cjk = len(_CJK.findall(target))
        letters = cjk + len(_LATIN.findall(target))
        if len(_LATIN.findall(source)) >= 100:
            if not cjk and target.strip() == source.strip():
                hard.append("整篇英文正文原样复制，未见中文译文")
            elif cjk / max(letters, 1) < ZH_SOURCE_RATIO or len(target) < len(source) * 0.2:
                warn.append(f"请复核译文覆盖：汉字 {cjk}/{letters}，正文长度 {len(source)}→{len(target)}")
        copied = _qc_shared_untranslated_prose(source_prose, target_prose)
        if copied >= 2:
            warn.append(f"请复核 {copied} 段疑似原样复制的英文正文（排除代码、表格和明确引用）")
    if zh.count("\ufffd") > en.count("\ufffd"):
        hard.append(f"含 {zh.count(chr(0xfffd))} 个替换字符 U+FFFD")

    self_key = _qc_url_key(fm.get("url", ""))
    en_urls = [k for k in (_qc_url_key(u, self_key) for u in _md_link_targets(en)) if k]
    zh_urls = [k for k in (_qc_url_key(u, self_key) for u in _md_link_targets(zh)) if k]
    ec, zc = Counter(en_urls), Counter(zh_urls)
    extra, missing = zc - ec, ec - zc
    if extra:
        link_issues = warn if links_advisory else hard
        link_issues.append(f"译文多出 {sum(extra.values())} 条链接"
                           f"（{', '.join(list(extra)[:3])}；先核对是否站方新地址，英文源也会过时）")
    if missing:
        warn.append(f"英文源有 {sum(missing.values())} 条链接未出现在译文"
                    f"（{', '.join(list(missing)[:3])}）")
    return {"path": zh_rel, "translator": fm.get("translator", ""), "hard": hard, "warn": warn}


def translation_qc(root: Path, rel_paths: Iterable[str], *,
                   links_advisory: bool = False) -> dict:
    """对一批中文 `.md` 做只读 QC；返回汇总与逐文件问题。"""
    seen: set[str] = set()
    files: list[dict] = []
    skipped = 0
    by_translator: Counter = Counter()
    indexed_titles = _indexed_body_titles(root)
    for raw in rel_paths:
        rel = str(raw).replace("\\", "/")
        if not rel.endswith(".md") or rel.endswith(".en.md") or rel in seen:
            continue
        seen.add(rel)
        r = translation_qc_pair(root, rel, links_advisory=links_advisory,
                                indexed_titles=indexed_titles)
        if r.get("skipped"):
            skipped += 1
            continue
        files.append(r)
        by_translator[r.get("translator") or "?"] += 1
    return {
        "checked": len(files),
        "skipped": skipped,
        "by_translator": dict(by_translator),
        "hard": sum(len(r["hard"]) for r in files),
        "warn": sum(len(r["warn"]) for r in files),
        "files": files,
    }


def reconcile_translations(root: Path, bodies: dict) -> int:
    """从磁盘吸收非空且通过关键标识检查的译文。

    用于「子代理只写 .md、控制者单点写 ledger」的并发安全收口（避免多进程抢
    bodies.json）。translator 取该 .md frontmatter 里的值（缺省 agent）。
    """
    indexed_titles = _indexed_body_titles(root)
    n = 0
    for key, e in bodies.items():
        if e.get("en_status") != "ok" or e.get("zh_status") == "translated":
            continue
        rel = f"docs/articles/{key.split(chr(9))[0]}/{e['slug']}.md"
        p = root / rel
        if not p.exists():
            continue
        try:
            fm, body = read_body_doc(p)
        except (ValueError, OSError):
            continue
        if not _body_identity_matches(key, fm):
            continue
        if body.strip() and strip_page_furniture(body, fm.get("url") or key.split("\t", 1)[1]).strip():
            if fm.get("translator", "agent") == "agent":
                source = p.with_suffix(".en.md")
                try:
                    if source.is_file() and not _agent_anchors_aligned(read_body_doc(source)[1], body):
                        continue
                except (ValueError, OSError):
                    continue
            if fm.get("translator") != "native":
                _restore_translation_original_title(root, e, p, indexed_titles)
            e["zh_path"] = rel
            e["zh_status"] = "translated"
            e["translator"] = fm.get("translator", "agent")
            n += 1
    return n


class EmptyTranslationError(ValueError):
    """译文清洗后没有正文。"""


class TranslationAlignmentError(ValueError):
    """译文中的关键标识与原文不对应。"""


def mark_translated(root: Path, bodies: dict, *, key: str, zh_body_md: str,
                    translator: str, today: str, en_fm: dict | None = None,
                    indexed_titles: dict | None = None) -> None:
    """把已译好的中文正文落 `.md` 并更新 ledger（不含任何翻译逻辑）。"""
    e = bodies[key]
    vendor = key.split("\t", 1)[0]
    rel = f"docs/articles/{vendor}/{e['slug']}.md"
    # 中文侧落盘口统一洗家具：agent 精译、--ai-bodies、CI 的 --mt-bodies 都走这里，
    # 不然洗过一轮，第二天新稿又把站点页脚带回正文。sha 也在洗完之后算。
    # 传入条目 URL，让「同页锚点」那类永久链接图标能被坐实删掉。
    # 只收掉空白行的换行符，保留首尾围栏行上的缩进和尾随空格。
    zh_body_md = strip_page_furniture(zh_body_md, key.split("\t", 1)[1]).strip("\n")
    if not zh_body_md.strip():
        raise EmptyTranslationError("译文清洗后为空")
    zh_path = root / rel
    if en_fm is None or translator == "agent":
        en_path = root / e["en_path"] if e.get("en_path") else zh_path.with_suffix(".en.md")
        source_fm, source = read_body_doc(en_path) if en_path.is_file() else ({}, "")
        if translator == "agent" and source and not _agent_anchors_aligned(source, zh_body_md):
            raise TranslationAlignmentError("译文的模型 ID、费用、额度、行内代码或链接与原文错位")
        if en_fm is None:
            en_fm = source_fm
    original_title = _body_original_title(root, zh_path, en_fm, indexed_titles)
    if translator == "agent" and zh_path.is_file():
        # 升级译文时保留人工校定过的原题。--zh-file 也可以是尚无 frontmatter 的正文草稿。
        try:
            previous, _ = read_body_doc(zh_path)
        except ValueError:
            previous = {}
        original_title = _title_text(previous.get("original_title")) or original_title
    fm = {"vendor": vendor, "title": e.get("title", ""), "original_title": original_title,
          "url": key.split("\t", 1)[1], "date": e.get("date", ""), "lang": "zh", "captured": today,
          "extractor": "readability-v1", "translator": translator, "status": "translated",
          "body_sha": body_sha_of(zh_body_md)}
    write_body_doc(zh_path, fm, zh_body_md)
    e["zh_path"] = rel
    e["zh_status"] = "translated"
    e["translator"] = translator


# ---------------------------------------------------------------------------
# CI 增量翻译（--ai-bodies）：pending 英文正文 → LLM 中文 → .md（translator=llm）
# ---------------------------------------------------------------------------

#: 通用有限输入后端的默认字符上限。CI 的整篇 LLM 翻译显式使用 char_cap=0。
BODY_TRANSLATE_CHAR_CAP = 12_000

#: 正文单轮墙钟预算（秒，`--ai-bodies` / `--mt-bodies` 共用）：到点即停，剩余留 pending。
BODY_TRANSLATE_BUDGET_SECONDS = 900


class BodyBudgetExpired(Exception):
    """在正文篇或块之间检查到墙钟预算耗尽。"""


_FENCE_RE = re.compile(r"^\s*```(?:markdown|md|text)?\s*\n([\s\S]*?)\n```\s*$")
_LABEL_RE = re.compile(r"^\s*(译文|翻译|中文翻译|正文)\s*[:：]\s*")


def _clean_llm_translation(text: str, *, unwrap: bool = True) -> str:
    """剥掉模型偶发的整体 ``` 包裹与「译文：」前缀标签，拿到纯 markdown 正文。"""
    t = (text or "").strip()
    m = _FENCE_RE.match(t) if unwrap else None
    if m:
        t = m.group(1).strip()
    t = _LABEL_RE.sub("", t, count=1).strip()
    return t


def _translation_acceptable(en_body: str, zh: str) -> bool:
    """内容从严：非空、确为中文、不是原样照抄、长度不像拒答/截断。

    长度下限取「绝对 8 字」与「输入 15%」的较大者：8 字挡掉「无法翻译」这类
    一词拒答；15% 比例挡掉被 max_tokens 截断的残篇（中文比英文紧凑，正常译文
    远在 15% 之上）。宁可留 pending 让本地 agent 补，也不写进半篇。
    """
    if not zh:
        return False
    if zh.strip() == en_body.strip():
        return False                      # 没翻，原样吐回来
    if not _CJK.search(zh):
        return False
    if detect_source_lang(zh) != "zh":    # CJK 占比不足 = 多半是失败/夹生输出
        return False
    if len(zh) < max(8, int(len(en_body) * 0.15)):
        return False
    return True


_BODY_LIST_LINE_RE = re.compile(r"^[ \t]*(?:[-+*]|\d{1,9}[.)])[ \t]+")


def _body_blocks(body: str) -> list[str]:
    """在围栏外的空行切段，保留相连的列表、引用和缩进续行。"""
    lines = body.split("\n")
    fenced, _ = _fence_mask(lines)
    blocks: list[str] = []
    cur: list[str] = []
    blanks: list[str] = []
    for i, line in enumerate(lines):
        if i not in fenced and not line.strip():
            blanks.append(line)
        else:
            if blanks and cur:
                previous = cur[-1].lstrip()
                continuation = (line.startswith((" ", "\t"))
                                or (line.startswith(">") and previous.startswith(">"))
                                or (_BODY_LIST_LINE_RE.match(line)
                                    and _BODY_LIST_LINE_RE.match(previous)))
                if continuation:
                    cur.extend(blanks)
                else:
                    blocks.append("\n".join(cur))
                    cur = []
            blanks.clear()
            cur.append(line)
    if cur:
        blocks.append("\n".join(cur))
    return blocks


def _split_body_chunks(body: str, chunk_chars: int) -> list[str]:
    """按段落 / 围栏边界把长文切成 ≤ chunk_chars 的块（顺序不变、围栏不跨块）。

    块之间用空行拼回（"\n\n".join），拼回后与原文段落语义一致。单个段落超过
    chunk_chars 时自成一块：它要么超长表格要么超长列表，硬切只会让两边都读不懂，
    交给调用方按「切不动」处理（留 pending），不在这里切坏。
    """
    chunks: list[str] = []
    cur: list[str] = []
    size = 0
    blocks = _body_blocks(body)
    for block in blocks:
        add = len(block) + (2 if cur else 0)
        if cur and size + add > chunk_chars:
            chunks.append("\n\n".join(cur))
            cur, size = [block], len(block)
        else:
            cur.append(block)
            size += add
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def _body_parts(body: str) -> tuple[str, list[str], Counter[tuple[str, str]]]:
    """提取可译文字、围栏原文以及需保留的行内结构。"""
    from provider_profiles import _BODY_TOKEN_LEAK_RE, _protect_body_inline

    lines = body.split("\n")
    fenced, _ = _fence_mask(lines)
    prose, protected = _protect_body_inline(
        "\n".join(line if i not in fenced else "" for i, line in enumerate(lines)))
    return (_BODY_TOKEN_LEAK_RE.sub("", prose).strip(),
            [lines[i] for i in sorted(fenced)], Counter(protected))


def _body_part_acceptable(source_parts: tuple[str, list[str], Counter[tuple[str, str]]], zh: str) -> bool:
    en_prose, en_code, en_inline = source_parts
    zh_prose, zh_code, zh_inline = _body_parts(zh)
    return ("\ufffd" not in zh and en_code == zh_code and en_inline == zh_inline
            and zh_prose != en_prose and detect_source_lang(zh_prose) == "zh"
            and len(zh_prose) >= max(1, int(len(en_prose) * 0.15)))


def _translation_heading_levels(body: str) -> list[int]:
    """Detect missing or added Markdown headings without comparing translated text."""
    return [len(m.group(1)) for line in _qc_without_code(body).splitlines()
            if (m := re.match(r"^ {0,3}(#{1,6})[ \t]+\S", line))]


# Ranking metrics such as top-1 / Top 1 are ordinary numeric prose.
# Inline code remains literal regardless of this distinction.
_VERSIONED_NAME = re.compile(
    r"(?<![a-z0-9_-])(?!(?:top|rank)-\d+(?![a-z0-9]|[.-][a-z0-9]))"
    r"[a-z][a-z0-9]*(?:-[a-z]+)*-v?\d[a-z0-9]*(?:[.-][a-z0-9]+)*", re.I)


def _translation_units(body: str) -> list[tuple[str, Counter]]:
    """Alignment checks only. The model still receives a single unmodified article."""
    from provider_profiles import _BODY_TOKEN_LEAK_RE, _protect_body_inline

    lines = body.split("\n")
    fenced, _ = _fence_mask(lines)
    prose = "\n".join(line if i not in fenced else "" for i, line in enumerate(lines))
    # Blank lines delimit paragraphs. Contiguous list items and table rows
    # need their own boundaries, while soft line wraps can vary by language.
    units = []
    for block in re.split(r"\n[ \t]*\n+|\n(?=[ \t]*(?:[-+*][ \t]+|\d+[.)][ \t]+|\||#{1,6}[ \t]+))", prose):
        if not block.strip():
            continue
        masked, protected = _protect_body_inline(block)
        text = _BODY_TOKEN_LEAK_RE.sub("", masked).strip()
        anchors = Counter((kind, value) for kind, value in protected if kind != "html")
        anchors.update(("id", value.lower()) for value in _VERSIONED_NAME.findall(text))
        if text or anchors:
            units.append((text, anchors))
    return units


def _model_offers_aligned(source: str, translated: str) -> bool:
    """Compare unambiguous assertions, not the order of models in a sentence."""
    if not _VERSIONED_NAME.search(source):
        return True
    from ops.recurring import model_offer_facts
    from provider_profiles import _BODY_INLINE_RE

    def facts(body):
        lines = body.splitlines()
        fenced, _ = _fence_mask(lines)
        prose = "\n".join(line for i, line in enumerate(lines) if i not in fenced)
        # Keep visible labels and inline model literals. A filename or URL
        # parameter next to a price is not a model mentioned by the author.
        prose = _BODY_INLINE_RE.sub(
            lambda m: " " if m["target"] or m["autolink"] or m["url"] or m["html"] else m[0], prose)
        return model_offer_facts(prose, _VERSIONED_NAME)

    original, output = facts(source), facts(translated)
    # Compare the same dimension. Reflow can put prices and request counts
    # in different clauses, and a model may have several pricing tiers.
    for key in original.keys() & output.keys():
        expected, actual = original[key], output[key]
        if expected.isdisjoint(actual) or (len(expected) == len(actual) and expected != actual):
            return False
    return True


def _agent_anchors_aligned(source: str, translated: str) -> bool:
    """Allow editorial reflow while checking identifier loss and inversion."""
    if not _model_offers_aligned(source, translated):
        return False

    def groups(body):
        literals, units, identifiers = set(), [], []
        for text, anchors in _translation_units(body):
            group = []
            for kind, value in anchors.elements():
                # Markdown styling can change during human review.
                literal = value.strip("\x60")
                if kind == "code" and _VERSIONED_NAME.fullmatch(literal):
                    kind, value = "id", literal.lower()
                    literals.add(value)
                # Prose, captions and references can move as a whole. Compare
                # link destinations in tables and link-only list items.
                if kind in {"code", "id"} or (kind == "link" and (
                        text.startswith("|") or re.fullmatch(r"(?:[-+*]|\d+[.)])\s+\[.*\]\(\)", text))):
                    group.append((kind, value))
            if group:
                units.append(group)
                ids = Counter(value for kind, value in group if kind == "id")
                if ids:
                    identifiers.append((text, ids))
        return units, identifiers, literals

    original, left, literal_ids = groups(source)
    output, right, _ = groups(translated)
    before = Counter(v for _, row in left for v in row.elements())
    after = Counter(v for _, row in right for v in row.elements())
    # A shared introduction or recap can make all occurrence ranges
    # overlap. Check permutations of the individual model-bearing rows
    # before falling back to the more permissive reflow check below.
    if before == after and len(left) == len(right):
        source_rows = [frozenset(row.items()) for _, row in left]
        target_rows = [frozenset(row.items()) for _, row in right]
        if source_rows != target_rows and Counter(source_rows) == Counter(target_rows):
            # A split and a merge can permute paragraph shapes while every
            # identifier still appears in its original reading order.
            # Read the text directly. Counter.elements() groups repeats and
            # the masking step processes inline code before prose.
            def reading_order(body):
                return [name.lower() for name in _VERSIONED_NAME.findall(body) if name.lower() in before]
            if reading_order(source) != reading_order(translated):
                return False
    missing = before.keys() - after.keys()
    # A literal may acquire its full namespace (e.g. a region prefix).
    # Changing Markdown emphasis or omitting a repeated mention is fine.
    for lost in missing & literal_ids:
        if not any(name.endswith("-" + lost) for name in before.keys() & after.keys()):
            return False
    # For prose, compare versioned names in corresponding identifier-bearing
    # units. Ignore translated suffixes (GPT-4-based) and ambiguous reflow.
    surplus = after - before
    if missing and surplus and len(left) == len(right):
        for (text, src), (_, dst) in zip(left, right):
            removed, added = src - dst, dst - src
            if len(removed) != 1 or len(added) != 1:
                continue
            old, new = next(iter(removed)), next(iter(added))
            if old not in missing or new not in surplus:
                continue
            if (old in new or new in old) and re.findall(r"\d+", old) == re.findall(r"\d+", new):
                continue
            # Plain size labels such as a parameter count in billions are
            # ambiguous within one family. Code literals were checked above.
            if (old.split("-")[0] == new.split("-")[0]
                    and all(re.search(r"\d+[bmk]$", name) for name in (old, new))
                    and not re.search(r"\b(?:free|paid|pricing|costs?|subscription)\b", text, re.I)):
                continue
            return False

    # A definite inversion means all mentions of A precede B in the source,
    # but every B precedes every A in the translation.
    end = {a: i for i, group in enumerate(original) for a in group}
    first, last = {}, {}
    for i, group in enumerate(output):
        for anchor in group:
            first.setdefault(anchor, i)
            last[anchor] = i
    completed, seen = {}, set()
    for i, group in enumerate(original):
        for anchor in group:
            if anchor not in seen and anchor in last and last[anchor] < completed.get(anchor[0], -1):
                return False
            seen.add(anchor)
        for anchor in group:
            if end[anchor] == i and anchor in first:
                kind = anchor[0]
                completed[kind] = max(first[anchor], completed.get(kind, -1))
    return True


def _whole_translation_complete(source: str, translated: str) -> bool:
    if (not _model_offers_aligned(source, translated)
            or _translation_heading_levels(source) != _translation_heading_levels(translated)
            or _qc_table_shapes(source) != _qc_table_shapes(translated)):
        return False
    original, output = _translation_units(source), _translation_units(translated)
    if len(original) != len(output):
        return False

    def numbers(text):
        # Allow word-order changes within each paragraph but preserve multiplicity.
        # Anchor the month to a date so that an ordinary "may" stays prose.
        text = re.sub(r"(?<![\w.-])(\d{1,2})(?:st|nd|rd|th)?\s+(" + _MONTHS + r")\b(?=\.?,?\s+\d{4}\b)",
                      lambda m: f"{m[1]} {_MONTH_EN[m[2][:3].lower()]}", text, flags=re.I)
        text = re.sub(r"\b" + _MONTHS + r"(?=\.?\s+(?:\d{1,2}|[12]\d{3})\b)",
                      lambda m: str(_MONTH_EN[m[0][:3].lower()]), text, flags=re.I)
        return Counter(re.findall(r"\d+(?:[.,]\d+)*%?", text.replace("％", "%")))

    seen = {}
    for (en, en_anchors), (zh, zh_anchors) in zip(original, output):
        if en_anchors != zh_anchors or numbers(en) != numbers(zh):
            return False
        # Short instructions often occupy a single list item. Leave product
        # names and table labels alone, and allow repeated identical sources.
        source_text = re.sub(r"^(?:[-+*]|\d+[.)])\s+", "", en)
        target_text = re.sub(r"^(?:[-+*]|\d+[.)])\s+", "", zh)
        words = re.findall(r"[A-Za-z]+", source_text)
        short_prose = len(words) >= 3 and any(w.islower() for w in words)
        if (len(en) >= 100 or short_prose) and _LATIN.search(en):
            if source_text == target_text and not _CJK.search(en):
                return False
            if seen.setdefault((target_text, frozenset(zh_anchors.items())), source_text) != source_text:
                return False
        if len(en) >= 100 and _LATIN.search(en):
            if len(zh) < len(en) * 0.2:
                return False
            # Long prose may have no paragraph breaks or figures. Flag a large
            # loss of sentence boundaries even if the response ended normally.
            sentences = len(re.findall(r"[.!?]+(?=\s|$)", en))
            if sentences >= 6 and len(re.findall(r"[。！？!?]+|\.(?=\s|$)", zh)) * 2 <= sentences:
                return False
    return True


def translate_bodies_llm(root: Path, bodies: dict, translate: Callable, *,
                         today: str, limit: int = 0, save: Callable = None,
                         flush_every: int = 10,
                         char_cap: int = BODY_TRANSLATE_CHAR_CAP,
                         chunk_chars: int = 0, chunk_max: int = 0,
                         budget_seconds: float = 0.0,
                         translator: str = "llm",
                         stats: dict = None, only_keys: set[str] | None = None) -> int:
    """把待译英文正文逐篇交 `translate(title, en_body)->中文markdown`，落 `.md`。

    幂等：只动 `pending_translation_keys`（英文 ok 且未 translated）；已译的绝不重译。
    `limit`（>0）封顶本次最多开译几篇。`budget_seconds`（>0）给整轮设墙钟截止：
    在篇与块之间检查，到点即停。char_cap=0 表示整篇请求，不设本地字符阈值，保留结构校验。
    有限输入后端超过 char_cap 时才可按 chunk_chars 分块。
    不产半成品：正文取不到 / 超长 / 调用抛错 / 任一块失败 / 输出校验不过，整篇留 pending，
    绝不写残篇。给定 `save` 时每 `flush_every` 篇落一次 ledger（中断也保住已完成项）。
    返回本轮新译篇数。

    `stats`（传入一个 dict 即被填充）记录每篇的归类，专治「批量译了 0 篇却看不出为什么」：
    translated / over_cap / no_en / errored / rejected / deferred / chunked（分块成稿）/
    budget（墙钟预算不足的篇数）+ errors 前几条异常样本。failed_keys 只列翻译失败或
    服务不可用的项，因时间或篇数推迟的项留给下轮模型翻译。
    """

    from ai_review import AiReviewAbort

    keys = pending_translation_keys(bodies)
    if only_keys is not None:
        keys = [key for key in keys if key in only_keys]
    indexed_titles = _indexed_body_titles(root) if keys else {}
    done = 0
    attempted = 0
    st = stats
    if st is not None:
        st.update({"considered": len(keys), "translated": 0, "over_cap": 0,
                   "no_en": 0, "rejected": 0, "errored": 0, "deferred": 0,
                   "chunked": 0, "budget": 0, "errors": [], "failed_keys": []})
    deadline = (time.monotonic() + budget_seconds
                if budget_seconds > 0 else None)
    whole_article = char_cap == 0
    allow_chunks = not whole_article and chunk_chars > 0
    strict_structure = whole_article or allow_chunks
    for idx, key in enumerate(keys):
        if deadline is not None and time.monotonic() >= deadline:
            if st is not None:
                st["budget"] += len(keys) - idx
            break
        e = bodies[key]
        en_path = root / e.get("en_path", "")
        if not e.get("en_path") or not en_path.exists():
            if st is not None:
                st["no_en"] += 1
            continue
        try:
            en_fm, en_body = read_body_doc(en_path)
        except (ValueError, OSError):
            if st is not None:
                st["no_en"] += 1
            continue
        if not en_body.strip():
            if st is not None:
                st["no_en"] += 1
            continue
        chunks = [en_body]
        if not whole_article and len(en_body) > char_cap:
            if not allow_chunks:
                if st is not None:
                    st["over_cap"] += 1    # 不分块后端：超长留 pending，交机翻/本地 agent
                continue
            chunks = _split_body_chunks(en_body, chunk_chars)
            if (len(chunks) < 2 or any(len(chunk) > chunk_chars for chunk in chunks)
                    or (chunk_max > 0 and len(chunks) > chunk_max)):
                if st is not None:
                    st["over_cap"] += 1
                    st["failed_keys"].append(key)  # 无法安全分块，不能让长文永久卡在队列中
                continue
        if limit and limit > 0 and attempted >= limit:
            if st is not None:
                st["deferred"] += 1        # 本轮篇数预算已用尽，下次再译
            continue
        attempted += 1                     # limit 封的是「实际开译的篇数」，超长项不占
        title = en_fm.get("title") or e.get("title", "")
        parts: list[str] = []
        try:
            for chunk in chunks:
                if deadline is not None and time.monotonic() >= deadline:
                    raise BodyBudgetExpired("正文墙钟预算耗尽")
                source_parts = _body_parts(chunk) if strict_structure else None
                if source_parts is not None and not (_LATIN.search(source_parts[0])
                                                      or _CJK.search(source_parts[0])):
                    parts.append(chunk)
                    continue
                raw = translate(title, chunk)
                if translator == "mt":
                    zh_part = raw or ""
                else:
                    zh_part = _clean_llm_translation(
                        raw, unwrap=not (strict_structure and _MARKDOWN_FENCE_RE.match(chunk.split("\n", 1)[0])))
                if strict_structure and not _body_part_acceptable(source_parts, zh_part):
                    break
                parts.append(zh_part)
            if allow_chunks and deadline is not None and time.monotonic() >= deadline:
                raise BodyBudgetExpired("正文墙钟预算耗尽")
        except BodyBudgetExpired:
            if st is not None:
                st["budget"] += len(keys) - idx
            break
        except AiReviewAbort as exc:
            if st is not None:
                st["errored"] += 1
                st["errors"].append(f"停止本轮模型翻译：{exc}")
                st["failed_keys"].extend(keys[idx:])
            break
        except Exception as exc:       # 单篇失败，继续处理下一篇
            if st is not None:
                st["errored"] += 1
                st["failed_keys"].append(key)
                if len(st["errors"]) < 3:
                    st["errors"].append(f"{type(exc).__name__}: {str(exc)[:180]}")
            continue
        zh = "\n\n".join(parts)
        if whole_article:
            zh = strip_page_furniture(zh, key.partition("\t")[2]).strip("\n")
        accepted = (bool(parts) and len(parts) == len(chunks) and zh != "\n\n".join(chunks)
                    if strict_structure else _translation_acceptable(en_body, zh))
        if (not accepted or _translation_code_issues(en_body, zh, en_fm.get("url", ""))
                or (whole_article and not _whole_translation_complete(en_body, zh))):
            if st is not None:
                st["rejected"] += 1
                st["failed_keys"].append(key)
            continue                       # 校验不过：宁缺毋残
        try:
            mark_translated(root, bodies, key=key, zh_body_md=zh, translator=translator,
                            today=today, en_fm=en_fm, indexed_titles=indexed_titles)
        except EmptyTranslationError:
            if st is not None:
                st["rejected"] += 1
                st["failed_keys"].append(key)
            continue
        done += 1
        if st is not None:
            st["translated"] += 1
            if len(chunks) > 1:
                st["chunked"] += 1
        if save is not None and done % flush_every == 0:
            save(bodies)
    return done
