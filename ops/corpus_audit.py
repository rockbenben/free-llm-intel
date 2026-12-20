"""Read-only historical article screening. Results are candidates, not translations reviewed."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import argparse
import json
import re
import subprocess
from urllib.parse import urlsplit

import fulltext

CORPUS = Path("docs/articles")
# Match complete control labels, not prose that merely contains the same words.
RULES = {
    "image-empty-address": re.compile(r"!\[[^]\n]*\]\(\s*\)"),
    "image-nested-address": re.compile(r"!\[[^]\n]*\]\(\["),
    "html-media-as-text": re.compile(r"^\s*<(?:picture|img|video|audio|figure|iframe)\b", re.I),
    "interactive-control": re.compile(
        r"^\s*(?:播放视频|暂停视频|复制代码|展开所有演示|下载视频|Copy code|Pause video|Play video)\s*$"),
    "related-cards": re.compile(r"^\s*(?:More Articles from our Blog|More from this author)\s*$"),
    "empty-numbered-reference": re.compile(r"\[\[(?:\d+|\*)\]\]\(\)"),
    "replacement-character": re.compile(r"\ufffd"),
}
IMAGE = re.compile(r"!\[[^]\n]*\]\((https?://[^)\s]+)\)")
CODE_LANGUAGE_LABEL = re.compile(r"^(?:python|bash|sh|json|bibtex|javascript|typescript)(?=[{[#<'\"])", re.I)
QWEN_MEDIA_CONTROL = re.compile(r"^(?:Expand|Collapse|\d{2}:[0-5]\d(?:\s*/\s*\d{2}:[0-5]\d)?)$")
FAIL_ON_NEW = frozenset({"unclosed-fence", "image-nested-address"})


def inspect_body(body: str, *, vendor: str = "") -> tuple[list[dict], Counter]:
    """Locate only structure. Never fetch URLs, execute examples or rewrite from this report."""
    lines = body.splitlines()
    fences = list(fulltext._fence_ranges(lines))
    code_indices = set()
    hits = []
    for block in fences:
        opening = fulltext._opening_fence(lines[block.start])
        code_indices.update(block)
        if len(block) < 2 or not fulltext._closes_fence(
                fulltext._MARKDOWN_FENCE_RE.match(lines[block.stop - 1]), opening[1]):
            hits.append({"rule": "unclosed-fence", "line": block.start + 1})
        if (vendor == "aliyun_qwen" and not opening[2].strip() and len(block) >= 3
                and CODE_LANGUAGE_LABEL.match(lines[block.start + 1])):
            hits.append({"rule": "qwen-code-ui-label", "line": block.start + 2})
    images = Counter()
    sections = []
    for i, line in enumerate(lines):
        if i in code_indices:
            continue
        # Do not treat a deliberately shown inline Markdown example as publisher UI.
        plain = re.sub(r"(`+).*?\1", "", line)
        for rule, pattern in RULES.items():
            if pattern.search(plain):
                hits.append({"rule": rule, "line": i + 1})
        if vendor == "aliyun_qwen" and QWEN_MEDIA_CONTROL.fullmatch(plain.strip()):
            hits.append({"rule": "qwen-media-ui-label", "line": i + 1})
        if h2 := re.fullmatch(r" {0,3}##\s+(.+?)\s*#*\s*", plain):
            sections.append((i + 1, h2[1].strip().casefold()))
        images.update(IMAGE.findall(plain))
        if re.match(r"^#\s", plain) and plain.count("![") >= 2:
            hits.append({"rule": "multiple-media-in-title", "line": i + 1})
    # A single repeated subheading is ordinary. Flag a matching run of three
    # distinct H2s only when separated by enough prose to be article sections.
    previous = {}
    for x, y, z in zip(sections, sections[1:], sections[2:]):
        start = x[0]
        key = (x[1], y[1], z[1])
        if len(set(key)) < 3 or z[0] - start < 12:
            continue
        earlier = previous.setdefault(key, start)
        if earlier != start and earlier < start - 12:
            hits.append({"rule": "repeated-section-sequence", "line": start, "first": earlier})
            break
    return hits, images


def restore_official_pre_fences(body: str, html: str) -> tuple[str, int]:
    """Repair old short outer fences only when the entire inner source pre matches."""
    tree = fulltext._TreeBuilder()
    tree.feed(html)
    fixed = 0
    fence = chr(96) * 3
    for n in fulltext._iter_nodes(fulltext._find_main(tree.root)):
        if n.tag != "pre" or n.skip:
            continue
        original = fulltext._text_of(n).strip("\n")
        new = fulltext._fenced_code(original)
        old = f"{fence}\n{original}\n{fence}"
        if new == old:
            continue
        needle = "\n" + old + "\n"
        wrapped = "\n" + body + "\n"
        if wrapped.count(needle) == 1:
            body = wrapped.replace(needle, "\n" + new + "\n", 1)[1:-1]
            fixed += 1
    return body, fixed


FIGURE_CAPTION = re.compile(r"^ {0,3}\*?(?:Figure|图)\s*([1-9]\d*)\s*[.：:]\s*(\S.*?)\s*\*?$", re.I)


def restore_official_figures(body: str, verified: dict[int, str]) -> tuple[str, tuple[int, ...]]:
    """Place already-verified official assets at unique, empty figure slots.

    The mapping must come from the author's own paired image and caption. A
    number alone is not evidence for an image URL. This helper never fetches
    or guesses assets, moves existing illustrations, or edits captions.
    """
    lines = body.split("\n")
    fenced = {i for block in fulltext._fence_ranges(lines) for i in block}
    locations: dict[int, list[tuple[int, str]]] = {}
    for i, line in enumerate(lines):
        if i not in fenced and (match := FIGURE_CAPTION.fullmatch(line)):
            locations.setdefault(int(match[1]), []).append((i, match[2]))
    inserts = {}
    used = Counter(verified.values())
    for number, url in verified.items():
        slots = locations.get(number, [])
        if len(slots) != 1 or url in body or used[url] != 1 or re.search(r"[\s<>()]", url):
            continue
        try:
            asset = urlsplit(url)
        except ValueError:
            continue
        if asset.scheme != "https" or not asset.hostname or asset.username or asset.password or asset.fragment:
            continue
        i, caption = slots[0]
        prev = i - 1
        while prev >= 0 and not lines[prev].strip():
            prev -= 1
        # The previous block already contains an illustration or embedded media.
        if prev >= 0 and prev not in fenced:
            block = prev
            while block > 0 and lines[block - 1].strip() and block - 1 not in fenced:
                block -= 1
            if re.search(r"!\[|<(?:img|picture|figure|video)\b", "\n".join(lines[block:prev + 1]), re.I):
                continue
        label = re.sub(r"[\[\]\\*]", "", caption).strip()[:120]
        inserts[i] = (number, f"![{label}]({url})")
    out = []
    for i, line in enumerate(lines):
        if i in inserts:
            if out and out[-1]:
                out.append("")
            out.extend((inserts[i][1], ""))
        out.append(line)
    return "\n".join(out), tuple(v[0] for _, v in sorted(inserts.items()))


_REFERENCE_HEADING = re.compile(r"^( {0,3})(#{1,6})\s+(.*?)\s*#*\s*$")
_EMPTY_REFERENCE_LABEL = re.compile(r"^(\s*(?:[-+*]\s+)?)\[\[([1-9]\d*)\]\]\(\)(?=\s*[:：])")


def repair_empty_reference_labels(body: str, source_anchor_ids: set[int]) -> tuple[str, tuple[int, ...]]:
    """Remove phantom links only in a bibliography, after checking the author's numbered anchors."""
    lines = body.split("\n")
    code = {i for slot in fulltext._fence_ranges(lines) for i in slot}
    active = 0
    hits = {}
    for i, line in enumerate(lines):
        if i in code:
            continue
        if heading := _REFERENCE_HEADING.match(line):
            depth = len(heading[2])
            if active and depth <= active:
                active = 0
            if heading[3].strip().casefold() in {"references", "参考文献", "參考文獻"}:
                active = depth
        if active and (match := _EMPTY_REFERENCE_LABEL.match(line)):
            number = int(match[2])
            if number in source_anchor_ids:
                hits.setdefault(number, []).append((i, match))
    edited = []
    for number, found in hits.items():
        if len(found) != 1:
            continue
        i, match = found[0]
        lines[i] = f"{match[1]}[{number}]" + lines[i][match.end():]
        edited.append(number)
    return "\n".join(lines), tuple(edited)


