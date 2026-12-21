# DAN features and commands

This guide reflects the features wired into DAN. Spoken phrases are examples of the supported command patterns; say them to DAN or use **Type a command** from the orb/tray menu. Some features open a panel or ask for confirmation before acting.

## Quick access

Right-click the DAN orb or tray icon to open the menu. Main menu actions include:

- **Open chat** — open the chat panel.
- **Listen now** — push-to-talk; also available from the chat microphone button. Say **“Hey DAN”** to start hands-free listening; **“Hey Jarvis”** remains a command prefix when using push-to-talk.
- **Build a program or website** — open the project builder.
- **Edit a code file** — open the coding assistant.
- **Create a workflow** — open the native workflow editor.
- **Agent Studio** — create, edit, enable, disable, and try specialist agents.
- **Screenshot**, **Convert PDF/Word → .md**, and the setup actions described below.
- **Type a command** — enter any of the voice/text commands below without speaking.

## Conversation, study, and research

| Feature | Example commands | Notes |
|---|---|---|
| General AI chat | “Explain how a heat pump works” / “What is a hash table?” | Needs an OpenRouter or Gemini key. |
| Study tutor | “Solve this circuit problem” / “Derive the equation” / “Explain this question” | For a question visible on screen, use “snip” or “look at my screen and explain this.” |
| Web research | “Research recent battery recycling methods” / “Search the web for …” / “Look into …” | Needs an AI key for an AI answer. Tavily can provide web results when configured; otherwise the model’s web search or a Google fallback is used. |
| Google search | “Search for … on Google” / “Open Google and search for …” | Opens the browser. |
| Current time/date | “What time is it?” / “What’s today’s date?” | Local machine time/date. |

## Project building and code editing

### Build a starter project

- Say **“Build a website for …”** or **“Create a Python program that …”** to have the Coding Agent generate and save it to Desktop, then review the source and preview in Project Builder.
- Or choose **Build a program or website** from the menu, describe the project, add context, then choose **Generate and save to Desktop**.
- Current project builder output types are static HTML/CSS/JavaScript websites and Python starter programs. Review generated files before using them; DAN does not run generated Python code automatically.

### Edit an existing code file

1. Choose **Edit a code file** from the orb/tray menu.
2. Choose an existing source file, optionally add a project folder for neighboring-file context, describe the requested change, and optionally select installed skills.
3. Choose **Suggest changes**, inspect the diff, then choose **Apply reviewed edit** to write it.
4. Choose **Roll back latest edit** to restore the saved backup. Rollback stops if the file has changed since DAN applied the edit.

The coding assistant is a regular taskbar window with the DAN icon, so it can sit behind other apps. While an install or edit request is running, closing the window minimizes it and the background work continues; reopen it from the DAN tray menu. Quitting DAN ends background work.

The coding assistant detects languages from file extensions, including Python, JavaScript/React, TypeScript/React, Java, Kotlin, C, C++, C#, Go, Rust, Ruby, PHP, Swift, Scala, Shell, PowerShell, SQL, HTML, CSS/SCSS/Sass/Less, Vue, Svelte, Dart, Lua, R, Julia, Elixir, Haskell, Perl, JSON, YAML, TOML, XML, Markdown/MDX, Gradle, Makefile, Terraform, Protocol Buffers, and GraphQL. It edits one existing text file per proposal. Files up to 200,000 characters are supported; larger files still need to be split or reduced. For files above 80,000 characters DAN proposes exact, reviewable text replacements instead of regenerating the whole file.

### Install and use coding skills

- In the coding assistant, paste a **public GitHub repository URL** into **Install skill from public GitHub repo** and choose **Install skill**. DAN installs every valid skill folder containing a `SKILL.md` in that repository.
- To install just one skill, use a folder-specific URL such as `https://github.com/owner/repo/tree/main/path/to/skill`.
- Select one or more installed skills in the list before requesting a code edit.
- Skills are loaded as text guidance. DAN does not run the installed skill's scripts or code. Local skills are stored under `~/.jarvis_skills`.

Edits require an AI key. Backups and edit history are stored under `~/.jarvis_code_backups`.

Website builds save complete source files under a project folder on the Desktop. Select a file to view all of its source, then use **Copy full source** or **Open selected file**. Chat replies containing fenced code have a **Send code to Project Builder** button that saves the code to Desktop and loads it into the source viewer. For HTML, choose **Preview website in browser** to open the local `index.html` in the default browser. **“Show me the preview”** reopens the latest website built during the current DAN session.

