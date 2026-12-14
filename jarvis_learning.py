"""Opt-in local collection of reviewed Jarvis learning examples."""
import json
import os
import tempfile
import time
import uuid

MAX_EXAMPLES = 5000
MAX_TEXT = 20000


def _path(home):
    return os.path.join(home, "jarvis_learning.json")


def load_examples(home):
    try:
        with open(_path(home), encoding="utf-8") as source:
            data = json.load(source)
        if not isinstance(data, list):
            return []
        return [item for item in data if isinstance(item, dict) and item.get("id")
                and item.get("type") in ("chat", "voice")]
    except (OSError, ValueError, json.JSONDecodeError):
        return []


def add_example(home, kind, prompt, response, *, approved=False):
    if kind not in ("chat", "voice"):
        raise ValueError("Example type must be chat or voice.")
    prompt, response = str(prompt).strip(), str(response).strip()
    if not prompt or not response or max(len(prompt), len(response)) > MAX_TEXT:
        raise ValueError("Learning examples must contain text up to 20,000 characters.")
    items = load_examples(home)
    item = {"id": uuid.uuid4().hex, "type": kind, "prompt": prompt,
            "response": response, "approved": bool(approved), "created": time.time()}
    items.append(item)
    _save(home, items[-MAX_EXAMPLES:])
    return item


def update_example(home, example_id, *, response=None, approved=None):
    items = load_examples(home)
    for item in items:
        if item["id"] == example_id:
            if response is not None:
                response = str(response).strip()
                if not response or len(response) > MAX_TEXT:
                    raise ValueError("The corrected response is empty or too long.")
                item["response"] = response
            if approved is not None:
                item["approved"] = bool(approved)
            _save(home, items)
            return item
    raise KeyError("Learning example not found.")


def delete_example(home, example_id):
    items = [item for item in load_examples(home) if item["id"] != example_id]
    _save(home, items)


def export_jsonl(home, destination):
    rows = []
    for item in load_examples(home):
        if item.get("approved") and item.get("type") == "chat":
            rows.append({"messages": [
                {"role": "user", "content": item["prompt"]},
                {"role": "assistant", "content": item["response"]},
            ]})
    with open(destination, "w", encoding="utf-8", newline="\n") as output:
        for row in rows:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows)


def _save(home, items):
    os.makedirs(home, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".jarvis-learning-", dir=home, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as output:
            json.dump(items, output, ensure_ascii=False, indent=2)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, _path(home))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
