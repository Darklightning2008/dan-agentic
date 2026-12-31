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
        due_today = [item for item in pending if item[1] == today]
        action = ("Review escalated requests" if escalated else "Follow up on overdue requests"
                  if overdue else "Review open requests" if pending else "No open requests")
        results.append({"customer": customer, "last_contact": max(item[0] for item in events),
                        "open": len(pending), "overdue": len(overdue), "escalated": len(escalated),
                        "due_today": len(due_today),
                        "evidence": sorted({item[3] for item in overdue + escalated + due_today}), "next": action})
    return sorted(results, key=lambda row: (-row["escalated"], -row["overdue"], row["customer"]))


def _metric_observations(path):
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
    return groups


def detect_anomalies(path):
    groups = _metric_observations(path)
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

def forecast_metrics(path):
    """One-period-ahead moving average with a chronological holdout check."""
    groups = _metric_observations(path)

    forecasts, skipped = [], []
    for metric, observations in sorted(groups.items()):
        dates = sorted(observations)
        gaps = {right - left for left, right in zip(dates, dates[1:])}
        if len(dates) < 5 or len(gaps) != 1:
            skipped.append(metric)
            continue
        values = [observations[when][0] for when in dates]
        errors = [abs(values[index] - sum(values[index - 3:index]) / 3)
                  for index in range(3, len(values))]
        forecasts.append({"metric": metric, "date": dates[-1] + gaps.pop(),
                          "estimate": sum(values[-3:]) / 3, "mae": sum(errors) / len(errors),
                          "checks": len(errors), "rows": [observations[when][1] for when in dates[-3:]]})
    return forecasts, skipped


def plan_focus_session(path, minutes, today=None):
    """Prioritize incomplete tasks due soon and fit them into a time allowance."""
    today = today or date.today()
    if not isinstance(minutes, int) or not 1 <= minutes <= 480:
        raise ValueError("Choose a focus session between 1 and 480 minutes.")
    tasks, seen = [], set()
    for line, item in _records(path, ("task_id", "task", "due_date", "minutes", "status")):
        identifier, title, status = item["task_id"], item["task"], item["status"].casefold()
        if not identifier or identifier in seen or not title or status not in {"open", "done"}:
            raise ValueError(f"Row {line} needs a unique task ID, a title and open or done status.")
        seen.add(identifier)
        if status == "done":
            continue
        due = date.fromisoformat(item["due_date"]) if item["due_date"] else None
        try:
            duration = int(item["minutes"])
        except ValueError as error:
            raise ValueError(f"Row {line} needs a duration in whole minutes.") from error
        if duration < 1:
            raise ValueError(f"Row {line} needs a positive duration.")
        tasks.append({"id": identifier, "task": title, "due": due, "minutes": duration,
                      "overdue": due is not None and due < today, "row": line})

    selected, deferred = [], []
    remaining = minutes
    for task in sorted(tasks, key=lambda item: (item["due"] or date.max, item["row"])):
        if task["minutes"] <= remaining:
            selected.append(task)
            remaining -= task["minutes"]
        else:
            deferred.append(task)
    return selected, deferred, remaining

def followup_alert(path, today=None):
    """Summarize time-sensitive open customer requests without exposing contacts."""
    today = today or date.today()
    rows = customer_review(path, today)
    overdue = sum(row["overdue"] for row in rows)
    due_today = sum(row["due_today"] for row in rows)
    escalated = sum(row["escalated"] for row in rows)
    if not (overdue or due_today or escalated):
        return ""
    return (f"{overdue} overdue, {due_today} due today, and {escalated} escalated. "
            "Open Customer relationship review for details.")

def operations_brief(customers_path, metrics_path, today=None):
    """Prioritize local customer and metric signals with traceable evidence."""
    customers = customer_review(customers_path, today)
    alerts, insufficient = detect_anomalies(metrics_path)
    priorities = []
    for row in customers:
        if row["escalated"] or row["overdue"] or row["due_today"]:
            priorities.append({
                "action": (f"{row['customer']}: {row['next']} "
                           f"({row['escalated']} escalated, {row['overdue']} overdue, {row['due_today']} due today)."),
                "evidence": [("customers", line) for line in row["evidence"]],
                "basis": "Recorded status and deadlines",
            })
    for alert in alerts:
        priorities.append({
            "action": (f"Investigate {alert['metric']}: latest value {alert['latest']} is "
                       f"{alert['direction']} the baseline of {alert['baseline']}."),
            "evidence": [("metrics", alert["row"])] + [("metrics", line) for line in alert["baseline_rows"]],
            "basis": "Statistical flag; confirm the cause",
        })
    return priorities, insufficient
