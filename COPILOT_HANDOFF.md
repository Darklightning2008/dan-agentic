# DAN stabilization assignments for GitHub Copilot

## Start here

Implement tickets 1 through 4 in order. Read `AGENTS.md`, `CLEANUP.md`, and `FEATURES_AND_COMMANDS.md` first. Start from the completed cleanup branch `codex/stabilize-dan`, or the branch containing it if it has since merged. Use one branch per ticket. Copilot owns implementation, tests, and reproduction notes for the files listed below. Codex owns planning and task assignment. Coordinate ownership before editing a shared file and run tickets touching `dan_ui.py` sequentially.

The previous offscreen startup check opened Chat, Agent Studio, and the workflow editor and checked deletion cancellation. Workflow execution and specialist behavior still need verification. The items below are investigation leads. Reproduce each issue before changing it and report any that already work.

Keep existing Windows and PySide6 behavior, saved profile and workflow compatibility, approval prompts, and code backup and rollback. Use synthetic fixtures and temporary directories. Stub external services and desktop actions. Follow the repository rule for teammate review before merging to main.

## 1. Stabilize workflow validation and manual runs

**Own** `dan_workflows.py`, the graph editor in `dan_ui.py`, and workflow regression tests.

- Trace the graph editor from draft, save and reload through Review and run, notifications, history, and retry.
- Test a manual workflow with Set Data, If/Else, and two notifications. Assert that the selected branch runs exactly once, the other branch is skipped, and history identifies the current run.
- Check that cycles are rejected and disconnected actions can be edited but cannot silently disappear during execution. Cover invalid branch ports and a valid trigger-only draft.
- Reproduce a successful run followed by a failed run of the same workflow. Ensure the failure and its error reach the UI even if history cannot be written. Test concurrent writes to history.
- Check whether an unsuccessful browser launch can be reported as success. Stub the browser and assert the correct outcome.
- Check that saving a new workflow with a duplicate name cannot silently overwrite an existing workflow. Test failed saves and verify the in-memory list and saved copy stay consistent.
- Test valid and malformed AI drafts with a stubbed provider, including an Ollama-only configuration. Generated drafts start disabled and do not execute on generation.

**Done when** a safe manual graph can be saved, reloaded, approved, executed, and inspected in history. Cancel and retry paths are covered.

## 2. Stabilize scheduled and watched-folder workflows

**Own** `WorkflowRunner` in `dan_workflows.py`, the workflow callbacks in `dan_ui.py`, and trigger tests.

- Use a fake clock and temporary folder. Cover schedule initialization, due execution, disabled workflows, and watching for created and modified files.
- Reproduce multiple matching files arriving in one poll while a workflow is busy. Check event delivery across several polls, including batches larger than the current per-poll cap. Preserve bounded execution and prevent overlapping runs of the same workflow.
- Check pending automatic runs after the workflow is disabled or removed. Check that an automatic completion cannot unlock or overwrite the editor state for an unrelated manual run or draft.
- Confirm enabling automation still requires the existing review prompt. Verify that shutdown stops new automatic runs.

**Done when** trigger tests demonstrate delivery and isolation under load with deterministic fixtures and no live external actions.

## 3. Stabilize specialist profiles and routing

**Own** `dan_agents.py`, specialist dispatch in `dan_core.py`, Agent Studio in `dan_ui.py`, and specialist regression tests.

- Test custom profile creation, persistence, reload, disabling, and deletion. Verify that built-in IDs keep built-in behavior and malformed saved entries are handled.
- Exercise explicit commands through the real dispatcher. Cover 'ask my diagnostics agent to explain this error' and 'ask my automation agent to create a workflow'. Check alias precedence and preserve the original task text.
- Test natural routing for diagnosis, coding, and automation. Include a general chat request and a request whose wording describes an action without asking DAN to perform it.
- Test that a disabled or missing profile and a provider failure produce actionable errors. Check that Agent Studio clears stale results and restores its controls after failure.
- Stub the provider and assert the selected role, request, and context are passed correctly. Test a specialist workflow node and verify both success and failure reporting.
- Verify that commands delegated to existing tools still reach their normal review or confirmation path. Cover Coding Assistant review and the workflow editor handoff.

**Done when** a custom specialist can be saved, invoked, disabled, and reloaded, and both direct and workflow calls behave consistently with stubbed providers.

## 4. Check the retained features on Windows

**Own** the smoke tests and verification notes. File isolated follow-up tickets for defects outside the first three tickets.

- Open the coin, Chat, Agent Studio, workflow editor, Project Builder, and Coding Assistant. Check the listening pulse and the removal of the legacy menu entries.
- With temporary files, check document reading, file create and find, deletion cancellation, and code edit backup and rollback. Verify a stale code proposal cannot overwrite a changed file.
- Check memory save, reload, and delete with a temporary database. Stub Gmail, screen actions, web research, and model providers. Verify that Gmail sending and desktop actions still require their existing confirmation.
- Run the test suite from a clean checkout. If running a Windows desktop test, record which checks required a visible session or optional hardware. Record simulated provider outcomes separately from live checks.

## Report at the end of each ticket

- What failed before the change, how to reproduce it, and what changed.
- Files modified, tests run, and observed results. Include exact commands, starting with `python -m unittest discover -s tests -v` if using unittest.
- Remaining defects, checks requiring a live Windows session or configured services, and any compatibility effects.

After ticket 4, review findings with the teammate before scoping new capabilities. Use the verified gaps to prioritize the next competition work.
