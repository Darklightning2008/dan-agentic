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
- [x] Tool permission controls — verified 2026-12-17 with temporary workflows: disabled HTTP permission blocked before the network call, and disabled file-watch permission prevented the filesystem scan. Workflow permissions are managed in the workflow editor and checked again by the executor.
- [x] Execution history and audit logs — verified 2026-12-17 in a temporary home: approval/cancel decisions and successful/failed run outcomes were recorded and reviewable. The audit file omitted trigger data and is ignored by Git; the workflow editor now has a separate Audit tab.
- [x] File backup and rollback — verified 2026-12-18 with a disposable source: the original backup was captured, rollback restored it, and rollback refused to overwrite a later user edit. The Coding Assistant asks for confirmation before apply and restore.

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

## First milestone and team split

Use a disposable invoice CSV. Starting from typed chat, clarify the user's goal, show a plan for approval, run a local workflow, and report results with a corresponding execution record. Confirm that declining the plan leaves the input files untouched.

- Codex branch: trace the typed chat entry point and connect a reviewable plan to the existing workflow runner. Own command routing and execution changes.
- Copilot branch: document the Windows setup and verify startup, typed input, and approval and cancellation with a disposable profile. Own documentation and fixtures for this milestone.
- Keep main on a verified baseline. Cross-review pull requests and coordinate before editing shared files.
