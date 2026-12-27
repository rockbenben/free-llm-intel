"""模型发布雷达与周报 / 月报。"""

import hashlib
import json
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import ai_review
import crawler_llm_intel

ROOT = Path(__file__).resolve().parent.parent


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
        data = json.loads(index_path.read_text(encoding="utf-8"))
        self.assertEqual(data["count"], len(data["digests"]))
        archived = {path.relative_to(repo / "docs").as_posix()
                    for path in (repo / "docs/digests").glob("*/*.md")}
        self.assertCountEqual([row["path"] for row in data["digests"]], archived)
        frozen = json.loads((repo / "digest_curations.json").read_text(encoding="utf-8"))["curations"]
        indexed = {f"{row['kind']}:{row['period']}": row for row in data["digests"]}
        for key, entry in frozen.items():
            self.assertIn(key, indexed, "已冻结期数缺少归档索引")
            if entry.get("schema_version") == 2:
                self.assertEqual(key, f"{entry['kind']}:{entry['period']}")
                self.assertTrue(crawler_llm_intel._is_v2_curation(entry), key)
                urls = [item["url"] for item in entry["selected"]]
                self.assertTrue(all(urls), key)
                self.assertEqual(len(urls), len(set(urls)), key)
                with self.subTest(period=key):
                    row = indexed[key]
                    md = (repo / "docs" / row["path"]).read_text(encoding="utf-8")
                    self.assertEqual(row["curator"], entry["curator"])
                    self.assertEqual(row["counts"]["selected"], len(urls))
                    self.assertIn(entry["summary"], md)
                    picks = md.partition("## 本期精选\n")[2].partition("\n## ")[0]
                    published = re.findall(
                        r"^- `([^`]+)` \*\*.*?\*\*：\[.*?\]\(([^)]+)\).*?。(.*)$",
                        picks, re.M)
                    self.assertCountEqual(published, [
                        (item["tag"], crawler_llm_intel._digest_url(item["url"]), item["reason"])
                        for item in entry["selected"]])
        for row in data["digests"]:
            self.assertEqual(row["path"], f"digests/{row['kind']}/{row['period']}.md")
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
        self.assertNotIn("变更字段", weekly)
        self.assertIn("## 原厂新模型发布", weekly)
        self.assertIn(f"read.html?read=demo/{slug}&lang=zh", weekly)
        self.assertIn(f"read.html?read=demo/{slug}&lang=en", weekly)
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

    def test_frozen_ledger_read_errors_never_become_empty_updates(self):
        c = crawler_llm_intel
        path = self.root / c.DIGEST_CURATIONS_FILE
        self.assertEqual(c.load_digest_curations(path), {})
        for raw in (b'{', b'[]', b'{}', b'{"curations":{"old":{},"bad":null}}'):
            path.write_bytes(raw)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                c.apply_digest_curations(self.root, {}, [], "", [])
            self.assertEqual(path.read_bytes(), raw)
        c.save_digest_curations(path, {"monthly:2026-10": {}})
        original = path.read_bytes()
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("busy")), \
                self.assertRaises(PermissionError):
            c.apply_digest_curations(self.root, {}, [], "", [])
        self.assertEqual(path.read_bytes(), original)

    def test_atomic_digest_ledgers_preserve_previous_bytes(self):
        c = crawler_llm_intel
        for save in (c.save_digest_scores, c.save_digest_curations):
            path = self.root / (save.__name__ + ".json")
            path.write_bytes(b"{}\r\n")
            with self.subTest(save=save), \
                    mock.patch("atomic_io.replace_with_retry", side_effect=PermissionError), \
                    self.assertRaises(PermissionError):
                save(path, {})
            self.assertEqual(path.read_bytes(), b"{}\r\n")
            self.assertFalse(list(self.root.glob("*.tmp")))

    def test_atomic_historical_digest_failure(self):
        c = crawler_llm_intel
        intel = self._intel([c.Article(title="免费 API 上线", url="https://demo.test/free",
                                       date="2026-12-08")])

        def render():
            return c.write_digests(self.root, [intel], "", [], {}, feeds_dir=self.root / "docs/feeds",
                                   feeds_base="https://site.test/feeds", today=date(2027, 1, 5))

        issues, _ = render()
        for kind in ("weekly", "monthly"):
            path = self.root / "docs" / next(i["path"] for i in issues if i["kind"] == kind)
            original = path.read_bytes()
            path.write_bytes(b"old archive")
            with mock.patch("atomic_io.replace_with_retry", side_effect=PermissionError) as publish, \
                    self.assertRaises(PermissionError):
                render()
            self.assertEqual(publish.call_args.args[1], path)
            self.assertEqual(path.read_bytes(), b"old archive")
            self.assertFalse(list(path.parent.glob("*.tmp")))
            render()
            self.assertEqual(path.read_bytes(), original)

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

    def test_frozen_picks_survive_later_decision_exclusion_only_on_replay(self):
        c = crawler_llm_intel
        today = date(2027, 1, 5)
        url = "https://demo.test/licenses"
        article = c.Article(title="开放权重许可自查指南", date="2026-12-08", url=url)
        intel = [self._intel([article])]
        summary = "本期关注开放权重模型的商用边界，部署前应先检查许可证条款与再分发限制。"
        pick = {"url": url, "tag": "避坑", "reason": "逐项核对商用和再分发限制，避免上线后返工。"}
        entries = [dict(kind=kind, period=period, curator="agent", model="agent",
                        summary=summary, selected=[pick])
                   for kind, period in (("weekly", "2026-W50"), ("monthly", "2026-12"))]
        entries[1]["monthly_analysis"] = [
            {"topic": "下月关注", "insight": "下月继续关注实际商用授权的变化，并检查各版本的再分发许可证与上线流程。",
             "refs": [url]}]
        for entry in entries:
            _, errors = c.apply_digest_curations(self.root, entry, intel, "", [], today=today)
            self.assertEqual(errors, [])
        scores = {c._digest_score_key("demo", url): {
            "rubric_version": c.DIGEST_SCORE_RUBRIC_VERSION, "excluded": True, "rank": -1}}
        c.save_digest_scores(self.root / c.DIGEST_SCORES_FILE, scores)
        for entry in entries:
            spec = c._parse_period_spec(entry["kind"], entry["period"])
            packet = c.build_digest_packet(self.root, intel, "", [], spec, today=today)
            self.assertEqual(packet["candidates"], [])
            _, errors = c.apply_digest_curations(self.root, entry, intel, "", [], today=today)
            self.assertTrue(any("不在本期" in err for err in errors))
            # 历史重编显式保留同一期已冻结选文，但仍不能借此新增被排除的选文或跨期。
            saved, errors = c.apply_digest_curations(
                self.root, entry, intel, "", [], today=today, keep_frozen=True)
            self.assertEqual(saved, [f"{entry['kind']}:{entry['period']}"])
            self.assertEqual(errors, [])
            outside = [self._intel([c.Article(title=article.title, date="2026-11-08", url=url)])]
            _, errors = c.apply_digest_curations(
                self.root, entry, outside, "", [], today=today, keep_frozen=True)
            self.assertTrue(any("不在本期" in err for err in errors))

        def render(case, articles, releases=(), curations=None):
            issues, _ = c.write_digests(self.root, [self._intel(articles)], "", releases, {},
                                        feeds_dir=self.root / "docs/feeds" / case, today=today,
                                        curations=curations)
            return {i["period"]: i for i in issues}

        duplicate = c.Article(title=article.title, date=article.date, url="https://demo.test/repost")
        issues = render("replay", [article, duplicate])
        for entry in entries:
            with self.subTest(period=entry["period"]):
                issue = issues[entry["period"]]
                self.assertEqual(issue["curator"], "agent")
                self.assertEqual(issue["summary_text"], summary)
                self.assertEqual([a["url"] for a in issue["selected"]], [url])
        self.assertEqual(c.load_digest_scores(self.root / c.DIGEST_SCORES_FILE), scores)

        other = c.Article(title="开放权重许可自查指南：免费额度与 API 成本",
                          date=article.date, url="https://demo.test/other")
        for case, articles, releases in (
            ("missing", [], []),
            ("date", [c.Article(title=article.title, date="2026-11-01", url=url)], []),
            ("seo", [c.Article(title="Best LLM Providers", date=article.date, url=url)], []),
            ("release", [article], [dict(date=article.date, vendor_id="demo", url=url,
                                         title=article.title, model="Demo")]),
        ):
            with self.subTest(case=case):
                issue = render(case, [other, *articles], releases)["2026-W50"]
                self.assertEqual(issue["curator"], "none")
                self.assertNotIn(url, [a["url"] for a in issue["selected"]])

        # 另一个精选失效时，不能把被预评分排除的文章带入自动速览。
        broken = dict(entries[0], selected=[pick, dict(pick, url="https://demo.test/missing")])
        fallback = render("fallback", [article, other], curations={"weekly:2026-W50": broken})
        self.assertEqual(fallback["2026-W50"]["curator"], "none")
        self.assertEqual([a["url"] for a in fallback["2026-W50"]["selected"]], [other.url])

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
        self.assertIn("。新增免费推理 API", w50_md)
        index = json.loads((self.root / "docs/feeds/digests.json").read_text(encoding="utf-8"))
        w50 = next(row for row in index["digests"] if row["period"] == "2026-W50")
        self.assertIn("Demo AI 把免费额度翻倍", w50["summary"])
        feed = (self.root / "docs/feeds/llm-weekly.xml").read_text(encoding="utf-8")
        self.assertIn("Demo AI 把免费额度翻倍", feed)

    def test_weekly_and_monthly_selection_caps(self):
        for kind, limit in (("weekly", 5), ("monthly", 8)):
            spec = dict(kind=kind, start="2026-12-01", end="2026-12-07")
            packet = crawler_llm_intel._digest_collect_period_inputs(self.root, [], "", [], spec)
            self.assertEqual((packet["limit"], packet["per_vendor"]), (limit, 2))
            candidates = [{"vendor_id": "v", "url": f"https://demo.test/tool-{i}"} for i in range(3)]
            selected = [{"tag": "工具", "url": c["url"], "reason": "用" * 20} for c in candidates]
            _, errors = crawler_llm_intel.validate_digest_curation(
                {"summary": "评" * 80, "selected": selected}, [], [], candidates,
                kind=kind, period="2026-12" if kind == "monthly" else "2026-W50",
                limit=packet["limit"], per_vendor=packet["per_vendor"])
            self.assertTrue(any("单厂商上限" in error for error in errors), errors)

    def test_monthly_evidence_and_continuous_net_change(self):
        c = crawler_llm_intel
        rows = [{"vendor_id": "demo", "brand": "Demo", "date": "2026-11-01",
                 "diffs": [("free_quota", "10 → 20"), ("validity", "A → B")],
                 "ref": "change:demo:2026-11-01"},
                {"vendor_id": "demo", "brand": "Demo", "date": "2026-11-27",
                 "diffs": [("free_quota", "20 → 30"), ("validity", "C → D")],
                 "ref": "change:demo:2026-11-27"}]
        group, = c._digest_monthly_changes(rows)
        self.assertEqual(group["net"]["free_quota"], {"before": "10", "after": "30", "unchanged": False})
        self.assertNotIn("validity", group["net"])
        data = {"summary": "本月两条额度记录明确说明免费用量发生变化，下月应继续检验实际账户中的额度和消费情况。",
                "selected": [], "monthly_analysis": [
                    {"topic": "额度与成本", "insight": "本月同一字段连续调整，月初前值为十、月末后值为三十，不把中间额度继续当作现行权益。",
                     "refs": [rows[0]["ref"], rows[1]["ref"]]},
                    {"topic": "下月关注", "insight": "使用实际账户核对额度变化何时生效，不从台账记录推断未明确的领取条件。",
                     "refs": [rows[1]["ref"]]}]}
        kwargs = dict(kind="monthly", period="2026-11", limit=8, per_vendor=2,
                      require_monthly_analysis=True)
        self.assertFalse(c.validate_digest_curation(data, rows, [], [], **kwargs)[1])
        url = "https://demo.test/releases#same-anchor"
        facts = c._digest_monthly_evidence(rows, [{"url": url, "title": "Official release"}],
                                           [{"url": url, "title": "Different candidate"}])
        self.assertEqual(facts[url][1]["title"], "Official release")

        data["monthly_analysis"][0]["refs"].append("change:fake:2026-11-01")
        self.assertTrue(c.validate_digest_curation(data, rows, [], [], **kwargs)[1])
        same_day = [rows[0], dict(rows[1], date=rows[0]["date"])]
        self.assertNotIn("free_quota", c._digest_monthly_changes(same_day)[0]["net"])

    def test_curation_length_boundaries(self):
        candidate = {"url": "https://demo.test/tool", "vendor_id": "demo"}
        for summary, reason, valid in ((29, 15, False), (30, 15, True), (260, 120, True),
                                       (261, 120, False), (80, 14, False), (80, 121, False)):
            with self.subTest(summary=summary, reason=reason):
                item = {"url": candidate["url"], "tag": "工具", "reason": "用" * reason}
                cleaned, errors = crawler_llm_intel.validate_digest_curation(
                    {"summary": "评" * summary, "selected": [item]}, [], [], [candidate],
                    kind="weekly", period="2026-W50", limit=5, per_vendor=2)
                self.assertEqual(not errors, valid, errors)
                self.assertEqual(cleaned is not None, valid)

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
        self.assertNotIn("策展方式", w50_md)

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



