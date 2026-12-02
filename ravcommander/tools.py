"""Narzędzia z menu: szukanie plików, porównanie katalogów, sumy kontrolne, lista skrótów."""
import fnmatch
import hashlib
import os
import time
from pathlib import Path

from PySide6.QtCore import QModelIndex, QItemSelection, QItemSelectionModel, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from .fileops import human_size


# ============================================================================ zaznaczanie
def _rows(panel):
    m = panel.model
    root = panel.details.rootIndex()
    for r in range(m.rowCount(root)):
        i = m.index(r, 0, root)
        if panel.details.isRowHidden(r, root) or m.fileName(i) == "..":
            continue
        yield i


def select_where(panel, pred, select=True, clear=False):
    sm = panel.details.selectionModel()
    sel = QItemSelection()
    n = 0
    for i in _rows(panel):
        if pred(i):
            sel.select(i, i)
            n += 1
    flags = QItemSelectionModel.Rows | (QItemSelectionModel.Select if select else QItemSelectionModel.Deselect)
    if clear:
        flags |= QItemSelectionModel.Clear
    sm.select(sel, flags)
    panel.update_status()
    return n


def select_pattern(panel, pattern, select=True):
    pats = [p.strip() for p in pattern.replace(";", " ").split() if p.strip()] or ["*"]
    m = panel.model
    return select_where(panel, lambda i: any(fnmatch.fnmatch(m.fileName(i).lower(), p.lower()) for p in pats), select)


def invert_selection(panel):
    sm = panel.details.selectionModel()
    sel = QItemSelection()
    for i in _rows(panel):
        sel.select(i, i)
    sm.select(sel, QItemSelectionModel.Toggle | QItemSelectionModel.Rows)
    panel.update_status()


# ============================================================================ porównanie katalogów
def compare_dirs(win):
    """Zaznacza w obu panelach pliki, których brakuje po drugiej stronie albo są nowsze/inne."""
    a, b = win.left, win.right

    def info(panel):
        out = {}
        for i in _rows(panel):
            fi = panel.model.fileInfo(i)
            out[fi.fileName()] = (fi.isDir(), fi.size(), fi.lastModified().toSecsSinceEpoch())
        return out
    ia, ib = info(a), info(b)

    def differs(name, mine, other):
        o = other.get(name)
        if o is None:
            return True
        if mine[0] or o[0]:
            return False                       # foldery porównujemy tylko po nazwie
        return mine[1] != o[1] or mine[2] > o[2] + 2

    na = select_where(a, lambda i: differs(a.model.fileName(i), ia[a.model.fileName(i)], ib), clear=True)
    nb = select_where(b, lambda i: differs(b.model.fileName(i), ib[b.model.fileName(i)], ia), clear=True)
    same = len(ia) + len(ib) - na - nb
    win.statusBar().showMessage(f"Porównanie: zaznaczono {na} po lewej i {nb} po prawej "
                                f"(brak po drugiej stronie, nowsze albo inny rozmiar). Identycznych: {same // 2}", 8000)


