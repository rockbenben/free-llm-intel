"""维护入口中的本地链接、章节和爬虫命令应能直接使用。"""

import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

import crawler_llm_intel


ROOT = Path(__file__).resolve().parents[1]
DOCS = ("AGENTS.md", "CONTRIBUTING.md", "DESIGN.md", "vendor_watchlist.md",
        "ops/dispatch-worker/README.md")


def doc_errors(path, text, options):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for link in re.findall(r"\]\(([^)\s]+)\)", text):
        url = urlsplit(link)
        if url.scheme or url.netloc:
            continue
        target = path.parent / unquote(url.path) if url.path else path
        if not target.exists():
            yield link
        elif url.fragment and target.suffix == ".md":
            headings = re.findall(r"^#{1,6}\s+(.+)$", target.read_text(encoding="utf-8"), re.M)
            anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
            if unquote(url.fragment) not in anchors:
                yield link
    for ref in re.findall(r"`(docs/superpowers/[^\s`]+\.md)`", text):
        if not (ROOT / ref).is_file():
            yield ref
    if path.name in ("AGENTS.md", "CONTRIBUTING.md"):
        for code in re.findall(r"`([^`]+)`", text):
            if not code.startswith("git "):
                yield from sorted(set(re.findall(r"(?<!\S)--[a-z][\w-]*", code)) - options)


class TestMaintenanceDocs(unittest.TestCase):
    def test_links_and_options(self):
        options = set(crawler_llm_intel.build_arg_parser()._option_string_actions)
        for name in DOCS:
            with self.subTest(name=name):
                path = ROOT / name
                self.assertEqual(list(doc_errors(path, path.read_text(encoding="utf-8"), options)), [])

    def test_broken_targets_and_unknown_option(self):
        text = ("[x](missing.md) [y](DESIGN.md#missing-heading) `--bad-flag` "
                "`docs/superpowers/specs/missing.md` `git status --short` <!-- --ignore -->")
        self.assertCountEqual(doc_errors(ROOT / "AGENTS.md", text, set()),
                              ["missing.md", "DESIGN.md#missing-heading", "--bad-flag",
                               "docs/superpowers/specs/missing.md"])
