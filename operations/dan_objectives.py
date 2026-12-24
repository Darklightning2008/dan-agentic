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
    tail = re.sub(r"^(?:the |my |an? )?(?:(?:invoice|csv|excel|pdf|spreadsheet|file)\s+)+(?:(?:at|in|from)\s+)?", "", tail, flags=re.I)
    tail = tail.strip().strip('"').strip("'")
    if tail.lower() in {"", "downloads", "csv", "excel", "invoices"}:
        return None
    if Path(tail).suffix.lower() not in {".csv", ".xlsx", ".pdf"} and not Path(tail).is_absolute():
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
        raise ValueError("Choose an invoice file smaller than 2 MB.")
    if Path(path).suffix.lower() == ".pdf":
        from tools.dan_invoice_pdf import extract_invoice_pdf
        return extract_invoice_pdf(data, check_cancelled)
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
    from dan_invoice_csv import column_name
    header = [column_name(str(col or "")) for col in next(rows, ())]
    if header.count("amount") != 1 or len(set(header)) != len(header):
        raise ValueError("Use unique column names including amount.")
    count = pending_count = overdue_count = unknown_due = 0
    total = pending = overdue = Decimal("0.00")
    aging = dict.fromkeys(("1-30 days", "31-60 days", "61-90 days", "91+ days", "Age unknown"), Decimal("0.00"))
    unknown_due_amount = Decimal("0.00")
    today = date.today()
    currency = None
    upcoming = Decimal("0.00")
    upcoming_count = paid_count = 0
    priority = None
    collection_queue = []
    later_pending = Decimal("0.00")
    late_by_customer = {}
    payment_history = {}
    invoice_ids = set()
    for row_number, values in enumerate(rows, start=2):
        check_cancelled()
        row_number = getattr(values, "source_line", row_number)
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
        invoice_id = str(row.get("invoice_id") or "").strip()
        if invoice_id:
            if invoice_id.casefold() in invoice_ids:
                raise ValueError(f"Duplicate invoice ID in table row {row_number}. Resolve duplicates before analyzing.")
            invoice_ids.add(invoice_id.casefold())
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
        if balance == 0 and amount > 0:
            paid_count += 1
            customer = str(row.get("customer") or "").strip()
            due_value, paid_value = row.get("due_date"), row.get("paid_date")
            if customer and due_value and paid_value:
                due_date = date.fromisoformat(str(due_value)[:10])
                paid_date = date.fromisoformat(str(paid_value)[:10])
                if paid_date > today:
                    raise ValueError(f"Payment date is in the future at table row {row_number}.")
                key = customer.casefold()
                days = max(0, (paid_date - due_date).days)
                history = payment_history.setdefault(key, [customer, 0, 0, 0])
                history[1] += 1
                history[2] += bool(days)
                history[3] += days
                if days:
                    late_by_customer[key] = late_by_customer.get(key, 0) + 1
        if balance > 0:
            pending_count += 1
            pending += balance
            due = row.get("due_date")
            if due:
                due = due.date() if isinstance(due, datetime) else date.fromisoformat(str(due))
            if (due and due < today) or (not due and status == "overdue"):
                overdue_count += 1
                overdue += balance
                if due:
                    days = (today - due).days
                    band = "1-30 days" if days <= 30 else "31-60 days" if days <= 60 else "61-90 days" if days <= 90 else "91+ days"
                else:
                    band = "Age unknown"
                aging[band] += balance
                rank = (bool(due), -due.toordinal() if due else 0, balance)
                collection_queue.append((rank, row_number, invoice_id, balance, due))
                collection_queue.sort(key=lambda item: item[0], reverse=True)
                if len(collection_queue) > 3:
                    collection_queue.pop()
                if priority is None or rank > priority[0]:
                    address = str(row.get("customer_email") or "").strip()
                    contact = {"email": address, "invoice_id": invoice_id} if (
                        re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", address)
                        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,49}", invoice_id)) else None
                    priority = (rank, row_number, balance, due, contact)
            elif due and (due - today).days <= 7:
                upcoming_count += 1
                upcoming += balance
            elif not due:
                unknown_due += 1
                unknown_due_amount += balance
            else:
                later_pending += balance
    if not count:
        raise ValueError("The file contains no invoice rows.")
    if sum(aging.values()) != overdue or overdue + upcoming + unknown_due_amount + later_pending != pending:
        raise ArithmeticError("Receivables buckets did not reconcile to the recorded balances.")
    unit = f" {currency}" if currency else ""
    message = f"Checked {count} invoice rows. Total amount: {total:,.2f}{unit}."
    if "status" in header or "amount_paid" in header:
        message += (f" Pending: {pending_count} totaling {pending:,.2f}{unit}."
                    f" Of those, overdue: {overdue_count} totaling {overdue:,.2f}{unit}.")
        if overdue:
            bands = ", ".join(f"{label}: {amount:,.2f}{unit}" for label, amount in aging.items() if amount)
            message += f" Overdue aging: {bands}."
        if unknown_due:
            message += f" Pending with no due date: {unknown_due} totaling {unknown_due_amount:,.2f}{unit}."
    else:
        message += " Add status or amount_paid to track pending payments and overdue amounts."
    if "status" in header or "amount_paid" in header:
        message += f" Fully paid invoices: {paid_count}."
        message += f" Due today or in the next 7 days: {upcoming_count} totaling {upcoming:,.2f}{unit}."
    repeated = sum(count >= 2 for count in late_by_customer.values())
    if repeated:
        message += f" Payment history: {repeated} customer groups have two or more recorded late payments."
    if repeated:
        for label, paid, late, days in sorted(payment_history.values(), key=lambda row: (-row[2], -row[3]))[:3]:
            if late >= 2:
                safe_label = " ".join(label.split())[:70]
                message += f"\n{safe_label}: {late}/{paid} dated paid invoices late, mean delay {days / late:.1f} days among late payments."
    if priority:
        _, row_number, balance, due, _ = priority
        evidence = f"due {due.isoformat()}" if due else "marked overdue with no due date"
        message += f" Collection priority: invoice table row {row_number}, {balance:,.2f}{unit} outstanding, {evidence}."
        message += (f" Unsent reminder draft: Please confirm the expected payment date for the outstanding "
                    f"balance of {balance:,.2f}{unit}. If payment has already been made, please share the reference.")
    if len(collection_queue) > 1:
        message += "\n\nNext collection candidates (review before contacting):"
        for _, row, reference, balance, due in collection_queue[1:]:
            # Invoice references are file data and are only used as report labels.
            label = reference if re.fullmatch(r"[A-Za-z0-9_-]{1,50}", reference) else f"table row {row}"
            timing = f"due {due.isoformat()}" if due else "due date missing"
            message += (f"\n- {label}: {balance:,.2f}{unit}, {timing}. "
                        "Draft: Could you confirm the expected payment date or share the payment reference?")
    return {"message": message, "has_reminder": priority is not None,
            "customer_contact": priority[4] if priority else None}
