"""验证 Luna 优先和 Gemini 回退，不访问真实 API。"""
import os
import unittest
from datetime import datetime
from unittest import mock

import ai_review as ai


class TestLuna(unittest.TestCase):
    def setUp(self):
        def patch(patcher):
            self.addCleanup(patcher.stop)
            return patcher.start()

        patch(mock.patch.dict(os.environ, OPENAI_API_KEY="openai-test", GEMINI_API_KEY="google-test",
                              AI_REVIEW_BACKEND="auto", AI_REVIEW_MODEL=""))
        patch(mock.patch.object(ai, "_luna_disabled", False))
        self.post = patch(mock.patch.object(ai.requests, "post"))
        self.gemini = mock.Mock(status_code=200)
        self.gemini.json.return_value = {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

    def test_auto_review_and_titles(self):
        self.assertEqual(ai.resolve_backend(), ai.BACKEND_LUNA)
        response = self.post.return_value
        response.status_code = 200
        response.json.return_value = {"choices": [{"finish_reason": "stop",
                                        "message": {"content": '{"changed":false}'}}]}
        self.assertFalse(ai.review_vendor("v", "V", {}, {}, [])["changed"])
        opts = self.post.call_args.kwargs
        self.assertEqual(opts["headers"]["Authorization"], "Bearer openai-test")
        self.assertEqual(opts["json"]["model"], "gpt-6-luna")
        self.assertEqual(opts["json"]["response_format"]["type"], "json_object")
        response.json.return_value["choices"][0]["message"]["content"] = "1\t标题"
        self.assertEqual(ai.call_llm_text("1\tTitle", system="标题"), "1\t标题")
        self.assertNotIn("response_format", self.post.call_args.kwargs["json"])

    def test_luna_remains_preferred_after_new_year(self):
        with mock.patch.object(ai, "datetime", create=True) as clock:
            clock.now.return_value = datetime.fromisoformat("2027-01-01T00:00:00+08:00")
            self.assertEqual(ai.resolve_backend(), ai.BACKEND_LUNA)

    def test_missing_key_rechecked_even_for_cached_backend(self):
        backend = ai.resolve_backend()
        os.environ.pop("OPENAI_API_KEY")
        self.assertEqual(ai.resolve_backend(), ai.BACKEND_GEMINI)
        self.post.return_value = self.gemini
        self.assertEqual(ai.call_llm("test", api_key="openai-test", backend=backend), "ok")
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.kwargs["headers"]["x-goog-api-key"], "google-test")
        self.assertIn("gemini-3.1-flash-lite:", self.post.call_args.args[0])

        os.environ["OPENAI_API_KEY"] = "restored"
        self.assertEqual(ai.resolve_backend(), ai.BACKEND_LUNA)

    def test_failures_retry_same_task_and_stop_using_invalid_key(self):
        for error in (mock.Mock(status_code=401), mock.Mock(status_code=429),
                      mock.Mock(status_code=503), ai.requests.Timeout()):
            with self.subTest(error=error), mock.patch.object(ai, "_luna_disabled", False):
                self.post.reset_mock()
                self.post.side_effect = [error, self.gemini, self.gemini]
                self.assertEqual(ai.generate_json_with_model("digest", system="JSON"),
                                 ("ok", "gemini-3.1-flash-lite"))
                self.assertEqual(ai.resolve_backend(), ai.BACKEND_GEMINI)
                ai.call_llm_text("title", system="translate", backend=ai.BACKEND_LUNA)
                self.assertEqual(self.post.call_count, 3)
                for request in self.post.call_args_list[1:]:
                    self.assertNotIn("Authorization", request.kwargs["headers"])
                    self.assertEqual(request.kwargs["headers"]["x-goog-api-key"], "google-test")
                self.assertEqual(self.post.call_args.kwargs["json"]["generationConfig"]["responseMimeType"],
                                 "text/plain")

    def test_invalid_json_retries_without_bypassing_evidence_check(self):
        malformed = mock.Mock(status_code=200)
        malformed.json.return_value = {"choices": [{"finish_reason": "stop",
                                         "message": {"content": "not JSON"}}]}
        self.gemini.json.return_value["candidates"][0]["content"]["parts"][0]["text"] = '{"changed":true}'
        self.post.side_effect = [malformed, self.gemini]
        with self.assertRaises(ai.AiReviewError):
            ai.review_vendor("v", "V", {}, {}, [])
        self.assertEqual(self.post.call_count, 2)
