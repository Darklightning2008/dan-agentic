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

## Feature roadmap

Work on one item at a time. Check an item when its acceptance test has evidence.
Existing implementations are starting points for verification. The first six
items to target are 21, 8, 22, 28, 2, and 27, in that order.

- [ ] 1. Autonomous Goal Understanding and Planning
- [ ] 2. Multi-Agent Delegation and Coordination
- [ ] 3. Long-Running Task Execution
- [ ] 4. Automatic Replanning After Failure
- [ ] 5. Result Verification Engine
- [ ] 6. Proof of Completion System
- [ ] 7. Persistent Business Memory
- [ ] 8. Cross-Application Intelligence
  - First handoff: Copy the newest reviewed financial reminder to the clipboard for use in an email app.
  - [ ] Add an authorized email-thread lookup and verified customer matching.
- [ ] 9. Human Approval and Permission System
- [ ] 10. Role-Based Access Control
- [ ] 11. Prompt Injection Protection
- [ ] 12. Emergency Stop Mechanism
- [ ] 13. Secure Credential Management
- [ ] 14. Execution Audit Trail
- [ ] 15. File Backup and Rollback
- [ ] 16. Confidence Scoring and Human Escalation
- [ ] 17. Autonomous Workflow Discovery
- [ ] 18. Workflow Simulation and Optimisation
- [ ] 19. Predictive Business Analytics
- [ ] 20. Business Anomaly Detection
- [ ] 21. Financial Intelligence Engine
  - [x] First milestone: Aging bands and reconciliation verified with a disposable invoice export. Full suite passed 107 tests.
  - [x] Report fully paid invoices and payments due within seven days, then prioritize an overdue balance and prepare an unsent reminder.
  - [x] Combine reconciled cash ledger and invoice findings, including dated forecast, cash risk, and unsent reminder. Tested with an out-of-order disposable CSV.
  - [x] Remember approved input paths and re-read current files on subsequent runs.
  - [ ] Validate the report with a pilot business and its actual invoice export.
- [ ] 22. Customer Relationship Intelligence
- [ ] 23. Natural Language Workflow Builder
- [ ] 24. Scheduled and Trigger-Based Automation
- [ ] 25. Live Agent Monitoring Dashboard
- [ ] 26. Per-Task Budget and Cost Controls
- [ ] 27. Business Digital Twin
- [ ] 28. Automated Business Decision Support
- [ ] 29. Measurable Time and Cost Savings Dashboard
- [ ] 30. Autonomous Project Building and Testing

- [ ] Financial file discovery pilot. Automated filename filtering and cancellation are covered. Verify the drive-search approval and Desktop workspace prompts on Windows.

### Windows finance smoke verification

- [x] Launched DAN on the Windows laptop and verified that its window responded.
- [x] Ran the finance self-test using temporary synthetic CSVs on the actual Desktop. It verified the cash shortage, overdue invoice, and unsent reminder.
- [x] Ran the real read-only PowerShell filesystem capacity query through DAN's command handler. The harness supplied both Decline and Approve responses.
- [x] Ran the scheduled review callback with a disposable profile and verified Qt signal delivery of the financial alert and no second run that day.
- [ ] Manually check the visible approval dialogs and observe a real scheduled timer firing in the open DAN app. The smoke harness supplied dialog responses and invoked the timer callback directly.

### Windows dashboard smoke verification

- [x] A real timer workflow displayed its active step in the visible Windows dashboard and appeared in recent runs as successful.
- [x] A synthetic financial workflow reopened the hidden dashboard when it projected a cash shortage and appeared in recent runs.
- The smoke test used a disposable profile and suppressed voice output. The unattended finance timer remains a separate check.

### High-priority execution pass

- [x] General website access entry point. Opens a user-supplied HTTPS address after approval.
- [ ] General cross-app data retrieval and approved mouse-driven website workflows. Existing screen actions are per-action and reviewed.
- [x] Workflow run evidence in the dashboard. A selected record shows the run ID, outcome and completed, failed or cancelled steps.
- [x] Dashboard workflow stop. Cancels cooperative work and pauses new workflow runs and scheduled finance reviews for the session.
- [ ] Verify role-based permissions and prompt-injection handling end to end before enabling broader cross-app execution.

### Financial Intelligence flagship acceptance

**P0 — Core finance and trust**

- [x] Read approved invoice CSV and XLSX exports and an explicit cash-ledger CSV.
- [ ] Extract and reconcile financial data from documents and generic Excel and CSV exports with unfamiliar schemas.
- [ ] Categorize transactions and reconcile revenue and expenses separately from cash receipts and payments.
- [x] Report paid and pending invoices, overdue balances, aging, and upcoming invoice due dates.
- [x] Calculate cash from an explicit opening balance, receipts, and outflows.
- [x] Flag the first projected negative cash day and provide a collection priority and unsent draft.
- [ ] Independently reconcile calculations against source rows, show citations for important figures, and flag inconsistent or incomplete records.
- [ ] Route broad financial goals through a Finance specialist that can clarify input gaps and coordinate existing tools.
- [ ] Verify local handling, consent and audit coverage across all finance paths, including decline, failure, cancellation and draft handoff.
- [ ] Verify separate approval before sending reminders or modifying records. Payment initiation and transfers stay outside this workflow.
- [ ] Validate the consolidated report end to end with a pilot business.

**P1 — Monitoring and decision support**

