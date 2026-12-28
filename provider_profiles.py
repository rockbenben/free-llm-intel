# -*- coding: utf-8 -*-
"""
provider_profiles.py — LLM 厂商深度情报知识库与 Google 翻译服务
参考 FreeLLM-API-KeyHub 格式：免费模型与额度逐模型内联标注（免费 tokens /
限速 RPM / 免费层规则），账户级注册福利单独说明，附有效期、限制条件与官方直达入口。
"""

from __future__ import annotations

import atexit
import json
import re
import sys
import time
from pathlib import Path
from threading import Lock
from urllib.parse import urljoin

import requests

from atomic_io import atomic_write_text, backup_corrupt

_TRANS_CACHE: dict[str, str] = {}
_TRANS_FAILED: set[str] = set()   # 本次运行内翻译失败的原文（不写磁盘，下次运行重试）
_TRANS_WARNED: set[str] = set()   # 本次运行内已报告过的翻译异常类型（每类只报一次）
_TRANS_LOCK = Lock()
_TRANS_DIRTY = 0
_CACHE_PATH = Path(__file__).resolve().parent / ".translate_cache.json"


def _save_trans_cache() -> None:
    try:
        atomic_write_text(_CACHE_PATH, json.dumps(_TRANS_CACHE, ensure_ascii=False), newline=None)
    except Exception as exc:
        print(f"[warn] 翻译缓存 {_CACHE_PATH} 写入失败：{exc}", file=sys.stderr)


# Google 对不认识的品牌词会按发音逐音节汉化（`Claude` → 克劳德、`Grok` →
# 格洛克/格罗克），对**看得懂但当成普通词**的品牌会语义直译（`Hugging Face`
# → 拥抱人脸、`LLM` → 法学硕士、`Modular` → 模块化）。两类都是封闭词族，
# 按表复原为官方英文拼写；官方就有中文名的品牌（Qwen=千问、GLM=智谱）
# 不在此列，绝不能碰。
_BRAND_TRANSLITERATIONS: list[tuple[str, re.Pattern]] = [
    # 复合名排在单词之前：`克劳德作品` 必须先整串复原，否则只会得到 `Claude作品`。
    ("Claude Opus", re.compile(r"克劳\s*德\s*作品")),
    ("Claude Haiku", re.compile(r"克劳\s*德\s*俳句")),
    ("Claude Sonnet", re.compile(r"克劳\s*德\s*十四行诗")),
    ("Claude Code", re.compile(r"克劳\s*德\s*代码")),
    ("Claude", re.compile(r"克劳\s*德|克洛\s*德")),
    # 型号名单独被音译/直译（CI 实测 openrouter 标题）：`Claude Opus` → 「Claude·奥普斯」、
    # `Sonnet` → 「十四行诗」、`Haiku` → 「俳句」。排在复合名之后，让「克劳德作品」那类
    # 整串先复原；复原仍要求英文源里写着该型号名，普通语义不受影响。
    ("Opus", re.compile(r"奥普斯")),
    ("Sonnet", re.compile(r"十四行诗")),
    ("Haiku", re.compile(r"俳句")),
    ("Grok", re.compile(r"格罗\s*克|格洛\s*克|格雷\s*克")),
    ("Codestral", re.compile(r"共纹")),
    ("Magistral", re.compile(r"马吉斯特尔")),
    ("Pixtral", re.compile(r"皮克斯特拉")),
    ("MiniMax", re.compile(r"迷你\s*最大")),
    ("DeepSeek", re.compile(r"迪普西克|迪普席克")),
    ("Mistral", re.compile(r"米斯特拉尔")),
    # Laguna（Poolside 编程模型）：CI 侧证据行实测被音译成「拉古纳」。
    # 音译只在原文写着英文 Laguna 时才复原，普通词「潟湖」语义不受影响。
    ("Laguna", re.compile(r"拉古纳")),
    ("Hugging Face", re.compile(r"拥抱\s*人脸|拥抱\s*脸部|拥抱\s*脸|拥抱\s*面|抱\s*脸")),
    ("LLM", re.compile(r"法学硕士")),
    # 产品名整串直译（实测 `Patch Time Series Transformer` → 「贴片时间序列
    # Transformer」）：键按整串复原，模式允许中途中英混排。
    ("Patch Time Series Transformer", re.compile(r"贴片\s*时间\s*序列\s*Transformer")),
    # `Modular` 作普通形容词时译文同样出「模块化」，复原靠原文含该英文词
    # （_restore_brand_names 按 source 子串匹配）把关；子串匹配下 `Modularity`
    # 也会命中，故并非绝对安全，只是这类证据里极少出现。
    ("Modular", re.compile(r"模块化")),
    ("Gemini", re.compile(r"双子座")),
    ("Sora", re.compile(r"索拉")),
    ("Diffusers", re.compile(r"扩散器")),
    ("Stable Diffusion", re.compile(r"稳定\s*扩散")),
    ("Sentence Transformers", re.compile(r"句子?\s*变形金刚")),
    ("Transformer", re.compile(r"变压器")),
    ("Antigravity", re.compile(r"反重力剂?")),
    ("Public AI", re.compile(r"公共人工智能")),
    ("Meta AI", re.compile(r"元人工")),
    # Falcon（TII 的开源模型家族）：Google 会把 "Falcon" 语义译成「猎鹰」、
    # "Falcon-Emirati" 整个译成「猎鹰阿联酋」——模型名一旦被意译就彻底失去可检索性。
    # 复合名排在通用 "Falcon" 之前，先整串复原 "Falcon-Emirati"，剩下的再兜 "Falcon"。
    ("Falcon-Emirati", re.compile(r"猎鹰\s*阿联酋")),
    ("Falcon", re.compile(r"猎鹰")),
    # 2026-10 批量精译里实测的机翻坏法：`Anthropic` → 人择、`Codex` → 法典、
    # `Amazon Bedrock` → 亚马逊基岩。它们只在英文源真的按这个大小写写了品牌时才复原
    # （正文路径 strict_case=True），避免把普通词「法典」「基岩」误当专名。
    ("Amazon Bedrock", re.compile(r"亚马逊\s*基岩")),
    ("Bedrock", re.compile(r"基岩")),
    ("Anthropic", re.compile(r"人择|安思罗")),
    ("Codex", re.compile(r"法典")),
    ("OpenAI", re.compile(r"开放人工智能|欧朋艾")),
    ("ChatGPT", re.compile(r"聊天\s*GPT|查特\s*GPT")),
]


def _restore_brand_names(text: str, source: str, *, strict_case: bool = False) -> str:
    """译文里出现品牌音译、而原文本就写着该英文品牌时，复原为英文拼写。

    `strict_case=True` 供正文机翻使用：品牌必须按原大小写出现在英文源里才复原。
    `Modular` / `Diffusers` / `Transformer` 这些词的小写形态是普通词，正文里遍地都是；
    不区分大小写会把「modular platform」误改成「Modular platform」。
    标题路径保持原来的宽松匹配，避免改变既有的标题翻译行为。
    """
    for brand, pat in _BRAND_TRANSLITERATIONS:
        if not pat.search(text):
            continue
        if strict_case:
            if brand not in source:
                continue
        elif brand.lower() not in source.lower():
            continue
        if not strict_case and re.fullmatch(pat.pattern, text.strip()):
            continue  # 整串就是音译词（如标题「克劳德」），保守不动
        text = pat.sub(brand, text)
    return text


try:
    if _CACHE_PATH.exists():
        _TRANS_CACHE = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        # 历史缓存自愈：装防护之前落盘的音译译文在这里一次性复原，
        # 否则缓存命中直接返回、不经过复原守卫，治不了已经坏掉的缓存。
        _healed = {k: rv for k, v in _TRANS_CACHE.items()
                   if (rv := _restore_brand_names(v, k)) != v}
        _TRANS_CACHE.update(_healed)
        # 「中文键 → 同一中文」的自映射条目：英文原文已丢，复原表无从对齐，
        # 删掉让本轮回落到重新机翻（重翻结果会经过完整的守卫 + 复原管线）。
        _pat = re.compile("|".join(p2.pattern for _b, p2 in _BRAND_TRANSLITERATIONS))
        _bad_id = [k for k, v in _TRANS_CACHE.items()
                   if k == v and _pat.search(v)]
        for k in _bad_id:
            del _TRANS_CACHE[k]
        if _healed or _bad_id:
            _save_trans_cache()
except Exception:
    pass
def _flush_dirty_cache():
    if _TRANS_DIRTY:
        _save_trans_cache()


atexit.register(_flush_dirty_cache)


_CJK_CHAR = re.compile(r"[一-鿿㐀-䶿]")
_HALF_TO_FULL = {",": "，", ".": "。", ";": "；", ":": "：", "?": "？", "!": "！"}


def normalize_zh_punct(text: str) -> str:
    """把中文行里紧贴汉字的半角句读转为全角（口径同 repo-facade checker）。

    巡检证据是官方页原文 / 机翻文本，常混入半角标点（如「输入价格:¥0」）。
    行内代码与 URL 先占位保护；冒号后接数字 / 斜杠（16:9、端口）不动；
    逗号句号等仅当下一个字符是汉字或行尾时才转，语言列表式「, 空格 + 西文」放过。
    """
    if not text:
        return text
    saved: list[str] = []

    def _shield(m: re.Match) -> str:
        saved.append(m.group(0))
        return f"\x00{len(saved) - 1}\x00"

    protected = re.sub(r"`[^`]*`", _shield, text)
    protected = re.sub(r"https?://\S+", _shield, protected)
    chars = list(protected)
    for i, ch in enumerate(chars):
        full = _HALF_TO_FULL.get(ch)
        if not full or not _CJK_CHAR.match(chars[i - 1] if i > 0 else ""):
            continue
        if ch == "." and i + 1 < len(chars) and chars[i + 1] == ".":
            continue
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if ch == ":":
            if nxt and nxt in "0123456789/":
                continue
        elif nxt and not _CJK_CHAR.match(nxt) and not re.match(r"[　-〿＀-￯*~“”「」]", nxt):
            continue
        chars[i] = full
    out = "".join(chars)
    out = re.sub(r"([，。、；：？！]) +(?=[一-鿿])", r"\1", out)
    while re.search(r"\x00\d+\x00", out):
        out = re.sub(r"\x00(\d+)\x00", lambda m: saved[int(m.group(1))], out)
    return out


# 纯专名短标题：1–2 个词、每词首字母大写（`Magistral` / `Pixtral Large` / `Le Chat`）。
# 这类标题**不翻译** —— 见 translate_to_zh 里的纯专名守卫。
_PROPER_NOUN_TITLE = re.compile(r"^[A-Z][\w'’\-]*(?:\s+[A-Z][\w'’\-]*)?$")
# 首词是这些常见英文词时说明是句子而不是专名（`Introducing Mistral`、
# `Large Enough`），照常翻译。
_EN_STOPWORDS = {
    "a", "all", "an", "and", "announcing", "better", "beyond", "bringing",
    "building", "cheaper", "enough", "faster", "from", "getting", "how",
    "improved", "improving", "inside", "introducing", "launching", "large",
    "making", "more", "new", "now", "our", "releasing", "small", "stronger",
    "the", "update", "updates", "upgrading", "using", "we", "what", "when",
    "where", "why",
}


def _is_proper_noun_title(text: str) -> bool:
    """是否为「纯专名」短标题（品牌 / 产品名）—— 这类标题不该送去翻译。"""
    t = (text or "").strip()
    if not _PROPER_NOUN_TITLE.match(t):
        return False
    return t.split()[0].lower() not in _EN_STOPWORDS


# 专名 + 版本号这类标题（`Grok 4.1` / `Codestral 25.01`）：全部词都是品牌词、
# 整数或版本号，没有任何散文可译。型号守卫（字母紧邻数字）拦不住 `Grok 4.1`
# 这种带空格的写法，实测 Google 直接音译成「格罗克4.1」。宁可留英文。
_VERSION_TOKEN = re.compile(r"^\d+(?:\.\d+)*$")


def _is_brand_version_title(text: str) -> bool:
    words = (text or "").strip().split()
    if len(words) < 2:
        return False
    for w in words:
        if _VERSION_TOKEN.match(w):
            continue
        if not re.match(r"^[A-Z][\w'’\-]*$", w):
            return False
    return any(_VERSION_TOKEN.match(w) for w in words)


def _gtx_translate(text: str, timeout: float = 4.0) -> str | None:
    """Google gtx 直译一段文本为中文。成功返回译文，失败返回 None（不落缓存、下次重试）。

    无标题守卫——正文 MT（translate_body_to_zh）直接逐块调它；translate_to_zh 在
    跑完专名/型号守卫之后也走这里，端点 URL/参数单点，不再两处各写一份。
    """
    try:
        resp = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": text},
            timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            translated = "".join(p[0] for p in data[0] if p and p[0])
            return translated or None
    except Exception as exc:
        # 失败按设计回退原文（不落盘、下次重试），但静默会把系统性故障藏起来：
        # 端点整轮不可用时全部文本安静回退英文，日志毫无痕迹。每类异常本轮首见报一次 warn。
        key = type(exc).__name__
        with _TRANS_LOCK:
            first = key not in _TRANS_WARNED
            _TRANS_WARNED.add(key)
        if first:
            print(f"      [warn] Google 翻译失败（{key}: {str(exc)[:120]}）；"
                  "同类异常本轮不再重复报告，受影响文本回退原文、下次运行重试",
                  file=sys.stderr)
    return None


#: 正文路径的型号 token：`K8s` / `200K` / `10M` / `816B` 这类字母紧邻数字。
#: Google 会把 `K8s` 译成 `K8`（复数词尾被吃掉），型号丢了尾缀；翻译前换成
#: `ZZTOK<n>ZZ` 占位（实测 Google 在中文译文里原样保留），译后逐位还原，
#: 保证品牌 / 型号 / 数值单位按官方原文写法落盘。
_BODY_MODEL_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z0-9]*(?:[A-Za-z]\d|\d[A-Za-z])[A-Za-z0-9]*(?![A-Za-z0-9])")
_BODY_TOKEN_PLACEHOLDER = "ZZTOK{}ZZ"


def translate_to_zh(text: str, timeout: float = 4.0, *,
                    protect_titles: bool = True) -> str:
    """非中文内容借助 Google 公开 translate 接口自动翻译为中文。

    成功结果持久化到 .translate_cache.json（跨运行复用，线程安全）；
    翻译失败的条目只在本次运行内回退原文、不落盘，以便下次运行重试。

    `protect_titles=True`（默认）用于文章 / 厂商标题：型号、品牌+版本号、
    纯专名短标题一律留英文，免得 Google 翻坏品牌名。巡检证据是整句正文，
    含 `K8s` / `200K` / `10M` 这类字母紧邻数字是常态，必须传
    `protect_titles=False` 跳过这三条标题守卫；正文里的品牌由
    `_restore_brand_names` 在译后回正，不会被音译。
    """
    global _TRANS_DIRTY
    if not text or not text.strip():
        return text
    clean_text = text.strip()
    # 标识符形态（模型 id、裸 URL 等）**在查缓存之前**就返回：整串没有空格、且含 - / . _ 之一。
    # 实测 Google 会把 "qwen/qwen3-coder-30b-a3b-instruct：—" 译成
    # "qwen/qwen3-coder-30b-a3b-指令：—" —— 模型名被改掉，比不翻更糟。
    # 正常标题都带空格，所以这条不会误伤；证据正文里的裸 URL / 模型 id 同样不该进翻译接口。
    # 必须放在缓存查询前：错误的译文可能**已经落进 .translate_cache.json**（本地就撞到了），
    # 放后面等于对历史缓存不生效。
    if " " not in clean_text and re.search(r"[-/._]", clean_text):
        return clean_text

    # 下面三条是**标题专用**守卫，故整块受 protect_titles 控制：
    # 巡检证据是整句正文，`K8s` / `200K` / `10M` / `816B` 这类字母紧邻数字遍地都是，
    # 套上去会让整句退回英文（实测 Akamai 证据行 "… managed K8s, built for your
    # business." 因此漏汉化）。正文路径传 protect_titles=False 跳过，品牌仍由
    # `_restore_brand_names` 译后回正。注意守卫必须在缓存查询**之前**执行，
    # 这样标题路径不会误读正文写进缓存的译文。
    if protect_titles:
        # 含**型号**的标题也不翻：字母紧邻数字（`H3` / `v2` / `Grok4`）就是型号信号。
        # 实测 Google 把 `MiniMax H3` 译成 `迷你最大H3`（品牌名被改写），
        # `qwen3.8-omni-flash` 译成 `qwen3.8-全向闪存`。带空格的品牌名上面那条拦不住。
        # 宁可留英文，也不翻坏品牌名；纯散文标题（无型号）照常翻译。
        # 同样放在缓存查询前 —— 已翻坏的译文可能已在缓存里，放后面就治不了历史数据。
        if re.search(r"[A-Za-z]\d|\d[A-Za-z]", clean_text):
            return clean_text
        # 「品牌 + 版本号」标题（`Grok 4.1` / `Codestral 25.01`）同样直接原样返回：
        # 型号守卫被空格隔开拦不住，实测坑见上方 _is_brand_version_title 定义处。
        if _is_brand_version_title(clean_text):
            return clean_text
        # 纯专名短标题同样不翻：实测 Google 把 `Magistral` 译成「公路」、`Pixtral Large`
        # → 「像素大号」、`Le Chat` → 「猫」、`Codestral` → 「共纹」—— 品牌名一旦被汉化，
        # 标题彻底失去可检索性，读者也不知道那是什么。上面几条守卫都拦不住它
        # （`Le Chat` 有空格，`Magistral` 既无符号也无数字）。
        # 同样放在缓存查询前：坏译文可能已落进 .translate_cache.json，放后面治不了历史数据。
        if _is_proper_noun_title(clean_text):
            return clean_text
    with _TRANS_LOCK:
        if clean_text in _TRANS_CACHE:
            return _TRANS_CACHE[clean_text]
        if clean_text in _TRANS_FAILED:
            return clean_text
    # 中文字符占比 > 35% 则视为已是中文，无需翻译
    cjk_count = len(re.findall(r"[\u4e00-\u9fff]", clean_text))
    if cjk_count / max(len(clean_text), 1) > 0.35:
        with _TRANS_LOCK:
            if clean_text not in _TRANS_CACHE:
                _TRANS_CACHE[clean_text] = clean_text
                _TRANS_DIRTY += 1
        return clean_text
    # 正文路径先把型号 token 占位，译后原样还原；标题路径不需要（含型号的
    # 标题在上面已被守卫拦下，根本不会走到翻译接口）。
    work_text = clean_text
    body_tokens: list[str] = []
    if not protect_titles:
        def _stash_model_token(m):
            body_tokens.append(m.group(0))
            return _BODY_TOKEN_PLACEHOLDER.format(len(body_tokens) - 1)
        work_text = _BODY_MODEL_TOKEN_RE.sub(_stash_model_token, work_text)

    translated = _gtx_translate(work_text, timeout)
    if translated:
        for i, token in enumerate(body_tokens):
            placeholder = _BODY_TOKEN_PLACEHOLDER.format(i)
            translated = translated.replace(placeholder, token)
            # 兜底：个别译文会在占位串里插空格 / 改大小写，严格 replace 没接住时
            # 用宽松匹配补一次，不让 `ZZTOK0ZZ` 这种机器痕迹漏进 README。
            translated = re.sub(rf"ZZ\s*TOK\s*{i}\s*ZZ", lambda _m, t=token: t,
                                translated, flags=re.I)
        # 兜底复原：整句标题没法靠「不翻」拦住（如 `Introducing Claude
        # Fable 5.1 …`），Google 会把句中品牌音译，这里按原文复原。
        translated = _restore_brand_names(translated, clean_text)
        with _TRANS_LOCK:
            if clean_text not in _TRANS_CACHE:
                _TRANS_CACHE[clean_text] = translated
                _TRANS_DIRTY += 1
                if _TRANS_DIRTY >= 100:
                    _TRANS_DIRTY = 0
                    _save_trans_cache()
        return translated
    with _TRANS_LOCK:
        _TRANS_FAILED.add(clean_text)
    return clean_text


# ---------------------------------------------------------------------------
# 正文机器翻译（--mt-bodies）：按块处理，代码块原样保留，散文块逐段送 gtx。
# 与标题 MT 不同：不套专名/型号守卫（正文里 `GPT-4`/`100ms` 遍地都是，守卫会把
# 整篇退回不译），改为「结构保护」——``` 代码块、行内代码、链接/图片目标、HTML 标签
# 与裸 URL 一律不进翻译接口（见 _protect_body_inline），其余散文按段落分块译；
# 每块译完按英文原文做一次严格大小写的品牌回正（避免 `克劳德作品` / `拥抱脸部` /
# `法学硕士` 这类坏法批量进入语料）。产物标 translator=mt，之后可对重点篇用
# agent 重译升级。
#
# 为什么要护 URL：gtx 会把链接路径里的英文词也翻掉——实测
# `/engineering/managed-agents` → `/management-agents`（注意多出来的 -ment）、
# `/production/uploads/` → `/product/uploads/`，链接直接 404；2026-11-17 那批
# 37 篇机翻里 10 篇被翻译 QC 判 HARD，全是这一类。只护代码块是不够的。
# ---------------------------------------------------------------------------

_MT_CHUNK_CHARS = 1500   # 单次 gtx 请求的最大字符数（GET 端点有长度上限，按段落聚合到线下）


def _split_code_and_text(md: str) -> list[tuple[str, str]]:
    """把 markdown 切成连续的代码与正文片段，围栏和里面的每一行都归代码。"""
    from fulltext import _fence_mask

    lines = md.split("\n")
    fenced, _ = _fence_mask(lines)
    parts: list[tuple[str, list[str]]] = []
    for i, ln in enumerate(lines):
        kind = "code" if i in fenced else "text"
        if parts and parts[-1][0] == kind:
            parts[-1][1].append(ln)
        else:
            parts.append((kind, [ln]))
    return [(k, "\n".join(ls)) for k, ls in parts]


def _chunk_text(seg: str) -> list[str]:
    """把一段散文按空行（段落）聚合成 ≤_MT_CHUNK_CHARS 的块；单段超限也自成一块。"""
    paras = [p for p in re.split(r"\n\s*\n", seg)]
    chunks: list[str] = []
    cur = ""
    for p in paras:
        if not p.strip():
            continue
        cand = (cur + "\n\n" + p) if cur else p
        if len(cand) > _MT_CHUNK_CHARS and cur:
            chunks.append(cur)
            cur = p
        else:
            cur = cand
    if cur.strip():
        chunks.append(cur)
    return chunks


#: 正文结构保护：行内代码、链接/图片目标、HTML 标签（含 autolink）与裸 URL。
#: 这些片段进 gtx 前换成 `ZZTOK<n>ZZ` 占位（与型号 token 同一套机制，实测 gtx
#: 原样保留），译后逐位还原；占位被吞时整块回退原文，不把机器痕迹写进正文。
_BODY_URL_PATTERN = r"(?:https?://|mailto:)[^\s<>()\[\]\"'`]+"
_BODY_INLINE_RE = re.compile(
    r"(?P<escape>\\[\\!\[\]])"
    r"|(?P<code>(?P<ticks>`{1,3})[^\n]+?(?P=ticks))"
    r"|(?P<label>!?\[)"
    r"|(?P<close>\])(?:\(\s*"
    r"(?P<target><[^>\s]+>|(?:[^()\s]|\([^()\s]*\))+)"
    r"(?:\s+[\"'][^\"']*[\"'])?\s*\))?"
    r"|(?P<autolink><" + _BODY_URL_PATTERN + r">)|(?P<html></?[A-Za-z][^>\n]{0,300}>)"
    r"|(?P<url>" + _BODY_URL_PATTERN + r")")
_BODY_TOKEN_LEAK_RE = re.compile(r"ZZ\s*TOK\s*\d+\s*ZZ", re.I)


def _protect_body_inline(text: str) -> tuple[str, list[tuple[str, str]]]:
    """用占位符保护行内结构，记录每个片段的类型和原文。"""
    stash: list[tuple[str, str]] = []
    labels: list[str] = []

    def _stash(kind: str, payload: str) -> str:
        stash.append((kind, payload))
        return _BODY_TOKEN_PLACEHOLDER.format(len(stash) - 1)

    def protect(m: re.Match) -> str:
        fragment = m[0]
        if m["label"]:
            labels.append("image" if fragment.startswith("!") else "link")
        elif m["close"]:
            # 栈保留嵌套层级，例如外链里嵌一张图片。畸形链接的目标也继续保护。
            kind = labels.pop() if labels else "link_target"
            if m["target"]:
                start, end = m.span("target")
                return (fragment[:start - m.start()] + _stash(kind, m["target"])
                        + fragment[end - m.start():])
        elif m["url"]:
            url = fragment.rstrip(".,;:!?。，；：！？")
            return _stash("url", url) + fragment[len(url):]
        elif not m["escape"]:
            return _stash(m.lastgroup, fragment)
        return fragment

    return _BODY_INLINE_RE.sub(protect, text), stash


def _body_tokens_intact(text: str, stash: list[tuple[str, str]]) -> bool:
    """译文里每个占位是否都还在（允许 Google 插空格 / 改大小写）。

    漏一个就说明结构片段被吞了（常见于模型式改写）：此时整块回退原文，
    不能把半截译文（链接凭空消失）写进正文。
    """
    return all(re.search(rf"ZZ\s*TOK\s*{i}\s*ZZ", text, flags=re.I)
               for i in range(len(stash)))


def _restore_body_inline(text: str, stash: list[tuple[str, str]]) -> str:
    """把占位还原回结构原文；空表即无保护片段，原样返回。"""
    for i, (_, payload) in enumerate(stash):
        text = text.replace(_BODY_TOKEN_PLACEHOLDER.format(i), payload)
        # 兜底：Google 偶尔在占位串里插空格 / 改大小写（与型号 token 同款处理）
        text = re.sub(rf"ZZ\s*TOK\s*{i}\s*ZZ", lambda _m, v=payload: v,
                      text, flags=re.I)
    return text


def translate_body_to_zh(md: str, timeout: float = 8.0, *,
                         deadline: float | None = None, require_complete: bool = False) -> str:
    """整篇 markdown 正文机翻为中文：结构片段原样、散文逐块 gtx。失败块留原文。

    结构片段（代码块 / 行内代码 / 链接目标 / HTML 标签 / 裸 URL）不进 gtx，
    避免它把 URL 路径里的英文词也翻掉；每块译完按英文原文做品牌回正。
    返回拼好的中文 markdown；gtx 请求失败的块保留原文。
    require_complete 时任一块失败即返回空译文，供台账写入口保留 pending。
    给定本轮截止时间时，每个请求按剩余时间限时，到点放弃整篇。
    """
    if not md or not md.strip():
        return md
    from fulltext import BodyBudgetExpired

    parts = _split_code_and_text(md)
    out: list[str] = []
    for kind, seg in parts:
        if kind == "code" or not seg.strip():
            out.append(seg)      # 代码块与纯空行原样保留（空行是块间分隔，不能吞）
            continue
        lines = seg.split("\n")
        start = next(i for i, line in enumerate(lines) if line.strip())
        end = len(lines) - next(i for i, line in enumerate(reversed(lines)) if line.strip())
        translated_chunks = []
        for chunk in _chunk_text("\n".join(lines[start:end])):
            masked, stash = _protect_body_inline(chunk)
            remaining = deadline - time.monotonic() if deadline is not None else timeout
            if remaining <= 0:
                raise BodyBudgetExpired("机翻墙钟预算耗尽")
            tr = _gtx_translate(masked, min(timeout, remaining))
            if deadline is not None and time.monotonic() >= deadline:
                raise BodyBudgetExpired("机翻墙钟预算耗尽")
            if tr and not _body_tokens_intact(tr, stash):
                tr = ""      # 占位被吞：译文里的链接会凭空消失 → 整块回退原文
            if tr:
                tr = _restore_brand_names(tr, chunk, strict_case=True)
                tr = _restore_body_inline(tr, stash)
                if _BODY_TOKEN_LEAK_RE.search(tr):
                    # 占位没接住：宁可整块留英文，也不把 ZZTOK0ZZ 这类机器痕迹写进正文
                    with _TRANS_LOCK:
                        first = "placeholders" not in _TRANS_WARNED
                        _TRANS_WARNED.add("placeholders")
                    if first:
                        print("      [warn] 机翻丢失结构占位，受影响块回退原文"
                              "（不写机器痕迹，下次运行重试）", file=sys.stderr)
                    tr = ""
            else:
                tr = ""
            if require_complete and not tr.strip():
                return ""
            translated_chunks.append(tr if tr else chunk)   # 失败留原文，绝不吞
        out.append("\n".join([*lines[:start], "\n\n".join(translated_chunks), *lines[end:]]))
    return "\n".join(out)


CATEGORY_TITLES = {
    "domestic": "## Part 1：国内主流大语言模型（免费额度与接入指南）",
    "international": "## Part 2：国际主流大模型与极速推理服务（免费层与调用配额）",
    "cloud": "## Part 3：云原生算力与 Serverless 部署平台（免费体验与算力额度）",
    "tools": "## Part 4：AI 编程与 Agent 工具（内置模型免费额度）",
}

