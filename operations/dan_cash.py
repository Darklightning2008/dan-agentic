"""Deterministic cash-ledger reconciliation and conditional forecast."""
import csv
import io
import re
import zipfile
from contextlib import closing
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path


def prepare_ledger(path, check_cancelled=lambda: None):
    check_cancelled()
    with Path(path).open("rb") as source:
        data = source.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Choose a cash ledger CSV or XLSX under 2 MB.")
    if Path(path).suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 64_000_000:
                raise ValueError("Workbook exceeds the expanded Excel size limit.")
        with closing(load_workbook(io.BytesIO(data), read_only=True, keep_links=False)) as book:
            sheet = book.worksheets[0]
            if sheet.max_column and sheet.max_column > 32:
                raise ValueError("Choose a ledger worksheet with at most 32 columns.")
            values = iter(sheet.values)
            header = list(next(values, ()))
            rows = (dict(zip(header, cells)) for cells in values if any(cell is not None for cell in cells))
            return order_ledger(header, rows, check_cancelled)
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    return order_ledger(rows.fieldnames, rows, check_cancelled)


def order_ledger(header, rows, check_cancelled):
    if not header or any(not isinstance(name, str) for name in header) or sorted(header) not in (["amount", "date", "kind"], ["amount", "category", "date", "kind"]):
        raise ValueError("Use date,kind,amount, optionally category, in one currency.")
    prepared = []
    for index, row in enumerate(rows, 2):
        check_cancelled()
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Malformed ledger row {index}.")
        value = row["date"]
        when = value.date() if isinstance(value, datetime) else date.fromisoformat(str(value).strip())
        prepared.append((index, when, row))
    return prepared[:1] + sorted(prepared[1:], key=lambda item: item[1])


