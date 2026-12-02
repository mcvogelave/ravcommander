"""Płaska lista (od 1.3): wszystkie pliki z bieżącego folderu i jego podfolderów w jednej liście,
bez podziału na katalogi (jak „Branch view” w Total Commanderze, Ctrl+B).

Lista ma kolumny Nazwa, Folder (względny), Rozmiar, Zmodyfikowany i sortuje się kliknięciem w nagłówek.
Spis robi wątek w tle porcjami, więc duże drzewa nie zamrażają okna. Zaznaczenie działa z F5/F6/F8,
Enter otwiera plik, Backspace albo Ctrl+B wraca do zwykłego widoku.
"""
import os
import threading
import time

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QIcon, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTreeView

from .fileops import human_size

LIMIT = 300000
ROLE_PATH = Qt.UserRole + 1
ROLE_SORT = Qt.UserRole + 2


class _Signals(QObject):
    batch = Signal(int, list)          # numer skanu, [(ścieżka, względny folder, nazwa, rozmiar, mtime)]
    done = Signal(int, int, bool)      # numer skanu, liczba plików, czy ucięto


class _SortModel(QStandardItemModel):
    pass


class FlatView(QTreeView):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.root = None
        self._scan_id = 0
        self._stop = threading.Event()
        self.model_ = _SortModel(0, 4, self)
        self.model_.setHorizontalHeaderLabels(["Nazwa", "Folder", "Rozmiar", "Zmodyfikowany"])
        self.model_.setSortRole(ROLE_SORT)
        self.setModel(self.model_)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setSortingEnabled(True)
        self.sortByColumn(1, Qt.AscendingOrder)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setDragEnabled(False)
        h = self.header()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setSectionResizeMode(1, QHeaderView.Interactive)
        h.setStretchLastSection(False)
        self.setColumnWidth(1, 150)
        self.setColumnWidth(2, 90)
        self.setColumnWidth(3, 130)
        self.sig = _Signals(self)
        self.sig.batch.connect(self._add, Qt.QueuedConnection)
        self.sig.done.connect(self._done, Qt.QueuedConnection)
        self.doubleClicked.connect(self._open)
        self.status_text = ""

    # ------------------------------------------------------------ spis w tle
    def load(self, root, show_hidden=False):
        self._stop.set()
        self._stop = threading.Event()
        self._scan_id += 1
        self.root = root
        self.model_.removeRows(0, self.model_.rowCount())
        self.setSortingEnabled(False)
        self.status_text = "Szukam plików…"
        self.panel.status.setText("📄 Płaska lista: " + self.status_text)
        t = threading.Thread(target=self._scan, args=(self._scan_id, root, show_hidden, self._stop), daemon=True)
        t.start()

    def stop(self):
        self._stop.set()

    def _scan(self, sid, root, show_hidden, stop):
        batch, n, last = [], 0, time.monotonic()
        cut = False
        for d, dirs, files in os.walk(root, onerror=lambda e: None):
            if stop.is_set():
                return
            if not show_hidden:
                dirs[:] = [x for x in dirs if not x.startswith(".")]
            dirs.sort(key=str.casefold)
            rel = os.path.relpath(d, root)
            rel = "" if rel == "." else rel
            for f in files:
                if not show_hidden and f.startswith("."):
                    continue
                p = os.path.join(d, f)
                try:
                    st = os.lstat(p)
                except OSError:
                    continue
                batch.append((p, rel, f, st.st_size, st.st_mtime))
                n += 1
                if n >= LIMIT:
                    cut = True
                    break
            if cut:
                break
            if len(batch) >= 2000 or (batch and time.monotonic() - last > 0.3):
                self.sig.batch.emit(sid, batch)
                batch, last = [], time.monotonic()
        if batch:
            self.sig.batch.emit(sid, batch)
        self.sig.done.emit(sid, n, cut)

    def _add(self, sid, rows):
        if sid != self._scan_id:
            return
        from .filepanel import mime_icon
        for p, rel, name, size, mtime in rows:
            it_name = QStandardItem(mime_icon(p), name)
            it_name.setData(p, ROLE_PATH)
            it_name.setData(name.casefold(), ROLE_SORT)
            it_rel = QStandardItem(rel or ".")
            it_rel.setData((rel.casefold() + "/" + name.casefold()), ROLE_SORT)
            it_size = QStandardItem(human_size(size))
            it_size.setData(size, ROLE_SORT)
            it_size.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it_date = QStandardItem(time.strftime("%d.%m.%Y  %H:%M", time.localtime(mtime)))
            it_date.setData(mtime, ROLE_SORT)
            self.model_.appendRow([it_name, it_rel, it_size, it_date])
        self.panel.status.setText(f"📄 Płaska lista: {self.model_.rowCount()} plików…")

    def _done(self, sid, n, cut):
        if sid != self._scan_id:
            return
        self.setSortingEnabled(True)
        self.sortByColumn(self.header().sortIndicatorSection(), self.header().sortIndicatorOrder())
        if self.model_.rowCount() and not self.currentIndex().isValid():
            self.setCurrentIndex(self.model_.index(0, 0))
        total = sum(self.model_.item(r, 2).data(ROLE_SORT) or 0 for r in range(self.model_.rowCount()))
        self.status_text = (f"{n} plików, {human_size(total)}" + (f" (pokazano pierwsze {LIMIT})" if cut else "")
                            + " · Backspace / Ctrl+B = zwykły widok")
        self.panel.status.setText("📄 Płaska lista: " + self.status_text)

    # ------------------------------------------------------------ dla panelu
    def path_at(self, idx):
        if not idx.isValid():
            return None
        return self.model_.item(idx.row(), 0).data(ROLE_PATH)

    def selected_paths(self):
        rows = sorted({i.row() for i in self.selectionModel().selectedRows(0)})
        if not rows and self.currentIndex().isValid():
            rows = [self.currentIndex().row()]
        return [self.model_.item(r, 0).data(ROLE_PATH) for r in rows]

    def current_path(self):
        return self.path_at(self.currentIndex())

    def _open(self, idx):
        p = self.path_at(idx)
        if p:
            from pathlib import Path
            self.panel.open_path(Path(p))

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            self._open(self.currentIndex())
        elif k == Qt.Key_Backspace:
            self.panel.set_flat(False)
        elif k in (Qt.Key_Tab, Qt.Key_Backtab) and not e.modifiers() & Qt.ControlModifier:
            self.panel.switch_requested.emit()
        elif k == Qt.Key_Insert:
            idx = self.currentIndex()
            if idx.isValid():
                self.selectionModel().select(idx, self.selectionModel().SelectionFlag.Toggle
                                             | self.selectionModel().SelectionFlag.Rows)
                nxt = self.model_.index(idx.row() + 1, 0)
                if nxt.isValid():
                    self.selectionModel().setCurrentIndex(nxt, self.selectionModel().SelectionFlag.NoUpdate)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.panel.focused.emit(self.panel)

    def contextMenuEvent(self, e):
        self.panel.context_menu_requested.emit(e.globalPos())
