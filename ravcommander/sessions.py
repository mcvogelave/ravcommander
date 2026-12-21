"""Sesje (wersja 1.7): zapisane zestawy zakładek i folderów obu paneli, przełączane jednym kliknięciem.

Przykład: sesja „Amiga” – lewy panel: dyski .hdf i WHDLoad, prawy: ~/Amiberry; sesja „Projekty” – kod i dokumenty.
Sesje są w ~/.config/rav-commander/config.json pod kluczem "sessions" (kolejność = kolejność w menu).
Menu: Przejdź → Sesje. Ctrl+Alt+S zapisuje bieżący układ jako sesję, Ctrl+Alt+1 … 9 przełącza na sesję 1–9.
"""
import time

from PySide6.QtGui import QIcon, QKeySequence
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
    QVBoxLayout,
)


def _list(win):
    s = win.config.get("sessions")
    if not isinstance(s, list):
        s = []
    return s


def _save(win, sessions):
    win.config["sessions"] = sessions
    win.config.save()


def capture(win):
    """Bieżący układ obu paneli: zakładki, bieżąca zakładka, widok."""
    def side(p):
        return {"tabs": p.tab_paths(), "tab": p.tabs.currentIndex(), "view": p.view_mode if p.view_mode != "preview"
                else "details"}
    return {"left": side(win.left), "right": side(win.right), "active": "right" if win.active is win.right else "left",
            "saved": int(time.time())}


def describe(s):
    def side(d):
        tabs = d.get("tabs") or []
        from pathlib import Path
        names = [Path(t).name or t for t in tabs[:3]]
        return ", ".join(names) + (f" +{len(tabs) - 3}" if len(tabs) > 3 else "")
    return f"L: {side(s.get('left', {}))}   ·   P: {side(s.get('right', {}))}"


def apply(win, s):
    """Przełącza oba panele na zakładki z sesji. Zakładki pokazujemy, gdy jest ich więcej niż jedna."""
    for panel, key, act in ((win.left, "left", win.act_tabs_l), (win.right, "right", win.act_tabs_r)):
        d = s.get(key) or {}
        tabs = d.get("tabs") or []
        if not tabs:
            continue
        if d.get("view") and d["view"] != panel.view_mode:
            panel.set_view(d["view"])
        panel.replace_tabs(tabs, d.get("tab", 0))
        if len(tabs) > 1 and not act.isChecked():
            act.setChecked(True)
    target = win.right if s.get("active") == "right" else win.left
    win.set_active(target)
    target.focus_view()
    win.update_panel_previews()
    win.statusBar().showMessage(f"Sesja: {s.get('name', '')}", 3000)


def switch(win, index):
    sessions = _list(win)
    if 0 <= index < len(sessions):
        apply(win, sessions[index])
        win.config["last_session"] = sessions[index].get("name")
        win.config.save()
    else:
        win.statusBar().showMessage(f"Nie ma sesji nr {index + 1} (Przejdź → Sesje)", 3000)


def save_current(win):
    sessions = _list(win)
    names = [s.get("name", "") for s in sessions]
    last = win.config.get("last_session") or ""
    name, ok = QInputDialog.getItem(win, "Zapisz sesję", "Nazwa sesji (istniejąca zostanie nadpisana):",
                                    names or [""], names.index(last) if last in names else 0, True)
    name = (name or "").strip()
    if not ok or not name:
        return
    s = dict(capture(win), name=name)
    if name in names:
        sessions[names.index(name)] = s
    else:
        sessions.append(s)
    _save(win, sessions)
    win.config["last_session"] = name
    win.config.save()
    win.statusBar().showMessage(f"Zapisano sesję „{name}” ({describe(s)})", 4000)


