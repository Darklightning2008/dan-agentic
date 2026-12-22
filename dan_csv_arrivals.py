"""Detect completed CSV arrivals without reading spreadsheet contents."""
import os
from pathlib import Path


class CsvArrivals:
    def __init__(self, root):
        self.root = Path(root)
        self.known = self.snapshot() or {}
        self.pending = {}

    def snapshot(self):
        try:
            with os.scandir(self.root) as files:
                result = {}
                for item in files:
                    if item.name.lower().endswith(".csv") and item.is_file(follow_symlinks=False):
                        stat = item.stat(follow_symlinks=False)
                        result[item.path] = (stat.st_size, stat.st_mtime_ns)
                return result
        except OSError:
            return None

    def poll(self):
        current = self.snapshot()
        if current is None:
            return []
        ready = []
        for path, stamp in current.items():
            if path not in self.known or path in self.pending:
                if self.pending.get(path) == stamp and stamp[0]:
                    ready.append(path)
                    del self.pending[path]
                else:
                    self.pending[path] = stamp
        self.pending = {path: stamp for path, stamp in self.pending.items() if path in current}
        self.known = current
        return ready
