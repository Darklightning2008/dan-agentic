import tempfile
import unittest
from pathlib import Path
from operations.dan_discovery import suggest_files


class DiscoveryTests(unittest.TestCase):
    def test_only_names_are_examined(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            for name in ("Cash Ledger.csv", "Invoices.xlsx", "notes.txt", "Cash Ledger.xlsx"):
                (root / name).touch()
            result = suggest_files(root)
            self.assertEqual(result["ledger"], [root / "Cash Ledger.csv", root / "Cash Ledger.xlsx"])
            self.assertEqual(result["invoices"], [root / "Invoices.xlsx"])
            self.assertEqual(suggest_files(root, lambda: True), {"ledger": [], "invoices": []})

    def test_depth_and_time_limits(self):
        with tempfile.TemporaryDirectory() as home:
            root = Path(home)
            deeper = root / "nested"
            deeper.mkdir()
            (deeper / "Invoices.csv").touch()
            (root / "Ledger.csv").touch()
            self.assertEqual(suggest_files(root, max_depth=0)["invoices"], [])
            self.assertEqual(suggest_files(root, seconds=0), {"ledger": [], "invoices": []})
