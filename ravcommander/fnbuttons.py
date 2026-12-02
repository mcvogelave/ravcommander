"""Panel przycisków funkcji: 2–6 rzędów po 7 przycisków.

- uchwyt nad przyciskami: przeciągnij w górę/dół, żeby pokazać/ukryć rzędy (min 2, max 6),
- przeciągnięcie przycisku na inny (lub na puste miejsce) zamienia je miejscami,
- prawy przycisk myszy: przypisz funkcję, własne polecenie/skrypt, wyczyść.

Zawartość miejsca (slotu) w układzie zapisanym w config.json:
    None                         - pusty przycisk
    "copy_items"                 - wbudowana funkcja z actions.py
    {"label": ..., "cmd": ..., "terminal": false, "icon": ...}  - własne polecenie
"""
import copy

from PySide6.QtCore import QMimeData, QPoint, Qt, Signal
from PySide6.QtGui import QCursor, QDrag, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout, QLabel,
    QLineEdit, QMenu, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from . import actions

MIME = "application/x-ravcommander-slot"
COLS = 7
MIN_ROWS, MAX_ROWS = 2, 6


def default_layout():
    rows = [[] for _ in range(MAX_ROWS)]
    for a in actions.ACTIONS:
        if a.row is not None:
            rows[min(a.row, 1)].append(a.id)
    return [(r + [None] * COLS)[:COLS] for r in rows]


def normalize(layout):
    """Dopasowuje zapisany układ do 6×7, usuwa nieznane funkcje, dopisuje nowe z actions.py."""
    if not layout:
        return default_layout()
    known = {a.id for a in actions.ACTIONS}
    rows = []
    for r in list(layout)[:MAX_ROWS]:
        # 1.4: funkcje wtyczek („wt:…”) zostają, nawet gdy wtyczka chwilowo się nie wczytała
        row = [s if (s is None or isinstance(s, dict) or s in known or str(s).startswith("wt:")) else None
               for s in list(r)[:COLS]]
        rows.append(row + [None] * (COLS - len(row)))
    while len(rows) < MAX_ROWS:
        rows.append([None] * COLS)
    used = {s for r in rows for s in r if isinstance(s, str)}
    for r, ids in enumerate(default_layout()):          # nowe funkcje (np. dopisane później)
        for aid in ids:
            if aid and aid not in used:
                free = [(rr, c) for rr in range(MAX_ROWS) for c in range(COLS) if rows[rr][c] is None]
                if free:
                    rr, c = min(free, key=lambda p: (p[0] != r, p))
                    rows[rr][c] = aid
    return rows


# ---------------------------------------------------------------------------- okno własnego polecenia
class CommandDialog(QDialog):
    HELP = ("Zmienne w poleceniu:\n"
            "  %P – folder aktywnego panelu     %O – folder drugiego panelu\n"
            "  %F – zaznaczone pliki (każdy w cudzysłowie)     %N – nazwa pierwszego zaznaczonego\n"
            "Te same wartości są w zmiennych środowiska: RC_PATH, RC_OTHER, RC_FILES (po jednym w linii).\n"
            "Skrypt wykonuje się w folderze aktywnego panelu powłoką fish (gdy jest) albo bash.")

    def __init__(self, slot=None, parent=None):
        super().__init__(parent)
        slot = slot or {}
        self.setWindowTitle("Własne polecenie przycisku")
        self.resize(620, 440)
        form = QFormLayout()
        self.name = QLineEdit(slot.get("label", ""))
        self.name.setPlaceholderText("np. Konwertuj do MP3")
        self.icon = QLineEdit(slot.get("icon", ""))
        self.icon.setPlaceholderText("nazwa ikony z motywu, np. system-run (opcjonalnie)")
        self.cmd = QPlainTextEdit(slot.get("cmd", ""))
        self.cmd.setPlaceholderText('np.\nfor f in %F\n    ffmpeg -i $f (path change-extension mp3 $f)\nend')
        f = self.cmd.font()
        f.setFamily("monospace")
        self.cmd.setFont(f)
        self.term = QCheckBox("Uruchom w terminalu (widać wynik, okno zostaje otwarte)")
        self.term.setChecked(slot.get("terminal", False))
        form.addRow("Nazwa:", self.name)
        form.addRow("Ikona:", self.icon)
        help_ = QLabel(self.HELP)
        help_.setStyleSheet("color: gray;")
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Zapisz")
        bb.button(QDialogButtonBox.Cancel).setText("Anuluj")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel("Polecenie / skrypt:"))
        lay.addWidget(self.cmd, 1)
        lay.addWidget(self.term)
        lay.addWidget(help_)
        lay.addWidget(bb)

    def _ok(self):
        if self.name.text().strip() and self.cmd.toPlainText().strip():
            self.accept()
        else:
            self.name.setFocus() if not self.name.text().strip() else self.cmd.setFocus()

    def value(self):
        return {"label": self.name.text().strip(), "cmd": self.cmd.toPlainText().rstrip(),
                "terminal": self.term.isChecked(), "icon": self.icon.text().strip()}


