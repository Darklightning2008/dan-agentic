
"""Desktop DAN launcher.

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
"""
import ctypes, os, sys

from dan_core import *
from dan_voice import *
from dan_ui import *


def main():
    if SYSTEM == "Windows":
        try:   # so the taskbar / tray shows the DAN icon instead of Python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("dan.desktop.assistant")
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
