# Jarvis features and commands

This guide reflects the features wired into the current Jarvis code. Spoken phrases are examples of the supported command patterns; say them to Jarvis or use **Type a command** from the orb/tray menu. Some features open a panel or ask for confirmation before acting.

## Quick access

Right-click the Jarvis orb or tray icon to open the menu. Main menu actions include:

- **Open chat** — open the chat panel.
- **Listen now** — push-to-talk; also available from the chat microphone button. Say **“Hey DAN”** to start hands-free listening; **“Hey Jarvis”** remains a command prefix when using push-to-talk.
- **Build a program or website** — open the project builder.
- **Edit a code file** — open the coding assistant.
- **Create a workflow** — open the native workflow editor.
- **Agent Studio** — create, edit, enable, disable, and try specialist agents.
- **Experimental 3D hologram & hand control** — import a local OBJ model and optionally steer its wireframe with a webcam.
- **To-do list**, **Screenshot**, **Convert PDF/Word → .md**, and the setup actions described below.
- **Type a command** — enter any of the voice/text commands below without speaking.

## Conversation, study, and research

| Feature | Example commands | Notes |
|---|---|---|
| General AI chat | “Explain how a heat pump works” / “What is a hash table?” | Needs an OpenRouter or Gemini key. |
| Study tutor | “Solve this circuit problem” / “Derive the equation” / “Explain this question” | For a question visible on screen, use “snip” or “look at my screen and explain this.” |
| Web research | “Research recent battery recycling methods” / “Search the web for …” / “Look into …” | Needs an AI key for an AI answer. Tavily can provide web results when configured; otherwise the model’s web search or a Google fallback is used. |
| Google search | “Search for … on Google” / “Open Google and search for …” | Opens the browser. |
| YouTube | “Search YouTube for …” / “Play … on YouTube” / “Open YouTube” | Search opens results; play attempts to open a matching video. |
| Current time/date | “What time is it?” / “What’s today’s date?” | Local machine time/date. |
| Joke / avatar | “Tell me a joke” / “Dance” / “Overload” / “Good night” | “Good night” or “standby” puts Jarvis into its sleep state. |

## Project building and code editing

### Build a starter project

- Say **“Build a website for …”** or **“Create a Python program that …”** to have the Coding Agent generate and save it to Desktop, then review the source and preview in Project Builder.
- Or choose **Build a program or website** from the menu, describe the project, add context, then choose **Generate and save to Desktop**.
- Current project builder output types are static HTML/CSS/JavaScript websites and Python starter programs. Review generated files before using them; Jarvis does not run generated Python code automatically.

### Edit an existing code file

1. Choose **Edit a code file** from the orb/tray menu.
2. Choose an existing source file, optionally add a project folder for neighboring-file context, describe the requested change, and optionally select installed skills.
3. Choose **Suggest changes**, inspect the diff, then choose **Apply reviewed edit** to write it.
4. Choose **Roll back latest edit** to restore the saved backup. Rollback stops if the file has changed since Jarvis applied the edit.

The coding assistant is a regular taskbar window with the Jarvis icon, so it can sit behind other apps. While an install or edit request is running, closing the window minimizes it and the background work continues; reopen it from the Jarvis tray menu. Quitting Jarvis ends background work.

The coding assistant detects languages from file extensions, including Python, JavaScript/React, TypeScript/React, Java, Kotlin, C, C++, C#, Go, Rust, Ruby, PHP, Swift, Scala, Shell, PowerShell, SQL, HTML, CSS/SCSS/Sass/Less, Vue, Svelte, Dart, Lua, R, Julia, Elixir, Haskell, Perl, JSON, YAML, TOML, XML, Markdown/MDX, Gradle, Makefile, Terraform, Protocol Buffers, and GraphQL. It edits one existing text file per proposal. Files up to 200,000 characters are supported; larger files still need to be split or reduced. For files above 80,000 characters Jarvis proposes exact, reviewable text replacements instead of regenerating the whole file.

### Install and use coding skills

- In the coding assistant, paste a **public GitHub repository URL** into **Install skill from public GitHub repo** and choose **Install skill**. Jarvis installs every valid skill folder containing a `SKILL.md` in that repository.
- To install just one skill, use a folder-specific URL such as `https://github.com/owner/repo/tree/main/path/to/skill`.
- Select one or more installed skills in the list before requesting a code edit.
- Skills are loaded as text guidance. Jarvis does not run the installed skill's scripts or code. Local skills are stored under `~/.jarvis_skills`.

