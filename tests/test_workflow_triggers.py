import os
import json
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import dan_workflows


def schedule_workflow(home, enabled=True, workflow_id="schedule-test"):
    trigger = dan_workflows.node_default("schedule_trigger", "schedule")
    trigger["config"] = {"interval_minutes": 1}
    action = dan_workflows.node_default("notify", "notify")
    action["config"] = {"message": "scheduled"}
    workflow = {
        "id": workflow_id,
        "name": "Scheduled",
        "enabled": enabled,
        "nodes": [trigger, action],
        "edges": [{"from": "schedule", "to": "notify", "port": "main"}],
    }
    dan_workflows.save_workflows(home, [workflow])
    return workflow


def file_workflow(home, folder, workflow_id="file-test", event="created"):
    trigger = dan_workflows.node_default("file_trigger", "file")
    trigger["config"] = {"path": folder, "pattern": "*.txt", "event": event}
    action = dan_workflows.node_default("notify", "notify")
    action["config"] = {"message": "{{trigger.file}}"}
    workflow = {
        "id": workflow_id,
        "name": "Watched",
        "enabled": True,
        "nodes": [trigger, action],
        "edges": [{"from": "file", "to": "notify", "port": "main"}],
    }
    dan_workflows.save_workflows(home, [workflow])
    return workflow


