"""Qt windows and the desktop orb interface."""

import importlib.util
import queue
import re
import subprocess
import sys
import webbrowser
from pathlib import Path

from jarvis_core import (
    ACC1,
    ACC2,
    ACC3,
    Brain,
    CURRENT,
    CYAN,
    ICON_ICO,
    ICON_PNG,
    MENU_QSS,
    MUTED,
    NAME,
    QApplication,
    QBrush,
    QColor,
    QFileDialog,
    QFont,
    QFontMetrics,
    QFrame,
    QHBoxLayout,
    QIcon,
    QInputDialog,
    QLabel,
    QLineEdit,
    QLinearGradient,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPoint,
    QPointF,
    QPushButton,
    QRadialGradient,
    QRect,
    QRectF,
    QScrollArea,
    QSizeGrip,
    QSystemTrayIcon,
    QTimer,
    QVBoxLayout,
    QWidget,
    QMessageBox,
    QObject,
    Qt,
    SHOT_DIR,
    STYLE,
    Signal,
    TEXT,
    VOICES,
    _HOME,
    close_windows,
    convert_to_md,
    desktop_icon_center,
    fmt_clock,
    get_app_index,
    has_ai,
    human_dur,
    list_windows,
    load_conf,
    json,
    math,
    move_to_recycle_bin,
    open_path,
    os,
    pix_to_b64,
    pyautogui,
    quote,
    read_api_secret,
    special_dir,
    store_api_secret,
    threading,
    time,
    todo_load,
    todo_save,
    traceback,
    update_conf,
)

from jarvis_voice import (
    Voice,
    alarm,
    ping,
    speak,
)
from PySide6.QtWidgets import (QComboBox, QGridLayout, QPlainTextEdit, QSizePolicy, QTextBrowser,
                               QGraphicsView, QGraphicsScene, QGraphicsItem, QGraphicsRectItem,
                               QGraphicsTextItem, QGraphicsPathItem, QListWidgetItem,
                               QProgressBar, QCheckBox)
from PySide6.QtGui import QAction
from PySide6.QtGui import QImage
from jarvis_builder import create_project, save_code_artifact
import jarvis_workflows
import jarvis_agents
import jarvis_learning
import jarvis_installer
import jarvis_coding
import jarvis_calls
import jarvis_phone
import jarvis_telegram
import jarvis_gmail
import jarvis_n8n
import jarvis_hologram
import webbrowser

def style_menu(m):
    """Rounded, borderless, dark popup menu."""
    m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    m.setAttribute(Qt.WA_TranslucentBackground)
    m.setStyleSheet(MENU_QSS)
    return m

class Snip(QWidget):
    """Full-screen overlay: drag a rectangle over the part of the screen you have a doubt about."""
    done = Signal(object)    # QPixmap or None

    def __init__(self, shot):
        super().__init__()
        self.shot = shot
        self.a = self.b = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setCursor(Qt.CrossCursor)
        self.setGeometry(QApplication.primaryScreen().geometry())

    def _src(self, r):
        sx = self.shot.width() / self.width(); sy = self.shot.height() / self.height()
        return QRect(int(r.x() * sx), int(r.y() * sy), int(r.width() * sx), int(r.height() * sy))

    def paintEvent(self, _):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self.shot)
        p.fillRect(self.rect(), QColor(0, 10, 20, 140))
        if self.a is not None and self.b is not None:
            r = QRect(self.a, self.b).normalized()
            p.drawPixmap(r, self.shot, self._src(r))
            p.setPen(QPen(QColor(CYAN), 2)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(r), 6, 6)
        msg = "Drag to select your question   ·   Esc to cancel"
        f = QFont("Segoe UI", 11); p.setFont(f)
        w = QFontMetrics(f).horizontalAdvance(msg) + 40
        pill = QRectF((self.width() - w) / 2, 22, w, 36)
        p.setPen(Qt.NoPen); p.setBrush(QColor(17, 20, 29, 225)); p.drawRoundedRect(pill, 18, 18)
        p.setPen(QColor(TEXT)); p.drawText(pill, Qt.AlignCenter, msg)

    def mousePressEvent(self, e):
        self.a = self.b = e.position().toPoint(); self.update()

    def mouseMoveEvent(self, e):
        if self.a is not None:
            self.b = e.position().toPoint(); self.update()

    def mouseReleaseEvent(self, e):
        if self.a is None:
            return
        r = QRect(self.a, e.position().toPoint()).normalized()
        if r.width() < 12 or r.height() < 12:
            return self._finish(None)
        self._finish(self.shot.copy(self._src(r)))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self._finish(None)

    def _finish(self, pix):
        self.done.emit(pix)
        self.close()

