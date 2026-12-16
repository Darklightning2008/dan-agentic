import json
import os
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

import dan_agents
import dan_workflows
import dan_core
from dan_ui import AgentManagerWindow


class SpecialistProfileTests(unittest.TestCase):
    def test_custom_profile_persists_reloads_disables_and_deletes(self):
        with tempfile.TemporaryDirectory() as home:
            profile = {
                "id": "study_planner",
                "name": "Study Planner",
                "description": "Plans study sessions.",
                "instructions": "Create a small, realistic study plan.",
                "web": False,
                "enabled": True,
                "built_in": False,
            }
            dan_agents.save_agents(home, [profile])
            loaded = dan_agents.get_agent(home, "study_planner")
            self.assertEqual(loaded["name"], "Study Planner")

            loaded["enabled"] = False
            dan_agents.save_agents(home, [loaded])
            self.assertFalse(dan_agents.get_agent(home, "study_planner")["enabled"])

            dan_agents.save_agents(home, [])
            self.assertIsNone(dan_agents.get_agent(home, "study_planner"))

    def test_malformed_saved_entries_are_skipped_and_builtin_ids_remain(self):
        with tempfile.TemporaryDirectory() as home:
            with open(dan_agents._path(home), "w", encoding="utf-8") as output:
                json.dump([
                    {"id": "coding", "name": "", "instructions": "bad"},
                    {"id": "bad id", "name": "Bad", "instructions": "bad"},
                    {"id": "coding", "name": "Coding", "description": "Restored built-in",
                     "instructions": "Keep coding behavior.", "web": False, "enabled": False,
                     "built_in": False},
                ], output)
            agents = dan_agents.load_agents(home)
            coding = next(agent for agent in agents if agent["id"] == "coding")
            self.assertTrue(coding["built_in"])
            self.assertFalse(coding["enabled"])
            self.assertEqual(coding["name"], "Coding")

    def test_disabled_and_missing_profiles_are_actionable(self):
        with tempfile.TemporaryDirectory() as home:
            agents = dan_agents.load_agents(home)
            diagnostic = next(agent for agent in agents if agent["id"] == "diagnostics")
            diagnostic["enabled"] = False
            dan_agents.save_agents(home, [diagnostic])
            with self.assertRaisesRegex(ValueError, "missing or disabled"):
                dan_agents.run_agent(home, "diagnostics", "Explain this error")

            match = dan_agents.match_agent_command(
                "Ask my retired specialist agent to explain it", home
            )
            self.assertEqual(match[0], "__missing__")
            self.assertEqual(match[1], "explain it")

    def test_alias_precedence_and_original_explicit_task_text(self):
        with tempfile.TemporaryDirectory() as home:
            match = dan_agents.match_agent_command(
                "Ask my diagnostics agent to explain this error: null reference", home
            )
            self.assertEqual(match, ("diagnostics", "explain this error: null reference"))
            match = dan_agents.match_agent_command(
                "Ask the workflow agent to create a workflow for weekly reports", home
            )
            self.assertEqual(match, ("automation", "create a workflow for weekly reports"))

    def test_natural_routing_and_ambiguous_requests(self):
        with tempfile.TemporaryDirectory() as home:
            self.assertEqual(dan_agents.route_task(
                "Diagnose why this traceback is failing", home
            ), "diagnostics")
            self.assertEqual(dan_agents.route_task(
                "Fix this Python script and add tests", home
            ), "coding")
            self.assertEqual(dan_agents.route_task(
                "Create a workflow that notifies me every day", home
            ), "automation")
            self.assertIsNone(dan_agents.route_task(
                "Explain how a heat pump works", home
            ))
            self.assertIsNone(dan_agents.route_task(
                "A workflow is a sequence of actions", home
            ))
            self.assertIsNone(dan_agents.route_task(
                "The wording describes an action without asking DAN to perform it", home
            ))

    def test_provider_receives_role_request_context_and_web_setting(self):
        with tempfile.TemporaryDirectory() as home:
            profile = {
                "id": "researcher",
                "name": "Researcher",
                "description": "Research role",
                "instructions": "Verify claims and cite sources.",
                "web": True,
                "enabled": True,
                "built_in": False,
            }
            dan_agents.save_agents(home, [profile])
            cfg = {
                "openrouter_key": "stub",
                "gemini_key": "",
                "ollama_enabled": False,
                "order": ["openrouter"],
            }
            with patch("dan_ai.llm_cfg", return_value=cfg), patch(
                "dan_ai.ai_complete", return_value="stub answer"
            ) as complete:
                result = dan_agents.run_agent(home, "researcher", "Research this topic", "source context")
            self.assertEqual(result, "stub answer")
            args = complete.call_args.args
            self.assertEqual(args[0], cfg)
            self.assertIn("Research this topic", args[1][0]["content"])
            self.assertIn("source context", args[1][0]["content"])
            self.assertIn("Verify claims and cite sources.", args[2])
            self.assertTrue(complete.call_args.kwargs["web"])

    def test_provider_failure_is_actionable(self):
        with tempfile.TemporaryDirectory() as home:
            cfg = {
                "openrouter_key": "stub",
                "gemini_key": "",
                "ollama_enabled": False,
                "order": ["openrouter"],
            }
            with patch("dan_ai.llm_cfg", return_value=cfg), patch(
                "dan_ai.ai_complete", side_effect=RuntimeError("provider unavailable")
            ):
                with self.assertRaisesRegex(RuntimeError, "provider unavailable"):
                    dan_agents.run_agent(home, "diagnostics", "Explain this error")


class DispatcherSpecialistTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])

    def test_explicit_diagnostics_preserves_task_and_uses_stubbed_provider(self):
        brain = dan_core.Brain()
        actions = []
        replies = []
        brain.ui_action.connect(actions.append)
        with tempfile.TemporaryDirectory() as home, patch.object(dan_core, "_HOME", home), patch(
            "dan_agents.run_agent", return_value="Likely null reference."
        ) as run:
            result = brain.handle(
                "Ask my diagnostics agent to explain this error: null reference",
                reply_callback=lambda msg, mood, spoken: replies.append((msg, mood, spoken)),
            )
        self.assertTrue(result)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[2], "explain this error: null reference")
        self.assertEqual(actions, [])
        self.assertIn("Likely null reference.", replies[0][0])

    def test_automation_handoff_uses_workflow_review_action(self):
        brain = dan_core.Brain()
        actions = []
        replies = []
        brain.ui_action.connect(actions.append)
        with tempfile.TemporaryDirectory() as home, patch.object(dan_core, "_HOME", home):
            result = brain.handle(
                "Ask my automation agent to create a workflow for daily reports",
                reply_callback=lambda msg, mood, spoken: replies.append((msg, mood, spoken)),
            )
        self.assertTrue(result)
        self.assertEqual(len(actions), 1)
        details = json.loads(actions[0].split(":", 1)[1])
        self.assertEqual(details["request"], "create a workflow for daily reports")
        self.assertIn("Review", replies[0][0])

    def test_coding_handoff_uses_coding_review_action(self):
        brain = dan_core.Brain()
        actions = []
        brain.ui_action.connect(actions.append)
        with tempfile.TemporaryDirectory() as home, patch.object(dan_core, "_HOME", home):
            brain.handle(
                "Ask my coding agent to fix this function",
                reply_callback=lambda *args: None,
            )
        self.assertEqual(len(actions), 1)
        self.assertTrue(actions[0].startswith("agent_coding:"))

    def test_general_chat_and_action_description_do_not_route_to_specialist(self):
        brain = dan_core.Brain()
        actions = []
        replies = []
        brain.ui_action.connect(actions.append)
        with tempfile.TemporaryDirectory() as home, patch.object(dan_core, "_HOME", home), patch.object(
            brain, "ask_ai", return_value="Heat pumps transfer heat."
        ):
            brain.handle(
                "Explain how a heat pump works",
                reply_callback=lambda msg, mood, spoken: replies.append((msg, mood, spoken)),
            )
            brain.handle(
                "A workflow is a sequence of actions",
                reply_callback=lambda msg, mood, spoken: replies.append((msg, mood, spoken)),
            )
        self.assertEqual(actions, [])


class SpecialistWorkflowTests(unittest.TestCase):
    def test_specialist_workflow_node_success_and_failure(self):
        trigger = dan_workflows.node_default("manual_trigger", "trigger")
        agent = dan_workflows.node_default("ai_agent", "agent")
        agent["config"] = {"prompt": "Analyze {{trigger.value}}", "agent_id": "diagnostics"}
        workflow = {
            "id": "specialist-workflow",
            "name": "Specialist",
            "enabled": False,
            "nodes": [trigger, agent],
            "edges": [{"from": "trigger", "to": "agent", "port": "main"}],
        }
        with tempfile.TemporaryDirectory() as home, patch(
            "dan_agents.run_agent", side_effect=["analysis", RuntimeError("provider unavailable")]
        ) as run:
            success = dan_workflows.run_workflow(
                workflow, tempfile.gettempdir(), lambda message: None,
                trigger_data={"value": "traceback"}, home=home,
            )
            self.assertEqual(success["status"], "success")
            with self.assertRaisesRegex(RuntimeError, "provider unavailable"):
                dan_workflows.run_workflow(
                    workflow, tempfile.gettempdir(), lambda message: None,
                    trigger_data={"value": "traceback"}, home=home,
                )
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0].args[1], "diagnostics")

    def test_agent_studio_failure_clears_stale_result_and_restores_controls(self):
        app = QApplication.instance() or QApplication([])
        from types import SimpleNamespace

        dummy = SimpleNamespace(
            busy=False,
            agent_id="diagnostics",
            agents=[{"id": "diagnostics", "enabled": True}],
            activity=SimpleNamespace(hide=lambda: None),
            run_button=SimpleNamespace(setEnabled=lambda enabled: setattr(dummy, "enabled", enabled)),
            result=SimpleNamespace(
                setPlainText=lambda text: setattr(dummy, "stale", text),
                clear=lambda: setattr(dummy, "stale", ""),
            ),
            status=SimpleNamespace(setText=lambda text: setattr(dummy, "status_text", text)),
            stale="old answer",
            enabled=False,
        )
        AgentManagerWindow._finished(dummy, "error", "provider unavailable")
        self.assertFalse(dummy.busy)
        self.assertTrue(dummy.enabled)
        self.assertEqual(dummy.stale, "")
        self.assertIn("provider unavailable", dummy.status_text)


if __name__ == "__main__":
    unittest.main()
