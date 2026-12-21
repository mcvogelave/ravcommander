"""Kopia i przywracanie ustawień (wersja 1.9).

Plik → Ustawienia → „Zrób kopię ustawień…” pakuje cały folder ~/.config/rav-commander (config.json z przyciskami,
paskami, sesjami, serwerami, emulatorami; wtyczki; zakładki hex) do jednego .zip
(domyślnie ~/Dokumenty/rav-commander-ustawienia-RRRR-MM-DD.zip). Opcjonalnie dokładamy miejsca KDE
(~/.local/share/user-places.xbel – wspólne z Dolphinem) jako `kde/user-places.xbel`.

„Przywróć ustawienia z kopii…”: pokazuje, co jest w pliku, przed przywróceniem robi automatyczną kopię obecnych
ustawień (~/.config/rav-commander-przed-przywroceniem-….zip), rozpakowuje i uruchamia program od nowa
(bieżące okno NIE zapisuje już swojego układu, żeby nie nadpisać przywróconego configu).
"""
import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog, QMessageBox

from .config import CONFIG_DIR

PLACES = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "user-places.xbel"
MARK = "rav-commander-kopia.json"
SKIP_DIRS = {"__pycache__"}


def _docs():
    for name in ("Dokumenty", "Documents"):
        p = Path.home() / name
        if p.is_dir():
            return p
    return Path.home()


def make_zip(dest, with_places=False):
    """Zapisuje kopię do dest. Zwraca liczbę plików."""
    from . import VERSION_DATE, __version__
    n = 0
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(MARK, json.dumps({"program": "Rav Commander", "version": __version__, "version_date": VERSION_DATE,
                                     "made": time.strftime("%Y-%m-%d %H:%M"), "places": bool(with_places)},
                                    ensure_ascii=False, indent=1))
        if CONFIG_DIR.is_dir():
            for root, dirs, files in os.walk(CONFIG_DIR):
                dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
                for f in files:
                    p = Path(root) / f
                    z.write(p, "rav-commander/" + str(p.relative_to(CONFIG_DIR)))
                    n += 1
        if with_places and PLACES.is_file():
            z.write(PLACES, "kde/user-places.xbel")
            n += 1
    Path(dest).write_bytes(buf.getvalue())
    return n


def inspect(path):
    """(opis, lista plików) albo wyjątek ValueError, gdy to nie jest kopia ustawień."""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if "rav-commander/config.json" not in names:
            raise ValueError("W tym pliku nie ma ustawień Rav Commandera (brak rav-commander/config.json).")
        meta = {}
        if MARK in names:
            try:
                meta = json.loads(z.read(MARK))
            except ValueError:
                pass
    return meta, [n for n in names if n != MARK and not n.endswith("/")]


def restore_zip(path, with_places):
    """Rozpakowuje kopię (najpierw kopia bieżących ustawień). Zwraca ścieżkę kopii zapasowej."""
    stamp = time.strftime("%Y-%m-%d-%H%M%S")
    safety = CONFIG_DIR.parent / f"rav-commander-przed-przywroceniem-{stamp}.zip"
    make_zip(safety, with_places=with_places)
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            name = info.filename
            if info.is_dir() or name == MARK:
                continue
            if name.startswith("rav-commander/"):
                rel = Path(name[len("rav-commander/"):])
                base = CONFIG_DIR
            elif name == "kde/user-places.xbel" and with_places:
                rel, base = Path(PLACES.name), PLACES.parent
            else:
                continue
            if rel.is_absolute() or ".." in rel.parts:
                continue                                       # nic poza folderem ustawień
            target = base / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".rc-tmp")
            tmp.write_bytes(z.read(info))
            tmp.replace(target)
    return safety


def backup_dialog(win):
    win.save_layout(show=False)
    default = _docs() / f"rav-commander-ustawienia-{time.strftime('%Y-%m-%d')}.zip"
    dest, _ = QFileDialog.getSaveFileName(win, "Kopia ustawień", str(default), "Archiwum ZIP (*.zip)")
    if not dest:
        return
    if not dest.lower().endswith(".zip"):
        dest += ".zip"
    box = QMessageBox(win)
    box.setWindowTitle("Kopia ustawień")
    box.setText("Dołączyć też miejsca z lewego panelu zapisane w KDE (wspólne z Dolphinem)?")
    cb = QCheckBox("Dołącz miejsca KDE (user-places.xbel)")
    cb.setChecked(True)
    box.setCheckBox(cb)
    box.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
    if box.exec() != QMessageBox.Ok:
        return
    try:
        n = make_zip(dest, cb.isChecked())
    except OSError as e:
        QMessageBox.warning(win, "Kopia ustawień", f"Nie udało się zapisać kopii: {e}")
        return
    win.refresh_panels()
    win.statusBar().showMessage(f"Zapisano kopię ustawień ({n} plików): {dest}", 8000)


def restore_dialog(win):
    src, _ = QFileDialog.getOpenFileName(win, "Przywróć ustawienia z kopii", str(_docs()), "Archiwum ZIP (*.zip)")
    if not src:
        return
    try:
        meta, files = inspect(src)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        QMessageBox.warning(win, "Przywracanie ustawień", str(e))
        return
    has_places = "kde/user-places.xbel" in files
    box = QMessageBox(win)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle("Przywracanie ustawień")
    ver = f"z wersji {meta['version']}, " if meta.get("version") else ""
    box.setText(f"Przywrócić ustawienia z kopii ({ver}{meta.get('made', 'data nieznana')})?\n\n"
                "Obecne ustawienia zostaną najpierw zapisane obok, a program uruchomi się ponownie.")
    box.setDetailedText("\n".join(files))
    cb = None
    if has_places:
        cb = QCheckBox("Przywróć też miejsca KDE (zmienia też panel miejsc w Dolphinie)")
        box.setCheckBox(cb)
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    if box.exec() != QMessageBox.Yes:
        return
    try:
        safety = restore_zip(src, bool(cb and cb.isChecked()))
    except (OSError, zipfile.BadZipFile) as e:
        QMessageBox.warning(win, "Przywracanie ustawień", f"Nie udało się przywrócić: {e}")
        return
    QMessageBox.information(win, "Przywracanie ustawień",
                            f"Ustawienia przywrócone. Poprzednie są w:\n{safety}\n\nRav Commander uruchomi się ponownie.")
    restart(win)


def restart(win):
    """Uruchamia program od nowa i zamyka bieżące okno bez zapisywania układu."""
    win._no_save = True
    win.config.save = lambda *a, **k: None         # nic już nie nadpisze przywróconych plików
    here = Path(__file__).resolve().parent
    script = here / "uruchom.sh"
    try:
        if script.is_file():
            subprocess.Popen(["bash", str(script)], start_new_session=True)
        else:
            subprocess.Popen([sys.executable, "-m", "ravcommander"], cwd=str(here.parent), start_new_session=True)
    except OSError as e:
        QMessageBox.warning(win, "Ponowne uruchomienie", f"Uruchom Rav Commandera ręcznie ({e}).")
    win.close()
    QApplication.quit()