### Specialist AI agents

Choose **Agent Studio** from the orb/tray menu, or say **“Manage agents”**. DAN includes Morning Briefing, Automation, Coding, Diagnostics, Optimization, and Stock News and Finance profiles. You can edit their instructions, enable web search for a profile, disable profiles, and create up to 50 profiles total. Ask a specialist explicitly by name, for example:

- “Ask my morning briefing agent to summarize today's major science news.”
- “Ask my diagnostics agent to explain this error: …”
- “Ask my optimization agent to suggest ways to improve this process.”
- “Ask my stock news and finance agent for today's company news.”
- “Ask my coding agent to fix …” opens Coding Assistant with the request prefilled; choose the file, review the proposed diff, then apply or roll it back.
- “Ask my automation agent to create a workflow that …” opens the simple workflow composer and drafts an ordered step list for review.
- Natural-language workflow drafts can include DAN's built-in invoice CSV summary and order/inventory shortage analysis when you provide the full file paths. Those business data steps are manual-run only, stay disabled until reviewed, and cannot be scheduled or file-triggered.
- “Ask my workflow agent to …” or “Ask the workflow agent to …” also routes to Automation. Clear requests about debugging, optimization, or finance/news can route to the matching enabled specialist without naming it.

Custom agent profiles are saved locally in `~/jarvis_agents.json`. Running agents requires an OpenRouter or Gemini key. Web search is optional per profile. The morning briefing profile has no calendar connection, so it cannot see a personal schedule. The finance profile is for educational news summaries and does not provide personalized buy/sell instructions. Agent-prefixed requests for supported Desktop actions run through DAN's existing handlers. Coding and workflow requests open their review-first editors; other specialists provide analysis rather than unrestricted access to files or applications.

## Native workflow automations

Choose **Create a workflow** from the orb/tray menu. Describe the result you want and select **Draft steps with DAN**; DAN shows a short ordered list. Add, edit, reorder, or remove steps, choose a start condition, then save or select **Review and run**. AI drafting needs an OpenRouter or Gemini key. Runs require confirmation. Scheduled and watched-folder workflows must be saved and explicitly enabled after reviewing their steps.

Current native workflow options:

- Start conditions: manual, interval schedule (1 minute to 7 days), daily schedule at a local 24-hour time, and watched-folder file created/modified events with a name pattern.
- Steps: open a website, create a Desktop folder, wait (up to 900 seconds), show a notification, and local invoice/order analysis. Steps run in the order shown.
- Type **“Analyze orders against inventory”** to choose files, review the allocation plan, and approve a local run. DAN verifies the result and shows shortages. After success, choose whether to save a Markdown report and optionally a disabled reusable workflow. The optional AI specialist creates management guidance and unsent customer drafts; order details stay local.
- Previously saved workflows with branching or advanced steps stay available to run; the simple editor does not offer graph editing for them.
- AI Agent nodes can use any enabled specialist profile selected during node configuration; otherwise they use the general workflow agent.
- Data references can use `{{trigger.key}}` and `{{nodeid.key}}` in supported fields.
- HTTP methods: GET, POST, PUT, PATCH, DELETE. Remote URLs must use HTTPS; bearer tokens can be saved in the OS credential store.
- Run history is available in the workflow panel; failed runs can be retried after confirmation.
- AI agent nodes analyze workflow input with the configured AI provider. They do not have general-purpose tools in this version.

Workflows run locally in DAN and do not require an n8n account or n8n API. This is a growing native workflow engine, not full feature parity with n8n: current nodes and integrations are limited to the list above.

## Files and desktop

