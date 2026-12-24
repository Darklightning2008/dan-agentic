import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import dan_ui
from modules.dan_dashboard import run_duration


class DashboardReportingTests(unittest.TestCase):
    def test_duration_handles_short_long_and_missing_history(self):
        self.assertEqual(run_duration(2, 3.3), "1.3 s")
        self.assertEqual(run_duration(0, 125), "2m 05s")
        self.assertEqual(run_duration(5, None), "—")
        self.assertEqual(run_duration(5, 2), "—")

    def test_export_leaves_existing_reports_unchanged(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder, "review.txt")
            dog = Mock(latest_finance_review="Cash position\nReview receipts.", dashboard=None)
            with patch.object(dan_ui.QFileDialog, "getSaveFileName", return_value=(str(target), "")), \
                    patch.object(dan_ui.QMessageBox, "information"):
                dan_ui.Dog._export_financial_report(dog)
                self.assertEqual(target.read_text(), "Cash position\nReview receipts.\n")
                dog.latest_finance_review = "Second review"
                dan_ui.Dog._export_financial_report(dog)
            self.assertIn("already exists", dog.on_reply.call_args.args[0])
            self.assertNotIn("Second review", target.read_text())
