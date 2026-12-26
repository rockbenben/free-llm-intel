"""GitHub Actions 工作流配置与 CI 取集守卫。"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

import crawler_llm_intel
from fulltext import save_bodies
from ops.translation_queue import translation_queue
from tests import CI_EXCLUDED_CLASSES, ci_suite

ROOT = Path(__file__).resolve().parent.parent


class TestWorkflowYaml(unittest.TestCase):
    """测试 GitHub Actions 工作流配置文件 refresh-intel.yml"""

    def setUp(self):
        self.root = ROOT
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

    def test_model_api_is_opt_in_and_does_not_gate_fetch_or_validation(self):
        data = yaml.safe_load(self.workflow_path.read_text(encoding="utf-8"))
        crawl = data["jobs"]["crawl"]
        by_name = {step["name"]: step for step in crawl["steps"]}
        self.assertEqual(crawl["env"]["REFRESH_AI_API_ENABLED"],
                         "${{ vars.REFRESH_AI_API_ENABLED == 'true' }}")
        self.assertEqual(set(data["on"]["workflow_dispatch"]["inputs"]), {"retry"})
        self.assertNotIn("Translate new bodies (machine)", by_name)
        for name in ("Translate new bodies (Luna)", "Score new articles (Gemini Decision)",
                     "Curate closed digests (AI)"):
            self.assertEqual(by_name[name]["if"], "env.REFRESH_AI_API_ENABLED == 'true'")
        step = by_name["Run intel crawler"]
        self.assertIn('if [ "$REFRESH_AI_API_ENABLED" = true ]; then', step["run"])
        self.assertIn("args+=(--ai-review --ai-titles)", step["run"])
        self.assertIn("else\n  args+=(--review-export)", step["run"])
        artifact = by_name["Export local fact review packets"]
        self.assertEqual(artifact["if"], "env.REFRESH_AI_API_ENABLED != 'true'")
        self.assertTrue(artifact["uses"].startswith("actions/upload-artifact@"))
        self.assertEqual(artifact["with"]["name"],
                         "intel-review-packets-${{ github.run_id }}-${{ github.run_attempt }}")
        self.assertEqual(artifact["with"]["path"].splitlines(),
                         [".ai-review/manifest.json", ".ai-review/packets/*.prompt.md"])
        self.assertTrue(artifact["with"]["include-hidden-files"])
        self.assertEqual(artifact["with"]["if-no-files-found"], "error")
        self.assertIn("printf '{}\\n' > .ai-review/manifest.json", step["run"])
        self.assertLess(crawl["steps"].index(step), crawl["steps"].index(artifact))
        for step in crawl["steps"]:
            for key in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
                if key in step.get("env", {}):
                    self.assertEqual(step["env"][key], "${{ vars.REFRESH_AI_API_ENABLED == 'true'"
                                     " && secrets." + key + " || '' }}")
        for name in ("Fetch article bodies (incremental)", "Check changed translations", "Render outputs",
                     "Verify generated artifacts and invariants"):
            self.assertNotIn("if", by_name[name])

    def test_local_translation_queue_only_lists_available_pending_originals(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ledger = root / "docs/feeds/bodies.json"
            ledger.parent.mkdir(parents=True)
            article = "docs/articles/huggingface/intro.en.md"
            source = root / article
            source.parent.mkdir(parents=True)
            source.write_text("Original", encoding="utf-8")
            key = "huggingface\thttps://example.com/intro"
            row = {"en_status": "ok", "zh_status": "pending", "en_path": article}
            save_bodies(ledger, {
                key: row,
                "huggingface\thttps://example.com/unavailable": {
                    **row, "en_path": "docs/articles/huggingface/unavailable.en.md",
                },
                "huggingface\thttps://example.com/translated": {**row, "zh_status": "translated"},
                "huggingface\thttps://example.com/failed": {**row, "en_status": "fetch_failed"},
            })
            before = ledger.read_bytes()
            self.assertEqual(translation_queue(root, "openai"), [])
            queue = translation_queue(root)
            self.assertEqual([item["key"] for item in queue], [key])
            self.assertEqual(queue[0]["en_path"], article)
            self.assertEqual(queue[0]["zh_path"], "docs/articles/huggingface/intro.md")
            self.assertEqual(ledger.read_bytes(), before)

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
        self.assertEqual(data["jobs"]["gate"]["if"], "github.ref == 'refs/heads/main'")
        self.assertEqual(data["jobs"]["crawl"]["needs"], "gate")
        self.assertEqual(data["jobs"]["crawl"]["if"],
                         "github.ref == 'refs/heads/main' && needs.gate.outputs.skip != 'true'")
        self.assertEqual(perms.get("actions"), "write",
                         "推送被拒后要用 gh workflow run 自动重跑，需要 actions: write")

    def test_external_dispatch_is_primary_and_schedule_is_fallback(self):
        """外部定时器发 repository_dispatch 准点触发；schedule 只在当天没成功跑过时兜底。"""
        data = yaml.safe_load(self.workflow_path.read_text(encoding="utf-8"))
        on_trigger = data.get("on") or data.get(True, {})
        self.assertEqual(on_trigger["repository_dispatch"], {"types": ["refresh-intel"]})
        self.assertEqual(data["jobs"]["gate"]["permissions"], {"actions": "read"},
                         "gate 只读运行记录，按最小权限收紧")
        gate = data["jobs"]["gate"]["steps"][0]["run"]
        self.assertIn('"$EVENT" = "schedule"', gate, "只有 schedule 会被跳过，手动与外部触发照常跑")
        self.assertIn("--status success", gate)
        self.assertIn('select(.event != "schedule")', gate, "外部触发、手动与自动重跑的成功都算当天已巡检")
        self.assertIn("|| count=0", gate, "查询失败按没跑过处理，不能让 gate 挡掉当天巡检")
        self.assertIn("TZ=Asia/Shanghai", gate, "「今天」按北京日期算")
        worker = self.root / "ops" / "dispatch-worker"
        src = (worker / "src" / "index.js").read_text(encoding="utf-8")
        self.assertIn('event_type: "refresh-intel"', src)
        self.assertIn('"19 22 * * *"', (worker / "wrangler.jsonc").read_text(encoding="utf-8"),
                      "外部定时器与 schedule 用同一槽位")

    def test_rejected_push_redispatches_once(self):
        """main 前进导致推送被拒时自动重跑一次；权限问题与二次被拒必须报错。"""
        data = yaml.safe_load(self.workflow_path.read_text(encoding="utf-8"))
        on_trigger = data.get("on") or data.get(True, {})
        self.assertEqual(on_trigger["workflow_dispatch"]["inputs"]["retry"]["type"], "boolean")
        step = next(s for s in data["jobs"]["crawl"]["steps"] if s.get("name") == "Commit all updates")
        run = step["run"]
        self.assertIn("git rev-list HEAD..origin/main", run, "先确认是 main 前进，而不是权限问题")
        self.assertIn('if [ "$IS_RETRY" = "true" ]', run, "重跑只允许一次，防止无限循环")
        self.assertIn("gh workflow run refresh-intel.yml", run)
        self.assertIn("-f retry=true", run)
        self.assertLess(run.index('if [ "$IS_RETRY" = "true" ]'), run.index("gh workflow run"))
        self.assertTrue(run.rstrip().endswith("exit 1"),
                        "没推上去的那轮必须以失败结束，否则 gate 会把它当成今天已巡检")
        self.assertEqual(step["env"]["GH_TOKEN"], "${{ github.token }}")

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
        而它前面的 fetch-bodies / ai-bodies 是 continue-on-error（增强层挂了
        不该挡掉当天巡检），两者角色不同，别照抄。
        """
        with open(self.workflow_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        steps = data["jobs"]["crawl"]["steps"]
        names = [s.get("name", "") for s in steps]
        need = ("Run intel crawler", "Fetch article bodies (incremental)",
                "Translate new bodies (Luna)", "Render outputs",
                "Verify generated artifacts and invariants")
        for n in need:
            self.assertIn(n, names, f"缺步骤 {n}")
        self.assertLess(names.index("Translate new bodies (Luna)"),
                        names.index("Render outputs"),
                        "render 必须排在正文步骤之后，否则读不到当天新落的 .md")
        self.assertLess(names.index("Render outputs"),
                        names.index("Verify generated artifacts and invariants"),
                        "render 必须排在 Verify 之前，否则守卫校验的是旧产物")
        step = steps[names.index("Render outputs")]
        fetch = steps[names.index("Fetch article bodies (incremental)")]["run"]
        self.assertIn("--fetch-bodies", fetch)
        self.assertNotIn("--refresh", fetch)
        self.assertNotIn("--retry-unreadable", fetch)
        self.assertNotIn("--allow-browser", fetch)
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
        self.assertLess(names.index("Translate new bodies (Luna)"), qc)
        self.assertLess(qc, names.index("Render outputs"))
        self.assertIn("--translation-qc", daily[qc]["run"])
        self.assertNotIn("--qc-links-advisory", daily[qc]["run"])
        self.assertNotIn("continue-on-error", daily[qc])

        with self.workflow_path.with_name("ci.yml").open(encoding="utf-8") as file:
            ci = yaml.safe_load(file)["jobs"]["verify"]["steps"]
        step = next(step for step in ci if step.get("name") == "Check changed translations")
        self.assertIn("github.event.pull_request.base.sha", step["env"]["QC_BASE"])
        self.assertIn("github.event.before", step["env"]["QC_BASE"])
        self.assertIn('--qc-base "$QC_BASE"', step["run"])
        self.assertIn("--translation-qc", step["run"])
        self.assertNotIn("--qc-links-advisory", step["run"])
        self.assertNotIn("continue-on-error", step)

    def test_daily_reconciles_new_original_title_evidence_before_translation_checks(self):
        steps = yaml.safe_load(self.workflow_path.read_text(encoding="utf-8"))["jobs"]["crawl"]["steps"]
        names = [step.get("name") for step in steps]
        repair = names.index("Reconcile verified original titles")
        self.assertLess(names.index("Run intel crawler"), repair)
        self.assertLess(repair, names.index("Check changed translations"))
        self.assertIn("--repair-original-titles", steps[repair]["run"])
        self.assertFalse(steps[repair].get("continue-on-error"))
        self.assertNotIn("if", steps[repair])

    def test_transaction_recovery_precedes_qc_and_clean_check_blocks_commit(self):
        steps = yaml.safe_load(self.workflow_path.read_text(encoding="utf-8"))["jobs"]["crawl"]["steps"]
        runs = [step.get("run", "") for step in steps]

        def index(text):
            return next(i for i, run in enumerate(runs) if text in run)

        recovery = index("python state_transaction.py --recover")
        guard = index("python state_transaction.py --check")
        self.assertLess(index("--ai-bodies"), recovery)
        self.assertLess(recovery, index("--translation-qc"))
        self.assertLess(index("tests.ci_suite"), guard)
        self.assertLess(guard, index("git add"))
        for step in (steps[recovery], steps[guard]):
            self.assertNotIn("if", step)
            self.assertFalse(step.get("continue-on-error"))
        self.assertIn(".runtime-state/", (self.workflow_path.parents[2] / ".gitignore").read_text(
            encoding="utf-8").splitlines())

    def test_verification_blocks_publication(self):
        for filename, job in (("ci.yml", "verify"), ("refresh-intel.yml", "crawl")):
            with self.subTest(filename=filename):
                data = yaml.safe_load(self.workflow_path.with_name(filename).read_text(encoding="utf-8"))
                config = data["jobs"][job]
                self.assertFalse(config.get("continue-on-error"))
                steps = config["steps"]
                commands = ["--translation-qc", "python -m unittest -v tests.ci_suite"]
                if job == "crawl":
                    commands.insert(1, "--render-only")
                    commands.append("git commit")
                runs = ["\n".join(line.partition("#")[0] for line in step.get("run", "").splitlines())
                        for step in steps]
                last = -1
                for command in commands:
                    index = next((i for i, run in enumerate(runs) if command in run), -1)
                    self.assertGreater(index, last, command)
                    last = index
                    step = steps[index]
                    self.assertFalse(step.get("continue-on-error"), command)
                    self.assertNotIn("if", step, command)
                    self.assertNotIn("|| true", runs[index], command)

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
                      "新增标题的 AI 润色必须随巡检开启，应在模型 API 开启时可用")

    def test_luna_translation_with_job_budget(self):
        crawl = yaml.safe_load(self.workflow_path.read_text(encoding="utf-8"))["jobs"]["crawl"]
        variable = "AI_BODIES_BUDGET_SECONDS"
        self.assertEqual(crawl["env"][variable], "${{ vars.AI_BODIES_BUDGET_SECONDS || '900' }}")
        steps = {step.get("name"): step for step in crawl["steps"]}
        llm = steps["Translate new bodies (Luna)"]
        self.assertIn("refresh_budget.py translate", llm["run"])
        self.assertIn("--ai-bodies", llm["run"].split())
        self.assertFalse(llm.get("continue-on-error", False))
        self.assertNotIn("--ai-bodies-chunk-max", llm["run"])
        self.assertIn("REFRESH_AI_API_ENABLED", steps["Review article categories and offer summaries (AI)"]["if"])
        names = list(steps)
        self.assertLess(names.index("Check entire AI batch before publication"), names.index("Commit all updates"))
        self.assertLess(names.index("Reuse verified original-source decisions"), names.index("Capture shared review plan"))
        self.assertIn("--score-daily", steps["Score new articles (Gemini Decision)"]["run"])
        self.assertNotIn("GEMINI_API_KEY", llm["env"])
        self.assertNotIn("AI_REVIEW_MODEL", llm["env"])
        self.assertNotIn("MT_FALLBACK_PATH", llm["env"])
        self.assertFalse(any("--mt-bodies" in step.get("run", "") for step in steps.values()))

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
            "docs/free-api",
            "docs/en",
            "docs/methodology",
            "docs/llms.txt",
            "docs/sitemap.xml",
            "docs/robots.txt",
        ):
            self.assertIn(needle, commit, f"Commit all updates 缺少 {needle}")

    def test_both_workflows_require_chromium_before_verification(self):
        for filename, job in (("ci.yml", "verify"), ("refresh-intel.yml", "crawl")):
            with self.subTest(filename=filename):
                workflow = yaml.safe_load(self.workflow_path.with_name(filename).read_text(encoding="utf-8"))
                steps = workflow["jobs"][job]["steps"]
                commands = [s.get("run") for s in steps]
                install = commands.index("bash ops/install-chromium.sh")
                self.assertNotIn("continue-on-error", steps[install])
                self.assertLess(install, commands.index("python -m unittest -v tests.ci_suite"))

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
        command = "python -m unittest -v tests.ci_suite"
        self.assertEqual(step["run"], command)
        self.assertIn(command, [s.get("run") for s in verify["steps"]])


