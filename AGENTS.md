# JARVIS development

- Preserve the existing Windows and PySide6 behavior. Trace the current command, agent, or workflow path before changing it.
- Use a branch per task and agree on file ownership before Codex or Copilot edits shared modules.
- Keep keys, tokens, local settings, personal data, session files, and generated logs out of Git. Use sanitized fixtures for tests.
- Preserve approval prompts and file backup or rollback behavior. Stub external services and desktop side effects for tests.
- Document how to reproduce the change and what you verified. The other teammate reviews the pull request before it reaches main.
