"""Przywracanie po awarii (wersja 1.9).

Przy starcie zapisujemy znacznik ~/.cache/rav-commander/dziala-<pid> (znika przy normalnym zamknięciu),
a co 30 s (i przy zamykaniu) zrzut zakładek obu paneli do ostatnie-zakladki.json (format jak sesje, sessions.py).
Jeśli przy następnym starcie leży znacznik procesu, który już nie żyje, program się wcześniej wysypał
(albo został zabity / komputer zgasł) – wtedy pytamy, czy przywrócić zakładki z ostatniego zrzutu.
Kilka uruchomionych Rav Commanderów naraz nie przeszkadza (każdy ma swój znacznik).
"""
import json
import os
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rav-commander"
SNAP = CACHE / "ostatnie-zakladki.json"
FLAG = "dziala-"


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:                                              # pid mógł zostać użyty przez inny program
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes()
        return b"ravcommander" in cmd.lower() or b"rav-commander" in cmd.lower() or b"python" in cmd.lower()
    except OSError:
        return True


def crashed():
    """Znaczniki po martwych procesach (usuwa je). True, gdy był choć jeden."""
    found = False
    try:
        for f in CACHE.glob(FLAG + "*"):
            try:
                pid = int(f.name[len(FLAG):])
            except ValueError:
                continue
            if pid != os.getpid() and not _alive(pid):
                found = True
                try:
                    f.unlink()
                except OSError:
                    pass
    except OSError:
        pass
    return found


def _flag():
    return CACHE / f"{FLAG}{os.getpid()}"


def snapshot(win):
    from . import sessions
    try:
        data = sessions.capture(win)
        CACHE.mkdir(parents=True, exist_ok=True)
        tmp = SNAP.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False))
        tmp.replace(SNAP)
    except Exception:                         # zrzut nie może nigdy przeszkodzić w pracy
        pass


def load_snapshot():
    try:
        return json.loads(SNAP.read_text())
    except (OSError, ValueError):
        return None


def start(win):
    """Wołane po pokazaniu okna. Najpierw sprawdzenie awarii, potem własny znacznik i zrzuty co 30 s."""
    was_crash = crashed()
    snap = load_snapshot() if was_crash else None
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        _flag().write_text(str(time.time()))
    except OSError:
        pass
    win._recovery_timer = t = QTimer(win)
    t.setInterval(30000)
    t.timeout.connect(lambda: snapshot(win))
    t.start()
    if was_crash and snap and win.config.get("crash_restore", True):
        QTimer.singleShot(300, lambda: _ask(win, snap))
    elif not was_crash:
        snapshot(win)


def _ask(win, snap):
    from . import errorlog, sessions
    when = time.strftime("%H:%M", time.localtime(snap.get("saved", time.time())))
    box = QMessageBox(win)
    box.setIcon(QMessageBox.Question)
    box.setWindowTitle("Przywracanie po awarii")
    box.setText("Rav Commander nie został ostatnio poprawnie zamknięty.\n\nPrzywrócić zakładki z ostatniej pracy "
                f"(zapis z {when})?")
    box.setInformativeText(sessions.describe(snap))
    log = errorlog.read_log()
    if log:
        box.setDetailedText("Ostatni wpis w dzienniku błędów:\n\n" + log.rsplit("===== ", 1)[-1][-3000:])
    yes = box.addButton("Przywróć", QMessageBox.AcceptRole)
    box.addButton("Nie, zacznij normalnie", QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is yes:
        sessions.apply(win, dict(snap, name="przywrócone po awarii"))
    snapshot(win)


def stop(win):
    """Normalne zamknięcie: ostatni zrzut i usunięcie znacznika."""
    t = getattr(win, "_recovery_timer", None)
    if t is not None:
        t.stop()
    snapshot(win)
    try:
        _flag().unlink()
    except OSError:
        pass