- [x] Forecast dated movements with explicit assumptions and show a delayed-receipts alternative.
- [ ] Compare historical periods for unusual expenses, falling revenue and rising receivables. Explain the evidence and risk severity.
- [ ] Use dated invoice and payment history to detect repeat late payers, prioritize collections and prepare customer-specific drafts.
- [ ] Validate scheduled deadline monitoring and cash alerts through an unattended Windows timer.
- [ ] Expand recommendations to expense review, potential savings and cash-flow options with source evidence.
- [ ] Expand the dashboard to show revenue, expenses, outstanding and overdue amounts, paid and pending invoices, cash position, obligations, forecast, risks and next actions.
- [ ] Integrate Email Intelligence, Business Reporting, Morning Briefing and Fulfillment Reporting into the Finance specialist where relevant.

**Demo acceptance**

- [ ] From one natural-language request, show a verified financial overview, overdue invoices, cash analysis, a forecast with assumptions, risk assessment, prioritized actions, unsent customer drafts and a consolidated report.

### Pilot priority and latest verification

- [x] Compare an independently selected bank export against ledger transactions for an explicit statement period. Exact date and signed amount matching preserves duplicates and reports unmatched entries on both sides. Verified with disposable exports in the 116-test suite.
- [ ] Compare opening and closing balances against an independently supplied statement and support reviewed matching for posting-date differences.
- [ ] Verify the bank-export approval dialog and dashboard action on Windows.

### Finance learning and verification

- [x] Teach, correct and forget persistent phrases for existing reviewed finance actions. Exact normalized phrases resolve to registered intents and retain the underlying approval flow.
- [x] Compare the ledger ending balance with an optional closing balance row supplied in the independent bank export.
- [ ] Verify custom command teaching live by voice and test misrecognition with pilot vocabulary.
- [ ] Add suggestions from repeated successful use and ask users to confirm any new interpretation before saving it.

- [x] Offer a finance shortcut after repeated recognized use and save it only after approval.
- [x] Match Gmail metadata candidates by explicit customer address and invoice subject reference after approval. Automated tests use a Gmail stub.
- [x] Run a local Finance specialist stage from structured cash-risk and reminder findings. Broader specialist orchestration remains open.

### Finance, email and outcome learning

- [x] Use the highest priority overdue invoice to prefill a verified invoice reference and the customer email listed in the input. Require a separate confirmation before searching Gmail.
- [x] Show matched email-thread evidence in the current dashboard financial report. Keep invoice contacts out of persisted workflow history.
- [x] Count successful recorded interactive finance reviews and completed bank checks toward approval-based shortcut suggestions.
- [ ] Repeat live Gmail verification after reconnecting OAuth. The Windows smoke request reached Google, which returned invalid_grant during token refresh before mailbox lookup.
- [ ] Verify real microphone recognition and a real matching Gmail thread with consented test data. Scheduled result contact handoff and body-only Gmail references remain open.

### Gmail desktop sign-in and invoice lookup

- [x] Reconnect through Google account selection using DAN's existing Desktop OAuth registration or an administrator-supplied client. Reconnect code path tested with a mock and availability verified on the Windows laptop.
- [x] Scheduled review carries the invoice contact in memory; approved Gmail lookup checks exact references in the subject or body. Tests verify that a different participant's body is not fetched.
- [ ] Complete Google sign-in in the browser and verify a real body-only match and the spoken Find invoice email command on the laptop.
- [ ] Provision and verify a DAN Desktop OAuth client for fresh installations so users can sign in without importing a JSON file.

- [x] Restarted DAN on Windows with the new Google sign-in build. The window is responding and the saved Desktop OAuth registration is available for direct sign-in.
- [ ] Complete interactive Google consent, then verify the spoken invoice lookup against a consented Gmail conversation with the reference only in the body.

### Latest finance coverage

- [x] Cross-check overdue aging buckets against total overdue and due-date buckets against total pending before reporting.
- [x] Report the forecast trough and first shortage in the delayed-receipt scenario. Adjust specialist next steps if the statement disagrees or receipts are delayed.
- [x] Rank up to three overdue invoices and prepare reviewable reminder text. Scheduled reviews can surface the queue without sending messages.
- [ ] Financial document/PDF extraction and reviewed mappings for unknown ledger schemas.
- [ ] Accrual revenue and expense recognition, independent account opening balance verification, and row-level links for every figure.
- [ ] Historical forecasting with enough pilot data to backtest accuracy, customer-specific payment trend displays, and more granular anomaly detection.
- [ ] Validate scheduled alerts and follow-up handoff in an unattended Windows run and with a pilot business.

### Extraction and forecast checks

- [x] Extract a clearly labeled total from a single text PDF and cite its page and extracted line. A real synthetic PDF is covered by the test suite.
- [x] Offer local OCR for image-only PDF pages and mark the extracted amount for verification. The automated OCR test uses a stub.
- [x] Normalize common invoice header aliases and retain original CSV line numbers after title and repeated-header cleanup.
- [x] Report customer late-payment counts and average days late for customers with repeated late payments. Add a three-month baseline and rolling backtest using complete-month history.
- [ ] Validate local Tesseract on a real scanned invoice, add reviewed mapping for arbitrary unknown columns, and verify source evidence for all figures.
- [ ] Test customer trends and forecast error on a representative pilot ledger and validate the forecast before operational use.
