"""巡检主流程：快照状态、失败护栏、网络层与页面判别。"""

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import crawler_llm_intel
import provider_profiles

ROOT = Path(__file__).resolve().parent.parent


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

    def test_writer_conflict_stops_before_cleanup_but_allows_read_only(self):
        from state_transaction import writer_lock
        c = crawler_llm_intel
        marker = self.fake_root / ".ai-changed"
        marker.write_bytes(b"keep")
        with writer_lock(self.fake_root), mock.patch.object(c, "_cmd_translation_qc", return_value=0):
            self.assertEqual(self._run_main(), 1)
            self.assertEqual(c.main(["--translation-qc"]), 0)
        self.assertEqual(marker.read_bytes(), b"keep")

    def test_snapshot_access_failure_does_not_rebaseline(self):
        c = crawler_llm_intel
        (self.fake_root / c.SNAPSHOT_STATE).write_bytes(b'{"sources":{}}')
        with mock.patch.object(Path, "read_text", side_effect=PermissionError), \
                self.assertRaises(PermissionError):
            c.SnapshotState(self.fake_root)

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


class TestStructuredFactSources(unittest.TestCase):
    def test_complete_markdown_and_explicit_accept(self):
        body = "# Pricing\n" + "x" * 21000 + "\nFinal entitlement evidence."
        response = mock.Mock(status_code=200, url="https://example.test/pricing",
                             encoding="utf-8", text=body,
                             headers={"Content-Type": "text/markdown; charset=utf-8"})
        session = mock.Mock()
        session.get.return_value = response
        page = crawler_llm_intel.fetch_url(session, response.url, "pricing",
                                          lang="en", accept="text/markdown")
        self.assertTrue(page.snapshot_ok)
        self.assertEqual(page.snapshot_text, body)
        self.assertEqual(session.get.call_args.kwargs["headers"]["Accept"], "text/markdown")

    def test_truncated_markdown_is_not_verified(self):
        response = mock.Mock(status_code=200, url="https://example.test/pricing",
                             encoding="utf-8", text="# Pricing\n" + "x" * 1000,
                             headers={"Content-Type": "text/markdown"})
        session = mock.Mock()
        session.get.return_value = response
        page = crawler_llm_intel.fetch_url(session, response.url, "pricing", raw_limit=500)
        self.assertFalse(page.snapshot_ok)
        self.assertFalse(page.ok)

    def test_config_no_duplicate_homepage_fallback(self):
        c = crawler_llm_intel
        vendors, sources = c.parse_yaml(ROOT / "llm-intel.yaml")
        homepage = {v["id"]: c._norm_url(v.get("homepage", "")) for v in vendors}
        explicit_types = c.INTEL_TYPES | c.CONDITION_TYPES | c.NEWS_TYPES
        for source in sources:
            if source["type"] not in explicit_types:
                self.assertNotEqual(c._norm_url(source["url"]), homepage[source["vendor_id"]], source)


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



if __name__ == "__main__":
    unittest.main()
