"""Native DAN dashboard for current work, run history and financial alerts."""
from datetime import datetime
from decimal import InvalidOperation

from modules.dan_collection_evidence import match_collections

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QPlainTextEdit, QTableWidget, QTableWidgetItem, QHeaderView, QTabWidget, QFormLayout, QMessageBox, QListWidget, QFrame, QProgressBar, QFileDialog)


class Dashboard(QWidget):
    def __init__(self, active_tasks, history, launch, audit=lambda: ()):
        super().__init__()
        self.active_tasks, self.history, self.audit = active_tasks, history, audit
        self.setWindowTitle("DAN | Operations")
        self.resize(1080, 740)
        self.setMinimumSize(615, 515)
        self.setObjectName("dashboard")
        self.setStyleSheet("""
            QWidget#dashboard { background:#131820; }
            QListWidget { background:#19212c; border:0; padding:6px; }
            QListWidget::item { padding:10px; }
            QListWidget::item:selected { background:#3c3427; color:#ffda94; }
            QFrame#metric { background:#202936; border:1px solid #354252; border-radius:7px; }
            QLabel#metricValue { font-size:18pt; color:#f3cb80; font-weight:600; }
            QProgressBar { background:#26303d; border:none; border-radius:3px; }
            QProgressBar::chunk { background:#66c1ac; }
            QTabWidget::pane { border:0; }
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
        shell = QHBoxLayout(self)
        shell.setContentsMargins(12, 12, 12, 12)
        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        sidebar = QVBoxLayout()
        brand = QLabel("DAN")
        brand.setObjectName("metricValue")
        sidebar.addWidget(brand)
        self.nav = QListWidget()
        self.nav.setFixedWidth(108)
        self.nav.addItems(["Overview", "Tools"])
        sidebar.addWidget(self.nav)
        shell.addLayout(sidebar)
        shell.addWidget(self.tabs, 1)
        self.nav.currentRowChanged.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self.nav.setCurrentRow)
        activity = QWidget()
        self.tabs.addTab(activity, "Activity")
        self.chat_index = None
        layout = QVBoxLayout(activity)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(12)
        title = QLabel("Operations dashboard")
        title.setObjectName("heading")
        layout.addWidget(title)
        metrics = QHBoxLayout()
        self.metrics = {}
        for name in ("Running", "Successful runs", "Failure rate"):
            card = QFrame()
            card.setObjectName("metric")
            content = QVBoxLayout(card)
            content.addWidget(QLabel(name))
            value = QLabel("—")
            value.setObjectName("metricValue")
            content.addWidget(value)
            self.metrics[name] = value
            metrics.addWidget(card)
        layout.addLayout(metrics)
        layout.addWidget(QLabel("Run outcomes · latest 20 recorded workflows"))
        self.outcomes = {}
        bars = QHBoxLayout()
        for status in ("success", "failed", "cancelled"):
            bars.addWidget(QLabel(status.capitalize()))
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(7)
            bar.setRange(0, 100)
            bars.addWidget(bar, 1)
            self.outcomes[status] = bar
        layout.addLayout(bars)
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
        self.quote_activity = QLabel()
        self.quote_activity.setWordWrap(True)
        layout.addWidget(self.quote_activity)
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
        evidence = QHBoxLayout()
        self.recovery = QLabel("Verified cash recovered: no evidence loaded")
        evidence.addWidget(self.recovery, 1)
        import_proof = QPushButton("Load collection evidence")
        import_proof.clicked.connect(self.load_collection_evidence)
        evidence.addWidget(import_proof)
        self.view_proof = QPushButton("View payment proof")
        self.view_proof.setEnabled(False)
        self.view_proof.clicked.connect(self.show_collection_evidence)
        evidence.addWidget(self.view_proof)
        layout.addLayout(evidence)
        self.collection_proof = ""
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
            ("Email", ("Show brief now", "Email Intelligence", "Quote review")),
            ("Customer requests", ("Review customer intake", "Customer handoffs")),
            ("Business intelligence", ("Customer relationship review", "Business anomaly review", "Business forecast")),
            ("Productivity", ("Focus session plan", "Calendar focus plan", "Research with sources")),
            ("Analysis", ("Operations brief", "Compare stock scenario", "Pilot metrics", "Find invoice email")),
            ("Build", ("Agent Studio", "Coding assistant", "Project Builder")),
            ("Files and web", ("Open website", "Screenshot", "Convert documents")),
            ("Media intake", ("Extract document text", "Review receipt", "Transcribe voice note")),
            ("Alerts", ("Customer alerts",)),
            ("Connections", ("Guided setup", "Sign in with Google", "API keys", "Local AI")),
            ("Live feeds", ("Customer live feed", "Business live feed")),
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

    def load_collection_evidence(self):
        folder = QFileDialog.getExistingDirectory(self, "Folder with invoices.csv, followups.csv and payments.csv")
        if not folder:
            return
        try:
            totals, proof = match_collections(folder)
        except (OSError, ValueError, InvalidOperation) as error:
            QMessageBox.warning(self, "Could not load collection evidence", str(error))
            return
        amounts = ", ".join(f"{currency} {amount:f}" for currency, amount in sorted(totals.items()))
        self.recovery.setText(f"Verified cash recovered: {amounts or 'no matching payments'}")
        self.collection_proof = "\n\n".join(proof)
        self.view_proof.setEnabled(bool(proof))

    def show_collection_evidence(self):
        box = QMessageBox(self)
        box.setWindowTitle("Payment evidence")
        box.setTextFormat(Qt.PlainText)
        box.setText("Payments recorded after approved, sent follow-ups in the supplied exports.")
        box.setDetailedText(self.collection_proof)
        box.exec()

    def show_run(self, row, _column=0):
        if not self._last_records or not 0 <= row < len(self._last_records):
            return
        from operations.dan_run_evidence import explain_run

        run = self._last_records[row]
        evidence = explain_run(run, self.audit())
        steps = "\n".join(f"{step.get('label', step.get('node_id'))}: {step.get('status')} ({run_duration(0, step.get('duration'))})"
                          for step in run.get("nodes", []))
        box = QMessageBox(self)
        box.setWindowTitle("Workflow run record")
        box.setTextFormat(Qt.PlainText)
        box.setText(f"{run.get('workflow', 'Workflow')} — {run.get('status', 'unknown')}\n"
                    f"Run ID: {run.get('id', 'Unavailable')}\n"
                    f"Triggered by: {run.get('run_source', 'Unavailable')}\n\n{steps}")
        box.setDetailedText(evidence)
        box.exec()

    def attach_chat(self, chat):
        self.nav.insertItem(1, "Chat")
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
        from dan_email_intelligence import quote_activity

        try:
            quote = quote_activity()
        except OSError:
            self.quote_activity.setText("Quote audit unavailable")
        else:
            self.quote_activity.setText(
                f"Quote activity  ·  {quote['drafted']} drafted  ·  {quote['escalated']} escalated"
                f"  ·  {quote['cancelled']} cancelled  ·  {quote['sent']} verified sent"
            )
        tasks = self.active_tasks()
        self.metrics["Running"].setText(str(len(tasks)))
        self.live.setText("\n".join(tasks[:4]) or "No workflows running.")
        records = self.history()
        if records == self._last_records:
            return
        self._last_records = records
        counts = {status: sum(item.get("status") == status for item in records)
                  for status in self.outcomes}
        self.metrics["Successful runs"].setText(str(counts["success"]))
        self.metrics["Failure rate"].setText(f'{counts["failed"] / len(records):.0%}' if records else "—")
        for status, bar in self.outcomes.items():
            count = counts[status]
            bar.setValue(round(100 * count / len(records)) if records else 0)
            bar.setToolTip(f"{count} of {len(records)} recorded runs")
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
