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
    n = len(paths)
    what = f"„{Path(paths[0]).name}”" if n == 1 else f"{n} elementów"
    question = (f"Usunąć NA ZAWSZE {what}?\nTej operacji nie można cofnąć."
                if permanent else f"Przenieść {what} do kosza?")
    cfg = getattr(parent, "config", None)
    if permanent or cfg is None or cfg.get("confirm_trash", True):
        if not ask(parent, "Usuń", question, None if permanent else (cfg, "confirm_trash"), default_yes=False):
            return 0
    done = 0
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
                    raise OSError("nie udało się przenieść do kosza")
            done += 1
        except OSError as e:
            QMessageBox.warning(parent, "Usuń", f"Błąd dla „{p.name}”:\n{e}")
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
