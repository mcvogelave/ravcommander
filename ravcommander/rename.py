"""Masowa zmiana nazw (jak „Multi-Rename” w Total/Double Commanderze i Directory Opusie).

Maska nazwy: [N] nazwa bez rozszerzenia, [N2-5] znaki od 2 do 5, [E] rozszerzenie,
[C] licznik, [D] data modyfikacji (RRRR-MM-DD), [T] godzina (GG-MM), [P] nazwa folderu.
"""
import datetime
import os
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

CASES = ["Bez zmian", "małe litery", "WIELKIE LITERY", "Pierwsza wielka", "Każde Słowo Wielką"]
TOKEN = re.compile(r"\[(N|E|C|D|T|P)(-?\d+)?(?:-(\d*))?\]")


def apply_mask(mask, path, counter, digits):
    p = Path(path)
    stem, ext = (p.name, "") if p.is_dir() else (p.stem, p.suffix[1:])
    try:
        mtime = datetime.datetime.fromtimestamp(p.stat().st_mtime)
    except OSError:
        mtime = datetime.datetime.now()

    def rep(m):
        kind, a, b = m.group(1), m.group(2), m.group(3)
        val = {"N": stem, "E": ext, "C": str(counter).zfill(digits), "D": mtime.strftime("%Y-%m-%d"),
               "T": mtime.strftime("%H-%M"), "P": p.parent.name}[kind]
        if a is not None and kind in ("N", "E", "P"):         # [N2-5], [N3], [N-3] (3 ostatnie)
            a = int(a)
            if a < 0:
                return val[a:]
            if b == "":
                return val[a - 1:]
            return val[a - 1:int(b)] if b else val[a - 1:a]
        return val
    return TOKEN.sub(rep, mask)


def change_case(s, mode):
    return [s, s.lower(), s.upper(), s[:1].upper() + s[1:].lower(), s.title()][mode]


