"""Spis folderu albo dysku sieciowego (wersja 1.6, pomysł Rava).

Raz skanujesz folder, np. udział na drugim komputerze (Sieć, SFTP, Samba przez kio-fuse), i program zapisuje:
  * plik spisu <nazwa>.rcspis – gzip z JSON-em: nazwy, rozmiary i daty wszystkich plików i folderów,
  * drzewko <nazwa>.txt – czytelny spis jak z polecenia `tree`, z rozmiarami, do otwarcia w każdym edytorze.

Plik .rcspis otwiera się w panelu jak folder (ten sam mechanizm co archiwa i obrazy dysków: archive.py buduje
szkielet z pustych plików rzadkich), więc można go przeglądać, filtrować, sortować i szukać w nim, nawet gdy
tamten komputer jest wyłączony. Zawartości plików w spisie nie ma – kopiowanie z niego kończy się komunikatem.

Ten sam interfejs co disc.py/retro2.py: is_spis(), list_entries(), extract().
"""
import gzip
import json
import os
import socket
import stat
import time
from pathlib import Path

from .fileops import human_size
from .retro import ImageError

EXT = ".rcspis"
FORMAT = "rav-commander-spis"
MAGIC = b"\x1f\x8b"


# ============================================================================ plik spisu
def is_spis(path):
    path = str(path)
    if not path.lower().endswith(EXT) or not os.path.isfile(path):
        return False
    try:
        with open(path, "rb") as f:
            return f.read(2) == MAGIC
    except OSError:
        return False


def load(path):
    """Zwraca słownik spisu (nagłówek + entries: [[ścieżka, czy_folder, rozmiar, mtime], …])."""
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, EOFError) as e:
        raise ImageError(f"Uszkodzony plik spisu ({e}).")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ImageError("To nie jest spis Rav Commandera.")
    return data


def list_entries(path):
    return [(p, bool(d), int(s), float(m)) for p, d, s, m in load(path)["entries"]]


def extract(path, rels, dest, progress, cancel):
    raise ImageError("To tylko spis plików – samych plików w nim nie ma.\n"
                     "Żeby je skopiować, włącz tamten komputer i otwórz oryginalny folder.")


def save(path, header, entries):
    data = dict(header, format=FORMAT, version=1, entries=entries)
    tmp = str(path) + ".part"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def pliki(n):
    """1 plik, 2 pliki, 5 plików, 22 pliki, 12 plików."""
    if n == 1:
        return "1 plik"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} pliki"
    return f"{n} plików"


def folderow(n):
    if n == 1:
        return "1 folder"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} foldery"
    return f"{n} folderów"


# ============================================================================ skanowanie
def scan(root, progress, cancel, skip_hidden=False):
    """Przechodzi folder (bez wchodzenia w dowiązania). Zwraca (entries, liczba_błędów).
    progress(-1, tekst) co chwilę; cancel() -> True przerywa (InterruptedError). Działa w wątku."""
    root = os.path.abspath(root)
    entries, errors = [], 0
    stack = [""]
    last = 0.0
    files = 0
    while stack:
        rel_dir = stack.pop()
        if cancel():
            raise InterruptedError
        full = os.path.join(root, rel_dir) if rel_dir else root
        try:
            with os.scandir(full) as it:
                items = list(it)
        except OSError:
            errors += 1
            continue
        for e in items:
            if skip_hidden and e.name.startswith("."):
                continue
            rel = f"{rel_dir}/{e.name}" if rel_dir else e.name
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                errors += 1
                continue
            if stat.S_ISDIR(st.st_mode):
                entries.append([rel, 1, 0, int(st.st_mtime)])
                stack.append(rel)
            else:
                entries.append([rel, 0, st.st_size if stat.S_ISREG(st.st_mode) else 0, int(st.st_mtime)])
                files += 1
        now = time.monotonic()
        if now - last > 0.2:
            last = now
            progress(-1, f"{pliki(files)} · {rel_dir or Path(root).name}")
    return entries, errors