| Feature | Example commands | Notes |
|---|---|---|
| Open apps | “Open Notepad” / “Launch Chrome” | App lookup is supported on Windows. |
| Open files/folders | “Open Downloads” / “Open report.pdf from Desktop” / “Open the latest PDF in Downloads” | Searches common locations; specify a name and location to narrow results. |
| Inspect windows | “Identify the current window” / “What windows are open?” | Reads open window titles on Windows. You can prefix supported desktop tasks with “Ask the workflow agent to …”; DAN routes the requested action to its built-in desktop handler. |
| Create a folder | “Create a folder named Study Notes” / “Make a folder called Projects in Documents and open it” | Defaults to Desktop unless a location is specified. |
| Create a file | “Create a text file named ideas with the text Buy milk” / “Create a Python file called hello.py” | Defaults to Desktop. Can also create common text/code types and Word documents when the optional `python-docx` package is installed. |
| Move an item to Recycle Bin | “Delete the file report from Desktop” / “Trash folder old notes from Downloads” | DAN asks for confirmation before moving a matched item. |
| Count Desktop files | “How many files are on my Desktop?” | Includes files in subfolders, within the scan limit. |
| Find/open newest download | “Find and open the most recently downloaded file” | Opens safe document/media types; for unsupported or executable types it opens the containing folder instead. |
| Summarize a Desktop file | “Summarize report.pdf” / “Read notes.txt on my Desktop” / “Describe photo.png” | Supports bounded text/Office content and images listed in `dan_files.py`; requires an AI key. Only the chosen file content is sent for that requested summary. |
| Analyze a spreadsheet | “Analyze sales.csv” / “Show metrics for budget.xlsx” | Computes row and column counts, missing cells, and numeric sum, average, minimum, and maximum locally for CSV, TSV, and XLSX files. No AI key is required and spreadsheet contents are not transmitted. Analysis is limited to 30 MB and 100,000 rows per sheet. |
| Generate a business report | “Generate a report from sales.csv” / “Create a business report for budget.xlsx” | Writes a timestamped Markdown report to Desktop with per-sheet row/column counts, missing-cell counts, and numeric metrics. Uses local calculations; supports CSV, TSV, and XLSX within DAN's analysis limits. |
| Convert documents to Markdown | “Convert resume from Downloads” / “Convert the latest PDF” / “Convert the last 4 Word files” | Converts PDF and DOCX files to `.md`. The menu action lets you pick files. |

## Screen and computer controls


- **Ask about the screen:** “Look at my screen and describe the error” / “Read the screen” / “Count the windows on my screen.” The screenshot is sent to the configured AI provider for that request.
- **Take a screenshot:** “Take a screenshot” / “Capture screen”, or choose **Screenshot** from the menu.
- **Screen actions:** “Click at 300, 200”, “Double click 300, 200”, “Right click at 300, 200”, “Scroll down 3”, “Type hello”, or “Press ctrl+s”. DAN shows a confirmation first. Available keys are restricted to common navigation/edit keys and a few shortcuts. Requires the optional `pyautogui` package.
- **Window/app controls:** “Close Chrome”, “Close chat”, or “Force close Notepad”.
- **Desktop/system shortcuts:** “Show desktop” / “Minimize all”, “Volume up”, “Volume down”, “Mute”, “Lock screen”, or “Close this window”.
- **Power actions:** “Shut down”, “Restart”, or “Put my computer to sleep”. DAN asks for confirmation; answer “yes” or “no”.

## Saved memory

- Save: **“Remember that my project is due Friday”**, **“My location is Pune”**, or **“I live in Pune.”**
- View: **“What do you remember about me?”** / **“List my memories.”**
- Forget a fact: **“Forget my project is due Friday.”**
- Forget location: **“Forget my location.”**
- Clear saved memories: **“Forget everything you remember.”**

Saved facts are stored locally by DAN.

## Gmail

Set up from the menu: **Set up Gmail**. Select a Google OAuth Desktop client JSON file and complete Google sign-in/permissions.

- Open the dashboard: choose **Email Intelligence** from DAN’s orb menu, or say **“Open Email Intelligence.”** Without Gmail credentials it shows four marked demo examples; those cannot be replied to or used for reminders.
- Search: say **“Find all unpaid invoice emails,” “Show customer enquiries that I haven’t answered,”** or **“Find emails containing meeting requests.”** The dashboard searches a bounded window of up to 100 messages from the last 90 days.
- The dashboard classifies messages, flags urgent and unanswered threads, and extracts sender, subject, possible deadlines, payment amounts, and action sentences. Categories and flags are heuristic; inspect the original message before acting.
- Use **Summarize selected** or **Daily summary** for an AI summary. Email content is sent to the configured AI provider for these summaries and for reply drafts. The daily summary covers today’s inbox messages; the voice command **“Summarize important emails from today”** also saves a Markdown report to Desktop.
- **Draft reply** uses up to eight recent messages in the selected Gmail conversation and supports Professional, Friendly, Formal, and Concise tones. Edit recipient, subject, and body, then choose **Review and send…** and explicitly confirm. Replies are threaded when Gmail provides the conversation metadata.
- **Add follow-up** stores a local reminder. Enter dates as `YYYY-MM-DD` to get overdue marking; reminder records are local and are not sent to a calendar service. Complete reminders from the dashboard.
- The local audit log stores UTC timestamps, action/status labels, and a short hash of the message ID; it does not store email text or addresses. Follow-up records include sender and subject so you can identify them later.
- Google Cloud setup: enable the Gmail API, create an OAuth client ID for a **Desktop app**, download the client JSON, and select it with **Connect Gmail**. Existing Google consent uses Gmail read-only access plus Gmail send permission for explicitly confirmed replies. Credentials are stored in Windows Credential Manager on Windows. Reconnect if Google reports missing scopes. Gmail API Python packages remain optional until you connect.

