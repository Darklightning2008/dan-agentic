# DAN competition checklist

Keep an item open until it has verification evidence. Existing code below is a starting point for verification.

## P0 — Agentic intelligence

- [ ] Autonomous goal understanding and planning — start with a typed request that needs clarification and produces a reviewable plan.
- [x] Multi-step tool execution — reuse the workflow graph runner. Verified 2026-12-17 with a disposable manual workflow: trigger input was substituted into a data step, passed into a notification step, and saved as a successful execution-history record. The workflow ran from a temporary home directory and made no persistent changes.
- [x] Multi-agent delegation and coordination — verified 2026-12-17 with a temporary workflow handing a diagnostics result to a coding agent. The downstream task also received the original trigger input; AI responses were stubbed, so this confirms routing/context transfer, not model quality.
- [ ] Result verification and self-correction — compare outputs with acceptance criteria and report corrections.
- [ ] Automatic replanning after failure — preserve completed steps, bound retries, and obtain approval for newly proposed sensitive actions.
- [ ] Live execution progress and task cancellation — publish step states and verify cancellation reaches running work.

## P0 — Security

- [ ] Human approval for sensitive actions — verify existing prompts and apply the same checks to workflow execution.
- [ ] Secure API credential storage — verify credential storage paths and review the Git snapshot before pushing.
- [ ] Tool permission controls — verify permissions at the point of execution.
- [ ] Execution history and audit logs — build on workflow execution records and verify approval, failure, and cancellation records.
- [x] File backup and rollback — disposable-file regressions verify backup creation, successful restore, and refusal to overwrite newer edits. Run `python -m unittest discover -s tests -p test_windows_smoke.py -v`. Visible review and confirmation are covered separately by the human approval item.

## P1 — Business capabilities

- [ ] Excel and CSV analysis
- [ ] Email analysis and reply drafting
- [ ] Automated business report generation
- [ ] Natural language workflow creation
- [ ] One complete business automation demonstration

## P1 — Youth capabilities

- [ ] Autonomous project generation and testing
- [ ] Research with source verification
- [ ] Personal productivity automation
- [ ] One complete personal productivity demonstration
- [ ] One complete project-building demonstration

## P2 — Submission readiness

- [ ] Professional UI and agent dashboard
- [ ] Test all three demonstration workflows
- [ ] Measure time savings and task accuracy
- [ ] Collect feedback from potential users
- [ ] Prepare competitor comparison and revenue model
- [ ] Prepare pitch deck
- [ ] Record demonstration video
- [ ] Complete and submit the application

## Business demo to build next

**Order fulfillment exception agent.** An operations manager asks DAN to compare open orders with available inventory, identify shortages, prepare a management report and customer email drafts, and save the approved process for next week. Use synthetic CSV and XLSX files and a local output folder.

1. **Clarify and plan.** Ask for the orders file, inventory file, and allocation priority when unclear. Show the intended reads, analysis, checks, and outputs before approval. Reuse the workflow runner and extend its progress and cancellation to this workflow.
2. **Analyze and delegate.** Normalize file columns and join by SKU. Use deterministic calculations for demand, available stock, and shortages. Pass validated aggregates and exception IDs to a reporting or drafting specialist through structured context.
3. **Verify and recover.** Check that all input rows are accounted for, allocated stock never exceeds availability, and each email draft maps to a verified shortage. Demonstrate one bounded recovery from a renamed column. Ask for clarification if the mapping is ambiguous. Keep completed steps and request approval for newly proposed sensitive actions.
4. **Deliver and reuse.** Write a report with shortage counts, affected orders, and next actions. Create local email drafts and offer to save the reviewed workflow. Use the audit log to show the run, approvals, failures, and cancellations. Verify the same saved workflow against a second fixture.

Use a known-answer dataset for the demo. Record the expected and observed results, correction or recovery, and a timed manual baseline. Verify cancellation after a completed step and verify that declining the plan leaves the inputs untouched. Keep the original checklist items open until the relevant behavior has evidence. Use the remaining checklist for follow-on capabilities and submission work.

### Order analysis verification

