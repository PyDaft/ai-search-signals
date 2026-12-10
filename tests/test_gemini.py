import unittest

from engine import gemini

GROUNDED = {"candidates": [{"content": {"parts": [{"text": "Acme is "}, {"text": "good."}]}, "groundingMetadata": {
    "webSearchQueries": ["data tools"],
    "groundingChunks": [{"web": {"title": "WWW.sample.test", "uri": "https://redirect/1"}},
                        {"web": {"title": "other.test", "uri": "https://redirect/2"}}]}}]}


class ParseTest(unittest.TestCase):
    def test_text_sources_and_queries(self):
        reply = gemini.parse_reply(GROUNDED)
        self.assertEqual(reply["text"], "Acme is good.")
        self.assertTrue(reply["grounded"])
        self.assertEqual([s["domain"] for s in reply["sources"]], ["sample.test", "other.test"])
        self.assertEqual(reply["queries"], ["data tools"])

    def test_no_metadata_is_ungrounded_not_zero_citations(self):
        reply = gemini.parse_reply({"candidates": [{"content": {"parts": [{"text": "Hi"}]}}]})
        self.assertFalse(reply["grounded"])
        self.assertEqual(reply["sources"], [])

    def test_blocked_reply_has_no_text(self):
        self.assertEqual(gemini.parse_reply({"promptFeedback": {}})["text"], "")


class AskTest(unittest.TestCase):
    def ask(self, replies):
        calls = []

        def post(url, body, headers):
            calls.append((url, body, headers))
            return replies[len(calls) - 1]

        return gemini.client("SECRET", "model-x", post=post, sleep=lambda s: None), calls

    def test_grounded_call_sends_the_search_tool_and_key_in_a_header(self):
        ask, calls = self.ask([(200, GROUNDED)])
        self.assertEqual(ask("q", grounded=True), GROUNDED)
        url, body, headers = calls[0]
        self.assertEqual(body["tools"], [{"google_search": {}}])
        self.assertNotIn("SECRET", url)
        self.assertEqual(headers["x-goog-api-key"], "SECRET")

    def test_plain_call_has_no_tools(self):
        ask, calls = self.ask([(200, GROUNDED)])
        ask("q", grounded=False)
        self.assertNotIn("tools", calls[0][1])

    def test_busy_server_is_retried(self):
        ask, calls = self.ask([(503, {}), (429, {}), (200, GROUNDED)])
        ask("q", grounded=True)
        self.assertEqual(len(calls), 3)

    def test_quota_and_other_errors_never_show_the_key(self):
        ask, _ = self.ask([(429, {"error": {"message": "quota SECRET"}})] * 4)
        with self.assertRaises(gemini.QuotaError) as caught:
            ask("q", grounded=True)
        self.assertNotIn("SECRET", str(caught.exception))
        ask, calls = self.ask([(400, {"error": {"message": "bad"}})])
        with self.assertRaises(gemini.ApiError):
            ask("q", grounded=True)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