def _find_test_bash() -> str:
    if sys.platform != "win32":
        bash = shutil.which("bash")
        if bash:
            return bash
        if sys.platform == "linux" and os.environ.get("GITHUB_ACTIONS") == "true":
            raise FileNotFoundError("Ubuntu CI 缺少 Bash")
        raise unittest.SkipTest("Chromium 安装脚本测试需要 Bash")

    # Windows 的 PATH 可能优先命中 System32 下的 WSL 启动器。
    roots = []
    git = shutil.which("git.exe")
    if git:
        directory = Path(git).parent
        if directory.name.lower() in ("cmd", "bin"):
            roots.append(directory.parent)
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if base := os.environ.get(key):
            roots.append(Path(base) / ("Programs/Git" if key == "LOCALAPPDATA" else "Git"))
    for root in roots:
        for relative in ("bin/bash.exe", "usr/bin/bash.exe"):
            bash = root / relative
            if bash.is_file():
                return str(bash)
    raise unittest.SkipTest("未找到 Git Bash，请检查 Git for Windows 安装目录或 git.exe 的 PATH")


class TestChromiumSetup(unittest.TestCase):
    def test_install_and_recovery(self):
        bash = _find_test_bash()
        env = os.environ.copy()
        env.pop("BASH_ENV", None)
        # 在子 shell 里替换外部命令，避免访问网络或修改测试机。
        harness = r"""
        python() {
            if [[ "$1" == "-" ]]; then
                echo probe
                (( ++probes > failures ))
            else
                echo "$3"
            fi
        }
        fc-list() { if (( fonts )); then echo font; fi; }
        sudo() { echo "$2"; fonts=1; }
        probes=0 failures=$1 fonts=$2
        source ops/install-chromium.sh
        """
        for failures, fonts, expected in (
            (0, 1, ["install", "probe"]),
            (0, 0, ["install", "probe", "update", "install"]),
            (1, 1, ["install", "probe", "install-deps", "probe"]),
            (2, 1, ["install", "probe", "install-deps", "probe"]),
        ):
            with self.subTest(failures=failures, fonts=fonts):
                result = subprocess.run(
                    [bash, "--noprofile", "--norc", "-c", harness, "test", str(failures), str(fonts)],
                    cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=15,
                )
                self.assertEqual(result.returncode == 0, failures < 2, result.stderr)
                self.assertEqual([line for line in result.stdout.splitlines()
                                  if not line.startswith("::warning::")], expected)


