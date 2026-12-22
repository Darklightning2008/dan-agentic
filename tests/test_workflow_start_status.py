from threading import Event
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from dan_ui import SimpleWorkflowComposerWindow
from dan_workflows import WorkflowRunner


class WorkflowStartTests(TestCase):
    def test_save_selects_review_for_trigger(self):
        for kind, method in (("manual_trigger", "_run"), ("file_trigger", "_toggle_enabled"),
                             ("schedule_trigger", "_toggle_enabled")):
            editor = Mock(trigger_node={"type": kind}, workflow={"enabled": False})
            SimpleWorkflowComposerWindow._save_and_start(editor)
            getattr(editor, method).assert_called_once()

    def test_current_step_visible_only_while_running(self):
        started, release = Event(), Event()
        def execute(*args, on_progress, **kwargs):
            on_progress({"label": "Check invoices", "status": "running"})
            started.set()
            release.wait(3)
            return {"status": "success"}
        from threading import Thread
        with TemporaryDirectory() as home, patch("dan_workflows.run_workflow", side_effect=execute):
            runner = WorkflowRunner(home, home)
            thread = Thread(target=runner._execute, args=({"id": "one", "name": "Billing"}, {}))
            thread.start()
            try:
                self.assertTrue(started.wait(2))
                self.assertIn("Check invoices", runner.active_tasks()[0])
            finally:
                release.set()
                thread.join()
            self.assertEqual(runner.active_tasks(), [])
