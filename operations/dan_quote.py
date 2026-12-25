import csv
import re
from decimal import Decimal, InvalidOperation


def prepare_quote(message, price_path, policy_path):
    """Return a plain-text reply and source evidence, or raise for owner review."""
    def rows(path, fields):
        with open(path, encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            if not set(fields).issubset(reader.fieldnames or ()):
                raise ValueError(f"Missing columns in {path.name}: {', '.join(fields)}")
            for row in reader:
                yield reader.line_num, row

    request = f"{message.get('subject') or ''}\n{message.get('body') or ''}"
    matches = []
    for line, row in rows(price_path, ("sku", "name", "unit_price", "currency")):
        sku = (row["sku"] or "").strip()
        if sku and re.search(rf"(?<![\w-]){re.escape(sku)}(?![\w-])", request, re.IGNORECASE):
            matches.append((line, row))
    if len(matches) != 1:
        raise ValueError("Confirm a single SKU against the price list before replying.")
    price_line, item = matches[0]
    sku = item["sku"].strip()
    policies = [(line, row["terms"]) for line, row in rows(policy_path, ("sku", "terms"))
                if (row["sku"] or "").strip().casefold() == sku.casefold()]
    if len(policies) != 1 or not (policies[0][1] or "").strip():
        raise ValueError(f"Confirm the customer-facing terms for {sku} before replying.")
    try:
        price = Decimal(item["unit_price"] or "")
    except InvalidOperation as error:
        raise ValueError(f"Confirm the unit price for {sku}.") from error
    currency = (item["currency"] or "").strip().upper()
    name = (item["name"] or "").strip()
    if not price.is_finite() or price < 0 or not re.fullmatch(r"[A-Z]{3}", currency) or not name:
        raise ValueError(f"Confirm the name, price and currency for {sku}.")
    policy_line, terms = policies[0]
    body = (f"Thanks for your enquiry. The listed unit price for {name} ({sku}) is "
            f"{currency} {price:f}.\n\n{terms.strip()}\n\n"
            "We can confirm quantities, availability and delivery dates separately.")
    return body, f"{price_path.name} row {price_line}\n{policy_path.name} row {policy_line}"


def spoken_csv(name, roots):
    """Resolve a spoken CSV name without guessing between similarly named files."""
    from pathlib import Path

    name = re.sub(r"\s+(?:dot\s+)?(?:csv|c\s+s\s+v)$", ".csv", name.strip(), flags=re.I)
    path = Path(name.strip('"')).expanduser()
    if path.is_absolute():
        if path.suffix.casefold() == ".csv" and path.is_file():
            return path.resolve()
        raise ValueError("I could not find a CSV at that path.")

    def key(value):
        return re.sub(r"[\W_]+", "", value.casefold())

    wanted = key(re.sub(r"\.csv$", "", name, flags=re.I))
    matches = {item.resolve() for root in roots for item in root.glob("*.csv")
               if item.is_file() and key(item.stem) == wanted}
    if len(matches) != 1:
        raise ValueError("I need one matching CSV in Desktop, Downloads, or Documents. Say the full path if the name is missing or shared.")
    return matches.pop()


def read_quote_path_file(config_path):
    """Read two explicit CSV paths relative to the setup file or absolute."""
    from pathlib import Path

    with config_path.open(encoding="utf-8-sig") as source:
        lines = [line.strip().strip('"') for line in source.read(8193).splitlines() if line.strip()]
    if len(lines) != 2:
        raise ValueError("dan_path.txt needs exactly two nonempty lines: price list first, policy second.")
    files = tuple((config_path.parent / Path(line).expanduser()).resolve() for line in lines)
    if files[0] == files[1] or any(path.suffix.casefold() != ".csv" or not path.is_file() for path in files):
        raise ValueError("dan_path.txt must point to two different existing CSV files.")
    return files

def suggest_quote_candidate(subject, candidates, complete):
    """Ask the model for an index only. Gmail remains the source of every result."""
    import json

    subjects = [candidate[0][:180] for candidate in candidates]
    answer = complete(json.dumps({"requested_subject": subject[:180], "subjects": subjects}))
    match = re.fullmatch(r"\s*(\d{1,2})\s*[.]?\s*", answer or "")
    if match and 1 <= int(match[1]) <= len(subjects):
        return int(match[1])
    return None
