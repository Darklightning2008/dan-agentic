import tempfile
import unittest
from pathlib import Path

from operations.dan_scenarios import compare_stock_scenario


class ScenarioTests(unittest.TestCase):
    def test_compares_verified_allocations_without_editing_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            orders = Path(directory, "orders.csv")
            inventory = Path(directory, "inventory.csv")
            orders.write_text("order_id,sku,quantity\nA,X,8\nB,X,2\n")
            source = "sku,available\nX,5\n"
            inventory.write_text(source)
            result = compare_stock_scenario(orders, inventory, "X", 3)
            self.assertEqual((result["baseline_shortage"], result["scenario_shortage"]), (5, 2))
            self.assertEqual(inventory.read_text(), source)
            with self.assertRaisesRegex(ValueError, "make stock negative"):
                compare_stock_scenario(orders, inventory, "X", -6)
