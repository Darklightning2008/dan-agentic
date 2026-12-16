# Jarvis project handoff context

Use this file to continue work in another AI session. It summarizes the user's goals and recent implementation state; inspect the source before making further changes.

## Project

- Workspace: `C:\dev\JARVIS\JARVIS`
- App: Jarvis, a Python desktop assistant using PySide6.
- Main entry points: `dan.py`, `dan_core.py`, `dan_ui.py`, `dan_ai.py`.
- Feature reference: `FEATURES_AND_COMMANDS.md`.
- Preserve all existing and uncommitted work. The current working tree is dirty; do not reset, clean, or overwrite unrelated changes.

## User's larger goals

1. Make Jarvis generate and edit code in multiple languages, install/use repository skills, show complete code, and offer review/rollback.
2. Add custom specialist agents managed by Jarvis: briefing, automation, coding, diagnostics, optimization, finance/news, and user-created agents.
3. Expand workflow automations toward n8n capabilities. The user selected connecting to n8n as the preferred engine earlier; inspect `dan_n8n.py` and workflow UI before assuming feature parity.
4. Route tasks to an appropriate enabled agent and let Jarvis complete supported work through its existing desktop, coding, and workflow features.
5. Improve desktop UI usability, including source viewing, website preview, and opening generated work in a browser.
6. Add a local LLM because OpenRouter requests sometimes fail.

## Recent implementation state

### Agents and workflow routing

- `dan_agents.py` defines built-in specialist profiles and local custom profiles saved as `~/jarvis_agents.json`.
- Agent Studio in `dan_ui.py` lets the user edit/enable/disable built-ins, create/delete custom agents, and try a profile.
- `dan_core.py` supports explicit specialist requests, including “Ask the workflow agent …” and some automatic specialist routing.
- Coding requests open the Coding Assistant; workflow creation opens/drafts in the graph workflow editor; supported agent-prefixed Desktop actions are routed through Jarvis's existing command handlers.
- Workflow AI nodes can select specialist profiles. A workflow `home` propagation issue was fixed so profile nodes can load the local agent settings.
- These are managed role profiles, not unrestricted independent agents: many profiles return analysis, while coding/workflow/desktop actions go through Jarvis's existing tools and review flows.

### Code generation, transfer, and preview

- Natural prompts such as “make a calculator”, “build a website”, and “create a Python program” route to Project Builder and start generation.
- Project Builder saves generated files to a fresh Desktop folder and displays the full selected source file.
- Project Builder has **Copy full source**, **Open selected file**, and **Preview website in browser** controls. HTML preview opens a local file URI in the default browser.
- Assistant messages containing fenced code expose **Send code to Project Builder**. Clicking saves the extracted block under a new Desktop folder and loads it in the builder. HTML blocks can be previewed; common CSS/JS blocks are combined with HTML for preview.
- “Where is the code?” opens recent chat code in Project Builder. “Show me the preview” can transfer the latest HTML block and open its browser preview.
- Chat response token budget was raised from 300 to 1600 to reduce ordinary response truncation. Large project generation should go through Project Builder, not chat.
- Preview runs page scripts in the browser only after the user requests preview. Generated Python is never run automatically.

### Local AI / Ollama

- `dan_ai.py` now has an Ollama provider using the local `/api/chat` endpoint, restricted to `localhost`, `127.0.0.1`, or `::1`.
- `dan_ui.py` adds **Set up local AI (Ollama)** to the tray and orb menus. It sets Ollama as first provider, with configured OpenRouter/Gemini as fallback. Clearing the model field disables Ollama.
- Default local model: `qwen2.5-coder:3b`. Setup displays the command `ollama pull qwen2.5-coder:3b`; Ollama itself is not installed by Jarvis.
- Web-search and image tasks skip this text-only local model and continue to configured cloud providers if available.
- Model recommendation from official Ollama listing: 1.5B (~986 MB) is smaller/faster, 3B (~1.9 GB) is a compact coding balance, and 7B (~4.7 GB) is larger and may provide better output. Speed depends on the user's hardware.
- Official references: [Qwen2.5-Coder model sizes](https://ollama.com/library/qwen2.5-coder), [Ollama chat API](https://docs.ollama.com/api/chat).

### Opt-in local learning examples

- `dan_learning.py` stores local chat and voice correction examples in `~/jarvis_learning.json`.
- Jarvis has a default-off **Opt in to learning examples** menu option. When enabled, new user/assistant chat pairs are stored as unapproved drafts.
- User chat messages show **Correct voice transcript**, which stores the corrected text as a separate voice example.
- **Review / export learning examples** lets the user approve, edit, or delete examples and export approved chat pairs to JSONL. Voice corrections are excluded from chat fine-tuning JSONL.
- This is data collection/export only, not automatic fine-tuning. Review and redact exported data before uploading to any training provider.

### Hologram removal

- The experimental OBJ hologram and webcam hand controls were removed from `dan_ui.py` and `dan_core.py`; `dan_hologram.py` was deleted.
- The hologram menu and voice routes are gone. Its exclusive optional packages, `opencv-python` and `mediapipe`, were removed from the approved package installer. `numpy` remains for voice and Telegram features.
- The separate Android phone mirror, screenshot, and screen-control features remain.

### Other recent code/features

- Coding Assistant supports a broad language list, project folder context, skill checkboxes/repo installation, large-file patch mode, reviewed diffs, backups, and rollback.
- GitHub skill installer supports installing all valid skill folders and skips unsafe paths/symlinks.
- Project builder includes a retry for invalid generated project JSON.
- Native workflow editor supports triggers, graph nodes, history, HTTP credentials, and specialist agent nodes; it is not full n8n parity.
- The working tree also has Telegram-related changes/files (`dan_telegram.py`, `tests/test_dan_telegram.py`) and other modifications that may belong to earlier tasks. Preserve these.

## Current known limits / cautions

- Jarvis's Desktop access is through bounded existing features and explicit commands, not unrestricted filesystem access.
- Custom agent profiles primarily supply instructions. Do not claim they have arbitrary tools unless implemented.
- Editing files remains review-first; workflow save/enable and risky desktop actions use existing confirmations.
- Local Ollama setup configures the provider but requires the user to install Ollama and pull a model.
- Local-first mode may send a request to configured cloud providers if Ollama fails. Tell the user this if discussing privacy/fallback behavior.
- Windows smoke verification for hologram removal (2026-12-14): Python 3.14.0. Main-module imports and `py_compile` passed. The `dan.py` entry point was launched with a disposable-profile Python wrapper (voice muted, wake word disabled, network access stubbed), and the Jarvis window appeared. Qt key events submitted the sanitized local command “What time is it?” and received a local reply. Computer Use could not bind the Python-launched window for live menu inspection; source search confirmed hologram controls and routes are absent. A full test suite was not run.

## Useful commands for the user

```powershell
ollama pull qwen2.5-coder:3b
```

In Jarvis, right-click the orb or tray icon and select **Set up local AI (Ollama)**, then enter the model name.

## Suggested next step for the next AI

Read `git status --short`, `git diff --check`, and inspect relevant diffs before continuing. Verify the Ollama fallback behavior and code-transfer UI if the user asks for validation. Follow the user's instruction not to run tests unless they explicitly ask to test/verify.