CATEGORY_DESCRIPTIONS = {
    "domestic": "> 以下平台面向开发者与个人用户，注册/认证后可获得**实实在在的免费额度**或**永久免费调用模型**。",
    "international": "> 以下平台包含官方提供的**永久免费层（Free Tier）**、**试用密钥（Trial Key）**或**注册赠送体验金**，部分海外模型支持免绑卡直接调用。",
    "cloud": "> 以下平台提供**每月循环赠送的 GPU 免费算力**、**大额公有云试用抵扣金**或**大模型 Serverless 托管额度**。",
    "tools": "> 以下是**内置大模型免费额度**的 AI IDE / 应用构建 Agent 产品：不发 API Key，在工具内白嫖强模型——每天/每月定时领额度，适合「就想在编辑器里用」的场景。",
}

# ---------------------------------------------------------------------------
# 厂商展示顺序（按模型知名度从高到低）
#
# 浏览页（`docs/index.html`）的厂商标签原先按**文章数**排序，于是
# openai / huggingface（归档文章最多）永远钉在最前，而「平台功能记录」密集
# 的推理/部署平台反而排在旗舰模型厂商前面 —— 与读者对「谁更重要」的直觉正好相反。
#
# 改成按这张表排序：表内的厂商按此顺序，**表外的排在最后**（按 id 字典序），
# 所以新增厂商不会因为忘记登记而消失。调整顺序只需改这个元组。
#
# ⚠️ 顺序是主观判断，不是任何官方排名 —— 想调整直接改这个元组即可。
# 守卫 `test_vendor_rank_covers_all_vendors` 会检查 id 拼写与漏项。
# ---------------------------------------------------------------------------
VENDOR_RANK: tuple[str, ...] = (
    # 第一梯队：自有旗舰模型、全球知名度最高
    # （2026-09 依据巡检证据重排：Kimi K3「迄今最强」、GLM-5.3 开源 SOTA、
    # MiniMax-H3 全模态升入；meta_llama 因各家在架清单已无 Llama 降档）
    "anthropic", "openai", "google_gemini", "deepseek", "aliyun_qwen",
    "zhipu_glm", "moonshot_kimi", "xai_grok", "minimax", "mistral",
    # 第二梯队：常用推理平台与国内主力、上新热门
    "groq", "volcengine_doubao", "xiaomi_mimo", "tencent_hunyuan", "baidu_qianfan",
    "huggingface", "openrouter", "cloudflare_workers_ai", "cohere",
    "nvidia_nim", "sensetime_sensenova", "iflytek_spark", "iflytek_maas", "meta_llama",
    # 第三梯队：国内其他厂商
    "longcat_meituan", "siliconflow", "ant_dtmaas", "streamlake", "unisound_shanhai", "mthreads_coding",
    "moss", "qiniu", "infini_ai", "ppio", "china_telecom_tianyi", "china_mobile_moma",
    "zhinao_360",
    # 第四梯队：海外云厂商的托管服务
    "aws_bedrock", "azure_openai", "gcp_vertex_ai", "oracle_oci_ai", "ibm_watsonx",
    # 第五梯队：海外推理 / 部署平台与长尾
    "cerebras", "together_ai", "fireworks_ai", "deepinfra", "nebius", "baseten",
    "modal", "modular_cloud", "stability_ai", "ai21_labs", "jina_ai",
    "morph_labs", "relace", "poolside", "mancer", "anyscale", "munito_ai",
    "digitalocean_genai", "inception_labs", "inference_net", "ncompass", "mara",
    # 2026-11-07 新增：海外云 / 推理 / 数据 API
    "akamai_cloud", "lightning_ai", "regolo_ai", "onkernel", "novita_ai", "parallel_ai", "zilliz_cloud",
    # 2026-11-09 新增 4 家（ModelScope/SambaNova/Typhoon/StepFun）：官方页逐条核实后反哺；
    # 暂列各自 Part 尾部；既有厂商相对顺序不变，后续章节编号随新增条目顺延。
    "modelscope", "stepfun", "sambanova", "typhoon",
    # 第六梯队：AI 编程 / Agent 工具（Part 4）
    "qoder", "codebuddy_workbuddy", "trae", "tongyi_lingma", "comate",
    "github_copilot", "kiro", "zed",
    # 2026-11-07 新增（官方页核实后反哺）
    "arcade_dev", "crewai", "dify", "nango", "portkey", "v0_vercel",
)


def vendor_rank_index(vendor_id: str) -> int:
    """返回厂商在 `VENDOR_RANK` 中的位次；未登记的厂商排在所有已登记厂商之后。"""
    try:
        return VENDOR_RANK.index(vendor_id)
    except ValueError:
        return len(VENDOR_RANK)

# ---------------------------------------------------------------------------
# 白嫖攻略元数据（README 项目介绍后的「白嫖攻略」独立生成块由 crawler 依据本表渲染）
#
# tiers:      permanent=现行常设免费用量 / onetime=一次性赠额或试用 /
#             recurring=常设免费额度定期刷新 / limited=限时免费或公测 /
#             evaluation=非生产评估或研究 / selfhost=开源权重自托管
# signup:     注册通道 / 门槛三值枚举：
#             email=邮箱 / OAuth 为主，或邮箱与手机号并列可选、无硬性通道要求（免信用卡）；
#             phone=中国大陆账号体系以手机号为必需 / 主注册通道（+86 短信验证码，常伴随实名）；
#                   邮箱即便出现也只是可选绑定或海外入口，三方 OAuth 登录不改变本值；
#             card=需验证付款方式 / 绑卡。
#             只有 card 是攻略里的「真门槛」，email/phone 同属免卡常规注册
#             （A/B 类分级按 signup != card 判定）。改 phone 必须有注册页 / 官方文档的
#             一手证据，不许按「国内都用手机号」批量推断；核实清单见 CONTRIBUTING.md。
# model_api:  已证实提供托管文本模型推理 API；未核实不填。
# no_card:    已证实有无需付款方式的免费模型 API；与注册渠道无关。
# scenarios:  code/flagship/longctx/multimodal/image/embed/deploy/credit/referral/student
# region:     cn=国内工具（Part 4 攻略表格里归入「国内」行；缺省=海外）
# short:      一句话额度摘要，用于攻略表格（带括号补充）
# tip:        防扣费 / 防坑提示（没有则省略）
# ---------------------------------------------------------------------------
# issue #9 一手核实（2026-11-15）：下列 8 家中国大陆账号体系以手机号为必需 / 主注册通道，
# signup 由 email 更正为 phone；逐家官方证据与 URL 见 CONTRIBUTING.md「signup 取值证据」表。
#   modelscope / aliyun_qwen / xiaomi_mimo / iflytek_spark / streamlake /
#   trae / tongyi_lingma / comate
# codebuddy_workbuddy 官方文档明写「微信、手机号、邮箱或者 SSO」并列可选，仍记 email。
# 注意 aliyun_qwen / iflytek_spark 的 signup 只存在于 AI overlay（本表无该键），改值两边都要看。
GUIDE_META: dict[str, dict] = {
    # AI 编程 / Agent 工具类（Part 4）
    "qoder": {"tiers": ["permanent", "onetime"], "signup": "email", "scenarios": ["code"],
              "short": "Free 档限量使用基础模型；符合资格的新用户可试用 Pro 14 天，含 300 Credits",
              "tip": "每日 100 Credits 活动仅向 Pro 试用和个人付费用户开放，须手动领取"},
    "codebuddy_workbuddy": {"tiers": ["recurring", "onetime", "limited"], "signup": "email", "scenarios": ["code"], "region": "cn",
              "short": "国际版 Free 每月 100 基础积分；首次登录 250 积分，另有每日 30 积分限时奖励。国内档以国内定价页为准。",
              "tip": "「限免」条目（全模型 / 无限补全 / 99 任务）随时可能回收，以页面「限免生效中」标注为准"},
    "trae": {"tiers": ["recurring"], "signup": "phone", "scenarios": ["code"], "region": "cn",
             "short": "免费版每月 500 积分、所有功能均可免费使用（云端任务并发限 2）"},
    "tongyi_lingma": {"tiers": ["onetime"], "signup": "phone", "scenarios": ["code"], "region": "cn",
                      "short": "新用户个人体验版含 14 天 Pro 试用和 300 Credits；旧社区版补全额度仅面向存量用户",
                      "tip": "已并入 Qoder CN 品牌（原通义灵码）；VSC 插件停止演进，团队版覆盖范围与个人版不同"},
    "comate": {"tiers": ["permanent", "onetime"], "signup": "phone", "scenarios": ["code"], "region": "cn",
               "short": "个人标准版长期免费：智能补全免费 + 首次赠 ¥10 智能体请求券",
               "tip": "智能体请求券仅首次赠送；官方另有个订阅权益调整公告，额度政策有变动风险"},
    "github_copilot": {"tiers": ["permanent"], "signup": "email", "scenarios": ["code"],
                       "short": "Free 层每月 2,000 次代码补全 + 50 次聊天请求（含 Copilot Edits）",
                       "tip": "免费层可选模型受限（白名单制），旗舰模型需付费订阅；在读学生 / 教师 / 热门 OSS 维护者可免费申 Copilot Pro"},
    "kiro": {"tiers": ["recurring"], "signup": "email", "scenarios": ["code"],
             "short": "Kiro Free 每月 50 Credits；首次升级 Pro 另有试用权益",
             "tip": "MiniMax M2.1 可用；Kimi K3 从 Pro 起可用。部分模型受地区与速率限制"},
    "zed": {"tiers": ["permanent"], "signup": "email", "scenarios": ["code"],
            "short": "Personal 档 $0 forever：2,000 次 accepted edit predictions；自带 Key 不限次",
            "tip": "内置模型免费只覆盖编辑预测额度；跑对话/Agent 需 Pro 试用（$5 / 14 天）或 BYOK"},
    "modelscope": {"model_api": True, "tiers": ["recurring", "onetime"], "signup": "phone", "scenarios": ["code"],
                  "short": "每日登录免费领取 200 积分（魔粒），需绑定阿里云并实名",
                  "tip": "魔粒是按次消耗的积分、每日登录奖励当日有效不累计；必须绑阿里云账号并实名（否则 401），勿按「每天 2000 次」旧口径排期"},
    "typhoon": {"model_api": True, "tiers": ["permanent", "evaluation"], "signup": "email", "scenarios": ["code"],
                "short": "research showcase 免费：文本 5 RPS / 200 RPM，OCR 20 RPM，ASR 100 RPM",
                "tip": "beta 服务无正式支持或 SLA；官方收集调用数据用于改进模型与 API，敏感内容先核对隐私条款"},
    # ---- 国内 ----
    "zhipu_glm": {"model_api": True, "tiers": ["permanent"], "scenarios": ["code", "image", "referral", "student"],
                  "short": "4.x 代 Flash 0 元（新旗舰 5.3 付费）",
                  "pick": "**国内对话与图片理解**。官方免费模型包括 `glm-4.7-flash`（文本）和 `glm-4.6v-flash`（视觉）。具体限速以控制台为准。",
                  "tip": "0 元只限 4.x 代，GLM-5.3/5.3-Flash 要付费（新用户资源包是否到账以控制台券面为准）；免费模型会换代（旧版下线自动路由新版）；限速数值只在控制台显示。"},
    "aliyun_qwen": {"model_api": True, "tiers": ["onetime"], "scenarios": ["flagship"],
                    "short": "每模型 100 万 tokens / 90 天",
                    "tip": "开通模型时勾选「免费额度用完即停」；免费额度仅限北京区域，跨区域调用不扣免费额度。"},
    "baidu_qianfan": {"model_api": True, "tiers": ["onetime"], "scenarios": ["flagship"],
                      "short": "17 个模型各 100 万 / 3 个月 + 20 元券"},
    "tencent_hunyuan": {"model_api": True, "tiers": ["onetime"], "scenarios": ["embed"],
                        "short": "TokenHub 新客语言与多模态理解模型 100 万 Tokens（主账号共享），有效期 1 年"},
    "ant_dtmaas": {"model_api": True, "tiers": ["onetime", "limited"],
                  "short": "Token Plan for Agent 新客 ¥0 领 1,000 Credits（一次性、跨模型共用）；LingSante-3.1-Flash 限免至 2027-01-04 10:00（北京时间）",
                  "tip": "只用对应套餐专属 Key；通用按量计费 Key 不抵扣套餐。另一个以 Prompt 计量的 Token Plan 免费版新客开通资格仍待核。"},
    "sensetime_sensenova": {"model_api": True, "tiers": ["limited"],
                            "short": "Token Plan 公测免费：5 小时 12 万 + 每周 120 万积分",
                            "tip": "只有公测期免费（官方原话「当前额度和活动规则属于公测期权益」）；按积分计量、5 小时 + 周双层窗口；**非 SenseNova 自研模型（DeepSeek / GLM / Kimi）容易 429**，先退避重试或改用 `sensenova-6.8-flash`。"},
    "moss": {"tiers": ["limited"], "signup": "email", "scenarios": ["multimodal"],
             "short": "moss-vl-1.0 图片／视频理解与 moss-vl-realtime-1.0 实时视频理解限时 0 积分",
             "tip": "**Nex-N2.6 API 自 2026-11-25 21:00（北京时间）起计费，限时六折**。两款 MOSS-VL 视觉模型的限免尚无公开截止日。实时音视频对话 MOSS-Live-1.0 按 ¥0.15/分钟计费。"},
    "siliconflow": {"model_api": True, "no_card": True, "tiers": ["permanent", "onetime"], "scenarios": ["embed"],
                    "tier_deadlines": {"onetime": "2026-12-31"},
                    "short": "bge/OCR/画图等指定模型 0 元调用",
                    "pick": "**国内向量检索与重排**。官方定价表将 `BAAI/bge-m3` 和 `BAAI/bge-reranker-v2-m3` 列为免费模型，可直接用 API 接入。"},
    "moonshot_kimi": {"tiers": ["onetime"], "scenarios": ["longctx"],
                      "short": "实名送 15 元代金券（可抵 kimi-k3，上下文 1,048,576）"},
    "longcat_meituan": {"tiers": [], "scenarios": ["longctx", "referral"],
                        "short": "新用户是否获赠通用额度需在控制台核实，公开文档未列明"},
    "unisound_shanhai": {"model_api": True, "tiers": ["onetime"], "scenarios": ["embed"],
                         "short": "OCR/U2 各 500 万、ASR 5 小时、TTS 5 万字"},
    "china_telecom_tianyi": {"tiers": ["onetime"], "scenarios": ["credit"],
                             "short": "实名最高 2,000 元试用体验金"},
    "iflytek_spark": {"model_api": True, "tiers": ["permanent", "limited"],
                      "short": "Spark-X2.5-1.7B 标免费，4B 标限时免费；按产品页面领取"},
    "iflytek_maas": {"model_api": True, "tiers": ["limited"], "signup": "phone",
                    "short": "官方活动列出注册后手动领取 Spark-X2.6 的 10 亿 tokens",
                    "tip": "活动页未公布领取截止日或到账后有效期，账户资格与额度以控制台为准。"},
    "volcengine_doubao": {"model_api": True, "no_card": True, "tiers": ["onetime"], "short": "新用户可试用部分模型；具体额度以开通管理页为准",
                          "tip": "开启安心体验模式，避免试用用完后继续按量扣费。"},
    "ppio": {"short": "未核实普遍免费额度；渠道券待核，按量计费",
             "tip": "未实名认证用户有请求频率限制；注册页通用金额不证明渠道券实际到账。"},
    "mthreads_coding": {"tiers": ["limited", "onetime"], "scenarios": ["code"], "short": "MUSA Coding Plan 限时开放一次 30 天试用，名额以官方页面为准"},
    "xiaomi_mimo": {"tiers": ["onetime", "limited", "selfhost"], "signup": "phone",
                    "scenarios": ["embed", "referral"],
                    "short": "中国大陆账号首次实名赠 ¥5，一账号一次，到账后 40 天有效。TTS 系列限免。",
                    "tip": "语言模型按量计费（v2.6-pro ¥3/¥6 每百万 tokens），免费只覆盖 TTS 与缓存写入且官方标注「限时」；"
                           "注册赠金 40 天过期、不可抵 Token Plan 订阅。"},
    "anyscale": {"tiers": ["onetime"], "signup": "card",
                 "short": "$100 注册额度（需工作邮箱；无独立免费层，抵扣 Ray 算力）"},
    "inception_labs": {"model_api": True, "no_card": True, "tiers": ["onetime"], "signup": "email",
                       "short": "新号 1 亿 free tokens，免信用卡"},
    "inference_net": {"model_api": True, "tiers": [], "signup": "email",
                      "short": "托管推理按量付费或购买 Inference Pass；未核实无需付款的免费额度"},
    "digitalocean_genai": {"model_api": True, "tiers": ["onetime"], "signup": "card", "scenarios": ["credit"],
                           "short": "$5 / 90 天通用试用金（非 LLM 免费层，需绑卡）"},
    "streamlake": {"model_api": True, "tiers": ["onetime"], "signup": "phone", "scenarios": ["code"],
                   "short": "注册开通后分批送免费调用次数（仅基础模型推理）",
                   "tip": "免费额度**分批发放**（初识/探索/首金礼包）、**仅限基础模型推理**、**不可抵扣 Batch 批量推理**，"
                          "具体额度以活动说明为准 ——「Air 永久免费」与「Pro 送 2000 万 tokens/30 天」均无官方依据，不予采信。"},
    # ---- 国际 ----
    "google_gemini": {"model_api": True, "no_card": True, "tiers": ["permanent"], "signup": "email", "scenarios": ["flagship"],
                      "short": "AI Studio：Gemini 3.x Flash 免费层",
                      "pick": "**多模态 API**。`gemini-3.8-flash` 的标准输入和输出在 Gemini API 免费层为 0 元。每日请求额度按项目刷新，具体限额见 AI Studio。 部分免费项目需设备验证，按账户实际资格为准。"},
    "groq": {"model_api": True, "no_card": True, "tiers": ["permanent"], "signup": "email", "scenarios": ["code"],
             "short": "gpt-oss 免费层 10 RPM / 100 RPD",
             "pick": "**低延迟文本推理**。Free Plan 的 `openai/gpt-oss-120b` 官方基础限速为 10 RPM、100 RPD、8K TPM，适合轻量试用。",
             "tip": "旧 Llama-3.1-8b / 3.3-70b 已转 Enterprise 付费，勿按旧清单调用。"},
    "cloudflare_workers_ai": {"model_api": True, "no_card": True, "tiers": ["permanent", "recurring"], "signup": "email",
                              "scenarios": ["code"],
                              "short": "每日 1 万 Neurons（kimi / GLM-5 / DeepSeek-V4 等前沿模型需付费）",
                              "pick": "**备用对话 API**。Workers Free 可调用 `@cf/google/gemma-4-26b-a4b-it`，每日共享 10,000 Neurons，UTC 00:00 重置。",
                              "tip": "Workers Free 用尽当日额度后会拒绝请求。Workers Paid 超出每日免费额度后按 $0.011 / 1,000 Neurons 计费。"},
    "openrouter": {"model_api": True, "no_card": True, "tiers": ["permanent"], "signup": "email", "scenarios": ["code"],
                   "short": "免费路由与 :free 模型，免费档 20 RPM / 50 RPD",
                   "pick": "**多模型试用与备用**。`openrouter/free` 自动选择符合请求能力要求的免费模型。未充值可用 20 RPM、50 RPD，实际模型会随请求和供给变化。",
                   "tip": "只用 `openrouter/free` 或目录中的 `:free` 模型。自行配置付费模型作为回退时，命中后按该模型计费。"},
    "nvidia_nim": {"model_api": True, "tiers": ["permanent", "evaluation"], "signup": "email",
                   "short": "Developer Program 的免费 NIM 端点持续开放，无公开固定期限；仅限开发评估",
                   "tip": "免费接口面向开发评估，不可用于生产环境。"},
    "munito_ai": {"model_api": True, "tiers": ["recurring"], "signup": "email", "scenarios": ["code"],
                  "short": "Free 档 DeepSeek-V4.1-Flash-1214 每日 1,000,000 tokens，需手机验证",
                  "tip": "输入、缓存读取、输出均计入每日上限；免费请求使用闲置容量，禁止将旧模型别名重复计入额度。"},
    "cohere": {"model_api": True, "no_card": True, "tiers": ["recurring", "evaluation"], "signup": "email",
               "short": "免费评估密钥每月最多 1,000 次，仅供非商业开发测试",
               "tip": "Trial Key 明确仅限非商业用途，商用需升级付费套餐。"},
    "jina_ai": {"tiers": ["permanent", "onetime"], "signup": "email", "scenarios": ["embed"],
                "short": "Reader 网页转 Markdown 免 Key 限速可用；新用户另有一次性 1,000 万 tokens"},
    "morph_labs": {"model_api": True, "tiers": ["permanent", "recurring"], "signup": "email",
                   "short": "每月 200 次请求 + 工具附带 $10/月算力"},
    "relace": {"tiers": ["permanent"], "signup": "email", "scenarios": ["code"],
               "short": "编程 Agent 专用模型免费套餐"},
    "mancer": {"model_api": True, "tiers": ["permanent"], "signup": "email",
               "short": "页面标 FREE 的角色扮演向模型 0 元调用"},
    "cerebras": {"model_api": True, "tiers": ["onetime"], "signup": "card",
                 "short": "$5 赠金 / 30 天（需添加付款方式后发放）"},
    "nebius": {"tiers": [], "signup": "card",
               "short": "无自动赠送；绑卡扣 $25 且转为余额，并非赠金"},
    "fireworks_ai": {"tiers": ["limited"], "signup": "email", "scenarios": ["deploy"],
                     "short": "Muse Glimmer 30B 的 SFT、DPO、RL 限免至 12 月 7 日",
                     "tip": "Muse Glimmer 30B 训练限免并免绑卡，推理（含评测调用）另计费。"},
    "stability_ai": {"tiers": ["onetime", "selfhost"], "signup": "email", "scenarios": ["image"],
                     "short": "新号 25 积分；开源权重年营收 < $100 万免费"},
    "poolside": {"model_api": True, "tiers": ["limited", "selfhost"], "signup": "email", "scenarios": ["code"],
                 "short": "代码模型限时免费（官方未公布截止日）"},
    "huggingface": {"model_api": True, "tiers": [], "signup": "email",
                    "short": "已取消免费额度（需 PRO 或充值）"},
    "mistral": {"tiers": [], "signup": "email",
                "short": "Free mode 可体验 Vibe、Studio；API 需开通计费，零价端点以价表为准",
                "tip": "Labs 实验模型与 Moderation 2 可标零价，创建和使用 API Key 仍需开通计费。"},
    # ---- 云 / 算力 ----
    "modal": {"tiers": ["recurring"], "signup": "email", "scenarios": ["deploy"],
              "short": "$30 / 月免费算力，按月重置"},
    "modular_cloud": {"tiers": ["selfhost"], "scenarios": ["deploy"],
                      "short": "Community Edition 可免费自托管；云端共享端点按 token 计费"},
    "meta_llama": {"tiers": ["selfhost"],
                   "short": "Llama 4 Scout/Maverick 免版税权重（可经 Groq/Cloudflare 免费托管调用）"},
    "aws_bedrock": {"model_api": True, "tiers": ["onetime"], "signup": "card", "scenarios": ["credit"],
                    "short": "$100 起，6 个月内最高 $300（需信用卡）"},
    "azure_openai": {"model_api": True, "tiers": ["onetime"], "signup": "card", "scenarios": ["credit"],
                     "short": "$200 / 30 天（需信用卡或身份验证）"},
    "gcp_vertex_ai": {"tiers": [], "signup": "card", "scenarios": ["credit"],
                      "short": "新试用 / 升级账号的 $300 通用云赠金无法抵扣 Gemini platform"},
    "oracle_oci_ai": {"tiers": ["onetime"], "signup": "card", "scenarios": ["credit"],
                      "short": "$300 / 30 天 + Always Free（需信用卡验证）"},
    "ibm_watsonx": {"tiers": ["evaluation"], "signup": "email",
                    "short": "Free Toolbox / Lite 面向试用；新 IBM Cloud 账号可申请 30 天试用"},
    "infini_ai": {"tiers": ["limited"], "signup": "email", "scenarios": ["embed"],
                  "short": "网页体验与指定嵌入/重排接口当前暂不计费，常规推理 API 按量付费",
                  "tip": "免费的是**嵌入 / 重排接口**与**网页体验**；GenStudio **API 推理不设试用额度**、按量付费（官方计费文档已明确），"
                         "「注册送 200 万 token」是旧说法，不予采信。"},
    "baseten": {"tiers": [], "signup": "email", "scenarios": ["deploy"],
                "short": "公开定价未确认新账号自动获赠；专项扶持需核对资格",
                "tip": "试用额度**金额未公开**，以注册后控制台显示为准；Startup Program（最高 $25,000 算力 + $2,500 Model APIs）"
                       "需申请审核，非注册即得。"},
    # ---- 2026-11-07 新增：公众号《今日AI羊毛 第13期》逐条对官方页核实后反哺 ----
    "akamai_cloud": {"tiers": ["onetime"], "signup": "card", "scenarios": ["credit"],
                     "short": "新客 $100 云抵扣额度 / 60 天（需绑卡）",
                     "tip": "超额计入绑卡账单；GPU 套餐与 Marketplace 不参与；窗口结束后仍在运行的服务照标准价扣费"},
    "lightning_ai": {"tiers": ["permanent", "onetime"], "signup": "email", "scenarios": ["deploy"],
                     "short": "Free 档起步 30 credits（官方口径约 50 GPU 小时）+ 1 个常驻 Studio",
                     "tip": "免费 Studio 每 4 小时需重启；外部清单常写的「80 免费 GPU 小时」有误，官方页数值全为 50"},
    "regolo_ai": {"model_api": True, "no_card": True, "tiers": ["onetime"], "signup": "email", "scenarios": ["code"],
                  "short": "30 天试用：每日 100 万 tokens，全部 Core Chat 模型",
                  "tip": "30 天后不订阅即无法按试用条件调用；试用档带更严限速与 fair usage throttling"},
    "arcade_dev": {"tiers": ["recurring"], "signup": "email", "scenarios": ["code"],
                   "short": "Free $0/月：每月 2,000 次 tool calls（Agent 工具层，非模型 token）"},
    "crewai": {"tiers": ["recurring"], "signup": "email", "scenarios": ["code"],
               "short": "Basic 免费：每月 50 次 workflow executions（编排执行次数，模型 token 另算）"},
    "dify": {"tiers": ["onetime"], "signup": "email", "scenarios": ["code"],
             "short": "Sandbox 免费：200 message credits + 5 Apps + 50 知识库文档",
             "tip": "200 条不带 / month（同页付费档才写 / month）——是体验额度，别按月领理解"},
    "onkernel": {"tiers": ["recurring"], "signup": "email", "scenarios": ["deploy"],
                 "short": "free $0/月：每月 $5 用量额度 + 5 并发云浏览器（免绑卡）",
                 "tip": "浏览器时长/算力按用量计费，$5 用尽即产生费用"},
    "nango": {"tiers": ["recurring"], "signup": "email", "scenarios": ["code"],
              "short": "Free $0/月：10 connections + 10 小时计算 + 10GB 传输/月（集成同步算力，非模型额度）"},
    "novita_ai": {"tiers": [], "signup": "email", "scenarios": ["code"],
                  "short": "Apodex 1.1 Mini 曾上线限免，当前目录未确认仍可用",
                  "tip": "历史上线价不作为当前免费用量，调用前先核对模型目录。"},
    "parallel_ai": {"tiers": ["recurring", "onetime"], "signup": "card",
                    "scenarios": ["code", "longctx", "deploy", "credit"],
                    "short": "Build 绑卡后每月获 $5，最多抵 5,000 次 Search 或 Extract 请求；注册最高另赠 $80",
                    "tip": "月度额度月底清零；超额按标准费率扣卡"},
    "portkey": {"tiers": ["recurring"], "signup": "email",
                "short": "官方文档：托管网关 Free 档每月 10,000 请求；上游模型另计",
                "tip": "免费用量属于网关；上游模型由供应商单独计费。"},
    "v0_vercel": {"tiers": ["recurring"], "signup": "email", "scenarios": ["code"],
                  "short": "Free $0/月：每天 7 条消息（按天重置），含部署到 Vercel",
                  "tip": "「每天 7 条」是档位长期限制非促销；部署产物的流量/函数按 Vercel Hobby 档另计"},
    "zilliz_cloud": {"tiers": ["recurring"], "signup": "email", "scenarios": ["embed"],
                     "short": "Serverless Free $0/月：5GB 存储 + 2.5M vCU/月 + 5 collections",
                     "tip": "vCU 是计算单元，向量检索密集时消耗快；Dedicated 档另算"},
    # Grok Build's free agent usage is a tool entitlement, not a free model API.
    "xai_grok": {"model_api": True, "tiers": [], "signup": "email", "scenarios": ["code"],
                 "short": "Grok API 无公开免费额度；Grok Build Free 仅限工具内 agent 用量",
                 "tip": "原 Cursor 已并入 Grok Build；工具订阅与开发者 API 计费分开核对。"},
    "anthropic": {"model_api": True, "tiers": [], "short": "Claude API 无免费档或新用户赠额；须购买 Credits 或适用付费订阅"},
    "qiniu": {"model_api": True, "no_card": True, "tiers": ["limited"], "scenarios": ["code"], "short": "Conatus 限免至 11 月 30 日；实名用户活动期每日 1 亿 Token", "tip": "单笔充值大于 100 元才可提升至每日 10 亿 Token；活动结束后停止调用。"},
    "zhinao_360": {"tiers": ["onetime", "limited"], "signup": "phone", "short": "官方文档列出 50 元新用户体验金；Mem360 记忆库为限时免费"},
}

