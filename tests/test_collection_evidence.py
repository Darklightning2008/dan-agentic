import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from modules.dan_collection_evidence import match_collections


class CollectionEvidenceTests(unittest.TestCase):
    def test_matches_only_later_same_currency_payments_for_approved_overdue_contacts(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            fixtures = {
                "invoices.csv": "invoice_id,due_date,currency\nINV1,2024-01-01,AED\nINV2,2024-01-01,AED\n",
                "followups.csv": "invoice_id,approved_date,sent_date\nINV1,2024-01-02,2024-01-03\nINV2,,2024-01-03\n",
                "payments.csv": "payment_id,invoice_id,paid_date,amount,currency\n"
                "P1,INV1,2024-01-04,120.50,AED\nP2,INV2,2024-01-04,80,AED\n"
                "P3,INV1,2024-01-02,60,AED\nP4,INV1,2024-01-04,40,USD\n",
            }
            for filename, content in fixtures.items():
                (folder / filename).write_text(content)
            totals, proof = match_collections(folder)
            self.assertEqual(totals, {"AED": Decimal("120.50")})
            self.assertEqual(len(proof), 1)
            self.assertIn("payments.csv row 2", proof[0])
            for filename, content in fixtures.items():
                self.assertEqual((folder / filename).read_text(), content)
            with (folder / "payments.csv").open("a") as payments:
                payments.write("P1,INV1,2024-01-05,120.50,AED\n")
            with self.assertRaisesRegex(ValueError, "unique payment ID"):
                match_collections(folder)
