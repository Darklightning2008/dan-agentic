import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import dan_operations
import dan_ui


class OperationsTests(unittest.TestCase):
    def test_dispatch_saved_inputs_and_missing_file(self):
        with tempfile.TemporaryDirectory() as home:
            paths = [str(Path(home, name)) for name in ("orders.csv", "inventory.csv")]
            for path in paths:
                Path(path).touch()
            dan_operations.remember_inputs(home, "fulfillment", paths)
            dog = Mock(chat=None)
            with patch.object(dan_ui, "_HOME", home), patch.object(dan_ui.QInputDialog, "getItem",
                    return_value=("Reuse these files", True)):
                dan_ui.Dog._review_operations(dog, dan_operations.operation_request("Run operations for orders"))
            dog._review_order_objective.assert_called_once_with(paths, operations=True)
            Path(paths[0]).unlink()
            self.assertEqual(dan_operations.saved_inputs(home, "fulfillment"), [])

    def test_ambiguous_request_and_cancel(self):
        dog = Mock(chat=None)
        with patch.object(dan_ui.QInputDialog, "getItem", return_value=("", False)):
            dan_ui.Dog._review_operations(dog, dan_operations.operation_request("Start business operations"))
        dog._review_invoice_objective.assert_not_called()
        dog._review_order_objective.assert_not_called()
        self.assertEqual(dan_operations.operation_request("Run operations for invoices"), "receivables")
