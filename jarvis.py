
"""Desktop Jarvis launcher.

Gmail is optional. Set up Gmail from the orb menu with a Google Cloud OAuth
Desktop client JSON file, then review Google's consent screen. The Gmail API
and screen-control packages are optional:
pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib
pip install pyautogui

Say "summarize my emails" (or "summarize my unread emails") to summarize up to ten unread inbox messages.
Email contents are sent to the configured AI provider for that requested
summary. Jarvis saves a formatted Markdown report on your Desktop. Say
"compose email to name@example.com about ..." to draft a message;
Jarvis shows the recipient, subject, and body and sends only after you confirm.

For screen tasks, say "look at my screen and ..." to share a screenshot with
the configured AI provider. Say "click at 300, 200", "type ...", "press ...",
or "scroll down" to request a screen action; every action requires confirmation.
Say "how many files are on my desktop?" for a local file count or "find the most
recent downloaded file and open it" to open the latest safe document.

Memories explicitly saved with "remember ..." are stored in the local
.jarvis_memory.sqlite3 database. On first use, Jarvis migrates saved facts from
the earlier .jarvis_memory.json file and leaves that file in place.

The tray and orb menus include an allowlisted Python package installer; each
install shows the exact package and requires confirmation.

For Telegram two-way calls, choose "Set up Telegram calls" and install the
listed optional packages through the approved-package installer. Create API
credentials at https://my.telegram.org/apps and use a separate Telegram
account for JARVIS. JARVIS stores the API hash in Windows Credential Manager
and a reusable account session in your Windows user profile only after you
confirm. Sign-in codes and two-step passwords are entered in local prompts;
never share them in chat. Incoming calls require approval by default; enable
the warned "Auto-answer incoming Telegram calls" option to answer all callers
automatically. Outgoing calls require confirmation. Telegram calls have no
per-minute charge but use internet data. Call audio is transcribed locally and
summarized after hang-up; Jarvis's existing AI provider may receive transcripts
for command handling, and neural voice replies use Edge TTS.
This is an experimental user-account integration, not the official Telegram
Bot API.

For Android screen control, install Android Platform Tools and scrcpy, connect
the phone over USB, enable USB debugging, and approve the PC on the phone.
Choose "Control Android phone" from the tray or orb menu to start the mirror.
Use the mirror manually for phone apps, calls, messages, media, and
notifications. Do not share the Telegram session file.
"""
import ctypes, os, sys

from jarvis_core import *
from jarvis_voice import *
from jarvis_ui import *


def main():
    if SYSTEM == "Windows":
        try:   # so the taskbar / tray shows the Jarvis icon instead of Python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("jarvis.desktop.assistant")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    if os.path.exists(ICON_ICO):
        app.setWindowIcon(QIcon(ICON_ICO))
    elif os.path.exists(ICON_PNG):
        app.setWindowIcon(QIcon(ICON_PNG))
    dog = Dog()
    dog.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())




