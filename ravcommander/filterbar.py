"""Pasek filtrowania pod listą plików (wzorowany na referencje/filtrowanie.png)."""
import fnmatch
import re

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QSizePolicy, QToolButton, QWidget

MODES = [("glob", "Wzorzec glob"), ("text", "Tekst"), ("regex", "Wyrażenie regularne")]


class FilterBar(QWidget):
    """Pole filtra + kłódka (zachowaj filtr przy zmianie folderu), wielkość liter, tryb, wyczyść."""

    changed = Signal()
    leave = Signal()          # Enter / Esc / Strzałka w dół - wróć do listy plików

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FilterBar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        self.lock = self._tool("object-unlocked", "Zachowaj filtr po zmianie folderu", checkable=True)
        self.lock.toggled.connect(lambda on: self.lock.setIcon(
            QIcon.fromTheme("object-locked" if on else "object-unlocked")))

        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Filtrowanie…")
        self.edit.setClearButtonEnabled(False)
        self.edit.setMinimumWidth(40)
        self.edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.edit.installEventFilter(self)

        self.case = self._tool("format-text-uppercase", "Uwzględniaj wielkość liter", checkable=True)
        self.case.setText("Aa")
        self.case.setToolButtonStyle(Qt.ToolButtonTextOnly)

        self.mode = QComboBox()
        for key, label in MODES:
            self.mode.addItem(label, key)
        self.mode.setToolTip("Glob: *.jpg *.png (bez gwiazdek szuka fragmentu nazwy)\n"
                             "Tekst: fragment nazwy\nWyrażenie regularne: np. ^img_\\d+")
        self.mode.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.mode.setFocusPolicy(Qt.ClickFocus)

        self.clear_btn = self._tool("edit-clear", "Wyczyść filtr (Esc)")
        self.clear_btn.setIcon(QIcon.fromTheme("window-close", QIcon.fromTheme("edit-clear")))
        self.clear_btn.clicked.connect(self.clear_and_leave)

        for w in (self.lock, self.edit, self.case, self.mode, self.clear_btn):
            lay.addWidget(w)

        # filtr odświeżamy chwilę po ostatnim naciśnięciu klawisza (duże foldery)
        self._timer = QTimer(self, singleShot=True, interval=120)
        self._timer.timeout.connect(self._recompile)
        self.edit.textChanged.connect(lambda _t: self._timer.start())
        self.case.toggled.connect(lambda _b: self._recompile())
        self.mode.currentIndexChanged.connect(lambda _i: self._recompile())
        self._matcher = None

    def _tool(self, icon, tip, checkable=False):
        b = QToolButton()
        b.setIcon(QIcon.fromTheme(icon))
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.setCheckable(checkable)
        b.setFocusPolicy(Qt.NoFocus)
        return b

    # ------------------------------------------------------------ logika
    @property
    def active(self):
        return self._matcher is not None

    @property
    def locked(self):
        return self.lock.isChecked()

    def matches(self, name: str) -> bool:
        return self._matcher is None or bool(self._matcher(name))

    def _recompile(self):
        text = self.edit.text().strip()
        flags = 0 if self.case.isChecked() else re.IGNORECASE
        mode = self.mode.currentData()
        self._set_error(False)
        if not text:
            self._matcher = None
        elif mode == "text":
            rx = re.compile(re.escape(text), flags)
            self._matcher = rx.search
        elif mode == "regex":
            try:
                self._matcher = re.compile(text, flags).search
            except re.error:
                self._set_error(True)
                self._matcher = None
        else:  # glob: kilka wzorców oddzielonych spacją lub średnikiem
            parts = [p for p in re.split(r"[;\s]+", text) if p]
            parts = [p if any(c in p for c in "*?[") else f"*{p}*" for p in parts]
            rx = re.compile("|".join(f"(?:{fnmatch.translate(p)})" for p in parts), flags)
            self._matcher = rx.match
        self.changed.emit()

    def _set_error(self, err):
        self.edit.setStyleSheet("border: 1px solid #e5424d;" if err else "")
        self.edit.setToolTip("Niepoprawne wyrażenie regularne" if err else "")

    def reset(self):
        """Czyści filtr przy zmianie folderu, chyba że kłódka jest zamknięta."""
        if not self.locked and self.edit.text():
            self.edit.blockSignals(True)
            self.edit.clear()
            self.edit.blockSignals(False)
            self._timer.stop()
            self._matcher = None
            self._set_error(False)

    def clear_and_leave(self):
        self.edit.clear()
        self._recompile()
        self.leave.emit()

    def focus(self):
        self.edit.setFocus()
        self.edit.selectAll()

    def eventFilter(self, obj, e):
        if obj is self.edit and e.type() == e.Type.KeyPress:
            if e.key() == Qt.Key_Escape:
                self.clear_and_leave()
                return True
            if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Down, Qt.Key_Tab):
                if self._timer.isActive():
                    self._timer.stop()
                    self._recompile()
                self.leave.emit()
                return True
        return super().eventFilter(obj, e)
