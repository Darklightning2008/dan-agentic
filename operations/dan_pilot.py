"""Local measurements from an owner-run business pilot."""
import csv
import math
from pathlib import Path


def summarize_pilot(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required = {"task_id", "manual_seconds", "assisted_seconds", "correct", "cost"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Pilot CSV requires task_id,manual_seconds,assisted_seconds,correct,cost.")
        manual = assisted = cost = 0.0
        correct = 0
        seen = set()
        for row in reader:
            key = (row["task_id"] or "").strip()
            verdict = (row["correct"] or "").strip().casefold()
            if not key or key in seen or verdict not in {"yes", "no"}:
                raise ValueError(f"Invalid task ID or correctness verdict on row {reader.line_num}.")
            try:
                values = [float(row[field] or "") for field in ("manual_seconds", "assisted_seconds", "cost")]
            except ValueError as error:
                raise ValueError(f"Invalid measurement on row {reader.line_num}.") from error
            if any(not math.isfinite(value) or value < 0 for value in values):
                raise ValueError(f"Measurements must be finite and nonnegative on row {reader.line_num}.")
            seen.add(key)
            before, after, expense = values
            manual += before
            assisted += after
            cost += expense
            correct += verdict == "yes"
    if not seen:
        raise ValueError("Add at least one measured task to the pilot CSV.")
    return {"tasks": len(seen), "seconds_saved": manual - assisted,
            "accuracy": correct / len(seen), "cost_per_task": cost / len(seen)}