def guess_label(folder):
    """Nazwa spisu z adresu: …/kio-fuse-xyz/smb/serwer/udzial/x -> serwer-udzial-x, zwykły folder -> nazwa."""
    parts = Path(folder).parts
    for i, p in enumerate(parts):
        if p.startswith("kio-fuse-") and i + 2 < len(parts):
            rest = [x for x in parts[i + 2:] if x and "@" not in x] or list(parts[i + 2:])
            return "-".join(rest)[:80]
    return Path(folder).name or socket.gethostname()


# ============================================================================ drzewko .txt
def tree_text(header, entries):
    """Drzewko jak z `tree`: foldery pierwsze, przy folderach liczba plików i suma rozmiarów."""
    kids = {"": []}
    info = {}
    for p, d, s, m in entries:
        parent = p.rpartition("/")[0]
        kids.setdefault(parent, []).append(p)
        info[p] = (d, s, m)
        if d:
            kids.setdefault(p, [])
    totals = {}

    def total(p):                              # (liczba plików, rozmiar) w folderze, iteracyjnie
        order, st = [], [p]
        while st:
            x = st.pop()
            order.append(x)
            st.extend(c for c in kids.get(x, ()) if info[c][0])
        for x in reversed(order):
            n = sz = 0
            for c in kids.get(x, ()):
                d, s, _m = info[c]
                if d:
                    cn, cs = totals[c]
                    n, sz = n + cn, sz + cs
                else:
                    n, sz = n + 1, sz + s
            totals[x] = (n, sz)
        return totals[p]

    nfiles, size = total("")
    ndirs = sum(1 for p, d, s, m in entries if d)
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(header.get("created", time.time())))
    out = [f"Spis: {header.get('label', '')}",
           f"Źródło: {header.get('source', '')}",
           f"Komputer, z którego zrobiono spis: {header.get('host', '')}",
           f"Data: {when}",
           f"Razem: {pliki(nfiles)}, {folderow(ndirs)}, {human_size(size)}", ""]
    if header.get("errors"):
        out.insert(5, f"Niedostępne foldery/pliki (pominięte): {header['errors']}")

    def key(p):
        return (not info[p][0], p.rpartition("/")[2].casefold())

    out.append(header.get("label", "") + "/")

    def walk(p, prefix):                       # głębokość = zagnieżdżenie folderów, więc rekurencja wystarczy
        ch = sorted(kids.get(p, ()), key=key)
        for i, c in enumerate(ch):
            last = i == len(ch) - 1
            d, s, m = info[c]
            name = c.rpartition("/")[2]
            branch = "└── " if last else "├── "
            if d:
                n, sz = totals[c]
                out.append(f"{prefix}{branch}{name}/  ({pliki(n)}, {human_size(sz)})")
                walk(c, prefix + ("    " if last else "│   "))
            else:
                day = time.strftime("%Y-%m-%d", time.localtime(m)) if m else ""
                out.append(f"{prefix}{branch}{name}  {human_size(s)}  {day}")
    walk("", "")
    return "\n".join(out) + "\n"


def make(folder, dest_dir, label, progress, cancel, skip_hidden=False, txt=True):
    """Skanuje i zapisuje spis (i drzewko). Zwraca (ścieżka .rcspis, ścieżka .txt albo None, nagłówek)."""
    entries, errors = scan(folder, progress, cancel, skip_hidden)
    progress(-1, "Zapisywanie spisu…")
    header = {"label": label, "source": os.path.abspath(folder), "host": socket.gethostname(),
              "created": int(time.time()), "errors": errors,
              "files": sum(1 for e in entries if not e[1]), "size": sum(e[2] for e in entries)}
    os.makedirs(dest_dir, exist_ok=True)
    safe = "".join("_" if c in '/\\:*?"<>|' else c for c in label).strip() or "spis"
    path = os.path.join(dest_dir, safe + EXT)
    save(path, header, entries)
    tpath = None
    if txt:
        tpath = os.path.join(dest_dir, safe + ".txt")
        with open(tpath, "w", encoding="utf-8") as f:
            f.write(tree_text(header, entries))
    return path, tpath, header


# ============================================================================ okno
def default_dir(cfg):
    from PySide6.QtCore import QStandardPaths
    d = (cfg or {}).get("spis_dir") or ""
    if d:
        return d
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
    return os.path.join(docs, "Spisy")