# ============================================================================ szukanie
class SearchDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Szukaj plików")
        self.resize(720, 520)
        self.where = QLineEdit(win.active.path)
        pick = QPushButton("…")
        pick.setFixedWidth(32)
        pick.clicked.connect(self._pick)
        wr = QHBoxLayout()
        wr.addWidget(self.where, 1)
        wr.addWidget(pick)
        self.name = QLineEdit("*")
        self.name.setToolTip("Wzorce oddzielone spacją, np. *.mp3 *.flac")
        self.text = QLineEdit()
        self.text.setPlaceholderText("opcjonalnie: tekst wewnątrz pliku")
        self.case = QCheckBox("Rozróżniaj wielkość liter")
        self.sub = QCheckBox("Przeszukuj podfoldery")
        self.sub.setChecked(True)
        self.hidden = QCheckBox("Także ukryte")
        form = QFormLayout()
        form.addRow("Szukaj w:", wr)
        form.addRow("Nazwa:", self.name)
        form.addRow("Zawiera tekst:", self.text)
        opts = QHBoxLayout()
        for c in (self.sub, self.case, self.hidden):
            opts.addWidget(c)
        opts.addStretch(1)
        form.addRow("", opts)
        self.results = QListWidget()
        self.results.itemDoubleClicked.connect(self._go)
        self.status = QLabel()
        self.btn = QPushButton(QIcon.fromTheme("edit-find"), "Szukaj")
        self.btn.setDefault(True)
        self.btn.clicked.connect(self._toggle)
        go = QPushButton(QIcon.fromTheme("go-jump"), "Pokaż w panelu")
        go.clicked.connect(lambda: self.results.currentItem() and self._go(self.results.currentItem()))
        close = QPushButton("Zamknij")
        close.clicked.connect(self.close)
        br = QHBoxLayout()
        br.addWidget(self.status, 1)
        br.addWidget(go)
        br.addWidget(self.btn)
        br.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.results, 1)
        lay.addLayout(br)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.walk = None

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Szukaj w", self.where.text())
        if d:
            self.where.setText(d)

    def _toggle(self):
        if self.timer.isActive():
            self._stop("Przerwano")
            return
        self.results.clear()
        root = os.path.expanduser(self.where.text())
        self.pats = [p for p in self.name.text().split() if p] or ["*"]
        t = self.text.text()
        self.needle = (t if self.case.isChecked() else t.lower()).encode() if t else None
        self.walk = os.walk(root) if self.sub.isChecked() else iter([next(os.walk(root), (root, [], []))])
        self.found = self.scanned = 0
        self.t0 = time.monotonic()
        self.btn.setText("Stop")
        self.timer.start(0)

    def _match_name(self, n):
        n2 = n if self.case.isChecked() else n.lower()
        return any(fnmatch.fnmatchcase(n2, p if self.case.isChecked() else p.lower()) for p in self.pats)

    def _contains(self, path):
        try:
            if os.path.getsize(path) > 200 * 1024 * 1024:
                return False
            with open(path, "rb") as f:
                prev = b""
                while chunk := f.read(1 << 20):
                    data = prev + (chunk if self.case.isChecked() else chunk.lower())
                    if self.needle in data:
                        return True
                    prev = data[-len(self.needle):]
        except OSError:
            pass
        return False

    def _step(self):
        t = time.monotonic()
        try:
            while time.monotonic() - t < 0.04:
                root, dirs, files = next(self.walk)
                if not self.hidden.isChecked():
                    dirs[:] = [d for d in dirs if not d.startswith(".")]
                    files = [f for f in files if not f.startswith(".")]
                names = files if self.needle else files + dirs
                for n in names:
                    self.scanned += 1
                    if not self._match_name(n):
                        continue
                    p = os.path.join(root, n)
                    if self.needle and not self._contains(p):
                        continue
                    it = QListWidgetItem(QIcon.fromTheme("folder" if os.path.isdir(p) else "text-x-generic"), p)
                    self.results.addItem(it)
                    self.found += 1
        except StopIteration:
            self._stop("Gotowe")
            return
        self.status.setText(f"Szukanie… znaleziono {self.found}, sprawdzono {self.scanned}")

    def _stop(self, why):
        self.timer.stop()
        self.btn.setText("Szukaj")
        self.status.setText(f"{why}: znaleziono {self.found} w {time.monotonic() - self.t0:.1f} s")

    def _go(self, item):
        p = Path(item.text())
        self.win.active.set_path(str(p.parent), select=p.name)
        self.win.active.focus_view()

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