class DragBar(QWidget):
    """The title bar of a panel: drag it to move the whole panel."""
    def __init__(self, win):
        super().__init__()
        self.win, self._off = win, None
        self.setCursor(Qt.SizeAllCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._off = e.globalPosition().toPoint() - self.win.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._off is not None and e.buttons() & Qt.LeftButton:
            self.win.move(e.globalPosition().toPoint() - self._off)

    def mouseReleaseEvent(self, e):
        if self._off is not None:
            self._off = None
            self.win.remember()

class Panel(QWidget):
    """Frameless, rounded glass window: movable by its title bar, resizable from the corner, remembers its place."""
    def __init__(self, title, size, key):
        super().__init__()
        self.key = key
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        conf = load_conf()
        sz = conf.get(f"size_{key}") or list(size)
        self.resize(int(sz[0]), int(sz[1]))
        self.saved_pos = conf.get(f"pos_{key}")
        if self.saved_pos:
            self.move(int(self.saved_pos[0]), int(self.saved_pos[1]))
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        self.root = QFrame(); self.root.setObjectName("root"); outer.addWidget(self.root)
        lay = QVBoxLayout(self.root); lay.setContentsMargins(16, 12, 16, 12)
        bar = DragBar(self); bl = QHBoxLayout(bar); bl.setContentsMargins(0, 0, 0, 4)
        lab = QLabel(title); lab.setObjectName("title")
        close = QPushButton("✕"); close.setObjectName("close"); close.clicked.connect(self.hide)
        bl.addWidget(lab); bl.addStretch(); bl.addWidget(close)
        lay.addWidget(bar)
        self.body = QVBoxLayout(); lay.addLayout(self.body, 1)
        grip_row = QHBoxLayout(); grip_row.addStretch(); grip_row.addWidget(QSizeGrip(self)); lay.addLayout(grip_row)

    def remember(self):
        update_conf(**{f"pos_{self.key}": [self.x(), self.y()], f"size_{self.key}": [self.width(), self.height()]})
        self.saved_pos = [self.x(), self.y()]

    def hideEvent(self, e):
        self.remember()
        super().hideEvent(e)


class ProjectBuildSignals(QObject):
    completed = Signal(object)
    failed = Signal(str)


class PackageInstallSignals(QObject):
    finished = Signal(str, str)  # package, error


class TelegramCallSignals(QObject):
    auth_requested = Signal(str, str, object)
    incoming_call = Signal(int, str)
    status = Signal(str, str)
    failed = Signal(str)


class ProjectBuilderWindow(Panel):
    def __init__(self, dog):
        super().__init__("PROJECT BUILDER", (760, 700), "project_builder")
        self.setWindowFlags(Qt.Window)
        self.setMinimumSize(680, 620)
        icon_path = ICON_ICO if os.path.exists(ICON_ICO) else ICON_PNG
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        minimize_button = self.findChild(QPushButton, "close")
        if minimize_button is not None:
            minimize_button.setText("—")
            minimize_button.setToolTip("Minimize · project generation continues")
            try:
                minimize_button.clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            minimize_button.clicked.connect(self.showMinimized)
        self.dog = dog
        self.signals = ProjectBuildSignals()
        self.signals.completed.connect(self._build_completed)
        self.signals.failed.connect(self._build_failed)
        self.is_building = False
        self.project = None
        self.files = []
        self.pending_artifact = None

        self.body.addWidget(QLabel("Describe the program or website"))
        self.request = QPlainTextEdit()
        self.request.setPlaceholderText("What should it do?")
        self.request.setMaximumHeight(90)
        self.body.addWidget(self.request)

        options = QHBoxLayout()
        options.addWidget(QLabel("Project type"))
        self.kind = QComboBox()
        self.kind.addItem("Website (HTML / CSS / JavaScript)", "website")
        self.kind.addItem("Python program", "python")
        options.addWidget(self.kind, 1)
        self.body.addLayout(options)

        self.body.addWidget(QLabel("Extra context (optional — paste requirements or examples here)"))
        self.context = QPlainTextEdit()
        self.context.setPlaceholderText("Add or paste context Jarvis should use for this project.")
        self.body.addWidget(self.context, 1)

        actions = QHBoxLayout()
        self.generate_button = QPushButton("Generate and save to Desktop")
        self.generate_button.setProperty("accent", True)
        self.generate_button.clicked.connect(self._start_build)
        actions.addWidget(self.generate_button)
        self.open_folder_button = QPushButton("Open project folder")
        self.open_folder_button.setEnabled(False)
        self.open_folder_button.clicked.connect(self._open_folder)
        actions.addWidget(self.open_folder_button)
        self.preview_button = QPushButton("Preview website in browser")
        self.preview_button.setVisible(False)
        self.preview_button.clicked.connect(self._preview_website)
        actions.addWidget(self.preview_button)
        self.body.addLayout(actions)

        self.safety_note = QLabel(
            "Review the source before previewing; website preview runs page scripts in your browser. "
            "Python files are never run automatically.")
        self.safety_note.setWordWrap(True)
        self.body.addWidget(self.safety_note)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        self.busy_indicator = QProgressBar()
        self.busy_indicator.setRange(0, 0)
        self.busy_indicator.setTextVisible(False)
        self.busy_indicator.hide()
        self.body.addWidget(self.busy_indicator)

        preview = QHBoxLayout()
        self.file_list = QListWidget()
        self.file_list.setMaximumWidth(220)
        self.file_list.currentRowChanged.connect(self._show_file)
        preview.addWidget(self.file_list)
        source_column = QVBoxLayout()
        self.code_preview = QPlainTextEdit()
        self.code_preview.setReadOnly(True)
        self.code_preview.setPlaceholderText("Generated source files will appear here.")
        source_actions = QHBoxLayout()
        self.copy_source_button = QPushButton("Copy full source")
        self.copy_source_button.setEnabled(False)
        self.copy_source_button.clicked.connect(self._copy_source)
        source_actions.addWidget(self.copy_source_button)
        self.open_source_button = QPushButton("Open selected file")
        self.open_source_button.setEnabled(False)
        self.open_source_button.clicked.connect(self._open_selected_file)
        source_actions.addWidget(self.open_source_button)
        source_actions.addStretch(1)
        source_column.addLayout(source_actions)
        source_column.addWidget(self.code_preview, 1)
        preview.addLayout(source_column, 1)
        self.body.addLayout(preview, 2)

    def prepare(self, request="", kind="website"):
        self.request.setPlainText(request)
        index = self.kind.findData(kind)
        self.kind.setCurrentIndex(index if index >= 0 else 0)
        self.kind.setEnabled(True)
        self.generate_button.setEnabled(True)
        self.generate_button.setText("Generate and save to Desktop")
        self.context.clear()
        self._clear_project()

    def _clear_project(self):
        self.project = None
        self.files = []
        self.file_list.clear()
        self.code_preview.clear()
        self.copy_source_button.setEnabled(False)
        self.open_source_button.setEnabled(False)
        self.open_folder_button.setEnabled(False)
        self.preview_button.setVisible(False)
        self.status.setText("")

    def _start_build(self):
        request = self.request.toPlainText().strip()
        context = self.context.toPlainText().strip()
        kind = self.kind.currentData()
        if not request:
            self.status.setText("Describe what the project should do first.")
            return
        if self.is_building:
            return
        self.is_building = True
        self.generate_button.setEnabled(False)
        self.generate_button.setText("Generating…")
        self.busy_indicator.show()
        self.status.setText("Generating the project and saving its files to Desktop...")

        def build():
            try:
                project = create_project(request, context, kind, special_dir("desktop"))
            except Exception as error:
                self.signals.failed.emit(str(error))
            else:
                self.signals.completed.emit(project)

        threading.Thread(target=build, daemon=True).start()

    def _build_completed(self, project):
        self.is_building = False
        self.generate_button.setEnabled(True)
        self.generate_button.setText("Generate and save to Desktop")
        self.busy_indicator.hide()
        self.project = project
        self.files = project["files"]
        self.file_list.clear()
        for path, _ in self.files:
            self.file_list.addItem(path)
        if self.files:
            self.file_list.setCurrentRow(0)
        self.open_folder_button.setEnabled(True)
        is_website = project["kind"] == "website"
        self.preview_button.setVisible(is_website)
        self.status.setText(f"Saved {project['name']} to {project['folder']}. Review the files below.")
        if self.pending_artifact is not None:
            pending, self.pending_artifact = self.pending_artifact, None
            QTimer.singleShot(0, lambda artifact=pending: self.load_artifact(artifact))

    def load_artifact(self, project):
        if self.is_building:
            self.pending_artifact = project
            self.status.setText("Code from chat is saved and queued to open after this build finishes.")
            return
        self._clear_project()
        self.generate_button.setEnabled(True)
        self.generate_button.setText("Generate and save to Desktop")
        self.kind.setEnabled(True)
        self._build_completed(project)
        if project["kind"] == "source":
            self.generate_button.setEnabled(False)
            self.generate_button.setText("Source sent from chat")
            self.kind.setEnabled(False)

    def _build_failed(self, error):
        self.is_building = False
        self.generate_button.setEnabled(True)
        self.generate_button.setText("Try again")
        self.busy_indicator.hide()
        self.status.setText("Project build failed: " + error)
        if self.pending_artifact is not None:
            pending, self.pending_artifact = self.pending_artifact, None
            QTimer.singleShot(0, lambda artifact=pending: self.load_artifact(artifact))

    def closeEvent(self, event):
        if self.is_building:
            event.ignore()
            self.showMinimized()
            return
        super().closeEvent(event)

    def _show_file(self, index):
        if 0 <= index < len(self.files):
            self.code_preview.setPlainText(self.files[index][1])
            self.copy_source_button.setEnabled(True)
            self.open_source_button.setEnabled(True)

    def _copy_source(self):
        if 0 <= self.file_list.currentRow() < len(self.files):
            QApplication.clipboard().setText(self.files[self.file_list.currentRow()][1])
            self.status.setText("Copied the complete selected source file to the clipboard.")

    def _open_selected_file(self):
        if 0 <= self.file_list.currentRow() < len(self.files):
            path = os.path.join(self.project["folder"], self.files[self.file_list.currentRow()][0])
            if not open_path(path):
                self.status.setText("Couldn't open the selected source file.")

    def _open_folder(self):
        if self.project and not open_path(self.project["folder"]):
            self.status.setText("The project was saved, but Windows couldn't open its folder.")

    def _preview_website(self):
        if not self.project or self.project["kind"] != "website":
            return
        index_file = os.path.join(self.project["folder"], "index.html")
        if not os.path.isfile(index_file) or not webbrowser.open(Path(index_file).resolve().as_uri()):
            self.status.setText("The website was saved, but Jarvis couldn't open its preview.")


class CodingSignals(QObject):
    finished = Signal(str, object)
    progress = Signal(str)


class CodingAssistantWindow(Panel):
    """Review-first edits to an existing source file, with installed skill references."""
    def __init__(self, dog):
        super().__init__("CODING ASSISTANT", (900, 760), "coding_assistant")
        # This is a normal desktop window: it should have a taskbar icon and stay
        # behind other applications when it doesn't have focus.
        self.setWindowFlags(Qt.Window)
        self.setMinimumSize(720, 640)
        icon_path = ICON_ICO if os.path.exists(ICON_ICO) else ICON_PNG
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        # The panel's custom close control now minimizes, keeping long requests
        # visible on the taskbar while their background worker continues.
        minimize_button = self.findChild(QPushButton, "close")
        if minimize_button is not None:
            minimize_button.setText("—")
            minimize_button.setToolTip("Minimize · background work continues")
            try:
                minimize_button.clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            minimize_button.clicked.connect(self.showMinimized)
        self.dog = dog
        self.signals = CodingSignals()
        self.signals.finished.connect(self._finished)
        self.signals.progress.connect(self._set_status)
        self.busy = False
        self.proposal = None
        self.body.addWidget(QLabel("Edit an existing source file"))

        file_row = QHBoxLayout()
        self.file_path = QLineEdit()
        self.file_path.setPlaceholderText("Select a source file — Jarvis detects its language")
        file_row.addWidget(self.file_path, 1)
        choose = QPushButton("Choose file")
        choose.clicked.connect(self._choose_file)
        file_row.addWidget(choose)
        self.body.addLayout(file_row)

        context_row = QHBoxLayout()
        context_row.addWidget(QLabel("Project folder context (optional)"))
        self.context_folder = QLineEdit()
        self.context_folder.setPlaceholderText("Include related source files from a project folder")
        context_row.addWidget(self.context_folder, 1)
        choose_folder = QPushButton("Choose folder")
        choose_folder.clicked.connect(self._choose_context_folder)
        context_row.addWidget(choose_folder)
        self.body.addLayout(context_row)

        agent_row = QHBoxLayout()
        agent_row.addWidget(QLabel("Coding specialist"))
        self.agent_choice = QComboBox()
        active_agents = [agent for agent in jarvis_agents.load_agents(_HOME) if agent["enabled"]]
        for agent in active_agents:
            self.agent_choice.addItem(agent["name"], agent["id"])
        coding_index = self.agent_choice.findData("coding")
        if coding_index >= 0:
            self.agent_choice.setCurrentIndex(coding_index)
        agent_row.addWidget(self.agent_choice, 1)
        self.body.addLayout(agent_row)

        skill_row = QHBoxLayout()
        skill_row.addWidget(QLabel("Install skill from public GitHub repo"))
        self.skill_url = QLineEdit()
        self.skill_url.setPlaceholderText("https://github.com/owner/repo/tree/main/path/to/skill")
        skill_row.addWidget(self.skill_url, 1)
        self.install_button = QPushButton("Install skill")
        self.install_button.clicked.connect(self._install_skill)
        skill_row.addWidget(self.install_button)
        self.body.addLayout(skill_row)
        skill_heading = QHBoxLayout()
        skill_heading.addWidget(QLabel("Coding skills · check to include with your next edit"), 1)
        select_skills = QPushButton("Select all")
        select_skills.clicked.connect(lambda: self._set_skills_checked(True))
        clear_skills = QPushButton("Clear")
        clear_skills.clicked.connect(lambda: self._set_skills_checked(False))
        skill_heading.addWidget(select_skills)
        skill_heading.addWidget(clear_skills)
        self.body.addLayout(skill_heading)
        self.skills = QListWidget()
        self.skills.setMaximumHeight(125)
        self.body.addWidget(self.skills)
        self._refresh_skills()

        self.request = QPlainTextEdit()
        self.request.setMaximumHeight(88)
        self.request.setPlaceholderText("Describe the change you want Jarvis to make")
        self.body.addWidget(self.request)
        actions = QHBoxLayout()
        self.generate_button = QPushButton("Suggest changes")
        self.generate_button.setProperty("accent", True)
        self.generate_button.clicked.connect(self._generate)
        actions.addWidget(self.generate_button)
        self.apply_button = QPushButton("Apply reviewed edit")
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self._apply)
        actions.addWidget(self.apply_button)
        self.rollback_button = QPushButton("Roll back latest edit")
        self.rollback_button.clicked.connect(self._rollback_latest)
        actions.addWidget(self.rollback_button)
        self.body.addLayout(actions)
        self.diff = QPlainTextEdit()
        self.diff.setReadOnly(True)
        self.diff.setFont(QFont("Consolas", 9))
        self.diff.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.diff.setPlaceholderText("Jarvis's proposed diff will appear here. Nothing is written until you apply it.")
        self.body.addWidget(self.diff, 1)
        self.busy_indicator = QProgressBar()
        self.busy_indicator.setRange(0, 0)
        self.busy_indicator.setTextVisible(False)
        self.busy_indicator.hide()
        self.body.addWidget(self.busy_indicator)
        self.status = QLabel("Skills are loaded as untrusted text guidance; installing them never runs their code.")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)

    def _choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose source file", "",
            "Source and text files (*.py *.pyw *.js *.mjs *.cjs *.jsx *.ts *.tsx *.java *.kt *.c *.h *.cc *.cpp *.cs *.go *.rs *.rb *.php *.swift *.scala *.sh *.ps1 *.sql *.html *.css *.scss *.vue *.svelte *.dart *.lua *.r *.jl *.ex *.hs *.pl *.json *.yaml *.yml *.toml *.xml *.md *.mdx *.tf *.proto *.graphql);;All files (*)")
        if path:
            self.file_path.setText(path)
            self.proposal = None
            self.apply_button.setEnabled(False)
            self.diff.clear()
            language = jarvis_coding.language_for_path(path)
            self.status.setText(f"Detected language: {language}")

    def _choose_context_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose project folder for context", self.context_folder.text())
        if folder:
            self.context_folder.setText(folder)
            self.status.setText("Project context enabled. Jarvis will include up to 16 small neighboring source files.")

    def _refresh_skills(self, checked_ids=None):
        if checked_ids is None:
            checked_ids = {
                self.skills.item(index).data(Qt.UserRole)
                for index in range(self.skills.count())
                if self.skills.item(index).checkState() == Qt.Checked
            }
        self.skills.clear()
        for skill in jarvis_coding.list_skills():
            item = QListWidgetItem(skill["name"])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if skill["id"] in checked_ids else Qt.Unchecked)
            item.setToolTip(f"{skill['description'] or skill['id']}\n{skill['path']}")
            item.setData(Qt.UserRole, skill["id"])
            self.skills.addItem(item)

    def _set_skills_checked(self, checked):
        state = Qt.Checked if checked else Qt.Unchecked
        for index in range(self.skills.count()):
            self.skills.item(index).setCheckState(state)

    def _set_busy(self, label):
        self.busy = True
        self.generate_button.setEnabled(False)
        self.install_button.setEnabled(False)
        self.skill_url.setEnabled(False)
        self.busy_indicator.show()
        self.status.setText(label)

    def _set_status(self, label):
        self.status.setText(label)

    def _install_skill(self):
        url = self.skill_url.text().strip()
        if not url or self.busy:
            self.status.setText("Paste a public GitHub repository or skill-folder URL first.")
            return
        self._set_busy("Preparing to check the GitHub repository…")
        def install():
            try:
                result = jarvis_coding.install_skill_from_github(
                    url, progress=self.signals.progress.emit)
                self.signals.finished.emit("skill", result)
            except Exception as error:
                self.signals.finished.emit("error", error)
        threading.Thread(target=install, daemon=True, name="jarvis-skill-install").start()

    def _generate(self):
        path = self.file_path.text().strip()
        request = self.request.toPlainText().strip()
        context_dir = self.context_folder.text().strip()
        agent_id = self.agent_choice.currentData()
        if self.busy:
            return
        if not path or not request:
            self.status.setText("Choose an existing file and describe the change first.")
            return
        self.proposal = None
        self.apply_button.setEnabled(False)
        self.diff.clear()
        skill_ids = [
            self.skills.item(index).data(Qt.UserRole)
            for index in range(self.skills.count())
            if self.skills.item(index).checkState() == Qt.Checked
        ]
        self._set_busy("Reading the file and preparing a proposed diff…")
        def generate():
            try:
                result = jarvis_coding.generate_edit(path, request, skill_ids, context_dir, agent_id)
                self.signals.finished.emit("proposal", result)
            except Exception as error:
                self.signals.finished.emit("error", error)
        threading.Thread(target=generate, daemon=True, name="jarvis-code-edit").start()

    def _finished(self, kind, value):
        self.busy = False
        self.generate_button.setEnabled(True)
        self.install_button.setEnabled(True)
        self.skill_url.setEnabled(True)
        self.busy_indicator.hide()
        if kind == "error":
            self.status.setText("Couldn't complete that action: " + str(value))
        elif kind == "skill":
            checked_ids = {
                self.skills.item(index).data(Qt.UserRole)
                for index in range(self.skills.count())
                if self.skills.item(index).checkState() == Qt.Checked
            }
            checked_ids.update(skill["id"] for skill in value)
            self._refresh_skills(checked_ids)
            self.skill_url.clear()
            names = ", ".join(skill["name"] for skill in value)
            self.status.setText(
                f"Installed {len(value)} skill(s): {names[:500]}. Select relevant skills above for a code edit.")
        elif kind == "proposal":
            self.proposal = value
            self.diff.setPlainText(value["diff"])
            self.apply_button.setEnabled(value["diff"] != "No changes were proposed.")
            self.status.setText(f"{value['language']} · {value['summary']} — review the diff before applying.")
        elif kind == "applied":
            self.proposal = None
            self.apply_button.setEnabled(False)
            self.status.setText(f"Applied edit. Rollback is available (record {value['id'][:8]}).")

    def _apply(self):
        if not self.proposal:
            return
        box = QMessageBox(self)
        box.setWindowTitle("Apply reviewed code change")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Apply Jarvis's proposed change to {os.path.basename(self.proposal['path'])}?")
        box.setInformativeText("Jarvis will save a backup first. You can roll back later if the file hasn't changed again.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        box.button(QMessageBox.Yes).setText("Apply edit")
        if box.exec() != QMessageBox.Yes:
            return
        try:
            record = jarvis_coding.apply_edit(self.proposal)
            self._finished("applied", record)
        except Exception as error:
            self._finished("error", str(error))

    def _rollback_latest(self):
        records = jarvis_coding.edit_history()
        record = next((row for row in records if not row.get("rolled_back")), None)
        if not record:
            self.status.setText("There are no edits available to roll back.")
            return
        box = QMessageBox(self)
        box.setWindowTitle("Roll back code edit")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Restore {os.path.basename(record.get('path', 'source file'))} to its saved version?")
        box.setInformativeText("Rollback stops if the file has changed since Jarvis applied the edit.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.Cancel)
        box.button(QMessageBox.Yes).setText("Restore backup")
        if box.exec() != QMessageBox.Yes:
            return
        try:
            jarvis_coding.rollback_edit(record["id"])
            self.status.setText("Restored the saved version of " + os.path.basename(record["path"]) + ".")
        except Exception as error:
            self.status.setText("Rollback stopped: " + str(error))

    def closeEvent(self, event):
        if self.busy:
            # Keep the task and progress attached to a live taskbar window.
            event.ignore()
            self.showMinimized()
            return
        super().closeEvent(event)


class AgentManagerSignals(QObject):
    finished = Signal(str, object)


class AgentManagerWindow(Panel):
    """Create specialist profiles that Jarvis can route explicit tasks to."""
    def __init__(self, dog):
        super().__init__("JARVIS AGENT STUDIO", (940, 800), "agent_studio")
        self.setWindowFlags(Qt.Window)
        self.setMinimumSize(760, 660)
        icon_path = ICON_ICO if os.path.exists(ICON_ICO) else ICON_PNG
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.dog = dog
        self.agents = jarvis_agents.load_agents(_HOME)
        self.agent_id = None
        self.busy = False
        self.signals = AgentManagerSignals()
        self.signals.finished.connect(self._finished)

        self.body.addWidget(QLabel(
            "Specialist agents are profiles Jarvis can call for a task. They answer or draft plans; "
            "actions still go through Jarvis's existing review and confirmation steps."))
        example = QLabel("Try: ‘Ask my diagnostics agent to explain this error’ or ‘Ask my stock news and finance agent for today's company news.’")
        example.setWordWrap(True)
        self.body.addWidget(example)

        split = QHBoxLayout()
        self.agent_list = QListWidget()
        self.agent_list.setMinimumWidth(230)
        self.agent_list.currentRowChanged.connect(self._select_agent)
        split.addWidget(self.agent_list)

        editor = QVBoxLayout()
        editor.addWidget(QLabel("Agent name"))
        self.name = QLineEdit()
        self.name.setPlaceholderText("For example: Study Planner")
        editor.addWidget(self.name)
        editor.addWidget(QLabel("Short description"))
        self.description = QLineEdit()
        self.description.setPlaceholderText("What should this agent specialize in?")
        editor.addWidget(self.description)
        editor.addWidget(QLabel("Role instructions"))
        self.instructions = QPlainTextEdit()
        self.instructions.setPlaceholderText("Describe the agent's role, approach, and limits.")
        editor.addWidget(self.instructions, 1)
        options = QHBoxLayout()
        self.web_search = QCheckBox("Allow live web search for this agent")
        self.enabled = QCheckBox("Agent enabled")
        options.addWidget(self.web_search)
        options.addWidget(self.enabled)
        editor.addLayout(options)
        split.addLayout(editor, 1)
        self.body.addLayout(split, 3)

        buttons = QHBoxLayout()
        for label, slot in (("New agent", self._new_agent), ("Save agent", self._save_agent),
                            ("Delete custom agent", self._delete_agent)):
            button = QPushButton(label)
            if label == "Save agent":
                button.setProperty("accent", True)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        self.body.addLayout(buttons)

        self.body.addWidget(QLabel("Try the selected agent"))
        self.task = QPlainTextEdit()
        self.task.setMaximumHeight(76)
        self.task.setPlaceholderText("Describe a task for the selected agent")
        self.body.addWidget(self.task)
        run_row = QHBoxLayout()
        self.run_button = QPushButton("Run agent")
        self.run_button.setProperty("accent", True)
        self.run_button.clicked.connect(self._run_agent)
        run_row.addWidget(self.run_button)
        self.activity = QProgressBar()
        self.activity.setRange(0, 0)
        self.activity.setTextVisible(False)
        self.activity.hide()
        run_row.addWidget(self.activity, 1)
        self.body.addLayout(run_row)
        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setPlaceholderText("Agent response appears here")
        self.body.addWidget(self.result, 2)
        self.status = QLabel("Built-in agents are ready. Create or edit profiles here; invoke them by name in chat.")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        self._refresh_list()

    def _refresh_list(self, select_id=None):
        self.agents = jarvis_agents.load_agents(_HOME)
        self.agent_list.blockSignals(True)
        self.agent_list.clear()
        selected_row = 0
        for index, agent in enumerate(self.agents):
            state = "On" if agent["enabled"] else "Off"
            kind = "Built-in" if agent["built_in"] else "Custom"
            self.agent_list.addItem(f"{agent['name']}  ·  {state}  ·  {kind}")
            if agent["id"] == select_id:
                selected_row = index
        self.agent_list.setCurrentRow(selected_row if self.agents else -1)
        self.agent_list.blockSignals(False)
        if self.agents:
            self._select_agent(self.agent_list.currentRow())

    def _select_agent(self, row):
        if not 0 <= row < len(self.agents):
            self.agent_id = None
            return
        agent = self.agents[row]
        self.agent_id = agent["id"]
        self.name.setText(agent["name"])
        self.description.setText(agent["description"])
        self.instructions.setPlainText(agent["instructions"])
        self.web_search.setChecked(agent["web"])
        self.enabled.setChecked(agent["enabled"])
        self.run_button.setEnabled(agent["enabled"] and not self.busy)
        self.status.setText(f"{agent['name']} · {'Built-in profile' if agent['built_in'] else 'Custom profile'}")

    def _new_agent(self):
        self.agent_list.clearSelection()
        self.agent_id = None
        self.name.clear()
        self.description.clear()
        self.instructions.clear()
        self.web_search.setChecked(False)
        self.enabled.setChecked(True)
        self.run_button.setEnabled(False)
        self.status.setText("Describe the new agent's role, then save it.")
        self.name.setFocus()

    def _save_agent(self):
        name = self.name.text().strip()
        if not name:
            self.status.setText("Give this agent a name first.")
            return
        existing = next((agent for agent in self.agents if agent["id"] == self.agent_id), None)
        agent_id = self.agent_id or jarvis_agents.new_agent_id(name)
        if not existing:
            base, suffix = agent_id, 2
            while any(agent["id"] == agent_id for agent in self.agents):
                agent_id = f"{base[:58]}_{suffix}"
                suffix += 1
        candidate = {
            "id": agent_id, "name": name, "description": self.description.text().strip(),
            "instructions": self.instructions.toPlainText().strip(),
            "web": self.web_search.isChecked(), "enabled": self.enabled.isChecked(),
            "built_in": bool(existing and existing["built_in"]),
        }
        updated = [agent for agent in self.agents if agent["id"] != agent_id]
        updated.append(candidate)
        try:
            self.agents = jarvis_agents.save_agents(_HOME, updated)
        except (ValueError, OSError) as error:
            self.status.setText("Couldn't save this agent: " + str(error))
            return
        self._refresh_list(agent_id)
        self.status.setText(f"Saved '{name}'. Ask Jarvis: ‘Ask my {name.lower()} agent to …’")

    def _delete_agent(self):
        agent = next((item for item in self.agents if item["id"] == self.agent_id), None)
        if not agent or agent["built_in"]:
            self.status.setText("Built-in agents can't be deleted; you can turn them off instead.")
            return
        updated = [item for item in self.agents if item["id"] != self.agent_id]
        try:
            jarvis_agents.save_agents(_HOME, updated)
        except (ValueError, OSError) as error:
            self.status.setText("Couldn't delete this agent: " + str(error))
            return
        self._refresh_list()
        self.status.setText(f"Deleted custom agent '{agent['name']}'.")

    def _run_agent(self):
        if self.busy or not self.agent_id:
            self.status.setText("Select or save an enabled agent first.")
            return
        request = self.task.toPlainText().strip()
        if not request:
            self.status.setText("Describe a task for the selected agent first.")
            return
        self.busy = True
        self.run_button.setEnabled(False)
        self.activity.show()
        self.status.setText("Jarvis is routing this task to the selected agent…")
        agent_id = self.agent_id
        def run():
            try:
                value = jarvis_agents.run_agent(_HOME, agent_id, request)
                self.signals.finished.emit("result", value)
            except Exception as error:
                self.signals.finished.emit("error", str(error))
        threading.Thread(target=run, daemon=True, name="jarvis-agent-run").start()

    def _finished(self, kind, value):
        self.busy = False
        self.activity.hide()
        self.run_button.setEnabled(bool(self.agent_id and any(
            agent["id"] == self.agent_id and agent["enabled"] for agent in self.agents)))
        if kind == "result":
            self.result.setPlainText(value)
            self.status.setText("Agent finished. Review its response before taking action.")
        else:
            self.status.setText("Agent couldn't complete that task: " + str(value))

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
            self.showMinimized()
            return
        super().closeEvent(event)


class WorkflowSignals(QObject):
    generated = Signal(object)
    notification = Signal(str)
    finished = Signal(str)


class WorkflowBuilderWindow(Panel):
    """Simple connected node-chain editor for safe, manually started workflows."""
    def __init__(self, dog):
        super().__init__("WORKFLOW BUILDER", (700, 620), "workflow_builder")
        self.dog = dog
        self.workflows = jarvis_workflows.load_workflows(_HOME)
        self.steps = []
        self.signals = WorkflowSignals()
        self.busy = False
        self.signals.generated.connect(self._generated)
        self.signals.notification.connect(self._notify)
        self.signals.finished.connect(self._finished)

        self.body.addWidget(QLabel("Describe a workflow for Jarvis to draft"))
        self.request = QPlainTextEdit()
        self.request.setPlaceholderText("Example: Open my study website, wait 2 seconds, then remind me to review notes.")
        self.request.setMaximumHeight(70)
        self.body.addWidget(self.request)
        top = QHBoxLayout()
        self.generate = QPushButton("Draft with AI")
        self.generate.setProperty("accent", True)
        self.generate.clicked.connect(self._generate)
        top.addWidget(self.generate)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Workflow name")
        top.addWidget(self.name, 1)
        self.body.addLayout(top)

        saved_row = QHBoxLayout()
        saved_row.addWidget(QLabel("Saved workflows"))
        self.saved = QComboBox()
        self.saved.currentIndexChanged.connect(self._load)
        saved_row.addWidget(self.saved, 1)
        self.body.addLayout(saved_row)
        self._refresh_saved()

        self.body.addWidget(QLabel("Manual start → steps run in order"))
        self.nodes = QListWidget()
        self.nodes.setMinimumHeight(190)
        self.body.addWidget(self.nodes, 1)
        row = QHBoxLayout()
        self.node_type = QComboBox()
        for label, key in (("Open website", "open_url"), ("Create Desktop folder", "create_folder"),
                           ("Wait", "wait"), ("Show notification", "notify")):
            self.node_type.addItem(label, key)
        row.addWidget(self.node_type, 1)
        for label, fn in (("Add", self._add), ("Remove", self._remove),
                          ("↑", lambda: self._move(-1)), ("↓", lambda: self._move(1))):
            button = QPushButton(label)
            button.clicked.connect(fn)
            row.addWidget(button)
        self.body.addLayout(row)

        buttons = QHBoxLayout()
        save = QPushButton("Save workflow")
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        run = QPushButton("Review and run")
        run.setProperty("accent", True)
        run.clicked.connect(self._run)
        buttons.addWidget(run)
        self.body.addLayout(buttons)
        self.status = QLabel("Review the steps before saving or running. Runs start only when you confirm.")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)

    def _refresh_saved(self, select=None):
        self.saved.blockSignals(True)
        self.saved.clear()
        self.saved.addItem("New workflow", None)
        for index, item in enumerate(self.workflows):
            self.saved.addItem(item["name"], index)
        if select is not None:
            self.saved.setCurrentIndex(select + 1)
        self.saved.blockSignals(False)

    def _load(self, index):
        value = self.saved.itemData(index)
        if value is None:
            self.name.clear()
            self.steps = []
        else:
            item = self.workflows[value]
            self.name.setText(item["name"])
            self.steps = list(item["steps"])
        self._render()

    def _render(self):
        self.nodes.clear()
        self.nodes.addItem("▶  Manual start")
        for step in self.steps:
            self.nodes.addItem("↓  " + jarvis_workflows.describe_step(step))

    def _generate(self):
        if self.busy or not self.request.toPlainText().strip():
            self.status.setText("Describe what the workflow should do first.")
            return
        request = self.request.toPlainText().strip()
        self.busy = True
        self.generate.setEnabled(False)
        self.status.setText("Drafting workflow steps...")
        def task():
            try:
                draft = jarvis_workflows.generate_workflow(request)
            except Exception as error:
                draft = {"error": str(error)}
            self.signals.generated.emit(draft)
        threading.Thread(target=task, daemon=True).start()

    def _generated(self, draft):
        self.busy = False
        self.generate.setEnabled(True)
        if "error" in draft:
            self.status.setText(draft["error"])
            return
        self.name.setText(draft["name"])
        self.steps = draft["steps"]
        self._render()
        self.status.setText("Draft ready. Review and edit the connected steps.")

    def _add(self):
        kind = self.node_type.currentData()
        if kind == "open_url":
            value, ok = QInputDialog.getText(self, "Open website", "Website URL (http:// or https://):")
            step = {"type": kind, "url": value.strip()}
        elif kind == "create_folder":
            value, ok = QInputDialog.getText(self, "Create Desktop folder", "Folder name:")
            step = {"type": kind, "name": value.strip()}
        elif kind == "wait":
            value, ok = QInputDialog.getInt(self, "Wait", "Seconds (1–300):", 5, 1, 300)
            step = {"type": kind, "seconds": value}
        else:
            value, ok = QInputDialog.getText(self, "Show notification", "Message:")
            step = {"type": kind, "message": value.strip()}
        if not ok:
            return
        try:
            self.steps = jarvis_workflows.validate_workflow({"name": "Draft", "steps": self.steps + [step]})["steps"]
        except ValueError as error:
            self.status.setText(str(error))
            return
        self._render()
        self.nodes.setCurrentRow(self.nodes.count() - 1)

    def _remove(self):
        index = self.nodes.currentRow() - 1
        if 0 <= index < len(self.steps):
            self.steps.pop(index)
            self._render()

    def _move(self, offset):
        index = self.nodes.currentRow() - 1
        target = index + offset
        if 0 <= index < len(self.steps) and 0 <= target < len(self.steps):
            self.steps[index], self.steps[target] = self.steps[target], self.steps[index]
            self._render()
            self.nodes.setCurrentRow(target + 1)

    def _save(self):
        try:
            workflow = jarvis_workflows.validate_workflow({"name": self.name.text(), "steps": self.steps})
            match = next((i for i, old in enumerate(self.workflows)
                          if old["name"].casefold() == workflow["name"].casefold()), None)
            if match is None:
                self.workflows.append(workflow)
                match = len(self.workflows) - 1
            else:
                self.workflows[match] = workflow
            self.workflows = jarvis_workflows.save_workflows(_HOME, self.workflows)
            self._refresh_saved(match)
            self.status.setText(f"Saved '{workflow['name']}'.")
        except (ValueError, OSError) as error:
            self.status.setText(str(error))

    def _run(self):
        if self.busy:
            self.status.setText("Wait for the current workflow task to finish.")
            return
        try:
            workflow = jarvis_workflows.validate_workflow({"name": self.name.text(), "steps": self.steps})
        except ValueError as error:
            self.status.setText(str(error))
            return
        if not workflow["steps"]:
            self.status.setText("Add at least one step before running.")
            return
        details = "\n".join(f"{i}. {jarvis_workflows.describe_step(step)}"
                            for i, step in enumerate(workflow["steps"], 1))
        box = QMessageBox(self)
        box.setWindowTitle("Review workflow run")
        box.setIcon(QMessageBox.Question)
        box.setText(f"Run '{workflow['name']}' now?")
        box.setInformativeText("Review the full step list. Nothing runs unless you confirm.")
        box.setDetailedText(details)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Run workflow")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        self.status.setText("Running workflow...")
        self.busy = True
        def notify(message):
            self.signals.notification.emit(message)
        def task():
            try:
                jarvis_workflows.run_workflow(workflow, special_dir("desktop"), notify)
                result = f"Workflow '{workflow['name']}' finished."
            except Exception as error:
                result = "Workflow stopped: " + str(error)
            self.signals.finished.emit(result)
        threading.Thread(target=task, daemon=True).start()

    def _finished(self, message):
        self.busy = False
        self.status.setText(message)
        self.dog.on_reply(message, "happy", message)

    def _notify(self, message):
        self.dog.on_reply(message, "happy", message)


class WorkflowRuntimeSignals(QObject):
    drafted = Signal(object)
    finished = Signal(object)
    notification = Signal(str)


class WorkflowCanvas(QGraphicsView):
    node_selected = Signal(str)
    node_double_clicked = Signal(str)
    positions_changed = Signal()

    def __init__(self, parent=None):
        self.scene_object = QGraphicsScene()
        super().__init__(self.scene_object, parent)
        self.setRenderHint(QPainter.Antialiasing)
        self.setBackgroundBrush(QColor(13, 17, 28))
        self.setMinimumHeight(360)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._workflow = None

    def set_workflow(self, workflow):
        self._workflow = workflow
        scene = self.scene_object
        scene.clear()
        by_id = {node["id"]: node for node in workflow["nodes"]}
        width, height = 220, 88
        for edge in workflow["edges"]:
            source, target = by_id[edge["from"]], by_id[edge["to"]]
            sx, sy = source["position"]
            tx, ty = target["position"]
            yoffset = -20 if edge["port"] == "true" else (20 if edge["port"] == "false" else 0)
            path = QPainterPath(QPointF(sx + width, sy + height / 2 + yoffset))
            path.cubicTo(QPointF(sx + width + 85, sy + height / 2 + yoffset),
                         QPointF(tx - 85, ty + height / 2), QPointF(tx, ty + height / 2))
            line = QGraphicsPathItem(path)
            line.setPen(QPen(QColor(94, 124, 190), 2))
            line.setZValue(-1)
            scene.addItem(line)
            if edge["port"] != "main":
                tag = QGraphicsTextItem(edge["port"])
                tag.setDefaultTextColor(QColor(170, 190, 235))
                tag.setFont(QFont("Segoe UI", 8))
                tag.setPos((sx + tx) / 2 + 30, (sy + ty) / 2 - 12 + yoffset)
                tag.setAcceptedMouseButtons(Qt.NoButton)
                tag.setZValue(-0.5)
                scene.addItem(tag)
        for node in workflow["nodes"]:
            x, y = node["position"]
            card = QGraphicsRectItem(0, 0, width, height)
            card.setPos(x, y)
            card.setPen(QPen(QColor(105, 143, 225), 1.5))
            card.setBrush(QColor(30, 38, 58))
            card.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
                          QGraphicsItem.GraphicsItemFlag.ItemIsSelectable |
                          QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
            card.setData(0, node["id"])
            card.setZValue(1)
            scene.addItem(card)
            title = QGraphicsTextItem(node["label"], card)
            title.setDefaultTextColor(QColor(235, 241, 255))
            title.setFont(QFont("Segoe UI", 10, QFont.DemiBold))
            title.setPos(12, 8)
            title.setTextWidth(width - 24)
            title.setAcceptedMouseButtons(Qt.NoButton)
            detail = QGraphicsTextItem(jarvis_workflows.node_description(node), card)
            detail.setDefaultTextColor(QColor(167, 181, 207))
            detail.setFont(QFont("Segoe UI", 8))
            detail.setPos(12, 39)
            detail.setTextWidth(width - 24)
            detail.setAcceptedMouseButtons(Qt.NoButton)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-60, -50, 60, 50))

    def selected_node_id(self):
        selected = self.scene_object.selectedItems()
        return selected[0].data(0) if selected else None

    def select_node(self, node_id):
        for item in self.scene_object.items():
            if item.data(0) == node_id:
                item.setSelected(True)
                self.centerOn(item)
                break

    def positions(self):
        result = {}
        for item in self.scene_object.items():
            node_id = item.data(0)
            if node_id:
                result[node_id] = [item.pos().x(), item.pos().y()]
        return result

    def _node_at(self, event):
        item = self.itemAt(event.position().toPoint())
        while item is not None and item.data(0) is None:
            item = item.parentItem()
        return item.data(0) if item is not None else None

    def mousePressEvent(self, event):
        node_id = self._node_at(event)
        if node_id:
            self.node_selected.emit(node_id)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        node_id = self._node_at(event)
        if node_id:
            self.node_double_clicked.emit(node_id)
        super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.positions_changed.emit()