class TestBashDiscovery(unittest.TestCase):
    def test_linux_uses_path_and_requires_bash_in_actions(self):
        with mock.patch.object(sys, "platform", "linux"), \
                mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), \
                mock.patch.object(shutil, "which", return_value="/bin/bash") as which:
            self.assertEqual(_find_test_bash(), "/bin/bash")
            which.return_value = None
            with self.assertRaises(FileNotFoundError):
                _find_test_bash()

    def test_windows_prefers_git_installation_and_ignores_wsl(self):
        custom = ROOT / "Custom Git"
        system = ROOT / "Program Files"
        local = ROOT / "Local"
        paths = {"git.exe": str(custom / "cmd/git.exe"), "bash": "C:/Windows/System32/bash.exe"}
        candidates = [custom / "bin/bash.exe", system / "Git/bin/bash.exe",
                      local / "Programs/Git/usr/bin/bash.exe"]
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.dict(os.environ, {"ProgramFiles": str(system), "LOCALAPPDATA": str(local)}, clear=True), \
                mock.patch.object(shutil, "which", side_effect=paths.get), \
                mock.patch.object(Path, "is_file", lambda path: path in candidates):
            while candidates:
                self.assertEqual(_find_test_bash(), str(candidates[0]))
                candidates.pop(0)
            paths.pop("git.exe")
            with self.assertRaisesRegex(unittest.SkipTest, "Git Bash"):
                _find_test_bash()

    def test_bash_launch_failure_is_an_error(self):
        bash = str(ROOT / "Git Bash/bin/bash.exe")
        with mock.patch(f"{__name__}._find_test_bash", return_value=bash), \
                mock.patch.object(subprocess, "run", side_effect=PermissionError("denied")) as run:
            result = TestChromiumSetup("test_install_and_recovery").run()
        self.assertFalse(result.skipped)
        self.assertTrue(result.errors)
        self.assertIn("PermissionError", result.errors[0][1])
        self.assertEqual(run.call_args.args[0][0], bash)


