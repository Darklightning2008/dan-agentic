"""Local, reviewable invoice objective."""

import csv
import os
import re
from decimal import Decimal
from pathlib import Path

MAX_CSV_BYTES = 2_000_000
INVOICE_WORKFLOW_ID = "local-invoice-summary"


def matches_invoice_request(text):
    return all(re.search(pattern, text, re.I) for pattern in (
        r"\b(?:summari[sz]e|analy[sz]e|review|total)\b",
        r"\binvoices?\b",
        r"\bcsv\b",
    ))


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
    rows = csv.DictReader(data.decode("utf-8-sig").splitlines(keepends=True), strict=True)
    if not rows.fieldnames or rows.fieldnames.count("amount") != 1:
        raise ValueError("The invoice CSV needs exactly one amount column.")
    count = 0
    total = Decimal("0.00")
    for row in rows:
        check_cancelled()
        value = (row.get("amount") or "").strip()
        if None in row or not re.fullmatch(r"[+-]?\d{1,12}(?:\.\d{1,2})?", value, re.ASCII):
            raise ValueError(f"Invalid invoice amount or row shape near line {rows.line_num}.")
        total += Decimal(value)
        count += 1
    if not count:
        raise ValueError("The invoice CSV contains no invoice rows.")
    return {"message": f"Checked {count} invoice rows. Total amount: {total:,.2f}."}
