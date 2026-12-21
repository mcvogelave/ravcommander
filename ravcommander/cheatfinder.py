"""Szukacz wartości w zapisach gier (1.5) – „było 3 życia, jest 2”.

Jak używać: zrób w grze kilka zapisów, za każdym razem zapamiętaj, ile było np. żyć. W oknie podaj
pliki w kolejności (od najstarszego) i przy każdym warunek: „= 3”, „mniejsza niż poprzednio”, „bez zmian”…
Program zostawia tylko adresy, które pasują we wszystkich plikach. Gdy wyników jest za dużo – dołóż
kolejny zapis i szukaj tylko wśród wyników.

Sprawdzane zapisy liczby: 8/16/32 bit, LE (PC, C64) i BE (Amiga), opcjonalnie BCD i „o 1 mniej”
(gra pokazuje 3 życia, a w pamięci jest 2).

Od 1.6 zamiast zapisów gry można dać zrzuty stanu emulatora (VICE .vsf, WinUAE/FS-UAE/Amiberry .uss) –
memdump.py wyciąga z nich pamięć, a wyniki są adresami w pamięci C64/Amigi.
"""
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMessageBox, QPushButton, QSpinBox, QTableWidget,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import hexmarks

CONDS = [("eq", "= wartość"), ("lt", "mniejsza niż poprzednio"), ("gt", "większa niż poprzednio"),
         ("same", "bez zmian"), ("diff", "zmieniona"), ("dec1", "mniejsza o 1"), ("inc1", "większa o 1"),
         ("any", "dowolna (nie wiem)")]
WIDTHS = [("u8", "8 bit"), ("u16le", "16 bit LE"), ("u16be", "16 bit BE"), ("u32le", "32 bit LE"),
          ("u32be", "32 bit BE")]
MAX_FILE = 64 * 1024 * 1024
MAX_RESULTS = 20000


# ============================================================== szukanie (bez GUI – da się testować)
def _variants(types, minus1, bcd):
    """Lista (typ_z_hexmarks, przesunięcie_wartości, opis)."""
    out = []
    for t in types:
        out.append((t, 0, hexmarks.TYPES[t][0].split(" (")[0]))
        if minus1:
            out.append((t, -1, hexmarks.TYPES[t][0].split(" (")[0] + ", o 1 mniej"))
    if bcd:
        for t in ("bcd8", "bcd16"):
            out.append((t, 0, hexmarks.TYPES[t][0].split(" (")[0]))
    return out


def _ok(cond, val, v, prev):
    if v is None:
        return False
    if cond == "eq":
        return v == val
    if cond == "any":
        return True
    if prev is None:
        return True
    return {"lt": v < prev, "gt": v > prev, "same": v == prev, "diff": v != prev,
            "dec1": v == prev - 1, "inc1": v == prev + 1}[cond]


def search(datas, conds, types=("u8", "u16le", "u16be"), minus1=False, bcd=False, only=None, progress=None):
    """datas – lista bajtów plików, conds – lista (warunek, wartość). only – lista (off, typ, delta) do zawężenia.
    Zwraca listę (off, typ, delta, opis, [wartości pokazane graczowi]) i czy przerwano (progress zwrócił False)."""
    size = min(len(d) for d in datas)
    res = []
    variants = _variants(types, minus1, bcd)
    if only is not None:
        cands_by_var = {}
        for off, t, delta in only:
            cands_by_var.setdefault((t, delta), []).append(off)
    anchor = next((i for i, (c, _v) in enumerate(conds) if c == "eq"), None)
    for vi, (t, delta, desc) in enumerate(variants):
        n = hexmarks.type_size(t)
        if only is not None:
            cands = cands_by_var.get((t, delta), [])
        elif anchor is not None:
            # szybko: szukamy wzoru bajtów w pliku z warunkiem „=”
            try:
                pat = hexmarks.encode(conds[anchor][1] + delta, t)
            except ValueError:
                continue
            hay = datas[anchor]
            cands, i = [], hay.find(pat)
            while 0 <= i <= size - n:
                cands.append(i)
                i = hay.find(pat, i + 1)
        else:
            cands = range(0, size - n + 1)
        bad_rel = all(c == "any" for c, _v in conds)
        if bad_rel:
            return [], False
        for k, off in enumerate(cands):
            if progress and k % 65536 == 0 and progress(vi, len(variants)) is False:
                return res, True
            vals, prev, good = [], None, True
            for d, (c, val) in zip(datas, conds):
                v = hexmarks.decode(d[off:off + n], t)
                if v is not None:
                    v -= delta
                if not _ok(c, val, v, prev):
                    good = False
                    break
                vals.append(v)
                prev = v
            if good:
                res.append((off, t, delta, desc, vals))
                if len(res) > MAX_RESULTS * 5:
                    return res, True
    res.sort(key=lambda r: (r[0], hexmarks.type_size(r[1])))
    return res, False


