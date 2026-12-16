import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import dan_workflows


def trigger_workflow(nodes=None, edges=None, name="Branch test"):
    trigger = dan_workflows.node_default("manual_trigger", "trigger")
    return {
        "id": "workflow-test",
        "name": name,
        "enabled": False,
        "nodes": [trigger] + (nodes or []),
        "edges": edges or [],
    }


class WorkflowValidationTests(unittest.TestCase):
    def test_manual_if_branch_runs_only_selected_branch(self):
        set_node = dan_workflows.node_default("set_data", "set1")
        set_node["config"] = {"fields": {"selected": "yes"}}
        if_node = dan_workflows.node_default("if", "if1")
        if_node["config"] = {"left": "{{set1.selected}}", "operator": "eq", "right": "yes"}
        yes_node = dan_workflows.node_default("notify", "yes")
        yes_node["config"] = {"message": "true branch"}
        no_node = dan_workflows.node_default("notify", "no")
        no_node["config"] = {"message": "false branch"}
        workflow = trigger_workflow(
            [set_node, if_node, yes_node, no_node],
            [
                {"from": "trigger", "to": "set1", "port": "main"},
                {"from": "set1", "to": "if1", "port": "main"},
                {"from": "if1", "to": "yes", "port": "true"},
                {"from": "if1", "to": "no", "port": "false"},
            ],
        )
        notifications = []
        with tempfile.TemporaryDirectory() as home:
            execution = dan_workflows.run_workflow(
                workflow, tempfile.gettempdir(), notifications.append, home=home
            )
        self.assertEqual(notifications, ["true branch"])
        yes_entries = [node for node in execution["nodes"] if node["node_id"] == "yes"]
        no_entries = [node for node in execution["nodes"] if node["node_id"] == "no"]
        self.assertEqual(len(yes_entries), 1)
        self.assertEqual(no_entries, [])

    def test_cycle_disconnected_invalid_port_and_trigger_only(self):
        trigger = dan_workflows.node_default("manual_trigger", "trigger")
        action = dan_workflows.node_default("notify", "notify")
        action["config"] = {"message": "hello"}
        cyclic = {"id": "cycle", "name": "Cycle", "enabled": False,
                   "nodes": [trigger, action],
                   "edges": [{"from": "trigger", "to": "notify", "port": "main"},
                             {"from": "notify", "to": "trigger", "port": "main"}]}
        with self.assertRaises(ValueError):
            dan_workflows.validate_workflow(cyclic)

        disconnected = {"id": "disconnected", "name": "Disconnected", "enabled": False,
                        "nodes": [trigger, action],
                        "edges": []}
        with self.assertRaises(ValueError):
            dan_workflows.validate_workflow(disconnected)

        if_node = dan_workflows.node_default("if", "if1")
        if_node["config"] = {"left": "a", "operator": "eq", "right": "a"}
        bad_port = trigger_workflow(
            [if_node, action],
            [{"from": "trigger", "to": "if1", "port": "main"},
             {"from": "if1", "to": "notify", "port": "main"}],
        )
        with self.assertRaises(ValueError):
            dan_workflows.validate_workflow(bad_port)

        trigger_only = trigger_workflow([])
        checked = dan_workflows.validate_workflow(trigger_only)
        self.assertEqual(len(checked["nodes"]), 1)

    def test_failed_history_write_preserves_execution_error(self):
        action = dan_workflows.node_default("open_url", "open")
        action["config"] = {"url": "https://example.com"}
        workflow = trigger_workflow(
            [action], [{"from": "trigger", "to": "open", "port": "main"}], "Failure"
        )
        with tempfile.TemporaryDirectory() as home:
            with patch("dan_workflows._atomic_json", side_effect=OSError("disk full")):
                with patch("dan_workflows.webbrowser.open", return_value=False):
                    with self.assertRaisesRegex(RuntimeError, "browser did not accept"):
                        dan_workflows.run_workflow(
                            workflow, tempfile.gettempdir(), lambda message: None,
                            home=home,
                        )

    def test_concurrent_history_writes_keep_all_records(self):
        action = dan_workflows.node_default("notify", "notify")
        action["config"] = {"message": "hello"}
        workflow = trigger_workflow(
            [action], [{"from": "trigger", "to": "notify", "port": "main"}], "Concurrent"
        )
        with tempfile.TemporaryDirectory() as home:
            threads = [threading.Thread(
                target=dan_workflows.run_workflow,
                args=(workflow, tempfile.gettempdir(), lambda message: None),
                kwargs={"home": home},
            ) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            history = dan_workflows.execution_history(home, workflow["id"], 100)
        self.assertEqual(len(history), 8)

    def test_browser_failure_is_not_reported_as_success(self):
        action = dan_workflows.node_default("open_url", "open")
        action["config"] = {"url": "https://example.com"}
        workflow = trigger_workflow(
            [action], [{"from": "trigger", "to": "open", "port": "main"}], "Browser"
        )
        with tempfile.TemporaryDirectory() as home:
            with patch("dan_workflows.webbrowser.open", return_value=False):
                with self.assertRaisesRegex(RuntimeError, "browser did not accept"):
                    dan_workflows.run_workflow(
                        workflow, tempfile.gettempdir(), lambda message: None, home=home
                    )

    def test_success_then_failure_of_same_workflow_reaches_history(self):
        action = dan_workflows.node_default("open_url", "open")
        action["config"] = {"url": "https://example.com"}
        workflow = trigger_workflow(
            [action], [{"from": "trigger", "to": "open", "port": "main"}], "Repeated"
        )
        with tempfile.TemporaryDirectory() as home:
            with patch("dan_workflows.webbrowser.open", return_value=True):
                success = dan_workflows.run_workflow(
                    workflow, tempfile.gettempdir(), lambda message: None, home=home
                )
            with patch("dan_workflows.webbrowser.open", return_value=False):
                with self.assertRaisesRegex(RuntimeError, "browser did not accept"):
                    dan_workflows.run_workflow(
                        workflow, tempfile.gettempdir(), lambda message: None, home=home
                    )
            history = dan_workflows.execution_history(home, workflow["id"], 10)
        self.assertEqual(success["status"], "success")
        self.assertEqual([item["status"] for item in history[:2]], ["failed", "success"])

    def test_duplicate_save_names_are_rejected(self):
        workflow_a = trigger_workflow([], name="Duplicate")
        workflow_b = trigger_workflow([], name="DUPLICATE")
        with tempfile.TemporaryDirectory() as home:
            dan_workflows.save_workflows(home, [workflow_a])
            with self.assertRaises(ValueError):
                dan_workflows.save_workflows(home, [workflow_a, workflow_b])
            loaded = dan_workflows.load_workflows(home)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["name"], "Duplicate")

    def test_ollama_only_valid_draft_is_disabled(self):
        draft = trigger_workflow([], name="Ollama draft")
        with patch("dan_ai.llm_cfg", return_value={
            "openrouter_key": "", "gemini_key": "", "ollama_enabled": True,
            "ollama_url": "http://localhost:11434", "ollama_model": "qwen2.5-coder:3b",
            "order": ["ollama"],
        }), patch("dan_ai.ai_complete", return_value=__import__("json").dumps(draft)):
            checked = dan_workflows.generate_workflow("Make a manual workflow")
        self.assertFalse(checked["enabled"])


if __name__ == "__main__":
    unittest.main()
