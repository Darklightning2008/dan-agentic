import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from openpyxl import Workbook
from dan_objectives import requested_file, summarize_invoices
from dan_ui import Dog


class PaymentTests(unittest.TestCase):
    def test_formats(self):
        rows = [("amount", "amount_paid", "due date"), (100, 30, "2000-01-01"),
                (20, 20, "2000-01-01"), (50, 0, "2100-01-01")]
        with tempfile.TemporaryDirectory() as root:
            for ext in ("csv", "xlsx"):
                path = Path(root, "my invoices." + ext)
                if ext == "csv":
                    with path.open("w", newline="") as out:
                        csv.writer(out).writerows(rows)
                else:
                    book = Workbook()
                    for row in rows:
                        book.active.append(row)
                    book.save(path)
                    book.close()
                message = summarize_invoices(path)["message"]
                self.assertIn("Pending: 2 totaling 120.00", message)
                self.assertIn("overdue: 1 totaling 70.00", message)
                self.assertEqual(requested_file(f'analyze the csv in "{path}"'), path)
                self.assertEqual(requested_file(f'analyze {path.name}'), Path.home() / "Downloads" / path.name)
                url = Mock()
                url.toLocalFile.return_value = str(path)
                event, dog = Mock(), Mock()
                event.mimeData.return_value.urls.return_value = [url]
                Dog.dropEvent(dog, event)
                dog._review_invoice_objective.assert_called_once_with(str(path))

    def test_messy_export_preserves_original_and_avoids_double_count(self):
        original = ("December export\n\nInvoice;Invoice Total;Paid Amount;Due Date\n"
                    "A;1,250.00;250;2000-01-01\nInvoice;Invoice Total;Paid Amount;Due Date\n")
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, "messy.csv")
            path.write_text(original)
            message = summarize_invoices(path)["message"]
            self.assertIn("overdue: 1 totaling 1,000.00", message)
            self.assertIn("repeated header", message)
            self.assertEqual(path.read_text(), original)
            path.write_text(original + "Grand Total;1250;250;\n")
            with self.assertRaisesRegex(ValueError, "summary row"):
                summarize_invoices(path)
