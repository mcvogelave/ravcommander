"""Porównywanie katalogów w panelach (wersja 1.4, Shift+F2).

Różnice są zaznaczone kolorami w obu panelach naraz, a pod panelami pojawia się pasek porównania
z podsumowaniem i przyciskami: Kopiuj → / ← Kopiuj / ⇄ Synchronizuj (jednym kliknięciem),
Odśwież i Zakończ. Opcje: „Podfoldery” (folder jest różny, gdy różni się coś w środku)
i „Zawartość” (pliki o tym samym rozmiarze i dacie porównujemy bajt po bajcie).

Rodzaje (`kind`):
  only  – brak po drugiej stronie (niebieski)
  newer – nowszy niż po drugiej stronie (zielony)
  older – starszy (szary tekst)
  diff  – inny, ale nie wiadomo, który lepszy: ta sama data, inny rozmiar/zawartość
          albo folder z różnicami w środku (pomarańczowy)
  same  – identyczny (bez koloru)

Kopiowanie używa zwykłego okna kopiowania z zasadą „zastąp tylko starsze”, więc niczego nowszego
nie nadpisze. Pliki „diff” (ta sama data) nie są kopiowane – trzeba zdecydować ręcznie.
Od 1.6 dwuklik na różniącym się pliku otwiera porównanie tekstowe (albo hex dla plików binarnych).
"""
import os
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QPushButton, QToolButton

from .sync import same_content

COLORS = {"only": QColor(70, 130, 230), "newer": QColor(60, 170, 80), "older": QColor(140, 140, 140),
          "diff": QColor(230, 140, 40)}
LABELS = {"only": "brak po drugiej stronie", "newer": "nowszy", "older": "starszy",
          "diff": "inny (ta sama data albo różnice w środku folderu)"}
TIME_SLACK = 2          # sekundy (FAT/zip zapisują czas co 2 s)


def _scan_top(root, skip_hidden):
    out = {}
    try:
        with os.scandir(root) as it:
            for e in it:
                if skip_hidden and e.name.startswith("."):
                    continue
                try:
                    if e.is_dir():
                        out[e.name] = ("dir", 0, 0)
                    else:
                        st = e.stat()
                        out[e.name] = ("file", st.st_size, int(st.st_mtime))
                except OSError:
                    pass
    except OSError:
        pass
    return out


def _file_kind(a, b, pa, pb, content):
    """Porównanie dwóch plików: zwraca rodzaj dla strony A."""
    if a[1] == b[1] and abs(a[2] - b[2]) <= TIME_SLACK:
        if content and not same_content(pa, pb):
            return "diff"
        return "same"
    if content and a[1] == b[1] and same_content(pa, pb):
        return "same"                    # te same bajty, inna data
    if a[2] > b[2] + TIME_SLACK:
        return "newer"
    if a[2] + TIME_SLACK < b[2]:
        return "older"
    return "diff"


def _walk(root, skip_hidden):
    """Wszystkie pliki pod folderem: ścieżka względna -> (typ, rozmiar, czas)."""
    out = {}
    for dp, dirs, files in os.walk(root):
        if skip_hidden:
            dirs[:] = [d for d in dirs if not d.startswith(".")]
        rel = os.path.relpath(dp, root)
        for d in dirs:
            out[os.path.normpath(os.path.join(rel, d))] = ("dir", 0, 0)
        for f in files:
            if skip_hidden and f.startswith("."):
                continue
            try:
                st = os.stat(os.path.join(dp, f))
                out[os.path.normpath(os.path.join(rel, f))] = ("file", st.st_size, int(st.st_mtime))
            except OSError:
                pass
    return out