- Summarize unread messages: **“Summarize my unread emails”** or **“Summarize my inbox.”** DAN fetches up to 10 unread inbox messages and saves a Markdown report to Desktop. Requires Gmail setup and an AI key.
- Draft a contextual reply: **“Draft a reply to the latest email saying I can attend Friday”** or **“Reply to Project update about asking for the new deadline.”** DAN looks only through up to 10 unread inbox messages, asks the configured AI provider to draft using the selected message, and opens the existing review dialog. The email is not sent until you confirm it. Requires Gmail setup and an AI key.
- Draft an email: **“Compose email to name@example.com about rescheduling our meeting.”**
- Provide exact text: **“Draft email to name@example.com subject Meeting update body The meeting starts at 3 PM.”**
- Sending requires reviewing the recipient, subject, and full body in a confirmation dialog. No email is sent until **Send email** is chosen.

## Optional packages

- Install a named PyPI package by voice, for example **“DAN, install package requests”**. DAN validates the package name and asks before pip downloads and installs it. **“Install requirements”** opens a picker for `requirements.txt`, displays all parsed packages, and asks before installing; pip flags, URLs, and local/VCS dependencies are rejected. The approved-package menu remains available.

## API and voice settings

- Choose **Set API keys (OpenRouter / Gemini / Tavily)** from the menu. OpenRouter/Gemini power cloud AI chat, project generation, code suggestions, and workflow drafting. Tavily is optional for web research.
- Choose **Set up local AI (Ollama)** to make a local model the first provider, with configured cloud providers as fallback. Install Ollama separately, then run `ollama pull qwen2.5-coder:3b` (default). The local API is restricted to localhost; web searches and image requests skip this text-only model. Clear the model name in setup to disable local AI.
- Local model choice depends on hardware. `qwen2.5-coder:1.5b` is smaller and quicker; `qwen2.5-coder:3b` is a compact coding balance; `qwen2.5-coder:7b` uses more memory and may produce stronger code. The downloaded model sizes are about 986 MB, 1.9 GB, and 4.7 GB respectively.
- **Learning examples:** enable **Opt in to learning examples** from the tray/orb menu to store chat pairs locally as unapproved drafts. Correct recognized speech with **Correct voice transcript** on a user message; speech corrections are stored separately. Use **Review / export learning examples** to approve, edit, delete, and export approved chat pairs to JSONL. Voice corrections are not included in the chat fine-tuning export. Capture is off by default; the JSONL file contains user content, so review it before sharing with a training service. This collects examples only; it does not automatically train or modify the model.
- Voice controls: **Listen now**, **Calibrate microphone**, **Wake word: Hey DAN**, and **Mute DAN’s voice** are in the orb/tray menu or chat panel.
- Other menu actions include hiding DAN when idle and quitting DAN.

## Limits and where actions live

- DAN is a desktop assistant rather than a command-line shell; it does not support arbitrary terminal commands.
- Code editing and skill installation use the **Coding Assistant** panel, not a spoken natural-language command.
- Workflow creation and graph editing use the **Workflow Automations** panel. The editor has the node types listed above; it does not currently provide all n8n integrations or node features.
- Specialist agent creation and profile management use **Agent Studio**. DAN routes a task to a specialist when the command names that agent, such as “Ask my diagnostics agent to …”.
- Gmail, screen actions, and AI features require their respective setup or optional packages.
- The command examples are based on the current code. If a phrase is not recognized, try the menu action or rephrase it with the feature’s explicit verb (for example, “convert”, “summarize”, “open”, or “set a timer”).
