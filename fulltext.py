"""全文语料库（article bodies + bilingual storage）的独立模块。

与 `crawler_llm_intel` 解耦：本模块**不 import** 主爬取器（避免循环），
所有外部依赖（HTTP 抓取 `fetch(url) -> (html, ok, status, final_url)`、
LLM 翻译 `call_llm(prompt) -> str`）由调用方注入。CI 只走「增量、requests-only」，
本地回充可用 `--allow-browser` 兜底 SPA/反爬。

语料身份和维护流程见 CONTRIBUTING.md「正文与翻译」。
"""
from __future__ import annotations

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
        lines.append(f"{k}: {v}")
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
    r"\[\s*(?:返回文章(?:列表)?|返回博客|返回新闻(?:中心)?|返回首页|"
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
    r"\s*(?:to comment|(?:以|来|后(?:可)?|即可)?\s*(?:发表)?评论)[。.]?", re.I)
_HF_UPLOAD_IMAGE_RE = re.compile(
    r"(?:Tap or paste here to upload images|Click or paste here to upload images|"
    r"(?:点击|点按)或(?:在此)?粘贴(?:此处)?(?:以)?(?:即可)?上传(?:图片|图像))[。.]?", re.I)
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
_HF_AUTHOR_RELATED_LABELS = {"More from this author"}
_HF_COMMUNITY_LABELS = {"### Community", "### 社区"}
_HF_RELATED_TAG = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*|研究|指南|音频", re.I)
_HF_RELATED_DATE = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r" (?:[1-9]|[12][0-9]|3[01]), 20[0-9]{2}"
    r"|20[0-9]{2}\s*年\s*(?:[1-9]|1[0-2])\s*月\s*(?:[1-9]|[12][0-9]|3[01])\s*日")
_HF_RELATED_AVATAR = re.compile(
    r"- !\[\]\(https://(?:cdn-avatars\.huggingface\.co/|huggingface\.co/avatars/)[^)\s]+\)")
_HF_RELATED_ENTITY = re.compile(
    r"## (?:(?:Models|Datasets|Spaces|Papers|Collections) mentioned in this article"
    r"|本文(?:提到|提及)的\s*(?:模型|数据集|Spaces?|论文|合集))\s+[1-9][0-9]*")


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
    for j, line in enumerate(text):
        if _hf_login_matches(line, page_path):
            drop[visible[j]] = "R17"
            explicit_controls.add(j)
            end = j
            if j and _HF_UPLOAD_IMAGE_RE.fullmatch(text[j - 1]):
                end -= 1
                drop[visible[end]] = "R17"
            # 表单说明在有些快照里拆成三行，逐段合起来仍需完整匹配模板。
            for start in range(end - 1, max(-1, end - 4), -1):
                if _HF_UPLOAD_MEDIA_RE.fullmatch(" ".join(text[start:end])):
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
    comm_pos = next((j for j, ln in enumerate(text) if ln in _HF_COMMUNITY_LABELS), None)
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
        entity = re.compile(r"## (?:Models|Datasets|Spaces) mentioned in this article [1-9][0-9]*")
        end = len(text)
        while end and entity.fullmatch(text[end - 1]):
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
        skip = self.stack[-1].skip or tag in _DROP_TAGS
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
        if self._in_title:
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
        if not self.stack[-1].skip and data:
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
    alt = node.attrs.get("alt") or ""
    return f"![{alt}]({src})" if src or alt else ""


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
            parts.append(f"**{inner}**" if inner.strip() else inner)
        elif ch.tag in ("em", "i"):
            parts.append(f"*{inner}*" if inner.strip() else inner)
        elif ch.tag == "code":
            parts.append(f"`{inner}`" if inner.strip() else inner)
        elif ch.tag == "a":
            href = ch.attrs.get("href", "")
            # Named anchors can be labels, not hyperlinks; an empty target is not clickable.
            parts.append(f"[{inner}]({href})" if href.strip() and inner.strip() else inner)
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
            for r in range(i, i + down):
                for c in range(col, col + wide):
                    grid[r, c] = value if c == col else ""
            col += wide
    width = 1 + max((c for _, c in grid), default=-1)
    return [[grid.get((i, c), "") for c in range(width)] for i in range(len(source))]


