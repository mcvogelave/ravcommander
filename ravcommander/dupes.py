"""Szukanie duplikatów (wersja 1.4, Narzędzia → Szukaj duplikatów…, Ctrl+Shift+D).

Jak szukamy (szybko i pewnie):
1. zbieramy pliki i grupujemy je po rozmiarze (inny rozmiar = na pewno różne),
2. w grupach liczymy skrót z pierwszych 64 KB,
3. tylko pasujące porównujemy skrótem BLAKE2 z całości.
Pliki puste i dowiązania pomijamy, a twarde dowiązania (ten sam i-węzeł) liczymy raz.

Wynik: grupy jednakowych plików. Można zaznaczyć „wszystkie oprócz najstarszego / najnowszego /
pierwszego” i przenieść zaznaczone do kosza – program nie pozwoli usunąć wszystkich kopii z grupy.
"""
import fnmatch
import hashlib
import os
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu,
    QMessageBox, QProgressBar, QPushButton, QSpinBox, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)

from .fileops import human_size

PARTIAL = 64 * 1024


def _hash(path, limit=None):
    h = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as f:
        if limit:
            h.update(f.read(limit))
        else:
            while chunk := f.read(1 << 20):
                h.update(chunk)
    return h.digest()


def find_duplicates(roots, recursive=True, hidden=False, min_size=1, patterns=(), progress=None, cancel=None):
    """Zwraca listę grup [[ścieżka, …], …] (posortowane: największe marnotrawstwo najpierw).
    progress(etap, zrobione, razem, tekst); cancel() -> True przerywa."""
    cancel = cancel or (lambda: False)
    progress = progress or (lambda *a: None)
    by_size = {}
    seen = set()
    count = 0
    for root in roots:
        for dp, dirs, files in os.walk(root):
            if cancel():
                return []
            if not hidden:
                dirs[:] = [d for d in dirs if not d.startswith(".")]
            if not recursive:
                dirs[:] = []
            for f in files:
                if not hidden and f.startswith("."):
                    continue
                if patterns and not any(fnmatch.fnmatch(f.casefold(), p) for p in patterns):
                    continue
                p = os.path.join(dp, f)
                try:
                    st = os.lstat(p)
                except OSError:
                    continue
                if not os.path.isfile(p) or os.path.islink(p) or st.st_size < max(1, min_size):
                    continue
                ino = (st.st_dev, st.st_ino)
                if ino in seen:
                    continue
                seen.add(ino)
                by_size.setdefault(st.st_size, []).append(p)
                count += 1
                if count % 500 == 0:
                    progress(0, count, 0, dp)
    candidates = [g for g in by_size.values() if len(g) > 1]
    total = sum(len(g) for g in candidates)
    done = 0
    groups = []
    for files in candidates:
        if cancel():
            return []
        size = os.path.getsize(files[0]) if files else 0
        part = {}
        for p in files:
            try:
                part.setdefault(_hash(p, PARTIAL), []).append(p)
            except OSError:
                pass
            done += 1
            progress(1, done, total, p)
        for same in part.values():
            if len(same) < 2:
                continue
            if size <= PARTIAL:
                groups.append(same)
                continue
            full = {}
            for p in same:
                if cancel():
                    return []
                try:
                    full.setdefault(_hash(p), []).append(p)
                except OSError:
                    pass
                progress(2, done, total, p)
            groups += [g for g in full.values() if len(g) > 1]
    groups.sort(key=lambda g: -os.path.getsize(g[0]) * (len(g) - 1))
    return groups


class _Sig(QObject):
    progress = Signal(int, int, int, str)
    done = Signal(object, float)


