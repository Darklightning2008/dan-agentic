"""User-controlled, local-only SQLite memory for Jarvis."""

import json
import os
import sqlite3
import threading


MEMORY_FILE = os.path.join(os.path.expanduser("~"), ".jarvis_memory.json")
_LOCK = threading.RLock()
_MAX_FACT_LENGTH = 300
_MAX_LOCATION_LENGTH = 160


def _database_path():
    base, _ = os.path.splitext(MEMORY_FILE)
    return base + ".sqlite3"


def _read_legacy_file():
    if not os.path.exists(MEMORY_FILE):
        return {"location": "", "facts": []}
    try:
        with open(MEMORY_FILE, encoding="utf-8") as memory_file:
            data = json.load(memory_file)
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Couldn't read Jarvis's existing local memory: {error}") from error
    if not isinstance(data, dict):
        raise RuntimeError("Jarvis's existing local memory file has an invalid format.")
    location = data.get("location", "")
    facts = data.get("facts", [])
    if not isinstance(location, str) or not isinstance(facts, list):
        raise RuntimeError("Jarvis's existing local memory file has an invalid format.")
    return {
        "location": location[:_MAX_LOCATION_LENGTH],
        "facts": [" ".join(item.split())[:_MAX_FACT_LENGTH] for item in facts
                  if isinstance(item, str) and item.strip()],
    }


def _connect():
    database_path = _database_path()
    folder = os.path.dirname(database_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=5)
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS memory_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS memory_facts "
            "(id INTEGER PRIMARY KEY, fact TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
        connection.execute("BEGIN IMMEDIATE")
        migrated = connection.execute(
            "SELECT value FROM memory_meta WHERE key = 'legacy_json_migrated'").fetchone()
        if migrated is None:
            data = _read_legacy_file()
            connection.execute(
                "INSERT INTO memory_meta (key, value) VALUES ('location', ?)",
                (data["location"],))
            seen = set()
            for fact in data["facts"]:
                normalized = fact.casefold()
                if normalized not in seen:
                    connection.execute("INSERT INTO memory_facts (fact) VALUES (?)", (fact,))
                    seen.add(normalized)
            connection.execute(
                "INSERT INTO memory_meta (key, value) VALUES ('legacy_json_migrated', '1')")
        connection.commit()
        return connection
    except (OSError, sqlite3.Error, RuntimeError) as error:
        connection.rollback()
        connection.close()
        if isinstance(error, RuntimeError):
            raise
        raise RuntimeError(f"Couldn't open Jarvis's local memory database: {error}") from error


def _load_memory(connection):
    row = connection.execute("SELECT value FROM memory_meta WHERE key = 'location'").fetchone()
    facts = connection.execute("SELECT fact FROM memory_facts ORDER BY id").fetchall()
    return {
        "location": (row[0] if row else "")[:_MAX_LOCATION_LENGTH],
        "facts": [item[0] for item in facts],
    }


def load_memory():
    with _LOCK:
        try:
            connection = _connect()
            try:
                return _load_memory(connection)
            finally:
                connection.close()
        except sqlite3.Error as error:
            raise RuntimeError(f"Couldn't read Jarvis's local memory database: {error}") from error


def set_location(location):
    location = location.strip()[:_MAX_LOCATION_LENGTH]
    if not location:
        raise ValueError("Tell Jarvis a city or place to remember.")
    with _LOCK:
        connection = _connect()
        try:
            connection.execute(
                "INSERT INTO memory_meta (key, value) VALUES ('location', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (location,))
            connection.commit()
        except sqlite3.Error as error:
            connection.rollback()
            raise RuntimeError(f"Couldn't save Jarvis's location: {error}") from error
        finally:
            connection.close()
    return location


def remember_fact(fact):
    fact = " ".join(fact.split())[:_MAX_FACT_LENGTH]
    if not fact:
        raise ValueError("Tell Jarvis what to remember.")
    with _LOCK:
        connection = _connect()
        try:
            existing = connection.execute("SELECT fact FROM memory_facts").fetchall()
            if not any(item[0].casefold() == fact.casefold() for item in existing):
                connection.execute("INSERT INTO memory_facts (fact) VALUES (?)", (fact,))
            connection.commit()
        except sqlite3.Error as error:
            connection.rollback()
            raise RuntimeError(f"Couldn't save Jarvis's memory: {error}") from error
        finally:
            connection.close()
    return fact


def forget_memory(query=None, location=False):
    with _LOCK:
        connection = _connect()
        try:
            if location:
                row = connection.execute(
                    "SELECT value FROM memory_meta WHERE key = 'location'").fetchone()
                changed = bool(row and row[0])
                connection.execute(
                    "INSERT INTO memory_meta (key, value) VALUES ('location', '') "
                    "ON CONFLICT(key) DO UPDATE SET value = ''")
            elif query:
                target = query.strip().casefold()
                rows = connection.execute("SELECT id, fact FROM memory_facts").fetchall()
                matches = [row[0] for row in rows if target in row[1].casefold()]
                changed = bool(matches)
                if matches:
                    connection.executemany("DELETE FROM memory_facts WHERE id = ?", ((item,) for item in matches))
            else:
                changed = bool(_load_memory(connection)["location"] or
                               connection.execute("SELECT 1 FROM memory_facts LIMIT 1").fetchone())
                connection.execute("DELETE FROM memory_facts")
                connection.execute(
                    "INSERT INTO memory_meta (key, value) VALUES ('location', '') "
                    "ON CONFLICT(key) DO UPDATE SET value = ''")
            connection.commit()
            return changed
        except sqlite3.Error as error:
            connection.rollback()
            raise RuntimeError(f"Couldn't update Jarvis's saved memory: {error}") from error
        finally:
            connection.close()


def memory_summary():
    data = load_memory()
    items = []
    if data["location"]:
        items.append("Your saved location is " + data["location"] + ".")
    items.extend(data["facts"])
    return items
