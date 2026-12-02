"""Porównanie plików tekstowych obok siebie (1.5) – kolory jak w Kompare.

Zielony = wiersze dodane (tylko po prawej), czerwony = usunięte (tylko po lewej), niebieski = zmienione
(różne znaki w wierszu mocniej). Wiersze są wyrównane: gdzie po jednej stronie czegoś brak, jest pusty
pasek. F7 / Shift+F7 – następna / poprzednia zmiana. „→” / „←” przenosi bieżącą zmianę na drugą stronę,
„Zapisz” zapisuje zmienione pliki (z kopią .bak).
"""
import difflib
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import (
    QColor, QFontDatabase, QKeySequence, QPainter, QPalette, QShortcut, QTextCharFormat, QTextCursor, QTextFormat,
)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QSizePolicy, QSplitter,
    QTextEdit, QVBoxLayout, QWidget,
)

COLORS = {"insert": QColor(60, 170, 80, 70), "delete": QColor(220, 70, 60, 70), "replace": QColor(70, 120, 230, 70),
          "filler": QColor(128, 128, 128, 28)}
STRONG = {"insert": QColor(60, 170, 80, 120), "delete": QColor(220, 70, 60, 120), "replace": QColor(70, 120, 230, 150)}
MAX_MB = 20


def read_text(path):
    """(linie, kodowanie, czy_kończy_się_nową_linią)."""
    raw = Path(path).read_bytes()
    for enc in ("utf-8", "cp1250"):
        try:
            t = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        enc, t = "latin-1", raw.decode("latin-1")
    t = t.replace("\r\n", "\n")
    lines = t.split("\n") if t else []
    if t.endswith("\n"):
        lines.pop()                                  # ostatni „pusty wiersz” to tylko znak końca linii
    return lines, enc, t.endswith("\n")


def _pair(a, b):
    """Parowanie wierszy w bloku „zmienione”: podobne wiersze obok siebie (DP po podobieństwie > 0,5),
    reszta jako dodane/usunięte. Zwraca listę (i|None, j|None) w kolejności."""
    if len(a) * len(b) > 40000:
        return [(i if i < len(a) else None, i if i < len(b) else None) for i in range(max(len(a), len(b)))]
    sim = [[0.0] * len(b) for _ in a]
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            r = difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() if x or y else 1.0
            sim[i][j] = r if r > 0.5 else 0.0
    n, m = len(a), len(b)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            best[i][j] = max(best[i + 1][j], best[i][j + 1], best[i + 1][j + 1] + sim[i][j] if sim[i][j] else 0.0)
    out, i, j = [], 0, 0
    while i < n or j < m:
        if i < n and j < m and sim[i][j] and best[i][j] == best[i + 1][j + 1] + sim[i][j]:
            out.append((i, j))
            i, j = i + 1, j + 1
        elif i < n and (j == m or best[i][j] == best[i + 1][j]):
            out.append((i, None))
            i += 1
        else:
            out.append((None, j))
            j += 1
    # obok siebie stawiamy też niesparowane sąsiednie wiersze (usunięty + dodany = zmieniony)
    merged = []
    for li, rj in out:
        if merged and li is None and merged[-1][1] is None and merged[-1][0] is not None:
            merged[-1] = (merged[-1][0], rj)
        else:
            merged.append((li, rj))
    return merged


def looks_binary(path):
    try:
        with open(path, "rb") as f:
            return b"\0" in f.read(8192)
    except OSError:
        return False


def align(a, b, ignore_ws=False, ignore_case=False):
    """Wiersze obok siebie: [(nr_lewy|None, nr_prawy|None, rodzaj, nr_bloku)] + lista bloków (opkody)."""
    def norm(x):
        if ignore_ws:
            x = " ".join(x.split())
        return x.lower() if ignore_case else x
    sm = difflib.SequenceMatcher(None, [norm(x) for x in a], [norm(x) for x in b], autojunk=False)
    rows, hunks = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        h = None
        if tag != "equal":
            h = len(hunks)
            hunks.append((tag, i1, i2, j1, j2, len(rows)))
        if tag == "replace":
            for li, rj in _pair(a[i1:i2], b[j1:j2]):
                rows.append((None if li is None else i1 + li, None if rj is None else j1 + rj, tag, h))
            continue
        n = max(i2 - i1, j2 - j1)
        for k in range(n):
            li = i1 + k if i1 + k < i2 else None
            rj = j1 + k if j1 + k < j2 else None
            rows.append((li, rj, tag, h))
    return rows, hunks


