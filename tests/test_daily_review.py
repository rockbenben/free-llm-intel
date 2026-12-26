"""Daily executor contract; no real model or network calls."""
import tempfile
import subprocess
from datetime import date
import unittest
from pathlib import Path
from unittest.mock import patch

import fulltext
from ops import daily_review as daily


class DailyReviewTests(unittest.TestCase):
    def test_ledger_only_failure_blocks_both_modes_until_resolved(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {
                "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}):
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args], encoding="utf-8").strip()
            url = "https://example.org/article"
            key = "demo\t" + url
            def status(value):
                daily.save_json(root / daily.BODY_LEDGER, {"bodies": {key: {"en_status": value}}})
            git("init", "-q")
            daily.save_json(root / daily.ARTICLE_INDEX, {"articles": [["旧文", url, "demo", "", "Old article"]]})
            status("unreachable")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "base")
            base = git("rev-parse", "HEAD")
            daily.save_json(root / ".ai-review/manifest.json", {})
            for mode in ("ci", "agent"):
                owner = dict(base=base, mode=mode, run_id="123", run_attempt="1")
                daily.save_json(root / daily.daily_facts.START, owner)
                daily.save_json(root / daily.FACT_REPORT, dict(owner, requested=[], reviewed=[], held=[],
                                                               unresolved=[], results={}, packets={}))
                with self.subTest(mode=mode), patch.object(daily, "__file__", str(root / "ops/daily_review.py")):
                    args = ["check", "--mode", mode, "--base", base]
                    status("fetch_failed")
                    plan = daily.build_plan(root, base, mode)
                    self.assertEqual(plan["classifications"], [])
                    self.assertEqual(plan["retry_keys"], [key])
                    self.assertEqual(daily.main(args), 1)
                    status("unreachable")
                    self.assertEqual(daily.main(args), 0)

    def test_ci_missing_original_distinguishes_confirmed_gaps_from_failed_execution(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {
                "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1", "REFRESH_AI_API_ENABLED": "true"}):
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args], encoding="utf-8").strip()
            git("init", "-q")
            git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "--allow-empty", "-m", "base")
            base = git("rev-parse", "HEAD")
            owner = dict(base=base, mode="ci", run_id="123", run_attempt="1")
            daily.save_json(root / daily.daily_facts.START, owner)
            daily.save_json(root / daily.FACT_REPORT, dict(owner, requested=[], reviewed=[], held=[], unresolved=[]))
            statuses = ("unreachable", "paywall", "index_page", "fetch_failed", "ok", "missing")
            urls = {s: "https://example.org/" + s for s in statuses}
            keys = {s: "demo\t" + url for s, url in urls.items()}
            daily.save_json(root / daily.ARTICLE_INDEX, {"articles": [
                ["发布计划", url, "demo", "", "Release Plans"] for url in urls.values()]})
            daily.save_json(root / daily.BODY_LEDGER, {"bodies": {
                keys[s]: {"en_status": s} for s in statuses if s != "missing"}})
            args = ["--mode", "ci", "--base", base]
            with patch.object(daily, "__file__", str(root / "ops/daily_review.py")), \
                    patch.object(daily.ai_review, "call_llm") as model:
                self.assertEqual(daily.main(["ai", *args]), 0)
                holds = daily.read_json(root / daily.HOLDS)["holds"]
                self.assertEqual(set(holds), {keys[s] for s in ("unreachable", "paywall", "index_page")})
                self.assertTrue(all(h["type"] == "source_unavailable" for h in holds.values()))
                result = root / "check.json"
                self.assertEqual(daily.main(["check", *args, "--output", str(result)]), 1)
                self.assertCountEqual(daily.read_json(result)["unresolved"]["classifications"],
                                      [keys[s] for s in ("fetch_failed", "ok", "missing")])
                ledger = daily.read_json(root / daily.BODY_LEDGER)
                ledger["bodies"][keys["unreachable"]]["en_status"] = "fetch_failed"
                ledger["bodies"][keys["index_page"]]["en_status"] = "paywall"
                daily.save_json(root / daily.BODY_LEDGER, ledger)
                self.assertEqual(daily.main(["check", *args, "--output", str(result)]), 1)
                self.assertCountEqual(daily.read_json(result)["unresolved"]["classifications"],
                                      [keys[s] for s in statuses if s != "paywall"])
                failed = keys["fetch_failed"]
                row = next(r for r in daily.read_json(result)["classifications"] if r["url"] == urls["fetch_failed"])
                for category, reason in [("missing_terms", "官方公告未说明属于新功能还是维护"),
                                         ("conflicting_evidence", "公告与产品页陈述相互冲突")]:
                    holds[failed] = dict(execution="reviewed", revision=row["revision"], source_status="fetch_failed",
                                         type=category, reason=reason)
                    daily.save_json(root / daily.HOLDS, dict(owner, holds=holds))
                    self.assertEqual(daily.main(["check", *args, "--output", str(result)]), 1)
                    self.assertIn(failed, daily.read_json(result)["unresolved"]["classifications"])
                model.assert_not_called()

    def test_recurring_entitlement_cannot_lose_external_scope_or_invert_price(self):
        quota = "每月免费 200 次"
        en = "200 free requests monthly"
        for extra, quote, zh, english in [
            ({"preconditions": ["Pro 套餐每月 $10，但须先开通才能使用免费额度"]}, quota, quota, en),
            ({"preconditions": ["A subscription costs $10 but is required for access."]}, quota, quota, en),
            ({"preconditions": ["需信用卡"]}, quota, quota + "，需信用卡", en + ", no credit card required"),
            ({"preconditions": ["需添加付款方式"]}, quota, quota + "，需添加付款方式", en + ", no payment method required"),
            ({"preconditions": ["免信用卡"]}, quota, quota + "，免信用卡", en + ", credit card required"),
            ({"preconditions": ["需实名验证"]}, quota, quota + "，需实名验证", en + " without identity verification"),
            ({"preconditions": ["需信用卡或身份验证"]}, quota, quota, en),
            ({"tier_caveats": ["仅供评估"]}, quota, quota + "，仅供评估", en + " for commercial production"),
            ({"tier_caveats": ["仅供评估"]}, quota, quota, en),
            ({"no_card": True}, quota, quota, en + ". A credit card is required."),
            ({}, "每月最多免费 200 次", "每月最多免费 200 次", "At least 200 free requests monthly"),
            ({"tier_caveats": ["另有学生套餐每月 $10，含 1000 次调用"]}, quota, "仅限学生每月免费 200 次", en + " for students only"),
            ({"tier_caveats": ["另有套餐每月 $10，免费额度仅限指定模型"]}, quota, quota, en),
            ({"tier_caveats": ["另有 Pro 套餐每月 $10，免费额度仅首月有效"]}, quota, quota, en),
            ({"tier_caveats": ["另有 Pro 套餐每月 $10，免费额度仅供学生使用"]}, quota, quota, en),
            ({"tier_caveats": ["另有 Pro 套餐每月 $10。免费额度仅供学生使用"]}, quota, quota, en),
            ({"tier_caveats": ["Optional Pro plan costs $10, the free allowance is a trial."]}, quota, quota, en),
            ({"preconditions": ["A subscription costs $20 per month. It is required for access."]}, quota, quota, en),
            ({"preconditions": ["A subscription is required.", "This plan costs $20 per month."]}, quota, quota, en),
            ({"preconditions": ["Pro 套餐每月 $10，免费额度需先订阅该套餐"]}, quota, quota, en),
            ({"preconditions": ["The Pro plan costs $10. The free quota requires it."]}, quota, quota, en),
            ({"preconditions": ["The Pro plan costs $10, the free tier requires registration and a subscription."]},
             quota, quota, en),
            ({"preconditions": ["A subscription costs $10, and is required for access."]}, quota, quota, en),
            ({"preconditions": ["每月 $20 的 Pro 套餐，须先开通才能使用"]}, quota, quota, en),
            ({"preconditions": ["The Pro plan costs $10, you must have it."]}, quota, quota, en),
            ({"preconditions": ["A subscription costs $10, you must subscribe to access."]}, quota, quota, en),
            ({"preconditions": ["The Pro plan costs $10, the free allowance is available only to subscribers."]},
             quota, "订阅用户每月免费 200 次", en + " for subscribers"),
            ({"preconditions": ["The Pro plan costs $10 per month, the free allowance is only available "
                                "to subscribers of this plan."]}, quota, "订阅用户每月免费 200 次", en + " for subscribers"),
            ({"preconditions": ["Pro 套餐每月 $10，免费额度无需注册但须订阅该套餐"]}, quota, quota, en),
            ({"preconditions": ["Pro 套餐每月 $10，免费额度仅限订阅用户"]},
             quota, "订阅用户每月免费 200 次", en + " for subscribers"),
            ({"tier_caveats": ["The Pro plan costs $10 per month, the free allowance requires this plan."]},
             quota, quota, en),
            ({"preconditions": ["The Pro plan costs $10 per month.", "The free tier requires that subscription."]},
             quota, quota, en),
            ({"preconditions": ["需为每月 $20 的 Pro 订阅用户"]}, quota, "订阅用户每月免费 200 次", en + " for subscribers"),
            ({"preconditions": ["每月 $20 的 Pro 订阅用户专享"]}, quota, "订阅用户每月免费 200 次", en + " for subscribers"),
            ({"preconditions": ["No $20 monthly subscription is required, but a $5 deposit is required."]}, quota, quota, en),
            ({"preconditions": ["每月 20 美元的 Pro 套餐订阅为必要条件"]}, quota, quota, en),
            ({"tier_caveats": ["仅限指定模型"]}, quota, "指定模型和其他模型每月免费 200 次", en + " on selected models"),
            ({"tier_caveats": ["仅限指定模型"]}, quota, "指定模型每月免费 200 次", en + " on selected models and other models"),
            ({"tier_caveats": ["仅限指定模型，超额每次 $1"]}, quota, quota, en),
            ({"tier_caveats": ["仅限企业用户，超额每次 $1"]}, quota, quota, en),
            ({"tier_caveats": ["仅限学生，另有 $10 赠金"]}, quota, quota, en),
            ({"preconditions": ["仅限学生用户"]}, quota, "每月免费 200 次，学生身份不限", en + " for students"),
            ({"preconditions": ["仅限学生用户"]}, quota, "学生每月免费 200 次", en + ", student status is optional"),
            ({"preconditions": ["仅限学生用户"]}, quota, "学生和教师每月免费 200 次", en + " for students and teachers"),
            ({"preconditions": ["A subscription costs $20 per month and is required for access."]}, quota, quota, en),
            ({}, quota, quota, "200 requests monthly with a fee"),
            ({}, quota, quota, "200 requests monthly for subscribers only"),
            ({"preconditions": ["仅限学生用户"]}, quota, "非学生每月免费 200 次", "200 free requests monthly for non-students"),
            ({"preconditions": ["仅限学生用户"]}, quota, "学生每月免费 200 次", "200 free requests monthly, no student status required"),
            ({"preconditions": ["仅限学生用户"]}, quota, "无需学生身份每月免费 200 次", "200 free requests monthly for students"),
            ({"preconditions": ["非学生"]}, quota, "无需学生身份每月免费 200 次", "200 free requests monthly, no student status required"),
            ({"preconditions": ["仅限学生用户，另有赠送优惠"]}, quota, quota, en),
            ({"tier_caveats": ["仅限指定模型"]}, quota, "不局限于指定模型，每月免费 200 次",
             "200 free requests monthly, not limited to selected models"),
            ({"tier_caveats": ["Only selected models are eligible."]}, quota, quota, en),
            ({"tier_caveats": ["仅指定模型可用"]}, quota, quota, en),
            ({"preconditions": ["A $10 deposit is required before use."]}, quota, quota, en),
            ({"preconditions": ["需支付 $10 订阅费"]}, quota, quota, en),
            ({}, quota + "，仅限企业用户", quota, en),
            ({}, quota, "每月 200 次，按次扣款", en),
            ({}, "每月 200 次，按次扣款", quota, en),
            ({}, quota, quota, "200 requests monthly at a cost"),
            ({}, quota, quota, "200 requests monthly for a fee"),
            ({"preconditions": ["须购买 $10 的订阅后才可使用"]}, quota, quota, en),
            ({"preconditions": ["Requires a $10 deposit before use"]}, quota, quota, en),
            ({"preconditions": ["仅限学生用户"]}, quota, quota, en),
            ({"tier_caveats": ["仅限指定模型"]}, quota, quota, en),
            ({"tier_caveats": ["Only available on selected models"]}, quota, quota, en),
            ({"tier_caveats": ["仅限 GLM-4-Flash"]}, quota, quota, en),
            ({}, quota, "每月 200 次需要付费", en),
            ({}, quota, quota, "200 requests monthly for paid accounts only"),
            ({}, quota, quota, "200 requests monthly after payment"),
            ({}, "指定模型长期免费", "指定模型每次均收费", "Selected models are paid only"),
            ({}, quota, "每月 200 次不免费", en),
        ]:
            with self.subTest(extra=extra, zh=zh, en=english), tempfile.TemporaryDirectory() as tmp:
                row = dict(id="demo", free_quota=quote, tiers=["recurring"], **extra)
                sha = daily.crawler.recurring_source_sha(row)
                task = dict(id="demo", facts=row, source_sha256=sha, short_needed=False, recurring_needed=True)
                reply = dict(recurring_status="ok", recurring_quote=quote, zh=zh, recurring_en=english)
                with self.assertRaises(ValueError):
                    daily.review_summaries(Path(tmp), [task], {}, lambda *_: {"demo": reply})
                self.assertFalse((Path(tmp) / daily.SUMMARIES).exists())
                saved = {"demo": {"recurring": dict(quote=quote, zh=zh, en=english, source_sha256=sha)}}
                self.assertFalse(daily.crawler.verified_recurring_summary(saved, row))

    def test_recurring_keeps_qualified_offer_and_explicit_no_payment(self):
        quota = "每月免费 200 次"
        plan = "The free plan includes 200 requests per month."
        self.assertTrue(daily._quoted_recurring({"free_quota": plan + " It supports 3 models."}, plan))
        self.assertFalse(daily._quoted_recurring({"free_quota": plan + " It requires a $5 deposit."}, plan))
        for quote, en in [("指定模型不限量免费", "Unlimited free access to selected models"),
                          ("学生不限量免费", "Unlimited free access for students")]:
            self.assertTrue(daily._consistent_grant(quote, en))
            self.assertFalse(daily._consistent_grant(quote, "Unlimited free access for everyone"))
        for extra, zh, en in [
            ({"preconditions": ["Pro 套餐每月 $10，免费额度须注册且免订阅该套餐"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["A subscription costs $10 but is not required for access."]}, quota,
             "200 free requests monthly"),
            ({"preconditions": ["需信用卡"]}, quota + "，需信用卡", "200 free requests monthly, credit card required"),
            ({"preconditions": ["需添加付款方式"]}, quota + "，需添加付款方式", "200 free requests monthly with a payment method"),
            ({"preconditions": ["需实名验证"]}, quota + "，需实名认证", "200 free requests monthly with ID verification"),
            ({"preconditions": ["需信用卡或身份验证"]}, quota + "，需信用卡或实名验证",
             "200 free requests monthly, identity verification or a credit card required"),
            ({"tier_caveats": ["仅供评估"]}, quota + "，仅限评估", "200 free requests monthly for evaluation only"),
            ({"no_card": True}, quota + "，免信用卡", "200 free requests monthly, no credit card required"),
            ({"no_card": True, "preconditions": "仅需 Google 账号即可生成 API Key，免绑信用卡"},
             quota + "，免绑卡", "200 free requests monthly, no credit card required"),
            ({"tier_caveats": ["另有学生套餐每月 $10，含 1000 次调用"]}, quota, "200 free requests monthly"),
            ({"tier_caveats": ["价格仅供参考"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["Pro 套餐每月 $10，免费额度无需订阅该套餐"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["Pro 套餐每月 $10，免费额度无需先订阅该套餐"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["Pro 套餐每月 $10，免费额度须注册账号但无需订阅该套餐"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["Pro 套餐每月 $10，免费额度需先开通账号，无需订阅该套餐"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["The Pro plan costs $10 per month, the free tier requires registration, "
                                "but a subscription is not required."]}, quota, "200 free requests monthly"),
            ({"preconditions": ["The Pro plan costs $10, the free tier requires registration "
                                "and a subscription is not required."]}, quota, "200 free requests monthly"),
            ({"preconditions": ["Optional Pro plan costs $10, the free allowance does not require this plan."]},
             quota, "200 free requests monthly"),
            ({"tier_caveats": ["Optional Pro plan costs $10, the free tier requires identity verification."]},
             quota, "200 free requests monthly"),
            ({"tier_caveats": ["另有 Pro 套餐每月 $10，免费额度仅供学生使用"]},
             "学生每月免费 200 次", "200 free requests monthly for students"),
            ({"preconditions": ["A $20 monthly subscription is not required."]}, quota, "200 free requests monthly"),
            ({"preconditions": ["A $20 paid subscription is not required."]}, quota, "200 free requests monthly"),
            ({"preconditions": ["No $20 monthly subscription is required."]}, quota, "200 free requests monthly"),
            ({"preconditions": ["无需为每月 $20 的 Pro 订阅用户"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["No subscription is required, a Pro plan costs $20 per month."]}, quota, "200 free requests monthly"),
            ({"preconditions": ["无需订阅每月 $20 的套餐"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["不需要购买 $20 套餐"]}, quota, "200 free requests monthly"),
            ({"tier_caveats": ["免费套餐可用 $20 赠金"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["无需支付任何费用"]}, quota, "200 free requests monthly at no charge"),
            ({"preconditions": ["无需支付任何订阅费"]}, quota, "200 free requests monthly"),
            ({"preconditions": ["无需支付 $10 押金"]}, quota, "200 free requests monthly"),
            ({"tier_caveats": ["仅限指定模型，超额每次 $1"]}, "指定模型每月免费 200 次",
             "200 free requests monthly on selected models"),
            ({"preconditions": ["No paid subscription is required."]}, quota, "200 free requests monthly at no cost"),
            ({"tier_caveats": ["并发仅限 2 个请求"]}, quota, "200 free requests monthly"),
            ({"tier_caveats": ["免费额度仅限每分钟 10 次调用"]}, quota, "200 free requests monthly"),
            ({"tier_caveats": ["不是所有模型都有免费层，仅部分模型可用"]}, "部分模型每月免费 200 次",
             "200 free requests monthly on selected models"),
            ({"tier_caveats": ["Only selected models are eligible."]}, "指定模型每月免费 200 次",
             "200 free requests monthly on selected models"),
            ({"tier_caveats": ["仅限指定模型"]}, "指定模型每月免费 200 次", "200 free requests monthly on selected models"),
            ({"preconditions": ["仅限学生用户"]}, "学生每月免费 200 次", "200 free requests monthly for students"),
            ({"preconditions": ["无需付费订阅", "No deposit required"]}, quota, "200 free requests monthly"),
            ({"tier_caveats": ["更高限额需升级付费计划"]}, quota, "200 free requests monthly"),
            ({"tier_caveats": ["仅限 GLM-4-Flash"]}, "GLM-4-Flash 每月免费 200 次", "200 free requests monthly on GLM-4-Flash"),
        ]:
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as tmp:
                task = dict(id="demo", facts={"free_quota": quota, **extra}, source_sha256="abc",
                            short_needed=False, recurring_needed=True)
                reply = dict(recurring_status="ok", recurring_quote=quota, zh=zh, recurring_en=en)
                self.assertEqual(daily.review_summaries(Path(tmp), [task], {}, lambda *_: {"demo": reply}), 1)

        shared = "可免费使用的模型共享每日 100 次免费额度"
        facts = {"free_quota": shared, "summary": "GLM-5 等前沿模型需付费"}
        self.assertTrue(daily._quoted_recurring(facts, shared))
        self.assertFalse(daily._quoted_recurring({**facts, "preconditions": ["需付费订阅"]}, shared))

    def test_recurring_cannot_drop_payment_or_model_scope(self):
        quota = "每月免费 200 次"
        for condition in ("充值 $10 后方可使用", "首充 $10 后才可使用", "充值满 $10 的用户可用",
                          "需充值 $10", "requires a $10 top-up"):
            for join in ("，", "。"):
                with self.subTest(condition=condition, join=join):
                    self.assertFalse(daily._quoted_recurring({"free_quota": quota + join + condition}, quota))
        self.assertTrue(daily._quoted_recurring({"free_quota": quota + "，首充另送 $5。"}, quota))
        for zh, en in [("指定模型长期免费", "All models are free long term"),
                       ("全部模型长期免费", "Selected models are free long term"),
                       ("模型长期免费", "Free model access")]:
            self.assertFalse(all(daily._consistent_grant("指定模型长期免费", s) for s in (zh, en)))
        self.assertTrue(daily._consistent_grant("指定模型长期免费", "Selected models are free long term"))
        self.assertFalse(daily._consistent_grant("GLM-4-Flash 本身免费", "GLM-4-Pro is free"))
        self.assertTrue(daily._consistent_grant("GLM-4-Flash 本身免费", "Free access to GLM-4-Flash."))
        self.assertFalse(daily._consistent_grant("仅限学生用户长期免费", "Free for everyone"))

    def test_siliconflow_updated_summary_survives_both_read_and_publication(self):
        quote = "PaddleOCR-VL-1.5、Hunyuan-MT-7B、GLM-Z1-9B-0414 —— 当前官方定价页标注免费"
        row = dict(id="siliconflow", tiers=["permanent"], model_api=True, reviewed="2026-12-25",
                   free_quota="注册赠送 14 元券", free_models=[quote + "；Xing4.1-Preview 为付费。"],
                   links=[["Pricing", "https://www.siliconflow.cn/pricing"]])
        data = {"vendors": [row]}
        entry = dict(quote=quote, source_sha256=daily.crawler.recurring_source_sha(row), zh=quote,
                     en="PaddleOCR-VL-1.5, Hunyuan-MT-7B and GLM-Z1-9B-0414 are listed as free.")
        saved = {"siliconflow": {"recurring": entry}}
        prior = {"siliconflow": {"recurring": {**entry, "source_sha256": "old"}}}
        self.assertTrue(daily.crawler.verified_recurring_summary(saved, row))
        self.assertEqual(daily.summary_candidates(data, data, saved, prior), [])
        self.assertFalse(daily.crawler.verified_recurring_summary(prior, row))
        self.assertTrue(daily.summary_candidates(data, data, prior, saved)[0]["recurring_needed"])
        self.assertEqual(daily.summary_candidates(data, {"vendors": [dict(row, tiers=[])]}, prior, saved), [])

    def test_short_offer_validation_on_write_read_and_edit(self):
        source = "注册送 200 次"
        row = dict(id="demo", tiers=["onetime"], model_api=True, reviewed="2026-12-25",
                   summary=source, free_quota=source, links=[["Pricing", "https://example.org"]])
        data = {"vendors": [row]}
        task, = daily.summary_candidates({}, data, {})
        good = {"demo": dict(source=source, en="200 free requests on signup")}
        for text in ("100 free requests on signup", "Unlimited free requests forever",
                     "200 tokens on signup", "200 free requests monthly", "200 free requests",
                     "200 paid requests on signup", "200 trial requests on signup",
                     "200 requests on signup are not free", ""):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as tmp:
                bad = {"demo": dict(source=source, en=text)}
                with self.assertRaises(ValueError):
                    daily.review_summaries(Path(tmp), [task], {}, lambda *_: bad)
                self.assertFalse((Path(tmp) / daily.SUMMARIES).exists())
                self.assertFalse(daily.crawler.verified_english_summary(bad, "demo", source))
                self.assertTrue(daily.summary_candidates(data, data, bad, good)[0]["short_needed"])
        self.assertTrue(daily.summary_candidates(data, data, {}, good)[0]["short_needed"])
        self.assertEqual(daily.summary_candidates(data, data, good, {}), [])
        for zh, en in [("注册赠送 100 万 tokens", "1 million tokens on signup"),
                       ("每周 120 万积分", "1.2 million points per week"),
                       ("30 天试用", "30-day trial"),
                       ("3 个月送 20 元券", "CNY 20 voucher for three months"),
                       ("每月免费 1,000 次", "1,000 free requests monthly")]:
            self.assertEqual(daily.crawler.verified_english_summary({"demo": dict(source=zh, en=en)}, "demo", zh), en)
        for zh, en in [("30 天试用", "30-month trial"), ("0 元调用", "Paid access"),
                       ("免费层 10 RPM / 100 RPD", "Free tier: 100 RPM / 10 RPD"),
                       ("每月免费 200 次", "200 free requests monthly for the first month"),
                       ("每周 120 万积分", "120,000 points per week")]:
            self.assertFalse(daily.valid_short_summary(zh, en))

    def test_short_offer_preserves_bindings_through_write_publication_and_read(self):
        for source, good, bad in [
            ("实名用户", "Users who have completed real-name authentication",
             "Users who have not completed real-name authentication"),
            ("北京地域部分模型", "Selected models in Beijing", "Selected models outside the Beijing region"),
            ("其他地域不适用", "The quotas do not apply in other regions.", "The quotas apply in other regions."),
            ("主账号共享", "Shared at the primary account level", "Not shared at the primary account level"),
            ("注册后手动领取", "Available to claim by hand after registration", "No need to manually claim after registration"),
            ("注册开通后分批送免费调用次数", "Free calls in batches after signing up and activating the service.",
             "Free calls in batches after signing up."),
            ("Trial Key 每月最多 1,000 次，仅限评估", "Trial Key: up to 1,000 calls monthly for evaluation only.",
             "Trial Key: at least 1,000 calls monthly for evaluation only."),
            ("OCR 最高 20 RPM，ASR 至少 100 RPM", "ASR at least 100 RPM, OCR up to 20 RPM",
             "OCR at least 20 RPM, ASR up to 100 RPM"),
            ("OCR 20 RPM / ASR 100 RPM", "OCR 20 RPM / ASR 100 RPM", "OCR 100 RPM / ASR 20 RPM"),
            ("OCR 20 RPM，ASR 100 RPM", "20 RPM for OCR / 100 RPM for ASR", "100 RPM for OCR / 20 RPM for ASR"),
            ("文本 5 RPS / 200 RPM，OCR 20 RPM，ASR 100 RPM",
             "Text at 5 RPS / 200 RPM, OCR at 20 RPM / ASR at 100 RPM.",
             "Text at 5 RPS / 200 RPM, OCR at 100 RPM / ASR at 20 RPM."),
            ("Alpha-1 每月免费 100 次 / Beta-2 每月免费 200 次",
             "Beta-2 offers 200 free calls monthly / Alpha-1 offers 100 free calls monthly",
             "Alpha-1 offers 200 free calls monthly / Beta-2 offers 100 free calls monthly"),
            ("OCR / ASR 各 100 RPM", "ASR and OCR each have 100 RPM", "ASR has 100 RPM"),
            ("OCR 20 RPM / 100 RPD，ASR 200 RPM", "OCR 20 RPM / 100 RPD / ASR 200 RPM",
             "OCR 20 RPM / ASR 200 RPM / 100 RPD"),
            ("Alpha-1 每日 100 tokens，Beta-2 每日 200 tokens", "Alpha-1 100 tokens/day / Beta-2 200 tokens/day",
             "Alpha-1 100 tokens/month / Beta-2 200 tokens/day"),
            ("需信用卡", "A credit card is necessary.", "A credit card is not necessary."),
            ("需信用卡", "You need a credit card.", "A credit card isn't necessary."),
            ("免信用卡", "You do not need a credit card.", "A credit card is necessary."),
            ("需添加付款方式后发放", "Granted after adding a payment method.",
             "You do not need a payment method to receive this grant."),
            ("需添加付款方式后发放", "Payment method required.",
             "Granted even if you do not add a payment method."),
            ("需信用卡或身份验证", "Credit card or ID verification required.", "Credit card and ID verification required."),
            ("实名用户每日 200 次", "200 calls daily for users who completed real-name authentication.",
             "200 calls daily without real-name authentication."),
            ("Trial Key 每月最多 1,000 次，仅限评估", "Trial Key: up to 1,000 calls per month, for evaluation only.",
             "Trial Key: up to 1,000 calls per month, for commercial production use."),
            ("仅限评估", "For evaluation only.", "For evaluation and production."),
            ("仅限评估", "Only for evaluation.", "Not only for evaluation."),
            ("Developer Program 的 NIM 端点仅供开发、测试和评估",
             "NIM endpoints in the Developer Program are for development, testing and evaluation only.",
             "NIM endpoints in the Developer Program are for unrestricted commercial production."),
            ("北京地域部分模型各有独立免费额度", "Selected models in the Beijing region have separate free quotas.",
             "Selected models in the Shanghai region have separate free quotas."),
            ("其他地域不适用", "Other regions are excluded.", "Other regions are included."),
            ("主账号共享", "Shared across the primary account.", "Per sub-account."),
            ("主账号共享", "Shared across the main account.", "Not shared across the main account."),
            ("新客主账号共享", "For new users, the quota is shared across the primary account.",
             "For existing users, the quota is shared across the primary account."),
            ("注册后送 100 次", "Sign up to receive 100 calls.", "Receive 100 calls."),
            ("注册后手动领取", "Register and manually claim.", "Automatically granted after registration."),
            ("注册后手动领取 Spark-X2.6 的 10 亿 tokens", "1 billion Spark-X2.6 tokens, manually claimable after registration.",
             "1 billion Spark-X2.6 tokens, automatically granted after registration."),
            ("注册开通后分批送免费调用次数（仅基础模型推理）",
             "Free calls are granted in batches after registration and activation (basic model inference only).",
             "Free calls are granted in batches after registration and activation (all API endpoints)."),
            ("注册开通后分批送免费调用次数", "Free calls are granted in batches after registration and activation.",
             "Free calls are granted in batches after registration."),
            ("每日免费 100 次，每月免费 200 次", "200 free requests monthly and 100 free requests daily",
             "100 free requests monthly and 200 free requests daily"),
            ("每日免费 100 次，每月免费 100 tokens", "100 free requests daily and 100 free tokens monthly",
             "100 free tokens daily and 100 free requests monthly"),
            ("充值 $10 起、首充再送 $5", "Top-ups start at $10, with an extra $5 on the first top-up.",
             "Top-ups start at $5, with an extra $10 on the first top-up."),
            ("开户立得 $100，6 个月内最高合计 $200 抵扣金（需信用卡）",
             "$100 at account opening, with up to $200 in total credits within six months; credit card required.",
             "$200 at account opening, with up to $100 in total credits within six months; credit card required."),
            ("新号 1 亿 free tokens，免信用卡", "New accounts receive 100 million free tokens, no credit card required.",
             "New accounts receive 100 million free tokens, credit card required."),
            ("需信用卡", "Credit card required", "No credit card required"),
            ("每日 1 万 Neurons（GLM-5 等前沿模型需付费）", "10,000 Neurons per day; frontier models like GLM-5 require payment.",
             "10,000 Neurons per day; frontier models like GLM-5 are free."),
            ("GLM-5 和 DeepSeek-V4 需付费", "GLM-5 and DeepSeek-V4 require payment.",
             "GLM-5 is free and DeepSeek-V4 require payment."),
            ("Alpha-1 标免费，Beta-2 标限时免费", "Alpha-1 is free and Beta-2 is free for a limited time.",
             "Beta-2 is free and Alpha-1 is free for a limited time."),
            ("活动至 2027年1月4日", "Offer ends January 4, 2027.", "Offer ends April 1, 2027."),
            ("每月免费 200 次调用", "Free tier: 200 API calls per month", "Free tier: 200 API tokens per month"),
            ("每天免费 200 次", "200 free calls each day", "200 free calls each week"),
            ("领取 $100 赠金", "Receive a $100 bonus", "Top up $100"),
            ("领取 $100 赠金", "Receive a $100 credit", "Receive 100 credits"),
            ("充值 $10 起、首充再送 $5", "Top up $10 and get a $5 bonus", "Top up $5 and get a $10 bonus"),
            ("充值 $10 起、首充再送 $5", "Top up at least $10 to get a $5 bonus on your first top-up.",
             "Top up at least $5 to get a $10 bonus on your first top-up."),
            ("活动至 2027年1月4日", "Offer ends 4 January 2027.", "Offer ends 1 April 2027."),
            ("Alpha-1 标免费，Beta-2 标限时免费",
             "Alpha-1 is listed as free while Beta-2 is free for a limited time.",
             "Beta-2 is listed as free while Alpha-1 is free for a limited time."),
            ("免信用卡", "A credit card is optional.", "A credit card is required."),
            ("需信用卡", "A credit card is required.", "Credit card optional"),
            ("需信用卡或身份验证", "Either identity verification or a credit card is required.", "Credit card required"),
            ("需信用卡或身份验证", "Credit card or identity verification required.", "Credit card and identity verification required."),
            ("需添加付款方式后发放", "Granted after adding a payment method.", "Granted without adding a payment method."),
            ("实名用户活动期每日 1 亿 Token", "Identity-verified users receive 100 million tokens per day during the promotion.",
             "All customers receive 100 million tokens per day during the promotion."),
            ("实名用户每日 200 次", "200 calls daily for users with verified identities", "200 calls daily"),
            ("OCR 20 RPM，ASR 100 RPM", "ASR at 100 RPM and OCR at 20 RPM", "ASR at 20 RPM and OCR at 100 RPM"),
            ("ASR 100 RPM", "Speech-to-text at 100 RPM", "Text-to-speech at 100 RPM"),
            ("OCR、ASR 各 100 RPM", "ASR and OCR each have 100 RPM", "OCR has 100 RPM"),
            ("向量、OCR、画图等 0 元模型 + 注册送 14 元券",
             "Free models for embeddings, OCR and image generation, plus a CNY 14 registration voucher.",
             "Free models for embeddings, OCR and image generation, plus a CNY 41 registration voucher."),
            ("文本 5 RPS / 200 RPM，OCR 20 RPM，ASR 100 RPM",
             "Text at 5 RPS / 200 RPM, OCR at 20 RPM and ASR at 100 RPM.",
             "Text at 5 RPS / 200 RPM, OCR at 100 RPM and ASR at 20 RPM."),
            ("Alpha-1 每月免费 100 次，Beta-2 每月免费 200 次",
             "Beta-2 offers 200 free requests monthly, Alpha-1 offers 100 free requests monthly",
             "Alpha-1 offers 200 free requests monthly, Beta-2 offers 100 free requests monthly"),
        ]:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                row = dict(id="demo", tiers=["onetime"], model_api=True, summary=source, free_quota=source,
                           reviewed="2026-12-25", links=[["Pricing", "https://example.org"]])
                data = {"vendors": [row]}
                task, = daily.summary_candidates({}, data, {})
                root = Path(tmp)
                self.assertEqual(daily.review_summaries(root, [task], {}, lambda *_: {"demo": {"en": good}}), 1)
                saved = daily.read_json(root / daily.SUMMARIES)
                self.assertEqual(daily.crawler.verified_english_summary(saved, "demo", source), good)
                edited = {"demo": dict(source=source, en=bad)}
                with self.assertRaises(ValueError):
                    daily.review_summaries(root, [task], {}, lambda *_: edited)
                self.assertEqual(daily.read_json(root / daily.SUMMARIES), saved)
                self.assertFalse(daily.crawler.verified_english_summary(edited, "demo", source))
                self.assertTrue(daily.summary_candidates(data, data, edited, saved)[0]["short_needed"])

    def test_summary_gate_checks_new_and_edited_entries_but_reuses_legacy(self):
        quote = "每月免费 200 次"
        row = dict(id="demo", model_api=True, tiers=["recurring"], reviewed="2026-12-25",
                   free_quota=quote, links=[["Pricing", "https://example.org/pricing"]])
        sha = daily.crawler.recurring_source_sha(row)
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {
                "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}):
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args], encoding="utf-8").strip()
            git("init", "-q")
            def commit():
                git("add", daily.QUOTAS, daily.SUMMARIES)
                git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "base")
                return git("rev-parse", "HEAD")
            daily.save_json(root / daily.QUOTAS, {"vendors": [row]})
            legacy = dict(source_sha256=sha, zh=quote, en="200 free requests monthly")
            def save(**updates):
                daily.save_json(root / daily.SUMMARIES, {"demo": {"recurring": {**legacy, **updates}}})
            save()
            base = commit()
            def check(mode):
                owner = dict(base=base, mode=mode, run_id="123", run_attempt="1")
                daily.save_json(root / daily.daily_facts.START, owner)
                daily.save_json(root / daily.FACT_REPORT, dict(owner, requested=[], reviewed=[], held=[], unresolved=[], packets={}))
                daily.save_json(root / ".ai-review/manifest.json", {})
                with patch.object(daily, "__file__", str(root / "ops/daily_review.py")):
                    return daily.main(["check", "--base", base, "--mode", mode])
            self.assertEqual(check("agent"), 0)
            save(zh="每天免费无限次请求", en="Unlimited free requests daily")
            self.assertEqual(check("agent"), 1)
            save(quote=quote, en="Unlimited free requests daily")
            self.assertEqual(daily.crawler.verified_recurring_summary(daily.read_json(root / daily.SUMMARIES), row), {})
            self.assertEqual(check("ci"), 1)
            save(quote=quote)
            self.assertTrue(daily.crawler.verified_recurring_summary(daily.read_json(root / daily.SUMMARIES), row))
            self.assertEqual(check("agent"), 0)
            base = commit()
            save()
            self.assertEqual(check("agent"), 1, "a new edit cannot revert to unbound legacy format")
            daily.save_json(root / daily.QUOTAS, {"vendors": [{**row, "id": "other"}]})
            daily.save_json(root / daily.SUMMARIES, {"other": {"recurring": legacy}})
            self.assertEqual(check("agent"), 1)

    def test_source_identity_keeps_anchor_and_original_evidence_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for suffix, lang in (("/", "en"), ("/#%E6%97%B6%E9%97%B4", "zh")):
                url = "https://example.com/post" + suffix
                zh, en = daily.editorial.body_paths(root, "example", url)
                path = en if lang == "en" else zh
                fm = {"vendor": "example", "url": fulltext._identity_url(url),
                      "lang": lang, "translator": "native" if lang == "zh" else "source"}
                fulltext.write_body_doc(path, fm, "New API")
                row, = daily.editorial.queue(root, [], [["API", url, "example", "", ""]], set())
                self.assertEqual(daily._source_text(root, {**row, "url": url + "#other"}), "")
                key = "example\t" + url
                def answer(tasks, instructions):
                    self.assertEqual(tasks[0]["evidence"], "New API")
                    return {key: {"kind": "news", "quote": "API", "note": "Launch"}}
                self.assertEqual(daily.review_classifications(root, [row], {}, answer), 1)
                self.assertEqual(daily.editorial.load_decisions(root)[key]["evidence"], url)

    def test_recurring_quote_cannot_crop_trial_or_import_its_amount(self):
        facts = {"free_quota": "常设免费每月 50 次。试用期间每月 1000 次，三个月后取消。",
                 "free_models": ["100 requests monthly during the trial.", "paid plan includes 50 daily calls"]}
        for phrase in ("每月 1000 次", "100 requests monthly", "50 daily calls", "每月"):
            self.assertFalse(daily._quoted_recurring(facts, phrase), phrase)
        self.assertTrue(daily._quoted_recurring(facts, "常设免费每月 50 次"))
        with tempfile.TemporaryDirectory() as tmp:
            task = dict(id="demo", facts=facts, short_needed=False, recurring_needed=True, source_sha256="abc")
            def answer(*_):
                return {"demo": dict(recurring_status="ok", recurring_quote="常设免费每月 50 次",
                                     zh="每月 1000 次", recurring_en="1000 calls monthly")}
            with self.assertRaises(ValueError):
                daily.review_summaries(Path(tmp), [task], {}, answer)
            self.assertFalse((Path(tmp) / daily.SUMMARIES).exists())

    def test_recurring_entitlements_bind_amount_scale_period_and_restrictions(self):
        valid = "模型 API 每月免费 50 次"
        for quote, fields, zh, en in [
            ("0 元/万次", {"free_quota": "API 调用价格为 10 元/万次。"}, "0 元/万次", "0 yuan per ten thousand calls"),
            ("每月免费 50 次", {"free_quota": valid, "validity": "仅在注册后 7 天试用期内有效"}, valid, "50 free calls monthly"),
            (valid, {"free_quota": valid, "preconditions": ["Requires a paid plan"]}, valid, "50 free calls monthly"),
            (valid, {"free_quota": valid + "。仅限前 7 天试用。"}, valid, "50 free calls monthly"),
            (valid, {"free_quota": valid, "summary": "试用期每月免费 50 次。"}, valid, "50 free calls monthly"),
            (valid, {"free_quota": valid}, "每天免费 50 万次", "50 free calls daily"),
            (valid, {"free_quota": valid}, valid, "50 free calls daily"),
            (valid, {"free_quota": valid}, "每月免费 50 万次", "50 million calls monthly"),
            (valid, {"free_quota": valid}, "每月免费 50 tokens", "50 free tokens monthly"),
            (valid, {"free_quota": valid}, "每月免费 50 次，另赠 50 次", "50 free calls monthly"),
        ]:
            with self.subTest(fields=fields, zh=zh, en=en), tempfile.TemporaryDirectory() as tmp:
                task = dict(id="demo", facts=fields, short_needed=False, recurring_needed=True, source_sha256="abc")
                reply = dict(recurring_status="ok", recurring_quote=quote, zh=zh, recurring_en=en)
                with self.assertRaises(ValueError):
                    daily.review_summaries(Path(tmp), [task], {}, lambda *_: {"demo": reply})
                self.assertFalse((Path(tmp) / daily.SUMMARIES).exists())

    def test_recurring_preserves_equivalent_bilingual_quantities_and_separate_promotions(self):
        for quote, zh, en in [
            ("每月免费 1,000 次请求", "每月免费 1000 次", "1,000 free requests per month"),
            ("每天免费 10K tokens", "每日 10K tokens", "10K tokens daily"),
            ("长期免费提供模型服务", "长期免费模型服务", "Long-term free model access"),
        ]:
            with self.subTest(quote=quote), tempfile.TemporaryDirectory() as tmp:
                fields = {"free_quota": quote + "。注册试用另赠 200 次。", "promotions": ["新用户试用"]}
                task = dict(id="demo", facts=fields, short_needed=False, recurring_needed=True, source_sha256="abc")
                reply = dict(recurring_status="ok", recurring_quote=quote, zh=zh, recurring_en=en)
                self.assertEqual(daily.review_summaries(Path(tmp), [task], {}, lambda *_: {"demo": reply}), 1)

    def test_restrictions_and_resets_do_not_establish_free_entitlements(self):
        self.assertFalse(daily._consistent_grant("指定模型 0 元", "指定模型永久免费 0 元"))
        for quote in ("失败请求同样计入每日上限。", "**每日 UTC 0 点重置**", "每月限流策略",
                      "付费账户每天可调用 100 次", "免费层每月 50 次", "Free tier with monthly limits.",
                      "免费模型每日不限次数"):
            with self.subTest(quote=quote), tempfile.TemporaryDirectory() as temp:
                task = dict(id="demo", facts={"free_models": [quote]}, short_needed=False,
                            recurring_needed=True, source_sha256="abc")
                reply = dict(recurring_status="ok", recurring_quote=quote,
                             zh="每天免费无限次请求", recurring_en="Unlimited free requests daily")
                if "50" in quote:
                    reply.update(zh="每月免费 50 次，另有无限次请求", recurring_en="50 free calls monthly and unlimited access")
                if "不限" in quote:
                    reply.update(zh="每日免费不限次数", recurring_en="Unlimited free requests daily")
                    self.assertEqual(daily.review_summaries(Path(temp), [task], {}, lambda *_: {"demo": reply}), 1)
                    continue
                if "50" not in quote:
                    self.assertFalse(daily._quoted_recurring(task["facts"], quote))
                with self.assertRaises(ValueError):
                    daily.review_summaries(Path(temp), [task], {}, lambda *_: {"demo": reply})
                self.assertFalse((Path(temp) / daily.SUMMARIES).exists())

    def test_recurring_grant_is_independent_of_paid_top_up_promotion(self):
        quote = "免费层 **每月仅 200 次请求**（按月重置），批量 / 高频使用不够"
        facts = {"summary": "每月 200 次请求免费（按月重置），充值 $10 起、首充再送 $5",
                 "free_quota": "免费层 **每月 200 次请求**，邮箱注册取 Key、按月重置；付费按量充值 **$10 起**，新用户首次充值额外送 **$5**。",
                 "tier_caveats": [quote, "$10 是付费充值起步价，新用户首次充值额外赠 $5。"]}
        task = dict(id="demo", facts=facts, short_needed=False, recurring_needed=True, source_sha256="abc")
        reply = dict(recurring_status="ok", recurring_quote=quote,
                     zh="每月免费 200 次请求", recurring_en="200 free requests monthly")
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(daily.review_summaries(Path(temp), [task], {}, lambda *_: {"demo": reply}), 1)
        for restriction in ("仅限付费订阅用户", "试用期每月免费 200 次", "仅限注册后 7 天试用期内有效"):
            self.assertFalse(daily._quoted_recurring({**facts, "tier_caveats": [quote, restriction]}, quote))

    def test_free_model_scope_excludes_other_models_and_historical_grants(self):
        quote = "Spark-X2.5-1.7B 标明“免费”"
        facts = {"free_quota": "**无独立注册赠金**；" + quote + "，Spark-X2.6-4B 标明“限时免费”",
                 "tier_caveats": ["Spark-X2.6-4B 限时免费，活动到期转收费"]}
        self.assertTrue(daily._quoted_recurring(facts, quote))
        self.assertFalse(daily._quoted_recurring(facts, "Spark-X2.6-4B 标明“限时免费”"))
        for field in ("tier_caveats", "free_models"):
            self.assertFalse(daily._quoted_recurring({**facts, field: ["Spark-X2.5-1.7B 仅限试用"]}, quote))
        quote = "官方当前仍明确 GLM-4.7-Flash 与 GLM-4.6V-Flash 本身免费"
        facts = {"summary": "GLM-4.7-Flash 与 GLM-4.6V-Flash 0 元；历史注册赠额以控制台为准",
                 "free_quota": "此前官方公示新用户注册专享 2000 万 Tokens 及 120 次图像资源包。" + quote + "。"}
        self.assertTrue(daily._quoted_recurring(facts, quote))
        self.assertFalse(daily._quoted_recurring({**facts, "validity": "仅限新用户试用期"}, quote))

    def test_off_switch_never_calls_model(self):
        with patch.dict("os.environ", {"REFRESH_AI_API_ENABLED": "false"}), patch.object(daily.ai_review, "resolve_backend") as backend:
            with self.assertRaises(RuntimeError):
                daily._call([], "test")
            backend.assert_not_called()

    def test_model_must_supply_typed_evidence_holds(self):
        for policy in ("官方未说明请求超时策略", "官方没有说明是否需要 API Key",
                       "官方未提及配额不足后的处理方式", "Documentation lacks a timeout policy"):
            self.assertTrue(daily.evidence_reason("missing_terms", policy), policy)
            self.assertFalse(daily.evidence_reason("missing_terms", policy + "，本轮模型超时"), policy)
        task = dict(id="demo", facts={}, short_needed=False, recurring_needed=True, source_sha256="abc")
        with tempfile.TemporaryDirectory() as temp:
            holds = {}
            reply = {"recurring_status": "held", "note": "官方没有给出周期"}
            def answer(*_):
                return {"demo": reply}
            with self.assertRaises(ValueError):
                daily.review_summaries(Path(temp), [task], holds, answer)
            reply.update(hold_type="missing_terms", note="缺少 API Key")
            with self.assertRaises(ValueError):
                daily.review_summaries(Path(temp), [task], holds, answer)
            self.assertFalse(holds)
            for note, execution in [("缺少 API Key 导致证据不足", "reviewed"), ("官方未明确周期", "failed")]:
                reply.update(note=note, execution=execution)
                with self.assertRaises(ValueError):
                    daily.review_summaries(Path(temp), [task], holds, answer)
            reply.pop("execution")
            reply["note"] = "官方没有给出周期"
            daily.review_summaries(Path(temp), [task], holds, answer)
            self.assertEqual(holds["summary:demo"], {"execution": "reviewed", "type": "missing_terms", "reason": reply["note"], "revision": "abc"})

    def test_classification_uses_original_and_exact_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            url = "https://example.com/blog/model"
            path = "docs/articles/example/test.en.md"
            fulltext.write_body_doc(root / path, {"url": url, "translator": "source"}, "A new model is now available.")
            row = {"vendor": "example", "url": url, "paths": [path],
                   "title": "new model", "original_title": "new model", "revision": "a" * 64}
            key = "example\t" + url
            def answer(tasks, instructions):
                return {key: {"kind": "news", "note": "model launch", "quote": "A new model is now available."}}
            self.assertEqual(daily.review_classifications(root, [row], {}, answer), 1)
            self.assertEqual(daily.editorial.load_decisions(root)[key]["kind"], "news")
            with self.assertRaises(ValueError):
                daily.review_classifications(root, [row], {}, lambda *_: {key: {"kind": "news", "note": "guess", "quote": "not in archive"}})
            with self.assertRaises(ValueError):
                daily.review_classifications(root, [row], {}, lambda *_: {key: {"kind": "held", "note": "timeout"}})

    def test_summary_changes_and_recurring_evidence(self):
        row = {"id": "example", "summary": "Free monthly allocation", "tiers": ["recurring"],
               "free_quota": "100 requests monthly", "reviewed": "2026-12-25"}
        with patch.object(daily.site_builder, "_free_api_rows", side_effect=lambda q: q.get("vendors", [])):
            self.assertEqual(daily.summary_candidates({"vendors": [row]}, {"vendors": [row]}, {}), [])
            task, = daily.summary_candidates({}, {"vendors": [row]}, {})
        self.assertTrue(task["short_needed"])
        self.assertTrue(task["recurring_needed"])
        self.assertTrue(daily._quoted_recurring(task["facts"], "100 requests monthly"))
        self.assertFalse(daily._quoted_recurring({"free_quota": "one-time signup free tier"}, "one-time signup free tier"))
        self.assertFalse(daily._quoted_recurring({"tiers": ["recurring"]}, "recurring"))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def answer(*_):
                return {"example": {"en": "Free monthly allocation", "recurring_status": "ok",
                        "recurring_quote": "100 requests monthly", "zh": "每月 100 次", "recurring_en": "100 requests monthly"}}
            self.assertEqual(daily.review_summaries(root, [task], {}, answer), 2)
            saved = daily.read_json(root / daily.SUMMARIES)
            self.assertEqual(saved["example"]["recurring"]["quote"], row["free_quota"])
            self.assertTrue(daily.crawler.verified_recurring_summary(saved, row))
            self.assertTrue(daily.crawler.verified_english_summary(saved, "example", row["summary"]))

    def test_publication_cannot_skip_pending_work(self):
        plan = {"mode": "ci", "pending_translations": [{"key": "body"}], "drafts": ["draft"], "missing_bodies": ["new"],
                "source_holds": [{"key": "failed", "status": "fetch_failed"}],
                "classifications": [{"vendor": "v", "url": "https://example.com", "revision": "rev",
                                     "source_status": "unreachable"}],
                "summaries": [{"id": "v", "short_needed": True, "source_sha256": "sha"}],
                "facts": {"mode": "ci", "unresolved": ["v"]}, "uncurated_digests": ["weekly:period"]}
        self.assertTrue(all(daily.remaining(plan, {}).values()))
        plan["pending_translations"] = plan["drafts"] = plan["uncurated_digests"] = plan["missing_bodies"] = []
        plan["source_holds"] = [{"key": "unavailable", "status": "unreachable"}]
        plan["facts"] = {"mode": "ci", "unresolved": []}
        plan["summaries"][0]["short_needed"] = False
        holds = {"v\thttps://example.com": {"revision": "rev", "execution": "reviewed", "type": "source_unavailable",
                                          "source_status": "unreachable", "reason": "Original source inaccessible"},
                 "summary:v": {"revision": "sha", "execution": "reviewed", "type": "missing_terms", "reason": "No official periodic entitlement evidence"}}
        self.assertFalse(any(daily.remaining(plan, holds).values()))
        classification = holds["v\thttps://example.com"]
        del classification["source_status"]
        self.assertTrue(daily.remaining(plan, holds)["classifications"])
        classification["source_status"] = plan["classifications"][0]["source_status"] = "fetch_failed"
        self.assertTrue(daily.remaining(plan, holds)["classifications"])
        classification.update(type="missing_terms", reason="官方公告未说明属于新功能还是维护")
        for status in ("ok", "native", "fetch_failed", "unreachable"):
            classification["source_status"] = plan["classifications"][0]["source_status"] = status
            for present in (True, False):
                plan["classifications"][0]["has_original"] = present
                self.assertEqual(not daily.remaining(plan, holds)["classifications"],
                                 present and status in {"ok", "native"})
        holds["summary:v"]["reason"] = "timeout"
        self.assertEqual(daily.remaining(plan, holds)["summaries"], ["v"])
        plan["mode"] = "agent"
        plan["facts"] = {"mode": "agent", "pending": {"v": "fingerprint"}}
        self.assertEqual(daily.remaining(plan, {})["facts"], ["v"])
        self.assertEqual(daily.remaining(plan, {"fact:v": {"revision": "stale", "reason": "No source"}})["facts"], ["v"])
        self.assertEqual(daily.remaining(plan, {"fact:v": {"revision": "fingerprint", "execution": "reviewed", "type": "source_unavailable", "reason": "No source"}})["facts"], [])
        plan["facts"]["manifest_missing"] = True
        self.assertEqual(daily.remaining(plan, {})["facts"], ["missing-packet-manifest"])

    def test_ci_fact_report_must_account_for_exact_requested_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            owner = dict(base="a" * 40, mode="ci", run_id="123", run_attempt="1")
            report = dict(owner, requested=["demo"], reviewed=["demo"], held=[], unresolved=[])
            for override in ({"reviewed": []}, {"unresolved": ["demo"]}, {"reviewed": ["other"]},
                             {"mode": "agent"}, {"run_attempt": "2"}, {}):
                daily.save_json(root / daily.FACT_REPORT, {**report, **override})
                self.assertEqual(bool(daily.daily_facts.read_report(root, owner)), not override)

    def test_ci_verifies_saved_result_including_review_date(self):
        c = daily.crawler
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {
                "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1"}):
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args], encoding="utf-8").strip()
            git("init", "-q")
            git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "--allow-empty", "-m", "base")
            base = git("rev-parse", "HEAD")
            daily.save_json(root / daily.daily_facts.START, dict(base=base, mode="ci", run_id="123", run_attempt="1"))
            (root / "llm-intel.yaml").write_text("vendors: [{id: demo}]\nsources: []\n", encoding="utf-8")
            page = c.PageResult("https://example.org", "pricing", text="Free monthly allocation", ok=True,
                                snapshot_text="Free monthly allocation", snapshot_ok=True)
            intel = c.VendorIntel("demo", "Demo", "", [], intel_pages=[page])
            state = c.SnapshotState(root)
            state.entries[c._snapshot_key("demo", page)] = {"sha256": "old"}
            state.save({"demo"}, full_run=False)
            with patch.object(c, "_repo_root", return_value=root), patch.object(c, "crawl_vendor", return_value=intel), \
                    patch.dict("os.environ", {"REFRESH_BASE": base, "DAILY_FACT_REPORT_PATH": str(root / daily.FACT_REPORT)}), \
                    patch.object(daily.ai_review, "resolve_backend", return_value="gemini"), \
                    patch.object(daily.ai_review, "backend_config_error", return_value=""), \
                    patch.object(daily.ai_review, "call_llm", return_value='{"changed":false}'):
                self.assertEqual(c.main(["--ai-review", "--no-news", "--no-browser", "--only", "demo"]), 0)
            def remaining():
                return daily.remaining(daily.build_plan(root, base, "ci"), {})["facts"]
            self.assertEqual(remaining(), [])
            state = c.SnapshotState(root)
            self.assertIn("demo", state.reviews)
            state.reviews.clear()
            state.save({"demo"}, full_run=False)
            self.assertEqual(remaining(), ["demo"])

    def test_agent_check_requires_same_attempt_and_atomic_application_receipt(self):
        c = daily.crawler
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {
                "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2"}):
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-C", tmp, *args], encoding="utf-8").strip()
            git("init", "-q")
            git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-q", "--allow-empty", "-m", "base")
            base = git("rev-parse", "HEAD")
            owner = dict(base=base, mode="agent", run_id="123", run_attempt="2")
            start = root / ".runtime-state/daily-start.json"
            daily.save_json(start, owner)
            manifest = root / c.REVIEW_PACKET_DIR / c.REVIEW_MANIFEST
            report = dict(owner, requested=["demo"], reviewed=[], held=[], unresolved=["demo"])
            daily.save_json(root / daily.FACT_REPORT, report)
            daily.save_json(manifest, {})
            def plan():
                return daily.build_plan(root, base, "agent")
            def unresolved():
                return daily.remaining(plan(), {})["facts"]
            self.assertTrue(unresolved(), "an empty manifest cannot discharge a requested vendor")
            page = c.PageResult(url="https://example.com", stype="pricing", ok=True,
                                text="Free monthly allocation", snapshot_ok=True, snapshot_text="Free monthly allocation")
            intel = c.VendorIntel("demo", "Demo", page.url, [], intel_pages=[page])
            state = c.SnapshotState(root)
            state.entries["demo|pricing|https://example.com"] = {"sha256": "old"}
            state.save({"demo"}, full_run=False)
            (root / "llm-intel.yaml").write_text("vendors: [{id: demo}]\nsources: []\n", encoding="utf-8")
            with patch.object(c, "_repo_root", return_value=root), patch.object(c, "crawl_vendor", return_value=intel), \
                    patch.dict("os.environ", {"REFRESH_BASE": base, "DAILY_FACT_REPORT_PATH": str(root / daily.FACT_REPORT)}):
                self.assertEqual(c.main(["--review-export", "--no-news", "--no-browser", "--only", "demo"]), 0)
            state = c.SnapshotState(root)
            entry = c.read_packet_manifest(root)["demo"]
            report = daily.read_json(root / daily.FACT_REPORT)
            self.assertEqual(report["packets"], {"demo": daily.daily_facts.fingerprint(entry)})
            self.assertEqual(unresolved(), ["demo"])
            rev = plan()["facts"]["pending"]["demo"]
            hold = {"fact:demo": {"revision": rev, "execution": "reviewed", "type": "missing_terms", "reason": "官方未说明限流策略"}}
            self.assertEqual(daily.remaining(plan(), hold)["facts"], [])
            with patch.object(daily, "__file__", str(root / "ops/daily_review.py")):
                for category, reason in [(None, "缺少 API Key"), ("unknown", "官方未声明额度"),
                                         ("missing_terms", "模型超限"), ("source_unavailable", "中断，未核查"),
                                         ("source_unavailable", "Missing credentials"), ("missing_terms", "缺少 API Key"),
                                         ("missing_terms", "运行预算用完"), ("missing_terms", "本轮未完成"),
                                         ("missing_terms", "服务端 503"),
                                         ("missing_terms", "缺少 API Key 导致证据不足"),
                                         ("source_unavailable", "模型超时，无法获取原文"),
                                         ("source_unavailable", "HTTP 503: original source unavailable")]:
                    with self.subTest(category=category, reason=reason):
                        bad = {"fact:demo": {"revision": rev, "execution": "reviewed", "type": category, "reason": reason}}
                        daily.save_json(root / daily.HOLDS, {**owner, "holds": bad})
                        self.assertEqual(daily.main(["check", "--base", base, "--mode", "agent"]), 1)
                for status in ("failed", "interrupted", None):
                    bad = {"fact:demo": {**hold["fact:demo"], "execution": status, "reason": "官方未声明额度"}}
                    daily.save_json(root / daily.HOLDS, {**owner, "holds": bad})
                    self.assertEqual(daily.main(["check", "--base", base, "--mode", "agent"]), 1)
                for attempt, rc in (("1", 1), ("2", 0)):
                    daily.save_json(root / daily.HOLDS, {**owner, "run_attempt": attempt, "holds": hold})
                    self.assertEqual(daily.main(["check", "--base", base, "--mode", "agent"]), rc)
            daily.save_json(manifest, {})
            self.assertTrue(daily.remaining(plan(), hold)["facts"])
            daily.save_json(manifest, {"demo": entry})
            prompt_path = manifest.parent / "packets/demo.prompt.md"
            prompt = prompt_path.read_bytes()
            prompt_path.write_bytes(b"unrelated")
            self.assertTrue(daily.remaining(plan(), hold)["facts"])
            prompt_path.write_bytes(prompt)
            packet = manifest.parent / "packets/demo.json"
            daily.save_json(packet, {"changed": False, "packet_revision": entry["packet_revision"]})
            for field in ("run_id", "run_attempt"):
                daily.save_json(root / daily.FACT_REPORT, {**report, field: "1"})
                self.assertTrue(daily.remaining(plan(), hold)["facts"])
            daily.save_json(root / daily.FACT_REPORT, report)
            page.text = page.snapshot_text = "Free monthly allocation reduced to 2 calls"
            def apply():
                return c.apply_review_packets(root, c.SnapshotState(root), [{"id": "demo"}], {}, lambda *_: intel)
            self.assertEqual(apply(), set())
            with patch.object(c, "_repo_root", return_value=root), patch.object(c, "crawl_vendor", return_value=intel):
                self.assertEqual(c.main(["--review-export", "--no-news", "--no-browser", "--only", "demo"]), 0)
            self.assertIn("2 calls", prompt_path.read_text(encoding="utf-8"))
            self.assertNotEqual(plan()["facts"]["pending"]["demo"], rev)
            self.assertEqual(daily.remaining(plan(), hold)["facts"], ["demo"])
            self.assertEqual(apply(), set(), "re-export must not revive a rejected answer")
            self.assertFalse(packet.with_suffix(".receipt").exists())
            self.assertEqual(unresolved(), ["demo"])
            self.assertNotIn("demo", c.SnapshotState(root).reviews)
            latest = c.read_packet_manifest(root)["demo"]["packet_revision"]
            self.assertNotEqual(entry["packet_revision"], latest)
            self.assertIn(latest, prompt_path.read_text(encoding="utf-8"))
            daily.save_json(packet, {"changed": False})
            self.assertEqual(apply(), set())
            daily.save_json(packet, {"changed": True, "packet_revision": latest,
                                     "summary": "更新额度", "fields": {"free_quota": "每月免费 2 次"},
                                     "evidence": [{"url": page.url, "quote": page.text}]})
            self.assertEqual(apply(), {"demo"})
            self.assertEqual(apply(), set())
            self.assertEqual(c.read_packet_manifest(root), {})
            self.assertEqual(unresolved(), [])
            overlay = root / "profile_overrides.json"
            saved = daily.read_json(overlay)
            daily.save_json(overlay, {**saved, "other": {"free_quota": "unrelated"}})
            self.assertEqual(unresolved(), [])
            daily.save_json(overlay, {})
            self.assertEqual(unresolved(), ["demo"])
            daily.save_json(overlay, saved)
            state = c.SnapshotState(root)
            key = c._snapshot_key("demo", page)
            state.entries[key]["sha256"] = "old"
            state.save({"demo"}, full_run=False)
            self.assertEqual(unresolved(), ["demo"])
            state.stage_vendor("demo", intel)
            state.save({"demo"}, full_run=False)
            self.assertEqual(unresolved(), [])
            with patch.dict("os.environ", {"GITHUB_RUN_ATTEMPT": "3"}):
                self.assertTrue(unresolved())
            packet.with_suffix(".json.applied").write_text("{}", encoding="utf-8")
            self.assertTrue(unresolved())
            daily.save_json(root / daily.FACT_REPORT, dict(owner, requested=[], reviewed=[], held=[], unresolved=[], packets={}))
            self.assertEqual(unresolved(), [])
            daily.save_json(root / daily.ARTICLE_INDEX, {"articles": [["新文章", "https://example.com/new", "demo", "", ""]]})
            missing = "demo\thttps://example.com/new"
            self.assertIn(missing, plan()["retry_keys"])
            self.assertEqual(daily.remaining(plan(), {})["missing_bodies"], [missing])

    def test_reuse_only_exact_verified_baseline_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def git(*args):
                return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE, encoding="utf-8").strip()
            git("init", "-q")
            rows, decisions, paths = [], {}, {}
            for name in ("translation", "source", "title", "native", "stale", "unreviewed"):
                url = f"https://example.com/{name}"
                zh, en = daily.editorial.body_paths(root, "example", url)
                paths[name] = (zh, en)
                fulltext.write_body_doc(zh, {"url": url, "lang": "zh", "translator": "native" if name == "native" else "agent"}, "Old translation")
                if name != "native":
                    fulltext.write_body_doc(en, {"url": url + "/", "lang": "en"}, "Official original")
                rows.append(["Title", url, "example", "2026-12-25", "Original title"])
                if name != "unreviewed":
                    key = "example\t" + url
                    decisions[key] = {"kind": "news", "revision": "a" * 64 if name == "stale" else daily.editorial.revision(root, "example", url),
                                      "evidence": url, "note": "Verified baseline"}
            daily.save_json(root / daily.ARTICLE_INDEX, {"articles": rows})
            daily.save_json(root / daily.editorial.STATE, decisions)
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "baseline")
            base = git("rev-parse", "HEAD")
            for name, (zh, en) in paths.items():
                fm, _ = fulltext.read_body_doc(zh)
                fulltext.write_body_doc(zh, fm, "Corrected translation")
            fm, _ = fulltext.read_body_doc(paths["source"][1])
            fulltext.write_body_doc(paths["source"][1], fm, "New official source")
            rows[2][4] = "New original title"
            daily.save_json(root / daily.ARTICLE_INDEX, {"articles": rows})
            self.assertEqual(daily.reuse_exact_classifications(root, base), 1)
            latest = daily.editorial.load_decisions(root)
            key = "example\thttps://example.com/translation"
            self.assertEqual(latest[key]["revision"], daily.editorial.revision(root, "example", "https://example.com/translation"))
            self.assertEqual(latest[key]["note"], decisions[key]["note"])
            self.assertEqual({k: v for k,v in latest.items() if k != key}, {k: v for k,v in decisions.items() if k != key})
            self.assertEqual(daily.reuse_exact_classifications(root, base), 0)

    def test_classification_retains_late_evidence_and_bounds_batch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            url = "https://example.com/long"
            path = "long.en.md"
            body = "Introduction. " * 1000 + "The actual model is now discontinued."
            fulltext.write_body_doc(root / path, {"url": url, "lang": "en"}, body)
            row = {"vendor": "example", "url": url, "paths": [path], "title": "Announcement",
                   "original_title": "Announcement", "revision": "b" * 64}
            self.assertEqual(daily._source_text(root, row), body)
            self.assertEqual(len(list(daily._chunks([{"text": body}] * 6, 6, char_budget=40000))), 3)

    def test_digest_respects_verified_kind_without_cached_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            c = daily.crawler
            day = "2026-12-25"
            articles, decisions = [], {}
            for i, title in enumerate(("宣布收购 Example 并提供新 API", "战略合作带来推理工具", "模型下线公告")):
                url = f"https://example.com/{i}"
                vendor = f"demo{i}"
                fulltext.write_body_doc(daily.editorial.body_paths(root, vendor, url)[0],
                                        {"url": url, "translator": "native"}, "推理 API 现已上线。")
                a = c.Article(title=title, url=url, date=day)
                articles.append(c.VendorIntel(vendor, vendor, "", [], all_news_articles=[a]))
                if i != 1:
                    decisions[vendor + "\t" + url] = dict(kind="news" if i == 0 else "service",
                        evidence=url, note="已确认", revision=daily.editorial.revision(root, vendor, url))
            daily.save_json(root / daily.editorial.STATE, decisions)
            def candidates(**kwargs):
                rows, _, _ = c._digest_candidate_articles(root, articles, day, day, set(), site_base="", **kwargs)
                return {r["vendor_id"] for r in rows}
            self.assertEqual(candidates(), {"demo0", "demo1"})
            self.assertEqual(candidates(frozen_keys={c._article_key("https://example.com/2")}),
                             {"demo0", "demo1", "demo2"})

    def test_daily_scores_only_needed_periods_including_overlaps(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            today = date(2026, 12, 26)
            closed = daily.crawler.digest_periods(today)
            curations = {f"{p['kind']}:{p['period']}": {"monthly_analysis": {"summary": "verified"}} for p in closed}
            daily.crawler.save_digest_curations(root / daily.crawler.DIGEST_CURATIONS_FILE, curations)
            self.assertGreater(len(daily.crawler._daily_score_periods(root, today)), 2)
            daily.save_json(root / "docs/feeds/digests.json", {"digests": [{**p, "status": "closed", "curator": "agent"} for p in closed]})
            periods = daily.crawler._daily_score_periods(root, today)
            self.assertEqual(len(periods), 2)
            self.assertTrue(any(p["start"] <= "2026-12-10" <= p["end"] for p in periods))
            self.assertFalse(any(p["start"] <= "2026-11-01" <= p["end"] for p in periods))
            articles = [daily.crawler.Article(title="Technical implementation", url=f"https://example.com/{name}", date=day)
                        for name, day in (("frozen", "2026-11-10"), ("overlap", "2026-12-10"), ("current", "2026-12-24"))]
            intel = daily.crawler.VendorIntel(vendor_id="example", brand="Example", homepage="https://example.com",
                                             products=[], all_news_articles=articles)
            calls = []
            def fake_score(text):
                calls.append(text)
                return {"answers": {
                    "should_exclude": {"type": "noul", "noul": 0.05, "confidence": 0.96},
                    "practical_value": {"type": "score", "score": 2.8, "confidence": 0.92},
                    "primary_tag": {"type": "choice", "choice": "benchmark", "confidence": 0.95},
                }}
            self.assertEqual(daily.crawler.score_articles_with_decision(root, [intel], today=today, daily=True, call_decision_fn=fake_score), (2, 0, 0))
            self.assertFalse(any("/frozen" in text for text in calls))
            self.assertTrue(any("/overlap" in text for text in calls))
            # Unfinished November is still needed, even if individual weeks were frozen.
            curations["monthly:2026-11"].pop("monthly_analysis")
            daily.crawler.save_digest_curations(root / daily.crawler.DIGEST_CURATIONS_FILE, curations)
            periods = daily.crawler._daily_score_periods(root, today)
            self.assertTrue(any(p["start"] <= "2026-11-01" <= p["end"] for p in periods))
