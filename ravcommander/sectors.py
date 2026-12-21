"""Widok sektorów dyskietki (1.5): .d64/.d71/.d81 (ścieżka/sektor) i .adf (bloki 512 B).

Po lewej mapa dysku: jeden kwadracik = jeden sektor (wiersz = ścieżka C64 albo cylinder+głowica Amigi).
Kolory: wolny, zajęty, katalog, BAM / blok główny / mapa bitowa, bootblock. Po prawej bajty sektora
w widoku hex (edycja nadpisuje bajty w obrazie, zapis z kopią .bak). Lista plików pod mapą: wybrany
plik podświetla swoje sektory, a „Łańcuch ▶” idzie za łącznikiem do następnego sektora (C64: bajty 0–1,
Amiga OFS: następny blok danych).
Od 1.6: mapa odświeża się po zapisie, a przy blokach Amigi widać, czy suma kontrolna jest poprawna
(przycisk „Popraw sumy kontrolne” przelicza wszystkie po ręcznej edycji).
"""
import os
import struct
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPalette, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QScrollArea, QSplitter, QToolButton, QVBoxLayout, QWidget,
)

from . import retro

EXTS = (".d64", ".d71", ".d81", ".adf")

# rodzaje sektorów: (opis, kolor)
KINDS = {
    "free": ("wolny", "#3a3f44"),
    "used": ("zajęty (plik)", "#2e86c1"),
    "used?": ("zajęty, bez pliku", "#8e44ad"),
    "dir": ("katalog", "#27ae60"),
    "sys": ("BAM / root / mapa bitowa", "#e67e22"),
    "boot": ("bootblock", "#c0392b"),
    "lost": ("wolny wg BAM, ale używany", "#f1c40f"),
}


def supported(path):
    return str(path).lower().endswith(EXTS)


