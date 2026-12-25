"""Source-backed customer health and operating metric reviews."""
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from statistics import median


def _records(path, fields):
    with open(path, encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not set(fields).issubset(reader.fieldnames or ()):
            raise ValueError(f"Required columns: {', '.join(fields)}")
        for row in reader:
            yield reader.line_num, {field: (row[field] or "").strip() for field in fields}


def customer_review(path, today=None):
    today = today or date.today()
    customers = defaultdict(list)
    fields = ("customer_id", "event_date", "status", "follow_up_due")
    for line, item in _records(path, fields):
        if not item["customer_id"] or item["status"].lower() not in {"open", "resolved", "escalated"}:
            raise ValueError(f"Row {line} needs a customer ID and an open, resolved or escalated status.")
        event = date.fromisoformat(item["event_date"])
        due = date.fromisoformat(item["follow_up_due"]) if item["follow_up_due"] else None
        if event > today or due and due < event:
            raise ValueError(f"Row {line} has inconsistent dates.")
        customers[item["customer_id"]].append((event, due, item["status"].lower(), line))

    results = []
    for customer, events in customers.items():
        pending = [item for item in events if item[2] != "resolved"]
        overdue = [item for item in pending if item[1] and item[1] < today]
        escalated = [item for item in pending if item[2] == "escalated"]
        action = ("Review escalated requests" if escalated else "Follow up on overdue requests"
                  if overdue else "Review open requests" if pending else "No open requests")
        results.append({"customer": customer, "last_contact": max(item[0] for item in events),
                        "open": len(pending), "overdue": len(overdue), "escalated": len(escalated),
                        "evidence": sorted({item[3] for item in overdue + escalated}), "next": action})
    return sorted(results, key=lambda row: (-row["escalated"], -row["overdue"], row["customer"]))


def detect_anomalies(path):
    groups = defaultdict(dict)
    for line, item in _records(path, ("date", "metric", "value")):
        when = date.fromisoformat(item["date"])
        metric = item["metric"]
        try:
            value = Decimal(item["value"])
        except InvalidOperation as error:
            raise ValueError(f"Row {line} has an invalid metric value.") from error
        if not metric or not value.is_finite() or when in groups[metric]:
            raise ValueError(f"Row {line} needs a metric, finite value and unique metric date.")
        groups[metric][when] = (value, line)

    alerts, insufficient = [], []
    for metric, values in sorted(groups.items()):
        ordered = sorted(values.items())
        if len(ordered) < 5:
            insufficient.append(metric)
            continue
        _, (latest, latest_line) = ordered[-1]
        history = [item[1] for item in ordered[-8:-1]]
        baseline = median(value for value, _ in history)
        deviation = abs(latest - baseline)
        mad = median(abs(value - baseline) for value, _ in history)
        threshold = max(abs(baseline) * Decimal("0.30"), mad * 3)
        if deviation > threshold:
            alerts.append({"metric": metric, "latest": latest, "baseline": baseline,
                           "row": latest_line, "baseline_rows": [line for _, line in history],
                           "direction": "above" if latest > baseline else "below"})
    return alerts, insufficient