# ---------------------------------------------------------------------------
# 订阅源显示名（FEED_ALIASES）—— 只放**例外**，不是批量改名表
#
# 默认名 = display_name 去掉末尾括号限定（`通义千问 (阿里云)` → `通义千问`）。
# 只有「默认名对普通读者不友好」时才在这里加一条：
#   - 英文品牌、中文读者更认中文产品名：`StreamLake` → 快手万擎；
#   - （若将来出现）纯内部项目名、或默认名会与另一家混淆的情况。
#
# 明确**不**做的改名（2026-11-04 用户反馈：过度简化）：
#   `Anthropic Claude`、`Cloudflare Workers AI`、`Meta Llama`、`Groq Cloud`
#   这类本身已经清楚的名字保持原样——去掉公司名/平台名反而丢信息，
#   读者在侧栏里认的就是完整产品名，不是最短的那个词。
#
# 规则：
#   1. 默认不配；先看回落名（去括号）是否已经够清楚，够清楚就别动；
#   2. 不带括号限定（侧栏会截断）；
#   3. 只能配**有动态源**的厂商（守卫 `test_feed_aliases_cover_only_news_vendors`）。
# ---------------------------------------------------------------------------
FEED_ALIASES: dict[str, str] = {
    "streamlake": "快手万擎",
}


def feed_alias(vendor_id: str) -> str:
    """订阅源用的读者侧名字；未配置时返回空串（调用方回落到 display_name 短名）。"""
    return FEED_ALIASES.get(vendor_id, "")


