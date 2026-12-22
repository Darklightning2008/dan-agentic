"""Per-user local preferences and verified app-name mappings."""
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def setting(home, category, key, *, value=None, delete=False):
    with closing(sqlite3.connect(Path(home) / "agent-memory.sqlite3", timeout=2)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS memory (category TEXT, key TEXT, value TEXT, PRIMARY KEY(category,key))")
        if delete:
            db.execute("DELETE FROM memory WHERE category=? AND key=?", (category, key))
        elif value is not None:
            db.execute("INSERT OR REPLACE INTO memory VALUES(?,?,?)", (category, key, value))
        else:
            row = db.execute("SELECT value FROM memory WHERE category=? AND key=?", (category, key)).fetchone()
            return row[0] if row else None


def invoice_folder(home):
    try:
        saved = setting(home, "preference", "invoice_folder")
    except sqlite3.Error:
        saved = None
    return Path(saved) if saved else Path.home() / "Downloads"


def preference_command(home, text):
    text = text.strip().rstrip("?")
    match = re.fullmatch(r"remember my invoice folder(?: is| as)?\s+(.+)", text, re.I)
    try:
        if match:
            folder = Path(match[1].strip().strip('"')).expanduser()
            if not folder.is_absolute() or not folder.is_dir():
                return "Give me the full path to an existing invoice folder."
            setting(home, "preference", "invoice_folder", value=str(folder))
            return f"I'll look for invoices in {folder}."
        if text.casefold() == "forget my invoice folder":
            setting(home, "preference", "invoice_folder", delete=True)
            return "Invoice folder preference cleared."
        if text.casefold() == "what do you remember":
            folder = setting(home, "preference", "invoice_folder")
            return f"Your saved invoice folder is {folder}." if folder else "You have no saved invoice folder."
    except sqlite3.Error:
        return "I couldn't access your local preferences."


def launch_known_app(home, key, discover, launch, verify):
    # Persist the display name only. Resolve targets from the current installed-app index.
    try:
        saved = setting(home, "launch", key)
    except sqlite3.Error:
        saved = None
    from dan_core import get_app_index
    if saved:
        matches = [item for item in get_app_index() if item[0] == saved]
        if len(matches) == 1 and launch(matches[0]):
            return matches[0], True
    hit = discover(key)
    ok = bool(hit and launch(hit))
    try:
        if ok and verify(hit[0]):
            setting(home, "launch", key, value=hit[0])
        elif saved:
            setting(home, "launch", key, delete=True)
    except sqlite3.Error:
        pass
    return hit, ok


def invoice_checkpoint(home, run_id, stage, message=""):
    import json
    setting(home, "invoice_run", run_id, value=json.dumps([stage, message]))


def interrupted_invoices(home, text):
    import json
    if text.casefold() == "show interrupted invoices":
        with closing(sqlite3.connect(Path(home) / "agent-memory.sqlite3")) as db:
            exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='memory'").fetchone()
            runs = db.execute("SELECT key,value FROM memory WHERE category='invoice_run'").fetchall() if exists else []
        return "\n".join(f"{key}: {json.loads(value)[0]}" for key, value in runs) or "No interrupted invoices."
    match = re.fullmatch(r"resume invoice ([0-9a-f]{32})", text, re.I)
    if match:
        key = match[1].lower()
        saved = setting(home, "invoice_run", key)
        if not saved:
            return "No pending invoice run with that ID."
        stage, message = json.loads(saved)
        if stage == "report ready":
            return message
        return "Analysis was interrupted before a result was saved. Request a new invoice analysis to review and run it."


def dispatch_repeatable(home, command, routes):
    """Cache only the selected handler. Each call supplies live arguments and tools."""
    import hashlib
    import time

    key = hashlib.sha256(command.encode("utf-8")).hexdigest()
    cached = None
    db = None
    try:
        try:
            db = sqlite3.connect(Path(home) / "agent-memory.sqlite3", timeout=0.1)
            db.execute("CREATE TABLE IF NOT EXISTS command_routes_v1 "
                       "(key TEXT PRIMARY KEY, route TEXT, uses INTEGER, last_used REAL)")
            row = db.execute("SELECT route FROM command_routes_v1 WHERE key=?", (key,)).fetchone()
            cached = row[0] if row else None
        except sqlite3.Error:
            pass
        order = ([cached] if cached in routes else []) + [route for route in routes if route != cached]
        for route in order:
            handler, args = routes[route]
            if handler(*args):
                if db is not None:
                    try:
                        db.execute("INSERT INTO command_routes_v1 VALUES (?,?,1,?) ON CONFLICT(key) "
                                   "DO UPDATE SET route=excluded.route, uses=uses+1, last_used=excluded.last_used",
                                   (key, route, time.time()))
                        db.execute("DELETE FROM command_routes_v1 WHERE key IN (SELECT key FROM "
                                   "command_routes_v1 ORDER BY last_used DESC LIMIT -1 OFFSET 512)")
                        db.commit()
                    except sqlite3.Error:
                        pass
                return True
        return False
    finally:
        if db is not None:
            db.close()


def workflow_phrase(home, phrase, workflow_id=None):
    """Remember a reviewed workflow by its normalized spoken or typed request."""
    import hashlib
    normalized = " ".join(phrase.casefold().strip(" .!?").split())
    if not normalized:
        return None
    key = hashlib.sha256(normalized.encode()).hexdigest()
    try:
        return setting(home, "workflow_phrase", key, value=workflow_id)
    except sqlite3.Error:
        return None
