import tempfile
import unittest
from unittest.mock import patch

import dan_workflows


class WorkflowEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _workflow_window(self, home, run_calls=None):
        from dan_ui import GraphWorkflowBuilderWindow

        run_calls = run_calls if run_calls is not None else []
        dog = type("Dog", (), {
            "on_reply": lambda *args: None,
            "workflow_runner": type("Runner", (), {
                "run": lambda _self, workflow, *args, **kwargs: run_calls.append(workflow)
            })(),
        })()
        home_patch = patch("dan_ui._HOME", home)
        home_patch.start()
        with patch("dan_ui._HOME", home), patch("dan_ui.load_conf", return_value={}), \
                patch("dan_ui.update_conf"):
            window = GraphWorkflowBuilderWindow(dog)
        window._test_home_patch = home_patch
        return window

    def test_new_workflow_reopen_edit_save_and_run_without_graph_or_ai(self):
        from PySide6.QtWidgets import QPlainTextEdit
        from dan_ui import QMessageBox

        with tempfile.TemporaryDirectory() as home:
            run_calls = []
            window = self._workflow_window(home, run_calls)
            try:
                self.assertEqual(window.views.currentWidget(), window.library_page)
                self.assertEqual(window.saved.count(), 0)
                window._create_new_workflow()
                window.name.setText("Friendly notification")
                window.add_type.setCurrentIndex(window.add_type.findData("notify"))
                window._add_step()
                self.assertEqual(window.steps.count(), 1)

                window.save_button.click()
                saved = dan_workflows.load_workflows(home)
                self.assertEqual(len(saved), 1)
                workflow_id = saved[0]["id"]
                self.assertEqual(saved[0]["nodes"][1]["config"]["message"], "Workflow completed.")

                window._create_new_workflow()
                window.views.setCurrentWidget(window.library_page)
                self.assertTrue(window._open_selected_workflow())
                self.assertEqual(window.workflow["id"], workflow_id)
                self.assertEqual(window.views.currentWidget(), window.editor_page)
                self.assertNotEqual(window.views.currentWidget(), window.graph_page)
                window.steps.setCurrentRow(0)
                message = window.step_panel.findChild(QPlainTextEdit)
                self.assertIsNotNone(message)
                message.setPlainText("The report is ready.")
                window._save()

                persisted = dan_workflows.load_workflows(home)
                self.assertEqual(len(persisted), 1)
                self.assertEqual(persisted[0]["id"], workflow_id)
                self.assertEqual(persisted[0]["nodes"][1]["config"]["message"],
                                 "The report is ready.")
                self.assertEqual(window._loaded_id, workflow_id)

                review = {}

                class FakeButton:
                    def setText(self, text):
                        pass

                class FakeMessageBox:
                    Question = QMessageBox.Question
                    Yes = QMessageBox.Yes
                    No = QMessageBox.No

                    def __init__(self, parent):
                        review["parent"] = parent is window
                    def setWindowTitle(self, text):
                        review["title"] = text
                    def setIcon(self, icon):
                        pass
                    def setText(self, text):
                        review["text"] = text
                    def setInformativeText(self, text):
                        pass
                    def setDetailedText(self, text):
                        review["details"] = text
                    def setStandardButtons(self, buttons):
                        pass
                    def button(self, which):
                        return FakeButton()
                    def setDefaultButton(self, which):
                        review["default"] = which
                    def setEscapeButton(self, which):
                        review["escape"] = which
                    def setWindowModality(self, modality):
                        review["modality"] = modality
                    def exec(self):
                        return self.Yes

                with patch("dan_ui.QMessageBox", FakeMessageBox):
                    window.run_button.click()

                self.assertEqual(len(run_calls), 1)
                self.assertEqual(run_calls[0]["id"], workflow_id)
                self.assertEqual(run_calls[0]["nodes"][1]["config"]["message"],
                                 "The report is ready.")
                self.assertIn("The report is ready.", review["details"])
                self.assertEqual(review["title"], "Review workflow run")
                self.assertEqual(review["default"], QMessageBox.No)
                self.assertEqual(review["escape"], QMessageBox.No)
                self.assertTrue(review["parent"])
                self.assertTrue(window.busy)
            finally:
                window.hide()
                window.deleteLater()
                self.app.processEvents()
                window._test_home_patch.stop()

    def test_cancelled_enabled_workflow_edit_keeps_saved_version_and_editor_changes(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QPlainTextEdit
        from dan_ui import QMessageBox

        trigger = dan_workflows.node_default("schedule_trigger", "schedule")
        trigger["config"] = {"interval_minutes": 60}
        notify = dan_workflows.node_default("notify", "notify")
        notify["config"] = {"message": "Approved message"}
        workflow = {
            "id": "enabled-edit",
            "name": "Enabled notification",
            "enabled": True,
            "nodes": [trigger, notify],
            "edges": [{"from": "schedule", "to": "notify", "port": "main"}],
        }
        with tempfile.TemporaryDirectory() as home:
            dan_workflows.save_workflows(home, [workflow])
            window = self._workflow_window(home)
            try:
                self.assertTrue(window._load(0))
                window.steps.setCurrentRow(0)
                window.step_panel.findChild(QPlainTextEdit).setPlainText("Unapproved change")
                prompt = {}

                class FakeButton:
                    def setText(self, text):
                        pass

                class FakeMessageBox:
                    Warning = QMessageBox.Warning
                    Yes = QMessageBox.Yes
                    No = QMessageBox.No
                    response = QMessageBox.No

                    def __init__(self, parent):
                        prompt["parent"] = parent is window
                    def setWindowTitle(self, text):
                        prompt["title"] = text
                    def setIcon(self, icon):
                        pass
                    def setText(self, text):
                        prompt["text"] = text
                    def setInformativeText(self, text):
                        pass
                    def setDetailedText(self, text):
                        prompt["details"] = text
                    def setStandardButtons(self, buttons):
                        pass
                    def button(self, which):
                        return FakeButton()
                    def setDefaultButton(self, which):
                        prompt["default"] = which
                    def setEscapeButton(self, which):
                        prompt["escape"] = which
                    def setWindowModality(self, modality):
                        prompt["modality"] = modality
                    def exec(self):
                        return self.response

                with patch("dan_ui.QMessageBox", FakeMessageBox):
                    self.assertFalse(window._save())

                persisted = dan_workflows.load_workflows(home)[0]
                self.assertTrue(persisted["enabled"])
                self.assertEqual(persisted["nodes"][1]["config"]["message"],
                                 "Approved message")
                self.assertEqual(window.workflow["nodes"][1]["config"]["message"],
                                 "Unapproved change")
                self.assertIn("enabled workflow", prompt["text"])
                self.assertIn("Unapproved change", prompt["details"])
                self.assertEqual(prompt["default"], QMessageBox.No)
                self.assertEqual(prompt["escape"], QMessageBox.No)
                self.assertEqual(prompt["modality"], Qt.WindowModal)
                self.assertTrue(prompt["parent"])

                FakeMessageBox.response = QMessageBox.Yes
                with patch("dan_ui.QMessageBox", FakeMessageBox):
                    self.assertTrue(window._save())
                persisted = dan_workflows.load_workflows(home)[0]
                self.assertTrue(persisted["enabled"])
                self.assertEqual(persisted["nodes"][1]["config"]["message"],
                                 "Unapproved change")
            finally:
                window.hide()
                window.deleteLater()
                self.app.processEvents()
                window._test_home_patch.stop()

    def test_failed_save_keeps_edits_and_saved_copy(self):
        from PySide6.QtWidgets import QPlainTextEdit

        trigger = dan_workflows.node_default("manual_trigger", "trigger")
        notify = dan_workflows.node_default("notify", "notify")
        notify["config"] = {"message": "Saved"}
        workflow = {
            "id": "save-failure",
            "name": "Save failure",
            "enabled": False,
            "nodes": [trigger, notify],
            "edges": [{"from": "trigger", "to": "notify", "port": "main"}],
        }
        with tempfile.TemporaryDirectory() as home:
            dan_workflows.save_workflows(home, [workflow])
            window = self._workflow_window(home)
            try:
                window._load(0)
                window.steps.setCurrentRow(0)
                window.step_panel.findChild(QPlainTextEdit).setPlainText("Unsaved")
                with patch("dan_workflows.save_workflows", side_effect=OSError("disk unavailable")):
                    self.assertFalse(window._save())
                self.assertEqual(window.workflow["nodes"][1]["config"]["message"], "Unsaved")
                self.assertEqual(dan_workflows.load_workflows(home)[0]["nodes"][1]["config"]["message"],
                                 "Saved")
            finally:
                window.hide()
                window.deleteLater()
                self.app.processEvents()
                window._test_home_patch.stop()

    def test_discard_prompt_cancel_keeps_current_workflow_when_switching(self):
        from dan_ui import QMessageBox

        first = dan_workflows.new_workflow("First")
        second = dan_workflows.new_workflow("Second")
        with tempfile.TemporaryDirectory() as home:
            dan_workflows.save_workflows(home, [first, second])
            window = self._workflow_window(home)
            try:
                self.assertTrue(window._load(0))
                window.name.setText("Unsaved first")

                class FakeButton:
                    def setText(self, text):
                        pass

                class FakeMessageBox:
                    Warning = QMessageBox.Warning
                    Yes = QMessageBox.Yes
                    No = QMessageBox.No

                    def __init__(self, parent):
                        self.parent = parent
                    def setWindowTitle(self, text):
                        pass
                    def setIcon(self, icon):
                        pass
                    def setText(self, text):
                        pass
                    def setStandardButtons(self, buttons):
                        pass
                    def button(self, which):
                        return FakeButton()
                    def setDefaultButton(self, which):
                        pass
                    def setEscapeButton(self, which):
                        pass
                    def setWindowModality(self, modality):
                        pass
                    def exec(self):
                        return self.No

                with patch("dan_ui.QMessageBox", FakeMessageBox):
                    self.assertFalse(window._load(1))

                self.assertEqual(window.workflow["id"], first["id"])
                self.assertEqual(window.workflow["name"], "Unsaved first")
                self.assertTrue(window._is_dirty())
            finally:
                window.hide()
                window.deleteLater()
                self.app.processEvents()
                window._test_home_patch.stop()

    def test_branched_workflow_keeps_graph_edges_and_disables_simple_add_step(self):
        trigger = dan_workflows.node_default("manual_trigger", "trigger")
        branch = dan_workflows.node_default("if", "branch")
        branch["config"] = {"left": "yes", "operator": "eq", "right": "yes"}
        yes = dan_workflows.node_default("notify", "yes")
        yes["config"] = {"message": "True"}
        no = dan_workflows.node_default("notify", "no")
        no["config"] = {"message": "False"}
        edges = [
            {"from": "trigger", "to": "branch", "port": "main"},
            {"from": "branch", "to": "yes", "port": "true"},
            {"from": "branch", "to": "no", "port": "false"},
        ]
        workflow = {
            "id": "branched",
            "name": "Branched",
            "enabled": False,
            "nodes": [trigger, branch, yes, no],
            "edges": edges,
        }
        with tempfile.TemporaryDirectory() as home:
            dan_workflows.save_workflows(home, [workflow])
            window = self._workflow_window(home)
            try:
                self.assertTrue(window._load(0))
                self.assertFalse(window.add_step_button.isEnabled())
                window.views.setCurrentWidget(window.graph_page)
                self.assertEqual(window.canvas._workflow["edges"], edges)
                window.views.setCurrentWidget(window.editor_page)
                self.assertEqual(window.workflow["edges"], edges)
            finally:
                window.hide()
                window.deleteLater()
                self.app.processEvents()
                window._test_home_patch.stop()

    def test_ai_draft_replacement_is_confirmed_and_preview_stays_disabled(self):
        from dan_ui import GraphWorkflowBuilderWindow

        with tempfile.TemporaryDirectory() as home:
            window = self._workflow_window(home)
            try:
                window._create_new_workflow()
                window.name.setText("Keep my work")
                draft = dan_workflows.new_workflow("AI draft")
                notify = dan_workflows.node_default("notify", "notify")
                notify["config"] = {"message": "Draft notification"}
                draft["nodes"].append(notify)
                draft["edges"].append({
                    "from": draft["nodes"][0]["id"], "to": "notify", "port": "main"
                })
                draft["enabled"] = True

                with patch.object(window, "_confirm_discard", return_value=False):
                    GraphWorkflowBuilderWindow._drafted(window, draft)
                self.assertEqual(window.workflow["name"], "Keep my work")

                with patch.object(window, "_confirm_discard", return_value=True):
                    GraphWorkflowBuilderWindow._drafted(window, draft)
                self.assertEqual(window.workflow["name"], "AI draft")
                self.assertFalse(window.workflow["enabled"])
                self.assertEqual(window.views.currentWidget(), window.editor_page)
            finally:
                window.hide()
                window.deleteLater()
                self.app.processEvents()
                window._test_home_patch.stop()


if __name__ == "__main__":
    unittest.main()
