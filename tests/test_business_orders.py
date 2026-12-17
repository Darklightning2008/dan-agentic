import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import dan_business
import dan_workflows


class OrderAnalysisTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.orders = self.home / "orders.csv"
        self.inventory = self.home / "inventory.csv"
        self.orders.write_text("order_id,sku,quantity\nA,SKU1,4\nB,SKU1,5\nB,SKU2,2\n", encoding="utf-8")
        self.inventory.write_text("sku,available\nSKU1,6\n", encoding="utf-8")

    def test_csv_allocation_and_workflow_history(self):
        original = {path: path.read_bytes() for path in (self.orders, self.inventory)}
        result = dan_business.analyze_orders(self.orders, self.inventory)
        self.assertEqual((result["order_lines"], result["demand"], result["allocated"]), (3, 11, 6))
        self.assertEqual([row["shortage"] for row in result["shortages"]], [3, 2])
        self.assertEqual(result["shortages"][1]["reason"], "SKU missing from inventory")
        self.assertTrue(result["verified"])
        notify = Mock()
        run_id = dan_workflows.record_run_review(self.home, dan_business.ORDER_WORKFLOW_ID, "orders", True)
        execution = dan_workflows.run_workflow(dan_business.order_plan(self.orders, self.inventory),
                                               self.home, notify, home=self.home, run_id=run_id)
        notify.assert_called_once_with(result["message"])
        self.assertEqual(execution["status"], "success")
        self.assertEqual([entry["run_id"] for entry in dan_workflows.workflow_audit(self.home)], [run_id] * 2)
        self.assertEqual({path: path.read_bytes() for path in original}, original)

    def test_excel_orders_and_inventory(self):
        from openpyxl import Workbook

        for filename, rows in (
            ("orders.xlsx", [("order_id", "sku", "quantity"), ("A", "001", 9)]),
            ("inventory.xlsx", [("sku", "available"), ("001", 5)]),
        ):
            workbook = Workbook()
            for row in rows:
                workbook.active.append(row)
            workbook.save(self.home / filename)
            workbook.close()
        orders = self.home / "orders.xlsx"
        inventory = self.home / "inventory.xlsx"
        original = (orders.read_bytes(), inventory.read_bytes())
        result = dan_business.analyze_orders(orders, inventory)
        self.assertEqual(result["shortages"][0]["sku"], "001")
        self.assertEqual(result["shortages"][0]["shortage"], 4)
        self.assertEqual((orders.read_bytes(), inventory.read_bytes()), original)

    def test_rejects_duplicate_inventory_and_fractional_orders(self):
        self.inventory.write_text("sku,available\nSKU1,6\nSKU1,1\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "repeats a SKU"):
            dan_business.analyze_orders(self.orders, self.inventory)
        self.inventory.write_text("sku,available\nSKU1,6\n", encoding="utf-8")
        self.orders.write_text("order_id,sku,quantity\nA,SKU1,1.5\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "whole number"):
            dan_business.analyze_orders(self.orders, self.inventory)

    def test_recognizes_renamed_quantity_without_prompting(self):
        self.orders.write_text("order_id,sku,ordered quantity\nA,SKU1,9\n", encoding="utf-8")
        ask = Mock()
        result = dan_business.analyze_orders(self.orders, self.inventory, resolve_column=ask)
        ask.assert_not_called()
        self.assertEqual((result["demand"], result["allocated"], result["shortages"][0]["shortage"]), (9, 6, 3))
        self.assertIn("Orders column 3 mapped to quantity (recognized)", result["message"])

    def test_ambiguous_mapping_continues_without_reopening_completed_inventory(self):
        self.orders.write_text("order_id,sku,qty,order_qty\nA,SKU1,8,10\n", encoding="utf-8")

        def choose(label, key, options):
            self.assertEqual((label, key, options), ("Orders", "quantity", [(2, "qty"), (3, "order_qty")]))
            # Simulate inventory becoming unavailable after its completed read.
            self.inventory.unlink()
            return 3

        messages = []
        graph = dan_business.order_plan(self.orders, self.inventory)
        execution = dan_workflows.run_workflow(graph, self.home, messages.append, column_resolver=choose)
        self.assertEqual(execution["status"], "success")
        self.assertIn("4 units short", messages[0])
        self.assertIn("Orders column 4 mapped to quantity (confirmed)", messages[0])

    def test_ambiguous_headers_require_input_and_unverified_output_is_withheld(self):
        self.orders.write_text("order_id,sku,qty,order_qty\nA,SKU1,8,10\n", encoding="utf-8")
        notify = Mock()
        graph = dan_business.order_plan(self.orders, self.inventory)
        with self.assertRaisesRegex(RuntimeError, "choose which header"):
            dan_workflows.run_workflow(graph, self.home, notify)

        verify = dan_business.verify_allocation

        def corrupt_total(initial, rows, demand, allocated, shortages, check_cancelled):
            return verify(initial, rows, demand, allocated + 1, shortages, check_cancelled)

        with patch.object(dan_business, "verify_allocation", side_effect=corrupt_total):
            with self.assertRaisesRegex(RuntimeError, "verification failed"):
                dan_workflows.run_workflow(graph, self.home, notify, column_resolver=lambda *_: 3)
        notify.assert_not_called()

    def test_mapping_prompt_resumes_or_cancels_worker(self):
        import dan_ui

        choices = [(2, "qty"), (3, "order_qty")]
        dog = Mock()
        dog.workflow_runtime_signals.column_mapping.emit.side_effect = (
            lambda request: dan_ui.Dog._ask_order_column(dog, request))
        with patch.object(dan_ui.QInputDialog, "getItem", return_value=("Column 4 — order_qty", True)):
            selected = dan_ui.Dog._resolve_order_column(dog, "Orders", "quantity", choices, threading.Event())
        self.assertEqual(selected, 3)
        with patch.object(dan_ui.QInputDialog, "getItem", return_value=("Select a column", False)):
            with self.assertRaises(dan_workflows.WorkflowCancelled):
                dan_ui.Dog._resolve_order_column(dog, "Orders", "quantity", choices, threading.Event())

    def test_approval_and_decline_use_real_audit(self):
        import dan_ui

        for approved in (False, True):
            dog = Mock(chat=None, invoice_progress_dialog=None)
            with patch.object(dan_ui, "_HOME", self.home), patch.object(dan_ui, "QFileDialog") as picker, \
                    patch.object(dan_ui, "QMessageBox") as box, patch.object(dan_ui, "QCheckBox") as checkbox:
                picker.getOpenFileName.side_effect = [(str(self.orders), ""), (str(self.inventory), "")]
                box.return_value.exec.return_value = box.Yes if approved else box.Cancel
                checkbox.return_value.isChecked.return_value = approved
                dan_ui.Dog._review_order_objective(dog)
            event = dan_workflows.workflow_audit(self.home)[0]
            self.assertEqual(event["status"], "approved" if approved else "declined")
            self.assertEqual(event["action"], "orders_specialist" if approved else "orders")
            if approved:
                self.assertEqual(dog._start_invoice_workflow.call_args.args[-1], event["run_id"])
            else:
                dog._start_invoice_workflow.assert_not_called()

    def test_verified_handoff_uses_real_specialist_with_stubbed_provider(self):
        graph = dan_business.order_plan(self.orders, self.inventory, include_specialist=True)
        run_id = dan_workflows.record_run_review(self.home, graph["id"], "orders_specialist", True)
        response = {
            "management_summary": "Review stock with the warehouse and prioritize affected orders.",
            "drafts": [{"reference": "C1", "subject": "An update on your order",
                        "body": "We identified a stock shortage and are reviewing available options."}],
        }
        messages = []
        source = [path.read_bytes() for path in (self.orders, self.inventory)]
        with patch("dan_ai.llm_cfg", return_value={"ollama_enabled": True}), \
                patch("dan_ai.ai_complete", return_value=json.dumps(response)) as provider:
            result = dan_workflows.run_workflow(
                graph, self.home, messages.append, home=self.home, run_id=run_id,
                allowed_tools={"order_shortages", "notify", "order_specialist"})
        self.assertEqual(result["status"], "success")
        self.assertEqual([node["node_id"] for node in result["nodes"]],
                         ["start", "allocate", "report", "specialist", "deliver"])
        provider.assert_called_once()
        prompt = provider.call_args.args[1][0]["content"]
        self.assertIn('"shortage_units": 5', prompt)
        self.assertIn('"reference": "C1"', prompt)
        self.assertNotIn("SKU1", prompt)
        self.assertNotIn(str(self.orders), prompt)
        self.assertFalse(provider.call_args.kwargs["web"])
        self.assertIn("Shortage: 5 across 1 orders", messages[-1])
        self.assertIn("Order B", messages[-1])
        self.assertIn("SKU1: 3 units short", messages[-1])
        self.assertEqual(source, [path.read_bytes() for path in (self.orders, self.inventory)])

    def test_specialist_requires_opt_in_and_rejects_invalid_reference(self):
        graph = dan_business.order_plan(self.orders, self.inventory, include_specialist=True)
        notify = Mock()
        with patch("dan_agents.run_agent") as agent:
            with self.assertRaisesRegex(RuntimeError, "requires explicit approval"):
                dan_workflows.run_workflow(graph, self.home, notify)
            agent.assert_not_called()
            notify.assert_called_once()
            notify.reset_mock()
            agent.return_value = json.dumps({
                "management_summary": "Review stock.",
                "drafts": [{"reference": "C9", "subject": "An update", "body": "We are reviewing the shortage."}],
            })
            with self.assertRaisesRegex(RuntimeError, "unknown or duplicate"):
                dan_workflows.run_workflow(graph, self.home, notify,
                                           allowed_tools={"order_shortages", "notify", "order_specialist"})
            notify.assert_called_once()
            self.assertIn("5 units short", notify.call_args.args[0])

    def test_failed_verification_blocks_specialist_even_with_opt_in(self):
        graph = dan_business.order_plan(self.orders, self.inventory, include_specialist=True)
        notify = Mock()
        with patch("dan_agents.run_agent") as agent, patch.object(
                dan_business, "verify_allocation", side_effect=RuntimeError("Verification failed")):
            with self.assertRaisesRegex(RuntimeError, "Verification failed"):
                dan_workflows.run_workflow(graph, self.home, notify,
                                           allowed_tools={"order_shortages", "notify", "order_specialist"})
        agent.assert_not_called()
        notify.assert_not_called()
