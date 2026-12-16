# DAN feature cleanup

Removed Spotify and dedicated entertainment commands, Telegram calls, the phone voice page, Android mirroring, hologram and hand gestures, personal timers and tasks, extra voice choices, and decorative file and chat animations. These paths were inherited from JARVIS and sit outside DAN’s competition scope.

The DAN coin still pulses while listening. Voice uses the default Ryan profile. The existing wake phrase still works. Workflow schedules and waits remain available. Existing local settings and data are left in place.

## Reproduce

Launch with `python dan.py`. Open the coin and tray menus and check that the removed entries are gone. Open Chat, Agent Studio and Create a workflow. For the file deletion prompt, use a disposable test file and choose No. The file should still exist.

Workflow execution and specialist behavior are deferred to the stabilization pass.
