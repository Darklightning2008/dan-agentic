"""Local, source-backed intake review for owner-exported requests."""
import csv
import re
from pathlib import Path


CHANNELS = {"email", "whatsapp", "call", "web form", "voice note"}


def _rows(path, fields):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not set(fields).issubset(reader.fieldnames or ()):
            raise ValueError(f"{Path(path).name} needs columns: {', '.join(fields)}")
        for row in reader:
            yield reader.line_num, {key: (row.get(key) or "").strip() for key in fields}


def _question(text):
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def review_intake(inbox_path, knowledge_path):
    """Match exact approved questions, or explicitly hand the request to an owner."""
    knowledge = {}
    for line, row in _rows(knowledge_path, ("question", "answer")):
        key = _question(row["question"])
        if not key or not row["answer"]:
            raise ValueError(f"Knowledge base row {line} needs a question and answer.")
        knowledge.setdefault(key, []).append((line, row["answer"]))

    seen = set()
    results = []
    for line, row in _rows(inbox_path, ("request_id", "channel", "message")):
        identifier, channel, message = row["request_id"], row["channel"].casefold(), row["message"]
        key = (channel, identifier)
        if not identifier or not message or channel not in CHANNELS or key in seen:
            raise ValueError(f"Intake row {line} needs a unique channel and request ID, and a message.")
        seen.add(key)
        matches = knowledge.get(_question(message), [])
        handoff = bool(re.search(r"\b(?:speak|talk) (?:to|with) (?:a )?(?:human|person|manager)\b",
                                 message, re.I))
        answer = source = ""
        if handoff:
            reason = "Customer requested a person."
        elif len(matches) != 1:
            reason = ("Multiple approved answers match. Confirm the right policy."
                      if matches else "No approved answer matches. Confirm the facts before replying.")
        else:
            source_line, answer = matches[0]
            source = f"{Path(knowledge_path).name} row {source_line}"
            reason = ""
        results.append({"id": identifier, "channel": channel, "message": message,
                        "intake_row": line, "answer": answer, "source": source, "handoff": reason,
                        "evidence_level": "Exact approved match" if answer else "Owner verification required"})
    return results

def record_handoffs(home, rows):
    """Persist only the reference, channel, reason and state of each handoff."""
    import json
    from dan_agent_memory import setting

    for row in rows:
        if row["handoff"]:
            key = json.dumps([row["channel"], row["id"]], ensure_ascii=False)
            if setting(home, "customer_handoff", key) is None:
                setting(home, "customer_handoff", key, value=json.dumps({
                    "channel": row["channel"], "id": row["id"],
                    "reason": row["handoff"], "status": "open",
                }))


def open_handoffs(home):
    import json
    import sqlite3
    from contextlib import closing

    path = Path(home) / "agent-memory.sqlite3"
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path, timeout=2)) as database:
        if not database.execute("SELECT 1 FROM sqlite_master WHERE name='memory'").fetchone():
            return []
        records = database.execute("SELECT key,value FROM memory WHERE category='customer_handoff'").fetchall()
    return [(key, row) for key, value in records if (row := json.loads(value))["status"] == "open"]


def resolve_handoff(home, key):
    import json
    from dan_agent_memory import setting

    value = setting(home, "customer_handoff", key)
    if value:
        row = json.loads(value)
        row["status"] = "resolved"
        setting(home, "customer_handoff", key, value=json.dumps(row))