def run_dialog(win, folder):
    from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                                   QLineEdit, QMessageBox, QToolButton, QVBoxLayout, QLabel)
    from . import archive
    cfg = getattr(win, "config", None)
    dlg = QDialog(win)
    dlg.setWindowTitle("Zrób spis folderu")
    e_src = QLineEdit(folder)
    b_src = QToolButton()
    b_src.setText("…")
    e_name = QLineEdit(f"{guess_label(folder)}-{time.strftime('%Y-%m-%d')}")
    e_dir = QLineEdit(default_dir(cfg))
    b_dir = QToolButton()
    b_dir.setText("…")
    c_txt = QCheckBox("Zapisz też drzewko jako plik .txt")
    c_txt.setChecked(bool((cfg or {}).get("spis_txt", True)))
    c_hid = QCheckBox("Pomiń ukryte pliki i foldery (z kropką na początku)")
    c_hid.setChecked(bool((cfg or {}).get("spis_skip_hidden", False)))
    b_src.clicked.connect(lambda: (d := QFileDialog.getExistingDirectory(dlg, "Folder do spisania", e_src.text()))
                          and (e_src.setText(d), e_name.setText(f"{guess_label(d)}-{time.strftime('%Y-%m-%d')}")))
    b_dir.clicked.connect(lambda: (d := QFileDialog.getExistingDirectory(dlg, "Gdzie zapisać spis", e_dir.text()))
                          and e_dir.setText(d))
    form = QFormLayout()
    for label, edit, btn in (("Folder:", e_src, b_src), ("Nazwa spisu:", e_name, None), ("Zapisz w:", e_dir, b_dir)):
        row = QHBoxLayout()
        row.addWidget(edit, 1)
        if btn:
            row.addWidget(btn)
        form.addRow(label, row)
    hint = QLabel("Spis (.rcspis) otworzysz w panelu jak folder – także wtedy, gdy tamten komputer jest wyłączony.")
    hint.setWordWrap(True)
    hint.setStyleSheet("color: gray;")
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText("Skanuj i zapisz")
    bb.accepted.connect(dlg.accept)
    bb.rejected.connect(dlg.reject)
    lay = QVBoxLayout(dlg)
    lay.addLayout(form)
    lay.addWidget(c_txt)
    lay.addWidget(c_hid)
    lay.addWidget(hint)
    lay.addWidget(bb)
    dlg.resize(560, dlg.sizeHint().height())
    if dlg.exec() != QDialog.Accepted:
        return None
    src, name, dest = e_src.text().strip(), e_name.text().strip(), e_dir.text().strip()
    if not os.path.isdir(src):
        QMessageBox.warning(win, "Spis", f"Nie ma takiego folderu:\n{src}")
        return None
    if cfg is not None:
        cfg["spis_dir"] = dest if dest != default_dir({}) else ""
        cfg["spis_txt"] = c_txt.isChecked()
        cfg["spis_skip_hidden"] = c_hid.isChecked()
        cfg.save()

    def work(progress, cancel):
        try:
            return make(src, dest, name, progress, cancel, c_hid.isChecked(), c_txt.isChecked())
        except InterruptedError:
            raise archive.Canceled
    try:
        path, tpath, header = archive.run_with_progress(win, "Spis folderu", work, src)
    except archive.Canceled:
        return None
    except OSError as e:
        QMessageBox.warning(win, "Spis", f"Nie udało się zrobić spisu.\n\n{e}")
        return None
    msg = QMessageBox(win)
    msg.setWindowTitle("Spis gotowy")
    text = (f"<b>{header['label']}</b><br>{pliki(header['files'])}, {human_size(header['size'])}"
            f"<br><br>Zapisano: {path}" + (f"<br>Drzewko: {tpath}" if tpath else ""))
    if header.get("errors"):
        text += f"<br><br>Pominięto niedostępne elementy: {header['errors']}"
    msg.setText(text)
    b_open = msg.addButton("Otwórz spis w panelu", QMessageBox.AcceptRole)
    b_txt = msg.addButton("Pokaż drzewko", QMessageBox.ActionRole) if tpath else None
    msg.addButton("Zamknij", QMessageBox.RejectRole)
    msg.exec()
    if msg.clickedButton() is b_open:
        win.active.open_path(Path(path))
    elif b_txt is not None and msg.clickedButton() is b_txt:
        from .openwith import open_default
        open_default(Path(tpath), win)
    return path


