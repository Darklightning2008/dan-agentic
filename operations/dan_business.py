"""Local order allocation for a reviewed business objective."""

import csv
import datetime
import io
import json
import os
import re
import tempfile
import threading
import zipfile
from collections import Counter
from contextlib import closing
from pathlib import Path

ORDER_WORKFLOW_ID = "local-order-shortages"
MAX_BYTES = 8_000_000
MAX_ROWS = 20_000
MAX_COLUMNS = 64
_REPORT_LOCK = threading.Lock()
ALIASES = {
    "order_id": {"order", "order_number", "order_no"},
    "sku": {"item_sku", "product_sku", "item_code"},
    "quantity": {"qty", "order_qty", "ordered_quantity"},
    "available": {"on_hand", "stock_on_hand", "available_stock"},
}


def matches_order_request(text):
    return all(re.search(pattern, text, re.I) for pattern in (
        r"\b(?:analy[sz]e|compare|check|find|identify)\b", r"\borders?\b", r"\binventory\b",
    ))


def order_plan(orders, inventory, *, include_specialist=False):
    graph = {
        "id": ORDER_WORKFLOW_ID, "name": "Order shortage analysis", "enabled": False,
        "nodes": [
            {"id": "start", "type": "manual_trigger", "label": "Start approved run", "config": {}},
            {"id": "allocate", "type": "order_shortages", "label": "Validate files and allocate stock",
             "config": {"orders": os.fspath(orders), "inventory": os.fspath(inventory)}},
            {"id": "report", "type": "notify", "label": "Show shortage results",
             "config": {"message": "{{allocate.message}}"}},
        ],
        "edges": [
            {"from": "start", "to": "allocate", "port": "main"},
            {"from": "allocate", "to": "report", "port": "main"},
        ],
    }
    if include_specialist:
        graph["nodes"].extend([
            {"id": "specialist", "type": "order_specialist", "label": "Delegate verified shortages", "config": {}},
            {"id": "deliver", "type": "notify", "label": "Show report and unsent drafts",
             "config": {"message": "{{specialist.message}}"}},
        ])
        graph["edges"].extend([
            {"from": "report", "to": "specialist", "port": "main"},
            {"from": "specialist", "to": "deliver", "port": "main"},
        ])
    return graph


def save_order_report(desktop, result):
    """Atomically save a verified order-analysis result after the user opts in."""
    if not isinstance(result, str) or not result.strip() or len(result) > 100_000:
        raise ValueError("The verified order report is empty or exceeds the 100 KB save limit.")
    root = os.path.realpath(desktop)
    if not os.path.isdir(root):
        raise FileNotFoundError("The Desktop folder isn't available.")
    generated = datetime.datetime.now().astimezone()
    content = ("# Order fulfillment exception report\n\n"
               f"Generated: {generated.strftime('%Y-%m-%d %H:%M %Z')}\n\n"
               + result.strip() + "\n")
    stamp = generated.strftime("%Y%m%d_%H%M%S")
    temporary = None
    with _REPORT_LOCK:
        suffix = 1
        while True:
            extra = "" if suffix == 1 else f"_{suffix}"
            destination = os.path.join(root, f"DAN_Order_Report_{stamp}{extra}.md")
            if not os.path.exists(destination):
                break
            suffix += 1
        try:
            descriptor, temporary = tempfile.mkstemp(prefix=".dan-order-report-", suffix=".tmp", dir=root)
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
                output.write(content)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, destination)
        except OSError as error:
            if temporary and os.path.exists(temporary):
                os.remove(temporary)
            raise RuntimeError(f"Couldn't save the order report on your Desktop: {error}") from error
    return destination


def _records(rows, required, label, check_cancelled, resolve_column, corrections):
    header = next(rows, ())
    labels = [str(value or "").strip() for value in header]
    names = [re.sub(r"[\s-]+", "_", value.casefold()) for value in labels]
    if not names or len(names) > MAX_COLUMNS:
        raise ValueError(f"{label} needs a header with at most {MAX_COLUMNS} columns.")
    mapped = {key: names.index(key) for key in required if names.count(key) == 1}
    # Reserve exact matches for later fields before offering ambiguous choices.
    used = set(mapped.values())
    for key in required:
        if key in mapped:
            continue
        check_cancelled()
        options = [(i, value[:64]) for i, value in enumerate(labels) if value and i not in used]
        aliases = [i for i, _ in options if names[i] in ALIASES[key]]
        duplicates = [i for i, _ in options if names[i] == key]
        if len(aliases) == 1 and not duplicates:
            index, method = aliases[0], "recognized"
        elif resolve_column and options:
            index, method = resolve_column(label, key, options), "confirmed"
        else:
            raise ValueError(f"{label}: choose which header maps to '{key}' before continuing.")
        if index not in {i for i, _ in options}:
            raise ValueError(f"{label}: no valid column was selected for '{key}'.")
        mapped[key] = index
        used.add(index)
        corrections.append((label, index + 1, key, method))
    indices = [mapped[key] for key in required]
    for number, row in enumerate(rows, 2):
        check_cancelled()
        if number > MAX_ROWS + 1:
            raise ValueError(f"{label} exceeds {MAX_ROWS:,} data rows.")
        if all(value is None or value == "" for value in row):
            continue
        if len(row) > len(header) or any(index >= len(row) for index in indices):
            raise ValueError(f"{label} row {number} does not match the header.")
        yield number, [row[index] for index in indices]