PROVIDER_PROFILES: dict[str, dict] = {
    # ------------------------------------------------------------------
    # Part 4：AI 编程 / Agent 工具（内置模型免费额度）
    # 证据均为官方页原文（docs.qoder.com 走 Mintlify .md 端点；
    # codebuddy.cn/pricing 为前端渲染，需浏览器兜底抓取）。
    # ------------------------------------------------------------------
    "qoder": {
        "category": "tools",
        "display_name": "Qoder (Agentic Coding Platform · 国际版)",
        "free_quota": "符合资格的新用户可领取一次 **14 天 Pro 试用，含 300 Credits**。自 2026-11-19 起，**每日 100 Credits 活动仅向 Pro 试用和个人付费用户开放**，每天 10:00 开窗，需手动领取，每份奖励自领取起 30 天内有效。",
        "validity": "Pro 试用期 14 天；每日活动奖励自领取起 30 天内有效；订阅 Credits 仅当期有效",
        "free_models": [
            "基础模型 —— Free 档受每日及每月消息条数限制，含有限补全与 NES，也支持 BYOK",
            "高级（premium）模型 —— 需消耗 Credits；符合资格的新用户可试用 Pro 14 天，含 300 Credits",
        ],
        "tier_caveats": [
            "每日 100 Credits 仅限 Pro 试用与个人付费用户，需手动领取；错过不补，已领的 30 天内有效",
            "Pro 试用每人一次，资格以官方核验为准；付费方案的月度 Credits 仅当期有效",
        ],
        "preconditions": "注册 Qoder 账号（GitHub / Google 等 OAuth）；活动可在 Qoder 桌面端、Mobile 或 IDE 手动领取",
        "promotions": "每日 100 Credits 领取活动面向 Pro 试用和个人付费用户，截止时间待官方公布。",
        "notes": "证据取自**国际版**文档 `docs.qoder.com`（正文明言「Qoder International」）；国内版（原通义灵码系）额度政策可能不同，未复核不予推断",
        "links": [
            ("定价与额度文档（含免费层表）", "https://docs.qoder.com/account/pricing"),
            ("每日 100 Credits 活动页", "https://docs.qoder.com/events/100credits"),
            ("官网", "https://qoder.com/"),
        ],
    },
    "codebuddy_workbuddy": {
        "category": "tools",
        "display_name": "腾讯云 CodeBuddy / WorkBuddy (AI 编程 · 应用构建 Agent)",
        "free_quota": "**国内站体验版限时免费（¥0/月）**：每月 **500 积分**、Auto 模型调度**限免覆盖全模型**、代码实时补全 5000 次**限免无限次**、自动任务 3 个**限免 99 个**；**国际版（codebuddy.ai）Free $0/月**：每月 **100 积分** + **每日活跃奖励 30 积分/天（限时免费）**、5,000 次补全（限免无限次）、3 个自动任务（限免 99 个），**新用户注册即领 250 欢迎积分**；WorkBuddy 国际版：**新用户免费赠送试用积分（两周有效）**，**免费用户每日有基础积分重置**（腾讯云官网说明）",
        "validity": "国内站体验版积分按月发放；国际版 Free 积分按月 + 每日活跃奖励按日领；WorkBuddy 新用户试用积分两周有效、每日基础积分按日重置",
        "free_models": [
            "Auto 模型调度 —— 体验版限免期间覆盖全部模型",
            "代码实时补全 —— 国内体验版 5000 次/月、国际版 Free 5,000 次，限免期间无限次",
            "国际版 Pro $10/月（页面挂 $20 原价，约半价促销）：1,000+1,000 积分、每日活跃奖励 50 积分/天、全部模型、无限补全；另 7 天免费试用含 500 基础积分",
        ],
        "tier_caveats": [
            "「限免」条目（全模型 / 无限补全 / 99 任务）随时可能恢复原限制，以页面「限免生效中」标注为准",
            "定价页为前端渲染，静态抓取只能拿到壳页，需浏览器复核",
        ],
        "preconditions": "国内站 codebuddy.cn 腾讯系账号登录；WorkBuddy 国际版 GitHub OAuth 注册，登录后自动建号并发试用积分",
        "promotions": "付费档连续包年 5.6 折；标准版 ¥70/月（原 ¥99）、高级版 ¥140（原 ¥199）限免期价格以页面为准",
        "notes": "WorkBuddy 与 CodeBuddy 同属腾讯 CodeBuddy 家族、共用积分体系；**国内站（codebuddy.cn）与国际版（codebuddy.ai）是两套独立额度**（体验版 500 积分 vs Free 100 积分 + 每日 30）；codebuddy.ai 对 CI 机房 IP 超时（2026-09-26 实测），国际版证据以本页 links + 国内网络复核为准",
        "links": [
            ("国内站定价页（体验版 0 元）", "https://www.codebuddy.cn/pricing/"),
            ("国际版定价页（Free $0 + 250 欢迎积分）", "https://www.codebuddy.ai/pricing"),
            ("WorkBuddy 国际版注册下载指引（含积分说明）", "https://www.tencentcloud.com/techpedia/144275"),
            ("WorkBuddy 官网", "https://workbuddy.com/"),
        ],
    },
    "trae": {
        "category": "tools",
        "display_name": "Trae (字节跳动 AI IDE · 中国版为主)",
        "free_quota": "**中国版免费版 ¥0/月：每月 500 积分、所有功能均可免费使用**（官方定价页原文），云端任务**支持 2 个同时执行**；付费档为 Lite ¥39~49/月（2,000 积分/月）、Pro ¥69~99/月（4,000 积分/月）起。国际版（trae.ai）2026-09-26 实测**可见定价卡从 Lite $3/月起、无 Free 卡**，免费情况待核实（见 notes）",
        "validity": "中国版免费积分按月发放；会员档另有「会员签到多得 1550 积分」与模型折扣（Seed-2.1 2.5 折、GLM / Deepseek-V4 5 折）",
        "free_models": [
            "内置模型调度 —— 中国版免费版「所有功能均可免费使用」，以 500 积分/月计量",
            "TraeCode / TraeWork —— 页面顶部导航列出的两条产品线均在免费功能范围内",
        ],
        "tier_caveats": [
            "中国版免费版并发云端任务限 2 个；高峰期优先响应是付费档权益",
            "积分制的具体换算（每次请求扣多少分）定价页未披露，以控制台为准",
            "国际版可见定价（Lite $3 起、Pro 首月 $0 促销）与中国版额度体系完全不同，别按中国版口径接入",
        ],
        "preconditions": "中国版手机号 / 抖音等国内账号注册；企业版选型走火山引擎",
        "promotions": "中国版会员档「首月优惠」常驻（Lite 低至 ¥39、Pro 低至 ¥69）；国际版 2026-09-26 观察：Lite 挂 $3/月、Pro 首月 $0（原价 $10），属限时促销、以页面为准",
        "notes": "巡检源用国际版 `trae.ai/pricing`（CI 可巡，SPA 走浏览器兜底）；**trae.cn 对机房 IP 一律 403**，"
                 "中国版证据由国内网络复核、以本页 links 为出处。国际版页面自相矛盾待核实："
                 "可见卡区无 Free 档，但页面内嵌数据仍带 Free 方案（advanced 模型 1,000 次/月、补全 5,000、premium 快 10 + 慢 50）与「Get started for Free」描述——按「以页面可见为准」不采信为免费层",
        "links": [
            ("中国版定价页（免费版 500 积分/月）", "https://www.trae.cn/pricing"),
            ("国际版定价页（巡检源）", "https://www.trae.ai/pricing"),
            ("中国版官网", "https://www.trae.cn/"),
        ],
    },
    "tongyi_lingma": {
        "category": "tools",
        "display_name": "通义灵码 / Qoder CN (阿里云)",
        "free_quota": "**个人体验版（Free）免费**：官方计费文档原文「有限的体验额度，含为期 2 周的试用及 300 Credits」；存量「个人社区版」为免费、每月有限的补全次数及体验资源额度（仅限阿里云主账号）",
        "validity": "新用户 Pro 试用 14 天、300 Credits 一次性提供；旧社区版月度补全是存量权益",
        "free_models": ["个人体验版 —— 有限体验额度，含 14 天 Pro 试用及 300 Credits", "个人社区版 —— 月度有限补全只对存量用户适用"],
        "tier_caveats": [
            "灵码已并入 Qoder CN 品牌（全家桶 credits 体系）：个人专业版 Pro ¥59/月 2,000 Credits",
            "VSC 插件停止演进；团队版 / Enterprise 覆盖端与个人版不同，以计费文档为准",
        ],
        "preconditions": "阿里云主账号登录",
        "promotions": "公告《Qoder CN（原灵码）计费模式和价格调整》见 developer.aliyun.com/article/1757168",
        "notes": "与已收录的 qoder（国际版 docs.qoder.com）同族但**额度政策各自独立**，本条目只覆盖国内版；国际版情报见 Qoder 条目",
        "links": [
            ("计费说明（个人体验版 Free）", "https://help.aliyun.com/zh/lingma/billing-description"),
            ("计费模式调整公告", "https://developer.aliyun.com/article/1757168"),
        ],
    },
    "comate": {
        "category": "tools",
        "display_name": "文心快码 Comate (百度智能云)",
        "free_quota": "**个人标准版单价免费**：官方定价文档原文「智能补全 免费」+ 模型额度「赠智能体请求券¥10（首次）」；付费档额度耗尽后可自动切换「免费Auto-Free模式」（专业版 150k tokens/h、旗舰版 500k tokens/h）",
        "validity": "智能补全长期免费；¥10 智能体请求券为首次赠送，按订阅周期刷新、不可提前预支",
        "free_models": [
            "智能补全 —— 个人标准版免费不限次",
            "智能体请求 —— 首次赠 ¥10 请求券；Auto-Free 模式在额度用尽后兜底（限付费档）",
        ],
        "tier_caveats": [
            "站内有《关于个人版订阅权益调整的公告》，免费权益口径可能变动，注册前以定价文档为准",
            "comate.baidu.com 定价页为前端渲染，正文取证以 cloud.baidu.com 文档页为准",
        ],
        "preconditions": "百度智能云账号（个人实名认证）",
        "promotions": "站内另有《「首约会员」新用户专享活动》公告（细节见百度智能云公告页）；官网不定期开展折扣活动，实际价格以官网实时显示为准（定价文档原话）",
        "notes": "企业版另有「智能补全 永久有效」档（企业专属版），与个人版条目分开计",
        "links": [
            ("产品定价文档（个人版免费层）", "https://cloud.baidu.com/doc/COMATE/s/rlnvnio4a"),
            ("官网", "https://comate.baidu.com/"),
        ],
    },
    "github_copilot": {
        "category": "tools",
        "display_name": "GitHub Copilot Free",
        "free_quota": "**长期免费层**：官方定价页 FAQ 原文 “GitHub Copilot Free users are limited to 2000 completions and 50 chat requests (including Copilot Edits)”（每月 2,000 次补全 + 50 次聊天请求）",
        "validity": "按月重置",
        "free_models": [
            "代码补全 —— 2,000 次/月（免费）",
            "Copilot Chat / Edits —— 50 次/月（免费）",
        ],
        "tier_caveats": [
            "免费层可选模型为受限白名单，非全部模型；Autofix 等新能力按套餐区分",
            "限额数字嵌在定价页 CMS JSON 里，正文匹配需按字符串检索",
        ],
        "preconditions": "GitHub 账号，无需付款方式",
        "promotions": "**已验证的学生、教师与热门开源项目维护者可有资格免费获得 Copilot Pro**（套餐文档原文：Verified teachers, and maintainers of popular open source projects may be eligible for free access to Copilot Pro）；付费 Pro / Pro+ / Business / Enterprise 档解锁更多请求与旗舰模型",
        "notes": "docs.github.com/copilot/get-started/plans 有同源数字表述（“2000 completions per month on Copilot Free”），可互为备份",
        "links": [
            ("定价页（含 Free 层 FAQ）", "https://github.com/features/copilot/plans"),
            ("套餐文档（含学生/教师/OSS 维护者免费资格）", "https://docs.github.com/en/copilot/get-started/plans"),
        ],
    },
    "kiro": {
        "category": "tools",
        "display_name": "Kiro (AWS 背景 Agentic IDE)",
        "free_quota": "Kiro Free 每月 **50 Credits**；可用模型以官方模型表的 Free 列为准",
        "validity": "Free 档 $0/月、credits 按月计；页面 JSON-LD 标注 “Kiro Free” price 0",
        "free_models": [
            "开源权重模型 —— Free 档可用 DeepSeek 3.2、MiniMax M2.1、MiniMax M2.5、GLM-5 和 Qwen3 Coder Next，按模型倍率消耗每月 50 Credits",
            "Claude Sonnet 4.5 —— Free 档限量可用",
        ],
        "tier_caveats": [
            "原文注明 “Access is subject to rate limits”；部分模型并非所有国家/地区可用",
            "Kimi K3 从 Pro 起可用，仅限美国推理区域",
            "Pro $20/月 1,000 credits、Pro+ $40/月；加购 credits $0.04/credit",
        ],
        "preconditions": "社交账号或 AWS Builder ID 登录（升级付费档时首次登录发放试用）",
        "promotions": "首次升级 Pro 可获得当月剩余时间免订阅费和 500 试用 Credits；试用 Credits 有效期 12 个月；与 Kiro Free 每月 50 Credits 分开计算。",
        "notes": "Kiro Free 每月 50 Credits；首次升级权益适用条件以定价页为准。",
        "links": [
            ("定价页（Kiro Free）", "https://kiro.dev/pricing"),
            ("官方模型档位表", "https://kiro.dev/docs/models/"),
            ("官网", "https://kiro.dev/"),
        ],
    },
    "zed": {
        "category": "tools",
        "display_name": "Zed (编辑器 · AI 托管额度)",
        "free_quota": "**Personal 档 $0 forever**：定价页原文 “The next-generation code editor. Free forever. 2,000 accepted edit predictions Unlimited use with your API keys or external agents…”——内置模型免费额度为 **2,000 次被采纳的编辑预测**；自带 Key / 外接 Agent（Claude Agent、Codex CLI 等）不限次",
        "validity": "免费档不限时；Pro 试用为 14 天或 $5 GPT-5.6 Luna 用量耗尽即止（“The trial ends when you use the $5 balance or 14 days pass”）",
        "free_models": [
            "编辑预测（accepted edit predictions）—— 免费 2,000 次",
            "BYOK / 外部 Agent —— 免费编辑器内不限次使用",
        ],
        "tier_caveats": [
            "内置对话/Agent 用量不在免费层内，只有编辑预测额度免费",
            "Pro $10/月 档含更多托管用量，数字以定价页为准",
        ],
        "preconditions": "Zed 账号，无需付款方式",
        "promotions": "Pro 14 天免费试用（送 $5 用量，无需信用卡）",
        "notes": "「Free forever」指标题档定价长期 $0，非全部 AI 功能免费；试用条款里的 GPT-5.6 Luna 为当前托管模型名",
        "links": [
            ("定价页（Personal 免费档）", "https://zed.dev/pricing"),
            ("官网", "https://zed.dev/"),
        ],
    },
    # ------------------ Part 1: 国内主流大模型平台 ------------------
    "siliconflow": {
        "category": "domestic",
        "display_name": "硅基流动 (SiliconFlow)",
        "openai_compat": {
            "summary": "指定免费模型可直接调用",
            "api_key_label": "控制台申请",
            "api_key_url": "https://cloud.siliconflow.cn/account/ak",
            "base_url": "https://api.siliconflow.cn/v1",
            "models": "`PaddleOCR-VL-1.5`, `bge-m3`, `Kolors`",
        },
        "free_quota": "国内站活动期内首次有效实名认证后，可在活动中心手动领取 16 元通用代金券（截止 2026-12-31）。",
        "validity": "指定免费模型以价目表为准；已获得的推荐官活动代金券自获得日起 180 天有效，领取截止日不等于券失效日。",
        "free_models": [
            "文本 `PaddleOCR-VL-1.5`、`Hunyuan-MT-7B` —— 定价页标注「免费」，**0 元调用**（限速以官方文档为准）",
            "向量 `bge-m3`、重排 `bge-reranker-v2-m3` —— **0 元免费**",
            "图像 `Kolors`、语音 ASR/TTS 系列 —— **0 元免费**",
            "付费旗舰（符合条件的代金券可抵扣）：DeepSeek-V4-Pro/Flash、GLM-5.3/5.2、MiniMax-M2.5、Kimi-K2.7-Code、LongCat-2.0、Qwen3.6-35B 等",
        ],
        "tier_caveats": [
            "**0 元只覆盖小模型 / 向量 / 重排 / 画图 / 语音**（PaddleOCR-VL、Hunyuan-MT、bge、Kolors 等）；DeepSeek-V4、GLM-5.x、Kimi-K2.7 等旗舰全部按量计费，可用符合条件的代金券抵扣",
            "免费模型清单随定价页「免费」标签调整，接入前以 pricing 页实时标注为准；免费模型有平台统一限速",
        ],
        "preconditions": "国内站注册并完成实名认证；指定免费模型不收取调用费用。",
        "promotions": "推荐官计划截止 2026-12-31，符合邀请条件的双方各获 16 元通用券，可用于 API、批量推理、微调及 Pro 模型。",
        "invite_reward": "邀请人先取得推荐官资格，新用户通过邀请注册并实名后双方各获 16 元券、邀请人数不限（截止 2026-12-31），重复认证不重复发券。",
        "notes": "免费模型清单随平台调整，以定价页「免费」标签为准；旗舰模型按 token 计费，可用代金券抵扣。",
        "links": [
            ("官方主页", "https://www.siliconflow.cn/"),
            ("定价 / 免费模型清单", "https://www.siliconflow.cn/pricing"),
            ("API Key 申请直达", "https://cloud.siliconflow.cn/account/ak"),
            ("国内站财务说明", "https://docs.siliconflow.cn/docs/userguide/faqs/misc_finance"),
            ("国内站限流规则", "https://docs.siliconflow.cn/docs/userguide/faqs/rate-limit-and-upgradation"),
            ("推荐官活动官方公告", "https://www.siliconflow.cn/developer-talk/od7wj9rr23p95uhihmhrombp"),
        ],
    },
    "volcengine_doubao": {
        "category": "domestic",
        "display_name": "火山引擎 (火山方舟 / 豆包)",
        "free_quota": "**无新用户注册赠金 / 文本 token 免费额度表**（官方免费额度文档现行版本）；唯一可确认的免费项为下方 Managed Agents 时长包",
        "validity": "Agent 免费额度有效期 **2 年**；文本模型以开通页展示为准",
        "free_models": [
            "**Managed Agents（Agent 编排）** —— 赠送 **30 小时运行时长 + 500 次 web_search 工具调用，有效期 2 年**（官方免费额度文档）",
            "文本/多模态大模型**无统一免费 token 额度**：当前在线旗舰 `doubao-seed-evolving`（持续进化版）、Seed-2.1-Pro/Turbo、Seed-2.0 系列，以及托管 DeepSeek-V4-Pro/Flash 正式版、GLM-5.2/4.7 等，开通后按量付费",
        ],
        "preconditions": "注册火山引擎账号并完成实名认证",
        "promotions": "Agent Plan Small/Medium 付费邀请活动（截止 2026-12-31）：实名邀请者获好友首单实付金额 5% 的套餐券，受邀新客首单 9.5 折，不计入免费推理额度。Small/Medium 前两个月 2.5 折普惠活动（截止 2027-03-31）：Small ¥9.9/月、Medium ¥49.9/月，每账号最多两个月且名额有限。连续包季 9.7 折、包年 9.5 折自动续费首个订阅周期活动（截止 2028-05-19），续费按届时规则。Agent/Coding Plan 指定模型抵扣系数优惠为付费套餐内抵扣，逐模型期限见官方活动公告。",
        "student_benefit": "**高校师生扶持未找到官方活动页**：第三方情报库所指 `volcengine.com/docs/82379/1340426` 已 404；现行免费额度文档为 `docs/82379/1522733`（原 1263512 亦 301 重定向至此），其中未见师生专属额度。所称「最高 1 亿 tokens」不予采信。",
        "invite_reward": "Agent Plan Small/Medium：活动截止 2026-12-31，实名邀请者可在好友首次有效支付后获首单实付金额 5% 的套餐抵扣券，新客首单 9.5 折（仅抵扣这两个套餐，不是免费 API 额度）。",
        "notes": "方舟（Ark）为模型接入平台，豆包为自研模型系列；支持安心体验模式防止超额扣费。已发放的 Agent Plan Small/Medium 邀请券有效至 2027-03-31。",
        "links": [
            ("Agent Plan 活动及公告", "https://docs.volcengine.com/docs/ark/agent-plan-personal-announcements?lang=zh"),
            ("Agent Plan Small/Medium 邀请规则", "https://docs.volcengine.com/docs/ark/agent-plan-personal-small-medium-invitation?lang=zh"),
            ("Small/Medium 普惠活动", "https://docs.volcengine.com/docs/ark/agent-plan-personal-universal-promotion?lang=zh"),
            ("指定模型抵扣系数折扣", "https://docs.volcengine.com/docs/ark/agent-plan-personal-model-discount?lang=zh"),
            ("连续包季/包年活动", "https://docs.volcengine.com/docs/ark/agent-plan-personal-annual-quarterly?lang=zh"),
            ("火山方舟产品页", "https://www.volcengine.com/product/ark"),
            ("火山方舟控制台直达", "https://console.volcengine.com/ark/region:cn-beijing/overview"),
            ("新用户免费推理试用", "https://docs.volcengine.com/docs/ark/free-inference-quota?lang=zh"),
            ("模型服务价格", "https://docs.volcengine.com/docs/ark/model-pricing?lang=zh"),
            ("安心体验模式", "https://docs.volcengine.com/docs/ark/free-tokens-only-mode?lang=zh"),
            ("协作奖励计划（有数据授权条件）", "https://ark.volcengine.com/region:cn-beijing/docs/collaboration-reward-program"),
        ],
        "tier_caveats": ["免费推理试用按模型分开，仅抵扣符合条件的在线推理；批量推理、插件和缓存存储等费用另计。"],
    },
    "zhipu_glm": {
        "category": "domestic",
        "display_name": "智谱 GLM",
        "openai_compat": {
            "summary": "4.x 代 Flash 0 元（5.x 旗舰付费）",
            "api_key_label": "控制台申请",
            "api_key_url": "https://bigmodel.cn/usercenter/apikeys",
            "base_url": "https://open.bigmodel.cn/api/paas/v4",
            "models": "`glm-4.7-flash`, `glm-4-flash-250414`, `glm-4v-flash`",
        },
        "free_quota": "新用户资源包**以注册后控制台到账为准**：历史官方页曾写「注册得 2000 万 Tokens」，但**现行定价页与特惠区已不再公示该数额**（2026-11-03 复核，只看到 7 折付费资源包与邀请奖励）；免费模型本身不需要资源包",
        "validity": "免费模型长期 0 元但**会换代**：旧版下线后请求自动路由到新版（如 GLM-4.5-Flash 2026-01-30 下线后自动路由至 GLM-4.7-Flash），旧 model id 可能失效",
        "free_models": [
            "**免费的是 4.x 代 Flash，不含 5.x 新旗舰**：`glm-4.7-flash`（30B 级、200K 上下文、Agentic Coding 强化；GLM-4.5-Flash 下线后自动路由至此）、`glm-4-flash-250414`（智谱首个免费大模型 API）、`glm-z1-flash`（推理）—— 0 元",
            "视觉（4.x 代）：`glm-4v-flash`（首个免费图像理解模型）、`glm-4.6v-flash`、`glm-4.1v-thinking-flash` —— 0 元",
            "多模态生成：`CogView-3-Flash`（图像）、`CogVideoX-Flash`（视频）—— 0 元",
            "**当前旗舰 `glm-5.3-flash`（1M 上下文、原生多模态）是付费模型**，定价为 GLM-5.3 的 1/10，免费层不覆盖；`glm-5.3` / `glm-5.2` 同为付费（资源包抵扣以控制台券面为准）",
        ],
        "tier_caveats": [
            "**版本代差**：0 元只覆盖 4.x 代，最新一代 5.x（GLM-5.3 / GLM-5.3-Flash）全部收费；想要最新模型只能付费（新用户资源包是否到账以控制台为准）",
            "**限速按模型独立设置且数值不公开**：官方速率限制文档未给统一 RPM/TPM 数值，需登录控制台「速率限制」页查看本账户额度；触发限流返回错误码 1302、平台过载返回 1305；可申请提并发（10 个工作日审核）",
            "**旧模型会下线**：GLM-4.5-Flash 已于 2026-01-30 下线（自动路由至 4.7-Flash）；调用方不应把免费 model id 写死，需关注官方下线公告",
            "新用户资源包（历史说法「2000 万 Tokens + 120 次图像/视频」）**现行定价页已不再公示**，以注册后控制台到账为准；免费模型本身不消耗资源包",
        ],
        "preconditions": "注册并完成实名认证",
        "promotions": "活动专区公开宣传邀请好友注册认证最高可得 2 亿 Tokens 资源包，详细资格待核。GLM Coding「拼好模」是独立付费订阅优惠：受邀者首单 9 折，邀请人满 3 个有效付费好友后发放首单实付金额 10% 赠金，非无门槛免费 API。",
        "invite_reward": "官方活动专区公开宣传邀请好友注册认证最高可得 2 亿 Tokens 资源包；个人实际发放额度、活动期限、适用模型及双方领取条件须登录查看，不再采用旧前端文案中的固定金额。",
        "student_benefit": "未核实当前学生专属 API 免费额度；教育专区若有付费优惠，以实际资格与页面规则为准。",
        "notes": "免费模型价格以官方 API 价表为准；已列入历史模型区的型号仍须核对生命周期公告。",
        "links": [
            ("官方主页", "https://bigmodel.cn/"),
            ("官方 API 定价（包括免费模型）", "https://docs.bigmodel.cn/cn/guide/start/pricing"),
            ("活动专区", "https://www.bigmodel.cn/special_area"),
            ("Coding Plan 拼好模（付费订阅）", "https://docs.bigmodel.cn/cn/coding-plan/credit-campaign-rules"),
            ("API Key 申请直达", "https://bigmodel.cn/usercenter/apikeys"),
            ("免费模型 GLM-4.7-Flash 文档", "https://docs.bigmodel.cn/cn/guide/models/free/glm-4.7-flash"),
            ("免费模型 GLM-4V-Flash 文档", "https://docs.bigmodel.cn/cn/guide/models/free/glm-4v-flash"),
            ("速率限制说明（1302/1305 错误码）", "https://docs.bigmodel.cn/cn/api/rate-limit"),
        ],
    },
    "longcat_meituan": {
        "category": "domestic",
        "display_name": "美团 LongCat",
        "free_quota": "公开 FAQ 与更新日志未确认新账户自动获赠或定期刷新额度。定价入口会跳转到美团登录，当前账户福利需在登录后核对。",
        "validity": "公开文档的 30 日有效期适用于购买的 Token 资源包；到账赠额按账户显示",
        "free_models": [
            "LongCat 开放平台 —— 模型 API 采用按量计费或购买 Token 资源包；控制台另有活动额度",
        ],
        "tier_caveats": [
            "官方更新日志中的每日体验额度属于旧 LongCat-2.0-Preview 内测，不能沿用于现行 LongCat-2.5。",
            "开放平台协议提到免费额度，以产品页公示为准。公开 FAQ 未说明所有新账号的到账条件或重置周期。",
        ],
        "preconditions": "注册并登录开放平台（定价与资源包页需登录查看）",
        "promotions": "公开文档仅确认按量计费和 Token 资源包规则；账号邀请活动须登录核对，不据此确认免费赠额。",
        "invite_reward": "邀请入口须登录美团账号，公开页面未能核实当前金额、适用条件或有效期。",
        "notes": "兼容 OpenAI 接口格式；缓存命中（Cache Hit）部分按更低费率计费。",
        "links": [["官方 FAQ", "https://longcat.chat/platform/docs/zh/FAQ.html"], ["按量计费", "https://longcat.chat/platform/docs/zh/api-pay-as-you-go"], ["Token 资源包", "https://longcat.chat/platform/docs/zh/token-pack"], ["邀请活动（需登录）", "https://longcat.chat/platform/referral"], ["开放平台协议", "https://longcat.chat/platform/private/zh/"]],
    },
    "aliyun_qwen": {
        "category": "domestic",
        "display_name": "通义千问 (阿里云)",
        "openai_compat": {
            "summary": "每模型 100 万 / 90 天（北京区）",
            "api_key_label": "控制台申请",
            "api_key_url": "https://bailian.console.aliyun.com/?apiKey=1",
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "models": "`qwen3.8-max`, `qwen-plus`",
        },
        "free_quota": "**无独立注册赠金 / 代金券**；免费额度即按模型发放的 tokens（见左栏，官方免费额度文档 help.aliyun.com/zh/model-studio/new-free-quota）",
        "validity": "**90 天**（自额度发放起）",
        "free_models": [
            "自研旗舰 `qwen3.8-max` 及 Qwen3 系列、Qwen-Coder 系列 —— 新用户**每个模型 100 万 tokens** 免费额度，**有效期 90 天**，**仅限北京区域**（开通模型后自动生效，无需领取）",
            "托管第三方模型（DeepSeek-V4、GLM 等）—— 同样按**每模型 100 万 tokens / 90 天 / 北京区域**规则享受，各模型额度独立计算",
        ],
        "tier_caveats": [
            "**额度按模型独立发放，不是账号总额**：每个模型各 100 万 tokens / 90 天，几十个模型各领各的；过期或用完即止，不可结转",
            "**仅限北京区域**：跨区域调用不扣免费额度、会直接按后付费计费",
            "开通模型时务必勾选「免费额度用完即停」，否则超额自动转付费；无独立注册代金券",
        ],
        "preconditions": "注册阿里云账号；免费额度按官方文档规则开通模型服务后即可使用",
        "promotions": "阿里云云大使是独立的付费推广计划，并非千问 AI 平台注册赠额；其他福利须有对应产品的官方条款。",
        "invite_reward": "阿里云云大使按符合条件的付费产品返佣，2026 年 5 月起不再按等级确定返利；具体产品与比例见每月官方规则。不能将其认作千问 AI 平台免费额度。",
        "notes": "建议在控制台开启“免费额度用完即停”避免超额扣费；跨区域调用不扣免费额度。",
        "links": [
            ("阿里云云大使返佣规则（非千问免费额度）", "https://help.aliyun.com/zh/document_detail/125318.html"),
            ("免费额度官方文档", "https://help.aliyun.com/zh/model-studio/new-free-quota"),
            ("API Key 申请直达", "https://bailian.console.aliyun.com/?apiKey=1"),
            ("模型服务控制台", "https://bailian.console.aliyun.com/"),
            ("千问 AI 平台（开发者工作台）", "https://platform.qianwenai.com/home"),
            ("千问 AI 平台地域与接入地址", "https://platform.qianwenai.com/docs/developer-guides/getting-started/regions"),
            ("千问 AI 平台免费额度", "https://platform.qianwenai.com/docs/resources/free-quota"),
            ("千问 AI 平台最新模型", "https://platform.qianwenai.com/docs/developer-guides/getting-started/latest-model"),
        ],
    },
    "baidu_qianfan": {
        "category": "domestic",
        "display_name": "文心 ERNIE (百度千帆)",
        "openai_compat": {
            "summary": "17 个模型各 100 万 / 3 个月",
            "api_key_label": "控制台申请",
            "api_key_url": "https://console.bce.baidu.com/qianfan/overview",
            "base_url": "https://qianfan.baidubce.com/v2",
            "models": "`ernie-5.0`, `ernie-4.5-turbo`, `ernie-x1.1`",
        },
        "free_quota": "完成实名认证另送 **20 元代金券**（有效期 1 个月）；模型免费 tokens 见左栏（官方免费额度文档 cloud.baidu.com/doc/qianfan/s/Imi2rpirg）",
        "validity": "模型免费额度 **3 个月**；代金券 **1 个月**",
        "free_models": [
            "**17 个模型**（含 `ERNIE 5.1`、`ERNIE 5.0`、`ERNIE X1.1`、`ERNIE 4.5-Turbo` 等）—— 新用户**每个模型赠送 100 万 tokens，有效期 3 个月**",
            "旧 ERNIE-Speed/Lite/Tiny 永久免费模型**已下架**，平台当前无永久免费模型",
        ],
        "tier_caveats": [
            "**17 个模型各 100 万 tokens / 3 个月**，额度按模型独立计算；另送的 20 元代金券只有 **1 个月**有效期",
            "旧 ERNIE-Speed / Lite / Tiny **永久免费模型已下架**，平台当前无永久免费层，额度用尽需开通付费",
        ],
        "preconditions": "百度智能云注册并完成实名认证",
        "promotions": "不定期发放算力代金券，以控制台活动页为准。",
        "notes": "免费额度直接扣减，剩余量可在控制台计费中心查看；额度用尽后需开通付费。",
        "links": [
            ("千帆免费额度官方文档", "https://cloud.baidu.com/doc/qianfan/s/Imi2rpirg"),
            ("API Key / 控制台直达", "https://console.bce.baidu.com/qianfan/overview"),
            ("千帆产品页", "https://cloud.baidu.com/product/qianfan.html"),
            ("千帆控制台", "https://console.bce.baidu.com/qianfan/"),
        ],
    },
    "ant_dtmaas": {
        "category": "domestic",
        "display_name": "蚂蚁数科 Ling",
        "openai_compat": {
            "summary": "新客 ¥0 领取 1,000 Credits（一次性）",
            "api_key_label": "控制台获取对应套餐 API Key",
            "api_key_url": "https://maas.antdigital.com/dt-maas-docs/console/api-key",
            "base_url": "https://maas-api.antdigital.com/v1",
            "models": "`ling-3.2-air`, `qwen3.7-plus`, `deepseek-v4.1-flash-1017`（以对应套餐可用模型为准）",
        },
        "free_quota": "Token Plan for Agent 官方定价卡：**新客 ¥0 领 1,000 Credits，新客限 1 次**。文本、代码、图像、视频、语音及向量等套餐内模型共用，不是每个模型单独赠送。",
        "validity": "新客赠额有效期未在免费卡明确公示，以领取后控制台为准；`lingsante-3.1-flash` 免费期截至北京时间 2027-01-04 10:00。",
        "free_models": [
            "Agent 新客 Credits 可按套餐规则抵扣其支持的文本/代码等模型调用，具体可用模型及消耗以控制台为准；不等于模型永久免费。",
            "`lingsante-3.1-flash` —— 限时免费，官方公告将于北京时间 **2027-01-04 10:00** 开始按量计费。",
        ],
        "tier_caveats": [
            "官方定价卡的约 2,000 次对话、48 张高清图或 10 秒视频是分别消耗同一份 1,000 Credits 的估算，不能叠加；实际消耗与模型和输入输出等有关。",
            "Token Plan for Agent、旧 Prompt 计量的 Token Plan 与按量付费是不同计费方式。必须使用 Agent 套餐专属 API Key；通用按量付费 Key 不抵扣套餐。Agent Credits 用尽后是否硬停尚未明确公示，不保证自动停费。旧 Prompt 套餐 FAQ 则明确：若开通按量付费，调用非套餐模型或耗尽周期额度仍可能计费。",
            "另一 Token Plan 官方文档列出 ¥0/月、100 次模型调用/5 小时、每周上限 1,000 次的免费版；现时新客开通资格尚未在控制台核实，不计为已验证常设免费权益。",
        ],
        "preconditions": "注册、登录后领取免费版；新客限一次。实名、绑卡或具体支付验证要求须以账户开通流程为准，尚未证实免绑卡。",
        "notes": "DTMaaS 提供自研 Ling 与聚合推理服务；OpenAI Chat Completions 兼容。官方公开页面尚未核实邀请奖励数额、领取窗口及有效期，不采用第三方邀请码。",
        "links": [
            ("官方套餐价格与免费领取", "https://maas.antdigital.com/pricing"),
            ("Token Plan for Agent（Credits、可用模型）", "https://maas.antdigital.com/dt-maas-docs/token-plan-agent"),
            ("Token Plan（Prompt 计量）", "https://maas.antdigital.com/dt-maas-docs/token-plan"),
            ("API Key 类型与获取", "https://maas.antdigital.com/dt-maas-docs/console/api-key"),
            ("OpenAI 兼容接入示例", "https://maas.antdigital.com/dt-maas-docs/agent-guides/opencode"),
            ("按量 API 定价", "https://maas.antdigital.com/dt-maas-docs/billing"),
            ("LingSante-3.1-Flash 退出免费期公告", "https://maas.antdigital.com/dt-maas-docs/updates/lingsante-3-1-flash-free-ending"),
            ("官方产品动态", "https://maas.antdigital.com/dt-maas-docs/updates"),
        ],
    },
    "tencent_hunyuan": {
        "category": "domestic",
        "display_name": "腾讯混元 (TokenHub)",
        "free_quota": "TokenHub 新人免费体验包活动截至 2026-12-31；每个主账号一次，语言模型与多模态理解模型均列有 100 万 Tokens 免费体验额度，主账号共享。",
        "validity": "语言和多模态理解模型免费额度自领取起 1 年；领取活动截至 2026-12-31。",
        "free_models": [
            "所有语言模型均提供 100 万 Tokens 免费体验额度，有效期 1 年；主账号共享，单模型只能领取一次，以控制台为准。",
            "所有多模态理解模型均提供 100 万 Tokens 免费体验额度，有效期 1 年；具体视觉生成模型另见官方分项额度。",
        ],
        "tier_caveats": [
            "不要把主账号共享额度误算成各模型独立赠额；每个账号每个模型仅可领取一次。",
            "默认免费额度耗尽且未开后付费时停止调用。旧 Hunyuan-Lite / Standard 已下线。",
        ],
        "preconditions": "腾讯云注册、实名认证并开通 TokenHub；付款方式要求以账户为准。",
        "promotions": "新人活动截至 2026-12-31；支持从模型广场、开通管理领取，支持免费体验的模型首次调用可自动领取。",
        "notes": "兼容 OpenAI 格式 API；免费体验额度按最新官方文档和控制台为准。",
        "links": [
            ("新人免费体验包官方文档", "https://cloud.tencent.com/document/product/1823/130053"),
            ("TokenHub 快速入门", "https://cloud.tencent.com/document/product/1823/130058"),
            ("计费方式", "https://cloud.tencent.com/document/product/1823/130054"),
        ],
    },
    "minimax": {
        "category": "domestic",
        "display_name": "MiniMax (稀宇科技)",
        "openai_compat": {
            "summary": "新用户 Token Plan 订阅/体验",
            "api_key_label": "控制台申请",
            "api_key_url": "https://platform.minimax.cn/console/keys?tab=api-keys",
            "base_url": "https://api.minimax.cn/v1",
            "models": "`MiniMax-M3`, `MiniMax-M2.7`",
        },
        "free_quota": "**无公开注册赠金**：现行官方文档目录中无注册赠送代金券页面（历史“注册送券/90 天”说法无法复核，不予采信），以控制台实际到账为准",
        "validity": "以账户内券面标注为准",
        "free_models": [
            "**无免费模型层**：当前旗舰 `MiniMax-M3`（官方原文：全新 MSA 注意力架构、1M 上下文、原生多模态 Coding/Agentic 模型）、`MiniMax-M2.7`/M2.7-highspeed，以及视频 `H3`、`speech-2.8`、`music-3.0` 均为付费（Token Plan 订阅或积分包）",
            "M2.5/M2.1/M2 已归入 Legacy，MiniMax-Text-01 与 abab6.5s 已下架",
        ],
        "preconditions": "账号注册并完成实名认证",
        "promotions": "**Token Plan 订阅**（官方定价文档）：Plus ¥49/月、Max ¥119/月、Ultra ¥469/月，覆盖 M3/M2.7/图像/语音（H3 视频、音色克隆等特殊模型除外）；预付积分包 1,000 积分 = ¥7，有效期 365 天。",
        "notes": "“Builder 共建者邀请返券”在现行官方文档中无入口记载；开放平台文档站已统一至 platform.minimax.cn/docs（旧域名 platform.minimaxi.com 全站 301 跳转至此）。",
        "links": [
            ("API Key 申请直达", "https://platform.minimax.cn/console/keys?tab=api-keys"),
            ("模型介绍文档", "https://platform.minimax.cn/docs/guides/models-intro"),
            ("Token Plan 定价", "https://platform.minimax.cn/docs/m-plan/intro"),
            ("官方网站", "https://www.minimax.cn/"),
        ],
    },
    "moonshot_kimi": {
        "category": "domestic",
        "display_name": "Kimi (月之暗面)",
        "openai_compat": {
            "summary": "实名送 15 元券（1M 长上下文）",
            "api_key_label": "控制台申请",
            "api_key_url": "https://platform.kimi.com/console/api-keys",
            "base_url": "https://api.moonshot.cn/v1",
            "models": "`kimi-k2.7-code`, `kimi-k2.6`",
        },
        "free_quota": "实名认证赠送 **15 元代金券**（官方账号与支付文档原文：“认证成功后会为您赠送 15 元代金券，可用于支持该代金券的模型”）；有效期官方未载明，以券面标注为准",
        "validity": "以券面标注为准（官方文档未载明有效期）",
        "free_models": [
            "`kimi-k2.7-code`（含 highspeed 版）、`kimi-k2.6`（256K）—— 付费模型，**可用 15 元代金券抵扣**",
            "`kimi-k3`（2.8 万亿参数、原生视觉理解、上下文 1,048,576 tokens；输入 ¥20/输出 ¥100 每百万、缓存命中 ¥2）—— 付费，且官方原文**“Kimi K3 不支持使用新用户代金券”**，需充值解锁",
            "旧 `moonshot-v1` 全系列与 `kimi-k2.5` 已于 **2026-08-31 下线**（调用返回 404）",
        ],
        "tier_caveats": [
            "送的是 **15 元代金券而非免费模型**；`kimi-k3` 官方明确**不支持新用户代金券**，必须充值才能用",
            "代金券有效期官方文档未载明，以券面标注为准；旧 moonshot-v1 全系列、kimi-k2.5 已下线",
        ],
        "preconditions": "国内注册并完成实名认证",
        "promotions": "官方原文：**“Kimi K3 不支持使用新用户代金券”**，需充值后解锁；充值返券活动在官方财务文档中无记载。",
        "invite_reward": "**邀请活动官方页不存在**：第三方情报库所指 `platform.kimi.com/docs/guide/invite-rewards` 已 308 重定向到 `/docs/get-api-key`；所称「邀请双方各得 240 元」不予采信。",
        "notes": "开放平台已统一至新域名 platform.kimi.com（moonshot.cn 入口均跳转至此）。",
        "links": [
            ("免费测试权益（首充券规则）", "https://www.kimi.com/help/kimi-api/api-free-trial"),
            ("API Key 管理直达", "https://platform.kimi.com/console/api-keys"),
            ("API Key 获取指南", "https://platform.kimi.com/docs/get-api-key"),
            ("账号与支付（15 元代金券说明）", "https://platform.kimi.com/docs/guide/account-and-payments"),
            ("模型列表", "https://platform.kimi.com/docs/models"),
            ("K3 定价", "https://platform.kimi.com/docs/pricing/chat"),
        ],
    },
    "ppio": {
        "category": "domestic",
        "display_name": "PPIO 派欧云 (分布式大模型算力)",
        "free_quota": "未核实普遍适用的注册赠额或免费模型；部分官方合作教程宣传渠道专属代金券，但公示的领取页与教程金额不同，暂不列为可领取额度。",
        "validity": "合作渠道活动的领取期限、券有效期及抵扣范围尚未核实。",
        "free_models": [
            "**无免费模型层**，全部按量付费：DeepSeek V4 Pro/Flash/Vision Exp、V3.2、DeepSeek OCR 2；Qwen3.8 Max/Flash、Qwen3.7 Max、Qwen3 Coder Next；GLM 5.3/5.2/5.1；Kimi K3/K2.7 Code/K2.6；MiniMax-M3/M2.7；小米 MiMo V2.5/Pro；Fusion 融合模型（Beta）。**清单中已无 Llama**",
        ],
        "preconditions": "注册账号并绑定手机号；按量付费",
        "promotions": "提供付费 Token Plan。OpenDesign、Nod、Kilo Code、OMP、Strix、Zed 六份官方接入指南宣传渠道专属 50 元券，注册页仅展示通用受邀 5 元文案；实际到账、叠加、期限与范围待核。Trae 接入教程另称邀请码可领 15 元，现行资格待核。",
        "notes": "分布式 GPU 云，OpenAI 兼容接口，国内多节点加速。",
        "links": [
            ("Kilo Code 官方接入指南（渠道券待核）", "https://ppio.com/docs/third-party/kilo-code.md"),
            ("OpenDesign 官方接入指南（渠道券待核）", "https://ppio.com/docs/third-party/open-design.md"),
            ("Nod 官方接入指南（渠道券待核）", "https://ppio.com/docs/third-party/nod-use.md"),
            ("大模型 API 定价与模型清单", "https://ppio.com/ai-computing/llm-api"),
            ("官方公告（活动记录）", "https://ppio.com/docs/announcement/announcement.md"),
            ("Token Plan", "https://ppio.com/token-plan"),
        ],
    },
    "deepseek": {
        "category": "domestic",
        "display_name": "DeepSeek (深度求索)",
        "free_quota": "**无公开赠送政策**：现行官方定价页与更新日志均无新用户赠送 token 政策（历史“500 万 tokens/30 天”无法复核，不予采信）；账户扣费顺序中存在“赠送余额”项，实际以注册后账户到账为准",
        "validity": "以账户内余额标注为准",
        "free_models": [
            "**无免费模型层**，当前在架仅 V4 系列且按量计费：`deepseek-v4-flash`（DeepSeek-V4-Flash-0731）、`deepseek-v4-pro`（DeepSeek-V4-Pro-0813，2026-08-13 GA）、`deepseek-v4-flash-vision-exp`；上下文 1M（最大输出 384K）",
            "峰谷定价（元/百万 tokens，高峰=北京时间工作日 9:00–12:00、14:00–18:00）：v4-flash 输出 9.0 高峰/4.5 空闲、缓存命中输入低至 0.05；v4-pro 输出 27.0/13.5",
            "旧 `deepseek-chat`/`deepseek-reasoner` 已于 **2026-07-24 停用**（过渡期分别指向 v4-flash 的非思考/思考模式）",
        ],
        "preconditions": "注册平台账号；按量计费，并发限制随账户充值等级（Tier）提升",
        "promotions": "实行**峰谷定价**（元/百万 tokens，高峰为北京时间工作日 9:00–12:00、14:00–18:00）：v4-flash 输出 9.0（高峰）/4.5（空闲），缓存命中输入低至 0.05；v4-pro 输出 27.0/13.5。",
        "notes": "V3/R1 时代价格（缓存 0.5 元、输出 8 元）已作废；官方无 RSS，更新见 updates 页。",
        "links": [
            ("定价文档（人民币峰谷价）", "https://api-docs.deepseek.com/zh-cn/quick_start/pricing"),
            ("API Key 管理", "https://platform.deepseek.com/api_keys"),
            ("更新日志", "https://api-docs.deepseek.com/zh-cn/updates/"),
            ("API 平台", "https://platform.deepseek.com/"),
        ],
    },
    "iflytek_spark": {
        "category": "domestic",
        "display_name": "科大讯飞星火 (Spark API)",
        "free_quota": "**无独立注册赠金**；唯一免费项为星火 Lite（额度需在星火产品页领取，规则以领取页为准）；进阶版本无公开赠送额度记载",
        "validity": "Lite 免费额度以产品页领取规则为准（官方文档无“永久”字样）",
        "free_models": [
            "**星火 Lite** —— 官方 HTTP 调用文档原文“具有更高的响应速度，**支持免费使用**”，免费额度在星火产品页领取（QPS/限速以领取页规则为准）",
            "付费版本：Pro、Pro-128K、Max、Max-32K、**4.0 Ultra**（已升级至 X1.5 快思考模式），另有深度推理 **X2** 产品线；Max 套餐将于 **2026-03-10 下线**并合并至 Ultra",
        ],
        "tier_caveats": [
            "免费的只有**星火 Lite 一个模型**，且额度**必须先到星火产品页手动领取**（不是注册自动到账）；QPS / 限速以领取页规则为准",
            "进阶版本（Pro/Max/4.0 Ultra 等）无公开免费额度",
        ],
        "preconditions": "讯飞开放平台注册并实名认证",
        "promotions": "面向教育、政企与开发者提供专项适配；支持语音/多模态混合调用。",
        "notes": "旧档案“Lite 1–3 QPS”“X2-VL”“V2.0/V3.5”等名称/数字在现行文档中无记载（V3.5 即 Max 的 model 参数 generalv3.5）。",
        "links": [
            ("星火 API 产品页（免费额度领取）", "https://xinghuo.xfyun.cn/sparkapi"),
            ("HTTP 调用文档（模型版本说明）", "https://www.xfyun.cn/doc/spark/HTTP%E8%B0%83%E7%94%A8%E6%96%87%E6%A1%A3.html"),
            ("控制台", "https://console.xfyun.cn/"),
        ],
    },
    "iflytek_maas": {
        "category": "domestic",
        "display_name": "讯飞星辰",  # 平台名 MaaS 不进展示名（测试禁平台堆叠），细节在 notes
        "free_models": [
            "Spark-X2.6 —— 官方年终活动「注册即享」列出 **10 亿 Tokens**，由 MaaS 入口手动领取。",
        ],
        "free_quota": "官方活动列有注册后领取的 Spark-X2.6 专项 10 亿 Tokens。公开规则未确认通用注册余额或周期刷新。",
        "validity": "官方注册权益区未公示领取截止日或到账后有效期。传闻中的 31 天尚未核实，以登录后所领权益的条款为准。",
        "tier_caveats": [
            "公开活动页和 MaaS 首页都列出 10 亿 Tokens。领取到账、个人资格与有效期未在未登录页面显示。",
            "官方 Token Plan 文档只覆盖**付费订阅套餐**：按积分统一计量、不同模型消耗不同积分，且按时段系数浮动（工作日 08:00-22:00 为 1.0 倍，其余时段 0.8 倍）；不能据此推断免费权益",
        ],
        "preconditions": "讯飞账号（手机号/微信）注册 + 个人实名认证",
        "promotions": "年终活动的注册权益列出 10 亿 Tokens。实付满额礼包与 Token Plan 折扣另有付费条件。",
        "notes": "与「科大讯飞星火 (Spark API)」是两个平台：星火 API 在 xinghuo.xfyun.cn，星辰 MaaS 在 maas.xfyun.cn，模型广场为聚合式；官方 Token Plan 文档（www.xfyun.cn/doc/spark/TokenPlan.html）可核实的是付费套餐积分规则与计费公式，模型清单需登录模型广场查看",
        "links": [
            ("官方活动注册权益", "https://static.xfyun.cn/activities/promotion#promotion-register"),
            ("MaaS 活动领取入口", "https://maas.xfyun.cn/overview"),
            ("模型广场", "https://maas.xfyun.cn/modelSquare"),
            ("Token Plan 使用文档（付费套餐积分规则 / 计费公式）", "https://www.xfyun.cn/doc/spark/TokenPlan.html"),
        ],
    },
    "streamlake": {
        "category": "domestic",
        "display_name": "StreamLake (快手万擎)",
        "free_quota": "免费资源包**分批发放**（初识礼包/探索礼包/首金礼包）：官方免费资源包文档原文“注册并开通服务，即可分批获得一定额度的免费调用模型推理服务的次数”“免费额度仅限基础模型推理使用”“具体发放额度以活动说明为准”",
        "validity": "各资源包有效期以活动说明为准（官方文档无“永久免费”表述）",
        "free_models": [
            "**基础模型推理** —— 注册开通后分批获得免费调用次数（不可抵扣 Batch 批量推理；具体次数以活动说明为准）",
            "在架模型：自研 `KAT-Coder-Pro-V2.5`/`KAT-Coder-Air-V2.5`（均为 256K 上下文/80K 输出）及托管 DeepSeek-V4-Flash/Pro、GLM-5.x、MiniMax-M2.x、Kimi-K2.x、MiMo-V2-Pro、Qwen3、Keye-VL 等；KAT-Coder V1 已下线，“快意 KwaiYii”已不在模型列表",
        ],
        "tier_caveats": [
            "免费额度**分批发放**（初识礼包 / 探索礼包 / 首金礼包），各资源包有效期以活动说明为准 —— 官方文档**无「永久免费」表述**",
            "免费额度**仅限基础模型推理**，且**不可抵扣 Batch 批量推理**调用",
            "具体发放额度官方文档未写明（原文「以活动说明为准」）；「Air 永久免费」「Pro 送 2000 万 tokens / 30 天」无官方依据，不予采信",
        ],
        "preconditions": "注册 StreamLake 账号并开通服务",
        "promotions": "免费额度不可抵扣批量推理（Batch）调用；快手旗下代码与推理模型平台。",
        "notes": "“Air 永久免费”“Pro 送 2000 万 tokens/30 天”无官方依据（原活动说明页已 404），不予采信。",
        "links": [
            ("官方主页", "https://www.streamlake.com/"),
            ("免费资源包说明", "https://www.streamlake.com/document/WANQING/mdsor5767ob7s796sp6"),
            ("模型列表文档", "https://www.streamlake.com/document/WANQING/mdrax1ixkgpgh1ms1na"),
        ],
    },
    "china_telecom_tianyi": {
        "category": "domestic",
        "display_name": "中国电信 (天翼云 / 息壤智算)",
        "free_quota": "注册并完成实名认证，**最高可得 2000 元试用体验金**（天翼云试用中心官方原文）；有效期以试用中心规则为准",
        "validity": "试用体验金与 tokens 有效期以试用中心规则为准",
        "free_models": [
            "星辰大模型专区托管 GLM、DeepSeek V4/V3.2、Qwen 系列 —— 专区设有 **50 万免费 tokens** 领取入口（以体验中心实际到账为准）",
            "电信自研 `TeleChat3`（TeleChat3-36B-Thinking、TeleChat3-Coder-36B 等）由 Tele-AI 发布并开源在 Hugging Face，**非息壤在售清单**（可自行下载部署）",
            "注意：**2500 万 tokens 对应的是 29.9 元/月付费套餐（畅享版），不是免费额度**；Token Plan 轻享版 9.9 元/月含 1000 万 tokens（限 DeepSeek V3.2）",
        ],
        "tier_caveats": [
            "「最高 2000 元」是试用中心**多档活动的上限、不是注册即得全额**，实际到账金额与有效期以试用中心规则为准",
            "星辰大模型专区另有 50 万 tokens 领取入口；注意 2500 万 tokens 对应的是 **29.9 元/月付费套餐**，不是免费额度",
        ],
        "preconditions": "实名认证天翼云账号",
        "promotions": "Token Plan 订阅：轻享版 **9.9 元/月含 1000 万 tokens**（限 DeepSeek V3.2）、畅享版 29.9 元/4000 万、尊享版 49.9 元/8000 万。",
        "notes": "旧档案“2500 万 tokens 免费包”有误：2500 万对应的是 29 元/月付费套餐，非免费额度。",
        "links": [
            ("试用中心（2000 元体验金）", "https://www.ctyun.cn/act/trial/central"),
            ("星辰大模型专区", "https://www.ctyun.cn/act/AI/zhuanxiang"),
            ("Tele-AI 官方文档站", "https://www.teleai.com.cn/docOverview"),
        ],
    },
    "sensetime_sensenova": {
        "category": "domestic",
        "display_name": "商汤 日日新 (SenseNova)",
        "free_quota": "**Token Plan 公测期免费（¥0/月，限时放量）**：通用积分池滚动 **5 小时 120,000 积分 + 每周 1,200,000 积分**；Flash-Lite 专属池 5 小时 60,000 + 每周 600,000（官方文档 2026-10-27 调整原文）；无独立注册赠金",
        "validity": "公测期滚动有效（5 小时 / 周双层窗口）；公测结束后付费档位上线，规则以官方公告为准",
        "free_models": [
            "**公测期用量免费抵扣，覆盖自研 + 第三方旗舰**（均按积分扣减）：`sensenova-6.8-flash`、`sensenova-6.8-flash-lite`、`sensenova-u1.5-lite` / `u1.5-fast`（图像创作）、`deepseek-v4-flash`（0731）、`deepseek-flash`（V4.1 Flash 1017）、`glm-5.2`、`kimi-k3` —— 单账号最多 **20 个 API Key**",
            "接入方式：OpenAI 兼容，Base URL `https://token.sensenova.cn/v1`；控制台创建 `sk-` 开头密钥",
        ],
        "tier_caveats": [
            "免费仅限 **Token Plan 公测期**：通用池 5 小时 120,000 / 周 1,200,000 积分，官方明确「当前额度和活动规则属于公测期权益」，后续调整会提前通知——**公测结束后可能取消或改价**",
            "按积分而非 token 计量，不同模型积分单价不同；5 小时 + 周双层窗口，余额/扣减记录在 TokenPlan 账户页查看",
            "单账号最多 20 个 API Key；需完成手机号验证",
            "**第三方模型实测容易 429**：官方把 429 定义为 `quota_exceeded_error`（速率 / 额度超限，建议指数退避重试），但未公布各模型 RPM；实际使用中非 `sensenova-6.8-flash` 的模型（DeepSeek / GLM / Kimi）更容易触发——批量与高并发优先用自研模型，并自建退避重试",
        ],
        "preconditions": "注册并完成手机号验证，控制台创建 API Key（`sk-` 开头）",
        "promotions": "公测阶段 Token Plan 免费；正式商用定价以官方后续公告为准。",
        "notes": "按积分而非直接 token 计费，不同模型积分单价不同；不同模型从同一个通用积分池扣减。",
        "links": [
            ("Token Plan 官方页", "https://www.sensenova.cn/token-plan"),
            ("API 文档（积分规则 / 模型总览）", "https://platform.sensenova.cn/docs"),
            ("官方主页", "https://www.sensenova.cn/"),
            ("大装置控制台", "https://console.sensecore.cn/"),
        ],
    },
    "moss": {
        "category": "domestic",
        "display_name": "复旦 MOSS (MOSI)",
        "openai_compat": {
            "summary": "Nex-N2.6 自 2026-11-25 21:00（北京时间）起计费（限时六折）",
            "api_key_label": "控制台创建",
            "api_key_url": "https://platform.moss.cn/app/api-keys/",
            "base_url": "https://api.mosi.cn/v1",
            "models": "`nex-n2.6`, `nex-n2.6-2026-11-05`",
        },
        "free_quota": "官方公开文档未见账户级注册赠金说明；模型限免见「免费模型与额度」",
        "validity": "两款 MOSS-VL 视觉模型限时 0 积分，官方未公布截止日",
        "free_models": [
            "**限时免费 0 积分**：`moss-vl-1.0`（Beta，文本指令和图片／视频转为文本，`POST /v1/responses`）、`moss-vl-realtime-1.0`（Beta，连续图片帧和文本转为增量文本，WebSocket `/v1/realtime`）",
            "**Nex-N2.6 API 计费**：自 2026-11-25 21:00（北京时间）起按量计费。官方六折价每百万 token 为输入 ¥0.48（缓存命中 ¥0.138）、输出 ¥1.68，实际按积分结算。",
            "**其他付费模型**：实时交互 MOSS-Live-1.0（¥0.15/分钟＝3 积分/分钟）；TTS 系列 MOSS-TTS-2.0-Flash-Preview / moss-tts-1.5-flash / moss-tts-1.0-pro / moss-ttsd-1.0 / moss-voice-generator-1.0（¥1.20/万字符＝24 积分/万字符）；转写 moss-transcribe-diarize-pro（¥1.20/小时＝24 积分/小时）；文生图 moss-image-base-1.0 / moss-image-sft-1.0（低分辨率 ¥0.12/张＝2.40 积分，高分辨率 ¥0.18/张＝3.60 积分）",
        ],
        "tier_caveats": [
            "官方未公开统一 RPM/TPM/RPD 数值，实际限速以控制台及服务端错误码为准；`moss-vl-1.0` 走 Responses API，实时模型走 WebSocket，不能直接填入 Chat Completions 客户端",
            "两款视觉模型的限免无公开截止日。实时音视频交互、TTS、转写和文生图按积分计费。",
            "`nex-n2.6` 是**推理模型**：小 max_tokens 下 reasoning 吃满预算、content 为空（finish_reason=length），不是坏——要给足 max_tokens 才能拿到正文",
            "2026-11-12 实测模型列表出现 `tob-kimi-k3`（owned_by kimi），但该次测试账号调用返回 403 `forbidden`；这只说明该账号无权调用，其他账号的开放条件以官方授权为准，勿把「列表里可见」当成「能用」",
            "2026-11-12 的 API 实测响应未见计费字段；HTTP 200 本身不能证明免费，接入时须同时核对官方价格与控制台扣减记录",
        ],
        "preconditions": "注册 MOSS 开放平台账号并创建 API Key（`sk-` 开头），控制台获取；调用带 `Authorization: Bearer <key>`",
        "promotions": "官方为 Nex-N2.6、实时交互、语音生成、音频转写和文生图列出限时六折价。",
        "notes": "HTTP API origin 为 `https://api.mosi.cn`，OpenAI SDK base_url 为 `https://api.mosi.cn/v1`。Nex-N2.6 的计费公告与价格见官方模型详情页。",
        "links": [
            ("模型列表（官方全文，含计费标准）", "https://platform.moss.cn/docs/models"),
            ("Nex-N2.6 计费公告与价格", "https://platform.moss.cn/docs/models/nex-n2.6"),
            ("MOSS-MOVA-1.1 模型详情", "https://platform.moss.cn/docs/models/moss-mova-1.1"),
            ("官方价目表", "https://platform.moss.cn/pricing"),
            ("MOSS 开放平台", "https://platform.moss.cn/"),
            ("快速开始（API Key 与接入示例）", "https://platform.moss.cn/docs/getting-started/quickstart"),
            ("请求限制", "https://platform.moss.cn/docs/errors-and-limits/limits"),
        ],
    },
    "qiniu": {
        "category": "domestic",
        "display_name": "七牛云 Conatus",
        "free_models": [
            "**qiniu/conatus-free** —— 聚合多种顶级模型的统一入口（活动期对外只展示这一模型标识）；1M 上下文 / 128K 最大输出；支持工具调用、深度思考、图像理解、结构化输出",
        ],
        "free_quota": "活动期每日免费 Token 额度：已实名认证用户每日 **1 亿 Token**；任意一笔大于 100 元且已到账的充值（多笔不累计）后提升至每日 **10 亿 Token**；每日 00:00 重置、当日未用不结转；按输入+输出 Token 计量（缓存命中输入也计入）；不扣减账户余额、资源包、订阅额度或积分",
        "validity": "2026-10-24 00:00 至 2026-11-30 23:59（北京时间）；结束后停止调用，不自动转付费、不自动切换其他模型",
        "tier_caveats": [
            "免费额度按账号发放，同一账号下所有 API Key 共享；每日 00:00 重置、当日未用额度不结转",
            "额度用尽后请求被直接拒绝：不扣余额/资源包/订阅/积分，也不自动切换其他收费模型",
            "未登录/未实名认证不可调用（0 Token）；每日 10 亿档需满足单笔 >100 元充值门槛",
            "活动结束后即使仍有剩余额度也不能继续调用",
        ],
        "preconditions": "七牛云账号登录 + 实名认证；每日 10 亿档另需任意一笔大于 100 元已到账充值（多笔不累计）",
        "promotions": "1024 程序员节限时活动（2026-10-24 00:00 起，至 2026-11-30 23:59）",
        "openai_compat": {
            "summary": "实名每日 1 亿 Token；单笔充值满 100 元后每日 10 亿（活动至 11-30）",
            "api_key_label": "七牛云 API Key",
            "api_key_url": "https://portal.qiniu.com/",
            "base_url": "https://api.qnaigc.com/v1",
            "models": "qiniu/conatus-free",
        },
        "notes": "兼容 Completions 与 Messages 两种协议；活动页原文「本期不提供按量付费」，额度不足时须等次日 00:00 重置或按充值规则提升上限",
        "links": [
            ("Conatus Free 活动页（额度与规则全文）", "https://www.qiniu.com/ai/free-models/conatus-2026"),
            ("七牛云 AI 大模型页", "https://www.qiniu.com/ai"),
            ("控制台（额度查询 / API Key）", "https://portal.qiniu.com/"),
        ],
    },
    "zhinao_360": {
        "category": "domestic",
        "display_name": "360 智脑",
        "free_quota": "官方文档称新注册用户有一次性 50 元体验金，可用于文档翻译等指定服务；到账、适用范围和有效期以账户为准。",
        "validity": "体验金以控制台到账信息为准；Mem360 为限时免费",
        "free_models": [
            "文档翻译 API / 知识库 embedding —— 官方文档允许以新用户体验金抵扣指定用量",
            "Mem360 记忆库 —— 官方页面标注限时免费，当前条件以活动页为准",
            "通用模型推理按价格页计费",
        ],
        "preconditions": "360 账号注册并完成实名认证",
        "promotions": "集成 360 搜索增强能力；模型与价格以 /open/models 页面实时列表为准。",
        "notes": "自研模型与第三方托管模型同页计费，注意区分。",
        "links": [["模型目录", "https://ai.360.com/open/zh/models"], ["文档翻译试用金", "https://ai.360.com/docs/8256484m0"], ["Mem360 产品说明", "https://ai.360.com/docs/8257429m0"]],
        "tier_caveats": ["50 元体验金与 Mem360 限免是不同权益；体验金只按官方说明及控制台所列范围抵扣。"],
    },
    "china_mobile_moma": {
        "category": "domestic",
        "display_name": "中国移动 九天 (MoMA)",
        "free_quota": "中国移动集团公告确认 MoMA 提供聚合模型服务，未披露新客或周期免费 API 额度。九天门户和帮助中心对未登录访问均返回 HTTP 401，无法核实账户权益。",
        "validity": "需登录控制台核实",
        "free_models": [
            "集团公告列出 MoMA 接入多家厂商。各模型的免费范围与额度条件需登录九天控制台核对。",
        ],
        "preconditions": "注册中国移动/移动云账号并完成实名认证",
        "promotions": "面向行业开发者的赋能计划以官方公告为准。",
        "notes": "中国移动物联网设备智能体的试用 Token 面向另一个产品，无法据此确认九天 MoMA 的 API 权益。",
        "links": [
            ("中国移动 MoMA 产品公告", "https://www1.10086.cn/aboutus/news/groupnews/index_detail_55572.html"),
            ("九天人工智能平台门户", "https://jiutian.10086.cn/portal/"),
            ("九天帮助中心", "https://jiutian.10086.cn/portal/common-helpcenter"),
            ("移动云", "https://ecloud.10086.cn/portal"),
        ],
    },
    "unisound_shanhai": {
        "category": "domestic",
        "display_name": "云知声 Token Hub",
        "free_quota": "新人礼包即左栏按模型/服务发放的额度（官方快速入门文档），实名认证后自动到账、**无需审核**；有效期官方未标注，以账户内资源包为准",
        "validity": "以账户内资源包标注为准（官方文档未标注有效期）",
        "free_models": [
            "`Unisound U2`（通用）、`U2-Med`（医疗）、`U1-OCR` —— 实名认证即送**各 500 万 tokens**",
            "`U2-ASR`（语音识别）—— 赠送 **5 小时**；`U2-TTS`（语音合成）—— 赠送 **5 万字**",
            "另有 `U2-RadiMed`（放射医疗）等在架模型",
        ],
        "tier_caveats": [
            "额度**按模型/服务分散发放**，不是统一 token 池：U2 / U2-Med / U1-OCR 各 500 万、ASR 5 小时、TTS 5 万字，互不通兑",
            "有效期官方文档未标注，以账户内资源包为准",
        ],
        "preconditions": "注册并完成实名认证（无需企业审核）",
        "promotions": "平台聚焦语音与医疗场景，提供语音识别/合成与 OCR 全栈接口。",
        "notes": "开放平台已统一为 maas.unisound.com（Token Hub）。",
        "links": [
            ("U Plan 免费权益与额度", "https://maas.unisound.com/docs/token-plan/overview"),
            ("快速入门（注册及 API Key）", "https://maas.unisound.com/docs/guide/quickstart"),
            ("平台文档总览", "https://maas.unisound.com/docs/guide/overview"),
            ("Token Hub 主页", "https://maas.unisound.com/"),
        ],
    },
    "mthreads_coding": {
        "category": "domestic",
        "display_name": "摩尔线程 MUSA Coding Plan",
        "free_quota": "Free Trial 即左栏 30 天免费试用（每日限量 100 名），无独立注册赠金",
        "validity": "试用期 **30 天**",
        "free_models": [
            "`GLM-4.7`（代码场景，运行于摩尔线程 MUSA GPU 集群）—— 官网 Free Trial 标注 **¥0 免费试用、有效期 30 天**，每日限量 **100 名**开发者；核对时页面按钮显示“体验爆满，扩容中”（可能暂时无法开通）",
        ],
        "preconditions": "手机号注册开发者账号，每日名额有限",
        "promotions": "基于摩尔线程夸娥（KUAE）集群与 MUSA 软件栈的国产 GPU 推理服务。",
        "notes": "能否开通以 code.mthreads.com 页面实时状态为准。",
        "links": [
            ("Coding Plan 官网", "https://code.mthreads.com/"),
            ("套餐概览", "https://docs.mthreads.com/kuaecloud/kuaecloud-doc-online/coding_plan/plan_overview/"),
        ],
        "tier_caveats": ["推广期间限量领取，一账号限领一次；30 天从领取成功起算，试用期内每 5 小时有用量上限。"],
    },
    "xiaomi_mimo": {
        "category": "domestic",
        "display_name": "小米 MiMo",
        "openai_compat": {
            "summary": "TTS 系列限时免费；语言模型按量计费",
            "api_key_label": "控制台申请",
            "api_key_url": "https://platform.xiaomimimo.com/#/console/api-keys",
            "base_url": "https://api.xiaomimimo.com/v1",
            "models": "`mimo-v2.6-pro`, `mimo-v2.6-flash`, `mimo-v2.5-tts`",
        },
        "free_quota": "中国大陆尚未领过注册赠金的用户，注册并首次完成实名认证后自动到账 **¥5 API 体验金**。每账号限一次，自到账起 **40 天**有效，可抵扣按量计费模型 API。",
        "validity": "注册赠金 **40 天**有效（自到账日起、先到期先扣）；TTS 系列与缓存写入为「**限时免费**」，官方未公布截止日",
        "free_models": [
            "**语音合成 TTS 系列 —— 限时免费**：`mimo-v2.5-tts`、`mimo-v2.5-tts-voiceclone`（音色克隆）、`mimo-v2.5-tts-voicedesign`（音色设计）—— 官方定价页原文「限时免费」，且不消耗 Token Plan 套餐额度",
            "**缓存写入（Cache Write）—— 限时免费**（官方定价页原文）",
            "**语言模型与 ASR 均按量计费、无免费层**：`mimo-v2.6-pro` ¥0.025（缓存命中）/ ¥3.00 / ¥6.00 每百万 tokens；`mimo-v2.6-flash` ¥0.02 / ¥1.00 / ¥2.00；`mimo-v2.6-pro-ultraspeed` ¥0.25 / ¥30 / ¥60；`mimo-v2.5-asr` ¥0.5 / 小时",
            "**开源权重可自托管**：`MiMo-V2-Flash` 以 MIT 许可开源（GitHub / HuggingFace），支持 sglang 本地部署，不受 API 额度限制",
            "网页体验：Xiaomi MiMo Studio（`aistudio.xiaomimimo.com`）可直接对话体验，无需 API Key",
        ],
        "tier_caveats": [
            "**平台按量计费，语言模型没有免费层**：免费只覆盖 TTS 系列与缓存写入（均标注「限时」）；`mimo-v2.6-pro` 等主力模型按 token 计费，或改走 Token Plan 订阅（个人版 ¥39 / ¥99 / ¥329 / ¥659 每月）",
            "**「限时免费」官方未公布截止日**，随时可能转正式计费 —— 接入前先看定价页「TTS 系列」那行是否仍写「限时免费」",
            "**注册赠金 40 天过期**（先到期先扣、赠金优先于现金），只能抵按量计费 API 费用，**不能抵 Token Plan 订阅**，不可提现 / 转让 / 找零",
            "**限速**：`mimo-v2.6-pro` / `mimo-v2.6-flash` 均为 **100 RPM / 10M TPM**（单账号所有 API Key 合计）；`mimo-v2.6-pro-ultraspeed` 的限速需联系商务定制",
            "国内账号充值 / 购买套餐需**实名认证**；海外与国内按区域返回不同 Base URL 与 Key、**额度不互通**；`mimo-v2.5-pro` / `mimo-v2.5` 将于 **2026-10-21 10:00（北京时间）下线**",
        ],
        "preconditions": "¥5 注册权益仅限中国大陆账号，须首次完成实名认证。仅注册不发放。充值及购买套餐按平台认证规则。",
        "promotions": "Refer & Earn 长期活动（官方 2026-08-13 更新）：好友经邀请码注册并完成首笔 **Token Plan** 付费订阅后，邀请人得实付金额 **10%** 返利（Standard / Pro 年付与 Max 订阅为 **20%**，无 30 单上限），好友首单 **9 折**；另有 MiMo Claw 限时特惠 ¥14.9 / 月。",
        "invite_reward": "官方 6 位邀请码：**填码双方各得 API 体验金**（国内 ¥10 / 海外 $2，注册后自动填入，40 天有效）+ 首单 **9 折**；邀请人在好友首笔付费订阅后额外得 **10% 返利**（年付 / Max 为 20%，上限 30 单，订单完成 3 天后到账）。返利只能抵 API 调用费、**不可抵 Token Plan**。",
        "notes": "API 兼容 OpenAI（`https://api.xiaomimimo.com/v1`）与 Anthropic（`https://api.xiaomimimo.com/anthropic`）两种协议；Token Plan 使用独立 Base URL 与 `tp-` 前缀 Key。",
        "links": [
            ("官方主页", "https://mimo.xiaomi.com/"),
            ("开放平台 / 控制台", "https://mimo.mi.com/platform/"),
            ("新客注册专享", "https://mimo.mi.com/docs/zh-CN/quick-start/promotions/new%20user"),
            ("模型与定价总览", "https://mimo.mi.com/"),
            ("按量计费定价（中文）", "https://mimo.mi.com/docs/zh-CN/price/pay-as-you-go"),
            ("Token Plan 订阅定价", "https://mimo.mi.com/docs/zh-CN/price/token-plan"),
            ("API 文档中心", "https://mimo.mi.com/docs/welcome"),
            ("开源权重 GitHub", "https://github.com/XiaomiMiMo"),
        ],
    },

    # ------------------ Part 2: 国际主流大模型与高速推理平台 ------------------
    "google_gemini": {
        "category": "international",
        "display_name": "Google Gemini (Google AI Studio)",
        "openai_compat": {
            "summary": "免绑卡；RPD 在太平洋时间午夜重置（12 月北京时间 16:00）",
            "api_key_label": "AI Studio 申请",
            "api_key_url": "https://aistudio.google.com/apikey",
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "models": "`gemini-3.5-flash-lite`, `gemini-3.8-flash`",
        },
        "free_quota": "**AI Studio 免费层（Free Tier）长期存在**（官方计费文档原文 “New accounts begin on the Free Tier”），仅需 Google 账号、免绑信用卡；注意：**2026 年 3 月起 $300 Google Cloud 试用金不能用于支付 Gemini API / AI Studio 费用**；付费层需关联结算账户并预付最低 **$5**",
        "validity": "每日请求额度（RPD）按项目在太平洋时间午夜重置（12 月为北京时间 16:00）",
        "free_models": [
            "`Gemini 3.x Flash`、`Gemma 4`、Gemini Embedding 系列 —— **免费层可用**，具体限额以 AI Studio 为准",
            "`Gemini 4 Argon`、`Gemini 3.1 Pro Preview` 与 Nano Banana 图像系列 —— **无免费层**",
        ],
        "tier_caveats": [
            "**不是所有模型都有免费层**：Flash 级 / Gemma 4 / Embedding 系列可用，但官方不再逐一公示；`Gemini 4 Argon`、`Gemini 3.1 Pro Preview`、Nano Banana 图像系列**无免费层**，调错模型会直接付费",
            "**隐私代价**：免费层输入/输出数据可能被用于改进 Google 产品；敏感数据不要走免费层",
            "免费层限速官方已不再公开固定数值，以 AI Studio 内 Rate Limit 页为准；RPD 按太平洋时间午夜重置",
            "$300 Google Cloud 试用金**不能**用于 Gemini API / AI Studio（2026 年 3 月起）；付费层需关联结算账户并预付最低 $5",
        ],
        "preconditions": "仅需 Google 账号即可生成 API Key，免绑信用卡；免费层数据可能用于产品改进",
        "promotions": "付费层预付 $5 起；与 Google Gemini Enterprise Agent Platform（原 Vertex AI）深度集成。",
        "notes": "自 2026 年 12 月 1 日起，发往 `gemini-2.5-flash` 的 API 请求自动转到 `gemini-3.5-flash-lite`，并适用后者的费率。**2026 年 3 月起，$300 Google Cloud 试用金不能用于支付 Gemini API / AI Studio 费用**。旧“Gemini 1.5 Flash/Pro、Gemma 2、15 RPM/1500 RPD”等型号与数字均已换代或下架。",
        "links": [
            ("API Key 申请直达 (AI Studio)", "https://aistudio.google.com/apikey"),
            ("OpenAI 兼容端点快速入门", "https://aistudio.google.com/docs/openai"),
            ("AI Studio 官网", "https://aistudio.google.com/welcome"),
            ("API 定价文档", "https://aistudio.google.com/docs/pricing"),
            ("计费与免费层说明", "https://aistudio.google.com/docs/billing"),
            ("速率限制说明", "https://aistudio.google.com/docs/rate-limits"),
            ("Gemini 2.5 Flash 迁移", "https://aistudio.google.com/docs/whats-new-gemini-3.6#migrate-to-gemini-3-5-flash-lite"),
        ],
    },
    "groq": {
        "category": "international",
        "display_name": "Groq Cloud (LPU 推理)",
        "openai_compat": {
            "summary": "10 RPM / 100 RPD 高速推理（免绑卡）",
            "api_key_label": "控制台申请",
            "api_key_url": "https://console.groq.com/keys",
            "base_url": "https://api.groq.com/openai/v1",
            "models": "`openai/gpt-oss-120b`, `qwen/qwen3.8-27b`",
        },
        "free_quota": "**Free Plan 免费层长期存在**（官方速率文档），邮箱注册即得 API Key、免信用卡；更高限额 / Batch / Flex 需升级付费 Developer plan",
        "validity": "限额按分钟与按天滚动重置",
        "free_models": [
            "`openai/gpt-oss-120b`、`openai/gpt-oss-20b`、`qwen/qwen3.8-27b` —— **10 RPM / 100 RPD / 8K TPM / 200K TPD**",
            "`openai/gpt-oss-safeguard-20b` —— **3 RPM / 100 RPD / 2K TPM / 200K TPD**",
            "`meta-llama/llama-prompt-guard-2-22m`、`meta-llama/llama-prompt-guard-2-86m` —— **10 RPM / 100 RPD / 15K TPM / 500K TPD**",
            "Orpheus TTS —— **10 RPM / 100 RPD / 1.2K TPM / 3.6K TPD**；Whisper STT —— **10 RPM / 100 RPD / 1.8K ASH / 7.2K ASD**",
        ],
        "tier_caveats": [
            "免费层只覆盖 gpt-oss / Qwen / 部分工具模型（gpt-oss 为 10 RPM / 100 RPD / 8K TPM，组织级计量）；**旧 Llama-3.1-8b、Llama-3.3-70b 已转 Enterprise 付费**，按旧清单调用会扣费",
            "Batch、Flex、更高限额需付费 Developer plan；缓存命中的 token 不计入限速",
        ],
        "preconditions": "邮箱注册即可获取 API Key，免信用卡",
        "promotions": "**定价页已下线**：`groq.com/pricing` 现跳官方首页（2026-11-03 复核），付费档位与单价改在控制台查看；自研 LPU 硬件推理速度快。",
        "notes": "旧“30 RPM / 14,400 RPD / 6,000 TPM 统一限额”及 Mixtral-8x7B、Gemma-2-9B 模型均已过时/下架。",
        "links": [
            ("API Key 控制台直达", "https://console.groq.com/keys"),
            ("快速开始文档", "https://console.groq.com/docs/quickstart"),
            ("官方主页", "https://groq.com/"),
            ("速率限制文档", "https://console.groq.com/docs/rate-limits"),
            ("模型清单", "https://console.groq.com/docs/models"),
            ("控制台限额页（登录后可见本组织额度）", "https://console.groq.com/settings/limits"),
        ],
    },
    "cloudflare_workers_ai": {
        "category": "international",
        "display_name": "Cloudflare Workers AI",
        "free_quota": "注册 Cloudflare 账号即可使用、免绑卡；超额后开通 Workers Paid 按 **$0.011 / 1,000 Neurons** 计费（官方定价页原文）",
        "validity": "**每日 UTC 0 点重置**",
        "free_models": [
            "目录内可免费使用的模型共享 **每日 10,000 Neurons 免费额度**（官方定价页原文 “use a total of 10,000 Neurons per day at no charge”），UTC 0 点刷新；代表模型 `@cf/meta/llama-4-scout-17b`、`llama-3.3-70b-fp8`、`@cf/openai/gpt-oss-120b/20b`、`@cf/qwen/qwen3.8-27b`、`bge-m3` 等；部分模型（例如 `@cf/zai-org/glm-5.3`、`@cf/deepseek-ai/deepseek-v4.1-flash-1017`）**需 Workers Paid 或预付 AI Gateway credits**",
        ],
        "tier_caveats": [
            "免费额度是账号级 **每日 10,000 Neurons 共享总额度**（不是每模型各 1 万），所有限额每日 00:00 UTC 重置；超额按 $0.011 / 1,000 Neurons 计费，需开通 Workers Paid",
            "Text Generation 模型默认限速 300 请求/分钟；要求付费计费方式的模型按账户、按模型限速，Workers Paid 为 20 请求/分钟，预付 AI Gateway credits 为 50 请求/分钟",
            "免费层主要面向 Workers 平台内调用；Neurons 换算随模型不同",
        ],
        "preconditions": "注册 Cloudflare 账号即可使用，免绑卡",
        "promotions": "与 Cloudflare Workers、Vectorize 向量库、AI Gateway 边缘集成。",
        "notes": "超额后开通 Workers Paid 按 **$0.011 / 1,000 Neurons** 计费（官方定价页原文）。",
        "links": [
            ("Workers AI 文档", "https://developers.cloudflare.com/workers-ai/"),
            ("模型目录", "https://developers.cloudflare.com/workers-ai/models/"),
            ("定价说明", "https://developers.cloudflare.com/workers-ai/platform/pricing/"),
            ("配额与限制", "https://developers.cloudflare.com/workers-ai/platform/limits/"),
        ],
    },
    "openrouter": {
        "category": "international",
        "display_name": "OpenRouter (模型统一网关)",
        "openai_compat": {
            "summary": "免费档 20 RPM / 50 RPD（未购满 $10 额度）",
            "api_key_label": "控制台申请",
            "api_key_url": "https://openrouter.ai/keys",
            "base_url": "https://openrouter.ai/api/v1",
            "models": "`openrouter/free`，或从目录选带 `:free` 后缀的模型",
        },
        "free_quota": "免费模型**无需充值**即可调用，邮箱或 GitHub 登录创建 API Key、免信用卡；购满 10 credits 可将免费模型日限从 50 次提升至 1,000 次",
        "validity": "免费请求额度按日刷新，具体模型随上游供给调整",
        "free_models": [
            "免费推理可用 **`openrouter/free` 或目录内的 `:free` 模型**。平台免费模型限速 **20 RPM**；每日 **50 次**（累计购买不足 $10 credits）或 **1,000 次**（累计购买至少 $10 credits）。失败请求同样计入每日上限。",
            "`openrouter/free` 从符合请求能力要求的可用免费模型中随机选择。需要指定模型时，从当前目录选独立的 `:free` 条目。",
        ],
        "tier_caveats": [
            "免费路由的实际模型随请求和上游供给变化，上游限流或容量不足时可能返回 429。",
            "自行配置付费模型作为回退时，实际命中付费模型会按量计费。",
            "账户余额为负时，免费模型调用也会被限制。",
        ],
        "preconditions": "邮箱或 GitHub 登录创建 API Key，免信用卡",
        "promotions": "一个 API Key 统一切换全球多家模型厂商；购满 10 credits 可将免费模型日限提升至 1,000 次。",
        "notes": "旧举的 llama-3.3-70b / gemini-2.0-flash-exp / deepseek-r1 / qwen-2.5-72b :free ID 均已下架。",
        "links": [
            ("API Key 申请直达", "https://openrouter.ai/keys"),
            ("官方主页", "https://openrouter.ai/"),
            ("速率限制文档", "https://openrouter.ai/docs/api_reference/limits"),
            ("Free Models Router", "https://openrouter.ai/openrouter/free"),
            ("免费模型列表", "https://openrouter.ai/models?max_price=0"),
        ],
    },
    "cerebras": {
        "category": "international",
        "display_name": "Cerebras Inference (晶圆级推理)",
        "free_quota": "**Free Trial 赠金制**：注册后得 **$5 免费额度**（添加验证付款方式后发放），**30 天有效**（官方定价页 “Get started with $5 in free credits”）",
        "validity": "**30 天**",
        "free_models": [
            "公共端点当前仅 **`gpt-oss-120b`**（约 3000 tok/s）与 **`qwen-3.8-27b`** —— 免费层限额 **5 RPM / 30K uncached TPM（90K total）/ 1M Tokens 每天**",
            "Llama 模型已不在公共目录（旧“永久免费 Developer Tier / 30 RPM / 60K TPM”说法均已过时）；Developer (PAYG) 层 gpt-oss-120b 1K RPM / 1M TPM",
        ],
        "preconditions": "注册账号；$5 赠金需添加验证付款方式",
        "promotions": "Developer (PAYG) 层 gpt-oss-120b 1K RPM / 1M TPM，无小时与每日限制。",
        "notes": "旧“永久免费 Developer Tier / 30 RPM / 60K TPM / Llama 3.1/3.3”均已过时；Llama 模型已不在公共目录。",
        "links": [
            ("官方主页", "https://www.cerebras.ai/"),
            ("速率限制文档", "https://inference-docs.cerebras.ai/support/rate-limits"),
            ("模型清单", "https://inference-docs.cerebras.ai/models/overview"),
            ("定价中心", "https://www.cerebras.ai/pricing"),
        ],
    },
    "cohere": {
        "category": "international",
        "display_name": "Cohere",
        "free_quota": "**Trial Key 免费**：官方定价页原文 “API calls made from a Trial API key are free”，邮箱注册、免信用卡；但**禁止用于生产或商业用途**（“not permitted to be used for production or commercial purposes”），生产 key 按量计费",
        "validity": "每月 1 日重置 1,000 次",
        "free_models": [
            "`Command A+`、Command A Reasoning/Translate/Vision、Command A、Command R/R+、Command R7B、North Mini Code —— Trial Key **每月 1,000 次调用免费**，Trial 速率 Chat **20 RPM**",
            "`Embed 4` Small/Medium —— Trial 速率 **2,000 inputs/min**；`Rerank 3.5`/`Rerank 4` Fast/Pro —— Trial 速率 **10 RPM**（旧“40 RPM”说法有误，裸 Embed/Rerank 已换代）",
        ],
        "tier_caveats": [
            "**Trial Key 明令禁止生产 / 商业用途**（官方原文 “not permitted to be used for production or commercial purposes”）；商用必须升级按量付费 key",
            "每月 1,000 次调用；Chat 限速 20 RPM、Embed 2,000 inputs/min、Rerank 10 RPM",
        ],
        "preconditions": "邮箱注册即可，免信用卡；Trial Key 仅限非商用开发测试",
        "promotions": "Trial 速率：Chat **20 RPM**、Embed 2,000 inputs/min、Rerank 10 RPM；生产 key 按量计费。",
        "notes": "旧“40 RPM”说法有误（Chat 实为 20 RPM）；裸 “Embed/Rerank” 已换代为 Embed 4 / Rerank 3.5–4。",
        "links": [
            ("API Key 控制台直达", "https://dashboard.cohere.com/api-keys"),
            ("官方主页", "https://cohere.com/"),
            ("定价页", "https://cohere.com/pricing"),
            ("速率限制文档", "https://docs.cohere.com/docs/rate-limits"),
        ],
    },
    "mistral": {
        "category": "international",
        "display_name": "Mistral AI",
        "free_quota": "**无新用户赠金 / 免费实验层**（现行 API 定价页未提及；旧“€5 赠金 / 1 RPS 免费层”无据）；Le Chat 套餐含 $10/月 API credits 属订阅权益",
        "validity": "Vibe / Studio Free mode 的体验额度按月；API 端点价格和 Labs 可用性以实时文档为准",
        "free_models": [
            "Mistral Moderation 2 与 Labs 实验模型 —— 部分端点在 API 价表标为零价；访问 API 需先开通计费",
            "Vibe 和 Studio —— Free mode 提供月度体验额度，范围以对应产品条款为准",
        ],
        "tier_caveats": ["Free mode 不含 API 权限；创建 API Key 及调用 API 需开通计费", "Labs 端点面向实验，模型可能调整或退役；Moderation 2 的零价只适用于该端点"],
        "preconditions": "邮箱注册并验证手机号",
        "promotions": "开放权重模型可下载；提供企业私有化部署；2026-09 宣布完成 €3B 融资。",
        "notes": "旧“€5 赠金 / 1 RPS 免费层 / open-mistral-7b / Mixtral / Pixtral-12B”在现行官方页面无据或已列入 deprecated/retired 表。",
        "links": [
            ("API Key 控制台直达", "https://console.mistral.ai/api-keys/"),
            ("官方主页", "https://mistral.ai/"),
            ("API 定价", "https://docs.mistral.ai/inference/pricing"),
            ("模型文档", "https://docs.mistral.ai/models"),
            ("新闻动态", "https://mistral.ai/news/"),
        ],
    },
    "meta_llama": {
        "category": "international",
        "display_name": "Meta Llama (开源权重)",
        "free_quota": "权重本身**免费免版税**（自托管零授权费）；许可限制：上自然月活跃用户超过 **7 亿（700 million MAU）** 的实体需另行向 Meta 申请授权",
        "validity": "永久有效（遵守许可条款）",
        "free_models": [
            "**`Llama 4 Scout`**（17B 激活/109B 总参，10M 上下文）与 **`Llama 4 Maverick`**（17B 激活/400B 总参，原生多模态，2025-04-05 发布）—— **开源权重免版税授权**（Llama 4 Community License 原文 “royalty-free”），可自行部署或经 Groq/Cerebras/Cloudflare/Together/DeepInfra 等托管平台免费/低价调用；Llama 3.x 系列仍可用",
        ],
        "preconditions": "遵守 Llama 4 社区许可；上自然月活跃用户超过 **7 亿（700 million MAU）** 的实体需另行向 Meta 申请授权",
        "promotions": "主流推理平台（Groq、Cerebras、Cloudflare、Together、DeepInfra 等）均托管 Llama 4。",
        "notes": "官方主站已迁至 developer.meta.com/ai；llama.com 301 跳转至此；Llama 4 许可页为 /ai/llama4/license/。",
        "links": [
            ("Meta AI 开发者站", "https://dev.meta.ai/"),
            ("Llama 4 许可协议", "https://github.com/meta-llama/llama-models/blob/main/models/llama4/LICENSE"),
            ("Hugging Face 组织", "https://huggingface.co/meta-llama"),
        ],
    },
    "together_ai": {
        "category": "international",
        "display_name": "Together AI",
        "free_quota": "**无免费试用 / 无赠送**：官方计费文档原文 “Together AI does not currently offer free trials. Access to the Together platform requires a minimum $5 credit purchase.”——$5 是最低充值额而非赠送；预付余额无过期时间（官方原文 “credits … do not currently have an expiration date”）",
        "validity": "预付余额不过期；无免费额度",
        "free_models": [
            "**无免费模型层**，serverless 代表模型 Kimi K3、DeepSeek V4 Pro 0813 / V4 Flash 0731、GLM-5.2、MiniMax M3、Qwen3.8 2.4T A95B、GPT OSS 120B，图像 GPT Image 2、Nano Banana 2、FLUX.2 均需充值后按量调用",
        ],
        "preconditions": "注册账号并至少充值 $5",
        "promotions": "Serverless 按量计费 + 专用 GPU 集群；支持 OpenAI SDK 兼容调用。",
        "notes": "旧“注册送 $5（3 个月）”说法与官方计费文档矛盾。",
        "links": [
            ("API Key 设置直达", "https://api.together.ai/settings/api-keys"),
            ("官方主页", "https://www.together.ai/"),
            ("计费文档", "https://docs.together.ai/docs/administration/credits"),
            ("定价页面", "https://www.together.ai/pricing"),
        ],
    },
    "fireworks_ai": {
        "category": "international",
        "display_name": "Fireworks AI",
        "free_quota": "原新账号 $1 试用赠额已取消。",
        "validity": "Muse Glimmer 30B 免费训练活动截至 2026 年 12 月 7 日",
        "free_models": [
            "`Muse Glimmer 30B` —— SFT（监督微调）、DPO（直接偏好优化）和 RL（强化学习）训练限时免费",
        ],
        "tier_caveats": [
            "活动覆盖 Muse Glimmer 30B 的训练。推理（含评测调用）另计费。",
        ],
        "preconditions": "参加免费训练无需绑定信用卡。常规 Serverless 推理需添加付款方式并预充值。",
        "promotions": "Fireworks Free Weights Club 当期训练活动（截止 2027-01-07）。Batch 批处理推理按 Serverless 定价的 5 折计费。",
        "notes": "现行 serverless 价目表中已无 Llama 聊天模型单列（未列名模型按尺寸档位计费）。",
        "links": [
            ("API Key 控制台直达", "https://app.fireworks.ai/settings/users/api-keys"),
            ("官方主页", "https://fireworks.ai/"),
            ("定价说明", "https://fireworks.ai/pricing"),
            ("Serverless 计费文档", "https://docs.fireworks.ai/serverless/pricing"),
            ("Inkling 2 Small 与 GLM-5.3-Flash 免费训练公告", "https://fireworks.ai/blog/train-inkling-2-small-and-glm-5.3-flash-for-free"),
        ],
    },
    "deepinfra": {
        "category": "international",
        "display_name": "DeepInfra",
        "free_quota": "**无注册赠送额度**：官方定价页与文档均未标注（官方原文 “You have to add a card or pre-pay or you won't be able to use our services.”）；DeepStart 初创扶持为申请制、金额未公开",
        "validity": "以官方定价页为准",
        "free_models": [
            "**无免费模型层**，代表模型 DeepSeek-V4-Pro（$1.30/$2.60）、DeepSeek-V4-Flash（$0.06/$0.18）、DeepSeek-R1-0528、Qwen3-Max、Qwen3-Coder-480B、Llama-4-Maverick/Scout、Llama-3.3-70B-Turbo、语音 Voxtral 系列均需绑卡或预付后调用",
        ],
        "preconditions": "支持 GitHub/Google/邮箱/SSO 登录（登录免卡，实际调用需加卡或预付）",
        "promotions": "Batch 8 折；DeepStart 初创项目需提交公司/融资信息申请，金额未公开。",
        "notes": "旧“注册送 $1.80”说法在现行官方页面无据；接口兼容 OpenAI。",
        "links": [
            ("API Key 控制台直达", "https://deepinfra.com/dash/keys"),
            ("官方主页", "https://deepinfra.com/"),
            ("模型价格表", "https://deepinfra.com/pricing"),
            ("开发者文档", "https://docs.deepinfra.com/"),
        ],
    },
    "huggingface": {
        "category": "international",
        "display_name": "Hugging Face (Inference Providers)",
        "free_quota": "免费用户无免费推理额度；需购买 Credits 或升级 PRO。PRO 会员 **$9/月**含每月 **$2** 通用算力额度",
        "validity": "PRO 额度按月发放；免费用户无额度",
        "free_models": [
            "无免费推理模型；需充值或开通 PRO 才能调用 Inference Providers",
        ],
        "tier_caveats": [
            "官方当前定价页 Free Users 月度 Credits 为 None",
            "原 Serverless 社区免费集群 2025 年 7 月起已改为 hf-inference provider 且主要提供 CPU 推理；PRO $9/月也只含 $2 额度",
        ],
        "preconditions": "注册 Hugging Face 账号并生成 Access Token；需充值或升级 PRO",
        "promotions": "PRO 会员 **$9/月**，含每月 **$2** 通用推理额度。",
        "notes": "高并发生产场景建议使用 Dedicated Endpoints。",
        "links": [
            ("官方主页", "https://huggingface.co/"),
            ("Inference Providers 定价", "https://huggingface.co/docs/inference-providers/pricing"),
            ("会员定价", "https://huggingface.co/pricing"),
        ],
    },
    "munito_ai": {
        "category": "international",
        "display_name": "Munito AI",
        "free_quota": "Free 档经手机号验证后在闲置容量上推理；DeepSeek-V4.1-Flash-1214 每组织每日 100 万 tokens（含输入、缓存读取及输出）。",
        "validity": "常设 Free 档每日 UTC 00:00 重置，零余额可继续使用免费档；官方未公布固定截止日。",
        "free_models": [
            "deepseek-ai/deepseek-v4.1-flash-1214 —— Free 档每日 100 万 tokens；单次输入输出合计最多 256,000 tokens；模型文档当前为 2.5 RPM、输入 250K TPM、输出 2K TPM。",
            "2026-12-22 公告另列旧版 DeepSeek-V4.1-Flash-1017 与 GLM-5.3-Flash 同为每日 100 万 tokens，但已标弃用；旧 ID、别名、替换模型不重复计额。其他聊天模型文档列 400 万/日，实际目录与资格需确认。",
        ],
        "tier_caveats": [
            "专属免费用量是组织级、按模型计量；Free 档以低优先级闲置容量提供服务，限流或过载可返回 429 / 503。",
            "指定模型没有免费档；余额为零仍可继续 Free 档。",
            "手机号验证支持的地区和账号开通以控制台为准；不可将文档标价或弃用模型按独立免费额度合计。",
        ],
        "preconditions": "注册并验证手机号；无需充值即可使用 Free 档，实际注册地区及可用容量以官方为准。",
        "notes": "充值与自动补款另行计费；仅打算使用免费档时勿开启自动充值。",
        "openai_compat": {
            "summary": "OpenAI 与 Anthropic 兼容；Free 档有模型限制",
            "api_key_label": "Munito API Key",
            "api_key_url": "https://console.munito.ai/",
            "base_url": "https://api.munito.ai/inference/v1",
            "models": ["deepseek-ai/deepseek-v4.1-flash-1214"],
        },
        "links": [
            ("定价与 Free 档", "https://docs.munito.ai/pricing"),
            ("免费限额", "https://docs.munito.ai/rate-limits"),
            ("更新与替换公告", "https://docs.munito.ai/changelog"),
            ("公司主体", "https://legal.munito.ai/notice"),
        ],
    },
    "nvidia_nim": {
        "category": "international",
        "display_name": "NVIDIA NIM (API Catalog)",
        "free_quota": "NVIDIA Developer Program 常设免费 NIM 端点，仅供开发、测试和评估。",
        "validity": "按免费开发者计划及端点条款使用，未公布固定结束日期。",
        "free_models": [
            "API 目录代表模型 `nvidia/nemotron-3-ultra-550b-a55b`、`nemotron-3.5-lightning-30b`、`nemotron-3-super-120b`、`deepseek-v4-pro/flash`、`kimi-k3`、`gpt-oss-120b/20b`、`glm-5.2`、`llama-3.3-70b` —— 免费层官方页面原文**“多数模型限速 40 RPM、不按 token 计费”**",
            "旧 nemotron-4-340b、llama-3.1-405b 已不在现行目录；“1,000 credits / 90 天”等旧数字查不到",
        ],
        "tier_caveats": [
            "多数模型此前公开限速约 **40 RPM、不按 token 计费**；仅供开发、测试和评估，官方条款不许生产使用",
            "模型目录变动频繁（旧 nemotron-4-340b、llama-3.1-405b 已撤出）；生产用量需走各模型厂商或 NIM 自建",
        ],
        "preconditions": "注册 NVIDIA 开发者账号",
        "promotions": "支持一键导出 NIM Docker 容器镜像本地部署；NVIDIA AI Enterprise 90 天评估是独立企业试用，另见官方条款。",
        "notes": "“1,000 credits / 90 天”等旧数字在现行公开页面查不到；免费层 40 RPM 为官网当前公示；旧 nemotron-4-340b、llama-3.1-405b 已不在现行目录。 NVIDIA 官方论坛已确认账号验证存在困难，近期仍有中国大陆 +86 手机号无法通过验证、无法创建 API Key 的反馈；不代表所有地区或账号均不可用，暂不列首选。",
        "links": [
            ("体验中心", "https://build.nvidia.com/"),
            ("免费端点目录（Free Endpoint 筛选）",
             "https://build.nvidia.com/models?filters=nimType%3Anim_type_preview"),
            ("API 模型目录", "https://docs.api.nvidia.com/nim/reference/llm-apis"),
            ("开发者与 Enterprise 评估区别", "https://docs.api.nvidia.com/nim/docs/product"),
            ("官方账户验证问题说明", "https://forums.developer.nvidia.com/t/account-access-verification-update/360900"),
            ("账户验证支持", "https://forums.developer.nvidia.com/t/resolving-account-access-issues/345920"),
            ("开发者条款", "https://developer.nvidia.com/legal/terms"),
        ],
    },
    "openai": {
        "category": "international",
        "display_name": "OpenAI",
        "free_quota": "**API 无公开固定赠送额度**：官方快速开始文档仅提供一次免费测试请求（原文 “Congrats on running a free test API request!”），随后引导充值（“Add credits to keep building”）；旧“$5 测试积分”在现行文档已不再出现。网页端 ChatGPT 提供免费版（可用模型以官方说明为准）",
        "validity": "免费测试请求为注册后一次性体验；额度政策以官方定价页为准",
        "free_models": [
            "**API 无免费模型层**，当前代际均按量付费：旗舰 `GPT-6 Astra`（$10/$50 每百万 token）、`GPT-5.6 Sol/Terra/Luna`；最低价 `gpt-5-nano`（$0.05/$0.40）；`text-embedding-3-small` 仍在售",
        ],
        "preconditions": "注册 OpenAI 账号并绑定海外付款方式；按组织层级划分 RPM / TPM 配额",
        "promotions": "符合条件的 ChatGPT Pro 和 Business 付费订阅可关联 API 组织领取当期赠额，随续订发放，有效期至本账期结束。Batch、提示缓存等按 API 定价规则。",
        "notes": "旧“$5 测试积分”说法在现行官方文档中已不再出现；“数据共享折扣”亦未见公开表述。",
        "links": [
            ("官方主页", "https://openai.com/"),
            ("API 定价", "https://developers.openai.com/api/docs/pricing"),
            ("模型列表", "https://developers.openai.com/api/docs/models"),
            ("快速开始", "https://developers.openai.com/api/docs/quickstart"),
            ("ChatGPT 订阅附送 API 额度", "https://developers.openai.com/api/docs/guides/chatgpt-api-credits"),
        ],
    },
    "anthropic": {
        "category": "international",
        "display_name": "Anthropic Claude",
        "free_quota": "Claude API 没有免费档、自助试用或新用户免费额度；起步需购买 $5 Credits，合格付费订阅附送 API credits，企业评估联系销售。网页端 Claude Free 不等于 API 免费。",
        "validity": "网页免费版额度每 5 小时滚动重置；API 没有新用户赠额",
        "free_models": [
            "**API 无免费模型层**：当前代际 `Claude Fable 5.1`（`claude-fable-5-1`）、`Claude Opus 5`（`claude-opus-5`）、`Claude Sonnet 5`（`claude-sonnet-5`）、`Claude Haiku 4.5`（`claude-haiku-4-5`，上下文 200K–1M）均按量付费",
            "网页端 Claude 免费版（Free plan）—— 额度按 **5 小时滚动窗口**重置，但**不含 Claude Code**（官方原文 “Claude Code is included in all paid plans”）",
        ],
        "preconditions": "网页端注册账号即可；API 需绑定付款方式；**免费版不含 Claude Code**（官方原文 “Claude Code is included in all paid plans”）",
        "promotions": "Pro 订阅 $20/月（年付 $17/月）含 Claude Code；Max 从 $100/月起；Batch 5 折、提示缓存读低至 0.1x。",
        "notes": "官方建议多数工作负载从 Opus 5 起步，Fable 5.1 面向复杂推理与长程智能体任务。",
        "links": [
            ("官方主页", "https://claude.com/"),
            ("定价中心", "https://claude.com/pricing"),
            ("模型文档", "https://platform.claude.com/docs/en/models/overview"),
            ("API 定价 FAQ", "https://platform.claude.com/docs/en/about-claude/pricing"),
        ],
        "tier_caveats": [
            "API 没有自助免费试用；Claude 网页 Free 与付费订阅 API credits 分开。",
        ],
    },
    "xai_grok": {
        "category": "international",
        "display_name": "xAI Grok",
        # Retired directory/README identities are compatibility routes, never active vendors.
        "merged_vendors": [{"id": "cursor_ide", "name": "Cursor", "readme_anchor": "80-cursor-现-grok-build"}],
        "free_quota": "**Grok API 无公开免费额度**：开发者 API 按量充值；Grok Build Free（原 Cursor）为 $0/月、限量使用核心功能，不含 API 权益。",
        "validity": "Grok Build Free 为现行常设免费档，具体限额与重置规则以账户页为准。开发者 API 以实际充值与计费记录为准。",
        "free_models": [
            "**API 无免费模型层**：Grok 4.7、4.6、4.5、4.3 按 API 定价付费。",
            "**Grok Build（原 Cursor）**：Free 档仅限工具内核心功能与有限 agent 请求。Free 不含 Grok API。",
        ],
        "preconditions": "开发者 API 需注册 xAI 控制台并充值；Grok Build 通过 Grok 账号使用，旧 Cursor 订阅管理见官方帮助页。",
        "promotions": "Grok/X 统一付费订阅从 Plus $8/月起；Premium $30/月、Super $100/月、Ultra $200/月。API 权益与第三方模型用量按官方定价及账户区分。",
        "notes": "Cursor 已于 2026-11-30 更名为 Grok Build。既有 Cursor 订阅和统一订阅权益不应混用，Free 不含公开模型 API；旧“$25 免费额度/30 天”无据。",
        "tier_caveats": [
            "Grok Build 免费使用不是开放模型 API，不能据此把 Grok API 列为免费或免绑卡。",
            "第三方模型的使用与费用按对应付费套餐规则另行核对。",
        ],
        "links": [
            ("Grok Build 产品页", "https://grok.com/product/build"),
            ("统一订阅定价", "https://grok.com/pricing"),
            ("API 定价", "https://docs.grok.com/developers/pricing"),
            ("开发者控制台", "https://console.x.ai/home"),
            ("API 快速开始", "https://docs.grok.com/developers/quickstart"),
            ("套餐与旧账号说明", "https://grok.com/help/account-and-billing/pricing"),
        ],
    },
    "nebius": {
        "category": "international",
        "display_name": "Nebius (Token Factory / AI Cloud)",
        "free_quota": "**无自动赠送额度**：绑卡时扣款 **$25 并转为账户余额**（最低首付，**非赠送**；官方注册文档原文）；免费额度仅通过不定期 **promo code** 活动发放（官方原文 “You can receive a promo code from Nebius as part of a special offer”）",
        "validity": "promo code 有效期以活动规则为准",
        "free_models": [
            "**无免费模型层**：Nebius Token Factory（原 AI Studio，studio.nebius.ai 已 301 跳转 tokenfactory.nebius.com）模型目录以后台为准，需账户余额；GPU 云 B300 $7.85/h、B200 $7.15/h、H200 $4.55/h 等",
        ],
        "preconditions": "注册 Nebius 账户并绑卡（$25 扣款转余额）",
        "promotions": "Startup program / Research grants 可申请（无公开金额）。",
        "notes": "旧“注册送 $25 启动金”系对绑卡扣款转余额的误读。",
        "links": [
            ("官方主页", "https://nebius.com/"),
            ("价格说明", "https://nebius.com/prices"),
            ("Promo code 文档", "https://docs.nebius.com/signup-billing/payments/promo-codes"),
            ("Token Factory", "https://tokenfactory.nebius.com/"),
        ],
    },
    "ai21_labs": {
        "category": "international",
        "display_name": "AI21 Labs",
        "free_quota": "原 AI21 Studio 的 $10／7 天 Jamba API 试用已失效。",
        "validity": "对应的 Jamba API 已于 2026 年 8 月 9 日下线",
        "free_models": [
            "**无可核实的 Studio 免费模型层**。AI21 已下线其托管的 Jamba API。",
        ],
        "notes": "AI21 Maestro API 和 File Library 同日下线。官方定价页仍提到免卡试用，但未说明可用端点及额度。",
        "links": [
            ("官方主页", "https://www.ai21.com/"),
            ("定价页面", "https://www.ai21.com/pricing/"),
            ("Jamba 与 Maestro API 下线公告", "https://docs.ai21.com/august-deprecation-notice"),
        ],
    },
    "jina_ai": {
        "category": "international",
        "display_name": "Jina AI (Reader / Embeddings / Reranker)",
        "free_quota": "新用户 API Key 含一次性 **10M tokens 免费额度**（官方定价页），免费赠额限非商用；额度用尽后可购买 token 包",
        "validity": "注册赠额用完即止；Reader 网页转 Markdown 另有免 Key 用量（20 RPM）",
        "free_models": [
            "**Reader API**（r.jina.ai 网页转 Markdown）—— 免 key **20 RPM**、免费 key **500 RPM**",
            "`jina-embeddings-v5`、`jina-reranker-v3.5` —— 共享新用户 Key 的一次性 **10M tokens** 免费额度，限非商用",
        ],
        "tier_caveats": [
            "Embeddings / Reranker 使用新用户一次性赠额；各端点请求和 token 速率上限见官方文档",
            "免费赠额仅限非商用；用尽后可购买 token 包。Reader 可免 Key 使用，限 20 RPM",
        ],
        "preconditions": "GitHub 账号登录获取 API Key，免绑定信用卡",
        "promotions": "Reader 加 r.jina.ai 前缀即可提取任意网页清洁文本/Markdown。",
        "notes": "旧“100 万 tokens”说法已过时（现为 10M）；v3/v2 模型已被 v5/v3.5 取代。",
        "links": [
            ("API 定价", "https://jina.ai/api-dashboard/pricing/"),
            ("Reader", "https://jina.ai/reader/"),
            ("Embeddings", "https://jina.ai/embeddings/"),
            ("Reranker", "https://jina.ai/reranker/"),
        ],
    },
    "stability_ai": {
        "category": "international",
        "display_name": "Stability AI",
        "free_quota": "新账号赠送 **25 积分**（官方 API 定价页原文：**“Get started with 25 free credits”**，可在账户页查看余额，用完即止）；开源权重自托管为零成本长期路径",
        "validity": "赠送积分用完即止（以账户页显示为准）",
        "free_models": [
            "`Stable Diffusion 3.5 Large/Turbo/Medium` 及 Stable Image 系列（API）—— 调用可使用新账号 **25 免费积分**抵扣",
            "**开源模型权重免费下载**：Community License 下年营收低于 **100 万美元** 的组织/个人可免费使用（含商用），超过需申请企业授权",
        ],
        "tier_caveats": [
            "25 积分按图像生成次数消耗，通常只够少量出图，用完即止、不重置",
            "真正长期免费的路径是**开源权重自托管**：Community License 仅限年营收 < 100 万美元的组织/个人（含商用），超过需企业授权",
        ],
        "preconditions": "API 需注册平台账号；开源权重自行下载部署",
        "promotions": "**Stability AI Community License**：年营收低于 **100 万美元** 的组织/个人可免费使用（含商用），超过需申请企业授权。",
        "notes": "图像/视频生成模型厂商；25 积分为注册赠送，开源部署为零成本长期路径。",
        "links": [
            ("API 定价（25 free credits 说明）", "https://docs.stability.ai/pricing"),
            ("社区许可协议", "https://stability.ai/license"),
            ("Stable Image 模型页", "https://stability.ai/stable-image"),
        ],
    },
    "morph_labs": {
        "category": "international",
        "display_name": "Morph Labs",
        "free_quota": "免费层 **每月 200 次请求** + WarpGrep/Glance 等工具附带 **每月 $10 算力额度**（官方定价页），邮箱注册取 Key，按月重置",
        "validity": "免费层**按月重置**",
        "free_models": [
            "OpenAI 兼容端点（api.morphllm.com/v1）：`morph-v3-fast`、`morph-v3-large` 及托管 Qwen 3.5 397B、MiniMax M2.7、DeepSeek V4 Flash 等 —— 免费层 **每月 200 次请求**",
            "WarpGrep/Glance 等工具 —— 附带 **每月 $10 算力额度**",
        ],
        "tier_caveats": [
            "免费层 **每月仅 200 次请求**（按月重置），批量 / 高频使用不够；另有随 WarpGrep / Glance 等工具附带的 $10/月算力额度，不开工具拿不到",
        ],
        "preconditions": "邮箱注册获取 API Key",
        "promotions": "面向 AI 编程与智能体场景优化推理延迟；兼容 OpenAI SDK。",
        "notes": "免费额度适合个人开发与轻量调用。",
        "links": [
            ("官方定价页", "https://www.morphllm.com/pricing"),
            ("官方主页", "https://www.morphllm.com/"),
        ],
    },
    "mancer": {
        "category": "international",
        "display_name": "Mancer",
        "free_quota": "注册赠金数额未在官方页公示（历史“$1”说法无法复核，不予采信）；免费模型长期可用，付费额度以账户标注为准",
        "validity": "免费模型长期可用；付费额度以账户标注为准",
        "free_models": [
            "官方模型页标注 **FREE** 的模型（如 `MythoLite`，及 MythoMax、Magnum 72B v4 等角色扮演向模型）—— **0 元免费调用**（清单以 mancer.tech/models 页面 FREE 标签为准）",
            "付费另有 DeepSeek V4 Flash 284B、GLM 4.7 353B、GPT OSS 120B 等",
        ],
        "tier_caveats": [
            "只有模型页标 **FREE** 的角色扮演向模型 0 元（如 MythoLite 等），其余模型按 token 计费；FREE 清单随页面调整",
            "免费模型同样限速，具体 RPM 以模型页标注为准",
        ],
        "preconditions": "邮箱注册；按 token 消耗计费",
        "promotions": "OpenAI 兼容接口，主打角色扮演/创意写作（RP）场景的无审查模型托管。",
        "notes": "免费模型清单以 mancer.tech/models 页面 FREE 标签为准。",
        "links": [
            ("模型页（FREE 标注）", "https://mancer.tech/models"),
            ("API 开发者文档", "https://mancer.tech/docs-api/"),
            ("定价页", "https://mancer.tech/pricing"),
            ("官方主页", "https://mancer.tech/"),
        ],
    },
    "poolside": {
        "category": "international",
        "display_name": "Poolside",
        "free_quota": "已从申请制转为**开放注册**，官方标注 **“Free to use for a limited time”**（限时免费，截止时间未公布，以官方后续公告为准）",
        "validity": "限时免费期内有效（以官方后续公告为准）",
        "free_models": [
            "代码模型 **`Laguna S 2.1`**（118B 总参/8B 激活，1M 上下文）、**`Laguna XS 2.1`**（33B/3B 激活，256K）—— **限时免费调用**；端点 inference.poolside.ai/v1（OpenAI 兼容），权重在 Hugging Face 发布",
        ],
        "tier_caveats": [
            "**限时免费且官方未公布截止日**（原文 “Free to use for a limited time”）——随时可能转收费，接入前先看官方公告",
            "免费的是 Laguna S 2.1 / XS 2.1 两款代码模型；也可经 OpenRouter 的 :free 实例调用",
        ],
        "preconditions": "官网注册获取 API Key",
        "promotions": "面向软件工程的代码生成/改写模型，支持长上下文仓库级理解。",
        "notes": "限时免费结束后的定价以 poolside.ai/models 页面公告为准。",
        "links": [
            ("模型页", "https://poolside.ai/models"),
            ("官方主页", "https://poolside.ai/"),
        ],
    },
    "relace": {
        "category": "international",
        "display_name": "Relace",
        "free_quota": "官方定价页原文：提供在线 Playground 并可**“从免费套餐（free tier）开始在您的应用中测试 Relace 模型”**（Sign Up for Free）；具体免费额度未公开数字，以注册后控制台为准",
        "validity": "以注册后控制台显示为准",
        "free_models": [
            "面向编程智能体的推理模型 `relace-compact`、`relace-apply-3`、`relace-rank`、`relace-search`（代码改写/检索/排序）—— **免费套餐（free tier）可用**，具体配额注册后查看",
        ],
        "tier_caveats": [
            "**免费套餐配额不公开数字**，官方定价页只写可从 free tier 开始测试，具体限额要注册后在控制台查看",
            "免费模型是编程 Agent 专用模型（compact/apply/rank/search），不是通用对话模型",
        ],
        "preconditions": "官网注册（免费套餐入口）；企业部署可预约 guided onboarding",
        "promotions": "为编码 Agent 提供低延迟代码变换与检索基础设施，OpenAI 兼容接口。",
        "notes": "免费套餐具体配额需注册后查看；定价页主打 token 计费的基础设施套餐。",
        "links": [
            ("定价页（含 free tier 说明）", "https://relace.ai/pricing"),
            ("官方主页", "https://relace.ai/"),
        ],
    },

    # ------------------ Part 3: 云厂商与 Serverless 算力平台 ------------------
    "modal": {
        "category": "cloud",
        "display_name": "Modal (Serverless AI 云平台)",
        "free_quota": "**每月 $30 免费算力额度**，按月刷新、无需预付（官方定价页），支持 GitHub/Google/SSO 注册",
        "validity": "**每月重置**",
        "free_models": [
            "通用 Serverless GPU/CPU 平台，可自行部署 vLLM、LLM 推理、Whisper、FLUX 等任意模型/函数 —— 调用消耗 **每月 $30 免费额度**，可抵扣 GPU/CPU 使用，超出后按量计费",
        ],
        "tier_caveats": [
            "$30 是**算力额度而非现成模型 API**：要自己写函数 / 部署 vLLM，模型权重、镜像与代码都要自备；对只想拿 key 调模型的新手门槛高",
            "额度**按月刷新**，当月用不完不累积；GPU 单价高，A100 类机型 $30 只够很少的时长",
        ],
        "preconditions": "支持 GitHub/Google/SSO 注册（官方页面未见手机验证要求）",
        "promotions": "按秒计费、可缩容到零，适合个人开发者托管私有推理端点。",
        "notes": "免费额度可抵扣 GPU/CPU 使用；超出后按量计费。",
        "links": [
            ("开发文档直达", "https://modal.com/docs"),
            ("定价页（$30/月免费额度）", "https://modal.com/pricing"),
            ("官方主页", "https://modal.com/"),
        ],
    },
    "baseten": {
        "category": "cloud",
        "display_name": "Baseten",
        "free_quota": "旧版定价提过新账号体验额度，现行公开定价页未复现该条款。访问控制台会转到登录页，未核实新账号是否自动到账。",
        "validity": "Startup Program 获批赠额自发放起 6 个月有效。普通账户试用期限未从现行官方资料确认。",
        "free_models": ["模型部署和 Model APIs 按定价使用；公开页面未确认新账号自动获赠"],
        "tier_caveats": ["创新计划或个别试用额度按各自申请规则；公开页未确认所有新用户都能领取。"],
        "preconditions": "注册账号；Startup Program 需申请审核",
        "promotions": "Startup Program 需申请；获批后专用部署或训练最高 $25,000，Model APIs 最高 $2,500。",
        "notes": "以注册后控制台和官方活动条款为准。",
        "links": [
            ("现行定价", "https://www.baseten.co/pricing/"),
            ("Startup Program", "https://www.baseten.co/talk-to-us/startup-program/"),
            ("Startup Program 到期条款", "https://www.baseten.co/startup-program-legal-disclaimers/"),
        ],
    },
    "modular_cloud": {
        "category": "cloud",
        "display_name": "Modular (原 BentoCloud/BentoML)",
        "free_quota": "**无公开注册赠金**（历史“$10 注册赠金”无法在当前官方页复核，BentoML 已被 Modular 收购）；免费项见左栏",
        "validity": "自托管社区版免费许可；托管调用按实时价表计费",
        "free_models": [
            "共享云端推理端点 —— 以 token 用量计费；独享部署按算力时间计费",
            "Self-Hosted Community Edition —— 可免费自托管，需自备兼容 GPU",
        ],
        "tier_caveats": [
            "云端 Free / Starter 套餐的共享端点仍按 token 收费；自托管需要自备算力",
        ],
        "preconditions": "官网注册（云托管）；开源自托管无需账号",
        "promotions": "BentoML/MAX 开源生态，Python 代码一键打包为生产推理服务。",
        "notes": "品牌与平台已迁移至 modular.com；bentoml.com 保留开源框架文档。",
        "links": [
            ("Modular 定价页", "https://www.modular.com/pricing"),
            ("Modular 官网", "https://www.modular.com/"),
            ("BentoML（开源框架）", "https://www.bentoml.com/"),
        ],
    },
    "infini_ai": {
        "category": "cloud",
        "display_name": "无问芯穹 Infini AI (GenStudio)",
        "free_quota": "官方计费文档明确 **GenStudio 不设试用额度**（无注册赠送 token）；免费项见左栏，API 推理按量付费",
        "validity": "官方将所列网页体验及嵌入/重排用量列在免费与暂不计费场景；收费变更以官方公告为准",
        "free_models": ["GenStudio 网页体验中心，以及文档列出的嵌入/重排接口 —— 当前暂不计费", "预置大语言模型的常规在线推理 API —— 按 token 量计费，不设试用额度"],
        "tier_caveats": ["暂不计费限于官方计费文档所列用法；常规大语言模型 API 无同类额度"],
        "preconditions": "手机号注册；API 推理需充值",
        "promotions": "跨国产 GPU（昇腾、沐曦、天数智芯、摩尔线程等）统一调度的推理云。",
        "notes": "不要轻信“注册送 200 万 token”等旧说法，官方文档已明确无试用额度。",
        "links": [
            ("计费说明文档", "https://docs.infini-ai.com/gen-studio/api/usage-and-billing/billing.html"),
            ("模型列表文档", "https://docs.infini-ai.com/gen-studio/models/"),
            ("GenStudio 定价页", "https://cloud.infini-ai.com/pricing"),
        ],
    },
    "aws_bedrock": {
        "category": "cloud",
        "display_name": "Amazon Bedrock (AWS Free Tier)",
        "free_quota": "注册即得 **$100** 额度 + 最高 **$200**（6 个月内分期）探索额度（官方免费套餐页，需绑信用卡）；**AWS Activate** 初创计划最高可申请 **$200,000** 抵扣",
        "validity": "探索额度 **6 个月**；Always Free 永久",
        "free_models": [
            "Bedrock 托管 GPT-5.6 系列、Anthropic Claude 最新代、Llama 4、Amazon Nova、Qwen3 等 —— 调用可使用账户额度抵扣，**各模型具体免费额度以 Bedrock 定价页标注为准**；另含 **90 款服务 6 个月免费 + 30+ 款永久免费（Always Free）**",
        ],
        "preconditions": "注册 AWS 账号并绑定信用卡；控制台开通 Model Access",
        "promotions": "**AWS Activate** 初创计划最高可申请 **$200,000** 抵扣。",
        "notes": "与 AWS 生态（IAM、Lambda、S3）集成；免费套餐政策以 aws.amazon.com/free 实时页面为准。",
        "links": [
            ("AWS Free Tier 官方页", "https://aws.amazon.com/free/"),
            ("Bedrock 定价", "https://aws.amazon.com/bedrock/pricing/"),
            ("Bedrock 文档", "https://docs.aws.amazon.com/bedrock/"),
        ],
    },
    "azure_openai": {
        "category": "cloud",
        "display_name": "Azure OpenAI / Azure AI Foundry",
        "free_quota": "注册送 **$200 额度（30 天有效）**（官方免费账号页，需信用卡/身份验证）；**Microsoft for Startups Founders Hub** 最高 **$150,000** Azure 额度",
        "validity": "$200 赠金 **30 天**；12 个月免费层按服务规则",
        "free_models": [
            "AI Foundry 托管 GPT-5.6 Sol/Terra/Luna 等 OpenAI 最新模型及开源模型 —— 可用 **$200 赠金**抵扣调用（模型清单以 Foundry 模型页为准）；另含 **20+ 款服务 12 个月免费 + 65+ 款永久免费**服务",
        ],
        "preconditions": "注册 Azure 账号（需信用卡/身份验证）；OpenAI 服务需在 Foundry 中申请接入",
        "promotions": "**Microsoft for Startups Founders Hub** 最高 **$150,000** Azure 额度。",
        "notes": "企业级合规与数据隔离；可用 $200 赠金抵扣 Foundry 模型调用。",
        "links": [
            ("Azure 免费账号页", "https://azure.microsoft.com/en-us/pricing/purchase-options/azure-account"),
            ("Azure AI 产品页", "https://azure.microsoft.com/en-us/products/ai/"),
            ("Foundry 模型文档", "https://learn.microsoft.com/en-us/azure/foundry/foundry-models/concepts/models-sold-directly-by-azure"),
        ],
    },
    "gcp_vertex_ai": {
        "category": "cloud",
        # 2026 年官方改名：Vertex AI Platform → Gemini Enterprise Agent Platform
        # （官方「名称变更」页逐项列出新旧名）。vendor_id 保持 gcp_vertex_ai 不动：
        # 它是快照键、归档文件名、订阅源 URL 的锚，换 id 会把历史上的一切切断。
        "display_name": "Google Gemini Enterprise Agent Platform",
        "free_quota": "Google Cloud 的 $300 / 90 天通用试用金仍适用于符合条件的云服务。自 2026-11-16 起新开试用或升级为付费账户时，该赠金不能支付 Gemini platform（原 Vertex AI / Gemini Enterprise Agent Platform）；生成式 AI 托管合作模型也不适用该赠金。",
        "validity": "通用试用金 90 天；Gemini platform 适用资格以 Google Cloud 试用条款及开通日期为准",
        "free_models": [
            "Gemini platform 托管模型按各模型价表计费；Google Cloud 通用 Free Tier 与 Gemini Developer API 的免费层分别遵循各自规则",
        ],
        "preconditions": "Google 账号 + 开通 Cloud Billing（需信用卡验证）",
        "promotions": "**Google for Startups Cloud Program**：标准 **$200,000**，AI 赛道最高 **$350,000**。",
        "notes": "Google Cloud 通用赠金、Gemini platform 托管 API 与 Gemini Developer API 分别按各自条款计费。",
        "links": [["Google Cloud 免费试用与抵扣限制", "https://docs.cloud.google.com/free/docs/free-cloud-features"], ["Gemini platform 定价", "https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing"]],
        "tier_caveats": [
            "自 2026-11-16 起新开试用或升级的账号无法用 $300 赠金抵扣 Gemini platform；云上其他 Always Free 产品额度不代表托管模型推理额度。",
        ],
    },
    "ibm_watsonx": {
        "category": "cloud",
        "display_name": "IBM watsonx.ai (Free Toolbox)",
        "free_quota": "Free Toolbox / Lite 用于试用；官方注册指引提供新 IBM Cloud 账号 30 天免费试用。",
        "validity": "新 IBM Cloud 账号的免费试用为 30 天；定价页的月度上限用于说明可用量",
        "free_models": [
            "Free Toolbox 定价页列出基础模型最高 300,000 tokens/月、20 CUH/月和 100 个文档/月；实际试用权限以开通页面为准",
        ],
        "tier_caveats": [
            "试用账户的有效期与按月标示的额度上限是两个条件；生产部署查看 Essentials 等付费档",
        ],
        "preconditions": "注册 IBM Cloud 账号（Lite 免费层免信用卡）",
        "promotions": "Granite 开源模型免许可费，面向受监管行业提供治理与版权保障。",
        "notes": "免费层适合原型验证；生产用途需升级 Standard/Premium。",
        "links": [
            ("watsonx.ai 产品页", "https://www.ibm.com/products/watsonx"),
            ("watsonx.ai 定价", "https://www.ibm.com/products/watsonx-ai/pricing"),
            ("官方试用指引", "https://www.ibm.com/products/watsonx/get-started"),
        ],
    },
    "oracle_oci_ai": {
        "category": "cloud",
        "display_name": "Oracle OCI Generative AI",
        "free_quota": "**$300 云额度（30 天有效）** + **Always Free** 永久免费资源（官方免费层文档，需信用卡做身份验证）",
        "validity": "$300 额度 **30 天**；Always Free 永久",
        "free_models": [
            "OCI 托管 Cohere Command A 系列、Gemini 2.5、Llama 4 Maverick/Scout、gpt-oss、Grok 4.3/4.20 等 —— 可用 **$300 云额度**抵扣（以预训练模型文档页清单为准）",
        ],
        "preconditions": "注册 Oracle Cloud 账号（需信用卡做身份验证）",
        "promotions": "提供专用 AI 集群（Dedicated AI Clusters）与 RDMA 网络。",
        "notes": "$300 额度可抵扣 OCI 生成式 AI 服务用量。",
        "links": [
            ("OCI 预训练模型文档", "https://docs.oracle.com/en-us/iaas/Content/generative-ai/pretrained-models.htm"),
            ("Always Free 资源说明", "https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm"),
            ("OCI 定价", "https://www.oracle.com/cloud/pricing/"),
        ],
    },

    "anyscale": {
        "category": "international",
        "display_name": "Anyscale",
        "free_quota": "注册即送 **$100 Anyscale Credits**（官方 pricing 页原文：\"Get started with $100 credit\"）；项目模板一键启动另含 **$5** 额度（原文：\"Launch project with $5\"）",
        "validity": "官方 pricing 页**未载明** $100 额度的有效期",
        "free_models": [
            "**无独立免费模型层**：额度用于抵扣 Ray on Anyscale 的 GPU / CPU 算力消耗（VM / K8s 部署），按量计费",
        ],
        "preconditions": "注册 Anyscale 账号，**需工作邮箱（work email）**；pricing 页未公示绑卡要求",
        "promotions": "另有初创企业扶持计划；Committed contracts 提供批量折扣（需商务接触）。",
        "notes": "本质是托管 Ray 算力平台而非 LLM 免费层，$100 属于算力试用金；无永久免费层。**注意稳定性风险**：官方 2026-07-30 公告已签署被 **Nscale** 收购的最终协议，额度与产品后续政策可能变动。",
        "links": [
            ("Pricing（$100 额度说明）", "https://www.anyscale.com/pricing"),
            ("官方主页", "https://www.anyscale.com/"),
        ],
    },
    "digitalocean_genai": {
        "category": "cloud",
        "display_name": "DigitalOcean Inference Engine",
        "free_quota": "新账号 **$5 试用金 / 90 天有效**（官方文档原文：$5 credit，\"expire 90 days after signup\"）——**全站通用额度，非 LLM 专属**",
        "validity": "**90 天**（自注册起）",
        "free_models": [
            "**无 LLM 免费层**：$5 为通用云试用金，可抵扣 Droplets / GPU / Inference Engine 等任意服务",
            "产品名已由 **GenAI Inference 改为 Inference Engine**（旧路径 `/products/genai-inference` 全线 404）",
        ],
        "preconditions": "注册账号并**必须添加有效付款方式**后才能创建 Droplets 等资源（官方文档原文：\"must add a valid payment method\"）",
        "promotions": "面向初创企业另有扶持计划（额度区间未在官方页复核）。",
        "notes": "第三方情报库所称「$200 / 60 天」**已过期，不予采信**；现行官方口径为 **$5 / 90 天且需绑卡**。**不属于 LLM 免费层**，收录意义在于给需要 GPU 的实验留一个低门槛入口。",
        "links": [
            ("Signup Credit 文档（$5 / 90 天）", "https://docs.digitalocean.com/platform/billing/signup-credit/"),
            ("Pricing", "https://www.digitalocean.com/pricing"),
            ("Inference Engine 产品页", "https://www.digitalocean.com/products/inference-engine"),
        ],
    },
    "ncompass": {
        "category": "international",
        "display_name": "NCompass",
        "free_quota": "**业务已转型，不再是 LLM 推理平台**：官方站现定位为 \"GPU performance engineering for opencode\"（面向 opencode 工具的 GPU 性能优化），无 LLM API 与免费额度",
        "validity": "不适用",
        "free_models": [
            "无 LLM 模型服务；第三方情报库所称「$100 免费额度 / 低延迟推理平台」**不予采信**",
        ],
        "preconditions": "不适用",
        "promotions": "无。",
        "notes": "复核判定为已转型（非停服），与免费额度无关；条目保留以便下次巡检复核。",
        "links": [
            ("官方站", "https://ncompass.tech/"),
        ],
    },
    "inception_labs": {
        "category": "international",
        "display_name": "InceptionLabs",
        "free_quota": "新账号送 **1 亿 free tokens**（官方文档原文：\"Every new account includes **100 million free tokens** — **no payment details required**\"），超出后再到 Billing 添加付款方式",
        "validity": "官方文档未载明免费额度的有效期",
        "free_models": [
            "`mercury-2.5`（diffusion-based LLM，官方文档唯一具名的免费可用模型）；模型列表另含 Mercury 2 / Mercury Edit",
            "付费定价：输入 $0.25 / 百万 tokens、输出 $0.75 / 百万 tokens（免费额度用完后适用）",
        ],
        "tier_caveats": [
            "1 亿 tokens 的**有效期官方文档未载明**，也未说明是否按月重置，按一次性到账规划用量",
            "免费额度对应 mercury 系列模型；超出后输入 $0.25 / 输出 $0.75 每百万 tokens，需到 Billing 加付款方式",
        ],
        "preconditions": "注册 Inception Platform 账号；**免费额度阶段无需信用卡**",
        "promotions": "无其他活动记载。",
        "notes": "第三方情报库所称「1000 万 tokens」少了一个数量级，实际为 **1 亿**。**免费额度写在文档站**（`docs.inceptionlabs.ai/get-started`），根站 `/pricing` 路径 404——只查官网首页会误判为「无免费层」。",
        "openai_compat": {
            "summary": "新号 1 亿 free tokens，免信用卡",
            "api_key_label": "Dashboard 申请",
            "api_key_url": "https://platform.inceptionlabs.ai/dashboard/api-keys",
            "base_url": "https://api.inceptionlabs.ai/v1",
            "models": "`mercury-2.5`, `mercury-2`",
        },
        "links": [
            ("文档 Quick Start（免费额度说明）", "https://docs.inceptionlabs.ai/get-started"),
            ("官方主页", "https://www.inceptionlabs.ai/"),
        ],
    },
    "inference_net": {
        "category": "international",
        "display_name": "Inference.net",
        "free_quota": "未核实无需付费即可领取的免费推理额度。首次符合资格的付款赠 $5，属于付费优惠。",
        "validity": "不适用；付费 Starter 按月重置，Pro/Fleet 按周重置。",
        "free_models": ["未核实无需付费的免费推理模型；Inference Pass 是付费订阅。"],
        "preconditions": "注册账号并按量付费或购买订阅；具体付款方式以官网为准。",
        "promotions": "首次符合资格的付款赠 $5；另有申请制开源项目算力资助，非普遍赠额。",
        "notes": "已转型托管 Serverless LLM API，支持 OpenAI 兼容端点及 Anthropic 原生端点。广告支持模型存在额外隐私限制，并不等同免费推理。",
        "links": [
            ("官方定价", "https://inference.net/subscription/"),
            ("API 快速开始", "https://inference.net/docs/api/quickstart/"),
            ("数据保留政策", "https://inference.net/docs/data-retention/"),
            ("官方主页", "https://inference.net/"),
        ],
    },
    "mara": {
        "category": "international",
        "display_name": "Mara",
        "free_quota": "原 MARA Inference Dashboard 已跳转到集团官网，旧套餐入口也不再显示套餐。历史 $5 文案无法验证目前仍可领取。",
        "validity": "历史试用的现行领取条件和有效期未确认",
        "free_models": ["未能从当前可访问的官方页面核实可用的 MARA 模型 API 免费权益"],
        "preconditions": "不适用",
        "promotions": "无。",
        "notes": "MARA 季报确认旗下 Exaion 提供面向企业的私有云和推理基础设施，未披露旧开发者控制台赠额。",
        "links": [
            ("原 Inference Dashboard", "https://cloud.mara.com/"),
            ("MARA 季报", "https://ir.mara.com/sec-filings/all-sec-filings/content/0001507605-26-000028/mara-20260930.htm"),
        ],
    },    # ------------------------------------------------------------------
    # 2026-11-07 新增 13 家：来源为公众号《今日AI羊毛 第13期》18 条优惠的
    # 逐条官方页核实（17 条一致、1 条不一致已按官方口径修正）。
    # 证据层级：除 akamai_cloud（官方域反爬 403，取官方域页面正文快照）外，
    # 均为直接抓取的官方定价页原文。
    # ------------------------------------------------------------------
    "akamai_cloud": {
        "category": "cloud",
        "display_name": "Akamai Cloud (原 Linode)",
        "free_quota": "**新客 US$100 云服务抵扣额度，60 天窗口**；可用于 Compute 套餐、Object Storage、Block Storage、NodeBalancers（GPU 套餐不参与本促销）",
        "validity": "额度自激活起 **60 天**后失效，未用额度不自动续期；属常设新客促销，官方未公布统一领取截止日",
        "free_models": [
            "**无模型级免费层**——$100 为账户级云服务抵扣额度（Compute / Object Storage / Block Storage / NodeBalancers），不是 LLM token 额度",
        ],
        "tier_caveats": [
            "**需绑卡**（Visa/Mastercard/PayPal）：超额部分计入绑卡账单；试用窗口结束后仍在运行的服务继续按标准价扣费——先用完额度再删实例",
            "GPU 套餐不可用本额度；额度不可用于 Marketplace 与第三方服务",
            "仅限新客户",
        ],
        "preconditions": "新客户 + 有效支付方式（Visa/Mastercard/PayPal）；支持 Google/GitHub 单点登录或邮箱注册",
        "promotions": "常设新客 $100/60 天试用促销，官方未公布统一截止日。",
        "notes": "官方域 www.akamai.com 对自动化直连回 403（反爬）；$100/60 天/绑卡三条口径取自官方域名的试用活动页正文与北美定价页 FAQ。",
        "links": [
            ("试用活动页（官方域，中文）", "https://www.akamai.com/zh/lp/akamai-cloud-computing-freetrial"),
            ("邀请注册赠额说明", "https://techdocs.akamai.com/cloud-computing/docs/referral-program"),
            ("北美定价页（FAQ 含 $100/60 天口径）", "https://www.akamai.com/cloud/pricing/north-america"),
            ("注册入口", "https://login.linode.com/signup"),
        ],
    },
    "lightning_ai": {
        "category": "cloud",
        "display_name": "Lightning AI (GPU 云 / Studio)",
        "free_quota": "Free $0 档：**起步最多 30 credits**（官方口径 “30 free credits gets you ~50 GPU hours on interruptible machines”）；1 个免费常驻 Studio（24/7 运行、每 4 小时需重启一次）；最多 2 席、2 张并发 GPU、50GB 持久存储、32 核 CPU Studio",
        "validity": "credits 为一次性起步额度，官方未公布其有效期与免费档结束日期；额度用尽后按秒计费",
        "free_models": [
            "**无模型级免费层**——免费的是 GPU 算力：30 credits 起步额度，官方折算约 50 GPU 小时（interruptible 机器）",
            "免费常驻 Studio —— 24/7 运行但**每 4 小时需重启一次**；Pro 及以上才不限会话时长",
        ],
        "tier_caveats": [
            "**外部清单常写「约 80 免费 GPU 小时」——照抄即错**：官方定价页带数值的 GPU hours 共 5 处、值全为 50（“Get up to 50 free GPU hours” / FAQ “~50 GPU hours” 等），全页「80」与「GPU hours」共现 0 次",
            "免费 Studio 每 4 小时重启，长任务会被打断",
            "「等于多少小时」随卡型差一个数量级（T4 $0.55–0.88/h、A100 $2.19/h、H100 $5.45/h），任何小时数都是折算而非官方面值",
        ],
        "preconditions": "注册账号即可，Free 档明写 No credit card、No commitments；注册环节含手机号验证",
        "notes": "2026-11-07 核实：公众号卡片标题写 80 小时、正文写 75 小时，均与官方页（50）不符，本档案按官方口径收录。",
        "links": [
            ("定价页（含 Free 档与价目表）", "https://lightning.ai/pricing"),
        ],
    },
    "regolo_ai": {
        "category": "international",
        "display_name": "Regolo.ai (欧盟托管推理)",
        "openai_compat": {
            "summary": "30 天试用：每日 100 万 tokens（免绑卡）",
            "api_key_label": "官网注册开通",
            "api_key_url": "https://regolo.ai/",
            "base_url": "https://api.regolo.ai/v1",
            "models": "glm5.2、qwen3.8-27b、qwen3.5-122b、qwen3.5-9b、mistral-small-4-119b、gemma4-31b、apertus-70b 等（价表 Subscription 列标 Included）",
        },
        "free_quota": "**30 天免费试用：每日 100 万 tokens 上限，可用全部 Core Chat 模型**；官方明确 No credit card required、no commitment",
        "validity": "试用期 **30 天自开通起算**；每日 100 万 tokens 按日重置；官方未公布报名截止日，不能视为长期免费档",
        "free_models": [
            "Core Chat 全模型 —— 试用期内 `glm5.2`、`qwen3.8-27b`、`qwen3.5-122b`、`qwen3.5-9b`、`mistral-small-4-119b` 等（价表 Subscription 列均标 Included），**每日 100 万 tokens**",
        ],
        "tier_caveats": [
            "30 天后若不订阅则无法继续以试用条件调用；Core 档 €39.00/月（前 3 个月 70% 折扣），另有 0 月费按量 Pay-as-you-go",
            "试用档带 Stricter rate limits 与 Fair usage throttling——「每日 100 万 tokens」不等于可高速跑满",
            "站方自述 European AI Inference API Provider、zero-retention（GDPR 口径）；属供应商自述，未经独立核实",
        ],
        "preconditions": "注册账号即开试用，免信用卡；是否需要企业邮箱、有无地区限制官方页面未说明",
        "links": [
            ("定价与试用页", "https://regolo.ai/pricing"),
        ],
    },
    "arcade_dev": {
        "category": "tools",
        "display_name": "Arcade (Agent 工具调用层)",
        "free_quota": "Free $0/月：**每月 2,000 次 tool calls**（$0 platform fee, no credit card required），带社区支持（Discord/GitHub）",
        "validity": "免费档按月发放；官方定价页未标注结束日期",
        "free_models": [
            "**无免费模型层**——免费的是 Agent 工具调用配额（每月 2,000 次 tool calls），不是模型 token 额度；模型调用走用户自己的 Key",
        ],
        "tier_caveats": [
            "这是 Agent 工具调用配额，**不是模型 token 额度**，不能当免费对话模型来源",
        ],
        "preconditions": "注册 app.arcade.dev 账号即可，免绑卡",
        "links": [
            ("定价页", "https://www.arcade.dev/pricing"),
            ("注册入口", "https://app.arcade.dev/register"),
        ],
    },
    "crewai": {
        "category": "tools",
        "display_name": "CrewAI (多 Agent 编排)",
        "free_quota": "Basic 免费：$0、**每月 50 次 workflow executions**，含可视化编辑器与 AI copilot、GitHub 集成",
        "validity": "按月发放；官方定价页未标注免费档结束日期",
        "free_models": [
            "**无免费模型层**——免费的是编排执行次数（每月 50 次 workflow executions），模型 token 另算",
        ],
        "tier_caveats": [
            "每月 50 次是**编排执行次数**，模型 token 另算；不是模型腿",
            "对比表里 Basic 与 Enterprise 之间不留中间档",
        ],
        "preconditions": "注册 app.crewai.com 账号即可",
        "links": [
            ("定价页", "https://crewai.com/pricing"),
            ("控制台", "https://app.crewai.com/"),
        ],
    },
    "dify": {
        "category": "tools",
        "display_name": "Dify (云版 Sandbox)",
        "free_quota": "Sandbox 免费：**200 message credits**、5 Apps、1 Member、50 知识库文档、50MB 知识库存储",
        "validity": "**Sandbox 的 200 条不带「/ month」**（同页 Professional 写 5,000 message credits / month、Team 写 10,000 / month）——按官方措辞是一次性体验额度，不是月度额度",
        "free_models": [
            "Sandbox message credits —— 200 条一次性体验额度，按模型类型消耗（不同模型消耗速率不同）；用尽后可切自己的 API Key 继续",
        ],
        "tier_caveats": [
            "200 条不带 / month，别按月领的理解它",
            "知识库命中测试有限速：一分钟内连续 10 次 hit test 会临时限制该工作区后续动作",
        ],
        "preconditions": "注册 cloud.dify.ai 账号即可",
        "links": [
            ("定价页", "https://dify.ai/pricing"),
            ("云版控制台", "https://cloud.dify.ai/"),
        ],
    },
    "onkernel": {
        "category": "cloud",
        "display_name": "Kernel (托管云浏览器)",
        "free_quota": "free $0/月 + 用量费：**每月 $5 免费额度**、5 并发浏览器、live view、stealth mode（含验证码求解与代理）、managed auth（3 connections）、session replay",
        "validity": "每月 $5 额度；官方 FAQ 另写 “Your first $5 in usage is free”",
        "free_models": [
            "**无免费模型层**——免费的是云浏览器用量额度（每月 $5），浏览器时长/算力按用量计费",
        ],
        "tier_caveats": [
            "$5 额度用尽即产生费用",
            "hobbyist $30/月起才升到 $10/月额度与 10 并发",
        ],
        "preconditions": "免绑卡注册（FAQ：“You can sign up without a credit card”）",
        "links": [
            ("定价页", "https://www.kernel.sh/pricing"),
            ("注册入口", "https://dashboard.onkernel.com/sign-up"),
        ],
    },
    "nango": {
        "category": "tools",
        "display_name": "Nango (第三方集成 / API 连接)",
        "free_quota": "Free $0/月：10 个 connections、**10 hours 计算/月**、10GB 数据传输/月、不限 environments",
        "validity": "按月发放；官方定价页未标注结束日期",
        "free_models": [
            "**无免费模型层**——免费的是集成同步算力（10 小时计算/月 + 10GB 传输/月），与模型额度无关",
        ],
        "tier_caveats": [
            "免费档的 10 小时计算是**集成同步算力**，不是模型 token",
            "Pay-as-you-go 档为 $50/月",
        ],
        "preconditions": "注册 app.nango.dev 账号即可",
        "links": [
            ("定价页", "https://nango.dev/pricing"),
            ("注册入口", "https://app.nango.dev/signup"),
        ],
    },
    "novita_ai": {
        "category": "international",
        "display_name": "Novita AI",
        "free_quota": "Apodex 1.1 Mini 曾上线限免。现行模型目录未列出，原详情入口返回 404，无法确认仍可免费调用。",
        "validity": "历史上线活动；当前免费资格未确认",
        "free_models": [
            "Ling 3.0 Flash Fin —— 现行官方价表列有输入 $0.075、缓存读 $0.015、输出 $0.22 / 百万 tokens；旧模型详情地址已失效，未核实免费豁免条款。",
        ],
        "tier_caveats": ["Apodex 的历史零价和 Ling 的限免徽章均不足以证明有可用免费额度。调用前核对实际价格。"],
        "preconditions": "注册账号并创建 API Key；以模型目录和账户计费条件为准",
        "links": [
            ("模型 API 定价表", "https://novita.ai/pricing"),
            ("现行模型目录", "https://novita.ai/models"),
            ("Apodex 上线促销说明", "https://blogs.novita.ai/apodex-1-1-mini-on-novita-ai-api-quickstart-pricing/"),
        ],
    },
    "parallel_ai": {
        "category": "international",
        "display_name": "Parallel Web API (数据 / 搜索 API)",
        "free_quota": "Build（Pay-as-you-go）：符合条件的绑卡组织每月自动获一笔 **$5 免费额度**，按各 API 单价抵扣；注册最高另赠 **$80**，另有最高 **$250 startup credits**",
        "validity": "每月发放 $5；未用余额月底清零",
        "free_models": [
            "Web 数据与搜索 API —— 共享每月 $5 额度。按最低单价计算，最多抵扣 5,000 次 Search 请求或 5,000 个 Extract URL；混用各 API 时按实际单价扣减",
        ],
        "tier_caveats": [
            "月度额度用尽后，超额用量按标准费率扣卡",
            "Build 档 Search/Extract 限速 600 次/分钟，Decisions API 600 次/分钟，Task API 2,000 次/分钟；Scale 付费档 Search/Extract 限速 3,000 次/分钟（Search 的 Turbo 模式除外）",
            "Task API 起步 $5 / 1,000 次成功运行，Responses API 起步 $10 / 1,000 次成功请求",
            "注册赠金与 startup credits 以官方定价页为准",
        ],
        "preconditions": "月度 $5 需绑卡，每张卡仅能为一个组织开通；Marketplace 和后付费组织不符合月度赠额资格",
        "links": [
            ("定价页", "https://parallel.ai/pricing"),
            ("月度免费额度说明", "https://parallel.ai/blog/free-tier-parallel"),
            ("控制台", "https://platform.parallel.ai/"),
        ],
    },
    "portkey": {
        "category": "tools",
        "display_name": "Portkey (Prisma AIRS AI Gateway)",
        "free_quota": "官方文档确认托管网关 Free 档每月 10,000 请求；开源 Gateway 可自托管。",
        "validity": "托管网关按月计；以官方文档及账户显示为准",
        "free_models": ["Portkey 是网关；上游模型费用由模型服务商单独计量"],
        "tier_caveats": ["免费请求数属于网关；上游模型由供应商单独计费。"],
        "preconditions": "注册 app.portkey.ai 账号即可",
        "links": [["官方套餐 FAQ", "https://portkey.ai/docs/introduction/what-is-portkey"], ["控制台", "https://app.portkey.ai/"]],
    },
    "v0_vercel": {
        "category": "tools",
        "display_name": "v0 by Vercel (生成式前端)",
        "free_quota": "Free $0/月：**每天 7 条消息（7 message/day limit，按天重置）**，含 v0 访问、部署到 Vercel、Design Mode、GitHub 同步",
        "validity": "常设免费计划，官方未标试用期或结束日期；额度用尽无当日重置通道，需等次日或升级",
        "free_models": [
            "v0 生成 —— **每天 7 条消息**，按天重置；Plus $30/人/月才含 $30 月度额度 + 每日登录 $2，免费档两者都没有",
        ],
        "tier_caveats": [
            "「每天 7 条」是档位长期限制，非促销；按 7×30 折算约每月 210 次生成——折算值，官方没写过月度数",
            "部署产物跑在 Vercel 侧，流量/函数用量按 Vercel 自己的 Hobby 档计，不在这 7 条里",
        ],
        "preconditions": "注册 Vercel/v0 账号即可；官方定价页未写需要邀请或企业资质，是否需绑卡官方未说明",
        "links": [
            ("定价页", "https://v0.app/pricing"),
        ],
    },
    "zilliz_cloud": {
        "category": "cloud",
        "display_name": "Zilliz Cloud (托管 Milvus 向量库)",
        "free_quota": "Serverless Free $0/月：**5GB 存储 + 每月 2.5M vCU** + 最多 5 个 collection",
        "validity": "官方写 per month included；未标结束日期",
        "free_models": [
            "**无免费模型层**——免费的是托管向量库资源（5GB 存储 + 2.5M vCU/月 + 5 collections）",
        ],
        "tier_caveats": [
            "vCU 是计算单元，向量检索密集时消耗快",
            "5GB/250 万 vCU 是 Serverless 档口径，Dedicated 档另算",
        ],
        "preconditions": "注册 cloud.zilliz.com 账号即可",
        "links": [
            ("定价页", "https://zilliz.com/pricing"),
            ("注册入口", "https://cloud.zilliz.com/signup"),
        ],
    },
    # ------------------------------------------------------------------
    # 2026-11-09 新增 4 家：来源为公众号「科技插班生」《11 月免费大模型清单｜25 个入口，
    # 哪些真能接进工具？》（2026-11-09）所列 25 入口中、本档案尚未覆盖且符合收录标准
    # （自研模型或自有推理设施）的 4 家，逐条官方页核实。
    # 证据层级：ModelScope=一手官方文档+官方公告；SambaNova=官方页（部分占位符未渲染）；
    # Typhoon=官方英文文档/FAQ/限速表；StepFun=官方定价与限速页。
    # ------------------------------------------------------------------
    "modelscope": {
        "category": "domestic",
        "display_name": "ModelScope 魔搭社区",
        "free_quota": "每日登录免费领取 200 积分（魔粒）；绑定阿里云账号 +50 魔粒/日（短期、每日最多 1 次）；收藏/喜欢 +2 魔粒/次（短期、每日最多 10 次）；验证邮箱、编辑个人介绍、配置个人主页各 +50 魔粒（长期、首次发放）；发布 AIGC 作品 +10 魔粒/次（每日最多 10 次）、发布 AIGC 模型 +10 魔粒/次（每日最多 5 次）；影响力激励 20–50 魔粒/次。",
        "validity": "魔粒分短期（生效时长 24 小时）与长期（生效时长 90 天），过期时间自发放时刻起算；使用时效期内发放与此前攒下的魔粒等价，系统自动优先扣减最临近过期的。API-Inference 按次扣减魔粒（平均）：轻量 0.5 魔粒/次、主流 1 魔粒/次、旗舰 2 魔粒/次。",
        "free_models": [
            "API-Inference 共享池在架模型按魔粒按次计费（轻量约 0.5 魔粒/次、主流 1、旗舰 2）",
        ],
        "tier_caveats": [
            "旧口径「每天 2000 次免费调用」已作废（2026-08 魔粒制上线），第三方文档仍在流传——勿按 2000 次/天排期",
            "魔粒是按次消耗的积分：每日登录奖励当日（短期魔粒 24 小时）有效、不累计；勿按固定调用次数或累计余额排期，余额随每次调用下降",
            "必须绑定阿里云账号并实名，否则 API 返回 401（please bind your alibaba cloud account before use）",
            "官方警告：勿用于需要高并发与 SLA 保障的线上任务；并发为动态限流，无公开 RPM/TPM 数字（以控制台为准）",
            "老模型会从 API-Inference 下架；魔粒余额与 AIGC 生图、模型训练共用",
            "系统原因导致的推理/训练失败全额返还魔粒；用户主动取消：训练仍扣、推理返还",
            "国际站入口 https://api-inference.modelscope.ai/ ，token 页 https://modelscope.ai/my/myaccesstoken",
            "收录依据：ModelScope 平台自身提供 API-Inference 推理服务（官方文档称免费推理由阿里云提供算力支持），服务对象是平台托管的开源模型——非转售上游闭源模型 API 的中转站",
        ],
        "preconditions": "需绑定阿里云账号并完成实名",
        "openai_compat": {
            "summary": "OpenAI 兼容（API-Inference 共享池）",
            "api_key_label": "ModelScope SDK 令牌",
            "api_key_url": "https://modelscope.cn/my/myaccesstoken",
            "base_url": "https://api-inference.modelscope.cn/v1",
            "models": ["Qwen/Qwen3.5-35B-A3B", "Qwen/Qwen2.5-Coder-32B-Instruct"],
        },
        "links": [
            ("魔粒计费文档", "https://modelscope.cn/docs/magicube/intro"),
            ("魔粒公告", "https://modelscope.cn/headlines/detail/342"),
        ],
    },
    "sambanova": {
        "category": "international",
        "display_name": "SambaNova Cloud",
        "free_quota": "未核实到当前有效的注册赠金；页面脚本中的 $5 配置不能证明实际发放，不予采信。",
        "validity": "未核实到赠金及其有效期；不采用脚本中的 3650 天配置。",
        "free_models": [
            "**未核实到可免付费调用的模型层**：Free 计划可访问 Production 模型，但官方要求添加付款方式并购买 credits 后发起首次请求",
        ],
        "tier_caveats": [
            "Free 是计划名称，不代表模型调用免费；Plans 页明确要求添加付款方式并购买 credits",
            "页面脚本含赠金配置与模板文案，但不足以证明当前注册权益；调用前以实际账单和账户权益为准",
            "Preview 模型仅 Developer/Enterprise 计划可见，Free 计划只有 Production 模型",
            "收录依据：SambaNova 自有 RDU 推理硬件与 Cloud 推理设施，非转售上游模型 API 的中转站",
        ],
        "preconditions": "注册账号；官方 Plans 页要求添加付款方式并购买 credits 后发起首次请求",
        "links": [("Plans 页", "https://cloud.sambanova.ai/plans")],
    },
    "typhoon": {
        "category": "international",
        "display_name": "Typhoon (OpenTyphoon)",
        "free_quota": "官方提供常设免费的 research showcase API：文本模型 5 RPS / 200 RPM，仅供研究评估。",
        "validity": "research showcase 当前免费；beta 服务，官方未承诺永久可用或 SLA。",
        "free_models": [
            "`typhoon-v2.5-30b-a3b-instruct`、`typhoon-v2.1-12b-instruct` —— 免费，各 5 RPS / 200 RPM",
            "`typhoon-ocr` —— 免费，2 RPS / 20 RPM",
            "`typhoon-asr-realtime` —— 免费，100 RPM（官方未列 RPS 数值）",
        ],
        "tier_caveats": [
            "免费 research showcase，由 SCB 10X 开发维护；处于 beta，按现状提供，无正式支持或 SLA",
            "官方收集 API 使用数据以改进模型和 API，并称不向第三方分享；发送敏感内容前请先核对数据使用条款",
            "按模型执行 RPS / RPM 限流，超限返回 429；生产级服务建议使用官方合作平台",
        ],
        "preconditions": "在 Typhoon Playground 注册并创建 API Key",
        "openai_compat": {
            "summary": "research showcase 免费，文本 5 RPS / 200 RPM",
            "api_key_label": "Typhoon Playground", "api_key_url": "https://playground.opentyphoon.ai/",
            "base_url": "https://api.opentyphoon.ai/v1",
            "models": ["typhoon-v2.5-30b-a3b-instruct", "typhoon-v2.1-12b-instruct"],
        },
        "links": [
            ("官方文档", "https://docs.opentyphoon.ai/en/"),
            ("免费政策与数据使用", "https://docs.opentyphoon.ai/en/faq/"),
            ("模型限速", "https://docs.opentyphoon.ai/en/rate-limits/"),
        ],
    },
    "stepfun": {
        "category": "domestic",
        "display_name": "阶跃星辰 StepFun",
        "free_quota": "开放平台列明公开模型按实际用量计费。公开定价和账单说明未公示普遍新客赠额。Builder Program 需单独申请。",
        "validity": "无已确认的普遍适用免费额度。",
        "free_models": [
            "StepAudio 3 及公开模型按现行定价计费；未核实通用免费模型档。",
        ],
        "tier_caveats": [
            "原限免只覆盖指定模型，本次生效后的价格按 2026-11-23 中午起的官方价表。",
            "Step 5 Preview 仅缓存命中输入价格：2026-10-14 00:30 前已按量调用该模型的用户保留 0.35 元/百万 tokens；其他用户为 0.70 元，非缓存输入与输出另计费",
            "个人账户 V0（累计现金充值不足 ¥100）：并发 5、100 RPM、500,000 TPM；随充值档位提升，容量不足时官方可能临时调整",
            "收录依据：阶跃星辰自研 Step 系列与 StepAudio 语音模型（自研模型厂商），无转售闭源模型 API 的业务",
        ],
        "preconditions": "注册 platform.stepfun.com 账号，个人账户需完成实名认证",
        "links": [
            ("定价详情", "https://platform.stepfun.com/docs/zh/guides/pricing/details"),
            ("实名要求与限速", "https://platform.stepfun.com/docs/zh/guides/pricing/rate-limits"),
            ("官方账单说明", "https://platform.stepfun.com/docs/zh/guides/organization/billing"),
            ("Builder Program", "https://platform.stepfun.com/builder-program"),
        ],
    },
}


