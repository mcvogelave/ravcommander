"""Podgląd i edytor szesnastkowy (hex) – wersja 1.4.

- `HexView`: widżet, który pokazuje plik dowolnej wielkości (czyta tylko widoczny kawałek),
  kolumny: adres, 16 bajtów szesnastkowo, te same bajty jako tekst.
- Edycja = **nadpisywanie** bajtów (rozmiar pliku się nie zmienia). Zmiany są trzymane w pamięci
  (`edits`: adres -> nowy bajt) i zapisywane dopiero przez „Zapisz”, z kopią zapasową `nazwa.bak`.
- `HexEditor`: osobne okno z paskiem: Zapisz, Cofnij, szukanie tekstu / bajtów hex, Idź do adresu.
- `HexPage`: strona podglądu (F3 i widok „Podgląd” w panelu) z przyciskiem „Edytuj hex”.

Klawisze w widoku: strzałki, PgUp/PgDn, Home/End (wiersz), Ctrl+Home/End (plik), Tab – przejście
między kolumną hex a tekstem, Shift+strzałki – zaznaczanie, Ctrl+C – kopiuje zaznaczone bajty
(z kolumny hex jako „4F 4B”, z kolumny tekstu jako tekst), Ctrl+Z – cofnij.
"""
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QFontMetrics, QIcon, QKeySequence, QPainter, QPalette, QShortcut
from PySide6.QtWidgets import (
    QAbstractScrollArea, QApplication, QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSizePolicy, QSplitter, QTabWidget, QTreeWidget, QTreeWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

ROW = 16                     # bajtów w wierszu
BLOCK = 64 * 1024            # tyle czytamy z pliku naraz
_HEXDIGITS = "0123456789abcdefABCDEF"


def _printable(b):
    return chr(b) if 32 <= b < 127 else (chr(b) if 160 <= b <= 255 else "·")


def parse_hex(text):
    """'4F 4B 0a' albo '4f4b0A' -> bytes. Błąd = ValueError."""
    t = "".join(text.replace("0x", " ").replace(",", " ").split())
    if len(t) % 2:
        raise ValueError("nieparzysta liczba cyfr")
    return bytes.fromhex(t)


class HexData:
    """Plik + zmiany w pamięci. Czyta blokami po 64 KB (ostatnie bloki w małej pamięci podręcznej)."""

    def __init__(self, path):
        self.path = path
        self.size = os.path.getsize(path)
        self._f = open(path, "rb")
        self._blocks = {}
        self.edits = {}              # adres -> bajt
        self.undo = []               # [(adres, stary_bajt_z_edits_albo_None)]

    def close(self):
        try:
            self._f.close()
        except OSError:
            pass

    def _block(self, n):
        b = self._blocks.get(n)
        if b is None:
            self._f.seek(n * BLOCK)
            b = self._f.read(BLOCK)
            if len(self._blocks) > 64:
                self._blocks.clear()
            self._blocks[n] = b
        return b

    def read(self, off, length, edited=True):
        out = bytearray()
        end = min(self.size, off + length)
        pos = off
        while pos < end:
            n, i = divmod(pos, BLOCK)
            b = self._block(n)
            chunk = b[i:i + (end - pos)]
            if not chunk:
                break
            out += chunk
            pos += len(chunk)
        if edited and self.edits:
            for a, v in self.edits.items():
                if off <= a < off + len(out):
                    out[a - off] = v
        return bytes(out)

    def byte(self, off):
        if off in self.edits:
            return self.edits[off]
        r = self.read(off, 1, edited=False)
        return r[0] if r else 0

    def set(self, off, value):
        if not 0 <= off < self.size:
            return
        self.undo.append((off, self.edits.get(off)))
        orig = self.read(off, 1, edited=False)[0]
        if value == orig:
            self.edits.pop(off, None)
        else:
            self.edits[off] = value

    def undo_last(self):
        if not self.undo:
            return None
        off, old = self.undo.pop()
        if old is None:
            self.edits.pop(off, None)
        else:
            self.edits[off] = old
        return off

    @property
    def modified(self):
        return bool(self.edits)

    def save(self, backup=True):
        """Zapisuje zmienione bajty w miejscu. Najpierw (opcjonalnie) kopia `plik.bak`."""
        bak = None
        if backup:
            bak = self.path + ".bak"
            shutil.copy2(self.path, bak)
        with open(self.path, "r+b") as f:
            for a in sorted(self.edits):
                f.seek(a)
                f.write(bytes([self.edits[a]]))
        self.edits.clear()
        self.undo.clear()
        self._blocks.clear()
        self._f.close()
        self._f = open(self.path, "rb")
        return bak

    def find(self, needle, start, backward=False, ignore_case=False, progress=None):
        """Szuka bajtów od `start`. Zwraca adres albo -1. progress(proc) -> False przerywa."""
        if not needle or self.size == 0:
            return -1
        step = 4 * 1024 * 1024
        over = len(needle) - 1
        nd = needle.lower() if ignore_case else needle
        if not backward:
            pos = max(0, start)
            while pos < self.size:
                chunk = self.read(pos, step + over)
                hay = chunk.lower() if ignore_case else chunk
                i = hay.find(nd)
                if i >= 0:
                    return pos + i
                pos += step
                if progress and progress(pos * 100 // self.size) is False:
                    return -2
        else:
            end = min(self.size, start + len(needle) - 1)       # szukamy przed `start`
            while end > 0:
                pos = max(0, end - step)
                chunk = self.read(pos, end - pos)
                hay = chunk.lower() if ignore_case else chunk
                i = hay.rfind(nd)
                if i >= 0:
                    return pos + i
                if pos == 0:
                    break
                end = pos + over
                if progress and progress((self.size - pos) * 100 // self.size) is False:
                    return -2
        return -1


class HexView(QAbstractScrollArea):
    """Widok hex. `editable` włącza nadpisywanie bajtów."""

    cursor_moved = Signal(int)
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = None
        self.editable = False
        self.cursor = 0              # adres bajtu pod kursorem
        self.low = False             # True = kursor na drugiej cyfrze bajtu
        self.in_text = False         # kursor w kolumnie tekstu
        self.anchor = None           # początek zaznaczenia (Shift)
        self.found = None            # (adres, długość) – podświetlenie wyniku szukania
        self.compare = None          # HexData drugiego pliku – porównanie (1.4): różne bajty innym kolorem
        self.marks = []              # 1.5: zakładki [(adres, długość)] – obwódka wokół bajtów
        self.region = None           # 1.5: (adres, długość) – lekko podświetlony obszar (np. bieżący sektor)
        self.addr_base = None        # 1.7: zrzut pamięci – adresy C64/Amigi ($0400…) zamiast przesunięć w pliku
        self.addr_width = 4
        self.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.setFocusPolicy(Qt.StrongFocus)
        self.viewport().setCursor(Qt.IBeamCursor)
        self._metrics()

    # ------------------------------------------------------------ dane
    def load(self, path):
        self.close_file()
        self.data = HexData(path)
        self.cursor, self.low, self.anchor, self.found = 0, False, None, None
        self._update_scroll()
        self.verticalScrollBar().setValue(0)
        self.viewport().update()
        self.cursor_moved.emit(0)

    def close_file(self):
        if self.data is not None:
            self.data.close()
            self.data = None

    # ------------------------------------------------------------ geometria
    def _metrics(self):
        fm = QFontMetrics(self.font())
        self.cw = max(1, fm.horizontalAdvance("0"))
        self.lh = fm.height() + 2
        self.asc = fm.ascent() + 1
        self.x_hex = self.cw * 10
        self.x_txt = self.x_hex + self.cw * (ROW * 3 + 2)
        self.total_w = self.x_txt + self.cw * (ROW + 1)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.FontChange:
            self._metrics()
            self._update_scroll()

    def rows(self):
        if not self.data:
            return 0
        size = max(self.data.size, self.compare.size if self.compare is not None else 0)
        return max(1, (size + ROW - 1) // ROW)

    def visible_rows(self):
        return max(1, self.viewport().height() // self.lh)

    def _update_scroll(self):
        sb = self.verticalScrollBar()
        # pasek przewijania liczy wiersze (int32 wystarczy do 32 GB przy 16 B w wierszu)
        sb.setRange(0, max(0, self.rows() - self.visible_rows()))
        sb.setPageStep(self.visible_rows())
        h = self.horizontalScrollBar()
        h.setRange(0, max(0, self.total_w - self.viewport().width()))
        h.setPageStep(self.viewport().width())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_scroll()

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(self.total_w + 30, 400)

    # ------------------------------------------------------------ rysowanie
    def paintEvent(self, _e):
        p = QPainter(self.viewport())
        pal = self.palette()
        p.fillRect(self.viewport().rect(), pal.color(QPalette.Base))
        if self.data is None:
            return
        p.setFont(self.font())
        dx = -self.horizontalScrollBar().value()
        first = self.verticalScrollBar().value()
        n = self.visible_rows() + 1
        buf = self.data.read(first * ROW, n * ROW)
        obuf = self.compare.read(first * ROW, n * ROW) if self.compare is not None else None
        diff_bg = QColor(220, 60, 60, 110)
        text_c = pal.color(QPalette.Text)
        dim = QColor(text_c)
        dim.setAlpha(120)
        edit_c = QColor("#e0533d")
        sel_bg = pal.color(QPalette.Highlight)
        sel_fg = pal.color(QPalette.HighlightedText)
        found_bg = QColor(230, 180, 40, 120)
        region_bg = QColor(61, 174, 233, 40)
        cur_bg = QColor(sel_bg)
        cur_bg.setAlpha(110)
        sel = self.selection()
        edits = self.data.edits
        mark_c = QColor("#3daee9")
        lo_vis, hi_vis = first * ROW, (first + n) * ROW
        marked = set()
        for mo, ml in self.marks:
            if mo + ml > lo_vis and mo < hi_vis:
                marked.update(range(max(mo, lo_vis), min(mo + ml, hi_vis)))
        # linia oddzielająca tekst od hex
        line = QColor(text_c)
        line.setAlpha(40)
        p.setPen(line)
        p.drawLine(dx + self.x_hex - self.cw // 2, 0, dx + self.x_hex - self.cw // 2, self.viewport().height())
        p.drawLine(dx + self.x_txt - self.cw, 0, dx + self.x_txt - self.cw, self.viewport().height())
        for r in range(n):
            row_off = (first + r) * ROW
            if row_off > self.data.size:
                break
            y = r * self.lh
            p.setPen(dim)
            p.drawText(dx, y + self.asc, self.addr_text(row_off))
            for c in range(ROW):
                off = row_off + c
                i = r * ROW + c
                if i >= len(buf):
                    if off == self.data.size and off == self.cursor:   # kursor za ostatnim bajtem
                        p.fillRect(self._cell(r, c, False, dx), cur_bg)
                    break
                b = buf[i]
                hx, tx = self._cell(r, c, False, dx), self._cell(r, c, True, dx)
                fg = text_c
                if sel and sel[0] <= off < sel[1]:
                    p.fillRect(hx, sel_bg)
                    p.fillRect(tx, sel_bg)
                    fg = sel_fg
                elif self.found and self.found[0] <= off < self.found[0] + self.found[1]:
                    p.fillRect(hx, found_bg)
                    p.fillRect(tx, found_bg)
                elif obuf is not None and (i >= len(obuf) or obuf[i] != b):
                    p.fillRect(hx, diff_bg)
                    p.fillRect(tx, diff_bg)
                elif self.region and self.region[0] <= off < self.region[0] + self.region[1]:
                    p.fillRect(hx.adjusted(0, 0, self.cw, 0) if c % 8 != 7 else hx, region_bg)
                    p.fillRect(tx, region_bg)
                if off == self.cursor:
                    if self.hasFocus() or not sel:
                        if self.in_text:
                            p.fillRect(tx, cur_bg)
                            p.setPen(sel_bg)
                            p.drawRect(hx.adjusted(0, 0, -1, -1))
                        else:
                            half = QRect(hx.x() + (self.cw if self.low else 0), hx.y(), self.cw, hx.height())
                            p.fillRect(half, cur_bg)
                            p.setPen(sel_bg)
                            p.drawRect(tx.adjusted(0, 0, -1, -1))
                if off in marked:
                    p.fillRect(hx.x(), hx.bottom() - 2, hx.width(), 2, mark_c)
                    p.fillRect(tx.x(), tx.bottom() - 2, tx.width(), 2, mark_c)
                if off in edits:
                    if obuf is None:
                        fg = edit_c
                    else:                                   # w porównaniu: zmieniony bajt podkreślony
                        p.fillRect(hx.x(), hx.bottom() - 1, hx.width(), 2, edit_c)
                elif b == 0 and fg is text_c:
                    fg = dim
                p.setPen(fg)
                p.drawText(hx.x(), y + self.asc, f"{b:02X}")
                p.drawText(tx.x(), y + self.asc, _printable(b))

    def addr_text(self, off):
        """Etykieta wiersza/adresu: 8 cyfr przesunięcia albo adres w pamięci komputera ze zrzutu (1.7)."""
        if self.addr_base is None:
            return f"{off:08X}"
        return f"${self.addr_base + off:0{self.addr_width}X}".ljust(8)

    def _cell(self, r, c, text, dx=0):
        y = r * self.lh
        if text:
            return QRect(dx + self.x_txt + c * self.cw, y, self.cw, self.lh)
        x = dx + self.x_hex + c * 3 * self.cw + (self.cw if c >= 8 else 0)
        return QRect(x, y, self.cw * 2, self.lh)

    # ------------------------------------------------------------ kursor i zaznaczenie
    def selection(self):
        if self.anchor is None or self.anchor == self.cursor:
            return None
        a, b = sorted((self.anchor, self.cursor))
        return a, b + 1

    def selected_bytes(self):
        s = self.selection()
        if not s or self.data is None:
            return b""
        return self.data.read(s[0], min(s[1] - s[0], 16 * 1024 * 1024))

    def set_cursor(self, off, select=False, low=False):
        if self.data is None:
            return
        off = max(0, min(off, self.data.size - 1))
        if select:
            if self.anchor is None:
                self.anchor = self.cursor
        else:
            self.anchor = None
        self.cursor, self.low = off, low
        self.ensure_visible(off)
        self.viewport().update()
        self.cursor_moved.emit(off)

    def ensure_visible(self, off):
        sb = self.verticalScrollBar()
        row = off // ROW
        if row < sb.value():
            sb.setValue(row)
        elif row >= sb.value() + self.visible_rows():
            sb.setValue(row - self.visible_rows() + 1)

    def goto(self, off, length=0):
        self.found = (off, length) if length else None
        sb = self.verticalScrollBar()
        row = off // ROW
        if not (sb.value() <= row < sb.value() + self.visible_rows()):
            sb.setValue(max(0, row - self.visible_rows() // 3))
        self.set_cursor(off)

    def _hit(self, pos):
        """Adres i kolumna (tekst?) pod myszą."""
        x = pos.x() + self.horizontalScrollBar().value()
        r = self.verticalScrollBar().value() + pos.y() // self.lh
        if x >= self.x_txt - self.cw // 2:
            c, text, low = (x - self.x_txt) // self.cw, True, False
        else:
            rel = x - self.x_hex
            c = rel // (3 * self.cw) if rel < 8 * 3 * self.cw else (rel - self.cw) // (3 * self.cw)
            within = rel - c * 3 * self.cw - (self.cw if c >= 8 else 0)
            text, low = False, within >= self.cw
        c = max(0, min(ROW - 1, c))
        return r * ROW + c, text, low

    def mousePressEvent(self, e):
        if self.data is None or e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        off, text, low = self._hit(e.position().toPoint())
        self.in_text = text
        self.found = None
        self.set_cursor(off, select=bool(e.modifiers() & Qt.ShiftModifier), low=low and not text)
        if not e.modifiers() & Qt.ShiftModifier:
            self.anchor = off

    def mouseMoveEvent(self, e):
        if self.data is None or not e.buttons() & Qt.LeftButton:
            return
        off, _t, _l = self._hit(e.position().toPoint())
        anchor = self.anchor
        self.set_cursor(off, select=True)
        if anchor is not None:
            self.anchor = anchor

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            f = self.font()
            f.setPointSizeF(max(6, min(40, f.pointSizeF() + (1 if e.angleDelta().y() > 0 else -1))))
            self.setFont(f)
            return
        super().wheelEvent(e)

    def keyPressEvent(self, e):
        if self.data is None:
            return super().keyPressEvent(e)
        k, mods = e.key(), e.modifiers()
        shift = bool(mods & Qt.ShiftModifier)
        ctrl = bool(mods & Qt.ControlModifier)
        moves = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -ROW, Qt.Key_Down: ROW,
                 Qt.Key_PageUp: -ROW * self.visible_rows(), Qt.Key_PageDown: ROW * self.visible_rows()}
        if k in moves:
            self.found = None
            self.set_cursor(self.cursor + moves[k], shift)
            return
        if k == Qt.Key_Home:
            self.set_cursor(0 if ctrl else self.cursor - self.cursor % ROW, shift)
            return
        if k == Qt.Key_End:
            self.set_cursor(self.data.size - 1 if ctrl else self.cursor - self.cursor % ROW + ROW - 1, shift)
            return
        if k in (Qt.Key_Tab, Qt.Key_Backtab):
            self.in_text = not self.in_text
            self.low = False
            self.viewport().update()
            return
        if e.matches(QKeySequence.Copy):
            self.copy()
            return
        if e.matches(QKeySequence.SelectAll):
            self.anchor = 0
            self.set_cursor(self.data.size - 1, True)
            self.anchor = 0
            self.viewport().update()
            return
        if e.matches(QKeySequence.Undo):
            self.undo()
            return
        if e.matches(QKeySequence.Paste) and self.editable:
            self.paste()
            return
        txt = e.text()
        if self.editable and txt and not ctrl and self.data.size:
            if self.in_text:
                try:
                    v = txt.encode("latin-1")[0]
                except (UnicodeEncodeError, IndexError):
                    return
                self.data.set(self.cursor, v)
                self.changed.emit()
                self.set_cursor(self.cursor + 1)
                return
            if txt in _HEXDIGITS:
                d = int(txt, 16)
                old = self.data.byte(self.cursor)
                v = (old & 0xF0) | d if self.low else (d << 4) | (old & 0x0F)
                self.data.set(self.cursor, v)
                self.changed.emit()
                if self.low:
                    if self.cursor + 1 < self.data.size:
                        self.set_cursor(self.cursor + 1)
                    else:
                        self.set_cursor(self.cursor, low=True)
                else:
                    self.set_cursor(self.cursor, low=True)
                return
        super().keyPressEvent(e)

    def undo(self):
        if self.data is None:
            return
        off = self.data.undo_last()
        if off is not None:
            self.set_cursor(off)
            self.changed.emit()

    def copy(self):
        b = self.selected_bytes() or (bytes([self.data.byte(self.cursor)]) if self.data and self.data.size else b"")
        if not b:
            return
        text = b.decode("latin-1") if self.in_text else " ".join(f"{x:02X}" for x in b)
        QApplication.clipboard().setText(text)

    def paste(self):
        """Wkleja (nadpisuje) od kursora: w kolumnie hex tekst „4F 4B …”, w kolumnie tekstu – znaki."""
        t = QApplication.clipboard().text()
        try:
            b = t.encode("latin-1", "replace") if self.in_text else parse_hex(t)
        except ValueError:
            return
        for i, v in enumerate(b[: self.data.size - self.cursor]):
            self.data.set(self.cursor + i, v)
        self.changed.emit()
        self.set_cursor(min(self.data.size - 1, self.cursor + len(b)))

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.viewport().update()

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.viewport().update()


def describe_at(data, off):
    """Opis wartości pod kursorem do paska stanu."""
    if data is None or data.size == 0:
        return "Pusty plik"
    b = data.read(off, 8)
    parts = [f"Adres {off:,} (0x{off:X}) z {data.size:,}".replace(",", " ")]
    if b:
        v = b[0]
        parts.append(f"bajt {v} · 0x{v:02X} · {v:08b}b · ze znakiem {v - 256 if v > 127 else v}")
    if len(b) >= 2:
        parts.append(f"16 bit LE {int.from_bytes(b[:2], 'little')} / BE {int.from_bytes(b[:2], 'big')}")
    if len(b) >= 4:
        parts.append(f"32 bit LE {int.from_bytes(b[:4], 'little')} / BE {int.from_bytes(b[:4], 'big')}")
    return "   ·   ".join(parts)


class SearchBar(QWidget):
    """Szukanie tekstu albo bajtów hex + „Idź do adresu”."""

    def __init__(self, view, status=None):
        super().__init__()
        self.view = view
        self.status = status
        self.mode = QComboBox()
        self.mode.addItems(["Tekst", "Hex"])
        self.mode.setToolTip("Szukaj tekstu (UTF-8 / Latin-1) albo bajtów, np. 4F 4B 00")
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Szukaj… (Enter = dalej, Shift+Enter = wstecz)")
        self.edit.returnPressed.connect(lambda: self.find(
            backward=bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)))
        self.case = QCheckBox("Aa")
        self.case.setToolTip("Rozróżniaj wielkość liter")
        prev = QToolButton(text="▲", toolTip="Poprzedni (Shift+F3)")
        prev.clicked.connect(lambda: self.find(backward=True))
        nxt = QToolButton(text="▼", toolTip="Następny (F3)")
        nxt.clicked.connect(lambda: self.find())
        go = QPushButton("Idź do…")
        go.setToolTip("Przejdź do adresu (Ctrl+G), np. 1024, 0x400 albo $400")
        go.clicked.connect(self.goto)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        for w in (self.mode, self.edit, self.case, prev, nxt, go):
            lay.addWidget(w, 1 if w is self.edit else 0)

    def needle(self):
        t = self.edit.text()
        if not t:
            return b""
        if self.mode.currentIndex() == 1:
            return parse_hex(t)
        try:
            return t.encode("latin-1")
        except UnicodeEncodeError:
            return t.encode("utf-8")

    def _msg(self, t):
        if self.status is not None:
            self.status.setText(t)

    def find(self, backward=False):
        v = self.view
        if v.data is None:
            return
        try:
            needle = self.needle()
        except ValueError as e:
            self._msg(f"Zły zapis hex: {e}")
            return
        if not needle:
            return
        ignore = self.mode.currentIndex() == 0 and not self.case.isChecked()
        start = (v.cursor - 1) if backward else (v.cursor + 1 if v.found else v.cursor)

        def prog(_pct):
            QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            pos = v.data.find(needle, start, backward, ignore, prog)
            if pos < 0 and start > 0 and not backward:          # od początku
                pos = v.data.find(needle, 0, False, ignore, prog)
                if pos >= 0:
                    self._msg("Szukanie zaczęło się od początku pliku")
        finally:
            QApplication.restoreOverrideCursor()
        if pos < 0:
            self._msg(f"Nie znaleziono: {self.edit.text()}")
            return
        v.goto(pos, len(needle))

    def goto(self):
        v = self.view
        if v.data is None:
            return
        t, ok = QInputDialog.getText(self, "Idź do adresu",
                                     "Adres (dziesiętnie, 0x… albo $… szesnastkowo; +/− względem kursora):",
                                     text=f"0x{v.cursor:X}")
        if not ok or not t.strip():
            return
        t = t.strip().replace(" ", "")
        rel = t[0] in "+-"
        sign = -1 if t.startswith("-") else 1
        if rel:
            t = t[1:]
        try:
            n = int(t[1:], 16) if t.startswith("$") else int(t, 0)
        except ValueError:
            self._msg(f"Nie rozumiem adresu: {t}")
            return
        if t.startswith("$") and not rel and v.addr_base is not None:      # 1.7: $D020 = adres w pamięci
            n -= v.addr_base
        v.goto(v.cursor + sign * n if rel else n)


def _open_finder(win, files):
    from .cheatfinder import open_finder
    return open_finder(win, files)


class HexEditor(QWidget):
    """Okno edytora hex (Ctrl+Shift+F4 albo „Edytuj hex” w podglądzie)."""

    def __init__(self, win, path, editable=True, offset=0):
        super().__init__(win, Qt.Window)
        self.win = win
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(900, 620)
        self.view = HexView()
        self.status = QLabel()
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.info = QLabel()
        self.info.setStyleSheet("color: gray;")
        self.search = SearchBar(self.view, self.status)

        self.b_edit = QCheckBox("Edycja")
        self.b_edit.setToolTip("Włącza nadpisywanie bajtów (pisz cyframi 0–9 A–F albo w kolumnie tekstu; Tab przełącza)")
        self.b_edit.toggled.connect(self._edit_toggled)
        self.b_backup = QCheckBox("Kopia .bak")
        self.b_backup.setChecked(True)
        self.b_backup.setToolTip("Przed zapisem zrób kopię pliku obok (nazwa.bak)")
        self.b_save = QPushButton("Zapisz")
        self.b_save.setShortcut(QKeySequence.Save)
        self.b_save.clicked.connect(self.save)
        self.b_undo = QPushButton("Cofnij")
        self.b_undo.clicked.connect(self.view.undo)
        self.b_revert = QPushButton("Odrzuć zmiany")
        self.b_revert.clicked.connect(self.revert)
        top = QHBoxLayout()
        for w in (self.b_edit, self.b_save, self.b_undo, self.b_revert, self.b_backup):
            top.addWidget(w)
        self.b_finder = QPushButton(QIcon.fromTheme("edit-find"), "Szukacz wartości…")
        self.b_finder.setToolTip("Szukanie liczby (np. żyć) w kilku zapisach gry (Ctrl+Shift+W)")
        self.b_finder.clicked.connect(lambda: _open_finder(self.win, [self.path]))
        top.addWidget(self.b_finder)
        top.addStretch(1)
        top.addWidget(self.info)
        # 1.5: po prawej zakładki i disassembler
        from .disasmview import DisasmPanel
        from .hexmarks import MarksPanel
        self.marks = MarksPanel(self.view, self.status)
        self.disasm = DisasmPanel(self.view, self.status)
        self.side = QTabWidget()
        self.side.addTab(self.marks, QIcon.fromTheme("bookmarks"), "Zakładki")
        self.side.addTab(self.disasm, QIcon.fromTheme("code-context"), "Disassembler")
        from .c64gfx import GfxPanel                         # 1.6: sprite’y i znaki C64
        self.gfx = GfxPanel(self.view, self.status)
        self.side.addTab(self.gfx, QIcon.fromTheme("image-x-generic"), "Grafika C64")
        cfg = getattr(win, "config", None)
        if cfg is not None:
            self.side.setCurrentIndex(int(cfg.get("hex_side_tab", 0) or 0) % self.side.count())
            self.side.currentChanged.connect(lambda i: cfg.update(hex_side_tab=i) or cfg.save())
        split = QSplitter()
        split.addWidget(self.view)
        split.addWidget(self.side)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([self.view.sizeHint().width(), 420])
        self.resize(max(self.width(), self.view.sizeHint().width() + 460), self.height())
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.search)
        lay.addWidget(split, 1)
        lay.addWidget(self.status)
        QShortcut(QKeySequence("Ctrl+F"), self, lambda: (self.search.edit.setFocus(), self.search.edit.selectAll()))
        QShortcut(QKeySequence("F3"), self, lambda: self.search.find())
        QShortcut(QKeySequence("Shift+F3"), self, lambda: self.search.find(backward=True))
        QShortcut(QKeySequence("Ctrl+G"), self, self.search.goto)
        QShortcut(QKeySequence("Esc"), self, self.close)
        self.view.cursor_moved.connect(self._moved)
        self.view.changed.connect(self._changed)
        self.path = path
        self.view.load(path)
        self.marks.load(path)
        self.disasm.load(path)
        self.gfx.load(path)
        self.read_only_reason = self._read_only_reason(path)
        self.b_edit.setChecked(editable and not self.read_only_reason)
        self.b_edit.setEnabled(not self.read_only_reason)
        if self.read_only_reason:
            self.b_edit.setToolTip(self.read_only_reason)
        if offset:
            self.view.goto(offset)
        self._changed()
        self._moved(self.view.cursor)
        self.view.setFocus()

    @staticmethod
    def _read_only_reason(path):
        from . import archive
        if archive.inside(path) or str(path).startswith(str(archive.CACHE)):
            return "Plik z archiwum – edycja niemożliwa (skopiuj go najpierw do folderu)."
        if not os.access(path, os.W_OK):
            return "Brak prawa zapisu do tego pliku."
        return ""

    def _edit_toggled(self, on):
        self.view.editable = on
        self._changed()
        if hasattr(self, "gfx"):
            self.gfx.refresh()                   # 1.7: podpowiedź w edytorze sprite’ów

    def _changed(self):
        d = self.view.data
        n = len(d.edits) if d else 0
        name = Path(self.path).name
        self.setWindowTitle(f"{'● ' if n else ''}{name} – edytor hex – Rav Commander")
        self.b_save.setEnabled(n > 0)
        self.b_revert.setEnabled(n > 0)
        self.b_undo.setEnabled(bool(d and d.undo))
        mode = "edycja (nadpisywanie)" if self.view.editable else "tylko podgląd"
        self.info.setText(f"{mode} · zmienionych bajtów: {n}" if n else mode)
        self.view.viewport().update()

    def _moved(self, off):
        self.status.setText(describe_at(self.view.data, off))

    def save(self):
        d = self.view.data
        if not d or not d.modified:
            return
        try:
            bak = d.save(self.b_backup.isChecked())
        except OSError as e:
            QMessageBox.warning(self, "Zapis", f"Nie udało się zapisać pliku:\n{e}")
            return
        self._changed()
        self.status.setText("Zapisano" + (f" (kopia: {Path(bak).name})" if bak else ""))
        if hasattr(self.win, "refresh_panels"):
            self.win.refresh_panels()

    def revert(self):
        d = self.view.data
        if d:
            d.edits.clear()
            d.undo.clear()
            self._changed()

    def closeEvent(self, e):
        d = self.view.data
        if d and d.modified:
            r = QMessageBox.question(self, "Edytor hex", f"Zapisać zmiany w „{Path(self.path).name}”?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                e.ignore()
                return
            if r == QMessageBox.Save:
                self.save()
                if d.modified:
                    e.ignore()
                    return
        self.view.close_file()
        super().closeEvent(e)


class HexPage(QWidget):
    """Strona podglądu hex w PreviewPane (F3 / widok „Podgląd”)."""

    def __init__(self):
        super().__init__()
        self.view = HexView()
        self.view.setFocusPolicy(Qt.ClickFocus)
        self.status = QLabel()
        self.status.setStyleSheet("color: gray;")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.search = SearchBar(self.view, self.status)
        self.b_asm = QToolButton(text="Disasm")
        self.b_asm.setCheckable(True)
        self.b_asm.setToolTip("Disassembler 6502 / 68000 obok bajtów (programy C64 i Amigi)")
        self.b_asm.toggled.connect(self._asm_toggled)
        self.search.layout().addWidget(self.b_asm)
        self.disasm = None
        self.path = None
        self.split = QSplitter()
        self.split.addWidget(self.view)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.search)
        lay.addWidget(self.split, 1)
        lay.addWidget(self.status)
        self.view.cursor_moved.connect(lambda off: self.status.setText(describe_at(self.view.data, off)))

    def _asm_toggled(self, on):
        if on and self.disasm is None:
            from .disasmview import DisasmPanel
            self.disasm = DisasmPanel(self.view, self.status)
            self.split.addWidget(self.disasm)
            if self.path:
                self.disasm.load(self.path)
        if self.disasm is not None:
            self.disasm.setVisible(on)

    def load(self, path):
        self.view.load(path)
        self.path = path
        if self.disasm is not None and self.b_asm.isChecked():
            self.disasm.load(path)

    def clear(self):
        self.view.close_file()


def open_editor(win, path, editable=True, offset=0):
    ed = HexEditor(win, path, editable, offset)
    eds = getattr(win, "_hex_editors", None)
    if eds is None:
        eds = win._hex_editors = []
    eds.append(ed)
    ed.destroyed.connect(lambda *_: ed in eds and eds.remove(ed))
    ed.show()
    return ed


# ============================================================== porównanie dwóch plików (1.4)
def next_diff(a, b, start, backward=False, step=1 << 20):
    """Adres pierwszej różnicy między HexData a i b od `start` (wstecz: przed `start`). -1 = brak."""
    size = max(a.size, b.size)
    if not backward:
        pos = max(0, start)
        while pos < size:
            x, y = a.read(pos, step), b.read(pos, step)
            if x != y:
                n = min(len(x), len(y))
                for i in range(n):
                    if x[i] != y[i]:
                        return pos + i
                return pos + n                       # jeden plik się skończył
            pos += step
            if pos // step % 64 == 0:
                QApplication.processEvents()
        return -1
    end = min(start, size)
    while end > 0:
        pos = max(0, end - step)
        x, y = a.read(pos, end - pos), b.read(pos, end - pos)
        if x != y:
            n = end - pos
            for i in range(n - 1, -1, -1):
                if i >= len(x) or i >= len(y) or x[i] != y[i]:
                    return pos + i
        end = pos
    return -1


def diff_runs(a, b, limit=5000, step=1 << 20):
    """Lista ciągłych różnic [(adres, długość)], najwyżej `limit` (drugi wynik: czy obcięto)."""
    runs = []
    size = max(a.size, b.size)
    pos = 0
    cur = None
    while pos < size:
        x, y = a.read(pos, step), b.read(pos, step)
        if x == y:
            if cur:
                runs.append(tuple(cur))
                cur = None
        else:
            n = max(len(x), len(y))
            for i in range(n):
                d = i >= len(x) or i >= len(y) or x[i] != y[i]
                if d:
                    if cur and cur[0] + cur[1] == pos + i:
                        cur[1] += 1
                    else:
                        if cur:
                            runs.append(tuple(cur))
                            if len(runs) >= limit:
                                return runs, True
                        cur = [pos + i, 1]
        pos += step
        QApplication.processEvents()
    if cur:
        runs.append(tuple(cur))
    return runs[:limit], len(runs) > limit


class HexCompare(QWidget):
    """Dwa pliki obok siebie (Ctrl+Shift+F4 przy dwóch zaznaczonych plikach). Różne bajty są czerwone,
    przewijanie i kursor chodzą razem, F7 / Shift+F7 skacze do następnej / poprzedniej różnicy,
    a lista po prawej pokazuje wszystkie różnice z wartościami (np. liczba żyć w zapisie gry: 3 → 2)."""

    def __init__(self, win, left, right, mem=None):
        super().__init__(win, Qt.Window)
        self.win = win
        self.paths = [left, right]
        self.mem = mem               # 1.7: (Memory lewy, Memory prawy, oryginalne pliki zrzutów) albo None
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(1400, 700)
        self.views = [HexView(), HexView()]
        self.status = QLabel()
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.b_edit = QCheckBox("Edycja")
        self.b_edit.setToolTip("Nadpisywanie bajtów w obu plikach (pisz w tym widoku, w którym jest kursor)")
        self.b_edit.toggled.connect(self._edit_toggled)
        self.b_backup = QCheckBox("Kopia .bak")
        self.b_backup.setChecked(True)
        self.b_save = QPushButton("Zapisz")
        self.b_save.setShortcut(QKeySequence.Save)
        self.b_save.clicked.connect(self.save)
        self.b_prev = QPushButton("◀ Poprzednia różnica")
        self.b_prev.setToolTip("Shift+F7")
        self.b_prev.clicked.connect(lambda: self.jump(backward=True))
        self.b_next = QPushButton("Następna różnica ▶")
        self.b_next.setToolTip("F7")
        self.b_next.clicked.connect(lambda: self.jump())
        self.b_copy = QPushButton("Kopiuj bajty →")
        self.b_copy.setToolTip("Przepisz zaznaczone (albo bieżącą różnicę) z widoku z kursorem do drugiego pliku")
        self.b_copy.clicked.connect(self.copy_bytes)
        self.b_finder = QPushButton("Szukacz wartości…")
        self.b_finder.setToolTip("Szukaj liczby (np. żyć) w obu zapisach: „było 3, jest 2” (Ctrl+Shift+W)")
        self.b_finder.clicked.connect(lambda: _open_finder(self.win, self.paths))
        self.info = QLabel()
        self.info.setStyleSheet("color: gray;")
        top = QHBoxLayout()
        for w in (self.b_prev, self.b_next, self.b_edit, self.b_save, self.b_copy, self.b_backup, self.b_finder):
            top.addWidget(w)
        top.addStretch(1)
        top.addWidget(self.info)

        cols = []
        self.titles = []
        for i, v in enumerate(self.views):
            box = QWidget()
            bl = QVBoxLayout(box)
            bl.setContentsMargins(0, 0, 0, 0)
            t = QLabel()
            t.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.titles.append(t)
            bl.addWidget(t)
            bl.addWidget(v, 1)
            cols.append(box)
        self.list = QTreeWidget()
        self.list.setHeaderLabels(["Adres", "Bajtów", "Lewy", "Prawy"])
        self.list.setRootIsDecorated(False)
        self.list.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.list.setToolTip("Różnice. Kliknij, żeby przejść. Wartości: hex (dziesiętnie)")
        self.list.currentItemChanged.connect(self._list_clicked)
        list_box = QWidget()
        ll = QVBoxLayout(list_box)
        ll.setContentsMargins(0, 0, 0, 0)
        self.list_label = QLabel("Różnice")
        b_ref = QPushButton("Odśwież listę")
        b_ref.clicked.connect(self.refresh_list)
        ll.addWidget(self.list_label)
        ll.addWidget(self.list, 1)
        ll.addWidget(b_ref)
        split = QSplitter()
        for w in (*cols, list_box):
            split.addWidget(w)
        split.setSizes([600, 600, 260])
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(split, 1)
        lay.addWidget(self.status)

        for v, p in zip(self.views, self.paths):
            v.load(p)
            if mem is not None:
                v.addr_base, v.addr_width = mem[0].base, mem[0].width
        a, b = self.views[0].data, self.views[1].data
        self.views[0].compare, self.views[1].compare = b, a
        for v in self.views:
            v._update_scroll()
        self._sync = False
        for i, v in enumerate(self.views):
            o = self.views[1 - i]
            v.verticalScrollBar().valueChanged.connect(lambda val, o=o: self._sync_scroll(o, val))
            v.horizontalScrollBar().valueChanged.connect(o.horizontalScrollBar().setValue)
            v.cursor_moved.connect(lambda off, o=o, v=v: self._sync_cursor(v, o, off))
            v.changed.connect(self._changed)
        self.ro = [HexEditor._read_only_reason(p) for p in self.paths]
        if mem is not None:
            self.ro = ["Pamięć wyciągnięta ze zrzutu – zmień wartość w monitorze emulatora."] * 2
            self.b_finder.clicked.disconnect()
            self.b_finder.clicked.connect(lambda: _open_finder(self.win, list(mem[2])))
        if all(self.ro):
            self.b_edit.setEnabled(False)
            self.b_edit.setToolTip(self.ro[0])
        QShortcut(QKeySequence("F7"), self, lambda: self.jump())
        QShortcut(QKeySequence("Shift+F7"), self, lambda: self.jump(backward=True))
        QShortcut(QKeySequence("Ctrl+G"), self, self._goto)
        QShortcut(QKeySequence("Esc"), self, self.close)
        self._changed()
        self.views[0].setFocus()
        self.refresh_list()
        first = next_diff(a, b, 0)
        if first >= 0:
            self._show(first)

    # ------------------------------------------------------------ synchronizacja
    def _sync_scroll(self, other, val):
        if other.verticalScrollBar().value() != val:
            other.verticalScrollBar().setValue(val)

    def _sync_cursor(self, v, o, off):
        if self._sync:
            return
        self._pos = off
        self._sync = True
        o.cursor, o.in_text = min(off, max(0, o.data.size - 1)), v.in_text
        o.anchor = v.anchor
        o.viewport().update()
        self._sync = False
        self._status(off)

    def _status(self, off):
        a, b = self.views[0].data, self.views[1].data
        x, y = a.read(off, 4), b.read(off, 4)

        def val(d):
            if not d:
                return "—"
            s = f"{d[0]} (0x{d[0]:02X})"
            if len(d) >= 2:
                s += f", 16 bit LE {int.from_bytes(d[:2], 'little')}"
            return s
        where = f"Adres {off} (0x{off:X})"
        if self.mem is not None:
            m = self.mem[0]
            where = f"Adres {m.addr(off)} ({m.base + off})" + (f" – {r}" if (r := region_name(m, off)) else "")
        self.status.setText(f"{where}   ·   lewy: {val(x)}   ·   prawy: {val(y)}"
                            + ("   ·   RÓŻNE" if x[:1] != y[:1] else ""))

    def _show(self, off, length=1):
        self._pos = off
        for v in self.views:
            v.found = None
        self.views[0].goto(off)
        self.views[1].verticalScrollBar().setValue(self.views[0].verticalScrollBar().value())

    def _active(self):
        return self.views[1] if self.views[1].hasFocus() else self.views[0]

    # ------------------------------------------------------------ różnice
    def jump(self, backward=False):
        v = self._active()
        a, b = self.views[0].data, self.views[1].data
        cur = getattr(self, "_pos", v.cursor)
        if not backward:
            # przeskocz bieżący ciąg różnych bajtów
            while cur < max(a.size, b.size) and a.read(cur, 1) != b.read(cur, 1):
                cur += 1
            pos = next_diff(a, b, cur)
        else:
            while cur > 0 and a.read(cur - 1, 1) != b.read(cur - 1, 1):
                cur -= 1
            pos = next_diff(a, b, cur, backward=True)
            while pos > 0 and a.read(pos - 1, 1) != b.read(pos - 1, 1):   # na początek ciągu
                pos -= 1
        if pos < 0:
            self.status.setText("Nie ma więcej różnic w tym kierunku")
            return
        self._show(pos)
        self._status(pos)
        v.setFocus()

    def refresh_list(self):
        a, b = self.views[0].data, self.views[1].data
        self.list.clear()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            runs, cut = diff_runs(a, b)
        finally:
            QApplication.restoreOverrideCursor()
        total = sum(n for _o, n in runs)

        def fmt(d):
            if not d:
                return "—"
            h = " ".join(f"{x:02X}" for x in d[:6]) + (" …" if len(d) > 6 else "")
            return f"{h} ({d[0]})" if len(d) == 1 else h
        for off, n in runs:
            label = self.views[0].addr_text(off).strip()
            it = QTreeWidgetItem([label, str(n), fmt(a.read(off, n)), fmt(b.read(off, n))])
            it.setData(0, Qt.UserRole, off)
            if self.mem is not None:
                m = self.mem[0]
                it.setToolTip(0, f"{m.base + off} dziesiętnie" + (f" – {r}" if (r := region_name(m, off)) else ""))
            else:
                it.setToolTip(0, f"{off} dziesiętnie")
            self.list.addTopLevelItem(it)
        for c in range(4):
            self.list.resizeColumnToContents(c)
        size_note = "" if a.size == b.size else f" · rozmiary różne: {a.size} / {b.size} B"
        if not runs:
            self.list_label.setText("Pliki są identyczne" + size_note)
        else:
            self.list_label.setText(f"Różnic: {len(runs)}{'+' if cut else ''} miejsc, {total} bajtów" + size_note)

    def _list_clicked(self, it, _prev=None):
        if it is not None:
            self._show(it.data(0, Qt.UserRole))

    def _goto(self):
        bar = SearchBar(self._active())
        bar.goto()

    # ------------------------------------------------------------ edycja
    def _edit_toggled(self, on):
        for v, ro in zip(self.views, self.ro):
            v.editable = on and not ro
        self._changed()

    def _changed(self):
        names = [Path(p).name for p in (self.mem[2] if self.mem is not None else self.paths)]
        for i, (t, v) in enumerate(zip(self.titles, self.views)):
            n = len(v.data.edits) if v.data else 0
            side = "Lewy" if i == 0 else "Prawy"
            extra = (self.mem[i].label if self.mem is not None else self.paths[i])
            t.setText(f"<b>{side}:</b> {'● ' if n else ''}{names[i]} "
                      f"<span style='color:gray'>{extra} · {v.data.size if v.data else 0} B</span>")
            t.setToolTip(self.ro[i] or self.paths[i])
        mod = any(v.data and v.data.modified for v in self.views)
        self.b_save.setEnabled(mod)
        self.b_copy.setEnabled(self.b_edit.isChecked())
        self.setWindowTitle(f"{'● ' if mod else ''}Porównanie hex: {names[0]} ↔ {names[1]} – Rav Commander")
        self.info.setText("edycja (nadpisywanie)" if self.b_edit.isChecked() else "tylko podgląd")
        for v in self.views:
            v.viewport().update()

    def copy_bytes(self):
        """Przepisuje zaznaczenie (albo ciąg różnic pod kursorem) z aktywnego widoku do drugiego pliku."""
        src = self._active()
        dst = self.views[1] if src is self.views[0] else self.views[0]
        if not dst.editable:
            self.status.setText("Drugi plik jest tylko do odczytu")
            return
        sel = src.selection()
        if sel:
            start, end = sel
        else:
            a, b = src.data, dst.data
            start = end = src.cursor
            while end < min(a.size, b.size) and a.read(end, 1) != b.read(end, 1):
                end += 1
            if end == start:
                self.status.setText("Kursor nie stoi na różnicy – zaznacz bajty albo przejdź F7")
                return
        data = src.data.read(start, end - start)
        for i, x in enumerate(data[: max(0, dst.data.size - start)]):
            dst.data.set(start + i, x)
        self._changed()
        self.status.setText(f"Przepisano {len(data)} B od 0x{start:X} do pliku {Path(dst.data.path).name} (niezapisane)")

    def save(self):
        saved = []
        for v in self.views:
            if v.data and v.data.modified:
                try:
                    v.data.save(self.b_backup.isChecked())
                    saved.append(Path(v.data.path).name)
                except OSError as e:
                    QMessageBox.warning(self, "Zapis", f"Nie udało się zapisać {v.data.path}:\n{e}")
        self._changed()
        if saved:
            self.status.setText("Zapisano: " + ", ".join(saved))
            self.refresh_list()
            if hasattr(self.win, "refresh_panels"):
                self.win.refresh_panels()

    def closeEvent(self, e):
        if any(v.data and v.data.modified for v in self.views):
            r = QMessageBox.question(self, "Porównanie hex", "Zapisać zmiany?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                e.ignore()
                return
            if r == QMessageBox.Save:
                self.save()
        for v in self.views:
            v.compare = None
            v.close_file()
        super().closeEvent(e)


C64_REGIONS = [(0x0000, 0x00FF, "strona zerowa"), (0x0100, 0x01FF, "stos"), (0x0200, 0x03FF, "bufory i wektory systemu"),
               (0x0400, 0x07E7, "pamięć ekranu (domyślnie)"), (0x07F8, 0x07FF, "wskaźniki sprite’ów"),
               (0x0801, 0x9FFF, "program BASIC / RAM"), (0xA000, 0xBFFF, "RAM pod BASIC ROM"),
               (0xC000, 0xCFFF, "RAM $C000"), (0xD000, 0xD3FF, "VIC-II (pod spodem RAM/znaki)"),
               (0xD400, 0xD7FF, "SID"), (0xD800, 0xDBFF, "pamięć kolorów"), (0xDC00, 0xDDFF, "CIA 1/2"),
               (0xDE00, 0xDFFF, "I/O 1/2"), (0xE000, 0xFFFF, "RAM pod KERNAL ROM")]


def region_name(mem, off):
    """Opis miejsca w pamięci C64 / Amigi dla adresu ze zrzutu (1.7)."""
    a = mem.base + off
    if mem.width == 4:
        for lo, hi, name in C64_REGIONS:
            if lo <= a <= hi:
                return name
        return ""
    if a < 0x400:
        return "wektory 68000"
    return "Chip RAM"


def _dump_ram(path):
    """(Memory, plik z samą pamięcią w ~/.cache) albo None – zrzut VICE/UAE do porównania w hex (1.7)."""
    from . import memdump
    if not memdump.is_dump(path):
        return None
    try:
        with open(path, "rb") as f:
            m = memdump.detect(f.read())
    except OSError:
        return None
    if m is None:
        return None
    import hashlib
    d = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rav-commander" / "zrzuty"
    d.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(os.path.realpath(path).encode()).hexdigest()[:10]
    out = d / f"{Path(path).stem}-{h}.ram"
    out.write_bytes(m.ram)
    olds = sorted(d.glob("*.ram"), key=lambda p: p.stat().st_mtime)
    for p in olds[:-40]:                          # sprzątanie: najwyżej 40 ostatnich
        try:
            p.unlink()
        except OSError:
            pass
    return m, str(out)


def open_compare(win, left, right):
    """Przy dużej różnicy rozmiarów pyta, czy porównywać (próg: config hex_compare_limit_mb, 0 = bez pytania).
    1.7: dwa zrzuty emulatora (VICE .vsf, UAE .uss) porównuje jako pamięć komputera z adresami C64/Amigi."""
    ra, rb = _dump_ram(left), _dump_ram(right)
    if ra and rb and ra[0].width == rb[0].width:
        w = HexCompare(win, ra[1], rb[1], mem=(ra[0], rb[0], (left, right)))
        _keep(win, w)
        w.show()
        return w
    cfg = getattr(win, "config", None)
    limit = float(cfg.get("hex_compare_limit_mb", 1)) if cfg is not None else 1
    if limit > 0:
        from .fileops import ask, human_size
        try:
            sa, sb = os.path.getsize(left), os.path.getsize(right)
        except OSError:
            sa = sb = 0
        if abs(sa - sb) > limit * 1024 * 1024:
            if not ask(win, "Porównaj pliki",
                       f"Pliki różnią się rozmiarem o {human_size(abs(sa - sb))}:\n"
                       f"{Path(left).name} – {human_size(sa)}\n{Path(right).name} – {human_size(sb)}\n\n"
                       "To prawdopodobnie zupełnie inne pliki. Porównać mimo to?", default_yes=False):
                return None
    w = HexCompare(win, left, right)
    _keep(win, w)
    w.show()
    return w


def _keep(win, w):
    eds = getattr(win, "_hex_editors", None)
    if eds is None:
        eds = win._hex_editors = []
    eds.append(w)
    w.destroyed.connect(lambda *_: w in eds and eds.remove(w))
