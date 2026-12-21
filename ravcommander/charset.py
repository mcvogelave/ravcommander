"""Edytor zestawu znaków C64 (wersja 1.8): cały font naraz – 256 znaków po 8×8 (2 KB).

Otwieranie: Narzędzia → Edytor znaków C64 (Ctrl+Alt+C) – z plikiem pod kursorem, gdy wygląda na font;
w edytorze hex na karcie „Grafika C64” przycisk „Cały font…” (2 KB od wyrównanego adresu kursora).

Formaty:
  * .bin / .raw / .chr – same bajty (2048 B = 256 znaków; 4096 B = dwa zestawy: duże litery i małe litery),
  * .prg / .64c       – 2 bajty adresu ładowania + bajty fontu (adres zostaje przy zapisie, można go zmienić),
  * .png              – eksport i import siatki 16×16 znaków (piksel inny niż tło = zapalony bit).
Gdy font siedzi w środku większego pliku (np. gry), „Zapisz” wpisuje 2 KB z powrotem w to samo miejsce –
po potwierdzeniu i z kopią pliku w ~/.cache/rav-commander/kopie-obrazow.

Rysowanie: lewy przycisk = wybrany kolor, prawy = tło. Multicolor: piksele podwójnej szerokości (bity parami
00 tło, 01, 10, 11). Klawisze: strzałki = inny znak, Ctrl+Z cofa, Ctrl+C / Ctrl+V kopiuje znak.
Linia „Test” pisze tekstem w tym foncie (kody ekranowe C64: @=0, A–Z=1–26, spacja=32, cyfry 48–57).
"""
import os
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
    QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from .c64gfx import PALETTE

SET = 2048
SIZES = {1024, 2048, 4096}                 # 1 KB = pół zestawu (128 znaków), też się zdarza


def looks_like_charset(path):
    try:
        n = os.path.getsize(path)
    except OSError:
        return False
    ext = Path(path).suffix.lower()
    return n in SIZES or (n - 2 in SIZES and ext in (".prg", ".64c", ".bin", ""))


def screen_codes(text):
    """Tekst -> kody ekranowe C64 (duże litery / małe litery jak w zestawie 2)."""
    out = []
    for ch in text:
        o = ord(ch)
        if ch == "@":
            out.append(0)
        elif "A" <= ch <= "Z":
            out.append(o - 64)
        elif "a" <= ch <= "z":
            out.append(o - 96)
        elif 32 <= o <= 63:
            out.append(o)
        elif ch == "[":
            out.append(27)
        elif ch == "]":
            out.append(29)
        else:
            out.append(32)
    return out


