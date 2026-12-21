"""Panel disassemblera obok widoku hex (1.5): 6502 (C64) i 68000 (Amiga).

Lista rozkazów od kursora. Kliknięcie w wiersz zaznacza bajty rozkazu w hex, dwuklik na skoku
(JSR, JMP, Bxx, bsr, jsr…) przechodzi pod adres docelowy, „◀” wraca. Adres bazowy = adres w pamięci
bajtu 0 pliku (dla PRG z C64 wylicza się sam z adresu ładowania).
Od 1.6 „Zapisz .asm…” zapisuje cały program jako plik źródłowy (asmexport.py).
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QToolButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import disasm

COUNT = 300


class DisasmPanel(QWidget):
    def __init__(self, view, status=None):
        super().__init__()
        self.view = view
        self.status = status
        self.base = 0
        self.code_off = 0
        self.items = []                  # Ins z bieżącej listy
        self.history = []
        self._own_move = False
        self.cpu = QComboBox()
        self.cpu.addItem("6502 (C64)", "6502")
        self.cpu.addItem("68000 (Amiga)", "68000")
        self.cpu.currentIndexChanged.connect(lambda *_: self.relist(self.view.cursor))
        self.base_edit = QLineEdit()
        self.base_edit.setMaximumWidth(110)
        self.base_edit.setToolTip("Adres bazowy: adres w pamięci, pod którym leży bajt 0 pliku ($ albo 0x = hex)")
        self.base_edit.editingFinished.connect(self._base_changed)
        self.follow = QCheckBox("Za kursorem")
        self.follow.setChecked(True)
        self.follow.setToolTip("Lista zaczyna się tam, gdzie kursor w hex")
        b_back = QToolButton(text="◀")
        b_back.setToolTip("Wróć do miejsca przed skokiem")
        b_back.clicked.connect(self.back)
        b_start = QPushButton("Start kodu")
        b_start.setToolTip("Przejdź do początku programu (PRG: adres z SYS albo ładowania; Amiga: pierwszy hunk kodu)")
        b_start.clicked.connect(self.go_start)
        top = QHBoxLayout()
        top.addWidget(self.cpu)
        top.addWidget(QLabel("Baza:"))
        top.addWidget(self.base_edit)
        top.addWidget(b_back)
        top.addWidget(b_start)
        top.addWidget(self.follow)
        b_asm = QPushButton("Zapisz .asm…")
        b_asm.setToolTip("Cały program do pliku źródłowego z etykietami: 6502 dla 64tass (kompiluje się do tego samego"
                         " pliku), 68000 dla vasm")
        b_asm.clicked.connect(self.save_asm)
        top.addWidget(b_asm)
        top.addStretch(1)
        self.info = QLabel()
        self.info.setStyleSheet("color: gray;")
        self.info.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Adres", "Bajty", "Rozkaz"])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.tree.itemClicked.connect(self._clicked)
        self.tree.itemDoubleClicked.connect(self._follow_jump)
        self.tree.setToolTip("Kliknij – pokaż bajty w hex. Dwuklik na skoku/wywołaniu – przejdź pod adres docelowy.")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.info)
        lay.addWidget(self.tree, 1)
        view.cursor_moved.connect(self._cursor)
        view.changed.connect(lambda: self.relist(self.items[0].addr - self.base if self.items else 0))

    # ------------------------------------------------------------
    def _msg(self, t):
        if self.status is not None:
            self.status.setText(t)

    def load(self, path):
        d = self.view.data
        if d is None:
            return
        head = d.read(0, 64 * 1024)
        cpu, base, off, desc = disasm.detect(path, head)
        self.cpu.blockSignals(True)
        self.cpu.setCurrentIndex(self.cpu.findData(cpu))
        self.cpu.blockSignals(False)
        self.base, self.code_off = base, off
        self._show_base()
        self.info.setText(desc or "Nie rozpoznano programu – ustaw procesor i adres bazowy ręcznie.")
        self.info.setVisible(True)
        self.history.clear()
        self.relist(self.view.cursor if self.view.cursor else 0)

    def _show_base(self):
        self.base_edit.setText(f"${self.base & 0xFFFFFFFF:X}" if self.base >= 0 else f"-${-self.base:X}")

    def _base_changed(self):
        t = self.base_edit.text().strip().replace(" ", "")
        neg = t.startswith("-")
        t = t.lstrip("-")
        try:
            v = int(t[1:], 16) if t.startswith("$") else int(t, 0)
        except ValueError:
            self._show_base()
            return
        self.base = -v if neg else v
        self.relist(self.items[0].addr - self.base if self.items else self.view.cursor)

    def relist(self, file_off):
        d = self.view.data
        self.tree.clear()
        self.items = []
        if d is None:
            return
        cpu = self.cpu.currentData()
        file_off = max(0, min(file_off, max(0, d.size - 1)))
        if cpu == "68000":
            file_off &= ~1
        raw = d.read(file_off, COUNT * 10)
        self.items = disasm.disasm(cpu, raw, self.base + file_off, COUNT)
        width = 4 if cpu == "6502" else 6
        for ins in self.items:
            raw_txt = ins.raw[:8].hex(" ").upper() + (" …" if len(ins.raw) > 8 else "")
            it = QTreeWidgetItem([f"{ins.addr & 0xFFFFFFFF:0{width}X}", raw_txt, ins.text])
            if ins.target is not None:
                it.setToolTip(2, f"Dwuklik: przejdź pod ${ins.target:X}")
            self.tree.addTopLevelItem(it)
        for c in range(3):
            self.tree.resizeColumnToContents(c)
        self._select(file_off)

    def _index_of(self, file_off):
        addr = self.base + file_off
        for i, ins in enumerate(self.items):
            if ins.addr <= addr < ins.addr + ins.size:
                return i
        return -1

    def _select(self, file_off):
        i = self._index_of(file_off)
        if i >= 0:
            it = self.tree.topLevelItem(i)
            self.tree.setCurrentItem(it)
            self.tree.scrollToItem(it)

    def _cursor(self, off):
        if self._own_move or not self.isVisible():
            return
        i = self._index_of(off)
        if i >= 0 and i < len(self.items) - 20:
            self._select(off)
        elif self.follow.isChecked():
            self.relist(off)

    def showEvent(self, e):
        super().showEvent(e)
        if self.view.data is not None:
            self.relist(self.view.cursor)

    def _clicked(self, it, _col=0):
        i = self.tree.indexOfTopLevelItem(it)
        if i < 0:
            return
        ins = self.items[i]
        self._own_move = True
        try:
            self.view.goto(ins.addr - self.base, ins.size)
        finally:
            self._own_move = False

    def _follow_jump(self, it, _col=0):
        i = self.tree.indexOfTopLevelItem(it)
        if i < 0:
            return
        ins = self.items[i]
        if ins.target is None:
            return
        off = ins.target - self.base
        if not 0 <= off < self.view.data.size:
            self._msg(f"Adres ${ins.target:X} jest poza plikiem (np. ROM albo inny plik)")
            return
        self.history.append(ins.addr - self.base)
        self.jump(off)

    def jump(self, off):
        self._own_move = True
        try:
            self.view.goto(off)
        finally:
            self._own_move = False
        self.relist(off)

    def back(self):
        if self.history:
            self.jump(self.history.pop())

    def go_start(self):
        self.history.append(self.view.cursor)
        self.jump(self.code_off)

    def save_asm(self):
        """1.6: cały plik do .asm (asmexport.py)."""
        import os
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from . import archive, asmexport
        d = self.view.data
        if d is None:
            return
        cpu = self.cpu.currentData()
        src = Path(d.path)
        folder = src.parent if not archive.inside(str(src)) and not str(src).startswith(str(archive.CACHE)) \
            and os.access(src.parent, os.W_OK) else Path.home()
        ext = ".s" if cpu == "68000" else ".asm"
        path, _f = QFileDialog.getSaveFileName(self, "Zapisz jako plik źródłowy", str(folder / (src.stem + ext)),
                                               "Asembler (*.asm *.s)")
        if not path:
            return
        try:
            text = asmexport.export(cpu, d.read(0, d.size), self.base, self.code_off, src.name)
            Path(path).write_text(text, encoding="utf-8")
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Disassembler", f"Nie udało się zapisać:\n{e}")
            return
        self._msg(f"Zapisano {Path(path).name} ({text.count(chr(10))} linii)")