class GraphWorkflowBuilderWindow(Panel):
    """Visual node editor for native workflows with triggers, branching, and run history."""
    def __init__(self, dog):
        super().__init__("WORKFLOW AUTOMATIONS", (980, 850), "workflow_graph")
        self.dog = dog
        self.workflows = jarvis_workflows.load_workflows(_HOME)
        self.workflow = jarvis_workflows.new_workflow()
        self.busy = False
        self.signals = WorkflowRuntimeSignals()
        self.signals.drafted.connect(self._drafted)
        self.signals.finished.connect(self._execution_finished)
        self.signals.notification.connect(lambda text: self.dog.on_reply(text, "happy", text))

        header = QHBoxLayout()
        self.saved = QComboBox()
        self.saved.currentIndexChanged.connect(self._load)
        header.addWidget(self.saved, 1)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Workflow name")
        self.name.setText(self.workflow["name"])
        header.addWidget(self.name, 1)
        self.body.addLayout(header)
        self._refresh_saved()

        prompt_row = QHBoxLayout()
        self.draft_request = QPlainTextEdit()
        self.draft_request.setPlaceholderText("Describe a workflow and its trigger; the Automation Agent will draft a node graph.")
        self.draft_request.setMaximumHeight(56)
        prompt_row.addWidget(self.draft_request, 1)
        draft_button = QPushButton("Draft with Automation Agent")
        draft_button.clicked.connect(self._draft_workflow)
        prompt_row.addWidget(draft_button)
        self.body.addLayout(prompt_row)

        trigger_row = QHBoxLayout()
        trigger_row.addWidget(QLabel("Trigger"))
        self.trigger_kind = QComboBox()
        for label, key in (("Manual", "manual_trigger"), ("On a schedule", "schedule_trigger"),
                           ("When a file changes", "file_trigger")):
            self.trigger_kind.addItem(label, key)
        trigger_row.addWidget(self.trigger_kind)
        set_trigger = QPushButton("Set trigger")
        set_trigger.clicked.connect(self._set_trigger)
        trigger_row.addWidget(set_trigger)
        self.activation = QPushButton("Enable automation")
        self.activation.clicked.connect(self._toggle_enabled)
        trigger_row.addWidget(self.activation)
        credential_button = QPushButton("Manage API credentials")
        credential_button.clicked.connect(self._save_credential)
        trigger_row.addWidget(credential_button)
        self.body.addLayout(trigger_row)

        tools = QHBoxLayout()
        self.add_type = QComboBox()
        for label, kind in (("Open website", "open_url"), ("Create folder", "create_folder"),
                             ("Wait", "wait"), ("Notify", "notify"), ("Set data", "set_data"),
                             ("If / else", "if"), ("HTTP request", "http_request"),
                             ("AI agent", "ai_agent")):
            self.add_type.addItem(label, kind)
        tools.addWidget(self.add_type, 1)
        for label, slot in (("Add node", self._add_node), ("Configure", self._configure_selected),
                            ("Connect", self._connect_nodes), ("Remove", self._remove_node)):
            button = QPushButton(label)
            button.clicked.connect(slot)
            tools.addWidget(button)
        self.body.addLayout(tools)

        self.canvas = WorkflowCanvas(self)
        self.canvas.node_double_clicked.connect(self._configure_node_by_id)
        self.canvas.node_selected.connect(self._select_node)
        self.canvas.positions_changed.connect(self._positions_changed)
        self.body.addWidget(self.canvas, 1)

        row = QHBoxLayout()
        save = QPushButton("Save")
        save.clicked.connect(self._save)
        row.addWidget(save)
        self.run_button = QPushButton("Review and run")
        self.run_button.setProperty("accent", True)
        self.run_button.clicked.connect(self._run)
        row.addWidget(self.run_button)
        history_button = QPushButton("Refresh history")
        history_button.clicked.connect(self._refresh_history)
        row.addWidget(history_button)
        retry = QPushButton("Retry selected run")
        retry.clicked.connect(self._retry)
        row.addWidget(retry)
        self.body.addLayout(row)
        self.history = QListWidget()
        self.history.setMaximumHeight(120)
        self.history.itemDoubleClicked.connect(self._show_execution)
        self.body.addWidget(self.history)
        self.status = QLabel("Drag nodes on the canvas. Connect them, then save or review a run.")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        self._render()
        self._refresh_history()

    def _draft_workflow(self):
        if self.busy:
            self.status.setText("Wait for the current workflow operation to finish.")
            return
        request = self.draft_request.toPlainText().strip()
        if not request:
            self.status.setText("Describe the workflow first.")
            return
        self.busy = True
        self.status.setText("Drafting a workflow graph...")
        def task():
            try:
                draft = jarvis_workflows.generate_workflow(request)
            except Exception as error:
                draft = {"error": str(error)}
            self.signals.drafted.emit(draft)
        threading.Thread(target=task, daemon=True).start()

    def _drafted(self, draft):
        self.busy = False
        if "error" in draft:
            self.status.setText(draft["error"])
            return
        self.workflow = draft
        self.name.setText(draft["name"])
        self._refresh_saved(self.workflow["id"] if any(
            item["id"] == self.workflow["id"] for item in self.workflows) else None)
        self._render()
        self.status.setText("Draft ready. Review each node and connection before saving or running it.")

    def _refresh_saved(self, select_id=None):
        self.saved.blockSignals(True)
        self.saved.clear()
        self.saved.addItem("New workflow", None)
        selected = 0
        for index, workflow in enumerate(self.workflows):
            self.saved.addItem(workflow["name"], workflow["id"])
            if workflow["id"] == select_id:
                selected = index + 1
        self.saved.setCurrentIndex(selected)
        self.saved.blockSignals(False)

    def _load(self, index):
        workflow_id = self.saved.itemData(index)
        if not workflow_id:
            self.workflow = jarvis_workflows.new_workflow()
            self.name.setText(self.workflow["name"])
        else:
            self.workflow = next((dict(item) for item in self.workflows if item["id"] == workflow_id),
                                 jarvis_workflows.new_workflow())
            self.workflow["nodes"] = [dict(node) for node in self.workflow["nodes"]]
            self.workflow["edges"] = [dict(edge) for edge in self.workflow["edges"]]
            self.name.setText(self.workflow["name"])
        self._render()
        self._refresh_history()

    def _render(self, selected=None):
        self.workflow["name"] = self.name.text().strip() or self.workflow.get("name", "New workflow")
        trigger = next(node for node in self.workflow["nodes"] if node["type"] in jarvis_workflows.TRIGGER_TYPES)
        trigger_index = self.trigger_kind.findData(trigger["type"])
        self.trigger_kind.setCurrentIndex(max(0, trigger_index))
        self.activation.setText("Disable automation" if self.workflow["enabled"] else "Enable automation")
        self.activation.setEnabled(trigger["type"] != "manual_trigger")
        self.canvas.set_workflow(self.workflow)
        if selected:
            self.canvas.select_node(selected)

    def _capture_positions(self):
        positions = self.canvas.positions()
        for node in self.workflow["nodes"]:
            if node["id"] in positions:
                node["position"] = positions[node["id"]]

    def _positions_changed(self):
        self._capture_positions()
        self._render(self.canvas.selected_node_id())

    def _select_node(self, node_id):
        node = next((item for item in self.workflow["nodes"] if item["id"] == node_id), None)
        if node:
            self.status.setText(node["label"] + " · " + jarvis_workflows.node_description(node))

    def _configure(self, node):
        kind, cfg = node["type"], dict(node["config"])
        if kind == "manual_trigger":
            return cfg
        if kind == "schedule_trigger":
            value, ok = QInputDialog.getInt(self, "Schedule trigger", "Run every N minutes:",
                                            cfg.get("interval_minutes", 60), 1, 10080)
            return {"interval_minutes": value} if ok else None
        if kind == "file_trigger":
            path = QFileDialog.getExistingDirectory(self, "Choose a folder to watch", cfg.get("path", _HOME))
            if not path:
                return None
            event, ok = QInputDialog.getItem(self, "File trigger", "Trigger when files are:",
                                             ["created", "modified"],
                                             max(0, ["created", "modified"].index(cfg.get("event", "created"))), False)
            if not ok:
                return None
            pattern, ok = QInputDialog.getText(self, "File trigger", "File name pattern (example: *.pdf):",
                                               text=cfg.get("pattern", "*"))
            return {"path": path, "event": event, "pattern": pattern or "*"} if ok else None
        if kind == "open_url":
            value, ok = QInputDialog.getText(self, "Open website", "Website URL:", text=cfg.get("url", "https://"))
            return {"url": value.strip()} if ok else None
        if kind == "create_folder":
            value, ok = QInputDialog.getText(self, "Create folder", "Folder name on Desktop:", text=cfg.get("name", ""))
            return {"name": value.strip()} if ok else None
        if kind == "wait":
            value, ok = QInputDialog.getInt(self, "Wait", "Seconds (1–300):", cfg.get("seconds", 5), 1, 300)
            return {"seconds": value} if ok else None
        if kind == "notify":
            value, ok = QInputDialog.getText(self, "Notification", "Message ({{nodeid.key}} references allowed):",
                                             text=cfg.get("message", ""))
            return {"message": value} if ok else None
        if kind == "set_data":
            initial = "\n".join(f"{key}={value}" for key, value in cfg.get("fields", {}).items())
            value, ok = QInputDialog.getMultiLineText(self, "Set data", "One key=value per line:", initial)
            if not ok:
                return None
            fields = {}
            for line in value.splitlines():
                if "=" in line:
                    key, field_value = line.split("=", 1)
                    fields[key.strip()] = field_value.strip()
            return {"fields": fields}
        if kind == "if":
            left, ok = QInputDialog.getText(self, "If / else", "Left value or reference:", text=cfg.get("left", "{{trigger.value}}"))
            if not ok:
                return None
            operators = ["eq", "ne", "contains", "gt", "gte", "lt", "lte", "is_empty"]
            operator, ok = QInputDialog.getItem(self, "If / else", "Comparison:", operators,
                                                max(0, operators.index(cfg.get("operator", "eq"))), False)
            if not ok:
                return None
            right, ok = QInputDialog.getText(self, "If / else", "Right value:", text=str(cfg.get("right", "")))
            return {"left": left, "operator": operator, "right": right} if ok else None
        if kind == "http_request":
            methods = ["GET", "POST", "PUT", "PATCH", "DELETE"]
            method, ok = QInputDialog.getItem(self, "HTTP request", "Method:", methods,
                                              max(0, methods.index(cfg.get("method", "GET"))), False)
            if not ok:
                return None
            url, ok = QInputDialog.getText(self, "HTTP request", "HTTPS URL:", text=cfg.get("url", "https://"))
            if not ok:
                return None
            body, ok = QInputDialog.getMultiLineText(self, "HTTP request", "JSON request body (optional):",
                                                     json.dumps(cfg.get("body", ""), ensure_ascii=False, indent=2))
            if not ok:
                return None
            if body.strip():
                try:
                    body = json.loads(body)
                except json.JSONDecodeError:
                    self.status.setText("HTTP request body must be valid JSON.")
                    return None
            credential_names = ["(No credential)"] + jarvis_workflows.credential_names(_HOME)
            current = cfg.get("credential") or "(No credential)"
            credential, ok = QInputDialog.getItem(self, "HTTP request", "Bearer token:", credential_names,
                                                  max(0, credential_names.index(current) if current in credential_names else 0), False)
            if not ok:
                return None
            return {"method": method, "url": url, "body": body,
                    "credential": "" if credential == "(No credential)" else credential}
        if kind == "ai_agent":
            available = [agent for agent in jarvis_agents.load_agents(_HOME) if agent["enabled"]]
            labels = ["General workflow agent"] + [f"{agent['name']} · {agent['id']}" for agent in available]
            current_id = cfg.get("agent_id", "")
            current = next((index + 1 for index, agent in enumerate(available)
                            if agent["id"] == current_id), 0)
            selected, ok = QInputDialog.getItem(self, "AI agent node", "Specialist profile:",
                                                 labels, current, False)
            if not ok:
                return None
            value, ok = QInputDialog.getMultiLineText(
                self, "AI agent node", "Task prompt (workflow data references are allowed):",
                cfg.get("prompt", ""))
            if not ok:
                return None
            selected_index = labels.index(selected)
            agent_id = available[selected_index - 1]["id"] if selected_index else ""
            return {"prompt": value, "agent_id": agent_id}
        return None

    def _set_trigger(self):
        trigger = next(node for node in self.workflow["nodes"] if node["type"] in jarvis_workflows.TRIGGER_TYPES)
        kind = self.trigger_kind.currentData()
        if kind == trigger["type"]:
            return self._configure_node_by_id(trigger["id"])
        candidate = dict(trigger)
        candidate["type"] = kind
        candidate["config"] = {}
        config = self._configure(candidate)
        if config is None:
            return
        candidate["config"] = config
        self.workflow["nodes"] = [candidate if node["id"] == trigger["id"] else node
                                   for node in self.workflow["nodes"]]
        self.workflow["enabled"] = False
        self._render(trigger["id"])

    def _add_node(self):
        kind = self.add_type.currentData()
        node = jarvis_workflows.node_default(kind)
        node["position"] = [max(n["position"][0] for n in self.workflow["nodes"]) + 260, 120]
        config = self._configure(node)
        if config is None:
            return
        node["config"] = config
        self.workflow["nodes"].append(node)
        try:
            self.workflow = jarvis_workflows.validate_workflow(self.workflow)
        except ValueError as error:
            self.workflow["nodes"].pop()
            self.status.setText(str(error))
            return
        self._render(node["id"])

    def _configure_node_by_id(self, node_id):
        node = next((item for item in self.workflow["nodes"] if item["id"] == node_id), None)
        if not node:
            return
        previous_config = dict(node["config"])
        config = self._configure(node)
        if config is None:
            return
        node["config"] = config
        try:
            self.workflow = jarvis_workflows.validate_workflow(self.workflow)
        except ValueError as error:
            node["config"] = previous_config
            self.status.setText(str(error))
            return
        self._render(node_id)

    def _configure_selected(self):
        node_id = self.canvas.selected_node_id()
        if node_id:
            self._configure_node_by_id(node_id)
        else:
            self.status.setText("Select a node on the canvas first.")

    def _connect_nodes(self):
        source_id = self.canvas.selected_node_id()
        if not source_id:
            self.status.setText("Select the node that will send the connection first.")
            return
        targets = [node for node in self.workflow["nodes"] if node["id"] != source_id]
        if not targets:
            self.status.setText("Add another node before connecting nodes.")
            return
        labels = [f"{node['label']} ({node['id']})" for node in targets]
        target_label, ok = QInputDialog.getItem(self, "Connect nodes", "Connect selected node to:", labels, 0, False)
        if not ok:
            return
        target = targets[labels.index(target_label)]
        source = next(node for node in self.workflow["nodes"] if node["id"] == source_id)
        port = "main"
        if source["type"] == "if":
            port, ok = QInputDialog.getItem(self, "If branch", "Connect from which output:", ["true", "false"], 0, False)
            if not ok:
                return
        self.workflow["edges"].append({"from": source_id, "to": target["id"], "port": port})
        try:
            self.workflow = jarvis_workflows.validate_workflow(self.workflow)
        except ValueError as error:
            self.workflow["edges"].pop()
            self.status.setText(str(error))
            return
        self._render(source_id)

    def _remove_node(self):
        node_id = self.canvas.selected_node_id()
        if not node_id:
            self.status.setText("Select a node on the canvas first.")
            return
        node = next(item for item in self.workflow["nodes"] if item["id"] == node_id)
        if node["type"] in jarvis_workflows.TRIGGER_TYPES:
            self.status.setText("Choose a different trigger instead of removing the trigger node.")
            return
        self.workflow["nodes"] = [item for item in self.workflow["nodes"] if item["id"] != node_id]
        self.workflow["edges"] = [edge for edge in self.workflow["edges"]
                                   if edge["from"] != node_id and edge["to"] != node_id]
        self._render()

    def _save(self):
        self._capture_positions()
        self.workflow["name"] = self.name.text().strip()
        index = self.saved.currentIndex()
        selected_id = self.saved.itemData(index)
        try:
            workflow = jarvis_workflows.validate_workflow(self.workflow)
            match = next((i for i, old in enumerate(self.workflows)
                          if old["id"] == selected_id or old["name"].casefold() == workflow["name"].casefold()), None)
            if match is None:
                self.workflows.append(workflow)
            else:
                workflow["id"] = self.workflows[match]["id"]
                self.workflows[match] = workflow
            self.workflows = jarvis_workflows.save_workflows(_HOME, self.workflows)
            self.workflow = workflow
            self._refresh_saved(workflow["id"])
            self.status.setText(f"Saved '{workflow['name']}'.")
            self._refresh_history()
            return True
        except (ValueError, OSError) as error:
            self.status.setText(str(error))
            return False

    def _toggle_enabled(self):
        trigger = next(node for node in self.workflow["nodes"] if node["type"] in jarvis_workflows.TRIGGER_TYPES)
        if trigger["type"] == "manual_trigger":
            return
        if self.workflow["enabled"]:
            self.workflow["enabled"] = False
            if self._save():
                self._render()
            else:
                self.workflow["enabled"] = True
            return
        details = "\n".join(jarvis_workflows.node_description(node) for node in self.workflow["nodes"])
        box = QMessageBox(self)
        box.setWindowTitle("Enable automation")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Enable '{self.name.text()}'?")
        extra = (" AI agent nodes send their input to your configured AI provider." if any(
            node["type"] == "ai_agent" for node in self.workflow["nodes"]) else "")
        box.setInformativeText("Jarvis will start this workflow from its schedule or watched-folder trigger. "
                               "Review the nodes first." + extra)
        box.setDetailedText(details)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Enable automation")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        self.workflow["enabled"] = True
        if self._save():
            self._render()
        else:
            self.workflow["enabled"] = False

    def _save_credential(self):
        name, ok = QInputDialog.getText(self, "Save API credential", "Name this bearer token:")
        if not ok or not name.strip():
            return
        secret, ok = QInputDialog.getText(self, "Save API credential", "Bearer token value:", QLineEdit.Password)
        if not ok or not secret:
            return
        try:
            jarvis_workflows.save_credential(_HOME, name, secret)
            self.status.setText(f"Credential '{name.strip()}' saved in Jarvis's OS secret store. It won't be sent to the AI model.")
        except (ValueError, OSError, RuntimeError) as error:
            self.status.setText(str(error))

    def _run(self):
        if self.busy:
            self.status.setText("A workflow is already running.")
            return
        self._capture_positions()
        self.workflow["name"] = self.name.text().strip()
        try:
            workflow = jarvis_workflows.validate_workflow(self.workflow)
        except ValueError as error:
            self.status.setText(str(error))
            return
        details = "\n".join(f"{node['label']}: {jarvis_workflows.node_description(node)}"
                            for node in workflow["nodes"])
        box = QMessageBox(self)
        box.setWindowTitle("Review workflow run")
        box.setIcon(QMessageBox.Question)
        box.setText(f"Run '{workflow['name']}' now?")
        box.setInformativeText("Check the actions and external requests below. Nothing runs until you confirm.")
        box.setDetailedText(details)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Run workflow")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        self.busy = True
        self.run_button.setEnabled(False)
        self.status.setText("Workflow is running...")
        self.dog.workflow_runner.run(workflow)

    def _refresh_history(self):
        self.history.clear()
        workflow_id = self.workflow.get("id")
        for execution in jarvis_workflows.execution_history(_HOME, workflow_id, 20):
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(execution.get("started", 0)))
            item = QListWidgetItem(f"{when}  ·  {execution.get('status', 'unknown')}  ·  {execution.get('error', '')[:80]}")
            item.setData(Qt.UserRole, execution)
            self.history.addItem(item)

    def _show_execution(self, item):
        record = item.data(Qt.UserRole) or {}
        lines = [f"Workflow: {record.get('workflow', '')}", f"Status: {record.get('status', '')}"]
        lines.extend(f"{node.get('status', '')}: {node.get('label', '')} ({node.get('duration', 0)} s)"
                     + (f" — {node.get('error', '')}" if node.get("error") else "")
                     for node in record.get("nodes", []))
        if record.get("error"):
            lines.append("\nError: " + record["error"])
        QMessageBox.information(self, "Workflow execution", "\n".join(lines))

    def _retry(self):
        if self.busy:
            self.status.setText("A workflow is already running.")
            return
        item = self.history.currentItem()
        record = item.data(Qt.UserRole) if item else None
        if not isinstance(record, dict) or record.get("status") != "failed":
            self.status.setText("Select a failed execution first.")
            return
        workflow = next((item for item in self.workflows if item["id"] == record.get("workflow_id")), None)
        if not workflow:
            self.status.setText("The saved workflow for this execution no longer exists.")
            return
        box = QMessageBox(self)
        box.setWindowTitle("Retry workflow")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Retry '{workflow['name']}'?")
        box.setInformativeText("Retry reruns the workflow from its trigger. External actions may happen again.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Retry workflow")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() == QMessageBox.Yes:
            self.busy = True
            self.run_button.setEnabled(False)
            self.dog.workflow_runner.run(workflow, record.get("input_data", {}))

    def _execution_finished(self, execution):
        self.busy = False
        self.run_button.setEnabled(True)
        status = execution.get("status", "unknown")
        text = (f"Workflow {status}." + (" " + execution["error"] if execution.get("error") else ""))
        self.status.setText(text)
        self.dog.on_reply(text, "happy" if status == "success" else "sad", text)
        self._refresh_history()


class N8nSignals(QObject):
    drafted = Signal(object)
    completed = Signal(str, object)
    failed = Signal(str)