class DuplicatesDialog(QDialog):
    def __init__(self, win):
        super().__init__(win, Qt.Window)
        self.win = win
        self.setWindowTitle("Szukaj duplikatów – Rav Commander")
        self.resize(900, 600)
        self._cancel = False
        self._running = False
        self.where = QLineEdit(win.active.path)
        pick = QPushButton("…")
        pick.setFixedWidth(32)
        pick.clicked.connect(self._pick)
        wr = QHBoxLayout()
        wr.addWidget(self.where, 1)
        wr.addWidget(pick)
        self.cb_other = QCheckBox(f"także folder drugiego panelu ({win.other.path})")
        self.cb_other.setChecked(win.other.path != win.active.path and not str(win.other.path).startswith("remote:"))
        self.cb_sub = QCheckBox("Podfoldery")
        self.cb_sub.setChecked(True)
        self.cb_hidden = QCheckBox("Także ukryte")
        self.pattern = QLineEdit("*")
        self.pattern.setToolTip("Wzorce oddzielone spacją, np. *.jpg *.png albo *.adf *.d64")
        self.min_kb = QSpinBox()
        self.min_kb.setRange(0, 10_000_000)
        self.min_kb.setSuffix(" KB")
        self.min_kb.setValue(1)
        self.min_kb.setToolTip("Mniejsze pliki pomijamy (0 = wszystkie niepuste)")
        form = QFormLayout()
        form.addRow("Szukaj w:", wr)
        form.addRow("", self.cb_other)
        opts = QHBoxLayout()
        opts.addWidget(self.cb_sub)
        opts.addWidget(self.cb_hidden)
        opts.addWidget(QLabel("   Najmniejszy plik:"))
        opts.addWidget(self.min_kb)
        opts.addStretch(1)
        form.addRow("", opts)
        form.addRow("Nazwy:", self.pattern)
        self.b_go = QPushButton(QIcon.fromTheme("edit-find"), "Szukaj")
        self.b_go.setDefault(True)
        self.b_go.clicked.connect(self.start)
        self.bar = QProgressBar()
        self.bar.hide()
        self.status = QLabel()
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Plik", "Folder", "Zmieniony"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tree.setColumnWidth(0, 300)
        self.tree.itemDoubleClicked.connect(self._go)
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.b_mark = QPushButton(QIcon.fromTheme("edit-select"), "Zaznacz…")
        mm = QMenu(self)
        mm.addAction("Wszystkie oprócz najstarszego w grupie", lambda: self.mark("oldest"))
        mm.addAction("Wszystkie oprócz najnowszego w grupie", lambda: self.mark("newest"))
        mm.addAction("Wszystkie oprócz pierwszego w grupie", lambda: self.mark("first"))
        mm.addAction(f"Wszystkie w drugim panelu ({Path(win.other.path).name or win.other.path})",
                     lambda: self.mark("other"))
        mm.addSeparator()
        mm.addAction("Odznacz wszystko", lambda: self.mark(None))
        self.b_mark.setMenu(mm)
        self.b_trash = QPushButton(QIcon.fromTheme("user-trash"), "Do kosza")
        self.b_trash.clicked.connect(self.trash)
        self.b_show = QPushButton(QIcon.fromTheme("go-jump"), "Pokaż w panelu")
        self.b_show.clicked.connect(lambda: self._go(self.tree.currentItem()))
        bottom = QHBoxLayout()
        for b in (self.b_mark, self.b_trash, self.b_show):
            bottom.addWidget(b)
        bottom.addStretch(1)
        close = QPushButton("Zamknij")
        close.clicked.connect(self.close)
        bottom.addWidget(close)
        top = QHBoxLayout()
        top.addLayout(form, 1)
        top.addWidget(self.b_go, 0, Qt.AlignTop)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.bar)
        lay.addWidget(self.status)
        lay.addWidget(self.tree, 1)
        lay.addLayout(bottom)
        self._sig = _Sig(self)
        self._sig.progress.connect(self._progress, Qt.QueuedConnection)
        self._sig.done.connect(self._done, Qt.QueuedConnection)
        self._last_emit = 0
        self._update_buttons()

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Szukaj w", self.where.text())
        if d:
            self.where.setText(d)

    # ------------------------------------------------------------ szukanie
    def start(self):
        if self._running:
            self._cancel = True
            return
        roots = [self.where.text().strip()]
        if self.cb_other.isChecked():
            roots.append(self.win.other.path)
        roots = [r for r in dict.fromkeys(roots) if r and os.path.isdir(r)]
        # folder wewnątrz drugiego nie jest potrzebny (pliki byłyby liczone raz i tak, ale szybciej bez niego)
        roots = [r for r in roots if not any(r != o and Path(r).is_relative_to(o) for o in roots)]
        if not roots:
            self.status.setText("Podaj istniejący folder.")
            return
        self.tree.clear()
        self._cancel = False
        self._running = True
        self.b_go.setText("Przerwij")
        self.bar.show()
        self.bar.setRange(0, 0)
        pats = [p.casefold() for p in self.pattern.text().split() if p and p != "*"]
        args = dict(recursive=self.cb_sub.isChecked(), hidden=self.cb_hidden.isChecked(),
                    min_size=self.min_kb.value() * 1024, patterns=pats)
        t0 = time.monotonic()

        def prog(stage, done, total, text):
            now = time.monotonic()
            if now - self._last_emit > 0.1:
                self._last_emit = now
                self._sig.progress.emit(stage, done, total, text)

        def work():
            try:
                groups = find_duplicates(roots, progress=prog, cancel=lambda: self._cancel, **args)
            except Exception as e:                    # noqa: BLE001
                groups = e
            self._sig.done.emit(groups, time.monotonic() - t0)
        threading.Thread(target=work, daemon=True).start()

    def _progress(self, stage, done, total, text):
        if stage == 0:
            self.status.setText(f"Zbieram pliki… {done}   {text}")
        else:
            self.bar.setRange(0, max(1, total))
            self.bar.setValue(done)
            self.status.setText(("Porównuję początki plików… " if stage == 1 else "Porównuję całe pliki… ")
                                + Path(text).name)

    def _done(self, groups, secs):
        self._running = False
        self.b_go.setText("Szukaj")
        self.bar.hide()
        if isinstance(groups, Exception):
            self.status.setText(f"Błąd: {groups}")
            return
        if self._cancel:
            self.status.setText("Przerwano.")
            return
        self.tree.blockSignals(True)
        wasted = 0
        bold = QFont()
        bold.setBold(True)
        for g in groups:
            try:
                size = os.path.getsize(g[0])
            except OSError:
                continue
            wasted += size * (len(g) - 1)
            head = QTreeWidgetItem([f"{len(g)} × {human_size(size)}", Path(g[0]).name, ""])
            head.setFont(0, bold)
            head.setFirstColumnSpanned(False)
            self.tree.addTopLevelItem(head)
            for p in sorted(g):
                try:
                    mt = os.path.getmtime(p)
                except OSError:
                    mt = 0
                it = QTreeWidgetItem([Path(p).name, str(Path(p).parent), time.strftime("%d.%m.%Y %H:%M",
                                                                                     time.localtime(mt))])
                it.setData(0, Qt.UserRole, p)
                it.setData(2, Qt.UserRole, mt)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(0, Qt.Unchecked)
                it.setToolTip(0, p)
                head.addChild(it)
            head.setExpanded(True)
        self.tree.blockSignals(False)
        if groups:
            self.status.setText(f"Grup duplikatów: {len(groups)} · zbędne kopie zajmują {human_size(wasted)} · "
                                f"czas {secs:.1f} s. Zaznacz kopie do usunięcia (pole wyboru albo „Zaznacz…”).")
        else:
            self.status.setText(f"Nie znaleziono duplikatów ({secs:.1f} s).")
        self._update_buttons()

    # ------------------------------------------------------------ zaznaczanie
    def _files(self):
        for i in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(i)
            yield head, [head.child(j) for j in range(head.childCount())]

    def mark(self, mode):
        self.tree.blockSignals(True)
        for _head, kids in self._files():
            if not kids:
                continue
            if mode is None:
                keep = set(kids)
                checked = set()
            elif mode == "other":
                other = self.win.other.path
                checked = {k for k in kids if Path(k.data(0, Qt.UserRole)).is_relative_to(other)}
                if len(checked) == len(kids):              # wszystkie w drugim panelu: zostaw jeden
                    checked.discard(kids[0])
                keep = set(kids) - checked
            else:
                if mode == "oldest":
                    keeper = min(kids, key=lambda k: k.data(2, Qt.UserRole))
                elif mode == "newest":
                    keeper = max(kids, key=lambda k: k.data(2, Qt.UserRole))
                else:
                    keeper = kids[0]
                checked = set(kids) - {keeper}
            for k in kids:
                k.setCheckState(0, Qt.Checked if k in checked else Qt.Unchecked)
        self.tree.blockSignals(False)
        self._update_buttons()

    def _item_changed(self, it, col):
        if col != 0 or it.parent() is None:
            return
        head = it.parent()
        kids = [head.child(j) for j in range(head.childCount())]
        if all(k.checkState(0) == Qt.Checked for k in kids):
            self.tree.blockSignals(True)
            it.setCheckState(0, Qt.Unchecked)                    # zawsze zostaje choć jedna kopia
            self.tree.blockSignals(False)
            self.status.setText("Z każdej grupy zostaje przynajmniej jeden plik – nie można zaznaczyć wszystkich.")
        self._update_buttons()

    def checked(self):
        return [k for _h, kids in self._files() for k in kids if k.checkState(0) == Qt.Checked]

    def _update_buttons(self):
        n = len(self.checked())
        size = 0
        for k in self.checked():
            try:
                size += os.path.getsize(k.data(0, Qt.UserRole))
            except OSError:
                pass
        self.b_trash.setText(f"Do kosza ({n})" if n else "Do kosza")
        self.b_trash.setToolTip(f"Zaznaczone kopie: {n}, razem {human_size(size)}")
        self.b_trash.setEnabled(n > 0)
        has = self.tree.topLevelItemCount() > 0
        self.b_mark.setEnabled(has)
        self.b_show.setEnabled(has)

    # ------------------------------------------------------------ działania
    def trash(self):
        from PySide6.QtCore import QFile
        from .fileops import _trash_fallback
        items = self.checked()
        if not items:
            return
        if QMessageBox.question(self, "Duplikaty", f"Przenieść {len(items)} zaznaczonych kopii do kosza?\n"
                                "W każdej grupie zostaje co najmniej jeden plik.") != QMessageBox.Yes:
            return
        errors = []
        self.tree.blockSignals(True)
        for it in items:
            p = Path(it.data(0, Qt.UserRole))
            res = QFile.moveToTrash(str(p))
            ok = res[0] if isinstance(res, tuple) else res
            if not ok:
                ok = _trash_fallback(p)
            if ok:
                head = it.parent()
                head.removeChild(it)
                if head.childCount() < 2:
                    self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(head))
            else:
                errors.append(p.name)
        self.tree.blockSignals(False)
        self._update_buttons()
        self.win.refresh_panels()
        self.status.setText(f"Przeniesiono do kosza: {len(items) - len(errors)}"
                            + (f", błędy: {', '.join(errors[:5])}" if errors else ""))

    def _go(self, it):
        if it is None:
            return
        p = it.data(0, Qt.UserRole) or (it.child(0).data(0, Qt.UserRole) if it.childCount() else None)
        if p:
            self.win.active.set_path(str(Path(p).parent), select=Path(p).name)
            self.win.activateWindow()

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if it is None or not it.data(0, Qt.UserRole):
            return
        m = QMenu(self)
        m.addAction(QIcon.fromTheme("go-jump"), "Pokaż w panelu", lambda: self._go(it))
        m.addAction(QIcon.fromTheme("document-open"), "Otwórz", lambda: self._open(it))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _open(self, it):
        from .openwith import open_default
        open_default(it.data(0, Qt.UserRole), self)

    def closeEvent(self, e):
        self._cancel = True
        super().closeEvent(e)