if __name__ == "__main__":
    unittest.main()

class TestDigestDisplayBudget(unittest.TestCase):
    def test_same_vendor_same_day_distinct_changes_have_unique_stable_refs(self):
        first = "### Demo（`demo`）\n- 摘要：额度变化 #1\n- `free_quota`：A → B\n\n"
        second = "### Demo（`demo`）\n- 摘要：额度变化 #2\n- `free_quota`：B → C\n\n"
        other = "### Other（`other`）\n- 摘要：新增模型\n- `free_models`：X → Y\n\n"
        def collect(blocks):
            return crawler_llm_intel._digest_changes_for(
                "# 情报变更日志\n\n## 2026-12-28\n\n" + blocks,
                "2026-12-28", "2026-12-28")

        rows = collect(first + second + first + other)
        self.assertEqual(len(rows), 3)
        refs = {row["summary"]: row["ref"] for row in rows}
        self.assertEqual(len(set(refs.values())), 3)
        self.assertRegex(refs["额度变化 #1"], r"^change:demo:2026-12-28:[0-9a-f]{12}$")
        self.assertRegex(refs["额度变化 #2"], r"^change:demo:2026-12-28:[0-9a-f]{12}$")
        self.assertEqual(refs["新增模型"], "change:other:2026-12-28")
        self.assertEqual(refs, {row["summary"]: row["ref"] for row in collect(second + other + first)})

    def test_action_first_and_older_vendor_policy_does_not_replace_latest(self):
        rows = [
            {"date": "2026-12-08", "vendor_id": "plan", "summary": "旧价格下线"},
            {"date": "2026-12-09", "vendor_id": "plan", "summary": "现行方案"},
            {"date": "2026-12-08", "vendor_id": "stop", "summary": "服务截止"},
            {"date": "2026-12-10", "vendor_id": "routine", "summary": "文档刷新"},
        ]
        picked = crawler_llm_intel._digest_changes_preview(rows)
        self.assertEqual([r["summary"] for r in picked], ["服务截止", "文档刷新", "现行方案"])
        self.assertEqual(len(rows), 4)

    def test_report_totals_cover_appendix_and_headline_stays_compact(self):
        changes = [
            {"date": "2026-12-07", "vendor_id": f"v{i}", "brand": f"v{i}",
             "summary": f"独立政策记录 {i}", "diffs": []}
            for i in range(13)
        ]
        releases = [
            {"date": "2026-12-07", "vendor_id": "v", "brand": "V",
             "title": f"独立模型公告 {i}", "url": f"https://demo.test/a{i}", "model": f"M{i}"}
            for i in range(11)
        ]
        releases.append({**releases[0], "model": "Second variant"})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(
                crawler_llm_intel, "parse_intel_changelog", return_value=changes):
            root = Path(d)
            issues, _ = crawler_llm_intel.write_digests(
                root, [], "", releases, {}, feeds_dir=root/"docs/feeds", today=date(2026,12,14))
            issue, = issues
            self.assertEqual(issue["counts"]["changes"], 13)
            self.assertEqual(issue["counts"]["shown_changes"], 12)
            self.assertEqual(issue["counts"]["releases"], 11)
            self.assertEqual(issue["counts"]["shown_releases"], 10)
            self.assertEqual(sum(len(r["models"]) for r in issue["releases"]), 12)
            self.assertIn("## 其他额度与政策记录", issue["markdown"])
            self.assertIn("## 其他原厂发布公告", issue["markdown"])
            for row in changes:
                self.assertEqual(issue["markdown"].count(row["summary"] + "。"), 1)
            for row in releases[:-1]:
                self.assertIn(row["url"] + ")", issue["markdown"])