class N8nWindow(Panel):
    """Connect Jarvis to n8n and inspect workflows and executions."""
    def __init__(self, dog):
        super().__init__("N8N WORKFLOWS", (720, 900), "n8n_panel")
        self.dog = dog
        self.busy = False
        self.signals = N8nSignals()
        self.signals.drafted.connect(self._drafted)
        self.signals.completed.connect(self._completed)
        self.signals.failed.connect(self._failed)

        self.body.addWidget(QLabel("Connect Jarvis to your n8n instance"))
        self.url = QLineEdit()
        self.url.setPlaceholderText("http://localhost:5678 or https://your-n8n-host")
        self.body.addWidget(self.url)
        self.api_key = QLineEdit()
        self.api_key.setPlaceholderText("API key (stored in Windows Credential Manager)")
        self.api_key.setEchoMode(QLineEdit.Password)
        self.body.addWidget(self.api_key)
        self.status = QLabel(
            "Use an n8n API key with workflow:list, workflow:create, execution:list, execution:retry, "
            "and execution:stop permissions. "
            "Remote n8n instances must use HTTPS.")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)

        row = QHBoxLayout()
        save = QPushButton("Save connection")
        save.clicked.connect(self._save)
        row.addWidget(save)
        connect = QPushButton("Test connection")
        connect.setProperty("accent", True)
        connect.clicked.connect(self._test)
        row.addWidget(connect)
        open_editor = QPushButton("Open n8n editor")
        open_editor.clicked.connect(self._open_editor)
        row.addWidget(open_editor)
        self.body.addLayout(row)

        self.body.addWidget(QLabel("Describe a workflow for Jarvis to draft in n8n"))
        self.request = QPlainTextEdit()
        self.request.setPlaceholderText("Describe the trigger, the apps or data to use, and what should happen.")
        self.request.setMaximumHeight(66)
        self.body.addWidget(self.request)
        ai_row = QHBoxLayout()
        draft_button = QPushButton("Draft with Jarvis")
        draft_button.clicked.connect(self._draft)
        ai_row.addWidget(draft_button)
        create_button = QPushButton("Review and save inactive draft")
        create_button.setProperty("accent", True)
        create_button.clicked.connect(self._create_draft)
        ai_row.addWidget(create_button)
        self.body.addLayout(ai_row)
        self.draft_preview = QPlainTextEdit()
        self.draft_preview.setReadOnly(True)
        self.draft_preview.setPlaceholderText("The generated n8n workflow JSON will appear here for review.")
        self.draft_preview.setMaximumHeight(170)
        self.body.addWidget(self.draft_preview)
        self.draft = None

        lists = QHBoxLayout()
        workflows = QPushButton("Refresh workflows")
        workflows.clicked.connect(lambda: self._fetch("workflows"))
        lists.addWidget(workflows)
        executions = QPushButton("Refresh executions")
        executions.clicked.connect(lambda: self._fetch("executions"))
        lists.addWidget(executions)
        self.body.addLayout(lists)
        self.items = QListWidget()
        self.items.setMinimumHeight(240)
        self.items.itemDoubleClicked.connect(self._open_selected)
        self.body.addWidget(self.items, 1)
        item_actions = QHBoxLayout()
        open_selected = QPushButton("Open selected workflow")
        open_selected.clicked.connect(self._open_selected)
        item_actions.addWidget(open_selected)
        details = QPushButton("Review execution")
        details.clicked.connect(self._review_execution)
        item_actions.addWidget(details)
        retry = QPushButton("Retry failed run")
        retry.clicked.connect(lambda: self._execution_action("retry"))
        item_actions.addWidget(retry)
        stop = QPushButton("Stop running execution")
        stop.clicked.connect(lambda: self._execution_action("stop"))
        item_actions.addWidget(stop)
        self.body.addLayout(item_actions)
        try:
            address, _ = jarvis_n8n.connection_settings()
            self.url.setText(address)
        except Exception as error:
            self.status.setText(str(error))

    def _save(self):
        try:
            key_supplied = bool(self.api_key.text().strip())
            jarvis_n8n.save_connection(self.url.text(), self.api_key.text())
            self.api_key.clear()
            self.status.setText("Connection saved. " +
                                ("Jarvis stored the API key securely." if key_supplied
                                 else "The saved API key was left unchanged."))
        except (ValueError, OSError, RuntimeError) as error:
            self.status.setText(str(error))

    def _begin(self, label, callback):
        if self.busy:
            return
        try:
            jarvis_n8n.save_connection(self.url.text(), self.api_key.text())
            self.api_key.clear()
        except (ValueError, OSError, RuntimeError) as error:
            self.status.setText(str(error))
            return
        self.busy = True
        self.status.setText(label)
        def task():
            try:
                result = callback()
                self.signals.completed.emit(label, result)
            except Exception as error:
                self.signals.failed.emit(str(error))
        threading.Thread(target=task, daemon=True).start()

    def _test(self):
        self._begin("Checking n8n connection...", jarvis_n8n.test_connection)

    def _draft(self):
        if self.busy:
            return
        request = self.request.toPlainText().strip()
        if not request:
            self.status.setText("Describe what the workflow should do first.")
            return
        self.busy = True
        self.status.setText("Jarvis is drafting an n8n workflow...")
        def task():
            try:
                result = jarvis_n8n.draft_workflow(request)
            except Exception as error:
                result = {"error": str(error)}
            self.signals.drafted.emit(result)
        threading.Thread(target=task, daemon=True).start()

    def _drafted(self, result):
        self.busy = False
        if "error" in result:
            self.draft = None
            self.draft_preview.clear()
            self.status.setText(result["error"])
            return
        self.draft = result
        self.draft_preview.setPlainText(json.dumps(result, ensure_ascii=False, indent=2))
        self.status.setText("Draft generated. Review its nodes above before saving it to n8n.")

    def _create_draft(self):
        if self.busy:
            return
        if not self.draft:
            self.status.setText("Draft a workflow before saving it to n8n.")
            return
        summary = "\n".join(f"• {node['name']} — {node['type']}" for node in self.draft["nodes"])
        box = QMessageBox(self)
        box.setWindowTitle("Save n8n workflow draft")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Save '{self.draft['name']}' to your n8n instance?")
        box.setInformativeText(
            "This saves the workflow inactive. It will not run until you review it and activate it in n8n.")
        box.setDetailedText(summary)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Save inactive draft")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        workflow = self.draft
        self._begin("Saving workflow draft to n8n...",
                    lambda: ("created", jarvis_n8n.create_workflow(workflow)))

    def _fetch(self, kind):
        if kind == "workflows":
            self._begin("Loading workflows...", lambda: (kind, jarvis_n8n.list_workflows()))
        else:
            self._begin("Loading recent executions...", lambda: (kind, jarvis_n8n.list_executions()))

    def _completed(self, label, result):
        self.busy = False
        if not isinstance(result, tuple):
            self.status.setText(str(result))
            return
        kind, records = result
        if kind == "created":
            workflow = records
            self.status.setText(f"Saved '{workflow.get('name', 'Workflow')}' inactive in n8n.")
            try:
                webbrowser.open(jarvis_n8n.editor_url(workflow.get("id")))
            except Exception:
                pass
            return
        if kind == "execution_detail":
            status = records.get("status", "unknown")
            text = (f"Execution: {records.get('id', '')}\nStatus: {status}\n"
                    f"Started: {records.get('startedAt', '')}\nStopped: {records.get('stoppedAt', '')}\n"
                    f"Workflow ID: {records.get('workflowId', '')}")
            if records.get("retryOf"):
                text += f"\nRetried from execution: {records['retryOf']}"
            if records.get("retrySuccessId"):
                text += f"\nSuccessful retry: {records['retrySuccessId']}"
            execution_data = records.get("data")
            result_data = execution_data.get("resultData") if isinstance(execution_data, dict) else None
            error = result_data.get("error") if isinstance(result_data, dict) else None
            if error:
                text += "\n\nError:\n" + json.dumps(error, ensure_ascii=False, indent=2)[:5000]
            QMessageBox.information(self, "n8n execution", text)
            self.status.setText("Execution details loaded.")
            return
        if kind in ("retried", "stopped"):
            message = (f"Retry requested for execution {records.get('retryOf', '') or records.get('id', '')}."
                       if kind == "retried" else "Stop requested for the selected execution.")
            self.status.setText(message)
            self._fetch("executions")
            return
        self.items.clear()
        if kind == "workflows":
            for workflow in records:
                name = workflow.get("name") or "Unnamed workflow"
                active = "Active" if workflow.get("active") else "Inactive"
                item = QListWidgetItem(f"{name}  ·  {active}")
                item.setData(Qt.UserRole, {"kind": "workflow", "id": workflow.get("id")})
                self.items.addItem(item)
            self.status.setText(f"Loaded {len(records)} workflow(s). Double-click one to open it.")
        else:
            for execution in records:
                workflow = execution.get("workflowData") or {}
                name = workflow.get("name") or execution.get("workflowId") or "Workflow"
                state = execution.get("status") or ("success" if execution.get("finished") else "running")
                item = QListWidgetItem(f"{name}  ·  {state}  ·  {execution.get('startedAt', '')}")
                item.setData(Qt.UserRole, {"kind": "execution", "id": execution.get("id"),
                                           "workflow_id": execution.get("workflowId"),
                                           "status": state})
                self.items.addItem(item)
            self.status.setText(f"Loaded {len(records)} recent execution(s).")

    def _failed(self, error):
        self.busy = False
        self.status.setText(error)

    def _open_editor(self):
        try:
            webbrowser.open(jarvis_n8n.editor_url())
        except Exception as error:
            self.status.setText(str(error))

    def _open_selected(self, *_):
        item = self.items.currentItem()
        if not item:
            self.status.setText("Choose a workflow from the list first.")
            return
        data = item.data(Qt.UserRole)
        if isinstance(data, dict):
            if data.get("kind") != "workflow":
                self.status.setText("Choose a workflow row to open it in n8n.")
                return
            workflow_id = data.get("id")
        else:
            workflow_id = data
        if not workflow_id:
            self.status.setText("Select a workflow, not an execution.")
            return
        try:
            webbrowser.open(jarvis_n8n.editor_url(workflow_id))
        except Exception as error:
            self.status.setText(str(error))

    def _selected_execution(self):
        item = self.items.currentItem()
        data = item.data(Qt.UserRole) if item else None
        if not isinstance(data, dict) or data.get("kind") != "execution" or not data.get("id"):
            self.status.setText("Choose an execution row first.")
            return None
        return data

    def _review_execution(self):
        selected = self._selected_execution()
        if selected:
            execution_id = selected["id"]
            self._begin("Loading execution details...",
                        lambda: ("execution_detail", jarvis_n8n.get_execution(execution_id)))

    def _execution_action(self, action):
        selected = self._selected_execution()
        if not selected:
            return
        execution_id = selected["id"]
        if action == "retry":
            if selected.get("status") not in ("error", "crashed", "failed"):
                self.status.setText("Only failed executions can be retried.")
                return
            text = (f"Retry failed execution {execution_id}? This reruns its workflow and may repeat "
                    "external actions such as sending messages or updating records.")
            title, verb = "Confirm execution retry", "Retry execution"
            operation = lambda: jarvis_n8n.retry_execution(execution_id, load_workflow=True)
            kind = "retried"
        else:
            if selected.get("status") not in ("running", "waiting"):
                self.status.setText("Only running or waiting executions can be stopped.")
                return
            text = f"Stop execution {execution_id}?"
            title, verb = "Confirm stop", "Stop execution"
            operation = lambda: jarvis_n8n.stop_execution(execution_id)
            kind = "stopped"
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Warning)
        box.setText(text)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText(verb)
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() == QMessageBox.Yes:
            self._begin(f"{verb}...", lambda: (kind, operation()))


class ChatComposer(QPlainTextEdit):
    submitted = Signal()

    def keyPressEvent(self, event):
        if (event.key() in (Qt.Key_Return, Qt.Key_Enter)
                and not event.modifiers() & Qt.ShiftModifier):
            self.submitted.emit()
            event.accept()
            return
        super().keyPressEvent(event)


def _chat_code_artifact(text):
    """Extract the most useful fenced code block from an assistant response."""
    blocks = []
    for match in re.finditer(r"```([^\r\n`]*)\r?\n(.*?)(?:```|$)", text or "", re.S):
        language = match.group(1).strip().split(" ", 1)[0].lower()
        code = match.group(2).strip("\r\n")
        if code.strip():
            blocks.append((language, code))
    if not blocks:
        return None

    html = next((code for language, code in blocks
                 if language in ("html", "htm", "xhtml") or re.search(r"(?i)<(?:!doctype\s+html|html[\s>])", code)), None)
    if html:
        for language, code in blocks:
            if language == "css":
                snippet = "<style>\n" + code + "\n</style>\n"
                if re.search(r"(?i)</head>", html):
                    html = re.sub(r"(?i)</head>", lambda m: snippet + m.group(0), html, count=1)
                else:
                    html = snippet + html
            elif language in ("javascript", "js"):
                snippet = "<script>\n" + code + "\n</script>\n"
                if re.search(r"(?i)</body>", html):
                    html = re.sub(r"(?i)</body>", lambda m: snippet + m.group(0), html, count=1)
                else:
                    html += "\n" + snippet
        return {"filename": "index.html", "kind": "website", "code": html}

    language, code = max(blocks, key=lambda item: len(item[1]))
    extensions = {
        "py": ("main.py", "source"), "python": ("main.py", "source"),
        "js": ("app.js", "source"), "javascript": ("app.js", "source"),
        "ts": ("app.ts", "source"), "typescript": ("app.ts", "source"),
        "tsx": ("app.tsx", "source"), "jsx": ("app.jsx", "source"),
        "css": ("style.css", "source"), "json": ("data.json", "source"),
        "sql": ("query.sql", "source"), "bash": ("script.sh", "source"),
        "sh": ("script.sh", "source"),
    }
    filename, kind = extensions.get(language, ("snippet.txt", "source"))
    return {"filename": filename, "kind": kind, "code": code}


class ChatMessage(QWidget):
    def __init__(self, role, text, max_width, thinking=False, dog=None):
        super().__init__()
        self.role, self.text = role, text
        self.setMaximumWidth(max_width)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.card = QFrame()
        self.card.setObjectName("userMessage" if role == "you" else "assistantMessage")
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(13, 10, 13, 10)
        card_layout.setSpacing(6)
        outer.addWidget(self.card)

        heading = QHBoxLayout()
        if role != "you":
            badge = QLabel("J")
            badge.setObjectName("assistantBadge")
            heading.addWidget(badge)
        label = QLabel("YOU" if role == "you" else "J.A.R.V.I.S")
        label.setObjectName("messageRole")
        heading.addWidget(label)
        heading.addStretch(1)
        if role != "you" and not thinking:
            copy = QPushButton("COPY")
            copy.setObjectName("messageCopy")
            copy.setToolTip("Copy this response")
            copy.clicked.connect(lambda: QApplication.clipboard().setText(self.text))
            heading.addWidget(copy)
        card_layout.addLayout(heading)

        if thinking:
            self.thinking_label = QLabel("Working on your request")
            self.thinking_label.setObjectName("thinkingLabel")
            card_layout.addWidget(self.thinking_label)
            self._dots = 0
            self._thinking_timer = QTimer(self)
            self._thinking_timer.timeout.connect(self._animate_thinking)
            self._thinking_timer.start(420)
            self.markdown = None
        else:
            self.markdown = QTextBrowser()
            self.markdown.setObjectName("messageMarkdown")
            self.markdown.setFrameShape(QFrame.NoFrame)
            self.markdown.setOpenExternalLinks(True)
            self.markdown.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.markdown.setMaximumHeight(420)
            self.markdown.setMinimumHeight(38)
            self.markdown.document().setDefaultStyleSheet(
                "body { color: #E8EDF5; font-family: 'Segoe UI'; font-size: 10pt; }"
                "a { color: #6EE7F9; }"
                "pre, code { color: #A8F0E8; background-color: #111827; "
                "font-family: Consolas, monospace; }"
                "blockquote { color: #B9C4D8; border-left: 3px solid #6EE7F9; }")
            self.markdown.setMarkdown(text)
            card_layout.addWidget(self.markdown)
            self._fit_markdown()
            artifact = _chat_code_artifact(text) if role != "you" else None
            if artifact and dog is not None:
                transfer = QPushButton("Send code to Project Builder")
                transfer.setObjectName("messageCopy")
                transfer.setToolTip("Save this code to your Desktop and show it in Project Builder")
                transfer.clicked.connect(
                    lambda _checked=False, code_artifact=artifact: dog.open_chat_code(code_artifact))
                card_layout.addWidget(transfer)
            if dog is not None and role == "you":
                correction = QPushButton("Correct voice transcript")
                correction.setObjectName("messageCopy")
                correction.clicked.connect(lambda: dog.correct_voice_transcript(self.text))
                card_layout.addWidget(correction)
            elif dog is not None and role != "you" and not thinking and dog.learning_enabled():
                save_example = QPushButton("Review learning examples")
                save_example.setObjectName("messageCopy")
                save_example.clicked.connect(dog.review_learning_examples)
                card_layout.addWidget(save_example)

        self.setStyleSheet(
            "QFrame#assistantMessage { background: rgba(20, 29, 45, 238); "
            "border: 1px solid rgba(110, 231, 249, 55); border-radius: 16px; }"
            "QFrame#userMessage { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, "
            "stop:0 #354477, stop:1 #253456); border: 1px solid rgba(167, 184, 255, 75); "
            "border-radius: 16px; }"
            "QLabel#assistantBadge { background: #162A3A; color: #6EE7F9; border: 1px solid #367184; "
            "border-radius: 11px; min-width: 22px; max-width: 22px; min-height: 22px; max-height: 22px; "
            "font-weight: bold; qproperty-alignment: AlignCenter; }"
            "QLabel#messageRole { color: #AAB7CA; font-size: 8pt; font-weight: bold; letter-spacing: 1px; }"
            "QLabel#thinkingLabel { color: #9ECAE0; padding: 5px 0; }"
            "QPushButton#messageCopy { color: #9ECAE0; background: transparent; padding: 2px 6px; "
            "font-size: 8pt; }"
            "QPushButton#messageCopy:hover { color: #FFFFFF; background: rgba(110, 231, 249, 24); "
            "border-radius: 7px; }"
            "QTextBrowser#messageMarkdown { background: transparent; border: none; color: #E8EDF5; }")
        self.setMaximumWidth(max_width)

    def _animate_thinking(self):
        self._dots = (self._dots + 1) % 4
        self.thinking_label.setText("Working on your request" + "." * self._dots)

    def _fit_markdown(self):
        if self.markdown is None:
            return
        width = max(120, self.markdown.viewport().width())
        self.markdown.document().setTextWidth(width)
        height = int(self.markdown.document().size().height()) + 12
        self.markdown.setFixedHeight(max(38, min(height, 420)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.markdown is not None:
            QTimer.singleShot(0, self._fit_markdown)


class ChatWindow(Panel):
    def __init__(self, dog):
        super().__init__("JARVIS", (470, 700), "chat")
        self.setMinimumSize(420, 560)
        self.dog = dog
        self.messages = []
        self.thinking_message = None
        self.setStyleSheet(self.styleSheet() +
                           "QLabel#chatBrand { color: #E8EDF5; font-size: 15pt; font-weight: bold; "
                           "letter-spacing: 3px; }"
                           "QLabel#chatSubtitle { color: #8493AA; font-size: 8pt; letter-spacing: 1px; }"
                           "QLabel#chatStatus { color: #78E6C2; font-size: 8pt; font-weight: bold; }"
                           "QFrame#chatComposer { background: rgba(12, 17, 28, 225); "
                           "border: 1px solid rgba(110, 231, 249, 55); border-radius: 18px; }"
                           "QPlainTextEdit#chatInput { background: transparent; border: none; "
                           "color: #E8EDF5; padding: 7px 10px; selection-background-color: #5369A8; }")

        identity = QHBoxLayout()
        brand = QVBoxLayout()
        title = QLabel("J.A.R.V.I.S")
        title.setObjectName("chatBrand")
        subtitle = QLabel("PERSONAL DESKTOP INTELLIGENCE")
        subtitle.setObjectName("chatSubtitle")
        brand.addWidget(title)
        brand.addWidget(subtitle)
        identity.addLayout(brand)
        identity.addStretch(1)
        self.status_label = QLabel("●  READY")
        self.status_label.setObjectName("chatStatus")
        identity.addWidget(self.status_label, 0, Qt.AlignVCenter)
        self.body.addLayout(identity)

        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setStyleSheet("color: rgba(255,255,255,24);")
        self.body.addWidget(divider)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}"
                                  "QScrollArea > QWidget > QWidget{background:transparent;}")
        holder = QWidget()
        self.msgs = QVBoxLayout(holder)
        self.msgs.setContentsMargins(0, 5, 5, 5)
        self.msgs.setSpacing(11)
        self.welcome_spacer = QWidget()
        self.welcome_spacer.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Expanding)
        self.msgs.addWidget(self.welcome_spacer)
        self.welcome = self._build_welcome()
        self.msgs.addWidget(self.welcome, 0, Qt.AlignHCenter)
        self.msgs.addStretch(1)
        self.scroll.setWidget(holder)
        self.body.addWidget(self.scroll, 1)

        self.attach = QPushButton("📎  Screen attached · tap to remove")
        self.attach.setObjectName("chip")
        self.attach.hide()
        self.attach.clicked.connect(self.clear_attach)
        self.body.addWidget(self.attach)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        for label, fn in (("✂  Snip", lambda: dog.begin_capture("snip")),
                          ("🖥  Screen", lambda: dog.begin_capture("full")),
                          ("📝  Tasks", dog.show_todo),
                          ("⌘  Build", lambda: dog.open_project_builder())):
            button = QPushButton(label)
            button.setObjectName("chip")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(fn)
            chips.addWidget(button)
        chips.addStretch(1)
        self.mute_btn = QPushButton()
        self.mute_btn.setObjectName("chip")
        self.mute_btn.setCursor(Qt.PointingHandCursor)
        self.mute_btn.clicked.connect(self.toggle_mute)
        chips.addWidget(self.mute_btn)
        self.body.addLayout(chips)
        self._mute_label()

        composer = QFrame()
        composer.setObjectName("chatComposer")
        row = QHBoxLayout(composer)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(6)
        self.inp = ChatComposer()
        self.inp.setObjectName("chatInput")
        self.inp.setAutoFillBackground(False)
        self.inp.viewport().setAutoFillBackground(False)
        self.inp.setStyleSheet(
            "QPlainTextEdit { background-color: rgba(0, 0, 0, 0); border: none; "
            "color: #E8EDF5; padding: 7px 10px; selection-background-color: #5369A8; }")
        self.inp.setPlaceholderText("Message Jarvis…  ·  Shift+Enter for a new line")
        self.inp.setMinimumHeight(42)
        self.inp.setMaximumHeight(112)
        self.inp.textChanged.connect(self._resize_composer)
        self.inp.submitted.connect(self.send)
        mic = QPushButton("🎙")
        mic.setToolTip("Speak a command")
        mic.setProperty("round", True)
        mic.setCursor(Qt.PointingHandCursor)
        mic.clicked.connect(dog.start_voice)
        send = QPushButton("↑")
        send.setToolTip("Send message")
        send.setProperty("round", True)
        send.setProperty("accent", True)
        send.setCursor(Qt.PointingHandCursor)
        send.clicked.connect(self.send)
        row.addWidget(self.inp, 1)
        row.addWidget(mic)
        row.addWidget(send)
        self.body.addWidget(composer)

    def _build_welcome(self):
        card = QFrame()
        card.setObjectName("chatWelcome")
        card.setMinimumWidth(280)
        card.setMaximumWidth(410)
        card.setMaximumHeight(260)
        card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        card.setStyleSheet(
            "QFrame#chatWelcome { background: rgba(18, 30, 45, 205); "
            "border: 1px solid rgba(110, 231, 249, 65); border-radius: 22px; }"
            "QLabel#welcomeBadge { color: #82F0E7; background: rgba(110, 231, 249, 16); "
            "border: 1px solid rgba(110, 231, 249, 90); border-radius: 27px; "
            "font-size: 23pt; font-weight: bold; }"
            "QLabel#welcomeTitle { color: #EEF4FF; font-size: 15pt; font-weight: bold; }"
            "QLabel#welcomeCopy { color: #99A9BF; font-size: 9pt; }"
            "QPushButton#welcomePrompt { color: #B9D7E8; background: rgba(110, 231, 249, 12); "
            "border: 1px solid rgba(110, 231, 249, 36); border-radius: 12px; "
            "padding: 7px 9px; font-size: 8pt; }"
            "QPushButton#welcomePrompt:hover { color: #FFFFFF; "
            "background: rgba(110, 231, 249, 28); border-color: rgba(110, 231, 249, 95); }")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 22, 20, 18)
        layout.setSpacing(10)

        badge = QLabel("J")
        badge.setObjectName("welcomeBadge")
        badge.setAlignment(Qt.AlignCenter)
        badge.setFixedSize(54, 54)
        layout.addWidget(badge, 0, Qt.AlignHCenter)

        title = QLabel("What shall we bring to life?")
        title.setObjectName("welcomeTitle")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel("Ask, explore, or build something right from your desktop.")
        subtitle.setObjectName("welcomeCopy")
        subtitle.setWordWrap(True)
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)

        suggestions = QGridLayout()
        suggestions.setSpacing(6)
        suggestions.setColumnStretch(0, 1)
        suggestions.setColumnStretch(1, 1)
        for index, (label, prompt) in enumerate((
                ("Explain a concept", "Explain a concept to me"),
                ("Build a website", "Open the project builder"),
                ("Find a file", "Find a file on my Desktop"))):
            button = QPushButton(label)
            button.setObjectName("welcomePrompt")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, value=prompt: self._use_prompt(value))
            suggestions.addWidget(button, index // 2, index % 2)
        layout.addLayout(suggestions)
        return card

    def _use_prompt(self, prompt):
        if prompt == "Open the project builder":
            self.dog.open_project_builder()
            return
        self.inp.setPlainText(prompt)
        self.inp.setFocus()
        cursor = self.inp.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.inp.setTextCursor(cursor)

    def _resize_composer(self):
        lines = max(1, self.inp.toPlainText().count("\n") + 1)
        height = min(112, 42 + (lines - 1) * (self.inp.fontMetrics().lineSpacing() + 6))
        self.inp.setFixedHeight(height)

    def _maxw(self):
        return max(180, int(self.scroll.viewport().width() * 0.88))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for message in self.messages:
            message.setMaximumWidth(self._maxw())

    def _scroll_to_bottom(self):
        bar = self.scroll.verticalScrollBar()
        QTimer.singleShot(40, lambda: bar.setValue(bar.maximum()))

    def _mute_label(self):
        self.mute_btn.setText("🔇" if MUTED["v"] else "🔊")

    def toggle_mute(self):
        MUTED["v"] = not MUTED["v"]
        update_conf(muted=MUTED["v"])
        self._mute_label()

    def send(self):
        text = self.inp.toPlainText().strip()
        if text:
            self.inp.clear()
            self.dog.submit(text, quote=False)

    def clear_attach(self):
        self.dog.pending_img = None
        self.set_attached(False)

    def set_attached(self, on):
        self.attach.setVisible(bool(on))

    def add(self, role, text, thinking=False):
        self.welcome.hide()
        self.welcome_spacer.hide()
        message = ChatMessage(role, text, self._maxw(), thinking, self.dog)
        alignment = Qt.AlignRight if role == "you" else Qt.AlignLeft
        self.msgs.insertWidget(self.msgs.count() - 1, message, 0, alignment)
        self.messages.append(message)
        self._scroll_to_bottom()
        return message

    def set_thinking(self, active):
        if active and self.thinking_message is None:
            self.status_label.setText("●  THINKING")
            self.thinking_message = self.add("jarvis", "", thinking=True)
        elif not active and self.thinking_message is not None:
            self.msgs.removeWidget(self.thinking_message)
            self.messages.remove(self.thinking_message)
            self.thinking_message.hide()
            self.thinking_message.deleteLater()
            self.thinking_message = None
            self.status_label.setText("●  READY")

    def refresh(self, log):
        for message in self.messages:
            self.msgs.removeWidget(message)
            message.deleteLater()
        self.messages.clear()
        self.thinking_message = None
        self.status_label.setText("●  READY")
        self.welcome_spacer.setVisible(not log)
        self.welcome.setVisible(not log)
        for role, text in log[-60:]:
            self.add(role, text)
        self._mute_label()

class TodoWindow(Panel):
    def __init__(self):
        super().__init__("TASKS", (340, 440), "todo")
        self.lst = QListWidget(); self.body.addWidget(self.lst, 1)
        self.inp = QLineEdit(); self.inp.setPlaceholderText("Add a task…")
        self.inp.returnPressed.connect(self.add)
        self.body.addWidget(self.inp)
        row = QHBoxLayout(); row.setSpacing(6)
        d = QPushButton("Delete selected"); d.setObjectName("chip"); d.clicked.connect(self.delete_selected)
        c = QPushButton("Clear done"); c.setObjectName("chip"); c.clicked.connect(self.clear_done)
        row.addWidget(d); row.addWidget(c); row.addStretch(1); self.body.addLayout(row)
        self.lst.itemChanged.connect(self.changed)
        self.reload()

    def reload(self):
        self.lst.blockSignals(True)
        self.lst.clear()
        for it in todo_load():
            li = QListWidgetItem(it["t"])
            li.setFlags(li.flags() | Qt.ItemIsUserCheckable)
            li.setCheckState(Qt.Checked if it["done"] else Qt.Unchecked)
            f = li.font(); f.setStrikeOut(it["done"]); li.setFont(f)
            self.lst.addItem(li)
        self.lst.blockSignals(False)

    def _items(self):
        return [{"t": self.lst.item(i).text(), "done": self.lst.item(i).checkState() == Qt.Checked}
                for i in range(self.lst.count())]

    def changed(self, _):
        todo_save(self._items())
        QTimer.singleShot(0, self.reload)

    def add(self):
        text = self.inp.text().strip()
        if text:
            items = self._items(); items.append({"t": text[0].upper() + text[1:], "done": False})
            todo_save(items); self.inp.clear(); self.reload()

    def delete_selected(self):
        rows = {self.lst.row(i) for i in self.lst.selectedItems()}
        todo_save([x for k, x in enumerate(self._items()) if k not in rows]); self.reload()

    def clear_done(self):
        todo_save([x for x in self._items() if not x["done"]]); self.reload()

class HologramCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.vertices, self.faces = [], []
        self.yaw = self.pitch = self.depth = 0.0
        self.zoom = 1.0
        self.neutral = True
        self.setMinimumSize(480, 360)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(5, 13, 24))
        painter.setPen(QPen(QColor(30, 110, 145, 55), 1))
        for x in range(0, self.width(), 28): painter.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), 28): painter.drawLine(0, y, self.width(), y)
        if not self.vertices:
            painter.setPen(QColor(120, 185, 210))
            painter.drawText(self.rect(), Qt.AlignCenter, "Load a local .obj model to display its hologram")
            return
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(self.pitch), math.sin(self.pitch)
        scale = min(self.width(), self.height()) * 0.32 * self.zoom
        projected = []
        for x, y, z in self.vertices:
            x, z = x * cy - z * sy, x * sy + z * cy
            y, z = y * cp - z * sp, y * sp + z * cp
            perspective = 3.5 / max(1.0, 3.5 + z + self.depth)
            projected.append(QPointF(self.width()/2 + x*scale*perspective,
                                     self.height()/2 - y*scale*perspective))
        painter.setPen(QPen(QColor(65, 235, 255, 175), 1))
        for face in self.faces:
            for a, b in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
                painter.drawLine(projected[a], projected[b])
        painter.setPen(QColor(115, 250, 255, 165))
        painter.drawText(12, 22, "NEUTRAL · PAUSED" if self.neutral else "GESTURE CONTROL ACTIVE")