class TriggerRunnerTests(unittest.TestCase):
    def test_schedule_initializes_and_runs_only_when_due(self):
        with tempfile.TemporaryDirectory() as home:
            schedule_workflow(home)
            runner = dan_workflows.WorkflowRunner(home, tempfile.gettempdir())
            with patch("dan_workflows.time.time", return_value=100.0):
                runner._poll_triggers()
            state_path = dan_workflows._paths(home)["triggers"]
            import json
            with open(state_path, encoding="utf-8") as source:
                state = json.load(source)
            self.assertEqual(state["schedule-test:schedule"], 160.0)

            with patch.object(runner, "run") as run, patch("dan_workflows.time.time", return_value=159.0):
                runner._poll_triggers()
                run.assert_not_called()
            with patch.object(runner, "run") as run, patch("dan_workflows.time.time", return_value=160.0):
                runner._poll_triggers()
                run.assert_called_once()

    def test_daily_schedule_waits_until_local_time_and_survives_restart(self):
        trigger = dan_workflows.node_default("schedule_trigger", "schedule")
        trigger["config"] = {"schedule_type": "daily", "time": "23:15"}
        first = dan_workflows.node_default("notify", "first")
        first["config"] = {"message": "23:15"}
        wait = dan_workflows.node_default("wait", "wait")
        wait["config"] = {"seconds": 900}
        second = dan_workflows.node_default("notify", "second")
        second["config"] = {"message": "23:30"}
        workflow = {
            "id": "daily-test",
            "name": "Daily local workflow",
            "enabled": True,
            "nodes": [trigger, first, wait, second],
            "edges": [
                {"from": "schedule", "to": "first", "port": "main"},
                {"from": "first", "to": "wait", "port": "main"},
                {"from": "wait", "to": "second", "port": "main"},
            ],
        }
        disposable_home = tempfile.TemporaryDirectory()
        self.addCleanup(disposable_home.cleanup)
        home = disposable_home.name
        dan_workflows.save_workflows(home, [workflow])

        start = datetime.now().astimezone().replace(hour=23, minute=14, second=0, microsecond=0)
        fake_now = [start.timestamp()]
        notifications = []
        results = []
        runner = dan_workflows.WorkflowRunner(
            home, tempfile.gettempdir(), on_result=results.append,
            notify=lambda message: notifications.append(
                (message, datetime.fromtimestamp(fake_now[0]).astimezone().strftime("%H:%M"))
            ),
        )
        with patch("dan_workflows.time.time", side_effect=lambda: fake_now[0]), patch(
            "dan_workflows.time.sleep", side_effect=lambda seconds: fake_now.__setitem__(0, fake_now[0] + seconds)
        ):
            runner._poll_triggers()
            fake_now[0] += 60

            def execute_sync(checked, trigger_data=None, automatic=False):
                runner._execute(checked, trigger_data or {}, "automatic" if automatic else "manual")

            with patch.object(runner, "run", side_effect=execute_sync):
                runner._poll_triggers()

                restarted = dan_workflows.WorkflowRunner(
                    home, tempfile.gettempdir(), on_result=results.append, notify=runner.notify,
                )
                restarted._poll_triggers()

                self.assertEqual(notifications, [("23:15", "23:15"), ("23:30", "23:30")])
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0]["status"], "success")

                with patch.object(restarted, "run", side_effect=execute_sync):
                    fake_now[0] = (start + timedelta(days=1, minutes=1)).timestamp()
                    restarted._poll_triggers()
                    fake_now[0] += 60
                    restarted._poll_triggers()
                    restarted._poll_triggers()

        self.assertEqual(len(results), 2)
        self.assertEqual(notifications[2:], [("23:15", "23:15"), ("23:30", "23:30")])

    def test_daily_schedule_config_and_900_second_wait_validation(self):
        schedule = dan_workflows.node_default("schedule_trigger", "schedule")
        schedule["config"] = {"schedule_type": "daily", "time": "23:15"}
        checked = dan_workflows.validate_workflow({
            "id": "daily-validate", "name": "Daily", "enabled": False,
            "nodes": [schedule], "edges": [],
        })
        self.assertEqual(checked["nodes"][0]["config"], {"schedule_type": "daily", "time": "23:15"})
        self.assertEqual(dan_workflows.node_description(checked["nodes"][0]), "Daily at 23:15 local time")

        interval = dan_workflows.node_default("schedule_trigger", "interval")
        interval["config"] = {"interval_minutes": 60}
        legacy = dan_workflows.validate_workflow({
            "id": "interval-validate", "name": "Interval", "enabled": False,
            "nodes": [interval], "edges": [],
        })
        self.assertEqual(legacy["nodes"][0]["config"], {"interval_minutes": 60})

        wait = dan_workflows.node_default("wait", "wait")
        wait["config"] = {"seconds": 900}
        graph = {
            "id": "wait-validate", "name": "Wait", "enabled": False,
            "nodes": [dan_workflows.node_default("manual_trigger", "trigger"), wait],
            "edges": [{"from": "trigger", "to": "wait", "port": "main"}],
        }
        self.assertEqual(dan_workflows.validate_workflow(graph)["nodes"][1]["config"]["seconds"], 900)
        graph["nodes"][1]["config"]["seconds"] = 901
        with self.assertRaisesRegex(ValueError, "1 and 900"):
            dan_workflows.validate_workflow(graph)

    def test_ai_draft_accepts_supported_daily_and_wait_limits_only(self):
        trigger = dan_workflows.node_default("schedule_trigger", "schedule")
        trigger["config"] = {"schedule_type": "daily", "time": "23:15"}
        wait = dan_workflows.node_default("wait", "wait")
        wait["config"] = {"seconds": 900}
        draft = {
            "id": "ai-daily",
            "name": "Daily with wait",
            "enabled": True,
            "nodes": [trigger, wait],
            "edges": [{"from": "schedule", "to": "wait", "port": "main"}],
        }
        config = {
            "openrouter_key": "stub", "gemini_key": "",
            "ollama_enabled": False, "order": ["openrouter"],
        }
        with patch("dan_ai.llm_cfg", return_value=config), patch(
            "dan_ai.ai_complete", return_value=json.dumps(draft)
        ):
            checked = dan_workflows.generate_workflow("Run daily and wait")
        self.assertFalse(checked["enabled"])
        self.assertEqual(checked["nodes"][0]["config"]["time"], "23:15")
        self.assertEqual(checked["nodes"][1]["config"]["seconds"], 900)

        draft["nodes"][0]["config"]["time"] = "24:00"
        with patch("dan_ai.llm_cfg", return_value=config), patch(
            "dan_ai.ai_complete", return_value=json.dumps(draft)
        ):
            with self.assertRaisesRegex(ValueError, "HH:MM"):
                dan_workflows.generate_workflow("Run at an invalid time")

    def test_schedule_editor_supports_daily_and_preserves_interval_choice(self):
        from dan_ui import GraphWorkflowBuilderWindow

        trigger = dan_workflows.node_default("schedule_trigger", "schedule")
        daily = {"schedule_type": "daily", "time": "23:15"}
        editor = type("Editor", (), {})()
        editor._get_item = lambda *args: ("Daily at a local time", True)
        editor._get_text = lambda *args: ("23:15", True)
        result = GraphWorkflowBuilderWindow._configure(editor, {**trigger, "config": daily})
        self.assertEqual(result, daily)

        editor._get_item = lambda *args: ("Every N minutes", True)
        editor._get_int = lambda *args: (60, True)
        result = GraphWorkflowBuilderWindow._configure(
            editor, {**trigger, "config": {"interval_minutes": 60}}
        )
        self.assertEqual(result, {"interval_minutes": 60})

    def test_workflow_editor_prompt_is_owned_window_modal_and_focused(self):
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QDialogButtonBox, QPlainTextEdit
        from dan_ui import GraphWorkflowBuilderWindow

        app = QApplication.instance() or QApplication([])
        observed = {}
        with tempfile.TemporaryDirectory() as home:
            dog = type("Dog", (), {"on_reply": lambda *args: None})()
            with patch("dan_ui._HOME", home), patch("dan_ui.load_conf", return_value={}), \
                    patch("dan_ui.update_conf"):
                editor = GraphWorkflowBuilderWindow(dog)
                self.assertFalse(editor.windowFlags() & Qt.WindowStaysOnTopHint)

                def accept_prompt():
                    dialog = QApplication.activeModalWidget()
                    observed["title"] = dialog.windowTitle()
                    observed["parent"] = dialog.parentWidget() is editor
                    observed["modality"] = dialog.windowModality()
                    focus = dialog.focusWidget()
                    observed["focus"] = isinstance(focus, QPlainTextEdit)
                    if focus:
                        QTest.keyClicks(focus, "typed prompt")
                    dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()

                with patch.object(editor, "_get_item",
                                  return_value=("General workflow agent", True)), patch(
                    "dan_ui.dan_agents.load_agents", return_value=[]
                ):
                    QTimer.singleShot(0, accept_prompt)
                    result = editor._configure(
                        dan_workflows.node_default("ai_agent", "ai"))
                self.assertEqual(result["prompt"], "typed prompt")

                QTimer.singleShot(
                    0, lambda: QTest.keyClick(QApplication.activeModalWidget(), Qt.Key_Escape))
                _, accepted = editor._get_multiline_text(
                    "AI agent node", "Task prompt:", "")
                self.assertFalse(accepted)

                def cancel_prompt():
                    dialog = QApplication.activeModalWidget()
                    dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Cancel).click()

                QTimer.singleShot(0, cancel_prompt)
                _, accepted = editor._get_multiline_text(
                    "AI agent node", "Task prompt:", "")
                self.assertFalse(accepted)
                editor.close()

        self.assertEqual(observed["title"], "AI agent node")
        self.assertTrue(observed["parent"])
        self.assertEqual(observed["modality"], Qt.WindowModal)
        self.assertTrue(observed["focus"])
        app.processEvents()

    def test_workflow_enablement_still_requires_explicit_confirmation(self):
        from PySide6.QtCore import Qt
        from dan_ui import GraphWorkflowBuilderWindow, QMessageBox

        trigger = dan_workflows.node_default("schedule_trigger", "schedule")
        trigger["config"] = {"schedule_type": "daily", "time": "23:15"}
        dummy = type("Editor", (), {})()
        dummy.workflow = {
            "enabled": False,
            "nodes": [trigger],
        }
        dummy.name = type("Name", (), {"text": lambda self: "Daily workflow"})()
        dummy.status = type("Status", (), {"setText": lambda self, text: None})()
        dummy._save = lambda: True
        dummy._render = lambda: None
        dialog_state = {}

        class FakeButton:
            def setText(self, text):
                pass

        class FakeMessageBox:
            Warning = QMessageBox.Warning
            Yes = QMessageBox.Yes
            No = QMessageBox.No
            def __init__(self, parent):
                dialog_state["shown"] = True
            def setWindowTitle(self, text):
                pass
            def setIcon(self, icon):
                pass
            def setText(self, text):
                dialog_state["text"] = text
            def setInformativeText(self, text):
                dialog_state["info"] = text
            def setDetailedText(self, text):
                pass
            def setStandardButtons(self, buttons):
                pass
            def button(self, which):
                return FakeButton()
            def setDefaultButton(self, which):
                pass
            def setEscapeButton(self, which):
                dialog_state["escape_button"] = which
            def setWindowModality(self, modality):
                dialog_state["modality"] = modality
            def exec(self):
                dialog_state["enabled_when_prompted"] = dummy.workflow["enabled"]
                return self.Yes

        with patch("dan_ui.QMessageBox", FakeMessageBox):
            GraphWorkflowBuilderWindow._toggle_enabled(dummy)
        self.assertTrue(dialog_state["shown"])
        self.assertFalse(dialog_state["enabled_when_prompted"])
        self.assertEqual(dialog_state["escape_button"], QMessageBox.No)
        self.assertEqual(dialog_state["modality"], Qt.WindowModal)
        self.assertTrue(dummy.workflow["enabled"])

    def test_review_and_run_cancel_does_not_start_workflow(self):
        from PySide6.QtCore import Qt
        from dan_ui import GraphWorkflowBuilderWindow, QMessageBox

        workflow = {
            "id": "confirmation-test",
            "name": "Confirmation test",
            "enabled": False,
            "nodes": [dan_workflows.node_default("manual_trigger", "trigger")],
            "edges": [],
        }
        run_calls = []
        dialog_state = {}
        dummy = type("Editor", (), {})()
        dummy.busy = False
        dummy.workflow = workflow
        dummy.name = type("Name", (), {"text": lambda self: workflow["name"]})()
        dummy.status = type("Status", (), {"setText": lambda self, text: None})()
        dummy._capture_positions = lambda: None
        dummy.dog = type("Dog", (), {
            "workflow_runner": type("Runner", (), {
                "run": lambda self, *args: run_calls.append(args)
            })()
        })()

        class FakeButton:
            def setText(self, text):
                pass

        class FakeMessageBox:
            Question = QMessageBox.Question
            Yes = QMessageBox.Yes
            No = QMessageBox.No
            def __init__(self, parent):
                dialog_state["parent"] = parent is dummy
            def setWindowTitle(self, text):
                pass
            def setIcon(self, icon):
                pass
            def setText(self, text):
                pass
            def setInformativeText(self, text):
                pass
            def setDetailedText(self, text):
                pass
            def setStandardButtons(self, buttons):
                pass
            def button(self, which):
                return FakeButton()
            def setDefaultButton(self, which):
                dialog_state["default"] = which
            def setEscapeButton(self, which):
                dialog_state["escape"] = which
            def setWindowModality(self, modality):
                dialog_state["modality"] = modality
            def exec(self):
                return self.No

        with patch("dan_ui.QMessageBox", FakeMessageBox), \
                patch("dan_ui.dan_workflows.record_run_review") as audit:
            GraphWorkflowBuilderWindow._run(dummy)
        self.assertEqual(audit.call_args.args[-2:], ("run", False))

        self.assertTrue(dialog_state["parent"])
        self.assertEqual(dialog_state["default"], QMessageBox.No)
        self.assertEqual(dialog_state["escape"], QMessageBox.No)
        self.assertEqual(dialog_state["modality"], Qt.WindowModal)
        self.assertEqual(run_calls, [])
        self.assertFalse(dummy.busy)

    def test_disabled_workflow_has_no_automatic_run(self):
        with tempfile.TemporaryDirectory() as home:
            schedule_workflow(home, enabled=False)
            runner = dan_workflows.WorkflowRunner(home, tempfile.gettempdir())
            with patch.object(runner, "run") as run, patch("dan_workflows.time.time", return_value=100.0):
                runner._poll_triggers()
                run.assert_not_called()

    def test_created_and_modified_file_events_are_delivered(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as folder:
            file_workflow(home, folder)
            runner = dan_workflows.WorkflowRunner(home, tempfile.gettempdir())
            runner._poll_triggers()
            path = os.path.join(folder, "one.txt")
            with open(path, "w", encoding="utf-8") as source:
                source.write("one")
            with patch.object(runner, "run") as run:
                runner._poll_triggers()
                run.assert_called_once()
                self.assertEqual(run.call_args.args[1]["event"], "created")

            with open(path, "w", encoding="utf-8") as source:
                source.write("changed")
            runner = dan_workflows.WorkflowRunner(home, tempfile.gettempdir())
            runner._poll_triggers()
            modified = file_workflow(home, folder, event="modified")
            del modified
            with open(path, "w", encoding="utf-8") as source:
                source.write("changed again")
            with patch.object(runner, "run") as run:
                runner._poll_triggers()
                run.assert_called_once()
                self.assertEqual(run.call_args.args[1]["event"], "modified")

    def test_busy_workflow_keeps_every_file_event_across_polls(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as folder:
            file_workflow(home, folder)
            runner = dan_workflows.WorkflowRunner(home, tempfile.gettempdir())
            runner._poll_triggers()
            for index in range(8):
                with open(os.path.join(folder, f"{index}.txt"), "w", encoding="utf-8") as source:
                    source.write(str(index))

            dispatched = []
            runner.run = lambda workflow, trigger_data=None, automatic=True: dispatched.append(trigger_data)
            runner._poll_triggers()
            runner._poll_triggers()
            self.assertEqual(len(dispatched), 8)

    def test_large_batch_is_not_capped_at_five(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as folder:
            file_workflow(home, folder)
            runner = dan_workflows.WorkflowRunner(home, tempfile.gettempdir())
            runner._poll_triggers()
            for index in range(12):
                with open(os.path.join(folder, f"batch-{index}.txt"), "w", encoding="utf-8") as source:
                    source.write(str(index))
            dispatched = []
            runner.run = lambda workflow, trigger_data=None, automatic=True: dispatched.append(trigger_data)
            runner._poll_triggers()
            self.assertEqual(len(dispatched), 12)

    def test_pending_events_stop_after_disable_or_remove(self):
        with tempfile.TemporaryDirectory() as home:
            workflow = schedule_workflow(home)
            runner = dan_workflows.WorkflowRunner(home, tempfile.gettempdir())
            runner._pending = {"schedule-test": [{"scheduled_at": 1.0}]}
            workflow["enabled"] = False
            dan_workflows.save_workflows(home, [workflow])
            with patch.object(runner, "_execute") as execute:
                runner._drain_pending("schedule-test")
                execute.assert_not_called()
            os.remove(dan_workflows._paths(home)["workflows"])
            runner._pending["schedule-test"] = [{"scheduled_at": 2.0}]
            with patch.object(runner, "_execute") as execute:
                runner._drain_pending("schedule-test")
                execute.assert_not_called()

    def test_same_workflow_runs_do_not_overlap(self):
        with tempfile.TemporaryDirectory() as home:
            workflow = schedule_workflow(home)
            runner = dan_workflows.WorkflowRunner(home, tempfile.gettempdir())
            started = threading.Event()
            release = threading.Event()
            active = 0
            maximum = 0
            calls = []
            lock = threading.Lock()

            def fake_run(*args, **kwargs):
                nonlocal active, maximum
                with lock:
                    active += 1
                    maximum = max(maximum, active)
                    calls.append(kwargs.get("trigger_data"))
                started.set()
                release.wait(2)
                with lock:
                    active -= 1
                return {"workflow_id": workflow["id"], "status": "success"}

            with patch("dan_workflows.run_workflow", side_effect=fake_run):
                first = runner.run(workflow, {"file": "first.txt"}, automatic=True)
                self.assertTrue(started.wait(1))
                second = runner.run(workflow, {"file": "second.txt"}, automatic=True)
                self.assertIsNone(second)
                release.set()
                first.join(2)
                deadline = time.time() + 2
                while len(calls) < 2 and time.time() < deadline:
                    time.sleep(0.01)
            self.assertEqual(maximum, 1)
            self.assertEqual(len(calls), 2)

    def test_automatic_completion_does_not_unlock_manual_editor(self):
        from dan_ui import GraphWorkflowBuilderWindow

        class DummyEditor:
            busy = True
            run_button = type("RunButton", (), {"setEnabled": lambda self, enabled: None})()
            status = type("Status", (), {"setText": lambda self, text: None})()
            refresh_count = 0
            def _refresh_history(self):
                self.refresh_count += 1
            def on_reply(self, *args):
                pass

        editor = DummyEditor()
        GraphWorkflowBuilderWindow._execution_finished(
            editor, {"run_source": "automatic", "status": "success", "workflow_id": "other"}
        )
        self.assertTrue(editor.busy)
        self.assertEqual(editor.refresh_count, 1)

    def test_shutdown_stops_loop_and_pending_runs(self):
        runner = dan_workflows.WorkflowRunner(tempfile.gettempdir(), tempfile.gettempdir())
        runner.stop()
        self.assertTrue(runner._stop.is_set())


if __name__ == "__main__":
    unittest.main()
