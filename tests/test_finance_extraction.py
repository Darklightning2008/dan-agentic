import unittest
from decimal import Decimal
from datetime import date
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import MagicMock
from operations.dan_cash import historical_baseline
from operations.dan_objectives import summarize_invoices
from tools.dan_invoice_pdf import extract_invoice_pdf


class ExtractionTests(unittest.TestCase):
    def test_scanned_page_is_candidate_with_source(self):
        document = MagicMock()
        page = MagicMock()
        page.rect.width = page.rect.height = 500
        page.get_text.side_effect = ["", "Invoice total: AED 125.00"]
        document.__enter__.return_value = [page]
        result = extract_invoice_pdf(b"", lambda: None, document_factory=lambda: document)
        self.assertIn("125.00 AED, page 1, extracted line 1", result["message"])
        self.assertIn("Local OCR", result["message"])
        self.assertFalse(result["has_reminder"])

    def test_aliases_and_late_payment_trends(self):
        with TemporaryDirectory() as folder:
            path = Path(folder, "invoices.csv")
            path.write_text("Invoice Number,Billed Amount,Payment Status,Customer Name,Due On,Date Paid\n"
                            "A1,40,paid,Acme,2020-01-01,2020-01-03\n"
                            "A2,60,paid,Acme,2020-02-01,2020-02-05\n")
            result = summarize_invoices(path)
            self.assertIn("100.00", result["message"])
            self.assertIn("Acme: 2/2 dated paid invoices late, mean delay 3.0", result["message"])

    def test_rolling_holdout(self):
        monthly = {("income", f"2025-{i:02}"): Decimal(i * 30) for i in range(1, 5)}
        self.assertEqual(historical_baseline(monthly, date(2025, 1, 1), date(2025, 5, 1)),
                         (Decimal(90), Decimal(60), 1))

    def test_native_pdf_text(self):
        try:
            import pymupdf
        except ImportError:
            self.skipTest("PyMuPDF is optional")
        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), "Grand total: USD 125.00")
            data = document.tobytes()
        self.assertIn("125.00 USD, page 1", extract_invoice_pdf(data, lambda: None)["message"])

    def test_csv_citations_keep_original_line_after_cleanup(self):
        with TemporaryDirectory() as home:
            path = Path(home, "source.csv")
            path.write_text("Invoice report\n\namount,status\namount,status\n15,overdue\n")
            self.assertIn("invoice table row 5", summarize_invoices(path)["message"])