class TestRepositoryLayout(unittest.TestCase):
    def test_repository_root_has_no_misplaced_tests_or_logs(self):
        misplaced = [p.name for pattern in ("*.log", "test_*.py", "*_test.py", "*.test.mjs")
                     for p in ROOT.glob(pattern) if p.is_file()]
        self.assertEqual(misplaced, [], "日志放 logs/，Python 测试放 tests/，浏览页测试放 docs/")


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
        discovered = unittest.TestLoader().discover(str(ROOT))
        expected = [i for i in self._ids(discovered)
                    if i.rsplit(".", 2)[-2] not in CI_EXCLUDED_CLASSES]
        self.assertTrue(ids, "CI 测试集不能为空")
        self.assertCountEqual(ids, expected,
                              "测试文件一律放在 tests/ 里，根目录不要再放 test_*.py")

    def test_cleanup_test_is_ci_safe(self):
        """清理标记的测试已隔离到临时目录，CI 应当覆盖它。"""
        self.assertNotIn("TestCrawlerCleanup", CI_EXCLUDED_CLASSES,
                         "该测试已改为在临时目录里跑，不该再被排除")
        ids = self._ids(ci_suite())
        self.assertTrue(any("TestCrawlerCleanup" in i for i in ids),
                        "TestCrawlerCleanup 必须真的在 CI 测试集里，否则这段清理逻辑零覆盖")



if __name__ == "__main__":
    unittest.main()