def _read(path, required, label, check_cancelled, resolve_column, corrections):
    check_cancelled()
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"{label} exceeds the 8 MB input limit.")
    if Path(path).suffix.lower() == ".csv":
        rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        yield from _records(rows, required, label, check_cancelled, resolve_column, corrections)
        return
    if Path(path).suffix.lower() != ".xlsx":
        raise ValueError("Choose a CSV or XLSX file.")
    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise RuntimeError("Install openpyxl in DAN's Python environment to read XLSX files.") from error
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > 64_000_000:
            raise ValueError(f"{label} exceeds the expanded Excel size limit.")
    with closing(load_workbook(io.BytesIO(raw), read_only=True, keep_links=False)) as book:
        sheet = book.worksheets[0]
        if sheet.max_column and sheet.max_column > MAX_COLUMNS:
            raise ValueError(f"{label} exceeds {MAX_COLUMNS} worksheet columns.")
        yield from _records(sheet.values, required, label, check_cancelled, resolve_column, corrections)


def _identifier(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f"{label} must be a text identifier.")
    value = str(value).strip()
    if not value or len(value) > 64 or value.startswith("=") or not value.isprintable():
        raise ValueError(f"{label} must be a plain identifier of up to 64 characters.")
    return value


def _quantity(value, label, minimum):
    if not re.fullmatch(r"[0-9]{1,9}", str(value).strip()):
        raise ValueError(f"{label} must be a whole number of units.")
    units = int(value)
    if units < minimum:
        raise ValueError(f"{label} must be at least {minimum}.")
    return units


def verify_allocation(initial_stock, rows, demand, allocated, shortages, check_cancelled):
    """Reconcile the result independently from cumulative demand by SKU."""
    cumulative = Counter()
    expected = []
    for order, sku, quantity in rows:
        check_cancelled()
        available = initial_stock.get(sku, 0)
        previous_short = max(0, cumulative[sku] - available)
        cumulative[sku] += quantity
        short = max(0, cumulative[sku] - available) - previous_short
        if short:
            expected.append({"order_id": order, "sku": sku, "shortage": short,
                             "reason": "insufficient stock" if sku in initial_stock else "SKU missing from inventory"})
    covered = sum(min(units, initial_stock.get(sku, 0)) for sku, units in cumulative.items())
    if (demand != sum(cumulative.values()) or allocated != covered or shortages != expected
            or demand != allocated + sum(row["shortage"] for row in shortages)):
        raise RuntimeError("Allocation verification failed. DAN withheld the unverified shortage report.")


def analyze_orders(orders, inventory, check_cancelled=lambda: None, resolve_column=None, *, stock_change=None):
    stock = {}
    corrections = []
    for number, (sku, available) in _read(inventory, ("sku", "available"), "Inventory", check_cancelled,
                                          resolve_column, corrections):
        sku = _identifier(sku, f"Inventory row {number} SKU")
        if sku in stock:
            raise ValueError(f"Inventory row {number} repeats a SKU. Combine stock into one row per SKU.")
        stock[sku] = _quantity(available, f"Inventory row {number} available stock", 0)

    if stock_change is not None:
        sku, delta = stock_change
        if sku not in stock:
            raise ValueError(f"SKU {sku} is not in the inventory snapshot.")
        if stock[sku] + delta < 0:
            raise ValueError("The proposed change would make stock negative.")
        stock[sku] += delta
    initial_stock = stock.copy()
    demand = allocated = 0
    rows = []
    shortages = []
    for number, (order, sku, quantity) in _read(orders, ("order_id", "sku", "quantity"), "Orders", check_cancelled,
                                               resolve_column, corrections):
        order = _identifier(order, f"Orders row {number} order ID")
        sku = _identifier(sku, f"Orders row {number} SKU")
        quantity = _quantity(quantity, f"Orders row {number} quantity", 1)
        known = sku in stock
        remaining = stock.get(sku, 0)
        filled = min(quantity, remaining)
        if known:
            stock[sku] -= filled
        rows.append((order, sku, quantity))
        demand += quantity
        allocated += filled
        if filled < quantity:
            shortages.append({"order_id": order, "sku": sku, "shortage": quantity - filled,
                              "reason": "insufficient stock" if known else "SKU missing from inventory"})
    if not rows:
        raise ValueError("Orders contains no order lines.")
    check_cancelled()
    verify_allocation(initial_stock, rows, demand, allocated, shortages, check_cancelled)
    order_lines = len(rows)
    lines = [f"Checked {order_lines:,} order lines. Requested {demand:,} units, "
             f"allocated {allocated:,}, and found {demand - allocated:,} units short.",
             f"{len(shortages):,} short lines across {len({row['order_id'] for row in shortages}):,} orders.",
             "Verified demand, stock allocation by SKU, and every shortage line."]
    for label, column, key, method in corrections:
        lines.append(f"• {label} column {column} mapped to {key} ({method}).")
    for row in shortages[:15]:
        order = re.sub(r"([\\`*_{}\[\]()#+.!<>|~&-])", r"\\\1", row["order_id"])
        sku = re.sub(r"([\\`*_{}\[\]()#+.!<>|~&-])", r"\\\1", row["sku"])
        lines.append(f"• Order {order} / {sku} — {row['shortage']:,} short ({row['reason']})")
    if len(shortages) > 15:
        lines.append(f"Showing 15 of {len(shortages):,} short lines.")
    return {"order_lines": order_lines, "demand": demand, "allocated": allocated, "verified": True,
            "shortages": shortages, "message": "\n".join(lines)}