class DiskMap:
    """Geometria i zawartość obrazu. sectors[i] = (wiersz, kolumna, przesunięcie, rozmiar)."""

    def __init__(self, path):
        self.path = path
        self.size = os.path.getsize(path)
        self.ext = Path(path).suffix.lower()[1:]
        self.ffs = False
        self.sectors = []
        self.kind = {}          # indeks -> rodzaj
        self.owner = {}         # indeks -> nazwa pliku
        self.files = []         # [(nazwa, [indeksy])]
        self.rows = []          # podpisy wierszy
        self.cols = 0
        self.bitmap_pages = set()   # 1.6: bloki mapy bitowej Amigi (suma kontrolna w bajtach 0–3)
        self.headers = set()        # 1.6: bloki nagłówków (root, katalogi, pliki, listy) – suma w bajtach 20–23
        self.info = ""
        self.error = ""
        with open(path, "rb") as f:
            self.data = f.read()
        if self.ext == "adf":
            self._adf()
        else:
            self._cbm()

    # ------------------------------------------------------------ C64
    def _cbm(self):
        sizes = {"d64": retro._D64_SIZES, "d71": retro._D71_SIZES, "d81": retro._D81_SIZES}[self.ext]
        if self.size not in sizes:
            raise retro.ImageError(f"Nietypowy rozmiar obrazu {self.ext.upper()}: {self.size} B")
        tracks = sizes[self.size]
        c = self.cbm = retro._Cbm(self.data, self.ext)
        self.ts = {}
        for t in range(1, tracks + 1):
            for s in range(c.spt(t)):
                i = len(self.sectors)
                self.ts[(t, s)] = i
                self.sectors.append((t - 1, s, self._cbm_off(t, s), 256))
            self.rows.append(str(t))
        self.cols = max(c.spt(t) for t in range(1, tracks + 1))
        # BAM
        for (t, s), i in self.ts.items():
            self.kind[i] = "free" if self._cbm_free(t, s) else "used?"
        if self.ext == "d81":
            sys_ts = [(40, 0), (40, 1), (40, 2)]
        else:
            sys_ts = [(18, 0)] + ([(53, 0)] if self.ext == "d71" else [])
        for ts in sys_ts:
            if ts in self.ts:
                self.kind[self.ts[ts]] = "sys"
        try:
            self._cbm_walk(c.dir_ts, "(katalog)", "dir")
            for name, _kind, (t, s), _blocks in c.files():
                if t:
                    self.files.append((name, self._cbm_walk((t, s), name, "used")))
            hdr = c.sector(*(40, 0) if self.ext == "d81" else (18, 0))
            name_off = 4 if self.ext == "d81" else 0x90
            disk = retro._clean(retro._petscii(hdr[name_off:name_off + 16]))
            free = sum(1 for i, k in self.kind.items() if k == "free")
            self.info = f"Dyskietka C64 „{disk}”, {tracks} ścieżek, {len(self.sectors)} sektorów, wolnych {free}"
        except (retro.ImageError, IndexError) as e:
            self.error = f"Katalog uszkodzony: {e}"

    def _cbm_off(self, t, s):
        return self.cbm.offset(t, s)

    def _cbm_free(self, t, s):
        d = self.data
        try:
            if self.ext == "d81":
                o = self.cbm.offset(40, 1 if t <= 40 else 2) + 0x10 + 6 * ((t - 1) % 40)
                return bool(d[o + 1 + s // 8] & (1 << (s % 8)))
            if self.ext == "d71" and t > 35:
                o = self.cbm.offset(53, 0) + 3 * (t - 36)
                return bool(d[o + s // 8] & (1 << (s % 8)))
            if t > 35:
                return False
            o = self.cbm.offset(18, 0) + 4 * t
            return bool(d[o + 1 + s // 8] & (1 << (s % 8)))
        except (retro.ImageError, IndexError):
            return False

    def _cbm_walk(self, ts, name, kind):
        out, seen = [], set()
        t, s = ts
        while t and (t, s) in self.ts and (t, s) not in seen and len(seen) < 5000:
            seen.add((t, s))
            i = self.ts[(t, s)]
            out.append(i)
            if self.kind.get(i) == "free":
                self.kind[i] = "lost"
            elif self.kind.get(i) != "sys":
                self.kind[i] = kind
            self.owner[i] = name
            o = self.sectors[i][2]
            t, s = self.data[o], self.data[o + 1]
        return out

    def cbm_link(self, i):
        """(ścieżka, sektor) następnego sektora z bajtów 0–1 albo None."""
        o = self.sectors[i][2]
        t, s = self.data[o], self.data[o + 1]
        return self.ts.get((t, s))

    # ------------------------------------------------------------ Amiga
    def _adf(self):
        nblocks = self.size // 512
        spt = 22 if nblocks >= 3520 else 11
        self.cols = spt
        for n in range(nblocks):
            row, s = divmod(n, spt)
            self.sectors.append((row, s, n * 512, 512))
            self.kind[n] = "used?"
        for row in range((nblocks + spt - 1) // spt):
            cyl, head = divmod(row, 2)
            self.rows.append(f"{cyl}.{head}")
        self.kind[0] = self.kind[1] = "boot"
        try:
            import io
            fs = self.fs = retro._AmigaFS(io.BytesIO(self.data), 0, nblocks)
        except retro.ImageError as e:
            self.error = f"{e} (np. dyskietka z grą bez systemu plików – bloki są pokazane bez opisu)"
            self.info = f"Dyskietka Amigi, {nblocks} bloków"
            return
        self.kind[fs.root] = "sys"
        self.owner[fs.root] = "(blok główny)"
        self.headers.add(fs.root)
        self.ffs = fs.ffs
        try:
            bm = self._adf_bitmap()
            for n in range(2, nblocks):
                if n not in bm:
                    continue
                if bm[n]:
                    self.kind[n] = "free"
        except (retro.ImageError, struct.error, IndexError) as e:
            self.error = f"Mapa bitowa uszkodzona: {e}"
        try:
            for path, is_dir, _size, _mt, blk in fs.walk():
                if is_dir:
                    self._mark(blk, path + "/", "dir")
                    self.headers.add(blk)
                else:
                    self.files.append((path, [self._mark(b, path, "used") for b in self._adf_blocks(blk)]))
        except (retro.ImageError, struct.error) as e:
            self.error = f"Katalog uszkodzony: {e}"
        root = fs.block(fs.root)
        name = fs.name(root)
        free = sum(1 for k in self.kind.values() if k == "free")
        self.info = (f"Dyskietka Amigi „{name}”, {'FFS' if fs.ffs else 'OFS'}, {nblocks} bloków"
                     f" ({'HD' if spt == 22 else 'DD'}), wolnych {free}, blok główny {fs.root}")

    def _mark(self, n, name, kind):
        if 0 <= n < len(self.sectors):
            if self.kind.get(n) == "free":
                self.kind[n] = "lost"
            elif self.kind.get(n) not in ("sys", "boot"):
                self.kind[n] = kind
            self.owner[n] = name
        return n

    def _adf_bitmap(self):
        fs = self.fs
        L = fs._l
        root = fs.block(fs.root)
        pages = [L(root, 512 - 196 + 4 * i) for i in range(25)]
        ext, guard = L(root, 512 - 96), 0
        while ext and guard < 100:
            e = fs.block(ext)
            self._mark(ext, "(mapa bitowa)", "sys")
            pages += [L(e, 4 * i) for i in range(127)]
            ext, guard = L(e, 508), guard + 1
        out = {}
        n = 2
        for p in [p for p in pages if p]:
            self._mark(p, "(mapa bitowa)", "sys")
            self.bitmap_pages.add(p)
            b = fs.block(p)
            for w in range(1, 128):
                v = L(b, 4 * w)
                for bit in range(32):
                    if n >= fs.n:
                        return out
                    out[n] = bool(v >> bit & 1)
                    n += 1
        return out

    def _adf_blocks(self, hdr):
        fs = self.fs
        L = fs._l
        out = [hdr]
        self.headers.add(hdr)
        blk, guard = fs.block(hdr), 0
        while blk is not None and guard < 10000:
            for i in range(min(L(blk, 8), fs.ht)):
                out.append(L(blk, 24 + 4 * (fs.ht - 1 - i)))
            ext = L(blk, 512 - 8)
            if ext:
                out.append(ext)
                self.headers.add(ext)
                blk = fs.block(ext)
            else:
                blk = None
            guard += 1
        return [b for b in out if 0 <= b < len(self.sectors)]

    def adf_describe(self, n):
        """Krótki opis bloku Amigi z jego nagłówka."""
        if n < 2:
            return "bootblock"
        o = n * 512
        b = self.data[o:o + 512]
        if len(b) < 512:
            return ""
        t = struct.unpack_from(">I", b, 0)[0]
        st = struct.unpack_from(">i", b, 508)[0]
        if t == 2:
            return {1: "blok główny (root)", 2: "nagłówek katalogu", -3: "nagłówek pliku"}.get(st, "nagłówek")
        if t == 16:
            return "lista bloków pliku (rozszerzenie)"
        if t == 8:
            nxt = struct.unpack_from(">I", b, 16)[0]
            return f"dane pliku OFS, nr {struct.unpack_from('>I', b, 8)[0]}, następny blok {nxt or '—'}"
        return ""

    def adf_link(self, n):
        """Następny blok danych OFS (bajty 16–19 w bloku typu 8) albo None."""
        o = n * 512
        b = self.data[o:o + 24]
        if len(b) == 24 and struct.unpack_from(">I", b, 0)[0] == 8:
            nxt = struct.unpack_from(">I", b, 16)[0]
            return nxt if 0 < nxt < len(self.sectors) else None
        return None

    # ------------------------------------------------------------ sumy kontrolne Amigi (1.6)
    def checksum_at(self, n, read):
        """Suma kontrolna bloku Amigi: (adres sumy w obrazie, zapisana, poprawna) albo None, gdy blok
        jej nie ma (np. dane FFS). read(adres, ile) czyta bajty obrazu RAZEM z niezapisanymi zmianami."""
        if self.ext != "adf" or not hasattr(self, "fs"):
            return None
        if n in (0, 1):
            boot = read(0, 1024)
            if len(boot) < 1024 or boot[:3] != b"DOS" or not any(boot[12:]):
                return None            # bez kodu startowego dyskietka nie jest startowa – suma nieistotna
                                       # (poprawienie jej kazałoby Amidze uruchomić same zera)
            total = 0
            for i in range(256):
                v = 0 if i == 1 else struct.unpack_from(">I", boot, 4 * i)[0]
                total += v
                if total > 0xFFFFFFFF:                       # dodawanie z przeniesieniem (jak ADDX w 68000)
                    total = (total & 0xFFFFFFFF) + 1
            return 4, struct.unpack_from(">I", boot, 4)[0], ~total & 0xFFFFFFFF
        b = read(n * 512, 512)
        if len(b) < 512:
            return None
        if n in self.bitmap_pages:
            field = 0
        elif n in self.headers or (not self.ffs and struct.unpack_from(">I", b, 0)[0] == 8):
            field = 20
        else:
            return None
        total = sum(struct.unpack_from(">I", b, o)[0] for o in range(0, 512, 4) if o != field)
        return n * 512 + field, struct.unpack_from(">I", b, field)[0], -total & 0xFFFFFFFF

    def checksum_blocks(self):
        """Bloki, które mają sumę kontrolną (bootblock liczony raz, jako blok 0)."""
        if self.ext != "adf" or not hasattr(self, "fs"):
            return []
        out = [0] + sorted(self.bitmap_pages | self.headers)
        if not self.ffs:
            out += [i for i, k in self.kind.items() if k in ("used", "lost") and i not in self.headers]
        return sorted(set(out))

    # ------------------------------------------------------------ wspólne
    def index_at(self, off):
        """Indeks sektora zawierającego bajt `off` obrazu."""
        if self.ext == "adf":
            return off // 512 if off // 512 < len(self.sectors) else None
        lo, hi = 0, len(self.sectors) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            so, sz = self.sectors[mid][2], self.sectors[mid][3]
            if off < so:
                hi = mid - 1
            elif off >= so + sz:
                lo = mid + 1
            else:
                return mid
        return None

    def label(self, i):
        r, s, o, _n = self.sectors[i]
        if self.ext == "adf":
            cyl, head = divmod(r, 2)
            return f"Blok {i} (cylinder {cyl}, głowica {head}, sektor {s}) · 0x{o:X}"
        return f"Ścieżka {r + 1}, sektor {s} · 0x{o:X}"

    def link(self, i):
        return self.adf_link(i) if self.ext == "adf" else self.cbm_link(i)

    def describe(self, i):
        parts = [self.label(i), KINDS[self.kind.get(i, "used?")][0]]
        if i in self.owner:
            parts.append(self.owner[i])
        if self.ext == "adf":
            d = self.adf_describe(i)
            if d:
                parts.append(d)
        else:
            nxt = self.link(i)
            o = self.sectors[i][2]
            if nxt is not None:
                parts.append(f"następny {self.data[o]}/{self.data[o + 1]}")
            elif self.data[o] == 0 and i in self.owner:
                parts.append(f"ostatni sektor, użyte bajty do {self.data[o + 1]}")
        return "  ·  ".join(parts)


class SectorMapWidget(QWidget):
    """Mapa sektorów: kliknięcie wybiera sektor."""

    clicked = Signal(int)

    def __init__(self, dm):
        super().__init__()
        self.dm = dm
        self.cell = 13
        self.left = 34
        self.current = None
        self.highlight = set()
        self.by_pos = {(r, s): i for i, (r, s, _o, _n) in enumerate(dm.sectors)}
        self.setMouseTracking(True)
        self.setMinimumSize(self.sizeHint())

    def sizeHint(self):
        return QSize(self.left + self.dm.cols * self.cell + 4, len(self.dm.rows) * self.cell + 4)

    def _rect(self, r, s):
        return QRect(self.left + s * self.cell, r * self.cell, self.cell - 1, self.cell - 1)

    def paintEvent(self, _e):
        p = QPainter(self)
        pal = self.palette()
        p.fillRect(self.rect(), pal.color(QPalette.Base))
        f = p.font()
        f.setPointSizeF(max(6.0, f.pointSizeF() * 0.75))
        p.setFont(f)
        dim = QColor(pal.color(QPalette.Text))
        dim.setAlpha(140)
        step = 1 if self.cell >= 12 and len(self.dm.rows) <= 90 else 2
        for r, lab in enumerate(self.dm.rows):
            if r % step == 0:
                p.setPen(dim)
                p.drawText(QRect(0, r * self.cell - 1, self.left - 4, self.cell + 2), Qt.AlignRight | Qt.AlignVCenter, lab)
        colors = {k: QColor(c) for k, (_d, c) in KINDS.items()}
        hl = QColor("#ffffff")
        for i, (r, s, _o, _n) in enumerate(self.dm.sectors):
            rc = self._rect(r, s)
            p.fillRect(rc, colors[self.dm.kind.get(i, "used?")])
            if i in self.highlight:
                p.setPen(hl)
                p.drawRect(rc.adjusted(1, 1, -2, -2))
        if self.current is not None:
            r, s, _o, _n = self.dm.sectors[self.current]
            p.setPen(QColor("#ff4040"))
            p.drawRect(self._rect(r, s).adjusted(-1, -1, 0, 0))
            p.drawRect(self._rect(r, s))

    def _at(self, pos):
        if pos.x() < self.left:
            return None
        return self.by_pos.get((pos.y() // self.cell, (pos.x() - self.left) // self.cell))

    def mousePressEvent(self, e):
        i = self._at(e.position().toPoint())
        if i is not None:
            self.clicked.emit(i)

    def mouseMoveEvent(self, e):
        i = self._at(e.position().toPoint())
        self.setToolTip(self.dm.describe(i) if i is not None else "")
        if i is not None and e.buttons() & Qt.LeftButton:
            self.clicked.emit(i)

    def set_current(self, i):
        self.current = i
        self.update()


class SectorWindow(QWidget):
    def __init__(self, win, path):
        super().__init__(win, Qt.Window)
        self.win = win
        self.path = path
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.dm = DiskMap(path)
        from .hexview import HexEditor, HexView
        self.view = HexView()
        self.view.load(path)
        self.map = SectorMapWidget(self.dm)
        self.map.clicked.connect(self.show_sector)
        scroll = QScrollArea()
        scroll.setWidget(self.map)
        scroll.setWidgetResizable(False)
        scroll.setMinimumWidth(self.map.sizeHint().width() + 24)
        legend = QLabel("   ".join(f"<span style='color:{c}'>■</span> {d}" for d, c in KINDS.values()))
        legend.setWordWrap(True)
        self.files = QListWidget()
        self.files.setToolTip("Wybierz plik – jego sektory zostaną obrysowane na mapie")
        for name, idx in self.dm.files:
            it = QListWidgetItem(f"{name}  ({len(idx)})")
            it.setData(Qt.UserRole, idx)
            self.files.addItem(it)
        self.files.currentItemChanged.connect(self._file_chosen)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(scroll, 3)
        ll.addWidget(legend)
        ll.addWidget(QLabel("Pliki:"))
        ll.addWidget(self.files, 2)

        self.where = QLabel()
        self.where.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.where.setWordWrap(True)
        b_prev = QToolButton(text="◀")
        b_prev.setToolTip("Poprzedni sektor (PgUp w mapie: Alt+←)")
        b_prev.clicked.connect(lambda: self.step(-1))
        b_next = QToolButton(text="▶")
        b_next.setToolTip("Następny sektor (Alt+→)")
        b_next.clicked.connect(lambda: self.step(1))
        b_link = QPushButton("Łańcuch ▶")
        b_link.setToolTip("Idź za łącznikiem do następnego sektora pliku (Alt+L)")
        b_link.clicked.connect(self.follow)
        b_go = QPushButton("Idź do…")
        b_go.setToolTip("Ścieżka/sektor (np. 18/1) albo numer bloku (Ctrl+G)")
        b_go.clicked.connect(self.goto)
        self.b_edit = QCheckBox("Edycja")
        self.b_edit.setToolTip("Nadpisywanie bajtów w obrazie (zapis Ctrl+S, z kopią .bak)")
        self.b_edit.toggled.connect(self._edit_toggled)
        self.b_save = QPushButton("Zapisz")
        self.b_save.setShortcut(QKeySequence.Save)
        self.b_save.clicked.connect(self.save)
        self.b_sums = QPushButton("Popraw sumy kontrolne")
        self.b_sums.setToolTip("Przelicza sumy kontrolne bloków Amigi (bootblock, root, katalogi, pliki, mapa bitowa)"
                               " po ręcznej edycji. Zmiany trzeba potem zapisać (Ctrl+S).")
        self.b_sums.clicked.connect(self.fix_sums)
        self.b_sums.setVisible(self.dm.ext == "adf")
        ro = HexEditor._read_only_reason(path)
        if ro:
            self.b_edit.setEnabled(False)
            self.b_edit.setToolTip(ro)
            self.b_sums.setEnabled(False)
        nav = QHBoxLayout()
        for w in (b_prev, b_next, b_link, b_go, self.b_edit, self.b_sums, self.b_save):
            nav.addWidget(w)
        nav.addStretch(1)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addLayout(nav)
        rl.addWidget(self.where)
        rl.addWidget(self.view, 1)
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        top = self.top = QLabel(self.dm.info + (f"<br><span style='color:#e0533d'>{self.dm.error}</span>" if self.dm.error else ""))
        top.setWordWrap(True)
        self.status = QLabel()
        self.status.setStyleSheet("color: gray;")
        lay = QVBoxLayout(self)
        lay.addWidget(top)
        lay.addWidget(split, 1)
        lay.addWidget(self.status)
        self.view.cursor_moved.connect(self._cursor)
        self.view.changed.connect(self._changed)
        QShortcut(QKeySequence("Alt+Left"), self, lambda: self.step(-1))
        QShortcut(QKeySequence("Alt+Right"), self, lambda: self.step(1))
        QShortcut(QKeySequence("Alt+L"), self, self.follow)
        QShortcut(QKeySequence("Ctrl+G"), self, self.goto)
        QShortcut(QKeySequence("Esc"), self, self.close)
        self.resize(min(1500, self.map.sizeHint().width() + 820), 760)
        self._changed()
        self.current = None
        first = self.dm.ts.get(self.dm.cbm.dir_ts) if self.dm.ext != "adf" else getattr(getattr(self.dm, "fs", None), "root", 0)
        self.show_sector(first or 0)

    def _msg(self, t):
        self.status.setText(t)

    # ------------------------------------------------------------ 1.6: sumy kontrolne i odświeżanie mapy
    def _read(self, off, n):
        d = self.view.data
        return d.read(off, n) if d else self.dm.data[off:off + n]

    def _describe(self, i):
        text = self.dm.describe(i)
        cs = self.dm.checksum_at(i, self._read)
        if cs:
            _a, stored, good = cs
            text += ("  ·  suma kontrolna OK" if stored == good else
                     f"  ·  <span style='color:#e0533d'>suma kontrolna ZŁA (jest 0x{stored:08X}, powinno być "
                     f"0x{good:08X})</span>")
        return text

    def fix_sums(self):
        d = self.view.data
        if not d:
            return
        fixed = 0
        for n in self.dm.checksum_blocks():
            cs = self.dm.checksum_at(n, self._read)
            if cs and cs[1] != cs[2]:
                for k, byte in enumerate(struct.pack(">I", cs[2])):
                    d.set(cs[0] + k, byte)
                fixed += 1
        self.view.viewport().update()
        self._changed()
        if self.current is not None:
            self.where.setText(self._describe(self.current))
        self._msg(f"Poprawione sumy kontrolne: {fixed}. Zapisz zmiany (Ctrl+S)." if fixed
                  else "Wszystkie sumy kontrolne są poprawne.")

    def reload_map(self):
        """Po zapisie: czyta obraz od nowa (mapa, lista plików, opis) i zostaje na tym samym sektorze."""
        try:
            dm = DiskMap(self.path)
        except (OSError, retro.ImageError) as e:
            self._msg(f"Nie udało się odświeżyć mapy: {e}")
            return
        self.dm = dm
        self.map.dm = dm
        self.map.by_pos = {(r, s): i for i, (r, s, _o, _n) in enumerate(dm.sectors)}
        self.map.highlight = set()
        self.files.blockSignals(True)
        self.files.clear()
        for name, idx in dm.files:
            it = QListWidgetItem(f"{name}  ({len(idx)})")
            it.setData(Qt.UserRole, idx)
            self.files.addItem(it)
        self.files.blockSignals(False)
        self.top.setText(dm.info + (f"<br><span style='color:#e0533d'>{dm.error}</span>" if dm.error else ""))
        self.map.update()
        if self.current is not None:
            self.show_sector(self.current)

    def show_sector(self, i):
        if i is None or not 0 <= i < len(self.dm.sectors):
            return
        self.current = i
        _r, _s, off, n = self.dm.sectors[i]
        self.map.set_current(i)
        self.where.setText(self._describe(i))
        self.view.region = (off, n)
        sb = self.view.verticalScrollBar()
        sb.setValue(off // 16)
        if not off <= self.view.cursor < off + n:
            self.view.cursor = off
            self.view.anchor = None
        self.view.viewport().update()

    def _cursor(self, off):
        i = self.dm.index_at(off)
        if i is not None and i != self.current:
            self.current = i
            _r, _s, so, n = self.dm.sectors[i]
            self.view.region = (so, n)
            self.map.set_current(i)
            self.where.setText(self._describe(i))
        self._msg(f"Bajt {off - self.dm.sectors[i][2] if i is not None else 0} w sektorze · adres w obrazie 0x{off:X}")

    def step(self, d):
        if self.current is not None:
            self.show_sector(max(0, min(len(self.dm.sectors) - 1, self.current + d)))

    def follow(self):
        if self.current is None:
            return
        nxt = self.dm.link(self.current)
        if nxt is None:
            self._msg("Ten sektor nie wskazuje następnego (koniec łańcucha albo to nie jest sektor danych)")
            return
        self.show_sector(nxt)

    def goto(self):
        hint = "ścieżka/sektor, np. 18/1" if self.dm.ext != "adf" else "numer bloku, np. 880"
        t, ok = QInputDialog.getText(self, "Idź do sektora", f"Sektor ({hint}):")
        if not ok or not t.strip():
            return
        t = t.strip()
        try:
            if "/" in t or "," in t:
                a, b = t.replace(",", "/").split("/")[:2]
                i = self.dm.ts.get((int(a), int(b))) if self.dm.ext != "adf" else int(a) * 2 * self.dm.cols + int(b)
            else:
                i = int(t, 0)
        except (ValueError, AttributeError):
            i = None
        if i is None:
            self._msg(f"Nie ma takiego sektora: {t}")
            return
        self.show_sector(i)

    def _file_chosen(self, it, _prev=None):
        if it is None:
            self.map.highlight = set()
        else:
            idx = it.data(Qt.UserRole)
            self.map.highlight = set(idx)
            if idx:
                self.show_sector(idx[0])
        self.map.update()

    def _edit_toggled(self, on):
        self.view.editable = on
        self._changed()

    def _changed(self):
        d = self.view.data
        n = len(d.edits) if d else 0
        self.b_save.setEnabled(n > 0)
        self.setWindowTitle(f"{'● ' if n else ''}{Path(self.path).name} – sektory – Rav Commander")

    def save(self):
        d = self.view.data
        if not d or not d.modified:
            return
        try:
            bak = d.save(True)
        except OSError as e:
            QMessageBox.warning(self, "Zapis", f"Nie udało się zapisać:\n{e}")
            return
        self._changed()
        self.reload_map()
        self._msg(f"Zapisano (kopia: {Path(bak).name}). Mapa odświeżona.")
        if hasattr(self.win, "refresh_panels"):
            self.win.refresh_panels()

    def closeEvent(self, e):
        d = self.view.data
        if d and d.modified:
            r = QMessageBox.question(self, "Sektory", f"Zapisać zmiany w „{Path(self.path).name}”?",
                                     QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                e.ignore()
                return
            if r == QMessageBox.Save:
                self.save()
        self.view.close_file()
        super().closeEvent(e)


def open_sectors(win, path):
    try:
        w = SectorWindow(win, path)
    except (OSError, retro.ImageError) as e:
        QMessageBox.warning(win, "Sektory dyskietki", f"Nie można otworzyć obrazu:\n{e}")
        return None
    lst = getattr(win, "_hex_editors", None)
    if lst is None:
        lst = win._hex_editors = []
    lst.append(w)
    w.destroyed.connect(lambda *_: w in lst and lst.remove(w))
    w.show()
    return w
