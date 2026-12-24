import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import dan_agent_memory as memory


class AgentMemoryTests(unittest.TestCase):
    def test_preferences_and_checkpoint(self):
        with tempfile.TemporaryDirectory() as home:
            memory.preference_command(home, "remember my invoice folder is " + home)
            self.assertEqual(memory.invoice_folder(home), Path(home))
            memory.preference_command(home, "forget my invoice folder")
            self.assertEqual(memory.invoice_folder(home), Path.home() / "Downloads")
            key = "a" * 32
            memory.invoice_checkpoint(home, key, "report ready", "Overdue 25")
            self.assertIn(key, memory.interrupted_invoices(home, "show interrupted invoices"))
            self.assertEqual(memory.interrupted_invoices(home, "resume invoice " + key), "Overdue 25")

    def test_repeat_avoids_discovery(self):
        hit = ("Spotify", "file", "stub")
        discover = Mock(return_value=hit)
        launch = Mock(return_value=True)
        with tempfile.TemporaryDirectory() as home, patch("dan_core.get_app_index", return_value=[hit]):
            for _ in range(2):
                self.assertEqual(memory.launch_known_app(home, "spotify", discover, launch, lambda _: True), (hit, True))
            discover.assert_called_once()
            self.assertEqual(launch.call_count, 2)

    def test_command_usage_and_fresh_dispatch(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as home:
            first = Mock(return_value=False)
            second = Mock(return_value=True)
            for value in ("old", "new"):
                routes = {"first": (first, ()), "second": (second, (value,))}
                self.assertTrue(memory.dispatch_repeatable(home, "same command", routes))
            first.assert_called_once()
            second.assert_called_with("new")
            with sqlite3.connect(Path(home) / "agent-memory.sqlite3") as db:
                self.assertEqual(db.execute("SELECT route,uses FROM command_routes_v1").fetchone(), ("second", 2))
            db.close()
            second.return_value = False
            first.return_value = True
            self.assertTrue(memory.dispatch_repeatable(home, "same command", routes))
            self.assertEqual(first.call_count, 2)

    def test_explicit_finance_teaching_can_be_corrected_and_forgotten(self):
        with tempfile.TemporaryDirectory() as home:
            phrase = "Friday review"
            self.assertEqual(memory.finance_intent(home, phrase), (None, None))
            memory.finance_intent(home, 'Teach DAN "Friday review" to review finances')
            self.assertEqual(memory.finance_intent(home, "Friday   REVIEW!")[0], "review")
            memory.finance_intent(home, 'Teach DAN "Friday review" to compare bank export')
            self.assertEqual(memory.finance_intent(home, phrase)[0], "bank")
            memory.finance_intent(home, 'Forget finance command "Friday review"')
            self.assertEqual(memory.finance_intent(home, phrase), (None, None))

    def test_repeat_suggestion_is_not_saved_without_approval(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertIsNone(memory.suggest_finance_phrase(home, "review"))
            self.assertIsNone(memory.suggest_finance_phrase(home, "review"))
            self.assertEqual(memory.suggest_finance_phrase(home, "review"), "money check")
            self.assertIsNone(memory.finance_intent(home, "money check")[0])
            self.assertIsNone(memory.suggest_finance_phrase(home, "review"))