# ============================================================================ 1.7: porównanie spisów i szukanie
def compare(old_path, new_path):
    """Różnice między dwoma spisami: (przybyło, zniknęło, zmienione) – listy (ścieżka, czy_folder, rozmiar[, stary]).
    Folder, który przybył lub zniknął w całości, pokazujemy raz (bez wszystkich plików w środku)."""
    old = {p: (d, s, m) for p, d, s, m in list_entries(old_path)}
    new = {p: (d, s, m) for p, d, s, m in list_entries(new_path)}

    def top_only(paths, side):
        out = []
        for p in sorted(paths):
            parent = p.rsplit("/", 1)[0] if "/" in p else ""
            if parent and parent in paths:                # rodzic też przybył/zniknął – wystarczy rodzic
                continue
            d, s, _m = side[p]
            if d:
                s = sum(side[q][1] for q in paths if q.startswith(p + "/") and not side[q][0])
            out.append((p, d, s))
        return out
    added = top_only(set(new) - set(old), new)
    removed = top_only(set(old) - set(new), old)
    changed = []
    for p in sorted(set(old) & set(new)):
        od, os_, om = old[p]
        nd, ns, nm = new[p]
        if not od and not nd and (os_ != ns or abs(om - nm) > 2):
            changed.append((p, False, ns, os_))
    return added, removed, changed


def all_spisy(cfg=None, extra_dirs=()):
    """Wszystkie pliki .rcspis w folderze spisów (i podfolderach) oraz w podanych folderach."""
    out, seen = [], set()
    for d in (default_dir(cfg), *extra_dirs):
        if not d or not os.path.isdir(d):
            continue
        for root, _dirs, files in os.walk(d):
            for f in files:
                p = os.path.join(root, f)
                if f.lower().endswith(EXT) and os.path.realpath(p) not in seen:
                    seen.add(os.path.realpath(p))
                    out.append(p)
    return sorted(out)


def search(spisy, pattern, cancel=lambda: False):
    """Szuka nazw pasujących do wzorca (glob z * i ?, albo fragment nazwy) we wszystkich spisach naraz.
    Zwraca listę (plik spisu, etykieta, ścieżka w spisie, czy_folder, rozmiar, mtime)."""
    import fnmatch
    pat = pattern.strip().casefold()
    glob = any(c in pat for c in "*?[")
    out = []
    for sp in spisy:
        if cancel():
            break
        try:
            data = load(sp)
        except ImageError:
            continue
        label = data.get("label") or Path(sp).stem
        for p, d, s, m in data["entries"]:
            name = p.rsplit("/", 1)[-1].casefold()
            if (fnmatch.fnmatchcase(name, pat) if glob else pat in name):
                out.append((sp, label, p, bool(d), int(s), float(m)))
    return out


def open_inside(win, spis_path, rel):
    """Otwiera spis w aktywnym panelu i ustawia kursor na `rel` (plik albo folder w spisie)."""
    from . import archive
    root = archive.open_archive(win, str(spis_path))
    if not root:
        return
    parent, _, name = rel.rpartition("/")
    win.active.set_path(os.path.join(root, parent) if parent else root, select=name)
    win.activateWindow()


def _pick_spis(parent, title, start):
    from PySide6.QtWidgets import QFileDialog
    f, _ = QFileDialog.getOpenFileName(parent, title, start, "Spisy Rav Commandera (*.rcspis)")
    return f