def _git(root: Path, *args: str) -> bytes:
    return subprocess.run(("git", *args), cwd=root, capture_output=True, check=True).stdout


def _changes(root: Path, base: str) -> set[str]:
    revision = _git(root, "rev-parse", "--verify", base + "^{commit}").decode().strip()
    changed = _git(root, "diff", "--name-only", "-z", "--diff-filter=ACMRT", revision, "--", str(CORPUS))
    new = _git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", str(CORPUS))
    return {p for p in (changed + new).decode().split("\0") if p.endswith(".md")}


def _baseline(root: Path, revision: str, paths: list[Path]) -> dict[str, str]:
    """Read all changed baseline files in a single Git process."""
    if not paths:
        return {}
    rev = _git(root, "rev-parse", "--verify", revision + "^{commit}").decode().strip()
    relative = [p.relative_to(root).as_posix() for p in paths]
    batch = "".join(f"{rev}:{name}\n" for name in relative).encode()
    raw = subprocess.run(("git", "cat-file", "--batch"), cwd=root, input=batch,
                         capture_output=True, check=True).stdout
    offset = 0
    bodies = {}
    for name in relative:
        end = raw.index(b"\n", offset)
        header = raw[offset:end].split()
        offset = end + 1
        if header[-1] == b"missing":
            continue
        if len(header) != 3 or header[1] != b"blob":
            raise ValueError(f"not a baseline article blob: {name}")
        size = int(header[2])
        bodies[name] = raw[offset:offset + size].decode("utf-8")
        if raw[offset + size:offset + size + 1] != b"\n":
            raise ValueError(f"incomplete baseline article blob: {name}")
        offset += size + 1
    return bodies