def _dir_kinds(da, db, content, cancel):
    """Foldery o tej samej nazwie po obu stronach: (rodzaj A, rodzaj B). Folder z samymi nowszymi
    plikami po jednej stronie jest po tej stronie „newer”, po drugiej „older”; mieszanka = „diff”."""
    ta, tb = _walk(da, False), _walk(db, False)
    newer_a = newer_b = False
    for rel in set(ta) | set(tb):
        if cancel():
            return "same", "same"
        a, b = ta.get(rel), tb.get(rel)
        if a is None:
            newer_b = True
        elif b is None:
            newer_a = True
        elif a[0] == "file" and b[0] == "file":
            k = _file_kind(a, b, os.path.join(da, rel), os.path.join(db, rel), content)
            if k == "newer":
                newer_a = True
            elif k == "older":
                newer_b = True
            elif k == "diff":
                newer_a = newer_b = True
        if newer_a and newer_b:
            break
    if newer_a and newer_b:
        return "diff", "diff"
    if newer_a:
        return "newer", "older"
    if newer_b:
        return "older", "newer"
    return "same", "same"


def compare(left, right, recursive=False, content=False, skip_hidden=True, cancel=lambda: False):
    """Zwraca (rodzaje lewej strony, rodzaje prawej strony): słowniki nazwa -> rodzaj."""
    la, ra = _scan_top(left, skip_hidden), _scan_top(right, skip_hidden)
    kl, kr = {}, {}
    for name in set(la) | set(ra):
        if cancel():
            break
        a, b = la.get(name), ra.get(name)
        if a is None:
            kr[name] = "only"
            continue
        if b is None:
            kl[name] = "only"
            continue
        if a[0] != b[0]:                         # plik po jednej, folder po drugiej
            kl[name] = kr[name] = "diff"
        elif a[0] == "dir":
            if recursive:
                kl[name], kr[name] = _dir_kinds(os.path.join(left, name), os.path.join(right, name),
                                                content, cancel)
            else:
                kl[name] = kr[name] = "same"
        else:
            k = _file_kind(a, b, os.path.join(left, name), os.path.join(right, name), content)
            kl[name] = k
            kr[name] = {"newer": "older", "older": "newer"}.get(k, k)
    return kl, kr


class _Sig(QObject):
    done = Signal(object, object, int)


