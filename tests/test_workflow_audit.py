import tempfile
import unittest
from unittest.mock import patch

import dan_workflows as workflows


class WorkflowAuditTests(unittest.TestCase):
    def test_failed_run_matches_approval_and_keeps_sensitive_details_out_of_audit(self):
        graph = workflows.new_workflow()
        action = workflows.node_default("notify")
        action["config"] = {"message": "private fixture"}
        graph["edges"].append({"from": graph["nodes"][0]["id"], "to": action["id"], "port": "main"})
        graph["nodes"].append(action)
        with tempfile.TemporaryDirectory() as home:
            results = []
            runner = workflows.WorkflowRunner(home, home, on_result=results.append)
            runner.run(graph).join(5)
            run_id = workflows.record_run_review(home, graph["id"], "run", True)
            with patch.object(runner, "notify", side_effect=RuntimeError("private fixture")):
                worker = runner.run(graph, {"private": "fixture"}, run_id=run_id)
                worker.join(5)
                self.assertFalse(worker.is_alive())
            failed = results[-1]
            self.assertEqual((failed["id"], failed["status"]), (run_id, "failed"))
            self.assertEqual(workflows.execution_history(home)[0]["id"], run_id)
            outcome, review, prior = workflows.workflow_audit(home)
            self.assertEqual(prior["status"], "success")
            self.assertEqual((review["run_id"], review["status"]), (run_id, "approved"))
            self.assertEqual((outcome["run_id"], outcome["status"]), (run_id, "failed"))
            self.assertNotIn("private", str(outcome))

    def test_unwritable_review_log_reports_failure(self):
        with tempfile.TemporaryDirectory() as home, patch.object(
                workflows, "_atomic_json", side_effect=OSError("write failed")):
            with self.assertRaisesRegex(OSError, "audit log"):
                workflows.record_run_review(home, "demo", "retry", True)

    def test_explanation_uses_only_correlated_approval_and_persisted_source(self):
        from operations.dan_run_evidence import explain_run

        graph = workflows.new_workflow()
        with tempfile.TemporaryDirectory() as home:
            runner = workflows.WorkflowRunner(home, home)
            run_id = workflows.record_run_review(home, graph["id"], "run", True)
            runner.run(graph, run_id=run_id).join(5)
            run = workflows.execution_history(home)[0]
            self.assertEqual(run["run_source"], "manual")
            workflows.record_run_review(home, graph["id"], "retry", False)
            result = explain_run(run, workflows.workflow_audit(home))
            self.assertIn("Execution source: manual", result)
            self.assertIn("Review: run was approved.", result)
            self.assertNotIn("declined", result)
