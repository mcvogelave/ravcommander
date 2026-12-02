"""Synchronizacja katalogów: porównanie lewego i prawego panelu (z podfolderami) i kopiowanie różnic."""
import os
import shutil
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QProgressDialog, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from .fileops import human_size

ACTIONS = {"→": "kopiuj w prawo", "←": "kopiuj w lewo", "=": "identyczne", "≠": "różne – pominięte",
           "✕→": "usuń po prawej", "←✕": "usuń po lewej", "": "pomiń"}


def scan(root, recursive, skip_hidden):
    out = {}
    root = Path(root)
    if recursive:
        for dp, dirs, files in os.walk(root):
            if skip_hidden:
                dirs[:] = [d for d in dirs if not d.startswith(".")]
            rel = Path(dp).relative_to(root)
            for d in dirs:
                out[str(rel / d)] = ("dir", 0, 0)
            for f in files:
                if skip_hidden and f.startswith("."):
                    continue
                try:
                    st = os.stat(os.path.join(dp, f))
                    out[str(rel / f)] = ("file", st.st_size, int(st.st_mtime))
                except OSError:
                    pass
    else:
        for e in os.scandir(root):
            if skip_hidden and e.name.startswith("."):
                continue
            try:
                out[e.name] = ("dir", 0, 0) if e.is_dir() else ("file", e.stat().st_size, int(e.stat().st_mtime))
            except OSError:
                pass
    return out


def same_content(a, b):
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x, y = fa.read(1 << 20), fb.read(1 << 20)
                if x != y:
                    return False
                if not x:
                    return True
    except OSError:
        return False


class SyncDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Synchronizacja katalogów")
        self.resize(980, 620)
        self.left = QLineEdit(win.left.path)
        self.right = QLineEdit(win.right.path)
        swap = QPushButton("⇄")
        swap.setFixedWidth(36)
        swap.setToolTip("Zamień strony")
        swap.clicked.connect(lambda: (lambda l, r: (self.left.setText(r), self.right.setText(l)))(self.left.text(), self.right.text()))
        top = QHBoxLayout()
        top.addWidget(QLabel("Lewy:"))
        top.addWidget(self.left, 1)
        top.addWidget(swap)
        top.addWidget(QLabel("Prawy:"))
        top.addWidget(self.right, 1)
        self.mode = QComboBox()
        self.mode.addItem("W obie strony (nowsze wygrywają)", "both")
        self.mode.addItem("Lewy → prawy (kopia zapasowa)", "ltr")
        self.mode.addItem("Prawy → lewy", "rtl")
        self.mode.addItem("Lustro lewy → prawy (usuwa nadmiarowe po prawej)", "mirror")
        self.recursive = QCheckBox("Podfoldery")
        self.recursive.setChecked(True)
        self.content = QCheckBox("Porównuj zawartość (wolniej)")
        self.hidden = QCheckBox("Pomiń ukryte")
        self.show_same = QCheckBox("Pokaż identyczne")
        cmp_btn = QPushButton(QIcon.fromTheme("kompare", QIcon.fromTheme("view-refresh")), "Porównaj")
        cmp_btn.clicked.connect(self.compare)
        opts = QHBoxLayout()
        opts.addWidget(QLabel("Kierunek:"))
        opts.addWidget(self.mode)
        for w in (self.recursive, self.content, self.hidden, self.show_same):
            opts.addWidget(w)
        opts.addStretch(1)
        opts.addWidget(cmp_btn)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Lewy", "Rozmiar", "Data", "Akcja", "Prawy", "Rozmiar", "Data"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(4, QHeaderView.Stretch)
        self.tree.itemDoubleClicked.connect(self._cycle)
        self.tree.setToolTip("Dwuklik w wierszu zmienia akcję: →, ←, pomiń")
        self.info = QLabel()
        self.go = QPushButton(QIcon.fromTheme("folder-sync", QIcon.fromTheme("view-refresh")), "Synchronizuj")
        self.go.setEnabled(False)
        self.go.clicked.connect(self.run)
        close = QPushButton("Zamknij")
        close.clicked.connect(self.accept)
        br = QHBoxLayout()
        br.addWidget(self.info, 1)
        br.addWidget(self.go)
        br.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addLayout(opts)
        lay.addWidget(self.tree, 1)
        lay.addLayout(br)
        self.show_same.toggled.connect(lambda: self.rows and self._fill())
        self.rows = []

    def compare(self):
        L, R = self.left.text(), self.right.text()
        if not (os.path.isdir(L) and os.path.isdir(R)):
            QMessageBox.warning(self, "Synchronizacja", "Oba katalogi muszą istnieć.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            a = scan(L, self.recursive.isChecked(), self.hidden.isChecked())
            b = scan(R, self.recursive.isChecked(), self.hidden.isChecked())
            mode = self.mode.currentData()
            rows = []
            for rel in sorted(set(a) | set(b), key=lambda s: s.lower()):
                x, y = a.get(rel), b.get(rel)
                if x and y and x[0] == "dir" and y[0] == "dir":
                    continue
                if x and y:
                    if x[0] != y[0]:
                        act = "≠"
                    elif x[1] == y[1] and abs(x[2] - y[2]) <= 2:
                        act = "="
                    elif self.content.isChecked() and x[1] == y[1] and same_content(os.path.join(L, rel), os.path.join(R, rel)):
                        act = "="
                    else:
                        newer_left = x[2] > y[2]
                        act = {"both": "→" if newer_left else "←", "ltr": "→", "mirror": "→", "rtl": "←"}[mode]
                elif x:
                    act = {"both": "→", "ltr": "→", "mirror": "→", "rtl": ""}[mode]
                else:
                    act = {"both": "←", "ltr": "", "mirror": "✕→", "rtl": "←"}[mode]
                rows.append([rel, x, y, act])
        finally:
            QApplication.restoreOverrideCursor()
        self.rows = rows
        self._fill()

    def _fill(self):
        self.tree.clear()
        n = {"→": 0, "←": 0, "✕→": 0}
        size = 0
        for r in self.rows:
            rel, x, y, act = r
            if act == "=" and not self.show_same.isChecked():
                continue
            def fmt(v):
                if not v:
                    return "", ""
                if v[0] == "dir":
                    return "<folder>", ""
                return human_size(v[1]), time.strftime("%d.%m.%Y %H:%M", time.localtime(v[2]))
            ls, ld = fmt(x)
            rs, rd = fmt(y)
            it = QTreeWidgetItem([rel if x else "", ls, ld, act, rel if y else "", rs, rd])
            it.setData(0, Qt.UserRole, r)
            it.setTextAlignment(3, Qt.AlignCenter)
            it.setToolTip(3, ACTIONS.get(act, ""))
            col = {"→": "#2d9cdb", "←": "#2fb36b", "✕→": "#e5424d", "≠": "#e5a50a"}.get(act)
            if col:
                it.setForeground(3, QColor(col))
            self.tree.addTopLevelItem(it)
            if act in n:
                n[act] += 1
                src = x if act == "→" else y
                size += src[1] if src else 0
        for c in (1, 2, 3, 5, 6):
            self.tree.resizeColumnToContents(c)
        self.info.setText(f"→ {n['→']}   ← {n['←']}" + (f"   usuń po prawej: {n['✕→']}" if n["✕→"] else "")
                          + f"   razem {human_size(size)}")
        self.go.setEnabled(any(r[3] in ("→", "←", "✕→") for r in self.rows))

    def _cycle(self, it, _col):
        r = it.data(0, Qt.UserRole)
        opts = [a for a in ("→", "←", "") if (a != "→" or r[1]) and (a != "←" or r[2])]
        r[3] = opts[(opts.index(r[3]) + 1) % len(opts)] if r[3] in opts else opts[0]
        self._fill()

    def run(self):
        todo = [r for r in self.rows if r[3] in ("→", "←", "✕→")]
        dels = [r for r in todo if r[3] == "✕→"]
        if dels and QMessageBox.question(self, "Synchronizacja", f"Usunąć {len(dels)} elementów po prawej stronie "
                                         "(do kosza)?") != QMessageBox.Yes:
            return
        L, R = self.left.text(), self.right.text()
        dlg = QProgressDialog("Synchronizacja…", "Przerwij", 0, len(todo), self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(200)
        errors = []
        for k, (rel, x, y, act) in enumerate(todo):
            if dlg.wasCanceled():
                break
            dlg.setValue(k)
            dlg.setLabelText(rel)
            QApplication.processEvents()
            try:
                if act == "✕→":
                    from PySide6.QtCore import QFile
                    t = os.path.join(R, rel)
                    if os.path.lexists(t):          # zawartość usuniętego już folderu pomijamy
                        QFile.moveToTrash(t)
                    continue
                src, dst = (os.path.join(L, rel), os.path.join(R, rel)) if act == "→" else (os.path.join(R, rel), os.path.join(L, rel))
                if os.path.isdir(src):
                    os.makedirs(dst, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(src, dst)
            except OSError as e:
                errors.append(f"{rel}: {e}")
        dlg.setValue(len(todo))
        self.win.refresh_panels()
        if errors:
            QMessageBox.warning(self, "Synchronizacja", "Błędy:\n" + "\n".join(errors[:20]))
        self.compare()
        self.info.setText(self.info.text() + "   ✔ zsynchronizowano")
