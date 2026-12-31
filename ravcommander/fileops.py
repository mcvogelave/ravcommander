"""Operacje na plikach: kopiowanie, przenoszenie, usuwanie, pakowanie."""
import os
import shutil
import zipfile
from pathlib import Path

from PySide6.QtCore import QFile, Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

ARCHIVE_EXTS = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


class _Progress:
    """Prosty pasek postępu dla operacji na wielu elementach."""

    def __init__(self, parent, title, count):
        self.dlg = QProgressDialog(title, "Anuluj", 0, count, parent)
        self.dlg.setWindowTitle(title)
        self.dlg.setWindowModality(Qt.WindowModal)
        self.dlg.setMinimumDuration(400)

    def step(self, i, label):
        self.dlg.setValue(i)
        self.dlg.setLabelText(label)
        QApplication.processEvents()
        return not self.dlg.wasCanceled()

    def done(self):
        self.dlg.setValue(self.dlg.maximum())
        self.dlg.close()


class _Overwrite:
    """Pamięta odpowiedź 'Tak dla wszystkich' / 'Nie dla wszystkich'."""

    def __init__(self, parent):
        self.parent = parent
        self.all = None

    def ask(self, target: Path) -> bool:
        if self.all is not None:
            return self.all
        b = QMessageBox.question(
            self.parent, "Plik istnieje",
            f"„{target.name}” już istnieje w folderze docelowym.\nZastąpić?",
            QMessageBox.Yes | QMessageBox.YesToAll | QMessageBox.No | QMessageBox.NoToAll | QMessageBox.Cancel,
        )
        if b == QMessageBox.Cancel:
            raise InterruptedError
        if b in (QMessageBox.YesToAll, QMessageBox.NoToAll):
            self.all = b == QMessageBox.YesToAll
        return b in (QMessageBox.Yes, QMessageBox.YesToAll)


def _remove(p: Path):
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    else:
        p.unlink()


def transfer(parent, paths, dest_dir, move=False, confirm_overwrite=True):
    """Kopiuje lub przenosi `paths` do `dest_dir`. Zwraca liczbę przeniesionych elementów."""
    dest_dir = Path(dest_dir)
    title = "Przenoszenie" if move else "Kopiowanie"
    prog = _Progress(parent, title, len(paths))
    over = _Overwrite(parent)
    done = 0
    try:
        for i, src in enumerate(map(Path, paths)):
            if not prog.step(i, f"{title}: {src.name}"):
                break
            target = dest_dir / src.name
            if src.resolve() == target.resolve():
                continue
            if src.is_dir() and dest_dir.resolve().is_relative_to(src.resolve()):
                QMessageBox.warning(parent, title, f"Nie można skopiować „{src.name}” do samego siebie.")
                continue
            if target.exists() or target.is_symlink():
                if confirm_overwrite and not over.ask(target):
                    continue
                _remove(target)
            try:
                if move:
                    shutil.move(str(src), str(target))
                elif src.is_dir() and not src.is_symlink():
                    shutil.copytree(src, target, symlinks=True)
                else:
                    shutil.copy2(src, target, follow_symlinks=False)
                done += 1
            except OSError as e:
                QMessageBox.warning(parent, title, f"Błąd dla „{src.name}”:\n{e}")
    except InterruptedError:
        pass
    prog.done()
    return done


def delete(parent, paths, permanent=False):
    from . import archive, imagejob
    if paths and imagejob.delete(parent, paths):       # 1.4: usuwanie z obrazu dysku
        return 0
    if archive.read_only(parent, paths, "Usuwania"):
        return 0
    if not permanent and all(trash_root(p) for p in paths):      # 1.7: Del w koszu usuwa na zawsze
        return delete_from_trash(parent, paths)
    n = len(paths)
    what = f"„{Path(paths[0]).name}”" if n == 1 else f"{n} elementów"
    question = (f"Usunąć NA ZAWSZE {what}?\nTej operacji nie można cofnąć."
                if permanent else f"Przenieść {what} do kosza?")
    cfg = getattr(parent, "config", None)
    if permanent or cfg is None or cfg.get("confirm_trash", True):
        if not ask(parent, "Usuń", question, None if permanent else (cfg, "confirm_trash"), default_yes=False):
            return 0
    done = 0
    no_trash = []                               # 1.7: tych nie dało się wrzucić do kosza
    for p in map(Path, paths):
        try:
            if permanent:
                _remove(p)
            else:
                res = QFile.moveToTrash(str(p))
                ok = res[0] if isinstance(res, tuple) else res
                if not ok:
                    ok = _trash_fallback(p)
                if not ok:
                    if os.path.lexists(p):
                        no_trash.append(p)
                        continue
            done += 1
        except OSError as e:
            QMessageBox.warning(parent, "Usuń", f"Błąd dla „{p.name}”:\n{e}")
    if no_trash:
        done += _delete_without_trash(parent, no_trash)
    return done