def corpus_report(root: Path, paths: list[Path], *, base: str = "") -> dict:
    """Pair each bilingual snapshot, but expose image parity only as advisory."""
    summaries, image_sets, hard = {}, {}, []
    checked = 0
    baseline = _baseline(root, base, paths) if base else {}
    for path in paths:
        rel = path.relative_to(root).as_posix()
        if not path.is_file():
            continue
        checked += 1
        fm, body = fulltext.read_body_doc(path)
        if not body.strip():
            continue
        vendor = path.parent.name
        hits, images = inspect_body(body, vendor=vendor)
        canonical = rel.removesuffix(".en.md") + ".md" if rel.endswith(".en.md") else rel
        image_sets.setdefault(canonical, {})["en" if rel.endswith(".en.md") else "zh"] = images
        if hits:
            summaries[rel] = {"path": rel, "source": fm.get("url", ""), "findings": hits}
        if base:
            previous = Counter()
            if rel in baseline:
                _, old = fulltext.parse_body_doc(baseline[rel], path)
                previous.update(x["rule"] for x in inspect_body(old, vendor=vendor)[0])
            now = Counter(x["rule"] for x in hits)
            hard.extend({"path": rel, "rule": k, "new": n}
                        for k, n in (now - previous).items() if k in FAIL_ON_NEW)

    pairs = 0
    for rel, pair in image_sets.items():
        if pair.keys() != {"en", "zh"}:
            continue
        pairs += 1
        n, z = sum(pair["en"].values()), sum(pair["zh"].values())
        # A strict URL multiset comparison comes from the existing translation QC.
        # This advisory helps find entire image sets absent from one language.
        if n != z:
            item = summaries.setdefault(rel, {"path": rel, "source": "", "findings": []})
            item["findings"].append({"rule": "image-count-diff", "en": n, "zh": z})
    counts = Counter(x["rule"] for data in summaries.values() for x in data["findings"])
    return {"files_scanned": checked, "nonempty_pairs": pairs, "rule_counts": dict(counts),
            "hard": hard, "articles": sorted(summaries.values(), key=lambda row: row["path"])}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", help="check only changed paths; fail on new structural breakage")
    ap.add_argument("--json", action="store_true", help="include article paths and exact line numbers")
    args = ap.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    paths = sorted(root / p for p in _changes(root, args.base)) if args.base else sorted((root / CORPUS).glob("*/*.md"))
    report = corpus_report(root, paths, base=args.base or "")
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{report['files_scanned']} files, {report['nonempty_pairs']} nonempty pairs")
        for rule, n in sorted(report["rule_counts"].items()):
            print(f"{rule}: {n}")
        for h in report["hard"]:
            print(f"HARD {h['path']}: {h['rule']} (+{h['new']})")
    return int(bool(report["hard"]))


if __name__ == "__main__":
    raise SystemExit(main())
