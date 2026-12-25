import json
import tempfile
import unittest
from unittest.mock import Mock

from operations.dan_command_agent import run_command


class CommandAgentTests(unittest.TestCase):
    def test_replans_with_failure_evidence_and_remembers_verified_tool(self):
        with tempfile.TemporaryDirectory() as folder:
            active = Mock(return_value="")
            windows = Mock(return_value="Actual window")
            tools = {"active": ("active title", active, False),
                     "windows": ("window list", windows, False)}
            provider = Mock(side_effect=['{"tool":"active"}', '{"tool":"windows"}'])
            request = "Show what is running"
            self.assertEqual(run_command(folder, request, tools, provider), "Actual window")
            self.assertIn("active", json.loads(provider.call_args.args[0])["previous_failures"])
            active.assert_called_once()
            provider.reset_mock()
            windows.return_value = "New window"
            self.assertEqual(run_command(folder, request, tools, provider), "New window")
            provider.assert_not_called()

    def test_does_not_execute_unknown_tool_or_repeat_failed_tool(self):
        with tempfile.TemporaryDirectory() as folder:
            reader = Mock(side_effect=OSError("Unavailable"))
            tools = {"read": ("read data", reader, False)}
            self.assertIsNone(run_command(folder, "Check data", tools,
                                          lambda _: '{"tool":"send_email"}'))
            reader.assert_not_called()
            self.assertEqual(run_command(folder, "Check data", tools,
                                         lambda _: '{"tool":"read"}'), "Unavailable")
            reader.assert_called_once()

    def test_openrouter_retries_a_credit_budget_error_once(self):
        from unittest.mock import patch
        from dan_ai import _openrouter

        budget_error = RuntimeError("HTTP 402 requested 2500 tokens, but can only afford 1561")
        with patch("dan_ai._post", side_effect=[
            budget_error, {"choices": [{"message": {"content": "complete"}}]}
        ]) as post:
            result = _openrouter({"openrouter_key": "fixture"}, [], "test", 2500, "fast", None, False)
        self.assertEqual(result, "complete")
        self.assertEqual(post.call_count, 2)
        self.assertLess(post.call_args.args[2]["max_tokens"], 1561)
