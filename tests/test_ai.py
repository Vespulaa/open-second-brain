import io
import json
import unittest
import urllib.error
from unittest.mock import patch

import ai
from workspace import Problem


def result(content, status="completed"):
    return io.BytesIO(json.dumps({"status": status, "output": [
        {"type": "message", "content": [{"type": "output_text", "text": json.dumps(content)}]}]}).encode())


class AITests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict("os.environ", {"OPENAI_API_KEY": "test-not-a-real-key", "OPENAI_MODEL": "test-model"}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.note = {"title": "Test", "content": "A claim to question", "source": "https://example.com"}

    def test_two_distinct_passes_and_no_remote_storage(self):
        analyst = {"summary": "Eine Behauptung", "concepts": ["Test"], "questions": ["Beleg?"]}
        critic = {"caveats": ["Nicht verifiziert"], "next_steps": ["Quelle prüfen"]}
        with patch("ai.urllib.request.urlopen", side_effect=[result(analyst), result(critic)]) as mocked:
            analysis = ai.analyze(self.note)
        self.assertEqual(mocked.call_count, 2)
        payloads = [json.loads(call.args[0].data) for call in mocked.call_args_list]
        self.assertTrue(all(p["store"] is False for p in payloads))
        self.assertIn("Analyst", payloads[0]["instructions"])
        self.assertIn("Kritiker", payloads[1]["instructions"])
        self.assertIn("Eine Behauptung", payloads[1]["input"])
        self.assertEqual(analysis["mode"], "openai")

    def test_refusal_incomplete_and_invalid_schema_are_errors(self):
        responses = [result({}, "incomplete"), result({}), result({"summary": 42}), io.BytesIO(b"not json"),
                     io.BytesIO(json.dumps({"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal"}]}]}).encode())]
        for response in responses:
            with self.subTest(response=response), patch("ai.urllib.request.urlopen", return_value=response):
                with self.assertRaises(Problem) as raised:
                    ai.response("instructions", "content", {"summary": {"type": "string"}})
                self.assertEqual(raised.exception.status, 502)

    def test_provider_errors_do_not_leak_response_body_or_key(self):
        error = urllib.error.HTTPError("https://api.openai.com", 401, "test-not-a-real-key", {}, io.BytesIO(b"secret"))
        with patch("ai.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(Problem) as raised:
                ai.analyze(self.note)
        self.assertIn("401", str(raised.exception))
        self.assertNotIn("test-not-a-real-key", str(raised.exception))

    def test_oversized_note_is_rejected_before_provider_call(self):
        with patch("ai.urllib.request.urlopen") as mocked:
            with self.assertRaises(Problem):
                ai.analyze(dict(self.note, content="x" * 30001))
            mocked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