def cash_report(path, check_cancelled=lambda: None, *, as_of=None, prepared=None):
    as_of = as_of or date.today()
    rows = prepare_ledger(path, check_cancelled) if prepared is None else prepared
    opening = None
    income = expense = Decimal(0)
    future = {}
    categories = {}
    monthly = {}
    statement = None
    for index, when, row in rows:
        check_cancelled()
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Malformed ledger row {index}.")
        raw = str(row["amount"]).strip()
        if not re.fullmatch(r"-?\d{1,12}(?:\.\d{1,2})?", raw):
            raise ValueError(f"Invalid amount on ledger row {index}.")
        amount = Decimal(raw)
        kind = row["kind"].strip().lower()
        if kind == "opening" and index == 2 and when <= as_of:
            opening = amount
            start = when
        elif kind == "statement_balance" and opening is not None and when == as_of and statement is None:
            statement = (index, amount)
        elif opening is None or when < start or amount <= 0:
            raise ValueError(f"Ledger row {index} needs a preceding opening balance and a positive movement.")
        elif kind in {"income", "expense"} and when <= as_of:
            if kind == "income":
                income += amount
            else:
                expense += amount
            category = (row.get("category") or "").strip() or "Uncategorized"
            categories[kind, category] = categories.get((kind, category), Decimal(0)) + amount
            month = when.strftime("%Y-%m")
            monthly[kind, month] = monthly.get((kind, month), Decimal(0)) + amount
        elif kind in {"expected_income", "obligation"} and when > as_of:
            incoming, outgoing = future.get(when, (Decimal(0), Decimal(0)))
            future[when] = (incoming + amount, outgoing) if kind == "expected_income" else (incoming, outgoing + amount)
        else:
            raise ValueError(f"Check kind and date on ledger row {index}. Actuals must be dated through today and projections after today.")
    if opening is None:
        raise ValueError("Add an opening balance as the first ledger row.")
    cash = opening + income - expense
    projected = cash
    without_receipts = cash
    risk = as_of if cash < 0 else None
    delay_risk = risk
    lowest_cash = cash
    lowest_day = as_of
    for when, (incoming, outgoing) in sorted(future.items()):
        projected += incoming - outgoing
        without_receipts -= outgoing
        if projected < lowest_cash:
            lowest_cash, lowest_day = projected, when
        if without_receipts < 0 and delay_risk is None:
            delay_risk = when
        if projected < 0 and risk is None:
            risk = when
    message = (f"Ledger through {as_of}: opening {opening:,.2f}, actual inflows {income:,.2f}, "
               f"actual outflows {expense:,.2f}, calculated cash {cash:,.2f}.")
    if statement:
        row, reported = statement
        if cash != reported:
            message += (f" Reconciliation mismatch at ledger row {row}: statement {reported:,.2f}, "
                        f"difference {cash - reported:,.2f}. Verify the ledger before acting on the forecast.")
        else:
            message += f" Reconciled to the supplied statement balance at ledger row {row}."
    else:
        message += " No statement balance supplied for independent reconciliation."
    if categories:
        ranked = sorted(categories.items(), key=lambda entry: (-entry[1], entry[0]))[:6]
        groups = ", ".join(f"{kind}/{category}: {amount:,.2f}" for (kind, category), amount in ranked)
        message += f" Largest posted categories (up to six): {groups}."
    from datetime import timedelta
    latest_end = as_of.replace(day=1) - timedelta(days=1)
    previous_end = latest_end.replace(day=1) - timedelta(days=1)
    if start <= previous_end.replace(day=1):
        recent, earlier = latest_end.strftime("%Y-%m"), previous_end.strftime("%Y-%m")
        for kind in ("expense", "income"):
            base = monthly.get((kind, earlier), Decimal(0))
            latest = monthly.get((kind, recent), Decimal(0))
            if base and ((kind == "expense" and latest >= base * Decimal("1.25")) or
                         (kind == "income" and latest <= base * Decimal("0.75"))):
                message += (f" Review recorded {kind}: {earlier} {base:,.2f} versus {recent} {latest:,.2f}. "
                            "This flag assumes complete records for both months.")
    history = historical_baseline(monthly, start, as_of)
    if history:
        estimate, error, sample = history
        message += (f" Historical baseline: estimated next full-month net cash movement {estimate:,.2f}. "
                    f"Rolling backtest on {sample} completed months: mean absolute error {error:,.2f}. "
                    "Assumes complete monthly records; this estimate is separate from the dated cash forecast.")
    if future:
        message += (f" Estimated closing cash on {max(future)}: {projected:,.2f}. "
                    "Assumes all listed movements occur on their dates and no unlisted movements occur."
                    f" If all expected receipts slip beyond that date, estimated closing cash is {without_receipts:,.2f}.")
    else:
        message += " No future movements supplied."
    if future:
        message += f" Lowest projected balance: {lowest_cash:,.2f} on {lowest_day}."
    if delay_risk and delay_risk != risk:
        message += f" Delayed-receipt scenario first goes negative on {delay_risk}."
    if risk:
        message += f" Negative end-of-day cash first appears on {risk}. Review the listed obligations and expected receipts."
    return {"message": message, "statement_matches": None if statement is None else cash == statement[1], "cash_risk": risk is not None, "delay_risk": delay_risk is not None,
            "balance_mismatch": statement is not None and cash != statement[1]}


def historical_baseline(monthly, start, as_of):
    from datetime import timedelta

    cursor = as_of.replace(day=1)
    months = []
    for _ in range(12):
        cursor = (cursor - timedelta(days=1)).replace(day=1)
        if cursor < start:
            break
        name = cursor.strftime("%Y-%m")
        if not any((kind, name) in monthly for kind in ("income", "expense")):
            break  # no evidence that an empty month is a genuine zero
        months.append(monthly.get(("income", name), Decimal(0)) -
                      monthly.get(("expense", name), Decimal(0)))
    months.reverse()
    if len(months) < 4:
        return None
    errors = [abs(months[index] - sum(months[index - 3:index]) / 3) for index in range(3, len(months))]
    return sum(months[-3:]) / 3, sum(errors) / len(errors), len(errors)


