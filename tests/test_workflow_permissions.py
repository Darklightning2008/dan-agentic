import tempfile
import unittest
from unittest.mock import Mock, patch

import dan_workflows as workflows


def workflow_with_tool(kind, config):
    graph = workflows.new_workflow()
    node = workflows.node_default(kind)
    node["config"] = config
    graph["edges"].append({"from": graph["nodes"][0]["id"], "to": node["id"], "port": "main"})
    graph["nodes"].append(node)
    return graph


class WorkflowPermissionTests(unittest.TestCase):
    def test_denied_browser_tool_does_not_launch_and_is_recorded(self):
        graph = workflow_with_tool("open_url", {"url": "https://example.com"})
        with tempfile.TemporaryDirectory() as home, patch.object(workflows.webbrowser, "open") as launch:
            with self.assertRaisesRegex(RuntimeError, "not permitted"):
                workflows.run_workflow(graph, home, Mock(), home=home, allowed_tools={"notify"})
            launch.assert_not_called()
            record, = workflows.execution_history(home, graph["id"])
            self.assertEqual(record["nodes"][-1]["status"], "failed")

    def test_allowed_browser_tool_launches(self):
        graph = workflow_with_tool("open_url", {"url": "https://example.com"})
        with patch.object(workflows.webbrowser, "open", return_value=True) as launch:
            result = workflows.run_workflow(graph, "", Mock(), allowed_tools={"open_url"})
            self.assertEqual(result["status"], "success")
            launch.assert_called_once_with("https://example.com")

    def test_resolved_folder_cannot_escape_desktop(self):
        graph = workflow_with_tool("create_folder", {"name": "{{trigger.name}}"})
        with tempfile.TemporaryDirectory() as home, patch.object(workflows.os, "makedirs") as create:
            with self.assertRaisesRegex(RuntimeError, "safe Windows folder name"):
                workflows.run_workflow(graph, home, Mock(), trigger_data={"name": "../other"})
            create.assert_not_called()

    def test_automatic_invoice_is_denied_before_read(self):
        graph = workflow_with_tool("invoice_summary", {"path": ""})
        graph["nodes"][0]["type"] = "schedule_trigger"
        with tempfile.TemporaryDirectory() as home, patch("dan_objectives.summarize_invoices") as read:
            from pathlib import Path

            graph["nodes"][1]["config"]["path"] = str(Path(home, "invoices.csv"))
            with self.assertRaisesRegex(RuntimeError, "reviewed manual run"):
                workflows.run_workflow(graph, home, Mock())
            read.assert_not_called()
