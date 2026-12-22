"""Local, reviewable invoice objective."""


import io
import zipfile
from contextlib import closing
from datetime import date, datetime
import os
import re
from decimal import Decimal
from pathlib import Path

MAX_CSV_BYTES = 2_000_000
INVOICE_WORKFLOW_ID = "local-invoice-summary"


def matches_invoice_request(text):
    return bool(re.search(r"\b(?:summari[sz]e|analy[sz]e|review|total)\b", text, re.I)
                and re.search(r"\b(?:invoices?|csv|xlsx|excel)\b", text, re.I))


def requested_file(text, root=None):
    """Resolve a named spreadsheet, leaving directory-only requests to the picker."""
    tail = re.split(r"\b(?:summari[sz]e|analy[sz]e|review|total)\b", text, maxsplit=1, flags=re.I)[-1].strip()
    tail = re.sub(r"^(?:the |my |an? )?(?:(?:invoice|csv|excel|spreadsheet|file)\s+)+(?:(?:at|in|from)\s+)?", "", tail, flags=re.I)
    tail = tail.strip().strip('"').strip("'")
    if tail.lower() in {"", "downloads", "csv", "excel", "invoices"}:
        return None
    if Path(tail).suffix.lower() not in {".csv", ".xlsx"} and not Path(tail).is_absolute():
        return None
    return (root or Path.home() / "Downloads") / Path(tail).expanduser()


def invoice_plan(path):
    return {
        "id": INVOICE_WORKFLOW_ID,
        "name": "Invoice CSV summary",
        "enabled": False,
        "nodes": [
            {"id": "start", "type": "manual_trigger", "label": "Start approved run", "config": {}},
            {"id": "summary", "type": "invoice_summary", "label": "Validate and total invoices",
             "config": {"path": os.fspath(path)}},
            {"id": "report", "type": "notify", "label": "Report the result",
             "config": {"message": "{{summary.message}}"}},
        ],
        "edges": [
            {"from": "start", "to": "summary", "port": "main"},
            {"from": "summary", "to": "report", "port": "main"},
        ],
    }


def summarize_invoices(path, check_cancelled=lambda: None):
    check_cancelled()
    with Path(path).open("rb") as source:
        data = source.read(MAX_CSV_BYTES + 1)
    check_cancelled()
    if len(data) > MAX_CSV_BYTES:
        raise ValueError("Choose an invoice CSV smaller than 2 MB.")
    if Path(path).suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(entry.file_size for entry in archive.infolist()) > 64_000_000:
                raise ValueError("Workbook exceeds the expanded Excel size limit.")
        with closing(load_workbook(io.BytesIO(data), read_only=True, keep_links=False)) as book:
            return _report(iter(book.worksheets[0].values), check_cancelled)
    from dan_invoice_csv import invoice_csv_rows
    notes = []
    result = _report(invoice_csv_rows(data, check_cancelled, notes), check_cancelled)
    if notes:
        result["message"] += " " + " ".join(notes)
    return result


def _report(rows, check_cancelled):
    header = [str(col or "").strip().lower().replace(" ", "_") for col in next(rows, ())]
    if header.count("amount") != 1 or len(set(header)) != len(header):
        raise ValueError("Use unique column names including amount.")
    count = pending_count = overdue_count = unknown_due = 0
    total = pending = overdue = Decimal("0.00")
    today = date.today()
    currency = None
    for values in rows:
        check_cancelled()
        if not any(v is not None and v != "" for v in values):
            continue
        row = dict(zip(header, values))
        def money(value):
            value = str(value).strip()
            if not re.fullmatch(r"[+-]?\d{1,12}(?:\.\d{1,2})?", value):
                raise ValueError(f"Invalid invoice amount near row {count + 2}.")
            return Decimal(value)
        if len(values) != len(header):
            raise ValueError(f"Invalid invoice amount or row shape near row {count + 2}.")
        amount = money(row["amount"])
        if "currency" in row:
            code = str(row["currency"] or "").strip().upper()
            if not code or currency and currency != code:
                raise ValueError("Choose invoices in one currency.")
            currency = code
        total += amount
        count += 1
        status = str(row.get("status") or "").strip().lower()
        if "amount_paid" in row:
            balance = amount - money(row["amount_paid"])
            if balance < 0 or balance > amount or status == "paid" and balance:
                raise ValueError(f"Check payment values on row {count + 1}.")
        elif status == "paid":
            balance = 0
        elif status in {"open", "pending", "unpaid", "overdue"}:
            balance = amount
        elif "status" in header:
            raise ValueError(f"Provide amount_paid or a recognized payment status on row {count + 1}.")
        else:
            continue
        if balance > 0:
            pending_count += 1
            pending += balance
            due = row.get("due_date")
            if due:
                due = due.date() if isinstance(due, datetime) else date.fromisoformat(str(due))
            if (due and due < today) or (not due and status == "overdue"):
                overdue_count += 1
                overdue += balance
            elif not due:
                unknown_due += 1
    if not count:
        raise ValueError("The file contains no invoice rows.")
    unit = f" {currency}" if currency else ""
    message = f"Checked {count} invoice rows. Total amount: {total:,.2f}{unit}."
    if "status" in header or "amount_paid" in header:
        message += (f" Pending: {pending_count} totaling {pending:,.2f}{unit}."
                    f" Of those, overdue: {overdue_count} totaling {overdue:,.2f}{unit}.")
        if unknown_due:
            message += f" Due date unknown for {unknown_due} pending invoices."
    else:
        message += " Add status or amount_paid to track pending payments and overdue amounts."
    return {"message": message}
