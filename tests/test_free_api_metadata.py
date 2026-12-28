"""Regression for verified free-model API eligibility and current quota facts."""
import unittest
from unittest.mock import patch
import provider_profiles
from crawler_llm_intel import (build_quotas_payload, verified_english_summary,
                               recurring_source_sha, verified_recurring_summary)

class FreeApiMetadataTests(unittest.TestCase):
    def test_projection_requires_explicit_flags(self):
        vendors = [{"id": vid} for vid in ("groq", "modelscope", "meta_llama", "inference_net")]
        rows = {r["id"]: r for r in build_quotas_payload(vendors, {})["vendors"]}
        self.assertIs(rows["groq"]["model_api"], True)
        self.assertIs(rows["groq"]["no_card"], True)
        self.assertIs(rows["modelscope"]["no_card"], False)
        self.assertIs(rows["meta_llama"]["model_api"], False)
        self.assertIs(rows["inference_net"]["model_api"], True)
        self.assertEqual(rows["inference_net"]["tiers"], ["onetime"])
        self.assertIs(rows["inference_net"]["in_guide"], True)
        self.assertIs(rows["inference_net"]["no_card"], False)

    def test_editorial_picks_are_not_added_by_automatic_quota_updates(self):
        for vid in ("munito_ai", "typhoon", "sakura_ai", "modelscope", "amd_token_factory", "nvidia_nim"):
            self.assertNotIn("pick", provider_profiles.get_guide_meta(vid))
        from pathlib import Path
        from crawler_llm_intel import parse_yaml
        vendors, sources = parse_yaml(Path(__file__).resolve().parents[1] / "llm-intel.yaml")
        self.assertNotIn("amd_token_factory", {v["id"] for v in vendors})
        self.assertNotIn("sakura_ai", {v["id"] for v in vendors})
        self.assertNotIn("amd_token_factory", {v["vendor_id"] for v in sources})
        self.assertNotIn("sakura_ai", {v["vendor_id"] for v in sources})
        self.assertIn("nvidia_nim", {v["vendor_id"] for v in sources})
        with patch.dict(provider_profiles._PROFILE_OVERRIDES, {"munito_ai": {"guide_meta": {"pick": "Unreviewed", "tiers": ["recurring"]}}}):
            self.assertNotIn("pick", provider_profiles.get_guide_meta("munito_ai"))
            self.assertEqual(provider_profiles.get_guide_meta("munito_ai")["tiers"], ["recurring"])

    def test_groq_current_free_limits_consistent_in_all_views(self):
        profile = provider_profiles.get_provider_profile("groq")
        guide = provider_profiles.get_guide_meta("groq")
        for value in (profile["openai_compat"]["summary"], profile["tier_caveats"][0], guide["short"], guide["pick"], *profile["free_models"][:2]):
            self.assertNotIn("1,000 RPD", value)
            self.assertIn("100 RPD", value)
        self.assertIn("1.8K ASH / 7.2K ASD", " ".join(profile["free_models"]))

    def test_paid_only_inference_and_hf_do_not_return_free_tiers(self):
        for overrides in (provider_profiles._PROFILE_OVERRIDES, {}):
            with patch.object(provider_profiles, "_PROFILE_OVERRIDES", overrides):
                for vid in ("huggingface",):
                    self.assertEqual(provider_profiles.get_guide_meta(vid)["tiers"], [])
                    profile = provider_profiles.get_provider_profile(vid)
                    self.assertNotIn("$0.10/月", " ".join(profile["free_models"]))
                    self.assertNotIn("$20/月", " ".join(profile["free_models"]))

    def test_withdrawn_trial_is_not_counted(self):
        vendors = [{"id": vid} for vid in ("anthropic", "ai21_labs", "huggingface")]
        rows = build_quotas_payload(vendors, {})["vendors"]
        for row in rows:
            self.assertEqual(row["tiers"], [], row["id"])
            self.assertFalse(row["in_guide"], row["id"])
        self.assertFalse(next(row for row in rows if row["id"] == "ai21_labs")["model_api"])

    def test_registration_channel_does_not_establish_no_card(self):
        vendors = [{"id": vid} for vid in ("zhipu_glm", "cerebras", "morph_labs", "qiniu", "modal", "fireworks_ai")]
        rows = {row["id"]: row for row in build_quotas_payload(vendors, {})["vendors"]}
        for vid in ("zhipu_glm", "cerebras", "morph_labs"):
            self.assertTrue(rows[vid]["model_api"])
            self.assertFalse(rows[vid]["no_card"])
        self.assertTrue(rows["qiniu"]["no_card"])
        self.assertFalse(rows["modal"]["model_api"])
        self.assertFalse(rows["fireworks_ai"]["model_api"])


    def test_english_summary_only_used_for_identical_source(self):
        data = {"alpha": {"source": "免费 10 次", "en": "10 free requests"}}
        self.assertEqual(verified_english_summary(data, "alpha", "免费 10 次"), "10 free requests")
        self.assertEqual(verified_english_summary(data, "alpha", "免费 5 次"), "")
        self.assertEqual(verified_english_summary(data, "unknown", "免费 10 次"), "")

    def test_recurring_summary_is_source_bound_and_fails_closed(self):
        row = {"id": "alpha", "tiers": ["permanent", "onetime"], "summary": "Mixed",
               "free_quota": "Standing 10/day; registration 100 one time"}
        data = {"alpha": {"recurring": {"source_sha256": recurring_source_sha(row),
                                       "zh": "每天10次", "en": "10/day"}}}
        self.assertEqual(verified_recurring_summary(data, row), {"zh": "每天10次", "en": "10/day"})
        self.assertEqual(verified_recurring_summary(data, dict(row, free_quota="Changed")), {})
        self.assertEqual(verified_recurring_summary(data, dict(row, tiers=["onetime"])), {})
        self.assertEqual(verified_recurring_summary({"alpha": None}, row), {})
        self.assertEqual(verified_recurring_summary(data, dict(row, reviewed="2026-12-24"))["en"], "10/day")
