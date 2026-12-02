"""Zakładki w edytorze hex – wersja 1.5.

Zakładka to nazwany adres w pliku, np. „życia = 0x123 (8 bit)”. Zakładki są pamiętane osobno
dla każdego pliku w `~/.config/rav-commander/hex-zakladki.json`:

    {"/pełna/ścieżka/zapis.sav": [{"name": "życia", "off": 291, "type": "u8"}, ...]}

Można je też przenieść z innego pliku („Wczytaj z innego pliku…”) – przydaje się, gdy gra ma kilka
zapisów o tym samym układzie.
"""
import json
import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu,
    QMessageBox, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .config import CONFIG_DIR

FILE = CONFIG_DIR / "hex-zakladki.json"

# typ: (opis, liczba bajtów, kolejność bajtów, czy BCD)
TYPES = {
    "u8": ("8 bit (bajt)", 1, "little", False),
    "s8": ("8 bit ze znakiem", 1, "little", False),
    "u16le": ("16 bit LE (PC, C64)", 2, "little", False),
    "u16be": ("16 bit BE (Amiga)", 2, "big", False),
    "u32le": ("32 bit LE (PC)", 4, "little", False),
    "u32be": ("32 bit BE (Amiga)", 4, "big", False),
    "bcd8": ("BCD 1 bajt (99)", 1, "big", True),
    "bcd16": ("BCD 2 bajty (9999)", 2, "big", True),
    "bcd24": ("BCD 3 bajty (999999)", 3, "big", True),
}


def type_size(t):
    return TYPES.get(t, TYPES["u8"])[1]


def decode(raw, t):
    """Bajty -> liczba według typu (None, gdy bajtów za mało albo zły BCD)."""
    _d, n, order, bcd = TYPES.get(t, TYPES["u8"])
    if len(raw) < n:
        return None
    raw = raw[:n]
    if bcd:
        v = 0
        for b in raw:
            hi, lo = b >> 4, b & 15
            if hi > 9 or lo > 9:
                return None
            v = v * 100 + hi * 10 + lo
        return v
    return int.from_bytes(raw, order, signed=(t == "s8"))


def encode(value, t):
    """Liczba -> bajty według typu. ValueError, gdy się nie mieści."""
    _d, n, order, bcd = TYPES.get(t, TYPES["u8"])
    if bcd:
        if not 0 <= value < 100 ** n:
            raise ValueError(f"BCD na {n} B mieści 0–{100 ** n - 1}")
        digits = f"{value:0{2 * n}d}"
        return bytes(int(digits[i]) << 4 | int(digits[i + 1]) for i in range(0, 2 * n, 2))
    try:
        return int(value).to_bytes(n, order, signed=(t == "s8"))
    except OverflowError:
        raise ValueError(f"liczba nie mieści się w {n} B") from None


def _key(path):
    return os.path.realpath(path)


def load_all():
    try:
        with open(FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_all(d):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    d = {k: v for k, v in d.items() if v}
    tmp = FILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, FILE)


def marks_for(path):
    return list(load_all().get(_key(path), []))


def set_marks(path, marks):
    d = load_all()
    d[_key(path)] = marks
    save_all(d)


def add_mark(path, name, off, t="u8"):
    m = marks_for(path)
    m.append({"name": name, "off": int(off), "type": t})
    m.sort(key=lambda x: x["off"])
    set_marks(path, m)


def guess_type(length):
    return {2: "u16le", 4: "u32le", 3: "bcd24"}.get(length, "u8")