Edits require an AI key. Backups and edit history are stored under `~/.jarvis_code_backups`.

Website builds save complete source files under a project folder on the Desktop. Select a file to view all of its source, then use **Copy full source** or **Open selected file**. Chat replies containing fenced code have a **Send code to Project Builder** button that saves the code to Desktop and loads it into the source viewer. For HTML, choose **Preview website in browser** to open the local `index.html` in the default browser. **“Show me the preview”** reopens the latest website built during the current Jarvis session.

### Specialist AI agents

Choose **Agent Studio** from the orb/tray menu, or say **“Manage agents”**. Jarvis includes Morning Briefing, Automation, Coding, Diagnostics, Optimization, and Stock News and Finance profiles. You can edit their instructions, enable web search for a profile, disable profiles, and create up to 50 profiles total. Ask a specialist explicitly by name, for example:

- “Ask my morning briefing agent to summarize today's major science news.”
- “Ask my diagnostics agent to explain this error: …”
- “Ask my optimization agent to suggest ways to improve this process.”
- “Ask my stock news and finance agent for today's company news.”
- “Ask my coding agent to fix …” opens Coding Assistant with the request prefilled; choose the file, review the proposed diff, then apply or roll it back.
- “Ask my automation agent to create a workflow that …” opens the workflow editor and drafts a graph for review.
- “Ask my workflow agent to …” or “Ask the workflow agent to …” also routes to Automation. Clear requests about debugging, optimization, or finance/news can route to the matching enabled specialist without naming it.

Custom agent profiles are saved locally in `~/jarvis_agents.json`. Running agents requires an OpenRouter or Gemini key. Web search is optional per profile. The morning briefing profile has no calendar connection, so it cannot see a personal schedule. The finance profile is for educational news summaries and does not provide personalized buy/sell instructions. Agent-prefixed requests for supported Desktop actions run through Jarvis's existing handlers. Coding and workflow requests open their review-first editors; other specialists provide analysis rather than unrestricted access to files or applications.

## Native workflow automations

Choose **Create a workflow** from the orb/tray menu. Describe a workflow in the editor and select **Draft workflow**; review the graph, configure and connect nodes, then save or use **Review and run**. AI drafting needs an OpenRouter or Gemini key. Nothing runs until a manual run is confirmed. Schedule and folder triggers need the workflow to be saved and enabled; enabling asks for confirmation.

Current native workflow options:

- Triggers: manual, interval schedule (1 minute to 7 days), and watched-folder file created/modified events with a name pattern.
- Nodes: open a website, create a Desktop folder, wait, show a notification, set data, if/else branching, HTTP request, and AI agent.
- AI Agent nodes can use any enabled specialist profile selected during node configuration; otherwise they use the general workflow agent.
- Data references can use `{{trigger.key}}` and `{{nodeid.key}}` in supported fields.
- HTTP methods: GET, POST, PUT, PATCH, DELETE. Remote URLs must use HTTPS; bearer tokens can be saved in the OS credential store.
- Run history is available in the workflow panel; failed runs can be retried after confirmation.
- AI agent nodes analyze workflow input with the configured AI provider. They do not have general-purpose tools in this version.

Workflows run locally in Jarvis and do not require an n8n account or n8n API. This is a growing native workflow engine, not full feature parity with n8n: current nodes and integrations are limited to the list above.

## Files and desktop

| Feature | Example commands | Notes |
|---|---|---|
| Open apps | “Open Notepad” / “Launch Chrome” | App lookup is supported on Windows. |
| Open files/folders | “Open Downloads” / “Open report.pdf from Desktop” / “Open the latest PDF in Downloads” | Searches common locations; specify a name and location to narrow results. |
| Inspect windows | “Identify the current window” / “What windows are open?” | Reads open window titles on Windows. You can prefix supported desktop tasks with “Ask the workflow agent to …”; Jarvis routes the requested action to its built-in desktop handler. |
| Create a folder | “Create a folder named Study Notes” / “Make a folder called Projects in Documents and open it” | Defaults to Desktop unless a location is specified. |
| Create a file | “Create a text file named ideas with the text Buy milk” / “Create a Python file called hello.py” | Defaults to Desktop. Can also create common text/code types and Word documents when the optional `python-docx` package is installed. |
| Move an item to Recycle Bin | “Delete the file report from Desktop” / “Trash folder old notes from Downloads” | Jarvis asks for confirmation before moving a matched item. |
| Count Desktop files | “How many files are on my Desktop?” | Includes files in subfolders, within the scan limit. |
| Find/open newest download | “Find and open the most recently downloaded file” | Opens safe document/media types; for unsupported or executable types it opens the containing folder instead. |
| Summarize a Desktop file | “Summarize report.pdf” / “Read notes.txt on my Desktop” / “Describe photo.png” | Supports bounded text/Office content and images listed in `dan_files.py`; requires an AI key. Only the chosen file content is sent for that requested summary. |
| Convert documents to Markdown | “Convert resume from Downloads” / “Convert the latest PDF” / “Convert the last 4 Word files” | Converts PDF and DOCX files to `.md`. The menu action lets you pick files. |

