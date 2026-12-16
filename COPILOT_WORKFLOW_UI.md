# Workflow editor redesign

Build on the workflow dialog focus fix after it has been reviewed and committed. Start a separate branch per `AGENTS.md`. Copilot owns workflow UI changes in `dan_ui.py` and their tests. Keep engine changes separate unless a reproduced editor bug requires one. The current graph editor places drafting, trigger setup, canvas controls, execution, and history in one window. Make the common editing path easy to follow.

## 1. Workflow library and editing

- Open to a workflow list with name, trigger, and enabled status. Give **New workflow** a clear entry point. Selecting a saved workflow opens its existing version for editing.
- Use a main editing view with the workflow name, a plain-language trigger summary, and a readable list of steps. Each step shows its action and a brief configuration summary. Give **Add step** a visible place next to the list.
- Select a step to edit its settings in a side panel or below the list on smaller windows. Give fields useful labels and show validation messages beside the field. Keep full canvas editing available through a **Graph** tab, especially for branches and advanced connections.
- Keep one graph model underneath both views. Only offer reorder operations where their graph effect is clear. Display If/Else branches distinctly and preserve all edges when switching views.
- Keep AI drafting optional through **Draft with AI**. Preview the draft in the same editor. Confirm before replacing unsaved work, and keep the draft disabled.

## 2. Save, enable, run, and inspect

- Show whether there are unsaved changes. Prompt before discarding them when switching workflows or closing. A failed save keeps edits available and leaves the existing saved copy intact.
- Make **Save** and **Review and run** easy to find. Show what will run in the existing review step. Disabling, enabling, running, and retrying should have distinct labels and clear status feedback. Enable and run confirmations retain Cancel as the default and Esc as Cancel.
- Existing enabled automations must keep running their last approved saved configuration while edits are in progress. Reuse the existing enable review when publishing changes that affect automatic execution. Cancelling leaves the saved automation as it was.
- Move run history into a separate **Runs** view. Show the most recent status and allow expansion to see failed steps and details. Keep automatic results from clearing manual or draft activity.
- Use the schedule and wait options the engine actually supports. Keep the daily 23:15 timing change in its own ticket.

## 3. Verify the full flow

- Use a temporary profile and a harmless notification workflow. Create a workflow, add a step, save, reopen it from the library, edit the message, save again, and make sure the same workflow was updated.
- Verify manual runs through review, cancellation, completion, and history. Also test a failed save, switching with unsaved changes, AI draft replacement, and a branched workflow opened in both views.
- Verify that enable review, edited automation review, and cancelling an enable action preserve the expected saved configuration. Keep network services and desktop side effects stubbed in tests.
- On a visible Windows session, check keyboard navigation, resizing, dialog stacking, text focus, and return focus. Record any checks that require a visible session separately from automated results.

The acceptance task is for someone unfamiliar with the editor to open a saved workflow, change a notification, and run it after review without opening the graph or using AI. Report the exact steps, test results, and outstanding issues for teammate review.