def to_trash(parent, p) -> bool:
    """Jeden element do kosza bez pytania; pyta dopiero, gdy kosza nie ma (wtedy: usunąć na zawsze?)."""
    p = Path(p)
    if trash_root(p):
        return delete_from_trash(parent, [p]) == 1
    res = QFile.moveToTrash(str(p))
    ok = res[0] if isinstance(res, tuple) else res
    if ok or _trash_fallback(p) or not os.path.lexists(p):
        return True
    return _delete_without_trash(parent, [p]) == 1


def name_taken(src: Path, target: Path) -> bool:
    """Czy pod `target` leży INNY plik niż `src`. Zmiana samej wielkości liter na dysku FAT/NTFS
    (a.txt → A.txt) to ten sam plik, więc nazwa nie jest zajęta (2.01)."""
    if not os.path.lexists(target):
        return False
    if src.name != target.name and src.name.lower() == target.name.lower():
        try:
            return target.name in os.listdir(target.parent) or not os.path.samefile(src, target)
        except OSError:
            return True
    return True


def rename_path(parent, src, new):
    """Zmiana nazwy w tym samym folderze, wspólna dla F2 (lista) i Shift+F6 (okno). Zajęta nazwa: okno
    z wyborem Zastąp (istniejący plik idzie do kosza) / Zmień nazwę / Anuluj (2.01).
    Zwraca nową nazwę albo None."""
    title = "Zmień nazwę"
    src, new = Path(src), new.strip()
    while True:
        if not new or new == src.name:
            return None
        if "/" in new or new in (".", ".."):
            QMessageBox.warning(parent, title, "Nazwa nie może zawierać znaku „/” ani być kropką.")
            return None
        target = src.with_name(new)
        if name_taken(src, target):
            from .copyjob import CANCEL, RENAME, RenameConflictDialog
            dlg = RenameConflictDialog(parent, src, target)
            dlg.exec()
            what, name, _all = dlg.result_value
            if what == CANCEL:
                return None
            if what == RENAME:
                new = name
                continue
            if not os.path.lexists(src):               # w międzyczasie zniknął – nie ruszamy tego drugiego
                QMessageBox.warning(parent, title, f"Pliku „{src.name}” już nie ma.")
                return None
            if os.path.lexists(target) and not to_trash(parent, target):
                return None
        try:
            os.rename(src, target)
        except OSError as e:
            QMessageBox.warning(parent, title, f"Nie udało się zmienić nazwy na „{new}”:\n{e}")
            return None
        return new


def _why_no_trash(p: Path):
    """Krótki powód, czemu kosz nie zadziałał (do okna z pytaniem)."""
    parent = p.parent
    if not os.access(parent, os.W_OK):
        return (f"Brak prawa zapisu w folderze „{parent}” (właściciel: {_owner(parent)}). "
                "Usunąć się tego nie da bez praw – np. pliki skopiowane jako root.")
    try:
        from PySide6.QtCore import QStorageInfo
        st = QStorageInfo(str(parent))
        fs = bytes(st.fileSystemType()).decode(errors="replace")
        if st.isReadOnly():
            return f"Dysk „{st.rootPath()}” jest zamontowany tylko do odczytu."
        if st.rootPath() != QStorageInfo.root().rootPath() and fs:
            return (f"Ten dysk ({st.rootPath()}, system plików {fs}) nie ma kosza albo nie da się na nim "
                    "założyć folderu .Trash (częste na dyskach z Windows i pendrive'ach).")
    except Exception:
        pass
    return "System nie przyjął tych plików do kosza."


def _owner(path):
    try:
        import pwd
        return pwd.getpwuid(os.stat(path).st_uid).pw_name
    except (KeyError, OSError, ImportError):
        return "?"


