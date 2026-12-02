"""Uruchamianie plików C64 i Amigi w emulatorze (od 1.3).

C64: VICE (x64sc z -autostart) dla .d64/.d71/.d81/.g64/.prg/.t64/.tap/.crt/.p00.
Amiga: Amiberry (domyślnie, wybór McRava) albo FS-UAE dla dyskietek .adf/.adz/.dms/.ipf, dysków .hdf
i gier WHDLoad .lha (tylko Amiberry).
Polecenia są w configu (`emulators`) i w Opcjach → Emulatory:
  %f = plik, %m = model Amigi (A500, A600, A1200, A4000…), %F = wszystkie zaznaczone dyskietki (DF0–DF3).
Pliki z archiwów i obrazów dysków najpierw są wypakowywane (archive.materialize).
"""
import os
import shlex
import shutil
from pathlib import Path

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QMessageBox

C64_EXT = {".d64", ".d71", ".d81", ".g64", ".prg", ".t64", ".tap", ".crt", ".p00"}
AMIGA_FLOPPY = {".adf", ".adz", ".dms", ".ipf"}
AMIGA_HD = {".hdf", ".hdz"}
AMIGA_WHD = {".lha"}                      # gry WHDLoad – tylko z Amiberry (--autoload)

AMIGA_MODELS = ["A500", "A500+", "A600", "A1200", "A1200/020", "A3000", "A4000", "CD32", "CDTV"]

FSUAE = {
    "amiga": "fs-uae --amiga_model=%m %F",
    "amiga_hd": "fs-uae --amiga_model=%m --hard_drive_0=%f",
    "amiga_whd": "",
}
# Amiberry: -0..-3 = stacje DF0–DF3, -G = bez okna ustawień, -s = opcja konfiguracji UAE,
# --autoload = gry WHDLoad (.lha). Dysk z RDB: hardfile2 z geometrią 0,0,0 (Amiberry czyta ją z RDB).
AMIBERRY = {
    "amiga": "amiberry --model %m %F -G",
    "amiga_hd": "amiberry --model %m -s hardfile2=rw,DH0:%f,0,0,0,512,0,,uae0 -G",
    "amiga_whd": "amiberry --model %m --autoload %f -G",
}
EMULATOR_SETS = {"amiberry": AMIBERRY, "fs-uae": FSUAE}

DEFAULT_EMULATORS = {
    "c64": "x64sc -autostart %f",
    "amiga_emu": "amiberry",               # 1.3: wybór McRava – Amiberry jest głównym emulatorem Amigi
    **AMIBERRY,
    "amiga_model": "A500",
    "amiga_hd_model": "A1200",
}

INSTALL_HINT = {
    "c64": "VICE (x64sc): sudo pacman -S vice  (albo yay -S vice)",
    "amiga": "Amiberry: yay -S amiberry (albo FS-UAE: sudo pacman -S fs-uae – do wyboru w Opcjach)",
}


def kind(path):
    ext = Path(path).suffix.lower()
    if ext in C64_EXT:
        return "c64"
    if ext in AMIGA_FLOPPY:
        return "amiga"
    if ext in AMIGA_HD:
        return "amiga_hd"
    if ext in AMIGA_WHD:
        return "amiga_whd"
    return None


def settings(config):
    s = dict(DEFAULT_EMULATORS)
    user = dict(config.get("emulators") or {})
    emu = user.get("amiga_emu") or ("fs-uae" if not shutil.which("amiberry") and shutil.which("fs-uae")
                                    else "amiberry")
    s.update(EMULATOR_SETS.get(emu, AMIBERRY))
    s["amiga_emu"] = emu
    s.update({k: v for k, v in user.items() if v})
    if s.get("amiga_whd") == "-":                 # wyłączone w Opcjach
        s["amiga_whd"] = ""
    return s


def can_run(paths, config=None):
    if not paths:
        return False
    k = kind(paths[0])
    if k == "amiga_whd":                       # .lha to też zwykłe archiwum – tylko gdy jest polecenie
        return bool(settings(config or {}).get("amiga_whd"))
    return k is not None


def build_command(config, paths):
    """(program, argumenty, rodzaj) dla zaznaczonych plików. Kilka dyskietek Amigi = lista do podmiany (FS-UAE)."""
    k = kind(paths[0])
    s = settings(config)
    tpl = s[k]
    model = s["amiga_hd_model"] if k in ("amiga_hd", "amiga_whd") else s["amiga_model"]
    same = [p for p in paths if kind(p) == k] or paths[:1]
    out = []
    for part in shlex.split(tpl):
        if part == "%F":
            prog = os.path.basename(shlex.split(tpl)[0])
            if prog == "fs-uae":
                for i, p in enumerate(same[:4]):
                    out.append(f"--floppy_drive_{i}={p}")
                for i, p in enumerate(same[:20]):
                    out.append(f"--floppy_image_{i}={p}")
            elif prog.startswith("amiberry"):
                for i, p in enumerate(same[:4]):
                    out += [f"-{i}", p]
            else:
                out += same
            continue
        out.append(part.replace("%f", paths[0]).replace("%m", model))
    return out[0], out[1:], k


def run(win, paths):
    paths = [p for p in paths if not os.path.isdir(p)]
    if not can_run(paths, win.config):
        win.statusBar().showMessage("To nie jest plik C64 ani Amigi", 3000)
        return
    from . import archive
    if any(archive.inside(p) for p in paths):
        real = archive.materialize(win, paths)
        if not real:
            return
        paths = list(real)
    prog, args, k = build_command(win.config, paths)
    if not shutil.which(prog):
        QMessageBox.information(
            win, "Uruchom w emulatorze",
            f"Nie znaleziono programu „{prog}”.\n\nZainstaluj {INSTALL_HINT['c64' if k == 'c64' else 'amiga']}\n"
            "albo zmień polecenie w Ustawienia → Opcje → Emulatory.")
        return
    ok = QProcess.startDetached(prog, args, str(Path(paths[0]).parent))
    ok = ok[0] if isinstance(ok, tuple) else ok
    if ok:
        win.statusBar().showMessage(f"Uruchomiono {prog}: {Path(paths[0]).name}", 4000)
    else:
        QMessageBox.warning(win, "Uruchom w emulatorze", f"Nie udało się uruchomić „{prog}”.")
