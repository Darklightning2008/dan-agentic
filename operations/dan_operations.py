"""Local input selections for repeatable business operations."""
import json
import re
import sqlite3
from pathlib import Path

from dan_agent_memory import setting


def operation_request(text):
    match = re.fullmatch(r"(?:please )?(?:run|start|open) (?:my |the )?(?:daily |business )?operations(?: manager| check)?(?:\s*[:,-]\s*| for )?(.*)", text.strip().lower().rstrip(".!?"))
    if not match:
        return None
    goal = match[1].strip()
    if goal in {"receivables", "invoices", "payments"}:
        return "receivables"
    if goal in {"fulfillment", "orders", "inventory"}:
        return "fulfillment"
    return "choose"


def saved_inputs(home, job):
    try:
        values = json.loads(setting(home, "operations_inputs", job) or "[]")
        count = 2 if job in {"fulfillment", "finance"} else 1
        if isinstance(values, list) and len(values) == count and all(
                isinstance(path, str) and Path(path).is_absolute() and Path(path).is_file() for path in values):
            return values
    except (ValueError, OSError, sqlite3.Error):
        pass
    return []


def remember_inputs(home, job, paths):
    try:
        setting(home, "operations_inputs", job, value=json.dumps([str(path) for path in paths]))
    except sqlite3.Error:
        return False
    return True