def write_value(path, off, t, delta, value, backup=True):
    """Zapisuje wartość (taką, jaką widzi gracz) pod adresem w pliku. Zwraca ścieżkę kopii albo None."""
    raw = hexmarks.encode(value + delta, t)
    bak = None
    if backup:
        import shutil
        bak = path + ".bak"
        shutil.copy2(path, bak)
    with open(path, "r+b") as f:
        f.seek(off)
        f.write(raw)
    return bak


# ============================================================== okno
class CheatFinder(QWidget):
    def __init__(self, win, files=()):
        super().__init__(win, Qt.Window)
        self.win = win
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Szukacz wartości w zapisach gier – Rav Commander")
        self.resize(980, 680)
        self.results = []
        self.mems = None

        intro = QLabel("Zrób w grze kilka zapisów i zapamiętaj, ile było np. żyć. Dodaj pliki od najstarszego "
                       "i przy każdym wpisz warunek. Zostaną adresy pasujące we wszystkich plikach. "
                       "Zamiast zapisów mogą być zrzuty stanu emulatora (VICE .vsf, WinUAE/Amiberry .uss) – "
                       "wtedy wyniki są adresami w pamięci C64/Amigi.")
        intro.setWordWrap(True)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Plik zapisu (od najstarszego)", "Warunek", "Wartość"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False)
        b_add = QPushButton("Dodaj plik…")
        b_add.clicked.connect(self.add_files)
        b_del = QPushButton("Usuń")
        b_del.clicked.connect(self.remove_row)
        b_up = QPushButton("▲")
        b_up.clicked.connect(lambda: self.move_row(-1))
        b_dn = QPushButton("▼")
        b_dn.clicked.connect(lambda: self.move_row(1))
        frow = QHBoxLayout()
        for b in (b_add, b_del, b_up, b_dn):
            frow.addWidget(b)
        frow.addStretch(1)

        opts = QGroupBox("Jak gra może zapisywać liczbę")
        og = QGridLayout(opts)
        self.type_boxes = {}
        for i, (t, label) in enumerate(WIDTHS):
            cb = QCheckBox(label)
            cb.setChecked(t in ("u8", "u16le", "u16be"))
            self.type_boxes[t] = cb
            og.addWidget(cb, 0, i)
        self.cb_minus1 = QCheckBox("Także o 1 mniej (gra pokazuje 3, w pliku 2)")
        self.cb_bcd = QCheckBox("BCD (liczby jak 0x25 = 25, częste na C64 i Amidze)")
        og.addWidget(self.cb_minus1, 1, 0, 1, 3)
        og.addWidget(self.cb_bcd, 1, 3, 1, 2)
        self.cb_only = QCheckBox("Szukaj tylko wśród obecnych wyników (zawężanie)")
        self.cb_only.setEnabled(False)
        self.b_search = QPushButton("Szukaj")
        self.b_search.setDefault(True)
        self.b_search.clicked.connect(self.run)
        srow = QHBoxLayout()
        srow.addWidget(self.cb_only)
        srow.addStretch(1)
        srow.addWidget(self.b_search)

        self.res_label = QLabel("Wyniki")
        self.res = QTreeWidget()
        self.res.setRootIsDecorated(False)
        self.res.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.res.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.res.itemDoubleClicked.connect(lambda *_: self.open_hex())
        b_hex = QPushButton("Pokaż w edytorze hex")
        b_hex.clicked.connect(self.open_hex)
        b_mark = QPushButton("Dodaj zakładkę…")
        b_mark.setToolTip("Zakładka w edytorze hex – we wszystkich plikach z listy")
        b_mark.clicked.connect(self.add_mark)
        b_set = QPushButton("Zmień wartość w pliku…")
        b_set.setToolTip("Wpisz nową wartość (np. 99 żyć) do wybranego zapisu – z kopią .bak")
        b_set.clicked.connect(self.set_value)
        rrow = QHBoxLayout()
        for b in (b_hex, b_mark, b_set):
            rrow.addWidget(b)
        rrow.addStretch(1)
        self.status = QLabel()
        self.status.setStyleSheet("color: gray;")

        lay = QVBoxLayout(self)
        lay.addWidget(intro)
        lay.addWidget(self.table, 1)
        lay.addLayout(frow)
        lay.addWidget(opts)
        lay.addLayout(srow)
        lay.addWidget(self.res_label)
        lay.addWidget(self.res, 2)
        lay.addLayout(rrow)
        lay.addWidget(self.status)
        QShortcut(QKeySequence("Esc"), self, self.close)
        for f in files:
            self._add_row(f)
        if not files:
            self._msg("Dodaj co najmniej dwa pliki zapisu (albo jeden z warunkiem „= wartość”).")

    def _msg(self, t):
        self.status.setText(t)

    # ------------------------------------------------------------ pliki
    def _add_row(self, path, cond=None, value=None):
        r = self.table.rowCount()
        self.table.insertRow(r)
        from PySide6.QtWidgets import QTableWidgetItem
        it = QTableWidgetItem(Path(path).name)
        it.setData(Qt.UserRole, path)
        it.setToolTip(path)
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(r, 0, it)
        combo = QComboBox()
        for k, label in CONDS:
            combo.addItem(label, k)
        combo.setCurrentIndex(combo.findData(cond or "eq"))
        spin = QSpinBox()
        spin.setRange(-2 ** 31, 2 ** 31 - 1)
        spin.setValue(value if value is not None else 0)
        combo.currentIndexChanged.connect(lambda *_: spin.setEnabled(combo.currentData() == "eq"))
        spin.setEnabled(combo.currentData() == "eq")
        self.table.setCellWidget(r, 1, combo)
        self.table.setCellWidget(r, 2, spin)

    def rows(self):
        out = []
        for r in range(self.table.rowCount()):
            out.append((self.table.item(r, 0).data(Qt.UserRole), self.table.cellWidget(r, 1).currentData(),
                        self.table.cellWidget(r, 2).value()))
        return out

    def _set_rows(self, rows):
        self.table.setRowCount(0)
        for p, c, v in rows:
            self._add_row(p, c, v)

    def add_files(self):
        start = os.path.dirname(self.rows()[-1][0]) if self.rows() else getattr(self.win.active, "path", "")
        files, _f = QFileDialog.getOpenFileNames(self, "Pliki zapisu", str(start))
        if files:
            files.sort(key=lambda p: os.path.getmtime(p))
        for f in files:
            self._add_row(f, "eq" if self.table.rowCount() == 0 else "eq")

    def remove_row(self):
        r = self.table.currentRow()
        if r >= 0:
            rows = self.rows()
            del rows[r]
            self._set_rows(rows)

    def move_row(self, d):
        r = self.table.currentRow()
        rows = self.rows()
        if 0 <= r < len(rows) and 0 <= r + d < len(rows):
            rows[r], rows[r + d] = rows[r + d], rows[r]
            self._set_rows(rows)
            self.table.selectRow(r + d)

    # ------------------------------------------------------------ szukanie
    def run(self):
        rows = self.rows()
        if not rows:
            self._msg("Dodaj pliki zapisu")
            return
        conds = [(c, v) for _p, c, v in rows]
        if all(c == "any" for c, _v in conds):
            self._msg("Przynajmniej jeden warunek musi coś mówić (nie same „dowolna”)")
            return
        if len(rows) == 1 and conds[0][0] != "eq":
            self._msg("Przy jednym pliku warunek musi być „= wartość”")
            return
        if rows[0][1] in ("lt", "gt", "same", "diff", "dec1", "inc1"):
            self._msg("Pierwszy plik nie ma „poprzedniego” – jego warunek „" +
                      dict(CONDS)[rows[0][1]] + "” jest traktowany jak „dowolna”.")
        types = [t for t, cb in self.type_boxes.items() if cb.isChecked()]
        if not types and not self.cb_bcd.isChecked():
            self._msg("Zaznacz przynajmniej jeden zapis liczby")
            return
        datas = []
        for p, _c, _v in rows:
            try:
                if os.path.getsize(p) > MAX_FILE:
                    QMessageBox.warning(self, "Szukacz", f"Plik {Path(p).name} jest większy niż 64 MB – to raczej "
                                        "nie jest zapis gry.")
                    return
                with open(p, "rb") as f:
                    datas.append(f.read())
            except OSError as e:
                QMessageBox.warning(self, "Szukacz", f"Nie można odczytać {p}:\n{e}")
                return
        # 1.6: zrzuty pamięci emulatorów (VICE .vsf, UAE/Amiberry .uss) – szukamy w samej pamięci komputera
        from . import memdump
        mems = [memdump.detect(d) for d in datas]
        if any(mems) and not all(mems):
            QMessageBox.warning(self, "Szukacz", "Na liście są i zrzuty emulatora, i zwykłe pliki – użyj jednego "
                                "rodzaju naraz.")
            return
        self.mems = mems if all(mems) else None
        if self.mems:
            datas = [m.ram for m in self.mems]
        sizes = {len(d) for d in datas}
        only = [(r[0], r[1], r[2]) for r in self.results] if self.cb_only.isChecked() and self.results else None

        def prog(i, n):
            self._msg(f"Szukam… ({i + 1}/{n})")
            QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res, cut = search(datas, conds, types, self.cb_minus1.isChecked(), self.cb_bcd.isChecked(), only, prog)
        finally:
            QApplication.restoreOverrideCursor()
        self.results = res
        self.show_results(rows, cut)
        note = "" if len(sizes) == 1 else " · pliki mają różne rozmiary – porównano do długości najkrótszego"
        if self.mems:
            note = f" · {self.mems[-1].label}: adresy w pamięci komputera"
        self._msg(f"Gotowe{note}")

    def show_results(self, rows, cut=False):
        self.res.clear()
        heads = ["Adres", "Zapis liczby"] + [f"{i + 1}. {Path(p).name}" for i, (p, _c, _v) in enumerate(rows)]
        self.res.setHeaderLabels(heads)
        for r in self.results[:MAX_RESULTS]:
            off, _t, _d, desc, vals = r
            adr = self.mems[-1].addr(off) if getattr(self, "mems", None) else f"{off:08X}"
            it = QTreeWidgetItem([adr, desc] + ["—" if v is None else str(v) for v in vals])
            it.setToolTip(0, f"{off} dziesiętnie")
            self.res.addTopLevelItem(it)
        for c in range(len(heads)):
            self.res.resizeColumnToContents(c)
        n = len(self.results)
        if n == 0:
            self.res_label.setText("Nic nie pasuje. Spróbuj innych zapisów liczby (16 bit, BCD, „o 1 mniej”) "
                                   "albo luźniejszych warunków.")
        else:
            more = f" (pokazano {MAX_RESULTS})" if n > MAX_RESULTS else ""
            hint = " – dołóż kolejny zapis i zaznacz „tylko wśród wyników”" if n > 20 else ""
            self.res_label.setText(f"Wyników: {n}{'+' if cut else ''}{more}{hint}")
        self.cb_only.setEnabled(n > 0)
        self.cb_only.setChecked(n > 0)

    def _selected(self):
        out = []
        for it in self.res.selectedItems():
            i = self.res.indexOfTopLevelItem(it)
            if 0 <= i < len(self.results):
                out.append(self.results[i])
        if not out and self.res.currentItem() is not None:
            i = self.res.indexOfTopLevelItem(self.res.currentItem())
            if 0 <= i < len(self.results):
                out.append(self.results[i])
        return out

    # ------------------------------------------------------------ akcje na wynikach
    def open_hex(self):
        sel = self._selected()
        rows = self.rows()
        if not sel or not rows:
            return
        from .hexview import open_editor
        off, t = sel[0][0], sel[0][1]
        if getattr(self, "mems", None):
            off = self.mems[-1].to_file(off)
            if off is None:
                self._msg("Pamięć w tym zrzucie jest skompresowana – podejrzyj ją w monitorze emulatora")
                return
        ed = open_editor(self.win, rows[-1][0], editable=False, offset=off)
        ed.view.goto(off, hexmarks.type_size(t))

    def add_mark(self):
        sel = self._selected()
        if not sel:
            self._msg("Zaznacz wynik")
            return
        name, ok = QInputDialog.getText(self, "Zakładka", "Nazwa (np. życia):")
        if not ok or not name.strip():
            return
        r = sel[0]
        if r[2]:
            name += " (−1)"
        mems = getattr(self, "mems", None)
        for k, (p, _c, _v) in enumerate(self.rows()):
            off = mems[k].to_file(r[0]) if mems and k < len(mems) else r[0]
            if off is None:
                continue
            have = hexmarks.marks_for(p)
            if not any(m["off"] == off and m.get("type") == r[1] for m in have):
                hexmarks.add_mark(p, name.strip(), off, r[1])
        self._msg(f"Zakładka „{name}” dodana we wszystkich plikach z listy (edytor hex, Ctrl+Shift+F4)")

    def set_value(self):
        sel = self._selected()
        rows = self.rows()
        if not sel or not rows:
            self._msg("Zaznacz wynik")
            return
        off, t, delta, desc, vals = sel[0]
        names = [f"{i + 1}. {Path(p).name}" for i, (p, _c, _v) in enumerate(rows)]
        s, ok = QInputDialog.getItem(self, "Zmień wartość", "W którym pliku?", names, len(names) - 1, False)
        if not ok:
            return
        i = names.index(s)
        path = rows[i][0]
        mems = getattr(self, "mems", None)
        if mems and i < len(mems):
            foff = mems[i].to_file(off)
            if foff is None:
                QMessageBox.information(self, "Zmień wartość", "Pamięć w tym zrzucie jest skompresowana. Zmień wartość "
                                        f"w monitorze emulatora pod adresem {mems[i].addr(off)}.")
                return
            off = foff
        from .hexview import HexEditor
        why = HexEditor._read_only_reason(path)
        if why:
            QMessageBox.warning(self, "Zmień wartość", why)
            return
        v, ok = QInputDialog.getInt(self, "Zmień wartość", f"Nowa wartość pod 0x{off:X} ({desc}):",
                                    vals[i] if vals[i] is not None else 0, -2 ** 31, 2 ** 31 - 1)
        if not ok:
            return
        try:
            bak = write_value(path, off, t, delta, v)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Zmień wartość", f"Nie udało się:\n{e}")
            return
        self._msg(f"Zapisano {v} pod 0x{off:X} w {Path(path).name} (kopia: {Path(bak).name})")
        if hasattr(self.win, "refresh_panels"):
            self.win.refresh_panels()


def open_finder(win, files=()):
    files = sorted(files, key=lambda p: os.path.getmtime(p))
    w = CheatFinder(win, files)
    lst = getattr(win, "_hex_editors", None)
    if lst is None:
        lst = win._hex_editors = []
    lst.append(w)
    w.destroyed.connect(lambda *_: w in lst and lst.remove(w))
    w.show()
    return w