class CompareBar(QFrame):
    """Pasek pod panelami: wynik porównania i przyciski synchronizacji."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("CompareBar")
        self.setFrameShape(QFrame.StyledPanel)
        self.paths = (None, None)
        self.kinds = ({}, {})
        self._gen = 0
        self._busy = False
        self._cancel = False
        self._sig = _Sig(self)
        self._sig.done.connect(self._done, Qt.QueuedConnection)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 2, 6, 2)
        icon = QLabel()
        icon.setPixmap(QIcon.fromTheme("kompare", QIcon.fromTheme("view-split-left-right")).pixmap(20, 20))
        lay.addWidget(icon)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.RichText)
        lay.addWidget(self.summary, 1)
        cfg = win.config.get("compare_opts") or {}
        self.cb_rec = QCheckBox("Podfoldery")
        self.cb_rec.setToolTip("Zajrzyj do folderów o tej samej nazwie: folder jest różny, gdy coś w nim się różni")
        self.cb_rec.setChecked(cfg.get("recursive", True))
        self.cb_content = QCheckBox("Zawartość")
        self.cb_content.setToolTip("Pliki o tym samym rozmiarze porównuj bajt po bajcie (wolniej)")
        self.cb_content.setChecked(cfg.get("content", False))
        for cb in (self.cb_rec, self.cb_content):
            cb.toggled.connect(self._opts_changed)
            lay.addWidget(cb)
        self.b_right = QPushButton(QIcon.fromTheme("go-next"), "Kopiuj →")
        self.b_right.clicked.connect(lambda: self.copy("right"))
        self.b_left = QPushButton(QIcon.fromTheme("go-previous"), "← Kopiuj")
        self.b_left.clicked.connect(lambda: self.copy("left"))
        self.b_sync = QPushButton(QIcon.fromTheme("folder-sync", QIcon.fromTheme("view-refresh")), "⇄ Synchronizuj")
        self.b_sync.setToolTip("Kopiuje w obie strony: brakujące i nowsze pliki. Starszych nie nadpisuje.")
        self.b_sync.clicked.connect(lambda: self.copy("both"))
        self.b_sel = QPushButton(QIcon.fromTheme("edit-select"), "Zaznacz różnice")
        self.b_sel.clicked.connect(self.select_differences)
        b_ref = QToolButton(text="↻")
        b_ref.setIcon(QIcon.fromTheme("view-refresh"))
        b_ref.setToolTip("Porównaj jeszcze raz")
        b_ref.clicked.connect(self.run)
        b_close = QToolButton(text="✕")
        b_close.setIcon(QIcon.fromTheme("window-close"))
        b_close.setToolTip("Zakończ porównanie (Esc w pasku, albo Shift+F2 jeszcze raz)")
        b_close.clicked.connect(self.finish)
        for w in (self.b_right, self.b_left, self.b_sync, self.b_sel, b_ref, b_close):
            lay.addWidget(w)
        for p in (win.left, win.right):
            p.path_changed.connect(self._path_changed)

    # ------------------------------------------------------------ porównanie
    def _opts_changed(self, *_):
        self.win.config["compare_opts"] = {"recursive": self.cb_rec.isChecked(),
                                           "content": self.cb_content.isChecked()}
        self.win.config.save()
        self.run()

    def run(self):
        w = self.win
        left, right = w.left.path, w.right.path
        if str(left).startswith("remote:") or str(right).startswith("remote:"):
            w.statusBar().showMessage("Porównanie działa na zwykłych folderach – najpierw otwórz udział sieciowy.", 5000)
            return
        self.paths = (left, right)
        self._gen += 1
        gen = self._gen
        self._busy = True
        self._cancel = False
        self.summary.setText("Porównuję…")
        for b in (self.b_left, self.b_right, self.b_sync, self.b_sel):
            b.setEnabled(False)
        self.show()
        rec, content = self.cb_rec.isChecked(), self.cb_content.isChecked()
        skip_hidden = not w.config.get("show_hidden", False)

        def work():
            try:
                kl, kr = compare(left, right, rec, content, skip_hidden,
                                 cancel=lambda: self._cancel or gen != self._gen)
            except Exception:                      # noqa: BLE001 – np. folder zniknął w trakcie
                kl, kr = {}, {}
            self._sig.done.emit(kl, kr, gen)
        threading.Thread(target=work, daemon=True).start()

    def _done(self, kl, kr, gen):
        if gen != self._gen or not self.isVisible():
            return
        self._busy = False
        self.kinds = (kl, kr)
        self._apply_marks()
        self._update_summary()

    def _apply_marks(self):
        for panel, path, kinds in ((self.win.left, self.paths[0], self.kinds[0]),
                                   (self.win.right, self.paths[1], self.kinds[1])):
            panel.fs.set_marks({os.path.join(path, n): k for n, k in kinds.items() if k != "same"})

    def _count(self, kinds, *which):
        return sum(1 for k in kinds.values() if k in which)

    def _chip(self, kind, n, text):
        c = COLORS[kind].name()
        return f"<span style='background:{c}; color:white; padding:0 4px;'>&nbsp;{n}&nbsp;</span> {text}"

    def _update_summary(self):
        kl, kr = self.kinds
        same = self._count(kl, "same")
        parts = []
        for side, kinds, other in (("L", kl, "P"), ("P", kr, "L")):
            bits = []
            if n := self._count(kinds, "only"):
                bits.append(self._chip("only", n, f"brak w {other}"))
            if n := self._count(kinds, "newer"):
                bits.append(self._chip("newer", n, "nowsze"))
            if bits:
                parts.append(f"<b>{side}:</b> " + " ".join(bits))
        if n := self._count(kl, "diff"):
            parts.append(self._chip("diff", n, "inne – sprawdź ręcznie"))
        if not parts:
            parts = ["<b>Foldery są takie same</b>"]
        parts.append(f"<span style='color:gray'>identycznych: {same}</span>")
        self.summary.setText(" &nbsp;·&nbsp; ".join(parts))
        self.summary.setToolTip("Kolory w panelach:\n" + "\n".join(f"• {LABELS[k]}" for k in COLORS))
        nr = self._count(kl, "only", "newer")
        nl = self._count(kr, "only", "newer")
        self.b_right.setText(f"Kopiuj → ({nr})")
        self.b_left.setText(f"← Kopiuj ({nl})")
        self.b_right.setEnabled(nr > 0)
        self.b_left.setEnabled(nl > 0)
        self.b_sync.setEnabled(nr + nl > 0)
        self.b_sel.setEnabled(any(k != "same" for k in list(kl.values()) + list(kr.values())))

    def select_differences(self, quiet=False):
        from .tools import select_where
        res = []
        for panel, kinds in ((self.win.left, self.kinds[0]), (self.win.right, self.kinds[1])):
            res.append(select_where(panel, lambda i, p=panel, k=kinds: k.get(p.model.fileName(i), "same")
                                    in ("only", "newer", "diff"), clear=True))
        if not quiet:
            self.win.statusBar().showMessage(f"Zaznaczono różnice: {res[0]} po lewej, {res[1]} po prawej", 5000)

    # ------------------------------------------------------------ kopiowanie
    def copy(self, direction):
        from . import copyjob
        w = self.win
        jobs = []
        if direction in ("right", "both"):
            names = [n for n, k in self.kinds[0].items() if k in ("only", "newer")]
            if names:
                jobs.append(([os.path.join(self.paths[0], n) for n in sorted(names)], self.paths[1]))
        if direction in ("left", "both"):
            names = [n for n, k in self.kinds[1].items() if k in ("only", "newer")]
            if names:
                jobs.append(([os.path.join(self.paths[1], n) for n in sorted(names)], self.paths[0]))
        if not jobs:
            return
        if w.config.get("confirm_copy", True):
            desc = "\n".join(f"• {len(src)} elementów → {dst}" for src, dst in jobs)
            from . import fileops
            if not fileops.ask(w, "Synchronizacja", "Skopiować brakujące i nowsze pliki?\n\n" + desc
                               + "\n\nStarsze pliki nie zostaną nadpisane."):
                return
        self._pending = len(jobs)
        for src, dst in jobs:
            copyjob.start(w, src, dst, move=False, ask_overwrite=True, on_done=self._copied,
                          policy=copyjob.REPLACE_OLDER)

    def _copied(self, _n, _canceled):
        self._pending = getattr(self, "_pending", 1) - 1
        if self._pending <= 0:
            self.win.refresh_panels()
            if self.isVisible():
                self.run()

    # ------------------------------------------------------------ koniec
    def _path_changed(self, *_):
        if not self.isVisible():
            return
        if (self.win.left.path, self.win.right.path) != self.paths:
            self.finish()

    def open_pair(self, panel, path):
        """1.6: dwuklik na różniącym się pliku otwiera porównanie z plikiem o tej samej nazwie po drugiej stronie:
        tekstowe (textdiff), a dla plików binarnych – w hex. Zwraca True, gdy porównanie otwarto."""
        if not self.isVisible() or self._busy:
            return False
        side = 0 if panel is self.win.left else 1
        root, other_root = self.paths[side], self.paths[1 - side]
        if not root or os.path.dirname(os.path.abspath(path)) != os.path.abspath(root):
            return False
        name = os.path.basename(path)
        if self.kinds[side].get(name) not in ("newer", "older", "diff"):
            return False
        other = os.path.join(other_root, name)
        if not os.path.isfile(path) or not os.path.isfile(other):
            return False
        left, right = (path, other) if side == 0 else (other, path)
        from .textdiff import looks_binary
        if looks_binary(left) or looks_binary(right):
            from .hexview import open_compare
            open_compare(self.win, left, right)
        else:
            from .textdiff import open_text_compare
            open_text_compare(self.win, left, right)
        return True

    def finish(self):
        self._cancel = True
        self._gen += 1
        self.hide()
        self.kinds = ({}, {})
        for p in (self.win.left, self.win.right):
            p.fs.set_marks({})

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.finish()
            return
        super().keyPressEvent(e)


def toggle(win):
    """Shift+F2: zaczyna porównanie, a gdy pasek już jest – porównuje od nowa te same foldery
    albo kończy (gdy nic się nie zmieniło)."""
    bar = getattr(win, "compare_bar", None)
    if bar is None:
        bar = win.compare_bar = CompareBar(win)
        lay = win.centralWidget().layout()
        lay.insertWidget(1, bar)
    if bar.isVisible() and (win.left.path, win.right.path) == bar.paths and not bar._busy:
        bar.finish()
        return
    bar.run()