class HologramWindow(Panel):
    """Experimental local OBJ viewer with explicitly started camera gestures."""
    def __init__(self, dog):
        super().__init__("EXPERIMENTAL HOLOGRAM", (1100, 740), "hologram")
        self.setWindowFlags(Qt.Window)
        self.setMinimumSize(880, 620)
        icon_path = ICON_ICO if os.path.exists(ICON_ICO) else ICON_PNG
        if os.path.exists(icon_path): self.setWindowIcon(QIcon(icon_path))
        self.dog = dog
        self.worker = None
        self.last_x = None
        self.last_y = None
        self.last_depth_width = None
        self.filtered_depth_width = None
        self.body.addWidget(QLabel("Experimental · local .obj models · camera stays off until you start a session"))
        controls = QHBoxLayout()
        self.model_label = QLabel("No model loaded")
        controls.addWidget(self.model_label, 1)
        choose = QPushButton("Import .obj model")
        choose.clicked.connect(self._choose_model)
        controls.addWidget(choose)
        self.camera_button = QPushButton("Start webcam session")
        self.camera_button.setProperty("accent", True)
        self.camera_button.clicked.connect(self._toggle_camera)
        controls.addWidget(self.camera_button)
        self.body.addLayout(controls)
        row = QHBoxLayout()
        self.canvas = HologramCanvas()
        sample_model = Path(__file__).resolve().parent / "examples" / "hologram_sample.obj"
        try:
            if sample_model.is_file():
                self.canvas.vertices, self.canvas.faces = jarvis_hologram.load_obj(str(sample_model))
                self.model_label.setText("hologram_sample.obj · sample")
        except (OSError, ValueError):
            pass
        row.addWidget(self.canvas, 3)
        self.camera_view = QLabel("CAMERA OFF")
        self.camera_view.setAlignment(Qt.AlignCenter)
        self.camera_view.setMinimumSize(320, 180)
        self.camera_view.setStyleSheet("background:#070b12;color:#7fa9b7;border:1px solid #254052")
        row.addWidget(self.camera_view, 2)
        self.body.addLayout(row, 1)
        self.hand_badges = QHBoxLayout()
        self.left_hand_badge = QLabel("LEFT HAND · WAITING")
        self.right_hand_badge = QLabel("RIGHT HAND · WAITING")
        for badge in (self.left_hand_badge, self.right_hand_badge):
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet("background:#111d2b;color:#83dff2;border:1px solid #28536a;border-radius:8px;padding:8px;font-weight:600")
            self.hand_badges.addWidget(badge)
        self.body.addLayout(self.hand_badges)
        self.status = QLabel("Make a fist with your LEFT hand. Then move your RIGHT hand toward the camera to zoom in, or gradually back to zoom out. Release the fist to exit depth zoom.")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)

    def _choose_model(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import local 3D model", "", "Wavefront OBJ (*.obj)")
        if not path: return
        try:
            self.canvas.vertices, self.canvas.faces = jarvis_hologram.load_obj(path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Couldn't import model", str(error)); return
        self.model_label.setText(os.path.basename(path))
        self.canvas.update()

    def _toggle_camera(self):
        if self.worker:
            self.worker.stop()
            self.worker = None
            self.camera_button.setText("Start webcam session")
            self.camera_view.setText("CAMERA OFF")
            self.status.setText("Camera stopped; no frames are saved or uploaded.")
            return
        if not importlib.util.find_spec("cv2") or not importlib.util.find_spec("mediapipe"):
            QMessageBox.information(self, "Gesture packages required",
                                    "Install ‘opencv-python’ and ‘mediapipe’ from Jarvis's approved package installer, then reopen this panel.")
            return
        answer = QMessageBox.question(self, "Start webcam session?",
                                      "Jarvis will use your webcam locally for hand tracking while this session is active. "
                                      "Frames are not saved or sent to an AI provider. Continue?",
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes: return
        self.worker = jarvis_hologram.CameraWorker()
        self.worker.signals.frame.connect(self._camera_frame)
        self.worker.signals.failed.connect(self._camera_failed)
        self.worker.start()
        self.camera_button.setText("Stop webcam session")
        self.last_depth_width = self.filtered_depth_width = None
        self.status.setText("WEBCAM ACTIVE · make a LEFT fist, then move your RIGHT hand toward / away from the camera to zoom")

    def _camera_frame(self, frame, gesture, control):
        h, w, _ = frame.shape
        image = QImage(frame.data, w, h, 3*w, QImage.Format_RGB888).copy()
        self.camera_view.setPixmap(QPixmap.fromImage(image).scaled(
            self.camera_view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.status.setText("WEBCAM ACTIVE · " + gesture)
        states = control["hands"]
        left_hand = next((hand for hand in states if hand.get("label") == "left"), None)
        right_hand = next((hand for hand in states if hand.get("label") == "right"), None)
        for badge, hand, side in ((self.left_hand_badge, left_hand, "LEFT HAND"),
                                  (self.right_hand_badge, right_hand, "RIGHT HAND")):
            if hand is None:
                badge.setText(side + " · NO HAND")
            elif hand["fist"]:
                badge.setText(side + " · FIST DETECTED")
            else:
                badge.setText(side + (" · DEPTH ZOOM" if left_hand and left_hand["fist"] and side == "RIGHT HAND"
                                      else " · TRACKED"))

        neutral = control["neutral"]
        self.canvas.neutral = neutral
        depth_mode = bool(left_hand and left_hand["fist"] and right_hand and not right_hand["fist"])
        if depth_mode:
            width = right_hand["width"]
            if self.filtered_depth_width is None:
                self.filtered_depth_width = width
                self.last_depth_width = width
            else:
                self.filtered_depth_width = self.filtered_depth_width * 0.78 + width * 0.22
                delta = self.filtered_depth_width - self.last_depth_width
                if abs(delta) > 0.0012:
                    self.canvas.zoom = max(0.35, min(2.8, self.canvas.zoom + delta * 8.0))
                self.last_depth_width = self.filtered_depth_width
        else:
            self.last_depth_width = self.filtered_depth_width = None

        # Keep steering available outside the deliberate left-fist depth-zoom mode.
        steering_hand = None
        if not neutral and not depth_mode:
            if len(states) > 1:
                candidates = [hand for hand in states if not hand["fist"]]
                steering_hand = min(candidates, key=lambda hand: hand["x"]) if candidates else None
            elif states and not states[0]["fist"]:
                steering_hand = states[0]
        if steering_hand is not None:
            x, y = steering_hand["x"], steering_hand["y"]
            if self.last_x is not None:
                self.canvas.yaw += (x - self.last_x) * 4.5
                self.canvas.pitch = max(-1.4, min(1.4, self.canvas.pitch + (y-self.last_y)*3.5))
                self.canvas.depth = max(-1.0, min(1.0, self.canvas.depth + (0.5-y)*0.01))
            self.last_x, self.last_y = x, y
        else:
            self.last_x = self.last_y = None
        if neutral:
            self.status.setText("BOTH FISTS · CONTROLS PAUSED" if len(states) > 1 else "FIST HOLD · HAND CONTROL PAUSED")
        elif depth_mode:
            self.status.setText("DEPTH ZOOM ACTIVE · move the right hand toward the camera to zoom in; move it back to zoom out")
        elif left_hand and left_hand["fist"]:
            self.status.setText("LEFT FIST DETECTED · waiting for the right hand")
        else:
            self.status.setText("WEBCAM ACTIVE · " + gesture + " · make a left fist to enable depth zoom")
        self.canvas.update()

    def _camera_failed(self, message):
        self._toggle_camera()
        self.status.setText("Camera session stopped: " + message)

    def closeEvent(self, event):
        if self.worker:
            self.worker.stop()
            self.worker = None
        super().closeEvent(event)


class Dog(QWidget):
    """The floating avatar (class name kept from the old Buddy version)."""
    recycle_result = Signal(str, str)
    AV = 170                    # drawn size of the reactor image (pixels), only used in reactor mode
    WIN_W, BUB_H = 236, 100     # window width; transparent strip above the avatar for speech bubbles
    WIN_H = BUB_H + 215

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle(NAME)
        self.resize(self.WIN_W, self.WIN_H)
        scr = QApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.WIN_W - 20, scr.bottom() - self.WIN_H - 5)
        self.core = QPixmap(ICON_PNG) if os.path.exists(ICON_PNG) else QPixmap()

        self.state = "idle"      # idle, listening, think, happy, dance, sleep
        self.t = 0.0
        self.bubble = ""
        self.bubble_until = 0
        self.talk_until = 0
        self.flash = 0.0
        self.last_active = time.time()
        self.state_until = 0
        self.drag = None
        self.moved = False
        self.auto_hide = bool(load_conf().get("auto_hide", True))   # hide the orb when Jarvis is idle
        self.hide_at = time.time() + 8
        self.avatar = load_conf().get("avatar", "reactor")      # "reactor" = your Jarvis icon (default), "orb" = fluid orb (optional)
        self._amp = 0.0

        self.timers = []                 # {"end": epoch, "label": str}
        self.chat_log = []               # [(role, text)]
        self.last_learning_prompt = ""
        self.chat = None
        self.project_builder = None
        self.coding_assistant = None
        self.agent_manager = None
        self.hologram_window = None
        self.workflow_builder = None
        self.workflow_runtime_signals = WorkflowRuntimeSignals()
        self.workflow_runtime_signals.finished.connect(self._workflow_runtime_finished)
        self.workflow_runtime_signals.notification.connect(self._workflow_runtime_notification)
        self.workflow_runner = jarvis_workflows.WorkflowRunner(
            _HOME, special_dir("desktop"), self.workflow_runtime_signals.finished.emit,
            self.workflow_runtime_signals.notification.emit)
        self.workflow_runner.start()
        self.todo_win = None
        self.pending_img = None          # base64 PNG waiting for the next question
        self.pending_img_mode = "doubt"
        self._cap_mode = "snip"; self._cap_auto = None; self.snip = None

        self.progress, self.progress_label = None, ""     # 0..1 while converting files
        self.file_motion = None
        self.file_motion_queue = []
        self.file_action_label = ""
        self.package_install_signals = PackageInstallSignals()
        self.package_install_signals.finished.connect(self._package_install_finished)
        self.call_summary_signals = jarvis_calls.CallSummarySignals()
        self.call_summary_signals.summary_ready.connect(self.on_whatsapp_summary)
        self.call_summary_signals.failed.connect(self.on_whatsapp_summary_failed)
        self.call_audio_server = None
        self.phone_call_server = None
        self.telegram_call_service = None
        self.telegram_calls_ready = False
        self.telegram_auto_answer = bool(load_conf().get("telegram_auto_answer", False))
        self.telegram_auto_answer_action = QAction("Auto-answer incoming Telegram calls", self)
        self.telegram_auto_answer_action.setCheckable(True)
        self.telegram_auto_answer_action.setChecked(self.telegram_auto_answer)
        self.telegram_auto_answer_action.toggled.connect(self.set_telegram_auto_answer)
        self.telegram_call_signals = TelegramCallSignals()
        self.telegram_call_signals.auth_requested.connect(self._telegram_auth_requested)
        self.telegram_call_signals.incoming_call.connect(self._telegram_incoming_call)
        self.telegram_call_signals.status.connect(self._telegram_call_status)
        self.telegram_call_signals.failed.connect(self._telegram_call_failed)
        self.brain, self.voice = Brain(), Voice()
        self.phone_brain = Brain()
        self.brain.reply.connect(self.on_reply)
        self.brain.ui_action.connect(self.on_ui_action)
        self.brain.email_confirmation.connect(self.on_email_confirmation)
        self.brain.convert_paths.connect(self.convert_files)
        self.brain.timer_req.connect(self.on_timer)
        self.brain.file_action.connect(self.begin_file_action)
        self.phone_brain.reply.connect(self.on_phone_brain_reply)
        self.phone_brain.ui_action.connect(self.on_ui_action)
        self.phone_brain.email_confirmation.connect(self.on_phone_email_confirmation)
        self.phone_brain.convert_paths.connect(self.convert_files)
        self.phone_brain.timer_req.connect(self.on_timer)
        self.phone_brain.file_action.connect(self.begin_file_action)
        self.recycle_result.connect(self.finish_delete_animation)
        self.setAcceptDrops(True)
        self.voice.heard.connect(self.on_heard)
        self.voice.failed.connect(self.on_voice_failed)
        self.voice.woke.connect(self.on_woke)
        self.voice.status.connect(self.on_voice_status)
        self.voice.copilot_pressed.connect(self.start_voice)
        QApplication.instance().aboutToQuit.connect(self.voice.stop)
        QApplication.instance().aboutToQuit.connect(self.workflow_runner.stop)
        QApplication.instance().aboutToQuit.connect(self.stop_call_audio_server)
        QApplication.instance().aboutToQuit.connect(self.stop_phone_call_server)
        QApplication.instance().aboutToQuit.connect(self.stop_telegram_calls)
        threading.Thread(target=get_app_index, daemon=True).start()                                   # scan installed apps
        self.voice.start()

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            icon = QIcon(ICON_ICO if os.path.exists(ICON_ICO) else ICON_PNG)
            self.tray = QSystemTrayIcon(icon, self)
            self.tray.setToolTip("J.A.R.V.I.S")
            tm = style_menu(QMenu())
            tm.addAction("💬 Chat", self.open_chat)
            tm.addAction("🤖 Agent Studio", self.open_agent_manager)
            tm.addAction("🧠 Coding assistant", self.open_coding_assistant)
            tm.addAction("🎤 Listen now", self.start_voice)
            tm.addAction("🎚 Calibrate microphone", self.calibrate_voice)
            tm.addAction("📦 Install approved Python package", self.install_approved_package)
            tm.addAction("📞 Set up Telegram calls", self.setup_telegram_calls)
            tm.addAction(self.telegram_auto_answer_action)
            tm.addAction("📲 Call Telegram contact", self.call_telegram_contact)
            tm.addAction("⏹ Hang up Telegram call", self.hang_up_telegram_call)
            tm.addAction("🔌 Disconnect Telegram calls", self.disconnect_telegram_calls)
            tm.addAction("🪞 Control Android phone", self.start_android_mirror)
            tm.addAction("✨ Experimental 3D hologram & hand control", self.open_hologram)
            tm.addAction("🦙 Set up local AI (Ollama)", self.setup_local_ai)
            learning_action = tm.addAction("📚 Opt in to learning examples")
            learning_action.setCheckable(True)
            learning_action.setChecked(bool(load_conf().get("learning_capture_enabled", False)))
            learning_action.toggled.connect(self.set_learning_capture)
            tm.addAction("🗂 Review / export learning examples", self.review_learning_examples)
            tm.addAction("👁 Show / hide Jarvis", lambda: self.reveal(30) if not self.isVisible() else self.hide())
            ah = tm.addAction("🙈 Hide when idle"); ah.setCheckable(True); ah.setChecked(self.auto_hide)
            ah.triggered.connect(lambda c=False: self.set_auto_hide(bool(c)))
            tm.addSeparator()
            tm.addAction("Quit", QApplication.quit)
            self.tray.setContextMenu(tm)
            self.tray.activated.connect(lambda r: self.open_chat() if r == QSystemTrayIcon.Trigger else None)
            self.tray.show()

        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.say_bubble("Online. Say 'Hey Jarvis', or double-click me to chat.", 6)
        QTimer.singleShot(1000, self._show_voice_initializing)

    # --- behaviour ---------------------------------------------------------
    def say_bubble(self, text, secs=5):
        self.bubble, self.bubble_until = text, time.time() + secs
        self.reveal(secs + 1.5)

    def _show_voice_initializing(self):
        whisper_loading = Voice.whisper_loading
        wake_loading = self.voice.wake_active and self.voice.oww is None
        if whisper_loading or wake_loading:
            self.say_bubble("Voice models are loading in the background. You can still use the mic button.", 7)

    def reveal(self, secs=0.0):
        """Bring the avatar up and keep it visible for at least `secs` more seconds."""
        self.hide_at = max(self.hide_at, time.time() + secs)
        if not self.isVisible():
            self.show()
        self.raise_()

    def _busy(self):
        if (self.state in ("listening", "think") or self.progress is not None
                or time.time() < self.talk_until or self.drag is not None or self.file_motion is not None):
            return True
        if QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None:
            return True                                              # a dialog or menu is open
        return any(w is not None and w.isVisible()
                   for w in (self.chat, self.todo_win, self.snip, self.workflow_builder,
                             self.agent_manager))

    def _workflow_runtime_finished(self, execution):
        if self.workflow_builder is not None:
            self.workflow_builder._execution_finished(execution)
        else:
            status = execution.get("status", "unknown")
            message = f"Workflow {status}. " + execution.get("error", "")
            self.on_reply(message, "happy" if status == "success" else "sad", message)

    def _workflow_runtime_notification(self, message):
        self.on_reply(message, "happy", message)

    def begin_file_action(self, operation, path):
        if self.file_motion is not None:
            self.file_motion_queue.append((operation, path))
            return
        home = self.pos()
        try:
            import pywintypes
        except ImportError:
            pywintypes = None
        win_errors = (OSError, ImportError) + ((pywintypes.error,) if pywintypes else ())
        try:
            center = desktop_icon_center(path)
        except win_errors as e:
            center = None
            self.say_bubble(f"Desktop icon tracking unavailable: {e}", 5)
        if center is None:
            self.say_bubble("Desktop icon not visible; animating to the screen center.", 5)
            fallback = QApplication.primaryScreen().availableGeometry().center()
            center = (fallback.x(), fallback.y())
        screen = QApplication.screenAt(QPointF(*center).toPoint()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        target = QPointF(center[0] - self.WIN_W / 2, center[1] - (self.BUB_H + 108)).toPoint()
        target.setX(max(area.left(), min(target.x(), area.right() - self.WIN_W + 1)))
        target.setY(max(area.top(), min(target.y(), area.bottom() - self.WIN_H + 1)))
        self.file_motion = {
            "operation": operation, "path": path, "home": home, "target": target,
            "phase": "out", "started": time.monotonic(), "duration": 0.85,
        }
        self.file_action_label = "CREATED" if operation == "created" else "TO RECYCLE BIN"
        self.reveal(6)
        self.set_state("think")
        self.update()

    def _tick_file_motion(self, now):
        motion = self.file_motion
        if motion is None:
            return
        phase = motion["phase"]
        elapsed = now - motion["started"]
        if phase in ("out", "return"):
            amount = min(1.0, elapsed / motion["duration"])
            eased = (1 - math.cos(math.pi * amount)) / 2
            start, end = ((motion["home"], motion["target"]) if phase == "out"
                          else (motion["target"], motion["home"]))
            hover = math.sin(amount * math.pi * 2) * 12
            self.move(round(start.x() + (end.x() - start.x()) * eased),
                      round(start.y() + (end.y() - start.y()) * eased + hover))
            self.file_motion["scale"] = 1 - 0.28 * math.sin(amount * math.pi / 2)
            self.file_motion["rotation"] = (360 * amount) if phase == "out" else (360 * (1 - amount))
            if amount >= 1:
                self.move(end)
                if phase == "out":
                    if motion["operation"] == "delete":
                        self.file_action_label = "MOVING TO RECYCLE BIN"
                        self.file_motion.update(phase="working", started=now)
                        threading.Thread(target=self._recycle_in_background,
                                         args=(motion["path"],), daemon=True).start()
                    else:
                        self.file_motion.update(phase="hold", started=now)
                else:
                    self.file_motion = None
                    if self.file_motion_queue:
                        next_action = self.file_motion_queue.pop(0)
                        self.begin_file_action(*next_action)
        elif phase == "working":
            self.file_motion["rotation"] = (self.file_motion.get("rotation", 0) + 12) % 360
            self.file_motion["scale"] = 0.84 + 0.04 * math.sin(now * 8)
        elif elapsed >= 0.35:
            self.file_motion.update(phase="return", started=now)
        self.update()

    def _recycle_in_background(self, path):
        try:
            move_to_recycle_bin(path)
            error = ""
        except OSError as e:
            error = str(e)
        self.recycle_result.emit(path, error)

    def finish_delete_animation(self, path, error):
        if self.file_motion is None or self.file_motion["path"] != path:
            return
        if error:
            self.file_action_label = "COULDN'T MOVE"
            self.on_reply(f"I couldn't move it to the Recycle Bin: {error}", "sad",
                          "I couldn't move it to the Recycle Bin.")
        else:
            self.file_action_label = "MOVED TO RECYCLE BIN"
            self.on_reply(f"Moved to the Recycle Bin: {os.path.basename(path)}",
                          "happy", "Moved to the Recycle Bin.")
        self.file_motion.update(phase="hold", started=time.monotonic())
        self.update()

    def set_auto_hide(self, on):
        self.auto_hide = bool(on)
        update_conf(auto_hide=self.auto_hide)
        if self.auto_hide:
            self.hide_at = time.time() + 3
        else:
            self.show()

    def install_approved_package(self):
        packages = list(jarvis_installer.APPROVED_PACKAGES)
        package, ok = QInputDialog.getItem(
            self, "Install approved Python package", "Choose a package:", packages, 0, False)
        if not ok or not package:
            return

        box = QMessageBox(self)
        box.setWindowTitle("Confirm package installation")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Install {package} into Jarvis's Python environment?")
        box.setInformativeText("This downloads and installs the selected package and its dependencies. "
                               "No arbitrary terminal commands will run.")
        box.setDetailedText(sys.executable)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Install package")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return

        self.say_bubble(f"Installing {package}...", 8)
        threading.Thread(
            target=self._install_package_worker,
            args=(package,),
            name="jarvis-package-install",
            daemon=True,
        ).start()

    def install_named_package(self, package):
        package = package.strip()
        try:
            jarvis_installer.validate_package_name(package)
        except ValueError as error:
            QMessageBox.warning(self, "Package name", str(error))
            return
        box = QMessageBox(self)
        box.setWindowTitle("Confirm package installation")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Install {package} into Jarvis's Python environment?")
        box.setInformativeText("This downloads package code from PyPI and runs its installer. Only continue if you trust this package.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Install package")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        self.say_bubble(f"Installing {package}…", 8)
        threading.Thread(target=self._install_package_worker, args=(package,),
                         name="jarvis-package-install", daemon=True).start()

    def install_requirements_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose requirements.txt", special_dir("documents"),
                                              "Requirements file (requirements.txt);;Text files (*.txt)")
        if not path:
            return
        try:
            packages = jarvis_installer.parse_requirements(path)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Requirements file", str(error))
            return
        box = QMessageBox(self)
        box.setWindowTitle("Confirm requirements installation")
        box.setIcon(QMessageBox.Warning)
        box.setText(f"Install {len(packages)} packages from {os.path.basename(path)}?")
        box.setInformativeText("Review the package list. pip will download code and run package installers.")
        box.setDetailedText("\n".join(packages))
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Install all listed packages")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        label = f"requirements from {os.path.basename(path)}"
        self.say_bubble("Installing requirements…", 8)
        threading.Thread(target=self._install_requirements_worker, args=(path, label),
                         name="jarvis-requirements-install", daemon=True).start()

    def _install_requirements_worker(self, path, label):
        try:
            jarvis_installer.install_requirements(path)
            error = ""
        except Exception as exc:
            error = str(exc)
        self.package_install_signals.finished.emit(label, error)

    def setup_whatsapp_extension(self):
        try:
            if self.call_audio_server is None:
                self.call_audio_server = jarvis_calls.CallAudioServer(self.call_summary_signals)
            port = self.call_audio_server.start()
        except (OSError, RuntimeError) as error:
            self.on_reply(f"Couldn't start the local WhatsApp call bridge: {error}", "sad",
                          "I couldn't start the WhatsApp call bridge.")
            return

        base_dir = os.path.dirname(os.path.abspath(__file__))
        extension_dir = os.path.join(base_dir, "whatsapp_extension")
        pairing = json.dumps({
            "server": f"http://127.0.0.1:{port}",
            "token": self.call_audio_server.token,
        })
        box = QMessageBox(self)
        box.setWindowTitle("WhatsApp Web call summaries")
        box.setIcon(QMessageBox.Information)
        box.setText("JARVIS is ready to receive local call audio.")
        box.setInformativeText(
            "Load the whatsapp_extension folder as an unpacked extension in Chrome or Edge, then enter the "
            "pairing details in the extension's Options page. Pin it to the browser toolbar. For each call, "
            "open the extension and choose "
            "Answer or Decline. Answered-call audio is sent only to this PC for offline transcription; "
            "the temporary audio file is deleted afterward. Tell participants about recording and obtain "
            "any consent required where you are.")
        box.setDetailedText(
            f"Extension folder:\n{extension_dir}\n\n"
            f"Server: http://127.0.0.1:{port}\n"
            f"Pairing token:\n{self.call_audio_server.token}\n\n"
            "If the offline Whisper model is not already available, it may need to download the model once.")
        copy = box.addButton("Copy pairing details", QMessageBox.AcceptRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is copy:
            QApplication.clipboard().setText(pairing)
            self.say_bubble("Copied the WhatsApp extension pairing details.", 5)

    def open_whatsapp_web(self):
        if not webbrowser.open("https://web.whatsapp.com/"):
            self.on_reply("Couldn't open WhatsApp Web in the default browser.", "sad",
                          "I couldn't open WhatsApp Web.")

    def setup_phone_voice(self):
        try:
            if self.phone_call_server is None:
                self.phone_call_server = jarvis_phone.PhoneCallServer(self.handle_phone_message)
            port = self.phone_call_server.start()
        except (OSError, RuntimeError, ValueError) as error:
            self.on_reply(f"Couldn't start the private phone voice page: {error}", "sad",
                          "I couldn't start the phone voice page.")
            return

        pairing_url = f"http://127.0.0.1:{port}/#{self.phone_call_server.token}"
        tailscale_command = f"tailscale serve {port}"
        tailscale_note = ("Tailscale was found on this PC. Sign in on both the PC and Android phone, "
                          "then run this command in a terminal to share the page only with your tailnet "
                          "while the command remains running:"
                          if jarvis_phone.find_tailscale() else
                          "Install and sign in to Tailscale on both the PC and Android phone first. "
                          "Then run this command in a terminal to share the page only with your tailnet "
                          "while the command remains running:")
        box = QMessageBox(self)
        box.setWindowTitle("Private JARVIS phone voice")
        box.setIcon(QMessageBox.Information)
        box.setText("The local voice page is ready.")
        box.setInformativeText(
            "This is a private browser voice session, not a carrier phone call. Your phone must have the "
            "page open for JARVIS's incoming-call alert. Voice is transcribed locally, then routed through "
            "JARVIS's existing command handler. Approval dialogs for sensitive actions still appear on the PC.")
        box.setDetailedText(
            f"{tailscale_note}\n\n{tailscale_command}\n\n"
            "Leave that terminal open while using the phone page; press Ctrl+C there to stop sharing.\n\n"
            "Tailscale prints the private URL. On the phone, open that URL followed by /# and this pairing token:\n"
            f"{self.phone_call_server.token}\n\n"
            f"Test locally on this PC:\n{pairing_url}\n\n"
            "The local server listens on 127.0.0.1 only. Keep the pairing token private.")
        copy_link = box.addButton("Copy local test link", QMessageBox.AcceptRole)
        copy_command = box.addButton("Copy Tailscale command", QMessageBox.ActionRole)
        open_local = box.addButton("Test on this PC", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        box.exec()
        if box.clickedButton() is copy_link:
            QApplication.clipboard().setText(pairing_url)
            self.say_bubble("Copied the private local test link.", 5)
        elif box.clickedButton() is copy_command:
            QApplication.clipboard().setText(tailscale_command)
            self.say_bubble("Copied the Tailscale Serve command.", 5)
        elif box.clickedButton() is open_local:
            if not webbrowser.open(pairing_url):
                self.on_reply("Couldn't open the local phone voice page.", "sad",
                              "I couldn't open the phone voice page.")

    def setup_telegram_calls(self):
        if self.telegram_call_service is not None:
            QMessageBox.information(self, "Telegram calls", "Telegram calls are already connected.")
            return

        modules = ("pytgcalls", "telethon", "av", "edge_tts", "numpy", "faster_whisper")
        missing = [module for module in modules if importlib.util.find_spec(module) is None]
        if missing:
            QMessageBox.information(
                self, "Telegram call dependencies",
                "Install these approved packages from the JARVIS package installer, then choose "
                "'Set up Telegram calls' again:\n\n" + ", ".join(missing)
                + "\n\nPyTgCalls calls require the `py-tgcalls[telethon]` package.")
            return

        conf = load_conf()
        api_id = conf.get("telegram_api_id", "")
        api_hash = ""
        try:
            api_hash = read_api_secret("telegram_api_hash") or ""
        except OSError as error:
            self.on_reply(f"Couldn't read the saved Telegram API hash: {error}", "sad",
                          "I couldn't read the Telegram API hash.")
            return

        if not api_id:
            api_id, ok = QInputDialog.getText(
                self, "Telegram API setup", "Telegram API ID from https://my.telegram.org/apps:")
            if not ok or not api_id.strip():
                return
        try:
            api_id = int(api_id)
            if api_id <= 0:
                raise ValueError
        except (TypeError, ValueError):
            QMessageBox.warning(self, "Telegram API setup", "The Telegram API ID must be a positive number.")
            return

        if not api_hash:
            api_hash, ok = QInputDialog.getText(
                self, "Telegram API setup", "Telegram API hash:", QLineEdit.Password)
            if not ok or not api_hash.strip():
                return
            try:
                store_api_secret("telegram_api_hash", api_hash.strip())
            except OSError as error:
                self.on_reply(f"Couldn't securely save the Telegram API hash: {error}", "sad",
                              "I couldn't save the Telegram API hash.")
                return
        update_conf(telegram_api_id=api_id)

        phone, ok = QInputDialog.getText(
            self, "Dedicated Telegram account", "Phone number for the separate JARVIS Telegram account:")
        if not ok or not phone.strip():
            return

        session_path = os.path.join(_HOME, ".jarvis_telegram_calls")
        box = QMessageBox(self)
        box.setWindowTitle("Confirm Telegram account access")
        box.setIcon(QMessageBox.Warning)
        box.setText("Connect the dedicated JARVIS Telegram account?")
        box.setInformativeText(
            "JARVIS will save a reusable Telegram login session in your Windows user profile. This session "
            "can access that Telegram account, so use a separate account—not your personal account. "
            "Incoming calls require PC approval by default; auto-answer is a separate, warned opt-in. "
            "Telegram OTP/password prompts stay local and must never be shared in chat.")
        box.setDetailedText(f"Session file: {session_path}.session")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Connect account")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return

        self.telegram_calls_ready = False
        self.telegram_call_service = jarvis_telegram.TelegramCallService(
            api_id=api_id,
            api_hash=api_hash,
            phone=phone,
            message_handler=self.handle_phone_message,
            auth_prompt=self._request_telegram_auth,
            on_incoming=lambda user_id, name: self.telegram_call_signals.incoming_call.emit(
                user_id, name),
            on_status=lambda state, message: self.telegram_call_signals.status.emit(state, message),
            on_error=self.telegram_call_signals.failed.emit,
            session_path=session_path,
        )
        self.telegram_call_service.start()
        self.say_bubble("Connecting to the dedicated Telegram account. Sign-in prompts will appear here.", 8)

    def _request_telegram_auth(self, kind, prompt):
        response = queue.Queue(maxsize=1)
        self.telegram_call_signals.auth_requested.emit(kind, prompt, response)
        try:
            return response.get(timeout=300)
        except queue.Empty as error:
            raise RuntimeError("Telegram sign-in prompt timed out.") from error

    def _telegram_auth_requested(self, kind, prompt, response):
        title = "Telegram sign-in code" if kind == "code" else "Telegram two-step verification"
        value, ok = QInputDialog.getText(self, title, prompt, QLineEdit.Password)
        response.put(value.strip() if ok and value.strip() else None)

    def _telegram_incoming_call(self, user_id, caller):
        if self.telegram_call_service is None:
            return
        if self.telegram_auto_answer:
            self.telegram_call_service.answer_incoming(user_id, True)
            self.say_bubble(f"Auto-answering Telegram call from {caller}.", 7)
            return

        box = QMessageBox(self)
        box.setWindowTitle("Incoming Telegram call")
        box.setIcon(QMessageBox.Question)
        box.setText(f"Answer Telegram call from {caller}?")
        box.setInformativeText(
            f"Telegram user ID: {user_id}. The call won't be answered unless you choose Answer.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Answer call")
        box.button(QMessageBox.No).setText("Decline")
        box.setDefaultButton(QMessageBox.No)
        accept = box.exec() == QMessageBox.Yes
        self.telegram_call_service.answer_incoming(user_id, accept)

    def _telegram_call_status(self, state, message):
        if state in ("ready", "calling", "active", "idle"):
            self.telegram_calls_ready = True
        if state in ("ready", "calling", "active", "idle"):
            self.say_bubble(message, 7)
        if state == "transcript":
            self.chat_log.append(("you", message))
            if self.chat is not None and self.chat.isVisible():
                self.chat.add("you", message)
        if state == "summary":
            summary = "Telegram call summary:\n" + message
            self.chat_log.append(("jarvis", summary))
            if self.chat is not None and self.chat.isVisible():
                self.chat.add("jarvis", summary)
            self.say_bubble("Telegram call summary is ready.", 8)

    def set_telegram_auto_answer(self, enabled):
        if enabled:
            box = QMessageBox(self)
            box.setWindowTitle("Auto-answer Telegram calls")
            box.setIcon(QMessageBox.Warning)
            box.setText("Automatically answer every incoming Telegram call?")
            box.setInformativeText(
                "This includes unknown callers. They will be able to speak to JARVIS, and their audio "
                "will be transcribed locally for call replies and the after-call summary. Sensitive JARVIS "
                "actions still require their existing approval dialogs.")
            box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            box.button(QMessageBox.Yes).setText("Enable auto-answer")
            box.button(QMessageBox.No).setText("Keep manual approval")
            box.setDefaultButton(QMessageBox.No)
            if box.exec() != QMessageBox.Yes:
                self.telegram_auto_answer_action.blockSignals(True)
                self.telegram_auto_answer_action.setChecked(False)
                self.telegram_auto_answer_action.blockSignals(False)
                return

        self.telegram_auto_answer = bool(enabled)
        update_conf(telegram_auto_answer=self.telegram_auto_answer)
        state = "enabled" if self.telegram_auto_answer else "disabled"
        self.say_bubble(f"Telegram auto-answer {state}.", 6)

    def _telegram_call_failed(self, error):
        self.say_bubble(error, 10)
        if self.chat is not None and self.chat.isVisible():
            self.chat.add("jarvis", error)

    def call_telegram_contact(self):
        if self.telegram_call_service is None or not self.telegram_calls_ready:
            QMessageBox.information(self, "Telegram calls", "Set up Telegram calls first.")
            return
        target, ok = QInputDialog.getText(
            self, "Call Telegram contact", "Telegram @username or numeric user ID:")
        if not ok or not target.strip():
            return
        box = QMessageBox(self)
        box.setWindowTitle("Confirm Telegram call")
        box.setIcon(QMessageBox.Question)
        box.setText(f"Place a Telegram call to {target.strip()}?")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Call")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() == QMessageBox.Yes:
            try:
                self.telegram_call_service.call_user(target)
            except (TypeError, ValueError) as error:
                QMessageBox.warning(self, "Telegram call", str(error))

    def hang_up_telegram_call(self):
        if self.telegram_call_service is None:
            QMessageBox.information(self, "Telegram calls", "Telegram calls are not connected.")
            return
        self.telegram_call_service.hang_up()

    def disconnect_telegram_calls(self):
        if self.telegram_call_service is None:
            QMessageBox.information(self, "Telegram calls", "Telegram calls are not connected.")
            return
        self.stop_telegram_calls()
        self.say_bubble("Telegram calls disconnected. The saved local session remains available.", 6)

    def stop_telegram_calls(self):
        service, self.telegram_call_service = self.telegram_call_service, None
        self.telegram_calls_ready = False
        if service is not None:
            service.stop()

    def ring_phone_page(self):
        if self.phone_call_server is None:
            QMessageBox.information(
                self, "JARVIS phone call",
                "Set up the private phone voice page first. The page must be open on your phone to receive "
                "a call alert.")
            return
        if not self.phone_call_server.ring():
            QMessageBox.information(
                self, "JARVIS phone call",
                "A phone call is already ringing or active.")
            return
        self.say_bubble("Calling the phone page. Answer on your Android phone.", 7)

    def stop_phone_call_server(self):
        if self.phone_call_server is not None:
            self.phone_call_server.stop()
            self.phone_call_server = None

    def handle_phone_message(self, text):
        replies = []
        self.chat_log.append(("you", text))
        if self.chat is not None and self.chat.isVisible():
            self.chat.add("you", text)
        self.phone_brain.handle(
            text, reply_callback=lambda message, mood, spoken: replies.append(
                (message, mood, spoken)))
        if not replies:
            raise RuntimeError("JARVIS didn't produce a phone reply. Check the JARVIS window for details.")
        message, _mood, _spoken = replies[-1]
        self.chat_log.append(("jarvis", message))
        if self.chat is not None and self.chat.isVisible():
            self.chat.add("jarvis", message)
        self.say_bubble(message, 7)
        return message

    def on_phone_brain_reply(self, text, mood, spoken=""):
        self.on_reply(text, mood, spoken)

    def start_android_mirror(self):
        adb = jarvis_phone.find_adb()
        scrcpy = jarvis_phone.find_scrcpy()
        if not adb or not scrcpy:
            missing = []
            if not adb:
                missing.append("Android Platform Tools (adb)")
            if not scrcpy:
                missing.append("scrcpy")
            QMessageBox.information(
                self, "Android phone control",
                "Install " + " and ".join(missing) + " from their official sources, then restart JARVIS.\n\n"
                "Connect the phone with USB, enable Developer options → USB debugging, and approve this PC "
                "on the phone. The mirror lets you manually use phone apps, calls, messages, media, and "
                "notifications. Drag-and-drop file transfer depends on the installed scrcpy version.\n\n"
                "Android Platform Tools: https://developer.android.com/tools/releases/platform-tools\n"
                "scrcpy: https://github.com/Genymobile/scrcpy")
            return

        try:
            devices = jarvis_phone.list_android_devices(adb)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            self.on_reply(f"Couldn't check for Android phones: {error}", "sad",
                          "I couldn't check for an Android phone.")
            return
        ready = [device for device in devices if device["state"] == "device"]
        if not ready:
            if any(device["state"] == "unauthorized" for device in devices):
                message = "Unlock your phone and approve the USB debugging prompt, then try again."
            else:
                message = ("Connect an Android phone by USB, enable Developer options → USB debugging, "
                           "and approve this PC on the phone.")
            QMessageBox.information(self, "Android phone not ready", message)
            return

        labels = [f"{device['model'] or 'Android phone'} — {device['serial']}" for device in ready]
        selected, ok = QInputDialog.getItem(
            self, "Choose Android phone", "Phone to mirror:", labels, 0, False)
        if not ok or not selected:
            return
        device = ready[labels.index(selected)]
        confirm = QMessageBox.question(
            self, "Start phone mirror",
            f"Open a live mirror of {device['model'] or 'this Android phone'} on this PC?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if confirm != QMessageBox.Yes:
            return
        try:
            jarvis_phone.launch_android_mirror(device["serial"], adb=adb, scrcpy=scrcpy)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            self.on_reply(f"Couldn't start Android phone control: {error}", "sad",
                          "I couldn't start Android phone control.")
            return
        self.say_bubble("Android phone mirror started. Use the mirror to control it.", 6)

    def stop_call_audio_server(self):
        if self.call_audio_server is not None:
            self.call_audio_server.stop()
            self.call_audio_server = None

    def on_whatsapp_summary(self, summary):
        self.on_reply("WhatsApp call summary:\n" + summary, "happy",
                      "The WhatsApp call summary is ready in chat.")

    def on_whatsapp_summary_failed(self, error):
        self.on_reply("Couldn't summarize the WhatsApp call locally: " + error, "sad",
                      "I couldn't summarize the WhatsApp call.")

    def _install_package_worker(self, package):
        try:
            jarvis_installer.install_package(package)
            error = ""
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as install_error:
            error = str(install_error)
        self.package_install_signals.finished.emit(package, error)

    def _package_install_finished(self, package, error):
        if error:
            self.on_reply(f"Couldn't install {package}: {error}", "sad",
                          f"I couldn't install {package}.")
            return
        self.on_reply(f"Installed {package}. Restart Jarvis if it was unavailable before.",
                      "happy", f"Installed {package}. Restart Jarvis if needed.")

    def on_voice_status(self, m):
        if self.state == "listening" and "didn't" in m.lower():     # nothing heard -> stop looking busy
            self.set_state("idle")
        self.say_bubble(m, 7)

    def on_voice_failed(self, m):
        self.on_reply(m, "sad")

    def set_state(self, s, secs=0):
        self.state = s
        self.state_until = time.time() + secs if secs else 0

    def on_woke(self, by_wake_word):
        self.reveal(15)
        self.last_active = time.time()
        self.flash = 1.0
        self.set_state("listening")
        self.say_bubble("Listening...", 9)
        ping()

    def on_heard(self, text):
        self.submit(text, quote=True)

    def submit(self, text, quote=True):
        """Send what the user typed/said to Jarvis (with a waiting screen snip, if any)."""
        self.chat_log.append(("you", text))
        self.last_learning_prompt = text
        self.reveal(10)
        if self.chat is not None and self.chat.isVisible():
            self.chat.add("you", text)
            self.chat.set_thinking(True)
        if quote:
            self.say_bubble(f'"{text}"', 3)
        img, self.pending_img = self.pending_img, None
        img_mode, self.pending_img_mode = self.pending_img_mode, "doubt"
        if self.chat is not None:
            self.chat.set_attached(False)
        self.set_state("think")
        self.last_active = time.time()
        threading.Thread(target=self.brain.handle, args=(text, img, img_mode), daemon=True).start()

    def on_reply(self, text, mood, spoken=""):
        talk = spoken or text
        speak(talk)
        self.chat_log.append(("jarvis", text))
        if self.learning_enabled() and self.last_learning_prompt and text.strip():
            try:
                jarvis_learning.add_example(_HOME, "chat", self.last_learning_prompt, text, approved=False)
            except (OSError, ValueError):
                pass
            self.last_learning_prompt = ""
        if self.chat is not None and self.chat.isVisible():
            self.chat.set_thinking(False)
            self.chat.add("jarvis", text)
        elif len(text) > 150:
            self.open_chat()                      # long answers (research, doubts) read better in the chat panel
        self.say_bubble(text, 9 if len(text) > 80 else 6 if len(text) > 40 else 4)
        dur = min(len(talk) * 0.072 + 0.8, 18)
        self.talk_until = time.time() + dur
        self.reveal(dur + 2.5)
        if not MUTED["v"]:
            self.voice.suppress_until = time.time() + dur + 0.8      # don't hear my own voice as a wake word
        if "?" in text:
            QTimer.singleShot(int((dur + 1.2) * 1000), self.start_voice)
        if mood == "sleep":
            self.set_state("sleep")
        else:
            self.set_state({"dance": "dance", "sad": "idle", "think": "think", "idle": "idle"}.get(mood, "happy"), 3)
        self.last_active = time.time()

    def set_voice(self, key):
        CURRENT["voice"] = key
        update_conf(voice=key)
        self.on_reply("Voice updated. How do I sound?", "happy")

    def set_api_key(self):
        """Asks for the OpenRouter, Gemini and Tavily keys one by one. Empty = keep the current value."""
        saved = []
        for label, field in (("OpenRouter API key (main AI)", "openrouter_key"),
                             ("Gemini API key (fallback AI)", "gemini_key"),
                             ("Tavily API key (web research)", "tavily_key")):
            try:
                have = " - one is saved, leave empty to keep it" if read_api_secret(field) else " - leave empty to skip"
            except OSError as e:
                self.on_reply(f"Couldn't access saved API keys: {e}", "sad", "I couldn't access the saved keys.")
                return
            key, ok = QInputDialog.getText(self, NAME, f"{label}{have}:", QLineEdit.Password)
            if not ok:
                break
            if key.strip():
                try:
                    store_api_secret(field, key.strip())
                    saved.append(field)
                except OSError as e:
                    self.on_reply(f"Couldn't save {label}: {e}", "sad", "I couldn't save that key.")
                    return
        if saved:
            self.on_reply("Keys saved. Chat, research and screen reading are online." if has_ai()
                          else "Keys saved, but I still need an OpenRouter or Gemini key to chat.",
                          "happy", "Keys saved.")

    def learning_enabled(self):
        return bool(load_conf().get("learning_capture_enabled", False))

    def set_learning_capture(self, enabled):
        update_conf(learning_capture_enabled=bool(enabled))
        self.on_reply("Opt-in learning capture is enabled. New chat examples are saved locally for your review." if enabled
                      else "Learning capture is disabled. Existing reviewed examples are kept until you delete them.",
                      "happy")

    def save_current_learning_example(self, response):
        if not self.learning_enabled() or not self.last_learning_prompt:
            self.on_reply("Enable learning capture first, then send a new request.", "sad")
            return
        try:
            example = jarvis_learning.add_example(_HOME, "chat", self.last_learning_prompt,
                                                  response, approved=False)
            self.on_reply("Saved locally as an unapproved learning example. Review it before export.", "happy")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Learning example", str(error))

    def correct_voice_transcript(self, heard):
        corrected, ok = QInputDialog.getText(self, "Correct voice transcript",
                                             "What did you say? The recognized text was:\n" + heard)
        if not ok or not corrected.strip():
            return
        try:
            jarvis_learning.add_example(_HOME, "voice", corrected.strip(), heard, approved=False)
            self.on_reply("Saved the voice correction locally for review.", "happy")
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Voice correction", str(error))

    def review_learning_examples(self):
        items = jarvis_learning.load_examples(_HOME)
        if not items:
            QMessageBox.information(self, "Learning examples", "There are no saved examples yet.")
            return
        labels = [f"{'✓' if item.get('approved') else '○'} {item['type']} · {item['prompt'][:90]}"
                  for item in items]
        selected, ok = QInputDialog.getItem(self, "Review learning examples",
                                            "Only approved examples are included in JSONL export:", labels, 0, False)
        if not ok:
            return
        item = items[labels.index(selected)]
        detail = f"Type: {item['type']}\n\nInput:\n{item['prompt']}\n\nResponse / correction:\n{item['response']}"
        action, ok = QInputDialog.getItem(self, "Learning example", detail,
                                          ["Approve for export", "Edit response", "Delete", "Export approved JSONL"],
                                          0, False)
        if not ok:
            return
        try:
            if action == "Approve for export":
                jarvis_learning.update_example(_HOME, item["id"], approved=True)
            elif action == "Edit response":
                edited, accepted = QInputDialog.getMultiLineText(self, "Edit learning response",
                                                                  "Correct response:", item["response"])
                if accepted:
                    jarvis_learning.update_example(_HOME, item["id"], response=edited, approved=True)
            elif action == "Delete":
                jarvis_learning.delete_example(_HOME, item["id"])
            else:
                path, accepted = QFileDialog.getSaveFileName(self, "Export approved training examples",
                                                             os.path.join(_HOME, "jarvis_training.jsonl"),
                                                             "JSONL (*.jsonl)")
                if accepted and path:
                    count = jarvis_learning.export_jsonl(_HOME, path)
                    QMessageBox.information(self, "Export complete", f"Exported {count} approved examples.")
        except (OSError, ValueError, KeyError) as error:
            QMessageBox.warning(self, "Learning examples", str(error))

    def setup_local_ai(self):
        """Configure Ollama as Jarvis's local-first AI provider."""
        previous = load_conf().get("ollama_model", "qwen2.5-coder:3b")
        model, ok = QInputDialog.getText(
            self, "Set up local AI", "Ollama model name (clear the field to turn local AI off):",
            QLineEdit.Normal, previous)
        if not ok:
            return
        model = model.strip()
        if not model:
            update_conf(ollama_enabled=False, provider_order=["openrouter", "gemini"])
            self.on_reply("Local AI is disabled. Jarvis will use the configured cloud providers.", "happy")
            return
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,100}", model):
            QMessageBox.warning(self, "Set up local AI", "Enter a valid Ollama model name, such as qwen2.5-coder:3b.")
            return
        update_conf(ollama_enabled=True, ollama_url="http://localhost:11434", ollama_model=model,
                    provider_order=["ollama", "openrouter", "gemini"])
        QMessageBox.information(
            self, "Local AI configured",
            f"Jarvis will try {model} on this computer first, then use configured cloud providers if local Ollama fails.\n\n"
            "Install Ollama from ollama.com/download, then run this in PowerShell:\n\n"
            f"ollama pull {model}\n\n"
            "The local model runs on your hardware. A smaller model is quicker; a larger model needs more RAM/VRAM.")
        self.on_reply(f"Local AI is set to {model}. Install or start Ollama and pull that model to use it.",
                      "happy", "Local AI is configured.")

    def setup_spotify(self):
        self.reveal(90)
        prev = load_conf().get("spotify_client_id", "")
        cid, ok = QInputDialog.getText(
            self, NAME,
            "Spotify Client ID\n\n1. developer.spotify.com/dashboard -> Create app\n"
            "2. Add Redirect URI:  http://127.0.0.1:8888/callback\n3. Paste the app's Client ID here:",
            QLineEdit.Normal, prev)
        if ok and cid.strip():
            update_conf(spotify_client_id=cid.strip())
            threading.Thread(target=self.brain.spotify_login, daemon=True).start()

    def toggle_avatar(self):
        self.avatar = "reactor" if self.avatar == "orb" else "orb"
        update_conf(avatar=self.avatar)
        self.reveal(6)

    def start_voice(self):
        """Push-to-talk (menu / chat mic button)."""
        self.reveal(15)
        self.last_active = time.time()
        self.set_state("listening")
        self.say_bubble("Listening now. Speak your command.", 9)
        self.voice.trigger()

    def calibrate_voice(self):
        self.reveal(10)
        self.last_active = time.time()
        self.set_state("listening")
        self.voice.calibrate()
        QTimer.singleShot(7000, lambda: self.set_state("idle") if self.state == "listening" else None)

    def type_command(self):
        self.last_active = time.time()
        text, ok = QInputDialog.getText(self, NAME, "What should I do?")
        if ok and text.strip():
            self.submit(text.strip(), quote=True)

    # --- windows -----------------------------------------------------------
    def _place_beside(self, win):
        g = self.geometry()
        win.move(max(0, g.left() - win.width() - 10), max(0, g.bottom() - win.height()))

    def open_chat(self):
        if self.chat is None:
            self.chat = ChatWindow(self)
        if not self.chat.isVisible():
            self.chat.refresh(self.chat_log)
            if not self.chat.saved_pos:
                self._place_beside(self.chat)
        self.chat.show(); self.chat.raise_(); self.chat.activateWindow(); self.chat.inp.setFocus()
        return self.chat

    def open_project_builder(self, request="", kind="website", auto_generate=False):
        if self.project_builder is None:
            self.project_builder = ProjectBuilderWindow(self)
        if not self.project_builder.is_building:
            self.project_builder.prepare(request, kind)
        self.project_builder.show()
        self.project_builder.raise_()
        self.project_builder.activateWindow()
        if auto_generate and request and not self.project_builder.is_building:
            QTimer.singleShot(0, self.project_builder._start_build)

    def open_hologram(self):
        if self.hologram_window is None:
            self.hologram_window = HologramWindow(self)
            if not self.hologram_window.saved_pos:
                self._place_beside(self.hologram_window)
        self.hologram_window.show()
        self.hologram_window.raise_()
        self.hologram_window.activateWindow()

    def open_chat_code(self, artifact):
        try:
            project = save_code_artifact(artifact["filename"], artifact["code"],
                                         special_dir("desktop"), artifact["kind"])
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Couldn't transfer code", str(error))
            return
        if self.project_builder is None:
            self.project_builder = ProjectBuilderWindow(self)
            if not self.project_builder.saved_pos:
                self._place_beside(self.project_builder)
        self.project_builder.load_artifact(project)
        self.project_builder.show()
        self.project_builder.raise_()
        self.project_builder.activateWindow()

    def preview_latest_project(self):
        if self.project_builder is None or self.project_builder.project is None:
            artifact = self._latest_chat_code()
            if artifact and artifact["kind"] == "website":
                self.open_chat_code(artifact)
                if (self.project_builder and not self.project_builder.is_building
                        and self.project_builder.project and self.project_builder.project.get("kind") == "website"):
                    self.project_builder._preview_website()
                return
            self.open_project_builder()
            if self.project_builder is not None:
                self.project_builder.status.setText("Build a website first; its Preview website in browser button appears after generation.")
            return
        self.project_builder.show()
        self.project_builder.raise_()
        self.project_builder.activateWindow()
        self.project_builder._preview_website()

    def _latest_chat_code(self):
        for role, text in reversed(self.chat_log):
            if role == "jarvis":
                artifact = _chat_code_artifact(text)
                if artifact:
                    return artifact
        return None

    def show_latest_code(self):
        if self.project_builder is not None and self.project_builder.project is not None:
            self.project_builder.show()
            self.project_builder.raise_()
            self.project_builder.activateWindow()
            return
        artifact = self._latest_chat_code()
        if artifact:
            self.open_chat_code(artifact)
            return
        self.open_project_builder()
        if self.project_builder is not None:
            self.project_builder.status.setText("No generated code was found in this chat yet. Ask Jarvis to build a project first.")

    def open_coding_assistant(self, request=""):
        if self.coding_assistant is None:
            self.coding_assistant = CodingAssistantWindow(self)
            if not self.coding_assistant.saved_pos:
                self._place_beside(self.coding_assistant)
        if request and not self.coding_assistant.busy:
            self.coding_assistant.request.setPlainText(request)
            coding_index = self.coding_assistant.agent_choice.findData("coding")
            if coding_index >= 0:
                self.coding_assistant.agent_choice.setCurrentIndex(coding_index)
        self.coding_assistant.show()
        self.coding_assistant.raise_()
        self.coding_assistant.activateWindow()

    def open_agent_manager(self):
        if self.agent_manager is None:
            self.agent_manager = AgentManagerWindow(self)
            if not self.agent_manager.saved_pos:
                self._place_beside(self.agent_manager)
        self.agent_manager.show()
        self.agent_manager.raise_()
        self.agent_manager.activateWindow()

    def open_workflow_builder(self, request=""):
        if self.workflow_builder is None:
            self.workflow_builder = GraphWorkflowBuilderWindow(self)
            if not self.workflow_builder.saved_pos:
                self._place_beside(self.workflow_builder)
        if request and not self.workflow_builder.busy:
            self.workflow_builder.draft_request.setPlainText(request)
        self.workflow_builder.show()
        self.workflow_builder.raise_()
        self.workflow_builder.activateWindow()
        if request and not self.workflow_builder.busy:
            QTimer.singleShot(0, self.workflow_builder._draft_workflow)

    def show_todo(self):
        if self.todo_win is None:
            self.todo_win = TodoWindow()
            if not self.todo_win.saved_pos:
                self._place_beside(self.todo_win)
        self.todo_win.reload()
        self.todo_win.show(); self.todo_win.raise_(); self.todo_win.activateWindow()

    # --- screenshot, screen snip & file conversion (GUI thread) -------------
    def on_ui_action(self, what):
        if what == "install_requirements":
            self.install_requirements_file()
        elif what == "install_package_picker":
            self.install_approved_package()
        elif what.startswith("install_package:"):
            self.install_named_package(what[len("install_package:"):])
        elif what == "agent_manager":
            self.open_agent_manager()
        elif what.startswith("agent_workflow:"):
            details = json.loads(what[len("agent_workflow:"):])
            self.open_workflow_builder(details.get("request", ""))
        elif what.startswith("agent_coding:"):
            details = json.loads(what[len("agent_coding:"):])
            self.open_coding_assistant(details.get("request", ""))
        elif what.startswith("project_builder:"):
            details = json.loads(what[len("project_builder:"):])
            self.open_project_builder(details.get("request", ""), details.get("kind", "website"),
                                      bool(details.get("generate", False)))
        elif what == "hologram":
            self.open_hologram()
        elif what == "project_preview":
            self.preview_latest_project()
        elif what == "project_code_latest":
            self.show_latest_code()
        elif what == "screenshot":
            self.do_screenshot()
        elif what == "convert":
            self.pick_files()
        elif what == "snip":
            self.begin_capture("snip")
        elif what == "full_explain":
            self.begin_capture("full", auto="Explain what is on my screen, step by step.")
        elif what.startswith("screen_task:"):
            task = what[len("screen_task:"):].strip()
            self.begin_capture("full", auto=task or "Describe what is visible on the screen.")
        elif what.startswith("computer_action:"):
            self.confirm_computer_action(what[len("computer_action:"):])
        elif what == "gmail_setup":
            self.setup_gmail()
        elif what == "todo_show":
            self.show_todo()
        elif what == "todo_refresh":
            if self.todo_win is not None and self.todo_win.isVisible():
                self.todo_win.reload()
        elif what == "chat":
            self.open_chat()
        elif what == "close_chat":
            if self.chat is not None:
                self.chat.hide()
        elif what == "close_todo":
            if self.todo_win is not None:
                self.todo_win.hide()
        elif what == "spotify_setup":
            self.setup_spotify()
        elif what == "listen":                       # Jarvis asked a question: listen for the answer (no wake word)
            delay = max(0.0, self.talk_until - time.time()) + 1.2
            QTimer.singleShot(int(delay * 1000), self.start_voice)

    def setup_gmail(self):
        QMessageBox.information(
            self, "Set up Gmail",
            "In Google Cloud Console, enable the Gmail API and create an OAuth client ID for a Desktop app. "
            "Download its client JSON, then select that file here. Jarvis requests Gmail read-only access and "
            "permission to send mail. Google may show an unverified-app warning for a personal test app.")
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Google OAuth desktop client JSON", _HOME, "Google OAuth client (*.json)")
        if not path:
            return
        self.on_reply("Starting Google's sign-in and permission review in your browser.", "think",
                      "Please approve the requested Gmail access in your browser.")

        def connect_account():
            try:
                address = jarvis_gmail.configure_account(path)
                self.brain.reply.emit(f"Gmail connected as {address}.", "happy", "Gmail connected.")
            except Exception as error:
                self.brain.reply.emit(f"Gmail setup failed: {error}", "sad", "Gmail setup failed.")

        threading.Thread(target=connect_account, daemon=True).start()

    def on_email_confirmation(self, draft_id, recipient, subject, body):
        self._confirm_email_for_brain(self.brain, draft_id, recipient, subject, body)

    def on_phone_email_confirmation(self, draft_id, recipient, subject, body):
        self._confirm_email_for_brain(self.phone_brain, draft_id, recipient, subject, body)

    def _confirm_email_for_brain(self, brain, draft_id, recipient, subject, body):
        box = QMessageBox(self)
        box.setWindowTitle("Confirm email send")
        box.setIcon(QMessageBox.Question)
        box.setText(f"Send this email to {recipient}?")
        box.setInformativeText(
            f"Subject: {subject}\n\nReview the complete message below. Nothing will be sent unless you choose Send.")
        box.setDetailedText(body)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Send email")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() == QMessageBox.Yes:
            threading.Thread(target=brain.send_confirmed_email, args=(draft_id,), daemon=True).start()
        else:
            brain.cancel_email(draft_id)
            self.on_reply("Email cancelled. Nothing was sent.", "idle", "Email cancelled.")

    def confirm_computer_action(self, serialized_action):
        try:
            action = json.loads(serialized_action)
            operation = action.get("operation")
            description = ""
            if operation in ("click", "double_click", "right_click"):
                x, y = int(action["x"]), int(action["y"])
                if not any(screen.geometry().contains(QPoint(x, y)) for screen in QApplication.screens()):
                    raise ValueError("Those coordinates are outside the visible screens.")
                description = f"{operation.replace('_', ' ').title()} at screen position ({x}, {y})"
            elif operation == "scroll":
                amount = int(action["amount"])
                if not -10 <= amount <= 10 or amount == 0:
                    raise ValueError("Scroll amount must be between 1 and 10 steps.")
                description = f"Scroll {'up' if amount > 0 else 'down'} {abs(amount)} step(s)"
            elif operation == "type":
                text = action["text"]
                if not isinstance(text, str) or not text or len(text) > 2000:
                    raise ValueError("Typed text must contain 1 to 2,000 characters.")
                description = "Type:\n" + text
            elif operation == "press":
                key = action["key"]
                allowed = {
                    "enter", "tab", "esc", "escape", "space", "backspace", "delete",
                    "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
                    "ctrl+a", "ctrl+c", "ctrl+v", "ctrl+z", "ctrl+y", "ctrl+s", "ctrl+f",
                    "alt+tab",
                }
                if key not in allowed:
                    raise ValueError("That key or key combination isn't enabled for screen control.")
                description = f"Press {key}"
            else:
                raise ValueError("That screen action isn't supported.")
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            self.on_reply(f"I couldn't prepare that screen action: {error}", "sad", "I couldn't do that.")
            return

        box = QMessageBox(self)
        box.setWindowTitle("Confirm screen action")
        box.setIcon(QMessageBox.Warning)
        box.setText("Allow Jarvis to perform this action?")
        box.setInformativeText(description + "\n\nReview the active app and action before confirming.")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.button(QMessageBox.Yes).setText("Allow once")
        box.button(QMessageBox.No).setText("Cancel")
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            self.on_reply("Screen action cancelled.", "idle", "Cancelled.")
            return
        if pyautogui is None:
            self.on_reply("Screen controls need pyautogui. Install it with: pip install pyautogui",
                          "sad", "Screen controls aren't installed.")
            return
        try:
            if operation == "click":
                pyautogui.click(x, y)
            elif operation == "double_click":
                pyautogui.doubleClick(x, y)
            elif operation == "right_click":
                pyautogui.rightClick(x, y)
            elif operation == "scroll":
                pyautogui.scroll(amount)
            elif operation == "type":
                pyautogui.write(text, interval=0.01)
            elif operation == "press":
                keys = key.split("+")
                if len(keys) == 1:
                    pyautogui.press(keys[0])
                else:
                    pyautogui.hotkey(*keys)
        except Exception as error:
            self.on_reply(f"Screen action failed: {error}", "sad", "That screen action failed.")
            return
        self.on_reply("Screen action completed.", "happy", "Done.")

    def do_screenshot(self):
        self.hide()                                  # so Jarvis isn't in the picture
        QTimer.singleShot(250, self._grab)

    def _grab(self):
        ok = False
        try:
            os.makedirs(SHOT_DIR, exist_ok=True)
            path = os.path.join(SHOT_DIR, time.strftime("shot_%Y%m%d_%H%M%S.png"))
            ok = QApplication.primaryScreen().grabWindow(0).save(path)
        except Exception:
            pass
        self.show()
        self.on_reply("Screenshot saved in Pictures, JarvisShots." if ok else "I couldn't take the screenshot.",
                      "happy" if ok else "sad", "Screenshot saved." if ok else "")

    def begin_capture(self, mode, auto=None):
        """mode 'snip' = drag over the question; 'full' = whole screen. The image goes with your next question."""
        self._cap_mode, self._cap_auto = mode, auto
        self.hide()
        if self.chat is not None:
            self.chat.hide()
        QTimer.singleShot(320, self._do_capture)

    def _do_capture(self):
        shot = QApplication.primaryScreen().grabWindow(0)
        if self._cap_mode == "full":
            self._got_image(shot)
        else:
            self.snip = Snip(shot)
            self.snip.done.connect(self._got_image)
            self.snip.show(); self.snip.raise_(); self.snip.activateWindow()

    def _got_image(self, pix):
        self.show(); self.raise_()
        ch = self.open_chat()
        if pix is None or pix.isNull():
            self._cap_auto = None
            return self.on_reply("Snip cancelled.", "idle", "Cancelled.")
        self.pending_img = pix_to_b64(pix)
        self.pending_img_mode = "doubt" if self._cap_mode == "snip" else "screen"
        if self._cap_auto:
            q, self._cap_auto = self._cap_auto, None
            return self.submit(q, quote=False)
        ch.set_attached(True)
        self.on_reply("📎 Captured. Type or say your doubt about it.", "happy", "Captured. What's your doubt?")

    def pick_files(self):
        start = os.path.join(_HOME, "Downloads")
        paths, _ = QFileDialog.getOpenFileNames(
            None, "Pick PDF or Word files", start, "Documents (*.pdf *.docx)")
        self.show(); self.raise_()                   # make sure Jarvis comes back after the dialog
        if paths:
            self.convert_files([os.path.normpath(p) for p in paths])

    def convert_files(self, paths):
        self.set_state("think")
        self.progress, self.progress_label = 0.0, "Starting..."
        def work():
            done, bad = [], []
            for i, p in enumerate(paths):
                self.progress_label = f"Converting {os.path.basename(p)}"
                def cb(frac, i=i):
                    self.progress = (i + frac) / len(paths)
                try:
                    convert_to_md(p, cb); done.append(os.path.basename(p))
                except Exception as e:
                    traceback.print_exc()
                    bad.append(f"{os.path.basename(p)}: {type(e).__name__} {str(e)[:200]}")
            if done:
                shown = f"Converted: {done[0]}" if len(done) == 1 else f"Converted {len(done)} files: " + ", ".join(done)
                spoken = "Converted."
                if bad:
                    shown += " | Problem: " + "; ".join(bad)
                    spoken = "Converted, but some files failed."
            else:
                shown = "Conversion failed. " + "; ".join(bad)
                spoken = "Sorry, conversion failed."
            self.progress = None
            self.brain.reply.emit(shown, "happy" if done else "sad", spoken)
        threading.Thread(target=work, daemon=True).start()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls()
                 if u.toLocalFile().lower().endswith((".pdf", ".docx"))]
        if paths:
            self.convert_files(paths)
        else:
            self.on_reply("I can only convert PDF and Word files.", "sad")

    # --- timers ------------------------------------------------------------
    def on_timer(self, op, secs, label):
        if op == "add":
            self.timers.append({"end": time.time() + secs, "label": label})
            QTimer.singleShot(int(secs * 1000) + 80, self._check_timers)
            extra = f" ({label})" if label else ""
            self.on_reply(f"⏱ Timer set for {human_dur(secs)}{extra}", "happy", f"Timer set for {human_dur(secs)}.")
        elif op == "list":
            if not self.timers:
                return self.on_reply("No timers running.", "happy", "No timers running.")
            now = time.time()
            lines = [f"{fmt_clock(max(0, tm['end'] - now))} left" + (f" ({tm['label']})" if tm["label"] else "")
                     for tm in sorted(self.timers, key=lambda x: x["end"])]
            first = max(0, int(min(tm["end"] for tm in self.timers) - now))
            self.on_reply("⏱ " + "; ".join(lines), "happy",
                          f"{human_dur(first)} left." if len(self.timers) == 1 else f"You have {len(self.timers)} timers.")
        elif op == "cancel":
            n = len(self.timers); self.timers.clear()
            self.on_reply("Timers cancelled." if n else "No timers running.", "happy",
                          "Timers cancelled." if n else "No timers running.")

    def _check_timers(self):
        now = time.time()
        for tm in list(self.timers):
            if tm["end"] <= now:
                self.timers.remove(tm)
                lab = tm["label"]
                self.on_reply(f"⏰ Time's up!{' ' + lab if lab else ''}", "dance", f"Time's up.{' ' + lab if lab else ''}"[:80])
                self.bubble_until = time.time() + 20
                self.set_state("dance", 6)
                threading.Thread(target=alarm, daemon=True).start()

    def tick(self):
        self.t += 0.033
        now = time.time()
        self._tick_file_motion(time.monotonic())
        if self.state_until and now > self.state_until:
            self.state, self.state_until = "idle", 0
        if self.state == "idle" and now - self.last_active > 120:
            self.state = "sleep"
        self.flash = max(0.0, self.flash - 0.05)
        if self.auto_hide and self.isVisible() and now > self.hide_at and not self._busy():
            self.hide()                              # done with the task -> go back to hiding
        if self.isVisible():
            self.update()

    # --- mouse -------------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.moved = False
            if self.state == "sleep":
                self.set_state("happy", 2)
            self.last_active = time.time()

    def mouseMoveEvent(self, e):
        if self.drag is not None and e.buttons() & Qt.LeftButton:
            new = e.globalPosition().toPoint() - self.drag
            if self.moved or (new - self.frameGeometry().topLeft()).manhattanLength() > 4:
                self.move(new)
                self.moved = True

    def mouseReleaseEvent(self, e):
        self.drag = None

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.flash = 1.0
            self.open_chat()

    def contextMenuEvent(self, e):
        m = style_menu(QMenu(self))
        m.addAction("💬 Open chat", self.open_chat)
        m.addAction("🤖 Manage AI agents", self.open_agent_manager)
        m.addAction("🎤 Listen now", self.start_voice)
        m.addAction("🎚 Calibrate microphone", self.calibrate_voice)
        m.addAction("📦 Install approved Python package", self.install_approved_package)
        m.addAction("📞 Set up Telegram calls", self.setup_telegram_calls)
        m.addAction(self.telegram_auto_answer_action)
        m.addAction("📲 Call Telegram contact", self.call_telegram_contact)
        m.addAction("⏹ Hang up Telegram call", self.hang_up_telegram_call)
        m.addAction("🔌 Disconnect Telegram calls", self.disconnect_telegram_calls)
        m.addAction("🪞 Control Android phone", self.start_android_mirror)
        m.addAction("✨ Experimental 3D hologram & hand control", self.open_hologram)
        wk = m.addAction("👂 Wake word: Hey Jarvis"); wk.setCheckable(True); wk.setChecked(self.voice.wake_active)
        wk.triggered.connect(lambda c=False: self.voice.set_wake(bool(c)))
        ah = m.addAction("🙈 Hide when idle"); ah.setCheckable(True); ah.setChecked(self.auto_hide)
        ah.triggered.connect(lambda c=False: self.set_auto_hide(bool(c)))
        m.addAction("⌨️ Type a command", self.type_command)
        m.addAction("💻 Build a program or website", lambda: self.open_project_builder())
        m.addAction("🧠 Edit a code file", self.open_coding_assistant)
        m.addAction("🔀 Create a workflow", self.open_workflow_builder)
        m.addSeparator()
        m.addAction("✂️ Snip screen & ask a doubt", lambda: self.begin_capture("snip"))
        m.addAction("🖥 Share full screen & ask", lambda: self.begin_capture("full"))
        m.addAction("📝 To-do list", self.show_todo)
        tm = style_menu(m.addMenu("⏱ Timer"))
        for mins in (5, 10, 25, 45):
            tm.addAction(f"{mins} minutes", lambda mins=mins: self.on_timer("add", mins * 60, ""))
        tm.addAction("Show timers", lambda: self.on_timer("list", 0, ""))
        tm.addAction("Cancel all timers", lambda: self.on_timer("cancel", 0, ""))
        cm = style_menu(m.addMenu("❌ Close a window"))
        cm.aboutToShow.connect(lambda cm=cm: self._fill_close_menu(cm))
        m.addSeparator()
        m.addAction("📸 Screenshot", self.do_screenshot)
        m.addAction("📄 Convert PDF/Word → .md", self.pick_files)
        m.addAction("🫧 Avatar: " + ("fluid orb → arc reactor" if self.avatar == "orb" else "arc reactor → fluid orb"),
                    self.toggle_avatar)
        m.addAction("⚡ Overload", lambda: self.on_heard("dance"))
        vm = style_menu(m.addMenu("🔊 Voice"))
        for k in VOICES:
            a = vm.addAction(k); a.setCheckable(True); a.setChecked(k == CURRENT["voice"])
            a.triggered.connect(lambda _=False, k=k: self.set_voice(k))
        vm.addSeparator()
        mute = vm.addAction("Mute Jarvis's voice"); mute.setCheckable(True); mute.setChecked(MUTED["v"])
        mute.triggered.connect(lambda c=False: (MUTED.update(v=bool(c)), update_conf(muted=bool(c))))
        m.addAction("✉️ Set up Gmail", self.setup_gmail)
        m.addAction("🎵 Set up Spotify", self.setup_spotify)
        m.addAction("🔑 Set API keys (OpenRouter / Gemini / Tavily)", self.set_api_key)
        m.addAction("🦙 Set up local AI (Ollama)", self.setup_local_ai)
        learning_action = m.addAction("📚 Opt in to learning examples")
        learning_action.setCheckable(True)
        learning_action.setChecked(self.learning_enabled())
        learning_action.toggled.connect(self.set_learning_capture)
        m.addAction("🗂 Review / export learning examples", self.review_learning_examples)
        m.addSeparator()
        m.addAction("⏻ Quit", QApplication.quit)
        m.exec(e.globalPos())

    def _fill_close_menu(self, cm):
        """Lists the app windows that are open right now; click one to close it."""
        cm.clear()
        groups = {}
        for w in list_windows():
            groups.setdefault(w["name"], []).append(w)
        if not groups:
            a = cm.addAction("No open windows found"); a.setEnabled(False)
            return
        for name, ws in sorted(groups.items(), key=lambda kv: kv[0].lower()):
            title = ws[0]["title"][:38] + ("…" if len(ws[0]["title"]) > 38 else "")
            label = f"{name} - {title}" + (f"  (+{len(ws) - 1})" if len(ws) > 1 else "")
            cm.addAction(label, lambda _=False, ws=ws: threading.Thread(
                target=close_windows, args=(ws, False), daemon=True).start())

    # --- drawing -----------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        s, t = self.state, self.t
        talking = time.time() < self.talk_until
        cx = self.WIN_W / 2
        cy = self.BUB_H + 108
        if s == "dance":
            cy -= abs(math.sin(t * 8)) * 8
        else:
            cy += math.sin(t * 1.5) * 3                       # gentle hover
        if self.file_motion is not None:
            p.save()
            p.translate(cx, cy)
            p.rotate(self.file_motion.get("rotation", 0))
            scale = self.file_motion.get("scale", 1.0)
            p.scale(scale, scale)
            p.translate(-cx, -cy)
        if self.avatar == "reactor":
            self._paint_reactor(p, cx, cy, s, t, talking)
        else:
            self._paint_orb(p, cx, cy, s, t, talking)
        if self.file_motion is not None:
            p.restore()
            p.setPen(QColor(95, 227, 240, 230))
            p.setFont(QFont("Segoe UI", 9, QFont.Bold))
            p.drawText(QRect(8, self.WIN_H - 28, self.WIN_W - 16, 20), Qt.AlignCenter,
                       self.file_action_label)
        if self.progress is not None:
            self.draw_progress(p)
        else:
            self.draw_bubble(p)
        self.draw_timers(p)

    def _paint_orb(self, p, cx, cy, s, t, talking):
        """A soft, living blob: layered translucent shapes that breathe, swirl and pulse when Jarvis talks."""
        tgt = (0.45 + 0.55 * abs(math.sin(t * 11))) if talking else 0.0
        self._amp += (tgt - self._amp) * 0.22
        amp = self._amp
        base = {"idle": 44, "listening": 48, "think": 44, "happy": 47, "dance": 48, "sleep": 32}.get(s, 44)
        speed = {"idle": 0.8, "listening": 2.0, "think": 3.2, "happy": 1.6, "dance": 4.2, "sleep": 0.3}.get(s, 0.8)
        wob = ({"idle": 4.0, "listening": 6.5, "think": 5.5, "happy": 5.5, "dance": 9.0, "sleep": 1.8}.get(s, 4.0)
               + 7 * amp + 6 * self.flash)
        r = base * (1 + 0.03 * math.sin(t * speed * 1.6) + 0.07 * amp + 0.08 * self.flash)
        fade = 0.5 if s == "sleep" else 1.0

        def col(h, a):
            c = QColor(h); c.setAlpha(max(0, min(255, int(a * fade)))); return c

        def blob(rad, ph, w):
            path, n = QPainterPath(), 90
            for i in range(n + 1):
                a = 2 * math.pi * i / n
                rr = rad + w * (0.50 * math.sin(3 * a + t * speed + ph) + 0.32 * math.sin(2 * a - t * speed * 1.27 + ph * 1.7)
                                + 0.22 * math.sin(5 * a + t * speed * 0.73 - ph))
                pt = QPointF(cx + math.cos(a) * rr, cy + math.sin(a) * rr)
                path.moveTo(pt) if i == 0 else path.lineTo(pt)
            path.closeSubpath()
            return path

        gl = QRadialGradient(QPointF(cx, cy), r * 2.3)                      # soft halo
        gl.setColorAt(0.0, col(ACC2, 85 + 60 * amp + 70 * self.flash)); gl.setColorAt(0.45, col(ACC2, 26))
        gl.setColorAt(1.0, col(ACC2, 0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(gl)); p.drawEllipse(QPointF(cx, cy), r * 2.3, r * 2.3)

        if s == "listening" or talking:                                     # gentle ripples
            for i in range(2):
                ph = (t * 0.8 + i / 2) % 1.0
                p.setPen(QPen(col(ACC1, (1 - ph) * 110), 1.6)); p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), r * (1.2 + ph * 0.75), r * (1.2 + ph * 0.75))
            p.setPen(Qt.NoPen)

        g1 = QLinearGradient(cx - r, cy - r, cx + r, cy + r)
        g1.setColorAt(0, col(ACC1, 235)); g1.setColorAt(1, col(ACC3, 235))
        p.setBrush(QBrush(g1)); p.drawPath(blob(r, 0.0, wob))
        g2 = QLinearGradient(cx + r, cy - r, cx - r, cy + r)
        g2.setColorAt(0, col(ACC3, 150)); g2.setColorAt(1, col(ACC1, 150))
        p.setBrush(QBrush(g2)); p.drawPath(blob(r * 0.92, 2.1, wob * 1.1))
        p.setBrush(col("#FFFFFF", 60)); p.drawPath(blob(r * 0.55, 4.2, wob * 0.6))
        p.setBrush(col("#FFFFFF", 95)); p.drawEllipse(QPointF(cx - r * 0.32, cy - r * 0.38), r * 0.26, r * 0.15)

        if s == "think":                                                    # three little orbiting dots
            for i in range(3):
                a = t * 3.0 + i * 2.094
                p.setBrush(col("#FFFFFF", 200))
                p.drawEllipse(QPointF(cx + math.cos(a) * r * 1.6, cy + math.sin(a) * r * 1.6), 3.2, 3.2)
        if s == "sleep":
            p.setPen(col(ACC1, 170)); p.setFont(QFont("Segoe UI", 11, QFont.Bold))
            for i in range(3):
                off = (t * 14 + i * 14) % 40
                p.drawText(QPointF(cx + r + 6 + i * 8, cy - r * 0.6 - off), "z")

    def _paint_reactor(self, p, cx, cy, s, t, talking):
        speed = {"idle": 1.6, "listening": 4.0, "think": 6.0, "happy": 5.0, "dance": 9.0, "sleep": 0.7}.get(s, 1.6)
        pulse = 0.5 + 0.5 * math.sin(t * speed)
        amp = abs(math.sin(t * 14)) if talking else 0.0
        bright = {"idle": 55, "listening": 105, "think": 80, "happy": 90, "dance": 120, "sleep": 22}.get(s, 55)
        glow_a = int(bright + 40 * pulse + 70 * self.flash + 40 * amp)
        r_body = self.AV * 164 / 450                          # radius of the reactor disc inside the image

        def cyan(a):
            return QColor(95, 227, 240, max(0, min(255, int(a))))

        g = QRadialGradient(QPointF(cx, cy), r_body * 1.75)
        g.setColorAt(0.35, cyan(glow_a)); g.setColorAt(1.0, cyan(0))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(cx, cy), r_body * 1.75, r_body * 1.75)

        if s == "listening" or talking:
            for i in range(3):
                ph = (t * 0.9 + i / 3) % 1.0
                rad = r_body * (1.05 + ph * 0.6)
                p.setPen(QPen(cyan((1 - ph) * 170), 2)); p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), rad, rad)

        spin = {"think": -260, "dance": 300, "listening": 90, "sleep": 8}.get(s, 35)
        ring_a = 60 if s == "sleep" else 170
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(cyan(ring_a), 2.2, Qt.SolidLine, Qt.RoundCap))
        rr = QRectF(cx - r_body * 1.28, cy - r_body * 1.28, r_body * 2.56, r_body * 2.56)
        for k in range(3):
            p.drawArc(rr, int((t * spin + k * 120) * 16), 62 * 16)
        p.setPen(QPen(cyan(ring_a * 0.5), 1.2, Qt.DashLine))
        rr2 = QRectF(cx - r_body * 1.4, cy - r_body * 1.4, r_body * 2.8, r_body * 2.8)
        p.drawArc(rr2, int(-t * spin * 0.6 * 16), 250 * 16)

        scale = 1.0 + 0.025 * pulse + 0.05 * amp + 0.06 * self.flash
        angle = {"think": t * 40, "dance": t * 260}.get(s, 0)
        p.save()
        p.translate(cx, cy); p.rotate(angle); p.scale(scale, scale)
        p.setOpacity(0.5 if s == "sleep" else 1.0)
        if not self.core.isNull():
            p.drawPixmap(QRectF(-self.AV / 2, -self.AV / 2, self.AV, self.AV), self.core, QRectF(self.core.rect()))
        else:                                                  # drawn fallback if jarvis_icon.png is missing
            cg = QRadialGradient(QPointF(0, 0), r_body)
            cg.setColorAt(0, QColor("#E8FDFF")); cg.setColorAt(0.6, QColor("#7FE8F2")); cg.setColorAt(1, QColor("#19A7D8"))
            p.setPen(QPen(QColor("#0B5A7E"), 3)); p.setBrush(QBrush(cg)); p.drawEllipse(QPointF(0, 0), r_body, r_body)
            tri = QPainterPath()
            for k in range(3):
                a = math.radians(-90 + k * 120)
                pt = QPointF(math.cos(a) * r_body * 0.62, math.sin(a) * r_body * 0.62)
                tri.moveTo(pt) if k == 0 else tri.lineTo(pt)
            tri.closeSubpath()
            p.setPen(QPen(QColor("#0B5A7E"), 3)); p.setBrush(QColor(255, 255, 255, 230)); p.drawPath(tri)
        p.restore()

        boost = 0.35 * amp + 0.5 * self.flash
        if boost > 0.01:
            p.setCompositionMode(QPainter.CompositionMode_Plus)
            hg = QRadialGradient(QPointF(cx, cy), r_body * 0.9)
            hg.setColorAt(0, QColor(160, 245, 255, int(170 * boost))); hg.setColorAt(1, QColor(95, 227, 240, 0))
            p.setPen(Qt.NoPen); p.setBrush(QBrush(hg)); p.drawEllipse(QPointF(cx, cy), r_body * 0.9, r_body * 0.9)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)

        if s == "sleep":
            p.setPen(QColor(95, 227, 240, 150)); p.setFont(QFont("Consolas", 11, QFont.Bold))
            for i in range(3):
                off = (t * 14 + i * 14) % 40
                p.drawText(QPointF(cx + r_body + 6 + i * 8, cy - r_body * 0.6 - off), "z")

    def _bubble_shape(self, p, b):
        """Soft rounded speech bubble with two little 'thought' dots leading down to the orb."""
        path = QPainterPath(); path.addRoundedRect(b, 18, 18)
        p.setPen(QPen(QColor(255, 255, 255, 46), 1)); p.setBrush(QColor(17, 20, 29, 238))
        p.drawPath(path)
        mx = b.center().x()
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(mx, b.bottom() + 9), 4.5, 4.5)
        p.drawEllipse(QPointF(mx + 4, b.bottom() + 19), 2.8, 2.8)

    def draw_progress(self, p):
        prog = max(0.0, min(1.0, self.progress or 0.0))
        font = QFont("Segoe UI", 9); p.setFont(font)
        b = QRectF(8, self.BUB_H - 70, self.WIN_W - 16, 60)
        self._bubble_shape(p, b)
        text = QFontMetrics(font).elidedText(f"{self.progress_label}  {int(prog * 100)}%", Qt.ElideMiddle, int(b.width() - 24))
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(b.left() + 10, b.top() + 8, b.width() - 20, 20), Qt.AlignCenter, text)
        bar = QRectF(b.left() + 18, b.bottom() - 22, b.width() - 36, 8)
        p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 30)); p.drawRoundedRect(bar, 4, 4)
        fill = QRectF(bar.left(), bar.top(), max(8.0, bar.width() * prog), bar.height())
        g = QLinearGradient(fill.left(), 0, fill.right(), 0)
        g.setColorAt(0, QColor(ACC1)); g.setColorAt(1, QColor(ACC3))
        p.setBrush(QBrush(g)); p.drawRoundedRect(fill, 4, 4)

    def draw_bubble(self, p):
        if not self.bubble or time.time() > self.bubble_until:
            return
        font = QFont("Segoe UI", 9); p.setFont(font)
        text = self.bubble if len(self.bubble) <= 150 else self.bubble[:147] + "..."
        r = QFontMetrics(font).boundingRect(QRect(0, 0, self.WIN_W - 36, 400), Qt.TextWordWrap, text)
        h = min(r.height() + 20, self.BUB_H - 16)
        b = QRectF(8, self.BUB_H - 10 - h, self.WIN_W - 16, h)
        self._bubble_shape(p, b)
        p.setPen(QColor(TEXT))
        p.drawText(b.adjusted(10, 4, -10, -4), Qt.AlignCenter | Qt.TextWordWrap, text)

    def draw_timers(self, p):
        if not self.timers:
            return
        nxt = min(self.timers, key=lambda x: x["end"])
        txt = f"⏱ {fmt_clock(max(0, nxt['end'] - time.time()))}" + (f"  +{len(self.timers) - 1}" if len(self.timers) > 1 else "")
        font = QFont("Segoe UI", 9, QFont.Bold); p.setFont(font)
        w = QFontMetrics(font).horizontalAdvance(txt) + 24
        r = QRectF((self.WIN_W - w) / 2, self.WIN_H - 28, w, 24)
        p.setPen(QPen(QColor(255, 255, 255, 46), 1)); p.setBrush(QColor(17, 20, 29, 238)); p.drawRoundedRect(r, 12, 12)
        p.setPen(QColor(TEXT)); p.drawText(r, Qt.AlignCenter, txt)