# ---------------------------------------------------------------------------
# AI 巡检补丁（profile_overrides.json）
#
# 每日巡检检测到官方页面变化时，AI 只向 profile_overrides.json 写结构化补丁，
# 不修改本文件。补丁按字段整体覆盖（free_models 等列表给出完整新内容）；
# 下划线开头的键（_updated / _evidence / _summary）为元信息，不参与渲染。
# 白嫖攻略元数据通过补丁中的 guide_meta 覆盖 GUIDE_META。
# ---------------------------------------------------------------------------
_OVERLAY_PATH = Path(__file__).resolve().parent / "profile_overrides.json"
_OVERLAY_FIELDS = {
    "category", "display_name", "free_quota", "validity", "free_models",
    "preconditions", "promotions", "notes",
    "invite_reward", "student_benefit", "openai_compat", "tier_caveats",
}

#: 巡检证据的展示顺序（键名即 crawler_llm_intel.KEYWORD_GROUPS 的分组名）。
#: 免费层 > 注册赠送 > 邀请返利 > 学生扶持 > 限时活动 > 套餐 > 限制条件。
EVIDENCE_DISPLAY_ORDER = (
    "free_tier", "signup_bonus", "referral", "student",
    "activity", "subscription", "condition",
)


def _load_overrides() -> dict:
    try:
        data = json.loads(_OVERLAY_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as exc:
        # 静默返回 {} 会让全部覆写无痕消失（渲染回退到基线档案）；
        # 存档留证并大声告警，文件本身不动，修复前每次加载都会提醒。
        import sys
        from datetime import date
        print(f"[warn] {_OVERLAY_PATH.name} 解析失败（{exc}），"
              "覆写档案本轮全部失效；请修复该文件（未改动原文件）", file=sys.stderr)
        try:
            backup = _OVERLAY_PATH.with_name(
                f"{_OVERLAY_PATH.name}.corrupt-{date.today().isoformat()}")
            if not backup.exists():
                backup_corrupt(_OVERLAY_PATH)
        except OSError as backup_error:
            print(f"[warn] 备份 {_OVERLAY_PATH} 失败：{backup_error}", file=sys.stderr)
        return {}
    return data if isinstance(data, dict) else {}


_PROFILE_OVERRIDES: dict = _load_overrides()


def reload_overrides() -> dict:
    """AI 写入新补丁后在同一进程内调用，重新加载 JSON。"""
    global _PROFILE_OVERRIDES
    _PROFILE_OVERRIDES = _load_overrides()
    return _PROFILE_OVERRIDES


_OVERLAY_META_KEYS = {"_updated", "_summary", "_evidence", "guide_meta"}
_OVERLAY_WARNED: set[tuple[str, str]] = set()


def _apply_overlay(profile: dict, vendor_id: str) -> dict:
    patch = _PROFILE_OVERRIDES.get(vendor_id)
    if not isinstance(patch, dict):
        return profile
    merged = dict(profile)
    for key, val in patch.items():
        if key in _OVERLAY_FIELDS:
            merged[key] = val
        elif key not in _OVERLAY_META_KEYS and (vendor_id, key) not in _OVERLAY_WARNED:
            # 手写 typo 此前被静默丢弃：告警一次（每厂商每键），不中断渲染
            import sys
            _OVERLAY_WARNED.add((vendor_id, key))
            print(f"[warn] profile_overrides.json：{vendor_id} 含未知键 {key!r}，"
                  "已忽略（不在 _OVERLAY_FIELDS）", file=sys.stderr)
    return merged


def get_guide_meta(vendor_id: str, today=None) -> dict:
    """攻略元数据：GUIDE_META 为基线，AI 补丁中的 guide_meta 整体覆盖。"""
    meta = dict(GUIDE_META.get(vendor_id, {}))
    patch = _PROFILE_OVERRIDES.get(vendor_id)
    if isinstance(patch, dict) and isinstance(patch.get("guide_meta"), dict):
        # 推荐是编辑判断，不能由自动事实补丁新增或覆盖。
        meta.update({k: v for k, v in patch["guide_meta"].items() if k != "pick"})
    # For explicitly dated grants, stop advertising the expired tier even
    # when the official announcement and historical evidence remain online.
    from ops.offer_conditions import deadline_active, strip_dead_promos
    deadlines = meta.get("tier_deadlines") or {}
    if deadlines:
        previous = meta.get("tiers", [])
        meta["tiers"] = [
            tier for tier in previous
            if not deadlines.get(tier) or deadline_active(deadlines[tier], today)
        ]
        if meta["tiers"] != previous:
            for field in ("short", "tip"):
                if isinstance(meta.get(field), str):
                    meta[field] = strip_dead_promos(meta[field], today)
    return meta


def get_profile_evidence(vendor_id: str) -> tuple[str, list[str]]:
    """Latest accepted factual patch date and its recorded official source URLs."""
    patch = _PROFILE_OVERRIDES.get(vendor_id, {})
    updated = str(patch.get("_updated", ""))[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", updated):
        updated = ""
    urls = list(dict.fromkeys(
        item["url"] for item in patch.get("_evidence", [])
        if isinstance(item, dict) and isinstance(item.get("url"), str)
        and item["url"].startswith(("https://", "http://"))
    ))
    return updated, urls


def get_provider_profile(vendor_id: str, brand: str = "", homepage: str = "") -> dict:
    if vendor_id in PROVIDER_PROFILES:
        return _apply_overlay(PROVIDER_PROFILES[vendor_id], vendor_id)
    base = {
        "category": "domestic",
        "display_name": brand or vendor_id,
        "free_quota": "详见官方最新控制台活动公告",
        "validity": "以官方控制台说明为准",
        "free_models": ["免费模型与额度以官方控制台实时信息为准"],
        "preconditions": "注册官方账号",
        "promotions": "提供标准开发者支持",
        "notes": "以官方页面实时信息为准",
        "links": [("官方主页", homepage or "")],
    }
    return _apply_overlay(base, vendor_id)


#: 抓来的页面原文（厂商自己发布的 .md 尤其明显，如 `aistudio.google.com/docs/billing.md`）
#: 把站内链接写成相对地址：`[Active project](/docs/api-key#google-cloud-projects)`。
#: 证据引文原样抄进 README 后，那条相对地址在仓库里既不是文件也不是页面，
#: 「README 本地链接必须存在」的守卫判它失效，读者点了也是 404。
_MD_LINK_RE = re.compile(r"(!?\[[^\]]*\])\(([^)]*)\)")


def absolutize_md_links(text: str, base_url: str) -> str:
    """把 markdown 链接里的相对地址按引文出处补成绝对地址。

    绝对地址（带 scheme）、纯页内锚点没有出处可补，原样返回；`base_url` 为空时不动文本。
    """
    if not base_url or "[" not in text:
        return text

    def _fix(m: re.Match) -> str:
        href = m.group(2).strip()
        if not href or href.startswith("#") or re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*:", href):
            return m.group(0)
        return f"{m.group(1)}({urljoin(base_url, href)})"

    return _MD_LINK_RE.sub(_fix, text)


def _trim_quote(text: str, limit: int) -> str:
    """按长度截断引文，且不许把 markdown 链接拦腰切断。

    切点落进 `[文字](url)` 时摘掉 URL 只留文字，落进 `[文字` 时丢掉半截中括号——
    否则 README 表格里漏出的是没闭合的方括号与半条 URL。补全后的绝对地址比相对地址
    长得多，更容易撞上这条线，所以这条守卫是补全的配套，不是可选。
    """
    if len(text) <= limit:
        return text
    cut = text[:limit - 1]
    split_link = re.search(r"!?\[([^\]]*)\]\([^)]*$", cut)
    if split_link:
        cut = cut[:split_link.start()] + split_link.group(1)
    else:
        open_bracket = re.search(r"!?\[[^\]]*$", cut)
        if open_bracket:
            cut = cut[:open_bracket.start()]
    return cut.rstrip() + "…"


def render_freellm_table(intel, profile: dict, index: int) -> list[str]:
    """参考 FreeLLM-API-KeyHub 生成美观、详尽且无状态噪点的 Markdown 规格表。"""
    out: list[str] = []
    dname = profile.get("display_name", intel.brand)
    hp = intel.homepage or (profile["links"][0][1] if profile.get("links") else "")

    for legacy in profile.get("merged_vendors", []):
        # Old generated RSS links use the historical README anchor.
        anchor = legacy.get("readme_anchor", "")
        if re.fullmatch(r"[\w-]+", anchor):
            out.extend([f'<a id="{anchor}"></a>', ""])
    out.append(f"### {index}. {dname}")
    out.append("")
    out.append("| 字段 | 详情 |")
    out.append("|------|------|")
    out.append(f"| **平台名称** | [{dname}]({hp}) |")
    # 免费模型与额度合并展示：每个模型内联其免费额度 / 限速，不再分两栏
    fm = profile.get('free_models', '—')
    if isinstance(fm, (list, tuple)):
        fm_cell = "<br>".join(f"• {item}" for item in fm)
    else:
        fm_cell = str(fm)
    out.append(f"| **免费模型与额度** | {fm_cell} |")
    out.append(f"| **注册福利 / 账户赠送** | {profile.get('free_quota', '—')} |")
    out.append(f"| **额度有效期** | {profile.get('validity', '—')} |")
    out.append(f"| **前置条件 / 限制** | {profile.get('preconditions', '—')} |")
    # 免费层的真实边界：只免旧版？限速多少？能否商用？各平台差异极大，
    # 用独立字段强制写清，避免「全家桶永久免费」这类覆盖关键限制的笼统说法
    if profile.get("tier_caveats"):
        caveats = profile["tier_caveats"]
        cell = "<br>".join(f"• {item}" for item in caveats) if isinstance(caveats, (list, tuple)) else str(caveats)
        out.append(f"| **免费层限制 / 注意事项** | {cell} |")
    out.append(f"| **邀请 / 特惠活动** | {profile.get('promotions', '—')} |")
    # 邀请返利与学生扶持是独立维度：只有存在可核实的官方记载时才出这两行
    if profile.get("invite_reward"):
        out.append(f"| **邀请 / 拉新奖励** | {profile['invite_reward']} |")
    if profile.get("student_benefit"):
        out.append(f"| **学生 / 高校扶持** | {profile['student_benefit']} |")

    # 提取实时巡检证据（如果页面抓取到了真实事实，翻译为中文后嵌入表格）
    # 证据分组键必须与 crawler_llm_intel.KEYWORD_GROUPS 的分组名一致；
    # 按「与免费额度相关性」从高到低取前 3 条。历史上这里写的是 trial_bonus /
    # monthly_sub / promotions / constraints 等不存在的分组名，导致只有 free_tier 生效。
    live_items = []
    if intel.evidence:
        for key in EVIDENCE_DISPLAY_ORDER:
            snips = intel.evidence.get(key) or []
            for sn in snips[:1]:  # 每类取 1 条动态
                # 自动翻译非中文；引文里的相对链接先按出处补成绝对地址，
                # 再洗标点（标点清洗会保护 https:// 开头的整段）
                trans = normalize_zh_punct(
                    absolutize_md_links(
                        translate_to_zh(sn.text, protect_titles=False), sn.url))
                # 截断：防单条证据撑爆表格
                if len(trans) > 120:
                    trans = _trim_quote(trans, 120)
                live_items.append(f"• {trans}")
    if live_items:
        live_str = "<br>".join(live_items[:3])
        out.append(f"| **实时巡检证据** | {live_str} |")

    # 官方直达链接
    link_parts = []
    for label, url in profile.get("links", []):
        if url:
            link_parts.append(f"[{label}]({url})")
    if not link_parts and hp:
        link_parts.append(f"[官方主页]({hp})")
    out.append(f"| **官方直达** | {' ｜ '.join(link_parts)} |")

    if profile.get("notes"):
        out.append(f"| **特别说明** | {profile['notes']} |")

    out.append("")
    return out