def _table_to_md(tbl, *, inline_render=None) -> str:
    """把 <table> 渲染为 Markdown 管道表（首行作表头；带官方试听的表格保留跨行分组）。"""
    source_rows = [
        [td for td in tr.children if isinstance(td, _Node) and td.tag in ("td", "th") and not td.skip]
        for tr in _iter_nodes(tbl) if tr.tag == "tr"
    ]
    source_rows = [row for row in source_rows if row]
    has_sample = False

    def render_inline(node):
        nonlocal has_sample
        fragment = inline_render(node)
        has_sample = has_sample or fragment is not None
        return fragment

    render = render_inline if inline_render is not None else None
    rows = [[_inline(td, inline_render=render).strip().replace("\n", " ") for td in row]
            for row in source_rows]
    if has_sample:
        # The sample tables contain grouped rows: align recordings with their headers.
        # Leave the existing layout of other tables alone.
        rows = _expand_sample_table(source_rows, rows)
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    esc = lambda c: c.replace("|", "\\|")
    lines = ["| " + " | ".join(esc(c) for c in rows[0]) + " |",
             "| " + " | ".join("---" for _ in rows[0]) + " |"]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows[1:]]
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
        return " ".join("$%s$" % t for t in texes)
    maths = [node] if node.tag == "math" else [c for c in _iter_nodes(node) if c.tag == "math"]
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


def _modular_code_parts(node) -> tuple[str, str, str] | None:
    """Read the separate language label and code content of Modular's Webflow component."""
    def tokens(ch):
        return set((ch.attrs.get("class") or "").split())

    if node.tag != "div" or "code-container" not in tokens(node):
        return None
    children = [ch for ch in node.children if isinstance(ch, _Node)]
    labels = [ch for ch in children if ch.tag == "span" and "label" in tokens(ch)]
    code = [ch for ch in children if ch.tag == "div" and "code" in tokens(ch)]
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
    text = _text_of(code[0]).strip("\n")
    return (marker, lang, text) if text.strip() else None


def _modular_code_widget(node) -> str | None:
    parts = _modular_code_parts(node)
    return _fenced_code(parts[2], parts[1]) if parts else None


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
            txt = _inline(ch).strip()
            if txt:
                out.append(txt)
        elif (ch.tag in ("img", "picture") or
              (ch.tag == "a" and not _has_struct_block(ch)
               and any(n.tag == "img" for n in _iter_nodes(ch)))):
            # As a direct child of a figure these nodes are not visited via a <p>.
            txt = (_image_md(ch) if ch.tag == "img" else _inline(ch)).strip()
            if ch.tag == "a" and txt and ch.attrs.get("href"):
                txt = f"[{txt}]({ch.attrs['href']})"
            if txt:
                out.append(txt)
        elif ch.tag == "table":
            tmd = _table_to_md(ch, inline_render=table_inline)
            if tmd:
                out.append(tmd)
        elif ch.tag in ("ul", "ol"):
            items = []
            for li in ch.children:
                if isinstance(li, _Node) and li.tag == "li":
                    t = _inline(li).strip()
                    if t:
                        items.append(f"- {t}")
            if items:
                out.append("\n".join(items))
        elif ch.tag == "blockquote":
            t = _text_of(ch).strip()
            if t:
                out.append("\n".join(f"> {ln}" for ln in t.splitlines()))
        elif ch.tag == "pre":
            t = _text_of(ch).strip("\n")
            if t.strip():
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
            n.attrs["href"] = urljoin(base_url, href)
        elif n.tag == "img":
            for attr in ("src", "data-src"):
                if n.attrs.get(attr):
                    n.attrs[attr] = urljoin(base_url, n.attrs[attr])