class MarkDialog(QDialog):
    """Nowa zakładka / zmiana zakładki."""

    def __init__(self, parent, name="", off=0, t="u8", title="Nowa zakładka"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.name = QLineEdit(name)
        self.name.setPlaceholderText("np. życia, pieniądze, poziom")
        self.addr = QLineEdit(f"0x{off:X}")
        self.addr.setToolTip("Dziesiętnie, 0x… albo $… szesnastkowo")
        self.type = QComboBox()
        for k, v in TYPES.items():
            self.type.addItem(v[0], k)
        self.type.setCurrentIndex(max(0, self.type.findData(t)))
        form = QFormLayout(self)
        form.addRow("Nazwa:", self.name)
        form.addRow("Adres:", self.addr)
        form.addRow("Typ wartości:", self.type)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def _ok(self):
        try:
            self.offset()
        except ValueError:
            QMessageBox.warning(self, "Zakładka", "Nie rozumiem adresu.")
            return
        if not self.name.text().strip():
            self.name.setText(f"adres 0x{self.offset():X}")
        self.accept()

    def offset(self):
        t = self.addr.text().strip().replace(" ", "")
        return int(t[1:], 16) if t.startswith("$") else int(t, 0)

    def result_mark(self):
        return {"name": self.name.text().strip(), "off": self.offset(), "type": self.type.currentData()}


class MarksPanel(QWidget):
    """Lista zakładek pliku otwartego w `view` (HexView). Kliknięcie = skok, dwuklik na wartości = zmiana."""

    marks_changed = Signal()

    def __init__(self, view, status=None):
        super().__init__()
        self.view = view
        self.status = status
        self.path = None
        self.marks = []
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Nazwa", "Adres", "Typ", "Wartość"])
        self.tree.setRootIsDecorated(False)
        self.tree.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemClicked.connect(self._go)
        self.tree.itemDoubleClicked.connect(self._double)
        self.tree.setToolTip("Kliknij, żeby przejść. Dwuklik na wartości – wpisz nową (przy włączonej Edycji).\n"
                             "Prawy przycisk – zmień nazwę, typ, usuń.")
        b_add = QPushButton("Dodaj")
        b_add.setToolTip("Zakładka na kursorze albo zaznaczeniu (Ctrl+D)")
        b_add.clicked.connect(self.add)
        b_del = QPushButton("Usuń")
        b_del.clicked.connect(self.remove)
        b_imp = QPushButton("Z innego pliku…")
        b_imp.setToolTip("Skopiuj zakładki z innego pliku (np. innego zapisu tej samej gry)")
        b_imp.clicked.connect(self.import_from)
        row = QHBoxLayout()
        for b in (b_add, b_del, b_imp):
            row.addWidget(b)
        self.label = QLabel("Zakładki")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.label)
        lay.addWidget(self.tree, 1)
        lay.addLayout(row)
        QShortcut(QKeySequence("Ctrl+D"), view, self.add, context=Qt.WidgetWithChildrenShortcut)
        view.changed.connect(self.refresh_values)

    def _msg(self, t):
        if self.status is not None:
            self.status.setText(t)

    def load(self, path):
        self.path = path
        self.marks = marks_for(path)
        self.refresh()

    def _save(self):
        if self.path:
            self.marks.sort(key=lambda x: x["off"])
            set_marks(self.path, self.marks)
        self.refresh()
        self.marks_changed.emit()

    def _push_to_view(self):
        self.view.marks = [(m["off"], type_size(m.get("type"))) for m in self.marks]
        self.view.viewport().update()

    def refresh(self):
        self.tree.clear()
        for i, m in enumerate(self.marks):
            it = QTreeWidgetItem([m["name"], f"{m['off']:X}", TYPES.get(m.get("type"), TYPES["u8"])[0].split(" (")[0], ""])
            it.setData(0, Qt.UserRole, i)
            it.setToolTip(1, f"{m['off']} dziesiętnie")
            self.tree.addTopLevelItem(it)
        self.refresh_values()
        self.label.setText(f"Zakładki ({len(self.marks)})" if self.marks else
                           "Zakładki – brak (Ctrl+D dodaje na kursorze)")
        self._push_to_view()

    def refresh_values(self):
        d = self.view.data
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            m = self.marks[it.data(0, Qt.UserRole)]
            t = m.get("type", "u8")
            v = decode(d.read(m["off"], type_size(t)), t) if d else None
            it.setText(3, "—" if v is None else f"{v}")
            it.setToolTip(3, "" if v is None else f"0x{v:X}" if v >= 0 else "")
        for c in range(4):
            self.tree.resizeColumnToContents(c)

    def _current(self):
        it = self.tree.currentItem()
        return None if it is None else it.data(0, Qt.UserRole)

    def _go(self, it, _col=0):
        m = self.marks[it.data(0, Qt.UserRole)]
        self.view.goto(m["off"], type_size(m.get("type")))
        self.view.setFocus()

    def _double(self, it, col):
        if col == 3:
            self.set_value(it.data(0, Qt.UserRole))
        else:
            self.edit(it.data(0, Qt.UserRole))

    def add(self):
        if self.view.data is None:
            return
        sel = self.view.selection()
        off = sel[0] if sel else self.view.cursor
        t = guess_type(sel[1] - sel[0]) if sel else "u8"
        dlg = MarkDialog(self, "", off, t)
        if dlg.exec() != QDialog.Accepted:
            return
        self.marks.append(dlg.result_mark())
        self._save()

    def edit(self, i):
        if i is None:
            return
        m = self.marks[i]
        dlg = MarkDialog(self, m["name"], m["off"], m.get("type", "u8"), "Zmień zakładkę")
        if dlg.exec() == QDialog.Accepted:
            self.marks[i] = dlg.result_mark()
            self._save()

    def remove(self):
        i = self._current()
        if i is None:
            return
        del self.marks[i]
        self._save()

    def set_value(self, i):
        if i is None or self.view.data is None:
            return
        if not self.view.editable:
            self._msg("Włącz „Edycja”, żeby zmienić wartość")
            return
        m = self.marks[i]
        t = m.get("type", "u8")
        n = type_size(t)
        cur = decode(self.view.data.read(m["off"], n), t) or 0
        v, ok = QInputDialog.getInt(self, "Nowa wartość", f"{m['name']} (0x{m['off']:X}, {TYPES[t][0]}):",
                                    cur, -2 ** 31, 2 ** 31 - 1)
        if not ok:
            return
        try:
            raw = encode(v, t)
        except ValueError as e:
            QMessageBox.warning(self, "Nowa wartość", str(e))
            return
        for k, b in enumerate(raw):
            self.view.data.set(m["off"] + k, b)
        self.view.changed.emit()
        self.view.goto(m["off"], n)
        self._msg(f"{m['name']}: {cur} → {v} (niezapisane – Ctrl+S)")

    def _menu(self, pos):
        i = self._current()
        menu = QMenu(self)
        menu.addAction("Dodaj zakładkę…", self.add)
        if i is not None:
            menu.addAction("Zmień…", lambda: self.edit(i))
            menu.addAction("Ustaw wartość…", lambda: self.set_value(i))
            menu.addAction("Usuń", self.remove)
        menu.addSeparator()
        menu.addAction("Wczytaj z innego pliku…", self.import_from)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def import_from(self):
        allm = load_all()
        me = _key(self.path) if self.path else None
        others = [(k, v) for k, v in allm.items() if k != me and v]
        if not others:
            QMessageBox.information(self, "Zakładki", "Żaden inny plik nie ma jeszcze zakładek.")
            return
        # najpierw pliki z tego samego folderu i o tym samym rozszerzeniu
        here = os.path.dirname(me or "")
        ext = os.path.splitext(me or "")[1].lower()
        others.sort(key=lambda kv: (os.path.dirname(kv[0]) != here, os.path.splitext(kv[0])[1].lower() != ext, kv[0]))
        items = [f"{os.path.basename(k)}  ({len(v)})  –  {os.path.dirname(k)}" for k, v in others]
        s, ok = QInputDialog.getItem(self, "Zakładki z innego pliku", "Skopiuj zakładki z:", items, 0, False)
        if not ok:
            return
        src = others[items.index(s)][1]
        have = {(m["off"], m.get("type")) for m in self.marks}
        added = [dict(m) for m in src if (m["off"], m.get("type")) not in have]
        self.marks += added
        self._save()
        self._msg(f"Dodano zakładek: {len(added)}")
