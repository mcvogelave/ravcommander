"""Dziennik błędów (wersja 1.9).

Każdy nieobsłużony wyjątek (w wątku głównym i w wątkach roboczych) trafia do
~/.cache/rav-commander/bledy.log (po 1 MB stary dziennik idzie do bledy.log.1) i pokazuje okno
„Coś poszło nie tak” z przyciskiem „Kopiuj szczegóły” (błąd + wersja programu, Pythona, Qt i systemu) –
do wklejenia Klaudiuszowi przy testach przed 2.0. Program działa dalej.
Ten sam błąd powtarzany w kółko pokazuje okno tylko raz na 30 s (zapis do dziennika zostaje).
Pomoc → Dziennik błędów… pokazuje cały dziennik.
"""
import os
import platform
import sys
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QIcon, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QStyle,
    QVBoxLayout,
)

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rav-commander"
LOG = CACHE / "bledy.log"
MAX_SIZE = 1024 * 1024

_win = None
_last_shown = {}
_open = []


def system_info():
    from . import VERSION_DATE, __version__
    try:
        from PySide6 import __version__ as pyside
        from PySide6.QtCore import qVersion
        qt = f"PySide6 {pyside}, Qt {qVersion()}"
    except Exception:
        qt = "PySide6 ?"
    distro = ""
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if line.startswith("PRETTY_NAME="):
                distro = line.split("=", 1)[1].strip('"')
    except OSError:
        pass
    desk = os.environ.get("XDG_CURRENT_DESKTOP", "")
    sess = os.environ.get("XDG_SESSION_TYPE", "")
    return (f"Rav Commander {__version__} ({VERSION_DATE}) · Python {platform.python_version()} · {qt} · "
            f"{distro or platform.system()} {platform.release()} · {desk} {sess}").strip()


def write(text):
    """Dopisuje wpis do dziennika (z datą). Zwraca pełny tekst wpisu."""
    entry = f"===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n{system_info()}\n{text.rstrip()}\n\n"
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        if LOG.exists() and LOG.stat().st_size > MAX_SIZE:
            LOG.replace(LOG.with_name("bledy.log.1"))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(entry)
    except OSError:
        pass
    return entry


def log_exception(etype, value, tb, where=""):
    text = "".join(traceback.format_exception(etype, value, tb))
    if where:
        text = f"[{where}]\n{text}"
    return write(text)


class _Bridge(QObject):
    show = Signal(str, str)                  # krótki opis, pełny wpis


_bridge = None


def _hook(etype, value, tb):
    if issubclass(etype, KeyboardInterrupt):
        sys.__excepthook__(etype, value, tb)
        return
    entry = log_exception(etype, value, tb)
    sys.__stderr__ and sys.__stderr__.write(entry)
    _request(f"{etype.__name__}: {value}", entry)


def _thread_hook(args):
    if args.exc_type is SystemExit:
        return
    entry = log_exception(args.exc_type, args.exc_value, args.exc_traceback,
                          f"wątek {getattr(args.thread, 'name', '?')}")
    _request(f"{args.exc_type.__name__}: {args.exc_value}", entry)


def _request(short, entry):
    if _bridge is not None:
        _bridge.show.emit(short, entry)       # z wątku roboczego sygnał idzie kolejką do wątku GUI


def _show(short, entry):
    now = time.time()
    _open[:] = [d for d in _open if d.isVisible()]          # zamknięte okna nie blokują następnych
    if now - _last_shown.get(short, 0) < 30 or len(_open) >= 2:
        return
    _last_shown[short] = now
    d = ErrorDialog(_win, short, entry)
    d.setAttribute(Qt.WA_DeleteOnClose, False)
    _open.append(d)
    d.show()


def install(win=None):
    """Włącza dziennik. win = główne okno (rodzic okienek błędów)."""
    global _win, _bridge
    _win = win
    if _bridge is None:
        _bridge = _Bridge()
        _bridge.show.connect(_show, Qt.QueuedConnection)
    sys.excepthook = _hook
    threading.excepthook = _thread_hook


