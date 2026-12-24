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
