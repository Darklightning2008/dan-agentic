# Windows Copilot key

Start DAN with python dan.py and allow microphone access. With another app
focused, tap the Copilot key (Win+Shift+F23). DAN should show Listening and
accept one spoken command. Hold the key to check repeat suppression.
Quit DAN and check that normal Windows behavior returns.

DAN registers the shortcut while running. If registration fails, a Windows
keyboard hook handles only that chord and forwards unrelated events without
recording them. Calculator is no longer bound. Devices remapped to a different
shortcut or where Windows blocks interception may require the chat mic.

Run python -m unittest discover -s tests -p test_copilot_key.py -v on Windows.
Tests simulate registration, dispatch, reserved-key fallback, modifier checks,
repeat suppression and cleanup. Hardware and microphone checks are manual.
