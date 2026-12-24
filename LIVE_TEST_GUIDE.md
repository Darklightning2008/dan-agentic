# DAN live test guide

Use disposable spreadsheets and a Gmail conversation you have permission to
read. Keep real account details, invoice records, and exports out of Git.
Record the build, result, and first visible error for each run.

| Status | Feature | Steps | Expected |
|---|---|---|---|
| Pending | Google account sign-in | Open Dashboard → Tools → Sign in with Google. Complete Google consent. | The account connects. Previously configured installations reuse their Desktop OAuth registration without prompting for JSON. |
| Pending | Voice and body-only Gmail match | Use a permitted thread with a unique invoice reference only in its body. Press the Copilot key, say “Find invoice email,” confirm the customer address and reference, and approve. Repeat once with a different address or reference. | DAN displays the correct conversation. A wrong address or reference cannot match. No message is sent. |
| Pending | Voice latency | Record the screen and audio. Say “What time is it?” three times after the listening indicator. Measure from the end of speech to the transcript and to the first audible response. | Log each timing pair and any transcription errors. Keep the first run separate from warmed runs. |
| Pending | Scheduled finance and email handoff | Approve a finance run using synthetic ledger and invoice exports. Include invoice_id and customer_email on the priority overdue row. Schedule the next minute using “Schedule financial reviews at HH:MM.” Leave DAN running. After the alert, say “Find invoice email.” | One report for the day. Projected shortage appears on the dashboard and lookup is prefilled. Gmail waits for approval. Use “Disable financial reviews” afterward. |
| Pending | Drive discovery and approvals | Use an installation with no saved finance inputs. Start Review finances, decline search, then repeat and approve. Try cancelling during the scan. | Declining opens manual browsing. Approving suggests names without opening files. Cancel stops the scan. DAN stays behind approval dialogs. |
| Pending | Voice workflow recall | Say “My task is to create a manual workflow called Timer Check. Wait 45 seconds, then notify me that the timer is complete.” Approve Save and run once, ask “What workflows are running?”, then repeat “Run workflow Timer Check.” | Review shows 45 seconds. Active step appears during the wait. Recall opens the saved plan for approval. |
| Pending | Finance shortcut learning | Complete three qualifying successful finance reviews in a disposable profile. Decline or accept the suggested phrase, then try it. | Only an accepted phrase opens the existing review flow. Cancelling a run does not increase the count. |
| Pending | Bank comparison | Compare a local ledger to a synthetic bank CSV with a duplicate entry, a mismatched amount and an optional closing row. Review and approve the inputs. | DAN reports exact matches, unmatched entries on both sides, and any closing difference. |
| Pending | Report export | Finish a financial review. In Activity, choose Export financial report and save to a new local .txt path. Try the same destination again. | The new file contains the displayed financial review. A second export preserves the existing file. |
| Pending | Run timing | Run a short timer. Open Activity and select its recent run. | Duration appears in the table and elapsed time per recorded step appears in View selected run. |

Earlier Windows smoke checks verified active steps, completed history, cash-shortage
popup, the synthetic Desktop finance test, and the read-only PowerShell query.
They did not complete hands-on Gmail consent, microphone or unattended scheduling
checks on the current build.

## Test setup and evidence

