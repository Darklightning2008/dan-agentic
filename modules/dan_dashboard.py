"""Native DAN dashboard for current work, run history and financial alerts."""
from datetime import datetime

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QPlainTextEdit, QTableWidget, QTableWidgetItem, QHeaderView, QTabWidget, QFormLayout, QMessageBox)


class Dashboard(QWidget):
    def __init__(self, active_tasks, history, launch):
        super().__init__()
        self.active_tasks, self.history = active_tasks, history
        self.setWindowTitle("DAN | Operations")
        self.resize(880, 650)
        self.setMinimumSize(615, 515)
        self.setObjectName("dashboard")
        self.setStyleSheet("""
            QWidget#dashboard { background:#191815; }
            QWidget { color:#f4eee2; font:10pt 'Segoe UI'; }
            QLabel#heading { font-size:25pt; font-weight:600; }
            QLabel[section="true"] { font-size:13pt; font-weight:600; }
            QLabel#live { color:#dfcfb0; padding:7px 0; }
            QPushButton { background:#302c25; border:1px solid #645744; border-radius:6px; padding:8px 14px; }
            QPushButton:hover { background:#41382b; }
            QPushButton:focus { border:2px solid #f5d08a; }
            QPushButton[primary="true"] { background:#e4ba6e; color:#21190f; font-weight:600; }
            QPushButton[primary="true"]:hover { background:#f1cc89; }
            QTableWidget,QPlainTextEdit { background:#211f1b; border:1px solid #51483a;
                selection-background-color:#594628; selection-color:#fff5de; gridline-color:#51483a; }
            QHeaderView::section { background:#302a21; color:#f0d4a4; border:none; padding:7px; }
        """)
        shell = QVBoxLayout(self)
        shell.setContentsMargins(12, 12, 12, 12)
        self.tabs = QTabWidget()
        shell.addWidget(self.tabs)
        activity = QWidget()
        self.tabs.addTab(activity, "Activity")
        self.chat_index = None
        layout = QVBoxLayout(activity)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(12)
        title = QLabel("Operations dashboard")
        title.setObjectName("heading")
        layout.addWidget(title)
        actions = QHBoxLayout()
        for label in ("Workflows", "Review finances", "Stop workflows"):
            button = QPushButton(label)
            button.setProperty("primary", label == "Workflows")
            button.clicked.connect(lambda _checked=False, name=label: launch(name))
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        self._section(layout, "Running now")
        self.live = QLabel()
        self.live.setObjectName("live")
        self.live.setTextFormat(Qt.PlainText)
        self.live.setWordWrap(True)
        layout.addWidget(self.live)
        self._section(layout, "Recent runs")
        self.runs = QTableWidget(0, 4)
        self.runs.setHorizontalHeaderLabels(["Workflow", "Outcome", "Started", "Duration"])
        self.runs.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.runs.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.runs.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.runs.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.runs.verticalHeader().hide()
        self.runs.setEditTriggers(QTableWidget.NoEditTriggers)
        self.runs.setSelectionBehavior(QTableWidget.SelectRows)
        self.runs.cellDoubleClicked.connect(self.show_run)
        layout.addWidget(self.runs, 2)
        details = QPushButton("View selected run")
        details.clicked.connect(lambda: self.show_run(self.runs.currentRow()))
        layout.addWidget(details, 0, Qt.AlignLeft)
        self._section(layout, "Latest financial review")
        export = QPushButton("Export financial report")
        export.clicked.connect(lambda: launch("Export financial report"))
        layout.addWidget(export, 0, Qt.AlignLeft)
        self.alert = QPlainTextEdit()
        self.alert.setReadOnly(True)
        self.alert.setPlaceholderText("Financial reviews will appear here after they finish.")
        layout.addWidget(self.alert, 1)
        tools = QWidget()
        form = QFormLayout(tools)
        form.setContentsMargins(26, 22, 26, 22)
        for category, names in (
            ("Operations", ("Workflows", "Review finances", "Compare bank export")),
            ("Customer email", ("Find invoice email", "Email Intelligence")),
            ("Build", ("Agent Studio", "Coding assistant", "Project Builder")),
            ("Files and web", ("Open website", "Screenshot", "Convert documents")),
            ("Connections", ("Sign in with Google", "API keys", "Local AI")),
            ("Voice", ("Listen now", "Calibrate microphone", "Toggle wake word")),
            ("Preferences", ("Toggle idle hiding", "Toggle learning", "Review learning", "Install package")),
        ):
            row = QHBoxLayout()
            for name in names:
                button = QPushButton(name)
                button.clicked.connect(lambda _checked=False, label=name: launch(label))
                row.addWidget(button)
            row.addStretch()
            form.addRow(category, row)
        self.tabs.addTab(tools, "Tools")
        self._last_records = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)

    def show_run(self, row, _column=0):
        if not self._last_records or not 0 <= row < len(self._last_records):
            return
        run = self._last_records[row]
        steps = "\n".join(f"{step.get('label', step.get('node_id'))}: {step.get('status')} ({run_duration(0, step.get('duration'))})"
                          for step in run.get("nodes", []))
        box = QMessageBox(self)
        box.setWindowTitle("Workflow run record")
        box.setTextFormat(Qt.PlainText)
        box.setText(f"{run.get('workflow', 'Workflow')} — {run.get('status', 'unknown')}\n"
                    f"Run ID: {run.get('id', 'Unavailable')}\n\n{steps}")
        if run.get("error"):
            box.setDetailedText(run["error"])
        box.exec()

    def attach_chat(self, chat):
        self.chat_index = self.tabs.insertTab(1, chat, "Chat")

    def select_chat(self):
        self.tabs.setCurrentIndex(self.chat_index)

    def select_activity(self):
        self.tabs.setCurrentIndex(0)

    @staticmethod
    def _section(layout, text):
        label = QLabel(text)
        label.setProperty("section", True)
        layout.addWidget(label)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start(1750)

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def refresh(self):
        self.live.setText("\n".join(self.active_tasks()[:4]) or "No workflows running.")
        records = self.history()
        if records == self._last_records:
            return
        self._last_records = records
        self.runs.setRowCount(len(records) or 1)
        if not records:
            self.runs.setItem(0, 0, QTableWidgetItem("No runs yet"))
            return
        for row, item in enumerate(records):
            started = item.get("started")
            timestamp = datetime.fromtimestamp(started).strftime("%d %b, %H:%M") if started else "—"
            for col, value in enumerate((item.get("workflow", "Workflow"), item.get("status", "Unknown").capitalize(), timestamp,
                                         run_duration(started, item.get("finished")))):
                cell = QTableWidgetItem(value)
                cell.setToolTip(item.get("error") or value)
                self.runs.setItem(row, col, cell)


def run_duration(started, finished):
    if (not isinstance(started, (int, float)) or not isinstance(finished, (int, float))
            or finished < started):
        return "—"
    seconds = finished - started
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, remainder = divmod(round(seconds), 60)
    return f"{minutes}m {remainder:02d}s"