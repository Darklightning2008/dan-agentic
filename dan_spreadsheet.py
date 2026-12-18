"""Bounded, local spreadsheet metrics for CSV, TSV, and XLSX files."""

import csv
import os
import re
import zipfile
from xml.etree import ElementTree


MAX_ROWS = 100_000
MAX_FILE_BYTES = 30 * 1024 * 1024


def _column_number(reference):
    letters = re.match(r"([A-Z]+)", reference.upper())
    if not letters:
        return 0
    number = 0
    for char in letters.group(1):
        number = number * 26 + ord(char) - 64
    return number - 1


def _xlsx_sheets(path):
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if sum(entry.file_size for entry in entries) > 40 * 1024 * 1024:
            raise ValueError("This workbook expands beyond DAN's safe 40 MB analysis limit.")
        names = [entry.filename for entry in entries]
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(node.itertext()) for node in root]
        worksheets = sorted((name for name in names
                             if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)),
                            key=lambda name: int(re.search(r"sheet(\d+)", name).group(1)))
        for index, name in enumerate(worksheets, 1):
            root = ElementTree.fromstring(archive.read(name))
            rows = []
            for row in root.iter():
                if not row.tag.endswith("}row"):
                    continue
                values = []
                for cell in row:
                    if not cell.tag.endswith("}c"):
                        continue
                    col = _column_number(cell.attrib.get("r", ""))
                    if col < 0:
                        continue
                    value_node = next((child for child in cell if child.tag.endswith("}v")), None)
                    inline = next((child for child in cell if child.tag.endswith("}is")), None)
                    value = "" if value_node is None else value_node.text or ""
                    if inline is not None:
                        value = "".join(inline.itertext())
                    elif cell.attrib.get("t") == "s" and value:
                        try:
                            value = shared[int(value)]
                        except (ValueError, IndexError):
                            value = ""
                    while len(values) <= col:
                        values.append("")
                    values[col] = value
                if any(str(value).strip() for value in values):
                    rows.append(values)
                    if len(rows) > MAX_ROWS + 1:
                        raise ValueError("This spreadsheet exceeds DAN's 100,000-row analysis limit.")
            if rows:
                yield f"Sheet {index}", rows


def _csv_rows(path, extension):
    with open(path, "r", encoding="utf-8-sig", newline="") as source:
        sample = source.read(8192)
        source.seek(0)
        delimiter = "\t" if extension == ".tsv" else None
        if delimiter is None:
            try:
                delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
            except csv.Error:
                delimiter = ","
        rows = []
        for row in csv.reader(source, delimiter=delimiter):
            if any(str(value).strip() for value in row):
                rows.append(row)
                if len(rows) > MAX_ROWS + 1:
                    raise ValueError("This spreadsheet exceeds DAN's 100,000-row analysis limit.")
        return [("Data", rows)]


def _analyze_sheet(name, rows):
    if not rows:
        return f"{name}: the spreadsheet is empty."
    headers = [str(value).strip() or f"Column {index + 1}" for index, value in enumerate(rows[0])]
    width = max([len(headers)] + [len(row) for row in rows[1:]])
    headers.extend(f"Column {index + 1}" for index in range(len(headers), width))
    body = [row + [""] * (width - len(row)) for row in rows[1:]]
    lines = [f"{name}: {len(body):,} data rows, {width} columns."]
    missing_total = 0
    numeric_summaries = []
    for col, header in enumerate(headers):
        values = [str(row[col]).strip() for row in body]
        missing = sum(not value for value in values)
        missing_total += missing
        numeric = []
        for value in values:
            if not value:
                continue
            normalized = value.replace(",", "").replace("$", "").replace("€", "").replace("£", "")
            normalized = normalized.strip()
            if normalized.startswith("(") and normalized.endswith(")"):
                normalized = "-" + normalized[1:-1]
            try:
                numeric.append(float(normalized))
            except ValueError:
                numeric = []
                break
        if numeric:
            average = sum(numeric) / len(numeric)
            lines.append(f"• {header}: sum {sum(numeric):,.2f}; average {average:,.2f}; "
                         f"min {min(numeric):,.2f}; max {max(numeric):,.2f} ({len(numeric):,} values).")
            numeric_summaries.append(header)
    lines.insert(1, f"Missing cells: {missing_total:,}.")
    if not numeric_summaries:
        lines.append("No fully numeric columns were found.")
    return "\n".join(lines)


def analyze_spreadsheet(path):
    """Return deterministic metrics without transmitting file contents."""
    if os.path.getsize(path) > MAX_FILE_BYTES:
        raise ValueError("The file is larger than DAN's 30 MB analysis limit.")
    extension = os.path.splitext(path)[1].casefold()
    if extension not in {".csv", ".tsv", ".xlsx"}:
        raise ValueError("Spreadsheet analysis supports CSV, TSV, and XLSX files.")
    sheets = _xlsx_sheets(path) if extension == ".xlsx" else _csv_rows(path, extension)
    reports = [_analyze_sheet(name, rows) for name, rows in sheets]
    if not reports:
        return "The spreadsheet is empty."
    return "\n\n".join(reports)
