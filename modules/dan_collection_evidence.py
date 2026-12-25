"""Match owner-exported collection evidence without modifying source files."""
import csv
from datetime import date
from decimal import Decimal
from pathlib import Path


def match_collections(folder):
    def read(filename, fields):
        with (Path(folder) / filename).open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if not set(fields.split()).issubset(reader.fieldnames or ()):
                raise ValueError(f"{filename} requires columns: {fields}")
            return [(reader.line_num, row) for row in reader]

    invoices = {}
    for line, row in read("invoices.csv", "invoice_id due_date currency"):
        key = row["invoice_id"].strip().casefold()
        currency = row["currency"].strip().upper()
        if not key or key in invoices or len(currency) != 3 or not currency.isalpha():
            raise ValueError(f"invoices.csv row {line} needs a unique invoice ID and currency code.")
        invoices[key] = (line, date.fromisoformat(row["due_date"]), currency)

    followups = {}
    for line, row in read("followups.csv", "invoice_id approved_date sent_date"):
        key = row["invoice_id"].strip().casefold()
        if key not in invoices or not row["approved_date"] or not row["sent_date"]:
            continue
        sent = date.fromisoformat(row["sent_date"])
        if invoices[key][1] < sent <= date.today() and date.fromisoformat(row["approved_date"]) <= sent:
            if key not in followups or sent < followups[key][0]:
                followups[key] = (sent, line)

    totals = {}
    proof = []
    seen = set()
    for line, row in read("payments.csv", "payment_id invoice_id paid_date amount currency"):
        payment_id = row["payment_id"].strip().casefold()
        if not payment_id or payment_id in seen:
            raise ValueError(f"payments.csv row {line} needs a unique payment ID.")
        seen.add(payment_id)
        key = row["invoice_id"].strip().casefold()
        if key not in followups:
            continue
        paid = date.fromisoformat(row["paid_date"])
        invoice_line, _, currency = invoices[key]
        sent, followup_line = followups[key]
        if not sent < paid <= date.today() or row["currency"].strip().upper() != currency:
            continue
        amount = Decimal(row["amount"])
        if not amount.is_finite() or amount <= 0:
            raise ValueError(f"payments.csv row {line} needs a positive finite amount.")
        totals[currency] = totals.get(currency, Decimal(0)) + amount
        proof.append(
            f"Invoice {row['invoice_id']} | Payment {row['payment_id']} | {currency} {amount:f} on {paid}\n"
            f"invoices.csv row {invoice_line} | followups.csv row {followup_line} "
            f"(sent {sent}) | payments.csv row {line}"
        )
    return totals, proof