## Screen and computer controls

### Experimental hologram and hand control

- Open **Experimental 3D hologram & hand control** from the tray/orb menu, or say **“Open hologram”** / **“Jarvis, import a 3D model.”** Import a local `.obj` file.
- To use gestures, install the approved optional packages **opencv-python** and **mediapipe**, then press **Start webcam session** and confirm the camera prompt. The webcam remains off until confirmed; frames are processed locally, are not saved, and are not sent to an AI provider. Close the hologram window or press **Stop webcam session** to stop capture.
- Move one hand to steer rotation and depth; pinch to zoom. Hold both hands open to pause control (neutral). This is experimental and currently supports local OBJ wireframe preview only, not GLB/GLTF or a physical holographic display.

- **Ask about the screen:** “Look at my screen and describe the error” / “Read the screen” / “Count the windows on my screen.” The screenshot is sent to the configured AI provider for that request.
- **Take a screenshot:** “Take a screenshot” / “Capture screen”, or choose **Screenshot** from the menu.
- **Screen actions:** “Click at 300, 200”, “Double click 300, 200”, “Right click at 300, 200”, “Scroll down 3”, “Type hello”, or “Press ctrl+s”. Jarvis shows a confirmation first. Available keys are restricted to common navigation/edit keys and a few shortcuts. Requires the optional `pyautogui` package.
- **Window/app controls:** “Close Chrome”, “Close chat”, or “Force close Notepad”.
- **Desktop/system shortcuts:** “Show desktop” / “Minimize all”, “Volume up”, “Volume down”, “Mute”, “Lock screen”, or “Close this window”.
- **Power actions:** “Shut down”, “Restart”, or “Put my computer to sleep”. Jarvis asks for confirmation; answer “yes” or “no”.

## Timers and to-do list

| Feature | Example commands |
|---|---|
| Start timer | “Set a timer for 10 minutes” / “Remind me in 30 seconds to check the oven” / “Start a Pomodoro” |
| Check timers | “Show timers” / “How much time is left?” |
| Cancel timers | “Cancel all timers” / “Stop the timer” |
| Add task | “Add buy notebooks to my tasks” / “Remind me to submit the lab report” |
| Show tasks | “Show my to-do list” / “What do I need to do?” |
| Complete task | “Mark submit the lab report done” / “I finished buy notebooks” |
| Remove task | “Remove buy notebooks from my tasks” |
| Clear completed tasks | “Clear completed tasks” |

Timers are for the current Jarvis session; the to-do list is saved locally.

## Saved memory

- Save: **“Remember that my project is due Friday”**, **“My location is Pune”**, or **“I live in Pune.”**
- View: **“What do you remember about me?”** / **“List my memories.”**
- Forget a fact: **“Forget my project is due Friday.”**
- Forget location: **“Forget my location.”**
- Clear saved memories: **“Forget everything you remember.”**

Saved facts are stored locally by Jarvis.

## Gmail

Set up from the menu: **Set up Gmail**. Select a Google OAuth Desktop client JSON file and complete Google sign-in/permissions.

- Summarize unread messages: **“Summarize my unread emails”** or **“Summarize my inbox.”** Jarvis fetches up to 10 unread inbox messages and saves a Markdown report to Desktop. Requires Gmail setup and an AI key.
- Draft an email: **“Compose email to name@example.com about rescheduling our meeting.”**
- Provide exact text: **“Draft email to name@example.com subject Meeting update body The meeting starts at 3 PM.”**
- Sending requires reviewing the recipient, subject, and full body in a confirmation dialog. No email is sent until **Send email** is chosen.

## Spotify and optional packages