class TestDigestPublicCopy(unittest.TestCase):
    def test_change_summary_hides_internal_note_but_keeps_numbers(self):
        source = "本期免费额度为 14 元；导航栏调整不构成事实变化"
        self.assertEqual(crawler_llm_intel._digest_policy_copy(source), "本期免费额度为 14 元。")
        source = "下架 qwen-plus，因此需更新 free_models 示例并说明下架状态。"
        self.assertEqual(crawler_llm_intel._digest_policy_copy(source), "下架 qwen-plus。")
        source = "首充 20 元；仅适用于首次付费。"
        self.assertEqual(crawler_llm_intel._digest_policy_copy(source), source)

class TestDigestTagConsistency(unittest.TestCase):
    def test_conflict_is_atomic_and_the_same_article_can_be_retagged_in_one_batch(self):
        c = crawler_llm_intel
        day = date(2027, 1, 5)
        url = "https://demo.test/guide#benchmark"
        art = c.Article(title="公开端点的延迟与质量基准", url=url, date="2026-12-08")
        intel = [c.VendorIntel(vendor_id="demo", brand="Demo", homepage="https://demo.test",
                               products=[], all_news_articles=[art])]
        def edition(kind, period, tag):
            return {"kind": kind, "period": period,
                    "summary": "本期有一篇多端点测试。请先用同一任务核对延迟和质量，再决定是否迁移。",
                    "selected": [{"url": url, "tag": tag,
                                  "reason": "在相同任务下对照端点的耗时与完成率，作为选型依据。"}]}
        w = edition("weekly", "2026-W50", "实测")
        m = edition("monthly", "2026-12", "工具")
        m["monthly_analysis"] = [
            {"topic": "下月关注", "insight": "下月继续用同一任务衡量端点的延迟和质量，并在实际迁移前核对稳定性。",
             "refs": [url]}]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(c.apply_digest_curations(root, w, intel, "", [], today=day),
                             (["weekly:2026-W50"], []))
            path = root / c.DIGEST_CURATIONS_FILE
            before = path.read_bytes()
            packet = c.build_digest_packet(
                root, intel, "", [], c._parse_period_spec("monthly", "2026-12"), today=day)
            self.assertEqual(packet["candidates"][0]["published_tag"], "实测")
            saved, errors = c.apply_digest_curations(root, m, intel, "", [], today=day)
            self.assertEqual(saved, [])
            self.assertIn("标签不一致", errors[0])
            self.assertEqual(path.read_bytes(), before)
            w["selected"][0]["tag"] = "工具"
            self.assertEqual(c.apply_digest_curations(
                root, {"curations": {"weekly": w, "monthly": m}}, intel, "", [], today=day),
                (["weekly:2026-W50", "monthly:2026-12"], []))
            w["selected"][0]["url"] = url.replace("#benchmark", "#other")
            w["selected"][0]["tag"] = "避坑"
            keys = c._digest_published_tags({"weekly:2026-W50": w, "monthly:2026-12": m})
            self.assertEqual(len(keys), 2)

    def test_old_and_uncertain_tag_hints_are_not_forwarded_but_rank_remains(self):
        c = crawler_llm_intel
        d = c._parse_decision_result({"answers": {
            "practical_value": {"score": 2.5},
            "should_exclude": {"noul": 0.01},
            "primary_tag": {"choice": "save_cost", "confidence": 0.20}}})
        self.assertEqual(d["tag"], "")
        self.assertGreater(d["rank"], 2)
        url = "https://demo.test/practical"
        intel = [c.VendorIntel(vendor_id="demo", brand="Demo", homepage="https://demo.test",
                               products=[], all_news_articles=[
            c.Article(title="可复用的端点部署教程", url=url, date="2026-12-08")])]
        old = {**d, "tag": "省钱"}
        old.pop("tag_rule_version")
        with tempfile.TemporaryDirectory() as tmp:
            rows, total, _ = c._digest_candidate_articles(
                Path(tmp), intel, "2026-12-07", "2026-12-13", set(),
                site_base="", decision_scores={c._digest_score_key("demo", url): old})
        self.assertEqual(total, 1)
        self.assertNotIn("tag", rows[0]["decision"])
        self.assertEqual(rows[0]["score"], round(old["rank"] * 60, 2))