class _Gutter(QWidget):
    def __init__(self, ed):
        super().__init__(ed)
        self.ed = ed

    def sizeHint(self):
        return QSize(self.ed.gutter_width(), 0)

    def paintEvent(self, e):
        self.ed.paint_gutter(self, e)


class DiffEdit(QPlainTextEdit):
    """Jedna strona porównania z numerami wierszy (puste paski bez numeru)."""

    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.numbers = []
        self.gutter = _Gutter(self)
        self.blockCountChanged.connect(lambda *_: self.setViewportMargins(self.gutter_width(), 0, 0, 0))
        self.updateRequest.connect(self._upd)

    def gutter_width(self):
        return self.fontMetrics().horizontalAdvance("9") * (len(str(max(1, len(self.numbers)))) + 2) + 6

    def _upd(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cr = self.contentsRect()
        self.gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def paint_gutter(self, w, e):
        p = QPainter(w)
        pal = self.palette()
        p.fillRect(e.rect(), pal.color(QPalette.AlternateBase))
        dim = QColor(pal.color(QPalette.Text))
        dim.setAlpha(130)
        p.setPen(dim)
        block = self.firstVisibleBlock()
        n = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        while block.isValid() and top <= e.rect().bottom():
            if block.isVisible() and bottom >= e.rect().top() and n < len(self.numbers) and self.numbers[n] is not None:
                p.drawText(0, top, w.width() - 4, self.fontMetrics().height(), Qt.AlignRight, str(self.numbers[n] + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            n += 1


class TextCompare(QWidget):
    def __init__(self, win, left, right):
        super().__init__(win, Qt.Window)
        self.win = win
        self.paths = [left, right]
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(1400, 800)
        self.lines, self.encs, self.eol = [], [], []
        for p in self.paths:
            lines, enc, eol = read_text(p)
            self.lines.append(lines)
            self.encs.append(enc)
            self.eol.append(eol)
        self.modified = [False, False]
        self.cur = -1
        self.eds = [DiffEdit(), DiffEdit()]
        self.titles = [QLabel(), QLabel()]
        self.cb_ws = QCheckBox("Ignoruj odstępy")
        self.cb_case = QCheckBox("Ignoruj wielkość liter")
        for cb in (self.cb_ws, self.cb_case):
            cb.toggled.connect(lambda *_: self.rebuild())
        b_prev = QPushButton("◀ Poprzednia")
        b_prev.setToolTip("Shift+F7")
        b_prev.clicked.connect(lambda: self.jump(-1))
        b_next = QPushButton("Następna ▶")
        b_next.setToolTip("F7")
        b_next.clicked.connect(lambda: self.jump(1))
        self.b_to_r = QPushButton("Lewy → prawy")
        self.b_to_r.setToolTip("Zastąp bieżącą zmianę po prawej tym, co jest po lewej (Alt+→)")
        self.b_to_r.clicked.connect(lambda: self.apply(0))
        self.b_to_l = QPushButton("Lewy ← prawy")
        self.b_to_l.setToolTip("Zastąp bieżącą zmianę po lewej tym, co jest po prawej (Alt+←)")
        self.b_to_l.clicked.connect(lambda: self.apply(1))
        self.b_save = QPushButton("Zapisz")
        self.b_save.setShortcut(QKeySequence.Save)
        self.b_save.clicked.connect(self.save)
        self.info = QLabel()
        top = QHBoxLayout()
        for w in (b_prev, b_next, self.b_to_r, self.b_to_l, self.b_save, self.cb_ws, self.cb_case):
            top.addWidget(w)
        top.addStretch(1)
        top.addWidget(self.info)
        split = QSplitter()
        for t, ed in zip(self.titles, self.eds):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            t.setTextInteractionFlags(Qt.TextSelectableByMouse)
            t.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            bl.addWidget(t)
            bl.addWidget(ed, 1)
            split.addWidget(box)
        legend = QLabel("<span style='color:#3caa50'>■</span> dodane &nbsp; <span style='color:#dc463c'>■</span> usunięte"
                        " &nbsp; <span style='color:#4678e6'>■</span> zmienione &nbsp; · F7 / Shift+F7 – następna / "
                        "poprzednia zmiana")
        legend.setStyleSheet("color: gray;")
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(split, 1)
        lay.addWidget(legend)
        a, b = self.eds
        a.verticalScrollBar().valueChanged.connect(b.verticalScrollBar().setValue)
        b.verticalScrollBar().valueChanged.connect(a.verticalScrollBar().setValue)
        a.horizontalScrollBar().valueChanged.connect(b.horizontalScrollBar().setValue)
        b.horizontalScrollBar().valueChanged.connect(a.horizontalScrollBar().setValue)
        for ed in self.eds:
            ed.cursorPositionChanged.connect(lambda ed=ed: self._clicked(ed))
        QShortcut(QKeySequence("F7"), self, lambda: self.jump(1))
        QShortcut(QKeySequence("Shift+F7"), self, lambda: self.jump(-1))
        QShortcut(QKeySequence("Alt+Right"), self, lambda: self.apply(0))
        QShortcut(QKeySequence("Alt+Left"), self, lambda: self.apply(1))
        QShortcut(QKeySequence("Esc"), self, self.close)
        self.rebuild()
        if self.hunks:
            self.jump(1)

    # ------------------------------------------------------------ budowanie widoku
    def rebuild(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.rows, self.hunks = align(self.lines[0], self.lines[1], self.cb_ws.isChecked(), self.cb_case.isChecked())
            for side, ed in enumerate(self.eds):
                nums, text = [], []
                for r in self.rows:
                    n = r[side]
                    nums.append(n)
                    text.append(self.lines[side][n] if n is not None else "")
                ed.numbers = nums
                pos = ed.verticalScrollBar().value()
                ed.blockSignals(True)
                ed.setPlainText("\n".join(text))
                ed.blockSignals(False)
                ed.setViewportMargins(ed.gutter_width(), 0, 0, 0)
                ed.verticalScrollBar().setValue(pos)
            self._paint()
        finally:
            QApplication.restoreOverrideCursor()
        self._titles()

    def _paint(self):
        """Tła wierszy (ExtraSelections) + mocniejsze tło różnych znaków w zmienionych wierszach."""
        for side, ed in enumerate(self.eds):
            sels = []
            doc = ed.document()
            for row, (li, rj, tag, h) in enumerate(self.rows):
                if tag == "equal":
                    continue
                mine = li if side == 0 else rj
                if mine is None:
                    color = COLORS["filler"]
                elif tag == "replace" and li is not None and rj is not None:
                    color = COLORS["replace"]
                else:
                    color = COLORS["delete" if side == 0 else "insert"]
                if h == self.cur and mine is not None:
                    color = QColor(color)
                    color.setAlpha(min(255, color.alpha() + 50))
                s = QTextEdit.ExtraSelection()
                s.format.setBackground(color)
                s.format.setProperty(QTextFormat.FullWidthSelection, True)
                s.cursor = QTextCursor(doc.findBlockByNumber(row))
                sels.append(s)
                if tag == "replace" and li is not None and rj is not None:
                    a, b = self.lines[0][li], self.lines[1][rj]
                    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
                    blk = doc.findBlockByNumber(row)
                    for t2, i1, i2, j1, j2 in sm.get_opcodes():
                        if t2 == "equal":
                            continue
                        x1, x2 = (i1, i2) if side == 0 else (j1, j2)
                        if x1 == x2:
                            continue
                        cs = QTextEdit.ExtraSelection()
                        fmt = QTextCharFormat()
                        fmt.setBackground(STRONG["replace"])
                        cs.format = fmt
                        c = QTextCursor(blk)
                        c.setPosition(blk.position() + x1)
                        c.setPosition(blk.position() + x2, QTextCursor.KeepAnchor)
                        cs.cursor = c
                        sels.append(cs)
            ed.setExtraSelections(sels)

    def _titles(self):
        for i, (t, p) in enumerate(zip(self.titles, self.paths)):
            side = "Lewy" if i == 0 else "Prawy"
            t.setText(f"<b>{side}:</b> {'● ' if self.modified[i] else ''}{Path(p).name} "
                      f"<span style='color:gray'>{p} · {len(self.lines[i])} wierszy · {self.encs[i]}</span>")
        add = sum(1 for li, rj, t, _h in self.rows if t != "equal" and li is None)
        rem = sum(1 for li, rj, t, _h in self.rows if t != "equal" and rj is None)
        chg = sum(1 for li, rj, t, _h in self.rows if t == "replace" and li is not None and rj is not None)
        if not self.hunks:
            self.info.setText("Pliki są takie same" + (" (z pominięciem ustawionych różnic)" if
                                                       self.cb_ws.isChecked() or self.cb_case.isChecked() else ""))
        else:
            pos = f"{self.cur + 1}/{len(self.hunks)}" if self.cur >= 0 else f"{len(self.hunks)}"
            self.info.setText(f"Zmiana {pos} · wierszy dodanych {add}, usuniętych {rem}, zmienionych {chg}")
        mod = any(self.modified)
        self.b_save.setEnabled(mod)
        names = [Path(p).name for p in self.paths]
        self.setWindowTitle(f"{'● ' if mod else ''}Porównanie: {names[0]} ↔ {names[1]} – Rav Commander")

    # ------------------------------------------------------------ nawigacja
    def jump(self, d):
        if not self.hunks:
            return
        self.cur = (self.cur + d) % len(self.hunks) if self.cur >= 0 else (0 if d > 0 else len(self.hunks) - 1)
        self._show_current()

    def _show_current(self):
        row = self.hunks[self.cur][5]
        for ed in self.eds:
            ed.blockSignals(True)
            c = QTextCursor(ed.document().findBlockByNumber(row))
            ed.setTextCursor(c)
            ed.blockSignals(False)
        sb = self.eds[0].verticalScrollBar()
        sb.setValue(max(0, row - 5))
        self._paint()
        self._titles()

    def _clicked(self, ed):
        row = ed.textCursor().blockNumber()
        if 0 <= row < len(self.rows) and self.rows[row][3] is not None and self.rows[row][3] != self.cur:
            self.cur = self.rows[row][3]
            other = self.eds[1] if ed is self.eds[0] else self.eds[0]
            other.blockSignals(True)
            other.setTextCursor(QTextCursor(other.document().findBlockByNumber(row)))
            other.blockSignals(False)
            self._paint()
            self._titles()

    # ------------------------------------------------------------ przenoszenie zmian i zapis
    def apply(self, src):
        """src = 0: lewy → prawy, 1: prawy → lewy (bieżąca zmiana)."""
        if not 0 <= self.cur < len(self.hunks):
            return
        _tag, i1, i2, j1, j2, _row = self.hunks[self.cur]
        a, b = self.lines
        if src == 0:
            b[j1:j2] = a[i1:i2]
            self.modified[1] = True
        else:
            a[i1:i2] = b[j1:j2]
            self.modified[0] = True
        keep = self.cur
        self.rebuild()
        if self.hunks:
            self.cur = min(keep, len(self.hunks) - 1)
            self._show_current()
        else:
            self.cur = -1
            self._titles()

    def save(self):
        for i, p in enumerate(self.paths):
            if not self.modified[i]:
                continue
            try:
                shutil.copy2(p, p + ".bak")
                text = "\n".join(self.lines[i])
                if self.eol[i] and not text.endswith("\n"):
                    text += "\n"
                with open(p, "w", encoding=self.encs[i], newline="") as f:
                    f.write(text)
                self.modified[i] = False
            except (OSError, UnicodeEncodeError) as e:
                QMessageBox.warning(self, "Zapis", f"Nie udało się zapisać {p}:\n{e}")
        self._titles()
        if hasattr(self.win, "refresh_panels"):
            self.win.refresh_panels()

    def closeEvent(self, e):
        if any(self.modified):
            r = QMessageBox.question(self, "Porównanie", "Zapisać zmiany?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                e.ignore()
                return
            if r == QMessageBox.Save:
                self.save()
        super().closeEvent(e)


def open_text_compare(win, left, right):
    for p in (left, right):
        if os.path.getsize(p) > MAX_MB * 1024 * 1024:
            QMessageBox.information(win, "Porównaj pliki tekstowe",
                                    f"{Path(p).name} ma ponad {MAX_MB} MB – to za dużo na porównanie tekstowe. "
                                    "Użyj porównania hex (Ctrl+Shift+F3).")
            return None
    if any(looks_binary(p) for p in (left, right)):
        from .fileops import ask
        if ask(win, "Porównaj pliki tekstowe", "Co najmniej jeden plik wygląda na binarny (nie tekst).\n"
               "Otworzyć porównanie hex zamiast tekstowego?", default_yes=True):
            from .hexview import open_compare
            return open_compare(win, left, right)
    w = TextCompare(win, left, right)
    lst = getattr(win, "_hex_editors", None)
    if lst is None:
        lst = win._hex_editors = []
    lst.append(w)
    w.destroyed.connect(lambda *_: w in lst and lst.remove(w))
    w.show()
    return w