- Set up Spotify from the menu: **Set up Spotify**; provide a Spotify Client ID and finish browser sign-in. Playback controls require an available Spotify device; some playback features require Premium.
- Commands: **“Play [song/artist/playlist/album]”**, **“Pause Spotify”**, **“Resume music”**, **“Next song”**, **“Previous track”**, **“What’s playing?”**, **“Repeat this song”**, **“Loop this playlist”**, **“Turn repeat off.”**
- Install a named PyPI package by voice, for example **“Jarvis, install package requests”**. Jarvis validates the package name and asks before pip downloads and installs it. **“Install requirements”** opens a picker for `requirements.txt`, displays all parsed packages, and asks before installing; pip flags, URLs, and local/VCS dependencies are rejected. The approved-package menu remains available.

## Telegram calls and Android control

- Choose **Set up Telegram calls** and install the listed optional packages using **Install approved Python package**. Create Telegram API credentials at [my.telegram.org/apps](https://my.telegram.org/apps) and use a separate Telegram account for JARVIS, not your personal account.
- The API hash is stored in Windows Credential Manager. After local confirmation, Telethon saves a reusable session file in your Windows user profile. This session grants access to the dedicated Telegram account; never share the session file, OTP, two-step password, or API hash.
- Incoming calls ask for PC approval by default. Enable **Auto-answer incoming Telegram calls** to answer all callers; enabling it requires a warning confirmation and the setting persists. Outgoing calls require a separate confirmation. **Call Telegram contact** accepts an `@username` or numeric user ID; **Hang up Telegram call** ends the active call, and **Disconnect Telegram calls** ends the client connection without deleting its saved session.
- Telegram calls have no per-minute charge but use internet data. Voice is transcribed locally and summarized in JARVIS chat after hang-up; JARVIS's configured AI provider may receive the transcript for command handling, and neural voice replies use Edge TTS. This is an experimental user-account integration, not the official Telegram Bot API.
- For laptop-to-phone screen control, choose **Control Android phone**, connect by USB, enable Android USB debugging, and approve this PC on the phone. The scrcpy mirror is manual; JARVIS does not silently send texts or place calls.

## API and voice settings

- Choose **Set API keys (OpenRouter / Gemini / Tavily)** from the menu. OpenRouter/Gemini power cloud AI chat, project generation, code suggestions, and workflow drafting. Tavily is optional for web research.
- Choose **Set up local AI (Ollama)** to make a local model the first provider, with configured cloud providers as fallback. Install Ollama separately, then run `ollama pull qwen2.5-coder:3b` (default). The local API is restricted to localhost; web searches and image requests skip this text-only model. Clear the model name in setup to disable local AI.
- Local model choice depends on hardware. `qwen2.5-coder:1.5b` is smaller and quicker; `qwen2.5-coder:3b` is a compact coding balance; `qwen2.5-coder:7b` uses more memory and may produce stronger code. The downloaded model sizes are about 986 MB, 1.9 GB, and 4.7 GB respectively.
- **Learning examples:** enable **Opt in to learning examples** from the tray/orb menu to store chat pairs locally as unapproved drafts. Correct recognized speech with **Correct voice transcript** on a user message; speech corrections are stored separately. Use **Review / export learning examples** to approve, edit, delete, and export approved chat pairs to JSONL. Voice corrections are not included in the chat fine-tuning export. Capture is off by default; the JSONL file contains user content, so review it before sharing with a training service. This collects examples only; it does not automatically train or modify the model.
- Voice controls: **Listen now**, **Calibrate microphone**, **Wake word: Hey DAN**, **Mute Jarvis’s voice**, and voice selection are in the orb/tray menu or chat panel.
- Other menu actions include changing the avatar, hiding Jarvis when idle, opening timers, and quitting Jarvis.

## Limits and where actions live

- Jarvis is a desktop assistant rather than a command-line shell; it does not support arbitrary terminal commands.
- Code editing and skill installation use the **Coding Assistant** panel, not a spoken natural-language command.
- Workflow creation and graph editing use the **Workflow Automations** panel. The editor has the node types listed above; it does not currently provide all n8n integrations or node features.
- Specialist agent creation and profile management use **Agent Studio**. Jarvis routes a task to a specialist when the command names that agent, such as “Ask my diagnostics agent to …”.
- Gmail, Spotify, Telegram calls, screen actions, and AI features require their respective setup or optional packages.
- The command examples are based on the current code. If a phrase is not recognized, try the menu action or rephrase it with the feature’s explicit verb (for example, “convert”, “summarize”, “open”, or “set a timer”).
