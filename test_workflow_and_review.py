# -*- coding: utf-8 -*-
"""
test_workflow_and_review.py —— 自动化工作流与核心模块单测
"""

import ast
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import types
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import requests
import yaml

import ai_review
import crawler_llm_intel
import provider_profiles
import fulltext as ft


def build_records():
    """按 README 展示顺序构造 (序号, VendorIntel, profile) 三元组（无真实抓取）。"""
    root = Path(__file__).resolve().parent
    vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
    records = []
    for i, v in enumerate(vendors, 1):
        # yaml 厂商键是 brand（曾误用 name → 全部空品牌，品牌回退路径从未被测到）
        prof = provider_profiles.get_provider_profile(
            v["id"], v.get("brand", ""), v.get("homepage", ""))
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=v["id"], brand=v.get("brand", ""),
            homepage=v.get("homepage", ""), products=[])
        records.append((i, intel, prof))
    return records


class TestWorkflowYaml(unittest.TestCase):
    """测试 GitHub Actions 工作流配置文件 refresh-intel.yml"""

    def setUp(self):
        self.root = Path(__file__).resolve().parent
        self.workflow_path = self.root / ".github" / "workflows" / "refresh-intel.yml"

    def test_workflow_exists_and_valid_yaml(self):
        self.assertTrue(self.workflow_path.exists(), "refresh-intel.yml 必须存在")
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get("name"), "refresh-intel")
        on_trigger = data.get("on") or data.get(True, {})
        self.assertIn("schedule", on_trigger)
        self.assertIn("workflow_dispatch", on_trigger)

    def test_workflow_permissions_and_concurrency(self):
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        perms = data.get("permissions", {})
        self.assertEqual(perms.get("contents"), "write")
        # 2026-09-22 起巡检不再开 PR（档案更新改为与快照/新闻一起直接提交），
        # 所以不再需要 pull-requests 写权限 —— 最小权限原则。
        self.assertNotIn("pull-requests", perms,
                         "不再开 PR 就不该申请 pull-requests 写权限")

        concurrency = data.get("concurrency", {})
        self.assertEqual(concurrency.get("group"), "refresh-intel-${{ github.ref }}")
        self.assertFalse(concurrency.get("cancel-in-progress", True))
        self.assertEqual(data["jobs"]["crawl"]["if"], "github.ref == 'refs/heads/main'")

    def test_beijing_tz_anchor_and_morning_slot(self):
        """爬取必须跑在「北京今天」的时钟上，槽位定为北京 06:19（2026-10-17 定）。

        `_rss_articles` 拿 `a.date > today` **无容差**剔除晚于「今天」的文章：job 没设
        TZ 而调度落在北京 00:00–08:00（= UTC 前一天 16:00–24:00）时，runner 的 UTC 日期
        比北京早一天，当天国内厂商的文章会从 RSS / 合并流 / articles.json 里整条消失。
        G3（`TestIndexCoverageIndependent`）确实会在产物层拦住那种提交，但报错要等爬完
        十几分钟才浮出来 —— 时区是配置项，就在配置项上钉住，别靠下游闸兜。
        旧注释把这条约束记在 `_drop_future_date()` 名下（它有 +1 天容差，实际拦不住），
        本闸连同文件头一起把出处改对。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        crawl = data["jobs"]["crawl"]
        self.assertEqual((crawl.get("env") or {}).get("TZ"), "Asia/Shanghai",
                         "job 级 TZ 缺了就会让「今天」退回 UTC 日期，见文件头第 1 条；"
                         "必须是 job 级——只设某个 step 会跟 Verify 的「今天」差一天")
        on_trigger = data.get("on") or data.get(True, {})
        crons = [s.get("cron") for s in on_trigger.get("schedule", [])]
        self.assertEqual(crons, ["19 22 * * *"],
                         "槽位 = 北京 06:19；动它要把文件头的海外滞后取舍一起改掉")

    def test_render_step_sits_after_bodies_and_before_verify(self):
        """正文步骤之后必须再渲染一次产出层，否则新译文的 content:encoded 又要等一天。

        实测过的滞后：RSS 由 crawler 生成，而 `.md` 正文在它之后两步才落盘，
        所以当天的合并流条目只有标题没有全文（Higgsfield 那条 456 字节）。
        这一步刻意**不加 continue-on-error**：render 挂了当天就不提交，
        与 INTEL_FAIL_ABORT_RATIO「宁可不提交，也不提交不一致的产物」同一取向；
        而它前面的 fetch-bodies / mt-bodies 是 continue-on-error（增强层挂了
        不该挡掉当天巡检），两者角色不同，别照抄。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        steps = data["jobs"]["crawl"]["steps"]
        names = [s.get("name", "") for s in steps]
        need = ("Run intel crawler", "Fetch article bodies (incremental)",
                "Translate new bodies (machine)", "Render outputs",
                "Verify generated artifacts and invariants")
        for n in need:
            self.assertIn(n, names, f"缺步骤 {n}")
        self.assertLess(names.index("Translate new bodies (machine)"),
                        names.index("Render outputs"),
                        "render 必须排在正文步骤之后，否则读不到当天新落的 .md")
        self.assertLess(names.index("Render outputs"),
                        names.index("Verify generated artifacts and invariants"),
                        "render 必须排在 Verify 之前，否则守卫校验的是旧产物")
        step = steps[names.index("Render outputs")]
        self.assertNotIn("continue-on-error", step,
                         "render 失败要能挡住当天提交，不许 continue-on-error")
        self.assertIn("--render-only", step["run"])
        self.assertIn("FEEDS_BASE", step.get("env", {}),
                      "render 必须用与 crawler 同一个订阅前缀，否则 rel=self 会退回推导值")

    def test_score_articles_step_sits_before_curate_and_render(self):
        with self.workflow_path.open(encoding="utf-8") as file:
            steps = yaml.safe_load(file)["jobs"]["crawl"]["steps"]
        names = [s.get("name", "") for s in steps]
        score_name = "Score new articles (Gemini Decision)"
        self.assertIn(score_name, names)
        idx = names.index(score_name)
        self.assertLess(names.index("Check changed translations"), idx)
        self.assertLess(idx, names.index("Curate closed digests (AI)"))
        self.assertLess(idx, names.index("Render outputs"))
        self.assertTrue(steps[idx].get("continue-on-error"))
        self.assertIn("--score-articles", steps[idx]["run"])

    def test_translation_qc_runs_on_daily_and_committed_changes(self):
        with self.workflow_path.open(encoding="utf-8") as file:
            daily = yaml.safe_load(file)["jobs"]["crawl"]["steps"]
        names = [step.get("name") for step in daily]
        qc = names.index("Check changed translations")
        self.assertLess(names.index("Translate new bodies (machine)"), qc)
        self.assertLess(qc, names.index("Render outputs"))
        self.assertIn("--qc-links-advisory", daily[qc]["run"])
        self.assertNotIn("continue-on-error", daily[qc])

        with self.workflow_path.with_name("ci.yml").open(encoding="utf-8") as file:
            ci = yaml.safe_load(file)["jobs"]["verify"]["steps"]
        step = next(step for step in ci if step.get("name") == "Check changed translations")
        self.assertIn("github.event.pull_request.base.sha", step["env"]["QC_BASE"])
        self.assertIn("github.event.before", step["env"]["QC_BASE"])
        self.assertIn('--qc-base "$QC_BASE"', step["run"])

    def test_workflow_does_not_claim_next_day_body_lag_anymore(self):
        """注释不许替已经不存在的实现说话：改了时序就要同批改掉「次日才带上全文」那句。"""
        text = self.workflow_path.read_text(encoding="utf-8")
        self.assertNotIn("次日**那次巡检重排 feed 时才带上全文", text,
                         "render 步骤已消除这个滞后，注释还留着就是假账")

    def test_workflow_steps_structure(self):
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        jobs = data.get("jobs", {})
        crawl_job = jobs.get("crawl", {})
        steps = crawl_job.get("steps", [])

        step_names = [s.get("name", "") for s in steps]
        # 验证核心步骤必须存在
        self.assertIn("Checkout", step_names)
        self.assertIn("Setup Python", step_names)
        self.assertIn("Install dependencies", step_names)
        self.assertIn("Cache Playwright browsers", step_names)
        self.assertIn("Install Playwright Chromium", step_names,
                      "CI must install Chromium: without it ~1/3 of pages were JS "
                      "shells at the time we measured, and the README live-evidence "
                      "rows lose quality (snapshot hashes are requests-stage-only by design)")
        self.assertNotIn("Sync existing AI PR overrides", step_names,
                         "旧 PR 流程的遗留分支同步步骤已退役：新流程不再产生 ai/intel-update 分支，"
                         "留着它反而会把过期补丁灌回 main（2026-09-26 手动清理遗留分支后移除）")
        self.assertIn("Restore translate cache", step_names)
        self.assertIn("Run intel crawler", step_names)
        # 2026-09-22：不再开 PR 等人工审核 —— 档案更新与快照 / 新闻走同一条提交路径
        self.assertIn("Commit all updates", step_names)
        self.assertNotIn("Open PR for AI-reviewed profile updates", step_names,
                         "档案更新已改为自动采纳，不应再有开 PR 的步骤")

        crawl_step = next(s for s in steps if s.get("name") == "Run intel crawler")
        self.assertNotIn("--no-browser", crawl_step.get("run", ""),
                         "CI crawler run must keep the browser fallback enabled")
        self.assertIn("--ai-review", crawl_step.get("run", ""))
        self.assertIn("--ai-titles", crawl_step.get("run", ""),
                      "新增标题的 AI 润色必须随巡检开启，否则机翻味标题要等人工发起")

    def test_body_translation_steps_pass_the_same_budget_setting(self):
        crawl = yaml.safe_load(self.workflow_path.read_text(encoding="utf-8"))["jobs"]["crawl"]
        variable = "AI_BODIES_BUDGET_SECONDS"
        self.assertEqual(crawl["env"][variable], "${{ vars.AI_BODIES_BUDGET_SECONDS || '900' }}")
        steps = {step.get("name"): step for step in crawl["steps"]}
        for name in ("Translate new bodies (Go)", "Translate new bodies (machine)"):
            with self.subTest(step=name):
                self.assertNotIn(variable, steps[name].get("env", {}))
                self.assertIn("refresh_budget.py translate", steps[name]["run"])

    def test_workflow_backfills_originals_before_crawling(self):
        """英文原文回填是 AI 重译标题的前提，必须接进入口，且排在爬虫之前。

        爬虫把归档当合并基底读：注释在这一轮写进去，当天的 RSS / articles.json
        才带得上 original_title；排在爬虫之后产物要晚一天。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        names = [s.get("name", "") for s in data["jobs"]["crawl"]["steps"]]
        self.assertIn("Backfill article originals", names)
        self.assertIn("Restore backfill ledger", names,
                      "台账必须被缓存，否则每天重打同一批取不到原文的 URL")
        self.assertLess(names.index("Backfill article originals"),
                        names.index("Run intel crawler"),
                        "回填要排在爬虫之前，当天产物才能带上原文")
        step = next(s for s in data["jobs"]["crawl"]["steps"]
                    if s.get("name") == "Backfill article originals")
        self.assertIn("--backfill-orig", step.get("run", ""))
        self.assertTrue(step.get("continue-on-error"),
                        "回填是增强项：失败不该挡掉当天的巡检产物提交")
        # 台账与翻译缓存同类：不进 git，靠 Actions cache 续命
        self.assertIn("backfill-ledger-",
                      next(s for s in data["jobs"]["crawl"]["steps"]
                           if s.get("name") == "Restore backfill ledger")["with"]["restore-keys"])
        gitignore = (self.root / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(crawler_llm_intel.BACKFILL_LEDGER_NAME, gitignore,
                      "台账文件必须被忽略，否则每天产生一份 churn 提交")

        # 2026-09-22：不再有 create-pull-request 步骤（档案更新改为与快照/新闻一起直提），
        # 原「Open PR 必须早于 Commit snapshots」的顺序约束随之取消。
        self.assertNotIn("peter-evans/create-pull-request", yaml.dump(data),
                         "不再开 PR 就不该再引用 create-pull-request action")


    def test_crawler_step_passes_feeds_base_from_repo_variable(self):
        """订阅源前缀必须能通过 repository variable 覆盖（配了自定义域名的仓库需要）。

        Regression: 前缀只按 `GITHUB_REPOSITORY` 推导时，配了自定义域名的仓库里 feed 自己
        声明的 `rel=self` / `<source url>` 会指向 github.io，而浏览页顶部显示的是自定义域名
        —— 两者不一致，且每个订阅多一跳 301。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        by_name = {s.get("name", ""): s for s in data["jobs"]["crawl"]["steps"]}
        step = by_name["Run intel crawler"]
        self.assertIn("--feeds-base", step.get("run", ""),
                      "爬虫步骤必须传 --feeds-base，否则自定义域名不生效")
        self.assertIn("vars.FEEDS_BASE", step.get("env", {}).get("FEEDS_BASE", ""),
                      "FEEDS_BASE 必须取自 repository variable —— 留空即退回自动推导，"
                      "fork 后无需配置")

    def test_ai_profile_updates_commit_directly(self):
        """AI 采纳的档案更新走直提：提交清单必须带上 overrides 与 README。

        2026-09-22 起不再有「待审 PR」；2026-09-26 起连遗留分支同步步骤也退役
        （见 test 里对它的 NotIn 守卫），事实字段的唯一入库路径就是证据闸门 + 直提。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        by_name = {s.get("name", ""): s for s in data["jobs"]["crawl"]["steps"]}

        commit = by_name["Commit all updates"]["run"]
        self.assertIn("if [ -f .ai-changed ]", commit)
        self.assertIn("git push origin HEAD:main", commit)
        self.assertNotRegex(commit, r"git (?:pull|rebase|merge)\b|git push .*--force",
                            "只推本轮校验过的提交；main 前进后须重新生成产物")
        self.assertIn("profile_overrides.json", commit,
                      "AI 采纳的档案补丁必须随巡检提交进 main")
        self.assertIn("README.md", commit, "README 按新档案重渲染，也要一起提交")
        self.assertNotIn("git checkout HEAD --", commit,
                         "不应再有把档案补丁还原回 main 的旧流程残留")
        self.assertNotIn("ai/intel-update", commit,
                         "提交流程不应再引用旧 PR 分支")

    def test_workflow_commits_self_hosted_feeds(self):
        """docs/feeds 是 GitHub Pages 的发布目录：提交路径必须带上它。

        Regression: 只改脚本不改 git add，Pages 上的订阅源就永远是初始那一版，
        而本地产物看起来完全正常（新增文章全在仓库里，只是没人订阅得到）。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        by_name = {s.get("name", ""): s for s in data["jobs"]["crawl"]["steps"]}
        # 2026-09-22 起只有一条提交路径（档案更新与快照 / 新闻一起原子提交）
        self.assertIn("docs/feeds", by_name["Commit all updates"]["run"],
                      "Commit all updates 必须提交自建 RSS 产物，否则 Pages 上的订阅源不会更新")

    def test_workflow_commits_generated_picks_svg(self):
        """「懒人首选速览」是巡检产物（docs/images/top-picks.svg），提交清单必须带上。

        Regression: 漏掉它时 README 正文按新名单渲染、图却停在上一版；而且工作区每次巡检
        都会重新生成同一个文件，本地 `git status` 看不出「提交漏了哪一项」，漂移不会自曝
        （2026-11-04 修）。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        by_name = {s.get("name", ""): s for s in data["jobs"]["crawl"]["steps"]}
        commit = by_name["Commit all updates"]["run"]
        self.assertIn("docs/images", commit,
                      "提交清单必须包含 docs/images（GUIDE_META 生成的 top-picks.svg）")
        self.assertIn("README.md", commit)

    def test_workflow_changelog_add_is_conditional(self):
        """llm-intel-changelog.md 要等第一次 AI 采纳档案更新才落盘，git add 必须判存在。

        Regression: 2026-09-25 巡检把尚不存在的它写进无条件 add 清单，
        `fatal: pathspec ... did not match any files` 直接 exit 128，整次巡检产物没推上去。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        by_name = {s.get("name", ""): s for s in data["jobs"]["crawl"]["steps"]}
        commit = by_name["Commit all updates"]["run"]
        add_lines = [line.strip() for line in commit.splitlines()
                     if "git add" in line and "llm-intel-changelog.md" in line]
        self.assertEqual(len(add_lines), 1,
                         "变更日志应恰好被 add 一次")
        self.assertRegex(add_lines[0], r"^if \[ -f ",
                         "变更日志的 git add 必须是 `[ -f ... ]` 条件式，"
                         "仓库初始化（首次 AI 档案更新前）时该文件不存在")

    def test_workflow_commits_static_seo_and_geo_outputs(self):
        """Commit all updates 必须包含静态 SEO/GEO 产物与更新后的 docs/index.html。"""
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        by_name = {s.get("name", ""): s for s in data["jobs"]["crawl"]["steps"]}
        commit = by_name["Commit all updates"]["run"]
        for needle in (
            "docs/index.html",
            "docs/releases",
            "docs/changes",
            "docs/vendors",
            "docs/rss",
            "docs/llms.txt",
            "docs/sitemap.xml",
            "docs/robots.txt",
        ):
            self.assertIn(needle, commit, f"Commit all updates 缺少 {needle}")

    def test_ci_verifies_with_ci_safe_suite(self):
        """PR 和 main 推送检查已提交的产物；巡检在提交前用同一套守卫检查新产物。"""
        ci = yaml.safe_load((self.workflow_path.parent / "ci.yml").read_text(encoding="utf-8"))
        self.assertEqual(ci["on"], {"pull_request": {"branches": ["main"]},
                                    "push": {"branches": ["main"]}})
        self.assertEqual(ci["permissions"], {"contents": "read"})
        verify = ci["jobs"]["verify"]
        self.assertEqual(verify["env"]["TZ"], "Asia/Shanghai")
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        steps = data["jobs"]["crawl"]["steps"]
        step = next((s for s in steps
                     if str(s.get("name", "")).startswith("Verify generated artifacts")), None)
        self.assertIsNotNone(step, "必须保留产物校验步骤")
        command = "python -m unittest -v test_workflow_and_review.ci_suite"
        self.assertEqual(step["run"], command)
        self.assertIn(command, [s.get("run") for s in verify["steps"]])


class TestAiReviewApplyPatches(unittest.TestCase):
    """测试 ai_review.apply_patches 补丁叠加与证据保留"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.overlay_path = Path(self.temp_dir.name) / "profile_overrides.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_apply_patches_accumulates_vendors(self):
        # 第一次给 vendor_a 打补丁
        patch_a = {
            "changed": True,
            "summary": "更新 vendor_a 免费额度",
            "fields": {"free_quota": "每月 100 万 tokens"},
            "evidence": ["每月 100 万 tokens 免费"],
        }
        ai_review.apply_patches(self.overlay_path, {"vendor_a": patch_a})

        saved_1 = json.loads(self.overlay_path.read_text(encoding="utf-8"))
        self.assertIn("vendor_a", saved_1)
        self.assertEqual(saved_1["vendor_a"]["free_quota"], "每月 100 万 tokens")
        self.assertEqual(saved_1["vendor_a"]["_evidence"], ["每月 100 万 tokens 免费"])

        # 第二次给 vendor_b 打补丁，不能覆盖掉 vendor_a
        patch_b = {
            "changed": True,
            "summary": "更新 vendor_b 免费额度",
            "fields": {"free_quota": "注册赠送 $5"},
            "evidence": ["注册赠送 $5 代金券"],
        }
        ai_review.apply_patches(self.overlay_path, {"vendor_b": patch_b})

        saved_2 = json.loads(self.overlay_path.read_text(encoding="utf-8"))
        self.assertIn("vendor_a", saved_2, "vendor_a 必须被保留，不能丢失")
        self.assertIn("vendor_b", saved_2, "vendor_b 必须被追加")
        self.assertEqual(saved_2["vendor_a"]["free_quota"], "每月 100 万 tokens")
        self.assertEqual(saved_2["vendor_b"]["free_quota"], "注册赠送 $5")

    def test_apply_patches_evidence_cap(self):
        evidences = [f"证据第 {i} 条" for i in range(25)]
        patch = {
            "changed": True,
            "summary": "批量证据",
            "fields": {"free_quota": "test"},
            "evidence": evidences,
        }
        ai_review.apply_patches(self.overlay_path, {"vendor_c": patch})
        saved = json.loads(self.overlay_path.read_text(encoding="utf-8"))
        stored_ev = saved["vendor_c"]["_evidence"]
        self.assertEqual(len(stored_ev), 20)
        self.assertEqual(stored_ev[-1], "证据第 24 条")


class TestAiReviewValidatePatch(unittest.TestCase):
    """测试 ai_review.validate_patch 的防幻觉逐字证据闸门与字段校验"""

    def setUp(self):
        self.corpus = {"https://bigmodel.cn": ["智谱 AI 开放平台面向新用户赠送 2000 万 tokens 资源包，Flash 全家桶永久 0 元免费。"]}

    def test_valid_patch_passes(self):
        patch = {
            "changed": True,
            "summary": "更新智谱额度",
            "fields": {"free_quota": "2000 万 tokens 资源包"},
            "evidence": [{"quote": "新用户赠送 2000 万 tokens 资源包", "url": "https://bigmodel.cn"}],
            "guide_meta": {"tiers": ["permanent"], "signup": "email", "scenarios": ["code"]},
        }
        res = ai_review.validate_patch(patch, self.corpus)
        self.assertTrue(res["changed"])
        self.assertEqual(res["summary"], "更新智谱额度")
        self.assertEqual(res["fields"]["free_quota"], "2000 万 tokens 资源包")

    def test_unchanged_patch_returns_unchanged(self):
        res = ai_review.validate_patch({"changed": False}, self.corpus)
        self.assertFalse(res["changed"])

    def test_hallucinated_evidence_rejected(self):
        fake_patch = {
            "changed": True,
            "summary": "虚假免费",
            "fields": {"free_quota": "1 亿 tokens"},
            "evidence": [{"quote": "完全由 AI 捏造不存在于页面的证据句子", "url": "https://fake.com"}],
        }
        with self.assertRaises(ai_review.AiReviewError) as ctx:
            ai_review.validate_patch(fake_patch, self.corpus)
        self.assertIn("逐字定位", str(ctx.exception))

    def test_invalid_field_name_rejected(self):
        invalid_field_patch = {
            "changed": True,
            "summary": "非法字段",
            "fields": {"invalid_random_field": "test"},
            "evidence": [{"quote": "Flash 全家桶永久 0 元免费", "url": "https://bigmodel.cn"}],
        }
        with self.assertRaises(ai_review.AiReviewError) as ctx:
            ai_review.validate_patch(invalid_field_patch, self.corpus)
        self.assertIn("非法字段", str(ctx.exception))


class TestTimestampMasking(unittest.TestCase):
    """测试 _mask_ts 时间戳防抖逻辑"""

    def test_mask_ts_masks_datetime(self):
        text = "> 最近一次巡检：**2026-09-10 13:08:16**；本地手动运行..."
        masked = crawler_llm_intel._mask_ts(text)
        self.assertIn("__TS__", masked)
        self.assertNotIn("2026-09-10 13:08:16", masked)

    def test_mask_ts_equality_when_only_time_differs(self):
        text1 = "> 最近一次巡检：**2026-09-10 10:00:00**；正文相同"
        text2 = "> 最近一次巡检：**2026-09-10 18:30:45**；正文相同"
        self.assertEqual(
            crawler_llm_intel._mask_ts(text1),
            crawler_llm_intel._mask_ts(text2),
            "仅时间戳不同时，屏蔽后应判定为完全一致"
        )


class TestSnapshotState(unittest.TestCase):
    """测试快照状态管理与 AI 失败指数退避"""

    def test_snapshot_tracks_model_availability_and_credit_terms(self):
        from crawler_llm_intel import _snapshot_hash

        changes = [
            ("| Kimi K3 | 1M | 2.4x | US | | ✓ | ✓ | ✓ | ✓ |",
             "| Kimi K3 | 1M | 2.4x | US | ✓ | ✓ | ✓ | ✓ | ✓ |"),
            ("Any unused balance expires at the end of the month.",
             "Any unused balance carries over to the next month."),
            ("Additional usage is billed to your card at standard rates.",
             "Additional usage is blocked."),
            ("- 5,000 Search API requests", "- 2,500 Search API requests"),
        ]
        for old, new in changes:
            with self.subTest(old=old):
                self.assertNotEqual(_snapshot_hash(old), _snapshot_hash(new))

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_news_pages_merge_partial_round_and_replace_full_round(self):
        crawler = crawler_llm_intel
        state = crawler.SnapshotState(self.root)
        self.assertIsNone(state.news_pages)

        def vendor(vid, url):
            return crawler.VendorIntel(vid, vid, "", [], news_pages=[
                crawler.PageResult(url, "blog", ok=True)
            ])

        a = vendor("a", "https://a.example/blog")
        b = vendor("b", "https://b.example/blog")
        state.update_news_pages([a, b], full_run=True)
        updated_a = vendor("a", "https://a.example/news")
        state.update_news_pages([updated_a], full_run=False)
        state.save({"a"}, full_run=False)

        state = crawler.SnapshotState(self.root)
        self.assertEqual([p["url"] for p in (state.news_pages or {})["a"]],
                         ["https://a.example/news"])
        self.assertIn("b", state.news_pages or {})
        state.update_news_pages([updated_a], full_run=True)
        self.assertEqual(set(state.news_pages or {}), {"a"})

    def test_baseline_and_commit(self):
        state = crawler_llm_intel.SnapshotState(self.root)
        self.assertTrue(state.baseline)

        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="v1", brand="Brand1", homepage="https://example.com", products=[]
        )
        page = crawler_llm_intel.PageResult(
            url="https://example.com/pricing",
            stype="pricing",
            ok=True,
            snapshot_ok=True,
            snapshot_text="Free tier 100k tokens",
        )
        vendor.intel_pages.append(page)

        # baseline 运行时 stage_vendor 不产生 changed
        changed = state.stage_vendor("v1", vendor, ai_enabled=True)
        self.assertEqual(changed, [])

        state.commit_vendor("v1")
        state.save({"v1"}, full_run=True)

        # 第二次载入（非 baseline）
        state2 = crawler_llm_intel.SnapshotState(self.root)
        self.assertFalse(state2.baseline)

        # 文本未变时
        changed2 = state2.stage_vendor("v1", vendor, ai_enabled=True)
        self.assertEqual(changed2, [])

        # 文本变化时
        page_modified = crawler_llm_intel.PageResult(
            url="https://example.com/pricing",
            stype="pricing",
            ok=True,
            snapshot_ok=True,
            snapshot_text="Free tier 500k tokens (updated)",
        )
        vendor.intel_pages = [page_modified]
        changed3 = state2.stage_vendor("v1", vendor, ai_enabled=True)
        self.assertEqual(len(changed3), 1)

    def test_new_source_seeds_without_ai_review(self):
        """新加的源首次出现只落基线快照，不触发核查。

        反向：把 `old is None` 也算成变化 → AI 一失败（免费层限流 / 厂商整体跳过）
        就把该厂商的暂存全部回滚，新源永远进不了 entries，等于加了源也没开变化检测
        （实测 LongCat 文档源首次上线时就是这样没能落盘）。
        """
        def vendor_with(*texts):
            v = crawler_llm_intel.VendorIntel(
                vendor_id="v_new", brand="B", homepage="https://example.com", products=[])
            for i, t in enumerate(texts):
                v.intel_pages.append(crawler_llm_intel.PageResult(
                    url=f"https://example.com/p{i}", stype="pricing", ok=True,
                    snapshot_ok=True, snapshot_text=t))
            return v

        s1 = crawler_llm_intel.SnapshotState(self.root)
        s1.stage_vendor("v_new", vendor_with("Free tier 100k"))
        s1.commit_vendor("v_new")
        s1.save({"v_new"}, full_run=True)

        s2 = crawler_llm_intel.SnapshotState(self.root)
        # 加第二条源：首次见到 → 不算变化，但快照必须落进 entries
        changed = s2.stage_vendor("v_new",
                                  vendor_with("Free tier 100k", "Price $5 / 1M tokens"))
        self.assertEqual(changed, [], "新源首次出现不该被当成变化去核")
        s2.commit_vendor("v_new")
        self.assertEqual(len([k for k in s2.entries if k.startswith("v_new|")]), 2,
                         "新源首次也能落盘")

        # 落盘之后再变化 → 照常算变化
        s2.save({"v_new"}, full_run=True)
        s3 = crawler_llm_intel.SnapshotState(self.root)
        changed2 = s3.stage_vendor("v_new",
                                   vendor_with("Free tier 100k", "Price $9 / 1M tokens"))
        self.assertEqual(len(changed2), 1, "已有基线的源变化时仍要报变化")

    def test_rollback_vendor_exponential_backoff(self):
        state = crawler_llm_intel.SnapshotState(self.root)
        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="v_err", brand="BrandErr", homepage="https://example.com", products=[]
        )
        page = crawler_llm_intel.PageResult(
            url="https://example.com/pricing",
            stype="pricing",
            ok=True,
            snapshot_ok=True,
            snapshot_text="免费额度 100 万 tokens 每月",
        )
        vendor.intel_pages = [page]
        state.stage_vendor("v_err", vendor)
        state.commit_vendor("v_err")
        state.save({"v_err"}, full_run=True)

        # 文本改变（包含事实关键词）
        state2 = crawler_llm_intel.SnapshotState(self.root)
        page_mod = crawler_llm_intel.PageResult(
            url="https://example.com/pricing",
            stype="pricing",
            ok=True,
            snapshot_ok=True,
            snapshot_text="免费额度 500 万 tokens 每月",
        )
        vendor.intel_pages = [page_mod]
        changed = state2.stage_vendor("v_err", vendor, ai_enabled=True)
        self.assertEqual(len(changed), 1)

        # 模拟 AI 失败，触发 rollback_vendor(bump=True)
        state2.rollback_vendor("v_err", bump=True, error="API timeout")
        state2.save({"v_err"}, full_run=True)

        # 检查持久化数据中的 ai_retry_after 和 ai_attempts
        state_file = self.root / crawler_llm_intel.SNAPSHOT_STATE
        data = json.loads(state_file.read_text(encoding="utf-8"))
        key = crawler_llm_intel._snapshot_key("v_err", page)
        entry = data["sources"][key]
        self.assertEqual(entry.get("ai_attempts"), 1)
        self.assertIn("ai_retry_after", entry)
        expected_retry = (date.today() + timedelta(days=1)).isoformat()
        self.assertEqual(entry["ai_retry_after"], expected_retry)

        # 下次巡检在冷却期内应被跳过
        state3 = crawler_llm_intel.SnapshotState(self.root)
        changed_cooldown = state3.stage_vendor("v_err", vendor, ai_enabled=True)
        self.assertEqual(changed_cooldown, [], "处于冷却期内的变化不应触发 AI")
        self.assertIn("v_err", state3.cooldown)


class TestDiffFocusedReviewAndSourceCooldown(unittest.TestCase):
    """diff 导向核查（快照存事实行 + prompt 聚焦变化行）与连续失败源冷却。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _page(self, text):
        return crawler_llm_intel.PageResult(
            url="https://example.com/pricing", stype="pricing",
            ok=True, snapshot_ok=True, snapshot_text=text,
            title="", text=text)

    def _vendor(self, page):
        v = crawler_llm_intel.VendorIntel(
            vendor_id="fv1", brand="FocusV", homepage="https://example.com",
            products=[])
        v.intel_pages = [page]
        return v

    def test_stage_records_fact_and_focus_diff(self):
        s1 = crawler_llm_intel.SnapshotState(self.root)
        s1.stage_vendor("fv1", self._vendor(self._page(
            "每月 100 万 tokens\n长期有效\n旧限速说明")))
        s1.commit_vendor("fv1")
        s1.save({"fv1"}, full_run=True)

        s2 = crawler_llm_intel.SnapshotState(self.root)
        key = crawler_llm_intel._snapshot_key("fv1", self._page(""))
        self.assertIn("每月 100 万 tokens",
                      s2.entries[key]["fact"], "条目应携带事实文本")

        changed = s2.stage_vendor("fv1", self._vendor(
            self._page("每月 100 万 tokens\n长期有效\n新限速说明")))
        self.assertEqual(len(changed), 1)
        focus = s2.focus.get("fv1")
        self.assertTrue(focus)
        self.assertEqual(focus[0]["removed"], ["旧限速说明"])
        self.assertEqual(focus[0]["added"], ["新限速说明"])

    def test_focus_prompt_section_and_halved_budget(self):
        page = self._page("Free tier: 100k tokens monthly. " * 4000)
        it = self._vendor(page)
        focus = [{"url": page.url, "stype": "pricing",
                  "removed": ["old rate 10 RPM"], "added": ["new rate 30 RPM"]}]
        p_focus = crawler_llm_intel.build_review_prompt(it, focus)
        p_plain = crawler_llm_intel.build_review_prompt(it)
        self.assertIn("【本次页面变化行】", p_focus)
        self.assertIn("- old rate 10 RPM", p_focus)
        self.assertIn("+ new rate 30 RPM", p_focus)
        self.assertNotIn("【本次页面变化行】", p_plain)
        self.assertLess(len(p_focus), len(p_plain),
                        "focus 时整页预算应减半（证据引文仍在原文区内即不伤闸门）")
        self.assertIn("Free tier: 100k tokens monthly.", p_focus,
                      "变化行证据必须仍能在语料中逐字定位")

    def test_source_failure_cooldown_persist_and_reopen(self):
        today = date.today()
        key = "fv1|pricing|https://example.com/pricing"
        s = crawler_llm_intel.SnapshotState(self.root)
        for _ in range(crawler_llm_intel.SOURCE_SKIP_FAILS - 1):
            s.record_failure(key, today.isoformat())
        self.assertFalse(s.should_skip_source(key, today.isoformat()),
                         "未达阈值不跳过")
        s.record_failure(key, today.isoformat())
        self.assertTrue(s.should_skip_source(key, today.isoformat()))
        s.save({"fv1"}, full_run=True)

        s2 = crawler_llm_intel.SnapshotState(self.root)
        self.assertTrue(s2.should_skip_source(key, today.isoformat()),
                        "冷却状态应随 llm-intel-state.json 持久化")
        reopen = (today + timedelta(days=crawler_llm_intel.SOURCE_RETRY_DAYS))
        self.assertFalse(s2.should_skip_source(key, reopen.isoformat()),
                         "冷却到期自动放行重试")
        s2.clear_failure(key)
        self.assertFalse(s2.should_skip_source(key, today.isoformat()),
                         "抓取成功清零后不再跳过")


class TestCrawlerCleanup(unittest.TestCase):
    """爬虫启动时清理历史残留的 `.ai-changed` 标记。

    在临时目录里跑。巡检提交步骤要读取真实仓库根的标记来识别 AI 档案更新。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.fake_root = Path(self.temp_dir.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.fake_root

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        self.temp_dir.cleanup()

    @staticmethod
    def _run_main():
        with contextlib.redirect_stderr(io.StringIO()):
            return crawler_llm_intel.main(["--yaml", "non_existent_yaml.yaml"])

    def test_stale_ai_changed_cleaned_up(self):
        stale_marker = self.fake_root / ".ai-changed"
        stale_marker.write_text("stale: update", encoding="utf-8")
        self.assertTrue(stale_marker.exists())

        # 传入不存在的 yaml 触发早期退出，同时验证清理已执行
        self.assertEqual(self._run_main(), 1, "yaml 不存在时应以 1 退出")
        self.assertFalse(stale_marker.exists(), "爬虫启动时必须清理历史残留的 .ai-changed 标记")

    def test_post_crawl_maintenance_preserves_ai_commit_marker(self):
        marker = self.fake_root / ".ai-changed"
        marker.write_text("gemini: updated\n", encoding="utf-8")
        (self.fake_root / "llm-intel.yaml").write_text(
            "vendors: []\nsources: []\n", encoding="utf-8")
        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               side_effect=AssertionError("空语料无需翻译")):
            for mode in ("--fetch-bodies", "--mt-bodies", "--render-only"):
                with self.subTest(mode=mode), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(crawler_llm_intel.main([mode]), 0)
                    self.assertEqual(marker.read_text(encoding="utf-8"), "gemini: updated\n")

    def test_repo_root_is_redirected_to_temp(self):
        """setUp 必须把标记清理限定在临时目录。"""
        resolved = crawler_llm_intel._repo_root()
        self.assertEqual(resolved, self.fake_root,
                         "setUp 必须替换 _repo_root，否则会动到真实仓库根")
        real_root = Path(crawler_llm_intel.__file__).resolve().parent
        self.assertNotEqual(resolved, real_root, "_repo_root 不得指向真实仓库根")


class TestOnlyFlagSafeguard(unittest.TestCase):
    """测试局部运行 --only 时对全局归档文件的保护机制"""

    def setUp(self):
        translate = mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda title: title)
        translate.start()
        self.addCleanup(translate.stop)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        # 预建两个厂商归档
        (self.news_dir / "vendor_a.md").write_text("a", encoding="utf-8")
        (self.news_dir / "vendor_b.md").write_text("b", encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_clean_removed_false_preserves_other_archives(self):
        # 模拟 --only 只巡检 vendor_a
        vendor_a = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com", products=[]
        )
        crawler_llm_intel.write_news_archives(self.news_dir, [vendor_a], clean_removed=False)
        self.assertTrue((self.news_dir / "vendor_b.md").exists(), "clean_removed=False 时不得删除其他厂商归档")

    def test_clean_removed_true_removes_stale_archives(self):
        # 模拟全量巡检时下线了 vendor_b
        vendor_a = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com", products=[]
        )
        vendor_a.all_news_articles = [crawler_llm_intel.Article(title="New A", url="https://a.com/new")]
        crawler_llm_intel.write_news_archives(self.news_dir, [vendor_a], clean_removed=True)
        self.assertFalse((self.news_dir / "vendor_b.md").exists(), "clean_removed=True 时应清理已下线厂商归档")

    def test_archive_incremental_merge_preserves_old_articles(self):
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text("1. [旧文章标题](https://a.com/old)（2025-01-01）\n", encoding="utf-8")
        vendor_a = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com", products=[]
        )
        vendor_a.all_news_articles = [crawler_llm_intel.Article(title="新文章标题", url="https://a.com/new", date="2026-01-01")]
        crawler_llm_intel.write_news_archives(self.news_dir, [vendor_a], clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("https://a.com/old", content, "历史文章 URL 必须保留")
        self.assertIn("https://a.com/new", content, "新抓取文章 URL 必须加入")

    def test_archive_roundtrip_title_with_brackets(self):
        """标题里含方括号的条目必须能读回。

        回归：归档条目正则原本用 `[^\\]]+` 匹配标题，遇到
        "Director of Machine Learning Insights [Part 4]" 会停在第一个 `]` 上导致**整行失配**。
        后果不只是 RSS 少 3 条 —— `write_news_archives` 正是靠这个正则读回旧归档做增量
        合并，读不回来的条目一旦本次没抓到就会从归档里消失，破坏「只增不减」的保证。
        """
        arch_path = self.news_dir / "vendor_a.md"
        line = ("713. [Director of Machine Learning Insights [Part 4]]"
                "(https://a.com/insights-4)（2022-11-23）")
        arch_path.write_text(f"## 全部文章（共 1 篇）\n\n{line}\n", encoding="utf-8")

        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        self.assertEqual(len(arts), 1, "标题含方括号的条目不得被漏掉")
        self.assertEqual(arts[0].title, "Director of Machine Learning Insights [Part 4]")
        self.assertEqual(arts[0].url, "https://a.com/insights-4")
        self.assertEqual(arts[0].date, "2022-11-23")

        vendor_a = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com", products=[])
        vendor_a.all_news_articles = [crawler_llm_intel.Article(
            title="新文章", url="https://a.com/new", date="2026-01-01")]
        crawler_llm_intel.write_news_archives(self.news_dir, [vendor_a], clean_removed=False)
        self.assertIn("https://a.com/insights-4", arch_path.read_text(encoding="utf-8"),
                      "读不回旧归档会让历史文章在本次没抓到时被静默丢弃")


class TestArchiveTitleRetention(unittest.TestCase):
    """重抓回来的英文标题必须沿用归档里已有的中文标题。

    归档合并取的是**本次抓到的** Article（英文原标题），翻译走 translate_to_zh；
    CI 端 .translate_cache.json 不随仓库走，AI 手工重译过的标题第二天就会被
    Google 机翻冲掉（实测：「GPT-6 的提示缓存全面升级」→「更好的 GPT-6 提示缓存」）。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        self.feeds_dir = Path(self.temp_dir.name) / "feeds"

    def tearDown(self):
        self.temp_dir.cleanup()

    def _intel(self, articles):
        return crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=articles)

    def test_kept_english_title_is_not_retranslated(self):
        """`<!--orig:X-->` 与可见标题相同 = 冻结「这条不再送机翻」，必须原样留在归档里。

        机翻失败留下的英文行**不写注释**，所以「相同」是唯一的冻结信号；
        少了这层冻结，产品名标题每轮都会被改写成译名（实测 `Grok Imagine API`
        → 「Grok 想象 API」、`Grok Voice Agent API` → 「Grok 语音代理 API」）。

        ⚠ 冻结 ≠ 有人做过决定。有两批是抽取 artifact 而非人工判断：
        `llm-news/minimax.md` 的 `width` / `fast_pretreatment` / `last_frame_image`
        （单页 changelog 把列表项里的参数名当成了标题，同锚点另有一行带正常中文）
        和 `llm-news/deepseek.md` 的 `deepseek-chat` / `-reasoner` / `-coder`
        （那是它自己 API changelog 给日期段起的名字）。行为照旧冻结是对的——
        放开就会被机翻成「宽度」写回归档 —— 但别把它们当成「有人看过并判定留英文」。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 3 篇）\n\n"
            "1. [Grok Imagine API](https://a.com/keep)（2026-09-22） "
            "<!--orig:Grok Imagine API-->\n"
            "2. [Introducing Grok Voice](https://a.com/todo)（2026-09-21）\n"
            "3. [Grok Bot 现已包含在更多计划中](https://a.com/old)（2026-08-26）\n",
            encoding="utf-8")
        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        keep = next(a for a in arts if a.url.endswith("/keep"))
        todo = next(a for a in arts if a.url.endswith("/todo"))
        self.assertEqual(keep.zh_title, "Grok Imagine API",
                         "与原文同名的可见标题要冻结成 zh_title，否则等于没做过决定")
        self.assertEqual(todo.zh_title, "",
                         "机翻失败留下的英文行必须仍未冻结，下一轮继续试")

        intel = self._intel(list(arts))
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                side_effect=lambda t: ("Grok 想象 API" if "Imagine" in t
                                       else f"中文 · {t}")):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("[Grok Imagine API](https://a.com/keep)", content,
                      "判定保留英文的那条不得被改写成译名")
        self.assertIn("<!--orig:Grok Imagine API-->", content,
                      "注释必须写回归档，丢了它下一轮就退化成「未汉化」")
        self.assertIn("中文 · Introducing Grok Voice", content,
                      "没有标记的英文行照常送去翻译")
        # 老行（无注释、可见标题即中文译文）是第三种情况：既没保留英文，也没判定过原文。
        # 它 title == zh_title == 中文，若emit 条件只看「相同就写注释」，就会被钉上
        # `<!--orig:中文…-->`，产出层的原文列随即掺进译文（实测 xai_grok 26 行中招）。
        self.assertIn("[Grok Bot 现已包含在更多计划中](https://a.com/old)", content,
                      "老中文行的可见标题必须原样保留")
        for payload in re.findall(r"<!--orig:(.*?)-->", content):
            self.assertFalse(crawler_llm_intel._CJK_CHAR_RE.search(payload),
                             f"注释只能装英文原文，不能装中文译文：{payload}")

    def test_html_entities_in_archived_titles_get_decoded(self):
        """归档里的 `&amp;` 必须在读取时解码，否则实体被写进产物。

        实抓路径经 HTMLParser 已解码，`--rebuild-only` 是直接读 .md 的，少这一步
        产出层就会显示「发布 &amp; 全新推出」（实测 longcat 条目在
        model-releases.json / intel-changes.json 里这样回归过一次）。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [LongCat-2.0 发布 &amp; 全新推出计费服务](https://a.com/lc)（2026-06-30）\n"
            "2. [成本与速度对比](https://a.com/cs)（2026-06-20） <!--orig:Cost &amp; speed--> \n",
            encoding="utf-8")
        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        lc = next(a for a in arts if a.url.endswith("/lc"))
        cs = next(a for a in arts if a.url.endswith("/cs"))
        self.assertEqual(lc.title, "LongCat-2.0 发布 & 全新推出计费服务")
        self.assertEqual(lc.zh_title, "LongCat-2.0 发布 & 全新推出计费服务")
        self.assertEqual(cs.title, "Cost & speed",
                         "注释里的原文同样要解码，它是 articles.json 原文列的来源")
        self.assertEqual(cs.zh_title, "成本与速度对比")

        intel = self._intel(list(arts))
        crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                              clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertNotIn("&amp;", content, "写回的归档不该把实体再抬一遍")
        self.assertIn("<!--orig:Cost & speed-->", content)

    def test_refetched_english_title_keeps_archived_chinese(self):
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [GPT-6 的提示缓存全面升级](https://a.com/x)（2026-09-22）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="Better prompt caching for GPT-6",
            url="https://a.com/x", date="2026-09-22")
        intel = self._intel([fresh])
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                side_effect=AssertionError("沿用归档中文标题时不应再发起翻译")):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("GPT-6 的提示缓存全面升级", content,
                      "归档已有的中文标题不得被重抓的英文原标题冲掉")
        # 英文原文现在是**刻意**保留的（冻结进 `<!--orig:…-->` 注释，供 articles.json
        # 原文列），但它只能待在注释里：可见的列表标题必须仍是中文。
        self.assertIn("<!--orig:Better prompt caching for GPT-6-->", content,
                      "英文原文应被冻结进注释，供产出层稳定恢复 original_title")
        self.assertNotIn("[Better prompt caching", content,
                         "英文原文不得成为可见的列表标题")

    def test_orig_comment_recovers_english_original(self):
        """归档行里的 `<!--orig:…-->` 注释要还原成 title=英文 / zh_title=中文这对形态。"""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v.md"
            p.write_text(
                "## 全部文章（共 1 篇）\n\n"
                "1. [中文译文标题](https://a.com/x)（2026-01-01） "
                "<!--orig:English Original Title-->\n", encoding="utf-8")
            arts = crawler_llm_intel.parse_archived_articles(p)
            self.assertEqual(len(arts), 1)
            self.assertEqual(arts[0].title, "English Original Title",
                             "注释里的英文原文要还原为 title，供原文列使用")
            self.assertEqual(arts[0].zh_title, "中文译文标题",
                             "可见中文标题要还原为 zh_title")
            self.assertEqual(crawler_llm_intel.article_title_zh(arts[0]), "中文译文标题",
                             "显示标题仍取冻结的中文，不回退机翻")

    def test_frozen_calque_self_heals_on_carry_over(self):
        """守卫装好前冻结进归档的音译/直译标题，沿用时要借英文原文自愈。

        CI 侧实测：坏译文被 Actions 翻译缓存复活 → 写进归档 → 靠沿用机制永生，
        三道各自正确的机制合谋让产物扫描天天红。沿用点复原是最后一道闸。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [Hugging Face中的贴片时间序列Transformer](https://a.com/patchtst)（2024-02-01）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="Patch Time Series Transformer in Hugging Face",
            url="https://a.com/patchtst", date="2024-02-01")
        intel = self._intel([fresh])
        crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                              clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("Hugging Face中的Patch Time Series Transformer", content,
                      "英文产品名应复原、中文连接词保持原样")
        self.assertNotIn("贴片时间序列", content)

    def test_archive_only_row_is_not_retranslated(self):
        """只在归档里、本次没抓到的条目，同样不许回炉重翻。

        CI 每日红：2024 年的 patchtst 早掉出博客页首屏，合并时按「历史条目只增
        不减」被追加回来，但 parse_archived_articles 把冻结的中文标题放进 title、
        zh_title 留空 → article_title_zh 又把它送回机翻。Google 对已经是中文的串
        再翻一次，就把里面原样保留的英文产品名直译了
        （「Patch Time Series」→「贴片时间序列」），守卫报的正是这条。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [Hugging Face 中的 Patch Time Series Transformer]"
            "(https://a.com/patchtst)（2024-02-01）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="A newer post", url="https://a.com/new", date="2026-09-27")
        intel = self._intel([fresh])

        def mangle(text):
            # 模拟 Google 拿到中文标题时的真实行为：英文词被直译、空格被吃掉
            return ("Hugging Face中的贴片时间序列Transformer"
                    if "Patch" in text else text)

        with mock.patch.object(crawler_llm_intel, "translate_to_zh",
                               side_effect=mangle):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("Hugging Face 中的 Patch Time Series Transformer", content,
                      "归档冻结的中文标题必须原样写回")
        self.assertNotIn("贴片", content)

    def test_changelog_row_keeps_its_frozen_chinese_title(self):
        """changelog 条目的冻结中文标题不许被每日巡检退回英文。

        2026-10-16 的一次 CI 红：本地精译过的 18 条 groq changelog 中文标题，跑一次
        巡检全部退回源站英文（当时 `STRUCTURED_NEWS_TYPES` 有一条无条件豁免）。页面
        显示不出中文，正是精译要解决的问题；而台账因 ok 行不重抓仍记着中文，
        `find_title_drift` 当场炸红。

        「条目名是模型名、机翻会翻坏」只成立于让机翻去翻标题；沿用冻结译文时标题不再
        过机翻，且 `_restore_brand_names` 会借当次英文原文把音译复原。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [MiniMax M2.5 与 Qwen3-VL 32B Instruct（企业版）]"
            "(https://a.com/changelog.md#minimax)（2026-04-18） "
            "<!--orig:MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)-->\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)",
            url="https://a.com/changelog.md#minimax", date="2026-04-18",
            stype="changelog")
        intel = self._intel([fresh])
        crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                              clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("MiniMax M2.5 与 Qwen3-VL 32B Instruct（企业版）", content,
                      "changelog 条目的冻结中文标题必须保住")
        self.assertIn("<!--orig:MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)-->",
                      content, "英文原文仍要留在注释里")

    def test_changelog_row_without_translation_keeps_its_orig_marker(self):
        """没有中文可沿用的 changelog 行：按原样显示，但**必须**留 `<!--orig:-->` 注释。

        丢了注释，`parse_archived_articles` 就判不出「有意留英文」，该行隔天重新变成
        待翻译状态，正是原豁免要防的事（实测 17 行纯型号行会掉注释）。
        """
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [OpenAI GPT-OSS-Safeguard 20B](https://a.com/changelog.md#oss)"
            "（2025-10-29） <!--orig:OpenAI GPT-OSS-Safeguard 20B-->\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="OpenAI GPT-OSS-Safeguard 20B",
            url="https://a.com/changelog.md#oss", date="2025-10-29",
            stype="changelog")
        intel = self._intel([fresh])
        crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                              clean_removed=False)
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("<!--orig:OpenAI GPT-OSS-Safeguard 20B-->", content,
                      "有意留英文的标记（orig 注释）必须留在归档行里")

    def test_no_cjk_title_ever_reaches_the_translator(self):
        """不变量：翻译器只该收到非中文标题——含汉字的输入一律是回炉。"""
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [用开源 LLM 实现 Constitutional AI](https://a.com/cai)（2024-02-02）\n"
            "2. [Old English Title](https://a.com/en)（2024-02-01）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="A newer post", url="https://a.com/new", date="2026-09-27")
        intel = self._intel([fresh])
        seen: list[str] = []

        def spy(text):
            seen.append(text)
            return text

        with mock.patch.object(crawler_llm_intel, "translate_to_zh", side_effect=spy):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        self.assertEqual([t for t in seen if crawler_llm_intel._CJK_CHAR_RE.search(t)],
                         [], "含汉字的标题被送回机翻，等于让 Google 改自己的归档")
        self.assertIn("Old English Title", seen, "未汉化的英文标题仍应送去翻译")

    def test_rss_feed_uses_retained_title(self):
        fresh = crawler_llm_intel.Article(
            title="Better prompt caching for GPT-6",
            url="https://a.com/x", date="2026-09-22")
        fresh.zh_title = "GPT-6 的提示缓存全面升级"  # 模拟 write_news_archives 合并结果
        intel = self._intel([fresh])
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                side_effect=AssertionError("zh_title 已给出时不应再翻译")):
            crawler_llm_intel.write_rss_feeds(self.feeds_dir, [intel],
                                              clean_removed=False)
        xml = (self.feeds_dir / "llm-news-vendor_a.xml").read_text(encoding="utf-8")
        self.assertIn("<title>GPT-6 的提示缓存全面升级</title>", xml)
        # <description> 里的「原文标题」是刻意保留的英文副标题，不该被算作回退
        self.assertIn("原文标题：Better prompt caching", xml)

    def test_english_only_archive_title_still_translated(self):
        """归档标题本身是英文（未汉化）时，照常走翻译，不阻断汉化。"""
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [Old English Title](https://a.com/x)（2026-09-22）\n",
            encoding="utf-8")
        fresh = crawler_llm_intel.Article(
            title="Old English Title", url="https://a.com/x", date="2026-09-22")
        intel = self._intel([fresh])
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                return_value="旧英文标题"):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        self.assertIn("旧英文标题", arch_path.read_text(encoding="utf-8"))


class TestArchiveShadowFold(unittest.TestCase):
    """归档增量合并里「影子折叠」的真实边界。

    `_rss_articles` 的旧注释写「折叠只在产出层生效，归档 `.md` 仍逐条全量留档」——
    实测不成立：`write_news_archives` 的合并同样调 `_dedup_same_title`（本地
    `--rebuild-only` 把 deepseek 4 条 `news260424#d-<日期>-N` 影子行折掉了，46 → 42）。
    两边都可能跑偏，所以这里把边界钉死：
    - 不许有人拿「归档只增不减」当口号把折叠关掉（提取期的 junk 影子会复活）；
    - 更不许把折叠放宽到吃掉合法历史（单页变更日志全靠锚点当身份）。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _roundtrip(self, arch_text, vendor_id="vendor_a"):
        """把归档原文喂回收档写出路径（等价 `--rebuild-only`），返回留下的 URL 集合。"""
        arch_path = self.news_dir / f"{vendor_id}.md"
        arch_path.write_text(arch_text, encoding="utf-8")
        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=list(arts))
        crawler_llm_intel.write_news_archives(self.news_dir, [intel], clean_removed=False)
        return {a.url for a in crawler_llm_intel.parse_archived_articles(arch_path)}, arch_path

    def test_shadow_anchor_folds_into_canonical_link(self):
        """同标题、一条锚点卡一条详情页直链 → 折成直链那条（这是规则本意）。"""
        urls, _ = self._roundtrip(
            "## 全部文章（共 2 篇）\n\n"
            "1. [深度求索 V4 预览版](https://a.com/news/v4)（2026-04-24）\n"
            "2. [深度求索 V4 预览版](https://a.com/news/v4#d-2024-11-20-0)（2024-11-20）\n")
        self.assertEqual(urls, {"https://a.com/news/v4"},
                         "影子行该折进规范直链，不然读者点进去还是同一篇文章")

    def test_canonical_only_history_is_never_folded(self):
        """两条都是详情页直链、日期不同 = 真重名文章，一条都不许丢。

        实测 openai 跨年三篇「团队近况」就是这种；折叠一旦只看标题就会吃掉两篇真文章。
        """
        urls, _ = self._roundtrip(
            "## 全部文章（共 3 篇）\n\n"
            "1. [团队近况更新](https://a.com/team-2024)（2024-03-01）\n"
            "2. [团队近况更新](https://a.com/team-2025)（2025-06-01）\n"
            "3. [团队近况更新](https://a.com/team-2026)（2026-09-01）\n")
        self.assertEqual(len(urls), 3, "同标题的不同直链条目必须全留")

    def test_anchor_only_changelog_keeps_every_entry(self):
        """单页变更日志：身份就是 `#锚点`，且标题各不相同 → 一条都不许塌。

        这类厂商（minimax / gemini / 阿里云百炼…）整页只有一个 URL，锚点被折掉
        等于历史条目凭空消失，比 deepseek 那 4 条 junk 严重得多。
        """
        urls, arch_path = self._roundtrip(
            "## 全部文章（共 3 篇）\n\n"
            "1. [新增语音合成档位](https://a.com/docs/changelog#voices)（2026-10-01）\n"
            "2. [下调批量推理价格](https://a.com/docs/changelog#price)（2026-09-11）\n"
            "3. [上线远程工具调用](https://a.com/docs/changelog#tools)（2026-08-02）\n")
        self.assertEqual(len(urls), 3, f"锚点即身份的行不能被折掉：{sorted(urls)}")
        # 幂等：再跑一轮不该少行（`--rebuild-only` 反复跑要稳定）
        again, _ = self._roundtrip(arch_path.read_text(encoding="utf-8"))
        self.assertEqual(again, urls, "第二次重建不得继续减少条目")


class TestAiTitlePolish(unittest.TestCase):
    """--ai-titles：本轮新增标题交给 LLM 润色一次，失败回落 Google 机翻。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_polish_response(self):
        expected = ["Alpha release", "Beta release"]
        out = crawler_llm_intel.parse_polish_response(
            "1\t甲发布\n"      # 制表分隔
            "2.乙发布\n"        # 点号分隔也要认
            "3\t越界编号\n"      # 越界 → 丢
            "废话行\n"           # 无编号 → 丢
            "1\t重复取首个",
            expected)
        self.assertEqual(out["Alpha release"], "甲发布")
        self.assertEqual(out["Beta release"], "乙发布")
        self.assertNotIn("重复", "".join(out.values()))

    def test_parse_polish_rejects_untranslated_and_runon(self):
        expected = ["Some headline"]
        out = crawler_llm_intel.parse_polish_response(
            "1\tSome headline still English without any Chinese", expected)
        self.assertEqual(out, {})
        long_zh = "好" * 300
        self.assertEqual(crawler_llm_intel.parse_polish_response(
            f"1\t{long_zh}", expected), {}, "超长疑似续写解释应丢弃")

    def test_polish_applied_to_new_english_items_only(self):
        # 归档已有中文标题的旧文章 + 本轮新增一篇英文文章
        arch_path = self.news_dir / "vendor_a.md"
        arch_path.write_text(
            "## 全部文章（共 1 篇）\n\n"
            "1. [既有中文标题](https://a.com/old)（2026-09-01）\n", encoding="utf-8")
        old_fresh = crawler_llm_intel.Article(
            title="Existing headline", url="https://a.com/old", date="2026-09-01")
        new_fresh = crawler_llm_intel.Article(
            title="Brand new headline", url="https://a.com/new", date="2026-09-25")
        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[old_fresh, new_fresh])
        seen: list[list[str]] = []

        def polish(brand, titles):
            seen.append(list(titles))
            return {t: f"译文{t}" for t in titles}

        crawler_llm_intel.write_news_archives(self.news_dir, [vendor],
                                              clean_removed=False, title_polish=polish)
        self.assertEqual(seen, [["Brand new headline"]],
                         "只应把**新增**且仍是英文的标题送润色")
        content = arch_path.read_text(encoding="utf-8")
        self.assertIn("译文Brand new headline", content)
        self.assertIn("既有中文标题", content, "旧条目的归档译文不受影响")

    def test_polish_failure_falls_back_to_translate(self):
        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[crawler_llm_intel.Article(
                title="Failing headline", url="https://a.com/x", date="2026-09-25")])

        def boom(brand, titles):
            raise RuntimeError("quota 炸了")

        with mock.patch.object(crawler_llm_intel, "translate_to_zh",
                               return_value="机翻兜底"):
            crawler_llm_intel.write_news_archives(self.news_dir, [vendor],
                                                  clean_removed=False,
                                                  title_polish=boom)
        self.assertIn("机翻兜底",
                      (self.news_dir / "vendor_a.md").read_text(encoding="utf-8"))

    def test_polisher_batches_and_respects_budget(self):
        titles = [f"Headline number {i}" for i in range(95)]
        calls: list[int] = []

        def fake_call_llm(prompt, **kw):
            self.assertIn("编号<TAB>中文标题", kw["system"])
            n = prompt.count("\t")
            calls.append(n)
            idxs = re.findall(r"(?m)^(\d+)\t", prompt)
            return "\n".join(f"{i}\t标题{i}" for i in idxs)

        with mock.patch.object(ai_review, "call_llm_text", side_effect=fake_call_llm):
            polish = crawler_llm_intel.make_llm_title_polisher(budget=50, batch=40)
            out = polish("Brand", titles)
        self.assertEqual(calls, [40, 10], "应按 batch 切分且总预算封顶 50")
        self.assertEqual(len(out), 50)

    def test_title_abort_preserves_completed_titles_and_skips_later_vendors(self):
        for reason in (ai_review.AiServiceOutage, ai_review.AiQuotaExhausted):
            with self.subTest(reason=reason), mock.patch.object(
                    ai_review, "call_llm_text", side_effect=["1\t甲", reason("停止")]) as call:
                polish = crawler_llm_intel.make_llm_title_polisher(batch=1)
                self.assertEqual(polish("A", ["First", "Second", "Third"]), {"First": "甲"})
                self.assertEqual(polish("B", ["Fourth"]), {})
                self.assertEqual(call.call_count, 2)

    def test_review_outage_skips_title_ai_but_still_archives_news(self):
        root = self.news_dir.parent
        url = "https://a.com/pricing"
        key = f"vendor_a|pricing|{url}"
        state = root / crawler_llm_intel.SNAPSHOT_STATE
        state.write_text(json.dumps({"sources": {key: {"sha256": "old"}}}), encoding="utf-8")
        (root / "llm-intel.yaml").write_text(yaml.safe_dump({
            "vendors": [{"id": "vendor_a", "brand": "Vendor A", "homepage": "https://a.com"}],
            "sources": [{"vendor_id": "vendor_a", "type": "pricing", "url": url}],
        }), encoding="utf-8")
        page = crawler_llm_intel.PageResult(url=url, stype="pricing", ok=True, text="Free tier: 10 RPM",
                                            snapshot_ok=True, snapshot_text="Free tier: 10 RPM")
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com", products=[],
            intel_pages=[page], all_news_articles=[crawler_llm_intel.Article("New release", "https://a.com/new")])
        with (
            mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root),
            mock.patch.object(crawler_llm_intel, "crawl_vendor", return_value=intel),
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test", "AI_REVIEW_BACKEND": "gemini"}),
            mock.patch.object(ai_review, "review_vendor", side_effect=ai_review.AiServiceOutage("503")) as review,
            mock.patch.object(ai_review, "call_llm_text") as title_call,
            mock.patch.object(crawler_llm_intel, "translate_to_zh", return_value="新版发布"),
        ):
            rc = crawler_llm_intel.main(["--ai-review", "--ai-titles", "--no-browser", "--only", "vendor_a"])
        self.assertEqual(rc, 0)
        review.assert_called_once()
        title_call.assert_not_called()
        self.assertEqual(json.loads(state.read_text(encoding="utf-8"))["sources"][key]["sha256"], "old")
        self.assertIn("新版发布", (self.news_dir / "vendor_a.md").read_text(encoding="utf-8"))


class TestModelReleaseRadar(unittest.TestCase):
    """模型发布雷达：从归档标题抽 (厂商,模型,日期)，宁可漏不可错。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _intel(self, articles, vid="vendor_a", brand="Vendor A"):
        return crawler_llm_intel.VendorIntel(
            vendor_id=vid, brand=brand, homepage=f"https://{vid}.com",
            products=[], all_news_articles=articles)

    def test_structured_model_id_from_changelog(self):
        arts = [crawler_llm_intel.Article(
            title="qwen3.8-omni-flash：支持实时音视频交互",
            url="https://a.com/x", date="2026-09-17")]
        ev = crawler_llm_intel.extract_model_releases([self._intel(arts, "aliyun_qwen")])
        self.assertEqual([e["model"] for e in ev], ["qwen3.8-omni-flash"])

    def test_english_intro_word_stripped(self):
        ev = crawler_llm_intel.extract_model_releases([self._intel(
            [crawler_llm_intel.Article(title="Introducing GPT-5.5", zh_title="GPT-5.5 发布",
                                       url="https://a.com/y", date="2026-04-23")])])
        self.assertEqual([e["model"] for e in ev], ["GPT-5.5"],
                         "发布引导词不能落在型号开头")

    def test_year_and_head_noise_rejected(self):
        # 「ModCon 2026」只有裸年份 → 丢弃；GLM-ASR-2512 的 2512 是版本 → 保留
        arts = [crawler_llm_intel.Article(title="ModCon 2026 大会上线", url="u1", date="2026-01-01"),
                crawler_llm_intel.Article(title="GLM-ASR-2512 语音识别模型上线", url="u2", date="2025-12-10")]
        models = [e["model"] for e in crawler_llm_intel.extract_model_releases([self._intel(arts)])]
        self.assertNotIn("ModCon 2026", models)
        self.assertIn("GLM-ASR-2512", models)

    def test_dedup_by_vendor_and_model(self):
        arts = [crawler_llm_intel.Article(title="GLM-5.2：专为长周期任务打造", url="a", date="2026-06-17"),
                crawler_llm_intel.Article(title="GLM-5.2 新版上线", url="b", date="2026-06-18")]
        ev = crawler_llm_intel.extract_model_releases([self._intel(arts)])
        self.assertEqual(len(ev), 1, "同厂商同型号只保留一条（首次出现）")

    def test_undated_and_no_verb_ignored(self):
        arts = [crawler_llm_intel.Article(title="我们为什么重构了推理栈", url="a", date="2026-05-01"),
                crawler_llm_intel.Article(title="GPT-9 发布", url="b", date="")]
        self.assertEqual(crawler_llm_intel.extract_model_releases([self._intel(arts)]), [])

    def test_write_model_releases_idempotent(self):
        arts = [crawler_llm_intel.Article(title="Kimi K3 发布", url="https://k/3", date="2026-07-01")]
        ev = crawler_llm_intel.extract_model_releases([self._intel(arts, "moonshot_kimi", "Kimi")])
        p = self.root / "model-releases.json"
        self.assertTrue(crawler_llm_intel.write_model_releases(p, ev))
        self.assertFalse(crawler_llm_intel.write_model_releases(p, ev),
                         "内容不变不得重写（无时间戳）")
        data = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(data["fields"][0], "date")
        self.assertEqual(data["releases"][0][1], "moonshot_kimi")

    def test_third_party_hosts_and_mixed_platforms_excluded(self):
        """云/推理平台与混合原厂托管第三方模型的公告不得混入原厂发布雷达。"""
        intels = [
            self._intel([crawler_llm_intel.Article(
                title="在 Amazon Bedrock 上推出 Claude Fable 5.2",
                url="https://aws.amazon.com/blogs/machine-learning/claude-5-2",
                date="2026-11-09")], "aws_bedrock", "Amazon Bedrock"),
            self._intel([crawler_llm_intel.Article(
                title="Qwen3 TTS 现已在 Together AI 上线",
                url="https://www.together.ai/blog/qwen3-tts",
                date="2026-11-20")], "together_ai", "Together AI"),
            self._intel([crawler_llm_intel.Article(
                title="GLM-5.4 现已在 Mistral Cloud 上线，首日可用",
                url="https://mistral.ai/news/glm-5-4/",
                date="2026-12-02")], "mistral", "Mistral AI"),
            self._intel([crawler_llm_intel.Article(
                title="DeepInfra 上的 Kimi K3.1 Pro：定价、基准测试与 API",
                url="https://deepinfra.com/blog/kimi-k3-1-pro",
                date="2026-11-17")], "deepinfra", "DeepInfra"),
            self._intel([crawler_llm_intel.Article(
                title="Workers AI - Moonshot AI Kimi K2.7 Code 现已登陆 Workers AI",
                url="https://developers.cloudflare.com/workers-ai/changelog/",
                date="2026-06-12")], "cloudflare_workers_ai", "Cloudflare Workers AI"),
        ]
        self.assertEqual(crawler_llm_intel.extract_model_releases(intels), [])

    def test_huggingface_guest_blogs_excluded_first_party_kept(self):
        arts = [
            crawler_llm_intel.Article(
                title="MolmoWeb 2 简介：用强化学习推进开放的视觉网页 agent",
                url="https://huggingface.co/blog/allenai/molmoweb2", date="2026-12-02"),
            crawler_llm_intel.Article(
                title="SmolLM3：小巧、多语言、长上下文推理模型",
                url="https://huggingface.co/blog/smollm3", date="2025-07-08"),
        ]
        ev = crawler_llm_intel.extract_model_releases([self._intel(arts, "huggingface", "Hugging Face")])
        self.assertEqual([e["model"] for e in ev], ["SmolLM3"])

    def test_competitor_deprecation_hardware_and_released_head_handled(self):
        intels = [
            self._intel([crawler_llm_intel.Article(
                title="SenseNova-RoboRSI-27B 正式版：评测得分超越 GPT-6-Astra",
                url="https://sensetime.com/cn/news/roborsi", date="2026-11-25")],
                "sensetime_sensenova", "商汤"),
            self._intel([
                crawler_llm_intel.Article(
                    title="Gemini 2.5 Pro 弃用与自动路由",
                    url="https://aistudio.google.com/docs/changelog#12-01-2026", date="2026-12-01"),
                crawler_llm_intel.Article(
                    title="Gemini 4 Neon (gemini-4-neon) generally available (GA): Released Gemini 4 Neon",
                    url="https://aistudio.google.com/docs/changelog#11-18-2026", date="2026-11-18"),
                crawler_llm_intel.Article(
                    title="Gemini 4 Live (gemini-4-live): Released Gemini 4 Live",
                    url="https://aistudio.google.com/docs/changelog#12-02-2026", date="2026-12-02"),
            ], "google_gemini", "Google Gemini"),
            self._intel([crawler_llm_intel.Article(
                title="推出 Meta VR Glasses：仅重 100 克的私人影院",
                url="https://ai.meta.com/blog/vr", date="2026-09-23")],
                "meta_llama", "Meta Llama"),
            self._intel([crawler_llm_intel.Article(
                title="面向美国 K-12 学校和学区开放的 Claude for Teachers",
                url="https://claude.com/resources/articles/k12", date="2026-08-28")],
                "anthropic", "Anthropic Claude"),
        ]
        ev = crawler_llm_intel.extract_model_releases(intels)
        models = [e["model"] for e in ev]
        self.assertEqual(models, ["Gemini 4 Live", "SenseNova-RoboRSI-27B", "Gemini 4 Neon"])

    def test_chronological_first_dedup_and_bare_kimi_title(self):
        intels = [
            self._intel([
                crawler_llm_intel.Article(
                    title="GLM-5.4 模型 API 上线",
                    url="https://docs.bigmodel.cn/cn/update/new-releases#2026-12-02",
                    date="2026-12-02"),
                crawler_llm_intel.Article(
                    title="Managed Agents 运行中引导",
                    zh_title="GLM-5.4 新一代旗舰模型上线",
                    url="https://docs.bigmodel.cn/cn/update/new-releases#2026-11-23",
                    date="2026-11-23"),
            ], "zhipu_glm", "智谱 GLM"),
            self._intel([crawler_llm_intel.Article(
                title="Kimi K3.1 Pro",
                url="https://www.kimi.com/blog/kimi-k3-1-pro",
                date="2026-10-24")], "moonshot_kimi", "Kimi"),
        ]
        ev = crawler_llm_intel.extract_model_releases(intels)
        self.assertEqual([(e["date"], e["model"]) for e in ev], [
            ("2026-11-23", "GLM-5.4"),
            ("2026-10-24", "Kimi K3.1 Pro"),
        ])


class TestWeeklyMonthlyDigest(unittest.TestCase):
    """周报 / 月报：周期边界、筛选口径、中英链接与幂等落盘。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "docs" / "articles" / "demo").mkdir(parents=True)
        (self.root / "docs" / "feeds").mkdir(parents=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _intel(self, articles):
        return crawler_llm_intel.VendorIntel(
            vendor_id="demo", brand="Demo AI", homepage="https://demo.test",
            products=[], all_news_articles=articles)

    def _write_bodies(self, url):
        import fulltext as _ft
        slug = _ft.url_hash(url)
        for name, body in (
            (f"{slug}.md", "# 标题\n\n这是中文正文，用来验证周报摘录与站内中文链接。\n"),
            (f"{slug}.en.md", "# Title\n\nThis is the English body used by the digest link test.\n"),
        ):
            (self.root / "docs" / "articles" / "demo" / name).write_text(
                body, encoding="utf-8", newline="\n")
        return slug

    def test_committed_digest_index_points_to_existing_files(self):
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        index_path = repo / "docs" / "feeds" / "digests.json"
        if not index_path.exists():
            self.skipTest("仓库还没有周报 / 月报索引，跳过实产物校验")
        data = json.loads(index_path.read_text(encoding="utf-8"))
        self.assertEqual(data["count"], len(data["digests"]))
        for row in data["digests"]:
            path = repo / "docs" / row["path"]
            self.assertTrue(path.is_file(), f"索引指向不存在的周报：{row['path']}")
            self.assertTrue(row["start"] <= row["end"])
            self.assertIn(row["kind"], ("weekly", "monthly"))
            self.assertEqual(row["status"], "closed",
                             "进行中的周 / 月不能提前发布：索引里只留已结束周期")

    def test_current_week_and_month_are_not_published(self):
        art = crawler_llm_intel.Article(
            title="Introducing GPT-9", url="https://demo.test/gpt9", date="2026-12-08")
        art.display_title = "GPT-9 面向开发者的新一代模型"
        bt = chr(96)
        changelog = (f"## 2026-12-09\n### Demo AI（{bt}demo{bt}）\n"
                     f"- 摘要：免费额度提高\n- {bt}free_quota{bt}：100 → 200\n")
        releases = [{"date": "2026-12-08", "vendor_id": "demo", "brand": "Demo AI",
                     "model": "GPT-9", "title": "GPT-9 面向开发者的新一代模型",
                     "url": "https://demo.test/gpt9"}]
        issues, _stats = crawler_llm_intel.write_digests(
            self.root, [self._intel([art])], changelog, releases,
            {"demo": "1-demo-ai"}, feeds_dir=self.root / "docs" / "feeds",
            feeds_base="https://site.test/feeds", today=date(2026, 12, 10))
        self.assertEqual(issues, [], "12 月 10 日不能出 12 月月报，也不能出本周周报")
        index = json.loads((self.root / "docs/feeds/digests.json").read_text(encoding="utf-8"))
        self.assertEqual(index["count"], 0)
        self.assertFalse((self.root / "docs/digests/weekly/2026-W50.md").exists())
        self.assertFalse((self.root / "docs/digests/monthly/2026-12.md").exists())

    def test_iso_week_and_month_boundaries(self):
        self.assertEqual(crawler_llm_intel.iso_week_period(date(2026, 12, 10)),
                         ("2026-W50", "2026-12-07", "2026-12-13"))
        self.assertEqual(crawler_llm_intel.iso_week_period(date(2027, 1, 1)),
                         ("2026-W53", "2026-12-28", "2027-01-03"),
                         "跨年时用 ISO 周年，不能写成 2027-W01")
        self.assertEqual(crawler_llm_intel.month_period(date(2026, 2, 10)),
                         ("2026-02", "2026-02-01", "2026-02-28"))
        periods = crawler_llm_intel.digest_periods(date(2026, 12, 10))
        self.assertEqual(periods[0]["period"], "2026-W49",
                         "12 月 10 日只能出已结束的上周（W49），不能出本周")
        self.assertEqual([p["period"] for p in periods if p["kind"] == "monthly"][0],
                         "2026-11",
                         "12 月 10 日只能出已结束的上月（11 月），不能出本月")
        current = crawler_llm_intel.digest_periods(
            date(2026, 12, 10), include_current=True)
        self.assertEqual(current[0]["period"], "2026-W50")
        self.assertEqual([p["period"] for p in current if p["kind"] == "monthly"][0],
                         "2026-12")

    def test_article_score_demotes_case_studies_and_rewards_quota(self):
        score = crawler_llm_intel._digest_article_score
        self.assertGreater(score("免费额度调整：新用户赠送 100 万 tokens", "demo"),
                           score("公司发布新的办公区", "demo"))
        self.assertLess(score("客户案例：某银行用 GPT-9 做客服", "demo"), 0,
                        "客户案例不是情报，必须降权到不入选")
        self.assertLess(score("Momentic 构建随产品变化而调整的软件测试", "openai",
                              "https://openai.com/business/customer-stories/momentic"), 0,
                        "中文标题遮住英文栏目名时，URL 仍要把它降权")
        self.assertLess(score("公司更新办公室", "demo"),
                        crawler_llm_intel.DIGEST_ARTICLE_MIN_SCORE,
                        "没有情报信号的文章不该靠基础分混进精选")

    def test_digest_contains_changes_releases_and_bilingual_links(self):
        url = "https://demo.test/gpt9"
        slug = self._write_bodies(url)
        art = crawler_llm_intel.Article(
            title="Introducing GPT-9", url=url, date="2026-12-08")
        art.display_title = "GPT-9 面向开发者的新一代模型"
        bt = chr(96)
        changelog = (f"## 2026-12-09\n### Demo AI（{bt}demo{bt}）\n"
                     f"- 摘要：免费额度提高\n- {bt}free_quota{bt}：100 → 200\n")
        releases = [{"date": "2026-12-08", "vendor_id": "demo", "brand": "Demo AI",
                     "model": "GPT-9", "title": "GPT-9 面向开发者的新一代模型",
                     "url": url}]
        issues, stats = crawler_llm_intel.write_digests(
            self.root, [self._intel([art])], changelog, releases,
            {"demo": "1-demo-ai"}, feeds_dir=self.root / "docs" / "feeds",
            feeds_base="https://site.test/feeds", today=date(2027, 1, 5))
        self.assertEqual(len(issues), 2, "W50 已结束、12 月已结束，各出一期")
        self.assertTrue(stats["index"])
        weekly = (self.root / "docs/digests/weekly/2026-W50.md").read_text(encoding="utf-8")
        self.assertNotIn("## 本期要点", weekly, "未策展周期不猜要点，必须省略本期要点")
        self.assertIn("curator: none", weekly)
        self.assertIn("## 额度与政策变化", weekly)
        self.assertIn("变更字段：free_quota", weekly)
        self.assertIn("## 原厂新模型发布", weekly)
        self.assertIn(f"?read=demo/{slug}&lang=zh", weekly)
        self.assertIn(f"?read=demo/{slug}&lang=en", weekly)
        index = json.loads((self.root / "docs/feeds/digests.json").read_text(encoding="utf-8"))
        self.assertEqual(index["count"], 2)
        self.assertIn("summary", index["fields"])
        w50 = next(row for row in index["digests"] if row["period"] == "2026-W50")
        self.assertEqual(set(index["fields"]), set(w50.keys()),
                         "digests.json fields 声明必须与行键名完全一致")
        self.assertEqual(w50["counts"]["changes"], 1)
        self.assertEqual(w50["status"], "closed")
        self.assertEqual(w50["curator"], "none")
        feed = (self.root / "docs/feeds/llm-weekly.xml").read_text(encoding="utf-8")
        self.assertIn("digest.html?kind=weekly&amp;period=2026-W50", feed)
        self.assertIn("<content:encoded>", feed)

    def test_digest_second_run_is_idempotent(self):
        art = crawler_llm_intel.Article(title="免费 API 上线", url="https://demo.test/free",
                                        date="2026-12-08")
        intel = self._intel([art])
        kwargs = dict(feeds_dir=self.root / "docs" / "feeds",
                      feeds_base="https://site.test/feeds",
                      today=date(2027, 1, 5))
        crawler_llm_intel.write_digests(self.root, [intel], "", [], {}, **kwargs)
        before = {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (self.root / "docs" / "digests").rglob("*.md")}
        feeds_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (self.root / "docs" / "feeds").glob("*.xml")}
        crawler_llm_intel.write_digests(self.root, [intel], "", [], {}, **kwargs)
        after = {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in (self.root / "docs" / "digests").rglob("*.md")}
        feeds_after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in (self.root / "docs" / "feeds").glob("*.xml")}
        self.assertEqual(before, after, "同一份源连跑两次，周报 Markdown 不得改写")
        self.assertEqual(feeds_before, feeds_after, "RSS 也不得因重跑而改写")

    def test_seo_spam_and_same_vendor_duplicates_filtered(self):
        arts = [
            crawler_llm_intel.Article(
                title="Best LLM API for Coding Agents: Pricing & Context",
                url="https://demo.test/guides/best-llm-api-for-coding-agents/",
                date="2026-12-08"),
            crawler_llm_intel.Article(
                title="Kimi K3.1 Pro 定价：API 成本与指南",
                url="https://demo.test/blog/kimi-pricing-guide",
                date="2026-12-08"),
            crawler_llm_intel.Article(
                title="DeepSeek 全家桶应用 API 发布",
                url="https://demo.test/news/news261208/",
                date="2026-12-08"),
            crawler_llm_intel.Article(
                title="发布全家桶应用 API",
                url="https://demo.test/updates/#2026-12-08",
                date="2026-12-08"),
        ]
        cands, total, _latest = crawler_llm_intel._digest_candidate_articles(
            self.root, [self._intel(arts)], "2026-12-07", "2026-12-13", set(), site_base="")
        self.assertEqual(total, 4)
        self.assertEqual(len(cands), 1, "SEO 软文应被剔除，同厂商同日近义文章应折叠为直链一篇")
        self.assertEqual(cands[0]["url"], "https://demo.test/news/news261208/")

    def test_curated_digest_validates_and_renders_summary_and_tagged_picks(self):
        url = "https://demo.test/api-release"
        self._write_bodies(url)
        art = crawler_llm_intel.Article(
            title="全新免费推理 API 发布", url=url, date="2026-12-08")
        bt = chr(96)
        changelog = (f"## 2026-12-09\n### Demo AI（{bt}demo{bt}）\n"
                     f"- 摘要：免费额度翻倍\n- {bt}free_quota{bt}：100 → 200\n")
        intel = self._intel([art])
        summary_text = "本周整体免费层以小幅扩容为主，Demo AI 把免费额度翻倍并开放新推理入口，开发者可直接换用省下早期调用成本。"
        saved, errs = crawler_llm_intel.apply_digest_curations(
            self.root,
            {
                "kind": "weekly",
                "period": "2026-W50",
                "curator": "agent",
                "model": "agent",
                "summary": summary_text,
                "selected": [
                    {"tag": "省钱", "url": url, "reason": "新增免费推理 API，适合中小开发者直接低成本接入。"},
                ],
            },
            [intel], changelog, [], today=date(2027, 1, 5))
        self.assertEqual(errs, [])
        self.assertEqual(saved, ["weekly:2026-W50"])
        cur = crawler_llm_intel.load_digest_curations(self.root / crawler_llm_intel.DIGEST_CURATIONS_FILE)
        self.assertTrue(crawler_llm_intel._is_v2_curation(cur["weekly:2026-W50"]))
        issues, _stats = crawler_llm_intel.write_digests(
            self.root, [intel], changelog, [], {"demo": "1-demo-ai"},
            feeds_dir=self.root / "docs" / "feeds",
            feeds_base="https://site.test/feeds", today=date(2027, 1, 5))
        w50_md = (self.root / "docs/digests/weekly/2026-W50.md").read_text(encoding="utf-8")
        self.assertIn("curator: agent", w50_md)
        self.assertNotIn("## 本期要点", w50_md)
        self.assertIn(summary_text, w50_md)
        self.assertIn("## 本期精选", w50_md)
        self.assertIn("`省钱` **2026-12-08 · Demo AI**", w50_md)
        self.assertIn("推荐理由：新增免费推理 API", w50_md)
        index = json.loads((self.root / "docs/feeds/digests.json").read_text(encoding="utf-8"))
        w50 = next(row for row in index["digests"] if row["period"] == "2026-W50")
        self.assertIn("Demo AI 把免费额度翻倍", w50["summary"])
        feed = (self.root / "docs/feeds/llm-weekly.xml").read_text(encoding="utf-8")
        self.assertIn("Demo AI 把免费额度翻倍", feed)

    def test_validate_digest_curation_rejects_invalid_v2_fields(self):
        arts = [
            crawler_llm_intel.Article(title=f"免费 API {i}", url=f"https://demo.test/real-{i}", date="2026-12-08")
            for i in range(7)
        ]
        other = crawler_llm_intel.VendorIntel(
            vendor_id="other", brand="Other AI", homepage="https://other.test",
            products=[], all_news_articles=[
                crawler_llm_intel.Article(title="免费模型评测实测", url="https://other.test/eval", date="2026-12-08"),
            ])
        intel = self._intel(arts)
        # 1) 拒绝伪造 URL、旧版 highlights、列表式 summary、非法标签
        saved, errs = crawler_llm_intel.apply_digest_curations(
            self.root,
            {
                "kind": "weekly",
                "period": "2026-W50",
                "summary": "- 不要写成列表项目符号，否则应该被拒收。\n- 第二条",
                "highlights": [
                    {"tag": "额度变化", "text": "旧版要点不应再被接收。", "ref": "https://demo.test/real-0"},
                ],
                "selected": [
                    {"tag": "不存在标签", "url": "https://demo.test/real-0", "reason": "非法标签必须被拦截。"},
                    {"tag": "省钱", "url": "https://demo.test/fake-article", "reason": "编造的精选文章不应该通过校验。"},
                ],
            },
            [intel, other], "", [], today=date(2027, 1, 5))
        self.assertEqual(saved, [])
        self.assertTrue(any("highlights" in e for e in errs))
        self.assertTrue(any("项目符号" in e for e in errs))
        self.assertTrue(any("tag 非法" in e for e in errs))
        self.assertTrue(any("不在本期清洗后候选中" in e for e in errs))

        # 2) 拒绝超过周报上限（>5）与单厂商上限（>2），但允许空 selected=[]
        many_vendors = [
            crawler_llm_intel.VendorIntel(
                vendor_id=f"v{i}", brand=f"V{i}", homepage=f"https://v{i}.test",
                products=[], all_news_articles=[
                    crawler_llm_intel.Article(title=f"免费模型 {i}", url=f"https://v{i}.test/a", date="2026-12-08"),
                ])
            for i in range(6)
        ]
        saved_over, errs_over = crawler_llm_intel.apply_digest_curations(
            self.root,
            {
                "kind": "weekly",
                "period": "2026-W50",
                "summary": "本周多厂推出开发者新工具与开放权重版本，免费额度整体稳定无大幅收紧。",
                "selected": [
                    {"tag": "工具", "url": f"https://v{i}.test/a", "reason": f"第 {i} 家推出的实用工具，值得开发者尝试。"}
                    for i in range(6)
                ],
            },
            many_vendors, "", [], today=date(2027, 1, 5))
        self.assertEqual(saved_over, [])
        self.assertTrue(any("超过单期上限" in e for e in errs_over))

        saved_empty, errs_empty = crawler_llm_intel.apply_digest_curations(
            self.root,
            {
                "kind": "weekly",
                "period": "2026-W50",
                "summary": "本周暂无实质性额度调整，各厂商动态以常规产品宣传为主，无须特别动作。",
                "selected": [],
            },
            many_vendors, "", [], today=date(2027, 1, 5))
        self.assertEqual(errs_empty, [])
        self.assertEqual(saved_empty, ["weekly:2026-W50"])

    def test_legacy_v1_curation_renders_without_highlights_and_is_not_v2(self):
        arts = [
            crawler_llm_intel.Article(title=f"免费推理更新 {i}", url=f"https://demo.test/leg-{i}", date="2026-12-08")
            for i in range(3)
        ]
        intel = self._intel(arts)
        legacy_payload = {
            "version": 1,
            "curations": {
                "weekly:2026-W50": {
                    "kind": "weekly",
                    "period": "2026-W50",
                    "curator": "agent",
                    "model": "legacy-model",
                    "curated_at": "2026-12-10",
                    "highlights": [
                        {"tag": "行业动态", "text": "旧版要点应该在渲染时被忽略。", "ref": "https://demo.test/leg-0"},
                    ],
                    "selected": [
                        {"url": f"https://demo.test/leg-{i}", "reason": f"旧版精选条目 {i}，无标签且同厂超过新版上限。"}
                        for i in range(3)
                    ],
                },
            },
        }
        (self.root / crawler_llm_intel.DIGEST_CURATIONS_FILE).write_text(
            json.dumps(legacy_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        cur = crawler_llm_intel.load_digest_curations(self.root / crawler_llm_intel.DIGEST_CURATIONS_FILE)
        self.assertFalse(crawler_llm_intel._is_v2_curation(cur["weekly:2026-W50"]))
        issues, _stats = crawler_llm_intel.write_digests(
            self.root, [intel], "", [], {},
            feeds_dir=self.root / "docs" / "feeds",
            feeds_base="https://site.test/feeds", today=date(2027, 1, 5))
        self.assertEqual(len(issues), 2)
        w50_md = (self.root / "docs/digests/weekly/2026-W50.md").read_text(encoding="utf-8")
        self.assertIn("curator: agent", w50_md)
        self.assertNotIn("## 本期要点", w50_md)
        self.assertIn("## 本期精选", w50_md)
        self.assertIn("待按新版「本期总结 + 标签」口径重编", w50_md)

    def test_historical_closed_digests_are_never_deleted(self):
        # 制造一篇远早于 12 周滚动窗口的旧周报（2026-W01）与本期文章
        old_art = crawler_llm_intel.Article(title="旧期免费 API 公告", url="https://demo.test/old", date="2026-01-02")
        new_art = crawler_llm_intel.Article(title="近期免费 API 公告", url="https://demo.test/new", date="2026-12-08")
        intel = self._intel([old_art, new_art])
        old_md = self.root / "docs/digests/weekly/2026-W01.md"
        old_md.parent.mkdir(parents=True, exist_ok=True)
        old_md.write_text("# 2026 年第 1 周 LLM 情报周报\n", encoding="utf-8")
        issues, _stats = crawler_llm_intel.write_digests(
            self.root, [intel], "", [], {},
            feeds_dir=self.root / "docs" / "feeds",
            feeds_base="https://site.test/feeds", today=date(2027, 1, 5))
        self.assertTrue(old_md.exists(), "历史已结束周报 Markdown 必须永久保留，不得删档")
        self.assertIn("2026-W01", [i["period"] for i in issues if i["kind"] == "weekly"])

    def test_curate_digests_with_llm_skips_frozen_periods(self):
        art1 = crawler_llm_intel.Article(title="第一周免费 API 上线", url="https://demo.test/w50", date="2026-12-08")
        art2 = crawler_llm_intel.Article(title="第二周免费 API 上线", url="https://demo.test/w51", date="2026-12-15")
        intel = self._intel([art1, art2])
        # 先冻结 2026-W50（使用旧版格式，验证不会在未强制时被覆盖）
        crawler_llm_intel.save_digest_curations(
            self.root / crawler_llm_intel.DIGEST_CURATIONS_FILE,
            {
                "weekly:2026-W50": {
                    "kind": "weekly", "period": "2026-W50", "curator": "agent", "model": "agent",
                    "highlights": [{"tag": "行业动态", "text": "已有冻结要点无需重调。", "ref": "https://demo.test/w50"}],
                    "selected": [],
                },
            },
        )
        calls = []

        def fake_llm(prompt):
            calls.append(prompt)
            if "weekly:2026-W51" in prompt:
                return json.dumps({
                    "summary": "第 51 周 Demo AI 上线免费 API 入口，开发者可直接拿来做轻量测试与原型验证。",
                    "selected": [{"tag": "省钱", "url": "https://demo.test/w51", "reason": "值得关注的新增免费 API 公告。"}],
                }, ensure_ascii=False)
            return json.dumps({
                "summary": "月度整体免费层以小幅新增为主，主要更新集中在 Demo AI 的免费 API 入口。",
                "selected": [],
            }, ensure_ascii=False)

        done, failed = crawler_llm_intel.curate_digests_with_llm(
            self.root, [intel], "", [], today=date(2026, 12, 22), call_llm_fn=fake_llm)
        self.assertEqual(failed, 0)
        self.assertEqual(done, 1, "只有未冻结且有内容的 2026-W51 应触发 LLM（11月无文章、W50已冻结）")
        self.assertEqual(len(calls), 1)
        self.assertIn("weekly:2026-W51", calls[0])
        cur = crawler_llm_intel.load_digest_curations(self.root / crawler_llm_intel.DIGEST_CURATIONS_FILE)
        self.assertEqual(cur["weekly:2026-W50"]["curator"], "agent")
        self.assertEqual(cur["weekly:2026-W51"]["curator"], "llm")
        self.assertEqual(cur["weekly:2026-W51"]["selected"][0]["tag"], "省钱")

    def test_decision_scoring_caches_filters_and_ranks_candidates(self):
        art_bench = crawler_llm_intel.Article(
            title="上下文腐坏实测", url="https://demo.test/bench", date="2026-12-08")
        art_fluff = crawler_llm_intel.Article(
            title="全新品牌愿景宣言", url="https://demo.test/fluff", date="2026-12-09")
        art_tool = crawler_llm_intel.Article(
            title="开源 CLI 发布", url="https://demo.test/tool", date="2026-12-07")
        self._write_bodies(art_bench.url)
        intel = self._intel([art_bench, art_fluff, art_tool])

        calls = []

        def fake_decision(text):
            calls.append(text)
            if "bench" in text:
                return {"answers": {
                    "should_exclude": {"type": "noul", "noul": 0.05, "confidence": 0.96},
                    "practical_value": {"type": "score", "score": 2.8, "confidence": 0.92},
                    "primary_tag": {"type": "choice", "choice": "benchmark", "confidence": 0.95},
                }}
            if "fluff" in text:
                return {"answers": {
                    "should_exclude": {"type": "noul", "noul": 0.91, "confidence": 0.94},
                    "practical_value": {"type": "score", "score": 0.2, "confidence": 0.90},
                    "primary_tag": {"type": "choice", "choice": "other", "confidence": 0.88},
                }}
            return {"answers": {
                "should_exclude": {"type": "noul", "noul": 0.12, "confidence": 0.88},
                "practical_value": {"type": "score", "score": 1.9, "confidence": 0.85},
                "primary_tag": {"type": "choice", "choice": "tooling", "confidence": 0.90},
            }}

        scored, skipped, failed = crawler_llm_intel.score_articles_with_decision(
            self.root, [intel], period="weekly:2026-W50",
            today=date(2027, 1, 5), call_decision_fn=fake_decision)
        self.assertEqual((scored, skipped, failed), (3, 0, 0))
        self.assertEqual(len(calls), 3)

        # 第二次运行命中缓存，不再请求 Decisions API
        scored2, skipped2, failed2 = crawler_llm_intel.score_articles_with_decision(
            self.root, [intel], period="weekly:2026-W50",
            today=date(2027, 1, 5), call_decision_fn=fake_decision)
        self.assertEqual((scored2, skipped2, failed2), (0, 3, 0))
        self.assertEqual(len(calls), 3)

        spec = crawler_llm_intel._parse_period_spec("weekly", "2026-W50")
        pkt = crawler_llm_intel.build_digest_packet(
            self.root, [intel], "", [], spec, today=date(2027, 1, 5))
        pkt.pop("_bundle", None)
        self.assertEqual(pkt["selected_tags"], list(crawler_llm_intel.DIGEST_SELECTED_TAGS))
        urls = [c["url"] for c in pkt["candidates"]]
        self.assertEqual(urls, ["https://demo.test/bench", "https://demo.test/tool"],
                         "should_exclude 命中的水文必须被过滤，且高 rank 实测文排第一")
        self.assertEqual(pkt["candidates"][0]["decision"]["tag"], "实测")

    def test_call_gemini_decision_handles_success_quota_and_auth_error(self):
        ok_resp = mock.Mock(status_code=200)
        ok_resp.json.return_value = {
            "answers": {"should_exclude": {"type": "noul", "noul": 0.1}},
            "usageMetadata": {"inputTokenCount": 50, "outputTokenCount": 0},
        }
        with mock.patch.object(ai_review.requests, "post", return_value=ok_resp) as post:
            res = ai_review.call_gemini_decision("hello", {"q": {}}, api_key="k-test")
            self.assertIn("answers", res)
            self.assertEqual(post.call_args.kwargs["headers"]["x-goog-api-key"], "k-test")

        quota_resp = mock.Mock(status_code=429, text="RPD exhausted")
        quota_resp.json.return_value = {"error": {"message": "Quota exceeded for RequestsPerDay"}}
        with mock.patch.object(ai_review.requests, "post", return_value=quota_resp):
            with self.assertRaises(ai_review.AiQuotaExhausted):
                ai_review.call_gemini_decision("hello", {"q": {}}, api_key="k-test")

        auth_resp = mock.Mock(status_code=401, text="API key invalid")
        auth_resp.json.return_value = {"error": {"message": "API key not valid"}}
        with mock.patch.object(ai_review.requests, "post", return_value=auth_resp):
            with self.assertRaises(ai_review.AiReviewAbort):
                ai_review.call_gemini_decision("hello", {"q": {}}, api_key="k-test")


class TestDateBackfill(unittest.TestCase):
    """--backfill-dates 的解析器与回填写行逻辑（网络以注入的 fetch 替身）。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news = Path(self.temp_dir.name) / "llm-news"
        self.news.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_resolver_priority_and_noise(self):
        self.assertEqual(
            crawler_llm_intel.resolve_article_date(
                '<script>{"datePublished":"2026-09-24T00:00:00Z"}</script>'), "2026-09-24")
        self.assertEqual(
            crawler_llm_intel.resolve_article_date(
                '<meta property="article:published_time" content="Sep 15, 2026">'), "2026-09-15")
        self.assertEqual(
            crawler_llm_intel.resolve_article_date('<time datetime="2026-08-01">x</time>'), "2026-08-01")
        self.assertEqual(crawler_llm_intel.resolve_article_date(
            '{"datePublished":"0001-01-01"}'), "", "占位年份视为噪声")
        self.assertEqual(crawler_llm_intel.resolve_article_date("<p>无日期</p>"), "")

    def test_backfill_fills_only_missing_and_rewrites_suffix(self):
        (self.news / "v.md").write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [有日期文章](https://x.com/a)（2026-09-01）\n"
            "2. [缺日期文章](https://x.com/b)\n", encoding="utf-8")
        calls = []

        def fetch(url):
            calls.append(url)
            return '{"datePublished":"2026-07-19T08:00:00Z"}'

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, delay=0)
        self.assertEqual(calls, ["https://x.com/b"], "只访问缺日期的条目")
        self.assertEqual((visited, filled), (1, 1))
        content = (self.news / "v.md").read_text(encoding="utf-8")
        self.assertIn("2. [缺日期文章](https://x.com/b)（2026-07-19）", content)
        self.assertIn("1. [有日期文章](https://x.com/a)（2026-09-01）", content,
                      "已有日期行不得被改写")

    def test_backfill_respects_limit_and_swallows_errors(self):
        lines = [f"{i+1}. [t{i}](https://x.com/{i})" for i in range(5)]
        (self.news / "v.md").write_text(
            "## 全部文章\n\n" + "\n".join(lines) + "\n", encoding="utf-8")

        def fetch(url):
            if url.endswith("1"):
                raise RuntimeError("网络炸了")
            return '<time datetime="2026-05-05">'

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, limit=3, delay=0)
        self.assertEqual(visited, 3, "不得超过单次访问上限")
        self.assertEqual(filled, 2, "抓取失败按解不出处理，不写日期")

    def test_backfill_fills_comment_line_and_preserves_orig(self):
        r"""行尾带 <!--orig:--> 的缺日期条目也要能回填，且注释必须原样保住。

        实测 136 条无日期归档里 120 条带注释，旧判据 `\s*$` 让它们全部漏掉；
        而整行重写会把注释抹掉，标题冻结退化后下轮机翻会改坏中文标题。
        """
        (self.news / "v.md").write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [Kimi K3.1 Pro 上线 Fireworks](https://x.com/a) <!--orig:Kimi K3.1 Pro is live on Fireworks-->\n"
            "2. [无注释文章](https://x.com/b)\n", encoding="utf-8")
        calls = []

        def fetch(url):
            calls.append(url)
            return '{"datePublished":"2026-11-04T00:00:00Z"}'

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, delay=0)
        self.assertEqual(calls, ["https://x.com/a", "https://x.com/b"])
        self.assertEqual((visited, filled), (2, 2))
        content = (self.news / "v.md").read_text(encoding="utf-8")
        self.assertIn(
            "1. [Kimi K3.1 Pro 上线 Fireworks](https://x.com/a)（2026-11-04） "
            "<!--orig:Kimi K3.1 Pro is live on Fireworks-->", content)
        self.assertIn("2. [无注释文章](https://x.com/b)（2026-11-04）", content)

    def test_backfill_skips_dated_line_with_comment(self):
        """已有日期 + 注释的行不访问、不改写（重复回填不能把冻结元数据弄坏）。"""
        line = "1. [已冻结的文章](https://x.com/a)（2026-01-01） <!--orig:Already here-->\n"
        (self.news / "v.md").write_text("## 全部文章\n\n" + line, encoding="utf-8")
        calls = []

        def fetch(url):
            calls.append(url)
            return '{"datePublished":"2026-11-04"}'

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, delay=0)
        self.assertEqual((visited, filled), (0, 0))
        self.assertEqual(calls, [], "已有日期的条目不该被访问")
        self.assertEqual((self.news / "v.md").read_text(encoding="utf-8"),
                         "## 全部文章\n\n" + line, "整份文件不得被改写")

    def test_backfill_unresolved_date_leaves_comment_intact(self):
        """解不出日期时不写文件，注释也不能因为走了一趟就被改掉。"""
        line = "1. [解不出日期](https://x.com/a) <!--orig:No date here-->\n"
        original = "## 全部文章\n\n" + line
        (self.news / "v.md").write_text(original, encoding="utf-8")

        def fetch(url):
            return "<p>页面里没有 datePublished</p>"

        visited, filled = crawler_llm_intel.backfill_archive_dates(
            self.news, fetch, delay=0)
        self.assertEqual((visited, filled), (1, 0))
        self.assertEqual((self.news / "v.md").read_text(encoding="utf-8"), original)

    def test_resolve_article_original_english_vs_native(self):
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                "<title>Grok 4.6 is here | xAI</title>", "https://x.ai/news/grok-4-6"),
            "Grok 4.6 is here", "取 <title> 并去站点名后缀")
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                "<title>硅基流动发布说明</title>", "https://x.cn/y"), "",
            "中文原生页没有英文原文，不得把中文当原文")

    def test_backfill_orig_writes_comment_and_skips(self):
        """只给「可见标题已汉化、且尚无 orig 注释」的条目访问并回填；已注释/英文可见标题跳过。"""
        (self.news / "v.md").write_text(
            "## 全部文章（共 3 篇）\n\n"
            "1. [已存原文的文章](https://x.com/a)（2026-01-01） <!--orig:Already here-->\n"
            "2. [Grok 4.6 已发布](https://x.ai/news/grok-4-6)（2026-01-02）\n"
            "3. [English visible title](https://x.com/c)（2026-01-03）\n",
            encoding="utf-8")

        def fetch(url):
            return "<title>Grok 4.6 is here | xAI</title>"

        visited, filled, recorded = crawler_llm_intel.backfill_archive_originals(
            self.news, fetch, delay=0)
        self.assertEqual((visited, filled, recorded), (1, 1, 0),
                         "只访问第 2 条（已汉化且无注释）；已注释的、英文可见标题的都不访问")
        content = (self.news / "v.md").read_text(encoding="utf-8")
        self.assertIn("2. [Grok 4.6 已发布](https://x.ai/news/grok-4-6)（2026-01-02） "
                      "<!--orig:Grok 4.6 is here-->", content)
        self.assertIn("1. [已存原文的文章](https://x.com/a)（2026-01-01） "
                      "<!--orig:Already here-->", content, "已有注释的行原样保留")
        self.assertIn("3. [English visible title](https://x.com/c)（2026-01-03）", content)

    # ---- 回填台账：失败/取不到的行不能每轮重打 ----

    LEDGER_ARCHIVE = (
        "## 全部文章（共 4 篇）\n\n"
        "1. [锚点行标题](https://x.ai/news#d-2026-01-01-0)（2026-01-01）\n"
        "2. [吃 403 的文章](https://x.ai/news/blocked)（2026-01-02）\n"
        "3. [中文原生页](https://x.ai/news/chinese)（2026-01-03）\n"
        "4. [能取到原文的文章](https://x.ai/news/good)（2026-01-04）\n")

    def _ledger_case(self, fetch, tmp: Path):
        (tmp / "v.md").write_text(self.LEDGER_ARCHIVE, encoding="utf-8")
        ledger = tmp / crawler_llm_intel.BACKFILL_LEDGER_NAME
        calls: list[str] = []

        def spy(url):
            calls.append(url)
            return fetch(url)
        return spy, calls, ledger

    @staticmethod
    def _http_error(code: int) -> requests.HTTPError:
        err = requests.HTTPError(f"{code} Error")
        err.response = mock.Mock(status_code=code)
        return err

    def test_anchor_rows_are_never_fetched(self):
        """列表页锚点没有独立文章页，访问它取回的是**列表页**标题，写进去就是假原文。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            spy, calls, ledger = self._ledger_case(
                lambda u: "<title>News | xAI</title>", tmp)
            visited, filled, recorded = crawler_llm_intel.backfill_archive_originals(
                tmp, spy, delay=0, ledger_path=ledger)
        self.assertNotIn("https://x.ai/news#d-2026-01-01-0", calls,
                         "锚点行一次都不该被访问")
        self.assertNotIn("https://x.ai/news", [u.split("#")[0] for u in calls])

    def test_permanent_and_unusable_outcomes_are_ledgered(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            def fetch(url):
                if "blocked" in url:
                    raise self._http_error(403)
                if "chinese" in url:
                    return "<title>发布说明 | xAI</title>"      # 取到了页，但没有英文原文
                return "<title>Grok lands everywhere | xAI</title>"

            spy, calls, ledger = self._ledger_case(fetch, tmp)
            v1, f1, r1 = crawler_llm_intel.backfill_archive_originals(
                tmp, spy, delay=0, ledger_path=ledger)
            self.assertEqual(sorted(calls), [
                "https://x.ai/news/blocked", "https://x.ai/news/chinese",
                "https://x.ai/news/good"], "首轮把三条直链都试一遍，锚点跳过")
            self.assertEqual(f1, 1)
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertEqual(data["https://x.ai/news/blocked"], "http-403")
            self.assertEqual(data["https://x.ai/news/chinese"], "none")
            self.assertNotIn("https://x.ai/news/good", data, "成功回填的不记账")

            # 第二轮：已记账的两条不再打，只剩成功那条（已带注释）→ 0 访问
            calls2: list[str] = []
            v2, f2, r2 = crawler_llm_intel.backfill_archive_originals(
                tmp, lambda u: calls2.append(u) or "", delay=0, ledger_path=ledger)
            self.assertEqual((v2, f2, r2, calls2), (0, 0, 0, []),
                             "台账生效后不再重打同一批失败项")

    def test_transient_failures_are_retried_next_run(self):
        """超时 / 5xx 不记账：那是服务端临时故障，下一轮还得再试。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            def fetch(url):
                if "good" in url:
                    raise requests.Timeout("slow")
                if "blocked" in url:
                    raise self._http_error(503)
                return "<title>发布说明 | xAI</title>"     # 取到页面，但没有英文原文

            spy, calls, ledger = self._ledger_case(fetch, tmp)
            crawler_llm_intel.backfill_archive_originals(tmp, spy, delay=0, ledger_path=ledger)
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertNotIn("https://x.ai/news/good", data, "超时不该被当成永久取不到")
            self.assertNotIn("https://x.ai/news/blocked", data, "5xx 是临时的")
            self.assertEqual(data["https://x.ai/news/chinese"], "none")

    def test_vendors_filter_bounds_the_batch(self):
        """`--only` 必须能圈定回填范围：字母序靠前的厂商吃光配额，后面的就永远轮不到。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            for name, marker in (("aardvark.md", "aa"), ("zebra.md", "zz")):
                (tmp / name).write_text(
                    "## 全部文章（共 1 篇）\n\n"
                    f"1. [文章 {marker}](https://x.ai/news/{marker})（2026-01-01）\n",
                    encoding="utf-8")
            seen: list[str] = []

            def fetch(url):
                seen.append(url)
                return f"<title>Post {url.rsplit('/', 1)[-1]} | xAI</title>"

            crawler_llm_intel.backfill_archive_originals(
                tmp, fetch, limit=10, delay=0, vendors={"zebra"})
            self.assertEqual(seen, ["https://x.ai/news/zz"], "只碰被圈定的那一家")
            text = (tmp / "zebra.md").read_text(encoding="utf-8")
            self.assertIn("<!--orig:Post zz-->", text)
            self.assertNotIn("<!--orig:", (tmp / "aardvark.md").read_text(encoding="utf-8"),
                             "没被圈定的厂商不得改动")

            seen.clear()
            crawler_llm_intel.backfill_archive_originals(tmp, fetch, limit=10, delay=0)
            self.assertEqual(seen, ["https://x.ai/news/aa"], "不传 vendors = 全部处理")

    def test_rate_limit_is_not_a_verdict(self):
        """429 / 408 / 425 是「慢点再来」，不能当成「这页没有原文」永久烧进台账。

        实测踩过：两轮并发打 huggingface 触发限流，335 条链接被记成 `http-429`，
        此后永远不再尝试——一次我自己的操作失误就把整家厂商的原文恢复判了死刑。
        """
        for code in (429, 408, 425, 500, 503):
            exc = self._http_error(code)
            self.assertEqual(crawler_llm_intel._failure_tag(exc), "",
                             f"{code} 属于可重试，不该记账")
        for code in (403, 404, 410):
            self.assertEqual(crawler_llm_intel._failure_tag(self._http_error(code)),
                             f"http-{code}", f"{code} 是站方的稳定答复，应当记账")

    def test_shared_shell_title_is_not_written(self):
        """SPA 外壳页把站点名当 <title> 交回来（实测小米 MiMo 15 条同一个
        `Xiaomi MiMo Home`）：同一份原文挂到第二条**不同的非锚点 URL** 上就是假原文。

        锚点行不参与这条判据——「锚点 + 直链」共用同一原文是同一篇文章的两个入口
        （xai_grok / anthropic 各有一批那样的真重复），一刀切会误删合法原文。
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "v.md").write_text(
                "## 全部文章（共 4 篇）\n\n"
                "1. [第一篇的中文标题](https://mimo.mi.com/news/a)（2026-01-01）\n"
                "2. [第二篇的中文标题](https://mimo.mi.com/news/b)（2026-01-02）\n"
                "3. [真正有标题的一篇](https://mimo.mi.com/news/c)（2026-01-03）\n"
                "4. [同一篇的锚点入口](https://mimo.mi.com/news#d-2026-01-03-9)"
                "（2026-01-03）\n",
                encoding="utf-8")
            ledger = tmp / crawler_llm_intel.BACKFILL_LEDGER_NAME

            def fetch(url):
                if "/news/c" in url:
                    return "<title>MiMo-V2 launches | Xiaomi</title>"
                return "<title>Xiaomi MiMo Home</title>"

            visited, filled, recorded = crawler_llm_intel.backfill_archive_originals(
                tmp, fetch, delay=0, ledger_path=ledger)
            text = (tmp / "v.md").read_text(encoding="utf-8")
            self.assertEqual(filled, 1, "只有第一条能写；第二条共用同一站点名，被判假原文")
            self.assertIn("<!--orig:MiMo-V2 launches-->", text)
            self.assertNotIn("Xiaomi MiMo Home", text)
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertEqual(data["https://mimo.mi.com/news/a"], "shell",
                             "共用外壳标题的两条都不写、都记账（第一条也不能幸免）")
            self.assertEqual(data["https://mimo.mi.com/news/b"], "shell")
            self.assertNotIn("https://mimo.mi.com/news/c", data, "真拿到原文的那条不记账")

    def test_ledger_flushes_during_the_run_not_only_at_the_end(self):
        """中断的一轮也必须留住已判过的账，否则几百个请求全白打。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            rows = "\n".join(
                f"{i}. [文章 {i}](https://x.ai/news/p{i})（2026-01-01）" for i in range(1, 91))
            (tmp / "v.md").write_text(f"## 全部文章（共 90 篇）\n\n{rows}\n", encoding="utf-8")
            ledger = tmp / crawler_llm_intel.BACKFILL_LEDGER_NAME
            seen: list[str] = []
            interrupt_at = 2 * crawler_llm_intel.LEDGER_FLUSH_EVERY + 10

            def fetch(url):
                if len(seen) >= interrupt_at:
                    raise KeyboardInterrupt("巡检被取消")
                seen.append(url)
                return "<title>发布说明 | xAI</title>"      # 每条都判为 none

            with self.assertRaises(KeyboardInterrupt):
                crawler_llm_intel.backfill_archive_originals(
                    tmp, fetch, limit=200, delay=0, ledger_path=ledger)
            self.assertEqual(len(seen), interrupt_at, "夹具前提：确实在跑完前被打断")
            self.assertTrue(ledger.exists(), "中途被中断也要有落盘，不能只在结尾写一次")
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertGreaterEqual(len(data), crawler_llm_intel.LEDGER_FLUSH_EVERY,
                                    "已判过的账必须已写入")
            self.assertLess(len(data), len(seen), "只该留住已 flush 的批次，没 flush 的随中断丢掉")

    def test_clearing_the_ledger_resumes_the_retry(self):
        """台账是缓存不是判决：删掉文件就重新尝试（站点日后改版能取到原文）。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            spy, _calls, ledger = self._ledger_case(
                lambda u: "<title>发布说明 | xAI</title>", tmp)
            crawler_llm_intel.backfill_archive_originals(tmp, spy, delay=0, ledger_path=ledger)
            self.assertEqual(json.loads(ledger.read_text(encoding="utf-8"))[
                "https://x.ai/news/good"], "none")

            def fetch_ok(url):
                if url.endswith("/good"):
                    return "<title>Grok 4.7 is here | xAI</title>"
                return "<title>发布说明 | xAI</title>"
            fixed_calls: list[str] = []
            v, f, r = crawler_llm_intel.backfill_archive_originals(
                tmp, lambda u: (fixed_calls.append(u), fetch_ok(u))[1],
                delay=0, ledger_path=None)     # 无台账 = 每次都试
            self.assertEqual(f, 1, "站点改版给出英文标题后应能补上")
            self.assertIn("<!--orig:Grok 4.7 is here-->",
                          (tmp / "v.md").read_text(encoding="utf-8"))


class TestIntelChangelogAndStaleReview(unittest.TestCase):
    """情报变更日志的追加/置顶/裁剪，与例行复查的超期判定。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _entry(self, vid="vendor_a", brand="Vendor A", summary="额度翻倍",
               diffs=(("free_quota", "旧额度", "新额度"),)):
        return {"vendor_id": vid, "brand": brand, "summary": summary,
                "diffs": list(diffs)}

    def test_fmt_compacts_without_losing_differences_after_legacy_limit(self):
        self.assertEqual(crawler_llm_intel._changelog_fmt(None), "（原无此项）")
        self.assertEqual(crawler_llm_intel._changelog_fmt(["a", "b"]), "a、b")
        shared = "字" * 400
        before = crawler_llm_intel._changelog_fmt(shared + "\n5 折")
        after = crawler_llm_intel._changelog_fmt(shared + "\n7 折")
        self.assertEqual(before, shared + " 5 折")
        self.assertEqual(after, shared + " 7 折")

    def test_append_keeps_field_arrows_distinct_from_the_diff_separator(self):
        path = self.root / crawler_llm_intel.CHANGELOG_MD
        entry = self._entry(diffs=(("free_models", "文字 → 图片", "文字 → 视频"),))
        crawler_llm_intel.append_intel_changelog(path, "2026-09-25", [entry])
        stored = crawler_llm_intel.parse_intel_changelog(path.read_text(encoding="utf-8"))
        self.assertEqual(stored[0]["diffs"],
                         [("free_models", "文字\u00a0→\u00a0图片 → 文字\u00a0→\u00a0视频")])

    def test_append_creates_then_merges_same_day_and_prepends_new_day(self):
        p = self.root / crawler_llm_intel.CHANGELOG_MD
        crawler_llm_intel.append_intel_changelog(p, "2026-09-25", [self._entry()])
        crawler_llm_intel.append_intel_changelog(p, "2026-09-25", [
            self._entry(vid="vendor_b", brand="Vendor B", summary="下线旧模型",
                        diffs=[("free_models", "a、b", "a")])])
        content = p.read_text(encoding="utf-8")
        self.assertEqual(content.count("## 2026-09-25"), 1, "同日必须并入一个日块")
        self.assertIn("`free_models`：a、b → a", content)
        crawler_llm_intel.append_intel_changelog(p, "2026-09-26", [
            self._entry(vid="vendor_c", brand="Vendor C", summary="新活动")])
        content = p.read_text(encoding="utf-8")
        self.assertLess(content.find("## 2026-09-26"), content.find("## 2026-09-25"),
                        "新日块置顶（最新在前）")

    def test_append_trims_oldest_days_over_budget(self):
        p = self.root / crawler_llm_intel.CHANGELOG_MD
        for d in range(1, 13):
            crawler_llm_intel.append_intel_changelog(
                p, f"2026-08-{d:02d}",
                [self._entry(vid=f"v{i}", brand=f"V{i}") for i in range(20)])
        content = p.read_text(encoding="utf-8")
        n_vendors = content.count("### ")
        self.assertLessEqual(n_vendors, crawler_llm_intel.CHANGELOG_MAX_VENDORS)
        self.assertNotIn("## 2026-08-01", content, "超预算的最旧日块应整块裁掉")
        self.assertIn("## 2026-08-12", content)

    def test_stale_vendors_orders_oldest_first_and_covers_never_reviewed(self):
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.reviews = {"a": "2026-08-01", "b": "2026-09-20", "c": "2026-09-01"}
        stale = snaps.stale_vendors(["a", "b", "c", "d"], days=45, today="2026-09-25")
        # cutoff = 2026-08-11：b/c 未超期；a 超期；d 从未核查（视为最久）
        self.assertEqual(stale, ["d", "a"])

    def test_mark_reviewed_persists_in_save(self):
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.mark_reviewed("a", when="2026-09-25")
        snaps.save({"a"}, full_run=True)
        reloaded = crawler_llm_intel.SnapshotState(self.root)
        self.assertEqual(reloaded.reviews.get("a"), "2026-09-25")

    def test_legacy_state_without_reviews_loads(self):
        (self.root / crawler_llm_intel.SNAPSHOT_STATE).write_text(
            json.dumps({"sources": {"a|x|u": {"sha256": "h"}}}), encoding="utf-8")
        snaps = crawler_llm_intel.SnapshotState(self.root)
        self.assertEqual(snaps.reviews, {})
        self.assertIn("a|x|u", snaps.entries)


class TestMdChangelogExtraction(unittest.TestCase):
    """Mintlify `.md` 变更日志抽取（groq console changelog.md 实测格式）。"""

    MD = """---
description: Track the latest updates.
title: Changelog - GroqDocs
---

# Changelog

[RSS](https://github.com/groq/groq-changelog/commits/main.atom)[Get Email Updates](https://groq.com/x)

---

Apr 18

### Added[MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)](#minimax-m25)

`minimaxai/minimax-m2.5` and `qwen/qwen3-vl-32b-instruct` are now available.

### Changed[Python SDK v1.2.0](#python-sdk-v120)

Details here.

---

Dec 1, 2025

### Added[MCP Connectors (Beta)](#mcp-connectors-beta)

Some text.

#### NotADate[Kept only if heading level varies](#x)
"""

    def _page(self, raw):
        return crawler_llm_intel.PageResult(
            url="https://console.groq.com/docs/changelog.md",
            stype="changelog", ok=True, raw=raw)

    def test_entries_titles_anchors_dates(self):
        arts = crawler_llm_intel.extract_md_changelog(
            self.MD, "https://console.groq.com/docs/changelog.md", today="2026-09-26")
        titles = [a.title for a in arts]
        self.assertIn("MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)", titles)
        self.assertIn("MCP Connectors (Beta)", titles)
        got = {a.title: a for a in arts}
        # 无年份的 `Apr 18` → 今年（不晚于今天）
        self.assertEqual(got["MiniMax M2.5 and Qwen3-VL 32B Instruct (Enterprise)"].date,
                         "2026-04-18")
        self.assertEqual(got["MCP Connectors (Beta)"].date, "2025-12-01")
        self.assertTrue(got["MCP Connectors (Beta)"].url.endswith("#mcp-connectors-beta"))
        # 分类前缀（Added/Changed）不得留在标题里
        self.assertTrue(all(not t.startswith(("Added", "Changed")) for t in titles))

    def test_too_few_entries_not_trusted(self):
        md = "# Changelog\n\n---\n\nApr 18\n\n### Added[Solo Item](#solo)\n"
        self.assertEqual(crawler_llm_intel.extract_articles_from_page(self._page(md), max_items=100), [])

    def test_html_page_skips_md_branch(self):
        html = "<html><body><h2>2026-01-01</h2></body></html>"
        page = crawler_llm_intel.PageResult(url="https://x.com/blog", stype="blog", ok=True, raw=html)
        arts = crawler_llm_intel.extract_articles_from_page(page)
        self.assertTrue(all(a.url.startswith("http") for a in arts))


class TestRebuildOnly(unittest.TestCase):
    """--rebuild-only：不触网，从磁盘产物重建动态类产物。

    场景固化：开发者改了 llm-news/*.md 里的归档标题，本地一条命令刷新
    RSS/索引/总表，不必等 CI、也不用手工对齐产物 diff。
    """

    YAML = """
vendors:
  - id: vendor_a
    brand: Vendor A
    homepage: https://a.com
    products: []
  - id: vendor_b
    brand: Vendor B
    homepage: https://b.com
    products: []
sources:
  - vendor_id: vendor_a
    type: blog
    url: https://a.com/blog
  - vendor_id: vendor_a
    type: pricing
    url: https://a.com/pricing
  - vendor_id: vendor_b
    type: feed
    url: https://b.com/rss.xml
"""

    NEWS_MD = """# 动态总览

### Vendor A (vendor_a)
- 页面：[官方博客](https://a.com/blog)
  - 📡 RSS/Atom：https://a.com/blog/rss.xml
- 📰 **最新文章**（官方源抓取于 2026-09-25，标题自动汉化）：
  1. [甲文章标题](https://a.com/1)（2026-09-01）
  - 📄 完整文章归档（共 1 篇）：[vendor_a.md](llm-news/vendor_a.md)

### Vendor B (vendor_b)
- 📡 [RSS/Atom 订阅源](https://b.com/rss.xml)：`https://b.com/feed`
- 📰 **最新文章**（官方源抓取于 2026-09-25，标题自动汉化）：
  1. [乙条目标题](https://b.com/1)（2026-09-02）

---
共整理 2 个厂商的动态入口
"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.root
        (self.root / "llm-news").mkdir()
        (self.root / "intel.yaml").write_text(self.YAML, encoding="utf-8")
        (self.root / "news.md").write_text(self.NEWS_MD, encoding="utf-8")
        (self.root / "llm-news" / "vendor_a.md").write_text(
            "# Vendor A 文章归档\n\n## 全部文章（共 1 篇）\n\n"
            "1. [甲文章标题](https://a.com/1)（2026-09-01）\n", encoding="utf-8")
        (self.root / "llm-news" / "vendor_b.md").write_text(
            "# Vendor B 文章归档\n\n## 全部文章（共 1 篇）\n\n"
            "1. [乙条目标题](https://b.com/1)（2026-09-02）\n", encoding="utf-8")

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        self.temp_dir.cleanup()

    def test_parse_page_states_recovers_feeds_and_flags(self):
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        a = states["vendor_a"]
        self.assertEqual(a[0]["url"], "https://a.com/blog")
        self.assertEqual(a[0]["feeds"], ["https://a.com/blog/rss.xml"])
        self.assertTrue(a[0]["ok"])
        b = states["vendor_b"]
        self.assertEqual(b[0]["url"], "https://b.com/rss.xml")
        self.assertEqual(b[0]["final_url"], "https://b.com/feed")

    def test_rebuild_intel_uses_yaml_stype_and_archives(self):
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news")
        self.assertEqual([v.vendor_id for v in intel_list], ["vendor_a", "vendor_b"])
        va = intel_list[0]
        # stype 来自 yaml（非反查 label），feed 检测状态来自产物
        self.assertEqual(va.news_pages[0].stype, "blog")
        self.assertEqual(va.news_pages[0].feeds, ["https://a.com/blog/rss.xml"])
        self.assertEqual([a.url for a in va.all_news_articles], ["https://a.com/1"])
        self.assertEqual(va.news_articles[0].title, "甲文章标题")
        # feed 型源重建后仍被判为原生源厂商
        self.assertIn("vendor_b", crawler_llm_intel._native_feed_vendors(intel_list))

    def test_rebuild_skips_yaml_removed_pages(self):
        """产物里残留、yaml 已删除的入口不得被重建复活。"""
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        sources = [s for s in sources if s["url"] != "https://a.com/blog"]
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news")
        va = next(v for v in intel_list if v.vendor_id == "vendor_a")
        self.assertEqual(va.news_pages, [])

    def test_rebuild_attaches_original_titles(self):
        """英文原文从 articles.json 回填到 art.title，中文归档标题落成 zh_title。

        归档 .md 只有中文显示标题；没有回填的话，RSS 的「原文标题」与索引
        第 5 列会在 rebuild 后静默丢失。
        """
        feeds = self.root / "docs" / "feeds"
        feeds.mkdir(parents=True)
        (feeds / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 1,
            "articles": [["甲文章标题", "https://a.com/1", "vendor_a",
                          "2026-09-01", "Original English Headline"]],
        }, ensure_ascii=False), encoding="utf-8")
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        orig = crawler_llm_intel.load_original_titles(feeds / "articles.json")
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news", orig)
        art = intel_list[0].all_news_articles[0]
        self.assertEqual(art.zh_title, "甲文章标题")
        self.assertEqual(art.title, "Original English Headline")

    def test_rebuild_keeps_frozen_translation_on_new_style_rows(self):
        """带 `<!--orig:-->` 的行：冻结译文必须原样带过，不许被原文覆盖。

        这条是被一次 CI 红钉出来的：huggingface 的 `Nemotron-Personas-Japan` 归档显示
        `…主权人工智能的综合数据集`，而索引被重建成了原文 `…ソブリン AI のための合成データセット`。
        原因是重建那步见 `a.title` 含汉字（日文里也有汉字）就用它盖掉 `zh_title`，把
        好不容易冻住的译文换了回去 —— 归档是源、索引是视图，视图一漂 G1/G2 当场对不上。
        自愈只该发生在旧式行（title 与 zh_title 同为冻结中文）上。
        """
        arch = self.root / "llm-news" / "vendor_a.md"
        arch.write_text(
            "# Vendor A 文章归档\n\n"
            "## 全部文章（共 1 篇）\n\n"
            "1. [主权 AI 综合数据集](https://a.com/ja)（2025-09-26） "
            "<!--orig:Nemotron のための合成データセット-->\n", encoding="utf-8")
        feeds = self.root / "docs" / "feeds"
        feeds.mkdir(parents=True)
        (feeds / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 1,
            "articles": [["主权 AI のための合成データセット", "https://a.com/ja",
                          "vendor_a", "2025-09-26", "主权 AI のための合成データセット"]],
        }, ensure_ascii=False), encoding="utf-8")
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        orig = crawler_llm_intel.load_original_titles(feeds / "articles.json")
        art = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news", orig
        )[0].all_news_articles[0]
        self.assertEqual(art.zh_title, "主权 AI 综合数据集",
                         "已冻结的译文不许在重建时被原文覆盖")
        self.assertEqual(art.title, "Nemotron のための合成データセット")

    def test_rebuild_still_self_heals_legacy_rows(self):
        """旧式行（无 orig 注释、title 与 zh_title 同为冻结中文）仍要借原文自愈。"""
        arch = self.root / "llm-news" / "vendor_a.md"
        arch.write_text(
            "# Vendor A 文章归档\n\n"
            "## 全部文章（共 1 篇）\n\n"
            "1. [克劳德的提示缓存全面升级](https://a.com/legacy)（2026-09-02）\n",
            encoding="utf-8")
        feeds = self.root / "docs" / "feeds"
        feeds.mkdir(parents=True)
        (feeds / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 1,
            "articles": [["克劳德的提示缓存全面升级", "https://a.com/legacy", "vendor_a",
                          "2026-09-02", "Claude prompt caching upgrade"]],
        }, ensure_ascii=False), encoding="utf-8")
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        orig = crawler_llm_intel.load_original_titles(feeds / "articles.json")
        art = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news", orig
        )[0].all_news_articles[0]
        self.assertEqual(art.zh_title, "Claude的提示缓存全面升级",
                         "旧式行的音译仍要借英文原文自愈")
        self.assertEqual(art.title, "Claude prompt caching upgrade")

    def test_snapshot_original_titles_are_decoded_before_reuse(self):
        """上一版 articles.json 里的 HTML 实体要先还原，否则每轮自我复制。

        `&amp;` 曾在解码之前被写进索引；不做这步，长列表回填会把它当「另一个标题」
        重新冻进归档注释与 JSON（实测 longcat 的 `&amp;`、腾讯混元的 `&nbsp;`
        就这样在产物里活了每一轮），而还原后与显示标题相等说明它根本不是原文。
        """
        rows = {
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 2,
            "articles": [
                ["发布 & 计费服务", "https://a.com/ent", "vendor_a", "2026-06-30",
                 "发布 &amp; 计费服务"],
                ["Cost & speed", "https://a.com/real", "vendor_a", "2026-06-01",
                 "Cost &amp; speed report"],
            ],
        }
        feeds = self.root / "docs" / "feeds"
        feeds.mkdir(parents=True)
        (feeds / "articles.json").write_text(json.dumps(rows, ensure_ascii=False),
                                             encoding="utf-8")
        orig = crawler_llm_intel.load_original_titles(feeds / "articles.json")
        self.assertNotIn(("vendor_a", "https://a.com/ent"), orig,
                         "实体形态与显示标题同串，不该再当原文回填")
        self.assertEqual(orig[("vendor_a", "https://a.com/real")], "Cost & speed report",
                         "真原文里的实体要还原成 &")

    def test_rebuild_matches_md_endpoint_switch(self):
        """换源到 `.md` 端点（groq 实测）：产物记旧 URL，归一后缀仍能富化检测到的 feed。"""
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        sources = [s for s in sources if s["url"] != "https://a.com/blog"]
        sources.append({"vendor_id": "vendor_a", "type": "blog", "url": "https://a.com/blog.md"})
        (self.root / "intel.yaml").write_text(
            self.YAML.replace(
                "  - vendor_id: vendor_a\n    type: blog\n    url: https://a.com/blog\n",
                "  - vendor_id: vendor_a\n    type: blog\n    url: https://a.com/blog.md\n"),
            encoding="utf-8")
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        states = crawler_llm_intel._parse_news_md_page_states(self.NEWS_MD)
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, states, self.root / "llm-news")
        va = next(v for v in intel_list if v.vendor_id == "vendor_a")
        self.assertEqual(va.news_pages[0].url, "https://a.com/blog.md")
        self.assertEqual(va.news_pages[0].feeds, ["https://a.com/blog/rss.xml"],
                         "切换 .md 端点后不得丢失已发现的原生 feed")

    def test_rebuild_includes_yaml_only_new_sources(self):
        """yaml 新增、产物里从没有过的源：首轮即按声明建页，不必等实抓补 feeds.md。"""
        vendors, sources = crawler_llm_intel.parse_yaml(self.root / "intel.yaml")
        sources.append({"vendor_id": "vendor_a", "type": "news", "url": "https://a.com/press"})
        grouped = crawler_llm_intel.group_sources_by_vendor(sources)
        intel_list = crawler_llm_intel.rebuild_intel_from_disk(
            vendors, grouped, {}, self.root / "llm-news")
        va = next(v for v in intel_list if v.vendor_id == "vendor_a")
        urls = [p.url for p in va.news_pages]
        self.assertEqual(urls, ["https://a.com/blog", "https://a.com/press"])

    def test_main_rebuild_only_touches_no_network(self):
        """端到端守卫：rebuild 全流程不得调用抓取 / 浏览器 / 翻译接口。"""
        with (
            mock.patch.object(crawler_llm_intel, "crawl_vendor",
                              side_effect=AssertionError("rebuild 不得抓取")),
            mock.patch.object(crawler_llm_intel, "BrowserSession",
                              side_effect=AssertionError("rebuild 不得开浏览器")),
            mock.patch.object(crawler_llm_intel, "translate_to_zh",
                              side_effect=AssertionError("归档中文标题不该触发翻译")),
        ):
            rc = crawler_llm_intel.main([
                "--rebuild-only", "--yaml", "intel.yaml", "--news-md", "news.md",
                "--news-opml", "news.opml"])
        self.assertEqual(rc, 0)
        xml = (self.root / "docs" / "feeds" / "llm-news-vendor_a.xml").read_text(
            encoding="utf-8")
        self.assertIn("甲文章标题", xml)
        index = json.loads((self.root / "docs" / "feeds" / "articles.json").read_text(
            encoding="utf-8"))
        self.assertEqual({r[2] for r in index["articles"]}, {"vendor_a", "vendor_b"})
        # 快照状态与 README 都不许被 rebuild 触碰
        self.assertFalse((self.root / "llm-intel-state.json").exists())
        self.assertFalse((self.root / "README.md").exists())

    def test_main_review_apply_skips_readme(self):
        """局部重验后重排视图时，不用部分厂商的情报覆盖全站 README。"""
        with (
            mock.patch.object(crawler_llm_intel, "apply_review_packets",
                              return_value={"vendor_a"}),
            mock.patch.object(crawler_llm_intel, "update_readme",
                              side_effect=AssertionError("局部重验不得渲染 README")),
        ):
            rc = crawler_llm_intel.main([
                "--review-apply", "--yaml", "intel.yaml", "--news-md", "news.md",
                "--news-opml", "news.opml"])
        self.assertEqual(rc, 0)
        self.assertFalse((self.root / "README.md").exists())

    def test_rebuild_only_keeps_every_vendor_in_quotas(self):
        """rebuild 的重建集只有「有动态归档的厂商」，一览必须仍是全集。

        2026-09 回归：quotas.json 跟着 intel_list 出，本地一次 rebuild 就把线上
        一览砍掉一半，Part 1 的几家国内平台和整条 Part 4 工具线静默消失。
        """
        # vendor_c 只有情报源：既没登记动态页，也没归档 → rebuild 不会重建它
        (self.root / "intel.yaml").write_text("""
vendors:
  - id: vendor_a
    brand: Vendor A
    homepage: https://a.com
    products: []
  - id: vendor_b
    brand: Vendor B
    homepage: https://b.com
    products: []
  - id: vendor_c
    brand: Vendor C
    homepage: https://c.com
    products: []
sources:
  - vendor_id: vendor_a
    type: blog
    url: https://a.com/blog
  - vendor_id: vendor_a
    type: pricing
    url: https://a.com/pricing
  - vendor_id: vendor_b
    type: feed
    url: https://b.com/rss.xml
  - vendor_id: vendor_c
    type: pricing
    url: https://c.com/pricing
""", encoding="utf-8")
        with mock.patch.object(crawler_llm_intel, "crawl_vendor",
                               side_effect=AssertionError("rebuild 不得抓取")):
            crawler_llm_intel.main(["--rebuild-only", "--yaml", "intel.yaml",
                                    "--news-md", "news.md", "--news-opml", "news.opml"])
        feeds = self.root / "docs" / "feeds"
        payload = json.loads((feeds / "quotas.json").read_text(encoding="utf-8"))
        indexed = json.loads((feeds / "articles.json").read_text(encoding="utf-8"))
        self.assertEqual({r[2] for r in indexed["articles"]}, {"vendor_a", "vendor_b"},
                         "夹具前提：动态类产物确实只重建出两家")
        self.assertEqual([r["id"] for r in payload["vendors"]],
                         ["vendor_a", "vendor_b", "vendor_c"],
                         "一览不得因为少重建一家而缩水")
        self.assertEqual([r["rank"] for r in payload["vendors"]], [1, 2, 3],
                         "rank 连续，档案锚点才不会串号")

    def test_rebuild_only_rejects_only_and_no_news(self):
        rc = crawler_llm_intel.main(["--rebuild-only", "--no-news",
                                     "--yaml", "intel.yaml"])
        self.assertEqual(rc, 2)


class TestNewsSectionCountConsistency(unittest.TestCase):
    """总表「共 N 篇」必须取自**归档合并后**的全量列表，而不是本次抓取结果。

    归档刻意保留页面已不再链接的历史文章（永不丢失），所以合并后的数量常大于本次
    抓取数。main() 里若把 render_news_section 排在 write_news_archives 之前，总表
    就会用合并前的计数，比归档文件少 —— 排查当时线上实测 anthropic 52/54、ppio 51/55、
    cohere 28/29、moonshot_kimi 14/15。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        # 隔离网络：标题汉化在测试里恒等返回
        self._orig_translate = crawler_llm_intel.translate_to_zh
        crawler_llm_intel.translate_to_zh = lambda text: text

    def tearDown(self):
        crawler_llm_intel.translate_to_zh = self._orig_translate
        self.temp_dir.cleanup()

    @staticmethod
    def _vendor():
        vendor = crawler_llm_intel.VendorIntel(
            vendor_id="cohere", brand="Cohere", homepage="https://cohere.com", products=[]
        )
        vendor.news_pages = [crawler_llm_intel.PageResult(
            url="https://cohere.com/blog", stype="blog", ok=True)]
        # 本次只抓到 1 篇（模拟页面改版后旧文章不再出现在列表里）
        vendor.news_articles = [crawler_llm_intel.Article(
            title="New post", url="https://cohere.com/blog/new", date="2026-09-01")]
        vendor.all_news_articles = list(vendor.news_articles)
        return vendor

    def test_section_count_matches_archive_after_merge(self):
        rows = ["1. [新文章](https://cohere.com/blog/new)（2026-09-01）"]
        for i in range(1, 6):  # 5 篇历史文章，页面已不再链接
            rows.append(f"{i + 1}. [旧文章{i}](https://cohere.com/blog/old-{i})（2025-0{i}-01）")
        (self.news_dir / "cohere.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

        vendor = self._vendor()
        # main() 中的正确顺序：先合并归档（回写 intel.all_news_articles），再渲染总表
        crawler_llm_intel.write_news_archives(self.news_dir, [vendor], clean_removed=True)
        section = crawler_llm_intel.render_news_section([vendor])

        arch = (self.news_dir / "cohere.md").read_text(encoding="utf-8")
        self.assertIn("共 6 篇", arch, "归档应保留 1 篇新抓取 + 5 篇历史")
        self.assertIn("完整文章归档（共 6 篇）", section,
                      "总表计数必须与归档文件一致（先合并归档、再渲染总表）")

    def test_main_merges_archives_before_rendering_section(self):
        """归档合并必须排在总表渲染之前 —— 跨 `main` 与 `render_outputs` 两个函数成立。

        用 AST 取调用行号，而不是匹配源码文本 —— 文本匹配会因为一次格式化（把调用
        折成多行）就误报，而那次改动与它要守的顺序毫无关系（实测踩过）。

        产出层抽进 `render_outputs` 之后，`render_news_section` 不再出现在 main 里；
        不变量本身没变（总表计数只能取合并后的列表），所以要断言三件事：
        ① main 先调 `write_news_archives` 再调 `render_outputs`；
        ② 真正渲染总表的 `render_news_section` 在 `render_outputs` 内部被调用；
        ③ 它确实是以实参身份喂给 `update_news_md` 的（嵌套关系，不是行号先后 ——
          按行号断言会得出反的结论，`update_news_md` 的调用节点行号比它的实参更靠前）。
        """
        tree = ast.parse(Path(crawler_llm_intel.__file__).read_text(encoding="utf-8"))

        def call_names(fn_name):
            fn = next(n for n in tree.body
                      if isinstance(n, ast.FunctionDef) and n.name == fn_name)
            out = []
            for node in ast.walk(fn):
                if isinstance(node, ast.Call):
                    f = node.func
                    out.append((node.lineno, f.id if isinstance(f, ast.Name)
                                else getattr(f, "attr", "")))
            return out

        main_calls = call_names("main")
        render_calls = call_names("render_outputs")
        write_lines = [ln for ln, name in main_calls if name == "write_news_archives"]
        render_out = [ln for ln, name in main_calls if name == "render_outputs"]
        self.assertTrue(write_lines, "main 必须调用 write_news_archives")
        self.assertTrue(render_out, "main 必须调用 render_outputs")
        self.assertLess(max(write_lines), min(render_out),
                        "write_news_archives 必须排在 render_outputs 之前，"
                        "否则总表「共 N 篇」会用合并前计数、比归档少")
        section = [ln for ln, name in render_calls if name == "render_news_section"]
        md = [ln for ln, name in render_calls if name == "update_news_md"]
        self.assertTrue(section, "总表渲染应在 render_outputs 里（产出层唯一入口）")
        self.assertTrue(md, "render_outputs 必须写 llm-news-feeds.md")
        # 结构判据：render_news_section 必须出现在某个 update_news_md 调用的实参里
        md_nodes = [n for n in ast.walk(
                        next(f for f in tree.body if isinstance(f, ast.FunctionDef)
                             and f.name == "render_outputs"))
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                    and n.func.id == "update_news_md"]
        self.assertTrue(md_nodes, "render_outputs 里要有 update_news_md 调用")
        nested = any(isinstance(a, ast.Call) and isinstance(a.func, ast.Name)
                     and a.func.id == "render_news_section"
                     for c in md_nodes for a in c.args)
        self.assertTrue(nested,
                        "render_news_section 必须作为 update_news_md 的实参（先算内容再写盘）")


    def test_committed_news_md_counts_match_archives(self):
        """守卫已提交的产物：总表每个「共 N 篇」都必须等于对应归档文件里的篇数。

        纯文件读取、不联网，因此能作为 CI 里最后一道一致性闸门。
        """
        root = Path(crawler_llm_intel.__file__).resolve().parent
        md = (root / "llm-news-feeds.md").read_text(encoding="utf-8")
        link_re = re.compile(r"完整文章归档（共 (\d+) 篇）：\[([\w\-]+)\.md\]")
        checked = 0
        for md_count, vendor_id in link_re.findall(md):
            arch = root / "llm-news" / f"{vendor_id}.md"
            self.assertTrue(arch.exists(), f"总表链接了不存在的归档 {arch.name}")
            m = re.search(r"共 (\d+) 篇", arch.read_text(encoding="utf-8"))
            self.assertIsNotNone(m, f"{arch.name} 缺少「共 N 篇」标题")
            self.assertEqual(
                int(md_count), int(m.group(1)),
                f"{vendor_id}：总表写「共 {md_count} 篇」，归档实际「共 {m.group(1)} 篇」"
                "（归档合并必须发生在总表渲染之前）")
            checked += 1
        self.assertGreater(checked, 5, "至少应校验到 5 个厂商的归档计数，疑似正则失配")


class TestDeclaredSourceLanguage(unittest.TestCase):
    """动态源的**语言是声明**，不是事后判断：它决定发什么 Accept-Language、出不出英文镜像。"""

    TABLE = {"openai.com/news": "zh", "groq.com": "en",
             "minimax.io/blog": "en", "minimax.cn/blog": "zh"}

    def test_declared_chinese_source_has_no_chinese_in_original_slot(self):
        """源声明中文 → 原文槽里不许装着中文（那等于给中文文章编了个英文原文）。

        回归的是 21 行：`translator=agent` 的中文稿同时躺在 `.en.md`（原文槽）与
        `.md`，两份内容逐字相同，ledger 还记着 `src_lang=en`。对中文源来说那是
        「原文」，对读者却是同一篇中文被展示两遍。
        """
        repo = Path(__file__).resolve().parent
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        entries = json.loads((repo / "docs/feeds/bodies.json").read_text(encoding="utf-8"))["bodies"]
        f = {k: i for i, k in enumerate(idx["fields"])}
        langs = crawler_llm_intel.news_lang_table(repo / "llm-intel.yaml")
        bad = []
        for row in idx["articles"]:
            v, s, url = row[f["vendor"]], row[f["slug"]], row[f["url"]]
            rec = entries.get(ft.bodies_key(v, url)) or {}
            rel = rec.get("en_path")
            if not rel or not (repo / rel).is_file():
                continue
            body = (ft.read_body_doc(repo / rel)[1] or "").strip()
            if len(body) < 40:
                continue
            # 判据与写入器同一个函数：两条路各设一个中文占比阈值，边界上必然互相打架
            if ft.detect_source_lang(body) != "zh":
                continue
            declared = (langs.get(crawler_llm_intel._lang_match_key(url))
                        or crawler_llm_intel.declared_source_lang(url, langs))
            if declared == "zh":
                bad.append(f"{v}/{s}")
        self.assertEqual(bad, [], "这些行的源声明为中文，原文槽里却装着中文正文：%s" % bad[:8])

    def test_every_shipped_news_source_declares_a_language(self):
        root = Path(__file__).resolve().parent
        data = yaml.safe_load((root / "llm-intel.yaml").read_text(encoding="utf-8"))
        news = [s for s in data["sources"]
                if (s.get("type") or "") in crawler_llm_intel.NEWS_TYPES]
        bad = [s["vendor_id"] for s in news if (s.get("lang") or "") not in ("en", "zh")]
        self.assertEqual(bad, [], "这些动态源没声明 lang：%s" % bad[:6])
        self.assertGreater(len(news), 40, "源清单不该空到认不出语言")

    def test_declaration_beats_title_shape_and_body_state(self):
        """中文源就算标题全是英文、正文也留着英文，也不出英文镜像。"""
        art = crawler_llm_intel.Article(title="GLM-5.3 Flash Now Available",
                                        url="https://openai.com/index/some-post")
        table = {"openai.com/index": "zh", "openai.com/news": "zh"}
        self.assertFalse(crawler_llm_intel._english_eligible(art, {}, "openai", table),
                         "旧判据（标题含 ≥4 拉丁 / en_status=ok）会把这条塞进英文镜像")
        en = crawler_llm_intel.Article(title="New model release",
                                       url="https://console.groq.com/docs/changelog")
        self.assertTrue(crawler_llm_intel._english_eligible(en, {}, "groq",
                                                            {"console.groq.com": "en"}))

    def test_host_level_fallback_only_when_unambiguous(self):
        """同 host 上声明了两种语言时，路径匹配不上就不给语言 —— 宁缺不猜。"""
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://groq.com/blog/post-1", {"groq.com": "en"}), "en")
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://example.com/other", {"example.com/a": "en", "example.com/b": "zh"}), "",
            "同 host 两种语言、路径又匹配不上时不能任选一种")

    def test_mixed_language_vendor_is_legal(self):
        """一家厂商同时有中英文动态源是正常配置，两种语言都要留住。"""
        srcs = [{"vendor_id": "vmix", "type": "blog", "url": "https://vmix.io/blog", "lang": "en"},
                {"vendor_id": "vmix", "type": "updates", "url": "https://vmix.cn/news", "lang": "zh"}]
        table = crawler_llm_intel.news_source_langs(srcs)
        self.assertEqual(table, {"vmix.io/blog": "en", "vmix.cn/news": "zh"},
                         "不许因为『一家只能一种语言』把声明丢掉")
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://vmix.cn/news/release-1", table), "zh")
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://vmix.io/blog/post", table), "en")

    def test_browser_fallback_uses_declared_language(self):
        """浏览器兜底通路也要按源声明发语言头，不许跟 requests 通路各说各话。"""
        seen = {}

        class _Page:
            def set_extra_http_headers(self, headers):
                seen.update(headers)

        bs = crawler_llm_intel.BrowserSession(enabled=False)
        bs._page = _Page()
        bs._ensure = lambda: False        # 不真起浏览器，只验头是否在 goto 前被覆盖
        bs.render("https://openai.com/zh-Hans-CN/news/", lang="zh")
        self.assertEqual(seen, {}, "_ensure 失败时不该碰页面")

        bs._ensure = lambda: True
        bs._render_once = lambda url: ("<html></html>", url, 200)
        bs.render("https://openai.com/zh-Hans-CN/news/", lang="zh")
        self.assertTrue(seen.get("Accept-Language", "").startswith("zh"), seen)
        seen.clear()
        bs.render("https://console.groq.com/docs/changelog", lang="en")
        self.assertTrue(seen.get("Accept-Language", "").startswith("en"),
                        "英文源走浏览器兜底也必须发英文优先头")

    def test_fetch_sends_declared_language(self):
        """抓源时按声明发 Accept-Language：en 源不许拿中文头去抓。"""
        seen = {}

        class _Resp:
            status_code = 200
            url = "https://groq.com/docs"
            text = "<html><body>" + ("English prose here. " * 40) + "</body></html>"
            content = text.encode()
            headers = {"Content-Type": "text/html"}

            def raise_for_status(self):
                pass

        class _Session:
            headers = {}

            def get(self, url, timeout=None, allow_redirects=True, headers=None):
                seen["al"] = (headers or {}).get("Accept-Language", "")
                return _Resp()

        crawler_llm_intel._fetch_with_requests(_Session(), "https://groq.com/docs",
                                               "changelog", (5.0, 5.0), 0, lang="en")
        self.assertTrue(seen["al"].startswith("en"), "en 源必须发 en 优先头：%s" % seen["al"])
        crawler_llm_intel._fetch_with_requests(_Session(), "https://groq.com/docs",
                                               "changelog", (5.0, 5.0), 0, lang="zh")
        self.assertTrue(seen["al"].startswith("zh"), "zh 源发中文头：%s" % seen["al"])
        crawler_llm_intel._fetch_with_requests(_Session(), "https://groq.com/docs",
                                               "changelog", (5.0, 5.0), 0)
        self.assertEqual(seen["al"], "", "没声明就不该覆盖会话默认头")

    def test_locale_cookie_table_and_lookup(self):
        """`locale_cookie` 与 `lang` 同表同键：只有动态源声明的才收，查找按 host+首段。"""
        srcs = [{"vendor_id": "v", "type": "updates", "locale_cookie": "FD_LOCALE=cn",
                 "url": "https://docs.v.cn/docs/release-notes/overview"},
                # 情报页（非 NEWS_TYPES）声明了也不收 —— 它不进动态源的语言通路
                {"vendor_id": "v", "type": "pricing", "locale_cookie": "X=1",
                 "url": "https://docs.v.cn/pricing"},
                # 没 URL / 没声明的都不进表
                {"vendor_id": "v", "type": "blog", "url": "https://v.io/blog"},
                {"vendor_id": "v", "type": "blog", "locale_cookie": "  ",
                 "url": "https://v.io/news"}]
        table = crawler_llm_intel.news_source_locale_cookies(srcs)
        self.assertEqual(table, {"docs.v.cn/docs": "FD_LOCALE=cn"}, table)
        # 条目 URL 与源 URL 首段一致即可命中（锚点、深浅路径都不该影响语言）
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://docs.v.cn/docs/release-notes/overview#%E4%B8%AD%E6%96%87", table),
            "FD_LOCALE=cn")
        # locale cookie 是**站点级**的（一个 cookie 管全站语言），所以同 host 其它路径
        # 也照带 —— 与 `lang` 的「host 上只有一种声明才退到 host 级」同一条规则。
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://docs.v.cn/pricing", table), "FD_LOCALE=cn")
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://other.host/docs", table), "", "别的 host 不该被带上")
        self.assertEqual(crawler_llm_intel.declared_source_cookie("", table), "")

    def test_host_level_cookie_only_when_unambiguous(self):
        """同一个 host 上声明不一致时宁可返回空串，不猜语言。"""
        table = {"a.cn/docs": "FD_LOCALE=cn", "a.cn/blog": "OTHER=1"}
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://a.cn/docs/x", table), "FD_LOCALE=cn")
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://a.cn/other/path", table), "", "host 上有两种声明时不该挑一个")
        single = {"a.cn/docs": "FD_LOCALE=cn"}
        self.assertEqual(crawler_llm_intel.declared_source_cookie(
            "https://a.cn/somewhere/else", single), "FD_LOCALE=cn",
            "host 上只有一种声明时可以退到 host 级")

    def test_fetch_sends_declared_locale_cookie(self):
        """requests 通路：声明了就发 Cookie；与 lang 同时声明就两个都发；没声明不许带上。"""
        seen = {}

        class _Resp:
            status_code = 200
            url = "https://docs.sf.cn/docs/release-notes/overview"
            text = "<html><body>" + ("模型上下线与价格调整公告。 " * 40) + "</body></html>"
            content = text.encode()
            headers = {"Content-Type": "text/html"}

            def raise_for_status(self):
                pass

        class _Session:
            headers = {}

            def get(self, url, timeout=None, allow_redirects=True, headers=None):
                seen["cookie"] = (headers or {}).get("Cookie", "")
                seen["al"] = (headers or {}).get("Accept-Language", "")
                return _Resp()

        crawler_llm_intel._fetch_with_requests(
            _Session(), "https://docs.sf.cn/docs/release-notes/overview", "updates",
            (5.0, 5.0), 0, lang="zh", locale_cookie="FD_LOCALE=cn")
        self.assertEqual(seen["cookie"], "FD_LOCALE=cn",
                         "只看 cookie 的站，中文头压不住它：%s" % seen["cookie"])
        self.assertTrue(seen["al"].startswith("zh"), seen["al"])
        crawler_llm_intel._fetch_with_requests(
            _Session(), "https://docs.sf.cn/docs/release-notes/overview", "updates",
            (5.0, 5.0), 0)
        self.assertEqual(seen["cookie"], "", "没声明就不该发 Cookie 头")
        self.assertEqual(seen["al"], "", "没声明就不该覆盖会话默认头")

    def test_browser_fallback_sends_locale_cookie(self):
        """浏览器兜底通路也要带 cookie —— 它自己维护 cookie jar，光发头没用。"""
        added = []

        class _Ctx:
            def add_cookies(self, pairs):
                added.append(pairs)

        class _Page:
            context = _Ctx()

            def set_extra_http_headers(self, headers):
                pass

        bs = crawler_llm_intel.BrowserSession(enabled=False)
        bs._page = _Page()
        bs._ensure = lambda: True
        bs._render_once = lambda url: ("<html></html>", url, 200)
        bs.render("https://docs.sf.cn/docs/release-notes/overview", "zh", "FD_LOCALE=cn")
        self.assertEqual(added, [[{"name": "FD_LOCALE", "value": "cn",
                                   "url": "https://docs.sf.cn/docs/release-notes/overview"}]])
        added.clear()
        bs.render("https://docs.sf.cn/docs/release-notes/overview", "zh")
        self.assertEqual(added, [], "源没声明 cookie 时不该往上下文里塞")

    def test_every_fetch_call_site_carries_locale(self):
        """每个抓取调用点都要把 locale cookie 传下去 —— 漏一个入口，那个入口就照旧按访客语言抓。

        扫描器自己先证形状：按行找调用、向后拼到括号平衡，并数出调用点个数当证人
        （只数到 0 个 = 正则失配，不许当成通过）。
        """
        lines = (Path(__file__).resolve().parent / "crawler_llm_intel.py").read_text(
            encoding="utf-8").splitlines()
        sites = []
        for i, ln in enumerate(lines):
            s = ln.strip()
            if s.startswith("def ") or s.startswith("#"):
                continue
            if "fetch_url(" not in s and "browser.render(" not in s:
                continue
            buf, depth = "", 0
            for cont in lines[i:]:
                buf += cont.strip() + " "
                depth += cont.count("(") - cont.count(")")
                if depth <= 0:
                    break
            sites.append(buf.strip())
        self.assertGreaterEqual(len(sites), 5,
                                f"只扫到 {len(sites)} 个抓取调用点，疑似扫描器失配：{sites}")
        missing = [s for s in sites if "locale_cookie" not in s]
        self.assertEqual(missing, [], "这些调用点没带 locale_cookie：%s" % missing)

    def test_shipped_locale_cookie_reaches_the_fetching_path(self):
        """实产物扫描：`llm-intel.yaml` 里声明的每个 locale_cookie 都必须真的生效。

        守卫的是「写了不生效」这一类静默失效 —— 非 NEWS_TYPES 的源、或 URL 形状对不上
        `_lang_match_key`，都会让声明凭空蒸发，而页面照旧按访客语言出，双份条目继续长。
        """
        repo = Path(__file__).resolve().parent
        data = yaml.safe_load((repo / "llm-intel.yaml").read_text(encoding="utf-8"))
        srcs = data.get("sources") or []
        declared = [(s.get("vendor_id"), s.get("url"), (s.get("locale_cookie") or "").strip())
                    for s in srcs if (s.get("locale_cookie") or "").strip()]
        self.assertGreaterEqual(len(declared), 1, "扫描没读到任何声明，疑似 yaml 结构变了")
        table = crawler_llm_intel.news_source_locale_cookies(srcs)
        self.assertEqual(len(table), len(declared),
                         "有声明没进表（源不是 NEWS_TYPES 或 URL 解析不出键）：%s vs %s"
                         % (declared, table))
        for vid, url, cookie in declared:
            self.assertEqual(crawler_llm_intel.declared_source_cookie(url, table), cookie,
                             f"{vid} 声明的 {cookie} 在自己的源 URL 上都没命中")
        # 决定性证人：siliconflow 那条公告条目（带中文锚点）要拿到 cookie
        hit = crawler_llm_intel.declared_source_cookie(
            "https://docs.siliconflow.cn/docs/release-notes/overview#%E4%BB%B7%E6%A0%BC",
            table)
        self.assertEqual(hit, "FD_LOCALE=cn", "锚点条目 URL 拿不到 cookie，双份条目会回来")


class TestSelfHostedRss(unittest.TestCase):
    """自建 RSS 订阅源：日期规则、标题清洗、确定性与旧源清理。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.out_dir = Path(self.temp_dir.name) / "feeds"
        # 仓库根：浏览页 docs/index.html 与输入 llm-intel.yaml 都在这里（页面守卫测试要用）
        self.repo_root = Path(crawler_llm_intel.__file__).resolve().parent
        # 隔离网络：标题汉化在测试里恒等返回（线上走 .translate_cache.json 缓存）
        self._orig_translate = crawler_llm_intel.translate_to_zh
        crawler_llm_intel.translate_to_zh = lambda text: text

    def tearDown(self):
        crawler_llm_intel.translate_to_zh = self._orig_translate
        self.temp_dir.cleanup()

    @staticmethod
    def _vendor(vendor_id: str, brand: str, articles: list) -> "crawler_llm_intel.VendorIntel":
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand=brand, homepage="", products=[])
        intel.all_news_articles = articles
        return intel

    def _read(self, name: str) -> str:
        return (self.out_dir / name).read_text(encoding="utf-8")

    def test_generates_merged_and_per_vendor_feeds(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="A 新文章", url="https://a.com/1", date="2026-01-02")])
        b = self._vendor("vendor_b", "Vendor B", [
            crawler_llm_intel.Article(title="B 新文章", url="https://b.com/1", date="2026-03-01")])
        files, items, changed, skipped = crawler_llm_intel.write_rss_feeds(
            self.out_dir, [a, b], base_url="https://example.github.io/repo/feeds")
        # 4 个产物：合并流 + 2 个单厂商源 + 全量文章索引（articles.json）；
        # 4 条 feed 条目：合并流 2 条 + 单源各 1 条；
        # changed 多 2 是 vendors.json 厂商索引与 articles.json 全量索引
        self.assertEqual((files, items, changed, skipped), (4, 4, 5, 0))
        merged = self._read("llm-news-all.xml")
        self.assertIn('<rss version="2.0"', merged)
        self.assertIn('rel="self" type="application/rss+xml"', merged)
        self.assertIn('href="https://example.github.io/repo/feeds/llm-news-all.xml"', merged)
        # 合并流按日期倒序（B 更新），并带厂商前缀与 category 供阅读器过滤
        self.assertLess(merged.index("B 新文章"), merged.index("A 新文章"))
        self.assertIn("[Vendor B] B 新文章", merged)
        self.assertIn("<category>Vendor B</category>", merged)
        # 合并流用 <source url> 自描述「这条来自哪个厂商的单源」，浏览页据此生成订阅链接
        self.assertIn(
            '<source url="https://example.github.io/repo/feeds/llm-news-vendor_b.xml">'
            'Vendor B</source>', merged)
        # 单厂商源不带前缀，也不需要 <source>（它本身就是那个源）
        single = self._read("llm-news-vendor_a.xml")
        self.assertIn("<title>A 新文章</title>", single)
        self.assertNotIn("<source ", single)

    def test_same_title_entries_collapse_preferring_canonical_url(self):
        """单页新闻列表的同标题重复条目必须在产出层折叠成一条，且保留规范直链。

        实测 x.ai：列表页锚点 `news#d-2026-07-16-28` 与真实文章 `news/grok-x` 是同一篇，
        锚点那条日期还更新（列表页按分节取日期）。不折叠的话浏览页会出现两行同标题；
        折叠时若按「日期最新」会错留锚点，故规范直链优先。
        """
        arts = [
            crawler_llm_intel.Article(
                title="Grok X", url="https://x.ai/news#d-2026-07-16-28", date="2026-07-16"),
            crawler_llm_intel.Article(
                title="Grok X", url="https://x.ai/news/grok-x", date="2026-07-15"),
            crawler_llm_intel.Article(
                title="另一篇公告", url="https://x.ai/news/other", date="2026-07-10"),
        ]
        v = self._vendor("xai_grok", "xAI", arts)
        crawler_llm_intel.write_rss_feeds(self.out_dir, [v], base_url="")
        index = json.loads((self.out_dir / "articles.json").read_text(encoding="utf-8"))
        rows = {r[0]: r[1] for r in index["articles"]}
        self.assertEqual(set(rows), {"Grok X", "另一篇公告"},
                         "同标题应折叠成一条，不同标题必须各自保留")
        self.assertEqual(rows["Grok X"], "https://x.ai/news/grok-x",
                         "应保留规范直链，而不是列表页锚点")
        # 输入不被改写：归档仍应持有全部原始条目
        self.assertEqual(len(v.all_news_articles), 3)

    def test_same_title_anchor_only_keeps_most_recent(self):
        """白名单外的单页站：同标题、只有锚点（无规范直链）时，按日期最新折叠成一条。"""
        arts = [
            crawler_llm_intel.Article(
                title="某功能预览版", url="https://docs.demo.cn/changelog#a", date="2024-09-05"),
            crawler_llm_intel.Article(
                title="某功能预览版", url="https://docs.demo.cn/changelog#b", date="2026-04-24"),
        ]
        kept = crawler_llm_intel._rss_articles(
            self._vendor("demo_spa", "Demo", arts), "2099-12-31")
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0].date, "2026-04-24", "同锚点形态下保留日期更新的一条")

    def test_title_collapse_is_case_and_space_insensitive(self):
        arts = [
            crawler_llm_intel.Article(title="New  Model", url="https://a.com/1", date="2026-01-01"),
            crawler_llm_intel.Article(title="new model", url="https://a.com/2", date="2026-01-02"),
        ]
        kept = crawler_llm_intel._rss_articles(
            self._vendor("v", "V", arts), "2099-12-31")
        self.assertEqual(len(kept), 1, "大小写/空白差异的同一标题也应折叠")

    def test_canonical_only_vendors_drop_synthetic_anchors(self):
        """deepseek/x.ai/claude 的合成 `#锚点` 条目必须被丢掉，只留规范直链。

        这三家每条新闻都有独立文章页，动态页又是单页列表，变更日志提取器会另造
        `#d-<日期>-<n>` 锚点条目（同一篇的第二份拷贝、标题常重复），读者看到就是重复。
        """
        arts = [
            crawler_llm_intel.Article(
                title="Grok 4.6", url="https://x.ai/news/grok-4-6", date="2026-08-14"),
            crawler_llm_intel.Article(
                title="Grok 4.6 分节", url="https://x.ai/news#d-2026-08-19-13", date="2026-08-19"),
        ]
        v = self._vendor("xai_grok", "xAI", arts)
        crawler_llm_intel.write_rss_feeds(self.out_dir, [v], base_url="")
        urls = [r[1] for r in json.loads(
            (self.out_dir / "articles.json").read_text(encoding="utf-8"))["articles"]]
        self.assertEqual(urls, ["https://x.ai/news/grok-4-6"],
                         "锚点条目应被丢弃，只保留规范直链")

    def test_canonical_only_vendor_keeps_real_section_anchors(self):
        """真实页内锚（deepseek 的 `#时间-2026-10-17`）不是合成锚，不能连带丢掉。

        反向：把判据退回「有 fragment 就丢」，本条在断言处变红。
        """
        arts = [
            crawler_llm_intel.Article(
                title="开放自研搜索 API",
                url="https://api-docs.deepseek.com/zh-cn/updates/#时间-2026-10-17",
                date="2026-10-17"),
            crawler_llm_intel.Article(
                title="影子条目（合成锚点）",
                url="https://api-docs.deepseek.com/zh-cn/updates/#d-2026-10-17-3",
                date="2026-10-17"),
        ]
        kept = crawler_llm_intel._rss_articles(
            self._vendor("deepseek", "DeepSeek", arts), "2099-12-31")
        self.assertEqual({a.url for a in kept},
                         {"https://api-docs.deepseek.com/zh-cn/updates/#时间-2026-10-17"},
                         "真实页内锚保留、合成锚点丢弃")

    def test_fragment_identity_vendors_keep_anchors(self):
        """白名单外的单页站（锚点即条目身份、无独立直链页）不受影响。"""
        arts = [
            crawler_llm_intel.Article(title="更新 A", url="https://x.cn/docs#a", date="2026-01-01"),
            crawler_llm_intel.Article(title="更新 B", url="https://x.cn/docs#b", date="2026-01-02"),
        ]
        kept = crawler_llm_intel._rss_articles(
            self._vendor("aliyun_qwen", "Q", arts), "2099-12-31")
        self.assertEqual({a.url for a in kept},
                         {"https://x.cn/docs#a", "https://x.cn/docs#b"},
                         "非白名单厂商的同页锚点必须各自保留")

    def test_original_title_surfaces_in_index(self):
        """带英文原文（title=英文 / zh_title=中文）的条目：索引显示中文、原文列填英文。"""
        arts = [crawler_llm_intel.Article(
            title="Grok 4.6 is here", url="https://x.ai/news/grok-4-6",
            date="2026-08-14", zh_title="Grok 4.6 已发布")]
        v = self._vendor("xai_grok", "xAI", arts)
        crawler_llm_intel.write_rss_feeds(self.out_dir, [v], base_url="")
        row = json.loads((self.out_dir / "articles.json").read_text(
            encoding="utf-8"))["articles"][0]
        self.assertEqual(row[0], "Grok 4.6 已发布", "显示标题用冻结的中文")
        self.assertEqual(row[4], "Grok 4.6 is here", "original_title 用英文原文")

    def test_vendors_index_lists_every_vendor_even_without_dates(self):
        """厂商索引必须列出**全部**厂商，包括文章全无日期、因而进不了聚合流的那几家。

        回归：当时只从聚合流推导厂商清单会漏掉 3/15 家（google_gemini / meta_llama 全无日期，
        groq 文章都偏旧，排不进当时聚合流的旧 200 条上限），而它们恰恰是"官方没有原生 RSS"最需要被订到的。
        """
        dated = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="有日期", url="https://a.com/1", date="2026-01-01")])
        undated = self._vendor("vendor_b", "Vendor B", [
            crawler_llm_intel.Article(title="无日期", url="https://b.com/1")])
        crawler_llm_intel.write_rss_feeds(
            self.out_dir, [dated, undated], base_url="https://example.github.io/repo/feeds")
        index = json.loads(self._read("vendors.json"))
        ids = [v["id"] for v in index["vendors"]]
        self.assertEqual(ids, ["vendor_a", "vendor_b"], "索引必须覆盖全部厂商且保持顺序")
        self.assertIn("llm-news-vendor_b.xml", index["vendors"][1]["feed"])
        self.assertEqual(index["vendors"][1]["articles"], 1)
        self.assertEqual(index["vendors"][1]["latest"], "", "全无日期时 latest 为空串")
        # 反面对照：无日期厂商确实不在聚合流里 —— 所以索引不是冗余的
        self.assertNotIn("https://b.com/1", self._read("llm-news-all.xml"))

    def test_vendors_index_no_rewrite_when_unchanged(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="新文章", url="https://a.com/1", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        target = self.out_dir / "vendors.json"
        before = target.stat().st_mtime_ns
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        self.assertEqual(target.stat().st_mtime_ns, before, "内容不变不得重写索引（避免无变化日刷 diff）")

    def test_future_dated_article_excluded_from_all_feeds(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="日期写错了", url="https://a.com/f", date="2099-12-10"),
            crawler_llm_intel.Article(title="正常日期", url="https://a.com/n", date="2026-01-01")])
        _, _, _, skipped = crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        self.assertEqual(skipped, 1, "晚于今天的日期必然来自源页面错误，必须排除")
        self.assertNotIn("https://a.com/f", self._read("llm-news-vendor_a.xml"))
        self.assertNotIn("https://a.com/f", self._read("llm-news-all.xml"))

    def test_undated_article_kept_in_vendor_feed_only(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="无日期", url="https://a.com/u"),
            crawler_llm_intel.Article(title="有日期", url="https://a.com/d", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        self.assertIn("https://a.com/u", self._read("llm-news-vendor_a.xml"),
                      "无日期是常态，丢掉会让 Google Gemini / Meta Llama 这类整源消失")
        self.assertNotIn("https://a.com/u", self._read("llm-news-all.xml"),
                         "合并流是时间排序的流，无日期条目无法参与排序")

    def test_long_title_truncated_and_full_text_kept_in_description(self):
        long_title = "标题" * 60
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title=long_title, url="https://a.com/l", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        xml = self._read("llm-news-vendor_a.xml")
        self.assertIn("…</title>", xml, "超长标题必须截断，否则会撑爆阅读器列表")
        self.assertIn(f"完整标题：{long_title}", xml, "完整文本不得丢失")

    def test_stale_vendor_feed_removed(self):
        self.out_dir.mkdir(parents=True)
        (self.out_dir / "llm-news-gone.xml").write_text("<rss/>", encoding="utf-8")
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="新文章", url="https://a.com/1", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a], clean_removed=True)
        self.assertFalse((self.out_dir / "llm-news-gone.xml").exists(), "已下线厂商的旧订阅源必须清理")
        self.assertTrue((self.out_dir / "llm-news-all.xml").exists())

    def test_stale_english_feed_removed_when_vendor_goes_english_less(self):
        """厂商还在、但本轮再也产不出英文镜像时，旧那份 `.en.xml` 必须收掉。

        回归：英文正文被判定为整页复制并清空后，vendors.json 已不再引用该厂商的
        `.en.xml`，而 `write_opml` 是**按文件在不在**决定列不列英文镜像源的 —— 于是
        一份永远不再更新的旧快照会以「活的英文订阅源」挂在 OPML 上给读者。
        """
        self.out_dir.mkdir(parents=True)
        stale = self.out_dir / "llm-news-vendor_e.en.xml"
        stale.write_text("<rss>上一轮的英文镜像旧快照</rss>", encoding="utf-8")
        # 纯中文标题 + 台账里这条已是 index_page：英文侧一条都不合格
        (self.out_dir / "bodies.json").write_text(json.dumps({
            "bodies": {"vendor_e\thttps://e.test/1": {"slug": "x", "en_status": "index_page"}}},
            ensure_ascii=False), encoding="utf-8")
        e = self._vendor("vendor_e", "Vendor E", [
            crawler_llm_intel.Article(title="全新中文动态说明", url="https://e.test/1",
                                      date="2026-01-02")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [e], clean_removed=True)
        self.assertFalse(stale.exists(), "本轮没出英文镜像，就不许留着上一轮那份")
        self.assertTrue((self.out_dir / "llm-news-vendor_e.xml").is_file(),
                        "中文源与英文侧互不影响")

    def test_no_rewrite_when_content_unchanged(self):
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="新文章", url="https://a.com/1", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        target = self.out_dir / "llm-news-all.xml"
        before = target.stat().st_mtime_ns
        _, _, changed, _ = crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        self.assertEqual(changed, 0, "内容无变化时不得改写文件（避免无变化日产生 diff）")
        self.assertEqual(target.stat().st_mtime_ns, before)

    def test_browse_page_references_real_artifact_names(self):
        """浏览页 docs/index.html 引用的产物名必须与爬虫真实产出的一致。

        Regression: 页面把 feed 与索引的文件名写死在 JS 常量里（`FEED` / `INDEX`），
        产物一旦改名，页面不会报错、只会永远停在"加载失败"——属于静默失效。
        这里两侧对齐：先真跑一次 write_rss_feeds 拿到真实文件名，再断言页面引用的是同名文件。
        """
        a = self._vendor("vendor_a", "Vendor A", [
            crawler_llm_intel.Article(title="新文章", url="https://a.com/1", date="2026-01-01")])
        crawler_llm_intel.write_rss_feeds(self.out_dir, [a])
        produced = {p.name for p in self.out_dir.iterdir()}
        self.assertIn("llm-news-all.xml", produced, "合并流文件名变了 —— 页面常量也要跟着改")
        self.assertIn("vendors.json", produced, "厂商索引文件名变了 —— 页面常量也要跟着改")

        page = (self.repo_root / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("feeds/llm-news-all.xml", page, "页面必须引用真实的合并流文件名")
        self.assertIn("feeds/vendors.json", page, "页面必须引用真实的厂商索引文件名")

    def test_browse_page_does_not_hardcode_vendors(self):
        """浏览页的厂商清单只能来自 vendors.json，不得硬编码厂商 id。

        硬编码的厂商列表会随厂商增删而漂移（列出已下线的厂商、漏掉新增的），
        而这种漂移不会报任何错。用 llm-intel.yaml 的真实 id 反查页面正文。

        匹配要求 id 是独立词元：前后都不能是单词字符或连字符。裸子串匹配会被
        `aria-modal="true"` 撞车（modal 是真实厂商 id，drawer 的无障碍属性名里
        恰好含这个词），但那是 ARIA 属性名，不是硬编码厂商列表；JS 里
        `["openai","anthropic"]` 这类字面量前后是引号/方括号，仍会被抓。
        """
        page = (self.repo_root / "docs" / "index.html").read_text(encoding="utf-8")
        # 剔除 --render-only 自动生成的 SEO-SNAPSHOT 块（其内容随每次渲染从最新档案/发布刷新，并非硬编码）
        page = re.sub(
            r"<!-- SEO-SNAPSHOT:BEGIN -->[\s\S]*?<!-- SEO-SNAPSHOT:END -->",
            "",
            page,
        )
        yaml_text = (self.repo_root / "llm-intel.yaml").read_text(encoding="utf-8")
        ids = re.findall(r"^\s*-\s*id:\s*([A-Za-z0-9_]+)", yaml_text, re.M)
        self.assertTrue(ids, "没解析到厂商 id —— 解析正则失配，先修测试本身")
        hits = sorted(i for i in ids
                      if re.search(rf"(?<![-\w]){re.escape(i)}(?![\w-])", page))
        self.assertEqual(
            hits, [], f"浏览页硬编码了厂商 id {hits}；厂商清单应取自 feeds/vendors.json")


class TestOpmlAndNewsDocCoverage(unittest.TestCase):
    """OPML 与新闻总文档必须覆盖**自建源**，而不只是厂商官网自带的原生源。

    当时实测：官网有原生 RSS 的只有 3 家（分母是当时全部厂商），其余各家官方页面根本没有
    feed —— 而这正是本仓库自建订阅源存在的理由。旧版两处产物只提原生源：OPML 只列 3 条，
    文档对其余厂商写「未发现 RSS/Atom 链接」且只字不提自建源，读者据此会以为这些厂商订不了。
    """

    BASE = "https://example.github.io/repo/feeds"

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.out_dir = Path(self.temp_dir.name)
        self._orig_translate = crawler_llm_intel.translate_to_zh
        crawler_llm_intel.translate_to_zh = lambda text: text

    def tearDown(self):
        crawler_llm_intel.translate_to_zh = self._orig_translate
        self.temp_dir.cleanup()

    @staticmethod
    def _vendor(vendor_id, brand, *, native_feed="", articles=None):
        """native_feed 非空 → 该厂商官网自带 feed（stype=feed 的源页）。"""
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand=brand, homepage="", products=[])
        if native_feed:
            intel.news_pages = [crawler_llm_intel.PageResult(
                url=native_feed, stype="feed", ok=True, final_url=native_feed)]
        else:
            intel.news_pages = [crawler_llm_intel.PageResult(
                url=f"https://{vendor_id}.example/blog", stype="blog", ok=True)]
        arts = articles if articles is not None else [
            crawler_llm_intel.Article(title="一篇文章", url=f"https://{vendor_id}.example/1",
                                      date="2026-01-01")]
        intel.news_articles = arts
        intel.all_news_articles = arts
        return intel

    def _intel_list(self):
        return [
            self._vendor("native_a", "Native A", native_feed="https://a.example/rss.xml"),
            self._vendor("selfhost_b", "SelfHost B"),
        ]

    # 真实厂商 id：用于钉「订阅文档也按 VENDOR_RANK 排、用 display_name」
    _RANK_SCRAMBLE_IDS = ["moonshot_kimi", "openai", "siliconflow",
                          "anthropic", "sensetime_sensenova", "aliyun_qwen"]

    def _scramble_intel(self):
        """故意打乱顺序 + 用旧 brand（不是 display_name）构造，看渲染会不会纠正。"""
        return [self._vendor(vid, f"brand-{vid}",
                              native_feed=f"https://{vid}.example/rss.xml")
                for vid in self._RANK_SCRAMBLE_IDS]

    def test_news_doc_orders_by_vendor_rank(self):
        """回归：`llm-news-feeds.md` 曾沿用 yaml 抓取序，与 README/quotas/浏览页的
        VENDOR_RANK 序不一致（Anthropic 排在 OpenAI 之后、被下调的硅基流动仍压在
        自研厂商之前）。订阅文档必须与其余出口同一顺序。"""
        import re as _re
        md = crawler_llm_intel.render_news_section(self._scramble_intel(), self.BASE)
        ids = _re.findall(r"^### .* \((\w+)\)$", md, _re.M)
        self.assertEqual(ids, sorted(self._RANK_SCRAMBLE_IDS,
                                     key=provider_profiles.vendor_rank_index),
                         "厂商章节顺序必须按 VENDOR_RANK 单调不减")
        # 具体锚点：知名度最高的两家相对顺序、以及「自研>聚合」在订阅文档里同样成立
        self.assertLess(ids.index("anthropic"), ids.index("openai"))
        self.assertLess(ids.index("sensetime_sensenova"), ids.index("siliconflow"))

    def test_news_doc_uses_display_name_not_yaml_brand(self):
        """订阅文档的读者可见名 = display_name 的短名（去掉括号限定），不是 yaml brand。"""
        md = crawler_llm_intel.render_news_section(self._scramble_intel(), self.BASE)
        self.assertIn("### 通义千问 (aliyun_qwen)", md,
                      "aliyun_qwen 章节头应显示读者短名（display_name 去掉括号限定）")
        self.assertNotIn("### brand-aliyun_qwen", md, "不得退回 yaml brand")
        self.assertNotIn("(阿里云) (aliyun_qwen)", md, "章节头不应带括号限定")

    def test_opml_orders_by_vendor_rank(self):
        """OPML 是读者真正导入的清单，组内顺序同样要按 VENDOR_RANK。"""
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._scramble_intel(), self.BASE)
        opml = path.read_text(encoding="utf-8")
        pos = {vid: opml.index(f"https://{vid}.example/rss.xml")
               for vid in self._RANK_SCRAMBLE_IDS}
        order = sorted(self._RANK_SCRAMBLE_IDS, key=lambda v: pos[v])
        self.assertEqual(order, sorted(self._RANK_SCRAMBLE_IDS,
                                       key=provider_profiles.vendor_rank_index),
                         "OPML 原生源分组必须按 VENDOR_RANK 排")

    def test_opml_uses_reader_facing_short_name(self):
        """OPML 用读者认得的短名（与 RSS 频道标题、订阅文档同一口径）。

        Regression: 早先 OPML 用完整 `display_name`、RSS 频道标题用 yaml `brand`，
        同一家厂商在导入清单和阅读器里显示两个名字（`通义千问 (阿里云)` vs
        `通义千问 Qwen`）；括号限定在阅读器侧栏里只会被截断，订阅语境里没有增量信息。
        """
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._scramble_intel(), self.BASE)
        opml = path.read_text(encoding="utf-8")
        self.assertIn("通义千问 · ", opml, "OPML 标题须用读者短名")
        self.assertNotIn("(阿里云)", opml, "OPML 标题不应带括号限定")
        self.assertNotIn("brand-aliyun_qwen", opml)

    def test_feed_name_alias_is_exception_only(self):
        """别名只给「回落名对读者不友好」的例外；清楚的完整名不要简化。

        2026-11-04 用户反馈：把 `Anthropic Claude` 改成 `Claude`、`Cloudflare
        Workers AI` 改成 `Cloudflare AI` 属于过度简化——完整产品名本身就是读者
        在侧栏里认的东西，去掉公司名/平台名反而丢信息。
        """
        def feed(vid, brand="ignored"):
            return crawler_llm_intel._feed_name(crawler_llm_intel.VendorIntel(
                vendor_id=vid, brand=brand, homepage="", products=[]))
        # 例外：英文品牌 → 中文读者更认的产品名
        self.assertEqual(feed("streamlake"), "快手万擎")
        # 默认：回落 display_name 短名（只剥末尾括号，不改写名字本身）
        self.assertEqual(feed("anthropic"), "Anthropic Claude")
        self.assertEqual(feed("cloudflare_workers_ai"), "Cloudflare Workers AI")
        self.assertEqual(feed("meta_llama"), "Meta Llama")
        self.assertEqual(feed("huggingface"), "Hugging Face")
        self.assertEqual(feed("aliyun_qwen"), "通义千问")
        self.assertEqual(feed("no_such_vendor", "Some (Brand)"), "Some",
                         "未登记厂商也要剥掉括号限定")

    def test_feed_aliases_cover_only_news_vendors(self):
        """FEED_ALIASES 是例外表：只能给有动态源的厂商配，且名字要短、不带括号。"""
        root = Path(__file__).resolve().parent
        vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        known = {v["id"] for v in vendors}
        news_ids = {s["vendor_id"] for s in sources
                    if s.get("type") in crawler_llm_intel.NEWS_TYPES}
        stale = sorted(set(provider_profiles.FEED_ALIASES) - known)
        self.assertEqual(stale, [], f"FEED_ALIASES 里有不存在的厂商 id：{stale}")
        no_feed = sorted(set(provider_profiles.FEED_ALIASES) - news_ids)
        self.assertEqual(no_feed, [], f"这些厂商没有动态源，不该配 feed 名：{no_feed}")
        for vid, name in provider_profiles.FEED_ALIASES.items():
            self.assertLessEqual(len(name), 16, f"{vid} 的 feed 名过长：{name}")
            self.assertNotIn("(", name, f"{vid} 的 feed 名不应带括号限定：{name}")
            self.assertNotIn("（", name, f"{vid} 的 feed 名不应带括号限定：{name}")

    def test_opml_adds_self_hosted_group_for_vendors_without_native_rss(self):
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._intel_list(), self.BASE)
        opml = path.read_text(encoding="utf-8")
        # 自建源必须收录；有原生源的厂商不得重复收录（自建源与其原生源内容重叠）
        self.assertIn(f"{self.BASE}/llm-news-selfhost_b.xml", opml)
        self.assertNotIn(f"{self.BASE}/llm-news-native_a.xml", opml,
                         "有原生源的厂商不该再出自建源条目 —— 会与原生源重复")
        self.assertIn("官方原生源", opml)
        self.assertIn("自建源", opml)
        # 聚合流单独成组，便于读者只勾一个
        self.assertIn(f"{self.BASE}/llm-news-all.xml", opml)

    def test_opml_stays_native_only_without_feeds_base(self):
        """本地运行推不出 Pages 前缀：不能凭空编地址，只能维持原生源清单。"""
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._intel_list(), "")
        opml = path.read_text(encoding="utf-8")
        self.assertIn("https://a.example/rss.xml", opml)
        self.assertNotIn("llm-news-selfhost_b.xml", opml)
        self.assertNotIn("llm-news-all.xml", opml)

    def test_opml_no_rewrite_when_unchanged(self):
        path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(path, self._intel_list(), self.BASE)
        before = path.stat().st_mtime_ns
        crawler_llm_intel.write_opml(path, self._intel_list(), self.BASE)
        self.assertEqual(path.stat().st_mtime_ns, before,
                         "内容不变不得重写（dateCreated 已屏蔽），否则无变化日会刷 diff")

    def test_news_doc_points_to_self_hosted_feed_for_vendors_without_native_rss(self):
        md = crawler_llm_intel.render_news_section(self._intel_list(), self.BASE)
        # 逐厂商那条自建源指引（文首的总述另有「本仓库自建 RSS」，故按整行匹配）
        marker = "- 📡 **本仓库自建源**（官方没有原生 RSS，标题已汉化）："
        self.assertIn(marker, md)
        self.assertIn(f"{self.BASE}/llm-news-selfhost_b.xml", md)
        # 只给缺原生源的那一家标；有原生源的厂商不该出现自建源链接
        self.assertNotIn(f"{self.BASE}/llm-news-native_a.xml", md)
        self.assertEqual(md.count(marker), 1, "有原生源的厂商不得再标自建源")
        # 浏览页入口也要出现在文首，否则读者不知道还能按厂商筛
        self.assertIn("https://example.github.io/repo/", md)

    def test_news_doc_omits_self_hosted_markers_without_feeds_base(self):
        md = crawler_llm_intel.render_news_section(self._intel_list(), "")
        self.assertNotIn("本仓库自建源", md)
        self.assertNotIn("llm-news-all.xml", md)

    def test_feeds_site_base_derives_page_url(self):
        self.assertEqual(crawler_llm_intel._feeds_site_base(self.BASE),
                         "https://example.github.io/repo/")
        self.assertEqual(crawler_llm_intel._feeds_site_base(""), "",
                         "推不出前缀时必须返回空串，不能猜域名")

    def test_self_hosted_annotation_matches_feed_generation(self):
        """标注「本仓库自建源」的判据必须与真正出源的判据一致。

        Regression: 标注只看「有文章」，而出源还要求「有日期不晚于今天的文章」。
        于是当某厂商的文章日期全被源页面误写成未来时，文档/OPML 会给出一个**并不存在**
        的订阅地址（死链），而两边各自看都「对」。
        """
        future = [crawler_llm_intel.Article(title="日期写错了", url="https://c.example/1",
                                           date="2099-01-01")]
        normal = [crawler_llm_intel.Article(title="正常", url="https://d.example/1",
                                           date="2026-01-01")]
        intel = [
            self._vendor("selfhost_b", "SelfHost B", articles=normal),
            self._vendor("all_future_c", "AllFuture C", articles=future),
        ]
        # 真正出源：只有 B 会被写出来
        crawler_llm_intel.write_rss_feeds(self.out_dir, intel, base_url=self.BASE)
        self.assertTrue((self.out_dir / "llm-news-selfhost_b.xml").exists())
        self.assertFalse((self.out_dir / "llm-news-all_future_c.xml").exists(),
                         "整源日期都在未来时不会出源")

        # 文档与 OPML 必须与之一致：不得给 C 标注/列出订阅地址
        md = crawler_llm_intel.render_news_section(intel, self.BASE)
        self.assertNotIn(f"{self.BASE}/llm-news-all_future_c.xml", md,
                         "不得标注不存在的订阅源（死链）")
        self.assertIn(f"{self.BASE}/llm-news-selfhost_b.xml", md)
        opml_path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(opml_path, intel, self.BASE)
        opml = opml_path.read_text(encoding="utf-8")
        self.assertNotIn("llm-news-all_future_c.xml", opml, "OPML 不得列出不存在的源")
        self.assertIn("llm-news-selfhost_b.xml", opml)

    def test_opml_and_news_doc_use_the_actual_merged_limit(self):
        """条目文案里的「最近 N 条」必须跟着实际上限走。

        Regression: 文案写死了常量，而 `--rss-limit` 可以覆盖它 —— 于是用
        `--rss-limit 500` 跑出来的清单会写着「最近 200 条」。
        """
        intel = self._intel_list()
        opml_path = self.out_dir / "llm-news-feeds.opml"
        crawler_llm_intel.write_opml(opml_path, intel, self.BASE, merged_limit=7)
        self.assertIn("最近 7 条", opml_path.read_text(encoding="utf-8"))
        md = crawler_llm_intel.render_news_section(intel, self.BASE, merged_limit=7)
        self.assertIn("最近 7 条", md)


class TestCardAnchorTitleExtraction(unittest.TestCase):
    """卡片式列表页：`<a>` 把标题与整段描述一起包住时，标题要取**锚内标题元素**。

    Regression: 锚文本被拍平后是「标题 + 整段描述」粘成的长串（解析器在 `<a>` 内不插
    块级分隔）。实测通义更新日志 **100%**、x.ai/news 37%、MiniMax 30% 的条目如此 ——
    那些条目的「标题」是一整段正文，订阅后根本没法扫读。
    """

    CARD_HTML = """
    <html><body>
      <div class="card"><a href="/news/grok-4-6-microsoft-foundry">
        <h3>Microsoft Foundry 上的 Grok 4.6</h3>
        <p>Grok 4.6 现已通过 Microsoft Foundry 提供。</p>
      </a></div>
      <div class="card"><a href="/news/plain-item-without-heading">
        Plain item without any heading element, long enough to pass the length gate
      </a></div>
      <div class="card"><a href="/news/short-heading-item">
        <h3>Grok 4.6</h3>
        <p>这是一段很长的描述文本，用来确认标题元素过短时会退回锚文本而不是把条目丢掉。</p>
      </a></div>
    </body></html>
    """

    def _parse(self):
        return crawler_llm_intel.parse_html(self.CARD_HTML, "https://x.ai/news")

    def _page(self):
        text, title, feeds, links, headings = self._parse()
        return crawler_llm_intel.PageResult(
            url="https://x.ai/news", stype="news", ok=True,
            final_url="https://x.ai/news", links=links, link_headings=headings)

    def test_link_headings_align_with_links(self):
        _t, _ti, _f, links, headings = self._parse()
        self.assertEqual(len(headings), len(links),
                         "link_headings 必须与 links 逐项对齐（按下标取用）")
        by_url = {u: h for (u, _a), h in zip(links, headings)}
        self.assertEqual(by_url["https://x.ai/news/grok-4-6-microsoft-foundry"],
                         "Microsoft Foundry 上的 Grok 4.6")
        self.assertEqual(by_url["https://x.ai/news/plain-item-without-heading"], "",
                         "锚内没有标题元素时该位置必须是空串，而不是 None")

    def test_extraction_prefers_inner_heading(self):
        arts = crawler_llm_intel.extract_articles_from_page(self._page())
        got = {a.url.rsplit("/", 1)[-1]: a.title for a in arts}
        self.assertEqual(
            got.get("grok-4-6-microsoft-foundry"), "Microsoft Foundry 上的 Grok 4.6",
            "卡片条目必须取锚内标题，而不是拍平后的「标题+正文」长串")
        self.assertIn("plain-item-without-heading", got,
                      "锚内没有标题元素的条目仍要能提取出来（退回锚文本）")
        self.assertIn("short-heading-item", got,
                      "标题元素过短时不得把条目丢掉 —— 应退回锚文本，而不是被长度下限滤掉")


    def test_misaligned_headings_are_ignored(self):
        """两个列表长度不一致时**整体忽略**标题列表、退回锚文本。

        宁可少修几条，也不要错位取到别人的标题 —— 错位是静默的，没人会发现。
        """
        page = self._page()
        page.link_headings = []          # 模拟未来有人只改了 links 的赋值处
        arts = crawler_llm_intel.extract_articles_from_page(page)
        got = {a.url.rsplit("/", 1)[-1]: a.title for a in arts}
        self.assertIn("grok-4-6-microsoft-foundry", got, "失配时仍要能提取条目")
        self.assertTrue(
            got["grok-4-6-microsoft-foundry"].startswith("Microsoft Foundry 上的 Grok 4.6"),
            "失配时应退回锚文本（标题+正文粘成一串），而不是崩溃或错位")

    CONTEXT_DATE_HTML = """
    <html><body>
      <div class="card"><time datetime="2026-09-22">Sep 22, 2026</time>
        <h3><a href="/news/dated-item">A dated item with a long enough title</a></h3></div>
      <div class="card"><span class="date">2026.08.01</span>
        <h3><a href="/news/another-dated-item">Another dated item, also long enough</a></h3></div>
      <div class="card"><h3><a href="/news/undated-item">An item with no date anywhere near it</a></h3></div>
    </body></html>
    """

    def test_link_context_dates_from_html_structure(self):
        """日期只存在于 HTML 结构里（`<time datetime>` / 独立日期元素）时也要取到。

        Regression: `x.ai/news` 用 `<time dateTime="2026-09-22">`、poolside 用
        `<time datetime="2026-05-11">`、cohere 用 `<p>Sep 10, 2026</p>` —— 锚文本与
        锚内标题元素里**都没有**日期，只从标题找日期的旧逻辑在这些页面 8 条里
        0 条带日期，条目因此进不了合并流（无日期只进单厂商源，见 write_rss_feeds）。
        """
        _t, _ti, _f, links, headings = crawler_llm_intel.parse_html(
            self.CONTEXT_DATE_HTML, "https://example.com/news")
        page = crawler_llm_intel.PageResult(
            url="https://example.com/news", stype="news", ok=True,
            final_url="https://example.com/news", raw=self.CONTEXT_DATE_HTML,
            links=links, link_headings=headings)
        arts = crawler_llm_intel.extract_articles_from_page(page)
        got = {a.url.rsplit("/", 1)[-1]: a.date for a in arts}
        self.assertEqual(got.get("dated-item"), "2026-09-22", "`<time datetime>` 里的日期要认")
        self.assertEqual(got.get("another-dated-item"), "2026-08-01", "独立日期元素里的日期也要认")
        self.assertEqual(got.get("undated-item"), "", "附近确实没有日期时保持空，不得张冠李戴")

    def test_context_dates_abandoned_when_anchor_count_mismatches(self):
        """`<a>` 数量与 links 对不上时**整体放弃**，不得错位。

        错位会把上一条的日期安到这一条上，而且完全静默 —— 宁可少修几条。
        """
        html = '<a href="/x">one long enough</a><a href="/y">two long enough</a>'
        self.assertEqual(crawler_llm_intel._link_context_dates(html, 3), ["", "", ""])
        self.assertEqual(crawler_llm_intel._link_context_dates("", 2), ["", ""])


class TestTableAndAdjacentHeadingExtraction(unittest.TestCase):
    """表格行式 / 「日期 + 相邻标题」式发布记录（腾讯混元、快手、商汤）。

    Regression: 这三家的更新日志此前要么提取 **0 条**、要么只产出「更新时间」
    这种零信息标题 —— 结构 3 要求表格行内有 `<code>` 模型 ID（阿里云百炼那种），
    结构 2 会把表格表头当正文首行，结构 4 要求子标题层级**更深**，三家都不满足。
    """

    TABLE_HTML = """
    <html><body>
      <h3 id="1_发布时间：2026年8月">发布时间：2026年8月</h3>
      <table><tr><th>更新时间</th><th>功能模块</th><th>功能说明</th></tr>
        <tr><td>8月14日</td><td>数据分析</td>
            <td>【新增】数据分析任务完成后可将结果下载至本地，便于进一步处理。</td></tr>
        <tr><td>8月2日</td><td>模型部署</td>
            <td>【新增】新增 GLM-5.2-FP8 模型部署能力，支持预付费与后付费模式。</td></tr>
        <tr><td>8月1日</td><td>开发机</td>
            <td>【新增】开发机支持通过 IP 和 Port 进行 SSH 登录及 SCP 文件传输。</td></tr>
      </table>
    </body></html>
    """

    ADJACENT_HTML = """
    <html><body>
      <h3 id="release-202507">release-202507</h3>
      <p><code>2025.07.23</code></p>
      <h2 id="m1"><strong>【模型更新】发布最新版本日日新-融合模态模型 V6.5</strong></h2>
      <h3 id="release-202506">release-202506</h3>
      <p><code>2025.06.03</code></p>
      <h2 id="m2"><strong>【模型更新】发布最新版本日日新-语音大模型合成</strong></h2>
      <h3 id="release-202504">release-202504</h3>
      <p><code>2025.04.09</code></p>
      <h2 id="m3"><strong>【功能更新】OpenAPI 全面支持通过 API Key 调用</strong></h2>
    </body></html>
    """

    def _extract(self, html, url):
        text, _t, _f, links, lh = crawler_llm_intel.parse_html(html, url)
        page = crawler_llm_intel.PageResult(
            url=url, stype="updates", ok=True, final_url=url, raw=html,
            text=text, links=links, link_headings=lh)
        return crawler_llm_intel.extract_articles_from_page(page)

    def test_table_rows_take_year_from_month_section(self):
        """表格行式：日期只写「8月14日」，年份从月份分节标题取（快手式）。"""
        arts = self._extract(self.TABLE_HTML, "https://www.streamlake.com/document/x")
        self.assertGreaterEqual(len(arts), 3, "表格行要能提取出来")
        self.assertIn("2026-08-14", {a.date for a in arts}, "年份必须从月份分节标题取到")
        self.assertNotIn("更新时间", {a.title for a in arts}, "表格表头不得变成条目")
        self.assertTrue(all(a.date for a in arts), "每一行都要有日期")

    def test_adjacent_heading_after_date(self):
        """「日期 + 其后相邻标题」（商汤式：h2 出现在 h3 分节之后，层级是倒的）。"""
        arts = self._extract(self.ADJACENT_HTML, "https://www.sensecore.cn/help/x")
        self.assertGreaterEqual(len(arts), 3)
        got = {a.date: a.title for a in arts}
        self.assertEqual(got.get("2025-07-23"), "【模型更新】发布最新版本日日新-融合模态模型 V6.5")
        self.assertNotIn("release-202507", {a.title for a in arts},
                         "分节标题（release-YYYYMM）不得变成条目名")

    def test_adjacent_heading_uses_publication_date_after_body_deadline(self):
        """SiliconFlow：上一条正文的生效日不能抢占下一条标题前的发布日期。"""
        html = """
        <div>2026.11.03</div><h3 id="wan">Wan2.2 系列下线，MiniMax-H3 上线</h3>
        <p>请在 2026-11-10 前切换到新模型。</p>
        <div>2026.11.03</div>
        <h3 id="qwen">【模型服务调整】Qwen3-Coder-30B-A3B-Instruct、GLM-4.5V 等模型将下线</h3>
        <p>以下模型将在 2026-11-16 停止服务。</p>
        <div>2026.11.03</div><h3 id="moss">OpenMOSS-Team/MOSS-Image 上线</h3>
        """
        clock = mock.Mock(wraps=datetime)
        clock.now.return_value = datetime(2026, 11, 9, 10)
        with mock.patch.object(crawler_llm_intel, "datetime", clock):
            arts = self._extract(html, "https://docs.example/release-notes")
        self.assertEqual(len(arts), 3)
        self.assertEqual([a.date for a in arts], ["2026-11-03"] * 3)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="siliconflow", brand="SiliconFlow", homepage="", products=[],
            all_news_articles=arts)
        kept = crawler_llm_intel._rss_articles(intel, "2026-11-09")
        self.assertEqual({a.url for a in kept}, {a.url for a in arts},
                         "已发布公告不能被正文里的未来生效日挡在索引之外")

    def test_adjacent_heading_deduplicates_time_attribute_and_label(self):
        """同一 time 的属性和显示文字各有一份日期，只生成一条且保留顺序。"""
        html = "".join(
            f'<time datetime="2025-07-{day:02d}">Jul {day}, 2025</time>'
            f'<h2>Model release number {day}</h2>'
            for day in (23, 22, 21))
        arts = self._extract(html, "https://docs.example/changelog")
        self.assertEqual([a.date for a in arts],
                         ["2025-07-23", "2025-07-22", "2025-07-21"])
        self.assertEqual(len({a.url for a in arts}), 3)


class TestChineseDateFormat(unittest.TestCase):
    """「2026 年 7 月 31 日」这种**单位两侧都有空格**的写法，所有日期解析处都要认。

    Regression: 6 处日期正则里只有 `_PROMO_DATE_PAT` 写成 `\\s*[-/年.]\\s*`，其余写成
    `[-/年.]\\s?`（只容忍单位**后**的空格），于是带前导空格的写法在别处全部漏判 ——
    MiniMax 发布说明的目录锚点（`<a href="#2026-年-7-月-31-日">2026 年 7 月 31 日</a>`）
    因此没被「标题就是日期」的守卫拦住，**每次巡检都往归档里加 8 条日期标题的垃圾**。
    """

    SAMPLES = ("2026 年 7 月 31 日", "2026年7月31日", "2026-07-31", "2026/7/31", "2026.7.31")

    def test_inline_date_re_accepts_spaced_chinese(self):
        for s in self.SAMPLES:
            self.assertTrue(crawler_llm_intel._INLINE_DATE_RE.search(s), f"未识别: {s}")

    def test_normalize_feed_date_accepts_spaced_chinese(self):
        for s in self.SAMPLES:
            self.assertEqual(crawler_llm_intel.normalize_feed_date(s), "2026-07-31",
                             f"未归一化: {s}")

    def test_promo_date_pattern_accepts_spaced_chinese(self):
        """促销到期判定用的是同一套写法，不能只有它一个认。"""
        for s in self.SAMPLES:
            self.assertTrue(crawler_llm_intel._PROMO_DATE_PAT.search(s), f"未识别: {s}")

    def _extract(self, anchors):
        rows = "".join(
            f'<a href="https://x.example/docs/release-notes/models#{u}">{t}</a>'
            for t, u in anchors)
        html = f"<html><body>{rows}</body></html>"
        _t, _ti, _f, links, headings = crawler_llm_intel.parse_html(
            html, "https://x.example/docs/release-notes/models")
        page = crawler_llm_intel.PageResult(
            url="https://x.example/docs/release-notes/models", stype="changelog",
            ok=True, final_url="https://x.example/docs/release-notes/models",
            links=links, link_headings=headings)
        return crawler_llm_intel.extract_articles_from_page(page)

    def test_date_only_titles_are_dropped(self):
        """整条标题就是日期的（含只写年月的）不得成为条目。"""
        arts = self._extract([
            ("2026 年 7 月 31 日", "d1"),
            ("2026 年 4 月", "d2"),
            ("2026-07-31", "d3"),
            ("MiniMax H3 正式发布，支持多模态视频生成", "real"),
        ])
        titles = [a.title for a in arts]
        self.assertEqual(len(arts), 1, f"只应留下真实标题，实际: {titles}")
        self.assertIn("MiniMax H3", titles[0])

    def test_date_prefix_is_stripped_and_kept_as_article_date(self):
        """日期粘在标题前面时：日期归到条目上，标题剥干净。"""
        arts = self._extract([("2026 年 7 月 31 日 MiniMax H3 正式发布", "d")])
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0].date, "2026-07-31")
        self.assertNotIn("2026", arts[0].title)


class TestSinglePageAnchorIdentity(unittest.TestCase):
    """单页文档站的条目是「同页不同 `#锚点`」，**fragment 才是它们的身份**。

    Regression: 归档增量合并与合并流去重都用了 `_norm_url`（去掉 fragment）做键，于是同一页的
    N 条折叠成一个键 —— 归档会把历史条目误判成「本次已抓到」而**丢弃**（实测 3 条只重抓到 1 条时
    归档从 3 条掉到 1 条，违反「归档只增不减」），合并流也会把同页条目吃掉（通义 100 条只剩 1 条）。
    `extract_articles_from_page` 与 `collect_news_articles` 早就按 fragment 处理，唯独这两处漏了。
    """

    def test_article_key_keeps_fragment(self):
        self.assertEqual(crawler_llm_intel._article_key("https://x.example/docs#a"),
                         "https://x.example/docs#a")
        self.assertNotEqual(crawler_llm_intel._article_key("https://x.example/docs#a"),
                            crawler_llm_intel._article_key("https://x.example/docs#b"),
                            "同页不同锚点必须是不同的身份键")
        # 仍然做常规规范化：host 小写、去末尾斜线
        self.assertEqual(crawler_llm_intel._article_key("https://X.example/docs/#a"),
                         "https://x.example/docs#a")

    def test_archive_merge_keeps_same_page_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            news_dir = Path(tmp) / "llm-news"
            news_dir.mkdir(parents=True)
            (news_dir / "vendor_a.md").write_text(
                "# t\n\n## 全部文章（共 3 篇，按日期倒序；无日期条目列于最后）\n\n"
                "1. [第一篇](https://x.example/docs#a)（2026-01-03）\n"
                "2. [第二篇](https://x.example/docs#b)（2026-01-02）\n"
                "3. [第三篇](https://x.example/docs#c)（2026-01-01）\n", encoding="utf-8")
            v = crawler_llm_intel.VendorIntel(
                vendor_id="vendor_a", brand="A", homepage="", products=[])
            # 本次只重抓到 1 条（页面改版只剩一条）
            v.all_news_articles = [crawler_llm_intel.Article(
                title="第一篇", url="https://x.example/docs#a", date="2026-01-03")]
            v.news_articles = v.all_news_articles
            _n, total, _c = crawler_llm_intel.write_news_archives(
                news_dir, [v], clean_removed=False)
            self.assertEqual(total, 3,
                             "同页锚点的历史条目被当成「已抓到」丢掉了 —— 归档必须只增不减")

    def test_merged_feed_keeps_same_page_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feeds"
            v = crawler_llm_intel.VendorIntel(
                vendor_id="vendor_b", brand="B", homepage="", products=[])
            v.all_news_articles = [
                crawler_llm_intel.Article(title="第一篇", url="https://y.example/docs#a",
                                          date="2026-01-03"),
                crawler_llm_intel.Article(title="第二篇", url="https://y.example/docs#b",
                                          date="2026-01-02"),
                crawler_llm_intel.Article(title="第三篇", url="https://y.example/docs#c",
                                          date="2026-01-01"),
            ]
            crawler_llm_intel.write_rss_feeds(out, [v])
            merged = (out / "llm-news-all.xml").read_text(encoding="utf-8")
            self.assertEqual(merged.count("<item>"), 3,
                             "合并流把同页不同锚点的条目去重成一条了")


class TestChangelogTitleIsNameOnly(unittest.TestCase):
    """更新日志条目的标题**只取名称**，不把卡片正文拼进来。

    两种结构都构造过 `名称：描述` 的长标题（阿里云百炼 100/100、MiniMax 9/30 的条目如此），
    中位 145 字 —— 订阅列表里根本没法扫读。正文点进链接就能看到，不必塞进标题。
    """

    def test_structure2_card_title_only(self):
        """结构 2：日期 id 的 h2 + Mintlify 卡片（card-title / card-content）。"""
        html = """
        <html><body>
        <h2 id="2026-07-31">2026 年 7 月 31 日</h2>
        <div data-component-part="card">
          <h3 data-component-part="card-title">MiniMax H3</h3>
          <div data-component-part="card-content">新一代开放通用多模态视频模型，面向由文本、图像、
          视频与声音共同构成的多模态上下文，统一理解创作意图。</div>
        </div>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://p.example/docs/release-notes/models", stype="changelog", ok=True,
            final_url="https://p.example/docs/release-notes/models", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0].title, "MiniMax H3", "标题不得拼上卡片正文")
        self.assertEqual(arts[0].date, "2026-07-31")

    def test_structure3_table_id_only(self):
        """结构 3：帮助中心表格行（类型 | 时间 | <code>模型ID</code> | 功能说明）。"""
        rows = "".join(
            f'<tr><td><p>文本生成</p></td><td><p>2026-09-1{i}</p></td>'
            f'<td><p><code>model-{i}</code></p></td>'
            f'<td><p>这是第 {i} 个模型的详细功能说明，长度足够通过校验。</p></td></tr>'
            for i in range(1, 5))
        html = f'<html><body><table><tbody>{rows}</tbody></table></body></html>'
        page = crawler_llm_intel.PageResult(
            url="https://q.example/zh/docs/newly-released-models", stype="updates", ok=True,
            final_url="https://q.example/zh/docs/newly-released-models", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual(len(arts), 4)
        for i, a in enumerate(arts, 1):
            # 只写模型 ID（`qwen3.8-max-0902`）在订阅列表里零信息量 —— 2026-09-22
            # 数据审计实测线上 43 条这样。改为「模型 ID + 说明首句」：既保留可检索的
            # ID，又能看出这是什么模型；但不能把整段说明拼进来（中位 145 字），故取首句。
            self.assertEqual(
                a.title, f"model-{i}：这是第 {i} 个模型的详细功能说明，长度足够通过校验")
            self.assertEqual(a.date, f"2026-09-1{i}")
            self.assertTrue(a.url.endswith(f"#model-{i}"), "URL 仍用模型 ID 做锚点")


class TestNewsIntelFilterRemoved(unittest.TestCase):
    """动态条目**不再做「情报过滤」** —— 用户 2026-10-10 定。

    此前按标题词表剔除客户案例 / 公司新闻 / 营销 / 教程 / 研究论文，只留「看起来像
    模型发布或 API 变更」的条目。那是编辑口味而不是正确性判断，且按措辞判断本来就不稳：
    实测把 Gemini 版本说明 40 条里的 27 条判成非情报，含「Gemini Robotics ER 2 公开预览版」、
    「Antigravity Agent 09-2026」、「文件搜索」这些正是本仓库该收录的东西。

    这里钉的是**新口径**：厂商官方发布的内容一律收录。真正的「不是一篇文章」由别处的
    正确性判据守着（日期当标题、栏目名当标题、通用锚文本、表格表头、已废弃源前缀）。
    """

    def test_filter_is_gone_rather_than_neutered(self):
        """整段移除，而不是留个永远返回 True 的空壳。

        留空壳的话，下一个读代码的人会分不清哪套口径在生效 —— 而这套口径恰恰是
        按措辞猜的，最需要有人能一眼看出它已经不成立了。
        """
        src = (Path(__file__).resolve().parent / "crawler_llm_intel.py").read_text(
            encoding="utf-8")
        for gone in ("def is_intel_news", "NEWS_INTEL_SIGNALS", "NEWS_NOISE_PATTERNS",
                     "NEWS_SIGNAL_STRONG", "news_filtered"):
            self.assertNotIn(gone, src, "%s 应已整段移除" % gone)
        self.assertFalse(hasattr(crawler_llm_intel.VendorIntel, "news_filtered"))

    def test_collect_news_articles_keeps_everything(self):
        """旧判据下会被剔的三类标题，现在必须全部留下，且保持日期倒序。"""
        xml = ('<?xml version="1.0"?><rss version="2.0"><channel>'
               '<item><title>Introducing GPT-5.5</title>'
               '<link>https://x.example/a</link>'
               '<pubDate>Mon, 01 Sep 2026 00:00:00 +0000</pubDate></item>'
               '<item><title>How Cooley is accelerating IPO work with ChatGPT</title>'
               '<link>https://x.example/b</link>'
               '<pubDate>Tue, 02 Sep 2026 00:00:00 +0000</pubDate></item>'
               '<item><title>Fine-tuning a 350M Model for Better Structured Outputs</title>'
               '<link>https://x.example/c</link>'
               '<pubDate>Wed, 03 Sep 2026 00:00:00 +0000</pubDate></item>'
               '</channel></rss>')
        page = crawler_llm_intel.PageResult(
            url="https://x.example/feed.xml", stype="feed", ok=True,
            final_url="https://x.example/feed.xml", raw=xml)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="openai", brand="OpenAI", homepage="", products=[])
        intel.news_pages = [page]
        crawler_llm_intel.collect_news_articles(intel, session=None)
        self.assertEqual([a.title for a in intel.all_news_articles],
                         ["Fine-tuning a 350M Model for Better Structured Outputs",
                          "How Cooley is accelerating IPO work with ChatGPT",
                          "Introducing GPT-5.5"],
                         "客户案例与教程现在都要收录，且保持日期倒序")
        self.assertEqual(len(intel.news_articles), 3,
                         "主文档展示最新 5 篇；这里总共就 3 条")



class TestRetiredNewsSource(unittest.TestCase):
    """已废弃新闻源的历史条目要收口。

    归档是「增量合并、只增不减」的 —— 从 yaml 删掉一个源之后，它的历史条目会一直留在
    `llm-news/*.md` 与单厂商 feed 里。实例：`cloud.google.com/blog/products/`
    （Google Cloud 通用 AI 博客：Gartner 魔力象限、印度板球转播、I/O 大会速览）
    于 2026-09-18 从 yaml 移除，当时归档里仍有 11 条残留（收口过滤器装上后已清零），故需本过滤器。
    """

    def test_retired_url_recognised(self):
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://cloud.google.com/blog/products/ai-machine-learning/the-new-gemini"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://ai.google.dev/gemini-api/docs/changelog#09-17-2026"))

    def test_content_reviewed_nonarticles_blocked(self):
        """内容复核确认「不是文章」的个别条目：栏目卡片 / 表单页。只挡这两条，
        不误伤同厂商真帖子/真文章。"""
        r = crawler_llm_intel._is_retired_news_url
        self.assertTrue(r("https://poolside.ai/blog#d-2025-07-17-17"), "poolside 栏目卡片")
        self.assertTrue(r("https://openai.com/form/stargate-infrastructure"), "openai 表单页")
        # 同厂商真实文章不得被挡
        self.assertFalse(r("https://poolside.ai/blog#d-2026-07-21-19"), "poolside 真帖子卡片")
        self.assertFalse(r("https://openai.com/index/introducing-gpt-5-5"), "openai 真文章")

    def test_bailian_changelog_retired_without_hitting_sibling_docs(self):
        """阿里云百炼「新发布模型」变更日志（2026-09-30 换成千问官方动态接口）。

        同一条判据：聚合第三方模型的平台不汇聚 —— 实测 109 条里 68 条是第三方模型上架，
        含「免费/限免」「下线」「价格/计费」的各 0 条。同厂商的 first_call_docs 源
        （`first-api-call-to-qwen`，情报页）路径不同，不得被误伤。
        """
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://help.aliyun.com/zh/model-studio/newly-released-models"))
        # 归档里的历史条目带日期锚点，前缀匹配要连锚点一起挡住
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://help.aliyun.com/zh/model-studio/newly-released-models#2026-09-01"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://help.aliyun.com/zh/model-studio/first-api-call-to-qwen"),
            "同厂商的情报页源不受影响")
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://qwen.ai/blog?id=qwen3-max"), "新源的条目当然不能挡")
        # yaml 侧：百炼源已删、千问接口源已登记（换源两半都要在）
        root = Path(__file__).resolve().parent
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        urls = [s.get("url") or "" for s in sources]
        self.assertFalse(any("newly-released-models" in u for u in urls),
                         "百炼变更日志源应从 yaml 移除")
        self.assertTrue(any("qwen.ai/api/v2/article/retrieval" in u for u in urls),
                        "千问官方动态接口应已登记")

    def test_archived_articles_from_retired_source_are_dropped(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            (out / "v.md").write_text(
                "# V 文章归档\n\n> 由脚本整理\n\n"
                "## 全部文章（共 2 篇，按日期倒序；无日期条目列于最后）\n\n"
                "1. [真条目](https://ai.google.dev/gemini-api/docs/changelog#a)（2026-09-17）\n"
                "2. [云博客残留](https://cloud.google.com/blog/products/ai-machine-learning/x)\n",
                encoding="utf-8")
            intel = crawler_llm_intel.VendorIntel(
                vendor_id="v", brand="V", homepage="", products=[])
            with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
                # clean_removed=False：本用例的 intel 没有新抓条目，
                # 传 True 会把整个归档当「已下线厂商」删掉（那是另一条逻辑）
                crawler_llm_intel.write_news_archives(out, [intel], clean_removed=False)
            text = (out / "v.md").read_text(encoding="utf-8")
            self.assertIn("真条目", text, "对口的条目必须保留")
            self.assertNotIn("云博客残留", text, "已废弃源的历史条目应被清理")


class TestSyntheticAnchorStaysOutOfArchive(unittest.TestCase):
    """合成锚点（`#d-<日期>-<n>`）不许在归档里冒充文章 —— 但只对 meta 收紧。

    实例：`ai.meta.com/blog` 的卡片区里混着**栏目标签**（Open Source / Research /
    Blog Posts / Computer Vision），抽取器给它们也编了 `#d-…` 锚点。归档侧原本只
    过滤「退役源前缀」，于是这 8 条「文章」长期留在 meta 归档里、每轮抓正文都 0 字，
    攒成 6 条 `fetch_failed`。

    边界同样重要：锚点**是唯一记录**的厂商（xai / anthropic 的模型发布事件、
    minimax / 百炼 / gemini 的整页变更日志）一条都不许丢，所以归档侧用的是比
    `NEWS_CANONICAL_ONLY_VENDORS` 更窄的白名单。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _rebuild(self, arch_text, vendor_id):
        arch_path = self.news_dir / f"{vendor_id}.md"
        arch_path.write_text(arch_text, encoding="utf-8")
        arts = crawler_llm_intel.parse_archived_articles(arch_path)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand="V", homepage="https://a.com",
            products=[], all_news_articles=list(arts))
        with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        return {a.url for a in crawler_llm_intel.parse_archived_articles(arch_path)}

    def test_meta_category_labels_dropped_real_links_kept(self):
        """栏目名锚点清掉，同页的 `/blog/<slug>/` 真文章保留。"""
        urls = self._rebuild(
            "## 全部文章（共 3 篇）\n\n"
            "1. [Open Source](https://ai.meta.com/blog/#d-2026-07-27-2)（2026-07-27）\n"
            "2. [Research](https://ai.meta.com/blog/#d-2026-07-09-5)（2026-07-09）\n"
            "3. [Muse Spark 简介](https://ai.meta.com/blog/introducing-muse-spark-msl/)"
            "（2026-04-08）\n", "meta_llama")
        self.assertEqual(urls, {"https://ai.meta.com/blog/introducing-muse-spark-msl/"},
                         "栏目标签不是文章，真帖子必须留")

    def test_fresh_synthetic_anchor_also_rejected(self):
        """新抓的这一批也要挡 —— 只挡历史行的话，每轮巡检会把栏目名再灌回来。"""
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="meta_llama", brand="V", homepage="https://a.com", products=[],
            all_news_articles=[
                crawler_llm_intel.Article(
                    title="Research", url="https://ai.meta.com/blog#d-2026-07-09-5",
                    date="2026-07-09", source="官方页面文章列表", stype="html"),
                crawler_llm_intel.Article(
                    title="真文章", url="https://ai.meta.com/blog/real-post/",
                    date="2026-07-08", source="官方页面文章列表", stype="html"),
            ])
        with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
            crawler_llm_intel.write_news_archives(self.news_dir, [intel],
                                                  clean_removed=False)
        text = (self.news_dir / "meta_llama.md").read_text(encoding="utf-8")
        self.assertNotIn("#d-2026-07-09-5", text, "新抓的栏目标签不许落归档")
        self.assertIn("real-post", text)

    def test_anchor_identity_vendors_untouched(self):
        """单页变更日志的锚点就是条目身份：白名单外的厂商一条都不许丢。"""
        urls = self._rebuild(
            "## 全部文章（共 2 篇）\n\n"
            "1. [MiniMax M2 发布](https://platform.minimaxi.com/release-notes#d-2026-05-01-1)"
            "（2026-05-01）\n"
            "2. [MiniMax M2.1 发布](https://platform.minimaxi.com/release-notes#d-2026-06-01-2)"
            "（2026-06-01）\n", "minimax")
        self.assertEqual(len(urls), 2, "锚点身份厂商的条目一条都不能掉")

    def test_predicate_edges(self):
        r = crawler_llm_intel._drops_news_article
        self.assertTrue(r("meta_llama", "https://ai.meta.com/blog/#d-2026-04-06-10"))
        self.assertTrue(r("meta_llama", "https://ai.meta.com/blog#d-2026-04-06-10"),
                        "两种写法（有无斜杠）都要挡")
        self.assertFalse(r("meta_llama", "https://ai.meta.com/blog/brain2qwerty-x/"))
        # 真实页内锚不是合成锚点，照旧保留
        self.assertFalse(r("deepseek", "https://api-docs.deepseek.com/zh-cn/news/news250115"))
        # 退役源前缀这条老判据要一起继承
        self.assertTrue(r("openai", "https://openai.com/form/stargate-infrastructure"))

    def test_archive_side_is_narrower_than_rss(self):
        """归档侧只对 meta 生效：xai/anthropic 的锚点行还承载唯一记录。

        实测代价：把它们一起剔掉，2026-09-01 的 Fable/Mythos 5.1 与 2026-07-31 的
        Grok Voice Think Fast 2.0 三条模型发布事件会从 `model-releases.json` 消失
        （229 → 226）。所以两个判据分开：订阅流全剔，归档只剔 meta。
        """
        r = crawler_llm_intel._drops_news_article
        self.assertTrue(r("meta_llama", "https://ai.meta.com/blog/#d-2026-07-27-2",
                          in_archive=True))
        self.assertFalse(r("xai_grok", "https://x.ai/news#d-2026-07-31-18",
                           in_archive=True), "xai 锚点行是唯一记录，归档要留")
        self.assertFalse(r("anthropic", "https://www.anthropic.com/news#d-2026-09-01-3",
                           in_archive=True), "anthropic 锚点行是唯一记录，归档要留")
        # 但订阅流（in_archive=False）对这些厂商照旧全剔
        self.assertTrue(r("xai_grok", "https://x.ai/news#d-2026-07-31-18"))
        self.assertTrue(r("anthropic", "https://www.anthropic.com/news#d-2026-09-01-3"))


class TestRequestHeaderHonesty(unittest.TestCase):
    """请求头的「别自称浏览器导航」。

    实测（2026-11-21，同一台机器同一秒）：openai.com 对带 `Sec-Fetch-*` +
    `Upgrade-Insecure-Requests` 的裸 GET 一律 403（10KB 拦截页），去掉就是 200 /
    300KB 正常页面。代价是整个 openai 渠道：31 条被误判成 `unreachable`、3 条
    `fetch_failed`。逐厂商抽样 34 家对比两种头：33 家完全一致，只有 openai 反转。
    """

    def test_session_does_not_claim_top_level_navigation(self):
        headers = crawler_llm_intel.build_session().headers
        for name in ("Sec-Fetch-Dest", "Sec-Fetch-Mode", "Sec-Fetch-Site",
                     "Sec-Fetch-User", "Upgrade-Insecure-Requests"):
            self.assertNotIn(name, headers, f"{name} 会让 openai 直接 403")
        self.assertIn("User-Agent", headers)

    def test_meta_ua_override_beats_session(self):
        """meta 的判据相反：自称浏览器（Chrome/Edge/Firefox）反而 400。"""
        h = crawler_llm_intel.request_headers("https://ai.meta.com/blog/x/")
        self.assertTrue(h and h["User-Agent"].startswith("python-requests/"))

    def test_other_hosts_get_no_override(self):
        self.assertIsNone(crawler_llm_intel.request_headers("https://openai.com/index/x"))
        # 语言覆盖照旧生效，且不会被 UA 覆盖顺手带歪
        h = crawler_llm_intel.request_headers("https://openai.com/x", lang="zh")
        self.assertEqual(list(h), ["Accept-Language"])


class TestNewsTitleQuality(unittest.TestCase):
    """抓取条目的标题质量 —— 2026-09-22 数据审计发现的问题逐类冻结。

    审计线上 3376 条，其中 228 条「根本不是一篇文章」：digitalocean 100 条标题=日期、
    ppio/aliyun 88 条标题=模型 ID、groq 4 条标题=GitHub PR 号、其余为导航文案。
    这里为每一类修好后的行为加守卫，避免以后静默退化。
    """

    def test_feed_date_meta_title_uses_description(self):
        """RSS 标题是「日期 + 栏目」时（DigitalOcean 发布记录），改用 description 首句。"""
        xml = (
            '<?xml version="1.0"?><rss version="2.0"><channel><item>'
            '<title>17 September 2026 (postgresql, mysql)</title>'
            '<link>https://docs.example/notes/2026/dbaas-advanced-edition-ga/</link>'
            '<pubDate>Thu, 17 Sep 2026 00:00:00 +0000</pubDate>'
            '<description>PostgreSQL Advanced Edition and MySQL Advanced Edition '
            'managed database clusters are now generally available. To create a '
            'cluster, see the docs.</description>'
            '</item></channel></rss>')
        arts = crawler_llm_intel.parse_feed_xml(
            xml, "https://docs.example/release-notes/index.xml")
        self.assertEqual(len(arts), 1)
        self.assertEqual(
            arts[0].title,
            "PostgreSQL Advanced Edition and MySQL Advanced Edition managed "
            "database clusters are now generally available")
        self.assertEqual(arts[0].date, "2026-09-17")

    def test_feed_date_title_without_description_is_dropped(self):
        """拿不到真标题、只剩日期时丢弃 —— 产出纯日期条目等于什么都没说。"""
        xml = ('<?xml version="1.0"?><rss version="2.0"><channel><item>'
               '<title>2026 年 9 月 17 日</title>'
               '<link>https://docs.example/notes/2026/x/</link>'
               '</item></channel></rss>')
        self.assertEqual(
            crawler_llm_intel.parse_feed_xml(xml, "https://docs.example/f.xml"), [])

    def test_commit_feed_title_cleaned(self):
        """GitHub 提交式 feed（Groq 的 changelog 仓库）标题是 commit message。"""
        xml = (
            '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">'
            '<entry><title>Add prompt caching (#14)</title>'
            '<link rel="alternate" href="https://github.com/groq/groq-changelog/commit/aaa"/>'
            '<updated>2025-08-20T00:00:00Z</updated></entry>'
            '<entry><title>chore: GitHub Terraform: Create/Update workflows (#20)</title>'
            '<link rel="alternate" href="https://github.com/groq/groq-changelog/commit/bbb"/>'
            '<updated>2025-08-21T00:00:00Z</updated></entry>'
            '<entry><title>yay first ever groq changelog entry (#1)</title>'
            '<link rel="alternate" href="https://github.com/groq/groq-changelog/commit/ccc"/>'
            '<updated>2025-08-22T00:00:00Z</updated></entry>'
            '</feed>')
        arts = crawler_llm_intel.parse_feed_xml(
            xml, "https://github.com/groq/groq-changelog/commits/main.atom")
        # 去 PR 号、去 conventional 前缀；纯维护性提交丢弃
        self.assertEqual([a.title for a in arts], ["Add prompt caching"])

    def test_model_id_anchor_dropped(self):
        """纯 `vendor/model` 形态的锚点（PPIO 模型清单页）是目录条目，丢弃。"""
        base = "https://p.example/docs/announcement/changelog-llm"
        links = [
            (base + "#qwen/qwen3-14b", "qwen/qwen3-14b"),
            (base + "#kat-coder", "kat-coder"),
            (base + "#a1", "部分多模态模型计划下线：Qwen-Image 等模型将下线"),
        ]
        page = crawler_llm_intel.PageResult(
            url=base, stype="updates", ok=True, final_url=base,
            raw="<html><body>x</body></html>", text="", links=links,
            link_headings=["", "", ""])
        arts = crawler_llm_intel.extract_articles_from_page(page, max_items=10)
        titles = [a.title for a in arts]
        self.assertNotIn("qwen/qwen3-14b", titles, "纯模型 ID 锚点应被丢弃")
        self.assertTrue(any("部分多模态模型计划下线" in t for t in titles), "真公告保留")

    def test_list_item_sub_bullets_dropped(self):
        """结构 5 里，公告的子要点（纯中文短词 + strong 后紧跟分隔符）不是条目。

        PPIO 线上实测：「Playground 支持 Function Call」那条公告之下还有
        「智能交互 ：在对话页面…」「三大优势 ： ⚡ 更强时效性」等 li，
        被当成独立条目后会产出 4 条营销短语。
        """
        html = """
        <html><body>
          <h2 id="2025年7月14日-7月18日">2025年7月14日-7月18日</h2>
          <ul>
            <li><strong>Playground 支持 Function Call</strong> 为了更好地满足用户需求，
                我们在 Playground 中正式推出 Function Call 功能。</li>
            <li><strong>Kimi K2 模型上线</strong> 新增模型。</li>
            <li><strong>计费规则调整</strong> 按量计费说明更新。</li>
            <li><strong>智能交互</strong> ：在对话页面输入与主题相关的问题。</li>
            <li><strong>三大优势</strong> ： ⚡ 更强时效性 - 实时获取最新信息。</li>
            <li><strong>更低幻觉率</strong> - 基于真实数据源，减少错误信息。</li>
          </ul>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://p.example/docs/announcement/changelog-llm", stype="updates",
            ok=True, final_url="https://p.example/docs/announcement/changelog-llm",
            raw=html)
        titles = [a.title for a in crawler_llm_intel.extract_changelog_sections(page)]
        for keep in ("Playground 支持 Function Call", "Kimi K2 模型上线", "计费规则调整"):
            self.assertIn(keep, titles, f"{keep} 是真条目，必须保留")
        for noise in ("智能交互", "三大优势", "更低幻觉率"):
            self.assertNotIn(noise, titles, f"{noise} 是子要点，不是条目")


class TestFeedLimitedPageFull(unittest.TestCase):
    """订阅流默认「收数量、保全文」；页面仍读全量 articles.json 索引。

    具体上限是 `RSS_MERGED_LIMIT` / `RSS_VENDOR_LIMIT`（改数字不必改本类），这里钉三件事：
    默认非零、**真的按默认截了**、范围文案跟着上限走。
    背景：全文单条实测均值 ~12 KB（最长 ~130 KB），200 条 ≈ 3.3 MB 在大陆 ~14 KB/s × 45s
    超时下订不动，所以策略是「保全文、砍数量」而不是「摘要化」（用户明确要全文）。
    体积兜底见 `RSS_SOFT_CAP`：触发即整源降级成摘要，那是最后一道保险，不是常规路径。
    想拉更多：`--rss-limit N` / `--rss-vendor-limit N`，或订单厂商源；
    页面读不受限的索引，reader 读全文 .md。见 rss-redesign spec §3.1。
    """

    def _intel(self, n):
        v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
        # 日期按天偏移生成：夹具要能喂任意条数（写死 `2026-01-{i:02d}` 在 n>31 时
        # 造出 2026-01-32 这种假日期，截断谁在前就不可控了）
        base = date(2026, 1, 1)
        v.all_news_articles = [
            crawler_llm_intel.Article(title=f"标题{i}", url=f"https://v.example/news/{i}",
                                      date=(base + timedelta(days=i)).isoformat())
            for i in range(1, n + 1)
        ]
        return v

    def test_default_limits_actually_apply(self):
        """两个默认上限都真的截了；数字跟着常量走，不在这里钉死。

        钉死数字会让「放宽上限」变成一次改测试的仪式。真正要防的是上限被静默设成
        0（=无限）或范围文案与实际值脱钩；体积扛不扛由 `RSS_SOFT_CAP` 那条兜底
        和常量注释里的实测预算负责。
        """
        merged_n = crawler_llm_intel.RSS_MERGED_LIMIT
        vendor_n = crawler_llm_intel.RSS_VENDOR_LIMIT
        self.assertGreater(merged_n, 0, "合并流默认要收数量；放开要显式 merged_limit=0")
        self.assertGreater(vendor_n, 0, "单厂商默认要收数量；放开要显式 vendor_limit=0")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feeds"
            crawler_llm_intel.write_rss_feeds(out, [self._intel(max(merged_n, vendor_n) + 30)])
            merged = (out / "llm-news-all.xml").read_text(encoding="utf-8")
            self.assertEqual(merged.count("<item>"), merged_n, "合并流默认上限应生效")
            self.assertIn("最近 %d 条" % merged_n,
                          crawler_llm_intel.merged_scope_text(merged_n))
            vfeed = out / "llm-news-v.xml"
            self.assertTrue(vfeed.exists(), "单厂商源要出")
            self.assertEqual(vfeed.read_text(encoding="utf-8").count("<item>"), vendor_n,
                             "单厂商默认上限应生效")
            self.assertIn("最近 %d 条" % vendor_n,
                          crawler_llm_intel.vendor_scope_text(vendor_n))

    def test_merged_limit_zero_still_unlimited(self):
        """显式 merged_limit=0 走"不限制"分支（`--rss-limit 0` 逃生阀仍有效）。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feeds"
            crawler_llm_intel.write_rss_feeds(out, [self._intel(60)], merged_limit=0)
            merged = (out / "llm-news-all.xml").read_text(encoding="utf-8")
            self.assertEqual(merged.count("<item>"), 60,
                             "merged_limit=0 时不截；文案改口'收录全部有日期的条目'")
            self.assertIn("收录全部有日期的条目",
                          crawler_llm_intel.merged_scope_text(0))

    def test_explicit_limit_still_works(self):
        """显式给上限时仍生效（`--rss-limit` 与全量索引不受影响）。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "feeds"
            crawler_llm_intel.write_rss_feeds(out, [self._intel(5)], merged_limit=2)
            merged = (out / "llm-news-all.xml").read_text(encoding="utf-8")
            self.assertEqual(merged.count("<item>"), 2, "显式上限应生效")
            data = json.loads((out / "articles.json").read_text(encoding="utf-8"))
            self.assertEqual(data["count"], 5, "全量索引不受合并流上限约束")
            self.assertEqual(len(data["articles"]), 5)
            self.assertEqual(data["fields"][:4], ["title", "url", "vendor", "date"])
            dates = [r[3] for r in data["articles"]]
            self.assertEqual(dates, sorted(dates, reverse=True), "有日期的应按日期倒序排在前")

    def test_page_reads_the_full_index(self):
        """页面读 articles.json（体积只有合并流一半、标题不截断、带原文标题）。"""
        page = (Path(__file__).resolve().parent / "docs" / "index.html").read_text(
            encoding="utf-8")
        self.assertIn("feeds/articles.json", page,
                      "浏览页要读全量索引（更小、标题完整、带原文标题）")
        self.assertIn("feeds/llm-news-all.xml", page,
                      "合并流仍是订阅地址与索引缺失时的兜底，不能删")


class TestTranslationSkipsIdentifiers(unittest.TestCase):
    """模型 id 这类标识符不该送去翻译。

    Regression: Google 把 `qwen/qwen3-coder-30b-a3b-instruct：—` 译成
    `qwen/qwen3-coder-30b-a3b-指令：—` —— **模型名被改掉**，比不翻更糟。
    已发布产物里没坏，只是因为那次翻译恰好失败（回退原文），属于侥幸。
    """

    SAMPLES = (
        "qwen/qwen3-coder-30b-a3b-instruct：—",
        "qwen/qwen3-next-80b-a3b-instruct：—",
        "gpt-4.1-mini",
        "claude-sonnet-5",
    )

    # 含**型号**（字母紧邻数字）的标题：宁可留英文，也不翻坏品牌名。
    # 实测 `MiniMax H3` → `迷你最大H3`、`qwen3.8-omni-flash` → `qwen3.8-全向闪存`。
    SAMPLES_WITH_MODEL_NUMBER = (
        "MiniMax H3",
        "qwen3.8-omni-flash",
        "Announcing v2 of our platform",
    )

    def test_identifier_like_text_is_returned_unchanged(self):
        for s in self.SAMPLES:
            self.assertEqual(provider_profiles.translate_to_zh(s), s,
                             f"标识符被改写了: {s}")

    def test_titles_with_model_number_are_returned_unchanged(self):
        for s in self.SAMPLES_WITH_MODEL_NUMBER:
            self.assertEqual(provider_profiles.translate_to_zh(s), s,
                             f"含型号的标题被翻译了（品牌名有被改写风险）: {s}")

    # 纯专名短标题：Mistral 线上实测 `Magistral` → 「公路」、`Pixtral Large`
    # → 「像素大号」、`Le Chat` → 「猫」、`Codestral` → 「共纹」。
    SAMPLES_PROPER_NOUN = (
        "Magistral",
        "Pixtral Large",
        "Le Chat",
        "Codestral",
        "Mistral NeMo",
        "Au Large",
    )

    def test_proper_noun_titles_are_returned_unchanged(self):
        for s in self.SAMPLES_PROPER_NOUN:
            self.assertEqual(provider_profiles.translate_to_zh(s), s,
                             f"品牌 / 产品名被汉化了: {s}")

    def test_sentence_like_short_titles_are_not_treated_as_proper_nouns(self):
        """首词是常见英文词说明是句子（`Introducing Mistral`），不能当专名放过。"""
        for s in ("Introducing Mistral", "Large Enough", "New models", "Cheaper, Better"):
            self.assertFalse(provider_profiles._is_proper_noun_title(s), s)

    # `Grok 4.1` 实测被 Google 音译成「格罗克4.1」：型号守卫（字母紧邻数字）
    # 被中间的空格隔开拦不住，需要「品牌 + 版本号」整标题守卫。
    SAMPLES_BRAND_VERSION = (
        "Grok 4.1",
        "Grok 4 Fast",
        "Codestral 25.01",
    )

    def test_brand_version_titles_are_returned_unchanged(self):
        for s in self.SAMPLES_BRAND_VERSION:
            self.assertTrue(provider_profiles._is_brand_version_title(s), s)
            self.assertEqual(provider_profiles.translate_to_zh(s), s,
                             f"品牌+版本号标题被音译风险拦截失败: {s}")
        # 真句子不受该守卫影响（存在小写散文词即照常翻译）
        for s in ("New release 1.2 for everyone", "version 2 is out"):
            self.assertFalse(provider_profiles._is_brand_version_title(s), s)

    def test_body_text_with_model_number_is_translated(self):
        """证据正文不套标题型号守卫：`K8s` / `200K` / `10M` 不能让整句退回英文。

        Regression：Akamai 证据行 "… managed K8s, built for your business." 曾因
        型号守卫命中 `K8` 而整句原样落盘，README 里出现未汉化的英文 CTA。
        """
        samples = (
            "Sign up today and unlock AI compute, storage, and managed K8s, built for your business.",
            "Example: Let's say your RPM = 50 and your TPM = 200K for the free tier.",
            "Don't panic! Every new API key comes with 10M free tokens!",
        )
        saved_cache = dict(provider_profiles._TRANS_CACHE)
        saved_failed = set(provider_profiles._TRANS_FAILED)
        try:
            for s in samples:
                provider_profiles._TRANS_CACHE.pop(s, None)
                provider_profiles._TRANS_FAILED.discard(s)
                with mock.patch.object(provider_profiles, "_gtx_translate",
                                       return_value="已译成中文的证据句。"):
                    self.assertEqual(
                        provider_profiles.translate_to_zh(s, protect_titles=False),
                        "已译成中文的证据句。", s)
                # 标题路径不受影响：守卫仍先于缓存查询，含型号的标题照旧留英文
                self.assertEqual(provider_profiles.translate_to_zh(s), s, s)
        finally:
            provider_profiles._TRANS_CACHE.clear()
            provider_profiles._TRANS_CACHE.update(saved_cache)
            provider_profiles._TRANS_FAILED.clear()
            provider_profiles._TRANS_FAILED.update(saved_failed)

    def test_body_model_tokens_survive_translation(self):
        """正文型号 token 译后原样：`K8s` 不许被 Google 吃掉尾缀变成 `K8`。"""
        cases = (
            ("Sign up today and unlock AI compute, storage, and managed K8s, built for your business.",
             "立即注册并解锁专为您的业务打造的 AI 计算、存储和托管 ZZTOK0ZZ。", "K8s"),
            ("Example: Let's say your RPM = 50 and your TPM = 200K for the free tier.",
             "示例：假设免费套餐的 RPM = 50，TPM = ZZTOK0ZZ。", "200K"),
        )
        saved_cache = dict(provider_profiles._TRANS_CACHE)
        saved_failed = set(provider_profiles._TRANS_FAILED)
        try:
            for src, translated, token in cases:
                provider_profiles._TRANS_CACHE.pop(src, None)
                provider_profiles._TRANS_FAILED.discard(src)
                sent = []

                def fake_gtx(text, timeout=4.0, _sent=sent):
                    _sent.append(text)
                    return translated

                with mock.patch.object(provider_profiles, "_gtx_translate",
                                       side_effect=fake_gtx):
                    out = provider_profiles.translate_to_zh(src, protect_titles=False)
                self.assertIn(token, out, (src, out))
                self.assertNotIn("ZZTOK", out, (src, out))
                self.assertEqual(len(sent), 1)
                self.assertNotIn(token, sent[0], "型号 token 没被占位保护就送进了翻译接口")
        finally:
            provider_profiles._TRANS_CACHE.clear()
            provider_profiles._TRANS_CACHE.update(saved_cache)
            provider_profiles._TRANS_FAILED.clear()
            provider_profiles._TRANS_FAILED.update(saved_failed)

    def test_transliterated_brands_are_restored_in_translations(self):
        r = provider_profiles._restore_brand_names
        self.assertEqual(
            r("介绍克劳德寓言 5.1 和克劳德神话 5.1",
              "Introducing Claude Fable 5.1 and Claude Mythos 5.1"),
            "介绍Claude寓言 5.1 和Claude神话 5.1")
        self.assertEqual(r("PowerPoint 版 格洛克", "PowerPoint 版 Grok"),
                         "PowerPoint 版 Grok")
        # CI 实测音译过的新族：Laguna → 拉古纳（证据行「开始使用拉古纳」）
        self.assertEqual(r("开始使用拉古纳。限时免费使用。",
                           "Start using Laguna. Free to use for a limited time."),
                         "开始使用Laguna。限时免费使用。")
        # Falcon 家族：Google 把 "Falcon-Emirati" 意译成「猎鹰阿联酋」、把 "Falcon"
        # 意译成「猎鹰」——模型名一旦意译就查不到。复合名先整串复原，再兜通用 Falcon。
        self.assertEqual(
            r("猎鹰阿联酋：当LLM学习方言、文化和细微差别时",
              "Falcon-Emirati: When an LLM Learns the Dialect, the Culture, and the Nuance"),
            "Falcon-Emirati：当LLM学习方言、文化和细微差别时")
        self.assertEqual(r("欢迎使用猎鹰 3 系列开源模型",
                           "Welcome to the Falcon 3 Family of Open Models"),
                         "欢迎使用Falcon 3 系列开源模型")
        # Claude 型号名单独被音译/直译（CI 实测的机翻标题）：奥普斯/十四行诗/俳句。
        self.assertEqual(
            r("Claude·奥普斯 (Claude Opus)、十四行诗 (Sonnet) 和俳句 (Haiku)：您应该使用哪一个？",
              "Claude Opus vs Sonnet vs Haiku: Which Should You Use?"),
            "Claude·Opus (Claude Opus)、Sonnet (Sonnet) 和Haiku (Haiku)：您应该使用哪一个？")
        # 复合名「克劳德俳句」必须先整串复原成 Claude Haiku，不能被单词条拆成 Claude俳句
        self.assertEqual(r("欢迎克劳德俳句 4.5", "Welcome Claude Haiku 4.5"),
                         "欢迎Claude Haiku 4.5")
        # 正文路径 strict_case：源里没按原大小写写该型号就不动（十四行诗/俳句本是诗体名）
        self.assertEqual(
            r("用十四行诗与俳句训练的模型", "Models trained on sonnets and haiku",
              strict_case=True),
            "用十四行诗与俳句训练的模型")
        # 原文里没有该英文品牌时不能乱动（官方中文名/巧合词）
        self.assertEqual(r("克劳德是一名常见译名", "没有英文品牌的中文句子"),
                         "克劳德是一名常见译名")
        # 整串就是音译词：保守不动
        self.assertEqual(r("克劳德", "Claude"), "克劳德")

    def test_published_artifacts_have_no_transliterated_brands(self):
        """已发布产物里不允许残留品牌音译/直译（防线装好前的历史数据回归守卫）。

        扫描范围是**标题与摘要**——feed 的 `<content:encoded>` 整段正文不在守卫内：
        正文里"搜索拉取"（索+拉相邻）与人名音译（Solaiman → 索拉曼）都会误命中
        "索拉"，而正文质量走 agent 逐篇翻译 + 抽查，不靠这个字符串守卫。
        """
        root = Path(__file__).resolve().parent
        pat = re.compile(r"克劳德|格罗克|格洛克|共纹|拥抱人脸|拥抱脸部|拥抱脸|抱脸|拥抱面"
                         r"|法学硕士|双子座|稳定扩散|变压器|扩散器|米斯特拉尔|迷你最大"
                         r"|索拉|反重力|变形金刚|活生生|拉古纳|元人工|公共人工智能|猎鹰"
                         r"|贴片时间序列|双子座3|奥普斯|十四行诗|俳句")
        # provider_profiles.py 自身是音译对照表（守卫定义），排除
        files = [root / "README.md", root / "llm-news-feeds.md"]
        files += sorted((root / "llm-news").glob("*.md"))
        files += sorted((root / "docs" / "feeds").glob("*.xml"))
        bad = []
        CDATA_OPEN = "<content:encoded>"
        CDATA_CLOSE = "</content:encoded>"
        for f in files:
            if not f.exists():
                continue
            text = f.read_text(encoding="utf-8")
            if f.suffix == ".xml":
                # 剥掉 <content:encoded>...</content:encoded> 段，只扫标题/description
                text = re.sub(re.escape(CDATA_OPEN) + r".*?" + re.escape(CDATA_CLOSE),
                              "", text, flags=re.DOTALL)
            for i, line in enumerate(text.splitlines(), 1):
                if pat.search(line):
                    bad.append(f"{f.name}:{i}: {line[:60]}")
        self.assertEqual(bad, [], "产物里残留了被音译的品牌名:\n" + "\n".join(bad))


class TestDateOnlyTitleIsNotATitle(unittest.TestCase):
    """整条标题就是日期 / 数字的（含**只写年月**的 `2026年9月`）不是标题。

    Regression: 这类标题来自日期分节与目录锚点。判据原先在两处各写一遍且**都漏了
    「只写年月」的形态**，于是 Kimi 平台发布记录抓到的 24 条全是「2026年9月」这种月份名
    —— 看着像动态、实际一条内容都没有。抽成 `_is_date_only_title` 后三处共用。
    """

    def test_recognises_date_only_forms(self):
        for s in ("2026 年 7 月 31 日", "2026年9月", "2026-07-31", "2026 年 4 月", "2026"):
            self.assertTrue(crawler_llm_intel._is_date_only_title(s), s)

    def test_real_titles_are_not_dates(self):
        for s in ("GLM-5.3 新一代旗舰模型上线", "MiniMax H3", "2026 年发布计划：模型上下线", ""):
            self.assertFalse(crawler_llm_intel._is_date_only_title(s), s)

    def test_update_container_uses_next_line_when_first_line_is_a_month(self):
        """Kimi 式 update-container：第一行是月份，真标题在下一行。"""
        html = """
        <html><body>
          <div class="x update-container" id="2026年9月">
            <p>2026年9月</p>
            <p>🤖 Kimi 托管智能体（Hosted Agents）Beta 上线</p>
            <p>在模型推理 API 之上，我们封装了 Kimi Durable Harness。</p>
          </div>
          <div class="x update-container" id="2026年8月">
            <p>2026年8月</p>
            <p>kimi-k2.5 与 moonshot-v1 全系列模型上线</p>
          </div>
          <div class="x update-container" id="2026年7月">
            <p>2026年7月</p>
            <p>Kimi K3 上线开放平台 API</p>
          </div>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://k.example/docs/changelog", stype="changelog", ok=True,
            final_url="https://k.example/docs/changelog", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual(len(arts), 3)
        titles = [a.title for a in arts]
        self.assertNotIn("2026年9月", titles, "月份名不得当标题")
        self.assertTrue(any("Kimi 托管智能体" in t for t in titles), titles)
        self.assertEqual([a.date for a in arts], ["2026-09-01", "2026-08-01", "2026-07-01"])


    def test_date_section_with_child_headings(self):
        """结构 4：日期分节 + 更深的子标题条目（分节标题本身不是条目）。"""
        html = """
        <html><body>
          <h2 id="2026年9月">2026年9月</h2>
          <h3 id="a">条目 A：新模型上线</h3><p>说明一</p>
          <h3 id="b">条目 B：计费调整</h3><p>说明二</p>
          <h3 id="c">条目 C：SDK 更新</h3><p>说明三</p>
          <h2 id="2026年8月">2026年8月</h2>
          <h3 id="d">条目 D：更早的一条</h3><p>说明四</p>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://s.example/docs/changelog", stype="changelog", ok=True,
            final_url="https://s.example/docs/changelog", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual([a.title for a in arts],
                         ["条目 A：新模型上线", "条目 B：计费调整", "条目 C：SDK 更新",
                          "条目 D：更早的一条"])
        self.assertEqual([a.date for a in arts],
                         ["2026-09-01", "2026-09-01", "2026-09-01", "2026-08-01"])


    def test_date_section_with_list_items(self):
        """结构 5：日期分节 + 列表项条目（PPIO 发版记录：`li` 的首个 `<strong>` 才是标题）。

        只取分节标题旁的栏目名（「模型调整 🔧」）等于把内容丢了。
        """
        html = """
        <html><body>
          <h2 id="2026年9月1日-9月4日">2026年9月1日-9月4日</h2>
          <span><strong>模型调整</strong> 🔧</span>
          <ul>
            <li><span><strong>部分多模态模型计划下线</strong></span>
                <span>Qwen-Image、Wan 2.5 等将于 2026 年 9 月 30 日下线。</span></li>
            <li><span><strong>新模型上架</strong></span><span>新增若干模型。</span></li>
          </ul>
          <h2 id="2026年8月25日-8月29日">2026年8月25日-8月29日</h2>
          <span><strong>功能优化</strong> 🔧</span>
          <ul>
            <li><span><strong>控制台改版</strong></span><span>说明。</span></li>
          </ul>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://p.example/docs/announcement/changelog", stype="updates", ok=True,
            final_url="https://p.example/docs/announcement/changelog", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual([a.title for a in arts],
                         ["部分多模态模型计划下线", "新模型上架", "控制台改版"])
        self.assertEqual([a.date for a in arts], ["2026-09-01", "2026-09-01", "2026-08-25"])
        self.assertNotIn("模型调整", [a.title for a in arts], "栏目名不得当标题")
        self.assertEqual(len({a.url for a in arts}), 3, "每个 li 要有各自稳定的 URL")


class TestChangelogDateIdFormats(unittest.TestCase):
    """日期标题的 id 有 `YYYY-MM-DD` 与 `MM-DD-YYYY` 两种写法，都要认。

    Regression: 只认前者时，Mintlify 系文档站（如 Gemini API changelog 的
    `id="09-17-2026"`）解析不出日期 → 结构 2 的 `if not norm_date: continue` 把
    **整页 113 条全部丢弃**，看起来像「这页没有内容 / 是 JS 渲染」，其实是日期格式没认。
    """

    def _extract(self, heading_id, title):
        html = (f'<html><body><h2 id="{heading_id}">{title}</h2>'
                f'<ul><li><p>这是这一条变更的说明，长度足够通过校验。</p></li></ul>'
                f'</body></html>')
        page = crawler_llm_intel.PageResult(
            url="https://x.example/docs/changelog", stype="changelog", ok=True,
            final_url="https://x.example/docs/changelog", raw=html)
        return crawler_llm_intel.extract_changelog_sections(page)

    def test_year_first_id(self):
        arts = self._extract("2026-09-17", "2026-09-17")
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0].date, "2026-09-17")

    def test_month_first_id(self):
        """Gemini API changelog 的形态：id="09-17-2026"。"""
        arts = self._extract("09-17-2026", "September 17, 2026")
        self.assertEqual(len(arts), 1, "MM-DD-YYYY 的 id 不得被整条丢弃")
        self.assertEqual(arts[0].date, "2026-09-17")

    def test_month_first_id_rejects_impossible_dates(self):
        """月份/日做范围校验：`model-25-99-2026` 这种不该被当日期。"""
        arts = self._extract("25-99-2026", "not a date")
        self.assertEqual(arts, [])


class TestDateIntegrity(unittest.TestCase):
    """日期正确性：归档按 URL 增量合并、不会自我纠正，错误日期一旦写入就永久留存。

    真实案例：cohere 一篇 2026-07-10 的文章，博客卡片上印的是 "Dec 10, 2026"，
    于是它被当成未来日期、长期钉在归档与 README 第一条，并被 RSS 排除。
    """

    def setUp(self):
        self._quiet = contextlib.redirect_stderr(io.StringIO())
        self._quiet.__enter__()

    def tearDown(self):
        self._quiet.__exit__(None, None, None)

    def test_drop_future_date(self):
        self.assertEqual(crawler_llm_intel._drop_future_date("2099-12-10"), "")
        self.assertEqual(crawler_llm_intel._drop_future_date(""), "")
        today = date.today().strftime("%Y-%m-%d")
        self.assertEqual(crawler_llm_intel._drop_future_date(today), today,
                         "今天不算未来日期")
        self.assertEqual(crawler_llm_intel._drop_future_date("2020-01-01"), "2020-01-01")

    def test_archive_read_drops_future_date(self):
        """老归档里的未来日期必须在读取时就地丢弃，否则会被合并逻辑一路带下去。"""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "vendor_a.md"
            p.write_text("1. [未来日期文章](https://a.com/f)（2099-12-10）\n"
                         "2. [正常文章](https://a.com/n)（2026-01-01）\n", encoding="utf-8")
            arts = crawler_llm_intel.parse_archived_articles(p)
            self.assertEqual(arts[0].date, "")
            self.assertEqual(arts[1].date, "2026-01-01")

    def test_page_extraction_backfills_date_from_duplicate_card(self):
        """同一 URL 在一页里出现两次时，用后来卡片上的日期补全先出现的那条。

        Regression: 只按 URL 去重会让先出现的首屏 hero 卡片（无日期）胜出，
        把下方列表卡片上本可拿到的日期丢掉 —— 实测 cohere 博客页有 2 条因此退化成无日期。
        """
        page = crawler_llm_intel.PageResult(
            url="https://a.com/blog", stype="blog", ok=True,
            links=[
                ("https://a.com/blog/hero-post", "Hero post title here"),
                ("https://a.com/blog/hero-post",
                 "Hero post title here Sep 13, 2026 15 min read"),
            ])
        arts = crawler_llm_intel.extract_articles_from_page(page, max_items=10)
        self.assertEqual(len(arts), 1, "同一 URL 只保留一条")
        self.assertEqual(arts[0].title, "Hero post title here", "标题保留先出现的（更干净）")
        self.assertEqual(arts[0].date, "2026-09-13", "日期必须从后来的卡片补上")

    def test_archive_merge_keeps_existing_date(self):
        """本次抓取没拿到日期时，必须沿用归档里已有的日期，不能把它抹掉。"""
        with tempfile.TemporaryDirectory() as d:
            news_dir = Path(d) / "llm-news"
            news_dir.mkdir(parents=True)
            arch = news_dir / "vendor_a.md"
            arch.write_text("1. [老文章](https://a.com/x)（2026-05-01）\n", encoding="utf-8")
            intel = crawler_llm_intel.VendorIntel(
                vendor_id="vendor_a", brand="Vendor A", homepage="", products=[])
            intel.all_news_articles = [crawler_llm_intel.Article(
                title="老文章", url="https://a.com/x")]  # 本次页面没给出日期
            crawler_llm_intel.write_news_archives(news_dir, [intel], clean_removed=False)
            self.assertIn("（2026-05-01）", arch.read_text(encoding="utf-8"),
                          "本次无日期时不得抹掉归档里已有的日期")


class TestArchivePollutionGuards(unittest.TestCase):
    """归档污染三源的守卫：非法日期、结构 4 日期渗漏、索引原文列丢失。

    归档按 URL 增量合并、不会自我纠正 —— 这三类污染一旦写入就永久留存。
    """

    def setUp(self):
        self._quiet = contextlib.redirect_stderr(io.StringIO())
        self._quiet.__enter__()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.feeds_dir = Path(self.temp_dir.name) / "feeds"

    def tearDown(self):
        self.temp_dir.cleanup()
        self._quiet.__exit__(None, None, None)

    def test_illegal_dates_dropped(self):
        """`2025-13-01` 这类日历上不存在的日期：字符串比较防不住（它 < 今天），
        必须按日历校验后丢弃，否则永不自纠。"""
        self.assertEqual(crawler_llm_intel._drop_future_date("2025-13-01"), "")
        self.assertEqual(crawler_llm_intel._drop_future_date("2026-02-30"), "")
        self.assertEqual(crawler_llm_intel._drop_future_date("2026-00-10"), "")
        self.assertEqual(crawler_llm_intel._drop_future_date("2026-09-17"), "2026-09-17")

    def test_normalize_feed_date_rejects_illegal(self):
        self.assertEqual(crawler_llm_intel.normalize_feed_date("2026年13月1日"), "")
        self.assertEqual(crawler_llm_intel.normalize_feed_date("Feb 30, 2026"), "")
        self.assertEqual(crawler_llm_intel.normalize_feed_date("2026-02-28"), "2026-02-28")

    def test_tz_tomorrow_allowed_far_future_dropped(self):
        """东九区源站凌晨发布而管线跑在 UTC 时，源日期是「本地明天」：放行一天。"""
        tomorrow = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")
        day_after = (date.today() + timedelta(days=2)).strftime("%Y-%m-%d")
        self.assertEqual(crawler_llm_intel._drop_future_date(tomorrow), tomorrow,
                         "时区偏差最多 26h，明天必须放行")
        self.assertEqual(crawler_llm_intel._drop_future_date(day_after), "")

    def test_structure4_date_does_not_seep_into_undated_section(self):
        """结构 4：日期分节结束后，后面**无日期分节**的子标题不得继承上一个日期。

        Regression: 原判据把「与分节同级的非日期标题」只是跳过、不清 sec_date，
        于是日期渗进后续无日期分节，抓出「2026-09-01｜产品概览子条目」这类
        日期与内容错配的归档条目。
        """
        html = """
        <html><body>
          <h2 id="2026年9月">2026年9月</h2>
          <h3 id="a">条目 A：新模型上线</h3><p>说明一</p>
          <h3 id="b">条目 B：计费调整</h3><p>说明二</p>
          <h3 id="c">条目 C：SDK 更新</h3><p>说明三</p>
          <h2 id="overview">产品概览</h2>
          <h3 id="d">概览子页 D</h3><p>不是动态</p>
          <h3 id="e">概览子页 E</h3><p>不是动态</p>
        </body></html>"""
        page = crawler_llm_intel.PageResult(
            url="https://s.example/docs/changelog", stype="changelog", ok=True,
            final_url="https://s.example/docs/changelog", raw=html)
        arts = crawler_llm_intel.extract_changelog_sections(page)
        self.assertEqual([a.title for a in arts],
                         ["条目 A：新模型上线", "条目 B：计费调整", "条目 C：SDK 更新"],
                         "无日期分节下的子标题不得带着上一分节的日期混进归档")
        self.assertTrue(all(a.date == "2026-09-01" for a in arts))

    def test_index_orig_recovers_from_previous_for_archive_titles(self):
        """纯归档来源的文章（内存里标题已是汉化归档标题，orig == t）：
        写全量索引时必须回退上一版索引的英文原文。

        Regression: 原回退条件是 `orig != t and 无英文` —— 纯归档文章恰恰
        orig == t，永远进不了回退分支；一旦某轮实抓丢了原文列（实测 2769 条
        为空），后续所有轮次都拿不回来。
        """
        self.feeds_dir.mkdir(parents=True)
        (self.feeds_dir / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title"],
            "count": 1,
            "articles": [["甲文章标题", "https://a.com/1", "vendor_a",
                          "2026-09-01", "Original English Headline"]],
        }, ensure_ascii=False), encoding="utf-8")
        art = crawler_llm_intel.Article(
            title="甲文章标题", url="https://a.com/1", date="2026-09-01")
        art.zh_title = "甲文章标题"  # 归档合并后 title 已被冻结成中文
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[art])
        with mock.patch.object(
                crawler_llm_intel, "translate_to_zh",
                side_effect=AssertionError("zh_title 已给出时不应再翻译")):
            crawler_llm_intel.write_rss_feeds(self.feeds_dir, [intel],
                                              clean_removed=False)
        data = json.loads((self.feeds_dir / "articles.json").read_text(encoding="utf-8"))
        self.assertEqual(data["articles"][0][4], "Original English Headline",
                         "上一版索引里的英文原文必须回填，不得静默置空")

    def test_index_orig_not_invented_when_previous_empty(self):
        """上一版索引也没有原文时保持为空，不得把中文标题自己填进原文列。"""
        self.feeds_dir.mkdir(parents=True)
        art = crawler_llm_intel.Article(
            title="甲文章标题", url="https://a.com/1", date="2026-09-01")
        art.zh_title = "甲文章标题"
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="https://a.com",
            products=[], all_news_articles=[art])
        crawler_llm_intel.write_rss_feeds(self.feeds_dir, [intel],
                                          clean_removed=False)
        data = json.loads((self.feeds_dir / "articles.json").read_text(encoding="utf-8"))
        self.assertEqual(data["articles"][0][4], "")


class TestPartialRoundGuardrails(unittest.TestCase):
    """部分数据轮护栏：临时抓不到 ≠ 厂商下线，绝不能因此抹掉历史产物。

    一次源站抖动 / runner 出口被墙，会让在册厂商本轮 all_news_articles 为空。
    原判据把「本轮没抓到」当成「厂商下线」，clean_removed 直接删归档与订阅源 ——
    归档是只增不减的历史记录，删一次永久丢失；订阅者还会读到 404。
    """

    def setUp(self):
        self._quiet = contextlib.redirect_stderr(io.StringIO())
        self._quiet.__enter__()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.news_dir = Path(self.temp_dir.name) / "llm-news"
        self.news_dir.mkdir(parents=True)
        self.feeds_dir = Path(self.temp_dir.name) / "feeds"

    def tearDown(self):
        self.temp_dir.cleanup()
        self._quiet.__exit__(None, None, None)

    def _intel(self, vid, articles):
        return crawler_llm_intel.VendorIntel(
            vendor_id=vid, brand=vid.upper(), homepage=f"https://{vid}.com",
            products=[], all_news_articles=articles)

    def test_intel_failure_abort_threshold(self):
        """纯函数：多数失败才中止；健康巡检（近零失败）与小样本都不触发。"""
        abort = crawler_llm_intel.intel_failure_abort
        self.assertFalse(abort(100, 100), "全成功")
        self.assertFalse(abort(100, 95), "偶发单源失败（5%）远够不着阈值")
        self.assertFalse(abort(100, 51), "49% 失败仍低于多数线")
        self.assertTrue(abort(100, 50), "恰好 50% 失败达阈值")
        self.assertTrue(abort(100, 10), "90% 失败：系统性故障")
        self.assertFalse(abort(4, 0), "小样本（< MIN_TOTAL）不套用比例阈值")

    def test_clean_removed_keeps_transient_failure_archive(self):
        """在册厂商本轮文章为空（临时抓不到）：历史归档必须原样保留。"""
        arch = self.news_dir / "vendor_a.md"
        arch.write_text("## 全部文章（共 1 篇）\n\n"
                        "1. [历史文章](https://a.com/old)（2025-01-01）\n",
                        encoding="utf-8")
        vendor_a = self._intel("vendor_a", [])  # 本轮动态页全失败，文章为空
        crawler_llm_intel.write_news_archives(self.news_dir, [vendor_a],
                                              clean_removed=True)
        self.assertTrue(arch.exists(), "在册厂商的归档不得因一轮抓取失败被删")
        self.assertIn("https://a.com/old", arch.read_text(encoding="utf-8"),
                      "历史文章必须保留（只增不减）")

    def test_clean_removed_removes_vendor_absent_from_list(self):
        """确认下线（从 yaml 移除 → 不在本轮清单）：归档照删不误。"""
        (self.news_dir / "vendor_gone.md").write_text("old", encoding="utf-8")
        vendor_a = self._intel(
            "vendor_a",
            [crawler_llm_intel.Article(title="新文章", url="https://a.com/new")])
        crawler_llm_intel.write_news_archives(self.news_dir, [vendor_a],
                                              clean_removed=True)
        self.assertFalse((self.news_dir / "vendor_gone.md").exists(),
                         "已从清单消失的厂商归档应被清理")

    def test_rss_clean_removed_keeps_transient_failure_feed(self):
        """在册厂商本轮无可收录条目：旧订阅源文件保留，避免订阅者读到 404。"""
        self.feeds_dir.mkdir(parents=True)
        (self.feeds_dir / "llm-news-vendor_a.xml").write_text("<rss/>", encoding="utf-8")
        (self.feeds_dir / "llm-news-vendor_gone.xml").write_text("<rss/>", encoding="utf-8")
        vendor_a = self._intel("vendor_a", [])  # 本轮抓不到，arts 为空
        crawler_llm_intel.write_rss_feeds(self.feeds_dir, [vendor_a],
                                          clean_removed=True)
        self.assertTrue((self.feeds_dir / "llm-news-vendor_a.xml").exists(),
                        "在册厂商的订阅源不得因一轮抓取失败被删")
        self.assertFalse((self.feeds_dir / "llm-news-vendor_gone.xml").exists(),
                         "已下线厂商的订阅源应被清理")


class TestFeedsBaseDerivation(unittest.TestCase):
    """订阅源对外前缀：优先 docs/CNAME（自定义域名），其次按 Actions 注入的
    GITHUB_REPOSITORY 推导（fork 后无需改代码）。

    `_repo_root` 注入到临时目录：真实仓库带有 docs/CNAME，不注入的话
    GITHUB_REPOSITORY 分支永远测不到（CNAME 会先命中）。
    """

    def setUp(self):
        self._orig = os.environ.get("GITHUB_REPOSITORY")
        self.temp_dir = tempfile.TemporaryDirectory()
        self.fake_root = Path(self.temp_dir.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.fake_root

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        self.temp_dir.cleanup()
        if self._orig is None:
            os.environ.pop("GITHUB_REPOSITORY", None)
        else:
            os.environ["GITHUB_REPOSITORY"] = self._orig

    def _write_cname(self, text: str):
        docs = self.fake_root / "docs"
        docs.mkdir(exist_ok=True)
        (docs / "CNAME").write_text(text, encoding="utf-8")

    def test_cname_wins_over_github_repository(self):
        """配了自定义域名后 github.io 会 301 跳转，rel=self 必须直接给规范地址。"""
        self._write_cname("free-llm-intel.aishort.top\n")
        os.environ["GITHUB_REPOSITORY"] = "someone/free-llm-intel"
        self.assertEqual(crawler_llm_intel.default_feeds_base(),
                         "https://free-llm-intel.aishort.top/feeds")

    def test_cname_tolerates_url_form_and_extra_lines(self):
        # Pages 只写裸域名，但有人手工填成 URL / 带注释行——取首行、剥协议、去尾斜线
        self._write_cname("https://example.com/\n# old domain\n")
        self.assertEqual(crawler_llm_intel.default_feeds_base(),
                         "https://example.com/feeds")

    def test_project_page_and_user_page(self):
        os.environ["GITHUB_REPOSITORY"] = "someone/free-llm-intel"
        self.assertEqual(crawler_llm_intel.default_feeds_base(),
                         "https://someone.github.io/free-llm-intel/feeds")
        os.environ["GITHUB_REPOSITORY"] = "someone/someone.github.io"
        self.assertEqual(crawler_llm_intel.default_feeds_base(),
                         "https://someone.github.io/feeds")

    def test_local_run_without_env_yields_empty_base(self):
        os.environ.pop("GITHUB_REPOSITORY", None)
        self.assertEqual(crawler_llm_intel.default_feeds_base(), "",
                         "本地运行时省略 rel=self 即可，不得猜一个域名出来")


class TestNetworkLayerPassthrough(unittest.TestCase):
    """网络层参数透传与 URL 规范化语义。

    三组回归：
    1) `_norm_url` 曾把整条 URL 小写并丢掉 query —— path/query 大小写敏感
       （`/Docs/Page` 与 `/docs/page` 可以是两个资源；`?Id=x` 与 `?id=x` 同理），
       只有 scheme/host 可以小写；丢 query 会把带参数的文章链接折叠错。
    2) `fetch_url` 曾让 feed 走浏览器兜底 —— 浏览器渲染 XML 得到 HTML 树，
       parse_html 会覆盖 result.raw，而 parse_feed_xml 消费的正是 raw（item 整批丢）；
       短 XML 被判 sparse 误入兜底同样把好源弄坏；失败时兜底把「失败」翻成「ok 但空」。
    3) `collect_news_articles` 的步骤 2（发现的 feed）与步骤 3（详情页补标题）
       曾硬编码默认值，--delay / --timeout 传不进去：对同一站点连续请求不设间隔
       容易触发限流。
    """

    # ---- 1) _norm_url ----

    def test_norm_url_keeps_path_and_query_case(self):
        self.assertEqual(
            crawler_llm_intel._norm_url("HTTPS://X.example/Docs/Page?Id=AbC"),
            "https://x.example/Docs/Page?Id=AbC")

    def test_norm_url_keeps_query_and_drops_fragment(self):
        self.assertEqual(
            crawler_llm_intel._norm_url("https://x.example/p?a=1#sec"),
            "https://x.example/p?a=1")
        # 无 query 时不追加 "?"
        self.assertEqual(
            crawler_llm_intel._norm_url("https://x.example/p/"),
            "https://x.example/p")

    def test_article_key_still_keeps_fragment_after_norm_fix(self):
        self.assertEqual(
            crawler_llm_intel._article_key("https://x.example/Docs#aB"),
            "https://x.example/Docs#ab")

    # ---- 2) feed 不进浏览器兜底 ----

    def _fake_browser(self):
        browser = mock.Mock()
        browser.enabled = True
        # render 成功时返回 (html, final_url, status_code) 三元组；必须让它「成功」，
        # 否则守卫被拆掉时兜底也只是空转，断不出回归
        browser.render.return_value = (
            "<html><body>%s</body></html>" % ("x" * 300),
            "https://x.example/f.xml", 200)
        return browser

    def test_fetch_url_feed_skips_browser_fallback(self):
        browser = self._fake_browser()
        cases = {
            "ok+raw（正常源）": crawler_llm_intel.PageResult(
                url="https://x.example/f.xml", stype="feed", ok=True,
                final_url="https://x.example/f.xml", raw="<rss/>", status_code=200),
            "sparse（短 XML 误判）": crawler_llm_intel.PageResult(
                url="https://x.example/f.xml", stype="feed", ok=True,
                final_url="https://x.example/f.xml", raw="<rss/>",
                sparse=True, status_code=200),
            "403（失败不得被兜底翻成 ok 但空）": crawler_llm_intel.PageResult(
                url="https://x.example/f.xml", stype="feed", ok=False,
                final_url="https://x.example/f.xml", status_code=403),
        }
        for label, pr in cases.items():
            browser.render.reset_mock()
            with mock.patch.object(crawler_llm_intel, "_fetch_with_requests",
                                   return_value=pr):
                out = crawler_llm_intel.fetch_url(
                    None, "https://x.example/f.xml", "feed", browser=browser)
            self.assertIs(out, pr, label)
            browser.render.assert_not_called()
        # 守卫的另一半意义：raw 不被浏览器渲染的 HTML 覆盖（parse_feed_xml 消费 raw）
        self.assertEqual(cases["ok+raw（正常源）"].raw, "<rss/>")
        self.assertFalse(cases["403（失败不得被兜底翻成 ok 但空）"].ok)

    def test_fetch_url_html_still_uses_browser_fallback(self):
        """对照组：同判据下 HTML 页必须仍走浏览器兜底（守卫只豁免 feed）。"""
        browser = self._fake_browser()
        # render 成功时返回 (html, final_url, status_code) 三元组
        browser.render.return_value = (
            "<html><body>%s</body></html>" % ("x" * 300),
            "https://x.example/p", 200)
        pr = crawler_llm_intel.PageResult(
            url="https://x.example/p", stype="news", ok=False,
            final_url="https://x.example/p", status_code=403)
        with mock.patch.object(crawler_llm_intel, "_fetch_with_requests",
                               return_value=pr):
            crawler_llm_intel.fetch_url(None, "https://x.example/p", "news",
                                        browser=browser)
        browser.render.assert_called_once()

    # ---- 3) delay / timeout 透传 ----

    def test_collect_news_passes_timeout_to_discovered_feeds(self):
        page = crawler_llm_intel.PageResult(
            url="https://x.example/blog", stype="news", ok=True,
            final_url="https://x.example/blog",
            feeds=["https://x.example/feed.xml"], text="y" * 300)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="openai", brand="OpenAI", homepage="", products=[])
        intel.news_pages = [page]
        timeout = (3.0, 9.0)
        with mock.patch.object(crawler_llm_intel, "fetch_feed_articles",
                               return_value=[]) as m_feed, \
                mock.patch.object(crawler_llm_intel.time, "sleep") as m_sleep:
            crawler_llm_intel.collect_news_articles(
                intel, session=None, delay=0.7, timeout=timeout)
        m_feed.assert_called_once_with(None, "https://x.example/feed.xml",
                                       stype="news", timeout=timeout)
        m_sleep.assert_any_call(0.7)

    def test_collect_news_passes_timeout_to_detail_pages(self):
        page = crawler_llm_intel.PageResult(
            url="https://x.example/blog", stype="news", ok=True,
            final_url="https://x.example/blog", text="y" * 300)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="openai", brand="OpenAI", homepage="", products=[])
        intel.news_pages = [page]
        art = crawler_llm_intel.Article(title="查看详情",
                                        url="https://x.example/a")
        resp = mock.Mock(status_code=200, text="<html><title>Introducing GPT-5.5 deep dive</title></html>",
                         url="https://x.example/a", encoding="utf-8")
        session = mock.Mock()
        session.get.return_value = resp
        timeout = (4.0, 11.0)
        with mock.patch.object(crawler_llm_intel, "extract_articles_from_page",
                               return_value=[art]), \
                mock.patch.object(crawler_llm_intel.time, "sleep") as m_sleep:
            crawler_llm_intel.collect_news_articles(
                intel, session=session, delay=0.5, timeout=timeout)
        session.get.assert_called_once_with("https://x.example/a",
                                            timeout=timeout,
                                            allow_redirects=True)
        m_sleep.assert_any_call(0.5)


class TestLowSeverityFixes(unittest.TestCase):
    """低危批量修复的回归守卫。

    1) update_news_md 曾把 section 直接当 re.sub 替换串：标题里一旦含反斜杠
       （Windows 路径 / LaTeX / 正则示例的文章标题），`\\1`、`\\g` 会被当转义序列
       解释——文档被静默改写甚至直接报错。
    2) append_intel_changelog 同日重跑会把同一批变化再追加一遍（重复厂商块 →
       变化流重复 guid → 阅读器把同一件事推两次）。
    3) OPML 的「情报变化」组曾无条件列出：该流「两类事件都没有就不产出文件」，
       新 fork 首轮导入 OPML 会订到一个 404。
    4) _fetch_with_requests 曾对一切 >=400 重试：404/405 是源站的明确答复，
       重试只是白等 1 秒、多打一次人家的服务器。
    5) parse_archived_articles 曾把读文件失败吞成空列表：增量合并会**静默丢掉**
       该归档的全部历史条目（违反「只增不减」），日志里毫无痕迹。
    6) translate_to_zh 曾静默吞掉一切异常：翻译端点整轮不可用时全部标题安静地
       回退英文，CI 日志里没有任何线索。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    # ---- 1) re.sub 替换串 ----

    def test_update_news_md_section_with_backslashes_is_literal(self):
        path = self.root / "news.md"
        # 必须先落一份带标记的旧文档：文件不存在时走的是**字符串拼接**分支，
        # 只有旧文档里已有 NEWS_BEGIN/END 才会走 pattern.sub —— 那才是替换串
        # 被 re.sub 解释转义的地方（首版测试没铺旧文档，sabotage 拆掉 lambda
        # 也照样绿，等于什么都没测到）。
        path.write_text(crawler_llm_intel.NEWS_BEGIN + "\n旧内容\n"
                        + crawler_llm_intel.NEWS_END + "\n", encoding="utf-8")
        section = (crawler_llm_intel.NEWS_BEGIN + "\n"
                   r"- [C:\Users\docs 与 \1 与 \g<x> 的标题](https://x.example/a)"
                   "\n" + crawler_llm_intel.NEWS_END + "\n")
        crawler_llm_intel.update_news_md(path, section)
        self.assertIn(r"C:\Users\docs 与 \1 与 \g<x>",
                      path.read_text(encoding="utf-8"),
                      "替换串里的反斜杠必须原样落盘，不得被 re.sub 解释")

    # ---- 2) 变更日志同日去重 ----

    @staticmethod
    def _entry(vid="vendor_a", brand="Vendor A", summary="额度翻倍",
               diffs=(("free_quota", "旧额度", "新额度"),)):
        return {"vendor_id": vid, "brand": brand, "summary": summary,
                "diffs": list(diffs)}

    def test_changelog_same_day_rerun_does_not_duplicate(self):
        p = self.root / crawler_llm_intel.CHANGELOG_MD
        crawler_llm_intel.append_intel_changelog(p, "2026-09-27", [self._entry()])
        crawler_llm_intel.append_intel_changelog(p, "2026-09-27", [self._entry()])
        content = p.read_text(encoding="utf-8")
        self.assertEqual(content.count("### Vendor A"), 1,
                         "同日重跑重放同一批变化不得产生重复厂商块")

    def test_changelog_same_day_new_value_still_appends(self):
        p = self.root / crawler_llm_intel.CHANGELOG_MD
        crawler_llm_intel.append_intel_changelog(p, "2026-09-27", [self._entry()])
        crawler_llm_intel.append_intel_changelog(p, "2026-09-27", [
            self._entry(diffs=[("free_quota", "新额度", "再翻倍")])])
        content = p.read_text(encoding="utf-8")
        self.assertEqual(content.count("### Vendor A"), 2,
                         "同日对同一厂商的再次真实变更（后值不同）照常追加")

    def test_changelog_rerun_mixed_batch_only_appends_new(self):
        p = self.root / crawler_llm_intel.CHANGELOG_MD
        crawler_llm_intel.append_intel_changelog(p, "2026-09-27", [self._entry()])
        crawler_llm_intel.append_intel_changelog(p, "2026-09-27", [
            self._entry(),
            self._entry(vid="vendor_b", brand="Vendor B", summary="新活动")])
        content = p.read_text(encoding="utf-8")
        self.assertEqual(content.count("### Vendor A"), 1)
        self.assertEqual(content.count("### Vendor B"), 1)

    # ---- 3) OPML 情报变化组 ----

    def test_opml_changes_group_follows_feed_existence(self):
        out = self.root / "feeds.opml"
        crawler_llm_intel.write_opml(out, [], feeds_base="https://x/feeds",
                                     changes_feed=False)
        self.assertNotIn("llm-intel-changes.xml", out.read_text(encoding="utf-8"),
                         "变化流未产出时 OPML 不得列出它（导入即 404）")
        crawler_llm_intel.write_opml(out, [], feeds_base="https://x/feeds",
                                     changes_feed=True)
        self.assertIn("llm-intel-changes.xml", out.read_text(encoding="utf-8"))

    # ---- 4) 4xx 不重试 ----

    @staticmethod
    def _resp(code):
        resp = mock.Mock(status_code=code, url="https://x.example/p")
        resp.headers = {}
        resp.encoding = "utf-8"
        resp.text = ""
        return resp

    def _fetch_once(self, session):
        with mock.patch.object(crawler_llm_intel.time, "sleep"):
            return crawler_llm_intel._fetch_with_requests(
                session, "https://x.example/p", "news", (1.0, 2.0), retries=1)

    def test_404_is_not_retried(self):
        session = mock.Mock()
        session.get.return_value = self._resp(404)
        result = self._fetch_once(session)
        self.assertEqual(session.get.call_count, 1,
                         "404 是源站的明确答复，重试只是白等和多打人家服务器")
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "HTTP 404")

    def test_500_is_retried(self):
        session = mock.Mock()
        session.get.return_value = self._resp(500)
        result = self._fetch_once(session)
        self.assertEqual(session.get.call_count, 2, "5xx 是临时故障，照旧重试")
        self.assertFalse(result.ok)

    def test_429_is_retried(self):
        session = mock.Mock()
        session.get.return_value = self._resp(429)
        self._fetch_once(session)
        self.assertEqual(session.get.call_count, 2)

    def test_429_retry_preserves_is_login(self):
        """首抓已判定登录跳转、重试拿到失败壳时，is_login 不得静默丢失。"""
        first = crawler_llm_intel.PageResult(
            url="https://x.example/p", stype="news", ok=False, status_code=429,
            final_url="https://passport.x.example/login?redirect=1", is_login=True)
        second = crawler_llm_intel.PageResult(
            url="https://x.example/p", stype="news", ok=False, status_code=429,
            final_url="https://x.example/p", error="HTTP 429")
        with mock.patch.object(crawler_llm_intel, "_fetch_with_requests",
                               side_effect=[first, second]), \
                mock.patch.object(crawler_llm_intel.time, "sleep"):
            out = crawler_llm_intel.fetch_url(None, "https://x.example/p", "news")
        self.assertIs(out, second)
        self.assertTrue(out.is_login,
                        "重试结果是失败壳时首抓的登录判定必须保留")

    def test_archive_merge_preserves_history_after_transient_read_failure(self):
        arch = self.root / "vendor_a.md"
        history = "1. [历史公告](https://x.example/old)\n"
        arch.write_text(history, encoding="utf-8")
        vendor = crawler_llm_intel.VendorIntel("vendor_a", "A", "", [])
        vendor.all_news_articles = [
            crawler_llm_intel.Article(title="新公告", url="https://x.example/new", date="2026-01-01")]
        with mock.patch.object(Path, "read_text", side_effect=[OSError("read failed"), history]):
            with self.assertRaisesRegex(OSError, "read failed"):
                crawler_llm_intel.write_news_archives(self.root, [vendor])
        self.assertEqual(arch.read_text(encoding="utf-8"), history)

    # ---- 6) 翻译失败必须出声（每类异常只报一次） ----

    def test_translate_failure_warns_once_per_exception_type(self):
        saved_failed = set(provider_profiles._TRANS_FAILED)
        saved_warned = set(provider_profiles._TRANS_WARNED)
        provider_profiles._TRANS_FAILED.discard("Some english sentence title")
        provider_profiles._TRANS_WARNED.clear()
        try:
            err = io.StringIO()
            with mock.patch.object(provider_profiles.requests, "get",
                                   side_effect=ConnectionError("boom")):
                with contextlib.redirect_stderr(err):
                    out1 = provider_profiles.translate_to_zh(
                        "Some english sentence title")
                    out2 = provider_profiles.translate_to_zh(
                        "Another english sentence title")
            self.assertEqual(out1, "Some english sentence title")
            self.assertEqual(out2, "Another english sentence title")
            warned = err.getvalue()
            self.assertIn("warn", warned, "翻译系统性故障不得静默")
            self.assertEqual(warned.count("ConnectionError"), 1,
                             "同类异常每轮只报一次，批量翻译不得刷屏")
        finally:
            provider_profiles._TRANS_FAILED.clear()
            provider_profiles._TRANS_FAILED.update(saved_failed)
            provider_profiles._TRANS_WARNED.clear()
            provider_profiles._TRANS_WARNED.update(saved_warned)


class TestReadmeIntegrity(unittest.TestCase):
    """测试 README.md 完整性与本地链接有效性"""

    def setUp(self):
        self.root = Path(__file__).resolve().parent
        self.readme_path = self.root / "README.md"

    def test_readme_blocks_exist(self):
        self.assertTrue(self.readme_path.exists(), "README.md 必须存在")
        content = self.readme_path.read_text(encoding="utf-8")
        self.assertIn("<!-- LLM-GUIDE:BEGIN", content)
        self.assertIn("<!-- LLM-GUIDE:END -->", content)
        self.assertIn("<!-- LLM-INTEL:BEGIN", content)
        self.assertIn("<!-- LLM-INTEL:END -->", content)

    def test_readme_local_links_valid(self):
        import re
        content = self.readme_path.read_text(encoding="utf-8")
        links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", content)
        for text, target in links:
            if target.startswith("http") or target.startswith("#"):
                continue
            clean_path = target.split("#")[0].strip("`")
            target_path = self.root / clean_path
            self.assertTrue(
                target_path.exists(),
                f"README.md 中的本地文件链接失效: [{text}]({target}) -> {target_path}"
            )

    def test_readme_links_into_docs_use_absolute_urls(self):
        """README 里指向 `docs/` 的**链接**必须是绝对地址，不能用相对路径。

        Regression: 相对路径在 github.com 上打开的是**源码视图** —— `docs/index.html`
        显示 HTML 源码、`docs/feeds/*.xml` 显示 XML 源码（而 `raw.githubusercontent.com`
        返回 `text/plain`，根本不能当订阅源）。读者点「网页浏览 / 一键订阅」看到的是一堆
        源码，而不是能用的页面。
        **图片不受影响**（GitHub 会正常渲染相对路径的图片），所以只校验链接、不校验 `![]()`。
        """
        content = self.readme_path.read_text(encoding="utf-8")
        without_images = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", content)
        bad = [target for _text, target in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", without_images)
               if target.split("#")[0].strip().startswith("docs/")]
        self.assertEqual(
            bad, [],
            f"这些 README 链接用了相对路径，在 GitHub 上只会打开源码视图: {bad}")

    def test_readme_internal_anchors_valid(self):
        import re
        import urllib.parse
        content = self.readme_path.read_text(encoding="utf-8")

        explicit_ids = set(re.findall(r'id=["\']([^"\']+)["\']', content))
        explicit_ids |= set(re.findall(r'name=["\']([^"\']+)["\']', content))

        headings = re.findall(r"^(#{1,6})\s+(.+)$", content, re.MULTILINE)
        heading_slugs = {crawler_llm_intel._gh_slug(h[1]) for h in headings}
        valid_targets = explicit_ids | heading_slugs

        links = re.findall(r"\[([^\]]+)\]\(#([^)]+)\)", content)
        self.assertGreater(len(links), 50, "README 中应包含大量内部锚点跳转链接")
        for text, anchor in links:
            decoded = urllib.parse.unquote(anchor)
            self.assertIn(
                decoded,
                valid_targets,
                f"README.md 中存在失效的内部锚点跳转: [{text}](#{anchor}) 未找到对应标题或 id 锚点"
            )

    def test_yaml_and_profiles_vendor_sync(self):
        yaml_path = self.root / "llm-intel.yaml"
        self.assertTrue(yaml_path.exists(), "llm-intel.yaml 必须存在")
        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        yaml_vendors = {v["id"] for v in data.get("vendors", [])}
        profile_vendors = set(provider_profiles.PROVIDER_PROFILES.keys())

        missing_in_profiles = yaml_vendors - profile_vendors
        missing_in_yaml = profile_vendors - yaml_vendors
        self.assertEqual(
            missing_in_profiles,
            set(),
            f"YAML 中存在但在 provider_profiles.py 中缺失的厂商: {missing_in_profiles}"
        )
        self.assertEqual(
            missing_in_yaml,
            set(),
            f"provider_profiles.py 中存在但在 YAML 中缺失的厂商: {missing_in_yaml}"
        )
        self.assertGreaterEqual(
            len(yaml_vendors), 60,
            "厂商总数跌破 60：疑似误删（本阈值是防误删下限，不钉死精确值——"
            "精确家数由 yaml 与上方双向集合校验共同保证一致）")


class TestGuideRendering(unittest.TestCase):
    """白嫖攻略：过期促销自动过滤、懒人首选块渲染。"""

    def test_vendors_without_guide_meta_are_known_deliberate_omissions(self):
        """没有 GUIDE_META 的厂商会被攻略**静默跳过** —— 名单冻结，新增厂商必须显式决定。

        攻略按 `GUIDE_META` 过滤：没条目的厂商直接 `continue`，**不会报错**。于是
        「新增一家有免费额度的厂商、忘了写 GUIDE_META」＝ 它从攻略里消失，而攻略自称
        「与下方厂商总表同源」。这类静默漏项只能靠守卫拦（2026-09-18 就是靠人工比对
        才发现 4 家有免费能力却不在攻略里）。

        名单里每家都是**有意不进攻略**的，理由见注释。要新增厂商时：该进攻略就补
        `GUIDE_META`（+ 档案的 `tier_caveats`），不该进就把 id 加进来并写明原因。
        """
        KNOWN_OMITTED = {
            # 官方明确「无免费额度 / 无赠送」（档案里有一手原文）
            "openai", "xai_grok", "deepseek", "minimax", "together_ai", "deepinfra",
            # AI21 Studio 的试用对应已下线的 Jamba API
            "ai21_labs",
            # 存疑：不应作为可用免费额度来源（README 已如实标注）
            "ncompass", "mara",
            # 免费权益无法从官方公开页核实（宁缺毋假）
            "china_mobile_moma",
            # SambaNova：Plans 页要求付款方式并购买 credits，脚本赠金配置不作为实际权益依据
            "sambanova",
            # StepFun：StepAudio 3 已于 2026-11-23 中午恢复计费。
            "stepfun",
        }
        root = Path(__file__).resolve().parent
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        self.assertTrue(vendors, "没解析到厂商 —— 解析失配，先修测试本身")
        missing = {v["id"] for v in vendors} - set(provider_profiles.GUIDE_META)
        new = sorted(missing - KNOWN_OMITTED)
        self.assertEqual(
            new, [],
            f"这些厂商没有 GUIDE_META，会被攻略静默跳过。该进攻略就补 GUIDE_META，"
            f"不该进就加进 KNOWN_OMITTED 并写明原因: {new}")
        stale = sorted(KNOWN_OMITTED & set(provider_profiles.GUIDE_META))
        self.assertEqual(
            stale, [],
            f"这些厂商已经有 GUIDE_META 了，该从 KNOWN_OMITTED 移除（名单过时了）: {stale}")

    def test_cn_tool_vendors_bucket_as_domestic_in_guide(self):
        """Part 4 工具类的国内产品在攻略表格里必须进「国内：」行。

        Regression: 工具类不属于 domestic/international 任何 category，早期
        全部落到「海外：」，Trae 中国版 / 通义灵码 / 文心快码 被标成海外产品。
        现在看 GUIDE_META["region"]=="cn"。
        """
        meta = provider_profiles.GUIDE_META
        for vid in ("trae", "tongyi_lingma", "comate", "codebuddy_workbuddy"):
            self.assertEqual(meta[vid].get("region"), "cn",
                             f"{vid} 是国内工具，攻略归类需要 region=cn")
        for vid in ("cursor_ide", "kiro", "zed", "github_copilot", "qoder"):
            self.assertIsNone(meta[vid].get("region"),
                              f"{vid} 是海外产品，不应标 region")
        intel_list = [crawler_llm_intel.VendorIntel(
            vendor_id=v, brand=v, homepage="", products=[])
            for v in provider_profiles.PROVIDER_PROFILES]
        block = crawler_llm_intel.render_guide_block(
            crawler_llm_intel.order_vendor_records(intel_list))
        row_a = next(l for l in block.splitlines() if l.startswith("| **A."))
        dom, ovs = row_a.split("国内：")[1].split("<br>海外：")
        for name in ("Trae", "文心快码", "CodeBuddy"):
            self.assertIn(name, dom)
            self.assertNotIn(name, ovs)
        row_b = next(l for l in block.splitlines() if l.startswith("| **B."))
        trial_dom, trial_ovs = row_b.split("国内：")[1].split("<br>海外：")
        self.assertIn("通义灵码", trial_dom)
        self.assertNotIn("通义灵码", trial_ovs)
        for name in ("Cursor", "Kiro", "Zed", "Copilot"):
            self.assertIn(name, ovs)

    def test_guide_meta_keys_are_real_vendors(self):
        """GUIDE_META 的 key 必须是真实厂商 id。

        攻略是按 GUIDE_META 过滤渲染的：key 打错（拼写 / 厂商改名后没跟着改）**不会报错**，
        只是那家厂商从攻略里静默消失 —— 而攻略自称「与下方厂商总表同源」。
        2026-09-18 就是靠人工比对才发现 4 家「有免费能力却不在攻略里」。
        """
        root = Path(__file__).resolve().parent
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        ids = {v["id"] for v in vendors}
        self.assertTrue(ids, "没解析到厂商 id —— 解析失配，先修测试本身")
        unknown = sorted(set(provider_profiles.GUIDE_META) - ids)
        self.assertEqual(unknown, [],
                         f"GUIDE_META 里有不属于任何厂商的 key（写错了？）: {unknown}")
        self.assertEqual(sorted(set(provider_profiles.GUIDE_META) - set(provider_profiles.PROVIDER_PROFILES)), [],
                         "GUIDE_META 的 key 必须在 PROVIDER_PROFILES 里有对应档案")

    def test_vendor_rank_covers_all_vendors(self):
        """热度排序表 `VENDOR_RANK` 必须**双向**对齐真实厂商 id。

        浏览页的厂商标签与订阅列表都按这张表排序。表里打错一个 id 不会报任何错 ——
        那家厂商的 rank 静默变成「未登记」，被排到列表最末，而页面看起来完全正常；
        漏项同理。所以拼写与漏项两个方向都要卡住，新增厂商时必须显式登记。
        """
        root = Path(__file__).resolve().parent
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        ids = {v["id"] for v in vendors}
        self.assertTrue(ids, "没解析到厂商 id —— 解析失配，先修测试本身")
        rank = list(provider_profiles.VENDOR_RANK)
        unknown = sorted(set(rank) - ids)
        self.assertEqual(unknown, [],
                         f"VENDOR_RANK 里有不属于任何厂商的 id（拼写错了？）: {unknown}")
        missing = sorted(ids - set(rank))
        self.assertEqual(missing, [],
                         f"这些厂商没登记进 VENDOR_RANK，会被静默排到列表最后: {missing}")
        self.assertEqual(len(rank), len(set(rank)), "VENDOR_RANK 里有重复的 id")

    def test_vendor_rank_index_falls_back_to_tail(self):
        """未登记厂商的 rank 必须是「排在所有已登记厂商之后」，而不是 0。"""
        tail = provider_profiles.vendor_rank_index("__not_a_real_vendor__")
        self.assertEqual(tail, len(provider_profiles.VENDOR_RANK))
        self.assertGreater(tail, provider_profiles.vendor_rank_index("anthropic"))

    def test_display_names_are_reader_facing_not_platform_clutter(self):
        """厂商展示名用读者认识的模型/品牌名，不堆内部平台名（2026-10-05 定）。

        display_name 会进 README 章节标题与 quotas.json 名/锚点，是读者看到的名字。
        「百炼」只是阿里云平台旧名（真身是通义千问）；「开放平台 / 大模型平台 /
        人工智能平台 / MaaS / 大装置 / 长猫」这类是国内厂商的内部平台/服务名，
        读者搜不到、也不该在一览页替模型名当家。URL 里保留真实控制台地址不受此约束。
        （境外 Modal 的「Serverless AI 云平台」是给中文读者的解释性注解，非内部平台名，不在此列。）
        """
        banned = ("百炼", "开放平台", "大模型平台", "人工智能平台", "MaaS",
                  "大装置", "长猫开放平台")
        for vid, prof in provider_profiles.PROVIDER_PROFILES.items():
            dn = prof.get("display_name", "")
            hit = [b for b in banned if b in dn]
            self.assertFalse(hit, f"{vid} 的 display_name 含平台堆叠 {hit}: {dn}")
        # 正例锚定：改过的这几家现名必须落在模型/品牌名上
        for vid, want in (("aliyun_qwen", "通义"), ("baidu_qianfan", "文心"),
                          ("zhipu_glm", "智谱"), ("xiaomi_mimo", "MiMo")):
            self.assertIn(want, provider_profiles.PROVIDER_PROFILES[vid]["display_name"])

    def test_readme_buckets_sort_within_part_by_vendor_rank(self):
        """README 指南 / quotas.json 的每个 Part 桶内必须按 VENDOR_RANK（模型知名度）排。

        回归：`bucket_by_readme_order` 曾只按 category 分桶、桶内沿用 yaml 定义序，
        于是自研旗舰厂商小米 MiMo（VENDOR_RANK 第 15）在一览页掉到 Part 1 的第 22 位，
        与厂商胶囊 / 页脚 / vendors.json 的知名度排序打架——同一份情报在浏览页不同
        视图给出两种顺序。修法：桶内按 vendor_rank_index 排。
        """
        ids = list(provider_profiles.PROVIDER_PROFILES)
        intel_list = [crawler_llm_intel.VendorIntel(
            vendor_id=v, brand=v, homepage="", products=[]) for v in ids]
        ordered = [intel.vendor_id for _i, intel, _p
                   in crawler_llm_intel.order_vendor_records(intel_list)]
        # 每个 Part（category）内部，vendor_rank_index 必须单调不减
        by_cat = {}
        for vid in ordered:
            cat = crawler_llm_intel.get_provider_profile(vid, "", "").get("category", "domestic")
            by_cat.setdefault(cat, []).append(provider_profiles.vendor_rank_index(vid))
        for cat, ranks in by_cat.items():
            self.assertEqual(ranks, sorted(ranks),
                             f"Part[{cat}] 桶内没按 VENDOR_RANK 排：{ranks}")
        # 具体证人：小米（自研 MiMo，rank 靠前）必须排在国内的百度千帆之前
        self.assertLess(ordered.index("xiaomi_mimo"), ordered.index("baidu_qianfan"),
                        "小米 MiMo 应凭模型知名度排在百度千帆前，不该掉到 Part 1 末尾")

    def test_promo_fragment_expired(self):
        f = crawler_llm_intel._promo_fragment_expired
        today = date(2026, 9, 12)
        # 写明截止/结束日期且已过 -> 过期剔除
        self.assertTrue(f("GLM-5.3-Flash 限时五折活动（官方标注截止 2026-09-09 24:00）", today))
        self.assertTrue(f("“邀请奖励”活动已于 2025-11-30 结束", today))
        # 日期在未来 -> 保留
        self.assertFalse(f("限时活动截止 2026-12-31，先到先得", today))
        # 无明确日期（限量/未公布截止日）-> 保留，交人工复核
        self.assertFalse(f("免费试用 30 天，每日限量 100 名", today))
        self.assertFalse(f("代码模型限时免费（官方未公布截止日）", today))

    #: 免费期的终点被写成收费的起点（DeepSeek Search/Fetch 实测措辞），没有截止字样
    DEAD_ONSET = ("**限时免费活动**：Search/Fetch 接口目前未计费，"
                  "将于北京时间 2026 年 11 月 1 日 00:00 起按次收取调用费用。")
    LIVE_TAIL = "实行**峰谷定价**（元/百万 tokens）：deepseek-flash 输出 8.0（高峰）/4.0（空闲）。"

    def test_promo_onset_without_deadline_word(self):
        f = crawler_llm_intel._promo_fragment_expired
        today = date(2026, 11, 4)
        self.assertTrue(f("Search/Fetch 目前未计费，将于北京时间 2026 年 11 月 1 日 00:00 "
                          "起按次收取调用费用", today))
        # 日期还没到 -> 仍是在世的优惠，必须留着
        self.assertFalse(f("将于 2026 年 12 月 1 日起开始收费", date(2026, 11, 4)))
        # 过去的权益起点（自 X 起每日领取）不是到期，不能当过期活动删
        self.assertFalse(f("自 2026-09-18 起每日领取 100 Credits", today))
        # 无 将 的常态计费描述不受影响
        self.assertFalse(f("按 token 计费，每 1,000 次成功请求 5 元", today))

    def test_strip_dead_promos_removes_every_dead_segment(self):
        s = crawler_llm_intel.strip_dead_promos
        today = date(2026, 11, 4)
        self.assertEqual(s(self.LIVE_TAIL + self.DEAD_ONSET, today), self.LIVE_TAIL)
        # 「已于 X 结束」同样是死活动：过期即摘，前端不复述
        self.assertEqual(s("官方公告原文：“邀请奖励”活动已于 2025-11-30 结束", today), "")
        # 摘掉末句后不留悬空的连接标点（句号是句子收尾，留着）
        self.assertEqual(s("现行文档无赠金记载；“邀请奖励”已于 2025-11-30 结束", today),
                         "现行文档无赠金记载")
        self.assertEqual(s("长期活动，截止 2025-01-01。另有无日期优惠", today),
                         "另有无日期优惠")
        # 未来截止日与无日期优惠都留
        self.assertEqual(s("限时五折（截止 2026-12-31）", today), "限时五折（截止 2026-12-31）")
        self.assertEqual(s("每日限量 100 名", today), "每日限量 100 名")
        # 幂等：摘完再摘一次不动
        once = s(self.LIVE_TAIL + self.DEAD_ONSET, today)
        self.assertEqual(s(once, today), once)
        # 非字符串（列表列）原样返回
        self.assertEqual(s(["a", "b"], today), ["a", "b"])

    def test_dead_promo_leaves_both_render_views(self):
        """活动列（README 表）与机读镜像（quotas.json）都不许登已过期的时效承诺。"""
        vid = "deepseek_test_deadpromo"
        prof = {"category": "domestic", "display_name": "DeepSeek", "free_models": [],
                "links": [("官方主页", "")], "openai_compat": True,
                "promotions": self.LIVE_TAIL + self.DEAD_ONSET,
                "free_quota": "无账户赠送", "validity": "按量计费"}
        today = date(2026, 11, 4)
        real = crawler_llm_intel.get_provider_profile
        crawler_llm_intel.get_provider_profile = lambda *a, **k: prof
        try:
            intel = crawler_llm_intel.VendorIntel(
                vendor_id=vid, brand="DeepSeek", homepage="", products=[])
            table = "\n".join(crawler_llm_intel.render_freellm_table(
                intel, crawler_llm_intel.sanitize_profile_view(prof, today), 1))
            rows = crawler_llm_intel.build_quotas_payload(
                [{"id": vid, "brand": "DeepSeek", "homepage": ""}],
                {}).get("vendors", [])
        finally:
            crawler_llm_intel.get_provider_profile = real
        self.assertNotIn("将于北京时间 2026 年 11 月 1 日", table)
        self.assertIn("峰谷定价", table)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("目前未计费", rows[0]["promotions"])
        self.assertIn("峰谷定价", rows[0]["promotions"])
        # 视图归视图，源不动：档案原值仍含那句（AI 核查与证据链要看得到它）
        self.assertIn(self.DEAD_ONSET, prof["promotions"])

    def test_guide_section_picks_and_expiry(self):
        import re
        records = build_records()
        text = "\n".join(crawler_llm_intel.render_guide_section(records))

        self.assertIn("### 0. 懒人首选", text)
        picks_block = text.split("### 1.")[0]
        pick_ids = [vid for vid, meta in provider_profiles.GUIDE_META.items() if meta.get("pick")]
        self.assertEqual(
            len(re.findall(r"^\d+\. \[", picks_block, re.M)), len(pick_ids),
            f"懒人首选数量应与 GUIDE_META 中带 pick 的厂商一致（应为 {len(pick_ids)} 家）")
        # 导语里的数量必须跟 GUIDE_META 一起变：早先硬编码「五家都免绑信用卡」，
        # 名单一改就与标题「这 N 个」自相矛盾（改名单的人不会记得回来改这句话）。
        self.assertIn(f"这 {len(pick_ids)} 家都", picks_block)
        self.assertNotIn("五家都", picks_block)
        for vid in ("zhipu_glm", "siliconflow", "google_gemini"):
            pick = provider_profiles.get_guide_meta(vid)["pick"]
            self.assertIn(pick[:14], text, f"{vid} 的首选推荐语应出现在攻略中")
        # 实名不算门槛：首选清单不得再用「需手机号+实名」给平台贴摩擦标签
        self.assertNotIn("需手机号+实名", text)
        # 四家分级（实名/邮箱同属无条件），不再有「需实名」独立等级
        self.assertIn("免费权益与使用条件", text)
        self.assertNotIn("先认清五类", text)
        # 已过期的限时五折不得出现在任何攻略片段中
        self.assertNotIn("限时五折", text)

    def test_top_picks_require_standing_free_access_and_mark_card_requirements(self):
        records = [record for record in build_records()
                   if record[1].vendor_id in {"zhipu_glm", "siliconflow", "google_gemini", "groq"}]
        updates = {
            "zhipu_glm": {"tiers": ["limited", "onetime"], "signup": "card"},
            "siliconflow": {"tiers": ["permanent", "onetime"]},
            "google_gemini": {"signup": "card"},
            "groq": {"tiers": ["recurring"]},
        }

        def effective_meta(vendor_id):
            return {**provider_profiles.get_guide_meta(vendor_id), **updates[vendor_id]}

        with mock.patch.object(crawler_llm_intel, "get_guide_meta", side_effect=effective_meta):
            guide = "\n".join(crawler_llm_intel.render_guide_section(records)).split("### 1.", 1)[0]
            svg = crawler_llm_intel.render_picks_svg(records)

        for view in (guide, svg):
            self.assertIn("硅基流动", view)
            self.assertIn("Groq Cloud", view)
            self.assertNotIn("智谱 GLM", view)
            self.assertIn("Google Gemini", view)
        self.assertRegex(guide, r"\[Google Gemini\]\([^)]+\)（需绑卡）")
        self.assertEqual(svg.count(">需绑卡</text>"), 1)
        self.assertEqual(svg.count(">无需</text>"), 2)

    def _all_vendor_intel(self):
        return [crawler_llm_intel.VendorIntel(vendor_id=v, brand="", homepage="", products=[])
                for v in provider_profiles.PROVIDER_PROFILES]

    def test_guide_scenarios_are_valid_and_rendered(self):
        """新增场景须同时进入核查白名单与攻略，避免元数据静默失效。"""
        text = crawler_llm_intel.render_guide_block(
            crawler_llm_intel.order_vendor_records(self._all_vendor_intel()))
        scenarios = text.split("### 3. 按场景选", 1)[1].split("### 4.", 1)[0]
        for vid in provider_profiles.GUIDE_META:
            meta = provider_profiles.get_guide_meta(vid)
            for scenario in meta.get("scenarios", []):
                self.assertIn(scenario, ai_review.ALLOWED_SCENARIOS, vid)
            if meta.get("scenarios"):
                name = provider_profiles.get_provider_profile(vid)["display_name"]
                name = re.sub(r"[（(][^（）()]*[)）]\s*$", "", name).strip()
                if meta.get("tiers"):
                    self.assertIn(name, scenarios, f"{vid} 的场景未进入攻略")
                else:
                    self.assertNotIn(name, scenarios, f"{vid} 未确认免费权益却进入攻略")

    def test_picks_svg_covers_every_pick(self):
        """顶部速览图必须是「名单的视图」：每家首选都画进去，且没有漏出 Markdown 记号。"""
        import xml.etree.ElementTree as ET
        svg = crawler_llm_intel.render_picks_svg(
            crawler_llm_intel.order_vendor_records(self._all_vendor_intel()))
        ET.fromstring(svg)  # 非法 XML 的话 GitHub 直接不渲染
        pick_ids = [vid for vid, meta in provider_profiles.GUIDE_META.items() if meta.get("pick")]
        self.assertIn(f"先注册这 {len(pick_ids)} 个", svg)
        for vid in pick_ids:
            name = provider_profiles.get_provider_profile(vid)["display_name"]
            head = re.sub(r"[（(][^（）()]*[)）]\s*$", "", name).strip()
            self.assertIn(head, svg, f"{vid} 没画进速览图")
        self.assertNotIn("**", svg, "SVG 里漏出了 Markdown 加粗记号")
        self.assertNotIn("`", svg, "SVG 里漏出了 Markdown 反引号")

    def test_picks_svg_matches_guide_meta(self):
        """磁盘上的 top-picks.svg 必须与 GUIDE_META 现渲染一致。

        手绘 PNG 时代「改了名单忘了换图」只能靠人记（本期实测漏过一次）；
        现在图是生成物，改推荐后不跑 `--render-only` 就会被这条钉住。
        """
        expected = crawler_llm_intel.render_picks_svg(
            crawler_llm_intel.order_vendor_records(self._all_vendor_intel()))
        path = Path(__file__).resolve().parent / "docs" / "images" / "top-picks.svg"
        self.assertTrue(path.exists(), "docs/images/top-picks.svg 不存在（跑 --render-only 生成）")
        self.assertEqual(path.read_text(encoding="utf-8"), expected,
                         "top-picks.svg 与 GUIDE_META 不同步：改完推荐请跑 --render-only")

    def test_readme_uses_generated_picks_svg(self):
        content = (Path(__file__).resolve().parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/images/top-picks.svg", content,
                      "README 顶部速览图应引用自动生成的 SVG")
        self.assertNotIn("intel-top5.png", content,
                         "旧的 5 家手绘图已废弃（名单一变就过期）")

    def test_guide_render_mode_rewrites_only_the_guide_block(self):
        """`--guide-render` 只动攻略块：块外的正文、图、幂等性都要守住。"""
        import tempfile
        root = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
            records = crawler_llm_intel.order_vendor_records(
                crawler_llm_intel._stub_intel_list(vendors))
            readme = tmpdir / "README.md"
            readme.write_text(
                "# 标题\n\n正文之前\n\n"
                + crawler_llm_intel.render_guide_block(records)
                + "\n\n正文之后\n", encoding="utf-8")
            # 故意塞一个过期的首选，验证会被重排回 GUIDE_META 的现渲染
            # 首选家数由 GUIDE_META 的 pick 条目数动态决定（新增进首选的厂商会改这个数），
            # 使用非数字占位，避免未来首选恰好变成 5 家时测试未制造任何变更。
            text_before = readme.read_text(encoding="utf-8")
            _m = re.search(r"这 (\d+) 家都", text_before)
            self.assertIsNotNone(_m, "攻略块里应有「这 N 家都」首选文案")
            stale = text_before.replace(f"这 {_m.group(1)} 家都", "这 过期 家都")
            readme.write_text(stale, encoding="utf-8")

            rc = crawler_llm_intel.render_guide_only(tmpdir, vendors, readme)
            self.assertEqual(rc, 0)
            text = readme.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("# 标题\n\n正文之前\n"))
            self.assertTrue(text.endswith("\n\n正文之后\n"))
            self.assertIn(f"这 {_m.group(1)} 家都", text)
            self.assertNotIn("这 过期 家都", text)
            self.assertTrue((tmpdir / "docs" / "images" / "top-picks.svg").exists())

            # 同一份源再跑一次：零改写（G5 同款契约）
            before = readme.read_text(encoding="utf-8")
            svg_before = (tmpdir / "docs" / "images" / "top-picks.svg").read_text(encoding="utf-8")
            crawler_llm_intel.render_guide_only(tmpdir, vendors, readme)
            self.assertEqual(readme.read_text(encoding="utf-8"), before)
            self.assertEqual(
                (tmpdir / "docs" / "images" / "top-picks.svg").read_text(encoding="utf-8"),
                svg_before)

    def test_audit_lines_prefer_quota_facts_over_nav(self):
        """审计摘要要挑「带数字的额度行」，别把面包屑/导航词当真事实。"""
        text = "\n".join([
            "模型价格",
            "输入价格（M Tokens）",
            "免费模型 GLM-4.7-Flash 输入免费、输出免费，上下文 200K",
            "限时免费：每 5 小时 120,000 积分",
        ])
        lines = crawler_llm_intel._audit_lines(text, title="模型价格")
        self.assertTrue(lines)
        self.assertNotIn("模型价格", lines)
        self.assertTrue(any("120,000" in ln or "200K" in ln for ln in lines),
                        f"应优先挑出带额度数字的行，实际：{lines}")
        self.assertNotIn("输入价格（M Tokens）", lines, "只有表头的行不该入选")

    def test_tier_rows_value_ordered_not_realname_segmented(self):
        """实名不算门槛：国内永久层进 A，国内一次性进 B；只有绑卡才单列 C。"""
        records = build_records()
        text = "\n".join(crawler_llm_intel.render_guide_section(records))
        rows = {ln.split("|")[1].strip().strip("*"): ln for ln in text.splitlines()
                if ln.startswith("| **")}

        def in_row(label, vid):
            prof = provider_profiles.get_provider_profile(vid)
            dname = prof["display_name"]
            head = dname.split(" (")[0].split("(")[0]
            return head in rows[label]

        # A 类包含国内外可常设使用的免费权益。
        for vid in ("zhipu_glm", "siliconflow", "qoder",
                    "google_gemini", "groq", "openrouter"):
            self.assertTrue(in_row("A. 常设免费权益", vid), f"{vid} 应在 A 类")
        # B 类包含国内外的一次性试用和赠额。
        for vid in ("aliyun_qwen", "moonshot_kimi", "inception_labs", "tongyi_lingma"):
            self.assertTrue(in_row("B. 一次性赠额或试用", vid), f"{vid} 应在 B 类")
        for vid in ("sensetime_sensenova", "poolside", "fireworks_ai", "moss", "qiniu", "iflytek_maas"):
            self.assertTrue(in_row("E. 限时免费 / 公测", vid))
            self.assertFalse(in_row("A. 常设免费权益", vid))
            self.assertFalse(in_row("B. 一次性赠额或试用", vid))
        for vid in ("cohere", "nvidia_nim", "typhoon", "ibm_watsonx"):
            self.assertTrue(in_row("F. 免费评估 / 研究", vid))
            self.assertFalse(in_row("A. 常设免费权益", vid))
        for vid in ("tongyi_lingma", "gcp_vertex_ai", "mistral", "modular_cloud", "novita_ai"):
            self.assertFalse(in_row("A. 常设免费权益", vid))
        for vid in ("xiaomi_mimo", "longcat_meituan", "china_mobile_moma", "stepfun", "mara", "baseten"):
            self.assertFalse(in_row("A. 常设免费权益", vid))
        self.assertFalse(in_row("C. 需绑卡 · 大额云试用金", "gcp_vertex_ai"))
        # C 只装绑卡平台；国内实名平台一律不得进 C
        for vid in ("zhipu_glm", "aliyun_qwen", "siliconflow", "moonshot_kimi"):
            self.assertFalse(in_row("C. 需绑卡 · 大额云试用金", vid), f"{vid} 不应因实名进绑卡类")
        for vid in ("cerebras", "aws_bedrock", "azure_openai"):
            self.assertTrue(in_row("C. 需绑卡 · 大额云试用金", vid), f"{vid} 应在 C 类")
        # Inference.net 免费档实为观测额度（tiers 为空），不出现在任何分级里
        for label in ("A. 常设免费权益", "B. 一次性赠额或试用",
                      "C. 需绑卡 · 大额云试用金"):
            self.assertNotIn("Inference.net", rows[label])


class TestTierCaveats(unittest.TestCase):
    """A 类（无条件长期免费）厂商必须写清免费层的真实边界。

    「全家桶永久免费」式的笼统说法会盖住版本代差、限速与商用限制，
    强制每家提供 tier_caveats 才能进永久/周期层。
    """

    def test_all_permanent_vendors_have_caveats(self):
        # A 类（长期）与 B 类（一次性限时）都属「无条件免费」，限制必须写清
        missing, empty = [], []
        for vid, meta in provider_profiles.GUIDE_META.items():
            tiers = set(meta.get("tiers") or [])
            if not tiers or meta.get("signup") == "card":
                continue
            if not ({"permanent", "recurring", "onetime"} & tiers):
                continue
            prof = provider_profiles.PROVIDER_PROFILES.get(vid, {})
            caveats = prof.get("tier_caveats")
            if caveats is None:
                missing.append(vid)
            elif not isinstance(caveats, list) or not all(
                    isinstance(x, str) and x.strip() for x in caveats):
                empty.append(vid)
        self.assertEqual(missing, [],
                         f"无条件免费（A/B 类）厂商缺少 tier_caveats（免费额度限制未写清）: {missing}")
        self.assertEqual(empty, [],
                         f"tier_caveats 必须是非空字符串列表: {empty}")

    def test_caveats_render_as_table_row(self):
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="zhipu_glm", brand="智谱", homepage="", products=[])
        prof = provider_profiles.get_provider_profile("zhipu_glm")
        table = "\n".join(provider_profiles.render_freellm_table(intel, prof, 1))
        self.assertIn("免费层限制 / 注意事项", table)
        # 关键限制必须出现在渲染产物里：版本代差
        self.assertIn("5.x", table)


class TestTextSanitization(unittest.TestCase):
    """控制字符清洗：抓到的 \x00 不得进入 Markdown 产物（会让 git/grep 判为二进制）。"""

    def setUp(self):
        self.readme_path = Path(__file__).resolve().parent / "README.md"

    def test_sanitize_text_strips_control_chars(self):
        s = crawler_llm_intel.sanitize_text
        self.assertEqual(s("请参考\x00限速与隔离。"), "请参考限速与隔离。")
        self.assertEqual(s("\x00\x08\x0b\x0c\x0e\x7f"), "")
        # \t \n \r 必须保留（块级换行与制表符是文本结构的一部分）
        self.assertEqual(s("a\tb\nc\rd"), "a\tb\nc\rd")
        self.assertEqual(s(""), "")
        self.assertEqual(s(None), "")

    def test_article_construction_sanitizes_all_fields(self):
        a = crawler_llm_intel.Article(title="标题\x00", url="https://x.io/a\x00",
                                      date="2026-09-13", source="RSS\x7f")
        self.assertEqual(a.title, "标题")
        self.assertEqual(a.url, "https://x.io/a")
        self.assertEqual(a.source, "RSS")

    def test_readme_is_pure_text(self):
        """生成的 README 不得含任何控制字符——曾有一次巡检把 \x00 写进 DeepSeek 档案。"""
        content = self.readme_path.read_text(encoding="utf-8")
        bad = {hex(ord(ch)) for ch in content
               if ord(ch) < 0x20 and ch not in "\t\n\r"}
        self.assertEqual(bad, set(), f"README.md 含控制字符: {sorted(bad)}")


class TestEvidenceQuoteLinks(unittest.TestCase):
    """巡检证据引文的链接落地口径：相对地址按出处补全 + 截断不切链接。

    厂商发布的 .md 把站内链接写成 `[Active project](/docs/api-key#google-cloud-projects)`；
    这样的引文原样进 README 既过不了「README 本地链接必须存在」的守卫，读者点了也是 404。
    """

    BASE = "https://aistudio.google.com/docs/billing.md"

    def test_root_relative_href_becomes_absolute(self):
        out = provider_profiles.absolutize_md_links(
            "See [Active project](/docs/api-key#google-cloud-projects) for details.",
            self.BASE)
        self.assertEqual(
            out,
            "See [Active project](https://aistudio.google.com/docs/api-key"
            "#google-cloud-projects) for details.")

    def test_relative_forms_all_absolutized(self):
        cases = {
            "[a](./pricing)": "https://aistudio.google.com/docs/pricing",
            "[a](../free)": "https://aistudio.google.com/free",
            "[a](guide/quickstart)": "https://aistudio.google.com/docs/guide/quickstart",
            "[a](//cdn.x.io/p.png)": "https://cdn.x.io/p.png",
            "![a](/img/x.png)": "https://aistudio.google.com/img/x.png",
        }
        for md, want in cases.items():
            got = provider_profiles.absolutize_md_links(f"引文 {md} 结尾", self.BASE)
            self.assertIn(f"]({want})", got, f"{md} 未按 {self.BASE} 补全: {got}")

    def test_absolute_and_anchor_hrefs_untouched(self):
        for md in ("[a](https://x.io/p)", "[a](http://x.io/p)",
                   "[a](mailto:x@y.z)", "[a](#section)"):
            text = f"前 {md} 后"
            self.assertEqual(provider_profiles.absolutize_md_links(text, self.BASE),
                             text, f"{md} 本就不是相对地址，不该被改写")
        self.assertIn("](https://aistudio.google.com/docs/x)",
                      provider_profiles.absolutize_md_links("前 [a](/docs/x) 后",
                                                             self.BASE))

    def test_no_base_or_no_link_is_a_noop(self):
        text = "[a](/docs/x)"
        self.assertEqual(provider_profiles.absolutize_md_links(text, ""), text)
        plain = "免费额度 100 万 tokens"
        self.assertEqual(provider_profiles.absolutize_md_links(plain, self.BASE), plain)

    def test_trim_never_leaves_split_link_markup(self):
        quote = ("For the free tier, choose a project and read "
                 "[Active project](https://aistudio.google.com/docs/api-key"
                 "#google-cloud-projects) before you claim credits at all.")
        out = provider_profiles._trim_quote(quote, 120)
        self.assertLessEqual(len(out), 120)
        self.assertTrue(out.endswith("…"))
        # 不许漏出没闭合的链接记号
        self.assertNotIn("](", out)
        self.assertEqual(out.count("["), out.count("]"))
        # 被摘掉 URL 的链接保留文字，事实本体不丢
        self.assertIn("Active project", out)

    def test_trim_keeps_short_text_intact(self):
        text = "免费额度 [100 万](https://x.io/p) tokens"
        self.assertEqual(provider_profiles._trim_quote(text, 120), text)

    def test_rendered_evidence_row_has_no_relative_link(self):
        """落进 README 的那一行必须只剩可点的绝对地址。"""
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="google_gemini", brand="Gemini", homepage="", products=[])
        intel.evidence = {"free_tier": [crawler_llm_intel.Snippet(
            text="See [Active project](/docs/api-key#google-cloud-projects) "
                 "for the free tier rules.",
            url=self.BASE, stype="free_quota")]}
        prof = provider_profiles.get_provider_profile("google_gemini")
        # 机翻走真网络且会把结果写进缓存；这里只关心链接口径，原文照抄即可
        with mock.patch.object(provider_profiles, "translate_to_zh",
                               side_effect=lambda t, **k: t):
            row = [ln for ln in provider_profiles.render_freellm_table(intel, prof, 1)
                   if "实时巡检证据" in ln]
        self.assertEqual(len(row), 1, f"证据行没渲染出来: {row}")
        self.assertIn("](https://aistudio.google.com/docs/api-key#google-cloud-projects)",
                      row[0], f"相对地址没补全: {row[0]}")
        for text, target in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", row[0]):
            self.assertTrue(target.startswith("http"),
                            f"证据行漏出非绝对地址: [{text}]({target})")

    def test_evidence_row_translates_body_with_model_numbers(self):
        """证据行必须汉化整句英文，含型号串不能退回原文。

        这是「证据行中文占比过低」的渲染层门禁：全库扫 README 会被存量脏行
        一起挡红，故在渲染入口钉住行为，存量由后续巡检逐步刷成中文。
        """
        sentences = (
            "Sign up today and unlock AI compute, storage, and managed K8s, built for your business.",
            "Example: Let's say your RPM = 50 and your TPM = 200K for the free tier.",
            "Don't panic! Every new API key comes with 10M free tokens!",
        )
        saved_cache = dict(provider_profiles._TRANS_CACHE)
        try:
            for sentence in sentences:
                provider_profiles._TRANS_CACHE.pop(sentence, None)
                intel = crawler_llm_intel.VendorIntel(
                    vendor_id="akamai_cloud", brand="Akamai Cloud",
                    homepage="", products=[])
                intel.evidence = {"signup_bonus": [crawler_llm_intel.Snippet(
                    text=sentence, url=self.BASE, stype="free_quota")]}
                prof = provider_profiles.get_provider_profile("akamai_cloud")
                with mock.patch.object(provider_profiles, "_gtx_translate",
                                       return_value="已译成中文的证据句。"):
                    rows = [ln for ln in provider_profiles.render_freellm_table(
                        intel, prof, 70) if "实时巡检证据" in ln]
                self.assertEqual(len(rows), 1, sentence)
                self.assertIn("已译成中文的证据句", rows[0], sentence)
                self.assertNotIn(sentence[:25], rows[0], sentence)
        finally:
            provider_profiles._TRANS_CACHE.clear()
            provider_profiles._TRANS_CACHE.update(saved_cache)


class TestEvidenceKeyContract(unittest.TestCase):
    """巡检证据分组键契约：展示顺序里的键必须真实存在于 KEYWORD_GROUPS。

    历史 bug：render_freellm_table 曾读取 trial_bonus / monthly_sub / promotions /
    constraints 四个不存在的分组名，导致免费额度表只剩 free_tier 一类证据。
    """

    def test_display_order_keys_exist_in_keyword_groups(self):
        group_keys = {key for key, _label, _kw in crawler_llm_intel.KEYWORD_GROUPS}
        missing = [k for k in provider_profiles.EVIDENCE_DISPLAY_ORDER
                   if k not in group_keys]
        self.assertEqual(missing, [], f"证据展示键在 KEYWORD_GROUPS 中不存在: {missing}")

    def test_render_reads_evidence_keys_via_order_constant(self):
        """证据分组只能经 EVIDENCE_DISPLAY_ORDER 读取，禁止再硬编码分组名列表。"""
        src = Path(provider_profiles.__file__).read_text(encoding="utf-8")
        self.assertIn("for key in EVIDENCE_DISPLAY_ORDER:", src)
        # 旧写法是 for key in ["free_tier", "trial_bonus", ...] 这样的字面量列表
        self.assertNotIn('for key in [', src)


class TestEndpointTable(unittest.TestCase):
    """一键接入速查表：表体由 provider_profiles.openai_compat 驱动，不再硬编码。"""

    def test_endpoint_table_rows_match_profiles(self):
        records = build_records()
        text = "\n".join(crawler_llm_intel.render_guide_section(records))

        self.assertIn("| 平台名称 | 免费额度简述 |", text)
        table = text.split("| 平台名称 | 免费额度简述 |")[1].split("\n## ")[0]
        rows = [ln for ln in table.splitlines() if ln.startswith("| **")]

        expected = []
        for _idx, _intel, prof in records:
            oc = prof.get("openai_compat")
            if isinstance(oc, dict) and oc.get("base_url"):
                expected.append(oc["base_url"])
        self.assertGreaterEqual(len(expected), 9, "应有至少 9 家 OpenAI 兼容厂商")
        self.assertEqual(len(rows), len(expected),
                         "表体行数必须等于带 openai_compat.base_url 的厂商数")

        # 每个 base_url 都必须在表里出现，且不得在渲染代码里硬编码
        for base in expected:
            self.assertIn(base, table, f"{base} 未出现在一键接入表")
        crawler_src = Path(crawler_llm_intel.__file__).read_text(encoding="utf-8")
        self.assertNotIn("open.bigmodel.cn/api/paas/v4 |", crawler_src,
                         "端点表不应在 crawler 里硬编码厂商行")

    def test_endpoint_field_shape(self):
        """openai_compat 字段必须齐全：缺字段会渲染出空链接。"""
        required = {"base_url", "api_key_url", "models"}
        bad = []
        for _idx, _intel, prof in build_records():
            oc = prof.get("openai_compat")
            if not isinstance(oc, dict):
                continue
            miss = required - set(oc)
            if miss:
                bad.append(f"{prof.get('display_name')} 缺 {sorted(miss)}")
        self.assertEqual(bad, [], f"openai_compat 字段不完整: {bad}")


def _gemini_resp(status, message="", details=None):
    """构造 Gemini generateContent 的假响应：200 带候选文本，其余带 error 体。"""
    if status == 200:
        payload = {"candidates": [{"content": {"parts": [{"text": "{}"}]},
                                   "finishReason": "STOP"}]}
    else:
        payload = {"error": {"code": status, "message": message,
                             "details": details or []}}
    # 429/5xx 附带 Retry-After，保证退避等待被封顶在 1s（配合 setUp 里的 sleep 打桩）
    headers = {} if status == 200 else {"retry-after": "1"}
    return types.SimpleNamespace(status_code=status, text=json.dumps(payload),
                                 json=lambda: payload, headers=headers)


class TestGeminiFallbackChain(unittest.TestCase):
    """ai_review 免费层备选链：模型可用性、限流分流、故障判定与墙钟预算"""

    def setUp(self):
        self.orig_sleep = ai_review.time.sleep
        self.orig_fallback = ai_review.GEMINI_FALLBACK_MODELS
        ai_review.time.sleep = lambda seconds: None
        self.requests = []      # 实际请求到的模型（按序）
        self.script = []        # 预置响应序列，用尽后默认返回 200

    def tearDown(self):
        ai_review.time.sleep = self.orig_sleep
        ai_review.GEMINI_FALLBACK_MODELS = self.orig_fallback

    def _fake_post(self, url, headers=None, json=None, timeout=None):
        self.requests.append(url.rsplit("/", 1)[1].replace(":generateContent", ""))
        if self.script:
            status, message = self.script.pop(0)
            return _gemini_resp(status, message)
        return _gemini_resp(200)

    def _run(self, fallback=None, preferred=""):
        """跑一次 call_llm_gemini；fallback 用于把备选链收窄以聚焦断言。"""
        if fallback is not None:
            ai_review.GEMINI_FALLBACK_MODELS = list(fallback)
        patcher = mock.patch.object(ai_review.requests, "post", self._fake_post)
        patcher.start()
        self.addCleanup(patcher.stop)
        return ai_review.call_llm_gemini("prompt", api_key="test-key", model=preferred)

    # -- 备选链结构 -------------------------------------------------------

    def test_fallback_chain_is_stable_free_tier_models_only(self):
        """不纳入 preview 模型；完整 Flash 系在前按新到旧，Lite 系垫底。"""
        chain = ai_review.gemini_candidate_models("")
        self.assertEqual(chain[0], ai_review.GEMINI_DEFAULT_MODEL)
        for m in chain:
            self.assertNotIn("preview", m, "preview 模型仅约两周弃用通知，不适合长期兜底")
            self.assertTrue(m.startswith("gemini-"), m)

        full = [m for m in chain if not m.endswith("-lite")]
        lite = [m for m in chain if m.endswith("-lite")]
        self.assertGreater(len(lite), 0, "备选链应包含 Lite 模型作为最后兜底")
        self.assertLess(max(chain.index(m) for m in full),
                        min(chain.index(m) for m in lite),
                        "完整 Flash 系应排在 Lite 系之前")

        def version(m):
            num = m[len("gemini-"):].split("-")[0]
            return tuple(int(x) for x in num.split("."))

        self.assertEqual(full, sorted(full, key=version, reverse=True),
                         "完整 Flash 系应按版本新到旧排列")
        self.assertEqual(lite, sorted(lite, key=version, reverse=True),
                         "Lite 系应按版本新到旧排列")

    def test_candidate_models_pins_preferred_first_and_dedups(self):
        self.assertEqual(ai_review.gemini_candidate_models(""),
                         [ai_review.GEMINI_DEFAULT_MODEL,
                          *ai_review.GEMINI_FALLBACK_MODELS])
        cands = ai_review.gemini_candidate_models("gemini-3.6-flash")
        self.assertEqual(cands[0], "gemini-3.6-flash", "AI_REVIEW_MODEL 应钉死首选")
        self.assertEqual(len(cands), len(set(cands)), "备选链不应重复请求同一模型")

    def test_fallback_chain_documented_in_readme_and_contributing(self):
        """备选链改动必须同步 README / CONTRIBUTING，防止文档与代码漂移。"""
        root = Path(__file__).resolve().parent
        chain = ai_review.gemini_candidate_models("")
        for name in ("README.md", "CONTRIBUTING.md"):
            text = (root / name).read_text(encoding="utf-8")
            for m in chain:
                self.assertIn(m, text, f"{name} 未列出备选模型 {m}")

    # -- 限流分流 ---------------------------------------------------------

    def test_sustained_rpm_limit_falls_through_to_next_model(self):
        """RPM/TPM 按模型独立计量：退避不缓解应换模型，而不是放弃整批。"""
        self.script = [(429, "Too many requests per minute")] * (
            ai_review.MAX_RATE_RETRIES + 1) + [(200, "")]
        out = self._run(fallback=["gemini-2.5-flash"])
        self.assertEqual(json.loads(out), {})
        self.assertEqual(self.requests[0], ai_review.GEMINI_DEFAULT_MODEL)
        self.assertEqual(self.requests[-1], "gemini-2.5-flash")
        self.assertEqual(len(self.requests), ai_review.MAX_RATE_RETRIES + 2,
                         "首选退避耗尽后应切到备选，而非直接终止")

    def test_daily_rpd_limit_aborts_without_fallback(self):
        """RPD 按项目共享：换模型无意义，必须立即终止且不消耗其他模型调用。"""
        self.script = [(429, "Resource has been exhausted (quota) per day for requests.")]
        with self.assertRaises(ai_review.AiQuotaExhausted):
            self._run(fallback=["gemini-2.5-flash"])
        self.assertEqual(self.requests, [ai_review.GEMINI_DEFAULT_MODEL])

    def test_all_models_rate_limited_is_reported_as_quota(self):
        """备选链全部限流 → 按额度耗尽整批终止（不是笼统的模型不可用）。"""
        self.script = [(429, "Too many requests per minute")] * 20
        with self.assertRaises(ai_review.AiQuotaExhausted):
            self._run(fallback=["gemini-3.7-flash", "gemini-2.5-flash-lite"])
        self.assertEqual(len(self.requests),
                         (ai_review.MAX_RATE_RETRIES + 1) * 3,
                         "3 个候选 × 每个退避耗尽")

    def test_model_missing_falls_through_but_config_error_is_fatal(self):
        self.script = [(404, "models/gemini-3.8-flash was not found or not valid"),
                       (401, "API key not valid. Please pass a valid API key.")]
        with self.assertRaises(ai_review.AiReviewError) as ctx:
            self._run(fallback=["gemini-2.5-flash"])
        self.assertEqual(self.requests, [ai_review.GEMINI_DEFAULT_MODEL, "gemini-2.5-flash"])
        self.assertIn("401", str(ctx.exception), "401 应立即报错，不应继续换模型")

    # -- 故障判定与预算 ---------------------------------------------------

    def test_two_consecutive_5xx_is_reported_as_outage(self):
        """连续两个模型都 5xx：疑似 Google 侧整体故障，换厂商也会失败。"""
        self.script = [(503, "upstream unavailable")] * 6
        with self.assertRaises(ai_review.AiServiceOutage):
            self._run(fallback=["gemini-3.7-flash", "gemini-2.5-flash"])
        self.assertEqual(len(self.requests), ai_review.MAX_TRANSIENT_RETRIES + 2)

    def test_wall_clock_budget_stops_a_slow_review(self):
        """备选链变长后，超时重试叠加不能拖垮整轮巡检。"""
        ai_review.MAX_REVIEW_WALL_SECONDS = 30
        orig_monotonic = ai_review.time.monotonic
        ticks = iter([1000, 1200, 5000])
        ai_review.time.monotonic = lambda: next(ticks)
        self.addCleanup(setattr, ai_review.time, "monotonic", orig_monotonic)
        with self.assertRaises(ai_review.AiReviewError) as ctx:
            self._run(fallback=["gemini-2.5-flash"])
        self.assertIn("墙钟预算", str(ctx.exception))
        self.assertEqual(self.requests, [], "超预算不应发出任何请求")


class TestCallLlmTextChannel(unittest.TestCase):
    """正文翻译的纯文本通路：与 call_llm 共用后端，但不套 JSON 模式、换 system、放宽 max_tokens。"""

    def _capture_post(self, text_out="正文译文"):
        """打桩 requests.post，记录请求体并返回带纯文本的 Gemini 响应。"""
        import json as _json
        captured = {}

        def fake_post(url, headers=None, json=None, timeout=None):
            captured["url"] = url
            captured["body"] = json
            payload = {"candidates": [{"content": {"parts": [{"text": text_out}]},
                                       "finishReason": "STOP"}]}
            return types.SimpleNamespace(status_code=200, text=_json.dumps(payload),
                                         json=lambda: payload, headers={})
        patcher = mock.patch.object(ai_review.requests, "post", fake_post)
        patcher.start()
        self.addCleanup(patcher.stop)
        return captured

    def test_text_mode_uses_plain_mime_custom_system_and_bigger_tokens(self):
        captured = self._capture_post()
        out = ai_review.call_llm_text("原文", system="你是译者", api_key="k",
                                      backend="gemini")
        self.assertEqual(out, "正文译文")
        gen = captured["body"]["generationConfig"]
        self.assertEqual(gen["responseMimeType"], "text/plain",
                         "正文要原样 markdown，不能被强制成 JSON")
        self.assertEqual(gen["maxOutputTokens"], ai_review.BODY_MAX_TOKENS)
        self.assertEqual(captured["body"]["systemInstruction"]["parts"][0]["text"],
                         "你是译者", "system 必须是调用方给的译者提示，而非情报核查员")

    def test_json_channel_still_forces_json_and_reviewer_system(self):
        """档案核查仍走带核查 system 的 JSON 通路。"""
        captured = self._capture_post(text_out='{"ok": true}')
        ai_review.call_llm("prompt", api_key="k", backend="gemini")
        gen = captured["body"]["generationConfig"]
        self.assertEqual(gen["responseMimeType"], "application/json")
        self.assertEqual(gen["maxOutputTokens"], ai_review.MAX_TOKENS)
        self.assertEqual(captured["body"]["systemInstruction"]["parts"][0]["text"],
                         ai_review.SYSTEM_PROMPT)


class TestAiBodiesCli(unittest.TestCase):
    """crawler main(["--ai-bodies"]) 维护子命令：LLM 通道接线、缺 key 不崩、译量有界。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.root
        self._orig_key = os.environ.get("GEMINI_API_KEY")
        self.slug = "ab12cd34ef56"
        (self.root / "docs/feeds").mkdir(parents=True)
        (self.root / "docs/articles/openai").mkdir(parents=True)
        en_rel = f"docs/articles/openai/{self.slug}.en.md"
        ft.write_body_doc(self.root / en_rel,
                          {"status": "ok", "url": "https://a/p", "title": "Eng",
                           "original_title": "Original: AI & APIs"},
                          "This is an English article body with enough words.")
        bodies = {f"openai\thttps://a/p": {"slug": self.slug, "en_path": en_rel,
                  "en_status": "ok", "zh_path": "", "zh_status": "", "translator": "",
                  "title": "中文标题", "date": "", "captured": ""}}
        ft.save_bodies(self.root / "docs/feeds/bodies.json", bodies)

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        if self._orig_key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = self._orig_key
        self.temp.cleanup()

    def _run(self):
        return crawler_llm_intel.main(["--ai-bodies"])

    def test_translates_pending_and_marks_llm(self):
        os.environ["GEMINI_API_KEY"] = "test-key"
        with mock.patch.object(ai_review, "call_llm_text",
                               return_value="这是一篇中文正文的完整翻译内容。"):
            rc = self._run()
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        e = saved[f"openai\thttps://a/p"]
        self.assertEqual(e["zh_status"], "translated")
        self.assertEqual(e["translator"], "llm")
        fm, _ = ft.read_body_doc(self.root / e["zh_path"])
        self.assertEqual(fm["original_title"], "Original: AI & APIs")

    def test_no_key_disables_without_crash(self):
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("ANTHROPIC_API_KEY", None)
        rc = self._run()   # 缺 key：打印禁用、返回 0，不抛异常、不动 ledger
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(saved[f"openai\thttps://a/p"]["zh_status"], "")

    def test_limit_bounds_translation(self):
        # 再塞 4 篇 pending，limit=1 只译一篇
        bodies = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        for i in range(4):
            slug = f"l{i:011d}"
            rel = f"docs/articles/openai/{slug}.en.md"
            ft.write_body_doc(self.root / rel, {"status": "ok", "url": f"https://a/{i}"},
                              "English body words here plenty.")
            bodies[f"openai\thttps://a/{i}"] = {"slug": slug, "en_path": rel,
                "en_status": "ok", "zh_path": "", "zh_status": "", "translator": "",
                "title": "T", "date": "", "captured": ""}
        ft.save_bodies(self.root / "docs/feeds/bodies.json", bodies)
        os.environ["GEMINI_API_KEY"] = "test-key"
        with mock.patch.object(ai_review, "call_llm_text",
                               return_value="这是一段足够长的中文翻译正文内容。"):
            rc = crawler_llm_intel.main(["--ai-bodies", "--ai-bodies-limit", "1"])
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        translated = [k for k, e in saved.items() if e["zh_status"] == "translated"]
        self.assertEqual(len(translated), 1, "--ai-bodies-limit 必须封顶单日译量")


class TestEvidenceQualityGuards(unittest.TestCase):
    """证据提取的反污染：链接发现排除营销页，事实行过滤样板 / 示例提示词文本"""

    def test_discovery_blocks_singular_case_study_path(self):
        # 回归：HARD_BAD_PATH 曾写作 case-studies?，只匹配复数，
        # /resources/case-study/<slug>（含 cost 字样）漏网后营销文案被当成证据
        bad = [
            "https://www.anyscale.com/resources/case-study/slug-with-cost",
            "https://example.com/case-studies/a",
            "https://example.com/events/ai-night",
            "https://example.com/whitepaper/gpu",
            "https://example.com/careers/engineer",
        ]
        good = [
            "https://example.com/pricing",
            "https://example.com/free-tier",
            "https://docs.example.com/billing/pricing",
        ]
        for url in bad:
            self.assertEqual(crawler_llm_intel.score_links(
                [(url, "x")], "https://example.com/"), [], url)
        scored = {u for _, u, _ in crawler_llm_intel.score_links(
            list((u, "x") for u in good), "https://example.com/")}
        self.assertEqual(scored, set(good))

    def test_fact_line_rejects_boilerplate_and_demo_prompts(self):
        reject = [
            "-上下文：我想推广公司的新产品。我的公司名为：智谱，"
            "新产品名为：ChatGLM 大模型，是一款面向大众的 AI 产品。",
            "此 cookie 对于在网站上进行信用卡交易是必需的。该服务由 Stripe.com 提供。",
            "你是一个专业的文案助手，请帮我写一段推广语。",
        ]
        accept = [
            "开始使用 25 个免费积分。在您的帐户页面上检查您的积分余额并购买额外的积分。",
            "免费套餐的运行有速率限制，大多数型号每分钟最多 40 个请求 (RPM)。",
            "停止新用户注册及充值服务，保留账号登录、账单查询和调用明细查询。",
            "邀请好友注册认证，狂得 2 亿最新模型 Tokens！",
        ]
        for line in reject:
            self.assertFalse(crawler_llm_intel._is_fact_line(line), line[:30])
        for line in accept:
            self.assertTrue(crawler_llm_intel._is_fact_line(line), line[:30])

    def test_cta_without_free_semantics_is_not_evidence(self):
        """型号里的数字不能顶替免费语义：纯营销 CTA 不进证据行。"""
        self.assertFalse(crawler_llm_intel._is_fact_line(
            "Sign up today and unlock AI compute, storage, and managed K8s, "
            "built for your business."))
        self.assertTrue(crawler_llm_intel._is_fact_line(
            "Get started with 25 free credits and check your balance on the account page."))


# 仅允许排除会破坏 CI 自身状态的测试类。TestCrawlerCleanup 已隔离到临时目录。
CI_EXCLUDED_CLASSES: tuple[str, ...] = ()


def ci_suite() -> unittest.TestSuite:
    """CI 用测试集 = 全部用例 − `CI_EXCLUDED_CLASSES`（现为空集，即全部用例都进 CI）。

    刻意**从全量推导**而不是写死类名：以后新增测试类会自动进 CI，不需要谁记得回来
    改 workflow —— 手写清单的下一步就是漂移（新加的守卫静默地不在 CI 里跑，
    而这正是本函数要防的那类问题）。
    """
    def walk(suite):
        out = unittest.TestSuite()
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                out.addTest(walk(item))
            elif type(item).__name__ not in CI_EXCLUDED_CLASSES:
                out.addTest(item)
        return out

    return walk(unittest.TestLoader().discover(str(Path(__file__).resolve().parent)))


class TestCiSuite(unittest.TestCase):
    """`ci_suite()` 的取集规则：全部用例减去会破坏 CI 自身状态的那一类。

    取集若失配，后果是**静默**的 —— 少跑一批守卫不会有任何提示，直到某天回归
    溜到提交之后才被发现。所以规则本身也要有守卫。
    """

    @staticmethod
    def _ids(suite) -> list[str]:
        out: list[str] = []
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                out.extend(TestCiSuite._ids(item))
            else:
                out.append(item.id())
        return out

    def test_covers_discovered_tests(self):
        """逐条对账本地 discovery，新增 test_*.py 也要进入 CI。"""
        ids = self._ids(ci_suite())
        discovered = unittest.TestLoader().discover(str(Path(__file__).resolve().parent))
        expected = [i for i in self._ids(discovered)
                    if i.rsplit(".", 2)[-2] not in CI_EXCLUDED_CLASSES]
        self.assertTrue(ids, "CI 测试集不能为空")
        self.assertCountEqual(ids, expected)

    def test_cleanup_test_is_ci_safe(self):
        """清理标记的测试已隔离到临时目录，CI 应当覆盖它。"""
        self.assertNotIn("TestCrawlerCleanup", CI_EXCLUDED_CLASSES,
                         "该测试已改为在临时目录里跑，不该再被排除")
        ids = self._ids(ci_suite())
        self.assertTrue(any("TestCrawlerCleanup" in i for i in ids),
                        "TestCrawlerCleanup 必须真的在 CI 测试集里，否则这段清理逻辑零覆盖")


class TestSpaShellDetection(unittest.TestCase):
    """SPA 外壳判定不得误伤「挂载点里有服务端渲染内容」的页面。

    Regression: trae.cn 定价页是完整 SSR、中文密集（可见正文 ~1.5k 字），
    旧规则只要 HTML 里出现 id="root" 字样就判外壳 sparse，导致它进不了快照、
    本地 --no-browser 巡检报「内容过少」。
    """

    def test_nonempty_mount_is_not_shell(self):
        html = ('<html><body><div id="root"><!--$-->'
                '<div class="container">免费 Free ¥0 每月 500 积分</div>'
                '</body></html>')
        self.assertIsNone(crawler_llm_intel.SPA_EMPTY_MOUNT.search(html))
        self.assertIsNone(crawler_llm_intel.SPA_HTML_MOUNT.search(html))

    def test_empty_mount_with_noscript_is_shell(self):
        html = ('<html><body><div id="root">  <noscript>You need JS</noscript>'
                '<script src="/a.js"></script></div></body></html>')
        self.assertIsNotNone(crawler_llm_intel.SPA_EMPTY_MOUNT.search(html))

    def test_html_level_mount_id_is_shell(self):
        """build.nvidia.com 形态：挂载 id 直接挂在 <html> 上。"""
        html = '<html class="nv-dark" id="app" lang="en"><head></head></html>'
        self.assertIsNotNone(crawler_llm_intel.SPA_HTML_MOUNT.search(html))


class TestSignupEnum(unittest.TestCase):
    """signup 是「注册通道 / 门槛」枚举，phone 必须被全链路认得。

    Regression（issue #9）：枚举只认 email/card，国内手机号注册的厂商一律被
    记成 email；浏览页也只渲染 card —— 值错了，值对了照样显示不出来。
    phone 与 email 同属**免卡常规注册**，只有 card 是真门槛，所以 A/B 类
    分级（signup != card）与 TestTierCaveats 的判定不许跟着变。
    """

    # 含空串：厂商不在白嫖攻略里时 signup 留空，是合法状态
    ALLOWED = {"", "email", "phone", "card"}

    @staticmethod
    def _root():
        return Path(crawler_llm_intel.__file__).resolve().parent

    def _effective_signup(self):
        """基线与 AI overlay 合并后的实际取值（以磁盘为准）。"""
        root = self._root()
        overrides = json.loads((root / "profile_overrides.json").read_text(encoding="utf-8"))
        ids = set(provider_profiles.GUIDE_META) | set(overrides)
        return {vid: provider_profiles.get_guide_meta(vid).get("signup", "")
                for vid in ids}

    def test_ai_review_allows_phone_and_rejects_unknown(self):
        """AI 核查白名单与提示词都要认 phone，未知枚举值必须拒绝。"""
        self.assertIn("phone", ai_review.ALLOWED_SIGNUP)
        self.assertIn("signup 取值 email/phone/card", ai_review.SYSTEM_PROMPT)
        corpus = {"https://bigmodel.cn": ["智谱 AI 开放平台面向新用户赠送 2000 万 tokens 资源包，Flash 全家桶永久 0 元免费。"]}
        patch = {
            "changed": True, "summary": "注册改为手机号",
            "fields": {"free_quota": "2000 万 tokens 资源包"},
            "evidence": [{"quote": "新用户赠送 2000 万 tokens 资源包",
                          "url": "https://bigmodel.cn"}],
            "guide_meta": {"tiers": ["permanent"], "signup": "phone",
                           "scenarios": ["code"]},
        }
        res = ai_review.validate_patch(patch, corpus)
        self.assertEqual(res["guide_meta"]["signup"], "phone")
        bad = dict(patch, guide_meta={"signup": "wechat"})
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(bad, corpus)

    def test_all_signup_values_are_in_enum(self):
        """GUIDE_META + AI 补丁里出现的值必须是闭集内的枚举。"""
        bad = {vid: val for vid, val in self._effective_signup().items()
               if val not in self.ALLOWED}
        self.assertEqual(bad, {}, f"signup 出现未登记的枚举值: {bad}")

    def test_phone_only_for_cn_vendors(self):
        """phone 只给国内厂商（category=domestic 或 region=cn）。"""
        bad = []
        for vid, val in self._effective_signup().items():
            if val != "phone":
                continue
            meta = provider_profiles.get_guide_meta(vid)
            prof = provider_profiles.get_provider_profile(vid)
            if prof.get("category") != "domestic" and meta.get("region") != "cn":
                bad.append(vid)
        self.assertEqual(bad, [], f"非国内厂商被标成手机号注册: {bad}")

    def test_phone_vendor_stays_in_free_tier_group(self):
        """改成 phone 不许把厂商从 A/B 类「免卡」分级里踢出去。"""
        base = provider_profiles.get_guide_meta("modelscope")
        intel_list = [crawler_llm_intel.VendorIntel(
            vendor_id=v, brand=v, homepage="", products=[])
            for v in provider_profiles.PROVIDER_PROFILES]
        with mock.patch.dict(provider_profiles.GUIDE_META,
                            {"modelscope": dict(base, signup="phone")}):
            block = crawler_llm_intel.render_guide_block(
                crawler_llm_intel.order_vendor_records(intel_list))
        row_a = next(line for line in block.splitlines()
                     if line.startswith("| **A."))
        self.assertIn("ModelScope", row_a)

    def test_quotas_payload_carries_phone(self):
        """build_quotas_payload 必须原样把 phone 带进机读镜像。"""
        vendor = {"id": "modelscope", "brand": "ModelScope",
                  "homepage": "https://modelscope.cn"}
        base = provider_profiles.get_guide_meta("modelscope")
        with mock.patch.dict(provider_profiles.GUIDE_META,
                            {"modelscope": dict(base, signup="phone")}):
            row = crawler_llm_intel.build_quotas_payload([vendor], {})["vendors"][0]
        self.assertEqual(row["signup"], "phone")

    def test_committed_quotas_signup_matches_guide_meta(self):
        """quotas.json 是 GUIDE_META 的视图：改 signup 忘了 --render-only 就拦下。"""
        root = self._root()
        feed = root / "docs" / "feeds" / "quotas.json"
        if not feed.exists():          # 精简检出 / fork 无机读镜像时不硬失败
            self.skipTest("仓库无 quotas.json，跳过实产物校验")
        committed = {r["id"]: r["signup"] for r in
                     json.loads(feed.read_text(encoding="utf-8"))["vendors"]}
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        fresh = {r["id"]: r["signup"] for r in
                 crawler_llm_intel.build_quotas_payload(vendors, {})["vendors"]}
        self.assertEqual(
            committed, fresh,
            "docs/feeds/quotas.json 的 signup 与 GUIDE_META 不同步——"
            "跑 python crawler_llm_intel.py --render-only 重排视图")

    def test_browser_page_renders_phone(self):
        """浏览页必须给 phone 出「手机号注册」徽章，别只认 card。"""
        html = (self._root() / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("v.signup === 'phone'", html)
        self.assertIn("手机号注册", html)
        self.assertIn("v.signup === 'card'", html)


class TestQuotasIndex(unittest.TestCase):
    """「免费额度与活动一览」的机读镜像 quotas.json。"""

    def _yaml_vendors(self):
        root = Path(__file__).resolve().parent
        vendors, _sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        return vendors

    def test_payload_fields_and_part_mapping(self):
        vendors = [{"id": "trae", "brand": "Trae", "homepage": "https://www.trae.cn/"}]
        payload = crawler_llm_intel.build_quotas_payload(vendors, {})
        row = payload["vendors"][0]
        self.assertEqual(payload["count"], 1)
        self.assertEqual(row["part"], 4, "tools 必须是 Part 4")
        self.assertEqual(row["anchor"], crawler_llm_intel.vendor_anchor(
            1, provider_profiles.get_provider_profile("trae")))
        self.assertEqual(row["homepage"], "https://www.trae.cn/")
        self.assertIn("promotions", row)
        self.assertIsNone(row["openai_compat"])

    def test_reviewed_date_carried(self):
        payload = crawler_llm_intel.build_quotas_payload(
            [{"id": "trae", "brand": "Trae", "homepage": "https://www.trae.cn/"}],
            {"trae": "2026-09-20"})
        self.assertEqual(payload["vendors"][0]["reviewed"], "2026-09-20")

    def test_every_vendor_part_matches_readme_ordering(self):
        """part 编号必须与 README 章节一致：桶序 domestic→international→cloud→tools。"""
        payload = crawler_llm_intel.build_quotas_payload(self._yaml_vendors(), {})
        parts = [r["part"] for r in payload["vendors"]]
        self.assertEqual(parts, sorted(parts),
                         "quotas.json 的 part 必须单调不减（README 章节同序）")
        self.assertEqual(max(parts), 4)

    def test_covers_every_yaml_vendor(self):
        """一览必须是全集：漏一家 = 页面上查无此厂商，且没有任何报错。

        2026-09 的回归：quotas.json 曾跟着 intel_list 出，而 intel_list 在
        --rebuild-only / 核查包快进下只含有博客归档的那部分厂商，线上一度少掉一半，
        国内平台若干家与整条 Part 4 工具线静默消失。
        """
        vendors = self._yaml_vendors()
        payload = crawler_llm_intel.build_quotas_payload(vendors, {})
        self.assertEqual(payload["count"], len(vendors))
        self.assertEqual({r["id"] for r in payload["vendors"]},
                         {v["id"] for v in vendors})
        self.assertEqual([r["rank"] for r in payload["vendors"]],
                         list(range(1, len(vendors) + 1)), "rank 必须连续，锚点才不串号")

    def test_anchors_match_readme_headings(self):
        """rank/anchor 要能真的跳到 README 里那一家的章节。"""
        root = Path(__file__).resolve().parent
        readme = (root / "README.md").read_text(encoding="utf-8")
        payload = crawler_llm_intel.build_quotas_payload(self._yaml_vendors(), {})
        headings = {crawler_llm_intel._gh_slug(m.group(0))
                    for m in re.finditer(r"^### \d+\. .+$", readme, re.M)}
        self.assertTrue(headings, "README 里没解析到厂商章节，先修测试本身")
        for row in payload["vendors"]:
            self.assertIn(row["anchor"], headings,
                          f"{row['id']} 的锚点 {row['anchor']} 在 README 里不存在")

    def test_gh_slug_matches_github_for_spaces_around_removed_punctuation(self):
        """标点删掉后留下的空格必须各变一个连字符，不能折叠成一个。

        期望值取自线上 README 渲染后的 `user-content-*` id（GitHub 只做
        「删标点 + 空格换连字符」，连续空格会保留成 `--`）。折叠版本的
        锚点不存在，点击厂商名只会停在 README 顶部。
        """
        cases = {
            "6. 火山引擎 (火山方舟 / 豆包)": "6-火山引擎-火山方舟--豆包",
            "54. Azure OpenAI / Azure AI Foundry": "54-azure-openai--azure-ai-foundry",
            "62. Qoder (Agentic Coding Platform · 国际版)":
                "62-qoder-agentic-coding-platform--国际版",
            "1. DeepSeek (深度求索)": "1-deepseek-深度求索",
            "3. 智谱 GLM": "3-智谱-glm",
        }
        for heading, want in cases.items():
            self.assertEqual(crawler_llm_intel._gh_slug(heading), want, heading)


class TestBrowsePageDesignContract(unittest.TestCase):
    """docs/index.html 的设计契约守卫；DESIGN.md 是同一份契约的文字版。

    2026-09-28 Design QA 查出的四类问题都会静默复发（页面没有构建、没有组件库，
    坏了不报错）：页签与面板的 ARIA 关联、字号标度、常驻 chrome、空结果文案。
    """

    @classmethod
    def setUpClass(cls):
        page = (Path(__file__).resolve().parent / "docs" / "index.html").read_text(
            encoding="utf-8")
        cls.page = page
        cls.style = re.search(r"<style>(.*?)</style>", page, re.S).group(1)

    def _rule(self, selector):
        m = re.search(r"\n\s*" + re.escape(selector) + r"[^{]*\{([^}]*)\}", self.style)
        self.assertIsNotNone(m, f"CSS 里找不到 {selector} 规则")
        return m.group(1)

    def test_free_models_string_does_not_break_search(self):
        """`free_models` 的上游（provider 档案 / overrides 手写）允许是字符串。

        字符串没有 `.join`，异常会打断整个 filter 回调 —— 表现是「一搜索整个
        一览变空」，且页面没有构建、坏了不报错。守卫：搜索与渲染都必须走
        `FLI.asList` 归一，不能再各自手写一套。
        """
        self.assertGreaterEqual(
            self.page.count("FLI.asList(v.free_models)"), 2,
            "free_models 的搜索与渲染都要先归一成数组（手写档案可能是字符串）")

    def test_quota_search_covers_conditions_and_link_labels(self):
        """屏上新增的「注册条件」「官方直达」文本必须能被搜索命中。

        回归场景：页面上出现「注册条件：完成实名认证」，用户搜「实名」却只找到
        一部分厂商——搜索 haystack 少了 preconditions / 链接标签。
        """
        body = self.page[self.page.index("function renderQuotas"):
                         self.page.index("function loadQuotas")]
        search = body[:body.index("var host = document.getElementById('quotas-list')")]
        for needle in ("v.preconditions", "v.links", "pair[0]",
                       "官网", "前置条件", "官方直达", "免费模型与额度"):
            self.assertIn(needle, search,
                          f"额度搜索 haystack 缺少 {needle}（屏上可见文本应可搜）")

    def test_changes_search_matches_rendered_note_labels(self):
        """变化页 note 显示中文键名，搜索也必须匹配这层显示文本。"""
        body = self.page[self.page.index("function renderChanges"):
                         self.page.index("function loadChanges")]
        self.assertIn("changeNoteText(r[5])", body,
                      "变化搜索应使用渲染后的中文 note（同时保留原文）")

    def test_quota_rows_expose_free_models_conditions_and_official_links(self):
        """「免费额度与活动」行不能只剩账户级赠送和 GitHub 跳转。

        数据里每家都有 free_models / preconditions / links（实测 70/70），
        但页面原先只渲染 free_quota + promotions + 元信息，读者看不到哪些模型
        免费、注册要什么条件、以及去哪注册；唯一链接还指向 README 档案。
        """
        body = self.page[self.page.index("function renderQuotas"):
                         self.page.index("function loadQuotas")]
        for needle in ("v.free_models", "v.preconditions", "v.links", "v.homepage",
                       "免费模型", "前置条件", "官方直达", "官网", "aria-label"):
            self.assertIn(needle, body, f"一览行缺少 {needle}")

    def test_reader_close_pops_history_instead_of_pushing(self):
        """关闭抽屉不能再 push 一条地址：否则关掉后按浏览器返回会重新打开文章。"""
        body = self.page[self.page.index("function closeReader"):
                         self.page.index("rdClose.addEventListener")]
        self.assertIn("history.back()", body,
                      "关闭抽屉应退回打开前的那条历史项")
        self.assertNotIn("history.pushState", body,
                         "关闭抽屉不许再塞一条历史项")
        self.assertIn("history.replaceState", body,
                      "深链打开（无列表历史项）时只抹掉 read 参数")
        open_ = self.page[self.page.index("function openReader"):
                          self.page.index("function closeReader")]
        self.assertIn("fliPushed: true", open_,
                      "pushState 要写一个只属于本站列表的显式标记")
        self.assertIn("history.state && history.state.fliPushed", open_,
                      "关闭判据只能看 fliPushed")
        self.assertNotIn("history.state && history.state.read", open_,
                         "深链页的 read state 不能证明上一项是列表")
        self.assertIn("if (reader.pendingClose) return", open_,
                      "back 落地前的新 openReader 必须被挡住")
        self.assertIn("reader.pendingClose = true", body,
                      "关闭必须标记 pendingClose")
        pop = self.page[self.page.index("window.addEventListener('popstate'"):
                        self.page.index("(function maybeOpenFromUrl")]
        self.assertIn("settlePendingClose()", pop,
                      "popstate 落地后要恢复焦点并解除 pendingClose")

    def test_reader_success_exposes_original_article_link(self):
        """读全文成功态要能一键回到官方原文，而不是关闭抽屉再找列表标题。"""
        head = self.page[self.page.index('<div class="reader-head">'):
                         self.page.index('<div class="reader-body"')]
        self.assertIn('id="reader-orig"', head, "抽屉头部缺少原文链接")
        open_ = self.page[self.page.index("function openReader"):
                          self.page.index("function closeReader")]
        self.assertIn("rdOrig.hidden = !reader.link", open_,
                      "没有原文 URL 时不能亮一个无效链接")
        self.assertIn("rdOrig.href = reader.link", open_,
                      "有原文 URL 时要给链接赋值")
        err = self.page[self.page.index("function readerShowError"):
                        self.page.index("function readerFillLinkFromState")]
        self.assertIn("rdOrig.hidden = true", err,
                      "错误态正文已有访问原文，头部不重复放")

    def test_news_vendor_badge_filters_like_the_chips(self):
        """条目里的厂商胶囊要和顶部筛选胶囊同一动作，不能打开单厂商 XML。"""
        row = self.page[self.page.index("function rowNode"):
                         self.page.index("function appendRows")]
        self.assertIn("badge = document.createElement('button')", row,
                      "厂商胶囊应是筛选按钮")
        self.assertIn("vendor = FLI.vendorKey(it)", row,
                      "有厂商 ID 时选择应独立于显示名")
        self.assertIn("state.vendor = (state.vendor === vendor) ? null : vendor", row,
                      "点击厂商胶囊要切换厂商筛选")
        self.assertNotIn("badge.href", row,
                         "厂商胶囊不许直接链到 RSS/XML")

    def test_tab_panel_aria_wiring(self):
        """每个页签都要指向一个真实存在、且反向标注自己的 tabpanel。"""
        tabs = re.findall(r"<button[^>]*role=\"tab\"[^>]*>", self.page)
        self.assertEqual(len(tabs), 3, "页签数量变了？同步改这条守卫")
        for tag in tabs:
            tid = re.search(r'id="([^"]+)"', tag).group(1)
            ctl = re.search(r'aria-controls="([^"]+)"', tag)
            self.assertIsNotNone(ctl, f"{tid} 缺 aria-controls，读屏无法跳到面板")
            panel = re.search(r'<div class="pane" id="%s"[^>]*>' % ctl.group(1), self.page)
            self.assertIsNotNone(panel,
                                 f"{tid} 的 aria-controls 指向不存在的 {ctl.group(1)}")
            self.assertIn('role="tabpanel"', panel.group(0))
            self.assertIn('aria-labelledby="%s"' % tid, panel.group(0),
                          "面板要能报出自己属于哪个页签")

    def test_single_main_landmark_wrapping_the_panes(self):
        self.assertEqual(len(re.findall(r"<main\b", self.page)), 1,
                         "读屏的「跳到主内容」依赖唯一 main")
        body = self.page[self.page.index("<main"):self.page.index("</main>")]
        for pid in ("pane-news", "pane-changes", "pane-quotas"):
            self.assertIn('id="%s"' % pid, body, f"{pid} 落在了 main 之外")

    def test_font_sizes_stay_on_the_scale(self):
        """字号一律走 --fs-*；半像素值（11.5/12.5/13.5）已清过一轮，不许回来。"""
        off_scale = [ln.strip() for ln in self.style.splitlines()
                     if "font-size:" in ln and "var(--fs-" not in ln]
        self.assertEqual(off_scale, [], "这些字号没落在标度 token 上")
        self.assertFalse(re.search(r"font-size:\s*\d+\.\d+px", self.style),
                         "又引入半像素字号了")
        self.assertGreaterEqual(len(re.findall(r"--fs-\w+:", self.style)), 5,
                                "标度档位定义被删了？")

    def test_only_the_tab_bar_is_sticky(self):
        """筛选块（搜索 + 厂商胶囊 + 提示）一旦 sticky，手机上就没有正文可看了。

        实测：360x740 下它高 289px = 39% 视口，而页签栏反而滚走。
        """
        self.assertNotIn("sticky", self._rule(".controls"),
                         "筛选块不许常驻置顶")
        self.assertIn("position: sticky", self._rule(".tabs"),
                      "页签栏必须常驻，换视图不能靠滚回顶部")

    def test_focus_ring_follows_the_contract(self):
        """DESIGN.md 状态口径表：focus-visible = 2px --accent 外描边。

        曾经只有搜索框实现了这条，其余控件全用浏览器默认环——两套并存。
        钉形状不钉措辞：全局 :focus-visible 必须给 accent 描边，
        且不许出现把 outline 抹掉的声明。
        """
        self.assertRegex(self.style,
                         r":focus-visible\s*\{[^}]*outline:\s*2px solid var\(--accent\)")
        self.assertNotIn("outline: none", self.style)
        self.assertNotIn("outline:none", self.style)

    def test_every_css_var_is_defined(self):
        """引用一个不存在的 --token 不会报错，只会让那条声明静默失效。

        写这条的理由是现成的：间距收进 var(--sp-*) 时我引用了未定义的 --sp-1，
        margin-top 直接变成 0，页面看起来"正常"，只有对比像素才会发现。
        """
        defined = set(re.findall(r"(--[\w-]+)\s*:", self.style))
        used = set(re.findall(r"var\((--[\w-]+)\)", self.style))
        self.assertEqual(sorted(used - defined), [],
                         "这些 var() 引用没有对应的 token 定义")

    def test_spacing_and_radius_stay_on_tokens(self):
        """margin/padding/gap/圆角一律走 token；裸 px 只允许出现在 :root 定义里。

        逐条声明检查，不是逐行——一行里常混着 `border: 1px` 与 `letter-spacing`，
        那些本来就不属于间距标度。0 与 1px 放行：前者是清零，后者是发丝内边距。
        """
        body = re.sub(r":root\s*\{.*?\}", "", self.style, flags=re.S)
        offenders = []
        for decl in re.findall(r"([-a-z]+)\s*:\s*([^;{}]+)", body):
            prop, value = decl
            if not re.match(r"^(margin|padding|gap|row-gap|column-gap|border-radius)", prop):
                continue
            for num in re.findall(r"(\d+(?:\.\d+)?)px", value):
                if num not in ("0", "1"):
                    offenders.append("%s: %s" % (prop, value.strip()))
                    break
        self.assertEqual(offenders, [],
                         "又写回裸 px 了，新增间距请从 --sp-* / --rd-* 取")

    def test_capsule_base_is_not_reimplemented(self):
        """胶囊基元只允许 .pill 一处；新胶囊挂 .pill + 角色类，别再抄第五遍。

        去重前 .chip/.vendor/.kind/.qpart/.qp-tag 各写了一遍同一套
        display/圆角/描边/底色/文字色，共 38 条声明。
        """
        owners = []
        for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", self.style):
            if "var(--rd-pill)" in body:
                owners.append(sel.strip().splitlines()[-1].strip())
        self.assertEqual(owners, [".pill"],
                         f"圆角胶囊被重复定义了：{owners}")

    def test_text_is_never_dimmed_with_opacity(self):
        """opacity 压暗文字会在深色底上直接跌破对比度线（.chip .n 就是这么翻车的）。"""
        self.assertNotIn("opacity", self.style,
                         "层级请用 --muted / --chip-fg 表达，不要用透明度")

    def test_every_pane_has_its_own_empty_state_copy(self):
        """空结果不能沿用「加载中…」——读者只会以为页面卡住了。"""
        empties = re.findall(
            r"paintMsg\([^,]+,\s*rows\.length,\s*(?:[^']*?\?\s*)?'([^']+)'", self.page)
        self.assertEqual(len(empties), 3, "三个页签各需一句自己的空结果文案")
        loading = re.findall(r'data-loading="([^"]+)"', self.page)
        self.assertEqual(len(loading), 3, "每个提示行都要带 loading 文案")
        for text in empties:
            self.assertNotIn(text, loading)
            self.assertNotIn("加载", text, "空结果文案里不许出现「加载」字样")
        # 三个面板都要分「没搜到」与「还没到货」两态：用户没输过关键词时不许怪关键词
        noquery = re.findall(r"'(还没有[^']+)'", self.page)
        self.assertEqual(len(noquery), 3,
                         f"每个面板都要有自己的无查询空态文案，实得 {noquery}")

    def test_read_full_button_sits_in_the_meta_row_not_the_title(self):
        """「读全文」必须在 `.meta` 行里、且靠右对齐，不许塞回标题行。

        回归：它原先是 `.title` 里的 `display:inline-block`，跟在标题文字后面流动 ——
        按钮的横坐标随标题长度逐行漂移（实测头 20 行出现 14 个不同的 x），整列右缘参差，
        标题也被这个控件截短。挪到 meta 行 + `margin-left:auto` 后右缘才是一条齐的竖线。
        页面没有构建、坏了不报错，所以钉死它。
        """
        row = self.page[self.page.index("function rowNode"):]
        row = row[:row.index("function appendRows")]
        meta_at = row.index("meta.appendChild(group)")
        self.assertIn("note.className = 'note orig'", row,
                      "新闻条目的原文标题要带 .orig（只有它可截断）")
        self.assertNotIn("t.appendChild(group)", row,
                         "读全文链接组不许回到标题行里")
        self.assertLess(row.index("meta.className = 'meta'"), meta_at,
                        "按钮要挂在 meta 上")
        self.assertRegex(self._rule(".read-group"), r"margin-left:\s*auto",
                         "读全文链接组靠 meta 的 auto 外边距钉到行尾")
        # 「原文」截断只在 .orig 上：额度变化页的 .note 是「前值→后值」的实质内容。
        # 这里要精确取「选择器就是 .note」那条规则 —— _rule(".note") 会先撞上 .note.orig。
        bare = re.search(r"\n\s*\.note\s*\{([^}]*)\}", self.style)
        self.assertIsNotNone(bare, "CSS 里找不到 .note 基元规则")
        self.assertNotIn("text-overflow", bare.group(1),
                         "裸 .note 不得截断——额度变化页的正文靠它")

    def test_long_original_title_is_truncated_in_one_line(self):
        """长英文原文要能截成一行，否则一个长标题就把条目折成三四行、行高被拉散。

        关键是 `flex: 1 1 0`：可换行的 flex 容器在**收缩之前**就按假设尺寸决定换行，
        只写 min-width:0 的话长原文会被整体推到独立行、永远触发不了省略号。
        """
        rule = self._rule(".note.orig")
        self.assertRegex(rule, r"flex:\s*1 1 0")
        self.assertRegex(rule, r"min-width:\s*0")
        self.assertRegex(rule, r"text-overflow:\s*ellipsis")

    def test_footer_falls_back_when_index_missing(self):
        """vendors.json 404 时页脚不能是空块（回归：renderVendorFeeds 只在
        applyVendors 里调用，索引缺席走 else 分支就没人建列表）。"""
        body = re.search(r"function render\(\)\s*\{(.*?)\n  \}", self.page, re.S)
        self.assertTrue(body and "renderVendorFeeds" in body.group(1),
                        "render() 必须在 vendor 索引缺席时兜底调用 renderVendorFeeds")
        self.assertIn("state.vendorIndexApplied", self.page,
                      "需要一个索引到位标志来驱动页脚兜底")

    def test_news_search_is_debounced(self):
        """搜索全量过滤 3535 条 + 重建 200 行，宽查询单次 50ms（移动 4x 档 140ms），
        逐键渲染会卡。input 处理器要同步更新 state.q、把 renderItems 交给 setTimeout 防抖。"""
        handler = self.page[self.page.index("el.q.addEventListener"):]
        handler = handler[:handler.index("});") + 3]
        self.assertIn("state.q = el.q.value.trim();", handler,
                      "state.q 要同步更新，别的渲染路径才读得到最新查询")
        self.assertRegex(handler, r"setTimeout\([\s\S]*?renderItems\(\)",
                         "renderItems 要在 setTimeout 里防抖，不能每键同步跑")

    def test_copy_success_is_announced_to_screen_readers(self):
        """「已复制」只改按钮文案，读屏用户点完得不到任何反馈——必须有 live region。"""
        self.assertRegex(self.page,
                         r'id="copy-status"[^>]*role="status"[^>]*aria-live="polite"',
                         "复制确认要挂在一个 polite status 区上")
        handler = self.page[self.page.index("el.copy.addEventListener"):]
        self.assertIn("copy-status", handler, "复制处理器要写入 live region")
        self.assertRegex(handler, r"status\.textContent\s*=\s*''",
                         "回弹时要清空 status，否则连续两次复制不会重新播报")

    def test_tab_switch_resets_scroll_into_new_view(self):
        """深滚后切页签要把新视图滚回开头（回归：切换不动滚动位，
        从 3535 条的长列表切走会停在另一份列表的半路，只剩页脚/空白）。"""
        show = re.search(r"function showTab\([^)]*\)\s*\{(.*?)\n  \}", self.page, re.S)
        body = show.group(1) if show else ""
        # 「是否深滚」必须在隐藏旧 pane 之前判断（一隐藏长列表，scrollY 立刻被夹到新文档高度）
        self.assertIn("var wasDeep = window.scrollY > tabsDocTop()", body,
                      "showTab 要在切 pane 前捕获是否已深滚")
        self.assertLess(body.index("wasDeep ="), body.index("hidden ="),
                        "wasDeep 判断要早于 pane 的 hidden 赋值")
        self.assertRegex(body, r"if \(wasDeep\)[\s\S]*?scrollTo\(0, tabsDocTop\(\)\)",
                         "深滚时要在 rAF 里把页签栏滚回视口顶")
        # 阈值不能读 sticky 的 .tabs（滚过后 offsetTop/rect.top 都变成贴顶位置），
        # 必须从非 sticky 的 header 底边反推
        self.assertNotIn("offsetTop", self.page[self.page.index("function tabsDocTop"):self.page.index("function showTab")],
                         "tabsDocTop 不能走 offsetTop——sticky 元素滚过后它等于 scrollY")
        self.assertRegex(self.page,
                         r"function tabsDocTop\(\)\s*\{[\s\S]*?header[\s\S]*?getBoundingClientRect\(\)\.bottom \+ window\.scrollY",
                         "tabsDocTop 要用非 sticky 的 header 底边 + scrollY 反推页签栏文档流位置")


class TestBrowsePagePureLogic(unittest.TestCase):
    """浏览页纯逻辑（index.html 内联 <script id="fli-core"> 块）的行为测试经 node 跑。

    页面保持单文件（DESIGN.md 契约），纯逻辑内联、无 DOM 依赖；docs/app.test.mjs 从
    index.html 抽出该块 eval 后真调函数断言返回值，替掉「正则扫源码字符串形状」。
    node 缺失时 skip（本地与 ubuntu CI runner 都自带 node）。经 ci_suite() 的
    「全部−白名单」自动进 CI，无需改 workflow。
    """

    ROOT = Path(__file__).resolve().parent

    @unittest.skipUnless(shutil.which("node"), "需要 node 才能跑核心块行为测试")
    def test_browse_page_core_behavior_passes(self):
        proc = subprocess.run(
            ["node", "--test", "docs/app.test.mjs"],
            cwd=str(self.ROOT), capture_output=True, text=True, encoding="utf-8",
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        # 只看 returncode 会把「一条用例都没匹配到」当通过——必须确认真跑了足够用例。
        m = re.search(r"\bpass (\d+)", out)
        self.assertIsNotNone(m, "node --test 没输出 pass 计数（测试文件没被跑到？）")
        self.assertGreaterEqual(int(m.group(1)), 10,
                                f"核心块行为用例应至少 10 条，实得 {m.group(1)}")
        self.assertEqual(proc.returncode, 0, f"核心块行为测试未通过：\n{out}")


class TestIntelChangesFeed(unittest.TestCase):
    """额度/活动变化流：变更日志解析、只出额度事件、README 人工尾部保留。"""

    CHANGELOG = (
        "# 情报变更日志\n\n> 头\n\n"
        "## 2026-09-26\n\n"
        "### Groq Cloud（`groq`）\n"
        "- 摘要：免费层模型换代\n"
        "- `free_models`：A → B\n"
        "- `validity`：C → D\n\n"
        "## 2026-09-20\n\n"
        "### Cohere（`cohere`）\n"
        "- 摘要：试用限速调整\n"
        "- `free_quota`：E → F\n")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_changelog_blocks(self):
        entries = crawler_llm_intel.parse_intel_changelog(self.CHANGELOG)
        self.assertEqual([e["date"] for e in entries], ["2026-09-26", "2026-09-20"])
        self.assertEqual(entries[0]["vendor_id"], "groq")
        self.assertEqual(entries[0]["summary"], "免费层模型换代")
        self.assertEqual(entries[0]["diffs"], [("free_models", "A → B"),
                                               ("validity", "C → D")])

    def test_feed_is_quota_only(self):
        n = crawler_llm_intel.write_intel_changes_feed(
            self.root, self.CHANGELOG, "https://x/feeds")
        self.assertEqual(n, 2, "变化流只收额度/活动变化，不再有模型发布")
        xml = (self.root / crawler_llm_intel.INTEL_CHANGES_FEED).read_text(encoding="utf-8")
        import xml.etree.ElementTree as ET
        items = ET.fromstring(xml).findall("./channel/item")
        # 日期倒序：09-26 Groq、09-20 Cohere，两条都是额度变化
        self.assertIn("额度变化 · Groq", items[0].findtext("title"))
        self.assertIn("额度变化 · Cohere", items[1].findtext("title"))
        self.assertNotIn("新模型", xml, "模型发布不再进变化流（已移到 model-releases.json）")
        self.assertIn("A → B", items[0].findtext("description"))
        guids = [it.findtext("guid") for it in items]
        self.assertEqual(len(set(guids)), 2, "guid 必须稳定且唯一")

    def test_quota_items_link_to_readme_anchor(self):
        n = crawler_llm_intel.write_intel_changes_feed(
            self.root, self.CHANGELOG, "",
            anchors={"groq": "38-groq-cloud-lpu", "cohere": "40-cohere"})
        self.assertEqual(n, 2)
        xml = (self.root / crawler_llm_intel.INTEL_CHANGES_FEED).read_text(encoding="utf-8")
        self.assertIn("#38-groq-cloud-lpu", xml, "额度变化条目应直达 README 厂商档案")
        js = json.loads((self.root / "intel-changes.json").read_text(encoding="utf-8"))
        self.assertEqual(js["items"][0][1], "quota", "伴生 JSON 供浏览页消费，kind 标记类别")

    def test_feed_without_changelog_produces_nothing(self):
        # 首次 AI 采纳前 changelog 不存在：变化流不产出（雷达已移到 model-releases.json）
        n = crawler_llm_intel.write_intel_changes_feed(self.root, "", "")
        self.assertEqual(n, 0)
        self.assertFalse((self.root / crawler_llm_intel.INTEL_CHANGES_FEED).exists(),
                         "无额度条目就不该写空的变化流文件（OPML 据此决定列不列它）")

    def test_opml_lists_changes_feed(self):
        out = self.root / "x.opml"
        crawler_llm_intel.write_opml(out, [], feeds_base="https://x/feeds")
        text = out.read_text(encoding="utf-8")
        self.assertIn("llm-intel-changes.xml", text,
                      "OPML 必须带上「情报变化」组，导入即订到额度变化流")
        # 本地（无 feeds_base）不列 Pages 绝对地址
        out2 = self.root / "y.opml"
        crawler_llm_intel.write_opml(out2, [], feeds_base="")
        self.assertNotIn("llm-intel-changes.xml", out2.read_text(encoding="utf-8"))

    def test_update_readme_preserves_manual_tail(self):
        """END 之后的人工尾部（开发者章节 + 365 页脚）必须在刷新时原样保留。

        旧行为是「END 之后全丢」——布局调整后总表不再是文末，丢尾部会把
        仓库结构 / 更新机制 / 页脚整段吃掉。
        """
        path = self.root / "README.md"
        tail = "\n\n## 仓库结构\n\n表\n\n## 关于 365 开源计划\n\n页脚文本\n"
        path.write_text(
            "头部\n\n" + crawler_llm_intel.README_BEGIN + "\n旧表\n"
            + crawler_llm_intel.README_END + tail, encoding="utf-8")
        wrote = crawler_llm_intel.update_readme(
            path, crawler_llm_intel.README_BEGIN + "\n新表\n"
            + crawler_llm_intel.README_END + "\n", guide_section="")
        self.assertTrue(wrote)
        new = path.read_text(encoding="utf-8")
        self.assertIn("新表", new)
        self.assertNotIn("旧表", new)
        self.assertTrue(new.endswith(tail.lstrip("\n")), "人工尾部必须原样保留")

    def test_update_readme_does_not_accumulate_blank_lines(self):
        """连续刷新 README 时，INTEL END 与人工尾部之间不得反复叠空行。"""
        path = self.root / "README.md"
        tail = "\n\n## 仓库结构\n\n表\n"
        path.write_text(
            "头部\n\n" + crawler_llm_intel.README_BEGIN + "\n旧表\n"
            + crawler_llm_intel.README_END + tail, encoding="utf-8")
        for label in ("第一版", "第二版", "第三版"):
            crawler_llm_intel.update_readme(
                path, crawler_llm_intel.README_BEGIN + f"\n{label}\n"
                + crawler_llm_intel.README_END + "\n", guide_section="")
        new = path.read_text(encoding="utf-8")
        self.assertIn(crawler_llm_intel.README_END + "\n\n## 仓库结构", new)
        self.assertNotIn(crawler_llm_intel.README_END + "\n\n\n", new)


class TestLocalReviewChannel(unittest.TestCase):
    """本地 AI 核查通道（--review-export / --review-apply）：与远端共用证据闸门。"""

    PAGE = "免费额度政策：注册即送 每月 100 万 tokens，长期有效，仅限非商用。"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        page = crawler_llm_intel.PageResult(
            url="https://p.example/pricing", stype="pricing", ok=True,
            final_url="https://p.example/pricing", text=self.PAGE,
            title="Pricing")
        self.intel = crawler_llm_intel.VendorIntel(
            vendor_id="demo_vid", brand="Demo", homepage="https://p.example",
            products=[], intel_pages=[page])
        self.intel_by_id = {"demo_vid": self.intel}
        self.snaps = crawler_llm_intel.SnapshotState(self.root)
        self.snaps.changed_pages = {"demo_vid": []}

    def tearDown(self):
        self.tmp.cleanup()

    def _packet_dir(self):
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def test_export_writes_prompt_packet(self):
        prompt = crawler_llm_intel.build_review_prompt(self.intel)
        self.assertIn("每月 100 万 tokens", prompt)
        n = crawler_llm_intel.export_review_packets(self.root, {"demo_vid": prompt})
        self.assertEqual(n, 1)
        self.assertTrue((self._packet_dir() / "demo_vid.prompt.md").exists())

    def test_apply_validates_good_and_fabricated(self):
        import json as _json
        d = self._packet_dir()
        # 缺补丁：继续排队（changed_pages 保留）
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.changed_pages = {"demo_vid": []}
        out = crawler_llm_intel.run_local_review(
            self.root, {"demo_vid": []}, self.intel_by_id, snaps)
        self.assertEqual(out, {})
        self.assertEqual(snaps.changed_pages, {},
                         "缺包：哈希不前进（排队靠下次重抓，本地不 commit 即保留旧哈希）")
        # 臆造证据：拒绝并保持排队
        (d / "demo_vid.json").write_text(_json.dumps({
            "changed": True, "summary": "s",
            "fields": {"free_quota": "每月 200 万 tokens"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "每月 200 万 tokens 永久免费"}],
            }, ensure_ascii=False), encoding="utf-8", newline="\n")
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.changed_pages = {"demo_vid": []}
        out = crawler_llm_intel.run_local_review(
            self.root, {"demo_vid": []}, self.intel_by_id, snaps)
        self.assertEqual(out, {}, "证据无法逐字命中必须被闸门拒绝")
        # 逐字真证据：通过并改名 .applied
        (d / "demo_vid.json").write_text(_json.dumps({
            "changed": True, "summary": "补充限速说明",
            "fields": {"free_quota": "每月 100 万 tokens，仅限非商用"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "长期有效，仅限非商用"}],
            }, ensure_ascii=False), encoding="utf-8", newline="\n")
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.changed_pages = {"demo_vid": []}
        out = crawler_llm_intel.run_local_review(
            self.root, {"demo_vid": []}, self.intel_by_id, snaps)
        self.assertIn("free_quota", out["demo_vid"]["fields"])
        self.assertTrue((d / "demo_vid.json.applied").exists(),
                        "已应用的补丁必须改名，防止重复入库")

    def test_adopt_writes_overlay_and_changelog(self):
        import ai_review
        (self.root / "profile_overrides.json").write_text("{}", encoding="utf-8")
        patch = ai_review.validate_patch(
            {"changed": True, "summary": "额度调整",
             "fields": {"free_quota": "每月 100 万 tokens"},
             "evidence": [{"url": "https://p.example/pricing",
                           "quote": "长期有效，仅限非商用"}]},
            {"https://p.example/pricing": [self.PAGE]})
        n = crawler_llm_intel.adopt_patches(
            self.root, {"demo_vid": patch}, self.intel_by_id)
        self.assertGreaterEqual(n, 1)
        overlay = json.loads((self.root / "profile_overrides.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(overlay["demo_vid"]["free_quota"], "每月 100 万 tokens")
        self.assertTrue((self.root / crawler_llm_intel.CHANGELOG_MD).exists())
        self.assertTrue((self.root / ".ai-changed").exists())


class TestPacketRevalidation(unittest.TestCase):
    """本地核查使用当次来源页，导包和应用保持各自的写入范围。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "profile_overrides.json").write_text("{}", encoding="utf-8")
        page = crawler_llm_intel.PageResult(
            url="https://p.example/pricing", stype="pricing", ok=True,
            final_url="https://p.example/pricing",
            text=TestLocalReviewChannel.PAGE, title="Pricing",
            # 快照资格只认 requests 阶段的这两个字段：不填的话厂商压根没有
            # 快照条目，指纹退化成恒定的空摘要，「一致」证明不了任何事。
            snapshot_text=TestLocalReviewChannel.PAGE, snapshot_ok=True)
        self.snaps = crawler_llm_intel.SnapshotState(self.root)
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="demo_vid", brand="Demo", homepage="https://p.example",
            products=[], intel_pages=[page])
        self.snaps.stage_vendor("demo_vid", intel)
        self.snaps.commit_vendor("demo_vid")
        self.digest = crawler_llm_intel.vendor_snapshot_digest(
            self.snaps.entries, "demo_vid")
        self.vendors = [{"id": "demo_vid", "name": "Demo",
                         "homepage": "https://p.example"}]
        self.grouped = {"demo_vid": [
            {"vendor": "demo_vid", "type": "pricing",
             "url": "https://p.example/pricing"}]}
        # 包与 manifest 一律由 export 产出 —— 页头必须由代码写。
        # 早先的 fixture 自己补了页头，把「真实包没有页头 → 快进永不生效」
        # 这个断裂盖掉了，测试全绿而通道在真实数据上 100% 被拒。
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        d.mkdir(parents=True)
        crawler_llm_intel.export_review_packets(
            self.root,
            {"demo_vid": "【当前生效档案】\n{}\n【官方页面原文】\n"
                         + TestLocalReviewChannel.PAGE}, self.snaps)
        (d / "demo_vid.json").write_text(json.dumps({
            "changed": True, "summary": "补充限速说明",
            "fields": {"free_quota": "每月 100 万 tokens，仅限非商用"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "长期有效，仅限非商用"}],
        }, ensure_ascii=False), encoding="utf-8", newline="\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_apply_refreshes_only_pending_vendors_and_keeps_other_snapshots(self):
        key = "other_vid|pricing|https://o.example/p"
        self.snaps.entries[key] = {"sha256": "other"}
        pricing = self.grouped["demo_vid"][0]
        self.grouped["demo_vid"].append({"type": "blog", "url": "https://p.example/blog"})
        self.vendors.append({"id": "other_vid"})
        page = crawler_llm_intel.PageResult(
            url=pricing["url"], stype="pricing", ok=True,
            text=TestLocalReviewChannel.PAGE, snapshot_text=TestLocalReviewChannel.PAGE,
            snapshot_ok=True)
        refresh = mock.Mock(return_value=crawler_llm_intel.VendorIntel(
            "demo_vid", "Demo", "", [], intel_pages=[page]))
        applied = crawler_llm_intel.apply_review_packets(
            self.root, self.snaps, self.vendors, self.grouped, refresh)
        refresh.assert_called_once_with(self.vendors[0], [pricing])
        self.assertEqual(applied, {"demo_vid"})
        self.snaps.save(applied, full_run=False)
        self.assertEqual(crawler_llm_intel.SnapshotState(self.root).entries[key], {"sha256": "other"})
        overlay = json.loads((self.root / "profile_overrides.json").read_text(encoding="utf-8"))
        self.assertIn("demo_vid", overlay)
        self.assertEqual(crawler_llm_intel.read_packet_manifest(self.root), {})
        packet_dir = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        self.assertTrue((packet_dir / "demo_vid.json.applied").is_file())

    def test_stale_evidence_rejected_even_when_local_digest_matches(self):
        page = crawler_llm_intel.PageResult(
            url="https://p.example/pricing", stype="pricing", ok=True,
            text="当前额度需要登录查看。", snapshot_text="当前额度需要登录查看。",
            snapshot_ok=True)
        intel = crawler_llm_intel.VendorIntel("demo_vid", "Demo", "", [], intel_pages=[page])
        entries = self.snaps.entries.copy()
        applied = crawler_llm_intel.apply_review_packets(
            self.root, self.snaps, self.vendors, self.grouped, lambda *_: intel)
        self.assertEqual(applied, set())
        self.assertEqual(self.snaps.entries, entries)
        self.assertEqual(self.snaps.reviews, {})
        self.assertEqual((self.root / "profile_overrides.json").read_text(encoding="utf-8"), "{}")
        packet_dir = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        self.assertTrue((packet_dir / "demo_vid.json").is_file())

    def test_export_registers_manifest(self):
        m = crawler_llm_intel.read_packet_manifest(self.root)
        self.assertEqual(m["demo_vid"]["digest"], self.digest,
                         "登记指纹必须与当前情报页快照一致（新闻页不进指纹）")

    def test_export_writes_packet_header(self):
        """导出产物包含核查包页头及原文。"""
        pkt = (self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
               / "demo_vid.prompt.md").read_text(encoding="utf-8")
        self.assertTrue(pkt.startswith(crawler_llm_intel.PACKET_HEADER),
                        "导出的包必须以核查包页头开头")
        self.assertIn("【官方页面原文】", pkt)



class TestReviewChannelHardening(unittest.TestCase):
    """本地核查通道加固的回归护栏：哈希前进 / 状态原子性与损坏处理 / 闸门语料 / 字段集对齐。"""

    OLD_TEXT = "免费额度政策：注册即送 每月 100 万 tokens，长期有效，仅限非商用。"
    NEW_TEXT = "免费额度政策：注册即送 每月 200 万 tokens，长期有效，仅限非商用。"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "profile_overrides.json").write_text("{}", encoding="utf-8")
        self.vendors = [{"id": "demo_vid", "brand": "Demo",
                         "homepage": "https://p.example"}]
        self.grouped = {"demo_vid": [
            {"vendor": "demo_vid", "type": "pricing",
             "url": "https://p.example/pricing"}]}

    def tearDown(self):
        self.tmp.cleanup()

    def _intel(self, text):
        page = crawler_llm_intel.PageResult(
            url="https://p.example/pricing", stype="pricing", ok=True,
            final_url="https://p.example/pricing", text=text, title="Pricing",
            snapshot_text=text, snapshot_ok=True)
        return crawler_llm_intel.VendorIntel(
            vendor_id="demo_vid", brand="Demo", homepage="https://p.example",
            products=[], intel_pages=[page])

    def test_fresh_apply_advances_snapshot_hash(self):
        """完整本地周期：export→填包→apply 实抓重验后哈希必须前进，不再每轮重复排队。"""
        vid = "demo_vid"
        # 第一轮：基线建档（旧页面）
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor(vid, self._intel(self.OLD_TEXT))
        snaps.save({vid}, full_run=True)
        # 第二轮：页面变化 → 导包 → rollback（与 main 的 export 分支一致）
        snaps = crawler_llm_intel.SnapshotState(self.root)
        changed = snaps.stage_vendor(vid, self._intel(self.NEW_TEXT))
        self.assertTrue(changed, "页面文本变化必须被检出")
        prompt = ("【当前生效档案】\n{}\n【官方页面原文】\n" + self.NEW_TEXT)
        crawler_llm_intel.export_review_packets(self.root, {vid: prompt}, snaps)
        snaps.rollback_vendor(vid)
        snaps.save({vid}, full_run=True)
        self.assertEqual(snaps.changed_pages, {}, "rollback 后变化队列应清空")
        # 填包：证据逐字出自新页面原文
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        (d / f"{vid}.json").write_text(json.dumps({
            "changed": True, "summary": "额度翻倍",
            "fields": {"free_quota": "每月 200 万 tokens"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "每月 200 万 tokens，长期有效"}],
        }, ensure_ascii=False), encoding="utf-8", newline="\n")
        snaps = crawler_llm_intel.SnapshotState(self.root)
        applied = crawler_llm_intel.apply_review_packets(
            self.root, snaps, self.vendors, self.grouped,
            lambda *_: self._intel(self.NEW_TEXT))
        self.assertEqual(applied, {vid})
        self.assertNotIn(vid, snaps.changed_pages)
        snaps.save(applied, full_run=False)
        # 关键断言：快照已前进到新页面哈希 —— 再抓同一页面不再报变化
        snaps = crawler_llm_intel.SnapshotState(self.root)
        self.assertEqual(snaps.stage_vendor(vid, self._intel(self.NEW_TEXT)), [],
                         "采纳后哈希不前进 → 同一变化每轮重新检出（死循环回归）")
        overlay = json.loads((self.root / "profile_overrides.json")
                             .read_text(encoding="utf-8"))
        self.assertEqual(overlay[vid]["free_quota"], "每月 200 万 tokens")

    def test_second_apply_over_existing_applied_file(self):
        """Windows 上 rename 撞已存在的 .applied 会崩；replace 必须静默覆盖。"""
        vid = "demo_vid"
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor(vid, self._intel(self.OLD_TEXT))
        snaps.save({vid}, full_run=True)
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor(vid, self._intel(self.NEW_TEXT))
        prompt = ("【当前生效档案】\n{}\n【官方页面原文】\n" + self.NEW_TEXT)
        crawler_llm_intel.export_review_packets(self.root, {vid: prompt}, snaps)
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        # 上一轮采纳的残留：第二次过闸时目标文件已存在
        (d / f"{vid}.json.applied").write_text('{"changed": false}',
                                               encoding="utf-8")
        (d / f"{vid}.json").write_text(json.dumps({
            "changed": True, "summary": "额度翻倍",
            "fields": {"free_quota": "每月 200 万 tokens"},
            "evidence": [{"url": "https://p.example/pricing",
                          "quote": "每月 200 万 tokens，长期有效"}],
        }, ensure_ascii=False), encoding="utf-8", newline="\n")
        intel_by_id = {vid: self._intel(self.NEW_TEXT)}
        out = crawler_llm_intel.run_local_review(
            self.root, {vid: []}, intel_by_id, snaps)
        self.assertIn(vid, out, "已有 .applied 残留时二次采纳必须成功")

    def test_state_with_utf8_bom_is_read_not_treated_as_corrupt(self):
        """带 BOM 的 state 必须照常读出来，不能判损坏。

        磁盘模式遇到损坏 state 会 exit 2 卡住当天巡检，所以「什么算损坏」要收紧：
        BOM 不是损坏，是编码前缀。实测本仓库 Windows PowerShell 5.1 的
        `Set-Content -Encoding UTF8` 默认就写 BOM（审计时踩到过），手改/坏合并也常见。
        读用 `utf-8-sig`：带不带 BOM 是同一份 JSON，两边都收。

        夹具先让 `save()` 落一份**规范格式**的 state（BOM 那个 bug 发生在规范文件被
        人重新写了一遍之后，不是随手拼个 JSON），再补上 BOM 前缀。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            st0 = crawler_llm_intel.SnapshotState(root)
            st0.entries = {"v|https://x|1": {"hash": "abc"}}
            st0.reviews = {"v": "2026-10-01"}
            st0.save(set(), full_run=False)
            path = root / crawler_llm_intel.SNAPSHOT_STATE
            path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())

            st = crawler_llm_intel.SnapshotState(root)
            self.assertFalse(st.corrupt, "BOM 是编码前缀，不是损坏")
            self.assertFalse(st.baseline, "有 state 就不该按基线建档")
            self.assertEqual(st.entries, {"v|https://x|1": {"hash": "abc"}}, "条目必须原样读出")
            self.assertEqual(st.reviews, {"v": "2026-10-01"})
            # 内容没变时不得改写（否则每轮都无意义刷一次 diff，且 BOM 会一直传下去）
            self.assertFalse(st.save(set(), full_run=False), "内容相同不该改写 state")
            self.assertFalse([p for p in root.iterdir() if ".corrupt" in p.name],
                             "读得动就不该产生存档")

    def test_corrupt_state_backs_up_and_rebaselines(self):
        """损坏的 state 不得静默清空成「全厂商变化」：备份 + 按基线重建。

        存档与重建必须**成对**。过去改名发生在 `__init__`，而 `--render-only` /
        `--rebuild-only` 根本不调 `save()` —— 只改名不写新文件等于把源文件删掉：实测
        那条路径 exit 0、state 被改名后永不重建、`quotas.json` 的核查日期被抹成 0/70，
        CI 照常提交。所以构造期只读不写，留证归 `save()`。
        """
        path = self.root / crawler_llm_intel.SNAPSHOT_STATE
        path.write_text('{"sources": {{{ 半截 JSON', encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            snaps = crawler_llm_intel.SnapshotState(self.root)
        self.assertTrue(snaps.baseline, "损坏后必须按基线建档，不报变化")
        self.assertEqual(snaps.entries, {})
        self.assertIn("基线", err.getvalue())
        self.assertTrue(path.exists(), "构造期只读：损坏的原件不许在这一步就消失")
        self.assertEqual(list(self.root.glob("*.corrupt-*")), [],
                         "构造期不许改名（这一模式可能根本不落盘）")
        # 真落盘时才留证，且必须紧跟一份可用的新 state
        snaps.save(set(), full_run=False)
        backups = list(self.root.glob("*.corrupt-*"))
        self.assertEqual(len(backups), 1, "落盘时损坏文件必须存档留证")
        self.assertTrue(path.exists(), "存档与重建成对：改名后必须写回新 state")
        json.loads(path.read_text(encoding="utf-8"))

    def test_digest_ignores_backoff_bookkeeping(self):
        """ai_attempts 等退避字段不进指纹：bump 一次不得被误判「页面又变」。"""
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor("demo_vid", self._intel(self.OLD_TEXT))
        snaps.commit_vendor("demo_vid")
        before = crawler_llm_intel.vendor_snapshot_digest(
            snaps.entries, "demo_vid")
        for entry in snaps.entries.values():
            entry["ai_attempts"] = 3
            entry["ai_retry_after"] = "2026-10-01"
            entry["ai_last_error"] = "quota"
        after = crawler_llm_intel.vendor_snapshot_digest(
            snaps.entries, "demo_vid")
        self.assertEqual(before, after)

    def test_local_no_change_requires_matching_current_material(self):
        vid = "demo_vid"
        intel = self._intel(self.OLD_TEXT)
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor(vid, intel)
        crawler_llm_intel.export_review_packets(
            self.root, {vid: crawler_llm_intel.build_review_prompt(intel)}, snaps)
        d = self.root / crawler_llm_intel.REVIEW_PACKET_DIR / "packets"
        packet = d / f"{vid}.json"
        packet.write_text('{"changed": false}', encoding="utf-8")
        # 本轮仍可抓到页面，但「无变化」判断来自较旧的材料。
        self.assertEqual(crawler_llm_intel.apply_review_packets(
            self.root, snaps, self.vendors, self.grouped,
            lambda *_: self._intel(self.NEW_TEXT)), set())
        self.assertTrue(packet.is_file())
        self.assertEqual(snaps.reviews, {})
        self.assertEqual(crawler_llm_intel.apply_review_packets(
            self.root, snaps, self.vendors, self.grouped, lambda *_: intel), {vid})
        self.assertFalse(packet.is_file())
        self.assertIn(vid, snaps.reviews)

    def test_evidence_corpus_excludes_profile_and_removed_lines(self):
        profile = {"free_quota": "旧额度 OLDQUOTA 每月 1 分"}
        pages = [{"url": "u", "stype": "pricing", "title": "t",
                  "text": "页面原文包含 全新事实 NEWFACT，足够长的正文内容。"}]
        focus = [{"url": "u", "stype": "pricing",
                  "removed": ["旧文本 OLDQUOTA 已删除"],
                  "added": ["全新事实 NEWFACT 已上线"]}]
        corpus = {}
        ai_review.build_user_prompt("v", "B", profile, {}, pages, focus=focus,
                                    evidence_by_url=corpus)
        self.assertEqual(corpus["u"], [focus[0]["added"][0], pages[0]["text"]])
        base = {"changed": True, "summary": "s",
                "fields": {"free_quota": "每月 2 分"}}
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(
                {**base, "evidence": [{"url": "u", "quote": "旧额度 OLDQUOTA"}]}, corpus)
        ok = ai_review.validate_patch(
            {**base, "evidence": [{"url": "u", "quote": "全新事实 NEWFACT 已上线"}]}, corpus)
        self.assertTrue(ok["changed"])

    def test_field_types_align_with_overlay_fields(self):
        """FIELD_TYPES 与 _OVERLAY_FIELDS 必须同集：漂移会让合法补丁整个被拒。"""
        self.assertEqual(set(ai_review.FIELD_TYPES),
                         provider_profiles._OVERLAY_FIELDS)

    def test_openai_compat_dict_patch_validation(self):
        base = {"changed": True, "summary": "s",
                "evidence": [{"url": "u", "quote": "base_url 见页面原文"}]}
        ok = ai_review.validate_patch(
            {**base, "fields": {"openai_compat": {
                "base_url": "https://api.example/v1",
                "api_key_url": "https://example/key",
                "models": "m1"}}},
            {"u": ["base_url 见页面原文"]})
        self.assertEqual(ok["fields"]["openai_compat"]["base_url"],
                         "https://api.example/v1")
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(
                {**base, "fields": {"openai_compat": {"base_url": 42}}},
                {"u": ["base_url 见页面原文"]})
        with self.assertRaises(ai_review.AiReviewError):
            ai_review.validate_patch(
                {**base, "fields": {"openai_compat": {}}},
                {"u": ["base_url 见页面原文"]})

    def test_apply_patches_backs_up_corrupt_overlay(self):
        p = self.root / "profile_overrides.json"
        p.write_text("{ 损坏的 JSON", encoding="utf-8")
        patch = ai_review.validate_patch(
            {"changed": True, "summary": "s",
             "fields": {"free_quota": "每月 100 万 tokens"},
             "evidence": [{"url": "u", "quote": "长期有效，仅限非商用"}]},
            {"u": [TestLocalReviewChannel.PAGE]})
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            ai_review.apply_patches(p, {"demo_vid": patch})
        overlay = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(overlay["demo_vid"]["free_quota"], "每月 100 万 tokens")
        backups = [q for q in self.root.glob("profile_overrides.json.corrupt-*")]
        self.assertEqual(len(backups), 1, "损坏覆写必须存档留证，不得无痕覆盖")
        self.assertNotIn("损坏", p.read_text(encoding="utf-8"))

    def test_load_overrides_corrupt_keeps_file_and_warns(self):
        p = self.root / "profile_overrides.json"
        p.write_text("{ 损坏的 JSON", encoding="utf-8")
        err = io.StringIO()
        with mock.patch.object(provider_profiles, "_OVERLAY_PATH", p), \
                contextlib.redirect_stderr(err):
            out = provider_profiles._load_overrides()
        self.assertEqual(out, {})
        self.assertIn("解析失败", err.getvalue())
        self.assertEqual(p.read_text(encoding="utf-8"), "{ 损坏的 JSON",
                         "加载器不得改动原文件（备份是副本）")
        self.assertTrue(list(self.root.glob("profile_overrides.json.corrupt-*")))

    def test_state_save_is_atomic_no_tmp_leftover(self):
        snaps = crawler_llm_intel.SnapshotState(self.root)
        snaps.stage_vendor("demo_vid", self._intel(self.OLD_TEXT))
        snaps.save({"demo_vid"}, full_run=True)
        self.assertEqual(list(self.root.glob("*.tmp")), [],
                         "原子写不得残留 .tmp 半成品")
        data = json.loads((self.root / crawler_llm_intel.SNAPSHOT_STATE)
                          .read_text(encoding="utf-8"))
        self.assertIn("sources", data)


class TestArchiveDedup(unittest.TestCase):
    """归档合并折叠「同一篇文章的两个入口」，但真同名文章必须保住。"""

    A = crawler_llm_intel.Article
    ANCHOR = "https://blog.example/post-x"
    DIRECT = "https://blog.example/posts/grok-4-7"

    def test_anchor_card_collapses_into_direct_link(self):
        anchor = self.A(title="Introducing Grok 4.7", zh_title="介绍 Grok 4.7",
                        url=self.ANCHOR + "#d-2026-09-21-0", date="2026-09-21")
        direct = self.A(title="Introducing Grok 4.7",
                        url=self.DIRECT, date="2026-09-21")
        out = crawler_llm_intel._dedup_same_title([anchor, direct])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].url, self.DIRECT, "保留的必须是详情页直链")

    def test_rss_english_and_archive_chinese_group_together(self):
        """一条带 zh_title（title 英文）、一条只有中文标题：按显示标题归组。"""
        rss = self.A(title="Claude in Chrome is generally available",
                     zh_title="Claude in Chrome 正式全面可用",
                     url="https://blog.example#d-1", date="2026-09-15")
        arch = self.A(title="Claude in Chrome 正式全面可用",
                      url="https://blog.example/chrome-ga", date="2026-08-26")
        out = crawler_llm_intel._dedup_same_title([rss, arch])
        self.assertEqual(len(out), 1, "锚点卡与直链是同一篇的两个入口")

    def test_same_title_same_date_duplicates_collapse(self):
        a = self.A(title="版本更新", url="https://docs.example/changelog#v1", date="2026-09-25")
        b = self.A(title="版本更新", url="https://docs.example/changelog#v1-1", date="2026-09-25")
        self.assertEqual(len(crawler_llm_intel._dedup_same_title([a, b])), 1)

    def test_distinct_same_title_articles_are_kept(self):
        """openai 实测：2016/2017 三篇都叫「团队近况」，都是直链不同日期 → 全保。"""
        arts = [self.A(title="Team update", url=f"https://openai.example/index/u{i}",
                       date=f"201{i}-0{4-i}-10") for i in (7, 6, 5)]
        self.assertEqual(len(crawler_llm_intel._dedup_same_title(arts)), 3)

    def test_order_after_dedup_follows_input(self):
        arts = [self.A(title="B", url="https://x/b", date="2026-09-02"),
                self.A(title="A", url="https://x/a#card", date="2026-09-01"),
                self.A(title="A", url="https://x/a/page", date="2026-08-01")]
        out = crawler_llm_intel._dedup_same_title(arts)
        self.assertEqual([a.url for a in out], ["https://x/b", "https://x/a/page"],
                         "折叠不能打乱日期倒序")


class TestJsonApiNewsSource(unittest.TestCase):
    """数据接口型动态源：页面纯前端渲染、官方又没有 RSS 时的唯一通路。

    实例是千问 qwen.ai/research（2026-09-30 换源，替代阿里云百炼「新发布模型」变更日志）。
    为什么只能走接口——CSR 页面渲染后整页 0 个 `<a>`、详情正链 path 是 `/blog` 会被
    `_SECTION_ROOT` 判成栏目根、全站无 RSS——见 llm-intel.yaml 的 research 源注释。
    """

    API = "https://qwen.ai/api/v2/article/retrieval?type=qwen_ai&language=zh-CN"
    HUMAN = "https://qwen.ai/research"

    # ---- 夹具 ----

    @staticmethod
    def _articles_payload():
        return [
            # content 是站点返回的 HTML 富文本 —— 里面的日期与 <h3> 正是 HTML 提取器
            # 会误当成「变更日志条目」的东西（见 test_html_fallback_skips_api_body）
            {"title": "Qwen3-Max 正式发布", "path": "qwen3-max",
             "extra": {"date": "2026-09-20", "tags": ["release"]},
             "content": "<h3>Qwen3-Max 的核心能力</h3><p>2026-09-20 上线，支持 256K 上下文，"
                        "覆盖文本、图像与代码三类任务的统一推理。</p>"},
            # 日期带时间与时区后缀：只取前 10 位
            {"title": "Qwen-Image 编辑能力升级", "path": "qwen-image-edit",
             "extra": {"date": "2026-09-10T08:00:00.000Z"},
             "content": "<h3>局部重绘的使用方式</h3><p>2026-09-10 起支持蒙版重绘，"
                        "并保留原图的构图与光照。</p>"},
            {"title": "Qwen3-Coder 上下文扩容", "path": "qwen3-coder",
             "extra": {"date": "2026-08-28"},
             "content": "<h3>仓库级理解能力的改动</h3><p>2026-08-28 起上下文窗口扩到 1M，"
                        "并调整了工具调用的返回结构。</p>"},
            {"title": "太短", "path": "x"},              # 丢：标题 < 4 字符
            {"title": "缺少 slug 的条目", "path": ""},     # 丢：拼不出正链
            {"title": "没有日期的条目", "path": "no-date", "extra": {}},
            {"title": "日期在未来的条目", "path": "future",
             "extra": {"date": "2099-01-01"}},           # 保条目、丢日期
            "不是字典的条目",
        ]

    def _body(self, articles=None):
        return json.dumps(
            {"code": 200, "data": {"articles": articles if articles is not None
                                   else self._articles_payload()}},
            ensure_ascii=False)

    def _page(self, *, raw=None, text="", stype="research", ok=True, url=API,
              display_url=HUMAN):
        return crawler_llm_intel.PageResult(
            url=url, stype=stype, ok=ok, final_url=url, raw=raw if raw is not None
            else self._body(), text=text, display_url=display_url)

    def _intel(self, pages):
        intel = crawler_llm_intel.VendorIntel(
            vendor_id="aliyun_qwen", brand="通义千问 Qwen", homepage="", products=[])
        intel.news_pages = pages
        return intel

    # ---- 1) 适配器解析 ----

    def test_adapter_parses_official_shape(self):
        arts = crawler_llm_intel.extract_articles_from_json(self._page())
        by_url = {a.url: a for a in arts}
        self.assertIn("https://qwen.ai/blog?id=qwen3-max", by_url,
                      "正链必须是站点自己的规范地址 <origin>/blog?id=<slug>")
        a = by_url["https://qwen.ai/blog?id=qwen3-max"]
        self.assertEqual(a.title, "Qwen3-Max 正式发布")
        self.assertEqual(a.date, "2026-09-20")
        self.assertEqual(a.source, "官方 JSON 接口")
        self.assertEqual(a.stype, "research")
        # extra.date 带时间/时区后缀时只取日期部分
        self.assertEqual(by_url["https://qwen.ai/blog?id=qwen-image-edit"].date,
                         "2026-09-10")

    def test_adapter_drops_junk_and_future_dates_but_keeps_entries(self):
        arts = crawler_llm_intel.extract_articles_from_json(self._page())
        slugs = [u.split("id=")[-1] for u in (a.url for a in arts)]
        self.assertNotIn("x", slugs, "标题 < 4 字符的不是文章")
        self.assertNotIn("", slugs, "没有 slug 拼不出正链")
        by_slug = dict(zip(slugs, arts))
        self.assertEqual(by_slug["no-date"].date, "", "没有日期只是排到末尾，条目要留")
        self.assertEqual(by_slug["future"].date, "",
                         "远未来日期必须在入口丢掉：归档只增不减，错日期会永久留存")
        self.assertNotIn("不是字典的条目", [a.title for a in arts])

    def test_adapter_respects_max_items(self):
        many = [{"title": f"第 {i} 篇发布说明", "path": f"p{i}",
                 "extra": {"date": "2026-09-01"}} for i in range(300)]
        arts = crawler_llm_intel.extract_articles_from_json(
            self._page(raw=self._body(many)), max_items=5)
        self.assertEqual(len(arts), 5, "接口一次可能给几百条，必须有上限")

    def test_adapter_returns_empty_for_unusable_bodies(self):
        cases = {
            "HTML 页": "<html><body>前端渲染的空壳</body></html>",
            "坏 JSON": '{"data": {"articles": [',
            "缺 articles": '{"data": {"total": 40}}',
            "articles 不是列表": '{"data": {"articles": {"a": 1}}}',
            "空正文": "",
        }
        for label, body in cases.items():
            self.assertEqual(
                crawler_llm_intel.extract_articles_from_json(self._page(raw=body)),
                [], label)

    def test_adapter_origin_comes_from_url_not_hardcoded(self):
        page = self._page(url="https://mirror.example/api/list", raw=self._body())
        arts = crawler_llm_intel.extract_articles_from_json(page)
        self.assertTrue(all(a.url.startswith("https://mirror.example/blog?id=")
                            for a in arts), "域名要从接口 URL 推，不能写死")

    # ---- 2) 截断守卫：接口响应体是兆级 ----

    def test_json_body_prefers_raw_over_truncated_text(self):
        """`text` 在非 HTML 分支被截到 20000 字符，日期全在 extra 里 → 只能读 `raw`。

        Regression: 只改 yaml 换源、不动抓取层时，实测 4.9MB 响应截断后前 20000 字符里
        `"date"` 出现 **0** 次，整源 0 条目，而产物上看不出任何异常。
        """
        padded = self._body([
            {"title": "开头的一篇", "path": "first", "content": "填充正文" * 8000},
            {"title": "Qwen3-Max 正式发布", "path": "qwen3-max",
             "extra": {"date": "2026-09-20"}},
        ])
        truncated = padded[:20000]
        self.assertNotIn('"date"', truncated, "夹具前提：截断后确实拿不到日期")
        page = self._page(raw=padded, text=truncated)
        arts = {a.url: a for a in crawler_llm_intel.extract_articles_from_json(page)}
        self.assertIn("https://qwen.ai/blog?id=qwen3-max", arts,
                      "必须从 raw 拿到完整响应体：截断后连条目本身都不在里面")
        self.assertEqual(arts["https://qwen.ai/blog?id=qwen3-max"].date, "2026-09-20")
        self.assertTrue(crawler_llm_intel.json_api_body(page))

    def test_json_api_body_detection(self):
        self.assertEqual(crawler_llm_intel.json_api_body(
            self._page(raw="<html></html>")), "", "HTML 页不是数据接口")
        for body in ('{"a": 1}', '[{"a": 1}]', '  {"a": 1}'):
            self.assertEqual(crawler_llm_intel.json_api_body(self._page(raw=body)),
                             body.lstrip())
        # 只有 text 时也要认得出来（--rebuild-only 之外的兜底路径）
        self.assertTrue(crawler_llm_intel.json_api_body(
            self._page(raw="", text='{"a": 1}')))

    def test_fetch_keeps_full_body_for_news_types(self):
        """抓取层：非 HTML 响应体对动态类源必须留全文（`text` 的 20000 字符上限不够）。

        Regression: 只改 yaml 换源、不动抓取层时，千问接口实测响应 4.9MB，
        前 20000 字符里 `"date"` 出现 **0** 次，配好源跑下来是 0 条目。
        """
        body = self._body([
            {"title": "开头的一篇", "path": "first",
             "content": "填充正文" * 8000},          # 把日期挤到 20000 字符之后
            {"title": "后面的一篇", "path": "second",
             "extra": {"date": "2026-09-20"}},
        ])
        self.assertGreater(len(body), 20000, "夹具前提：响应体要超过旧的截断上限")
        resp = mock.Mock(status_code=200, url=self.API, text=body,
                         headers={"Content-Type": "application/json"},
                         encoding="utf-8")
        session = mock.Mock()
        session.get.return_value = resp
        page = crawler_llm_intel._fetch_with_requests(
            session, self.API, "research", (1.0, 2.0), retries=0)
        self.assertTrue(page.ok)
        self.assertNotIn('"date"', page.text[:20000])
        urls = [a.url for a in crawler_llm_intel.extract_articles_from_json(page)]
        self.assertIn("https://qwen.ai/blog?id=second", urls,
                      "全文留在 raw 里才提得出 20000 字符之后的条目")

    def test_fetch_still_truncates_non_news_body(self):
        """对照组：情报页（非 NEWS_TYPES）仍按 20000 字符截断，不把兆级正文常驻内存。"""
        body = '{"quota": "' + "x" * 60000 + '"}'
        resp = mock.Mock(status_code=200, url="https://q.example/api/quota",
                         text=body, headers={"Content-Type": "application/json"},
                         encoding="utf-8")
        session = mock.Mock()
        session.get.return_value = resp
        page = crawler_llm_intel._fetch_with_requests(
            session, "https://q.example/api/quota", "free_quota", (1.0, 2.0),
            retries=0)
        self.assertEqual(len(page.text), 20000)
        self.assertEqual(page.raw, "", "情报页不需要全文")

    # ---- 3) collect_news_articles 的步骤编排 ----

    def test_html_fallback_skips_api_body(self):
        """步骤 3 不得把接口响应体喂给 HTML 提取器。

        Regression: 实测千问接口经 `extract_changelog_sections` 凭空造出 **53** 条，
        URL 全是「接口地址 + 合成 `#d-<日期>-<n>` 锚点」（点进去是 4.9MB 的 JSON），
        标题里还混着文章正文的小标题。
        """
        page = self._page()
        junk = crawler_llm_intel.extract_articles_from_page(page, max_items=100)
        self.assertTrue(any("#d-" in a.url or a.url == self.API for a in junk),
                        "夹具前提：HTML 提取器对这个响应体确实会产出伪条目")

        intel = self._intel([page])
        with mock.patch.object(crawler_llm_intel, "extract_articles_from_page",
                              wraps=crawler_llm_intel.extract_articles_from_page) as spy:
            crawler_llm_intel.collect_news_articles(intel, session=None)
        spy.assert_not_called()
        urls = [a.url for a in intel.all_news_articles]
        self.assertTrue(urls, "接口条目本身要进归档")
        self.assertTrue(all(u.startswith("https://qwen.ai/blog?id=") for u in urls),
                        f"不得出现伪锚点条目：{urls}")

    def test_api_step_runs_after_html_fallback(self):
        """接口条目若先进 `articles`，步骤 3 的 `if not articles` 会把同厂商的 HTML
        动态页永久挡掉 —— 而归档只增不减，这种「静默停更」在产物上完全看不出来。"""
        html_page = crawler_llm_intel.PageResult(
            url="https://qwen.ai/updates", stype="updates", ok=True,
            final_url="https://qwen.ai/updates", text="y" * 300)
        html_art = crawler_llm_intel.Article(
            title="来自 HTML 动态页的条目", url="https://qwen.ai/updates/one",
            date="2026-09-18")
        intel = self._intel([self._page(), html_page])
        with mock.patch.object(crawler_llm_intel, "extract_articles_from_page",
                              return_value=[html_art]):
            crawler_llm_intel.collect_news_articles(intel, session=None)
        urls = [a.url for a in intel.all_news_articles]
        self.assertIn("https://qwen.ai/updates/one", urls, "HTML 动态页不得被接口条目挡掉")
        self.assertIn("https://qwen.ai/blog?id=qwen3-max", urls)

    def test_failed_api_page_yields_nothing(self):
        """抓取失败的接口页不得产出条目 —— 响应体可能仍在（503 也常带 JSON 错误体）。"""
        page = self._page(ok=False)
        self.assertTrue(crawler_llm_intel.json_api_body(page),
                        "夹具前提：失败页仍带着可解析的响应体")
        intel = self._intel([page])
        crawler_llm_intel.collect_news_articles(intel, session=None)
        self.assertEqual(intel.all_news_articles, [])

    # ---- 4) 产物渲染：印给人看的地址 ----

    def test_feeds_md_prints_human_url_and_api_hint(self):
        intel = self._intel([self._page()])
        intel.news_articles = intel.all_news_articles = [
            crawler_llm_intel.Article(title="Qwen3-Max 正式发布",
                                      url="https://qwen.ai/blog?id=qwen3-max",
                                      date="2026-09-20")]
        md = crawler_llm_intel.render_news_section([intel], "https://x.example/feeds")
        self.assertIn(f"- 页面：[研究页]({self.HUMAN})", md)
        self.assertNotIn("article/retrieval", md,
                         "订阅入口不得印接口长串（读者点进去是 4.9MB 的 JSON）")
        self.assertIn("🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口", md)
        self.assertNotIn("未发现 RSS/Atom 链接", md,
                         "接口源本来就没有 HTML 页面可发现，这句是错话")

    def test_feeds_md_api_hint_survives_rebuild(self):
        """重建出的页没有响应体，`json_api_body` 判不出来 —— 靠 display_url 兜住。

        否则同一份产物在实抓与 --rebuild-only 之间来回翻这一行。
        """
        page = crawler_llm_intel.PageResult(
            url=self.API, stype="research", ok=True, final_url=self.API,
            display_url=self.HUMAN)
        intel = self._intel([page])
        intel.news_articles = intel.all_news_articles = [
            crawler_llm_intel.Article(title="Qwen3-Max 正式发布",
                                      url="https://qwen.ai/blog?id=qwen3-max",
                                      date="2026-09-20")]
        md = crawler_llm_intel.render_news_section([intel], "https://x.example/feeds")
        self.assertIn("🔌 官方未提供 RSS/Atom", md)
        self.assertNotIn("未发现 RSS/Atom 链接", md)

    def test_archive_subscription_entry_prints_human_url(self):
        intel = self._intel([self._page()])
        intel.news_articles = intel.all_news_articles = [
            crawler_llm_intel.Article(title="Qwen3-Max 正式发布",
                                      url="https://qwen.ai/blog?id=qwen3-max",
                                      date="2026-09-20")]
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            with mock.patch.object(crawler_llm_intel, "translate_to_zh", lambda t: t):
                crawler_llm_intel.write_news_archives(out, [intel], clean_removed=False)
            text = (out / "aliyun_qwen.md").read_text(encoding="utf-8")
        self.assertIn(f"- 页面：[研究页]({self.HUMAN})", text)
        self.assertNotIn("article/retrieval", text)

    # ---- 5) --rebuild-only 的状态回填 ----

    YAML = f"""
vendors:
  - id: aliyun_qwen
    brand: 通义千问 Qwen
    homepage: https://qwen.ai
    products: []
sources:
  - vendor_id: aliyun_qwen
    type: research
    url: "{API}"
    page: {HUMAN}
"""

    def test_rebuild_restores_display_url_and_page_state(self):
        """产物里印的是 display_url，状态也只能按它找回来。

        Regression: 只按 yaml `url` 匹配时状态匹配不上，「上一轮接口抓取失败」的 ❌
        标记被丢掉，重建出来的产物于是宣称这个源是健康的。
        """
        news_md = (
            "# 动态总览\n\n"
            "### 通义千问 Qwen (aliyun_qwen)\n"
            f"- 页面：[研究页]({self.HUMAN})\n"
            "  - ❌ 抓取失败：HTTP 503（可直接访问页面查看）\n"
        )
        states = crawler_llm_intel._parse_news_md_page_states(news_md)
        self.assertFalse(states["aliyun_qwen"][0]["ok"], "夹具前提：❌ 行要被解析出来")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir()
            (root / "intel.yaml").write_text(self.YAML, encoding="utf-8")
            vendors, sources = crawler_llm_intel.parse_yaml(root / "intel.yaml")
            grouped = crawler_llm_intel.group_sources_by_vendor(sources)
            intel_list = crawler_llm_intel.rebuild_intel_from_disk(
                vendors, grouped, states, root / "llm-news")
        self.assertEqual(len(intel_list), 1)
        page = intel_list[0].news_pages[0]
        self.assertEqual(page.display_url, self.HUMAN)
        self.assertEqual(page.url, self.API)
        self.assertFalse(page.ok, "接口抓取失败的 ❌ 标记不得在重建中丢失")
        self.assertEqual(page.stype, "research")

    def test_yaml_declares_page_for_api_source(self):
        """yaml 侧的契约：接口源必须带 `page`，否则产物会把接口长串印给读者。"""
        root = Path(__file__).resolve().parent
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        api_sources = [s for s in sources
                       if any(k in (s.get("url") or "") for k in ("/api/", "wp-json"))
                       and (s.get("type") or "") in crawler_llm_intel.NEWS_TYPES]
        self.assertTrue(api_sources, "至少有一个配置的数据接口源可校验")
        for s in api_sources:
            self.assertTrue(s.get("page"), f"数据接口源缺 page：{s}")
            self.assertNotIn("/api/", s["page"], "page 必须是给人看的地址")
            self.assertNotIn("wp-json", s["page"])


class TestWordpressNewsSource(unittest.TestCase):
    """WordPress `wp-json` 作为动态源（AI21）—— 第二个 JSON 消费者，形状完全不同。

    换源动因是实测出来的缺陷：AI21 归档 13 条**全是** `blog/#d-<日期>-<n>` 合成锚点，
    一条都打不开（与 deepseek / x.ai / claude 那个缺陷同源，见
    NEWS_CANONICAL_ONLY_VENDORS）。站上没有 RSS：/feed、/blog/feed、/rss.xml 实测全部
    落到首页 HTML 或 404，只有 wp-json 给规范直链与精确发布时间。
    """

    ENDPOINT = ("https://www.ai21.com/wp-json/wp/v2/posts?per_page=100"
                "&orderby=date&order=desc&_fields=date,link,title")
    HUMAN = "https://www.ai21.com/blog"

    @staticmethod
    def _day(offset_days: int) -> str:
        """相对抓取日的日期，测试不随时间腐烂。"""
        return (date.today() - timedelta(days=offset_days)).isoformat()

    def _body(self, items=None):
        return json.dumps(items if items is not None else [
            # title 是 `{"rendered": ...}` 且带 HTML 实体，link 带尾斜杠
            {"date": f"{self._day(10)}T14:25:38",
             "link": "https://www.ai21.com/blog/you-need-a-verifier/",
             "title": {"rendered": "You don&#8217;t need a frontier model. "
                                   "You need a verifier."}},
            {"date": f"{self._day(400)}T09:00:00",
             "link": "https://www.ai21.com/blog/older-post/",
             "title": {"rendered": "Better and cheaper together"}},
            {"date": f"{self._day(900)}T09:00:00",          # 超出两年窗口
             "link": "https://www.ai21.com/blog/ancient-post/",
             "title": {"rendered": "2023 年的旧帖不该灌进浏览页"}},
            {"date": "", "link": "https://www.ai21.com/blog/no-date/",
             "title": {"rendered": "没有日期的条目照收，只是排到最后"}},
            {"date": (date.today() + timedelta(days=30)).isoformat() + "T00:00:00",
             "link": "https://www.ai21.com/blog/from-the-future/",
             "title": {"rendered": "日期写在未来的条目"}},
            {"date": self._day(20), "link": "",             # 丢：没有 link 打不开
             "title": {"rendered": "缺 link 的条目"}},
            {"date": self._day(20), "link": "https://www.ai21.com/blog/x/",
             "title": {"rendered": "太短"}},                # 丢：标题 < 4 字符
            "不是字典的一行",
        ], ensure_ascii=False)

    def _page(self, body=None, stype="blog"):
        return crawler_llm_intel.PageResult(
            url=self.ENDPOINT, stype=stype, ok=True, final_url=self.ENDPOINT,
            raw=body if body is not None else self._body(), display_url=self.HUMAN)

    def _intel(self, pages, vendor_id="ai21_labs", brand="AI21 Labs"):
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand=brand, homepage="", products=[])
        intel.news_pages = pages
        return intel

    # ---- 解析 ----

    def test_wordpress_adapter_decodes_title_and_trims_date(self):
        arts = {a.url: a for a in crawler_llm_intel.extract_articles_from_wordpress(
            self._page())}
        url = "https://www.ai21.com/blog/you-need-a-verifier/"
        self.assertIn(url, arts, "link 就是站方给的规范地址，原样保留")
        self.assertEqual(arts[url].title,
                         "You don\u2019t need a frontier model. You need a verifier.",
                         "`&#8217;` 这类实体要解码，否则进归档就是 `&#8217;` 字面量")
        self.assertEqual(arts[url].date, self._day(10), "date 带时间后缀，只取前 10 位")
        self.assertEqual(arts[url].source, "官方内容接口")
        self.assertEqual(arts[url].stype, "blog")

    def test_wordpress_window_drops_aged_posts(self):
        urls = {a.url for a in crawler_llm_intel.extract_articles_from_wordpress(
            self._page())}
        self.assertIn("https://www.ai21.com/blog/older-post/", urls, "窗口内的要留")
        self.assertNotIn("https://www.ai21.com/blog/ancient-post/", urls,
                         "超过两年的旧帖不收：浏览页不是历史存档")

    def test_wordpress_window_is_rolling_not_fixed(self):
        """窗口按「抓取日减天数」算，不是写死日期 —— 写死会随时间越放越宽。"""
        items = [{"date": f"{self._day(cut)}T00:00:00",
                  "link": f"https://www.ai21.com/blog/p{cut}/",
                  "title": {"rendered": f"第 {cut} 天前的一篇帖子"}}
                 for cut in (729, 731)]
        urls = {a.url.rsplit("/p", 1)[-1].strip("/") for a in
                crawler_llm_intel.extract_articles_from_wordpress(self._page(self._body(items)))}
        self.assertEqual(urls, {"729"}, "窗口边界外一天的必须被挡掉")
        # 同一个夹具把窗口放宽就都在 —— 证明挡住它的是窗口，不是别的判据
        wide = crawler_llm_intel.extract_articles_from_wordpress(
            self._page(self._body(items)), window_days=5 * 365)
        self.assertEqual(len(wide), 2)

    def test_wordpress_window_rolls_with_the_clock(self):
        """把抓取日推到三年后，同一批帖子的去留必须跟着变。

        写死一个 cutoff 基准日（哪怕算法同样是「减 730 天」）在这里就会露馅：
        老帖会被永久放行，窗口随着时间越放越宽。
        """
        future = datetime(2029, 1, 1)
        ref = (future - timedelta(days=crawler_llm_intel.JSON_NEWS_WINDOW_DAYS)).date()
        items = [{"date": f"{(ref + timedelta(days=1)).isoformat()}T00:00:00",
                  "link": "https://www.ai21.com/blog/inside/",
                  "title": {"rendered": "窗口内的一条帖子"}},
                 {"date": f"{(ref - timedelta(days=1)).isoformat()}T00:00:00",
                  "link": "https://www.ai21.com/blog/outside/",
                  "title": {"rendered": "窗口外的一条帖子"}}]
        clock = mock.Mock()
        clock.now.return_value = future
        page = self._page(self._body(items))
        with mock.patch.object(crawler_llm_intel, "datetime", clock):
            urls = {a.url.rsplit("/", 2)[-2] for a in
                    crawler_llm_intel.extract_articles_from_wordpress(page)}
        self.assertEqual(urls, {"inside"},
                         "以 2029-01-01 为抓取日时，边界应按 window 天数整体前移")

    def test_wordpress_keeps_undated_and_defuses_future_dates(self):
        arts = {a.url: a for a in crawler_llm_intel.extract_articles_from_wordpress(
            self._page())}
        self.assertIn("https://www.ai21.com/blog/no-date/", arts,
                      "没有日期只是排到末尾，条目本身不该消失")
        future = arts.get("https://www.ai21.com/blog/from-the-future/")
        self.assertIsNotNone(future)
        self.assertEqual(future.date, "", "远未来日期要在入口丢掉（归档只增不减）")

    def test_wordpress_drops_unusable_rows(self):
        urls = [a.url for a in crawler_llm_intel.extract_articles_from_wordpress(
            self._page())]
        self.assertNotIn("", urls, "没有 link 的条目打不开")
        self.assertNotIn("https://www.ai21.com/blog/x/", urls, "标题过短不是文章")
        self.assertNotIn("不是字典的一行", urls)

    def test_wordpress_respects_max_items(self):
        items = [{"date": self._day(1), "link": f"https://www.ai21.com/blog/p{i}/",
                  "title": {"rendered": f"第 {i} 篇帖子"}} for i in range(300)]
        arts = crawler_llm_intel.extract_articles_from_wordpress(
            self._page(self._body(items)), max_items=5)
        self.assertEqual(len(arts), 5)

    def test_shapes_do_not_cross(self):
        """两种接口形状互不认领：认错了会把 0 条当成「源停更」。"""
        wp_page = self._page()
        qwen_shape = json.dumps({"data": {"articles": [
            {"title": "Qwen3-Max 正式发布", "path": "qwen3-max",
             "extra": {"date": self._day(5)}}]}}, ensure_ascii=False)
        self.assertEqual(crawler_llm_intel.extract_articles_from_json(wp_page), [],
                         "千问适配器不该认 WP 的裸数组")
        self.assertEqual(
            crawler_llm_intel.extract_articles_from_wordpress(
                crawler_llm_intel.PageResult(url="https://qwen.ai/api/x", stype="research",
                                             ok=True, raw=qwen_shape)),
            [], "WP 适配器不该认千问的 data.articles")

    # ---- 步骤 3.5 分派 ----

    def test_collect_news_dispatches_to_wordpress_adapter(self):
        intel = self._intel([self._page()])
        with mock.patch.object(crawler_llm_intel, "extract_articles_from_page",
                              wraps=crawler_llm_intel.extract_articles_from_page) as spy:
            crawler_llm_intel.collect_news_articles(intel, session=None)
        spy.assert_not_called()
        urls = [a.url for a in intel.all_news_articles]
        self.assertTrue(urls and all("#d-" not in u for u in urls),
                        f"接口源不得产出合成锚点：{urls}")
        self.assertIn("https://www.ai21.com/blog/you-need-a-verifier/", urls)

    def test_feeds_md_hint_does_not_claim_client_rendering(self):
        """两家的接口源共用一行提示，措辞只能陈述共同事实。

        AI21 是 WordPress **服务端**渲染，弃用 HTML 是因为列表页只给合成锚点且官方
        没留 RSS；提示里写「页面为前端渲染」对它就是一句假话（千问那句才是）。
        """
        intel = self._intel([self._page()])
        intel.news_articles = intel.all_news_articles = []
        md = crawler_llm_intel.render_news_section([intel], "https://x.example/feeds")
        self.assertIn("🔌 官方未提供 RSS/Atom 订阅源，条目取自官方数据接口", md)
        self.assertNotIn("前端渲染", md)
        self.assertNotIn("wp-json", md, "订阅入口印 yaml `page` 的人类地址，不印接口长串")

    # ---- 老锚点收口（换源的直接动因） ----

    def _anchored_intel(self):
        intel = self._intel([self._page()])
        intel.all_news_articles = [
            crawler_llm_intel.Article(title="合成锚点老条目",
                                      url="https://www.ai21.com/blog/#d-2026-08-19-0",
                                      date="2026-08-19"),
            crawler_llm_intel.Article(title="有直链的新条目",
                                      url="https://www.ai21.com/blog/new-post",
                                      date="2026-09-20"),
        ]
        intel.news_articles = intel.all_news_articles
        return intel

    def test_ai21_is_canonical_only_so_anchors_stop_shipping(self):
        self.assertIn("ai21_labs", crawler_llm_intel.NEWS_CANONICAL_ONLY_VENDORS,
                      "换源前那批 blog/#d-… 锚点全是死链，产出层必须挡掉")
        urls = [a.url for a in crawler_llm_intel._rss_articles(
            self._anchored_intel(), date.today().isoformat())]
        self.assertEqual(urls, ["https://www.ai21.com/blog/new-post"],
                         "只留规范直链；归档 .md 仍全量留档")

    def test_anchor_filter_does_not_spill_to_other_vendors(self):
        """对照组：没进白名单的厂商，锚点就是它的条目身份，不能跟着挡。"""
        intel = self._anchored_intel()
        intel.vendor_id = "minimax"
        urls = [a.url for a in crawler_llm_intel._rss_articles(
            intel, date.today().isoformat())]
        self.assertIn("https://www.ai21.com/blog/#d-2026-08-19-0", urls,
                      "白名单外的厂商维持原状")

    # ---- yaml 契约 ----

    def test_yaml_ai21_source_shape(self):
        root = Path(__file__).resolve().parent
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        src = next(s for s in sources if s.get("vendor_id") == "ai21_labs"
                   and "wp-json" in (s.get("url") or ""))
        self.assertEqual(src.get("page"), "https://www.ai21.com/blog")
        self.assertEqual(src.get("type"), "blog")
        # 窗口必须在爬虫侧，URL 里不许出现固定日期
        self.assertNotIn("after=", src["url"],
                         "写死 after= 日期会随时间越放越宽，等于没有窗口")
        self.assertIn("_fields=", src["url"], "不裁字段会把整篇正文拉回来")
        listing = [s for s in sources if (s.get("url") or "") == "https://www.ai21.com/blog"]
        self.assertEqual(listing, [], "列表页源已换掉")


class TestHunyuanNewsSource(unittest.TestCase):
    """腾讯混元官网 research 页背后的接口 —— 第三个 JSON 消费者（2026-11-21 换源）。

    换源动因：原 `updates` 指向腾讯云文档「混元大模型产品动态」（1729/97765），那页是
    一张**表格**（日期列 + 发布说明），抽出来的是「1. 适用场景：AI 数字分身…」这种表格
    碎片：95 条里大量重复、最新停在 2026-06-22（混元迁 TokenHub 后旧平台只留迁移公告）。
    官网 research 才是带日期的真动态（14 篇，含 Hy4 flash 的 API 价目表）。

    三处站点私有约定：接口只收 POST（GET 405）、只认 `Accept-Language: zh`（`zh-CN`
    就回英文那 12 条）、详情页 slug 在 `customUrl`（论文类为空，只有数字 id）。
    """

    API = "https://api.hunyuan.tencent.com/api/blog/publicList"
    HUMAN = "https://hunyuan.tencent.com/research"

    @staticmethod
    def _items():
        return [
            {"id": 100145, "title": "Hy4 flash：日常工作的极致性价比模型",
             "customUrl": "hy4-flash", "displayPublishTime": 1794758400,
             "publishedAt": 1794803377, "lang": "zh"},
            # 论文类：customUrl 为空，详情页只有数字 id（/research/<id> 实测能打开）
            {"id": 100116, "title": "当大模型强化学习走向规模化",
             "customUrl": "", "displayPublishTime": 1790006400},
            {"id": 100117, "title": "太短", "customUrl": "x"},
            {"id": "", "title": "既没有 slug 也没有 id 的条目", "customUrl": ""},
            "不是字典的条目",
        ]

    def _body(self):
        return json.dumps({"code": 0, "msg": "success",
                           "data": {"totalNum": len(self._items()),
                                    "list": self._items()}},
                          ensure_ascii=False)

    def _page(self, *, raw=None, url=API, display_url=HUMAN):
        return crawler_llm_intel.PageResult(
            url=url, stype="research", ok=True, final_url=url,
            raw=self._body() if raw is None else raw, display_url=display_url)

    # ---- 1) 适配器解析 ----

    def test_adapter_parses_official_shape(self):
        arts = crawler_llm_intel.extract_articles_from_hunyuan(self._page())
        by_url = {a.url: a for a in arts}
        art = by_url["https://hunyuan.tencent.com/research/hy4-flash"]
        self.assertEqual(art.title, "Hy4 flash：日常工作的极致性价比模型")
        # displayPublishTime 是北京时间零点：CI 在 UTC 跑时按本机时区换算会退一天
        self.assertEqual(art.date, "2026-11-16")
        self.assertEqual(art.source, "官方 JSON 接口")
        self.assertEqual(art.stype, "research")

    def test_paper_entries_fall_back_to_numeric_id(self):
        arts = crawler_llm_intel.extract_articles_from_hunyuan(self._page())
        urls = {a.url for a in arts}
        self.assertIn("https://hunyuan.tencent.com/research/100116", urls,
                      "customUrl 为空的论文条目用数字 id 拼正链")

    def test_adapter_drops_junk(self):
        arts = crawler_llm_intel.extract_articles_from_hunyuan(self._page())
        titles = [a.title for a in arts]
        self.assertNotIn("太短", titles, "标题 < 4 字符的不是文章")
        self.assertNotIn("既没有 slug 也没有 id 的条目", titles, "拼不出正链就丢")
        self.assertNotIn("不是字典的条目", titles)

    def test_origin_comes_from_page_not_api_host(self):
        """正链必须落在给人看的 host 上：接口在 api.hunyuan.tencent.com。"""
        default = crawler_llm_intel.extract_articles_from_hunyuan(self._page())
        self.assertTrue(all(a.url.startswith("https://hunyuan.tencent.com/research/")
                            for a in default), [a.url for a in default])
        mirrored = crawler_llm_intel.extract_articles_from_hunyuan(
            self._page(display_url="https://mirror.example/research"))
        self.assertTrue(all(a.url.startswith("https://mirror.example/research/")
                            for a in mirrored), "origin 要从 page 推，不能写死")

    def test_adapter_returns_empty_for_unusable_bodies(self):
        cases = {
            "HTML 页": "<html><body>前端渲染的空壳</body></html>",
            "坏 JSON": '{"data": {"list": [',
            "缺 list": '{"data": {"totalNum": 14}}',
            "list 不是列表": '{"data": {"list": {"a": 1}}}',
            "空正文": "",
        }
        for label, body in cases.items():
            self.assertEqual(
                crawler_llm_intel.extract_articles_from_hunyuan(self._page(raw=body)),
                [], label)

    # ---- 2) 抓取层：POST + 语言头 + 不走浏览器 ----

    def test_post_source_sends_json_with_source_headers(self):
        resp = mock.Mock(status_code=200, url=self.API, text=self._body(),
                         headers={"Content-Type": "text/plain; charset=utf-8"},
                         encoding="utf-8")
        session = mock.Mock()
        session.post.return_value = resp
        browser = mock.Mock(enabled=True)
        page = crawler_llm_intel.fetch_url(
            session, self.API, "research", browser=browser,
            post={"pageNum": 1, "pageSize": 1000, "renderType": 0},
            accept_language="zh")
        self.assertTrue(page.ok)
        self.assertEqual(session.post.call_count, 1, "声明了 post 就必须走 POST")
        self.assertEqual(session.get.call_count, 0, "POST 源不该再发一遍 GET")
        self.assertEqual(session.post.call_args.kwargs["json"],
                         {"pageNum": 1, "pageSize": 1000, "renderType": 0})
        self.assertEqual(session.post.call_args.kwargs["headers"]["Accept-Language"],
                         "zh", "源级语言头要盖过 lang 表里的 zh-CN")

    def test_failed_post_source_does_not_fall_through_to_browser(self):
        """浏览器只能发 GET：POST 源失败时转浏览器只会把「失败」翻成「ok 但 0 条」。"""
        resp = mock.Mock(status_code=405, url=self.API, text="", headers={},
                         encoding="utf-8")
        session = mock.Mock()
        session.post.return_value = resp
        browser = mock.Mock(enabled=True)
        page = crawler_llm_intel.fetch_url(session, self.API, "research",
                                           browser=browser, post={})
        self.assertFalse(page.ok)
        self.assertFalse(browser.render.called)

    # ---- 3) 语言声明：文章页要能查到这条源是中文 ----

    def test_accept_language_override_follows_article_urls(self):
        """语言头覆盖要按 host 跟到文章页：混元只认裸 `zh`，`zh-CN` 就变英文版。"""
        srcs = [{"vendor_id": "tencent_hunyuan", "type": "research",
                 "lang": "zh", "url": self.API, "page": self.HUMAN,
                 "accept_language": "zh"}]
        table = crawler_llm_intel.news_source_accept_languages(srcs)
        self.assertEqual(table.get("hunyuan.tencent.com/research"), "zh",
                         "正文页与列表接口同一套语言判定，覆盖值要一起跟过去")
        self.assertEqual(crawler_llm_intel.declared_source_accept_language(
            "https://hunyuan.tencent.com/research/hy4-flash", table), "zh")

    def test_browser_render_uses_the_override_header(self):
        seen = {}

        class _Page:
            def set_extra_http_headers(self, headers):
                seen.update(headers)

        bs = crawler_llm_intel.BrowserSession(enabled=False)
        bs._page = _Page()
        bs._ensure = lambda: True
        bs._render_once = lambda url: ("<html></html>", url, 200)
        bs.render("https://hunyuan.tencent.com/research/hy4-flash", lang="zh",
                  accept_language="zh")
        self.assertEqual(seen.get("Accept-Language"), "zh",
                         "覆盖值必须压过 _LANG_HEADERS 里那条带 q 值的 zh-CN 串")

    def test_human_page_is_registered_for_declared_language(self):
        srcs = [{"vendor_id": "tencent_hunyuan", "type": "research",
                 "lang": "zh", "url": self.API, "page": self.HUMAN}]
        table = crawler_llm_intel.news_source_langs(srcs)
        self.assertEqual(table.get("api.hunyuan.tencent.com/api"), "zh")
        self.assertEqual(crawler_llm_intel.declared_source_lang(
            "https://hunyuan.tencent.com/research/hy4-flash", table), "zh",
            "只登记接口 URL 的话，正文抓取与浏览器兜底查不到语言，中文站会被渲染成英文")

    # ---- 4) yaml 契约与退役旧源 ----

    def test_yaml_declares_post_headers_and_page(self):
        root = Path(__file__).resolve().parent
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        src = next(s for s in sources
                   if s.get("vendor_id") == "tencent_hunyuan"
                   and s.get("type") == "research")
        self.assertTrue(str(src["url"]).startswith("https://api.hunyuan.tencent.com/"),
                        "混元动态只能走官方接口（页面是 CSR 空壳）")
        self.assertEqual(src.get("post"),
                         {"pageNum": 1, "pageSize": 1000, "renderType": 0})
        self.assertEqual(src.get("accept_language"), "zh",
                         "换成 zh-CN 接口就回英文那 12 条")
        self.assertEqual(src.get("page"), self.HUMAN)
        self.assertEqual(src.get("lang"), "zh")

    def test_tencent_changelog_prefix_is_retired(self):
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://cloud.tencent.com/document/product/1729/97765#t2026-06-22-0"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://cloud.tencent.com/document/product/1729/97731"),
            "同厂商的计费页是情报页，不能被退役前缀误伤")

class TestKimiBlogSource(unittest.TestCase):
    """月之暗面 Kimi 研究博客（www.kimi.com/blog/）—— 第一个站点专用**页面**适配器。

    换源动因（2026-11-21）：原 `changelog` 指向开放平台更新日志，卡片锚文本把「标题 +
    整段说明」粘成一串（27 条里 22 条标题 100+ 字），且只有 API 变更、没有研究发布。
    官网研究博客有日期、有站内文章，但卡片是 div + 绝对定位的空锚点，通用链接提取会
    把标题/日期拼成合成锚点；列表数据在 Next.js RSC 流的 `articleList` 里。
    """

    URL = "https://www.kimi.com/blog/"

    @staticmethod
    def _items():
        return [
            {"id": "kimi-k3-1-pro", "title": "Kimi K3.1 Pro", "date": "2026-10-24",
             "href": "/en/blog/kimi-k3-1-pro"},
            {"id": "kimi-k2-6", "title": "Kimi K2.6", "date": "2026-04-20",
             "href": "/en/blog/kimi-k2-6"},
            # 外链（GitHub / HF / 项目主页）不是文章：没有正文可抓，必须跳过
            {"id": "Kimi-Dev", "title": "Kimi-Dev", "date": "2025-06-17",
             "href": "https://github.com/MoonshotAI/Kimi-Dev"},
            {"id": "Moonlight", "title": "Muon is Scalable for LLM Training",
             "date": "2025-02-23", "href": "https://github.com/MoonshotAI/Moonlight"},
            {"id": "", "title": "没有 href 的条目", "date": "2025-01-01", "href": ""},
            {"id": "x", "title": "太短", "date": "2025-01-01",
             "href": "/en/blog/x"},
            "不是字典的条目",
        ]

    def _html(self, items=None):
        payload = {"articleList": {"cardLayout": "firstCardHero",
                                  "items": self._items() if items is None else items}}
        flight = "9:" + json.dumps(payload, ensure_ascii=False) + "\n"
        return ("<html><body><script>self.__next_f.push([1,"
                + json.dumps(flight, ensure_ascii=False)
                + "])</script></body></html>")

    def _page(self, html=None, url=URL):
        return crawler_llm_intel.PageResult(url=url, stype="blog", ok=True,
                                            final_url=url, raw=self._html() if html is None else html)

    def test_adapter_reads_article_list_from_flight_payload(self):
        arts = crawler_llm_intel.extract_articles_from_kimi_blog(self._page())
        by_url = {a.url: a for a in arts}
        art = by_url["https://www.kimi.com/blog/kimi-k3-1-pro"]
        self.assertEqual(art.title, "Kimi K3.1 Pro")
        self.assertEqual(art.date, "2026-10-24")
        self.assertEqual(art.stype, "blog")
        self.assertEqual(art.source, "官方页面")

    def test_canonical_url_drops_the_en_prefix(self):
        """卡片 href 是 /en/blog/<slug>（服务端默认英文），正链要落回 /blog/<slug>。"""
        arts = crawler_llm_intel.extract_articles_from_kimi_blog(self._page())
        self.assertIn("https://www.kimi.com/blog/kimi-k2-6", {a.url for a in arts})
        self.assertFalse([a.url for a in arts if "/en/" in a.url])

    def test_external_links_are_not_articles(self):
        arts = crawler_llm_intel.extract_articles_from_kimi_blog(self._page())
        urls = [a.url for a in arts]
        self.assertNotIn("https://github.com/MoonshotAI/Kimi-Dev", urls)
        self.assertNotIn("https://github.com/MoonshotAI/Moonlight", urls)
        self.assertNotIn("太短", [a.title for a in arts])
        self.assertNotIn("不是字典的条目", [a.title for a in arts])

    def test_missing_payload_returns_empty_so_generic_logic_can_take_over(self):
        for label, html in (("普通 HTML", "<html><body><a href='/blog/x'>x</a></body></html>"),
                            ("坏 RSC", "<script>self.__next_f.push([1,\"not json\"])</script>"),
                            ("空正文", "")):
            self.assertEqual(
                crawler_llm_intel.extract_articles_from_kimi_blog(self._page(html=html)),
                [], label)

    def test_site_extractor_is_selected_by_host(self):
        self.assertTrue(crawler_llm_intel.extract_articles_from_site_page(self._page()))
        other = crawler_llm_intel.PageResult(url="https://example.com/blog", stype="blog",
                                             ok=True, final_url="https://example.com/blog",
                                             raw=self._html())
        self.assertEqual(crawler_llm_intel.extract_articles_from_site_page(other), [],
                         "别的站不该被 Kimi 适配器接管")

    def test_yaml_points_at_the_blog_and_retires_the_changelog(self):
        root = Path(__file__).resolve().parent
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        news = [s for s in sources if s.get("vendor_id") == "moonshot_kimi"
                and (s.get("type") or "") in crawler_llm_intel.NEWS_TYPES]
        self.assertEqual([s["url"] for s in news], [self.URL])
        self.assertEqual(news[0].get("lang"), "zh")
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://platform.kimi.com/docs/changelog#2026-09-01-a"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://platform.kimi.com/docs/pricing/chat"),
            "同厂商的定价文档是情报页，不能被退役前缀误伤")

class TestBedrockArticleSource(unittest.TestCase):
    def test_source_is_the_bedrock_blog_category_feed(self):
        root = Path(__file__).resolve().parent
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        news = [s for s in sources if s["vendor_id"] == "aws_bedrock"
                and s["type"] in crawler_llm_intel.NEWS_TYPES]
        [source] = news
        self.assertEqual(source["type"], "feed")
        self.assertTrue(source["url"].endswith("/amazon-bedrock/feed/"))
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://docs.aws.amazon.com/bedrock/latest/userguide/bedrock-ug-doc-history.html#rss-old"))


class TestSenseNovaArticleSource(unittest.TestCase):
    API = "https://www.sensetime.com/api/news"
    PAGE = "https://www.sensetime.com/cn/news"

    def test_official_queries_keep_articles_and_drop_unrelated_coverage(self):
        yesterday = date.today() - timedelta(days=1)
        release = {"title": "SenseNova Loop-9B 正式版发布", "slug": "loop-9b",
                   "releaseDate": f"{yesterday.isoformat()}T17:00:00Z"}
        pr = {"title": "SenseNova U1 Pro 获设计榜第一", "slug": "award",
              "releaseDate": f"{yesterday.isoformat()}T00:00:00Z"}
        pages = [
            crawler_llm_intel.PageResult(url=f"{self.API}?q={query}", stype="news",
                                         ok=True, display_url=self.PAGE,
                                         raw=json.dumps({"items": items, "pageCount": 1}))
            for query, items in (("SenseNova", [release, pr]), ("Token+Plan", [release]))
        ]
        intel = crawler_llm_intel.VendorIntel(
            "sensetime_sensenova", "商汤", self.PAGE, [], news_pages=pages)
        crawler_llm_intel.collect_news_articles(intel, mock.Mock())
        [article] = intel.all_news_articles
        self.assertEqual(article.url, f"{self.PAGE}/loop-9b")
        self.assertEqual(article.date, date.today().isoformat())
        section = crawler_llm_intel.render_news_section([intel])
        self.assertEqual(section.count(f"]({self.PAGE})"), 1)

    def test_archive_keeps_developer_history_and_drops_group_pr(self):
        intel = crawler_llm_intel.VendorIntel("sensetime_sensenova", "商汤", self.PAGE, [])
        news = "https://www.sensetime.com/cn/news"
        with tempfile.TemporaryDirectory() as tmp:
            news_dir = Path(tmp)
            archive = news_dir / "sensetime_sensenova.md"
            archive.write_text(
                f"1. [商汤科技获纳入MSCI中国指数]({news}/stock)（2026-01-20）\n"
                f"2. [空间智能再突破！联合创新研究]({news}/51170214)（2025-11-20）\n"
                f"3. [商汤大装置上架DeepSeek系列模型，限免体验]({news}/51169337)（2025-02-10）\n"
                "4. [SenseNova-Loop-9B](https://huggingface.co/sensenova/SenseNova-Loop-9B)（2026-11-17）\n",
                encoding="utf-8")
            crawler_llm_intel.write_news_archives(news_dir, [intel], clean_removed=False)
            self.assertEqual(
                [a.url for a in crawler_llm_intel.parse_archived_articles(archive)],
                [f"{news}/51170214", f"{news}/51169337"])

    def test_yaml_targets_only_the_technical_category_and_three_official_queries(self):
        from urllib.parse import parse_qs, urlsplit

        root = Path(__file__).resolve().parent
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        news = [s for s in sources if s.get("vendor_id") == "sensetime_sensenova"
                and s.get("type") in crawler_llm_intel.NEWS_TYPES]
        args = []
        for source in news:
            self.assertTrue(source["url"].startswith(self.API + "?"))
            self.assertEqual(source["page"], self.PAGE)
            self.assertEqual(source["lang"], "zh")
            self.assertEqual(source["api"].replace("{page}", "1"), source["url"])
            args.append(parse_qs(urlsplit(source["url"]).query))
        self.assertCountEqual([q["q"][0] for q in args if "q" in q],
                              ["SenseNova", "日日新", "Token Plan"])
        self.assertEqual([q["categoryLabel"] for q in args if "categoryLabel" in q], [["技术博客"]])

    def test_removed_news_has_no_published_body(self):
        root = Path(__file__).resolve().parent
        vid = "sensetime_sensenova"
        urls = {a.url for a in crawler_llm_intel.parse_archived_articles(root / "llm-news" / f"{vid}.md")}
        import fulltext
        ledger = fulltext.load_bodies(root / "docs/feeds/bodies.json")
        self.assertEqual(
            [key for key in ledger if key.startswith(f"{vid}\t") and key.split("\t", 1)[1] not in urls],
            [])


class TestLongCatResearchSource(unittest.TestCase):
    """美团 LongCat 官网首页「最新研究」卡片 —— 卡片指向的才是真实文章。

    换源动因（2026-11-21）：原 `updates` 指向 longcat.chat 的 ChangeLog，15 条「文章」
    其实是同一页上的版本锚点（`#版本-2026-11-02`），正文从同页切出来，不是文章。
    官网首页的 `research-card` 每张卡「阅读更多」就是文章页本身。
    """

    URL = "https://longcat.ai/"

    @staticmethod
    def _card(href, title, day="2026-11-01"):
        # 属性顺序按线上真实写法：href 在 class 之前（写死顺序的正在实测中匹配到 0 条）
        return (f'<a data-v-x="" href="{href}" target="_blank" class="research-card">'
                f'<div class="research-card-thumb"><img></div>'
                f'<div class="research-card-body"><div class="research-card-meta">'
                f'<span class="research-card-tag">文章</span>'
                f'<span class="research-card-date">{day}</span></div>'
                f'<h3>{title}</h3><p>摘要</p>'
                f'<span class="research-card-link">阅读更多 →</span></div></a>')

    def _html(self):
        return ("<html><body><section class=\"research-section\">"
                + self._card("https://longcat.ai/blog/longcat-2.5",
                             "LongCat-2.5：面向智能体任务的原生多模态模型", "2026-11-01")
                + self._card("https://longcat.ai/blog/longcat-2.0",
                             "LongCat-2.0：万亿参数 MoE 大语言模型", "2026-06-29")
                # 阅读更多指向站外论文页：那就是它的真实落点，照收
                + self._card("https://huggingface.co/papers/2605.27209",
                             "Learning to Act under Noise：通过噪声环境增强 Agent 鲁棒性",
                             "2026-05-26")
                # 没有 h3 的卡不是文章
                + '<a class="research-card" href="https://longcat.ai/blog/x"><p>无标题</p></a>'
                + "</section></body></html>")

    def _page(self, html=None, url=URL):
        return crawler_llm_intel.PageResult(url=url, stype="news", ok=True,
                                            final_url=url, raw=self._html() if html is None else html)

    def test_adapter_reads_research_cards(self):
        arts = crawler_llm_intel.extract_articles_from_longcat_home(self._page())
        by_url = {a.url: a for a in arts}
        art = by_url["https://longcat.ai/blog/longcat-2.5"]
        self.assertEqual(art.title, "LongCat-2.5：面向智能体任务的原生多模态模型")
        self.assertEqual(art.date, "2026-11-01")
        self.assertEqual(len(arts), 3)

    def test_external_paper_link_is_kept(self):
        arts = crawler_llm_intel.extract_articles_from_longcat_home(self._page())
        self.assertIn("https://huggingface.co/papers/2605.27209", {a.url for a in arts},
                      "第三张卡的阅读更多就指向论文页，换成合成锚点反而指回首页")

    def test_cards_without_heading_are_skipped(self):
        arts = crawler_llm_intel.extract_articles_from_longcat_home(self._page())
        self.assertNotIn("https://longcat.ai/blog/x", {a.url for a in arts})

    def test_missing_markup_returns_empty_so_generic_logic_can_take_over(self):
        for label, html in (("普通 HTML", "<html><body><h1>LongCat</h1></body></html>"),
                            ("空正文", "")):
            self.assertEqual(
                crawler_llm_intel.extract_articles_from_longcat_home(self._page(html=html)),
                [], label)

    def test_yaml_points_at_the_home_page_and_retires_the_changelog(self):
        root = Path(__file__).resolve().parent
        _vendors, sources = crawler_llm_intel.parse_yaml(root / "llm-intel.yaml")
        news = [s for s in sources if s.get("vendor_id") == "longcat_meituan"
                and (s.get("type") or "") in crawler_llm_intel.NEWS_TYPES]
        self.assertEqual([s["url"] for s in news], [self.URL])
        self.assertTrue(crawler_llm_intel._is_retired_news_url(
            "https://longcat.chat/platform/docs/zh/ChangeLog.html#版本-2026-11-02"))
        self.assertFalse(crawler_llm_intel._is_retired_news_url(
            "https://longcat.chat/platform/docs/zh/token-pack"),
            "同站 Token Pack 文档是情报页，不能被退役前缀误伤")

class TestCorpusTitles(unittest.TestCase):
    """语料 frontmatter 的 `title` 必须来自索引行，不能是抽出来的页面标题。

    实测事故（2026-11-21）：腾讯混元 research 页的 `<title>` 是「腾讯混元」，readability
    抓到小标题时又变成「复杂推理」「新一代旗舰模型」，于是 14 篇语料里 10 篇的 title 是
    站点名/小标题 —— 文章真正的标题（「Hy3 正式发布」）只在 articles.json 那一行里。
    corpus spec §3.2：中文文件用 zh 展示标题，英文文件用原文标题。
    """

    ZH_HTML = ("<html><head><title>腾讯混元</title></head><body><article>"
               "<h1>新一代旗舰模型</h1><p>" + "这是一段中文正文内容。" * 40 + "</p></article></body></html>")
    EN_HTML = ("<html><head><title>Changelog</title></head><body><article>"
               "<p>" + "This is English body text. " * 40 + "</p></article></body></html>")

    def test_zh_body_title_comes_from_the_index_row(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "tencent_hunyuan", "url": "https://x/hy3",
                     "title": "Hy3 正式发布", "date": "2026-07-06", "original_title": ""}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u: (self.ZH_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("tencent_hunyuan", "https://x/hy3")]
            fm, _ = ft.read_body_doc(Path(d) / e["zh_path"])
            self.assertEqual(fm.get("title"), "Hy3 正式发布",
                             "页面 <title>/<h1> 不是文章标题，索引行才是")

    def test_en_body_title_prefers_the_original_title(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "groq", "url": "https://x/chg",
                     "title": "提示词缓存", "date": "", "original_title": "Prompt Caching"}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u: (self.EN_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("groq", "https://x/chg")]
            fm, _ = ft.read_body_doc(Path(d) / e["en_path"])
            self.assertEqual(fm.get("title"), "Prompt Caching",
                             "英文侧要写原文标题，不是页面 <title>（Changelog）也不是译文")

    def test_en_body_falls_back_to_the_page_title_without_an_original(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "groq", "url": "https://x/chg2",
                     "title": "提示词缓存", "date": "", "original_title": ""}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u: (self.EN_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("groq", "https://x/chg2")]
            fm, _ = ft.read_body_doc(Path(d) / e["en_path"])
            self.assertEqual(fm.get("title"), "Changelog",
                             "没有原文标题时退回页面标题，绝不把中文展示标题写进英文文件")
            key = ft.bodies_key("groq", rows[0]["url"])
            ft.mark_translated(Path(d), bodies, key=key, zh_body_md="正文。", translator="agent",
                               today="2026-11-21")
            zh_fm, _ = ft.read_body_doc(Path(d) / e["zh_path"])
            self.assertEqual(zh_fm["original_title"], "")
            self.assertEqual(ft.translation_qc(Path(d), [e["zh_path"]])["hard"], 0)

    def test_translation_uses_backfilled_original_for_its_anchor_and_keeps_agent_correction(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            url = "https://x/changelog#one"
            key = ft.bodies_key("demo", url)
            slug = ft.url_hash(url)
            en_rel = f"docs/articles/demo/{slug}.en.md"
            ft.write_body_doc(root / en_rel, {"title": "Changelog"}, "English body.")
            bodies = {key: {"slug": slug, "en_path": en_rel, "title": "发布说明"}}
            index = root / "docs/feeds/articles.json"
            index.parent.mkdir(parents=True)
            index.write_text(json.dumps({
                "fields": ["vendor", "url", "title", "original_title"],
                "articles": [["demo", url, "发布说明", "Release one"],
                             ["demo", "https://x/changelog#two", "另一条", "Release two"]],
            }), encoding="utf-8")
            ft.mark_translated(root, bodies, key=key, zh_body_md="正文。", translator="agent",
                               today="2026-12-06")
            zh_path = root / bodies[key]["zh_path"]
            fm, body = ft.read_body_doc(zh_path)
            self.assertEqual(fm["original_title"], "Release one")
            ft.write_body_doc(zh_path, dict(fm, original_title=""), body)
            self.assertEqual(ft.translation_qc(root, [bodies[key]["zh_path"]])["hard"], 1)

            fm["original_title"] = "Manually verified title"
            ft.write_body_doc(zh_path, fm, body)
            ft.mark_translated(root, bodies, key=key, zh_body_md="新译文。", translator="agent",
                               today="2026-12-06")
            self.assertEqual(ft.read_body_doc(zh_path)[0]["original_title"], "Manually verified title")

    def test_repair_titles_fixes_corpus_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [{"vendor": "tencent_hunyuan", "url": "https://x/hy3", "title": "Hy3 正式发布",
                     "date": "2026-07-06", "original_title": "Introducing Hy3"}]
            bodies = {}
            ft.fetch_bodies(root, rows, bodies,
                            fetch=lambda u: (self.ZH_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("tencent_hunyuan", "https://x/hy3")]
            zh_path = root / e["zh_path"]
            # 模拟历史脏数据：把 title 改回页面标题（正文与 body_sha 不动）
            text = zh_path.read_text(encoding="utf-8")
            bad = text.replace("title: Hy3 正式发布", "title: 新一代旗舰模型")
            self.assertNotEqual(bad, text, "夹具前提：要能改到 title 行")
            zh_path.write_text(bad, encoding="utf-8", newline="\n")
            before_fm, before_body = ft.read_body_doc(zh_path)
            self.assertEqual(before_fm.get("title"), "新一代旗舰模型")

            stats = ft.repair_body_titles(root, rows)
            self.assertEqual(stats["fixed"], 1)
            after_fm, after_body = ft.read_body_doc(zh_path)
            self.assertEqual(after_fm.get("title"), "Hy3 正式发布")
            self.assertEqual(after_body, before_body, "正文逐字不动")
            self.assertEqual(after_fm.get("body_sha"), before_fm.get("body_sha"),
                             "body_sha 跟着正文，不该被标题修复改掉")

            again = ft.repair_body_titles(root, rows)
            self.assertEqual(again["fixed"], 0, "幂等：第二遍零改写")

    def test_repair_titles_never_overwrites_english_with_a_chinese_title(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [{"vendor": "groq", "url": "https://x/chg", "title": "提示词缓存",
                     "date": "", "original_title": ""}]
            bodies = {}
            ft.fetch_bodies(root, rows, bodies,
                            fetch=lambda u: (self.EN_HTML, True, 200, u), today="2026-11-21")
            e = bodies[ft.bodies_key("groq", "https://x/chg")]
            en_path = root / e["en_path"]
            before, _ = ft.read_body_doc(en_path)
            stats = ft.repair_body_titles(root, rows)
            after, _ = ft.read_body_doc(en_path)
            self.assertEqual(stats["fixed"], 0, "没有原文标题时不许拿中文展示标题去覆盖英文文件")
            self.assertEqual(after.get("title"), before.get("title"))

class TestBackfillOriginalEncoding(unittest.TestCase):
    """`--backfill-orig` 的字符编码：乱码绝不能被当成「英文原文」写进归档。

    实测事故（2026-09-30）：DeepSeek 文章页发 `Content-Type: text/html` 不带 charset，
    requests 按 RFC 回落 ISO-8859-1，UTF-8 中文标题被解成
    `DeepSeek-V4-Pro æ\xad£å¼\x8fç\x99\x88...` 这类拉丁扩展乱码；它既含真拉丁（模型名）
    又不含 CJK，于是过了 resolve_article_original 的判据，26 条乱码进了归档注释。
    """

    # 事故里的真实乱码原文（UTF-8 字节被按 latin-1 解出来的形态）
    MOJI = "DeepSeek-V4-Pro æ\xad£å¼\x8fç\x99\x88ä¸\x8açº¿ | DeepSeek"

    def _html(self, title: str) -> str:
        return f"<html><head><title>{title}</title></head><body>正文</body></html>"

    def test_mojibake_title_is_rejected(self):
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                self._html(self.MOJI), "https://api.deepseek.com/news/"),
            "", "乱码不是英文原文：写进归档就是永久污染，产出层 original_title 会跟着坏")

    def test_chinese_native_page_is_rejected(self):
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                self._html("DeepSeek-V4-Pro 正式版上线 | DeepSeek"),
                "https://api.deepseek.com/news/"),
            "", "中文原生页本就没有英文原文")

    def test_english_title_still_recovers(self):
        """守卫不能误伤正常回填（那才是这条命令的用途）。"""
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                self._html("Introducing Grok 4.7 - xAI"), "https://x.ai/news/grok-4-7"),
            "Introducing Grok 4.7")

    def test_accented_legitimate_title_survives(self):
        """真带重音的英文标题（人名、西语品牌）不能被当成乱码打掉。"""
        self.assertEqual(
            crawler_llm_intel.resolve_article_original(
                self._html("Tino Cuéllar joins as Chief Global Affairs Officer | Anthropic"),
                "https://www.anthropic.com/news/tino-cuellar"),
            "Tino Cuéllar joins as Chief Global Affairs Officer")

    def test_response_text_applies_charset_fallback(self):
        """根因修复：无 charset 的响应要按 apparent_encoding 重解。

        抓取主路径 `_fetch_with_requests` 一直有这个兜底，独立入口（回填）以前没有。
        """
        raw = self._html("DeepSeek-V4-Pro 正式版上线 | DeepSeek").encode("utf-8")

        class Resp:
            encoding = "ISO-8859-1"      # requests 对无 charset 的默认回落
            apparent_encoding = "utf-8"

            @property
            def text(self):
                return raw.decode(self.encoding or "latin-1")

        resp = Resp()
        out = crawler_llm_intel.response_text(resp)
        self.assertEqual(resp.encoding, "utf-8")
        self.assertIn("正式版上线", out, "兜底后应拿到正常中文，而不是拉丁扩展乱码")
        self.assertNotIn("æ", out)


class TestFulltextUrlIdentity(unittest.TestCase):
    """全文语料层：URL 规范化 + 稳定 slug（`fulltext` 模块）。"""

    def test_normalize_strips_fragment_and_tracking_lowercases_host(self):
        self.assertEqual(
            ft.normalize_url("https://OpenAI.com/Blog/Post/?utm_source=x&ref=1#sec"),
            "https://openai.com/Blog/Post?ref=1",
        )

    def test_normalize_removes_trailing_slash_but_keeps_root(self):
        self.assertEqual(ft.normalize_url("https://a.com/x/"), "https://a.com/x")
        self.assertEqual(ft.normalize_url("https://a.com/"), "https://a.com/")
        self.assertEqual(ft.normalize_url("https://a.com"), "https://a.com/")

    def test_path_locale_stripped_only_on_the_whitelisted_host(self):
        """openai 的中文新闻页混着两种链接写法，同一篇文章必须只有一个身份。

        白名单之外不许剥：deepseek 的 `/zh-cn/updates/` 就是它中文版页面本身，
        剥掉会跟不存在的英文版撞成一个身份，也把源声明的语言骗成英文。
        """
        self.assertEqual(ft.normalize_url("https://openai.com/zh-Hans-CN/index/gpt-6/"),
                         "https://openai.com/index/gpt-6")
        self.assertEqual(ft.normalize_url("https://openai.com/index/gpt-6/"),
                         "https://openai.com/index/gpt-6")
        self.assertEqual(ft.url_hash("https://openai.com/zh-Hans-CN/index/gpt-6"),
                         ft.url_hash("https://openai.com/index/gpt-6"),
                         "两种写法必须归一到同一个语料文件名")
        self.assertEqual(ft.normalize_url("https://openai.com/zh-Hans-CN/news/"),
                         "https://openai.com/news",
                         "源自身的 locale 段也剥（canonical 与列表页同一身份）")
        kept = ft.normalize_url("https://api-docs.deepseek.com/zh-cn/updates/")
        self.assertEqual(kept, "https://api-docs.deepseek.com/zh-cn/updates")
        self.assertEqual(ft.normalize_url("https://mimo.mi.com/docs/zh-CN/updates/model"),
                         "https://mimo.mi.com/docs/zh-CN/updates/model")

    def test_url_hash_deterministic_and_fragment_sensitive(self):
        """slug 必须**认** fragment —— 这条口径 2026-10-08 从「忽略」翻了过来。

        单页变更日志的每条条目都是「同页不同 #锚点」（MiniMax 发布说明、Kimi 发布记录、
        poolside / inference.net 的博客卡片）。fragment 不参与身份时，N 条条目会塌成
        一个 slug、共用一份「整页」正文：实测 MiniMax 35 条条目只有 2 个正文文件，
        21 条挤在同一个文件里，点开任一条看到的都是整页目录。
        """
        h = ft.url_hash("https://a.com/post")
        self.assertEqual(h, ft.url_hash("https://a.com/post"), "无 fragment 必须稳定")
        self.assertEqual(len(h), 12)
        self.assertTrue(all(c in "0123456789abcdef" for c in h))
        # 同一个页面的不同锚点 = 不同条目 = 不同 slug
        self.assertNotEqual(ft.url_hash("https://a.com/post#one"),
                            ft.url_hash("https://a.com/post#two"))
        self.assertNotEqual(h, ft.url_hash("https://a.com/post#frag"))
        # 跟踪参数照旧不参与身份
        self.assertEqual(ft.url_hash("https://a.com/post?utm_source=n"),
                         ft.url_hash("https://a.com/post"))

    def test_bodies_key_uses_normalized_url(self):
        """ledger 键同样认 fragment，且仍剥跟踪参数。

        fragment 不进键时，同页第二条锚点条目会被判成「已有正文」直接跳过，
        正文也就永远只有整页那一份。
        """
        self.assertEqual(
            ft.bodies_key("openai", "https://a.com/p?utm_source=n"),
            ft.bodies_key("openai", "https://a.com/p"))
        self.assertEqual(ft.bodies_key("openai", "https://a.com/p"),
                         "openai\thttps://a.com/p")
        self.assertNotEqual(ft.bodies_key("openai", "https://a.com/p#x"),
                            ft.bodies_key("openai", "https://a.com/p#y"))
        # fragment 大小写不敏感（避免 #Sec 与 #sec 各算一条）
        self.assertEqual(ft.bodies_key("openai", "https://a.com/p#Sec"),
                         ft.bodies_key("openai", "https://a.com/p#sec"))

    def test_anchor_fragment_is_decoded(self):
        self.assertEqual(ft.anchor_fragment(
            "https://a.com/p#2026-%E5%B9%B4-7-%E6%9C%88"), "2026-年-7-月")
        self.assertEqual(ft.anchor_fragment("https://a.com/p"), "")


class TestAnchorSectionSlicing(unittest.TestCase):
    """单页变更日志的正文切片（`fulltext._slice_anchor_section`）。

    回归：MiniMax 发布说明是一个页面装 21 条条目，抓回来的正文永远是整页，
    21 条条目共用一份 3461 字符的整页正文 —— 点「MiniMax M3」看到的是从 H3 到
    01-系列的全表。切片后每条只拿到自己那节。
    """

    PAGE = (
        "## [\u21a9](https://x.cn/docs#2026-\u5e74-7-\u6708-31-\u65e5)2026 \u5e74 7 \u6708 31 \u65e5\n"
        "\n"
        "## MiniMax H3\n"
        "\n"
        "\u65b0\u4e00\u4ee3\u5f00\u653e\u901a\u7528\u591a\u6a21\u6001\u89c6\u9891\u6a21\u578b\uff0c\u9762\u5411\u6587\u672c\u3002\n"
        "\n"
        "## [\u21a9](https://x.cn/docs#2026-\u5e74-7-\u6708-16-\u65e5)2026 \u5e74 7 \u6708 16 \u65e5\n"
        "\n"
        "## Music-3.0\n"
        "\n"
        "\u5c1a\u672a\u63a8\u51fa\uff0c\u4ec5\u4fdd\u7559\u7a0b\u5e8f\u516c\u544a\u3002\n"
    )

    def test_slices_only_the_anchored_entry(self):
        sec = ft._slice_anchor_section(self.PAGE, "2026-年7-月16-日")
        self.assertIn("Music-3.0", sec)
        self.assertIn("尚未推出", sec)
        self.assertNotIn("MiniMax H3", sec,
                         "切片不得带上相邻条目的内容")
        self.assertNotIn("新一代开放通用多模态", sec)

    def test_keeps_the_entries_own_title_heading(self):
        """条目标题（`## MiniMax H3`）与日期标题**同级**，按同级切会把正文整段丢掉。"""
        sec = ft._slice_anchor_section(self.PAGE, "2026-年7-月31-日")
        self.assertIn("MiniMax H3", sec)
        self.assertIn("新一代开放通用多模态", sec)
        self.assertNotIn("Music-3.0", sec)

    def test_slug_style_fragment_matches_page_anchor_style(self):
        """URL 里的锚点与标题回链是两种写法，必须归一后仍能匹配上。

        真实 URL 是 `#2026-年7-月31-日`，页面回链是 `#2026-年7-31-日`；
        原样比对匹配不上就会静默退回整页 —— 也就是「切片看着没生效」。
        """
        sec = ft._slice_anchor_section(self.PAGE, "2026-年7-月31-日")
        self.assertIn("MiniMax H3", sec)
        self.assertLess(len(sec), len(self.PAGE))

    def test_unknown_anchor_returns_whole_page_never_empty(self):
        """宁可给整页也不给空 —— 空正文会被 detect_index_page 判掉，正文直接留空。"""
        out = ft._slice_anchor_section(self.PAGE, "2099-年1-月1-日")
        self.assertTrue(out.strip())
        self.assertGreaterEqual(len(out), len(self.PAGE) - 2)

    def test_no_fragment_is_a_no_op(self):
        self.assertEqual(ft._slice_anchor_section(self.PAGE, ""), self.PAGE)

    #: siliconflow 形状：条目是 `### [标题](同页#锚点)`，而页面 DOM **末尾**挂着
    #: 「On this page」目录标题 + 一整行目录链接（真实页面是 51 个链接 6,333 字符）。
    TOC_TAIL = (
        "### [【模型服务调整】Wan2.2 系列下线，MiniMax-H3 上线]"
        "(https://docs.sf.cn/docs/release-notes/overview#模型服务调整wan22)\n"
        "\n"
        "平台将于 2026-11-10 下线 Wan2.2 系列模型，同日上线 MiniMax-H3。\n"
        "\n"
        "### [【价格调整】Vendor-A/Qwen2-72B 模型开始计费]"
        "(https://docs.sf.cn/docs/release-notes/overview#价格调整vendor-aqwen2-72b)\n"
        "\n"
        "为了提供更加稳定、优质、可持续的服务，Vendor-A/Qwen/Qwen2-72B-Instruct 限时免费"
        "模型将于 2024 年 10 月 17 日开始计费。计费价格如下：\n"
        "\n"
        "- 限时折扣价：¥ 1.00 / M tokens\n"
        "- 原价：¥ 4.13 / M tokens（恢复原价时间另行通知）\n"
        "\n"
        "### On this page\n"
        "\n"
        "[【模型服务调整】Wan2.2 系列下线，MiniMax-H3 上线]"
        "(https://docs.sf.cn/docs/release-notes/overview#模型服务调整wan22)"
        "[【价格调整】Vendor-A/Qwen2-72B 模型开始计费]"
        "(https://docs.sf.cn/docs/release-notes/overview#价格调整vendor-aqwen2-72b)\n"
    )

    def test_last_entry_does_not_swallow_the_page_toc(self):
        """页面**最后一条**的切片要止于「本页目录」，不许把目录链接块吞进正文。

        真实代价：链接密度一起来 `detect_index_page` 就把这条判成目录页，正文留空 ——
        实测 siliconflow 最后一条切出 6,673 字符（其中 6,333 是一行 51 个目录链接），
        读者点开什么都没有。
        """
        title = "【价格调整】Vendor-A/Qwen2-72B 模型开始计费"
        sec = ft._slice_anchor_section(self.TOC_TAIL, "价格调整vendor-aqwen2-72b", title)
        self.assertIn("2024 年 10 月 17 日开始计费", sec, "本条正文一个字不许少")
        self.assertIn("限时折扣价", sec)
        self.assertNotIn("On this page", sec, "页面级目录标题不属于条目正文")
        self.assertNotIn("系列下线，MiniMax-H3 上线](https://docs.sf.cn/docs", sec,
                         "目录链接块被吞进来，这条就被判成目录页")
        self.assertFalse(ft.detect_index_page(sec),
                         "带目录链接的切片被判 index_page → 正文永久留空，且没有回访路径")
        # 上一条（非页尾）不受影响：仍按下一个条目起点收尾
        prev = ft._slice_anchor_section(
            self.TOC_TAIL, "模型服务调整wan22",
            "【模型服务调整】Wan2.2 系列下线，MiniMax-H3 上线")
        self.assertIn("2026-11-10 下线", prev)
        self.assertNotIn("On this page", prev)

    #: groq changelog 形状：条目标题自带指向本页锚点的链接，正文里有粗体小标题与 bullet。
    GROQ = (
        "### Added[MCP Connectors (Beta)](#mcp-connectors-beta)\n"
        "\n"
        "MCP Connectors give you Gmail, Calendar and Drive without custom servers.\n"
        "\n"
        "**Key Changes:**\n"
        "\n"
        "* Gmail reads your inbox\n"
        "* Drive returns files\n"
        "\n"
        "Key changes shipped this week\n"
        "\n"
        "**Docs:** more here\n"
        "\n"
        "### Changed[Python SDK v0.30.0](#python-sdk-v0300)\n"
        "\n"
        "The Python SDK has been updated to v0.30.0, adding these models:\n"
        "\n"
        "* DeepSeek V4 supports tool calling\n"
        "* Qwen3.6 supports vision inputs\n"
        "\n"
        "---\n"
        "\n"
        "Jul 15, 2025\n"
        "\n"
        "### Added[Third Entry](#third-entry)\n"
        "\n"
        "Third entry body.\n"
    )

    def test_heading_with_inline_anchor_link_slices_exact(self):
        """行内 `](#锚点)` 精确命中 —— 英文 slug 过日期键会退化成纯数字，必须走这一档。

        回归：判据只留「数字+汉字」时，`mcp-connectors-beta` 的键是空串，切片静默
        退回整页（实测 7 条 groq 条目共用 42208 字符的整页目录）。
        """
        sec = ft._slice_anchor_section(self.GROQ, "mcp-connectors-beta")
        self.assertIn("without custom servers", sec)
        self.assertIn("Gmail reads your inbox", sec)
        # 「紧跟的行是粗体标签（`**Docs:**`）而不是真 bullet」不能把这里判成下一条起点
        self.assertIn("more here", sec)
        self.assertNotIn("Python SDK", sec)

    def test_body_sentence_is_not_an_entry_start(self):
        """正文首句不得被当成下一条的开头 —— 否则切片在第一句处就收口。

        这一条专门给「句末标点」守卫当证人：这里的正文以 `:` 收尾、后面**就是真
        bullet**，「bullet 要带空格」那条拦不住它。回归实测：少了标点守卫时
        `Python SDK v0.30.0` 那条只剩 95 字符的标题行，正文整段被切丢。
        """
        sec = ft._slice_anchor_section(self.GROQ, "python-sdk-v0300")
        self.assertIn("DeepSeek V4 supports tool calling", sec)
        self.assertIn("adding these models", sec)
        self.assertNotIn("MCP Connectors give you", sec)

    def test_next_entry_date_label_is_not_left_in_tail(self):
        """切片尾部不许挂着**下一条**的日期标签 —— groq 页用 `---` + 日期分隔条目。

        回归：不剥收尾时实测 13 条 groq 切片末尾带着 `---` 和下一条的 `Oct 29, 2025`，
        读者会误认这条就是那个日期。
        """
        sec = ft._slice_anchor_section(self.GROQ, "python-sdk-v0300")
        self.assertNotIn("Jul 15, 2025", sec)
        self.assertNotIn("Third entry body", sec)
        self.assertIn("Qwen3.6 supports vision inputs", sec)

    #: Cloudflare Workers AI changelog 形状：日期标题下没有条目小标题，
    #: 条目就是一行裸标题 + 紧跟的 bullet 清单，同一日期下可并列多条。
    CF = (
        "## 2026-06-16\n"
        "\n"
        "GLM-5.2 now available on Workers AI\n"
        "\n"
        "- `@cf/zai-org/glm-5.2` is now available with a 262,144 token context window.\n"
        "- Read the changelog to get started.\n"
        "\n"
        "Moonshot AI Kimi K2.6 now available on Workers AI\n"
        "\n"
        "- `@cf/moonshotai/kimi-k2.6` supports tool calling and vision inputs.\n"
    )

    def test_plain_title_entry_headings_slice_per_entry(self):
        """条目没有标题行时，按「裸标题 + bullet 清单」定位，同日期下两条各归各。"""
        a = ft._slice_anchor_section(self.CF, "glm-52-now-available-on-workers-ai")
        b = ft._slice_anchor_section(self.CF, "moonshot-ai-kimi-k26-now-available-on-workers-ai")
        self.assertIn("262,144 token", a)
        self.assertNotIn("kimi-k2.6", a)
        self.assertIn("tool calling and vision", b)
        self.assertNotIn("GLM-5.2", b)

    def test_fence_interior_lines_are_not_starts(self):
        """代码栅栏内的短行不是条目标题 —— 且屏蔽判定本身要有证人。

        回归：本模块的栅栏正则一度与「剥译文包裹」的同名常量撞车，被静默覆盖，
        于是块内 `curl` 这类行重新参与定位。断言 `_visible_lines` 的形状就是那道证人。
        """
        self.assertEqual(ft._visible_lines(["a", "```", "b", "```", "c"]),
                         [True, False, False, False, True])
        page = ("## 2026-06-16\n\nReal entry title\n\n- a bullet\n\n"
                "```\ncurl\n\nnot a title\n```\n\nnext line of the same entry\n")
        sec = ft._slice_anchor_section(page, "real-entry-title")
        self.assertIn("not a title", sec)
        self.assertIn("next line of the same entry", sec)
        self.assertLess(len(sec), len(page))


    #: 腾讯混元更新日志形状：`## 2025年6月` 小节下面是一张四列表，
    #: **一条更新就是表格里的一行**；锚点 `t<日期>-<序号>` 是抽取时合成的，
    #: 页面上没有任何标题与它对得上 —— 实测 80 行因此只有整页可读。
    TX = (
        "## 2025年6月\n"
        "\n"
        "| **动态名称** | **动态描述** | **发布时间** | **相关文档** |\n"
        "| --- | --- | --- | --- |\n"
        "| hunyuan-t1-vision-20250619 上线 | 特性A：图生文快思考 | 2025-06-19 | [文档](https://t.cn/a) |\n"
        "| hunyuan-turbos-vision-20250619 上线 | 特性B：加速版图生文 | 2025-06-19 | [文档](https://t.cn/b) |\n"
        "\n"
        "## 2025年5月\n"
        "\n"
        "| **动态名称** | **动态描述** | **发布时间** | **相关文档** |\n"
        "| --- | --- | --- | --- |\n"
        "| hunyuan-lite 下线 | 特性C：旧版本停止服务 | 2025-05-09 | [文档](https://t.cn/c) |\n"
    )

    def test_table_row_entry_slices_by_date_and_title(self):
        """条目在表格行里：合成锚点给日期，标题选中那一行，切片带上表头与所属小节。"""
        sec = ft._slice_anchor_section(self.TX, "t2025-06-19-12", "hunyuan-t1-vision-20250619 上线")
        self.assertIn("特性A", sec)
        self.assertNotIn("特性B", sec, "同日期另一行不得混进来")
        self.assertNotIn("特性C", sec)
        self.assertIn("**动态名称**", sec, "没有表头，读者看不懂这一行各列是什么")
        self.assertIn("## 2025年6月", sec)
        self.assertLess(len(sec), len(self.TX))

    def test_ambiguous_or_unmatched_title_refuses_table_slice(self):
        """标题选不中、或同日期几行都合它 —— 一律退回整页，宁缺不错。"""
        whole = ft._slice_anchor_section(self.TX, "t2025-06-19-12", "上线")
        self.assertEqual(whole.strip(), self.TX.strip(), "两行都含「上线」时不许猜一行")
        none = ft._slice_anchor_section(self.TX, "t2025-06-19-12", "根本不存在的一条")
        self.assertEqual(none.strip(), self.TX.strip())

    def test_synthetic_anchor_only_parses_unambiguous_iso_dates(self):
        """合成锚点只认 ISO 日期；月日顺序有歧义的写法一律不认。

        Gemini 版本说明的锚点 `04-09-2025-2` 实测是**美式 MM-DD-YYYY**（该行 date 列
        是 2025-04-09，页面标题是「2025 年 4 月 9 日」）。按 DD-MM 读会指到另一天，
        日期错则正文错 —— 所以这里钉的是「返回 None」，不是某个猜出来的日期。
        """
        self.assertEqual(ft._syn_date_ordinal("t2025-06-19-12"), ("2025-06-19", 12))
        self.assertEqual(ft._syn_date_ordinal("d-2026-06-25-46"), ("2026-06-25", 46))
        self.assertIsNone(ft._syn_date_ordinal("04-09-2025-2"))

    # 智谱更新日志形状：条目名是**普通一行**，下面紧跟 emoji、型号名，再是 bullet。
    # 页面里没有标题语法，也没有能对上锚点的链接 —— 前三种判据全落空。
    ZP = (
        "GLM-5.3-Flash 原生多模态模型上线\n"
        "\n"
        "\U0001f440\n"
        "\n"
        "GLM-5.3-Flash\n"
        "\n"
        "- 原生融入视觉能力，实现代码、浏览器与图形界面的协同闭环。\n"
        "- 极致高效混合架构：总参 320B，激活 18B。\n"
        "\n"
        "GLM-5.3 新一代旗舰模型上线\n"
        "\n"
        "\U0001f4ac\n"
        "\n"
        "GLM-5.3\n"
        "\n"
        "- 更强的编程能力：内部基准较 GLM-5.2 提升 50%。\n"
    )
    ZP_TITLES = ["GLM-5.3-Flash 原生多模态模型上线", "GLM-5.3 新一代旗舰模型上线"]

    def test_sibling_titles_slice_entries_that_are_not_headings(self):
        """分界只认「同页其他条目的标题」，不猜哪行像标题。"""
        a = ft._slice_anchor_section(self.ZP, "2026-08-26", self.ZP_TITLES[0], self.ZP_TITLES)
        b = ft._slice_anchor_section(self.ZP, "2026-08-19", self.ZP_TITLES[1], self.ZP_TITLES)
        self.assertIn("协同闭环", a, "第一条要拿到自己的正文")
        self.assertNotIn("新一代旗舰", a, "第一条不许带上第二条的标题")
        self.assertNotIn("提升 50%", a, "第一条不许带上第二条的正文")
        self.assertIn("提升 50%", b, "第二条（末条）拿到页尾")
        self.assertNotIn("协同闭环", b)
        self.assertLess(len(a), len(self.ZP.strip()), "切完必须比整页短")

    def test_sibling_titles_refuse_ambiguous_or_unmatched(self):
        """标题命中 0 行 / 多行 / 切不出正文，都维持整页，不猜。"""
        dup = self.ZP + "\nGLM-5.3 新一代旗舰模型上线\n\n再来一次。\n"
        got = ft._slice_anchor_section(dup, "x", self.ZP_TITLES[1], self.ZP_TITLES)
        self.assertEqual(got.strip(), dup.strip(), "同一标题命中两行时不许任选一行")
        miss = ft._slice_anchor_section(self.ZP, "x", "页面里根本没有的一条", self.ZP_TITLES)
        self.assertEqual(miss.strip(), self.ZP.strip())
        # 只有标题一行、后面紧跟另一条标题：切出来是空的，维持整页
        tight = "甲上线\n\n乙上线\n\n乙的正文。\n"
        self.assertEqual(ft._slice_anchor_section(tight, "x", "甲上线", ["甲上线", "乙上线"]).strip(),
                         tight.strip(), "切完只剩标题本身就不算切出「这一条」")

    def test_real_anchor_wins_over_sibling_titles(self):
        """页面自己有锚点标题时仍走锚点判据，新判据只兜底。"""
        page = ("## [跳](https://x.cn/docs#a)2026 年 7 月 31 日\n\n"
                "## MiniMax H3\n\n新一代开放通用多模态视频模型，面向文本与视频的统一生成。\n\n"
                "- 支持 1080p 输出与更长的片段时长。\n"
                "- 定价与上一代持平，不额外收费。\n\n"
                "## [跳](https://x.cn/docs#b)2026 年 7 月 16 日\n\nMusic-3.0\n\n尚未推出，仅保留程序公告。\n")
        got = ft._slice_anchor_section(page, "a", "MiniMax H3", ["MiniMax H3", "Music-3.0"])
        self.assertIn("统一生成", got)
        self.assertNotIn("尚未推出", got, "锚点起点切到下一条锚点标题为止")
        self.assertLess(len(got), len(page.strip()))

        self.assertIsNone(ft._syn_date_ordinal("04-09-2025-2"))
        self.assertIsNone(ft._syn_date_ordinal("mcp-connectors-beta"))

    # Gemini API 版本说明形状：`## <日期>` 分节之下是一组 `- **条目名**：说明…`。
    # 条目不是标题行、行内也没有锚点（`#10-08-2026-3` 那个 id 在 HTML 上，readability
    # 抽完就没了）—— 前三种判据全落空，整页 44,439 字符被 42 条共用，正文全部留空。
    GEM = (
        "# 版本说明\n\n本页面记录了 Gemini API 的更新。\n\n"
        "## 2026 年 10 月 8 日\n\n"
        "- **Gemini 3.7 Flash 弃用**：`gemini-3.7-flash` 已弃用，并已由 "
        "`gemini-3.8-flash` 取代。所有请求会自动路由到新模型。\n\n"
        "- **Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用**："
        "该智能体已弃用，并将于 2026 年 10 月 23 日关停。请将 `interactions.create` "
        "请求中的 `agent` 参数迁移到 `deep-research-preview-04-2026`。\n\n"
        "## 2026 年 10 月 6 日\n\n"
        "- **Gemini Omni Flash 正式版 (GA)**：现已发布于 `gemini-omni-1.1-flash`，"
        "并新增 **视频扩展** 与 **分辨率控制** 两项能力。\n"
    )
    GEM_TITLES = ["Gemini 3.7 Flash 弃用",
                  "Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用",
                  "Gemini Omni Flash 正式版 (GA)"]

    def test_dated_bullet_entries_slice_by_date_and_title(self):
        """日期分节 + 列表项：日期圈分节、标题选中那一项，切出真正文。"""
        got = ft._slice_anchor_section(
            self.GEM, "10-08-2026-2", self.GEM_TITLES[1], self.GEM_TITLES, "2026-10-08")
        self.assertIn("关停", got)
        self.assertIn("deep-research-preview-04-2026", got)
        self.assertNotIn("已弃用，并已由", got, "同分节的另一条不得混进来")
        self.assertNotIn("视频扩展", got, "别的日期分节也不得混进来")
        self.assertLess(len(got), len(self.GEM.strip()), "切完必须比整页短")

    def test_same_day_entries_never_share_one_body(self):
        """同一天的多条各归各：共用日期标题可以，正文绝不合并。

        分界是「下一个**同级或更浅**的列表项」，所以同一天相邻的两条各自只拿自己那条
        bullet（更深缩进的子要点留在父条目里）。反过来，同名撞车时一律不切 ——
        宁可退回整页被 index_page 拒收，也不让两条共用一份正文。
        """
        first = ft._slice_anchor_section(
            self.GEM, "10-08-2026-1", self.GEM_TITLES[0], self.GEM_TITLES, "2026-10-08")
        second = ft._slice_anchor_section(
            self.GEM, "10-08-2026-2", self.GEM_TITLES[1], self.GEM_TITLES, "2026-10-08")
        self.assertIn("gemini-3.8-flash", first)
        self.assertNotIn("关停", first, "第一条不许带上第二条的正文")
        self.assertIn("关停", second)
        self.assertNotIn("gemini-3.8-flash", second, "第二条不许带上第一条的正文")
        self.assertNotEqual(first, second, "同一天两条不得切出同一份正文")
        # 两份可以共用日期标题行（那是分节抬头，不是正文），但正文部分必须不同
        self.assertEqual(first.splitlines()[0], second.splitlines()[0])
        dup = ("## 2026 年 5 月 19 日\n\n- **弃用公告**：甲的正文在这里。\n\n"
               "- **弃用公告**：乙的正文在这里。\n")
        got = ft._slice_anchor_section(dup, "05-19-2026-1", "弃用公告", ["弃用公告"], "2026-05-19")
        self.assertEqual(got.strip(), dup.strip(), "同分节重名时退回整页，不许任选一条")

    def test_short_entry_below_the_length_floor_is_not_sliced(self):
        """只剩一行条目名、没有说明的 bullet 不算切出「这一条」，返回空串。

        直接测 `_slice_dated_bullets`（而不是 `_slice_anchor_section`）：这种形状会被更早的
        `_slice_by_sibling_titles` 兜住，测上层就测不到这道长度闸门了。
        """
        page = ("## 2026 年 5 月 19 日\n\n- **弃用公告**\n\n"
                "- **别的条目**：有说明的正文，长度要过那道下限，否则两条都会被挡掉、测不出差别。\n")
        self.assertEqual(ft._slice_dated_bullets(page, "弃用公告", "2026-05-19"), "")
        self.assertIn("有说明的正文",
                      ft._slice_dated_bullets(page, "别的条目", "2026-05-19"))

    # Gemini 2025-04-09 的真实形状：`<ul>` 里套 `<ul>`，子条目是**独立的 <li>**。
    # readability 把嵌套压平成父条目里的一串行内粗体，markdown 路径认不出子条目。
    GEM_HTML = (
        '<h2 id="04-09-2025">2025 年 4 月 9 日</h2>\n'
        '<ul>\n'
        '<li>发布了 <code>veo-2.0-generate-001</code>，一款正式版 (GA) 的文本到视频模型。</li>\n'
        '<li><p>发布了 <code>gemini-2.0-flash-live-001</code>，这是启用结算功能的模型。</p>\n'
        '<ul>\n'
        '<li><p><strong>增强的会话管理和可靠性</strong></p>\n'
        '<ul>\n'
        '<li><strong>会话恢复</strong>：在临时网络中断期间保持会话有效。</li>\n'
        '</ul></li>\n'
        '<li><p><strong>可配置的中断处理</strong>：决定用户输入是否应中断模型的回答。</p></li>\n'
        '</ul></li>\n'
        '</ul>\n')

    def test_html_tree_recovers_entries_nested_lists_destroyed(self):
        """嵌套 `<li>` 是独立条目，markdown 丢了层级就回 HTML 取。

        回归：`分辨率控制`、`Gemini 3.8 Live 扩展思考` 在页面里都是独立 `<li>`，只看
        markdown 会把它们当成别的条目的行内子项而丢弃 —— 那不是「子项冒名」，是真条目。
        """
        got = ft._slice_changelog_html(self.GEM_HTML, "可配置的中断处理", "2025-04-09")
        self.assertIn("决定用户输入是否应中断模型的回答", got)
        self.assertNotIn("veo-2.0-generate-001", got, "同分节的别的条目不得混进来")
        self.assertNotIn("会话恢复", got, "更深的孙条目也不该混进来")
        deep = ft._slice_changelog_html(self.GEM_HTML, "会话恢复", "2025-04-09")
        self.assertIn("保持会话有效", deep)
        self.assertNotIn("中断处理", deep, "孙条目不许带上父条目的标题")

    def test_html_tree_refuses_bare_labels_and_unknown_titles(self):
        """只有条目名没有说明的（页面本来就没有正文）、或标题对不上 → 不切。"""
        self.assertEqual(ft._slice_changelog_html(self.GEM_HTML, "增强的会话管理和可靠性",
                                                  "2025-04-09"), "",
                         "只有条目名、下面挂的是子条目 → 本条自己没有正文")
        self.assertEqual(ft._slice_changelog_html(self.GEM_HTML, "页面上根本没有的一条",
                                                  "2025-04-09"), "")
        self.assertEqual(ft._slice_changelog_html(self.GEM_HTML, "可配置的中断处理",
                                                  "2025-01-01"), "",
                         "日期圈错分节就不给，不跨节乱取")
        self.assertEqual(ft._slice_changelog_html(self.GEM_HTML, "可配置的中断处理", ""), "")

    def test_html_tree_keeps_links_and_code_as_markdown(self):
        """切片是给读者看的正文，链接与 `<code>` 要转成 markdown，不能剩裸标签。"""
        html = ('<h2 id="05-19-2026">2026 年 5 月 19 日</h2><ul>'
                '<li><p><strong>文件搜索</strong>：请参阅 '
                '<a href="https://x.cn/fs">文件搜索文档</a>，并使用 '
                '<code>gemini-embedding-2</code> 模型。</p></li></ul>')
        got = ft._slice_changelog_html(html, "文件搜索", "2026-05-19")
        self.assertIn("[文件搜索文档](https://x.cn/fs)", got)
        self.assertIn("`gemini-embedding-2`", got)
        self.assertNotIn("<a ", got)
        self.assertNotIn("<code>", got)

    def test_html_tree_never_leaks_script_or_style(self):
        """`<script>` / `<style>` 的内容一个字都不许进正文。

        回归：HTMLParser 会把脚本正文当普通 data 回调，不挡的话 `var x=1` 和整段 CSS
        会跟着条目一起落进 `docs/articles/` 给读者看。
        """
        for junk, tag in (('var leak="SCRIPTLEAK";', "script"), ('.x{color:red}', "style")):
            html = ('<h2 id="05-19-2026">2026 年 5 月 19 日</h2><ul>'
                    '<li><p><strong>文件搜索</strong>：更新了文件搜索以支持多模态搜索。'
                    '<{t}>{j}</{t}></li></ul>').format(t=tag, j=junk)
            got = ft._slice_changelog_html(html, "文件搜索", "2026-05-19")
            self.assertIn("支持多模态搜索", got)
            self.assertNotIn(junk, got, "<%s> 内容漏进正文了" % tag)

    def test_html_tree_handles_b_tags_and_unclosed_li(self):
        """`<b>` 与 `<strong>` 同等；漏写 `</li>` 不许让整页条目消失。

        回归：开始标签只认 `strong` 而结束标签认 `("strong","b")`，`<b>条目名</b>` 的
        条目名取不到（该条永远匹配不上），还会在正文里留下一对没配平的 `**`。而
        HTMLParser 不做隐式闭合，`<li>a<li>b</ul>` 会让**后面每一条**都压在栈里、
        一个都不收。
        """
        h2 = '<h2 id="05-19-2026">2026 年 5 月 19 日</h2><ul>'
        got = ft._slice_changelog_html(
            h2 + '<li><b>文件搜索</b>：更新了文件搜索以支持多模态搜索。</li></ul>',
            "文件搜索", "2026-05-19")
        self.assertIn("支持多模态搜索", got)
        self.assertTrue(got.startswith("**文件搜索**："), "``<b>`` 应转成配平的 **，实际 %r" % got[:30])

        second = ft._slice_changelog_html(
            h2 + '<li><strong>甲号条目上线</strong>：甲的正文内容在这里有足够长的一段说明文字。'
                 '<li><strong>乙号条目上线</strong>：乙的正文内容也在这里有足够长的一段说明文字。</ul>',
            "乙号条目上线", "2026-05-19")
        self.assertIn("乙的正文内容", second, "漏写 </li> 不该把后面的条目全丢掉")
        self.assertNotIn("甲的正文内容", second)

    def test_dated_bullets_ignore_fenced_code_samples(self):
        """代码块里的 `- xxx` 是 YAML/JSON 示例行，不是条目。

        回归：`_slice_dated_bullets` 原来不查 `_visible_lines()`（同族的
        `_slice_anchor_section` 却一路传着 `visible` 掩码），于是文档站示例代码里的
        一行会当条目名被切出来，读者点开看到的是一段配置片段。
        """
        page = ("## 2026 年 5 月 19 日\n\n```yaml\n"
                "- 假条目名：这段文字在代码块里，是示例配置不是条目。\n```\n")
        self.assertEqual(ft._slice_dated_bullets(page, "假条目名", "2026-05-19"), "")

    def test_native_translation_must_actually_contain_chinese(self):
        """`translator: native` ⟹ 正文里真的有汉字。

        回归：中文页上整条是**纯英文**公告时，判中文的兜底（整页是中文）会把它登记成
        已完成的汉化；而 `zh_status=translated` 让它此后被 `fetch_bodies` 永久跳过、
        `reclassify_bodies` 又只查 `en_status == "ok"` 的行 —— 没有这道闸就再也回不来。
        """
        with tempfile.TemporaryDirectory() as d:
            slug = "cccc0000dddd"
            rel = "docs/articles/google_gemini/%s.md" % slug
            p = Path(d) / rel
            p.parent.mkdir(parents=True)
            ft.write_body_doc(p, {"vendor": "google_gemini", "title": "T",
                                  "status": "translated", "translator": "native"},
                             "This announcement is entirely in English, no CJK at all.")
            bodies = {"google_gemini\thttps://x/p": {
                "slug": slug, "en_path": "", "en_status": "", "zh_path": rel,
                "zh_status": "translated", "translator": "native", "title": "T",
                "date": "", "captured": "", "body_sha": "x", "src_lang": "zh"}}
            errs = ft.validate_bodies(Path(d), bodies)
            self.assertTrue(any("没有汉字" in e for e in errs),
                            "纯英文正文登记成 native 必须报错，实际：%r" % errs)

    def test_html_tree_dates_sections_by_heading_text_not_by_ambiguous_id(self):
        """分节靠**标题文字**认日期，不靠 `id`。

        回归：`id="10-08-2026"` 是月日顺序有歧义的写法，按两种顺序都认会把
        **另一天**的分节当成本条 —— 实测 ledger date=2026-10-08 会切到 `08-10-2026`
        那节去，「唯一命中」这道守卫救不了（错的那节恰好只有它匹配）。
        标题文字 `2026 年 8 月 10 日` 年月在前、无歧义，且 ledger 的 date 本就从它解析。
        """
        html = ('<h2 id="08-10-2026">2026 年 8 月 10 日</h2><ul>'
                '<li><strong>八月条目</strong>：这是八月那条的正文内容，足够长了吧。</li></ul>'
                '<h2 id="10-08-2026">2026 年 10 月 8 日</h2><ul>'
                '<li><strong>十月条目</strong>：这是十月那条的正文内容，也足够长。</li></ul>')
        self.assertEqual(ft._slice_changelog_html(html, "八月条目", "2026-10-08"), "",
                         "date=2026-10-08 不许取到 8 月 10 日那节的内容")
        self.assertIn("十月那条", ft._slice_changelog_html(html, "十月条目", "2026-10-08"))
        self.assertIn("八月那条", ft._slice_changelog_html(html, "八月条目", "2026-08-10"))

    def test_dated_bullets_refuse_subitem_and_lookalike_titles(self):
        """子项与形近标题一律不切：宁缺不错，不给张冠李戴的正文。

        「分辨率控制」是 Gemini Omni Flash 那条的**说明里的子项**，不是独立条目；
        「Antigravity 09-2026」与条目名「Antigravity Agent 09-2026」只差中间一个词。
        两者都不得命中那条的正文。
        """
        for title in ("分辨率控制", "视频扩展"):
            got = ft._slice_anchor_section(self.GEM, "10-06-2026-1", title, self.GEM_TITLES, "2026-10-06")
            self.assertEqual(got.strip(), self.GEM.strip(), "子项 %r 不得冒名顶替整个条目" % title)
        lookalike = self.GEM + "\n## 2026 年 5 月 19 日\n\n- **Antigravity Agent**：受管代理已发布。\n"
        got = ft._slice_anchor_section(lookalike, "05-19-2026-1", "Antigravity",
                                      self.GEM_TITLES + ["Antigravity"], "2026-05-19")
        self.assertIn("受管代理", got, "条目名以标题开头时应当命中")
        got2 = ft._slice_anchor_section(lookalike, "05-19-2026-1", "Antigravity 09-2026",
                                       self.GEM_TITLES + ["Antigravity 09-2026"], "2026-05-19")
        self.assertEqual(got2.strip(), lookalike.strip(), "词中间不同的标题不得命中")

    def test_dated_bullets_ignore_the_anchor_ordinal(self):
        """锚点里的序号会位移，**只认标题**。

        Gemini 2026-10-08 分节昨天只有 1 条（Deep Research = `-1`），今天有 3 条，
        `-1` 已经变成「Gemini 3.7 Flash 弃用」。若按序号取，这条标题会被挂上别的条目正文。
        """
        stale = ft._slice_anchor_section(
            self.GEM, "10-08-2026-1", self.GEM_TITLES[1], self.GEM_TITLES, "2026-10-08")
        self.assertIn("deep-research-preview-04-2026", stale, "序号过期时仍按标题取到自己的正文")
        self.assertNotIn("已弃用，并已由", stale, "不许按序号取到 Gemini 3.7 Flash 那条")

    def test_dated_bullets_need_a_date_and_a_real_title(self):
        """没有 date（调用方没给）或标题太短，都维持整页。"""
        got = ft._slice_anchor_section(self.GEM, "10-08-2026-2", self.GEM_TITLES[1], self.GEM_TITLES)
        self.assertEqual(got.strip(), self.GEM.strip(), "没有 date 就不猜")
        for bad in ("弃用", "", "   "):
            out = ft._slice_anchor_section(self.GEM, "10-08-2026-2", bad, self.GEM_TITLES, "2026-10-08")
            self.assertEqual(out.strip(), self.GEM.strip(), "标题 %r 不够定位，维持整页" % bad)

    def test_heading_date_keys_accept_the_writings_changelogs_use(self):
        """分节标题的日期写法各页不同，都要收敛到同一个 ISO。"""
        self.assertEqual(ft._heading_date_keys("2026 年 10 月 8 日"), {"2026-10-08"})
        self.assertEqual(ft._heading_date_keys("2026年10月8日"), {"2026-10-08"})
        self.assertEqual(ft._heading_date_keys("October 8, 2026"), {"2026-10-08"})
        self.assertEqual(ft._heading_date_keys("Oct 8, 2026"), {"2026-10-08"})
        self.assertEqual(ft._heading_date_keys("版本说明"), set(), "非日期标题认不出就返回空集")
        self.assertEqual(ft._heading_date_keys("model-2025-rc1"), set(), "版本号不当日期")

class TestIdentityAndLinkAreSeparate(unittest.TestCase):
    """**身份（url）与展示链接（link）必须是两个东西**。

    起因：单页变更日志里 `<li>` 没有自己的锚点，索引侧用「分节 id + 序号」合成
    `#10-06-2026-1` 当身份 —— 但页面上根本没有这个 id，点开停在版本说明页顶（实测
    Gemini 158 行 / 5 个厂商全是这种假锚点）。修法是链接改用实读的分节锚点
    `#10-06-2026`，身份原样保留。

    身份不能改：`--rebuild-only` 从归档 markdown 的链接反推 url 与 slug，一旦把
    可见链接换成真锚点，同一分节的十几条会塌成同一个 slug，正文互相覆盖。
    """

    SECTIONS = (
        '<h2 id="10-06-2026">2026 年 10 月 6 日</h2><ul>'
        '<li><strong>甲条目正式发布了</strong>：甲条目的正文说明，足够长的一段文字。</li>'
        '<li><strong>乙条目弃用公告发布</strong>：乙条目的正文说明，也足够长的一段文字。</li>'
        '</ul>'
        '<h2 id="10-07-2026">2026 年 10 月 7 日</h2><ul>'
        '<li><strong>丙条目更新说明上线</strong>：丙条目的正文说明，同样足够长的一段。</li>'
        '</ul>')

    def _arts(self):
        page = crawler_llm_intel.PageResult(
            url="https://x.test/changelog?hl=zh-cn",
            final_url="https://x.test/changelog?hl=zh-cn",
            text="", raw=self.SECTIONS, stype="changelog")
        return crawler_llm_intel.extract_changelog_sections(page, max_items=50)

    def test_synthesised_ordinal_is_identity_and_section_anchor_is_link(self):
        arts = self._arts()
        self.assertEqual(len(arts), 3)
        by_title = {a.title: a for a in arts}
        deep = by_title["甲条目正式发布了"]
        self.assertTrue(deep.url.endswith("#10-06-2026-1"),
                        "身份仍是合成分节 id + 序号，实得 %r" % deep.url)
        self.assertEqual(deep.link, "https://x.test/changelog?hl=zh-cn#10-06-2026",
                         "展示链接必须是页面上真有的分节锚点")
        second = by_title["乙条目弃用公告发布"]
        self.assertTrue(second.url.endswith("#10-06-2026-2"))
        self.assertEqual(second.link, deep.link, "同一分节的两条共用展示链接")
        self.assertNotEqual(deep.url, second.url, "身份必须各不相同")

    def test_archive_round_trip_keeps_identity_and_link_apart(self):
        """归档写出真链接 + `<!--url:身份-->`，读回来必须还原成同一对值。"""
        arts = self._arts()
        ident = {a.title: a.url for a in arts}
        link = {a.title: a.link for a in arts}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "google_gemini.md"
            lines = ["# 归档", ""]
            for i, a in enumerate(arts, 1):
                lines.append(f"{i}. [{a.title}]({a.link})（{a.date}） <!--url:{a.url}-->")
            p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
            back = crawler_llm_intel.parse_archived_articles(p)
            self.assertEqual(len(back), len(arts))
            for a in back:
                self.assertEqual(a.url, ident[a.title], "身份没还原")
                self.assertEqual(a.link, link[a.title], "展示链接没还原")
            slugs = {ft.url_hash(a.url) for a in back}
            self.assertEqual(len(slugs), len(arts),
                             "身份塌成同一个 slug 会让同一分节的正文互相覆盖")

    def test_legacy_archive_line_without_comment_is_its_own_identity(self):
        """旧归档行没有 `<!--url:-->` 注释：可见链接就是身份，两者相同。"""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v.md"
            p.write_text("1. [旧条目标题](https://x.test/c#10-06-2026-1)（2026-10-06）\n",
                         encoding="utf-8", newline="\n")
            a = crawler_llm_intel.parse_archived_articles(p)[0]
            self.assertEqual(a.url, "https://x.test/c#10-06-2026-1")
            self.assertEqual(a.link, a.url)

    def test_rss_link_is_displayable_but_guid_stays_identity(self):
        """阅读器点 `<link>` 要能跳；`<guid>` 必须是身份，否则同分节十几条会被当新条目重推。"""
        art = crawler_llm_intel.Article(
            title="Gemini 3.7 Flash deprecation", url="https://x.test/c#10-06-2026-1",
            link="https://x.test/c#10-06-2026", date="2026-10-06")
        item = crawler_llm_intel._rss_item(art, "Gemini 3.7 Flash 弃用")
        self.assertIn("<link>https://x.test/c#10-06-2026</link>", item)
        self.assertIn("https://x.test/c#10-06-2026-1</guid>", item)
        self.assertNotIn("<link>https://x.test/c#10-06-2026-1</link>", item)

    def test_index_column_and_page_prefer_link(self):
        with tempfile.TemporaryDirectory() as d:
            v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
            v.all_news_articles = [
                crawler_llm_intel.Article(title="T", url="https://v.test/c#10-06-2026-1",
                                          link="https://v.test/c#10-06-2026", date="2026-10-06")]
            feeds = Path(d) / "feeds"
            crawler_llm_intel.write_rss_feeds(feeds, [v], "")
            data = json.loads((feeds / "articles.json").read_text(encoding="utf-8"))
            row = data["articles"][0]
            self.assertEqual(row[1], "https://v.test/c#10-06-2026-1", "url 列仍是身份")
            self.assertEqual(row[data["fields"].index("link")], "https://v.test/c#10-06-2026")
            self.assertEqual(row[5], ft.url_hash(row[1]), "slug 仍由身份算出")
        page = (Path(__file__).resolve().parent / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("link: r[8] || r[1] || ''", page,
                      "页面必须优先用 link 列，老索引（无第 9 列）退回 url")


    def test_backfill_links_only_repairs_rows_whose_section_anchor_really_exists(self):
            """回填只修「去掉序号确实是页面上真锚点」的行，其余原样不动。

            B 类源站（腾讯混元 `t-…`、streamlake、siliconflow、poolside）压根没给锚点 ——
            连去掉序号的前缀在页面上都不存在。给它们编一个「看起来能跳」的链接是**造假**，
            必须原样留着。
            """
            html = '<h2 id="10-06-2026">2026 年 10 月 6 日</h2>'   # 只有这一个真 id
            page = ("<h2 id=\"10-08-2026\">2026 年 10 月 8 日</h2>"
                    "<h2 id=\"10-06-2026\">2026 年 10 月 6 日</h2>")
            with tempfile.TemporaryDirectory() as d:
                nd = Path(d)
                (nd / "google_gemini.md").write_text(
                    "1. [甲条目正式发布了](https://x.test/c#10-06-2026-1)（2026-10-06）\n"
                    "2. [乙条目弃用公告发布](https://x.test/c#10-09-2026-1)（2026-10-09）\n"
                    "3. [丙条目更新说明上线](https://x.test/c#t2026-08-14-0)（2026-08-14）\n"
                    "4. [丁条目已是真链接](https://x.test/c#10-06-2026)（2026-10-06）\n",
                    encoding="utf-8", newline="\n")
                calls = []

                def fetch(u):
                    calls.append(u)
                    return page

                visited, fixed = crawler_llm_intel.backfill_archive_links(
                    nd, fetch, delay=0)
                self.assertEqual(visited, 1, "同一个分节页只该抓一次，实得 %d 次" % visited)
                self.assertEqual(fixed, 1, "只有甲那条能修")
                text = (nd / "google_gemini.md").read_text(encoding="utf-8")
                lines = text.splitlines()
                self.assertIn("(https://x.test/c#10-06-2026)（2026-10-06） "
                              "<!--url:https://x.test/c#10-06-2026-1-->", lines[0],
                              "甲：可见链接换成真锚点、身份进注释")
                self.assertIn("#10-09-2026-1", lines[1], "乙：页面没这个 id，原样不动")
                self.assertIn("#t2026-08-14-0", lines[2], "丙：源站无锚点，原样不动")
                self.assertIn("#10-06-2026)", lines[3], "丁：本来就是真链接，不动")
                self.assertNotIn("<!--url:", lines[1] + lines[2] + lines[3])
                # 回填后再跑一次不应再改任何行（幂等）。可能仍会为「已经是真链接」的
                # 那行抓一次页去核对 —— 每个分节页只抓一次，代价有界。
                again = crawler_llm_intel.backfill_archive_links(nd, fetch, delay=0)
                self.assertEqual(again[1], 0, "已修过的行不该被重复改写")
                self.assertEqual((nd / "google_gemini.md").read_text(encoding="utf-8"), text,
                                 "第二次跑不应产生任何 diff")


class TestListedMeansReadable(unittest.TestCase):
    """不变量：进了 articles.json 的每一行，要么磁盘上有正文文件，要么台账写明读不到。

    回归的是读者报的那个现象：「标题在列表里，点开却说没进语料」。根因链是单页变更日志
    的 N 条条目共用一份整页正文（旧身份不认 fragment）→ 整页被判目录页 → 正文留空，
    可 N 行标题照样发布；`readable` 的 '' 态（「还没轮到正文抓取」）于是变成「按钮亮着、
    点进去 404」。'' 一旦进了提交产物就是骗点击，所以这里要求它为 0。
    """

    def _payload(self, rows):
        return {"fields": ["title", "url", "vendor", "date", "original_title", "slug", "readable"],
                "count": len(rows), "articles": rows}

    def _row(self, vendor, slug, url, title="t"):
        return [title, url, vendor, "2026-01-02", "", slug, ""]

    def test_committed_artifacts_have_no_undocumented_rows(self):
        repo = Path(__file__).resolve().parent
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        entries = json.loads((repo / "docs/feeds/bodies.json").read_text(encoding="utf-8"))["bodies"]
        gaps = crawler_llm_intel.corpus_gaps(idx, entries, repo)
        self.assertEqual(
            gaps, [],
            "这些行既没有 docs/articles 下的正文文件，台账也没记不可读原因："
            "%s —— 读者点开只会看到「还没落到语料里」" % gaps[:5])

    def test_gap_detection_needs_file_or_documented_reason(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            v = "demo"
            (root / "docs/articles" / v).mkdir(parents=True)
            (root / "docs/articles" / v / "havefile01.en.md").write_text("x", encoding="utf-8")
            url_ok = "https://demo.test/blog/a#1"
            url_doc = "https://demo.test/blog/b#2"
            url_bad = "https://demo.test/blog/c#3"
            rows = [self._row(v, "havefile01", url_ok),
                    self._row(v, "docreason1", url_doc),
                    self._row(v, "nothing001", url_bad)]
            entries = {
                ft.bodies_key(v, url_doc): {"slug": "docreason1", "en_status": "index_page"},
                ft.bodies_key(v, url_bad): {"slug": "nothing001", "en_status": "ok"},
            }
            gaps = crawler_llm_intel.corpus_gaps(self._payload(rows), entries, root)
            self.assertEqual([g[1] for g in gaps], ["nothing001"],
                             "有文件 / 记了 index_page 的都算有说法；只标 ok 却没文件才是缺口")

    def test_unreadable_status_list_is_the_whole_vocabulary(self):
        """台账里能算「有说法」的状态是封闭集合，别让人新造一个混过守卫。

        `unreachable` 是**核实过取不到正文**（反爬 / 客户端渲染 / 已下线 / 非文章页面）：
        它必须算「有说法」，否则那 31 条会被当成「还没轮到正文抓取」的缺口天天报警；
        但它和 `index_page`（「这不是文章」）是两件事，别合并。
        """
        self.assertEqual(set(crawler_llm_intel.UNREADABLE_STATUSES),
                         {"fetch_failed", "index_page", "paywall", "unreachable"})

    def test_empty_body_file_is_not_readable(self):
        """文件在但正文空 ≠ 有可读的东西。

        回归：`reclassify_bodies` 判成目录页时清空正文**却留着文件**，只看文件在不在
        的话，29 行空正文会一边报 `readable=1`（读者点开是空的）一边让缺口检查报绿。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            v = "demo"
            (root / "docs/articles" / v).mkdir(parents=True)
            ft.write_body_doc(root / "docs/articles" / v / "emptbody01.en.md",
                              {"status": "index_page", "url": "https://demo.test/x"}, "")
            ft.write_body_doc(root / "docs/articles" / v / "hasbod001.md",
                              {"status": "translated", "url": "https://demo.test/y"}, "有正文")
            ft.write_body_doc(root / "docs/articles" / v / "blankline.en.md",
                              {"status": "ok", "url": "https://demo.test/z"}, "   \n\n  ")
            self.assertFalse(crawler_llm_intel.has_readable_body(root, v, "emptbody01"),
                             "frontmatter 之后没字 = 读不出东西")
            self.assertTrue(crawler_llm_intel.has_readable_body(root, v, "hasbod001"))
            self.assertFalse(crawler_llm_intel.has_readable_body(root, v, "blankline"),
                             "只有一堆空白行也算读不出")
            self.assertFalse(crawler_llm_intel.has_readable_body(root, v, "nosuchslug"),
                             "厂商目录都没有 = 读不出")
            # 缺口侧：台账只标 ok 却没有真正文 → 仍然是缺口（不能因为空文件躺在盘上就放过）
            url = "https://demo.test/x#9"
            rows = [self._row(v, "emptbody01", url)]
            gaps = crawler_llm_intel.corpus_gaps(
                self._payload(rows), {ft.bodies_key(v, url): {"slug": "emptbody01",
                                                              "en_status": "ok"}}, root)
            self.assertEqual([g[1] for g in gaps], ["emptbody01"],
                             "空正文文件不许冒充「已经有正文」")
            # 但记了不可读原因时空文件只是占位，不该算缺口
            gaps2 = crawler_llm_intel.corpus_gaps(
                self._payload(rows), {ft.bodies_key(v, url): {"slug": "emptbody01",
                                                              "en_status": "index_page"}}, root)
            self.assertEqual(gaps2, [], "标了 index_page 的行按钮本就不亮，占位文件无害")

    def test_body_langs_names_which_languages_are_on_disk(self):
        """langs 列分清「有哪门正文」，页面据此决定 EN 页签亮不亮、要不要发探测请求。

        回归：页面原先只能靠**先发一个注定 404 的请求**去猜另一种语言在不在，而那个
        404 会在语言回退里抢赢正文请求，只有单语正文的行点开是空白或假报错。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            v = "demo"
            (root / "docs/articles" / v).mkdir(parents=True)
            cases = {
                "bothlang01": ("both", "中文", "English"),
                "zhonly0001": ("zh", "只有中文", None),        # 中文原生页
                "enonly0001": ("en", None, "English only"),    # 还没译的英文页
                "nonehere001": ("", None, None),
            }
            for slug, (want, zh, en) in cases.items():
                if zh is not None:
                    ft.write_body_doc(root / "docs/articles" / v / f"{slug}.md",
                                      {"url": f"https://demo.test/{slug}"}, zh)
                if en is not None:
                    ft.write_body_doc(root / "docs/articles" / v / f"{slug}.en.md",
                                      {"url": f"https://demo.test/{slug}"}, en)
                self.assertEqual(crawler_llm_intel.body_langs(root, v, slug), want,
                                 f"{slug} 应该是 {want}")
            # 空正文的 .en.md 不算「有英文」——否则 EN 页签亮着，点进去是空的
            ft.write_body_doc(root / "docs/articles" / v / "emptzh001.md",
                              {"url": "https://demo.test/w"}, "有正文")
            ft.write_body_doc(root / "docs/articles" / v / "emptzh001.en.md",
                              {"url": "https://demo.test/w"}, "")
            self.assertEqual(crawler_llm_intel.body_langs(root, v, "emptzh001"), "zh")

    def test_committed_artifacts_have_no_empty_body_claiming_readable(self):
        """已提交索引里不许有 `readable=1` 却读不出正文的行——判据得在真产物上成立。

        这条是上一条在**产物**上的落地：把「文件在」换成「正文在」之前，盘上有 29 行
        满足「文件在、正文空、readable=1」。
        """
        repo = Path(__file__).resolve().parent
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        f = {k: i for i, k in enumerate(idx["fields"])}
        empty = [r[f["vendor"]] + "/" + r[f["slug"]]
                 for r in idx["articles"]
                 if r[f["slug"]] and r[f["readable"]] == "1"
                 and not crawler_llm_intel.has_readable_body(repo, r[f["vendor"]], r[f["slug"]])]
        self.assertEqual(empty, [], "这些行声明可读却读不出东西：%s" % empty[:10])

    def test_committed_bodies_are_all_ledgered(self):
        """盘上有正文文件的索引行，台账里必须有对应键。

        回归：3 行在身份改认 fragment 后文件落了新名、台账键没跟上，于是对所有
        「按台账扫正文」的检查隐身——它们一直把整页变更日志当正文发给读者。
        """
        repo = Path(__file__).resolve().parent
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        entries = json.loads((repo / "docs/feeds/bodies.json").read_text(encoding="utf-8"))["bodies"]
        ghost = crawler_llm_intel.unledgered_body_files(idx, entries, repo)
        self.assertEqual(ghost, [], "这些行有正文却不在台账里，任何台账扫描都看不见它们：%s" % ghost[:8])

    def test_unledgered_detection_needs_a_real_body(self):
        """判据本身：只有「真读得出正文」的行才算，缺口行由 corpus_gaps 管。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/demo").mkdir(parents=True)
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000009.md",
                              {"status": "translated"}, "正文" * 40)
            rows = [self._row("demo", "aaaa00000009", "https://demo.test/log#9"),
                    self._row("demo", "bbbb00000001", "https://demo.test/log#8")]
            self.assertEqual(crawler_llm_intel.unledgered_body_files(self._payload(rows), {}, root),
                             ["demo/aaaa00000009"],
                             "有文件没台账键的才算；什么都没的交给缺口检查")
            self.assertEqual(crawler_llm_intel.unledgered_body_files(
                self._payload(rows), {ft.bodies_key("demo", rows[0][1]): {"slug": "aaaa00000009"}},
                root), [], "台账里有键就不算幽灵行")

    def test_no_two_rows_share_one_whole_page_body(self):
        """已提交语料里不许有两行条目共用同一份正文。

        回归：单页变更日志重键后，N 条条目各自存了一份**整页**副本（实测 12 组
        129 行、约 2.5 MB），读者点任何一条都是同一张全表。
        """
        repo = Path(__file__).resolve().parent
        idx = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        groups = crawler_llm_intel.duplicate_body_groups(idx, repo)
        self.assertEqual(groups, [],
                         "这些行共用同一份正文（整页被复制成 N 篇）：%s" % groups[:5])

    def test_duplicate_body_group_detection_shape(self):
        """判据本身：跨行同正文要抓到；同一行原文=中文不算；短正文不算。

        文件按 `vendor/slug` 直取，**不看台账有没有这一行**：实测有 3 行丢了台账键、
        盘上却还装着整页正文，只查台账的写法对它们完全隐身。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/demo").mkdir(parents=True)
            long = "长正文" * 120
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000001.en.md",
                              {"status": "ok"}, long)
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000002.en.md",
                              {"status": "ok"}, long)          # 另一行，同一份
            own = "另一份长正文" * 100
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000003.en.md",
                              {"status": "ok"}, own)
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000003.md",
                              {"status": "translated"}, own)   # 同一行的中文侧
            short = "短句" * 20
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000004.en.md",
                              {"status": "ok"}, short)
            ft.write_body_doc(root / "docs/articles/demo/aaaa00000005.en.md",
                              {"status": "ok"}, short)
            rows = []
            for slug, url in (("aaaa00000001", "https://demo.test/log#1"),
                              ("aaaa00000002", "https://demo.test/log#2"),
                              ("aaaa00000003", "https://demo.test/log#3"),
                              ("aaaa00000004", "https://demo.test/log#4"),
                              ("aaaa00000005", "https://demo.test/log#5")):
                rows.append(self._row("demo", slug, url))
            got = crawler_llm_intel.duplicate_body_groups(self._payload(rows), root)
            self.assertEqual(got, [["demo/aaaa00000001", "demo/aaaa00000002"]],
                             "只该报跨行的整页复制；同一行两侧相同与短正文撞车都不算")

    def test_missing_slug_column_does_not_panic(self):
        self.assertEqual(crawler_llm_intel.corpus_gaps({"fields": ["title"], "articles": [["t"]]}, {}, Path(__file__).resolve().parent), [])

    def test_fetch_vendor_selects_all_listed_vendors(self):
        """`--fetch-vendor` 可重复，多家一起跑。

        回归：这个参数曾是单值，`--fetch-vendor a --fetch-vendor b` 只有最后一个生效，
        实测一整轮只跑了最后一家还以为都跑完了。
        """
        rows = [{"vendor": v, "url": "https://%s.test/x" % v} for v in ("groq", "anyscale", "groq")]
        got = crawler_llm_intel.select_body_rows(rows, ["groq", "anyscale"])
        self.assertEqual([r["vendor"] for r in got], ["groq", "anyscale", "groq"],
                         "传两家就得两家的行都留下")
        self.assertEqual(len(crawler_llm_intel.select_body_rows(rows, [])), 3, "空 = 不限厂商")
        self.assertEqual([r["vendor"] for r in crawler_llm_intel.select_body_rows(rows, ["anyscale"], 1)],
                         ["anyscale"], "limit 必须在厂商筛选之后生效（先截后筛就会漏掉目标厂商）")
        with tempfile.TemporaryDirectory() as d:
            argv = ["--fetch-bodies", "--fetch-vendor", "groq", "--fetch-vendor", "anyscale"]
            ns = crawler_llm_intel.build_arg_parser().parse_args(argv)
            self.assertEqual(ns.fetch_vendor, ["groq", "anyscale"],
                             "argparse 必须是 action=append，否则只剩最后一家")
        # 逃生阀要从命令行真的传到 fetch_bodies 的闸门参数上
        ns = crawler_llm_intel.build_arg_parser().parse_args(
            ["--fetch-bodies", "--retry-unreadable"])
        self.assertTrue(ns.retry_unreadable, "--retry-unreadable 必须存在并落到 args")
        self.assertFalse(crawler_llm_intel.build_arg_parser().parse_args(
            ["--fetch-bodies"]).retry_unreadable, "默认不重抓已判定读不到的行（CI 每日走默认）")


class TestReadFullButtonHonesty(unittest.TestCase):
    """「读全文」按钮不许给读者一个已知点不开的入口。

    回归：按钮只看「有没有 slug」，而 slug 在文章**刚被收录**时就发下来了，于是每篇
    都亮。正文要等 CI 后续的 --fetch-bodies / --mt-bodies 才落盘，中间必然有一段
    点了报「这篇正文还没落到语料里」的窗口；另有 27 条 `fetch_failed`、15 条
    `index_page` 则是**永远**读不出来。读者最爱点的恰好是最新那批。

    三态判据（articles.json 的 readable 列）：'0' 已判定抓不到 → 不亮；
    '1' 磁盘已有正文 → 亮；'' 还没轮到正文步骤 → 照旧亮（不提前藏掉新文章）。
    """

    @classmethod
    def setUpClass(cls):
        cls.page = (Path(__file__).resolve().parent / "docs" / "index.html").read_text(
            encoding="utf-8")

    def test_index_carries_the_readable_column(self):
        import json
        idx = json.loads((Path(__file__).resolve().parent
                          / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        self.assertIn("readable", idx["fields"],
                      "articles.json 少一列 readable，按钮就退回「只看 slug」")
        width = len(idx["fields"])
        self.assertTrue(all(len(r) == width for r in idx["articles"]),
                        "有行宽度对不上 readable 列，页面按位置取列会整体错位")

    def test_button_is_hidden_only_when_known_unreadable(self):
        row = self.page[self.page.index("function rowNode"):]
        row = row[:row.index("function appendRows")]
        self.assertIn("it.slug && it.readable !== '0'", row,
                      "按钮判据必须是 slug 且非「已判定抓不到」")
        self.assertNotIn("if (it.slug) {", row,
                         "只看 slug 的旧判据会让每篇都亮按钮")

    def test_reader_falls_back_to_the_other_language(self):
        """中文原生页只有 .md、英文页可能中文还没译 —— 都不该把读者挡在门外。

        决议本身是 `FLI.loadBody`（docs/app.test.mjs 有时序行为用例），页面只负责调用；
        这里钉的是**不许退回旧的 Promise.race**：两个请求赛跑时，另一语言那个注定 404
        的响应常常先落地，「没有另一种语言」就被当成「这篇没有正文」，抽屉渲染成空白。
        """
        load = re.search(r"function readerLoad\([^)]*\)\s*\{(.*?)\n  \}",
                         self.page, re.S)
        self.assertIsNotNone(load)
        body = load.group(1)
        self.assertIn("FLI.loadBody(", body, "正文语言决议要走 FLI.loadBody")
        self.assertNotIn("Promise.race", self.page,
                         "reader 不许再用 Promise.race 让 404 与正文赛跑")
        self.assertIn("readerMdPath(vendor, slug, lang)", body)


class TestFulltextBodyDoc(unittest.TestCase):
    """frontmatter 扁平读写 + 原子落盘。"""

    def test_body_doc_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.md"
            fm = {"vendor": "openai", "title": "GPT: 发布: 新版", "url": "https://a.com/p"}
            ft.write_body_doc(p, fm, "正文\n第二行")
            got_fm, got_body = ft.read_body_doc(p)
            self.assertEqual(got_fm, fm)
            self.assertEqual(got_body, "正文\n第二行")

    def test_body_doc_atomic_write_leaves_no_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "y.md"
            ft.write_body_doc(p, {"a": "1"}, "body")
            self.assertEqual(list(Path(d).glob("*.tmp")), [])

    def test_read_body_doc_without_frontmatter_raises(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "z.md"
            p.write_text("no frontmatter here", encoding="utf-8")
            self.assertRaises(ValueError, ft.read_body_doc, p)


class TestFetchFailedExtractionFixes(unittest.TestCase):
    """2026-11-14 fetch_failed 逐篇验证后的两处修复守卫。

    证人按「该绿的绿在该处」验：空壳 article 要回退、正常 article 不能被改坏、
    `.md` 重写只碰正文抓取的那一个 URL 且保住 fragment。
    """

    def test_empty_article_falls_back_to_content_div(self):
        body = "<h1>Introducing Mercury 2.5</h1><p>" + ("模型正文段落 " * 60) + "</p>"
        html = ("<html><body><article><div class='framer-shell'></div></article>"
                f"<div class='framer-content'>{body}</div></body></html>")
        r = ft.extract_article_markdown(html, "https://www.inceptionlabs.ai/blog/x")
        self.assertEqual(r["reason"], "")
        self.assertIn("Introducing Mercury 2.5", r["markdown"])
        self.assertGreater(len(r["markdown"]), 200)

    def test_nonempty_article_still_wins(self):
        # 反向夹具：修复不能变成「一律忽略 article」，正常文章仍要选中 article
        normal = ("<html><body><article><h1>正常文章标题</h1><p>" + ("正文 " * 200)
                  + "</p></article><div>侧栏导航脚注</div></body></html>")
        r = ft.extract_article_markdown(normal, "https://x.example/p")
        self.assertEqual(r["reason"], "")
        self.assertIn("正常文章标题", r["markdown"])

    def test_markdown_body_url_rewrites_only_changelog_and_keeps_fragment(self):
        self.assertEqual(
            crawler_llm_intel.markdown_body_url(
                "https://aistudio.google.com/docs/changelog#01-08-2026"),
            "https://aistudio.google.com/docs/changelog.md#01-08-2026")
        self.assertEqual(
            crawler_llm_intel.markdown_body_url("https://aistudio.google.com/docs/changelog"),
            "https://aistudio.google.com/docs/changelog.md")
        # 情报源、已是 .md 的 URL、别家页面：身份一律不动
        for u in ("https://aistudio.google.com/docs/pricing.md",
                  "https://aistudio.google.com/docs/changelog.md#x",
                  "https://example.com/docs/changelog#01-08-2026",
                  "https://openai.com/index/gpt-5-first-look"):
            self.assertEqual(crawler_llm_intel.markdown_body_url(u), u)

    def test_mintlify_md_id_slice_picks_exact_section(self):
        md = ("> ## AI Agent Context\n\n"
              '## January 8, 2026  {% id="01-08-2026" %}\n\n'
              "*   Launched support for Cloud Storage buckets.\n"
              "*   File size limit increased from 20MB to 100MB.\n\n"
              '## January 12, 2026  {% id="01-12-2026" %}\n\n'
              "*   Launched model lifecycle feature.\n")
        got = ft._slice_anchor_section(md, "01-08-2026", "Cloud Storage", (), "2026-01-08")
        self.assertIn("Cloud Storage", got)
        self.assertIn("## January 8, 2026", got)
        self.assertNotIn("{% id=", got)          # 模板属性不留进正文
        self.assertNotIn("model lifecycle", got)  # 下一节不能串进来

    def test_mintlify_md_id_slice_no_match_keeps_old_behavior(self):
        md = "## Plain heading\n\n" + ("正文 " * 200)
        self.assertEqual(ft._slice_mintlify_id_section(md, "no-such-id"), "")
        # 没有 {% id %} 时仍走原来的启发式，返回整页而不是空串
        self.assertEqual(ft._slice_anchor_section(md, "no-such-id", "", (), ""), md)

    def test_markdown_endpoint_escapes_angles_so_inline_code_keeps_line_breaks(self):
        """md 端点进 HTML 解析器前必须转义小于号，否则一篇条目切出整页历史。

        实测 aistudio changelog.md：行内代码 `<text>` 被当成标签，其后 72KB 全挂进
        一个「纯行内容器」，整页塌成一行、{% id=... %} 标题断点失效 —— 「12 月 8 日」这一条
        切出来是 2024 年以来的全部更新（74,680 字）。转义后 convert_charrefs 还原原字符，
        文本逐字不变，只是不再当标签解析。
        """
        md = ("> ## AI Agent Context\n\n"
              '## December 8, 2026  {% id="12-08-2026" %}\n\n'
              "*   **Layered SVG generation**: generate self-contained, editable\n"
              "    `image/svg+xml` files (with `<text>` and `<g>` groups) alongside a\n"
              "    flattened PNG preview.\n"
              "*   **Lyria RealTime deprecation**: `lyria-realtime-exp` shuts down on\n"
              "    December 15, 2026; API requests will not be rerouted automatically.\n\n"
              '## December 4, 2026  {% id="12-04-2026" %}\n\n'
              "*   **Durable implicit caching (SSD)**: Gemini 4 models can store evicted\n"
              "    implicit cache prefixes in encrypted durable storage.\n")
        escaped = crawler_llm_intel._markdown_body_text(md)
        got_md = ft.extract_article_markdown(
            escaped, "https://aistudio.google.com/docs/changelog.md")["markdown"]
        self.assertGreater(len(got_md.splitlines()), 5,
                           "行内代码里的尖括号不该把整页塌成一行")
        got = ft._slice_anchor_section(got_md, "12-08-2026", "Layered SVG generation", (), "2026-12-08")
        self.assertIn("Layered SVG generation", got)
        self.assertIn("<text>", got)                    # 行内代码逐字保留
        self.assertNotIn("Durable implicit caching", got)   # 下一节不能串进来


class TestFulltextExtractor(unittest.TestCase):
    """正文抽取（密度选主块 + markdown 化 + 硬失败判定），golden fixtures 冻结输入。"""

    FIX = Path("tests/fixtures/articles")

    def _read(self, name):
        return (self.FIX / name).read_text(encoding="utf-8")

    def test_longform_golden(self):
        r = ft.extract_article_markdown(self._read("longform.html"), "https://vendor.example/p")
        self.assertEqual(r["reason"], "")
        self.assertEqual(r["title"], "发布 GPT-6")
        expected = (self.FIX / "longform.expected.md").read_text(encoding="utf-8").strip()
        self.assertEqual(r["markdown"].strip(), expected)

    def test_groq_commit_fetch_recovers_source_lines_and_rejects_partial_payload(self):
        sha = "a" * 40
        url = f"https://github.com/groq/groq-changelog/commit/{sha}"
        rows = [("HUNK", "@@ -1,2 +1,6 @@"), ("CONTEXT", " # Groq Changelog"),
                ("DELETION", "-Old example"), ("ADDITION", "+**Example Usage:**"),
                ("ADDITION", "+```curl"), ("ADDITION", "+curl https://api.groq.com \\"),
                ("ADDITION", "+  -d 'a+b'"), ("ADDITION", "+```")]
        entry = {"path": "CHANGELOG.md", "linesAdded": 5, "linesDeleted": 1,
                 "diffLines": [{"type": kind, "text": text} for kind, text in rows]}
        route = {"commit": {"oid": sha}, "moreDiffsToLoad": False, "headerInfo": {"filesChanged": 1},
                 "asyncDiffLoadInfo": {"truncated": False}, "diffEntryData": [entry]}
        for label, changes, status in (
            ("complete", {}, "ok"),
            ("other commit", {"commit": {"oid": "b" * 40}}, "fetch_failed"),
            ("truncated", {"asyncDiffLoadInfo": {"truncated": True}}, "fetch_failed"),
            ("missing file", {"moreDiffsToLoad": True}, "fetch_failed"),
            ("missing lines", {"diffEntryData": [dict(entry, diffLines=entry["diffLines"][:-1])]},
             "fetch_failed"),
            ("missing schema", {"diffEntryData": [{}]}, "fetch_failed"),
        ):
            with self.subTest(label), tempfile.TemporaryDirectory() as d:
                payload = json.dumps({"payload": {"commitRoute": dict(route, **changes)}})
                html = ('<script type="application/json" data-target="react-app.embeddedData">'
                        + payload + '</script><main>' + "Diff line number " * 40 + '</main>')
                root, bodies = Path(d), {}
                ft.fetch_bodies(root, [{"vendor": "groq", "url": url, "title": "Groq Changelog"}],
                                bodies, fetch=lambda u: (html, True, 200, u), today="2026-12-06")
                rec = bodies[ft.bodies_key("groq", url)]
                self.assertEqual(rec["en_status"], status)
                _, body = ft.read_body_doc(root / rec["en_path"])
                if status == "ok":
                    self.assertIn("# Groq Changelog\n**Example Usage:**\n```curl\n"
                                  "curl https://api.groq.com \\\n  -d 'a+b'\n```", body)
                    self.assertNotIn("Diff line number", body)
                else:
                    self.assertEqual(body, "")

    def test_groq_diff_preserves_non_markdown_and_incomplete_fences(self):
        rows = [{"type": "HUNK", "text": "@@ -0,0 +1,2 @@"},
                {"type": "ADDITION", "text": "+```sh"},
                {"type": "ADDITION", "text": "+  command"}]
        for path in ("CHANGELOG.md", ".github/workflows/stale.yaml"):
            with self.subTest(path):
                md = ft._groq_file_excerpt(dict(path=path, linesAdded=2, linesDeleted=0, diffLines=rows))
                self.assertEqual(md, "````diff\n@@ -0,0 +1,2 @@\n+```sh\n+  command\n````")

    def test_keeps_headings_links_and_drops_nav_footer(self):
        r = ft.extract_article_markdown(self._read("blog.html"), "https://vendor.example/b")
        md = r["markdown"]
        self.assertEqual(r["reason"], "")
        self.assertIn("## 本周更新", md)
        self.assertIn("[技术报告](https://vendor.example/target)", md)   # 相对链接绝对化
        self.assertNotIn("版权", md)
        self.assertNotIn("Docs", md)

    def test_list_items_grouped_and_code_and_image(self):
        r = ft.extract_article_markdown(self._read("longform.html"), "https://vendor.example/p")
        md = r["markdown"]
        self.assertIn("- 通过 API 立即开放\n- 面向企业版提供更高吞吐", md)   # 同组单块
        self.assertIn("```\nresp =", md)
        self.assertIn("![示意图](https://vendor.example/img/a.png)", md)

    def test_selfhosted_section_main(self):
        r = ft.extract_article_markdown(self._read("selfhosted.html"), "https://vendor.example/r")
        self.assertEqual(r["reason"], "")
        self.assertEqual(r["title"], "稀疏注意力实测")
        self.assertGreater(len(r["markdown"]), 200)

    def test_spa_shell_reports_scaffold_no_body(self):
        r = ft.extract_article_markdown(self._read("spa_shell.html"), "https://vendor.example/app")
        self.assertEqual(r["reason"], "scaffold")
        self.assertEqual(r["markdown"], "")

    def test_blocked_html_reports_blocked(self):
        html = "<html><body>We noticed something unusual. You have been blocked.</body></html>"
        self.assertEqual(ft.extract_article_markdown(html, "https://x/y")["reason"], "blocked")

    def test_security_article_block_markers_are_not_a_challenge(self):
        text = "We monitor coding agents and investigate unexpected tool failures. " * 12
        html = ('<html><title>Monitoring coding agents</title><body><article><h1>Monitoring</h1>'
                '<p>' + text + '</p><pre>Access Denied</pre></article>'
                '<script>const message = "you have been blocked";</script></body></html>')
        result = ft.extract_article_markdown(html, "https://x/y")
        self.assertEqual(result["reason"], "")
        self.assertIn("Access Denied", result["markdown"])
        self.assertNotIn("const message", result["markdown"])

    def test_long_challenge_with_blocked_title_is_rejected(self):
        html = ('<html><title>Access Denied</title><body><main><p>'
                + 'Please contact the site administrator for assistance. ' * 20
                + '</p></main></body></html>')
        self.assertEqual(ft.extract_article_markdown(html, "https://x/y")["reason"], "blocked")

    # ai21 `-gated` 落地页那份夹具：2026-10-15 真抓到的残段，473 字符 + 一句 CTA。
    _AI21_TEASER = (
        '<html><head><link rel="alternate" type="application/json" '
        'href="https://www.ai21.com/wp-json/wp/v2/posts/30488"></head>'
        '<body><main><h1>Spend isn’t going down. What now?</h1>'
        '<p>By now, the token spend problem is well documented. And it’s not going away: '
        '<a href="https://www.goldmansachs.com/insights/articles/ai-agents-forecast-to-boost-tech-cash-flow-as-usage-soars">Goldman Sachs expects token usage to grow ~24x by 2030</a>.</p>'
        '<p>That means AI leaders are tackling different questions. We’ve noticed this in our '
        'own conversations. We no longer hear, “<em>Is my agent good enough?</em>” Now, the '
        'question is: “<em>Can we afford to run it at scale?</em>”</p>'
        '<a>Read the full article</a></main></body></html>')
    _AI21_URL = "https://www.ai21.com/lp/blog/token-spend-gated"

    def test_long_wp_article_with_site_cta_does_not_hit_alternate(self):
        """长文 + 站点框架级 CTA **不许**触发备用源，否则整个 WP 语料会被 REST 版本换一遍。

        这是提交 1fa79af9 自带的漏洞：CTA 那一支原先不看长度，而 CTA 搜的是整页
        HTML（含 nav/footer），站点框架里挂一句 `Sign in to read` 就命中每一篇长文。
        采纳条件又只是「REST 抽出来更长」，而实测 REST 正文常比前台多几个字符 ——
        一次 `--refresh` 就能把所有 WordPress 文章的 `body_sha` 全换一遍。
        """
        api = "https://vendor.example/wp-json/wp/v2/posts/777"
        body = "".join("<p>Real substantive paragraph number %d about token routing.</p>" % i
                       for i in range(40))
        # CTA 挂在 footer 里（框架级措辞），正文本身是正常长文。
        page = ('<html><head><link rel="alternate" type="application/json" href="%s"></head>'
                '<body><article><h1>Full post</h1>' % api + body +
                '</article><footer><a href="/subscribe">Sign in to read more</a></footer>'
                '</body></html>')
        self.assertTrue(ft._GATED_CTA_RE.search(page), "夹具前提：页面带着 CTA 措辞")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/vendor").mkdir(parents=True)
            calls = []

            def fetch(url):
                calls.append(url)
                return (page, True, 200, url)

            bodies = {}
            rows = [{"vendor": "vendor", "url": "https://vendor.example/post",
                     "title": "Full post", "date": "2026-06-30", "original_title": "Full post"}]
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-15")
            self.assertEqual(calls, ["https://vendor.example/post"],
                             "长文不许为框架级 CTA 多发那次请求")
            key = ft.bodies_key("vendor", "https://vendor.example/post")
            _fm, stored = ft.read_body_doc(root / bodies[key]["en_path"])
            self.assertIn("paragraph number 39", stored, "存进去的必须是前台那份长文")

    def test_body_sha_matches_disk_when_body_has_surrounding_newlines(self):
        """指纹与落盘必须出自同一份字符串：正文带首/尾换行也算。

        这条是被两轮 CI 红钉出来的（实测 2 条 → 4 条）：写入端直接
        `sha256(body)`，`write_body_doc` 落盘的却是 `rstrip("\\n")`，`read_body_doc`
        读回又是 `strip("\\n")`。三处口径不一致，正文只要带换行就永远对不上；
        `en_status=ok` 的行永不重抓，错指纹**永久**留在语料里。
        实测 32 个真实页面里 2 个的正文首尾带换行（about.fb.com / anthropic.com）。

        这里钉住往返不变量：无论正文带几层首尾换行，写出去再读回来，指纹必须仍然
        等于读回来的那份正文。
        """
        for body in ("正文一行", "\n正文一行", "正文一行\n", "\n正文一行\n\n",
                     "\n\n正文一行\n\n\n"):
            with self.subTest(body=repr(body)):
                with tempfile.TemporaryDirectory() as d:
                    p = Path(d) / "x.en.md"
                    ft.write_body_doc(p, {"body_sha": ft.body_sha_of(body)}, body)
                    fm, disk = ft.read_body_doc(p)
                    self.assertEqual(fm["body_sha"], ft.body_sha_of(disk),
                                     "frontmatter 指纹与落盘正文对不上")
                    self.assertEqual(ft.body_sha_of(body), ft.body_sha_of(disk))

    def test_guard_itself_accepts_a_newline_padded_body(self):
        """守卫函数本身对新写入的正文必须零告警（否则就是在给自己刷红）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/vendor_a").mkdir(parents=True)
            rel = "docs/articles/vendor_a/aaa111111111.en.md"
            body = "\n# 标题\n\n正文段落。\n\n"
            ft.write_body_doc(root / rel,
                              {"vendor": "vendor_a", "title": "标题", "original_title": "T",
                               "url": "https://a.com/1", "date": "2026-10-01", "lang": "en",
                               "captured": "2026-10-16", "extractor": "readability-v1",
                               "status": "ok", "body_sha": ft.body_sha_of(body)}, body)
            bodies = {ft.bodies_key("vendor_a", "https://a.com/1"): {
                "slug": "aaa111111111", "en_path": rel, "en_status": "ok",
                "zh_status": "", "translator": "", "title": "标题", "date": "2026-10-01",
                "captured": "2026-10-16", "body_sha": ft.body_sha_of(body), "src_lang": "en"}}
            self.assertEqual(ft.corpus_body_sha_mismatches(root, bodies), [])

    def test_gate_cta_alone_is_not_a_paywall_verdict(self):
        """CTA 不是付费墙的证据：只有它 + 一段短残段，也不得判 paywall。

        夹具特意短在 400 闸门**之内**（实测那页是 473 字符，天然被闸门挡住，量到的
        是长度而不是措辞 —— 拿它当守卫会绿得毫无意义）。落在 `_MIN_BODY_CHARS` 之上、
        `_STUB_BODY_CHARS` 之下，`empty` 也不会兜住，于是这一格只能靠「CTA 没进
        `_PAYWALL_RE`」才绿：谁把 read the full article 放回付费墙表，红的就是它。

        那一页当初被判成 `paywall` 是误判：同一篇文章在 `wp-json/wp/v2/posts/30488`
        无鉴权就返回完整正文（7170 字符 HTML / 4455 字符纯文本），服务器自己把全文端
        出来了；前台要的是 HubSpot 留资，不是钱。而 `paywall` 与 `fetch_failed` 同列
        每日重试集，可每天重抓拿到的永远是同一个前台残段 —— 判一次就再也翻不回来，
        中文精译也跟着被删。

        代价要说清：备用源找不到时残段仍按改动前的行为存下，那是对「还没找到全文」的
        如实记账，好过编一个再也翻不回来的终态标签。
        """
        stub = ("<html><body><article><h1>Spend isn’t going down</h1><p>"
                + "By now, the token spend problem is well documented and it is not going away. " * 4
                + "</p><p>Read the full article</p></article></body></html>")
        r = ft.extract_article_markdown(stub, self._AI21_URL)
        self.assertTrue(ft._GATED_CTA_RE.search(stub), "夹具得带着那句 CTA")
        self.assertLess(len(r["markdown"]), ft._STUB_BODY_CHARS,
                        "夹具前提：短到闸门拦得住，量到的才是措辞而不是长度")
        self.assertGreaterEqual(len(r["markdown"]), ft._MIN_BODY_CHARS,
                                "夹具前提：够长，`empty` 不许替措辞兜底")
        self.assertNotEqual(r["reason"], "paywall",
                            "CTA 不是付费墙的证据：全文就摆在页面自报的 REST 端点上")
        self.assertEqual(ft.status_for_reason("paywall"), "paywall", "映射本身不变")

    def test_wprest_alternate_recovers_full_body_behind_gate_page(self):
        """前台残段 + 页面自报 WP REST 端点 → 落盘的必须是全文，不是那句 CTA。"""
        api = "https://www.ai21.com/wp-json/wp/v2/posts/30488"
        rendered = ("<p>Full first paragraph the front end never showed at all.</p>"
                    + "".join("<p>Body paragraph number %d with real substance.</p>" % i
                              for i in range(12)))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/ai21_labs").mkdir(parents=True)
            calls = []

            def fetch(url):
                calls.append(url)
                if url == api:
                    return (json.dumps({"content": {"rendered": rendered}}), True, 200, url)
                return (self._AI21_TEASER, True, 200, url)

            bodies = {}
            rows = [{"vendor": "ai21_labs", "url": self._AI21_URL, "title": "Gate",
                     "date": "2026-06-30", "original_title": "Gate"}]
            n = ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-15")
            key = ft.bodies_key("ai21_labs", self._AI21_URL)
            self.assertEqual(n, 1)
            self.assertEqual(bodies[key]["en_status"], "ok",
                             "找得到全文就不该是 paywall / fetch_failed")
            self.assertEqual(calls, [self._AI21_URL, api],
                             "只为这一页多发那一次备用源请求，不许成常态开销")
            _fm, body = ft.read_body_doc(root / bodies[key]["en_path"])
            self.assertIn("Full first paragraph", body)
            self.assertNotIn("Read the full article", body, "残段 CTA 不该混进正文")
            self.assertGreater(len(body), 400, "存进去的必须是全文量级")

    def test_no_wprest_alternate_means_no_extra_request(self):
        """非 WordPress 站恒不自报 WP 端点 → 不许多发那一次请求，分类也不变。

        残段长度对齐真页面那一档（`_MIN_BODY_CHARS` 之上、400 之下），也就是 0962d1e6
        之前 ai21 那行真实的状态：`ok` + 一段冒充全文的引导文案。这格钉的是「备用源
        缺席时不许顺手改写分类」——机制只负责多找一次，找不到就照旧。
        """
        filler = "Body text that stays under the stub threshold but above the minimum. " * 5
        # 故意挂一个 `application/json` 但**非** WP 端点的 alternate：闸门要是只认
        # rel/type 不认 `/wp-json/`，这格就会多出第二次请求而变红（别家 JSON 元数据
        # 不是正文，拿它当备用源只会抓回一堆 JSON 串）。
        teaser = ("<html><head><link rel=\"alternate\" type=\"application/json\" "
                  "href=\"https://api.example.com/post/note.json\"></head>"
                  "<body><article><h1>Short note</h1><p>" + filler +
                  "</p><p>Read the full article</p></article></body></html>")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "docs/articles/openai").mkdir(parents=True)
            calls = []

            def fetch(url):
                calls.append(url)
                return (teaser, True, 200, url)

            bodies = {}
            rows = [{"vendor": "openai", "url": "https://openai.com/index/note",
                     "title": "Note", "date": "2026-06-30", "original_title": "Note"}]
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-15")
            key = ft.bodies_key("openai", "https://openai.com/index/note")
            self.assertEqual(calls, ["https://openai.com/index/note"],
                             "没有 WP 端点就只能抓这一次")
            self.assertEqual(bodies[key]["en_status"], "ok",
                             "备用源缺席时不得改写页面的原有分类")

    def test_long_article_naming_read_full_article_is_not_paywall(self):
        """判据宁少删不吃内容：正文够长时，句中出现 read the full article 不得误判。"""
        paras = "".join("<p>" + "word " * 40 + "</p>" for _ in range(20))
        html = ("<html><body><main><h1>Real post</h1>" + paras +
                "<p>Then read the full article for the benchmark tables.</p>"
                "</main></body></html>")
        r = ft.extract_article_markdown(html, "https://openai.com/index/real-post")
        self.assertEqual(r["reason"], "", "长文里提到该措辞必须照样判 ok")
        self.assertGreater(len(r["markdown"]), 400,
                           "夹具前提：这份语料本就长（判据靠长度闸门兜住）")

    def test_status_for_reason_mapping(self):
        self.assertEqual(ft.status_for_reason(""), "ok")
        self.assertEqual(ft.status_for_reason("paywall"), "paywall")
        self.assertEqual(ft.status_for_reason("scaffold"), "fetch_failed")
        self.assertEqual(ft.status_for_reason("blocked"), "fetch_failed")
        self.assertEqual(ft.status_for_reason("empty"), "fetch_failed")

    def test_table_rendered_as_markdown_pipe(self):
        body = ("<article><p>" + "正文内容很丰富。" * 40 + "</p>"
                "<table><tr><th>模型</th><th>VQA</th></tr>"
                "<tr><td>jina-vlm</td><td>72.3</td></tr></table></article>")
        md = ft.extract_article_markdown("<html><body>" + body + "</body></html>",
                                         "https://x/y")["markdown"]
        self.assertIn("| 模型 | VQA |", md)
        self.assertIn("| --- | --- |", md)
        self.assertIn("| jina-vlm | 72.3 |", md)

    # --- 公式排版（KaTeX / MathML）：逐字 span 不该被拆成「一个字一段」----------
    # 实测根因：`_blocks` 对「只含行内元素的容器」继续下钻，把每个文本子节点当独立块，
    # 于是 poolside/modular/minimax 的公式在语料里变成 212/285/389 个单字符行。

    BS = chr(92)          # 反斜杠自己拼，别让编辑工具吃掉

    def _katex(self, tex, glyphs):
        """一个 KaTeX 显示公式的 DOM：MathML(带 TeX 源) + aria-hidden 的逐字 HTML。"""
        spans = "".join('<span class="mord mathnormal">%s</span>' % g for g in glyphs)
        return ('<span class="katex-display"><span class="katex">'
                '<span class="katex-mathml"><math>'
                '<semantics><mrow>%s</mrow>'
                '<annotation encoding="application/x-tex">%s</annotation></semantics>'
                '</math></span>'
                '<span class="katex-html" aria-hidden="true"><span class="base">%s</span></span>'
                '</span></span>') % (spans, tex, spans)

    def _page(self, middle):
        prose = "<p>" + "这段正文用来把密度撑起来，确保主块判定选中它。" * 6 + "</p>"
        # 外面套一层 <main>：真实页面就是 main 包 article，主块选中 main 时，
        # 「子树里有 math 就算公式容器」会把整篇正文当成一个公式吃掉（实测犯过）
        html = ("<html><body><main><article><h1>公式与正文</h1>" + prose + middle + prose
                + "</article></main></body></html>")
        return ft.extract_article_markdown(html, "https://x.test/p")["markdown"]

    def _prose_survives(self, md):
        self.assertEqual(sum(1 for l in md.split("\n") if l.startswith("这段正文")), 2,
                         "公式两侧的正文要各自成段（整篇塌成一行就是判据吃正文）")
        self.assertIn("# 公式与正文", md)

    def test_display_math_is_one_tex_line_not_glyph_per_line(self):
        md = self._page(self._katex("V_{%sell}" % self.BS, "Vl"))
        self._prose_survives(md)
        self.assertIn("$V_{%sell}$" % self.BS, md, "TeX 源要成为公式表示")
        self.assertEqual([l for l in md.split("\n") if len(l.strip()) == 1], [],
                         "一个字一行的碎片必须消失")
        self.assertEqual(md.count("V_{"), 1, "同一公式只能留一份")
        self.assertNotIn(">V<", md)

    def test_inline_math_stays_inside_its_sentence(self):
        md = self._page('<p>其中 %s 表示第 3 层的激活值，句子不该被劈开。</p>'
                        % self._katex("a_{%si}" % self.BS, "ai"))
        self._prose_survives(md)
        line = [l for l in md.split("\n") if "表示第" in l]
        self.assertEqual(len(line), 1, "行内公式要和句子在同一行")
        self.assertIn("其中 $a_{%si}$ 表示" % self.BS, line[0])

    def test_mathml_without_tex_source_keeps_one_line_not_one_glyph(self):
        # 兜底档：拿不到 TeX 源时，退化成「整块一行文本」，宁可少语义也不制造碎片
        md = self._page('<div class="formula"><math><mrow><mi>Q</mi><mi>K</mi>'
                        '<mo>=</mo></mrow></math></div>')
        self._prose_survives(md)
        self.assertEqual([l for l in md.split("\n") if len(l.strip()) == 1], [],
                         "没有 TeX 源也要收成一行")
        self.assertIn("QK=", md.replace(" ", ""))

    def test_plain_inline_spans_still_join_into_one_paragraph(self):
        # 诱饵：普通行内 span（不是公式）本来就该是一行，改动不许把它拆成多块
        md = self._page('<p>品牌 <span class="x">OpenAI</span> 与 <span class="y">Anthropic</span>'
                        ' 的差别在于本句的长度与结构。</p>')
        self.assertIn("品牌 OpenAI 与 Anthropic 的差别在于本句的长度与结构。", md)

    def test_per_char_span_soup_without_math_also_collapses(self):
        # 「纯行内容器收成一行」这条闸的独立证人：不带 <math> 的逐字排版
        # （打字机/分字动画），去掉这道闸就退回一个字一段
        spans = "".join('<span class="ch">%s</span>' % c for c in "Bingo")
        md = self._page('<div class="anim">%s</div>' % spans)
        self._prose_survives(md)
        self.assertIn("Bingo", md)
        self.assertEqual([l for l in md.split("\n") if len(l.strip()) == 1], [],
                         "逐字 span 不该各成一段")

    def test_sibling_div_paragraphs_stay_separate(self):
        # 反向诱饵：容器里真有块级子元素时不许整块并成一行——「收成一行」判据放宽
        # 过头（什么都算行内）就会把两段独立段落粘成一段
        long1 = "第一段讲的是激活值卸载的判定条件，长度要够长才算一段真正文。" * 3
        long2 = "第二段讲的是 C2C 带宽实测出来的结论，同样要够长才算一段真正文。" * 3
        md = self._page('<div><div>%s</div><div>%s</div></div>' % (long1, long2))
        self.assertIn(long1, md.split("\n"))
        self.assertIn(long2, md.split("\n"))
        self.assertNotIn(long1 + long2, md, "两段不许粘成一行")


class TestFulltextLang(unittest.TestCase):
    """源语言判定与「中文原生页不进 .en.md」的重分类。"""

    ZH_HTML = ("<article><h1>通义千问发布新版</h1><p>" + "这是一段中文正文内容。" * 40
               + "</p></article>")
    EN_HTML = ("<article><h1>New Release</h1><p>" + "This is English body text. " * 40
               + "</p></article>")

    def test_captured_stays_put_when_the_body_did_not_change(self):
        """正文逐字没变就**别动 `captured`**。

        回归：`captured` 记的是「这篇正文是哪天抓到的」。重抓一遍拿到相同内容却把
        日期改成今天，信息量是零，却让每次 `--retry-unreadable` 都产出一批只差一行的
        无意义改动（实测 moonshot / siliconflow / streamlake 三家 62 个文件只动了这个
        字段），把真改动淹没在噪声里。空正文的墓碑文件尤其如此。
        """
        rows = [{"vendor": "aliyun_qwen", "url": "https://x/p", "title": "T", "date": "",
                 "original_title": "T"}]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bodies = {}
            # 第一轮：抓出正文，captured 落在当天
            ft.fetch_bodies(root, rows, bodies, fetch=lambda u: (self.EN_HTML, True, 200, u),
                            today="2026-10-01")
            e = bodies[ft.bodies_key("aliyun_qwen", "https://x/p")]
            self.assertEqual(e["captured"], "2026-10-01")
            body_sha = e["body_sha"]

            # 第二轮：同样的内容、换了「今天」，captured 不许跟着跳
            ft.fetch_bodies(root, rows, bodies, fetch=lambda u: (self.EN_HTML, True, 200, u),
                            today="2026-10-10", only_missing=False)
            e2 = bodies[ft.bodies_key("aliyun_qwen", "https://x/p")]
            self.assertEqual(e2["captured"], "2026-10-01", "内容没变却改了 captured")
            self.assertEqual(e2["body_sha"], body_sha)
            fm, _ = ft.read_body_doc(root / e2["en_path"])
            self.assertEqual(fm.get("captured"), "2026-10-01", "frontmatter 也要一致")

            # 第三轮：正文真的变了，captured 才更新
            changed = ("<article><h1>New Release</h1><p>" + "Body text changed here. " * 40
                       + "</p></article>")
            ft.fetch_bodies(root, rows, bodies, fetch=lambda u: (changed, True, 200, u),
                            today="2026-10-10", only_missing=False)
            self.assertEqual(bodies[ft.bodies_key("aliyun_qwen", "https://x/p")]["captured"],
                             "2026-10-10", "内容变了，captured 必须更新")

    def test_detect_source_lang(self):
        self.assertEqual(ft.detect_source_lang(
            ft.extract_article_markdown(self.ZH_HTML, "https://x/p")["markdown"]), "zh")
        self.assertEqual(ft.detect_source_lang(
            ft.extract_article_markdown(self.EN_HTML, "https://x/p")["markdown"]), "en")

    def test_fetch_chinese_native_goes_to_zh_not_en(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "aliyun_qwen", "url": "https://x/p", "title": "T", "date": "",
                     "original_title": "T"}]
            bodies = {}

            def fetch(u):
                return (self.ZH_HTML, True, 200, "https://x/p")
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-05")
            e = bodies[ft.bodies_key("aliyun_qwen", "https://x/p")]
            self.assertEqual(e["src_lang"], "zh")
            self.assertEqual(e["zh_status"], "translated")
            self.assertEqual(e["translator"], "native")
            self.assertEqual(e["en_status"], "")
            self.assertTrue((Path(d) / e["zh_path"]).exists())
            self.assertFalse((Path(d) / "docs/articles/aliyun_qwen" / (e["slug"] + ".en.md")).exists())
            self.assertEqual(ft.pending_translation_keys(bodies), [])

    def test_chinese_changelog_slice_inherits_the_pages_language(self):
        """单页变更日志的一条正文以整页语言为准，别让模型名把中文切片判成英文源。

        Gemini 那条弃用公告整段都是 `deep-research-pro-preview-12-2025` 这类模型名：
        778 字里 425 个拉丁字符、CJK 只占 18%，单看切片过不了 0.4 的中文阈值。若照旧判成
        英文源，已经是中文的正文会被存成 `.en.md` 并排进待译队列，让 CI 再机翻一遍。
        """
        page = ("# 版本说明\n\n本页面记录了 Gemini API 的更新。\n\n"
                "## 2026 年 10 月 8 日\n\n"
                "- **Gemini 3.7 Flash 弃用**：`gemini-3.7-flash` 已弃用并由 "
                "`gemini-3.8-flash` 取代，所有请求会自动路由到新模型上，无需改动。\n\n"
                "- **Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用**："
                "`deep-research-pro-preview-12-2025` 智能体已弃用，并将于 **2026 年 10 月 23 日**"
                "关停。请将 `interactions.create` 请求中的 `agent` 参数从 "
                "`deep-research-pro-preview-12-2025` 迁移到 `deep-research-preview-04-2026`，"
                "或迁移到 `deep-research-max-preview-04-2026` 以获得最大全面性。\n\n"
                "## 2026 年 10 月 6 日\n\n"
                "- **Gemini Nano Banana 2.1 正式版 (GA)**：发布了最新的高效率图片生成和"
                "对话式智能修图模型，可用于生产环境。该版本在主体一致性上有明显提升，"
                "并支持更高的分辨率输出与更自然的指令跟随能力。\n\n"
                "- **弃用公告**：`gemini-3.1-flash-image` 已被弃用，迁移到 "
                "`gemini-nano-banana-2.1`。请注意在迁移后调整请求中的模型名称。\n")
        cut = ft._slice_anchor_section(
            page, "10-08-2026-2", "Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用",
            ["Gemini 3.7 Flash 弃用"], "2026-10-08")
        self.assertIn("关停", cut)
        self.assertEqual(ft.detect_source_lang(page), "zh")
        self.assertNotEqual(ft.detect_source_lang(cut), "zh",
                            "这条切片单看确实判不出中文（回归的前提，别把测试改松了）")
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "google_gemini",
                     "url": "https://ai.google.dev/gemini-api/docs/changelog?hl=zh-cn#10-08-2026-2",
                     "title": "Deep Research 智能体 `deep-research-pro-preview-12-2025` 弃用",
                     "date": "2026-10-08", "original_title": ""}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u: (page, True, 200, u), today="2026-10-10")
            e = bodies[ft.bodies_key("google_gemini", rows[0]["url"])]
            self.assertEqual(e["src_lang"], "zh")
            self.assertEqual(e["translator"], "native")
            self.assertEqual(e["en_status"], "", "中文原生不该留英文侧")
            self.assertEqual(ft.pending_translation_keys(bodies), [], "中文原生不进待译队列")

    def test_reclassify_moves_cached_chinese_out_of_en(self):
        with tempfile.TemporaryDirectory() as d:
            slug = "aaaa0000bbbb"
            (Path(d) / "docs/articles/aliyun_qwen").mkdir(parents=True)
            zh_md = "这是一段中文正文内容。" * 40
            ft.write_body_doc(Path(d) / f"docs/articles/aliyun_qwen/{slug}.en.md",
                              {"vendor": "aliyun_qwen", "url": "https://x/p", "title": "T",
                               "status": "ok"}, zh_md)
            bodies = {f"aliyun_qwen\thttps://x/p": {"slug": slug,
                "en_path": f"docs/articles/aliyun_qwen/{slug}.en.md", "en_status": "ok",
                "zh_path": "", "zh_status": "", "translator": "", "title": "T", "date": "",
                "captured": "", "src_lang": ""}}
            self.assertEqual(ft.reclassify_bodies(Path(d), bodies), 1)
            e = bodies["aliyun_qwen\thttps://x/p"]
            self.assertEqual(e["src_lang"], "zh")
            self.assertEqual(e["zh_status"], "translated")
            self.assertFalse((Path(d) / "docs/articles/aliyun_qwen" / (slug + ".en.md")).exists())
            self.assertTrue((Path(d) / e["zh_path"]).exists())
            self.assertEqual(ft.reclassify_bodies(Path(d), bodies), 0)   # 幂等
            self.assertEqual(ft.validate_bodies(Path(d), bodies), [])

    def test_reclassify_leaves_english(self):
        with tempfile.TemporaryDirectory() as d:
            slug = "cccc1111dddd"
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            ft.write_body_doc(Path(d) / f"docs/articles/openai/{slug}.en.md",
                              {"vendor": "openai", "url": "https://x/p", "status": "ok"},
                              "English body " * 40)
            bodies = {f"openai\thttps://x/p": {"slug": slug,
                "en_path": f"docs/articles/openai/{slug}.en.md", "en_status": "ok", "src_lang": "",
                "zh_path": "", "zh_status": "", "translator": "", "title": "T", "date": "",
                "captured": ""}}
            self.assertEqual(ft.reclassify_bodies(Path(d), bodies), 1)   # 补 src_lang=en
            self.assertEqual(bodies["openai\thttps://x/p"]["src_lang"], "en")
            self.assertTrue((Path(d) / f"docs/articles/openai/{slug}.en.md").exists())


class TestFulltextIndexPage(unittest.TestCase):
    """链接目录页（blog index）判定 + 抓取时排除，不占待译队列。"""

    INDEX_MD = "\n".join(
        f"- [→ Post title number {i} with a fairly long descriptive sentence about the topic]({{url}}{i})"
        for i in range(30)).replace("{url}", "https://poolside.ai/blog/")
    ARTICLE_MD = ("Some intro paragraph of real prose that carries the argument. " * 6 +
                  " See [a link](https://x/y) inline, then " + "many more words of body text. " * 20)

    def test_detect_index_page(self):
        self.assertTrue(ft.detect_index_page(self.INDEX_MD))

    def test_real_article_not_flagged(self):
        self.assertFalse(ft.detect_index_page(self.ARTICLE_MD))

    def test_short_body_not_flagged(self):
        self.assertFalse(ft.detect_index_page("[a](u) [b](u) [c](u)"))  # < 200 字符

    def test_fetch_marks_index_page_empty_and_unqueued(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "poolside", "url": "https://x/blog", "title": "T", "date": "",
                     "original_title": "T"}]
            bodies = {}
            html = "<html><body><ul>" + "".join(
                f"<li><a href='https://x/blog/{i}'>Post {i} with a long descriptive sentence here</a></li>"
                for i in range(40)) + "</ul></body></html>"

            def fetch(u):
                return (html, True, 200, "https://x/blog")
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-05")
            e = bodies[ft.bodies_key("poolside", "https://x/blog")]
            self.assertEqual(e["en_status"], "index_page")
            _fm, body = ft.read_body_doc(Path(d) / e["en_path"])
            self.assertEqual(body.strip(), "")
            self.assertEqual(ft.pending_translation_keys(bodies), [])
            self.assertEqual(ft.validate_bodies(Path(d), bodies), [])


class TestRssDualFeeds(unittest.TestCase):
    """双语 feed 发射（R1b）：中/英各一，guid 用 ?li=1 后缀区分，native 中文源
    在英文 feed 里整体跳过；单厂商源受 RSS_VENDOR_LIMIT 约束。"""

    BASE = "https://example.test/feeds"

    def _intel(self, vid: str, brand: str, n: int, title_prefix: str = "Post") -> crawler_llm_intel.VendorIntel:
        v = crawler_llm_intel.VendorIntel(vendor_id=vid, brand=brand, homepage="", products=[])
        v.all_news_articles = [
            crawler_llm_intel.Article(
                title=f"{title_prefix} {i}",
                url=f"https://{vid}.test/blog/{i}",
                date=f"2026-01-{i:02d}",
            )
            for i in range(1, n + 1)
        ]
        return v

    def _write_bodies(self, feeds_dir: Path, entries: dict) -> None:
        """entries: {(vendor, url, en_status)}；构造 bodies.json + 空 .en.md 文件。"""
        bodies = {}
        for vendor, url, en_status in entries:
            key = ft.bodies_key(vendor, url)
            slug = ft.url_hash(url)
            en_rel = f"docs/articles/{vendor}/{slug}.en.md"
            en_path = feeds_dir.parent / en_rel
            en_path.parent.mkdir(parents=True, exist_ok=True)
            fm = {"vendor": vendor, "title": "x", "url": ft.normalize_url(url),
                  "status": en_status, "lang": "en"}
            ft.write_body_doc(en_path, fm, "body" if en_status == "ok" else "")
            bodies[key] = {"slug": slug, "en_path": en_rel, "en_status": en_status,
                           "zh_path": "", "zh_status": "", "translator": "",
                           "title": "", "date": "", "captured": "",
                           "body_sha": "", "src_lang": "en" if en_status == "ok" else ""}
        ft.save_bodies(feeds_dir / "bodies.json", bodies)

    def test_dual_feed_files_emitted(self):
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            self._write_bodies(feeds, [("openai", "https://openai.test/blog/1", "ok")])
            crawler_llm_intel.write_rss_feeds(feeds, [self._intel("openai", "OpenAI", 3)], self.BASE, lang_table={"openai.test": "en"})
            self.assertTrue((feeds / "llm-news-all.xml").exists())
            self.assertTrue((feeds / "llm-news-all.en.xml").exists())
            self.assertTrue((feeds / "llm-news-openai.xml").exists())
            self.assertTrue((feeds / "llm-news-openai.en.xml").exists())

    def test_english_feed_guid_has_li_suffix(self):
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            url = "https://openai.test/blog/1"
            self._write_bodies(feeds, [("openai", url, "ok")])
            crawler_llm_intel.write_rss_feeds(feeds, [self._intel("openai", "OpenAI", 1)], self.BASE, lang_table={"openai.test": "en"})
            zh = (feeds / "llm-news-openai.xml").read_text(encoding="utf-8")
            en = (feeds / "llm-news-openai.en.xml").read_text(encoding="utf-8")
            # 硬编码 ?li=1 而非引用常量，否则改坏常量测试一起漂——真正的不变量是
            # "中英 guid 必须不同、英文带 query 后缀"
            self.assertIn(f'<guid isPermaLink="true">{url}</guid>', zh)
            self.assertIn(f'<guid isPermaLink="true">{url}?li=1</guid>', en)
            # <link> 两边都保持原 URL，不带后缀
            self.assertIn(f"<link>{url}</link>", en)
            self.assertIn(f"<link>{url}</link>", zh)

    def test_native_chinese_source_skipped_in_en_feed(self):
        """源声明为中文（或未声明）→ 英文镜像里整体不出现。

        千问是中文源：`lang: zh` 写在源上，不靠 `en_status` 或标题里有没有拉丁字母。
        """
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            v = self._intel("aliyun_qwen", "通义千问", 2, title_prefix="通义千问更新")
            # 中文原生标题（无拉丁字母）→ _english_eligible 回退判据也排除
            self._write_bodies(feeds, [
                ("aliyun_qwen", "https://aliyun_qwen.test/blog/1", ""),
                ("aliyun_qwen", "https://aliyun_qwen.test/blog/2", ""),
            ])
            crawler_llm_intel.write_rss_feeds(feeds, [v], self.BASE)
            self.assertTrue((feeds / "llm-news-aliyun_qwen.xml").exists(),
                            "中文 feed 仍要出")
            self.assertFalse((feeds / "llm-news-aliyun_qwen.en.xml").exists(),
                             "该厂商全无英文正文，不出 .en.xml")

    def test_vendor_limit_applied(self):
        """单厂商流截到 RSS_VENDOR_LIMIT 条；合并流截 merged_limit。"""
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            entries = [("v", f"https://v.test/blog/{i}", "ok") for i in range(1, 25)]
            self._write_bodies(feeds, entries)
            crawler_llm_intel.write_rss_feeds(
                feeds, [self._intel("v", "V", 24)], self.BASE,
                merged_limit=100, vendor_limit=10, lang_table={"v.test": "en"})
            zh = (feeds / "llm-news-v.xml").read_text(encoding="utf-8")
            en = (feeds / "llm-news-v.en.xml").read_text(encoding="utf-8")
            self.assertEqual(zh.count("<item>"), 10)
            self.assertEqual(en.count("<item>"), 10)

    def test_english_feed_body_absent_when_fetch_failed(self):
        """源声明是英文 → 条目照进英文镜像；但抓不到正文的那条**不许带正文**。

        改前的判据是「en_status 不是 ok 就不进英文 feed」，可那量的是我们的抓取
        状态、不是源的语言：整页复制被判成 index_page 时，条目会凭空从订阅者的镜像里
        消失。现在镜像成员由源声明决定，正文有没有由语料决定，两件事分开。
        """
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            url_ok = "https://v.test/blog/1"
            url_bad = "https://v.test/blog/2"
            self._write_bodies(feeds, [
                ("v", url_ok, "ok"),
                ("v", url_bad, "fetch_failed"),
            ])
            v = self._intel("v", "V", 2)
            crawler_llm_intel.write_rss_feeds(feeds, [v], self.BASE, lang_table={"v.test": "en"})
            en = (feeds / "llm-news-v.en.xml").read_text(encoding="utf-8")
            zh = (feeds / "llm-news-v.xml").read_text(encoding="utf-8")
            items = {i.split("<link>")[1].split("</link>")[0]: i
                     for i in en.split("<item>")[1:]}
            self.assertIn(url_ok, items)
            self.assertIn(url_bad, items, "英文源的条目不该因我们抓不到就消失")
            self.assertNotIn("<content:encoded>", items[url_bad],
                             "抓不到正文的条目只给标题与链接，不许编一段出来"
                             "（正文注入本身由 test_write_rss_feeds_injects_body 钉）")
            self.assertIn("blog/1", zh)
            self.assertIn("blog/2", zh)


class TestMdHtmlDualRun(unittest.TestCase):
    """md→html 的 Python 与 JS 实现必须产出**同一 tag 序列**（reader 抽屉与 RSS
    `content:encoded` 共用一份内容语义，两份源不能漂移，见 corpus spec §12.4）。

    结构等价而非字节等价：只比 `(tag, text)` 序列；忽略空白与属性顺序差异。
    """

    FIXTURES = [
        ("heading_para", "# Title\n\nHello world.\n"),
        ("bold_code_link", "See [docs](https://x.test/a) with **bold** and `code`.\n"),
        ("image", "![alt](https://x.test/p.png)\n"),
        # 协议白名单两侧必须同进同退：只有一边过滤就会在这里露出差异
        ("js_scheme_link", "[js](javascript:alert(1))\n"),
        ("js_scheme_img", "![x](javascript:alert(1))\n"),
        ("data_img_ok", "![x](data:image/png;base64,AAAA)\n"),
        ("relative_anchor_mailto", "[a](../b) [c](#d) [m](mailto:x@y.test)\n"),
        ("about_blank_label_kept", "[SearchBlox](about:blank) 占位链接\n"),
        ("list", "- a\n- b\n"),
        ("olist", "1. one\n2. two\n"),
        ("code", "```python\nprint(1)\n```\n"),
        ("table", "| Model | Score |\n|---|---|\n| A | 1 |\n"),
        ("blockquote", "> quoted\n"),
        ("raw_html_escaped", "Type `<div>` here.\n"),
    ]

    def _js_html(self, md: str) -> str:
        # 从 index.html 抠 <script id="fli-core">，eval 后调 mdToHtml；
        # 用 stdin 传 md 避免 shell 转义。node 不在时退回 skip。
        import subprocess, shutil
        if not shutil.which("node"):
            self.skipTest("node 不在 PATH")
        script = (
            "const fs=require('fs');"
            "const html=fs.readFileSync('docs/index.html','utf8');"
            "const m=html.match(/<script id=\"fli-core\">([\\s\\S]*?)<\\/script>/);"
            "if(!m){console.error('no fli-core');process.exit(2);}"
            "const FLI=new Function(m[1]+'\\n;return FLI;')();"
            "let s='';process.stdin.on('data',d=>s+=d);"
            "process.stdin.on('end',()=>{process.stdout.write(FLI.mdToHtml(s));});"
        )
        r = subprocess.run(["node", "-e", script], input=md.encode("utf-8"),
                           capture_output=True, cwd=str(Path(__file__).resolve().parent))
        if r.returncode != 0:
            self.fail(f"node 报错：{r.stderr.decode('utf-8', errors='replace')}")
        return r.stdout.decode("utf-8")

    @staticmethod
    def _tokens(html: str) -> list:
        """(tag, inner_text) 序列。attr 与空白差异忽略。"""
        import html as h_mod
        out = []
        i = 0
        while i < len(html):
            lt = html.find("<", i)
            if lt < 0:
                break
            gt = html.find(">", lt)
            if gt < 0:
                break
            tag_full = html[lt:gt + 1]
            m = re.match(r"</?\s*([a-zA-Z][a-zA-Z0-9]*)", tag_full)
            if m:
                tag = m.group(1).lower()
                closing = tag_full.startswith("</")
                selfclose = tag_full.endswith("/>") or tag in ("img", "br", "input", "hr")
                if not closing and not selfclose:
                    # 抓 inner text 直到匹配的下一个开/闭标签
                    close = html.find("<", gt + 1)
                    inner = html[gt + 1:close if close >= 0 else len(html)]
                    inner = re.sub(r"<[^>]+>", "", inner).strip()
                    out.append((tag, h_mod.unescape(inner)))
                else:
                    out.append((tag + ("/" if selfclose and not closing else ""), ""))
            i = gt + 1
        return out

    def test_nested_example_survives_extraction_and_both_renderers(self):
        sample = "```sh\n  echo ok\n```"
        following = "This paragraph follows the example. " * 8
        page = f"<article><pre>{sample}</pre><p>{following}</p></article>"
        ex = ft.extract_article_markdown(page, "https://huggingface.co/blog/example")
        self.assertEqual(ex["reason"], "")
        self.assertEqual(ex["markdown"], f"````\n{sample}\n````\n\n{following.strip()}")
        for render in (crawler_llm_intel._md_to_html, self._js_html):
            with self.subTest(render=render.__name__):
                self.assertEqual(render(ex["markdown"]),
                                 f"<pre><code>{sample}</code></pre>\n<p>{following.strip()}</p>")

    def test_python_and_js_agree(self):
        import crawler_llm_intel as c
        for name, md in self.FIXTURES:
            with self.subTest(name):
                py = c._md_to_html(md)
                js = self._js_html(md)
                self.assertEqual(self._tokens(py), self._tokens(js),
                                 f"Python/JS tag sequence 不一致\npy={py!r}\njs={js!r}")

    FENCE_INFO_CASES = (
        ("  Python  ", "language-Python"),
        ("c++", "language-c++"),
        ("c#", "language-c#"),
        ("objective-c", "language-objective-c"),
        ("", ""),
        ("python sample.py", ""),
        ('"python"', ""),
        ("python {linenos=true}", ""),
        ("示例", ""),
    )
    FENCE_BODY = '\tprint("<tag> & value")  \n\n    中文示例'

    def test_fence_info_only_renders_a_simple_language_class(self):
        from xml.etree import ElementTree as ET

        for engine, render in (("rss", crawler_llm_intel._md_to_html),
                               ("reader", self._js_html)):
            for info, language_class in self.FENCE_INFO_CASES:
                with self.subTest(engine=engine, info=info):
                    md = f"```{info}\n{self.FENCE_BODY}\n```"
                    block = ET.fromstring(render(md))
                    self.assertEqual(block.tag, "pre")
                    self.assertEqual(block.attrib, {})
                    self.assertEqual([child.tag for child in block], ["code"])
                    code = block[0]
                    self.assertEqual(code.attrib, {"class": language_class} if language_class else {})
                    self.assertEqual(len(code), 0)
                    self.assertEqual(code.text, self.FENCE_BODY)


class TestIndexHasSlug(unittest.TestCase):
    """articles.json 每行末尾加 slug（reader 抽屉拼 md 路径的数据前置，见 corpus spec §12）。

    守卫的是：字段名列表含 slug、readable 与 langs；每行 row[5] == fulltext.url_hash(row[1])；
    row[6]/row[7] 各只取自己的那组值（且同源于一次磁盘探测）。
    变异：把 crawler 里 url_hash 换成硬编码 "deadbeef0000"、删掉某一列，或让
    readable 与 langs 走两次不同的探测，本类断言变红。
    """

    def _intel(self, n=3):
        v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
        v.all_news_articles = [
            crawler_llm_intel.Article(
                title=f"post {i}", zh_title=f"文章 {i}",
                url=f"https://v.test/blog/{i}", date=f"2026-01-{i:02d}")
            for i in range(1, n + 1)
        ]
        return v

    def test_articles_json_has_slug_column(self):
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            crawler_llm_intel.write_rss_feeds(feeds, [self._intel(3)], "")
            data = json.loads((feeds / "articles.json").read_text(encoding="utf-8"))
            self.assertEqual(
                data["fields"],
                ["title", "url", "vendor", "date", "original_title", "slug",
                 "readable", "langs", "link"])
            for row in data["articles"]:
                self.assertEqual(len(row), 9)
                # row[1]=url, row[5]=slug；slug 由 fulltext.url_hash 决定
                self.assertEqual(row[5], ft.url_hash(row[1]),
                                 "slug 必须等于 fulltext.url_hash(url)，与 bodies.json 里的 slug 一致")
                self.assertRegex(row[5], r"^[0-9a-f]{12}$")
                # row[6]=readable 三态：磁盘有正文 '1' / 已判定抓不到 '0' / 还没轮到 ''
                self.assertIn(row[6], ("", "0", "1"),
                              "readable 只允许三态，页面按位置取这一列决定「读全文」按钮")
                # row[7]=langs：盘上有哪门语言的正文。'' = 建索引时还没有（正文晚索引
                # 一步落盘），页面据此退回网络探测，不许据此禁用页签。
                self.assertIn(row[7], ("", "zh", "en", "both"),
                              "langs 只允许这四值，页面按 langFlags 认这三种 + ''")
                self.assertEqual(row[6] == "1", row[7] != "",
                                 "readable 与 langs 必须同源于一次磁盘探测：'1'  ⟺ 至少一门有正文")

    def test_slug_survives_prev_index_without_slug(self):
        """上一版 articles.json 是 5 字段（无 slug），load_original_titles 只按
        字段名读 original_title，不受列数变化的影响。"""
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir(parents=True)
            (feeds / "articles.json").write_text(json.dumps({
                "fields": ["title", "url", "vendor", "date", "original_title"],
                "count": 1,
                "articles": [["中文标题", "https://a.test/x", "v", "2026-01-01",
                              "English Headline"]],
            }, ensure_ascii=False), encoding="utf-8")
            out = crawler_llm_intel.load_original_titles(feeds / "articles.json")
            self.assertEqual(out[("v", "https://a.test/x")], "English Headline")


class TestRssSizeCapDegrade(unittest.TestCase):
    """R3：合并流产物超 RSS_SOFT_CAP 自动降级为首段摘要 + 回源链接。"""

    def test_summarize_short_passthrough(self):
        html = "<p>short</p>"
        self.assertEqual(crawler_llm_intel._summarize_html(html, "https://x.test/a"), html)

    def test_summarize_truncates_and_adds_link(self):
        html = "<p>" + ("x" * 800) + "</p>"
        out = crawler_llm_intel._summarize_html(html, "https://x.test/a", limit=200)
        self.assertLess(len(out), 400)
        self.assertIn("<a href=\"https://x.test/a\">", out)
        self.assertIn("阅读完整文章", out)

    def test_summarize_does_not_split_open_tag(self):
        # 截半路 <a href="... 未闭合 → 尾段丢弃
        html = "<p>hi</p><a href=\"https://x.test/a\">link</a>"
        out = crawler_llm_intel._summarize_html(html, "https://x.test/a", limit=15)
        # 15 字大概到 `<p>hi</p><a href=` 附近，末尾的半个 `<a href=` 要剥掉
        self.assertFalse(out.rstrip().endswith("<a"))
        self.assertNotIn("<a href=", out.split("<a href=\"https://x.test/a\">阅读完整文章")[0])

    def test_merged_feed_degrades_over_cap(self):
        """注入超大正文，write_rss_feeds 走降级路径：产物含"降级"字样 + 摘要 + 回源链接。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            feeds = root / "docs" / "feeds"
            feeds.mkdir(parents=True)
            old_cap = crawler_llm_intel.RSS_SOFT_CAP
            try:
                crawler_llm_intel.RSS_SOFT_CAP = 2000  # 极小阈值触发降级
                bodies = {}
                v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V",
                                                  homepage="", products=[])
                arts = []
                for i in range(1, 5):
                    url = f"https://v.test/blog/{i}"
                    slug = ft.url_hash(url)
                    rel = f"docs/articles/v/{slug}.md"
                    (root / "docs/articles/v").mkdir(parents=True, exist_ok=True)
                    ft.write_body_doc(root / rel,
                                      {"vendor": "v", "title": f"post {i}",
                                       "url": url, "lang": "zh", "status": "translated"},
                                      "x" * 3000)
                    bodies[ft.bodies_key("v", url)] = {
                        "slug": slug, "en_path": "", "zh_path": rel,
                        "en_status": "", "zh_status": "translated",
                        "translator": "native", "title": "", "date": "",
                        "captured": "", "body_sha": "", "src_lang": "zh"}
                    arts.append(crawler_llm_intel.Article(
                        title=f"post {i}", url=url, date=f"2026-01-0{i}",
                        zh_title=f"文章 {i}"))
                v.all_news_articles = arts
                ft.save_bodies(feeds / "bodies.json", bodies)
                crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds",
                                                  merged_limit=100)
                text = (feeds / "llm-news-all.xml").read_text(encoding="utf-8")
                self.assertIn("正文降级为首段摘要", text)
                self.assertIn("阅读完整文章", text)
                # 4 条 * 3000 字 ≈ 12 KB >> 2 KB 阈值 → 应真的降级
                self.assertLess(len(text.encode("utf-8")), 6000)
            finally:
                crawler_llm_intel.RSS_SOFT_CAP = old_cap

    def _emit_vendor_feed(self, root, feeds, n_articles, body_size, cap):
        """给单厂商 v 造 n_articles 篇、每篇 body_size 字的中文正文，跑 write_rss_feeds，
        返回 (单厂商流文本, 合并流文本)。cap 用于触发/不触发降级。"""
        old_cap = crawler_llm_intel.RSS_SOFT_CAP
        try:
            crawler_llm_intel.RSS_SOFT_CAP = cap
            bodies = {}
            v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
            arts = []
            (root / "docs/articles/v").mkdir(parents=True, exist_ok=True)
            for i in range(1, n_articles + 1):
                url = f"https://v.test/blog/{i}"
                slug = ft.url_hash(url)
                rel = f"docs/articles/v/{slug}.md"
                ft.write_body_doc(root / rel,
                                  {"vendor": "v", "title": f"post {i}", "url": url,
                                   "lang": "zh", "status": "translated"}, "正文" * body_size)
                bodies[ft.bodies_key("v", url)] = {
                    "slug": slug, "en_path": "", "zh_path": rel, "en_status": "",
                    "zh_status": "translated", "translator": "native", "title": "",
                    "date": "", "captured": "", "body_sha": "", "src_lang": "zh"}
                arts.append(crawler_llm_intel.Article(
                    title=f"post {i}", url=url, date=f"2026-01-{i:02d}", zh_title=f"文章 {i}"))
            v.all_news_articles = arts
            ft.save_bodies(feeds / "bodies.json", bodies)
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds",
                                              merged_limit=100, vendor_limit=50)
            return ((feeds / "llm-news-v.xml").read_text(encoding="utf-8"),
                    (feeds / "llm-news-all.xml").read_text(encoding="utf-8"))
        finally:
            crawler_llm_intel.RSS_SOFT_CAP = old_cap

    def test_vendor_feed_degrades_over_cap(self):
        """新行为：单厂商流超 RSS_SOFT_CAP 也降级（旧版写死「单厂商不降级」→ 大厂商流长到 MB 订不动）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); feeds = root / "docs" / "feeds"; feeds.mkdir(parents=True)
            vtext, _ = self._emit_vendor_feed(root, feeds, n_articles=20, body_size=800, cap=5000)
            self.assertIn("正文降级为首段摘要", vtext, "超大单厂商流必须降级")
            self.assertIn("阅读完整文章", vtext)

    def test_small_vendor_feed_keeps_full_text(self):
        """反向：小单厂商流不越线 → 保留全文，不降级（全文体验仍在，只是不塞爆合并流）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); feeds = root / "docs" / "feeds"; feeds.mkdir(parents=True)
            vtext, _ = self._emit_vendor_feed(root, feeds, n_articles=2, body_size=10, cap=500000)
            self.assertNotIn("正文降级为首段摘要", vtext)
            self.assertIn("<content:encoded>", vtext, "小流仍带全文 content")


class TestRssContentEncoded(unittest.TestCase):
    """R2：md→html helper + content:encoded 注入。

    - _md_to_html 覆盖 ATX 标题 / 段落 / 有序 / 无序 / 代码栅栏 / 表格 /
      链接 / 图片 / 粗体 / 斜体 / inline code
    - 危险标签 <script>/<iframe>/<style> 一律剥除
    - _rss_cdata 处理内部 `]]>` 拆分
    - write_rss_feeds 从 bodies.json 定位 .md/.en.md → 塞 content:encoded；
      文件缺失或正文为空则不塞该字段
    """

    def test_md_heading_para_list_code(self):
        md = "# Title\n\nHello **world**, meet `code`.\n\n- a\n- b\n\n1. one\n2. two\n\n```\nprint(1)\n```\n"
        html = crawler_llm_intel._md_to_html(md)
        self.assertIn("<h1>Title</h1>", html)
        self.assertIn("<strong>world</strong>", html)
        self.assertIn("<code>code</code>", html)
        self.assertIn("<ul><li>a</li><li>b</li></ul>", html)
        self.assertIn("<ol><li>one</li><li>two</li></ol>", html)
        self.assertIn("<pre><code>print(1)</code></pre>", html)

    def test_md_table(self):
        md = "| Model | Score |\n|---|---|\n| A | 1 |\n| B | 2 |\n"
        html = crawler_llm_intel._md_to_html(md)
        self.assertIn("<thead>", html)
        self.assertIn("<th>Model</th>", html)
        self.assertIn("<td>A</td>", html)
        self.assertEqual(html.count("<tr>"), 3)

    def test_md_link_image(self):
        md = "See [docs](https://x.test/a) and ![alt](https://x.test/p.png).\n"
        html = crawler_llm_intel._md_to_html(md)
        self.assertIn('<a href="https://x.test/a">docs</a>', html)
        self.assertIn('<img src="https://x.test/p.png" alt="alt">', html)

    def test_md_url_scheme_allowlist(self):
        """可执行协议不许进 href/src：语料是不可信第三方 HTML。

        实测 Hugging Face 社区评论里有人专门丢 XSS 探针，而 `[x](javascript:...)`
        一旦套成 `<a href="javascript:...">` 就是点击即执行的存储型 XSS。
        """
        md = ("[js](javascript:alert(1)) [JS](JaVaScRiPt:alert(1)) "
              "[v](vbscript:msgbox(1)) [d](data:text/html,<b>hi</b>)\n")
        html = crawler_llm_intel._md_to_html(md)
        for bad in ("javascript:", "JaVaScRiPt:", "vbscript:", "data:text/html"):
            self.assertNotIn(f'href="{bad}', html, html)
        self.assertNotIn("<a ", html, "整行都非白名单 → 一个链接都不该套出来")
        # 丢的是链接形态不是内容：显示文字照留。（尾部那个 `)` 是这个极简渲染器
        # 对「目标串里带括号」的一贯形态，与白名单无关，两侧同形）
        self.assertEqual(html.strip(), "<p>js) JS) v) d</p>")

        self.assertNotIn("<img", crawler_llm_intel._md_to_html("![x](javascript:alert(1))\n"))
        img = crawler_llm_intel._md_to_html("![封面图](javascript:alert)\n")
        self.assertEqual(img.strip(), "<p>封面图</p>", "渲染不出来的图退化成 alt")
        # `data:image/...` 是语料里真实存在的内联 logo（实测 8 处），img 侧放行
        ok = crawler_llm_intel._md_to_html("![x](data:image/png;base64,AAAA)\n")
        self.assertIn('<img src="data:image/png;base64,AAAA"', ok)

        good = crawler_llm_intel._md_to_html(
            "[a](https://x.test/a) [b](http://x.test/b) [m](mailto:a@x.test) "
            "[t](tel:+1) [r](../blog/post) [c](#section)\n")
        self.assertEqual(good.count("<a "), 6, good)

        # 语料实测：inception_labs 正文里有源站的 `about:blank` 占位链接
        # （真实链接是页面脚本填的）。它点不动，但显示文字是内容 → 只丢链接保文字。
        about = crawler_llm_intel._md_to_html("[SearchBlox](about:blank) 正在为企业提供搜索。\n")
        self.assertNotIn("<a ", about)
        self.assertIn("<p>SearchBlox 正在为企业提供搜索。</p>", about)

        # 语料实测行（HF 评论里的探针）：属性突破本来就不成立，现在也不该出标签
        payload = ('![](https://cdn-avatars.huggingface.co/v1/a"><img '
                   'src=x onerror=window.__av296=1>.png)\n')
        out = crawler_llm_intel._md_to_html(payload)
        self.assertNotIn("<img", out)
        self.assertIn("&quot;&gt;&lt;img", out)

    def test_md_strips_unsafe_tags(self):
        """语料正文里的 <script> 原文要**变成转义文本**（读者看见字面量、浏览器不当标签执行）。"""
        html = crawler_llm_intel._md_to_html("Type `<script>alert(1)</script>` in your config.\n")
        # 关键：不能出现**未转义**的 <script> 标签
        self.assertNotIn("<script>", html)
        # 转义后是字面量，浏览器不会当标签解析——alert(1) 作为文本无害
        self.assertIn("&lt;script&gt;", html)
        # 段落形态直接扔 raw HTML 也一样被 escape
        raw = "before\n\n<script>alert(1)</script>\n\nafter\n"
        out = crawler_llm_intel._md_to_html(raw)
        self.assertNotIn("<script>", out)

    def test_md_escapes_angle_brackets(self):
        # 正文里 "<div>" 不该被当标签解读
        html = crawler_llm_intel._md_to_html("Type `<div>` to open a container.\n")
        self.assertIn("&lt;div&gt;", html)
        self.assertNotIn("<div>", html)

    def test_rss_cdata_splits_embedded_close(self):
        wrapped = crawler_llm_intel._rss_cdata("abc]]>def")
        self.assertTrue(wrapped.startswith("<![CDATA["))
        self.assertTrue(wrapped.endswith("]]>"))
        # 内部 `]]>` 被拆成 `]]` + `]>` 转义
        self.assertIn("]]]]><![CDATA[>", wrapped)
        # 反过来拼接应还原字面量
        self.assertEqual(wrapped.replace("<![CDATA[", "").replace("]]>", "").replace("]]]]>", "]]"), "abc]]>def")

    def test_write_rss_feeds_injects_body(self):
        """给定 corpus 里真实一份 .en.md，write_rss_feeds 把它塞进 content:encoded。

        语料布局：feeds_dir = <root>/docs/feeds，正文 = <root>/docs/articles/<vendor>/<slug>.md。
        _body_html_for 从 entries 的相对路径 + feeds_dir.parent.parent 拼出绝对路径。
        """
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            feeds = root / "docs" / "feeds"
            feeds.mkdir(parents=True)
            url = "https://openai.test/blog/1"
            slug = ft.url_hash(url)
            zh_rel = f"docs/articles/openai/{slug}.md"
            en_rel = f"docs/articles/openai/{slug}.en.md"
            (root / "docs/articles/openai").mkdir(parents=True)
            ft.write_body_doc(root / en_rel,
                              {"vendor": "openai", "title": "Hello", "url": url,
                               "lang": "en", "status": "ok"},
                              "# Hello\n\nBody **world**.\n")
            ft.write_body_doc(root / zh_rel,
                              {"vendor": "openai", "title": "你好", "url": url,
                               "lang": "zh", "status": "translated"},
                              "# 你好\n\n正文 **世界**.\n")
            bodies = {ft.bodies_key("openai", url): {
                "slug": slug, "en_path": en_rel, "zh_path": zh_rel,
                "en_status": "ok", "zh_status": "translated",
                "translator": "agent", "title": "", "date": "", "captured": "",
                "body_sha": "", "src_lang": "en"}}
            ft.save_bodies(feeds / "bodies.json", bodies)
            v = crawler_llm_intel.VendorIntel(vendor_id="openai", brand="OpenAI",
                                              homepage="", products=[])
            v.all_news_articles = [crawler_llm_intel.Article(
                title="Hello", url=url, date="2026-01-01", zh_title="你好")]
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds", lang_table={"openai.test": "en", "x.test": "en"})
            zh_xml = (feeds / "llm-news-openai.xml").read_text(encoding="utf-8")
            en_xml = (feeds / "llm-news-openai.en.xml").read_text(encoding="utf-8")
            self.assertIn("<content:encoded>", zh_xml)
            self.assertIn("正文", zh_xml)
            self.assertIn("<strong>世界</strong>", zh_xml)
            self.assertIn("站内阅读", zh_xml, "feed 正文要能直接点进站内中文页")
            self.assertIn("lang=zh", zh_xml)
            self.assertIn("<content:encoded>", en_xml)
            self.assertIn("<strong>world</strong>", en_xml)
            self.assertIn("Read on site:", en_xml, "英文 feed 顶部链接须用英文前缀")
            self.assertNotIn("站内阅读", en_xml)
            self.assertIn("lang=en", en_xml, "英文 feed 也要有站内英文页")

    def test_write_rss_feeds_no_content_when_missing_file(self):
        """缺正文文件 → 该 item 不写 content:encoded（不编造、不塞空字段）。"""
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            url = "https://openai.test/blog/gone"
            slug = ft.url_hash(url)
            en_rel = f"docs/articles/openai/{slug}.en.md"
            # ledger 说 en_status=ok 但磁盘没文件
            bodies = {ft.bodies_key("openai", url): {
                "slug": slug, "en_path": en_rel, "zh_path": "",
                "en_status": "ok", "zh_status": "", "translator": "",
                "title": "", "date": "", "captured": "",
                "body_sha": "", "src_lang": "en"}}
            ft.save_bodies(feeds / "bodies.json", bodies)
            v = crawler_llm_intel.VendorIntel(vendor_id="openai", brand="OpenAI",
                                              homepage="", products=[])
            v.all_news_articles = [crawler_llm_intel.Article(
                title="Gone", url=url, date="2026-01-01")]
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds")
            zh_xml = (feeds / "llm-news-openai.xml").read_text(encoding="utf-8")
            self.assertNotIn("<content:encoded>", zh_xml)

    def test_rss_root_declares_content_ns(self):
        """xmlns:content 必须在 <rss> 根声明，否则 <content:encoded> 是非法 XML。"""
        with tempfile.TemporaryDirectory() as d:
            feeds = Path(d) / "feeds"
            feeds.mkdir()
            v = crawler_llm_intel.VendorIntel(vendor_id="v", brand="V", homepage="", products=[])
            v.all_news_articles = [crawler_llm_intel.Article(
                title="Hi", url="https://v.test/1", date="2026-01-01")]
            crawler_llm_intel.write_rss_feeds(feeds, [v], "https://x.test/feeds")
            zh = (feeds / "llm-news-v.xml").read_text(encoding="utf-8")
            self.assertIn('xmlns:content="http://purl.org/rss/1.0/modules/content/"', zh)


class TestFulltextLedgerFetch(unittest.TestCase):
    """bodies.json ledger + fetch_bodies（注入 fetch，无网络）+ 翻译队列/mark。"""

    def _stub_fetch(self, mapping, default=("<body>checking your browser</body>", False, 403, "")):
        def fetch(url):
            return mapping.get(ft.normalize_url(url), default)
        return fetch

    def _long_body(self):
        return "<article><h1>T</h1><p>" + "This is substantial English body text. " * 40 + "</p></article>"

    def test_save_bodies_is_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bodies.json"
            b = {"b\thttps://x": {"slug": "2"}, "a\thttps://y": {"slug": "1"}}
            ft.save_bodies(p, b)
            first = p.read_bytes()
            ft.save_bodies(p, dict(reversed(list(b.items()))))
            self.assertEqual(p.read_bytes(), first)

    def test_validate_flags_en_ok_without_file(self):
        with tempfile.TemporaryDirectory() as d:
            b = {"openai\thttps://a/p": {"slug": "deadbeef1234",
                "en_path": "docs/articles/openai/deadbeef1234.en.md", "en_status": "ok"}}
            errs = ft.validate_bodies(Path(d), b)
            self.assertTrue(any("deadbeef1234.en.md" in e for e in errs))

    def test_validate_flags_fetch_failed_with_body(self):
        with tempfile.TemporaryDirectory() as d:
            slug = "aaaa1111bbbb"
            f = Path(d) / "docs/articles/openai"
            f.mkdir(parents=True)
            ft.write_body_doc(f / f"{slug}.en.md",
                              {"vendor": "openai", "status": "fetch_failed", "url": "https://a/p"}, "编造的正文")
            b = {f"openai\thttps://a/p": {"slug": slug, "en_path": f"docs/articles/openai/{slug}.en.md",
                "en_status": "fetch_failed"}}
            self.assertTrue(any("编造" in e or "非空" in e for e in ft.validate_bodies(Path(d), b)))

    def test_refuses_body_already_held_by_another_row(self):
        """不同 URL 抓回同一份内容（首页/空壳回退）→ 第二行不许再存一遍。

        回归：modular.com 三篇博客重抓后都落到「Inference reimagined…」营销首页，
        17,209 字逐字相同，产物侧的 duplicate_body_groups 当场报红。写入侧要有同一句话。
        """
        page = ("<article><h1>Inference reimagined</h1><p>"
                + "One unified stack for AI across GPUs and CPUs. " * 20 + "</p></article>")

        def fetch(u, *a, **kw):
            return (page, True, 200, u)

        rows = [{"vendor": "modular", "url": "https://m.test/blog/a", "title": "A",
                 "date": "", "original_title": "A"},
                {"vendor": "modular", "url": "https://m.test/blog/b", "title": "B",
                 "date": "", "original_title": "B"}]
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-09")
            a = bodies[ft.bodies_key("modular", rows[0]["url"])]
            b = bodies[ft.bodies_key("modular", rows[1]["url"])]
            self.assertEqual(a["en_status"], "ok", "第一行按正常文章收")
            self.assertEqual(b["en_status"], "index_page",
                             "同一份内容已经属于另一条了，这条就没有正文")
            rel = b.get("en_path")
            self.assertFalse(rel and (Path(d) / rel).is_file()
                             and (ft.read_body_doc(Path(d) / rel)[1] or "").strip(),
                             "被拒收的行不许留着非空正文")

    def test_refuses_whole_page_on_shared_changelog_page(self):
        """带 fragment 的条目 + 同页还有其他条目 + 切不出「这一条」→ 记 index_page。

        回归的是重抓那次实测：streamlake 3 行各存了同一份 7,100 字整页，把上一轮的
        清理原地撤销。产物侧的守卫（`duplicate_body_groups`）只能事后报红，写入侧
        必须自己拒收。
        """
        page = ("<article><h1>Release notes</h1><p>"
                + "The changelog page describing everything. " * 30 + "</p></article>")

        def fetch(u, *a, **kw):
            return (page, True, 200, u)

        rows = [{"vendor": "openai", "url": "https://a.test/log#e1", "title": "Entry one",
                 "date": "", "original_title": "Entry one"},
                {"vendor": "openai", "url": "https://a.test/log#e2", "title": "Entry two",
                 "date": "", "original_title": "Entry two"}]
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-09")
            for r in rows:
                e = bodies[ft.bodies_key("openai", r["url"])]
                self.assertEqual(e["en_status"], "index_page",
                                 "切不出「这一条」就不许把整页当正文写下来")
                rel = e.get("en_path")
                if rel:
                    self.assertFalse((Path(d) / rel).is_file()
                                     and (ft.read_body_doc(Path(d) / rel)[1] or "").strip(),
                                     "index_page 的行不许留着非空正文")

        # 反面对照：这一页只有这一个条目时，整页**就是**这一条，照旧收
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            ft.fetch_bodies(Path(d), rows[:1], bodies, fetch=fetch, today="2026-10-09")
            e = bodies[ft.bodies_key("openai", rows[0]["url"])]
            self.assertEqual(e["en_status"], "ok", "单条页不该被这条规则误伤")
            self.assertTrue((Path(d) / e["en_path"]).is_file())

    def test_fetch_bodies_writes_ok_and_updates_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "openai", "url": "https://a.com/p", "title": "T",
                     "date": "2026-01-01", "original_title": "T"}]
            bodies = {}
            n = ft.fetch_bodies(Path(d), rows, bodies,
                                fetch=self._stub_fetch({"https://a.com/p": (self._long_body(), True, 200, "https://a.com/p")}),
                                today="2026-10-05")
            self.assertEqual(n, 1)
            e = bodies[ft.bodies_key("openai", "https://a.com/p")]
            self.assertEqual(e["en_status"], "ok")
            self.assertTrue((Path(d) / e["en_path"]).exists())

    def test_fetch_bodies_records_fetch_failed_no_body(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "x", "url": "https://spa/app", "title": "T", "date": "", "original_title": "T"}]
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=self._stub_fetch({}), today="2026-10-05")
            e = bodies[ft.bodies_key("x", "https://spa/app")]
            self.assertEqual(e["en_status"], "fetch_failed")
            _fm, body = ft.read_body_doc(Path(d) / e["en_path"])
            self.assertEqual(body.strip(), "")

    def test_fetch_bodies_only_missing_skips_existing(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{"vendor": "openai", "url": "https://a.com/p", "title": "T", "date": "", "original_title": "T"}]
            fetch = self._stub_fetch({"https://a.com/p": (self._long_body(), True, 200, "https://a.com/p")})
            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-05")
            self.assertEqual(ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-06"), 0)

    def test_retry_unreadable_retries_only_judged_unreadable(self):
        """`index_page` 是判定不是事实：只有显式重试才重抓，且有译文的行永远不碰。

        回归的是「标了就永远翻不回来」：CI 每日巡检走 only_missing，标过 index_page
        的行再也不会被看一眼。源站改版、或当初判错，都需要一个比 `--refresh`
        （连好正文一起重抓）窄得多的出口。
        """
        with tempfile.TemporaryDirectory() as d:
            url = "https://a.com/log#entry-2"
            key = ft.bodies_key("openai", url)
            rows = [{"vendor": "openai", "url": url, "title": "T",
                     "date": "", "original_title": "T"}]
            calls = []

            def fetch(u, *a, **kw):
                calls.append(u)
                return (self._long_body(), True, 200, u)

            def judged(status):
                return {key: {"slug": "aaaa1111bbbb", "en_path": "", "en_status": status,
                              "zh_path": "", "zh_status": "", "translator": ""}}

            for status, retriable_by_default in (("index_page", False), ("paywall", True),
                                                 ("fetch_failed", True)):
                calls.clear()
                bodies = judged(status)
                ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-05")
                self.assertEqual(calls, [url] * int(retriable_by_default),
                                 "%s 默认%s" % (status, "每天重抓" if retriable_by_default
                                                else "不再被看一眼"))
                calls.clear()
                bodies = judged(status)
                n = ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-06",
                                    retry_unreadable=True)
                self.assertEqual(calls, [url], f"{status} 行带 retry_unreadable 应重抓")
                self.assertEqual(n, 1)
            # 已有真实中文译文的行：连重试都不碰（重抓会把精译冲掉）
            calls.clear()
            bodies = judged("index_page")
            bodies[key].update({"zh_status": "translated", "zh_path": "docs/articles/openai/x.md",
                                "translator": "agent"})
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-07",
                            retry_unreadable=True)
            self.assertEqual(calls, [], "zh=translated 的行不许被重抓冲掉")
            # 已有英文正文的行照旧跳过（重试不是重抓）
            calls.clear()
            bodies = judged("ok")
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-10-08",
                            retry_unreadable=True)
            self.assertEqual(calls, [], "en=ok 的行仍应跳过")

    def test_pending_and_mark_translated(self):
        with tempfile.TemporaryDirectory() as d:
            slug = "abcd1234ef56"
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            ft.write_body_doc(Path(d) / f"docs/articles/openai/{slug}.en.md",
                              {"status": "ok", "url": "https://a/p"}, "English body")
            bodies = {f"openai\thttps://a/p": {"slug": slug, "en_path": f"docs/articles/openai/{slug}.en.md",
                "en_status": "ok", "zh_status": "", "translator": "", "title": "T", "date": "", "captured": ""}}
            self.assertEqual(ft.pending_translation_keys(bodies), ["openai\thttps://a/p"])
            ft.mark_translated(Path(d), bodies, key="openai\thttps://a/p",
                               zh_body_md="中文正文。", translator="agent", today="2026-10-05")
            e = bodies["openai\thttps://a/p"]
            self.assertEqual(e["zh_status"], "translated")
            self.assertEqual(e["translator"], "agent")
            fm, body = ft.read_body_doc(Path(d) / e["zh_path"])
            self.assertEqual(fm["translator"], "agent")
            self.assertEqual(body, "中文正文。")
            self.assertEqual(ft.pending_translation_keys(bodies), [])

    def test_reconcile_absorbs_on_disk_translations(self):
        # 子代理只写 .md、控制者单点 reconcile：磁盘有非空译文即标 translated
        with tempfile.TemporaryDirectory() as d:
            slug = "eeee2222ffff"
            (Path(d) / "docs/articles/groq").mkdir(parents=True)
            ft.write_body_doc(Path(d) / f"docs/articles/groq/{slug}.en.md",
                              {"status": "ok", "url": "https://g/x"}, "English")
            ft.write_body_doc(Path(d) / f"docs/articles/groq/{slug}.md",
                              {"lang": "zh", "translator": "agent", "status": "translated"}, "中文译文。")
            bodies = {f"groq\thttps://g/x": {"slug": slug,
                "en_path": f"docs/articles/groq/{slug}.en.md", "en_status": "ok",
                "zh_path": "", "zh_status": "", "translator": "", "title": "T", "date": "", "captured": ""}}
            self.assertEqual(ft.reconcile_translations(Path(d), bodies), 1)
            e = bodies["groq\thttps://g/x"]
            self.assertEqual(e["zh_status"], "translated")
            self.assertEqual(e["translator"], "agent")
            self.assertEqual(ft.reconcile_translations(Path(d), bodies), 0)  # 幂等

    def test_iter_article_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "articles.json"
            p.write_text(json.dumps({"fields": ["title", "url", "vendor", "date", "original_title"],
                "articles": [["T", "https://a/p", "openai", "2026-01-01", "T"]]}), encoding="utf-8")
            rows = ft.iter_article_rows(p)
            self.assertEqual(rows, [{"vendor": "openai", "url": "https://a/p", "title": "T",
                                     "date": "2026-01-01", "original_title": "T"}])


class TestBodyRetryBackoff(unittest.TestCase):
    """正文抓取的失败退避：抓不到的行隔几天再试，而不是每天重打一遍。

    为什么不用状态表达这件事：`fetch_failed` 是**语义**（这篇正文我们没拿到），
    `index_page` 是**判定**（这不是文章）。把被反爬的文章改判 `index_page` 会让
    reader 与后来维护者误判，连本地 `--allow-browser` 回捞也会一起跳过 ——
    所以退避只记「下次什么时候再试」，不动任何判据。
    """

    def test_ladder_and_gone_status(self):
        """三档：临时故障走 1/2/4/7/14/30；确定性失败一次就 30 天；404/410 走 180 天。"""
        # 临时故障（没拿到响应 = 0、429、503）：短阶梯
        entry = None
        days = []
        for _ in range(7):
            entry = crawler_llm_intel.body_retry_after_fail(entry, "2026-11-01")
            days.append(entry["days"])
        self.assertEqual(days, [1, 2, 4, 7, 14, 30, 30])
        self.assertEqual(entry["next"], "2026-12-01")
        self.assertEqual(crawler_llm_intel.body_retry_after_fail(None, "2026-11-01", 503)["days"], 1)
        self.assertEqual(crawler_llm_intel.body_retry_after_fail(None, "2026-11-01", 429)["days"], 1)

        # 确定性失败（200 但没正文 / 403 反爬）：试一次就推后 30 天，不再按天重打
        for status in (200, 403):
            e = crawler_llm_intel.body_retry_after_fail(None, "2026-11-01", status)
            self.assertEqual(e["days"], crawler_llm_intel.BODY_STRUCTURAL_RETRY_DAYS,
                             f"HTTP {status} 是确定性失败，首次失败就该退到 30 天")
            self.assertEqual(e["next"], "2026-12-01")

        # 404/410：终局答复，180 天
        gone = crawler_llm_intel.body_retry_after_fail(None, "2026-11-01", 404)
        self.assertEqual(gone["days"], crawler_llm_intel.BODY_GONE_RETRY_DAYS)
        self.assertEqual(gone["next"], "2027-04-30")

    def test_due_before_and_after_next(self):
        e = {"fails": 2, "next": "2026-11-10", "days": 2}
        self.assertFalse(crawler_llm_intel.body_retry_due(e, "2026-11-09"))
        self.assertTrue(crawler_llm_intel.body_retry_due(e, "2026-11-10"))
        self.assertTrue(crawler_llm_intel.body_retry_due({}, "2026-11-10"))
        self.assertTrue(crawler_llm_intel.body_retry_due(None, "2026-11-10"))

    def test_skip_callback_means_no_request_no_write(self):
        """skip 为真时：不请求、不写文件、不回调（台账不因跳过而变）。"""
        with tempfile.TemporaryDirectory() as d:
            url = "https://a.com/p"
            rows = [{"vendor": "openai", "url": url, "title": "T", "date": "", "original_title": "T"}]
            calls, results = [], []
            ft.fetch_bodies(Path(d), rows, {}, fetch=lambda u, *a: calls.append(u) or ("", False, 0, u),
                            today="2026-11-01", skip=lambda u: True,
                            on_result=lambda u, s: results.append((u, s)))
            self.assertEqual(calls, [], "退避窗口内的行不该发请求")
            self.assertEqual(results, [], "跳过的行不该记结果")
            self.assertFalse((Path(d) / "docs" / "articles").exists())

    def test_fail_records_backoff_and_success_clears(self):
        """失败累加 fails、成功清账；临时故障第二次失败比第一次等得久。"""
        with tempfile.TemporaryDirectory() as d:
            url = "https://a.com/p"
            rows = [{"vendor": "openai", "url": url, "title": "T", "date": "", "original_title": "T"}]
            state = {}

            def on_result(u, status):
                if status == "ok":
                    state.pop(u, None)
                else:
                    state[u] = crawler_llm_intel.body_retry_after_fail(state.get(u), "2026-11-01")

            ft.fetch_bodies(Path(d), rows, {}, fetch=lambda u, *a: ("", False, 503, u),
                            today="2026-11-01", on_result=on_result)
            self.assertEqual(state[url]["fails"], 1)
            first = state[url]["days"]
            ft.fetch_bodies(Path(d), rows, {}, fetch=lambda u, *a: ("", False, 503, u),
                            today="2026-11-01", on_result=on_result)
            self.assertEqual(state[url]["fails"], 2)
            self.assertGreater(state[url]["days"], first, "连续临时失败要越等越久")

            bodies = {}
            ft.fetch_bodies(Path(d), rows, bodies,
                            fetch=lambda u, *a: ("<html><article><p>" + "x" * 400 + "</p></article></html>",
                                                 True, 200, u),
                            today="2026-11-01", on_result=on_result)
            self.assertNotIn(url, state, "抓成功要清账")

    def test_ledger_roundtrip_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / crawler_llm_intel.BODY_RETRY_LEDGER_NAME
            crawler_llm_intel._save_body_retry_ledger(p, {"https://a": {"fails": 1, "next": "2026-12-01"}})
            self.assertEqual(crawler_llm_intel._load_body_retry_ledger(p),
                             {"https://a": {"fails": 1, "next": "2026-12-01"}})
            p.write_text("{not json", encoding="utf-8")
            self.assertEqual(crawler_llm_intel._load_body_retry_ledger(p), {},
                             "台账损坏当空账，不能中断抓取")


class TestUnreachableStatus(unittest.TestCase):
    """`unreachable`：已核实取不到正文的行，默认不再每天重打。

    它和 `index_page` 是两件事：后者说「这不是文章」，前者说「这是文章（或本该有正文），
    但这条管线取不到」（反爬 / 客户端渲染 / 已下线 / 非文章页面）。混用会让 reader 与
    后来维护者分不清，也会让本地 `--allow-browser` 回捞一起跳过。
    """

    def _seed_mark_batch(self, root):
        bodies = {}
        for slug in ("aaaa1111bbbb", "cccc2222dddd"):
            url = f"https://a.com/{slug}"
            rel = f"docs/articles/openai/{slug}.en.md"
            ft.write_body_doc(root / rel, {"status": "fetch_failed", "url": url}, "")
            bodies[ft.bodies_key("openai", url)] = {
                "slug": slug, "en_path": rel, "en_status": "fetch_failed",
                "zh_path": "", "zh_status": "", "translator": ""}
        ft.save_bodies(root / "docs/feeds/bodies.json", bodies)
        crawler_llm_intel._save_body_retry_ledger(
            root / crawler_llm_intel.BODY_RETRY_LEDGER_NAME,
            {k.split("\t", 1)[1]: {"fails": 3, "next": "2026-12-01"} for k in bodies})
        return bodies

    def _snapshot_mark_files(self, root):
        return {p.relative_to(root).as_posix(): p.read_bytes()
                for p in root.rglob("*") if p.is_file()}

    def test_mixed_unknown_batch_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bodies = self._seed_mark_batch(root)
            before = self._snapshot_mark_files(root)
            original = json.loads(json.dumps(bodies))
            slugs = ["aaaa1111bbbb", "missing"]
            self.assertEqual(crawler_llm_intel.mark_unreachable(root, bodies, slugs),
                             (["missing"], 0))
            self.assertEqual(bodies, original)
            self.assertEqual(self._snapshot_mark_files(root), before)
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root):
                rc = crawler_llm_intel.main([
                    "--mark-unreachable", slugs[0], "--mark-unreachable", slugs[1]])
            self.assertEqual(rc, 2)
            self.assertEqual(self._snapshot_mark_files(root), before)

    def test_readable_batch_rejected_before_any_write(self):
        # 受保护项放在最后；前面的合法失败项也不能被修改。
        for case in ("en_ok", "zh_translated", "saved_en", "unregistered_zh"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                bodies = self._seed_mark_batch(root)
                e = list(bodies.values())[-1]
                if case == "en_ok":
                    e["en_status"] = "ok"
                elif case == "zh_translated":
                    e["zh_status"] = "translated"
                    e["translator"] = "agent"
                elif case == "saved_en":
                    ft.write_body_doc(root / e["en_path"], {"status": "ok"}, "Real source body")
                else:
                    # agent 已写磁盘、reconcile 尚未登记的译文也要保护。
                    ft.write_body_doc(root / f"docs/articles/openai/{e['slug']}.md",
                                      {"status": "translated", "translator": "agent"}, "真实译文")
                ft.save_bodies(root / "docs/feeds/bodies.json", bodies)
                before = self._snapshot_mark_files(root)
                original = json.loads(json.dumps(bodies))
                slugs = [e["slug"] for e in bodies.values()]
                with self.assertRaisesRegex(ValueError, slugs[-1]):
                    crawler_llm_intel.mark_unreachable(root, bodies, slugs)
                self.assertEqual(bodies, original)
                self.assertEqual(self._snapshot_mark_files(root), before)
                with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root):
                    rc = crawler_llm_intel.main([
                        "--mark-unreachable", slugs[0], "--mark-unreachable", slugs[1]])
                self.assertEqual(rc, 2)
                self.assertEqual(self._snapshot_mark_files(root), before)

    def test_not_retried_by_default_but_retry_unreadable_reopens(self):
        with tempfile.TemporaryDirectory() as d:
            url = "https://a.com/p"
            key = ft.bodies_key("openai", url)
            rows = [{"vendor": "openai", "url": url, "title": "T", "date": "", "original_title": "T"}]
            calls = []

            def fetch(u, *a, **kw):
                calls.append(u)
                return ("", False, 404, u)

            bodies = {key: {"slug": "aaaa1111bbbb", "en_path": "", "en_status": "unreachable",
                            "zh_path": "", "zh_status": "", "translator": ""}}
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-11-01")
            self.assertEqual(calls, [], "unreachable 默认不该再抓")
            ft.fetch_bodies(Path(d), rows, bodies, fetch=fetch, today="2026-11-01",
                            retry_unreadable=True)
            self.assertEqual(calls, [url], "显式重看时才抓")

    def test_must_have_empty_body(self):
        """与 fetch_failed 同一条防编造闸：标了 unreachable 就不许有正文。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            slug = "aaaa1111bbbb"
            rel = f"docs/articles/openai/{slug}.en.md"
            ft.write_body_doc(root / rel, {"vendor": "openai", "url": "https://a.com/p",
                                           "status": "unreachable"}, "编出来的正文")
            bodies = {ft.bodies_key("openai", "https://a.com/p"):
                      {"slug": slug, "en_path": rel, "en_status": "unreachable",
                       "zh_path": "", "zh_status": "", "translator": ""}}
            errs = ft.validate_bodies(root, bodies)
            self.assertTrue(any("unreachable" in e and "非空" in e for e in errs), errs)

    def test_mark_unreachable_writes_note_and_drops_backoff(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            url = "https://a.com/p"
            key = ft.bodies_key("openai", url)
            rel = "docs/articles/openai/aaaa1111bbbb.en.md"
            ft.write_body_doc(root / rel, {"vendor": "openai", "title": "T", "url": url,
                                           "status": "fetch_failed"}, "")
            bodies = {key: {"slug": "aaaa1111bbbb", "en_path": rel, "en_status": "fetch_failed",
                            "zh_path": "", "zh_status": "", "translator": "", "body_sha": ""}}
            crawler_llm_intel._save_body_retry_ledger(
                root / crawler_llm_intel.BODY_RETRY_LEDGER_NAME,
                {url: {"fails": 3, "next": "2026-12-01", "days": 30}})

            unknown, dropped = crawler_llm_intel.mark_unreachable(
                root, bodies, ["aaaa1111bbbb"], note="403 反爬", today="2026-11-16")
            self.assertEqual(unknown, [])
            self.assertEqual(dropped, 1, "状态已表达「别再抓」，退避账要清")
            self.assertEqual(bodies[key]["en_status"], "unreachable")
            fm, body = ft.read_body_doc(root / rel)
            self.assertEqual(fm["status"], "unreachable")
            self.assertEqual(fm["note"], "403 反爬")
            self.assertEqual(body, "", "标 unreachable 必须清空正文")
            self.assertEqual(
                crawler_llm_intel._load_body_retry_ledger(
                    root / crawler_llm_intel.BODY_RETRY_LEDGER_NAME), {})
            # 未知 slug 不写盘，只回报
            unknown, _ = crawler_llm_intel.mark_unreachable(root, bodies, ["ffffffffffff"])
            self.assertEqual(unknown, ["ffffffffffff"])


class TestBodyChunkSplitter(unittest.TestCase):
    """长文分块：围栏绝不跨块、段落顺序与内容守恒、超长单段不硬切。"""

    def test_code_fence_never_split(self):
        fence = "```python\n" + "\n".join(f"v{i} = {i}" for i in range(400)) + "\n```"
        chunks = ft._split_body_chunks("intro\n\n" + fence + "\n\noutro", 1000)
        self.assertGreater(len(chunks), 1, "长围栏必须触发分块")
        self.assertTrue(any(fence in c for c in chunks), "围栏必须整段落在同一块")
        for chunk in chunks:
            self.assertEqual(chunk.count("```") % 2, 0, "每块围栏必须成对，不能跨块")

    def test_longer_and_tilde_fences_keep_embedded_backticks(self):
        for opening, closing in (("````markdown", "````"), ("~~~markdown", "~~~")):
            with self.subTest(opening=opening):
                fence = f"{opening}\n```python\n\nLoading…\n\n```\n{closing}"
                body = f"intro\n\n{fence}\n\noutro"
                self.assertIn(fence, ft._split_body_chunks(body, 30))
                self.assertIn(fence, ft.strip_page_furniture(body))

    def test_short_body_single_chunk(self):
        self.assertEqual(ft._split_body_chunks("one\n\ntwo", 10_000), ["one\n\ntwo"])

    def test_join_equals_original(self):
        paras = [f"paragraph-{i} " + "x" * 40 for i in range(30)]
        body = "\n\n".join(paras)
        chunks = ft._split_body_chunks(body, 300)
        self.assertGreater(len(chunks), 1)
        self.assertEqual("\n\n".join(chunks), body, "按块拼回必须逐字等于原文")

    def test_oversized_paragraph_kept_whole(self):
        big = "y" * 1200
        chunks = ft._split_body_chunks("a\n\n" + big + "\n\nb", 500)
        self.assertTrue(any(big in c for c in chunks), "超长单段不硬切")
        self.assertEqual(len(chunks), 3)

    def test_unclosed_fence_mirrored(self):
        body = "para\n\n```python\ncode\n\nnever closed"
        joined = "\n\n".join(ft._split_body_chunks(body, 100))
        self.assertIn("```python\ncode\n\nnever closed", joined)


class TestTranslateBodiesLlm(unittest.TestCase):
    """--ai-bodies 核心：pending 英文正文 → LLM 中文 → .md（translator=llm），不产半成品。"""

    def _seed(self, d, slug, en_body, *, zh_status="", translator="", vendor="openai"):
        (Path(d) / f"docs/articles/{vendor}").mkdir(parents=True, exist_ok=True)
        en_rel = f"docs/articles/{vendor}/{slug}.en.md"
        ft.write_body_doc(Path(d) / en_rel, {"status": "ok", "url": "https://a/p",
                                             "title": "Eng Title"}, en_body)
        key = f"{vendor}\thttps://a/p"
        bodies = {key: {"slug": slug, "en_path": en_rel, "en_status": "ok",
                        "zh_path": "", "zh_status": zh_status, "translator": translator,
                        "title": "中文标题", "date": "", "captured": ""}}
        return key, bodies

    def test_happy_path_writes_llm_translation(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "aaaa00001111", "English article body here.")
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: "这是一篇中文正文的翻译内容。",
                                        today="2026-10-06")
            self.assertEqual(n, 1)
            e = bodies[key]
            self.assertEqual(e["zh_status"], "translated")
            self.assertEqual(e["translator"], "llm")
            fm, zh = ft.read_body_doc(Path(d) / e["zh_path"])
            self.assertEqual(fm["translator"], "llm")
            self.assertEqual(fm["lang"], "zh")
            self.assertEqual(zh, "这是一篇中文正文的翻译内容。")
            self.assertEqual(ft.pending_translation_keys(bodies), [])

    def test_idempotent_skips_already_translated(self):
        with tempfile.TemporaryDirectory() as d:
            _key, bodies = self._seed(d, "bbbb00002222", "English body.",
                                      zh_status="translated", translator="agent")
            calls = []
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: calls.append(1) or "中文",
                                        today="2026-10-06")
            self.assertEqual(n, 0)
            self.assertEqual(calls, [], "已 translated 的绝不重译（幂等）")

    def test_automatic_translation_with_damaged_code_stays_pending(self):
        en = "Use this example.\n\n```sh\n  echo ok\n```"
        for backend in ("llm", "mt"):
            with self.subTest(backend), tempfile.TemporaryDirectory() as d:
                root = Path(d)
                key, bodies = self._seed(d, "aaaa00001111", en)
                for code, expected in (("", 0), ("\n\n```sh\necho ok\n```", 0),
                                       ("\n\n```sh\n  echo ok\n```", 1)):
                    stats = {}
                    done = ft.translate_bodies_llm(root, bodies, lambda t, b: "可以使用下面这段示例代码。" + code,
                                                   today="2026-12-06", translator=backend, stats=stats)
                    self.assertEqual(done, expected)
                    self.assertEqual(stats["rejected"], 1 - expected)
                    self.assertEqual(ft.pending_translation_keys(bodies), [] if expected else [key])
                    self.assertEqual((root / "docs/articles/openai/aaaa00001111.md").exists(), bool(expected))

    def test_over_char_cap_left_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "cccc00003333", "x" * 500)
            calls = []
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: calls.append(1) or "中文翻译内容",
                                        today="2026-10-06", char_cap=200)
            self.assertEqual(n, 0)
            self.assertEqual(calls, [], "超长篇不送翻译，避免截断产半成品")
            self.assertEqual(bodies[key]["zh_status"], "")
            self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_refusal_output_not_written(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "dddd00004444", "English body.")
            # 模型吐回英文（没翻）→ 校验不过 → 留 pending、不写 .md
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: "English body.", today="2026-10-06")
            self.assertEqual(n, 0)
            self.assertEqual(bodies[key]["zh_status"], "")
            self.assertFalse((Path(d) / f"docs/articles/openai/{'dddd00004444'}.md").exists())

    def test_exception_leaves_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "eeee00005555", "English body.")

            def boom(t, b):
                raise RuntimeError("quota exhausted")
            n = ft.translate_bodies_llm(Path(d), bodies, boom, today="2026-10-06")
            self.assertEqual(n, 0)
            self.assertEqual(ft.pending_translation_keys(bodies), [key],
                             "调用异常留 pending，下次再试，不崩整批")

    def test_strips_fence_and_label(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "ffff00006666", "English body.")
            ft.translate_bodies_llm(Path(d), bodies,
                                    lambda t, b: "```markdown\n译文：这是一段中文正文。\n```",
                                    today="2026-10-06")
            _fm, zh = ft.read_body_doc(Path(d) / bodies[key]["zh_path"])
            self.assertEqual(zh, "这是一段中文正文。")

    def test_limit_caps_batch(self):
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            for i in range(5):
                slug = f"l{i:011d}"
                (Path(d) / "docs/articles/openai").mkdir(parents=True, exist_ok=True)
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{i}"}, "body")
                bodies[f"openai\thttps://a/{i}"] = {"slug": slug, "en_path": rel,
                    "en_status": "ok", "zh_status": "", "translator": "", "title": "T",
                    "date": "", "captured": ""}
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: "这是一段中文正文内容。",
                                        today="2026-10-06", limit=2)
            self.assertEqual(n, 2, "limit 封顶本次译量，控 CI 成本")

    def test_incremental_flush(self):
        with tempfile.TemporaryDirectory() as d:
            bodies = {}
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            for i in range(3):
                slug = f"f{i:011d}"
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{i}"}, "body")
                bodies[f"openai\thttps://a/{i}"] = {"slug": slug, "en_path": rel,
                    "en_status": "ok", "zh_status": "", "translator": "", "title": "T",
                    "date": "", "captured": ""}
            saves = []
            ft.translate_bodies_llm(Path(d), bodies, lambda t, b: "中文翻译的正文内容。",
                                    today="2026-10-06", save=lambda b: saves.append(len(b)),
                                    flush_every=1)
            self.assertEqual(len(saves), 3, "每译一篇即落一次 ledger，中断也保住已完成项")

    def test_limit_caps_calls_not_scan(self):
        """limit 封的是「实际调用次数」：超长项不占预算，排在长文后面的短文照样轮到。

        回归：旧实现先 keys[:limit] 再过滤，若前 limit 条恰好都超长，则本轮译 0，
        短文永远排在长文后面饿死。这里把 3 篇超长排在 3 篇短文前面，limit=2 →
        应译成 2（短文）、over_cap=3、deferred=1，而不是被超长项吃光预算译 0。
        """
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            bodies = {}
            ordered = [("cap_a", "y" * 300), ("cap_b", "y" * 300), ("cap_c", "y" * 300),
                       ("short_a", "short english"), ("short_b", "short english"),
                       ("short_c", "short english")]
            for slug, eb in ordered:
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{slug}"}, eb)
                bodies[f"openai\thttps://a/{slug}"] = {"slug": slug, "en_path": rel,
                    "en_status": "ok", "zh_status": "", "translator": "", "title": slug,
                    "date": "", "captured": ""}
            stats = {}
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: "这是一段合格的中文正文翻译。",
                                        today="2026-10-06", limit=2, char_cap=100, stats=stats)
            self.assertEqual(n, 2)
            self.assertEqual(stats["over_cap"], 3)
            self.assertEqual(stats["deferred"], 1)
            self.assertEqual(stats["translated"], 2)

    def test_stats_categorizes_every_skip(self):
        """stats 把每篇归类摊开——专治「批量译了 0 篇却看不出为什么」。"""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            b2 = {}
            # 四篇各走一条出口：正常译 / 超长 / 调用抛错 / 输出校验不过
            for slug, eb in [("t_ok", "normal english prose"),
                             ("t_cap", "x" * 300),
                             ("t_err", "boom body"),
                             ("t_rej", "english echo")]:
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{slug}"}, eb)
                b2[f"openai\thttps://a/{slug}"] = {"slug": slug, "en_path": rel,
                    "en_status": "ok", "zh_status": "", "translator": "", "title": slug,
                    "date": "", "captured": ""}
            def translate2(title, en_body):
                if en_body == "boom body":
                    raise RuntimeError("HTTP 400 maxOutputTokens exceeded")
                if en_body == "english echo":
                    return "english echo"               # 原样吐回 = 没翻，校验不过
                return "这是一段合格的中文正文翻译。"
            stats = {}
            ft.translate_bodies_llm(Path(d), b2, translate2, today="2026-10-06",
                                    char_cap=100, stats=stats)
            self.assertEqual(stats["translated"], 1)
            self.assertEqual(stats["over_cap"], 1)
            self.assertEqual(stats["errored"], 1)
            self.assertEqual(stats["rejected"], 1)
            self.assertTrue(stats["errors"] and "400" in stats["errors"][0],
                            "异常样本要带出来，否则又是静默 0")


    # ---- 长文分块 / 墙钟预算（Go 侧）-----------------------------------------

    @staticmethod
    def _long_body(paragraphs: int = 40) -> str:
        return "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(paragraphs))

    def test_long_body_chunked_into_one_translation(self):
        with tempfile.TemporaryDirectory() as d:
            body = self._long_body()
            key, bodies = self._seed(d, "chunk00001111", body)
            calls = []

            def tr(title, chunk):
                calls.append(chunk)
                return "这是一段中文译文内容。" * max(1, len(chunk) // 40)

            stats = {}
            n = ft.translate_bodies_llm(Path(d), bodies, tr, today="2026-11-18",
                                        char_cap=1000, chunk_chars=2000, chunk_max=10,
                                        stats=stats)
            self.assertEqual(n, 1)
            self.assertGreater(len(calls), 1, "超过单次上限的长文应分块多次调用")
            self.assertEqual(stats["chunked"], 1)
            self.assertEqual(bodies[key]["translator"], "llm")
            self.assertEqual(ft.pending_translation_keys(bodies), [])
            _fm, zh = ft.read_body_doc(Path(d) / bodies[key]["zh_path"])
            self.assertIn("这是一段中文译文内容", zh)

    def test_chunk_failure_keeps_whole_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "chunk00002222", self._long_body())
            calls = []

            def tr(title, chunk):
                calls.append(chunk)
                if len(calls) == 2:
                    raise RuntimeError("HTTP 500")
                return "这是一段中文译文内容。" * max(1, len(chunk) // 40)

            stats = {}
            n = ft.translate_bodies_llm(Path(d), bodies, tr, today="2026-11-18",
                                        char_cap=1000, chunk_chars=2000, chunk_max=10,
                                        stats=stats)
            self.assertEqual(n, 0)
            self.assertEqual(stats["errored"], 1)
            self.assertEqual(ft.pending_translation_keys(bodies), [key])
            self.assertFalse((Path(d) / "docs/articles/openai/chunk00002222.md").exists(),
                             "任一块失败不得写半篇")

    def test_too_many_chunks_left_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "chunk00003333", self._long_body())
            stats = {}
            n = ft.translate_bodies_llm(Path(d), bodies, lambda t, b: "中文译文内容。",
                                        today="2026-11-18", char_cap=1000,
                                        chunk_chars=800, chunk_max=1, stats=stats)
            self.assertEqual(n, 0)
            self.assertEqual(stats["over_cap"], 1, "块数超安全阀留 pending")
            self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_unsplittable_long_block_left_pending(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "chunk00004444", "z" * 3000)
            calls = []
            n = ft.translate_bodies_llm(Path(d), bodies,
                                        lambda t, b: calls.append(b) or "中文译文内容。",
                                        today="2026-11-18", char_cap=100,
                                        chunk_chars=800, chunk_max=10)
            self.assertEqual(n, 0)
            self.assertEqual(calls, [], "单个超长段落切不动 → 不硬切、不送翻译")
            self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_mixed_oversized_block_is_rejected_before_any_request(self):
        with tempfile.TemporaryDirectory() as d:
            key, bodies = self._seed(d, "chunk00004444", "Intro paragraph\n\n" + "z" * 3000)
            translate = mock.Mock()
            self.assertEqual(ft.translate_bodies_llm(
                Path(d), bodies, translate, today="2026-11-18", char_cap=1000,
                chunk_chars=800, chunk_max=8), 0)
            translate.assert_not_called()
            self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_invalid_chunk_cannot_be_hidden_by_a_long_valid_chunk(self):
        paragraphs = ["English explanatory prose. " * 15, "An [example](https://a/p)."]
        for invalid in ("译文：", paragraphs[1], "这是[示例](https://a/changed)。"):
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as d:
                key, bodies = self._seed(d, "chunk00004444", "\n\n".join(paragraphs))
                translate = mock.Mock(side_effect=["这是一段完整的中文译文。" * 30, invalid])
                self.assertEqual(ft.translate_bodies_llm(
                    Path(d), bodies, translate, today="2026-11-18", char_cap=400,
                    chunk_chars=410, chunk_max=8), 0)
                self.assertEqual(translate.call_count, 2)
                self.assertEqual(ft.pending_translation_keys(bodies), [key])

    def test_go_preserves_link_and_image_types_and_counts(self):
        url = "https://a.test/chart(v2).png"
        source = f"Compare the [chart]({url}) and ![throughput]({url}) at ![preview]({url})."
        translated = f"请比较 ![预览]({url})、![吞吐量]({url}) 和[图表]({url})。"
        for output, accepted in (
                (translated, 1),
                (translated.replace("![吞吐量]", "[吞吐量]"), 0),
                (translated.replace(f"[图表]({url})", url), 0),
                (translated.replace(f"![预览]({url})、", ""), 0),
        ):
            with self.subTest(output=output), tempfile.TemporaryDirectory() as d:
                key, bodies = self._seed(d, "links0000001", source)
                n = ft.translate_bodies_llm(Path(d), bodies, lambda t, b: output,
                                            today="2026-11-18", chunk_chars=800)
                self.assertEqual(n, accepted)
                if accepted:
                    self.assertEqual(ft.read_body_doc(Path(d) / bodies[key]["zh_path"])[1], output)
                else:
                    self.assertEqual(ft.pending_translation_keys(bodies), [key])
                    self.assertFalse((Path(d) / "docs/articles/openai/links0000001.md").exists())

    def test_code_only_chunk_is_kept_without_a_translation_request(self):
        with tempfile.TemporaryDirectory() as d:
            prose = "Plain English prose. " * 10
            fence = "````markdown\n```python\n" + "print(123)\n" * 20 + "```\n````"
            key, bodies = self._seed(d, "chunk00004444", f"{prose.rstrip()}\n\n{fence}")
            chinese = "这是一段完整的中文译文。" * 10
            translate = mock.Mock(return_value=chinese)
            self.assertEqual(ft.translate_bodies_llm(
                Path(d), bodies, translate, today="2026-11-18", char_cap=340,
                chunk_chars=320, chunk_max=8), 1)
            translate.assert_called_once_with("Eng Title", prose.rstrip())
            self.assertEqual(ft.read_body_doc(Path(d) / bodies[key]["zh_path"])[1],
                             f"{chinese}\n\n{fence}")

    def test_budget_stops_between_articles(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "docs/articles/openai").mkdir(parents=True)
            bodies = {}
            for i in range(2):
                slug = f"budget{i}000000"
                rel = f"docs/articles/openai/{slug}.en.md"
                ft.write_body_doc(Path(d) / rel, {"status": "ok", "url": f"https://a/{i}"},
                                  "short english article body")
                bodies[f"openai\thttps://a/{i}"] = {
                    "slug": slug, "en_path": rel, "en_status": "ok", "zh_path": "",
                    "zh_status": "", "translator": "", "title": "T", "date": "", "captured": ""}
            clock = {"t": 0.0}

            def fake_monotonic():
                return clock["t"]

            def tr(title, chunk):
                clock["t"] += 4.0          # 每篇耗时 4s，第二篇必然撞上 3s 预算
                return "这是一段中文译文内容。"

            stats = {}
            with mock.patch.object(ft.time, "monotonic", side_effect=fake_monotonic):
                n = ft.translate_bodies_llm(Path(d), bodies, tr, today="2026-11-18",
                                            budget_seconds=3.0, stats=stats)
            self.assertEqual(n, 1)
            self.assertEqual(stats["budget"], 1)
            self.assertEqual(len(ft.pending_translation_keys(bodies)), 1,
                             "预算到点即停，剩余留 pending 给机翻")


class TestFulltextCiInvariants(unittest.TestCase):
    """corpus spec §6 四条 CI 活守卫：增量有界 / requests-only / 非覆盖 / 防编造。

    每条都在临时根里跑真实函数（注入 fetch，无网络），并配一次「故意破坏证明会咬」
    （见提交说明）——这是每日 CI 抓正文/译正文不失控、不吞语料、不编正文的底线。
    """

    def _long_body(self):
        return "<article><h1>T</h1><p>" + "Substantial English body prose. " * 40 + "</p></article>"

    # -- 守卫 1：增量有界 --------------------------------------------------
    def test_only_missing_makes_no_fetch_for_done_entries(self):
        """已 ok 的条目在 only_missing 下必须一次网络都不发（否则 CI 时长/成本失控）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            slug = "bound0000001"
            (root / "docs/articles/openai").mkdir(parents=True)
            en_rel = f"docs/articles/openai/{slug}.en.md"
            ft.write_body_doc(root / en_rel, {"status": "ok", "url": "https://a/1"}, "已有英文正文")
            bodies = {ft.bodies_key("openai", "https://a/1"): {
                "slug": slug, "en_path": en_rel, "en_status": "ok", "zh_status": "translated"}}
            rows = [{"vendor": "openai", "url": "https://a/1", "title": "T", "date": "", "original_title": "T"}]
            calls = []
            def fetch(url):
                calls.append(url)
                return (self._long_body(), True, 200, url)
            n = ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-06",
                                only_missing=True)
            self.assertEqual(n, 0)
            self.assertEqual(calls, [], "增量有界：已 ok 且未变条目不得重抓")

    # -- 守卫 2：requests-only，SPA 不崩不编 ------------------------------
    def test_spa_page_without_browser_yields_empty_failed(self):
        """无浏览器环境抓到反爬/SPA 空壳 → fetch_failed、正文留空、绝不抛异常。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [{"vendor": "x", "url": "https://spa/app", "title": "T", "date": "", "original_title": "T"}]
            bodies = {}
            blocked = ("<html><title>Just a moment</title><body>Checking your browser"
                       " before you access</body></html>")
            n = ft.fetch_bodies(root, rows, bodies,
                                fetch=lambda u: (blocked, False, 403, u), today="2026-10-06")
            e = bodies[ft.bodies_key("x", "https://spa/app")]
            self.assertEqual(e["en_status"], "fetch_failed")
            _fm, body = ft.read_body_doc(root / e["en_path"])
            self.assertEqual(body.strip(), "", "抓不到就留空，绝不把空壳/JS 壳当正文")
            self.assertEqual(ft.validate_bodies(root, bodies), [])

    # -- 守卫 3：非覆盖，清理不碰语料 --------------------------------------
    def test_archive_cleanup_does_not_touch_corpus(self):
        """write_news_archives 的 clean_removed 只清 llm-news/*.md，不得碰 docs/articles/**。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            news_dir = root / "llm-news"
            news_dir.mkdir()
            (news_dir / "gone_vendor.md").write_text("# 旧归档\n", encoding="utf-8")
            # 语料层：与 llm-news 完全不同的目录，清理逻辑不该越界删它
            art = root / "docs/articles/openai"
            art.mkdir(parents=True)
            (art / "keep.md").write_text("正文语料", encoding="utf-8")
            (art / "keep.en.md").write_text("corpus", encoding="utf-8")
            ledger = root / "docs/feeds"
            ledger.mkdir(parents=True)
            ft.save_bodies(ledger / "bodies.json", {"openai\thttps://a/1": {"slug": "keep"}})
            crawler_llm_intel.write_news_archives(news_dir, [], clean_removed=True)
            self.assertFalse((news_dir / "gone_vendor.md").exists(), "下线厂商归档应被清掉")
            self.assertTrue((art / "keep.md").exists(), "非覆盖：清理不得删 docs/articles/**")
            self.assertTrue((art / "keep.en.md").exists())
            self.assertEqual(list(ft.load_bodies(ledger / "bodies.json").keys()),
                             ["openai\thttps://a/1"], "非覆盖：清理不得清空 bodies.json")

    # -- 守卫 4：防编造，失败项正文必空 ------------------------------------
    def test_failed_rows_never_carry_body(self):
        """抓到内容但 fetch 判为失败（ok=False）时，正文文件必须留空——不得把
        半页 / 未确认来源的抽取结果当正文冻进语料（这才是「不编」真正要挡的）。"""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rows = [
                {"vendor": "v", "url": "https://v/ok", "title": "T", "date": "", "original_title": "T"},
                {"vendor": "v", "url": "https://v/softfail", "title": "T", "date": "", "original_title": "T"},
            ]
            bodies = {}
            def fetch(u):
                # 两页都能抽出正文，但 softfail 那页 HTTP 层判失败（5xx / 软封锁）
                if u.endswith("/ok"):
                    return (self._long_body(), True, 200, u)
                return (self._long_body(), False, 500, u)
            ft.fetch_bodies(root, rows, bodies, fetch=fetch, today="2026-10-06")
            bad = [k for k, e in bodies.items()
                   if e.get("en_status") in ("fetch_failed", "paywall", "index_page")]
            self.assertTrue(bad, "夹具应含失败项")
            for k in bad:
                _fm, body = ft.read_body_doc(root / bodies[k]["en_path"])
                self.assertEqual(body.strip(), "", f"防编造：{k} 状态 {bodies[k]['en_status']} 却带正文")


    # -- 守卫 5（CI 实产物兜底）：已提交语料整体过 schema ------------------
    def test_committed_corpus_passes_schema(self):
        """真实 docs/feeds/bodies.json + docs/articles/** 必须过 validate_bodies。

        这是 §6 四条在 CI 里的落点：fetch-bodies / ai-bodies 步骤排在 Verify 之前，
        它们写坏任何一个 .md 或 ledger（缺文件、失败项带正文、translated 无译文）
        都会在这里被拦下、挡住当天提交——把「fixture 级守卫」升级成「对真实产物生效」。
        """
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        ledger = repo / "docs/feeds/bodies.json"
        if not ledger.exists():          # 精简检出 / fork 无语料时不硬失败
            self.skipTest("仓库无 bodies.json，跳过实产物校验")
        bodies = ft.load_bodies(ledger)
        errs = ft.validate_bodies(repo, bodies)
        self.assertEqual(errs, [], f"已提交语料违反 §3.4/§6 schema：{errs[:5]}")


    # -- 守卫 6（实产物）：台账已是中文的标题，归档行不许显示成英文 ----------------
    def test_committed_archive_titles_keep_ledger_chinese(self):
        """归档可见标题没汉字、而台账同一 URL 有汉字 = 中文被挡在展示层之外。

        `orig == 可见标题` 会被 `parse_archived_articles` 当成「故意留英文」永久冻住，
        不再有任何回访路径；但同一形态也可能是标题残骸（实测 huggingface 的
        `BenCzechMark` 掉了整段副标题、groq 18 行显示英文锚文本而台账里早有 agent
        中文标题）。只看归档分不出这两种，所以这道闸拿台账反向对。
        """
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/bodies.json").exists():
            self.skipTest("仓库无 bodies.json，跳过实产物校验")
        drift = crawler_llm_intel.find_title_drift(repo)
        self.assertEqual(drift, [], f"归档挡住了台账里已有的中文标题：{drift[:5]}")

    def test_title_drift_guard_bites_and_spares_legit_shapes(self):
        """证人要因对的理由变红：先咬一次漂移，再确认「台账也留英文」不算漂移。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            (root / "docs/feeds").mkdir(parents=True)
            a, bb = "https://x.com/a", "https://x.com/b"
            (root / "llm-news/v.md").write_text(
                f"1. [Widget]({a})（2026-01-01） <!--orig:Widget-->\n"
                f"2. [部件]({bb})（2026-01-02） <!--orig:Widget two-->\n",
                encoding="utf-8")
            bodies = {"v\t" + a: {"title": "部件"}, "v\t" + bb: {"title": "部件二"}}

            def write():
                (root / "docs/feeds/bodies.json").write_text(
                    json.dumps({"count": len(bodies), "bodies": bodies}, ensure_ascii=False),
                    encoding="utf-8")
            write()
            drift = crawler_llm_intel.find_title_drift(root)
            self.assertEqual(len(drift), 1, f"漂移应恰好抓到第 1 行：{drift}")
            self.assertTrue(drift[0].startswith("v: "), f"报警要指得出厂商文件：{drift[0]}")
            self.assertIn("'Widget'", drift[0], f"要披露被显示的英文标题：{drift[0]}")
            self.assertIn("部件", drift[0], "要披露台账里被挡住的那份中文")
            # 合法形态：台账同样留英文（真·产品名）→ 不是漂移
            bodies["v\t" + a]["title"] = "Widget"
            write()
            self.assertEqual(crawler_llm_intel.find_title_drift(root), [],
                             "台账也留英文时不该报警")
            # 无台账行的英文标题（单页锚点等）同样不归它管
            (root / "llm-news/v.md").write_text(f"3. [Solo]({a})\n", encoding="utf-8")
            self.assertEqual(crawler_llm_intel.find_title_drift(root), [])

    def test_title_drift_guard_follows_identity_not_visible_link(self):
        """带 `<!--url:-->` 的行必须按**身份**查台账，可见链接被截断不算数。

        过去这道闸拿 group(2)（可见链接）当 join 键，而 `parse_archived_articles` 与
        `fetch_bodies` 都以 group(5) 为身份：实测已提交归档里 54 行 ident≠可见链接、
        其中 47 行在台账里查不到 —— 全是单页变更日志的切片行，可见链接被截到 `…`、
        身份带完整锚点，闸对它们整片失明。这格照抄那个形态。
        """
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            (root / "docs/feeds").mkdir(parents=True)
            ident = "https://ai.google.dev/gemini-api/docs/changelog?hl=zh-cn#gemini-4-argon"
            shown = "https://ai.google.dev/gemini-api/docs/changelog?hl=z..."
            (root / "llm-news/google_gemini.md").write_text(
                f"1. [Gemini 4 Argon 正式]({shown})（2026-10-01） "
                f"<!--url:{ident}-->\n", encoding="utf-8")
            (root / "docs/feeds/bodies.json").write_text(
                json.dumps({"count": 1, "bodies": {
                    "google_gemini\t" + ident: {"title": "Gemini 4 Argon 正式发布说明"}}},
                    ensure_ascii=False), encoding="utf-8")

            # 正例：归档显示英文锚文本、台账身份行有中文 → 必须报警
            (root / "llm-news/google_gemini.md").write_text(
                f"1. [Gemini 4 Argon]({shown})（2026-10-01） <!--url:{ident}-->\n",
                encoding="utf-8")
            drift = crawler_llm_intel.find_title_drift(root)
            self.assertEqual(len(drift), 1, f"按身份查台账才抓得到：{drift}")
            self.assertIn("Gemini 4 Argon 正式发布说明", drift[0])

            # 反例：台账那边也是英文 → 合规
            (root / "docs/feeds/bodies.json").write_text(
                json.dumps({"count": 1, "bodies": {
                    "google_gemini\t" + ident: {"title": "Gemini 4 Argon"}}},
                    ensure_ascii=False), encoding="utf-8")
            self.assertEqual(crawler_llm_intel.find_title_drift(root), [],
                             "台账那边同样留英文时不算漂移")


    # -- 守卫 7（实产物）：body_sha 必须与磁盘正文对得上 ----------------------
    def test_committed_corpus_body_sha_matches_body(self):
        """语料文件 frontmatter 的 `body_sha` 缺行或指向旧正文，都在这里拦下。

        为什么单独一道：`validate_bodies` 管的是「有没有编造正文」，而 sha 假账不会
        让产物说谎——它只会让「洗稿后重算 sha」这条规矩悄悄失效（实测 bootstrap 落库
        的 1649 个文件根本没写这行，另有 452 个的 sha 对不上现存正文）。
        """
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        ledger = repo / "docs/feeds/bodies.json"
        if not ledger.exists():
            self.skipTest("仓库无 bodies.json，跳过实产物校验")
        bodies = ft.load_bodies(ledger)
        errs = ft.corpus_body_sha_mismatches(repo, bodies)
        self.assertEqual(errs, [], f"body_sha 与磁盘正文对不上：{errs[:5]}")
        # 形状证人：扫描器确实在逐个数文件，不是靠空集蒙绿
        n = sum(1 for e in bodies.values()
                for rel in (e.get("zh_path"), e.get("en_path"))
                if rel and (repo / rel).exists())
        self.assertGreater(n, 3000, f"实产物扫描没覆盖到语料规模（只看了 {n} 个文件）")

    def test_repair_body_sha_adds_fixes_and_the_guard_bites(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key = "openai\thttps://openai.com/x"
            bodies = {key: {"slug": "abc123", "en_status": "ok", "zh_status": "translated",
                            "translator": "agent",
                            "en_path": "docs/articles/openai/abc123.en.md",
                            "zh_path": "docs/articles/openai/abc123.md"}}
            body = "# 标题\n\n正文。"
            want = ft.body_sha_of(body)
            # 三种形态：缺行 / sha 是旧版本的 / 已经对
            ft.write_body_doc(root / "docs/articles/openai/abc123.md",
                              {"vendor": "openai", "title": "标题", "lang": "zh",
                               "translator": "agent", "status": "translated"}, body)
            ft.write_body_doc(root / "docs/articles/openai/abc123.en.md",
                              {"vendor": "openai", "title": "Title", "lang": "en",
                               "status": "ok", "body_sha": "deadbeefcafe"}, body)
            self.assertEqual(len(ft.corpus_body_sha_mismatches(root, bodies)), 2)
            stats = ft.repair_body_sha(root, bodies)
            self.assertEqual((stats["added"], stats["fixed"], stats["checked"]), (1, 1, 2), stats)
            self.assertEqual(ft.corpus_body_sha_mismatches(root, bodies), [])
            # 幂等：第二次不动任何文件
            self.assertEqual(ft.repair_body_sha(root, bodies), {"added": 0, "fixed": 0, "checked": 2})
            # 修完必须是「正文逐字未动 + sha 落在闭块之前」
            fm, kept = ft.read_body_doc(root / "docs/articles/openai/abc123.md")
            self.assertEqual(kept, body, "回填不许动正文")
            self.assertEqual(fm["body_sha"], want)
            self.assertEqual(fm["translator"], "agent", "其他字段逐字保全")
            # 诱饵：正文被改掉而 sha 没跟上，这道闸必须变红（不是静默放行）
            p = root / "docs/articles/openai/abc123.md"
            p.write_text(p.read_text(encoding="utf-8").replace("正文。", "正文被改了。"),
                         encoding="utf-8", newline="\n")
            errs = ft.corpus_body_sha_mismatches(root, bodies)
            self.assertEqual(len(errs), 1, f"篡改正文必须被拦下：{errs}")
            self.assertIn("abc123.md", errs[0])


class TestTranslateBodyMt(unittest.TestCase):
    """正文机器翻译：按块处理、代码块原样保留、失败块留原文、结构不塌。"""

    def _patch_gtx(self, fn):
        patcher = mock.patch.object(provider_profiles, "_gtx_translate", fn)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_code_block_preserved_verbatim(self):
        self._patch_gtx(lambda t, timeout=8.0: "【" + t + "】")
        md = "Intro para.\n\n```python\nprint('keep')  # 别译\n```\n\nTail para."
        out = provider_profiles.translate_body_to_zh(md)
        self.assertIn("print('keep')  # 别译", out)
        self.assertNotIn("【print", out, "代码块内容不得被翻译")
        self.assertIn("【Intro para.", out, "散文块应被送去翻译")

    def test_failed_chunk_keeps_original(self):
        # 两块散文被中间的代码块分开 → 各自独立成块；gtx 只对含 B 的块失败 → 该块留原文
        def gtx(t, timeout=8.0):
            return None if "Bad B" in t else "中" + t
        self._patch_gtx(gtx)
        out = provider_profiles.translate_body_to_zh("Good A here\n\n```\ncode\n```\n\nBad B here")
        self.assertIn("中Good A here", out, "成功块被翻译")
        self.assertIn("Bad B here", out, "失败块留原文，绝不吞")
        self.assertNotIn("中Bad B", out)
        self.assertIn("```\ncode\n```", out, "中间代码块原样")

    def test_blank_lines_between_blocks_not_collapsed(self):
        self._patch_gtx(lambda t, timeout=8.0: "T:" + t)
        md = "para one\n\n```\ncode\n```\n\npara two"
        out = provider_profiles.translate_body_to_zh(md)
        self.assertIn("```\ncode\n```", out, "代码块前后空行/围栏不能被吞掉")

    def test_empty_input_passthrough(self):
        self.assertEqual(provider_profiles.translate_body_to_zh(""), "")
        self.assertEqual(provider_profiles.translate_body_to_zh("   "), "   ")

    def test_brand_transliterations_restored_in_body(self):
        """正文机翻也要回正品牌：`克劳德作品`/`拥抱脸部`/`法学硕士` 不是可交付译文。"""
        self._patch_gtx(lambda t, timeout=8.0:
                        "选择克劳德作品 5.5，在拥抱脸部上跑法学硕士。"
                        if "Claude Opus" in t else t)
        out = provider_profiles.translate_body_to_zh(
            "Claude Opus 5.5 runs on Hugging Face with the LLM.")
        self.assertIn("Claude Opus 5.5", out)
        self.assertIn("Hugging Face", out)
        self.assertIn("LLM", out)
        self.assertNotIn("克劳德", out)
        self.assertNotIn("拥抱脸", out)
        self.assertNotIn("法学硕士", out)

    def test_body_restore_requires_exact_case_in_source(self):
        """`Modular` 的小写普通词不能当品牌：正文里 modular 遍地都是。"""
        self._patch_gtx(lambda t, timeout=8.0: "这是一个模块化平台。" if "platform" in t else t)
        lower = provider_profiles.translate_body_to_zh("This is a modular platform.")
        self.assertIn("模块化", lower, "小写 modular 是普通词，不得回正成品牌")
        upper = provider_profiles.translate_body_to_zh("Modular platform")
        self.assertIn("Modular", upper, "英文源写的是品牌 Modular 时必须回正")

    def test_brand_restore_never_touches_code_fence(self):
        self._patch_gtx(lambda t, timeout=8.0: "正文里的克劳德。" if "Claude" in t else t)
        out = provider_profiles.translate_body_to_zh(
            "Claude in prose.\n\n```\n克劳德 in code\n```")
        self.assertIn("正文里的Claude。", out)
        self.assertIn("克劳德 in code", out, "``` 内部一个字都不动")

    def test_link_target_not_sent_and_restored(self):
        """gtx 会翻 URL 路径（managed-agents → management-agents），链接目标必须绕开它。"""
        sent: list[str] = []

        def gtx(t, timeout=8.0):
            sent.append(t)
            return t.replace("See", "请看")

        self._patch_gtx(gtx)
        out = provider_profiles.translate_body_to_zh(
            "See the [Claude docs](https://example.com/managed-agents?x=1) for details.")
        self.assertIn("](https://example.com/managed-agents?x=1)", out,
                      "链接目标必须逐字还原")
        self.assertNotIn("example.com", sent[0], "链接目标不得送进 gtx")
        self.assertIn("请看", out, "散文照常翻译")

    def test_link_title_kept(self):
        self._patch_gtx(lambda t, timeout=8.0: t.replace("See", "看"))
        out = provider_profiles.translate_body_to_zh(
            'See [docs](https://e.com/a "Docs") now.')
        self.assertIn('](https://e.com/a "Docs")', out)

    def test_inline_code_not_sent_to_gtx(self):
        sent: list[str] = []

        def gtx(t, timeout=8.0):
            sent.append(t)
            return "运行命令即可。"

        self._patch_gtx(gtx)
        out = provider_profiles.translate_body_to_zh(
            "Run `kubectl apply -f x.yaml` now.")
        self.assertIn("`kubectl apply -f x.yaml`", out)
        self.assertNotIn("kubectl", sent[0], "行内代码不得送进 gtx")

    def test_bare_url_and_autolink_preserved(self):
        self._patch_gtx(lambda t, timeout=8.0: "访问链接。")
        out = provider_profiles.translate_body_to_zh(
            "Visit https://example.com/production/uploads/a.png and "
            "<https://e.com/managed-agents> now.")
        self.assertIn("https://example.com/production/uploads/a.png", out)
        self.assertIn("<https://e.com/managed-agents>", out)

    def test_image_url_preserved(self):
        self._patch_gtx(lambda t, timeout=8.0: "图片：" + t)
        out = provider_profiles.translate_body_to_zh(
            "An image: ![Claude logo](https://cdn.example.com/product/uploads/logo.png) here.")
        self.assertIn("](https://cdn.example.com/product/uploads/logo.png)", out)

    def test_placeholder_survives_gtx_spacing_and_case(self):
        self._patch_gtx(lambda t, timeout=8.0:
                        t.replace("ZZTOK0ZZ", "zz tok 0 zz").replace("See", "看"))
        out = provider_profiles.translate_body_to_zh("See [x](https://e.com/a-b) now.")
        self.assertIn("](https://e.com/a-b)", out)
        self.assertNotIn("tok", out.lower(), "占位不得漏进正文")

    def test_dropped_placeholder_falls_back_to_english_chunk(self):
        self._patch_gtx(lambda t, timeout=8.0: "译文丢了链接。")
        out = provider_profiles.translate_body_to_zh("Read [docs](https://e.com/a-b) now.")
        self.assertIn("[docs](https://e.com/a-b)", out, "占位被吞时整块回退原文")
        self.assertNotIn("译文丢了链接。", out)


class TestMtBodiesCli(unittest.TestCase):
    """crawler main(["--mt-bodies"])：走机翻回调、标 translator=mt、无 key 也能跑。"""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self._orig_root = crawler_llm_intel._repo_root
        crawler_llm_intel._repo_root = lambda: self.root
        self.slug = "mt12ab34cd56"
        (self.root / "docs/feeds").mkdir(parents=True)
        (self.root / "docs/articles/openai").mkdir(parents=True)
        en_rel = f"docs/articles/openai/{self.slug}.en.md"
        ft.write_body_doc(self.root / en_rel, {"status": "ok", "url": "https://a/p", "title": "Eng",
                                               "original_title": "Original: AI & APIs"},
                          "This is an English article body with plenty of words here.")
        bodies = {f"openai\thttps://a/p": {"slug": self.slug, "en_path": en_rel,
                  "en_status": "ok", "zh_path": "", "zh_status": "", "translator": "",
                  "title": "中文标题", "date": "", "captured": ""}}
        ft.save_bodies(self.root / "docs/feeds/bodies.json", bodies)

    def tearDown(self):
        crawler_llm_intel._repo_root = self._orig_root
        self.temp.cleanup()

    def test_writes_mt_translation_and_marks_mt(self):
        # MT 用 gtx，无需任何 key；这里 mock translate_body_to_zh 返回中文
        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               return_value="这是一篇中文正文的完整机翻内容。"):
            rc = crawler_llm_intel.main(["--mt-bodies"])
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        e = saved["openai\thttps://a/p"]
        self.assertEqual(e["zh_status"], "translated")
        self.assertEqual(e["translator"], "mt")
        fm, zh = ft.read_body_doc(self.root / e["zh_path"])
        self.assertEqual(fm["translator"], "mt")
        self.assertEqual(fm["original_title"], "Original: AI & APIs")
        self.assertEqual(zh, "这是一篇中文正文的完整机翻内容。")

    def test_gtx_failure_leaves_pending_no_crash(self):
        # translate_body_to_zh 原样退回（gtx 全失败）→ 校验不过 → 留 pending、不崩、不写坏
        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               side_effect=lambda b, **_kw: b):   # 返回英文原文 = 没翻
            rc = crawler_llm_intel.main(["--mt-bodies"])
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(saved["openai\thttps://a/p"]["zh_status"], "")
        self.assertEqual(ft.pending_translation_keys(saved), ["openai\thttps://a/p"])

    def test_fences_preserved_from_input_through_written_translation(self):
        ledger = self.root / "docs/feeds/bodies.json"
        key = "openai\thttps://a/p"
        en_path = self.root / ft.load_bodies(ledger)[key]["en_path"]
        prose = "Here is how the examples work."
        translated = "下面介绍这些示例的用途。"
        start = "  ```\nfirst()  \n```"
        middle = "~~~~python\n" + "print('untranslated example')\n" * 30 + "~~~~"
        nested = "````markdown\n```python\ninside()\n```\n````"
        end = "```\nlast()\n```  "
        blocks = [start, prose, middle, prose, nested, prose, end]
        ft.write_body_doc(en_path, {"status": "ok", "url": "https://a/p"}, "\n\n".join(blocks))

        with mock.patch.object(provider_profiles, "_gtx_translate", return_value=translated) as gtx:
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
        self.assertEqual([call.args[0] for call in gtx.call_args_list], [prose] * 3)
        e = ft.load_bodies(ledger)[key]
        self.assertEqual(e["translator"], "mt")
        _, body = ft.read_body_doc(self.root / e["zh_path"])
        self.assertEqual(body, "\n\n".join(translated if block == prose else block for block in blocks))

    def test_budget_is_shared_with_mt_bodies(self):
        """--mt-bodies 也吃同一个墙钟开关：默认与 --ai-bodies 同值，显式 0 关闭。"""
        seen = []

        def fake(root, bodies, translate, **kw):
            seen.append(kw.get("budget_seconds"))
            return 0

        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               return_value="这是一篇中文正文的完整机翻内容。"), \
             mock.patch.object(ft, "translate_bodies_llm", side_effect=fake):
            self.assertEqual(crawler_llm_intel.main(["--mt-bodies"]), 0)
            self.assertEqual(crawler_llm_intel.main(
                ["--mt-bodies", "--ai-bodies-budget-seconds", "300"]), 0)
            self.assertEqual(crawler_llm_intel.main(
                ["--mt-bodies", "--ai-bodies-budget-seconds", "0"]), 0)
        self.assertEqual(seen, [900, 300, 0])

    def test_request_finishing_after_deadline_leaves_whole_article_pending(self):
        ledger = self.root / "docs/feeds/bodies.json"
        key = "openai\thttps://a/p"
        en_path = self.root / ft.load_bodies(ledger)[key]["en_path"]
        ft.write_body_doc(en_path, {"status": "ok", "url": "https://a/p"},
                          "First paragraph.\n\n```\ncode()\n```\n\nLast paragraph.")
        elapsed = 0.0
        timeouts = []

        def translate(_text, timeout):
            nonlocal elapsed
            timeouts.append(timeout)
            elapsed += 9.0 if len(timeouts) == 1 else 2.0
            return "这是一段完整的中文译文内容。"

        with mock.patch.object(ft.time, "monotonic", side_effect=lambda: elapsed), \
             mock.patch.object(provider_profiles, "_gtx_translate", side_effect=translate):
            self.assertEqual(crawler_llm_intel.main(
                ["--mt-bodies", "--ai-bodies-budget-seconds", "10"]), 0)
        self.assertEqual(timeouts, [8.0, 1.0])
        self.assertEqual(ft.pending_translation_keys(ft.load_bodies(ledger)), [key])
        self.assertFalse(en_path.with_name(en_path.name.replace(".en.md", ".md")).exists())

    def test_budget_exhausted_leaves_body_pending(self):
        """墙钟到点即停：不写半篇、不崩，正文留 pending。"""
        clock = {"t": 0.0}

        def tick():
            clock["t"] += 5.0           # 每次读数推进 5s，1s 预算必然在首篇前到点
            return clock["t"]

        with mock.patch.object(provider_profiles, "translate_body_to_zh",
                               return_value="这是一篇中文正文的完整机翻内容。"), \
             mock.patch.object(ft.time, "monotonic", side_effect=tick):
            rc = crawler_llm_intel.main(
                ["--mt-bodies", "--ai-bodies-budget-seconds", "1"])
        self.assertEqual(rc, 0)
        saved = ft.load_bodies(self.root / "docs/feeds/bodies.json")
        self.assertEqual(ft.pending_translation_keys(saved), ["openai\thttps://a/p"],
                         "到点不再开译，剩余留 pending 而不是写残篇")

class TestTranslationQc(unittest.TestCase):
    """翻译批次 QC：代码块逐字、URL 多重集、U+FFFD；只读。"""

    def _pair(self, root, rel, en, zh, *, url="https://v.example/a"):
        en_rel = str(Path(rel).with_suffix(".en.md")).replace("\\", "/")
        ft.write_body_doc(root / rel, {
            "vendor": "v", "title": "T", "original_title": "T", "url": url,
            "date": "", "lang": "zh", "captured": "", "extractor": "readability-v1",
            "translator": "agent", "status": "translated", "body_sha": ft.body_sha_of(zh),
        }, zh)
        ft.write_body_doc(root / en_rel, {
            "vendor": "v", "title": "T", "original_title": "T", "url": url,
            "date": "", "lang": "en", "captured": "", "extractor": "readability-v1",
            "translator": "", "status": "ok", "body_sha": ft.body_sha_of(en),
        }, en)

    def _run(self, en, zh, *, links_advisory=False):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, en, zh)
            res = ft.translation_qc(root, [rel], links_advisory=links_advisory)
        self.assertEqual(res["checked"], 1, "夹具必须真的被检查到，零检查不算通过")
        return res

    def test_good_pair_has_no_issues(self):
        res = self._run(
            "Intro.\n\n```py\nprint(1)\n```\n\n[other](https://v.example/other)",
            "介绍。\n\n```py\nprint(1)\n```\n\n[其它](https://v.example/other)")
        self.assertEqual(res["hard"], 0, res["files"])
        self.assertEqual(res["warn"], 0, res["files"])

    def test_known_original_is_required_and_machine_writers_must_copy_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "Intro.", "介绍。")
            fm, body = ft.read_body_doc(root / rel)
            for translator, original, hard in (("mt", "", 1), ("llm", "Wrong", 1),
                                               ("agent", "", 1), ("agent", "Verified", 0)):
                with self.subTest(translator=translator, original=original):
                    ft.write_body_doc(root / rel, dict(fm, translator=translator,
                                                       original_title=original), body)
                    res = ft.translation_qc(root, [rel], links_advisory=True)
                    self.assertEqual(res["hard"], hard, res["files"])
                    if hard:
                        self.assertIn("original_title", res["files"][0]["hard"][0])

    def test_changed_code_block_is_hard(self):
        res = self._run("Intro.\n\n```py\nprint(1)\n```", "介绍。\n\n```py\nprint(2)\n```")
        self.assertEqual(res["hard"], 1, res["files"])
        self.assertIn("代码块", res["files"][0]["hard"][0])

    def test_groq_diff_table_cannot_hide_missing_code_in_either_language(self):
        url = "https://github.com/groq/groq-changelog/commit/" + "a" * 40
        table = "|  | `29` | `+```curl` |"
        with tempfile.TemporaryDirectory() as d:
            root, rel = Path(d), "docs/articles/groq/a.md"
            for en, zh, expected in ((table, "示例", 1), ("Example", table, 1),
                                     (table, table, 2), ("plain", "普通段落", 0)):
                self._pair(root, rel, en, zh, url=url)
                issues = ft.translation_qc_pair(root, rel)["hard"]
                self.assertEqual(len(issues), expected, issues)
                self.assertTrue(all("差异表" in issue for issue in issues))

    def test_code_block_count_mismatch_is_hard(self):
        res = self._run("Intro.\n\n```py\nprint(1)\n```",
                        "介绍。\n\n```py\nprint(1)\n```\n\n```\nextra\n```")
        self.assertIn("代码块数量", res["files"][0]["hard"][0])

    def test_fence_contents_keep_trailing_spaces_and_inner_markers(self):
        for marker in ("````", "~~~"):
            with self.subTest(marker=marker):
                en = f"Intro.\n\n{marker}md\n```\nline  \n```\n{marker}"
                zh = en.replace("Intro.", "介绍。").replace("line  ", "line")
                res = self._run(en, zh)
                self.assertEqual(res["hard"], 1, res["files"])
                self.assertIn("第 1 个代码块", res["files"][0]["hard"][0])

    def test_links_can_be_advisory_without_weakening_code_check(self):
        res = self._run(
            "Intro.\n\n```\na\n```\n\n[old](https://v.example/old)",
            "介绍。\n\n```\nb\n```\n\n[新](https://v.example/new)",
            links_advisory=True)
        self.assertEqual(res["hard"], 1, res["files"])
        self.assertEqual(res["warn"], 2, res["files"])

    def test_incremental_paths_cover_committed_and_local_edits(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", d, *args], stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8").strip()

            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.test")
            git("config", "commit.gpgsign", "false")
            git("commit", "--allow-empty", "-qm", "base")
            base = git("rev-parse", "HEAD")
            corpus = root / "docs/articles/v"
            corpus.mkdir(parents=True)
            for name in ("committed.md", "deleted.md", "ignore.en.md"):
                (corpus / name).write_text(name, encoding="utf-8")
            git("add", "--", "docs/articles")
            git("commit", "-qm", "new corpus")
            (corpus / "deleted.md").unlink()
            (corpus / "untracked space.md").write_text("local", encoding="utf-8")
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root),
                             ["docs/articles/v/untracked space.md"])
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root, base),
                             ["docs/articles/v/committed.md", "docs/articles/v/untracked space.md"])
            with self.assertRaises(subprocess.CalledProcessError):
                crawler_llm_intel._changed_corpus_paths(root, "missing-base")

    def test_incremental_qc_checks_translation_when_only_english_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "Intro.", "介绍。")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "docs/articles"], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.test",
                            "-c", "commit.gpgsign=false", "commit", "-qm", "baseline"], cwd=root, check=True)

            en_path = (root / rel).with_suffix(".en.md")
            fm, en = ft.read_body_doc(en_path)
            en += "\n\n```py\nprint(1)\n```"
            ft.write_body_doc(en_path, dict(fm, body_sha=ft.body_sha_of(en)), en)
            buf = io.StringIO()
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(buf):
                rc = crawler_llm_intel.main(["--translation-qc"])
            self.assertEqual(rc, 1, buf.getvalue())
            self.assertIn(rel, buf.getvalue())
            self.assertIn("HARD 代码块数量", buf.getvalue())

            self._pair(root, rel, en, "介绍。\n\n```py\nprint(1)\n```")
            self.assertEqual(crawler_llm_intel._changed_corpus_paths(root), [rel])

    def test_extra_url_is_hard_missing_url_is_warn(self):
        res = self._run(
            "Intro.\n\n[keep](https://v.example/keep)\n\n[drop](https://v.example/drop)",
            "介绍。\n\n[保留](https://v.example/keep)\n\n[多出](https://v.example/new)")
        msgs = res["files"][0]["hard"] + res["files"][0]["warn"]
        self.assertTrue(any("多出" in m for m in msgs), msgs)
        self.assertTrue(any("未出现" in m for m in msgs), msgs)

    def test_self_anchor_links_do_not_count_as_missing(self):
        res = self._run(
            "Intro.\n\n[top](https://www.v.example/a#section)\n\n[other](https://v.example/other)",
            "介绍。\n\n[其它](https://v.example/other)")
        self.assertEqual(res["warn"], 0, res["files"])

    def test_cli_accepts_common_adjective_that_matches_brand(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "# Simpler, Clearer, and More Modular", "# 更简单、更清晰、更模块化")
            buf = io.StringIO()
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(buf):
                rc = crawler_llm_intel.main(["--translation-qc", "--qc-path", rel])
            self.assertEqual(rc, 0, buf.getvalue())
            self.assertIn("HARD 0", buf.getvalue())

    def test_replacement_character_is_hard(self):
        res = self._run("Intro.", "介绍\ufffd。")
        self.assertEqual(res["hard"], 1, res["files"])
        self.assertIn("U+FFFD", res["files"][0]["hard"][0])

    def test_no_english_source_is_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/native.md"
            ft.write_body_doc(root / rel, {
                "vendor": "v", "title": "T", "url": "https://v.example/a", "lang": "zh",
                "translator": "native", "status": "translated", "body_sha": ft.body_sha_of("中文"),
            }, "中文")
            res = ft.translation_qc(root, [rel])
        self.assertEqual(res["checked"], 0)
        self.assertEqual(res["skipped"], 1)

    def test_cli_returns_nonzero_on_hard_issue(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            rel = "docs/articles/v/a.md"
            self._pair(root, rel, "```py\nprint(1)\n```", "```py\nprint(2)\n```")
            buf = io.StringIO()
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(buf):
                rc = crawler_llm_intel.main(["--translation-qc", "--qc-path", rel])
            self.assertEqual(rc, 1, buf.getvalue())
            self.assertIn("HARD 1", buf.getvalue())


def _url_targets(text):
    """正文里所有链接目标 `(url)`，按出现顺序（用来钉「URL 多重集不变」这条不变量）。"""
    import re as _re
    return _re.findall(r"\]\(([^)]*)\)", text)


class TestPageFurnitureStrip(unittest.TestCase):
    """中文正文落盘口的页面家具清洗：只删站件，不删正文。

    证人按「该红的红在该处」验：删家具的规则、留文献清单的规则、栅栏内部的豁免，
    各自有独立的断言，放宽任何一条都会有一格变红。
    """

    def test_labels_cta_and_tag_values_gone_prose_untouched(self):
        body = "\n".join([
            "# 推出 Meta VR Glasses",
            "",
            "我们把影院装进了一副 100 克的眼镜里。",
            "",
            "分类",
            "",
            ":",
            "",
            "Meta",
            "",
            "产品新闻",
            "",
            "标签：",
            "",
            "AI",
            "",
            "下载全部图片",
            "",
            "分享本文",
            "",
            "联系销售",
        ])
        out = ft.strip_page_furniture(body, "https://about.fb.com/news/2026/08/vr-glasses/")
        self.assertIn("我们把影院装进了一副 100 克的眼镜里。", out)
        self.assertIn("# 推出 Meta VR Glasses", out)
        for gone in ("分类", "标签：", "下载全部图片", "分享本文", "联系销售", "产品新闻"):
            self.assertNotIn(gone, out, f"{gone} 是站件，该删")
        self.assertNotIn("\nAI\n", out, "标签值也该随标签一起走")

    def test_case_study_metrics_and_unbounded_tags_are_kept(self):
        body = "\n\n".join([
            "# 客户案例", "公司规模:", "大型企业", "区域:", "北美", "行业:", "科技",
            "产品:", "Codex", "10x to 20x", "开发速度提升", "正在加载…", "## 交付结果",
        ])
        out = ft.strip_page_furniture(body, "https://openai.com/index/wasmer/")
        self.assertEqual(out, body.replace("正在加载…\n", ""))

        body = "# 指南\n\n标签：\n\n短段落\n\n## 后续"
        out = ft.strip_page_furniture(body, "https://about.fb.com/news/2026/08/vr-glasses/")
        self.assertIn("短段落", out)

    def test_hf_html_only_skips_identified_template_widgets(self):
        url = "https://huggingface.co/papers/2605.27209"
        widgets = """
          <div class="SVELTE_HYDRATER contents" data-target="UpvoteControl">
            <div>Upvote 12</div><dialog><ul><li><a href="/voter">Voter</a></li></ul></dialog>
          </div>
          <div class="SVELTE_HYDRATER contents" data-target="BlogAuthorsByline">
            <div><a href="/alice"><img alt="Alice's avatar" src="/avatars/a.svg"></a>
            <span class="fullname">Alice</span><span>alice</span></div>
          </div>
          <div class="flex items-center">
            <a href="/login?next=%2Fpapers%2F2605.27209"><div>Upvote <span>12</span></div></a>
            <ul><li><a href="/u1"><img src="/avatars/u1.svg"></a></li></ul>
          </div>
          <label><input type="file"><div>Upload images, audio, and videos by dragging in the
            text input, pasting, or <span>clicking here</span>.</div>
            <div>Tap or paste here to upload images</div></label>
          <p>· <a href="/join?next=%2Fpapers%2F2605.27209">Sign up</a> or
            <a href="/login?next=%2Fpapers%2F2605.27209">log in</a> to comment</p>
        """
        article = ("<h1>Article headline</h1><p>" + "Article prose has technical details. " * 10
                   + "</p><h3>Community</h3><p>Author reply.</p>" + widgets
                   + '<div data-target="UpvoteControl"><p>Example content.</p></div>'
                   + '<div data-target="BlogAuthorsByline"><p>Author bio section.</p></div>'
                   + "<pre>hf papers read 2605.27209</pre><p>Author credit.</p>")
        html = f"<article>{article}</article>"
        out = ft.extract_article_markdown(html, url)["markdown"]
        for removed in ("Upvote 12", "/voter", "/alice", "Alice", "/u1",
                        "dragging in the", "upload images", "to comment"):
            self.assertNotIn(removed, out)
        for kept in ("### Community", "Author reply.", "Example content.", "Author bio section.",
                     "hf papers read 2605.27209", "Author credit."):
            self.assertIn(kept, out)
        self.assertIn("Upvote 12", ft.extract_article_markdown(
            html, "https://example.com/papers/2605.27209")["markdown"])

    def test_preview_reports_line_and_inline_link_changes_without_writing(self):
        url = "https://huggingface.co/blog/x"
        body = ("[返回博客](https://huggingface.co/blog)\n\n# 标题\n\n"
                "[文档 (opens in a new window)](https://example.com)\n\n"
                "```text\n[返回博客](https://huggingface.co/blog)\n```")
        changes, errors = ft.preview_furniture(body, url)
        self.assertEqual(errors, [])
        self.assertEqual(changes, [
            (0, "R12", "", ["https://huggingface.co/blog"]),
            (4, "INLINE", "[文档](https://example.com)", []),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel = "docs/articles/huggingface/x.md"
            doc = root / rel
            ft.write_body_doc(doc, {"url": url}, body)
            original = doc.read_bytes()
            with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                rc = crawler_llm_intel.main(["--furniture-preview", "--furniture-path", rel,
                                            "--furniture-rule", "r12"])
            self.assertEqual(rc, 0)
            self.assertEqual(doc.read_bytes(), original)
            self.assertIn("R12:", output.getvalue())
            self.assertNotIn("INLINE", output.getvalue())

    def test_code_fence_interior_never_touched(self):
        body = "\n".join([
            "# 指南",
            "",
            "```text",
            "联系销售",
            "## 继续阅读",
            "分类",
            "```",
        ])
        self.assertEqual(ft.strip_page_furniture(body), body,
                         "代码块里的同样的字串是内容，动一个字都不行")

    def test_category_breadcrumb_heading_before_title_removed(self):
        """AWS 博客的分类面包屑（整行只有一个链接的二级标题）在 H1 之前是站件。

        边界两条：同一形状出现在 H1 之后是正常的小标题链接（实测 CloudWatch 条目），
        以及没有 H1 的文档不猜边界、整块不动。
        """
        crumb = "## [Artificial Intelligence](https://aws.amazon.com/blogs/machine-learning/)"
        body = "\n".join([
            crumb,
            "",
            "# Meta ads is now available in AWS Quick",
            "",
            "Marketers have never had more data to act on.",
        ])
        out = ft.strip_page_furniture(body)
        self.assertNotIn("Artificial Intelligence", out, "分类面包屑该删")
        self.assertIn("# Meta ads is now available in AWS Quick", out)
        self.assertIn("Marketers have never had more data to act on.", out)

        in_body = "\n".join([
            "# 排查日志",
            "",
            "### [Creating a CloudWatch alarm from Logs Insights](https://example.com/a)",
            "",
            "正文段落。",
        ])
        self.assertEqual(ft.strip_page_furniture(in_body), in_body,
                         "H1 之后的标题链接是正文，不能删")

        no_h1 = "\n".join([
            crumb,
            "",
            "没有标题的片段。",
        ])
        self.assertEqual(ft.strip_page_furniture(no_h1), no_h1,
                         "没有 H1 就没有边界，不猜")

    def test_bibliography_under_further_reading_survives(self):
        # 同一个「延伸阅读」标题：文献清单（没有卡片日期）不是推荐区
        body = "\n".join([
            "# 文章",
            "",
            "正文段落，讲清了方法。",
            "",
            "### 延伸阅读",
            "",
            "- Rolnick et al. (2019) - Tidy RLHF",
            "- Strubell et al. (2019) - Energy and Policy",
        ])
        out = ft.strip_page_furniture(body)
        self.assertIn("### 延伸阅读", out)
        self.assertIn("Rolnick et al.", out)

    def test_dated_reading_list_keeps_titles_and_links(self):
        body = "\n".join([
            "# 公告", "", "正文。", "", "## 继续阅读", "",
            "[GPT-6 开发实用指南](https://example.com/guide)",
            "产品2026年10月2日",
            "[DevDay 2026 回顾](https://example.com/devday)",
            "公司2026年9月29日",
        ])
        self.assertEqual(ft.strip_page_furniture(body), body)

    def test_nav_word_only_before_first_heading(self):
        body = "\n".join(["产品", "# 隆重推出 AgentKit", "", "我们把产品交付给你。", "", "产品"])
        out = ft.strip_page_furniture(body)
        self.assertEqual(out.split("\n")[0].strip(), "# 隆重推出 AgentKit",
                         "标题之前的导航词该删")
        self.assertIn("产品", out.split("\n")[-1], "正文里出现的同一个词不许删")

    def test_concatenated_furniture_only_dropped_on_its_site(self):
        for host, line in (
                ("about.fb.com", "November 12, 2026" * 2),
                ("about.fb.com", "2026 年 10 月 28 日" * 2),
                ("about.fb.com", "2026年11月17日" * 2),
                ("about.fb.com", "十一月 18, 2026" * 2),
                ("about.fb.com", "0.25× 0.5× 1× 1.25× 1.5× 2×"),
                ("openai.com", "ChatGPT for Academic Researchers" * 3),
        ):
            with self.subTest(host=host, line=line):
                body = f"# 标题\n\n{line}\n\n正文。"
                self.assertEqual(ft.strip_page_furniture(body, f"https://{host}/news"),
                                 "# 标题\n\n\n正文。")
                self.assertEqual(ft.strip_page_furniture(body, f"https://{host}.example/news"), body)

    def test_repeat_rule_never_eats_separators_or_prose(self):
        body = "\n".join([
            "# 标题",
            "",
            "| a | b |",
            "| --- | --- |",
            "",
            "这句话里同一个词出现两次：very very good。",
            "",
            "2026 年 10 月 28 日",
            "警告：请勿关闭电源。" * 2,
            "这是一段完整的中文译文。" * 10,
            "transformers" * 3,
            "[A](https://x.example/a)" * 2,
            "0.5x 2x",
            "0.5× 2×",
            "我们支持 0.5× 与 2× 两档播放。",
            "",
            "```text",
            "aaaaaaaaaaaaaaaa",
            "```",
        ])
        for host in ("about.fb.com", "openai.com", "example.com"):
            with self.subTest(host=host):
                self.assertEqual(ft.strip_page_furniture(body, f"https://{host}/news"), body)

    def test_strip_is_idempotent(self):
        body = "\n".join(["# 标题", "正文。", "", "分类", "", ":", "", "Meta", "", "联系销售"])
        once = ft.strip_page_furniture(body)
        self.assertEqual(ft.strip_page_furniture(once), once)

    def test_mark_translated_strips_before_sha(self):
        # 落盘口洗过一次：body_sha 必须对得上**洗后**的正文，不然 sha 就成了假账
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key = "openai\thttps://openai.com/x"
            bodies = {key: {"slug": "abc123", "en_status": "ok", "en_path": "",
                           "zh_status": "", "zh_path": ""}}
            ft.mark_translated(root, bodies, key=key,
                                     zh_body_md="# 标题\n\n正文。\n\n联系销售\n",
                                     translator="agent", today="2026-10-10")
            p = root / "docs/articles/openai/abc123.md"
            fm, body = ft.read_body_doc(p)
            self.assertNotIn("联系销售", body)
            import hashlib
            self.assertEqual(fm["body_sha"],
                             hashlib.sha256(body.strip().encode("utf-8")).hexdigest()[:12])


    def test_inline_a11y_hint_gone_url_untouched(self):
        # 站方把无障碍提示塞进每个外链的显示文本里：这类不在「整行匹配」范围内，
        # 必须按链接结构切开处理
        line = ("欢迎获取我们的[微调 API⁠（在新窗口中打开）]"
                "(https://platform.openai.com/docs/guides/fine-tuning)看看")
        out = ft.strip_page_furniture(line)
        self.assertIn("https://platform.openai.com/docs/guides/fine-tuning", out)
        self.assertIn("[微调 API](", out)
        self.assertNotIn("在新窗口中打开", out)
        en = "Read the [report (opens in a new window)](https://a.example/x?q=1) now."
        out_en = ft.strip_page_furniture(en)
        self.assertIn("(https://a.example/x?q=1)", out_en, "URL 段一个字符都不许动")
        self.assertNotIn("opens in a new window", out_en)

    def test_inline_hint_never_touches_fence_or_prose_words(self):
        body = "\n".join([
            "# 标题",
            "",
            "我们建议在新窗口中打开这个页面以便对照。",
            "",
            "```text",
            "[label（在新窗口中打开）](https://x.example/y)",
            "```",
        ])
        out = ft.strip_page_furniture(body)
        self.assertIn("我们建议在新窗口中打开这个页面以便对照。", out, "句子里正常用这个词，不该动")
        self.assertIn("[label（在新窗口中打开）](https://x.example/y)", out, "代码块内的原样")

    # --- 锚点图标（显示文字全是不可见字符的链接）------------------------------
    # 判据只删「删了不减少指向」的那些，所以每条正向夹具都要配一条反向诱饵。

    def test_anchor_icon_gone_heading_text_kept(self):
        # 文档站标题旁的永久链接图标：`## 标题[零宽](本页#锚)`
        zhw = chr(0x200b)
        line = "## 非对称模型结构[%s](https://api-docs.example.com/news/n1#%s)" % (zhw, "标题")
        out = ft.strip_page_furniture(line, "https://api-docs.example.com/news/n1")
        self.assertEqual(out, "## 非对称模型结构")

    def test_invisible_link_kept_when_only_pointer(self):
        # 诱饵：同一条链接指向**别处**且正文里没别人指向它 —— 删了就丢引用，必须留着
        zwc = chr(0x200d)
        line = "- 详见 [%s](https://other.example.com/docs/x)" % zwc
        self.assertEqual(ft.strip_page_furniture(line, "https://page.example.com/y"), line,
                         "唯一指向别处的不可见链接不许删")

    def test_mirror_page_permalink_icon_gone(self):
        # 台账 URL 与图标基址不同站（anthropic 稿子里挂着 code.claude.com 的标题锚点）：
        # 锚点 slug 就等于本行标题文字，按构造就是这条标题的永久链接 → 可删
        zhw = chr(0x200b)
        line = "## [%s](https://code.example.com/docs/en/best-practices#use-cli-tools)" \
               "Use CLI tools" % zhw
        out = ft.strip_page_furniture(line, "https://www.anthropic.com/engineering/x")
        self.assertEqual(out, "## Use CLI tools")
        # 诱饵：锚点指向**别的**标题，就是真引用了，不许删
        decoy = "## [%s](https://code.example.com/docs/en/best-practices#set-up-hooks)" \
                "Use CLI tools" % zhw
        self.assertEqual(ft.strip_page_furniture(decoy,
                                                 "https://www.anthropic.com/engineering/x"),
                         decoy)

    def test_duplicate_icon_removed_without_losing_other_link(self):
        # 同一行里既有「重复目标」的图标（可删）又有「唯一指向别处」的图标（必须留）：
        # 只有这种混排才能单独证人「按 icons 集合逐条判定」那道闸——单条时开头的
        # `_has_inline_junk` 已经把整行挡掉了，判据坏了也测不出来
        zwc = chr(0x200d)
        line = ("- 见 [WGMMA Programming](https://d.example.com/wgmma/)"
                "[%s](https://d.example.com/wgmma/)"
                " 另见 [%s](https://only.example.com/x)" % (zwc, zwc))
        out = ft.strip_page_furniture(line, "https://page.example.com/y")
        self.assertIn("[WGMMA Programming](https://d.example.com/wgmma/)", out, "真链接原样")
        self.assertIn("[%s](https://only.example.com/x)" % zwc, out,
                      "同行里唯一指向别处的那条不许跟着删")
        self.assertNotIn("[%s](https://d.example.com/wgmma/)" % zwc, out, "重复的图标链接该删")
        import collections as _c
        want = _c.Counter(_url_targets(line))
        want["https://d.example.com/wgmma/"] -= 1        # 只少掉图标那一条的重复目标
        self.assertEqual(_c.Counter(_url_targets(out)), want, "只允许少掉那一条重复目标")

    def test_empty_alt_image_never_touched(self):
        # 实测踩过的坑：`![](x.png)` 的 alt 是空的，但它不是家具——曾被啃成 `!https://…`
        for line in ["- ![](https://cdn.example.com/a.png)",
                     "![](https://cdn.example.com/b.jpeg) 配图说明"]:
            self.assertEqual(ft.strip_page_furniture(line, "https://page.example.com/y"), line)

    def test_image_alt_hint_does_not_unimage_the_link(self):
        # 图片的 alt 里塞了无障碍提示：单独证人 `parts[idx-1].endswith("!")` 这道闸——
        # 没有它，摘完提示 alt 变空，会被当成「提示占满显示文字」改写成 `[url](url)`，图片没了
        line = "- ![⁠（在新窗口中打开）](https://cdn.example.com/a.png)"
        self.assertEqual(ft.strip_page_furniture(line, "https://page.example.com/y"), line)

    def test_anchor_icon_inside_fence_untouched(self):
        # 栅栏外也放一条同页图标，让 `icons` 非空、开头那道 early-return 不生效；
        # 这样栅栏豁免一旦失效，块内那行会被改走，证人不会白绿
        zhw = chr(0x200b)
        icon = "[%s](https://page.example.com/y#%s)" % (zhw, "小节")
        body = "\n".join([
            "# 标题",
            "",
            "```markdown",
            "## 小节%s小节" % icon,
            "```",
            "",
            "正文里也有一条%s在这里。" % icon,
        ])
        out = ft.strip_page_furniture(body, "https://page.example.com/y")
        self.assertIn("```markdown\n## 小节%s小节\n```" % icon, out, "代码块内的示例文档原样保留")
        self.assertIn("正文里也有一条在这里。", out, "块外那条按判据删掉")
        self.assertEqual(out.count(zhw), 1, "只剩块内那一个零宽字符")

    def test_hint_only_text_stays_a_link(self):
        # 显示文字被无障碍提示占满：换成 URL 当文字，链接结构保住（相邻几条不会黏成一坨）
        line = "- [⁠⁠(opens in a new window)](https://github.example.com/o/c)"
        out = ft.strip_page_furniture(line)
        self.assertEqual(out, "- [https://github.example.com/o/c]"
                              "(https://github.example.com/o/c)")
        self.assertEqual(_url_targets(line), _url_targets(out), "URL 多重集逐字不变")

    def test_mark_translated_drops_icon_with_page_url(self):
        zhw = chr(0x200b)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key = "deepseek\thttps://api-docs.example.com/news/n1"
            bodies = {key: {"slug": "d1", "en_status": "ok", "en_path": "",
                           "zh_status": "", "zh_path": ""}}
            ft.mark_translated(root, bodies, key=key,
                               zh_body_md="## 缓存说明[%s]"
                                          "(https://api-docs.example.com/news/n1#缓存说明)" % zhw,
                               translator="agent", today="2026-10-10")
            fm, body = ft.read_body_doc(root / "docs/articles/deepseek/d1.md")
            self.assertEqual(body.strip(), "## 缓存说明")
            self.assertNotIn(zhw, fm["body_sha"] + body)

    # --- 站件：品牌字标 / 分隔符行 / 标签筛选链接块 ----------------------------

    def test_brand_wordmark_before_first_heading_gone(self):
        body = "\n".join(["Loading…", "OpenAI", "", "2026年8月26日", "", "# 事件与未来之路", "", "正文。"])
        out = ft.strip_page_furniture(body, "https://openai.com/index/x")
        self.assertNotIn("OpenAI", out, "标题之前的字标该删")
        self.assertIn("# 事件与未来之路", out)
        self.assertIn("2026年8月26日", out, "日期行是正文元信息，不在这一档删")

    def test_openai_footer_author_component_is_removed_as_a_unit(self):
        url = "https://openai.com/index/x"
        body = "# 对比\n\nOpenAI\n\nOpenAI 与 Anthropic 的差别。\n"
        for heading in ("## 作者", "## Author", "## Authors"):
            with self.subTest(heading=heading):
                component = f"{heading}\n\nOpenAI\n"
                tail = "## 参考文献\n\n- [论文](https://example.com/paper)"
                self.assertEqual(ft.strip_page_furniture(body + component, url), body + "\n")
                self.assertEqual(ft.strip_page_furniture(body + component + tail, url),
                                 body + "\n" + tail)

    def test_openai_author_biography_and_ambiguous_sections_are_preserved(self):
        content = (
            "## Authors\n\nOpenAI\n\nJane Doe",
            "## 作者\n\nOpenAI\n\n### Jane Doe\n\n作者简介。",
            "## 作者\n\n[OpenAI](https://openai.com/about/)",
            "## 关于作者\n\nOpenAI",
            "```markdown\n## Author\n\nOpenAI\n```",
        )
        for section in content:
            body = f"# 文章\n\n正文。\n\n{section}"
            self.assertEqual(ft.strip_page_furniture(body, "https://openai.com/index/x"), body)
        other_host = "# 指南\n\n正文。\n\n## Author\n\nOpenAI"
        self.assertEqual(ft.strip_page_furniture(other_host, "https://example.com/index/x"), other_host)

    def test_brand_wordmark_needs_a_host(self):
        # 诱饵：没有 page_url 就没有「本页品牌词」这条依据，一律不删
        body = "OpenAI\n\n# 标题\n\n正文。"
        self.assertEqual(ft.strip_page_furniture(body), body)

    def test_other_vendor_brand_not_dropped(self):
        # 诱饵：品牌词按**本页 host** 判。openai.com 的页脚字标是 OpenAI；
        # 同一判据不许把正文里提到的别家名字删掉
        body = "# 标题\n\nAnthropic\n"
        out = ft.strip_page_furniture(body, "https://openai.com/news/x")
        self.assertIn("Anthropic", out.split("\n"), "别家品牌名不是本页字标")

    def test_separator_only_lines_dropped_but_table_structure_kept(self):
        body = "\n".join([
            "# 标题",
            "",
            "•",
            "·",
            "/",
            "",
            "| 模型 | VQA |",
            "| --- | --- |",
            "| a | 1 |",
        ])
        out = ft.strip_page_furniture(body, "https://x.test/p")
        self.assertNotIn("\n•\n", out, "纯分隔符行该删")
        self.assertIn("| --- | --- |", out, "表格分隔行不是站件，一个字符都不许动")
        self.assertIn("| 模型 | VQA |", out)

    def test_tag_filter_link_block_removed(self):
        body = "\n".join([
            "# 公告",
            "",
            "这是一段真正文，说明本次发布的范围与限制。",
            "",
            "- [2026 年](https://openai.com/news/?tags=2026)",
            "- [Research](https://openai.com/news/?tags=research)",
            "- [Company](https://openai.com/news/?tags=company)",
        ])
        out = ft.strip_page_furniture(body, "https://openai.com/news/x")
        self.assertIn("这是一段真正文", out)
        self.assertNotIn("tags=2026", out, "连续的标签筛选链接块该删")
        self.assertNotIn("tags=company", out)

    def test_single_tag_link_in_prose_survives(self):
        # 诱饵：**单独一行**、形状完全符合标签链接（整行就是 `- [x](…?tags=y)`）——
        # 只有这种夹具才能证人「≥2 行才算块」那道阈值；行尾再带别的文字就不匹配了，
        # 上一版就是这么写导致阈值变异照样绿
        line = "- [全部 2026 年的文章](https://openai.com/news/?tags=2026)"
        body = "\n".join(["# 标题", "", "正文里就列了这一条筛选链接，别的一概没有。", "", line,
                          "", "收尾段落。"])
        out = ft.strip_page_furniture(body, "https://openai.com/news/x")
        self.assertIn(line, out, "孤零零一条不构成筛选块，不许删")

    def test_new_cta_labels_gone_but_sentences_survive(self):
        body = "\n".join([
            "# 标题",
            "",
            "了解更多",
            "我们建议了解更多细节后再决定接入方式。",
            "",
            "Upvote",
        ])
        out = ft.strip_page_furniture(body, "https://x.test/p")
        self.assertNotIn("了解更多\n", out + "\n", "整行 CTA 该删")
        self.assertIn("我们建议了解更多细节后再决定接入方式。", out, "句子里出现同一个词不许删")
        self.assertNotIn("Upvote", out)

    def test_anyscale_footer_keeps_toc_and_recommendations(self):
        body = "\n".join([
            "# 标题", "", "正文。", "", "#### 目录", "",
            "- [调试管道](https://www.anyscale.com/blog/x#pipeline)", "",
            "#### 分享", "", "#### 标签", "", "#### 订阅产品更新", "",
            "#### 推荐内容", "", "#### 推荐文章一", "",
            "[卡片](https://www.anyscale.com/blog/card)", "",
            "## 立即探索 Anyscale", "", "[开始](https://authkit.anyscale.com/)",
        ])
        self.assertEqual(ft.strip_page_furniture(body, "https://www.anyscale.com/blog/x"), body)

    def test_backlinks_are_removed_only_at_edges_without_query_or_fragment(self):
        back = "[ 返回博客](https://huggingface.co/blog/)"
        body = "\n".join([
            back, "# 标题", "", back, "",
            "[查看全部](https://huggingface.co/blog)", "",
            "[返回博客](https://huggingface.co/blog?tag=research)", "",
            "[返回博客](https://huggingface.co/blog#references)", "",
            "[返回博客](https://other.example/blog)", back,
        ])
        out = ft.strip_page_furniture(body, "https://huggingface.co/blog/x")
        self.assertEqual(out, "\n".join(body.splitlines()[1:-1]))

    def test_trailing_cards_and_linked_images_are_kept(self):
        card = ("[![标题](https://cdn.example.com/a.png)](https://deepinfra.com/blog/a)"
                "[标题](https://deepinfra.com/blog/a)<p>摘要内容…</p>")
        body = "\n".join([
            "# 标题", "", "正文。", "", "相关文章", "", card, "",
            "[查看全部](https://deepinfra.com/blog)",
        ])
        self.assertEqual(ft.strip_page_furniture(body, "https://deepinfra.com/blog/x"), body)

        gallery = "\n".join([
            "# 标题", "", "[![图一](a.png)](a.png)", "",
            "[![图二](b.png)](b.png)",
        ])
        back = "[返回博客](https://deepinfra.com/blog)"
        self.assertEqual(ft.strip_page_furniture(f"{gallery}\n{back}", "https://deepinfra.com/blog/x"),
                         gallery)

    def test_hf_avatar_removal_needs_template_control(self):
        url = "https://huggingface.co/blog/x"
        avatars = "\n".join(
            f"- [![](https://cdn-avatars.huggingface.co/v1/production/uploads/{i}.jpeg)]"
            f"(https://huggingface.co/u{i})" for i in range(2))
        authors = f"# 标题\n\n## 作者\n\n33\n\n{avatars}"
        self.assertEqual(ft.strip_page_furniture(authors, url), authors)
        header = "# 标题\n发表于 2026 年 11 月 23 日"
        attribution = "[![Author's avatar](a.jpg)](https://huggingface.co/author)"
        votes = f"在 GitHub 上更新\n\n33\n{avatars}"
        body = f"{header}\n{votes}\n{attribution}"
        self.assertEqual(ft.strip_page_furniture(body, url), f"{header}\n\n{attribution}")
        fenced = f"{header}\n```markdown\n{votes}\n```\n{attribution}"
        self.assertEqual(ft.strip_page_furniture(fenced, url), fenced)
        self.assertEqual(ft.strip_page_furniture(body, "https://example.com/blog/x"), body)

    def test_hf_login_upload_controls_leave_discussion_and_following_sections(self):
        url = "https://huggingface.co/papers/2605.27209"
        before = "# 论文\n\n### 社区\n\nSign up for the event.\n\n作者补充：使用学习率 0.0001。"
        after = "\n".join([
            "在你的 agent 中获取这篇论文：", "hf papers read 2605.27209",
            "## 本文提到的模型 4", "更多来自该作者", "## 读者指南",
        ])
        login = ("· [注册](https://huggingface.co/join?next=%2Fpapers%2F2605.27209)"
                 "或[登录](https://huggingface.co/login?next=%2Fpapers%2F2605.27209)以发表评论")
        upload = "\n".join([
            "将文件拖入文本输入框、粘贴，或", "", "点击此处", "",
            "，即可上传图像、音频和视频。", "", "点击或粘贴此处上传图片",
        ])
        body = f"{before}\n{upload}\n{login}\n{after}"
        out = ft.strip_page_furniture(body, url)
        self.assertEqual([line for line in out.splitlines() if line],
                         [line for line in f"{before}\n{after}".splitlines() if line])
        self.assertEqual(ft.strip_page_furniture(out, url), out)
        self.assertEqual(ft.strip_page_furniture(body, url.replace("2605", "2606")), body)

        upload_en = ("Upload images, audio, and videos by dragging in the text input, pasting, "
                     "or clicking here.\nTap or paste here to upload images")
        login_en = login.replace("注册", "Sign up").replace("或", " or ").replace(
            "登录", "log in").replace("以发表评论", " to comment")
        self.assertEqual(ft.strip_page_furniture(
            f"{before}\n{upload_en}\n{login_en}\n{after}", url), f"{before}\n{after}")

    def test_demo_slash_and_unrelated_blank_lines_survive(self):
        body = "# 标题\n\n\nDemo\n\n1\n\n/\n\n5\n\n加载中…"
        self.assertEqual(ft.strip_page_furniture(body), body.removesuffix("\n加载中…"))

    def test_hf_header_voters_and_byline_cards_removed_while_body_preserved(self):
        url = "https://huggingface.co/blog/x"
        voter1 = "- [![](https://huggingface.co/avatars/u1.svg)](https://huggingface.co/u1)"
        voter2 = "- [![](https://cdn-avatars.huggingface.co/v1/production/uploads/u2.jpeg)](https://huggingface.co/u2)"
        author_card = "\n\n".join([
            "[![Alice's avatar](https://cdn-avatars.huggingface.co/v1/production/uploads/a.jpeg)](https://huggingface.co/alice)",
            "Alice",
            "alice",
            "[![Org's avatar](https://cdn-avatars.huggingface.co/v1/production/uploads/o.png)](https://huggingface.co/org) [org](https://huggingface.co/org)",
            "[![Bob 的头像](https://huggingface.co/avatars/b.svg)](https://huggingface.co/bob)",
            "Bob",
            "bob",
            "guest",
        ])
        body_avatar = "\n\n".join([
            "# Title", "", "March 26, 2025", "", "Update on GitHub", "", "1", "", voter1, "",
            author_card, "", "## Overview", "", "Article prose.",
        ])
        out = ft.strip_page_furniture(body_avatar, url)
        self.assertEqual([ln for ln in out.splitlines() if ln.strip()],
                         ["# Title", "March 26, 2025", "## Overview", "Article prose."])

        # Old crawl plain-text author stack + bare date + no Update on GitHub
        body_plain = "\n\n".join([
            "# Title", "", "Team", "", "Article", "", "March 26, 2025", "", "50", "",
            voter1, voter2, "", "Leandro von Werra", "lvwerra", "open-r1", "",
            "Huang, Tai", "isaacmac", "Intel", "", "Hello, world!", "", "Longer prose paragraph.",
        ])
        out_plain = ft.strip_page_furniture(body_plain, url)
        self.assertNotIn("lvwerra", out_plain)
        self.assertNotIn("isaacmac", out_plain)
        self.assertNotIn("u1.svg", out_plain)
        self.assertIn("Hello, world!", out_plain)
        self.assertIn("Longer prose paragraph.", out_plain)

        # Decoy: same author cards placed inside body prose, code fence, or non-HF host must survive
        decoy_mid = f"# Title\n\nMarch 26, 2025\n\nIntro paragraph.\n\n{author_card}\n\nMore prose."
        self.assertEqual(ft.strip_page_furniture(decoy_mid, url), decoy_mid)
        decoy_fence = f"# Title\n\nMarch 26, 2025\n\n```markdown\n{author_card}\n```\n\nBody."
        self.assertEqual(ft.strip_page_furniture(decoy_fence, url), decoy_fence)
        self.assertEqual(ft.strip_page_furniture(body_avatar, "https://example.com/blog/x"), body_avatar)

        # /papers/ voter block after Submitted by · org badge
        paper_url = "https://huggingface.co/papers/2605.27209"
        paper = "\n\n".join([
            "Papers", "arxiv:2605.27209", "# Paper Title", "Published on May 26",
            "Submitted by", "Yuxin Chen", "on May 27",
            "· [![meituan-longcat](https://cdn-avatars.huggingface.co/v1/production/uploads/o.png) LongCat](https://huggingface.co/meituan-longcat)",
            "12", voter1, voter2, "## Abstract", "Paper prose.",
        ])
        out_paper = ft.strip_page_furniture(paper, paper_url)
        self.assertNotIn("u1.svg", out_paper)
        self.assertIn("Yuxin Chen", out_paper)
        self.assertIn("## Abstract", out_paper)

        # Split upload prompt with whitespace before period (R17) & orphan "." inside Community tail
        upload_spaced = ("Upload images, audio, and videos by dragging in the text input, pasting, or\n"
                         "clicking here\n.\nTap or paste here to upload images\n"
                         "· [Sign up](https://huggingface.co/join?next=%2Fpapers%2F2605.27209) or "
                         "[log in](https://huggingface.co/login?next=%2Fpapers%2F2605.27209) to comment")
        self.assertEqual(ft.strip_page_furniture(f"# Paper\n\n### Community\n\n{upload_spaced}\n\nAfter.", paper_url),
                         "# Paper\n\n### Community\n\n\nAfter.")
        orphan_dot = "# Blog\n\n### Community\n\n.\n\n.\n\n-\n\n## Models mentioned in this article 1"
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(orphan_dot, url).splitlines() if ln],
            ["# Blog", "### Community", "## Models mentioned in this article 1"],
        )
        # Decoy: standalone "." mid-prose before Community must stay untouched
        prose_dot = "# Blog\n\narXiv:2410\n\n.\n\n### Community\n\nReply."
        self.assertEqual(ft.strip_page_furniture(prose_dot, url), prose_dot)

        # Standalone labels in item 2: 返回文章列表 / Blog Detail / 阅读论文 / View all topics
        self.assertEqual(ft.strip_page_furniture("返回文章列表\n\n# 标题\n\n正文", url).lstrip("\n"), "# 标题\n\n正文")
        self.assertEqual(ft.strip_page_furniture("Blog Detail\n\n# Title\n\nBody", "https://www.anyscale.com/blog/x").lstrip("\n"),
                         "# Title\n\nBody")
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture("# 标题\n\n阅读论文\n\n正文\n\nView all topics", "https://openai.com/index/x").splitlines() if ln],
            ["# 标题", "正文"],
        )

    def test_cross_vendor_furniture_rules_and_guards(self):
        # R20 mistral trailing 0% (kept mid-body or on other hosts)
        self.assertEqual(
            ft.strip_page_furniture("# Title\n\nGrowth was 0%\n\n0%", "https://mistral.ai/news/x"),
            "# Title\n\nGrowth was 0%\n",
        )
        self.assertEqual(
            ft.strip_page_furniture("# Title\n\n0%", "https://example.com/news/x"),
            "# Title\n\n0%",
        )

        # R10/R2 about.fb.com standalone 1x and consecutive duplicate date lines
        meta_body = "# Title\n\nMeta\n\nSeptember 24, 2026\n\nSeptember 24, 2026\n\n1×\n\nProse."
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(meta_body, "https://about.fb.com/news/x").splitlines() if ln],
            ["# Title", "Meta", "September 24, 2026", "Prose."],
        )
        self.assertEqual(
            ft.strip_page_furniture("# Title\n\n1×", "https://example.com/news/x"),
            "# Title\n\n1×",
        )

        # R21 together.ai marquee TOC vs real TOC
        t_url = "https://www.together.ai/blog/aurora"
        marquee = ("All blog posts\n\n# Aurora\n\n"
                   "- Table of contents[40+ Models Chosen for Production...40+ Models Chosen for Production...](https://www.together.ai/blog/aurora#)\n\n"
                   "Body.\n\nView All")
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(marquee, t_url).splitlines() if ln],
            ["# Aurora", "Body."],
        )
        real_toc = "# Aurora\n\n- Table of contents[Overview](https://www.together.ai/blog/aurora#overview)\n\nBody."
        self.assertEqual(ft.strip_page_furniture(real_toc, t_url), real_toc)

        # R22 claude.com broken share link + Webflow newsletter form states
        c_url = "https://claude.com/blog/x"
        claude = "\n\n".join([
            "# Title",
            "- Share[Copy link](https://claude.com/blog/x#)https://claude.com/blog/x",
            "Body prose.",
            "See pricing", "See pricing",
            "### Get the developer newsletter",
            "Product updates, how-tos, community spotlights, and more. Delivered monthly to your inbox.",
            "Thank you! You’re subscribed.",
            "Sorry, there was a problem with your submission, please try again later.",
        ])
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(claude, c_url).splitlines() if ln],
            ["# Title", "Body prose."],
        )

        # R22 modular.com Webflow newsletter form states + CTAs
        m_url = "https://www.modular.com/blog/x"
        modular = "\n\n".join([
            "# Title", "Body prose.", "Get started - FREE", "View Editions",
            "## Sign up for our newsletter",
            "Get all our latest news, announcements and updates delivered directly to your inbox. Unsubscribe at anytime.",
            "Thanks for signing up to our newsletter! 🚀", "Thank you,", "Modular Sales Team",
            "Oops! Something went wrong while submitting the form.",
        ])
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(modular, m_url).splitlines() if ln],
            ["# Title", "Body prose."],
        )

        # R23 & heading [#](...) permalink + Back to the blog on inference.net
        i_url = "https://inference.net/blog/x"
        inf = "\n\n".join([
            "Aug 5, 2026", "# Title", "A", "Amar Singh",
            "## [#](https://inference.net/blog/x/#why-it-matters)Why it matters",
            "Prose mentioning [#](https://other.example/tag).",
            "[ Back to the blog](https://inference.net/blog/)",
        ])
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(inf, i_url).splitlines() if ln],
            ["Aug 5, 2026", "# Title", "Amar Singh", "## Why it matters",
             "Prose mentioning [#](https://other.example/tag)."],
        )

        # R24 github.com commit chrome
        g_url = "https://github.com/groq/groq-changelog/commit/abc123"
        gh = "\n\n".join([
            "groq", "groq-changelog", "Public",
            "- [ Fork 0 ](https://github.com/login?return_to=%2Fgroq%2Fgroq-changelog)",
            "## File tree", "Expand file tree",
            "### [`CHANGELOG.md`](https://github.com/groq/groq-changelog/commit/abc123#diff-1)",
            "| `1` | `1` | `+Added model` |",
            "## 0 commit comments", "Comments", "0", "(", "0", ")",
        ])
        self.assertEqual(
            [ln for ln in ft.strip_page_furniture(gh, g_url).splitlines() if ln],
            ["### [`CHANGELOG.md`](https://github.com/groq/groq-changelog/commit/abc123#diff-1)",
             "| `1` | `1` | `+Added model` |"],
        )


class TestRenderOutputs(unittest.TestCase):
    """产出层：render_outputs 只写视图、可重复跑、不碰源（spec §3/§6）。"""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "llm-news").mkdir(parents=True)
        (self.root / "docs" / "feeds").mkdir(parents=True)
        (self.root / "docs" / "articles" / "vendor_a").mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _fixture_tree(self):
        """1 厂商 3 条归档：1 条有中文译文、1 条只英文、1 条无日期。"""
        (self.root / "llm-news" / "vendor_a.md").write_text(
            "# Vendor A 文章归档\n\n"
            "> 由 `crawler_llm_intel.py` 自动整理，抓取于 **2026-10-15**。\n\n"
            "## 全部文章（共 3 篇，按日期倒序；无日期条目列于最后）\n\n"
            "1. [第一篇中文标题](https://a.com/one)（2026-10-14） <!--orig:First post-->\n"
            "2. [Second post](https://a.com/two)（2026-10-13）\n"
            "3. [无日期条目](https://a.com/three)\n",
            encoding="utf-8")
        zh = ("---\nvendor: vendor_a\ntitle: 第一篇中文标题\noriginal_title: First post\n"
              "url: https://a.com/one\ndate: 2026-10-14\nlang: zh\ncaptured: 2026-10-15\n"
              "extractor: readability-v1\ntranslator: agent\nstatus: translated\n"
              "body_sha: 000000000000\n---\n\n# 第一篇中文标题\n\n这是中文正文，够长以便断言。\n")
        (self.root / "docs" / "articles" / "vendor_a" / "one.md").write_text(
            zh, encoding="utf-8", newline="\n")
        en = ("---\nvendor: vendor_a\ntitle: First post\noriginal_title: First post\n"
              "url: https://a.com/one\ndate: 2026-10-14\nlang: en\ncaptured: 2026-10-15\n"
              "extractor: readability-v1\nstatus: ok\nbody_sha: 111111111111\n---\n\n"
              "# First post\n\nEnglish body text here.\n")
        (self.root / "docs" / "articles" / "vendor_a" / "one.en.md").write_text(
            en, encoding="utf-8", newline="\n")
        bodies = {"vendor_a\thttps://a.com/one": {
            "slug": "aaa111", "en_path": "docs/articles/vendor_a/one.en.md",
            "zh_path": "docs/articles/vendor_a/one.md", "en_status": "ok",
            "zh_status": "translated", "translator": "agent", "title": "第一篇中文标题",
            "date": "2026-10-14", "captured": "2026-10-15", "body_sha": "111111111111",
            "src_lang": "en"}}
        (self.root / "docs" / "feeds" / "bodies.json").write_text(
            json.dumps({"count": 1, "bodies": bodies}, ensure_ascii=False, indent=2),
            encoding="utf-8", newline="\n")

    def _render(self):
        vendors = [{"id": "vendor_a", "brand": "Vendor A", "homepage": "https://a.com"}]
        intel = crawler_llm_intel.rebuild_intel_from_disk(vendors, {}, {}, self.root / "llm-news")
        return crawler_llm_intel.render_outputs(
            self.root, intel, feeds_base="https://x.test/feeds", all_vendors=vendors, reviews={})

    def test_writes_views_and_returns_counts(self):
        self._fixture_tree()
        out = self._render()
        self.assertIsInstance(out, dict)
        for k in ("news_md_changed", "rss_files", "rss_items", "rss_changed",
                  "rss_future_excluded", "rss_other_excluded", "releases",
                  "releases_changed",
                  "changes", "opml_feeds", "quotas_count", "quotas_changed"):
            self.assertIn(k, out, f"返回契约缺键 {k}")
        self.assertTrue((self.root / "docs" / "feeds" / "articles.json").exists())
        self.assertTrue((self.root / "llm-news-feeds.opml").exists())
        self.assertGreater(out["rss_items"], 0,
                           "夹具应产出条目，否则后面的断言都是空集蒙绿")

    def test_picks_include_vendors_without_news(self):
        """无新闻源的首选在磁盘重排后仍须留在图中。"""
        vendors = [{"id": "demo_pick", "brand": "Demo Pick", "homepage": "https://pick.test"}]
        with mock.patch.dict(provider_profiles.PROVIDER_PROFILES, {
            "demo_pick": {"display_name": "Demo Pick", "category": "domestic"}
        }), mock.patch.dict(provider_profiles.GUIDE_META, {
            "demo_pick": {"pick": "每日免费额度", "tiers": ["recurring"]}
        }):
            crawler_llm_intel.render_outputs(
                self.root, [], feeds_base="https://x.test/feeds", all_vendors=vendors, reviews={})
        svg = (self.root / crawler_llm_intel.TOP_PICKS_SVG).read_text(encoding="utf-8")
        self.assertIn("Demo Pick", svg)
        self.assertIn("先注册这 1 个", svg)

    def test_idempotent_second_run_changes_nothing(self):
        self._fixture_tree()
        self._render()
        before = {p.relative_to(self.root).as_posix():
                  hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in self.root.rglob("*") if p.is_file()}
        self._render()
        after = {p.relative_to(self.root).as_posix():
                 hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after, "G5 幂等：第二次渲染不得改写任何文件")

    def test_render_only_rebuilds_cold_from_saved_news_pages(self):
        self._fixture_tree()
        (self.root / "llm-intel.yaml").write_text(
            "vendors:\n"
            "  - {id: vendor_a, brand: Vendor A, homepage: 'https://a.com'}\n"
            "sources:\n"
            "  - {vendor_id: vendor_a, type: blog, url: 'https://a.com/blog'}\n"
            "  - {vendor_id: vendor_a, type: news, url: 'https://a.com/news'}\n",
            encoding="utf-8")
        crawler = crawler_llm_intel
        snapshots = crawler.SnapshotState(self.root)
        snapshots.update_news_pages([
            crawler.VendorIntel("vendor_a", "Vendor A", "https://a.com", [],
                               news_pages=[
                                   crawler.PageResult("https://a.com/blog", "blog", ok=True,
                                                      final_url="https://a.com/en/blog",
                                                      feeds=["https://a.com/feed.xml"]),
                                   crawler.PageResult("https://a.com/news", "news", error="HTTP 503"),
                               ])
        ], full_run=True)
        snapshots.save({"vendor_a"}, full_run=True)
        state = snapshots.path.read_bytes()
        with mock.patch.object(crawler, "_repo_root", return_value=self.root), \
                mock.patch.object(crawler, "load_original_titles",
                                  side_effect=AssertionError("新格式须直接使用归档和快照")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(crawler.main(["--render-only", "--feeds-base", "https://x.test/feeds"]), 0)
        self.assertEqual(snapshots.path.read_bytes(), state)
        opml = (self.root / "llm-news-feeds.opml").read_text(encoding="utf-8")
        self.assertIn('xmlUrl="https://a.com/feed.xml" htmlUrl="https://a.com/en/blog"', opml)
        news = (self.root / "llm-news-feeds.md").read_text(encoding="utf-8")
        self.assertIn("抓取失败：HTTP 503", news)
        article_index = json.loads((self.root / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        self.assertIn("First post", article_index["articles"][0])

    def test_render_never_writes_sources(self):
        """G6：渲染前后源层文件的哈希集合必须完全一致。

        产出层允许读源、不允许写源。今天 `--rebuild-only` 实测把 deepseek 归档从
        46 行折到 42 行（影子折叠属抓取路径的判据），于是「重排一次产物」也得人工
        判断那几行 diff 是折叠还是丢数据 —— 本闸就是防止 render 这条路径重新长出写源能力。

        集合必须含 `llm-intel-state.json` 与 `README.md`：`render_outputs` 的契约注释
        把这两个路径也列进了「一律不碰」，只钉归档与 bodies.json 时契约是空喊的
        （state 文件被改名/清空就是这么漏过去的）。缺失文件记 `None`，于是「凭空出现」
        与「凭空消失」同样判红。
        """
        self._fixture_tree()

        def snapshot():
            out = {p.relative_to(self.root).as_posix():
                   hashlib.sha256(p.read_bytes()).hexdigest()
                   for d in ("llm-news", "docs/articles")
                   for p in (self.root / d).rglob("*") if p.is_file()}
            for rel in ("docs/feeds/bodies.json", "llm-intel-state.json", "README.md",
                        crawler_llm_intel.DIGEST_CURATIONS_FILE,
                        crawler_llm_intel.DIGEST_SCORES_FILE):
                p = self.root / rel
                out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
            return out

        before = snapshot()
        self.assertGreater(len(before), 3, "夹具必须有源文件，否则本闸是空转")
        self._render()
        self.assertEqual(snapshot(), before, "render_outputs 写了源层文件")

    def test_render_only_on_corrupt_state_refuses_instead_of_wiping_quotas(self):
        """state 损坏 + `--render-only`：必须非零退出，且**不动**源文件、不重排产物。

        这条是被真实事故钉出来的：`SnapshotState.__init__` 过去在构造期就把损坏的
        `llm-intel-state.json` 改名成 `.corrupt-<date>`，而 `--render-only` 根本不调
        `save()` —— 源文件于是被删掉且永不重建；同时 `reviews` 读成空表，
        `quotas.json` 被「已刷新」成全部厂商核查日期为空（实测 56/70 → 0/70），CI 照常
        exit 0 提交，第二天变化检测整片失效。

        本闸钉四件事：退出码为 2、`llm-intel-state.json` 原地未动（既没被改名也没消失）、
        `quotas.json` 一字未改、不产生 `.corrupt` 备份。少任何一件都说明「源层坏了就停下
        来」没做到。走 `main()` 而不是直接调 `render_outputs()`：事故发生在 `main()` 的
        装配顺序里（构造 SnapshotState 在 disk_only 分支之前），只测 `render_outputs()`
        根本碰不到 —— 上一版 G6 就是这么漏过去的。
        """
        self._fixture_tree()
        real_root = crawler_llm_intel._repo_root()
        shutil.copy(real_root / "llm-intel.yaml", self.root / "llm-intel.yaml")
        state = self.root / "llm-intel-state.json"
        state.write_text("{ this is not json", encoding="utf-8", newline="\n")
        quotas = self.root / "docs" / "feeds" / "quotas.json"
        good_quotas = json.dumps({"count": 1, "vendors": [
            {"id": "vendor_a", "brand": "Vendor A", "reviewed": "2026-10-01"}]},
            ensure_ascii=False, indent=2)
        quotas.write_text(good_quotas, encoding="utf-8", newline="\n")
        state_before = state.read_bytes()

        with mock.patch.object(crawler_llm_intel, "_repo_root", return_value=self.root), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = crawler_llm_intel.main(["--render-only"])

        self.assertEqual(rc, 2, "源层损坏时 --render-only 必须以 2 退出，不许 exit 0 提交垃圾")
        self.assertTrue(state.exists(), "损坏的 state 原地保留，不许被改名/删除")
        self.assertEqual(state.read_bytes(), state_before, "损坏的 state 内容不许被改动")
        self.assertEqual(quotas.read_text(encoding="utf-8"), good_quotas,
                         "退出前不许拿空 reviews 重排 quotas.json")
        self.assertFalse(any(p.name.startswith("llm-intel-state.json.corrupt")
                             for p in self.root.iterdir()),
                         "不落盘的模式不许产生 .corrupt 备份（存档与重建成对）")

    def test_render_only_flag_is_wired(self):
        """旗标本身：存在、独立于 --rebuild-only（不在测试里真跑，避免重写真仓库产物）。"""
        args = crawler_llm_intel.build_arg_parser().parse_args(["--render-only"])
        self.assertTrue(args.render_only)
        self.assertFalse(args.rebuild_only, "两个旗标各自独立，不得互相隐含")
        args2 = crawler_llm_intel.build_arg_parser().parse_args(["--rebuild-only"])
        self.assertTrue(args2.rebuild_only)
        self.assertFalse(args2.render_only)

    def test_render_only_is_mutually_exclusive_with_crawl_flags(self):
        """render 不联网：与 --only / --no-news / 核查导包互斥。

        `main()` 在这些校验里是先打印 fatal 再 `return 2`，走不到任何写盘分支，
        所以这条测试无副作用（真跑一次不动源留给手工核验）。
        """
        for extra in (["--only", "openai"], ["--no-news"],
                      ["--review-export"], ["--review-apply"]):
            with self.subTest(extra=extra):
                with contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    rc = crawler_llm_intel.main(["--render-only"] + extra)
                self.assertEqual(rc, 2, f"--render-only 应与 {extra} 互斥")



class TestRssExclusionAccounting(unittest.TestCase):
    """订阅流「没进 feed」的账要按原因分开记。

    2026-10-15 实测：那条 warn 天天喊「N 条因发布日期晚于今天被排除…建议核查」，
    而当时全库晚于今天的日期是 0 条 —— 77 条其实是 63 条合成 `#锚点` 剔除
    （canonical-only 厂商）加 14 条同标题折叠，两类都是判据本身要的。
    一个骗人的数字每轮都会把人（和 agent）派去查不存在的队列。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "llm-news").mkdir()
        (self.root / "docs" / "feeds").mkdir(parents=True)
        (self.root / "docs" / "articles").mkdir()
        (self.root / "docs" / "feeds" / "bodies.json").write_text(
            json.dumps({"count": 0, "bodies": {}}, ensure_ascii=False),
            encoding="utf-8")
        self.addCleanup(self.temp_dir.cleanup)

    def _render(self, arts, vendor_id="deepseek"):
        intel = crawler_llm_intel.VendorIntel(
            vendor_id=vendor_id, brand="DeepSeek", homepage="https://d.com",
            products=[], all_news_articles=arts)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), \
                contextlib.redirect_stderr(io.StringIO()):
            out = crawler_llm_intel.render_outputs(
                self.root, [intel], feeds_base="https://x.test/feeds",
                all_vendors=[{"id": vendor_id, "brand": "DeepSeek"}], reviews={})
        return out, buf.getvalue()

    def test_synthetic_anchor_drop_is_not_counted_as_future_date(self):
        """canonical-only 厂商的**合成**锚点行不得冒名「未来日期」；真实页内锚照留。"""
        self.assertIn("deepseek", crawler_llm_intel.NEWS_CANONICAL_ONLY_VENDORS,
                      "夹具前提：deepseek 走 canonical-only，合成锚点必被剔")
        arts = [
            crawler_llm_intel.Article(
                title="Synthetic", url="https://d.com/updates#d-2025-05-28-1",
                date="2025-05-28"),
            crawler_llm_intel.Article(
                title="Section", url="https://d.com/updates#%E9%94%9A",
                date="2025-05-29"),
            crawler_llm_intel.Article(
                title="Direct", url="https://d.com/updates", date="2025-05-27"),
        ]
        out, text = self._render(arts)
        self.assertEqual(out["rss_future_excluded"], 0,
                         "没有任何晚于今天的日期，这个数必须是 0")
        self.assertEqual(out["rss_other_excluded"], 1,
                         "只剔合成锚点；真实页内锚不算剔除")
        urls = [r[1] for r in json.loads(
            (self.root / "docs" / "feeds" / "articles.json").read_text(encoding="utf-8"))["articles"]]
        self.assertIn("https://d.com/updates#%E9%94%9A", urls, "真实页内锚要进索引")
        self.assertNotIn("https://d.com/updates#d-2025-05-28-1", urls, "合成锚点不进索引")
        self.assertNotIn("晚于今天", text, "零未来日期时不该出现这句话")
        self.assertNotIn("建议核查", text, "没有真日期问题就别派活")

    def test_real_future_date_still_warns(self):
        """反面对照：真有一个未来日期时告警必须响，别把修文案变成静音。"""
        arts = [
            crawler_llm_intel.Article(
                title="日期写错", url="https://d.com/future", date="2099-12-10"),
            crawler_llm_intel.Article(
                title="正常", url="https://d.com/ok", date="2025-05-27"),
        ]
        out, text = self._render(arts)
        self.assertEqual(out["rss_future_excluded"], 1)
        self.assertIn("晚于今天", text)
        self.assertIn("建议核查", text)


class TestIndexMatchesArchives(unittest.TestCase):
    """G1/G2：docs/feeds/articles.json 是归档的视图，标题与日期不得滞后。

    这条闸抓的是 2026-10-15 那次事故：34 条已在归档里冻成中文的标题，索引里还是英文，
    页面与 feed 因此显示旧文案，而当天门禁 512 全绿 —— 没有任何检查能发现「产物比源旧」。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "llm-news").mkdir(parents=True)
        (self.root / "docs" / "feeds").mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _write(self, arch_title, idx_title, date="2026-10-14"):
        (self.root / "llm-news" / "vendor_a.md").write_text(
            "## 全部文章（共 1 篇）\n\n"
            f"1. [{arch_title}](https://a.com/one)（{date}） <!--orig:First post-->\n",
            encoding="utf-8", newline="\n")
        (self.root / "docs" / "feeds" / "articles.json").write_text(json.dumps({
            "fields": ["title", "url", "vendor", "date", "original_title",
                       "slug", "readable", "langs", "link"],
            "articles": [[idx_title, "https://a.com/one", "vendor_a", date,
                          "First post", "aaa111", "1", "both", ""]],
        }, ensure_ascii=False), encoding="utf-8", newline="\n")

    def test_matches_when_in_sync(self):
        self._write("第一篇中文标题", "第一篇中文标题")
        self.assertEqual(crawler_llm_intel.verify_index_matches_archives(self.root), [])

    def test_stale_title_is_caught(self):
        self._write("第一篇中文标题", "First post")
        errs = crawler_llm_intel.verify_index_matches_archives(self.root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("First post", errs[0])

    def test_archive_writer_freezes_display_title_for_index(self):
        """归档写出的可见标题必须回填成同一份 display_title，索引不再重翻。"""
        v = crawler_llm_intel.VendorIntel(
            vendor_id="vendor_a", brand="Vendor A", homepage="", products=[])
        v.all_news_articles = [crawler_llm_intel.Article(
            title="English title", url="https://a.com/one", date="2026-10-14")]
        v.news_articles = list(v.all_news_articles)
        crawler_llm_intel.write_news_archives(
            self.root / "llm-news", [v],
            title_polish=lambda _brand, _titles: {"English title": "中文标题"})
        art = v.all_news_articles[0]
        self.assertEqual(art.display_title, "中文标题")
        self.assertEqual(crawler_llm_intel.article_title_zh(art), "中文标题")
        self.assertIn("[中文标题]", (self.root / "llm-news" / "vendor_a.md")
                      .read_text(encoding="utf-8"))
        crawler_llm_intel.write_rss_feeds(self.root / "docs" / "feeds", [v], base_url="")
        idx = json.loads((self.root / "docs" / "feeds" / "articles.json")
                         .read_text(encoding="utf-8"))
        self.assertEqual(idx["articles"][0][0], "中文标题",
                         "索引必须复用归档那一次算出的 display_title")

    def test_rebuild_uses_archive_visible_title_as_display(self):
        """--render-only 重建时索引取归档可见标题，不重新机翻。"""
        (self.root / "llm-news" / "vendor_a.md").write_text(
            "## 全部文章（共 2 篇）\n\n"
            "1. [中文标题](https://a.com/zh)（2026-10-14） <!--orig:English title-->\n"
            "2. [English title](https://a.com/en)（2026-10-14）\n",
            encoding="utf-8", newline="\n")
        intel = crawler_llm_intel.rebuild_intel_from_disk(
            [{"id": "vendor_a", "brand": "Vendor A", "homepage": "", "products": []}],
            {}, {}, self.root / "llm-news")
        arts = {a.url: a for a in intel[0].all_news_articles}
        self.assertEqual(arts["https://a.com/zh"].display_title, "中文标题")
        self.assertEqual(arts["https://a.com/en"].display_title, "English title")
        self.assertEqual(crawler_llm_intel.article_title_zh(arts["https://a.com/zh"]),
                         "中文标题")

    def test_stale_date_is_caught(self):
        self._write("第一篇中文标题", "第一篇中文标题", date="2026-10-14")
        p = self.root / "docs" / "feeds" / "articles.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["articles"][0][3] = "2026-10-01"
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8", newline="\n")
        errs = crawler_llm_intel.verify_index_matches_archives(self.root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("date", errs[0])

    def test_row_absent_from_index_is_left_to_coverage_guard(self):
        """只比对两边都有的行：收录口径归 G3，别在这里重复实现一遍互相掩盖。"""
        self._write("第一篇中文标题", "第一篇中文标题")
        p = self.root / "docs" / "feeds" / "articles.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["articles"] = []
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8", newline="\n")
        self.assertEqual(crawler_llm_intel.verify_index_matches_archives(self.root), [])

    def test_committed_index_matches_committed_archives(self):
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/articles.json").exists():
            self.skipTest("仓库无 articles.json，跳过实产物校验")
        errs = crawler_llm_intel.verify_index_matches_archives(repo)
        self.assertEqual(errs, [], f"索引与归档不同步（忘了 --render-only？）：{errs[:5]}")
        rows = json.loads((repo / "docs/feeds/articles.json")
                          .read_text(encoding="utf-8"))["articles"]
        self.assertGreater(len(rows), 3000, "实产物扫描没覆盖到语料规模，形状证人失败")
class TestFeedCarriesTranslatedBodies(unittest.TestCase):
    """G4：台账说「已有中文正文」的条目，出现在中文 feed 里就必须带全文。

    2026-10-15 的实测反例：Higgsfield 那条在合并流里只有 title/link/guid（456 字节），
    因为 RSS 由 crawler 生成、而中文正文在它之后两步才落盘。CI 把 render 挪到正文
    步骤之后 + 这条闸，「正文晚一天」才不会再静默发生。
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "docs" / "feeds").mkdir(parents=True)
        self.addCleanup(self.temp_dir.cleanup)

    def _write(self, items_xml, translated_url="https://a.com/one"):
        (self.root / "docs" / "feeds" / "llm-news-vendor_a.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>'
            + items_xml + '</channel></rss>', encoding="utf-8", newline="\n")
        bodies = {"vendor_a\t" + translated_url: {
            "slug": "aaa111", "en_path": "", "zh_path": "docs/articles/vendor_a/one.md",
            "en_status": "", "zh_status": "translated", "translator": "agent",
            "title": "第一篇", "date": "2026-10-14", "captured": "2026-10-15",
            "body_sha": "", "src_lang": "zh"}}
        (self.root / "docs" / "feeds" / "bodies.json").write_text(
            json.dumps({"count": len(bodies), "bodies": bodies}, ensure_ascii=False),
            encoding="utf-8", newline="\n")

    def _item(self, url, body="", guid=None):
        guid_xml = f"<guid isPermaLink=\"true\">{guid}</guid>" if guid else ""
        return (f"<item><title>第一篇</title><link>{url}</link>{guid_xml}{body}</item>")

    def test_translation_registered_under_guid_only_still_flags(self):
        """台账按 `art.url`（= `<guid>`）建键，`<link>` 取 `art.link` —— 两者不同时也要查得到。

        `_rss_item` 的 `<link>` 是 `art.link or art.url`，`--backfill-links` 那批条目
        两者不同（实测已提交产物里 58 个 item guid≠link、48 个涉及已译条目）。只认
        `<link>` 时本闸拿的是另一把钥匙，对这些条目整片失明。
        """
        self._write(self._item("https://a.com/one", guid="https://a.com/real#frag")
                    + self._item("https://a.com/other",
                                 "<content:encoded><![CDATA[<p>正文</p>]]></content:encoded>"),
                    translated_url="https://a.com/real#frag")
        errs = crawler_llm_intel.verify_feed_bodies(self.root)
        self.assertEqual(len(errs), 1, f"按 guid 也必须查到缺全文的那条：{errs}")
        self.assertIn("content:encoded", errs[0])

    def test_item_with_translation_must_carry_full_text(self):
        """同源的新条目缺全文时必须报警。"""
        self._write(self._item("https://a.com/one")
                    + self._item("https://a.com/other",
                                 "<content:encoded><![CDATA[<p>有全文</p>]]></content:encoded>"))
        errs = crawler_llm_intel.verify_feed_bodies(self.root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("content:encoded", errs[0])
        self.assertIn("https://a.com/one", errs[0])

    def test_item_with_content_passes(self):
        self._write(self._item("https://a.com/one",
                               "<content:encoded><![CDATA[<p>正文</p>]]></content:encoded>"))
        self.assertEqual(crawler_llm_intel.verify_feed_bodies(self.root), [])

    def test_untranslated_item_is_not_required_to_have_body(self):
        """只等中文正文的行（台账没有 / 未 translated）不该报警，否则闸门会挡住巡检。"""
        self._write(self._item("https://a.com/two"))
        self.assertEqual(crawler_llm_intel.verify_feed_bodies(self.root), [])

    def test_whole_source_without_content_is_not_an_rss_summary(self):
        self._write(self._item("https://a.com/one") + self._item("https://a.com/two"))
        self.assertEqual(len(crawler_llm_intel.verify_feed_bodies(self.root)), 1)

    def test_empty_encoded_content_is_rejected(self):
        self._write(self._item("https://a.com/one", "<content:encoded> </content:encoded>"))
        self.assertEqual(len(crawler_llm_intel.verify_feed_bodies(self.root)), 1)

    def test_degraded_feed_keeps_valid_summary(self):
        url = "https://a.com/one"
        summary = crawler_llm_intel._summarize_html("<p>" + "正文" * 400 + "</p>", url, limit=100)
        article = crawler_llm_intel.Article(title="第一篇", url=url)
        self._write(crawler_llm_intel._rss_item(article, "第一篇", content_html=summary))
        self.assertEqual(crawler_llm_intel.verify_feed_bodies(self.root), [])

    def test_english_mirror_is_out_of_scope_here(self):
        """英文镜像的全文来自 `en_path`，是另一条判据；本闸只管中文版。"""
        (self.root / "docs" / "feeds" / "llm-news-vendor_a.en.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            + self._item("https://a.com/one") + '</channel></rss>',
            encoding="utf-8", newline="\n")
        self._write(self._item("https://a.com/one",
                               "<content:encoded><![CDATA[x]]></content:encoded>"))
        self.assertEqual(crawler_llm_intel.verify_feed_bodies(self.root), [])

    def test_committed_feeds_carry_translated_bodies(self):
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/bodies.json").exists():
            self.skipTest("仓库无语料台账，跳过实产物校验")
        errs = crawler_llm_intel.verify_feed_bodies(repo)
        self.assertEqual(errs, [], f"feed 缺全文（正文步骤之后没重排？）：{errs[:5]}")
        xmls = list((repo / "docs/feeds").glob("llm-news-*.xml"))
        self.assertGreater(len(xmls), 20, "实产物扫描没覆盖到 feed 规模，形状证人失败")


class TestIndexCoverageIndependent(unittest.TestCase):
    """G3：归档里没进索引的每一行，都必须能用**已记录的成因**解释。

    判据在测试里独立实现，不调产出层代码 —— 用实现验证实现等于没验证。
    成因清单来自 2026-10-15 的一次实测：归档 3831 行、索引 3750 行，缺的 77 行
    逐条归类后是 63 条 `NEWS_CANONICAL_ONLY_VENDORS` 的合成锚点 + 14 条同标题折叠，
    **零条无解释**。所以本闸断言的是「无解释的缺失必须为 0」，而不是去复算收录条数上限
    （复算上限会把截窗规则抄第二遍，两边一起错就查不出来）。

    源站提前刊出的明日文章也属合法排除：入口为时区容差保留明日日期，归档照存，
    索引与 RSS 则等到发布日期才收录。2026-11-11 OpenAI RSS 的 Gilbert + Tobin
    条目触发过这类误报；到发布当天仍缺失时，本闸必须重新报警。
    """

    def _missing_without_explanation(self, repo):
        idx = repo / "docs/feeds/articles.json"
        data = json.loads(idx.read_text(encoding="utf-8"))
        fields = data["fields"]
        i_u, i_t = fields.index("url"), fields.index("title")
        have = {crawler_llm_intel._article_key(r[i_u]) for r in data["articles"]}
        rows = []
        for arch in sorted((repo / "llm-news").glob("*.md")):
            for art in crawler_llm_intel.parse_archived_articles(arch):
                rows.append((arch.stem, art.url, art.zh_title or art.title, art.title, art.date))

        def alias(s: str) -> str:
            # 产出层的折叠键是「空白折叠 + casefold」（见 _dedup_same_title 的 aliases）；
            # 守卫若按逐字比较，`Introducing The...` 与 `Introducing the...` 这类
            # 大小写差异就会被误报成漏收（实测 Fireworks 旧/新 URL 同一篇）。
            return re.sub(r"\s+", " ", s or "").strip().casefold()

        # 已索引行的「显示标题」与「英文原文」两个别名集合：产出层按标题折叠时
        # 两个别名任一命中即同一篇（见 _dedup_same_title 与 _rss_articles 的说明）。
        indexed_disp = {(vid, alias(disp)) for vid, _u, disp, _en, _date in rows
                        if disp and crawler_llm_intel._article_key(_u) in have}
        indexed_en = {(vid, alias(en)) for vid, _u, _disp, en, _date in rows
                      if en and crawler_llm_intel._article_key(_u) in have}
        bad = []
        today = datetime.now().strftime("%Y-%m-%d")
        for vid, url, disp, en, day in rows:
            if crawler_llm_intel._article_key(url) in have:
                continue
            if day and day > today:
                continue                      # 归档保留未来日期，索引等到发布日期才收录
            if "#" in url and vid in crawler_llm_intel.NEWS_CANONICAL_ONLY_VENDORS:
                continue                      # 这几家只收规范直链（源码里明写的口径）
            if (vid, alias(disp)) in indexed_disp or (en and (vid, alias(en)) in indexed_en):
                # 同标题（或同英文原文）的那条已在索引里 = 产出层的「两份真实来源」折叠。
                # 成因 (c) 是 2026-10-15 实测补的：ai21 的 `spend-isnt-going-down-what-now/`
                # 与 `…-gated/` 英文原文逐字相同，前一条因此不进索引——那是既定折叠，
                # 不是漏收。判据只认「索引里真有同一别名」，不放宽成「看起来像重复」。
                continue
            bad.append(f"{vid}: {disp[:36]!r} 既非合成锚点、索引里也没有同名或同原文的条目")
        return bad, len(data["articles"]), len(rows)

    def test_committed_index_has_no_unexplained_gap(self):
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/articles.json").exists():
            self.skipTest("仓库无 articles.json，跳过实产物校验")
        bad, n_index, n_arch = self._missing_without_explanation(repo)
        self.assertEqual(bad, [], f"{len(bad)} 条归档行无成因地消失在索引里：{bad[:5]}")
        self.assertGreater(n_arch, n_index,
                           "形状证人：归档必须比索引多，否则本闸是空转")
        self.assertGreater(n_index, 3000, "形状证人：索引必须真有规模")

    def test_bites_when_a_legit_row_disappears_from_index(self):
        """破坏验证：把一条无锚点、标题唯一的归档行从索引里删掉，必须报出来。"""
        repo = Path(crawler_llm_intel.__file__).resolve().parent
        if not (repo / "docs/feeds/articles.json").exists():
            self.skipTest("仓库无 articles.json")
        data = json.loads((repo / "docs/feeds/articles.json").read_text(encoding="utf-8"))
        fields = data["fields"]
        i_u = fields.index("url")
        legit = [r for r in data["articles"]
                 if "#" not in r[i_u] and r[i_u].startswith("https://openai.com/")]
        self.assertTrue(legit, "夹具需要一条 openai 的无锚点行")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            (root / "docs" / "feeds").mkdir(parents=True)
            for p in (repo / "llm-news").glob("*.md"):
                (root / "llm-news" / p.name).write_text(
                    p.read_text(encoding="utf-8"), encoding="utf-8")
            victim = legit[0]
            victim_disp = victim[fields.index("title")]
            victim_orig = (victim[fields.index("original_title")]
                           if "original_title" in fields else "")
            data["articles"] = [r for r in data["articles"] if r is not victim]
            (root / "docs" / "feeds" / "articles.json").write_text(
                json.dumps(data, ensure_ascii=False), encoding="utf-8")
            bad, _, _ = self._missing_without_explanation(root)
        self.assertTrue(bad, "删掉一条合法行后必须报出缺失，否则这条闸是空转")
        self.assertTrue(
            any(victim_disp[:12] in b or (victim_orig and victim_orig[:12] in b)
                for b in bad),
            f"报告必须指名被删的那条（显示或原文；{victim_disp[:20]!r}）：{bad[:3]}")

    def test_case_only_alias_explains_old_url_row(self):
        """同一英文标题只有大小写差异、URL 不同 → 产出层已按标题折叠，守卫不能误报。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            (root / "docs" / "feeds").mkdir(parents=True)
            idx = {
                "fields": ["title", "url", "vendor", "date", "original_title"],
                "articles": [["Introducing the Index", "https://v.example/new",
                              "vendor_a", "", "Introducing the Index"]],
            }
            (root / "docs" / "feeds" / "articles.json").write_text(
                json.dumps(idx, ensure_ascii=False), encoding="utf-8", newline="\n")

            def write_arch(old_title):
                (root / "llm-news" / "vendor_a.md").write_text(
                    "## 全部文章（共 2 篇）\n\n"
                    f"1. [{old_title}](https://v.example/old)\n"
                    "2. [Introducing the Index](https://v.example/new)\n",
                    encoding="utf-8", newline="\n")

            write_arch("Introducing The Index")
            bad, n_index, n_arch = self._missing_without_explanation(root)
            self.assertEqual(n_arch, 2)
            self.assertEqual(n_index, 1)
            self.assertEqual(bad, [], "大小写不同的同名条目已被产出层折叠，不该报漏收")
            # 反面对照：真正不同的标题必须仍被报出，别把大小写折叠当万能解释。
            write_arch("A Different Index")
            bad, _, _ = self._missing_without_explanation(root)
            self.assertTrue(any("A Different Index" in b for b in bad), bad)

    def test_future_dated_archive_waits_until_publication_day(self):
        """RSS 提前一天刊出：归档保留、索引暂缓；到当天仍缺失就必须报警。"""
        class Clock(datetime):
            current = datetime(2026, 11, 11, 10)

            @classmethod
            def now(cls, tz=None):
                return cls.current

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            title = "Gilbert + Tobin rethinks the business of law with AI"
            url = "https://openai.com/index/gilbert-tobin-sam-nickless"
            xml = (f"<rss><channel><item><title>{title}</title><link>{url}</link>"
                   "<pubDate>Thu, 12 Nov 2026 00:00:00 GMT</pubDate>"
                   "</item></channel></rss>")
            with mock.patch.object(crawler_llm_intel, "datetime", Clock), \
                    mock.patch(f"{__name__}.datetime", Clock), \
                    mock.patch.object(crawler_llm_intel, "_repo_root", return_value=root), \
                    mock.patch.object(crawler_llm_intel, "translate_to_zh", side_effect=lambda s: s):
                v = crawler_llm_intel.VendorIntel(
                    vendor_id="openai", brand="OpenAI", homepage="", products=[],
                    all_news_articles=crawler_llm_intel.parse_feed_xml(xml, url))
                crawler_llm_intel.write_news_archives(root / "llm-news", [v])
                feeds = root / "docs" / "feeds"
                crawler_llm_intel.write_rss_feeds(feeds, [v])
                bad, n_index, n_arch = self._missing_without_explanation(root)
                self.assertEqual((n_index, n_arch), (0, 1))
                self.assertEqual(bad, [], "明天发布的归档行暂不入索引是合法排除")

                # 日期一到，旧索引的缺失必须重新报出，不能永久豁免这条文章。
                Clock.current = datetime(2026, 11, 12, 10)
                bad, _, _ = self._missing_without_explanation(root)
                self.assertEqual(len(bad), 1, bad)
                self.assertIn(title[:36], bad[0])
                crawler_llm_intel.write_rss_feeds(feeds, [v])
                bad, n_index, n_arch = self._missing_without_explanation(root)
                self.assertEqual((bad, n_index, n_arch), ([], 1, 1))

                # 已发布和无日期条目均须入索引；真实丢失不能借未来日期豁免。
                for day in ("2026-11-11", "2026-11-12", ""):
                    with self.subTest(date=day):
                        (root / "llm-news" / "openai.md").write_text(
                            f"1. [{title}]({url})" + (f"（{day}）" if day else "") + "\n",
                            encoding="utf-8", newline="\n")
                        (feeds / "articles.json").write_text(json.dumps({
                            "fields": ["title", "url", "vendor", "date", "original_title"],
                            "articles": [],
                        }), encoding="utf-8", newline="\n")
                        bad, _, _ = self._missing_without_explanation(root)
                        self.assertEqual(len(bad), 1, bad)


class TestEveryArchiveLineParses(unittest.TestCase):
    """归档里每条文章行都必须能被解析器读回来：读不回 = 这篇文章从所有产物里消失。

    为什么已有对账闸挡不住：`TestIndexCoverageIndependent` 的缺失清单是**从解析结果出发**
    数行的，一行只要解析器读不出，它就从来没进过 `rows`，那条闸只会看见「归档少了一条」，
    而不是「归档里有一条没人能读」。批量润色标题的脚本如果在 `<!--orig:…-->` 之后再粘一段
    裸文本，行的开头形态完全正常，文章却整篇掉出索引与 feed，按解析对账的守卫一片绿。
    """

    _LINE = re.compile(r"^\d+\.\s+\[.+?\]\((https?://[^)#]+)\)")

    def _unparsable(self, repo):
        bad = []
        for arch in sorted((repo / "llm-news").glob("*.md")):
            parsed = {crawler_llm_intel._article_key(a.url or "")
                      for a in crawler_llm_intel.parse_archived_articles(arch)}
            for i, line in enumerate(arch.read_text(encoding="utf-8").splitlines(), 1):
                s = line.strip()
                m = self._LINE.match(s)
                if not m:
                    continue
                # 行的身份可以是可见链接，也可以是 `<!--url:…-->` 注释里的那条
                keys = [crawler_llm_intel._article_key(m.group(1))]
                ident = re.search(r"<!--\s*url:(.*?)\s*-->", s)
                if ident:
                    keys.append(crawler_llm_intel._article_key(ident.group(1).strip()))
                if not any(k in parsed for k in keys):
                    bad.append(f"{arch.name}:{i}: {s[:70]}")
        return bad

    def test_real_archives_are_fully_readable(self):
        repo = Path(__file__).resolve().parent
        bad = self._unparsable(repo)
        self.assertEqual(bad, [], "归档存在解析器读不回的行:\n" + "\n".join(bad[:15]))
        # 形状证人：扫描范围必须真的覆盖到产物规模，否则「零命中」只是没数过
        lines = sum(1 for f in (repo / "llm-news").glob("*.md")
                    for l in f.read_text(encoding="utf-8").splitlines()
                    if self._LINE.match(l.strip()))
        self.assertGreater(lines, 3000, f"归档行扫描数量异常（{lines}），形状证人失败")

    def test_guard_fires_on_a_line_the_parser_cannot_read(self):
        repo = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "llm-news").mkdir(parents=True)
            victim = None
            for f in sorted((repo / "llm-news").glob("*.md")):
                lines = f.read_text(encoding="utf-8").splitlines()
                hit = next((i for i, l in enumerate(lines)
                            if self._LINE.match(l.strip())
                            and l.strip().endswith("-->")), None)
                if hit is None:
                    continue
                lines[hit] = lines[hit] + "一段解析器读不到的裸文本"
                (root / "llm-news" / f.name).write_text("\n".join(lines) + "\n", encoding="utf-8")
                victim = f"{f.name}:{hit + 1}"
                break
            self.assertIsNotNone(victim, "夹具没造出被污染的行，证人无从开枪")
            bad = self._unparsable(root)
        self.assertTrue(any(b.startswith(victim) for b in bad),
                        f"故意写坏一条归档行后守卫必须点名它（{victim}），实际: {bad[:3]}")


if __name__ == "__main__":
    unittest.main()