def financial_plan(ledger, invoices):
    steps = [
        ("start", "manual_trigger", "Start approved review", {}),
        ("prepare", "prepare_cash_ledger", "Validate and order cash ledger", {"path": str(ledger)}),
        ("report", "financial_report", "Combine cash and invoice findings", {"path": str(invoices), "ledger_name": Path(ledger).name}),
        ("specialist", "finance_specialist", "Finance specialist reviews risks and next steps", {}),
        ("deliver", "notify", "Show financial report", {"message": "{{specialist.message}}"}),
    ]
    return {"id": "local-invoice-summary", "name": "Financial position and collections",
            "enabled": False,
            "nodes": [{"id": key, "type": kind, "label": label, "config": cfg}
                      for key, kind, label, cfg in steps],
            "edges": [{"from": left[0], "to": right[0], "port": "main"}
                      for left, right in zip(steps, steps[1:])]}


def financial_report(invoices, ledger_rows, check_cancelled, *, ledger_name="Cash ledger"):
    from operations.dan_objectives import summarize_invoices

    cash = cash_report(None, check_cancelled, prepared=ledger_rows)
    collections = summarize_invoices(invoices, check_cancelled)
    return {"message": f"Cash position\nSource: {ledger_name}\n{cash['message']}\n\nReceivables and follow-up\n"
                       f"Source: {Path(invoices).name}\n{collections['message']}",
            "cash_risk": cash["cash_risk"], "delay_risk": cash["delay_risk"],
            "balance_mismatch": cash["balance_mismatch"],
            "has_reminder": collections["has_reminder"], "customer_contact": collections["customer_contact"]}


def finance_specialist(report):
    """Produce local recommendations from the validated report's known findings."""
    options = []
    if report.get("balance_mismatch"):
        options.append("Reconcile the statement difference before acting on the forecast.")
    if report.get("cash_risk"):
        options.append("Confirm expected receipts and review obligations due before the projected shortfall.")
    elif report.get("delay_risk"):
        options.append("Confirm expected receipt dates before committing to outgoing payments.")
    if report.get("has_reminder"):
        options.append("Review the overdue reminder and verify the customer's email before following up.")
    if not options:
        options.append("Review any missing due dates and rerun the review when new records arrive.")
    return {"message": report["message"] + "\n\nFinance specialist next steps\n- " + "\n- ".join(options) +
                       "\nInvoice balances are separate from the cash forecast and were not added to projected receipts."}


def scheduled_review(home, now, send, *, cancel_event=None):
    """Run at most once a local date after the configured time."""
    from dan_agent_memory import setting
    import json
    from dan_workflows import record_run_review, run_workflow

    hour = setting(home, "finance_schedule", "time")
    if not hour or now.strftime("%H:%M") < hour:
        return
    day = now.date().isoformat()
    if setting(home, "finance_schedule", "last_attempt") == day:
        return
    setting(home, "finance_schedule", "last_attempt", value=day)
    paths = json.loads(setting(home, "finance_schedule", "paths") or "[]")
    if len(paths) != 2 or not all(Path(path).is_file() for path in paths):
        send("Scheduled finance review needs its approved files. Run a financial review to select them again.")
        return
    plan = financial_plan(*paths)
    run_id = record_run_review(home, plan["id"], "invoice", True)
    return run_workflow(plan, home, send, home=home, run_id=run_id, cancel_event=cancel_event)