def _delete_without_trash(parent, paths):
    """Kosz nie zadziałał – zamiast samego błędu pytamy, czy usunąć na zawsze (1.7)."""
    n = len(paths)
    what = f"„{paths[0].name}”" if n == 1 else f"{n} elementów"
    box = QMessageBox(QMessageBox.Warning, "Usuń",
                      f"Nie udało się przenieść {what} do kosza.\n\n{_why_no_trash(paths[0])}\n\n"
                      "Usunąć NA ZAWSZE (bez kosza)?", QMessageBox.Yes | QMessageBox.No, parent)
    box.setDefaultButton(QMessageBox.No)
    box.button(QMessageBox.Yes).setText("Usuń na zawsze")
    if box.exec() != QMessageBox.Yes:
        return 0
    done = 0
    for p in paths:
        try:
            _remove(p)
            done += 1
        except OSError as e:
            QMessageBox.warning(parent, "Usuń", f"Błąd dla „{p.name}”:\n{e}")
            break
    return done


def trash_root(path):
    """Katalog kosza (…/Trash albo …/.Trash-1000), gdy `path` leży w jego „files”, inaczej None (1.7)."""
    p = Path(os.path.abspath(str(path)))
    for anc in p.parents:
        if anc.name == "files":
            root = anc.parent
            if root.name == "Trash" or root.name.startswith(".Trash") or root.parent.name == ".Trash":
                if (root / "info").is_dir():
                    return root
    return None


def delete_from_trash(parent, paths):
    """Del/F8 w koszu: usuwa na zawsze (razem z plikiem .trashinfo), zamiast wrzucać do kosza drugi raz."""
    n = len(paths)
    what = f"„{Path(paths[0]).name}”" if n == 1 else f"{n} elementów"
    if not ask(parent, "Usuń z kosza", f"Usunąć z kosza NA ZAWSZE {what}?\nTej operacji nie można cofnąć.",
               default_yes=False):
        return 0
    done = 0
    for p in map(Path, paths):
        root = trash_root(p)
        try:
            _remove(p)
            done += 1
        except OSError as e:
            QMessageBox.warning(parent, "Usuń z kosza", f"Błąd dla „{p.name}”:\n{e}")
            continue
        top = p.relative_to(root / "files").parts[0]
        if top == p.name:                                  # element z wierzchu kosza – sprzątamy jego opis
            for extra in (root / "info" / (top + ".trashinfo"), root / "directorysizes"):
                try:
                    extra.unlink()
                except OSError:
                    pass
    return done


def ask(parent, title, text, dont_ask=None, default_yes=True):
    """Pytanie Tak/Nie. dont_ask=(config, klucz): pole „Nie pytaj więcej” wyłącza to pytanie w Opcjach (1.3)."""
    from PySide6.QtWidgets import QCheckBox
    box = QMessageBox(QMessageBox.Question, title, text, QMessageBox.Yes | QMessageBox.No, parent)
    box.setDefaultButton(QMessageBox.Yes if default_yes else QMessageBox.No)
    cb = None
    if dont_ask and dont_ask[0] is not None:
        cb = QCheckBox("Nie pytaj więcej (można to zmienić w Opcjach)")
        box.setCheckBox(cb)
    ok = box.exec() == QMessageBox.Yes
    if ok and cb is not None and cb.isChecked():
        dont_ask[0][dont_ask[1]] = False
        dont_ask[0].save()
    return ok


def _trash_fallback(p: Path) -> bool:
    """Gdy Qt nie umie (np. inny dysk), próbujemy narzędzi KDE/GNOME."""
    import subprocess
    for cmd in (["kioclient", "move", str(p), "trash:/"], ["kioclient5", "move", str(p), "trash:/"],
                ["gio", "trash", str(p)]):
        if shutil.which(cmd[0]):
            if subprocess.run(cmd, capture_output=True).returncode == 0 and not p.exists():
                return True
    return False


def pack_zip(parent, paths, archive_path):
    archive_path = Path(archive_path)
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in map(Path, paths):
            if p.is_dir():
                for root, _dirs, files in os.walk(p):
                    rp = Path(root)
                    zf.write(rp, rp.relative_to(p.parent))
                    for f in files:
                        fp = rp / f
                        zf.write(fp, fp.relative_to(p.parent))
            else:
                zf.write(p, p.name)
    return archive_path


def is_archive(path) -> bool:
    return str(path).lower().endswith(ARCHIVE_EXTS)


def archive_stem(path) -> str:
    name = Path(path).name
    for ext in sorted(ARCHIVE_EXTS, key=len, reverse=True):
        if name.lower().endswith(ext):
            return name[: -len(ext)]
    return Path(path).stem


def unpack(parent, archive, dest_dir):
    target = Path(dest_dir) / archive_stem(archive)
    n = 1
    while target.exists():
        n += 1
        target = Path(dest_dir) / f"{archive_stem(archive)} ({n})"
    shutil.unpack_archive(str(archive), str(target))
    return target