def compare_dialog(win, paths=()):
    """Okno „Porównaj spisy”: starszy i nowszy spis, wynik w trzech kartach (przybyło / zniknęło / zmienione)."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                                   QMessageBox, QTabWidget, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                                   QPushButton)
    cfg = getattr(win, "config", None)
    sp = [p for p in paths if str(p).lower().endswith(EXT)]
    if len(sp) < 2:                                  # spróbujmy obu paneli (pliki pod kursorem)
        for panel in (win.left, win.right):
            i = panel.view.currentIndex()
            cur = panel.model.filePath(i.siblingAtColumn(0)) if i.isValid() else None
            if cur and cur.lower().endswith(EXT) and cur not in sp:
                sp.append(cur)
    if len(sp) >= 2:                                 # starszy = wcześniej zrobiony
        sp = sorted(sp[:2], key=lambda p: (load(p).get("created", 0) if is_spis(p) else 0))
    dlg = QDialog(win)
    dlg.setWindowTitle("Porównaj spisy")
    e_old, e_new = QLineEdit(sp[0] if len(sp) > 0 else ""), QLineEdit(sp[1] if len(sp) > 1 else "")
    form = QFormLayout()
    for label, edit in (("Starszy spis:", e_old), ("Nowszy spis:", e_new)):
        row = QHBoxLayout()
        row.addWidget(edit, 1)
        b = QToolButton()
        b.setText("…")
        b.clicked.connect(lambda _=False, e=edit: (f := _pick_spis(dlg, "Wybierz spis", e.text() or default_dir(cfg)))
                          and e.setText(f))
        row.addWidget(b)
        form.addRow(label, row)
    b_swap = QPushButton("⇅ Zamień")
    b_go = QPushButton("Porównaj")
    b_go.setDefault(True)
    btns = QHBoxLayout()
    btns.addWidget(b_swap)
    btns.addStretch(1)
    btns.addWidget(b_go)
    summary = QLabel("Wybierz dwa spisy tego samego folderu, np. z różnych dni.")
    summary.setWordWrap(True)
    tabs = QTabWidget()
    trees = {}
    for key, title in (("added", "Przybyło"), ("removed", "Zniknęło"), ("changed", "Zmienione")):
        t = QTreeWidget()
        t.setRootIsDecorated(False)
        t.setHeaderLabels(["Ścieżka", "Rozmiar"] + (["Wcześniej"] if key == "changed" else []))
        t.setSortingEnabled(True)
        t.setColumnWidth(0, 480)
        trees[key] = t
        tabs.addTab(t, title)
    hint = QLabel("Dwuklik otwiera spis w panelu w tym miejscu (nowszy – dla „Przybyło” i „Zmienione”, "
                  "starszy – dla „Zniknęło”).")
    hint.setStyleSheet("color: gray;")
    hint.setWordWrap(True)
    bb = QDialogButtonBox(QDialogButtonBox.Close)
    bb.rejected.connect(dlg.reject)
    lay = QVBoxLayout(dlg)
    lay.addLayout(form)
    lay.addLayout(btns)
    lay.addWidget(summary)
    lay.addWidget(tabs, 1)
    lay.addWidget(hint)
    lay.addWidget(bb)
    dlg.resize(820, 560)

    def run():
        a, b = e_old.text().strip(), e_new.text().strip()
        for p in (a, b):
            if not is_spis(p):
                QMessageBox.warning(dlg, "Porównaj spisy", f"To nie jest plik spisu:\n{p or '(puste)'}")
                return
        try:
            added, removed, changed = compare(a, b)
        except ImageError as e:
            QMessageBox.warning(dlg, "Porównaj spisy", str(e))
            return
        ha, hb = load(a), load(b)

        def when(h):
            return time.strftime("%d.%m.%Y %H:%M", time.localtime(h.get("created", 0)))
        for key, rows in (("added", added), ("removed", removed), ("changed", changed)):
            t = trees[key]
            t.setSortingEnabled(False)
            t.clear()
            for r in rows:
                cols = [r[0] + ("/" if r[1] else ""), human_size(r[2])] + ([human_size(r[3])] if key == "changed" else [])
                it = QTreeWidgetItem(cols)
                it.setData(0, Qt.UserRole, (b if key != "removed" else a, r[0]))
                it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                it.setData(1, Qt.UserRole + 1, r[2])
                t.addTopLevelItem(it)
            t.setSortingEnabled(True)
            t.sortByColumn(0, Qt.AscendingOrder)
        tabs.setTabText(0, f"Przybyło ({len(added)})")
        tabs.setTabText(1, f"Zniknęło ({len(removed)})")
        tabs.setTabText(2, f"Zmienione ({len(changed)})")
        dsize = hb.get("size", 0) - ha.get("size", 0)
        summary.setText(f"<b>{ha.get('label', '')}</b> z {when(ha)} → <b>{hb.get('label', '')}</b> z {when(hb)}: "
                        f"{pliki(hb.get('files', 0))} ({'+' if dsize >= 0 else '−'}{human_size(abs(dsize))})."
                        + ("" if added or removed or changed else " Nic się nie zmieniło."))

    def opened(item, _col):
        data = item.data(0, Qt.UserRole)
        if data:
            open_inside(win, *data)

    for t in trees.values():
        t.itemDoubleClicked.connect(opened)
    b_go.clicked.connect(run)
    b_swap.clicked.connect(lambda: (lambda x, y: (e_old.setText(y), e_new.setText(x)))(e_old.text(), e_new.text()))
    if len(sp) >= 2:
        run()
    dlg.show()
    win._spis_compare = dlg
    return dlg


def search_dialog(win):
    """Okno „Szukaj w spisach”: jedna nazwa we wszystkich spisach naraz (np. „na którym dysku mam tę grę?”)."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTreeWidget,
                                   QTreeWidgetItem, QVBoxLayout, QFileDialog)
    cfg = getattr(win, "config", None)
    dlg = QDialog(win)
    dlg.setWindowTitle("Szukaj w spisach")
    e = QLineEdit()
    e.setPlaceholderText("Nazwa albo jej fragment, można też *.adf, gra*.lha …")
    b = QPushButton("Szukaj")
    b.setDefault(True)
    b_dir = QPushButton("Folder spisów…")
    top = QHBoxLayout()
    top.addWidget(e, 1)
    top.addWidget(b)
    top.addWidget(b_dir)
    info = QLabel()
    info.setWordWrap(True)
    tree = QTreeWidget()
    tree.setRootIsDecorated(False)
    tree.setHeaderLabels(["Nazwa", "Spis", "Folder w spisie", "Rozmiar", "Data"])
    tree.setColumnWidth(0, 260)
    tree.setColumnWidth(1, 150)
    tree.setColumnWidth(2, 260)
    tree.setSortingEnabled(True)
    lay = QVBoxLayout(dlg)
    lay.addLayout(top)
    lay.addWidget(info)
    lay.addWidget(tree, 1)
    hint = QLabel("Dwuklik otwiera spis w aktywnym panelu i ustawia kursor na znalezionym pliku.")
    hint.setStyleSheet("color: gray;")
    lay.addWidget(hint)
    dlg.resize(900, 520)
    extra = []

    def refresh_info():
        n = len(all_spisy(cfg, extra))
        info.setText(f"Spisy w {default_dir(cfg)}" + (f" i {', '.join(extra)}" if extra else "") + f": {n}")

    def run():
        pat = e.text().strip()
        if not pat:
            return
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            spisy = all_spisy(cfg, extra)
            found = search(spisy, pat)
        finally:
            QApplication.restoreOverrideCursor()
        tree.setSortingEnabled(False)
        tree.clear()
        for sp, label, p, d, s, m in found[:5000]:
            parent, _, name = p.rpartition("/")
            it = QTreeWidgetItem([name + ("/" if d else ""), label, parent or "/", "" if d else human_size(s),
                                  time.strftime("%d.%m.%Y", time.localtime(m)) if m else ""])
            it.setData(0, Qt.UserRole, (sp, p))
            it.setTextAlignment(3, Qt.AlignRight | Qt.AlignVCenter)
            tree.addTopLevelItem(it)
        tree.setSortingEnabled(True)
        more = f" (pokazano 5000 z {len(found)})" if len(found) > 5000 else ""
        info.setText(f"Znaleziono {len(found)} w {len(spisy)} spisach{more}.")

    def pick_dir():
        d = QFileDialog.getExistingDirectory(dlg, "Dodatkowy folder ze spisami", default_dir(cfg))
        if d and d not in extra:
            extra.append(d)
            refresh_info()

    b.clicked.connect(run)
    e.returnPressed.connect(run)
    b_dir.clicked.connect(pick_dir)
    tree.itemDoubleClicked.connect(lambda it, _c: open_inside(win, *it.data(0, Qt.UserRole)))
    refresh_info()
    dlg.show()
    e.setFocus()
    win._spis_search = dlg
    return dlg
