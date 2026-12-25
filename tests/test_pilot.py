import tempfile
import unittest
from pathlib import Path

from operations.dan_pilot import summarize_pilot


class PilotTests(unittest.TestCase):
    def test_reports_measured_savings_accuracy_and_cost(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "pilot.csv")
            path.write_text("task_id,manual_seconds,assisted_seconds,correct,cost\n"
                            "one,60,30,yes,0.20\ntwo,60,70,no,0.40\n")
            result = summarize_pilot(path)
            self.assertEqual(result["seconds_saved"], 20)
            self.assertEqual(result["accuracy"], 0.5)
            self.assertAlmostEqual(result["cost_per_task"], 0.30)
            path.write_text("task_id,manual_seconds,assisted_seconds,correct,cost\n"
                            "one,60,30,yes,nan\n")
            with self.assertRaisesRegex(ValueError, "finite"):
                summarize_pilot(path)