def _hf_author_video(root, base_url: str) -> None:
    """Preserve first-party blog demo videos as links, not active embeds or fragments."""
    def media_url(video):
        children = [x for x in video.children if not isinstance(x, str) or x.strip()]
        if video.attrs.get("src") and not children:
            src = video.attrs["src"]
        elif not video.attrs.get("src") and len(children) == 1 and isinstance(children[0], _Node):
            node = children[0]
            if node.tag != "source":
                return None
            src = node.attrs.get("src", "")
        else:
            return None
        if not src or re.search(r"[()\\\s<>]", src):
            return None
        try:
            res = urlsplit(urljoin(base_url, src))
        except ValueError:
            return None
        if res.scheme != "https" or not res.path.lower().endswith((".mp4", ".webm", ".mov")):
            return None
        if res.netloc == "huggingface.co" and re.match(r"^/(spaces|datasets)/[^/]+/.+/resolve/", res.path):
            return res.geturl()
        if res.netloc == "cdn-uploads.huggingface.co" and res.path.startswith("/production/uploads/"):
            return res.geturl()
        return None

    converted = set()

    def walk(node):
        for i, child in enumerate(node.children):
            if not isinstance(child, _Node) or child.skip:
                continue
            if child.tag == "video":
                if url := media_url(child):
                    link = _Node("a", {"href": url})
                    link.children = ["Watch video"]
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