class _Font:
    def __init__(self, data=b"", load_addr=None):
        self.data = bytearray(data.ljust(SET, b"\0") if len(data) < SET else data)
        self.load_addr = load_addr

    def char(self, bank, n):
        o = bank * SET + n * 8
        return self.data[o:o + 8]

    def set_char(self, bank, n, b):
        o = bank * SET + n * 8
        self.data[o:o + 8] = bytes(b)[:8].ljust(8, b"\0")

    @property
    def banks(self):
        return max(1, len(self.data) // SET)


def _color(i):
    return QColor(*PALETTE[i % 16])


class CharGrid(QWidget):
    """Wszystkie znaki zestawu: 16×16, klik wybiera znak."""
    picked = Signal(int)

    def __init__(self, ed):
        super().__init__()
        self.ed = ed
        self.zoom = 3
        self.setFocusPolicy(Qt.NoFocus)

    def sizeHint(self):
        return QSize(16 * (8 * self.zoom + 2) + 2, 16 * (8 * self.zoom + 2) + 2)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#202020"))
        z = self.zoom
        for n in range(256):
            x, y = 1 + (n % 16) * (8 * z + 2), 1 + (n // 16) * (8 * z + 2)
            img = self.ed.render_char(n)
            p.drawImage(QRect(x, y, 8 * z, 8 * z), img)
            if n == self.ed.cur:
                p.setPen(QColor("#ffcc00"))
                p.drawRect(x - 1, y - 1, 8 * z + 1, 8 * z + 1)
        p.end()

    def mousePressEvent(self, e):
        z = self.zoom
        col, row = int(e.position().x() - 1) // (8 * z + 2), int(e.position().y() - 1) // (8 * z + 2)
        if 0 <= col < 16 and 0 <= row < 16:
            self.picked.emit(row * 16 + col)


class CharPaint(QWidget):
    """Duży podgląd jednego znaku do rysowania myszką."""
    edited = Signal()

    def __init__(self, ed):
        super().__init__()
        self.ed = ed
        self.color = 1
        self._stroke = False
        self.setMinimumSize(200, 200)
        self.setFocusPolicy(Qt.NoFocus)

    def _cell(self):
        return max(4, min(self.width(), self.height()) // 8)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#202020"))
        c = self._cell()
        img = self.ed.render_char(self.ed.cur)
        p.drawImage(QRect(0, 0, 8 * c, 8 * c), img)
        p.setPen(QColor(128, 128, 128, 90))
        step = 2 if self.ed.multicolor else 1
        for i in range(0, 9, step):
            p.drawLine(i * c, 0, i * c, 8 * c)
        for i in range(9):
            p.drawLine(0, i * c, 8 * c, i * c)
        p.end()

    def _paint(self, e):
        c = self._cell()
        x, y = int(e.position().x()) // c, int(e.position().y()) // c
        if not (0 <= x < 8 and 0 <= y < 8):
            return
        value = 0 if e.buttons() & Qt.RightButton else self.color
        if not self._stroke:
            self.ed.push_undo()
            self._stroke = True
        b = bytearray(self.ed.font.char(self.ed.bank, self.ed.cur))
        if self.ed.multicolor:
            sh = 6 - 2 * (x // 2)
            b[y] = (b[y] & ~(3 << sh) & 0xFF) | ((value & 3) << sh)
        else:
            bit = 7 - x
            b[y] = (b[y] | (1 << bit)) if value else (b[y] & ~(1 << bit) & 0xFF)
        if bytes(b) != bytes(self.ed.font.char(self.ed.bank, self.ed.cur)):
            self.ed.font.set_char(self.ed.bank, self.ed.cur, b)
            self.edited.emit()

    def mousePressEvent(self, e):
        self._stroke = False
        self._paint(e)

    def mouseMoveEvent(self, e):
        if e.buttons() & (Qt.LeftButton | Qt.RightButton):
            self._paint(e)

    def mouseReleaseEvent(self, _e):
        self._stroke = False


class CharsetEditor(QDialog):
    def __init__(self, win, path=None, offset=None):
        super().__init__(win, Qt.Window)
        self.win = win
        self.path = None
        self.offset = None                  # font w środku większego pliku: przesunięcie w pliku
        self.kind = "bin"
        self.font = _Font()
        self.bank = 0
        self.cur = 0
        self.multicolor = False
        self.colors_hi = [6, 14]                         # tło, znak (jak po włączeniu C64)
        self.colors_mc = [6, 11, 12, 14]                 # tło, $D022, $D023, kolor znaku
        self.undo = []
        self.clip = None
        self.dirty = False
        self.setWindowTitle("Edytor znaków C64")
        self.resize(900, 640)

        self.grid = CharGrid(self)
        self.grid.picked.connect(self.select)
        self.paint = CharPaint(self)
        self.paint.edited.connect(self._edited)

        top = QHBoxLayout()

        def tb(icon, text, tip, slot):
            b = QToolButton()
            b.setIcon(QIcon.fromTheme(icon))
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text else Qt.ToolButtonIconOnly)
            if QIcon.fromTheme(icon).isNull() and not text:
                b.setText(tip[:1])
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.clicked.connect(slot)
            return b
        top.addWidget(tb("document-new", "Nowy", "Pusty zestaw znaków", self.new))
        top.addWidget(tb("document-open", "Otwórz…", "Font z pliku .bin / .prg / .64c / .png", self.open_dialog))
        top.addWidget(tb("document-save", "Zapisz", "Zapisz w tym samym pliku i formacie (Ctrl+S)", self.save))
        top.addWidget(tb("document-save-as", "Zapisz jako…", "Nowy plik: .bin, .prg (z adresem) albo .png", self.save_as))
        top.addSpacing(10)
        self.bank_box = QComboBox()
        self.bank_box.setToolTip("Plik 4 KB ma dwa zestawy: duże litery z grafiką i małe/duże litery")
        self.bank_box.currentIndexChanged.connect(self._bank)
        top.addWidget(self.bank_box)
        self.mc_box = QCheckBox("Multicolor")
        self.mc_box.setToolTip("Piksele podwójnej szerokości, 4 kolory (tryb wielokolorowy VIC-II)")
        self.mc_box.toggled.connect(self._mc)
        top.addWidget(self.mc_box)
        self.zoom = QSpinBox()
        self.zoom.setRange(1, 5)
        self.zoom.setValue(3)
        self.zoom.setPrefix("× ")
        self.zoom.valueChanged.connect(self._zoom)
        top.addWidget(self.zoom)
        top.addStretch(1)

        tools = QHBoxLayout()
        tools.setSpacing(2)
        self.color_group = QButtonGroup(self)
        self.color_btns = []
        for k in range(4):
            b = QToolButton()
            b.setCheckable(True)
            b.setFixedSize(28, 22)
            b.setToolTip("Kolor do rysowania (PPM: zmień kolor C64)")
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _p, k=k: self._pick_color(k))
            b.clicked.connect(lambda _=False, k=k: setattr(self.paint, "color", k))
            self.color_group.addButton(b, k)
            self.color_btns.append(b)
            tools.addWidget(b)
        tools.addSpacing(6)
        for icon, text, tip, name in (("edit-clear", "⌫", "Wyczyść znak", "clear"),
                                      ("edit-select-invert", "◐", "Negatyw", "invert"),
                                      ("object-flip-horizontal", "↔", "Odbij w poziomie", "flip_h"),
                                      ("object-flip-vertical", "↕", "Odbij w pionie", "flip_v"),
                                      ("object-rotate-right", "↻", "Obróć o 90° (hires)", "rotate"),
                                      ("go-previous", "←", "Przesuń w lewo", "left"),
                                      ("go-next", "→", "Przesuń w prawo", "right"),
                                      ("go-up", "↑", "Przesuń w górę", "up"),
                                      ("go-down", "↓", "Przesuń w dół", "down")):
            b = QToolButton()
            b.setIcon(QIcon.fromTheme(icon))
            if QIcon.fromTheme(icon).isNull():
                b.setText(text)
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, n=name: self.tool(n))
            tools.addWidget(b)
        tools.addStretch(1)

        self.info = QLabel()
        self.info.setStyleSheet("color: gray;")
        self.test = QLineEdit("RAV COMMANDER 1.8")
        self.test.setPlaceholderText("Wpisz tekst, żeby zobaczyć go tym fontem")
        self.test.textChanged.connect(self._test_changed)
        self.test_view = QLabel()
        self.test_view.setMinimumHeight(8 * 3 + 4)

        right = QVBoxLayout()
        right.addLayout(tools)
        right.addWidget(self.paint, 1)
        right.addWidget(self.info)
        mid = QHBoxLayout()
        mid.addWidget(self.grid, 0, Qt.AlignTop)
        mid.addLayout(right, 1)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addLayout(mid, 1)
        test_row = QHBoxLayout()
        test_row.addWidget(QLabel("Test:"))
        test_row.addWidget(self.test, 1)
        lay.addLayout(test_row)
        lay.addWidget(self.test_view)

        for key, fn in (("Ctrl+Z", self.do_undo), ("Ctrl+S", self.save), ("Ctrl+C", self.copy_char),
                        ("Ctrl+V", self.paste_char), ("Left", lambda: self._arrow(-1)),
                        ("Right", lambda: self._arrow(1)), ("Up", lambda: self._arrow(-16)),
                        ("Down", lambda: self._arrow(16))):
            QShortcut(QKeySequence(key), self, fn)

        self._sync_colors()
        self.color_btns[1].setChecked(True)
        self._zoom(self.zoom.value())
        if path:
            self.load(path, offset)
        else:
            self._refresh_banks()
            self._update()

    # ------------------------------------------------------------ pliki
    def new(self):
        if not self._confirm_discard():
            return
        self.path, self.offset, self.kind = None, None, "bin"
        self.font = _Font()
        self.undo.clear()
        self.dirty = False
        self._refresh_banks()
        self._update()

    def open_dialog(self):
        if not self._confirm_discard():
            return
        start = str(Path(self.path).parent) if self.path else (getattr(getattr(self.win, "active", None), "path", "") or str(Path.home()))
        fn, _ = QFileDialog.getOpenFileName(self, "Otwórz zestaw znaków", str(start),
                                            "Fonty C64 (*.bin *.raw *.chr *.prg *.64c *.png);;Wszystkie pliki (*)")
        if fn:
            self.load(fn)

    def load(self, path, offset=None):
        path = str(path)
        try:
            if path.lower().endswith(".png"):
                self.font = _Font(self._from_png(path))
                self.kind = "png"
                self.offset = None
            else:
                with open(path, "rb") as f:
                    data = f.read()
                n = len(data)
                if offset is not None:
                    self.offset, self.kind = offset, "inside"
                    self.font = _Font(data[offset:offset + SET])
                elif n - 2 in SIZES and (path.lower().endswith((".prg", ".64c")) or n not in SIZES):
                    self.kind, self.offset = "prg", None
                    self.font = _Font(data[2:], data[0] | data[1] << 8)
                elif n in SIZES:
                    self.kind, self.offset = "bin", None
                    self.font = _Font(data)
                else:
                    r = QMessageBox.question(
                        self, "Edytor znaków",
                        f"Plik ma {n} B, a font C64 ma 2048 B.\nWczytać pierwsze 2 KB? (Zapis wpisze je z powrotem "
                        "w to samo miejsce.)")
                    if r != QMessageBox.Yes:
                        return
                    self.offset, self.kind = 0, "inside"
                    self.font = _Font(data[:SET])
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Edytor znaków", f"Nie udało się otworzyć:\n{e}")
            return
        self.path = path
        self.undo.clear()
        self.dirty = False
        self.bank = 0
        self._refresh_banks()
        self._update()

    def _from_png(self, path):
        img = QImage(path)
        if img.isNull():
            raise ValueError("nie da się odczytać obrazka")
        w, h = img.width(), img.height()
        cols, rows = w // 8, h // 8
        if cols < 1 or rows < 1:
            raise ValueError("obrazek musi mieć co najmniej 8×8 pikseli")
        k = 1
        if w == 256 and h >= 256 and img.pixel(0, 0) == img.pixel(1, 0):   # eksport ×2 z tego edytora
            k, cols, rows = 2, 16, h // 16
        counts = {}
        step = 1 if w * h <= 300000 else max(1, (w * h) // 300000)
        for y in range(0, h, step):
            for x in range(0, w, step):
                c = img.pixel(x, y)
                counts[c] = counts.get(c, 0) + 1
        own_bg = _color(self.colors_hi[0]).rgb()      # eksport z tego edytora: tło w kolorze tła C64
        bg = own_bg if own_bg in counts and len(counts) <= 4 else max(counts, key=counts.get)
        out = bytearray()
        for n in range(min(512, cols * rows)):
            cx, cy = (n % cols) * 8 * k, (n // cols) * 8 * k
            for y in range(8):
                b = 0
                for x in range(8):
                    if img.pixel(cx + x * k, cy + y * k) != bg:
                        b |= 0x80 >> x
                out.append(b)
        return bytes(out)

    def save(self):
        if not self.path or self.kind == "png":
            self.save_as()
            return
        try:
            if self.kind == "inside":
                r = QMessageBox.question(
                    self, "Zapisz font",
                    f"Wpisać {SET} B fontu w plik {Path(self.path).name} od przesunięcia 0x{self.offset:X}?\n"
                    "Kopia pliku trafi do ~/.cache/rav-commander/kopie-obrazow.")
                if r != QMessageBox.Yes:
                    return
                from .retrowrite import backup
                backup(self.path)
                with open(self.path, "r+b") as f:
                    f.seek(self.offset)
                    f.write(bytes(self.font.data[:SET]))
            elif self.kind == "prg":
                with open(self.path, "wb") as f:
                    a = self.font.load_addr or 0x3000
                    f.write(bytes([a & 0xFF, a >> 8]) + bytes(self.font.data))
            else:
                with open(self.path, "wb") as f:
                    f.write(bytes(self.font.data))
        except OSError as e:
            QMessageBox.warning(self, "Zapisz font", f"Nie udało się zapisać:\n{e}")
            return
        self.dirty = False
        self._update()
        if hasattr(self.win, "refresh_panels"):
            self.win.refresh_panels()

    def save_as(self):
        start = self.path or os.path.join(getattr(getattr(self.win, "active", None), "path", "") or str(Path.home()),
                                          "font.bin")
        fn, flt = QFileDialog.getSaveFileName(self, "Zapisz zestaw znaków", str(Path(start).with_suffix(".bin")),
                                              "Surowe bajty (*.bin);;Program C64 z adresem (*.prg);;Obrazek PNG 16×16 znaków (*.png)")
        if not fn:
            return
        ext = Path(fn).suffix.lower()
        if not ext:
            ext = ".prg" if "prg" in flt else ".png" if "png" in flt.lower() else ".bin"
            fn += ext
        if ext == ".png":
            if not self.export_png(fn):
                QMessageBox.warning(self, "Zapisz", "Nie udało się zapisać obrazka.")
            return
        if ext in (".prg", ".64c"):
            from PySide6.QtWidgets import QInputDialog
            txt, ok = QInputDialog.getText(self, "Adres ładowania", "Adres fontu w pamięci C64 (hex):",
                                           text=f"{self.font.load_addr or 0x3000:04X}")
            if not ok:
                return
            try:
                self.font.load_addr = int(txt.strip().lstrip("$").removeprefix("0x"), 16) & 0xFFFF
            except ValueError:
                QMessageBox.warning(self, "Adres", "To nie jest liczba szesnastkowa.")
                return
            self.kind = "prg"
        else:
            self.kind = "bin"
        self.path, self.offset = fn, None
        self.save()

    def export_png(self, fn, scale=1):
        z = scale
        img = QImage(16 * 8 * z, 16 * 8 * z * self.font.banks, QImage.Format_RGB32)
        qp = QPainter(img)
        for bank in range(self.font.banks):
            for n in range(256):
                qp.drawImage(QRect((n % 16) * 8 * z, bank * 128 * z + (n // 16) * 8 * z, 8 * z, 8 * z),
                             self.render_char(n, bank))
        qp.end()
        return img.save(fn, "PNG")

    def _confirm_discard(self):
        if not self.dirty:
            return True
        r = QMessageBox.question(self, "Edytor znaków", "Font ma niezapisane zmiany. Porzucić je?")
        return r == QMessageBox.Yes

    def closeEvent(self, e):
        if not self._confirm_discard():
            e.ignore()
            return
        super().closeEvent(e)

    # ------------------------------------------------------------ rysowanie
    def render_char(self, n, bank=None):
        b = self.font.char(self.bank if bank is None else bank, n)
        img = QImage(8, 8, QImage.Format_RGB32)
        if self.multicolor:
            cols = [_color(c).rgb() for c in self.colors_mc]
            for y in range(8):
                for p in range(4):
                    c = cols[(b[y] >> (6 - 2 * p)) & 3]
                    img.setPixel(2 * p, y, c)
                    img.setPixel(2 * p + 1, y, c)
        else:
            cols = [_color(c).rgb() for c in self.colors_hi]
            for y in range(8):
                for x in range(8):
                    img.setPixel(x, y, cols[(b[y] >> (7 - x)) & 1])
        return img

    def _arrow(self, d):
        if self.test.hasFocus():                 # w polu „Test” strzałki przesuwają kursor tekstu
            if d == -1:
                self.test.cursorBackward(False)
            elif d == 1:
                self.test.cursorForward(False)
            return
        self.select(self.cur + d)

    def select(self, n):
        self.cur = n % 256
        self._update()

    def push_undo(self):
        self.undo.append(bytes(self.font.data))
        del self.undo[:-200]

    def do_undo(self):
        if self.undo:
            self.font.data = bytearray(self.undo.pop())
            self.dirty = True
            self._update()

    def copy_char(self):
        if self.test.hasFocus():
            self.test.copy()
            return
        self.clip = bytes(self.font.char(self.bank, self.cur))

    def paste_char(self):
        if self.test.hasFocus():
            self.test.paste()
            return
        if self.clip is not None:
            self.push_undo()
            self.font.set_char(self.bank, self.cur, self.clip)
            self._edited()

    def tool(self, name):
        b = list(self.font.char(self.bank, self.cur))
        mc = self.multicolor
        if name == "clear":
            b = [0] * 8
        elif name == "invert":
            b = [x ^ 0xFF for x in b]
        elif name == "flip_v":
            b = b[::-1]
        elif name == "flip_h":
            if mc:
                b = [sum(((x >> (6 - 2 * p)) & 3) << (2 * p) for p in range(4)) for x in b]
            else:
                b = [int(f"{x:08b}"[::-1], 2) for x in b]
        elif name == "rotate":
            b = [sum(((b[7 - x] >> (7 - y)) & 1) << (7 - x) for x in range(8)) for y in range(8)]
        elif name in ("left", "right"):
            k = 2 if mc else 1
            b = [((x << k) | (x >> (8 - k))) & 0xFF if name == "left" else ((x >> k) | (x << (8 - k))) & 0xFF
                 for x in b]
        elif name == "up":
            b = b[1:] + b[:1]
        elif name == "down":
            b = b[-1:] + b[:-1]
        if bytes(b) != bytes(self.font.char(self.bank, self.cur)):
            self.push_undo()
            self.font.set_char(self.bank, self.cur, b)
            self._edited()

    def _edited(self):
        self.dirty = True
        self._update()

    # ------------------------------------------------------------ widok
    def _refresh_banks(self):
        self.bank_box.blockSignals(True)
        self.bank_box.clear()
        names = ["Zestaw 1 (duże litery + grafika)", "Zestaw 2 (małe i duże litery)"]
        for i in range(self.font.banks):
            self.bank_box.addItem(names[i] if self.font.banks == 2 else f"Zestaw {i + 1}")
        self.bank_box.setCurrentIndex(min(self.bank, self.font.banks - 1))
        self.bank_box.setVisible(self.font.banks > 1)
        self.bank_box.blockSignals(False)

    def _bank(self, i):
        self.bank = max(0, i)
        self._update()

    def _mc(self, on):
        self.multicolor = on
        self._sync_colors()
        self._update()

    def _zoom(self, z):
        self.grid.zoom = z
        self.grid.updateGeometry()
        self.grid.setFixedSize(self.grid.sizeHint())
        self.grid.update()

    def _sync_colors(self):
        cols = self.colors_mc if self.multicolor else self.colors_hi
        for k, b in enumerate(self.color_btns):
            b.setVisible(k < len(cols))
            if k < len(cols):
                b.setStyleSheet(f"background: {_color(cols[k]).name()}; border: 1px solid gray;")
        if self.paint.color >= len(cols):
            self.paint.color = len(cols) - 1
            self.color_btns[self.paint.color].setChecked(True)

    def _pick_color(self, k):
        cols = self.colors_mc if self.multicolor else self.colors_hi
        if k >= len(cols):
            return
        m = QMenu(self)
        names = ["czarny", "biały", "czerwony", "błękitny", "fioletowy", "zielony", "niebieski", "żółty",
                 "pomarańczowy", "brązowy", "jasnoczerwony", "ciemnoszary", "szary", "jasnozielony",
                 "jasnoniebieski", "jasnoszary"]
        for i, nm in enumerate(names):
            pix = QImage(16, 16, QImage.Format_RGB32)
            pix.fill(_color(i))
            from PySide6.QtGui import QPixmap
            m.addAction(QIcon(QPixmap.fromImage(pix)), f"{i:2}  {nm}", lambda i=i: (cols.__setitem__(k, i),
                                                                                    self._sync_colors(), self._update()))
        m.exec(self.color_btns[k].mapToGlobal(self.color_btns[k].rect().bottomLeft()))

    def _test_changed(self, _t=None):
        codes = screen_codes(self.test.text()[:60])
        z = 3
        img = QImage(max(1, len(codes)) * 8 * z, 8 * z, QImage.Format_RGB32)
        img.fill(_color(self.colors_mc[0] if self.multicolor else self.colors_hi[0]))
        qp = QPainter(img)
        for i, c in enumerate(codes):
            qp.drawImage(QRect(i * 8 * z, 0, 8 * z, 8 * z), self.render_char(c))
        qp.end()
        from PySide6.QtGui import QPixmap
        self.test_view.setPixmap(QPixmap.fromImage(img))

    def _update(self):
        self.grid.update()
        self.paint.update()
        self._test_changed()
        name = Path(self.path).name if self.path else "nowy font"
        where = {"inside": f" (w pliku od 0x{self.offset or 0:X})", "prg": f" (adres ${self.font.load_addr or 0:04X})"}.get(self.kind, "")
        self.setWindowTitle(f"Edytor znaków C64 – {name}{where}" + (" *" if self.dirty else ""))
        b = self.font.char(self.bank, self.cur)
        self.info.setText(f"Znak {self.cur} (${self.cur:02X}) · bajty: " + " ".join(f"{x:02X}" for x in b)
                          + " · lewy przycisk rysuje, prawy czyści · PPM na kolorze zmienia kolor")


def open_editor(win, path=None, offset=None):
    ed = CharsetEditor(win, path, offset)
    ed.show()
    win._charset_editor = ed
    return ed
