"""The window: pick a folder, Check every subtitle, Apply the ones you tick."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QProcess, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import appstyle
import gui_core

ORG = APP = "Suba"
MAX_FIT = 620  # widest a column makes itself
ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect width="64" height="64" rx="13" fill="#1c2029"/>
<rect x="10" y="34" width="34" height="8" rx="4" fill="#8c94a6"/>
<rect x="20" y="46" width="34" height="8" rx="4" fill="#e8eaf0"/>
<path d="M14 18h30" stroke="#5b9dff" stroke-width="7" stroke-linecap="round"/>
<path d="M39 8l13 10-13 10z" fill="#5b9dff"/>
</svg>"""
TONES = {
    "fix": "warn",
    "ok": "good",
    "failed": "bad",
    "applied": "good",
    "running": "accent",
    "none": "dim",
    "waiting": "dim",
    "removed": "dim",  # taken off the list by hand: hidden until reloaded
}


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.mode = appstyle.load_mode(ORG, APP)
        self.work = Path(tempfile.mkdtemp(prefix="suba-gui-"))
        self.rows: list[dict] = []
        self.queue: list[int] = []
        self.current: int | None = None
        self.process: QProcess | None = None
        self.total = 0
        self.setWindowTitle("Suba")
        self.setAcceptDrops(True)
        self.resize(1100, 640)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.addLayout(appstyle.title_block("Suba", gui_core.APP_VERSION))
        head.addStretch()
        self.theme_button = QPushButton()
        self.theme_button.clicked.connect(self.toggle_theme)
        head.addWidget(self.theme_button)
        root.addLayout(head)

        self.banner = QLabel()
        self.banner.setObjectName("banner")
        self.banner.setWordWrap(True)
        self.banner.setProperty("tone", "bad")
        missing = gui_core.missing_tools()
        self.banner.setText(
            f"⚠ {' and '.join(missing)} not found. Put ffmpeg.exe and ffprobe.exe "
            "next to Suba.exe, or add them to PATH, then restart."
        )
        self.banner.setVisible(bool(missing))
        root.addWidget(self.banner)

        folder_row = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Folder with your .mkv and .srt files")
        self.folder.returnPressed.connect(lambda: self.load(self.folder.text()))
        self.browse_button = QPushButton("Browse…")
        self.browse_button.clicked.connect(self.browse)
        folder_row.addWidget(self.folder)
        folder_row.addWidget(self.browse_button)
        root.addLayout(folder_row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Subtitle", "MKV", "Result"])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)  # drag an edge: resize
        header.setSectionsMovable(True)  # drag a header: reorder
        saved = QSettings(ORG, APP).value("columns")
        # Until the person arranges the columns, they fit what is in them.
        self.auto_columns = not (saved and header.restoreState(saved))
        self.sizing = False
        header.sectionResized.connect(self.columns_changed)
        header.sectionMoved.connect(self.columns_changed)
        appstyle.style_table(self.table)
        self.table.itemChanged.connect(lambda _: self.refresh_buttons())
        self.table.cellClicked.connect(self.row_clicked)
        self.check_action = QAction("Check Sync on selected", self.table)
        self.check_action.triggered.connect(lambda: self.test(self.selected_rows()))
        self.restore_action = QAction("Restore original", self.table)
        self.restore_action.triggered.connect(self.restore_selected)
        self.open_action = QAction("Open file location", self.table)
        self.open_action.triggered.connect(self.open_location)
        for action in (self.check_action, self.restore_action, self.open_action):
            self.table.addAction(action)
        remove = QAction("Remove from list", self.table)
        remove.setShortcut(QKeySequence(Qt.Key_Delete))
        remove.setShortcutContext(Qt.WidgetShortcut)
        remove.triggered.connect(self.remove_selected)
        self.table.addAction(remove)
        self.table.setContextMenuPolicy(Qt.ActionsContextMenu)

        self.activity = QWidget()
        panel = QVBoxLayout(self.activity)
        panel.setContentsMargins(0, 0, 0, 0)
        panel.setSpacing(6)
        self.activity_title = QLabel("Activity")
        self.activity_title.setObjectName("h3")
        self.log_box = QPlainTextEdit()
        self.log_box.setObjectName("log")
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText(
            "What Suba is doing shows here. Click a row to see its messages."
        )
        panel.addWidget(self.activity_title)
        panel.addWidget(self.log_box)
        self.viewing: int | None = None  # None: follow the file being tested

        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(self.activity)
        self.splitter.setSizes([400, 200])
        sizes = QSettings(ORG, APP).value("splitter")
        if sizes:
            self.splitter.restoreState(sizes)
        root.addWidget(self.splitter, 1)

        self.progress = QProgressBar()
        self.progress.hide()
        root.addWidget(self.progress)

        foot = QHBoxLayout()
        self.status = QLabel("Pick a folder to start.")
        self.status.setProperty("dim", True)
        foot.addWidget(self.status, 1)
        self.activity_button = QPushButton()
        self.activity_button.clicked.connect(
            lambda: self.show_panel(self.activity.isHidden())
        )
        foot.addWidget(self.activity_button)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self.stop)
        self.test_button = QPushButton("Check Sync")
        self.test_button.clicked.connect(lambda: self.test())
        self.apply_button = QPushButton("Apply")
        self.apply_button.clicked.connect(self.apply)
        for button in (self.stop_button, self.test_button, self.apply_button):
            foot.addWidget(button)
        root.addLayout(foot)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_activity)
        self.apply_theme()
        self.table.itemSelectionChanged.connect(self.refresh_buttons)
        self.refresh_buttons()
        shown = str(QSettings(ORG, APP).value("activity", "true")) == "true"
        self.show_panel(shown)
        last = str(QSettings(ORG, APP).value("folder", ""))
        if last and Path(last).is_dir():
            self.load(last)

    # -- theme ---------------------------------------------------------------
    def apply_theme(self):
        QApplication.instance().setStyleSheet(appstyle.stylesheet(self.mode))
        self.theme_button.setText("☀" if self.mode == "dark" else "☾")
        for i in range(len(self.rows)):
            self.paint_row(i)

    def toggle_theme(self):
        self.mode = "light" if self.mode == "dark" else "dark"
        appstyle.save_mode(self.mode, ORG, APP)
        self.apply_theme()

    # -- columns and activity ------------------------------------------------
    def columns_changed(self, *_):
        if not self.sizing:  # by hand: keep it that way, and remember it
            self.auto_columns = False
            header = self.table.horizontalHeader()
            QSettings(ORG, APP).setValue("columns", header.saveState())

    def fit_columns(self):
        if self.auto_columns:
            self.sizing = True
            self.table.resizeColumnsToContents()
            for column in range(self.table.columnCount()):
                if self.table.columnWidth(column) > MAX_FIT:  # drag for more
                    self.table.setColumnWidth(column, MAX_FIT)
            self.sizing = False

    def show_panel(self, shown: bool):
        self.activity.setVisible(shown)
        self.activity_button.setText("Hide activity" if shown else "Show activity")
        QSettings(ORG, APP).setValue("activity", "true" if shown else "false")

    def row_clicked(self, i: int, _column: int):
        self.viewing = None if i == self.current else i
        self.show_log()

    def show_log(self):
        i = self.current if self.viewing is None else self.viewing
        if i is None:  # idle, nothing picked: leave the last file's messages up
            return
        row = self.rows[i]
        running = i == self.current
        text = self.read(row["job"]["log"]) if running else row["log"]
        text = gui_core.readable_log(text)
        self.activity_title.setText(f"Activity: {row['sub'].name}")
        if text != self.log_box.toPlainText():
            bar = self.log_box.verticalScrollBar()
            follow = bar.value() >= bar.maximum() - 4
            position = bar.value()
            self.log_box.setPlainText(text)
            bar.setValue(bar.maximum() if follow else position)

    # -- folder --------------------------------------------------------------
    def browse(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Pick a folder", self.folder.text()
        )
        if folder:
            self.load(folder)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.busy():
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = Path(event.mimeData().urls()[0].toLocalFile())
        if path.is_dir():
            self.load(str(path))

    def load(self, folder: str):
        if self.busy() or not Path(folder).is_dir():
            return
        self.folder.setText(folder)
        QSettings(ORG, APP).setValue("folder", folder)
        root = Path(folder)
        self.rows = []
        self.viewing = None
        self.log_box.clear()
        self.activity_title.setText("Activity")
        self.table.setRowCount(0)
        for sub, video in gui_core.scan(folder):
            row = {"sub": sub, "video": video, "log": ""}
            row["state"], row["text"] = (
                ("waiting", "Not checked") if video else ("none", "No matching MKV")
            )
            i = len(self.rows)
            self.rows.append(row)
            self.table.insertRow(i)
            name = QTableWidgetItem(str(sub.relative_to(root)))
            name.setData(Qt.CheckStateRole, Qt.Unchecked)
            name.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            self.table.setItem(i, 0, name)
            self.table.setItem(i, 1, QTableWidgetItem(video.name if video else "—"))
            self.table.setItem(i, 2, QTableWidgetItem())
            self.paint_row(i)
        self.fit_columns()
        matched = sum(1 for r in self.rows if r["video"])
        self.status.setText(
            f"{len(self.rows)} subtitle files, {matched} matched to an MKV."
        )
        self.refresh_buttons()

    def paint_row(self, i: int):
        row = self.rows[i]
        cell = self.table.item(i, 2)
        cell.setText(row["text"])
        cell.setForeground(QColor(appstyle.palette(self.mode)[TONES[row["state"]]]))
        cell.setToolTip(row["log"].strip()[-4000:] or row["text"])

    def set_row(self, i: int, state: str, text: str, tick: bool = False):
        self.rows[i].update(state=state, text=text)
        name = self.table.item(i, 0)
        enabled = state == "fix"
        name.setFlags(
            Qt.ItemIsSelectable
            | Qt.ItemIsEnabled
            | (Qt.ItemIsUserCheckable if enabled else Qt.NoItemFlags)
        )
        name.setCheckState(Qt.Checked if tick else Qt.Unchecked)
        self.paint_row(i)
        self.fit_columns()

    def ticked(self) -> list[int]:
        return [
            i
            for i, row in enumerate(self.rows)
            if row["state"] == "fix"
            and self.table.item(i, 0).checkState() == Qt.Checked
        ]

    # -- removing ------------------------------------------------------------
    def checkable(self) -> list[int]:
        return [
            i for i, r in enumerate(self.rows) if r["video"] and r["state"] != "removed"
        ]

    def selected_rows(self) -> list[int]:
        chosen = {x.row() for x in self.table.selectionModel().selectedIndexes()}
        return sorted(
            i
            for i in chosen
            if i < len(self.rows) and self.rows[i]["state"] != "removed"
        )

    # -- the selected rows ---------------------------------------------------
    def restore_selected(self):
        done, failed = 0, 0
        for i in self.selected_rows():
            row = self.rows[i]
            if not gui_core.backups(row["sub"]):
                continue
            try:
                gui_core.restore(row["sub"])
            except (OSError, ValueError) as e:
                self.set_row(i, "failed", f"Not restored: {e}")
                failed += 1
            else:
                row["log"] = ""
                state = "waiting" if row["video"] else "none"
                self.set_row(i, state, "Restored; not checked")
                done += 1
        self.status.setText(
            f"Restored {done} file(s)" + (f", {failed} failed." if failed else ".")
        )
        self.refresh_buttons()

    def open_location(self):
        chosen = self.selected_rows()
        if len(chosen) != 1:
            return
        try:
            gui_core.show_in_folder(self.rows[chosen[0]]["sub"])
        except OSError as e:
            self.status.setText(f"Couldn't open the folder: {e}")

    def remove_selected(self):
        """Take the selected rows off the list; no file is touched."""
        chosen = self.selected_rows()
        if not chosen:
            return
        stop_current = self.current in chosen
        if stop_current:
            self.kill_process()
        in_run = [i for i in chosen if i in self.queue or i == self.current]
        self.queue = [i for i in self.queue if i not in chosen]
        for i in chosen:
            self.set_row(i, "removed", "")
            self.table.setRowHidden(i, True)
        self.table.clearSelection()
        self.viewing = None
        self.log_box.clear()
        self.activity_title.setText("Activity")
        if self.busy():
            self.total -= len(in_run)
            self.progress.setRange(0, self.total)
        if stop_current:
            self.current = None
            self.next_file()
        elif self.busy():
            self.status.setText(
                f"Checking {self.total - len(self.queue)} of {self.total}"
            )
            self.show_log()
        else:
            self.status.setText(f"Removed {len(chosen)} from the list.")
        self.refresh_buttons()

    # -- testing -------------------------------------------------------------
    def busy(self) -> bool:
        return self.current is not None

    def refresh_buttons(self):
        busy = self.busy()
        ready = bool(self.ticked()) and not busy
        testable = bool(self.checkable()) and not busy
        self.stop_button.setVisible(busy)
        self.test_button.setEnabled(testable and not gui_core.missing_tools())
        self.apply_button.setEnabled(ready)
        appstyle.prop(self.apply_button, primary=ready)
        appstyle.prop(self.test_button, primary=not ready)
        self.folder.setEnabled(not busy)
        self.browse_button.setEnabled(not busy)
        chosen = self.selected_rows()
        self.check_action.setEnabled(
            any(self.rows[i]["video"] for i in chosen)
            and not busy
            and not gui_core.missing_tools()
        )
        backed_up = any(gui_core.backups(self.rows[i]["sub"]) for i in chosen)
        self.restore_action.setVisible(backed_up)
        self.restore_action.setEnabled(backed_up and not busy)
        self.open_action.setEnabled(len(chosen) == 1)

    def test(self, only: list[int] | None = None):
        """Check every file on the list, or just the rows in `only`."""
        queue = [i for i in self.checkable() if only is None or i in only]
        if not queue or self.busy():
            return
        self.viewing = None
        self.queue = queue
        for i in self.queue:
            self.rows[i]["log"] = ""
            self.set_row(i, "waiting", "Waiting")
        self.total = len(self.queue)
        self.progress.setRange(0, self.total)
        self.progress.setValue(0)
        self.progress.show()
        self.next_file()

    def next_file(self):
        if not self.queue:
            self.finish("Check finished")
            return
        i = self.current = self.queue.pop(0)
        row = self.rows[i]
        base = self.work / str(i)
        job = {
            "subtitle": str(row["sub"]),
            "video": str(row["video"]),
            "output": f"{base}.srt",
            "log": f"{base}.log",
            "result": f"{base}.json",
        }
        for key in ("output", "log", "result"):
            Path(job[key]).unlink(missing_ok=True)
        Path(f"{base}.job").write_text(json.dumps(job), encoding="utf-8")
        row["job"] = job
        row["digest"] = gui_core.digest(row["sub"])
        self.set_row(i, "running", "● Checking…")
        self.status.setText(f"Checking {self.total - len(self.queue)} of {self.total}")

        args = ["--suba-worker", f"{base}.job"]
        if not getattr(sys, "frozen", False):
            args.insert(0, str(gui_core.app_folder() / "app_gui.py"))
        self.process = QProcess(self)
        self.process.setStandardOutputFile(QProcess.nullDevice())
        self.process.setStandardErrorFile(f"{base}.crash")
        self.process.finished.connect(self.file_done)
        self.process.errorOccurred.connect(self.start_failed)
        self.process.start(sys.executable, args)
        self.timer.start(500)
        self.refresh_buttons()
        self.show_log()

    def read(self, path: str) -> str:
        try:
            return Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def show_activity(self):
        if not self.busy():
            return
        self.show_log()
        lines = self.read(self.rows[self.current]["job"]["log"]).strip().splitlines()
        if lines:
            self.table.item(self.current, 2).setText(f"● {lines[-1].strip()[:120]}")

    def start_failed(self, error):
        if error == QProcess.FailedToStart:
            self.file_done()

    def file_done(self, *_):
        i = self.current
        if i is None:
            return
        row = self.rows[i]
        job = row["job"]
        crash = self.read(str(Path(job["log"]).with_suffix(".crash")))
        row["log"] = self.read(job["log"]) or crash
        try:
            result = json.loads(Path(job["result"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result = None
        state, text = gui_core.summarize(result, row["log"])
        self.set_row(i, state, text, tick=state == "fix")
        self.progress.setValue(self.progress.value() + 1)
        if self.viewing is None or self.viewing == i:
            self.show_log()  # the finished messages, before moving on
        self.current = None
        self.next_file()

    def finish(self, what: str):
        self.timer.stop()
        self.current = None
        self.process = None
        self.progress.hide()
        counts = {s: sum(1 for r in self.rows if r["state"] == s) for s in TONES}
        self.status.setText(
            f"{what}: {counts['fix']} need fixing, {counts['ok']} in sync, "
            f"{counts['failed']} couldn't be synced. Click a row for details."
        )
        self.refresh_buttons()

    def kill_process(self):
        process, self.process = self.process, None
        if process is None:
            return
        process.finished.disconnect()
        process.errorOccurred.disconnect()
        if os.name == "nt" and process.processId():  # ffmpeg and decoders too
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(process.processId())],
                capture_output=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        process.kill()
        process.waitForFinished(5000)

    def stop(self):
        self.kill_process()
        for i in [self.current, *self.queue]:
            if i is not None:
                self.set_row(i, "waiting", "Not checked")
        self.queue = []
        self.finish("Stopped")

    # -- applying ------------------------------------------------------------
    def apply(self):
        done = failed = 0
        for i in self.ticked():
            row = self.rows[i]
            try:
                backup = gui_core.apply(
                    row["sub"], Path(row["job"]["output"]), row["digest"]
                )
            except (OSError, ValueError) as e:
                self.set_row(i, "failed", f"Not applied: {e}")
                failed += 1
            else:
                self.set_row(
                    i,
                    "applied",
                    f"✓ Applied: was {row['text']} (original: {backup.name})",
                )
                done += 1
        self.status.setText(
            f"Applied {done} file(s)" + (f", {failed} failed." if failed else ".")
        )
        self.refresh_buttons()

    def closeEvent(self, event):
        self.kill_process()
        QSettings(ORG, APP).setValue("splitter", self.splitter.saveState())
        shutil.rmtree(self.work, ignore_errors=True)
        event.accept()


def run() -> int:
    appstyle.set_windows_app_id("Suba.App")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(appstyle.base_font())
    app.setWindowIcon(appstyle.icon_from_svg(ICON))
    window = Window()
    window.show()
    return app.exec()
