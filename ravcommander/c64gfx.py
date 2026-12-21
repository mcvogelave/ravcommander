"""Grafika C64 w edytorze hex (wersja 1.6): bajty od kursora pokazane jako sprite’y albo znaki.

  * sprite 24×21: 63 bajty (3 bajty na linię), kolejne sprite’y co 64 bajty,
  * znak 8×8: 8 bajtów (1 bajt na linię), kolejne znaki co 8 bajtów,
  * hires: 1 bit = 1 piksel; multicolor: 2 bity = 1 podwójnie szeroki piksel (00 tło, 01, 10, 11 – trzy kolory).

Dla plików .prg liczymy adresy w pamięci C64 z adresu ładowania (pierwsze 2 bajty), więc „Wyrównaj”
ustawia początek na prawdziwy blok sprite’a ($xx00/$xx40/$xx80/$xxC0) albo znaku ($xxx0/$xxx8).
Kliknięcie obrazka przenosi kursor hex na jego pierwszy bajt – tak szuka się grafiki w grach.

1.7: edytor sprite’ów i znaków pod siatką – rysowanie myszką (lewy przycisk = wybrany kolor, prawy = tło),
narzędzia (wyczyść, odbij, negatyw, przesuń), zmiany idą do edytora hex (Zapisz zapisuje plik, Ctrl+Z cofa),
eksport do .png albo surowych bajtów (.bin – 64 bajty sprite’a / 8 bajtów znaku), import .bin.
"""
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMenu, QMessageBox, QScrollArea, QSpinBox,
    QSplitter, QToolButton, QVBoxLayout, QWidget,
)

PALETTE = [
    (0, 0, 0), (255, 255, 255), (104, 55, 43), (112, 164, 178), (111, 61, 134), (88, 141, 67),
    (53, 40, 121), (184, 199, 111), (111, 79, 37), (67, 57, 0), (154, 103, 89), (68, 68, 68),
    (108, 108, 108), (154, 210, 132), (108, 94, 181), (149, 149, 149),
]
# (nazwa, szerokość w bajtach, wysokość, krok, multicolor)
MODES = [
    ("Sprite’y hires (24×21)", 3, 21, 64, False),
    ("Sprite’y multicolor", 3, 21, 64, True),
    ("Znaki hires (8×8)", 1, 8, 8, False),
    ("Znaki multicolor", 1, 8, 8, True),
]
# kolory: tło, 01, 10, 11 (multicolor) / tło, piksel (hires) – numery z palety C64
COLORS_HI = [6, 1]
COLORS_MC = [6, 10, 1, 13]          # listy – kolory można zmienić w edytorze (PPM na kolorze)


def render(data, width_bytes, height, multicolor):
    """Bajty jednego sprite’a/znaku -> QImage w pikselach C64 (multicolor: piksele podwójnej szerokości)."""
    w = width_bytes * 8
    img = QImage(w, height, QImage.Format_RGB32)
    cols = [QColor(*PALETTE[c]).rgb() for c in (COLORS_MC if multicolor else COLORS_HI)]
    for y in range(height):
        for bx in range(width_bytes):
            i = y * width_bytes + bx
            b = data[i] if i < len(data) else 0
            if multicolor:
                for p in range(4):
                    c = cols[(b >> (6 - 2 * p)) & 3]
                    img.setPixel(bx * 8 + 2 * p, y, c)
                    img.setPixel(bx * 8 + 2 * p + 1, y, c)
            else:
                for p in range(8):
                    img.setPixel(bx * 8 + p, y, cols[(b >> (7 - p)) & 1])
    return img


