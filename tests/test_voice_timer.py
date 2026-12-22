import unittest
from unittest.mock import patch
from dan_workflows import generate_simple_workflow, run_workflow
from tempfile import TemporaryDirectory


class VoiceTimerTests(unittest.TestCase):
    def test_laptop_transcript_keeps_requested_duration_and_executes(self):
        text = ("to create a manual or a flow called laptop voice test. "
                "Wait 45 seconds, then notify me that the voice test is complete.")
        with patch("dan_ai.ai_complete", side_effect=AssertionError("unexpected provider call")):
            workflow = generate_simple_workflow(text)
        self.assertEqual(workflow["name"], "laptop voice test")
        self.assertEqual(workflow["nodes"][1]["config"]["seconds"], 45)
        notices = []
        with TemporaryDirectory() as home, patch("dan_workflows.time.sleep"):
            run_workflow(workflow, home, notices.append)
        self.assertEqual(notices, ["the voice test is complete"])

    def test_editor_draft_save_run_and_history(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from unittest.mock import Mock
        from PySide6.QtWidgets import QApplication, QMessageBox
        import dan_ui
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as home, patch.object(dan_ui, "_HOME", home):
            dog = Mock()
            editor = dan_ui.SimpleWorkflowComposerWindow(dog)
            editor._drafted(generate_simple_workflow("Wait 45 seconds, then notify me that done."))
            self.assertIn("45", editor.steps.item(0).text())
            self.assertTrue(editor.enable_button.isHidden())
            self.assertTrue(editor.history.isHidden())
            with patch.object(QMessageBox, "exec", return_value=QMessageBox.Yes):
                editor._save_and_start()
            graph = dog.workflow_runner.run.call_args.args[0]
            self.assertEqual(graph["nodes"][1]["config"]["seconds"], 45)
            self.assertEqual(dan_ui.dan_workflows.load_workflows(home)[0]["id"], graph["id"])
            editor._execution_finished({"status": "success"})
            self.assertIn("success", editor.status.text())
            self.assertTrue(editor.save_button.isEnabled())
            editor.deleteLater()
