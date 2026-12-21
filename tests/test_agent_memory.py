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