# ============================================================================ sumy kontrolne
class ChecksumDialog(QDialog):
    ALGOS = ("sha256", "md5", "sha1", "sha512")

    def __init__(self, win, paths):
        super().__init__(win)
        self.setWindowTitle("Suma kontrolna")
        self.resize(760, 300)
        self.paths = [p for p in paths if os.path.isfile(p)]
        self.table = QTableWidget(len(self.paths), 2)
        self.table.setHorizontalHeaderLabels(["Plik", "SHA-256"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.verify = QLineEdit()
        self.verify.setPlaceholderText("Wklej sumę do sprawdzenia (np. ze strony pobierania)")
        self.verify.textChanged.connect(self._check)
        self.result = QLabel()
        copy = QPushButton(QIcon.fromTheme("edit-copy"), "Kopiuj wszystko")
        copy.clicked.connect(self._copy)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Zamknij")
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.verify)
        lay.addWidget(self.result)
        row = QHBoxLayout()
        row.addWidget(copy)
        row.addStretch(1)
        row.addWidget(bb)
        lay.addLayout(row)
        for r, p in enumerate(self.paths):
            self.table.setItem(r, 0, QTableWidgetItem(Path(p).name))
            self.table.setItem(r, 1, QTableWidgetItem("liczenie…"))
        self.table.resizeColumnToContents(0)
        self._i, self._h, self._f = 0, None, None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.timer.start(0)

    def _step(self):
        """Liczy po kawałku, żeby duże pliki (ISO) nie zamrażały okna."""
        if self._i >= len(self.paths):
            self.timer.stop()
            self._check()
            return
        try:
            if self._f is None:
                self._f = open(self.paths[self._i], "rb")
                self._h = hashlib.sha256()
            t = time.monotonic()
            while time.monotonic() - t < 0.05:
                chunk = self._f.read(4 << 20)
                if not chunk:
                    self._f.close()
                    self.table.item(self._i, 1).setText(self._h.hexdigest())
                    self._f = None
                    self._i += 1
                    return
                self._h.update(chunk)
        except OSError as e:
            self.table.item(self._i, 1).setText(f"błąd: {e}")
            self._f = None
            self._i += 1

    def _check(self):
        v = self.verify.text().strip().lower()
        if not v:
            self.result.setText("")
            return
        hit = [self.table.item(r, 0).text() for r in range(self.table.rowCount())
               if self.table.item(r, 1).text().lower() == v]
        self.result.setText(f"✅ Zgadza się: {', '.join(hit)}" if hit else "❌ Żaden plik nie ma takiej sumy SHA-256")

    def _copy(self):
        QGuiApplication.clipboard().setText("\n".join(
            f"{self.table.item(r, 1).text()}  {self.table.item(r, 0).text()}" for r in range(self.table.rowCount())))

    def closeEvent(self, e):
        self.timer.stop()
        if self._f:
            self._f.close()
        super().closeEvent(e)


# ============================================================================ skróty
def shortcuts_dialog(win):
    rows = []
    for menu in win.menuBar().findChildren(type(win.menuBar().actions()[0].menu())):
        for a in menu.actions():
            if a.shortcut().toString() and a.text():
                rows.append((a.shortcut().toString(QKeySequence.NativeText), a.text().replace("&", ""), menu.title().replace("&", "")))
    seen = {r[0] for r in rows}
    for qa in win.qactions.values():
        for k in qa.shortcuts():
            s = k.toString(QKeySequence.NativeText)
            if s and s not in seen:
                rows.append((s, qa.text(), "Funkcje"))
                seen.add(s)
    d = QDialog(win)
    d.setWindowTitle("Skróty klawiszowe")
    d.resize(560, 600)
    t = QTableWidget(len(rows), 3)
    t.setHorizontalHeaderLabels(["Skrót", "Polecenie", "Menu"])
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
    for r, (k, txt, m) in enumerate(sorted(rows, key=lambda x: (x[2], x[0]))):
        for c, v in enumerate((k, txt, m)):
            t.setItem(r, c, QTableWidgetItem(v))
    f = QLineEdit()
    f.setPlaceholderText("Szukaj skrótu albo polecenia…")
    f.textChanged.connect(lambda s: [t.setRowHidden(r, s.lower() not in (t.item(r, 0).text() + t.item(r, 1).text()).lower())
                                     for r in range(t.rowCount())])
    lay = QVBoxLayout(d)
    lay.addWidget(f)
    lay.addWidget(t)
    d.exec()
