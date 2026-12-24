import tempfile
import unittest
from datetime import date
from pathlib import Path
from operations.dan_cash import cash_report


class CashTests(unittest.TestCase):
    def test_actuals_and_projected_shortage(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "ledger.csv")
            path.write_text("date,kind,amount\n2020-01-01,opening,100\n2020-01-02,income,50\n"
                            "2020-01-03,expense,20\n2020-01-05,obligation,145\n"
                            "2020-01-06,expected_income,100\n")
            result = cash_report(path, as_of=date(2020, 1, 4))["message"]
            self.assertIn("calculated cash 130.00", result)
            self.assertIn("2020-01-06: 85.00", result)
            self.assertIn("estimated closing cash is -15.00", result)
            self.assertIn("Lowest projected balance: -15.00 on 2020-01-05", result)
            self.assertIn("first appears on 2020-01-05", result)

    def test_combined_workflow_sorts_and_keeps_sources(self):
        from datetime import timedelta
        from operations.dan_cash import financial_plan
        from dan_workflows import run_workflow

        today = date.today()
        with tempfile.TemporaryDirectory() as home:
            ledger = Path(home, "cash.csv")
            invoices = Path(home, "invoices.csv")
            source = (f"date,kind,amount\n{today},opening,100\n"
                      f"{today + timedelta(days=2)},expected_income,50\n"
                      f"{today + timedelta(days=1)},obligation,120\n")
            ledger.write_text(source)
            invoices.write_text("amount,status,due_date\n40,overdue,2000-01-01\n")
            notices = []
            run_workflow(financial_plan(ledger, invoices), home, notices.append, home=home)
            report, = notices
            self.assertIn(f"first appears on {today + timedelta(days=1)}", report)
            self.assertIn("Unsent reminder draft", report)
            self.assertIn("closing cash", report)
            self.assertEqual(ledger.read_text(), source)

    def test_desktop_self_test_and_schedule_once(self):
        import json
        from datetime import datetime
        from unittest.mock import Mock, patch
        from dan_agent_memory import setting
        from operations.dan_cash import desktop_finance_self_test, scheduled_review

        with tempfile.TemporaryDirectory() as home:
            self.assertIn("passed", desktop_finance_self_test(home))
            self.assertEqual(list(Path(home).iterdir()), [])
            paths = [str(Path(home, name)) for name in ("ledger.csv", "invoices.csv")]
            for path in paths:
                Path(path).touch()
            setting(home, "finance_schedule", "time", value="10:00")
            setting(home, "finance_schedule", "paths", value=json.dumps(paths))
            with patch("dan_workflows.run_workflow") as run:
                for hour in (9, 10, 11):
                    scheduled_review(home, datetime(2026, 1, 2, hour), Mock())
                run.assert_called_once()

    def test_statement_mismatch_categories_and_monthly_review(self):
        with tempfile.TemporaryDirectory() as home:
            path = Path(home, "ledger.csv")
            path.write_text("date,kind,amount,category\n2026-01-01,opening,100,\n"
                            "2026-01-02,expense,10,Hosting\n2026-02-02,expense,20,Hosting\n"
                            "2026-03-01,statement_balance,75,\n")
            result = cash_report(path, as_of=date(2026, 3, 1))
            self.assertFalse(result["statement_matches"])
            self.assertIn("difference -5.00", result["message"])
            self.assertIn("Hosting: 30.00", result["message"])
            self.assertIn("Review recorded expense", result["message"])

    def test_excel_ledger_and_sources(self):
        from openpyxl import Workbook
        from operations.dan_cash import financial_plan
        from dan_workflows import run_workflow

        with tempfile.TemporaryDirectory() as home:
            book = Workbook()
            book.active.append(("date", "kind", "amount", "category"))
            book.active.append((date.today(), "opening", 125, "Opening"))
            path = Path(home, "bank-ledger.xlsx")
            book.save(path)
            book.close()
            invoices = Path(home, "receivables.csv")
            invoices.write_text("amount,status\n20,paid\n")
            messages = []
            run_workflow(financial_plan(path, invoices), home, messages.append, home=home)
            self.assertIn("calculated cash 125.00", messages[0])
            self.assertIn("Source: bank-ledger.xlsx", messages[0])
            self.assertIn("Source: receivables.csv", messages[0])

    def test_bank_check_counts_duplicate_movements_independently(self):
        from operations.dan_cash import reconcile_bank_export
        with tempfile.TemporaryDirectory() as home:
            ledger = Path(home, "ledger.csv")
            bank = Path(home, "bank.csv")
            ledger.write_text("date,kind,amount\n2020-01-01,opening,100\n"
                              "2020-01-02,expense,10\n2020-01-02,expense,10\n")
            bank.write_text("date,amount,kind\n2020-01-02,-10,movement\n2020-01-02,5,movement\n2020-01-02,95,closing\n")
            result = reconcile_bank_export(ledger, bank, start=date(2020, 1, 1), end=date(2020, 1, 2))
            self.assertIn("matches: 1. Bank-only: 1. Ledger-only: 1.", result)
            self.assertIn("Difference (ledger minus bank): -15.00", result)

    def test_finance_passes_priority_contact_without_persisting_it(self):
        from operations.dan_cash import financial_plan
        from dan_workflows import execution_history, run_workflow
        with tempfile.TemporaryDirectory() as home:
            today = date.today()
            ledger, invoices = Path(home, "ledger.csv"), Path(home, "invoices.csv")
            ledger.write_text(f"date,kind,amount\n{today},opening,100\n")
            invoices.write_text(
                "invoice_id,customer_email,amount,status,due_date\n"
                "NEW-20,other@example.com,100,unpaid,2000-02-01\n"
                "OLD-10,buyer@example.com,20,unpaid,2000-01-01\n")
            plan = financial_plan(ledger, invoices)
            notices = []
            result = run_workflow(plan, home, notices.append, home=home)
            self.assertEqual(result["finance_handoff"]["contact"],
                             {"email": "buyer@example.com", "invoice_id": "OLD-10"})
            self.assertNotIn("finance_handoff", execution_history(home, plan["id"])[0])
            self.assertNotIn("buyer@example.com", notices[0])