def desktop_finance_self_test(desktop):
    from datetime import timedelta
    from tempfile import TemporaryDirectory
    from dan_workflows import run_workflow

    today = date.today()
    with TemporaryDirectory(prefix="DAN-finance-test-", dir=desktop) as directory:
        ledger = Path(directory, "ledger.csv")
        invoices = Path(directory, "invoices.csv")
        ledger.write_text(f"date,kind,amount\n{today},opening,20\n{today + timedelta(days=1)},obligation,40\n")
        invoices.write_text("amount,status,due_date\n15,unpaid,2000-01-01\n")
        reports = []
        outcome = run_workflow(financial_plan(ledger, invoices), directory, reports.append, home=directory)
        if outcome["status"] != "success" or len(reports) != 1 or not all(
                marker in reports[0] for marker in ("Negative end-of-day cash", "overdue: 1 totaling 15.00",
                                                   "Unsent reminder draft")):
            raise RuntimeError("Synthetic finance check did not produce the expected report.")
    return "Finance self-test passed: cash shortage, overdue invoice and reminder verified. Synthetic files cleaned up."


def reconcile_bank_export(ledger, bank, *, start, end):
    """Compare one account's posted movements against a separate bank CSV."""
    from collections import Counter

    if start > end:
        raise ValueError("Statement start must be on or before its end.")
    rows = prepare_ledger(ledger)
    if not rows or rows[0][1] > start:
        raise ValueError("The ledger must cover the beginning of the statement period.")
    cash_report(ledger, as_of=date.today(), prepared=rows)
    recorded = Counter((when, Decimal(str(row["amount"])) * (1 if row["kind"].strip().casefold() == "income" else -1))
                       for _, when, row in rows
                       if start <= when <= end and row["kind"].strip().casefold() in {"income", "expense"})
    with Path(bank).open("rb") as source:
        data = source.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Choose a bank CSV no larger than 2 MB.")
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames not in (["date", "amount"], ["date", "amount", "kind"]):
        raise ValueError("Bank CSV needs date,amount and optionally kind. Use signed amounts.")
    posted = Counter()
    closing = None
    for row in reader:
        if None in row or not re.fullmatch(r"[+-]?\d{1,12}(?:\.\d{1,2})?", row.get("amount") or ""):
            raise ValueError(f"Invalid bank amount or row shape on line {reader.line_num}.")
        when = date.fromisoformat(row["date"])
        if not start <= when <= end:
            raise ValueError(f"Bank CSV line {reader.line_num} is outside the statement period.")
        amount = Decimal(row["amount"])
        kind = (row.get("kind") or "movement").strip().casefold()
        if kind == "closing" and when == end and closing is None:
            closing = amount
        elif kind == "movement":
            posted[when, amount] += 1
        else:
            raise ValueError(f"Invalid kind on bank line {reader.line_num}. Use movement or one closing row on the end date.")
    if not posted and not recorded and closing is None:
        raise ValueError("No posted movements supplied for this period.")
    bank_only, ledger_only = posted - recorded, recorded - posted
    def details(items):
        return ", ".join(f"{day} {amount:,.2f} × {count}" for (day, amount), count in sorted(items.items())[:10])
    matched = sum((posted & recorded).values())
    balance_evidence = "No bank closing balance was supplied."
    if closing is not None:
        ledger_balance = Decimal(str(rows[0][2]["amount"]))
        for _, when, row in rows[1:]:
            kind = row["kind"].strip().casefold()
            if when <= end and kind in {"income", "expense"}:
                ledger_balance += Decimal(str(row["amount"])) * (1 if kind == "income" else -1)
        difference = ledger_balance - closing
        balance_evidence = (f"Closing balance: ledger {ledger_balance:,.2f}, bank {closing:,.2f}. "
                            f"Difference (ledger minus bank): {difference:,.2f}.")
    return (f"Bank transaction check, {start} through {end}\n"
            f"Sources: {Path(ledger).name} and {Path(bank).name}\n"
            f"Exact date/amount matches: {matched}. Bank-only: {sum(bank_only.values())}. "
            f"Ledger-only: {sum(ledger_only.values())}.\n"
            f"Bank-only entries: {details(bank_only) or 'None'}.\n"
            f"Ledger-only entries: {details(ledger_only) or 'None'}.\n"
            f"{balance_evidence}\n"
            "Use exports from the same account and currency. Verify unmatched entries against the statement before adjusting records.")