def set_window(win):
    global _win
    _win = win


class ErrorDialog(QDialog):
    def __init__(self, parent, short, entry):
        super().__init__(parent)
        self.entry = entry
        self.setWindowTitle("Coś poszło nie tak")
        self.setWindowIcon(QIcon.fromTheme("dialog-warning"))
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(self.style().standardIcon(QStyle.SP_MessageBoxWarning).pixmap(40, 40))
        top.addWidget(ic, 0, Qt.AlignTop)
        msg = QLabel(f"<b>W Rav Commanderze wystąpił błąd.</b> Program działa dalej, ale ostatnia operacja mogła się "
                     f"nie udać.<br><br><code>{_esc(short[:300])}</code><br><br>Szczegóły są zapisane w "
                     f"<code>{LOG}</code>. Kliknij „Kopiuj szczegóły” i wklej je Klaudiuszowi.")
        msg.setWordWrap(True)
        msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
        top.addWidget(msg, 1)
        lay.addLayout(top)
        self.details = QPlainTextEdit(entry)
        self.details.setReadOnly(True)
        self.details.setFont(QFont("monospace"))
        self.details.setVisible(False)
        lay.addWidget(self.details, 1)
        row = QHBoxLayout()
        b_more = QPushButton("Pokaż szczegóły")
        b_more.setCheckable(True)
        b_more.toggled.connect(lambda on: (self.details.setVisible(on), self.adjustSize()))
        b_copy = QPushButton(QIcon.fromTheme("edit-copy"), "Kopiuj szczegóły")
        b_copy.clicked.connect(self.copy)
        b_log = QPushButton(QIcon.fromTheme("document-open"), "Otwórz dziennik")
        b_log.clicked.connect(lambda: show_log(parent))
        for b in (b_more, b_copy, b_log):
            row.addWidget(b)
        row.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Zamknij")
        bb.rejected.connect(self.reject)
        row.addWidget(bb)
        lay.addLayout(row)
        self.resize(620, 0)

    def copy(self):
        QApplication.clipboard().setText(self.entry)
        self.sender().setText("Skopiowano ✓")
        QTimer.singleShot(2000, lambda b=self.sender(): b and b.setText("Kopiuj szczegóły"))


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def read_log():
    try:
        return LOG.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def show_log(win):
    d = QDialog(win)
    d.setWindowTitle("Dziennik błędów")
    d.setWindowIcon(QIcon.fromTheme("dialog-warning"))
    lay = QVBoxLayout(d)
    text = read_log()
    n = text.count("===== ")
    lay.addWidget(QLabel(f"{LOG} – wpisów: {n}" if text else "Dziennik jest pusty – nie było żadnych błędów."))
    view = QPlainTextEdit(text)
    view.setReadOnly(True)
    view.setFont(QFont("monospace"))
    view.moveCursor(QTextCursor.End)
    lay.addWidget(view, 1)
    row = QHBoxLayout()
    b_copy = QPushButton(QIcon.fromTheme("edit-copy"), "Kopiuj wszystko")
    b_copy.clicked.connect(lambda: QApplication.clipboard().setText(read_log()))
    b_clear = QPushButton(QIcon.fromTheme("edit-clear-history"), "Wyczyść dziennik")

    def clear():
        if QMessageBox.question(d, "Dziennik błędów", "Wyczyścić dziennik błędów?") == QMessageBox.Yes:
            try:
                LOG.unlink()
            except OSError:
                pass
            view.setPlainText("")
    b_clear.clicked.connect(clear)
    row.addWidget(b_copy)
    row.addWidget(b_clear)
    row.addStretch(1)
    bb = QDialogButtonBox(QDialogButtonBox.Close)
    bb.button(QDialogButtonBox.Close).setText("Zamknij")
    bb.rejected.connect(d.reject)
    row.addWidget(bb)
    lay.addLayout(row)
    d.resize(800, 560)
    d.exec()
