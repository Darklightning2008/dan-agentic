import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import dan_objectives
import dan_workflows


class InvoiceObjectiveTests(unittest.TestCase):
    def test_workflow_reports_exact_total_and_records_steps(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "invoices.csv")
            source = b"invoice,amount\nA,0.10\nB,0.20\n"
            path.write_bytes(source)
            messages = []
            workflow = dan_objectives.invoice_plan(path)
            result = dan_workflows.run_workflow(workflow, home, messages.append, home=home)
            self.assertIn("2 invoice rows", messages[0])
            self.assertIn("0.30", messages[0])
            self.assertEqual(path.read_bytes(), source)
            record, = dan_workflows.execution_history(home, workflow["id"])
            self.assertEqual(record["id"], result["id"])
            self.assertEqual([step["status"] for step in record["nodes"]], ["success"] * 3)

    def test_invalid_input_fails_without_reporting_a_total(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "invoices.csv")
            path.write_text("amount\nNaN\n", encoding="utf-8")
            notify = Mock()
            with self.assertRaisesRegex(RuntimeError, "Invalid invoice amount"):
                dan_workflows.run_workflow(dan_objectives.invoice_plan(path), home, notify, home=home)
            notify.assert_not_called()

    def test_declining_plan_never_starts_workflow(self):
        import dan_ui

        dog = Mock(chat=None)
        dog.invoice_progress_dialog = None
        with tempfile.TemporaryDirectory() as home, patch.object(dan_ui, "_HOME", home), \
                patch.object(dan_ui, "QFileDialog") as picker, patch.object(dan_ui, "QMessageBox") as review:
            picker.getOpenFileName.return_value = ("invoices.csv", "CSV files")
            review.return_value.exec.return_value = review.Cancel
            dan_ui.Dog._review_invoice_objective(dog)
            event, = dan_workflows.workflow_audit(home)
            self.assertEqual((event["event"], event["status"]), ("review", "declined"))
        dog.workflow_runner.run.assert_not_called()

    def test_worker_cancels_during_csv_processing_and_records_progress(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "invoices.csv")
            path.write_bytes(b"amount\n1.00\n2.00\n")
            cancel = threading.Event()
            results, progress, messages = [], [], []
            runner = dan_workflows.WorkflowRunner(home, home, results.append, messages.append)
            decimal = dan_objectives.Decimal

            def request_cancel(value):
                if value == "1.00":
                    cancel.set()
                return decimal(value)

            with patch.object(dan_objectives, "Decimal", side_effect=request_cancel):
                worker = runner.run(dan_objectives.invoice_plan(path), cancel_event=cancel,
                                    on_progress=progress.append)
                worker.join(5)
            self.assertFalse(worker.is_alive())
            execution, = results
            self.assertEqual(execution["status"], "cancelled")
            self.assertEqual([node["status"] for node in execution["nodes"]], ["success", "cancelled"])
            self.assertEqual([update["status"] for update in progress], ["running", "success", "running"])
            self.assertEqual(messages, [])
            self.assertEqual(path.read_bytes(), b"amount\n1.00\n2.00\n")
            self.assertEqual(dan_workflows.execution_history(home)[0]["id"], execution["id"])
            audit, = dan_workflows.workflow_audit(home)
            self.assertEqual((audit["run_id"], audit["status"]), (execution["id"], "cancelled"))

    def test_progress_controls_show_step_and_request_cancellation(self):
        import dan_ui

        dog = Mock()
        with patch.object(dan_ui, "QProgressDialog") as progress_dialog:
            dan_ui.Dog._start_invoice_workflow(dog, dan_objectives.invoice_plan("invoices.csv"), None)
        dialog = progress_dialog.return_value
        dialog.wasCanceled.return_value = False
        dan_ui.Dog._update_invoice_progress(dog, {
            "label": "Validate and total invoices", "status": "running", "completed": 1,
        })
        dialog.setLabelText.assert_called_once_with("Validate and total invoices · running")
        dialog.setValue.assert_called_with(1)
        cancel = dialog.canceled.connect.call_args.args[0]
        cancel()
        self.assertTrue(dog.workflow_runner.run.call_args.kwargs["cancel_event"].is_set())

    def test_aging_reconciles_with_overdue_balance(self):
        from datetime import date, timedelta

        today = date.today()
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "aging.csv")
            path.write_text(
                "amount,amount_paid,status,due_date\n"
                f"100,20,open,{today - timedelta(days=30)}\n"
                f"60,10,open,{today - timedelta(days=31)}\n"
                "20,0,overdue,\n"
                f"70,0,open,{today}\n"
                "40,0,open,\n", encoding="utf-8")
            message = dan_objectives.summarize_invoices(path)["message"]
            self.assertIn("Pending: 5 totaling 260.00", message)
            self.assertIn("overdue: 3 totaling 150.00", message)
            self.assertIn("1-30 days: 80.00", message)
            self.assertIn("31-60 days: 50.00", message)
            self.assertIn("Age unknown: 20.00", message)
            self.assertIn("Due today or in the next 7 days: 1 totaling 70.00", message)
            self.assertIn("Collection priority: invoice table row 3, 50.00 outstanding", message)
            self.assertIn("Unsent reminder draft", message)
            self.assertIn("Next collection candidates", message)
            self.assertIn("table row 2: 80.00", message)
            self.assertIn("Pending with no due date: 1 totaling 40.00", message)

    def test_repeated_late_payer_and_duplicate_invoice_detection(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "customers.csv")
            prefix = "invoice_id,customer,amount,status,due_date,paid_date\n"
            rows = ("A,Example,20,paid,2000-01-01,2000-01-02\n"
                    "B,example,40,paid,2000-02-01,2000-02-03\n")
            path.write_text(prefix + rows)
            report = dan_objectives.summarize_invoices(path)["message"]
            self.assertIn("1 customer groups have two or more recorded late payments", report)
            path.write_text(prefix + rows + "A,Example,20,paid,2000-01-01,2000-01-02\n")
            with self.assertRaisesRegex(ValueError, "Duplicate invoice ID"):
                dan_objectives.summarize_invoices(path)