def _display_text(value):
    return re.sub(r"([\\`*_{}\[\]()#+.!<>|~&-])", r"\\\1", value)


def _draft_text(value, label, limit):
    if (not isinstance(value, str) or not 1 <= len(value.strip()) <= limit
            or any(not (char.isprintable() or char == "\n") for char in value)
            or re.search(r"\d|https?://|@", value, re.IGNORECASE)):
        raise ValueError(f"The reporting specialist returned invalid {label}. No drafts were published.")
    return value.strip()


def delegate_shortages(home, verified, check_cancelled):
    """Pass verified counts and anonymous references to the fulfillment specialist."""
    from dan_agents import run_agent

    if verified.get("verified") is not True:
        raise ValueError("The fulfillment specialist requires a verified allocation.")
    orders = {}
    for row in verified["shortages"]:
        check_cancelled()
        orders.setdefault(row["order_id"], []).append(row)
    selected = list(orders.items())[:8]
    cases = {
        f"C{number}": (order, rows)
        for number, (order, rows) in enumerate(selected, 1)
    }
    facts = {key: verified[key] for key in ("order_lines", "demand", "allocated")}
    facts["shortage_units"] = facts["demand"] - facts["allocated"]
    facts["affected_orders"] = len(orders)
    facts["draft_cases"] = [
        {"reference": ref, "shortage_lines": len(rows), "shortage_units": sum(row["shortage"] for row in rows)}
        for ref, (_, rows) in cases.items()
    ]
    request = (
        'Return JSON only with keys "management_summary" and "drafts". Use management_summary for short '
        'recommended actions and risks in plain text. In drafts, return exactly one object per draft_cases entry '
        'with keys "reference", "subject", and "body". Copy each case reference exactly. Write a neutral update '
        'about a fulfillment shortage for the customer. Use plain text without digits, links, addresses, '
        'product names, delivery dates, guarantees, or commitments. DAN adds verified order facts locally.'
    )
    check_cancelled()
    response = run_agent(home, "fulfillment_reporting", request, json.dumps(facts), allow_web=False)
    check_cancelled()
    try:
        draft = json.loads(re.sub(r"\A```(?:json)?\s*|\s*```\Z", "", response.strip(), flags=re.IGNORECASE))
    except (AttributeError, ValueError) as error:
        raise ValueError("The reporting specialist did not return valid JSON. No drafts were published.") from error
    if not isinstance(draft, dict) or not isinstance(draft.get("drafts"), list):
        raise ValueError("The reporting specialist did not return a report and draft list.")
    summary = _draft_text(draft.get("management_summary"), "management summary", 1000)
    drafts = {}
    for item in draft["drafts"]:
        ref = item.get("reference") if isinstance(item, dict) else None
        if not isinstance(ref, str) or ref not in cases or ref in drafts:
            raise ValueError("The specialist returned an unknown or duplicate order reference.")
        drafts[ref] = (_draft_text(item.get("subject"), "draft subject", 100),
                       _draft_text(item.get("body"), "draft body", 800))
    if drafts.keys() != cases.keys():
        raise ValueError("The specialist left one or more requested drafts incomplete.")
    text = [
        "## Management report",
        f"Verified demand: {facts['demand']:,} units. Allocated: {facts['allocated']:,}. "
        f"Shortage: {facts['shortage_units']:,} across {len(orders):,} orders.",
        "**Specialist recommendations**  \n" + _display_text(summary),
        f"## Customer drafts ({len(drafts)} of {len(orders)} affected orders)",
    ]
    for ref, (order, rows) in cases.items():
        check_cancelled()
        subject, body = drafts[ref]
        details = ", ".join(f"{_display_text(row['sku'])}: {row['shortage']:,} units short" for row in rows[:10])
        if len(rows) > 10:
            details += f", and {len(rows) - 10} more short lines"
        text.append(f"**Order {_display_text(order)} · {_display_text(subject)}**  \n"
                    f"{_display_text(body)}  \nVerified shortage: {details}.")
    return {"message": "\n\n".join(text)}