class RenameDialog(QDialog):
    def __init__(self, win, paths):
        super().__init__(win)
        self.win = win
        self.paths = paths
        self.setWindowTitle(f"Masowa zmiana nazw – {len(paths)} el.")
        self.resize(900, 600)

        self.mask = QLineEdit("[N]")
        self.ext = QLineEdit("[E]")
        tokens = QHBoxLayout()
        for t, tip in (("[N]", "nazwa"), ("[N1-3]", "znaki 1–3 nazwy"), ("[C]", "licznik"), ("[D]", "data"),
                       ("[T]", "godzina"), ("[P]", "folder")):
            b = QPushButton(t)
            b.setToolTip(tip)
            b.setFixedWidth(64)
            b.clicked.connect(lambda _=False, tt=t: (self.mask.insert(tt), self.mask.setFocus()))
            tokens.addWidget(b)
        tokens.addStretch(1)
        self.find = QLineEdit()
        self.replace = QLineEdit()
        self.regex = QCheckBox("Wyrażenie regularne")
        self.case_sens = QCheckBox("Wielkość liter")
        self.case = QComboBox()
        self.case.addItems(CASES)
        self.start = QSpinBox()
        self.start.setRange(0, 10 ** 7)
        self.start.setValue(1)
        self.step = QSpinBox()
        self.step.setRange(1, 1000)
        self.digits = QSpinBox()
        self.digits.setRange(1, 10)
        self.digits.setValue(2)

        g = QGridLayout()
        g.addWidget(QLabel("Maska nazwy:"), 0, 0)
        g.addWidget(self.mask, 0, 1)
        g.addWidget(QLabel("Rozszerzenie:"), 0, 2)
        g.addWidget(self.ext, 0, 3)
        g.addLayout(tokens, 1, 1, 1, 3)
        g.addWidget(QLabel("Szukaj:"), 2, 0)
        g.addWidget(self.find, 2, 1)
        g.addWidget(QLabel("Zamień na:"), 2, 2)
        g.addWidget(self.replace, 2, 3)
        opts = QHBoxLayout()
        opts.addWidget(self.regex)
        opts.addWidget(self.case_sens)
        opts.addSpacing(20)
        opts.addWidget(QLabel("Litery:"))
        opts.addWidget(self.case)
        opts.addSpacing(20)
        for lbl, w in (("Licznik od:", self.start), ("krok:", self.step), ("cyfr:", self.digits)):
            opts.addWidget(QLabel(lbl))
            opts.addWidget(w)
        opts.addStretch(1)
        g.addLayout(opts, 3, 1, 1, 3)
        g.setColumnStretch(1, 2)
        g.setColumnStretch(3, 1)

        self.table = QTableWidget(len(paths), 2)
        self.table.setHorizontalHeaderLabels(["Obecna nazwa", "Nowa nazwa"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.info = QLabel()
        self.btn = QPushButton("Zmień nazwy")
        self.btn.setDefault(True)
        self.btn.clicked.connect(self._do)
        self.undo_btn = QPushButton("Cofnij")
        self.undo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(self._undo)
        close = QPushButton("Zamknij")
        close.clicked.connect(self.accept)
        br = QHBoxLayout()
        br.addWidget(self.info, 1)
        br.addWidget(self.undo_btn)
        br.addWidget(self.btn)
        br.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addLayout(g)
        lay.addWidget(self.table, 1)
        lay.addLayout(br)
        for w in (self.mask, self.ext, self.find, self.replace):
            w.textChanged.connect(self.preview)
        for w in (self.regex, self.case_sens):
            w.toggled.connect(self.preview)
        self.case.currentIndexChanged.connect(self.preview)
        for w in (self.start, self.step, self.digits):
            w.valueChanged.connect(self.preview)
        self.done_map = []
        self.preview()

    def new_names(self):
        out = []
        for k, p in enumerate(self.paths):
            n = self.start.value() + k * self.step.value()
            name = apply_mask(self.mask.text(), p, n, self.digits.value())
            ext = apply_mask(self.ext.text(), p, n, self.digits.value())
            full = f"{name}.{ext}" if ext else name
            if self.find.text():
                flags = 0 if self.case_sens.isChecked() else re.I
                pat = self.find.text() if self.regex.isChecked() else re.escape(self.find.text())
                try:
                    full = re.sub(pat, self.replace.text() if self.regex.isChecked()
                                  else self.replace.text().replace("\\", "\\\\"), full, flags=flags)
                except re.error:
                    pass
            full = change_case(full, self.case.currentIndex())
            out.append(full.strip())
        return out

    def preview(self):
        names = self.new_names()
        problems = 0
        seen = {}
        for r, (p, n) in enumerate(zip(self.paths, names)):
            seen.setdefault(os.path.join(os.path.dirname(p), n), []).append(r)
        old = set(self.paths)
        for r, (p, n) in enumerate(zip(self.paths, names)):
            self.table.setItem(r, 0, QTableWidgetItem(Path(p).name))
            it = QTableWidgetItem(n)
            target = os.path.join(os.path.dirname(p), n)
            bad = (not n or "/" in n or len(seen[target]) > 1
                   or (os.path.exists(target) and target not in old and target != p))
            if bad:
                it.setForeground(QColor("#e5424d"))
                it.setToolTip("Pusta nazwa, „/”, duplikat albo plik już istnieje")
                problems += 1
            elif n != Path(p).name:
                it.setForeground(QColor("#2d9cdb"))
            self.table.setItem(r, 1, it)
        changed = sum(1 for p, n in zip(self.paths, names) if n != Path(p).name)
        self.info.setText(f"Zmieni się {changed} z {len(names)}" + (f", konflikty: {problems}" if problems else ""))
        self.btn.setEnabled(changed > 0 and problems == 0)

    def _do(self):
        names = self.new_names()
        pairs = [(p, os.path.join(os.path.dirname(p), n)) for p, n in zip(self.paths, names) if n != Path(p).name]
        # dwa kroki przez nazwy tymczasowe – pozwala zamieniać nazwy „na krzyż” (a→b, b→a)
        tmp = []
        try:
            for i, (src, dst) in enumerate(pairs):
                t = os.path.join(os.path.dirname(src), f".rc-rename-{os.getpid()}-{i}")
                os.rename(src, t)
                tmp.append((t, src, dst))
            for t, src, dst in tmp:
                os.rename(t, dst)
        except OSError as e:
            for t, src, _dst in tmp:
                if os.path.exists(t):
                    os.rename(t, src)
            QMessageBox.warning(self, "Zmiana nazw", str(e))
            return
        self.done_map = [(dst, src) for _t, src, dst in tmp]
        self.paths = [dict((s, d) for s, d in pairs).get(p, p) for p in self.paths]
        self.undo_btn.setEnabled(True)
        self.win.refresh_panels()
        self.preview()
        self.info.setText(f"Zmieniono {len(pairs)} nazw. Możesz cofnąć.")

    def _undo(self):
        back = {}
        for cur, orig in self.done_map:
            try:
                os.rename(cur, orig)
                back[cur] = orig
            except OSError as e:
                QMessageBox.warning(self, "Cofnij", str(e))
        self.paths = [back.get(p, p) for p in self.paths]
        self.done_map = []
        self.undo_btn.setEnabled(False)
        self.win.refresh_panels()
        self.preview()
        self.info.setText(f"Cofnięto {len(back)} zmian.")