From the repository directory, run the full regression suite before manual testing:

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
python -m unittest discover -s tests -v
```

Use a fresh PowerShell window to launch the visible app with `python dan.py`.
For a focused suite, add `-p 'test_invoice*.py'` or substitute the appropriate
pattern below. The PR baseline is **130 passing tests**. Passing a synthetic
test does not mark a live check complete. Record build SHA, fixture, expected
result, actual result, pass/fail, and the run ID where applicable.

## Finance and collections

| Feature | Manual test and expected result | Evidence |
|---|---|---|
| Finance intake | In Chat, say or type **Analyze my business finances**. Select a ledger and invoices. Decline once, then approve. Both CSV and first-sheet XLSX work. Declining does not start a workflow. | `test_cash_ledger.py`, `test_invoice_objective.py` |
| Named file, drop and discovery | Ask DAN to analyze an invoice filename in Downloads or give its full path. Repeat by dropping one CSV/XLSX onto the orb. In a fresh profile test the fast, approved filename scan. Choose a suggestion and review the path before analysis. | `test_invoice_payments.py`, `test_finance_discovery.py`; physical drag and scan timings pending |
| CSV cleanup and mapping | Use a preamble, repeated header, semicolon separator, `Invoice Number` and `Billed Amount`, and a grouped value like `1,250.00`. Check the result and source line. Add a Grand Total row or duplicate invoice ID and verify DAN rejects the input instead of double-counting. | `test_invoice*.py`, `test_finance_extraction.py` |
| Aging, payment and reminders | Use a paid row, a partially paid overdue row, a row due today, and an undated open row. Verify the pending total, overdue aging, due within seven days, unknown due date, and ranked reminders. Reminder drafts must remain unsent. | `test_invoice_objective.py`, `test_invoice_payments.py` |
| Customer payment behavior | Add `customer,due_date,paid_date` to fully paid invoices. For two late payments of 2 and 4 days for one customer, expect 2/2 dated paid invoices late and a 3-day average among late payments. | `test_finance_extraction.py` |
| Text PDF and OCR | In invoice analysis, choose one small PDF with one clearly labeled invoice total. Check amount, page and extracted line. Repeat with an image-only PDF on a machine with PyMuPDF, Tesseract and English data. Missing or ambiguous totals should fail clearly. The result is a candidate for review and should not infer payment status. | Real synthetic text PDF and stubbed OCR in `test_finance_extraction.py`; real OCR pending |
| Cash position and statement verification | Provide `date,kind,amount` with opening, income and expense entries. Add a current `statement_balance`, first matching and then mismatching. Check opening plus inflows minus outflows and the exact discrepancy. Optional categories should total the posted movements. | `test_cash_ledger.py` |
| Forecast and anomalies | Use obligations followed by an expected receipt. Verify projected closing cash, the minimum balance date, delayed-receipt scenario and first negative day. Add four consecutive complete months with activity and check the historical baseline and backtest error. Compare two full months to trigger an expense or inflow flag. | `test_cash_ledger.py`, `test_finance_extraction.py`; pilot backtesting pending |
| Bank export | In Tools select **Compare bank export**. Match one-account data with signed `date,amount` and optional `kind=closing`. Include duplicate movements and a discrepancy. Verify counts, unmatched items and ledger-minus-bank balance. Decline the review once to check no work starts. | `test_cash_ledger.py`; live dialog pending |
| Finance specialist and Gmail handoff | Run a combined review with an overdue `invoice_id` and `customer_email`. Confirm local next steps reflect the cash risk and reminder. Choose **Find invoice email**, check both prefilled fields and decline once. Then approve using authorized test mail and verify evidence is shown in the current report. Confirm contacts are absent from saved workflow history. | `test_cash_ledger.py`, `test_invoice_email.py`; live Gmail pending |
| Memory and learning | Save a reviewed input pair and rerun with changed data. Teach `Teach DAN "Friday money check" to review finances`, use the phrase, correct it, and forget it. Complete three successful runs on a fresh profile to check that shortcut suggestions need approval. | `test_agent_memory.py`, `test_operations_manager.py`; physical voice pending |
| Workspace and self-test | Approve an optional finance workspace using a synthetic business name. Use **Open finance workspace** and review the File Explorer prompt. Separately run **Self test finance** and check that temporary Desktop files are removed after the synthetic shortage/reminder check. | Earlier Windows synthetic self-test passed; workspace dialog pending |

## Operations, automation and approvals

| Feature | Manual test and expected result | Evidence |
|---|---|---|
| Order fulfillment | Say or type **Run operations for orders**. Use demand 8 and stock 5 for one SKU. Expect 3 short. Repeat with a renamed quantity column, then two plausible columns. Resolve ambiguity and verify the run continues. | `test_business_orders.py`, `test_operations_manager.py` |
| Specialist delegation | Choose the opt-in management report and customer-draft option on the order review. Verify shortage totals and anonymous case handoff, unsent drafts, and a useful local result if the provider fails. | `test_business_orders.py`, `test_specialist_routing.py`; provider live check pending |
| Goal clarification | Type **Plan goal: notify me**. Respond to the clarifying question with the trigger and message. Verify the ordered plan and cancel the execution review. | `test_workflow_clarification.py`, `test_workflow_editor.py` |
| Manual, scheduled and watched-folder workflows | Save and run a harmless manual Wait → Notify job. Approve and enable a scheduled notification and a watched-folder notification in a disposable folder. Create multiple test files and check expected runs. Disable each trigger afterward. | `test_workflow_triggers.py`, `test_workflow_start_status.py`; unattended timer pending |
| Progress, cancellation and emergency stop | During a long wait, check **Activity** and ask **What workflows are running?** Cancel a reviewed analysis, and separately use **Stop workflows** from Activity. Verify later steps do not execute, new runs pause, and a restart restores availability. | `test_workflow_start_status.py`, `test_invoice_objective.py`; verify global stop live |
| History and recovery | Run successful, declined and failing disposable workflows. Open recent runs and the audit record. Check outcomes and IDs. Verify automatic invoice runs are denied and any recovery or retry stays within supported tools and approvals. | `test_workflow_audit.py`, `test_workflow_permissions.py`, `test_workflow_regression.py` |
| Dashboard and window stacking | Right-click the orb. Check **Chat** and **Quit**, embedded Chat, Activity and Tools. Open a file or permission dialog near the orb and verify both choices are usable. Trigger a synthetic cash shortage and reopen the dashboard from its hidden state. | Earlier dashboard smoke passed; current-build approval stacking needs a live pass |
| Desktop and web actions | Try the approved read-only disk space PowerShell action, an HTTPS website, and a harmless screen click that requires approval. Decline first. Verify no action happens before approval. Use a safe test window. | Earlier Windows PowerShell check passed; web and mouse interactions pending |
| Quit behavior | Say **DAN quit** during a disposable timer. Cancel first, then retry and approve. The active work receives a cancellation request and DAN exits on approval. | `test_voice_recall.py`; live voice pending |

## Other currently available tools

| Feature | Manual test and expected result | Evidence |
|---|---|---|
| Voice entry | Try **Hey DAN**, Copilot key and Chat **Speak** separately. Confirm the transcript and result for a harmless command. Check that a repeat key press does not double-dispatch. | `test_dan_voice_wake_word.py`, `test_copilot_key.py`, `test_voice_operations.py`; hardware pending |
| Command and app cache | Repeat a harmless app launch or spreadsheet command. Change a disposable spreadsheet between runs and verify the result changes. A changed input must be re-read even when routing is reused. | `test_agent_memory.py`; live speed gain unmeasured |
| Email Intelligence | Use demo data or an approved test mailbox. Open Email Intelligence, search, review a summary, create an unsent reply and add or resolve a follow-up. Decline sending. | `test_email_intelligence.py`, `test_invoice_email.py`; live provider pending |
| Coding Assistant and rollback | Open a disposable source file, inspect the proposed diff, apply it, and check the backup. Roll back once. Then change the file externally and verify a stale edit or rollback cannot overwrite the newer content. | `test_windows_smoke.py`; visible review pending |
| Project Builder and Agent Studio | Use a harmless sample request and review the generated files or specialist output. Confirm any disabled specialist yields a clear error. Inspect and test the generated project in a disposable folder. | `test_specialist_routing.py`; live generation and project testing pending |
| Documents and screen context | Convert a disposable text PDF or Word file where supported. In Chat test Snip or Screen, verify the attachment is visible, then remove it before submitting. Only approve sharing a synthetic capture if testing the configured provider. | Live conversion and attachment routing pending |
| Research, file tools and productivity | Use a harmless web research question, a disposable file search/create command, and a simple time query. Check sources when using research and current values on repeat commands. | `test_windows_smoke.py`; live sources and provider pending |

See [COMPETITION_CHECKLIST.md](COMPETITION_CHECKLIST.md) for boundaries still
under development, including arbitrary column mapping, complete row-level
evidence, role enforcement, broader cross-app retrieval, and measured pilot
outcomes.