Type **Analyze orders against inventory** in DAN Chat. Select the two files and review the row-order allocation before running. CSV inputs use UTF-8. Excel inputs use the first sheet and require `openpyxl` in DAN's Python environment. Orders need `order_id,sku,quantity`. Inventory needs `sku,available` with one row per SKU. Store SKUs with leading zeros as text in Excel. Quantities are whole units and SKU matching is case-sensitive. DAN shows totals and up to 15 affected lines. The source files stay unchanged.

Run `python -m unittest discover -s tests -p test_business_orders.py -v`. The tests use disposable CSV and XLSX files, compare against known allocations, check validation errors, and verify approval, decline, and audit correlation. Visible Windows verification and the report, specialist, recovery, and reuse steps remain open.

To verify schema recovery, rename the orders `quantity` header to `ordered quantity` and rerun. DAN recognizes the alias and reports the mapping. To exercise clarification, include both `qty` and `order_qty` and choose the correct column when prompted. The active run continues with the inventory snapshot it already read. The verifier independently reconciles demand, stock and shortage lines before the chat report. Automated tests inject an incorrect total and verify that the report is withheld. This covers in-run recovery for column mappings. Replanning across other tool failures and restart recovery remain open.

To verify specialist delegation, select **Draft a management report and replies for up to eight affected orders** in the review dialog and approve. The run shares verified counts and anonymous case references with Fulfillment Reporting, using the configured AI provider with web search disabled. DAN adds real order references and SKU shortages locally, validates that every generated draft matches a selected case, and displays the report and unsent drafts in chat. If delegation fails, the verified shortage summary is still available. The regression suite uses disposable files and a stubbed provider. Visible Windows and live provider checks remain open.

## Invoice baseline and team split

Use a disposable invoice CSV. Starting from typed chat, clarify the user's goal, show a plan for approval, run a local workflow, and report results with a corresponding execution record. Confirm that declining the plan leaves the input files untouched.

- Codex branch: trace the typed chat entry point and connect a reviewable plan to the existing workflow runner. Own command routing and execution changes.
- Copilot branch: document the Windows setup and verify startup, typed input, and approval and cancellation with a disposable profile. Own documentation and fixtures for this milestone.
- Keep main on a verified baseline. Cross-review pull requests and coordinate before editing shared files.
# Invoice milestone verification

In DAN Chat, type **Summarize the invoice CSV**. Choose a disposable UTF-8 CSV with an `amount` column and values in a single currency. Cancel the review once, then repeat and choose **Run invoice summary**. Check the row count and total in chat. The source file should stay unchanged. The execution record uses workflow ID `local-invoice-summary`.

Run `python -m unittest discover -s tests -v`. The invoice tests cover a successful run with exact decimal totals and a matching history record, rejection of invalid amounts, and cancellation before execution.

During an approved invoice run, the progress dialog shows the current step and completed step count. To check cancellation, use a disposable CSV with enough rows to keep analysis running and press **Cancel** while it is processing. The worker checks cancellation during CSV processing and between steps. A cancelled run preserves completed step records and skips the total notification if it has yet to run. Automated tests check the Cancel wiring and cancel deterministically inside CSV processing. Progress and cancellation for other workflow actions still need separate verification.

Workflow tool permissions are checked immediately before dispatch. Invoice graphs permit local CSV analysis and notification, and the CSV reader requires a manual run. The runner also accepts a narrower tool scope for a manual run. Resolved browser, HTTP, and Desktop folder targets are checked before those actions start. Run the focused checks with `python -m unittest discover -s tests -p test_workflow_permissions.py -v`. This evidence covers the workflow runner. Other dispatch paths still need verification before closing the checklist item.

Manual run, retry, and invoice review decisions are recorded in `jarvis_workflow_audit.json` under the DAN profile home. Approved runs use the same ID in the audit log and execution history. Declining the review records the decision without starting a run. Completed, failed, and cancelled runs record step outcomes in the audit log. The audit log retains the latest 500 events and excludes inputs, paths, result content, and raw errors. Run `python -m unittest discover -s tests -v` to reproduce the automated checks. Other approval surfaces, including enabling schedules, still need audit verification.
