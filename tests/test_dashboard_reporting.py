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

    def test_quote_activity_distinguishes_sent_from_approved(self):
        from pathlib import Path
        import dan_email_intelligence as intelligence

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(intelligence, "_data_dir", return_value=directory):
                intelligence.audit_event("message-one", "quote", "drafted")
                intelligence.audit_event("message-one", "quote", "approved")
                intelligence.audit_event("message-two", "quote", "cancelled")
                intelligence.audit_event("message-three", "reply", "sent")
                with (Path(directory) / "audit.jsonl").open("a") as log:
                    log.write("incomplete record\n")
                counts = intelligence.quote_activity()
                self.assertEqual(counts["sent"], 0)
                self.assertEqual(counts["approved"], 1)
                intelligence.audit_event("message-one", "quote", "sent")
                self.assertEqual(intelligence.quote_activity()["sent"], 1)