class ManageDialog(QDialog):
    """Lista sesji: przełącz, zmień nazwę, usuń, przesuń wyżej/niżej, nadpisz bieżącym układem."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Sesje")
        self.resize(620, 360)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _it: self._open())
        btns = QVBoxLayout()
        for text, icon, slot in (("Przełącz", "go-jump", self._open), ("Nadpisz bieżącym", "document-save", self._overwrite),
                                 ("Zmień nazwę…", "edit-rename", self._rename), ("Wyżej", "go-up", lambda: self._move(-1)),
                                 ("Niżej", "go-down", lambda: self._move(1)), ("Usuń", "edit-delete", self._delete)):
            b = QPushButton(QIcon.fromTheme(icon), text)
            b.clicked.connect(slot)
            btns.addWidget(b)
        btns.addStretch(1)
        row = QHBoxLayout()
        row.addWidget(self.list, 1)
        row.addLayout(btns)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(row)
        lay.addWidget(bb)
        self._fill()

    def _fill(self, sel=0):
        self.list.clear()
        for i, s in enumerate(_list(self.win)):
            key = f"   (Ctrl+Alt+{i + 1})" if i < 9 else ""
            it = QListWidgetItem(f"{s.get('name', '?')}{key}\n    {describe(s)}")
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(max(0, min(sel, self.list.count() - 1)))

    def _row(self):
        return self.list.currentRow()

    def _open(self):
        if self._row() >= 0:
            switch(self.win, self._row())
            self.accept()

    def _overwrite(self):
        r = self._row()
        sessions = _list(self.win)
        if 0 <= r < len(sessions):
            sessions[r] = dict(capture(self.win), name=sessions[r].get("name"))
            _save(self.win, sessions)
            self._fill(r)

    def _rename(self):
        r = self._row()
        sessions = _list(self.win)
        if 0 <= r < len(sessions):
            name, ok = QInputDialog.getText(self, "Zmień nazwę", "Nowa nazwa:", text=sessions[r].get("name", ""))
            if ok and name.strip():
                sessions[r]["name"] = name.strip()
                _save(self.win, sessions)
                self._fill(r)

    def _move(self, d):
        r = self._row()
        sessions = _list(self.win)
        if 0 <= r < len(sessions) and 0 <= r + d < len(sessions):
            sessions[r], sessions[r + d] = sessions[r + d], sessions[r]
            _save(self.win, sessions)
            self._fill(r + d)

    def _delete(self):
        r = self._row()
        sessions = _list(self.win)
        if 0 <= r < len(sessions):
            if QMessageBox.question(self, "Usuń sesję", f"Usunąć sesję „{sessions[r].get('name')}”?") \
                    == QMessageBox.Yes:
                del sessions[r]
                _save(self.win, sessions)
                self._fill(r)


def fill_menu(win, menu):
    """Menu Przejdź → Sesje (budowane przy każdym otwarciu)."""
    menu.clear()
    sessions = _list(win)
    for i, s in enumerate(sessions):
        # skrót tylko jako tekst – prawdziwe skróty są w install_shortcuts (dwa takie same = konflikt w Qt)
        a = menu.addAction(QIcon.fromTheme("view-list-tree"), s.get("name", "?") + (f"\tCtrl+Alt+{i + 1}" if i < 9 else ""))
        a.setToolTip(describe(s))
        a.triggered.connect(lambda _=False, k=i: switch(win, k))
    if not sessions:
        menu.addAction("(brak sesji – zapisz bieżący układ)").setEnabled(False)
    menu.addSeparator()
    menu.addAction(QIcon.fromTheme("document-save"), "Zapisz bieżący układ jako sesję…\tCtrl+Alt+S",
                   lambda: save_current(win))
    menu.addAction(QIcon.fromTheme("configure"), "Zarządzaj sesjami…", lambda: ManageDialog(win).exec())


def install_shortcuts(win):
    """Skróty działające zawsze (nie tylko przy otwartym menu)."""
    from PySide6.QtGui import QAction
    a = QAction(win)
    a.setShortcut(QKeySequence("Ctrl+Alt+S"))
    a.triggered.connect(lambda: save_current(win))
    win.addAction(a)
    for i in range(9):
        a = QAction(win)
        a.setShortcut(QKeySequence(f"Ctrl+Alt+{i + 1}"))
        a.triggered.connect(lambda _=False, k=i: switch(win, k))
        win.addAction(a)