def _skip_hf_html_widgets(root, page_path: str) -> None:
    """Hugging Face 文章模板的投票组件、作者卡片、评论登录提示与文件上传控件。"""
    for node in _iter_nodes(root):
        if node.skip:
            continue
        classes = (node.attrs.get("class") or "").split()
        target = node.attrs.get("data-target")
        if (node.tag == "div" and target == "UpvoteControl"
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
    for figure in nodes:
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
        link = _Node("a", {"href": url})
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


def extract_article_markdown(html: str, base_url: str) -> dict:
    """返回 {title, byline, date, markdown, reason}。reason="" 表示成功。"""
    html = html or ""
    tree = _TreeBuilder()
    try:
        tree.feed(html)
    except Exception:
        pass
    root = tree.root
    _absolutize(root, base_url)
    page = urlsplit(base_url)
    if page.hostname == "openai.com":
        from ops.openai_article_media import normalize_openai_media
        normalize_openai_media(root, base_url, iter_nodes=_iter_nodes, text_of=_text_of, node_type=_Node)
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
    if hero_date is not None:
        date, date_aliases = hero_date, (hero_date,) if hero_date else ()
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
    if page.hostname == "huggingface.co" and page.path.startswith(("/blog/", "/papers/")):
        _skip_hf_html_widgets(root, page.path)
        if page.path.startswith("/blog/"):
            _hf_author_video(root, base_url)

    def _fail(reason):
        return {"title": title, "byline": byline, "date": date, "markdown": "", "reason": reason}

    if _groq_commit(page):
        markdown = _groq_commit_markdown(tree.github_payload, f"https://github.com{page.path}")
        if not markdown:
            return _fail("blocked" if _BLOCKED_RE.search(title) else "empty")
        return {"title": title, "byline": byline, "date": date,
            "date_aliases": date_aliases or ((date,) if date else ()),
            "markdown": markdown, "reason": ""}

    main = _find_main(root)
    blocks: list = []
    block_render = table_inline = None
    if page.hostname == "qwen.ai" and page.path.rstrip("/") == "/blog":
        block_render = lambda n: _qwen_chroma_code(n) if n.tag == "pre" else _qwen_blog_widget(n)
        table_inline = _qwen_table_audio
    elif page.hostname in {"www.modular.com", "modular.com"} and page.path.startswith("/blog/"):
        block_render = _modular_code_widget
    _blocks(main, blocks, block_render=block_render, table_inline=table_inline)
    markdown = "\n\n".join(blocks).strip()
    if (not date and page.hostname == "mimo.mi.com"
            and page.path.startswith("/docs/zh-CN/news/latest/")):
        # Chinese press-release template: title, optional bold subtitle,
        # then an explicit leading announcement dateline. A later event date
        # or a date in a heading is not a publication date.
        prose = next((b.strip() for b in blocks if b.strip()
                      and not b.strip().startswith("#")
                      and not re.fullmatch(r"\*\*[^\n]+\*\*", b.strip())), "")
        if m := re.match(r"^\*\*(20\d{2})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日[，,]\*\*[^\n]{0,150}宣布", prose):
            y, month, day = (int(x) for x in m.groups())
            date = _publication_day(f"{y:04d}-{month:02d}-{day:02d}")
    if page.hostname == "cohere.com" and page.path.startswith("/blog/"):
        from ops.cohere_archive_cards import compact_footer
        if footer := compact_footer(markdown, lang="en"):
            markdown = footer.body

    # 硬失败判定（抓不到不猜）：反爬 > 付费墙 > SPA 壳 > 正文过短
    # 正常安全文章的示例日志也会写 Access Denied，脚本里也可能有同名字符串。
    # 用页面标题或短正文识别验证页，不能在整份 HTML 中搜到词就拒收全文。
    if (_BLOCKED_RE.search(title)
            or (len(markdown) < _STUB_BODY_CHARS and _BLOCKED_RE.search(markdown))):
        return _fail("blocked")
    # 付费墙指纹要「措辞 + 短正文」一起看：光有措辞会吃掉正文里正常提到订阅/登录的句子。
    # 闸门保持 `_STUB_BODY_CHARS`（400），不为单页调高 —— 理由见该常量注释。
    if _PAYWALL_RE.search(html) and len(markdown) < _STUB_BODY_CHARS:
        return _fail("paywall")
    if len(markdown) < _MIN_BODY_CHARS:
        if _SPA_SHELL_RE.search(html):
            return _fail("scaffold")
        return _fail("empty")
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
    prose = "\n".join(line for i, line in enumerate(lines) if i not in fenced)
    return re.sub(r"https?://\S+", " ", prose)


def detect_source_lang(md: str) -> str:
    """返回 'zh' 或 'en'：CJK/(CJK+拉丁) ≥ ZH_SOURCE_RATIO 判中文原生。"""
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
    parts = [p for p in (sec, "\n".join(header), lines[row]) if p]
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
    """Mintlify 文档站 `.md` 端点：日期标题写成
    `## January 8, 2026  {% id="01-08-2026" %}`，锚点 id 在标题行的属性里
    （HTML 版没有这一串）。按 id 精确圈出该分节，终点是下一个同级或更浅的标题。

    条件极窄：必须同时命中「markdown 标题行」与「完全相同的 id」，所以只对这类
    `.md` 文档生效，不改变任何既有源的结果。实测 aistudio changelog.md 里
    105/105 个台账锚点都能命中。
    """
    if not frag:
        return ""
    needle = re.compile(r"""\{%\s*id=["']""" + re.escape(frag) + r"""["']\s*%\}""")
    for m in re.finditer(r"(?m)^(#{1,6})[^\n]*$", md):
        if not needle.search(m.group(0)):
            continue
        level = len(m.group(1))
        tail = md[m.end():]
        nxt = re.search(r"(?m)^#{1,%d}[ \t]" % level, tail)
        end = m.end() + (nxt.start() if nxt else len(tail))
        section = md[m.start():end].strip()
        # id 是文档站的模板属性、不是正文，切完顺手洗掉（只删这一串，不动标题文字）。
        return re.sub(r"""\{%\s*id=["'][^"']+["']\s*%\}""", "", section).strip()
    return ""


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
                 limit: int = 0) -> int:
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
        if refetch is not None and ok and ex["reason"]:
            h2, ok2, _s2, f2 = refetch(url)
            if ok2:
                ex2 = extract_article_markdown(h2 or "", f2 or url)
                if not ex2["reason"] and len(ex2["markdown"]) > len(ex["markdown"]):
                    ex, ok, final = ex2, ok2, f2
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
        en_status = "ok" if ex["reason"] == "" and ok else status_for_reason(ex["reason"] or "empty")
        # 单页变更日志（MiniMax 发布说明、Kimi 发布记录）：抓回来的永远是**整页**，
        # 按 fragment 切成「这一条」的段落。顺序不能换 —— 必须先切片再判目录页：
        # 整页本身就是个目录，先判会把其中 N 条真条目统统判成 index_page、正文留空
        # （实测 MiniMax 发布说明 21 条条目因此共用一份整页正文）。
        frag = anchor_fragment(url)
        shrank = True
        page_md = ex["markdown"]      # 切片前的整页，留给中文判定用（见下方 src_lang）
        if en_status == "ok" and frag:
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
        publication_day = listed_day if frag else (official_day or listed_day)
        body = strip_page_furniture(ex["markdown"], norm) if en_status == "ok" else ""
        if en_status == "ok" and not body.strip():
            en_status = "fetch_failed"
            body = ""
        if on_result is not None:
            on_result(url, en_status)
        # Only a successful, same-identity direct article can provide evidence
        # for the unpublished archive date. Changelog slices and redirects
        # may contain a different publication date; never promote those.
        if (on_publication_date is not None and en_status == "ok" and not frag
                and official_day and normalize_url(final or url) == norm):
            on_publication_date(key, official_day)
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
                             or (page_lang == "zh" and _CJK.search(ex["markdown"])))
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
                           "title": r.get("title", ""), "date": r.get("date", ""),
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
                       "title": r.get("title", ""), "date": r.get("date", ""),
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
    if fm.get("translator") == "agent":
        source, target = _body_text_for_lang(en), _body_text_for_lang(zh)
        cjk = len(_CJK.findall(target))
        letters = cjk + len(_LATIN.findall(target))
        if len(_LATIN.findall(source)) >= 100:
            if not cjk and target.strip() == source.strip():
                hard.append("整篇英文正文原样复制，未见中文译文")
            elif cjk / max(letters, 1) < ZH_SOURCE_RATIO or len(target) < len(source) * 0.2:
                warn.append(f"请复核译文覆盖：汉字 {cjk}/{letters}，正文长度 {len(source)}→{len(target)}")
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
    """从磁盘吸收译文：某英文源若已有非空 `<slug>.md`，就把 ledger 标 translated。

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
            if fm.get("translator") != "native":
                _restore_translation_original_title(root, e, p, indexed_titles)
            e["zh_path"] = rel
            e["zh_status"] = "translated"
            e["translator"] = fm.get("translator", "agent")
            n += 1
    return n


class EmptyTranslationError(ValueError):
    """译文清洗后没有正文。"""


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
    if en_fm is None:
        en_path = root / (e.get("en_path") or "")
        en_fm = read_body_doc(en_path)[0] if en_path.is_file() else {}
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

#: 正文默认单次上限。机翻调用方另设上限。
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
    在篇与块之间检查，到点即停。超过 char_cap 时，chunk_chars > 0 允许分块并逐块验收。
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
    allow_chunks = chunk_chars > 0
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
        if len(en_body) > char_cap:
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
                source_parts = _body_parts(chunk) if allow_chunks else None
                if source_parts is not None and not (_LATIN.search(source_parts[0])
                                                      or _CJK.search(source_parts[0])):
                    parts.append(chunk)
                    continue
                raw = translate(title, chunk)
                if translator == "mt":
                    zh_part = raw or ""
                else:
                    zh_part = _clean_llm_translation(
                        raw, unwrap=not (allow_chunks and _MARKDOWN_FENCE_RE.match(chunk.split("\n", 1)[0])))
                if allow_chunks and not _body_part_acceptable(source_parts, zh_part):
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
        accepted = (bool(parts) and len(parts) == len(chunks) and zh != "\n\n".join(chunks)
                    if allow_chunks else _translation_acceptable(en_body, zh))
        if not accepted or _translation_code_issues(en_body, zh, en_fm.get("url", "")):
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