class _Grid(QWidget):
    clicked = Signal(int)

    def __init__(self):
        super().__init__()
        self.items = []            # [(przesunięcie w pliku, etykieta, QImage)]
        self.zoom = 3
        self.cols = 1
        self.cur = None
        self.cell = QSize(10, 10)

    def set_items(self, items, zoom, cur):
        self.items, self.zoom, self.cur = items, zoom, cur
        self._relayout()

    def _relayout(self):
        if self.items:
            iw, ih = self.items[0][2].width() * self.zoom, self.items[0][2].height() * self.zoom
        else:
            iw = ih = 24
        self.cell = QSize(iw + 10, ih + 22)
        avail = max(1, (self.parentWidget().width() if self.parentWidget() else 300) - 4)
        self.cols = max(1, avail // self.cell.width())
        rows = (len(self.items) + self.cols - 1) // self.cols
        self.setFixedSize(self.cols * self.cell.width(), max(1, rows) * self.cell.height())
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#202020"))
        p.setPen(QColor("#d0d0d0"))
        for k, (off, label, img) in enumerate(self.items):
            r, c = divmod(k, self.cols)
            x, y = c * self.cell.width() + 5, r * self.cell.height() + 4
            target = QRect(x, y, img.width() * self.zoom, img.height() * self.zoom)
            p.drawImage(target, img)
            if off == self.cur:
                p.drawRect(target.adjusted(-2, -2, 1, 1))
            p.drawText(QRect(x - 4, target.bottom() + 2, self.cell.width(), 16), Qt.AlignLeft, label)
        p.end()

    def mousePressEvent(self, e):
        c = int(e.position().x()) // self.cell.width()
        r = int(e.position().y()) // self.cell.height()
        k = r * self.cols + c
        if c < self.cols and 0 <= k < len(self.items):
            self.clicked.emit(self.items[k][0])


class SpriteEditor(QWidget):
    """Powiększony jeden sprite / znak do rysowania myszką (1.7). Piksele zapisuje w HexData przez view."""
    edited = Signal()

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.off = None
        self.wb, self.h, self.mc = 3, 21, False
        self.color = 1               # numer koloru do rysowania: hires 0/1, multicolor 0–3
        self._last = None
        self.setMinimumSize(200, 150)
        self.setMouseTracking(False)

    def set_target(self, off, wb, h, mc):
        self.off, self.wb, self.h, self.mc = off, wb, h, mc
        self.update()

    def _bytes(self):
        if self.off is None or not self.view.data:
            return b""
        return self.view.data.read(self.off, self.wb * self.h)

    def _geom(self):
        pw = self.wb * 8 // (2 if self.mc else 1)            # piksele logiczne w linii
        cw = (2 if self.mc else 1)
        z = max(2, min((self.width() - 4) // (self.wb * 8), (self.height() - 4) // self.h))
        return pw, cw, z

    def pixel(self, data, x, y):
        i = y * self.wb + (x * (2 if self.mc else 1)) // 8
        b = data[i] if i < len(data) else 0
        if self.mc:
            return (b >> (6 - 2 * (x % 4))) & 3
        return (b >> (7 - x % 8)) & 1

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#202020"))
        data = self._bytes()
        if not data:
            p.setPen(QColor("gray"))
            p.drawText(self.rect(), Qt.AlignCenter, "Kliknij sprite albo znak powyżej")
            return
        pw, cw, z = self._geom()
        cols = [QColor(*PALETTE[c]) for c in (COLORS_MC if self.mc else COLORS_HI)]
        for y in range(self.h):
            for x in range(pw):
                p.fillRect(2 + x * cw * z, 2 + y * z, cw * z, z, cols[self.pixel(data, x, y)])
        p.setPen(QColor(255, 255, 255, 40))
        for x in range(pw + 1):
            p.drawLine(2 + x * cw * z, 2, 2 + x * cw * z, 2 + self.h * z)
        for y in range(self.h + 1):
            p.drawLine(2, 2 + y * z, 2 + pw * cw * z, 2 + y * z)
        p.setPen(QColor(255, 255, 255, 90))
        for x in range(0, self.wb * 8 + 1, 8):               # granice bajtów
            p.drawLine(2 + x * z, 2, 2 + x * z, 2 + self.h * z)
        p.end()

    def _at(self, pos):
        pw, cw, z = self._geom()
        x = int(pos.x() - 2) // (cw * z)
        y = int(pos.y() - 2) // z
        return (x, y) if 0 <= x < pw and 0 <= y < self.h else None

    def mousePressEvent(self, e):
        self._last = None
        self._paint_at(e)

    def mouseMoveEvent(self, e):
        if e.buttons() & (Qt.LeftButton | Qt.RightButton):
            self._paint_at(e)

    def _paint_at(self, e):
        at = self._at(e.position())
        if at is None or at == self._last or self.off is None:
            return
        self._last = at
        if not self.view.editable:
            self.edited.emit()                   # panel pokaże podpowiedź „włącz edycję”
            return
        value = 0 if e.buttons() & Qt.RightButton else self.color
        self.set_pixel(*at, value)

    def set_pixel(self, x, y, value):
        i = y * self.wb + (x * (2 if self.mc else 1)) // 8
        old = self.view.data.byte(self.off + i)
        if self.mc:
            sh = 6 - 2 * (x % 4)
            new = (old & ~(3 << sh) & 0xFF) | ((value & 3) << sh)
        else:
            sh = 7 - x % 8
            new = (old & ~(1 << sh) & 0xFF) | ((value & 1) << sh)
        if new != old:
            self.view.data.set(self.off + i, new)
            self.view.changed.emit()
            self.update()

    def write_all(self, data):
        """Zapis całego obrazka naraz (narzędzia, import). Tylko różniące się bajty."""
        if self.off is None or not self.view.editable:
            self.edited.emit()
            return
        for i, v in enumerate(data[:self.wb * self.h]):
            if self.view.data.byte(self.off + i) != v:
                self.view.data.set(self.off + i, v)
        self.view.changed.emit()
        self.update()

    # ------------------------------------------------------------ narzędzia (na całych bajtach)
    def tool(self, name):
        data = bytearray(self._bytes())
        if not data:
            return
        wb, h = self.wb, self.h
        rows = [data[y * wb:(y + 1) * wb] for y in range(h)]
        if name == "clear":
            rows = [bytearray(wb) for _ in rows]
        elif name == "invert":
            rows = [bytearray(b ^ 0xFF for b in r) for r in rows]
        elif name == "flip_v":
            rows = rows[::-1]
        elif name == "flip_h":
            def rev(r):
                v = int.from_bytes(bytes(r), "big")
                n = wb * 8
                if self.mc:                                  # pary bitów zostają razem
                    out = 0
                    for k in range(n // 2):
                        out = (out << 2) | ((v >> (2 * k)) & 3)
                else:
                    out = int(format(v, f"0{n}b")[::-1], 2)
                return bytearray(out.to_bytes(wb, "big"))
            rows = [rev(r) for r in rows]
        elif name in ("left", "right"):
            n = wb * 8
            step = 2 if self.mc else 1
            mask = (1 << n) - 1

            def shift(r):
                v = int.from_bytes(bytes(r), "big")
                v = ((v << step) | (v >> (n - step))) & mask if name == "left" else \
                    ((v >> step) | (v << (n - step))) & mask
                return bytearray(v.to_bytes(wb, "big"))
            rows = [shift(r) for r in rows]
        elif name == "up":
            rows = rows[1:] + rows[:1]
        elif name == "down":
            rows = rows[-1:] + rows[:-1]
        self.write_all(b"".join(bytes(r) for r in rows))

    def image(self):
        """QImage w pikselach ekranu C64 (multicolor = podwójna szerokość)."""
        return render(self._bytes(), self.wb, self.h, self.mc)


class GfxPanel(QWidget):
    """Karta „Grafika C64” w edytorze hex."""

    def __init__(self, view, status=None):
        super().__init__()
        self.view, self.status = view, status
        self.path = None
        self.load_addr = None
        self.mode = QComboBox()
        for m in MODES:
            self.mode.addItem(m[0])
        self.count = QSpinBox()
        self.count.setRange(1, 256)
        self.count.setValue(32)
        self.count.setPrefix("ile: ")
        self.zoom = QSpinBox()
        self.zoom.setRange(1, 8)
        self.zoom.setValue(3)
        self.zoom.setPrefix("× ")
        self.align = QCheckBox("Wyrównaj")
        self.align.setChecked(True)
        self.align.setToolTip("Zaczynaj od pełnego bloku: sprite co 64 bajty, znak co 8 (dla .prg według adresu w pamięci)")
        for w in (self.mode, self.count, self.zoom, self.align):
            (w.currentIndexChanged if isinstance(w, QComboBox) else
             w.valueChanged if isinstance(w, QSpinBox) else w.toggled).connect(self.refresh)
        self.grid = _Grid()
        self.grid.clicked.connect(self._clicked)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.grid)
        self.scroll.setWidgetResizable(False)
        self.scroll.setStyleSheet("QScrollArea { background: #202020; }")
        self.hint = QLabel()
        self.hint.setStyleSheet("color: gray;")
        self.hint.setWordWrap(True)
        top = QHBoxLayout()
        top.addWidget(self.mode, 1)
        top.addWidget(self.count)
        top.addWidget(self.zoom)
        top.addWidget(self.align)
        # 1.7: edytor wybranego sprite’a / znaku
        self.sel = None
        self.editor = SpriteEditor(view)
        self.editor.edited.connect(self._edit_hint)
        ed_box = QWidget()
        ev = QVBoxLayout(ed_box)
        ev.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.setSpacing(2)
        self.color_group = QButtonGroup(self)
        self.color_btns = []
        for k in range(4):
            b = QToolButton()
            b.setCheckable(True)
            b.setFixedSize(26, 22)
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _p, k=k: self._pick_color(k))
            b.clicked.connect(lambda _=False, k=k: setattr(self.editor, "color", k))
            self.color_group.addButton(b, k)
            self.color_btns.append(b)
            bar.addWidget(b)
        bar.addSpacing(6)
        for icon, text, tip, name in (("edit-clear", "⌫", "Wyczyść", "clear"),
                                      ("object-flip-horizontal", "↔", "Odbij w poziomie", "flip_h"),
                                      ("object-flip-vertical", "↕", "Odbij w pionie", "flip_v"),
                                      ("edit-select-invert", "◐", "Negatyw (odwróć bity)", "invert"),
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
            b.clicked.connect(lambda _=False, n=name: self.editor.tool(n))
            bar.addWidget(b)
        bar.addStretch(1)
        b_exp = QToolButton()
        b_exp.setText("Zapisz do pliku…")
        b_exp.setToolTip("Ten sprite/znak jako obrazek .png albo surowe bajty .bin")
        b_exp.clicked.connect(self.export)
        b_imp = QToolButton()
        b_imp.setText("Wczytaj .bin…")
        b_imp.setToolTip("Wstaw bajty z pliku .bin (np. sprite z innego programu) w miejsce tego sprite’a")
        b_imp.clicked.connect(self.import_bin)
        b_font = QToolButton()
        b_font.setText("Cały font…")
        b_font.setToolTip("1.8: edytor całego zestawu znaków (2 KB od tego znaku) – zapis wraca w to samo miejsce pliku")
        b_font.clicked.connect(self.open_charset)
        bar.addWidget(b_imp)
        bar.addWidget(b_exp)
        bar.addWidget(b_font)
        ev.addLayout(bar)
        ev.addWidget(self.editor, 1)
        self.ed_info = QLabel()
        self.ed_info.setStyleSheet("color: gray;")
        self.ed_info.setWordWrap(True)
        ev.addWidget(self.ed_info)
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.scroll)
        split.addWidget(ed_box)
        split.setSizes([220, 300])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.addLayout(top)
        lay.addWidget(split, 1)
        lay.addWidget(self.hint)
        self._sync_colors()
        self._timer = QTimer(self, singleShot=True, interval=120)
        self._timer.timeout.connect(self.refresh)
        view.cursor_moved.connect(lambda _o: self.isVisible() and self._timer.start())
        view.changed.connect(lambda *_: self.isVisible() and self._timer.start())

    def load(self, path):
        self.path = path
        self.load_addr = None
        if str(path).lower().endswith(".prg"):
            d = self.view.data.read(0, 2) if self.view.data else b""
            if len(d) == 2:
                self.load_addr = d[0] | d[1] << 8
        self.refresh()

    def _addr(self, off):
        """Adres w pamięci C64 (dla .prg) albo None."""
        return self.load_addr + off - 2 if self.load_addr is not None and off >= 2 else None

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.grid._relayout()

    def refresh(self, *_):
        d = self.view.data
        if not d or not self.isVisible():
            return
        name, wb, h, step, mc = MODES[self.mode.currentIndex()]
        start = self.view.cursor
        if self.align.isChecked():
            if self.load_addr is not None and start < 2:      # kursor na adresie ładowania – pierwszy pełny blok
                start = 2 + (-self.load_addr) % step
            a = self._addr(start)
            start -= (a % step) if a is not None else (start % step)
            if self.load_addr is not None and start < 2:
                start += step
        n = self.count.value()
        data = d.read(start, step * n)
        items = []
        for k in range(n):
            chunk = data[k * step:k * step + wb * h]
            if not chunk:
                break
            off = start + k * step
            a = self._addr(off)
            label = f"${a:04X}" if a is not None else f"0x{off:X}"
            if step == 64 and a is not None and a < 0x4000 * 4:
                label += f" ({(a % 0x4000) // 64})"        # numer bloku sprite’a w banku VIC
            items.append((off, label, render(chunk, wb, h, mc)))
        cur = start if self.view.cursor == start else None
        if self.sel is None or not (start <= self.sel < start + step * n):
            self.sel = start                         # edytor pokazuje kliknięty obrazek albo pierwszy od kursora
        self.grid.set_items(items, self.zoom.value(), self.sel)
        self._sync_colors()
        self.editor.set_target(self.sel, wb, h, mc)
        a = self._addr(self.sel)
        self.ed_info.setText(f"Edytor: {'adres $%04X' % a if a is not None else 'przesunięcie 0x%X' % self.sel}. "
                             + ("Lewy przycisk = wybrany kolor, prawy = tło. PPM na kolorze zmienia kolor C64. "
                                if self.view.editable else "Włącz „Edycja” u góry okna, żeby rysować. ")
                             + "Zapisz plik przyciskiem Zapisz (Ctrl+Z cofa).")
        where = f"adres ${self._addr(start):04X}" if self._addr(start) is not None else f"przesunięcie 0x{start:X}"
        self.hint.setText(f"Od kursora: {where}. Kliknij obrazek, żeby przejść do jego bajtów."
                          + (" Numer w nawiasie = blok sprite’a (wartość dla $07F8–$07FF)." if step == 64 and
                             self.load_addr is not None else ""))

    def open_charset(self):
        if not self.path:
            return
        if self.view.data is not None and self.view.data.modified:
            QMessageBox.information(self, "Cały font", "Najpierw zapisz zmiany w edytorze hex.")
            return
        from . import charset
        off = self.sel if self.sel is not None else self.view.cursor
        a = self._addr(off)
        off -= (a % 8) if a is not None else (off % 8)
        charset.open_editor(self.window(), self.path, max(0, off))

    def _clicked(self, off):
        self.sel = off
        self.view.goto(off)
        if self.status is not None:
            self.status.setText(f"Kursor na 0x{off:X}")

    # ------------------------------------------------------------ 1.7: edytor
    def _mode(self):
        return MODES[self.mode.currentIndex()]

    def _sync_colors(self):
        mc = self._mode()[4]
        cols = COLORS_MC if mc else COLORS_HI
        names = ["tło", "kolor 01", "kolor 10", "kolor 11"] if mc else ["tło", "piksel"]
        for k, b in enumerate(self.color_btns):
            b.setVisible(k < len(cols))
            if k < len(cols):
                pm = QPixmap(18, 14)
                pm.fill(QColor(*PALETTE[cols[k]]))
                b.setIcon(QIcon(pm))
                b.setToolTip(f"{names[k]} (C64: {cols[k]}) – PPM zmienia kolor")
        if self.editor.color >= len(cols):
            self.editor.color = len(cols) - 1
        self.color_btns[self.editor.color].setChecked(True)

    def _pick_color(self, k):
        mc = self._mode()[4]
        cols = COLORS_MC if mc else COLORS_HI
        if k >= len(cols):
            return
        m = QMenu(self)
        for c, rgb in enumerate(PALETTE):
            pm = QPixmap(16, 12)
            pm.fill(QColor(*rgb))
            a = m.addAction(QIcon(pm), str(c))
            a.triggered.connect(lambda _=False, c=c: (cols.__setitem__(k, c), self.refresh(), self.editor.update()))
        m.exec(self.color_btns[k].mapToGlobal(self.color_btns[k].rect().bottomLeft()))

    def _edit_hint(self):
        if not self.view.editable and self.status is not None:
            self.status.setText("Rysowanie: najpierw włącz „Edycja” u góry okna edytora hex.")

    def export(self):
        if self.sel is None or not self.view.data:
            return
        name, wb, h, step, mc = self._mode()
        base = Path(self.path or "grafika").stem
        a = self._addr(self.sel)
        suggestion = str(Path(self.path or ".").with_name(f"{base}-{('%04X' % a) if a is not None else '0x%X' % self.sel}"))
        f, flt = QFileDialog.getSaveFileName(self, "Zapisz sprite/znak", suggestion + ".png",
                                             "Obrazek PNG (*.png);;Surowe bajty (*.bin)")
        if not f:
            return
        try:
            if f.lower().endswith(".bin") or "bin" in flt and not f.lower().endswith(".png"):
                data = self.view.data.read(self.sel, step if step == 64 else wb * h)
                if step == 64 and len(data) < 64:
                    data += bytes(64 - len(data))
                Path(f).write_bytes(data)
            else:
                img = self.editor.image()
                big = img.scaled(img.width() * 4, img.height() * 4)      # od razu powiększony (×4, bez wygładzania)
                if not big.save(f):
                    raise OSError("nie udało się zapisać obrazka")
        except OSError as e:
            QMessageBox.warning(self, "Zapisz", str(e))
            return
        if self.status is not None:
            self.status.setText(f"Zapisano {Path(f).name}")

    def import_bin(self):
        if self.sel is None:
            return
        f, _ = QFileDialog.getOpenFileName(self, "Wczytaj bajty sprite’a/znaku", str(Path(self.path or ".").parent),
                                           "Surowe bajty (*.bin *.spr *.raw);;Wszystkie pliki (*)")
        if not f:
            return
        name, wb, h, step, mc = self._mode()
        try:
            data = Path(f).read_bytes()[:wb * h]
        except OSError as e:
            QMessageBox.warning(self, "Wczytaj", str(e))
            return
        self.editor.write_all(data)
