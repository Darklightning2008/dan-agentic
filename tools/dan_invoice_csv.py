"""Conservative, in-memory cleanup for invoice CSV exports."""

import csv
import io
import re

ALIASES = {"invoice_amount": "amount", "invoice_total": "amount", "paid_amount": "amount_paid",
           "payment_status": "status", "payment_due_date": "due_date", "total_amount": "amount",
           "billed_amount": "amount", "date_paid": "paid_date", "due_on": "due_date",
           "invoice_number": "invoice_id", "customer_name": "customer", "billing_email": "customer_email"}


def column_name(value):
    name = re.sub(r"[\s-]+", "_", value.strip().casefold())
    return ALIASES.get(name, name)


class InvoiceRow(list):
    def __init__(self, values, source_line):
        super().__init__(values)
        self.source_line = source_line


def invoice_csv_rows(data, check_cancelled, notes):
    text = data.decode("utf-8-sig")
    candidates = []
    for delimiter in (",", ";", "\t"):
        rows = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        try:
            for index, row in enumerate(rows):
                check_cancelled()
                if index >= 40:
                    break
                names = [column_name(cell) for cell in row]
                if "amount" in names:
                    candidates.append((index, delimiter, names, rows))
                    break
                # Only skip introductory text, never a populated data table.
                if sum(bool(cell.strip()) for cell in row) > 1:
                    break
        except csv.Error:
            continue
    if not candidates:
        raise ValueError("Couldn't find an invoice header. Label the invoice total column amount.")
    # Single-column headers parse identically with every delimiter.
    if len(candidates) > 1 and not all(item[2] == ["amount"] for item in candidates):
        raise ValueError("CSV separator is unclear. Export one invoice table with a consistent separator.")
    skipped, delimiter, header, rows = candidates[0]
    if skipped:
        notes.append(f"Skipped {skipped} introductory rows.")
    if delimiter != ",":
        notes.append("Detected the CSV separator.")
    yield header
    repeated = 0
    for values in rows:
        check_cancelled()
        if [column_name(cell) for cell in values] == header:
            repeated += 1
            continue
        if len(values) == len(header):
            for key in ("amount", "amount_paid"):
                if key in header:
                    pos = header.index(key)
                    value = values[pos].strip()
                    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+\.\d{2}", value):
                        values[pos] = value.replace(",", "")
            if any(cell.strip().lower() in {"subtotal", "total", "grand total"} for cell in values):
                raise ValueError(f"Possible summary row at CSV line {rows.line_num}. Remove it or label the invoice clearly.")
        yield InvoiceRow(values, rows.line_num)
    if repeated:
        notes.append(f"Skipped {repeated} repeated header rows.")
