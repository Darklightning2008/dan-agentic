"""Name-only discovery of candidate business spreadsheets."""
import os
import re
import time
from pathlib import Path


def suggest_files(root, cancelled=lambda: False, *, seconds=3.0, max_depth=None):
    root = Path(root)
    deadline = time.monotonic() + seconds
    results = {"ledger": [], "invoices": []}
    for folder, dirs, files in os.walk(root, followlinks=False):
        if cancelled() or time.monotonic() >= deadline:
            break
        dirs[:] = [name for name in dirs if not os.path.islink(Path(folder, name))
                   and not getattr(os.path, "isjunction", lambda _: False)(Path(folder, name))]
        if max_depth is not None and len(Path(folder).relative_to(root).parts) >= max_depth:
            dirs.clear()
        for name in files:
            if cancelled() or time.monotonic() >= deadline:
                break
            path = Path(folder, name)
            stem = re.sub(r"[^a-z0-9]+", " ", path.stem.lower())
            if path.suffix.lower() in {".csv", ".xlsx"} and re.search(r"\b(ledger|cash flow|transactions)\b", stem):
                results["ledger"].append(path)
            if path.suffix.lower() in {".csv", ".xlsx"} and re.search(r"\b(invoices?|receivables)\b", stem):
                results["invoices"].append(path)
        if all(len(items) >= 12 for items in results.values()):
            break
    return {kind: sorted(paths, key=lambda path: (len(path.parts), str(path).casefold()))[:12]
            for kind, paths in results.items()}
