import io
import json
import unittest
from unittest.mock import Mock, patch

from operations.dan_live_feeds import read_feed
from dan_ai import ai_complete, with_task_budget


class LiveFeedTests(unittest.TestCase):
    def test_reads_channel_and_business_feeds_via_get(self):
        for kind, source in (("channel", "whatsapp"), ("business", "crm")):
            payload = json.dumps({"items": [{"source": source, "id": "1", "summary": "Fixture"}]}).encode()
            opener = Mock(return_value=io.BytesIO(payload))
            self.assertEqual(read_feed("https://example.test/feed", kind, token="fixture", opener=opener),
                             [(source, "1", "Fixture")])
            request = opener.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer fixture")

    def test_rejects_unapproved_scheme_and_duplicate_feed_record(self):
        opener = Mock()
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            read_feed("http://example.test/feed", "business", opener=opener)
        opener.assert_not_called()
        item = {"source": "calendar", "id": "1", "summary": "Fixture"}
        opener.return_value = io.BytesIO(json.dumps({"items": [item, item]}).encode())
        with self.assertRaisesRegex(ValueError, "duplicate"):
            read_feed("https://example.test/feed", "business", opener=opener)

    def test_task_budget_limits_two_provider_calls_and_passes_language(self):
        cfg = {"key": "fixture", "order": ["fixture"], "task_output_token_budget": 300,
               "assistant_language": "Hindi"}
        provider = Mock(return_value="result")

        @with_task_budget
        def run():
            for _ in range(2):
                ai_complete(cfg, [], "Base instruction", max_tokens=200)
            with self.assertRaisesRegex(RuntimeError, "budget"):
                ai_complete(cfg, [], "Base instruction", max_tokens=200)

        with patch("dan_ai._PROVIDERS", {"fixture": ("key", provider)}):
            run()
        self.assertEqual([call.args[3] for call in provider.call_args_list], [200, 100])
        self.assertIn("Hindi", provider.call_args.args[2])