# ---------------------------------------------------------------------------- pojedynczy przycisk
class SlotButton(QPushButton):
    def __init__(self, panel, r, c):
        super().__init__()
        self.panel, self.r, self.c = panel, r, c
        self.setFocusPolicy(Qt.NoFocus)
        # przyciski mogą się zwężać (tekst się przycina), więc nie blokują zmniejszania okna
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setMinimumWidth(40)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda _p: panel.slot_menu(self))
        self.clicked.connect(lambda: panel.slot_clicked(self))
        self._press = None

    @property
    def slot(self):
        return self.panel.rows[self.r][self.c]

    def refresh(self):
        s = self.slot
        self.setProperty("empty", s is None)
        if s is None:
            self.setText("")
            self.setIcon(QIcon())
            self.setToolTip("Pusty przycisk – prawy przycisk myszy, żeby go ustawić")
        elif isinstance(s, dict):
            self.setText(s.get("label", "?"))
            self.setIcon(QIcon.fromTheme(s.get("icon") or "system-run", QIcon.fromTheme("system-run")))
            self.setToolTip(f"{s.get('label')}\n{s.get('cmd')}")
        elif (a := actions.by_id(s)) is None:                      # wtyczka usunięta albo z błędem (1.4)
            self.setText(s.split(":")[-1] + " (?)")
            self.setIcon(QIcon.fromTheme("dialog-warning"))
            self.setToolTip(f"Brak polecenia {s} – wtyczka nie wczytała się. Narzędzia → Wtyczki.")
        else:
            self.setText(f"{a.key}  {a.label}" if a.key else a.label)
            self.setIcon(QIcon.fromTheme(a.icon or ""))
            self.setToolTip((f"{a.label} ({a.key})" if a.key else a.label)
                            + "\nPrzeciągnij, żeby zamienić miejscami; prawy przycisk – edycja")
        self.style().unpolish(self)
        self.style().polish(self)

    def paintEvent(self, e):
        if self.slot is not None:
            return super().paintEvent(e)
        # pusty przycisk: rysujemy własną ramkę (widoczną w każdym motywie, także systemowym KDE)
        from PySide6.QtGui import QColor, QPainter, QPen
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fg = QColor(self.palette().buttonText().color())
        hot = self.isDown() or self.underMouse()
        fg.setAlpha(170 if hot else 115)
        pen = QPen(fg, 1, Qt.DashLine)
        p.setPen(pen)
        if hot:
            bg = QColor(self.palette().highlight().color())
            bg.setAlpha(40)
            p.setBrush(bg)
        p.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 3, 3)
        p.setPen(fg)
        p.drawText(self.rect(), Qt.AlignCenter, "+")

    def enterEvent(self, e):
        super().enterEvent(e)
        self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.update()

    # --- przeciąganie
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.slot is not None:
            self._press = e.position().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if (self._press is not None and e.buttons() & Qt.LeftButton
                and (e.position().toPoint() - self._press).manhattanLength()
                >= QApplication.startDragDistance()):
            self._press = None
            self.setDown(False)            # przeciąganie to nie kliknięcie
            drag = QDrag(self)
            md = QMimeData()
            md.setData(MIME, f"{self.r},{self.c}".encode())
            drag.setMimeData(md)
            drag.setPixmap(self.grab())
            drag.setHotSpot(QPoint(self.width() // 2, self.height() // 2))
            drag.exec(Qt.MoveAction)
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._press = None
        super().mouseReleaseEvent(e)

    def _src(self, e):
        if not e.mimeData().hasFormat(MIME):
            return None
        r, c = map(int, bytes(e.mimeData().data(MIME)).decode().split(","))
        return None if (r, c) == (self.r, self.c) else (r, c)

    def dragEnterEvent(self, e):
        if self._src(e):
            e.acceptProposedAction()
            self.setDown(True)
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self.setDown(False)

    def dropEvent(self, e):
        self.setDown(False)
        src = self._src(e)
        if src:
            e.acceptProposedAction()
            self.panel.swap(src, (self.r, self.c))


# ---------------------------------------------------------------------------- uchwyt rozciągania
class RowGrip(QFrame):
    """Pasek nad przyciskami: przeciągnij w górę, żeby dodać rzędy, w dół – żeby je schować."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setObjectName("RowGrip")
        self.setFixedHeight(6)
        self.setCursor(Qt.SizeVerCursor)
        self.setToolTip("Przeciągnij, żeby pokazać więcej lub mniej rzędów przycisków (2–6)")
        self._start = None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._start = (e.globalPosition().y(), self.panel.visible_rows)

    def mouseMoveEvent(self, e):
        if self._start is None:
            return
        y0, rows0 = self._start
        step = self.panel.row_height()
        rows = rows0 + round((y0 - e.globalPosition().y()) / step)
        self.panel.set_visible_rows(max(MIN_ROWS, min(MAX_ROWS, rows)))

    def mouseReleaseEvent(self, e):
        if self._start is not None:
            self._start = None
            self.panel.layout_changed.emit()

    def paintEvent(self, e):
        from PySide6.QtGui import QPainter
        p = QPainter(self)
        col = self.palette().mid().color()
        cx, cy = self.width() // 2, self.height() // 2
        for dx in (-10, -5, 0, 5, 10):             # kropki "chwytaka"
            p.fillRect(cx + dx - 1, cy - 1, 2, 2, col)


# ---------------------------------------------------------------------------- cały panel
class FnButtons(QWidget):
    layout_changed = Signal()

    def __init__(self, win, layout=None, visible_rows=MIN_ROWS):
        super().__init__()
        self.win = win
        self.setObjectName("FnButtons")
        self.rows = normalize(layout)
        self.visible_rows = max(MIN_ROWS, min(MAX_ROWS, visible_rows or MIN_ROWS))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 4)
        outer.setSpacing(2)
        self.grip = RowGrip(self)
        outer.addWidget(self.grip)
        self.grid = QGridLayout()
        self.grid.setSpacing(2)
        outer.addLayout(self.grid)
        self.buttons = [[SlotButton(self, r, c) for c in range(COLS)] for r in range(MAX_ROWS)]
        for r in range(MAX_ROWS):
            for c in range(COLS):
                self.grid.addWidget(self.buttons[r][c], r, c)
        for c in range(COLS):
            self.grid.setColumnStretch(c, 1)
        self.refresh()

    # --- wygląd
    def refresh(self):
        for r in range(MAX_ROWS):
            for b in self.buttons[r]:
                b.refresh()
                b.setVisible(r < self.visible_rows)

    def row_height(self):
        return self.buttons[0][0].sizeHint().height() + self.grid.spacing()

    def set_visible_rows(self, n):
        if n != self.visible_rows:
            self.visible_rows = n
            for r in range(MAX_ROWS):
                for b in self.buttons[r]:
                    b.setVisible(r < n)

    def set_layout(self, layout, visible_rows=None):
        self.rows = normalize(layout)
        if visible_rows:
            self.visible_rows = visible_rows
        self.refresh()

    # --- akcje
    def swap(self, a, b):
        (r1, c1), (r2, c2) = a, b
        self.rows[r1][c1], self.rows[r2][c2] = self.rows[r2][c2], self.rows[r1][c1]
        self.buttons[r1][c1].refresh()
        self.buttons[r2][c2].refresh()
        self.layout_changed.emit()

    def slot_clicked(self, btn):
        s = btn.slot
        if s is None:
            self.slot_menu(btn)
        elif isinstance(s, dict):
            self.win.run_custom_command(s)
        elif s in self.win.qactions:
            self.win.qactions[s].trigger()
        else:
            self.win.statusBar().showMessage(f"Brak polecenia {s} – sprawdź Narzędzia → Wtyczki", 5000)

    def set_slot(self, btn, value):
        self.rows[btn.r][btn.c] = value
        btn.refresh()
        self.layout_changed.emit()

    def slot_menu(self, btn):
        s = btn.slot
        m = QMenu(self)
        assign = m.addMenu(QIcon.fromTheme("list-add"), "Przypisz funkcję")
        used = {x for r in self.rows for x in r if isinstance(x, str)}
        for a in actions.ACTIONS:
            act = assign.addAction(QIcon.fromTheme(a.icon or ""), a.label + (f"   ({a.key})" if a.key else ""))
            if a.id in used:
                act.setText(act.text() + "  ✓")
            act.triggered.connect(lambda _=False, aid=a.id: self.set_slot(btn, aid))
        if isinstance(s, dict):
            m.addAction(QIcon.fromTheme("document-edit"), "Edytuj własne polecenie…",
                        lambda: self._edit_custom(btn))
        else:
            m.addAction(QIcon.fromTheme("utilities-terminal"), "Własne polecenie / skrypt…",
                        lambda: self._edit_custom(btn))
        if s is not None:
            m.addSeparator()
            m.addAction(QIcon.fromTheme("edit-clear"), "Wyczyść przycisk", lambda: self.set_slot(btn, None))
        m.addSeparator()
        m.addAction(QIcon.fromTheme("edit-undo"), "Przywróć domyślny układ przycisków", self._reset)
        m.exec(QCursor.pos())

    def _edit_custom(self, btn):
        s = btn.slot
        dlg = CommandDialog(copy.deepcopy(s) if isinstance(s, dict) else None, self)
        if dlg.exec():
            self.set_slot(btn, dlg.value())

    def _reset(self):
        from PySide6.QtWidgets import QMessageBox
        if any(isinstance(x, dict) for r in self.rows for x in r) and QMessageBox.question(
                self, "Domyślny układ", "Przywrócenie domyślnego układu usunie Twoje własne polecenia "
                "z przycisków. Kontynuować?") != QMessageBox.Yes:
            return
        self.rows = default_layout()
        self.refresh()
        self.layout_changed.emit()
