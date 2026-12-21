"""Sprawdzanie nowej wersji na GitHubie (wersja 1.8): Pomoc → Sprawdź aktualizacje.

Czytamy plik ravcommander/__init__.py z gałęzi main publicznego repozytorium (raw.githubusercontent.com),
bierzemy z niego __version__ i VERSION_DATE i porównujemy z wersją uruchomioną. Bez logowania i bez API GitHuba
(nie ma limitu zapytań). Opcjonalnie raz dziennie przy starcie (config check_updates) – wtedy tylko komunikat
na pasku stanu, gdy jest coś nowego.
"""
import re
import time

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QMessageBox

REPO = "https://github.com/mcvogelave/ravcommander"
RAW = "https://raw.githubusercontent.com/mcvogelave/ravcommander/main/ravcommander/__init__.py"


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v)))


def parse(text):
    v = re.search(r'__version__\s*=\s*["\']([^"\']+)', text)
    d = re.search(r'VERSION_DATE\s*=\s*["\']([^"\']+)', text)
    return (v.group(1) if v else None), (d.group(1) if d else "")


def _fetch(win, done):
    """Pobiera plik w tle (QNetworkAccessManager), potem done(tekst albo None, błąd)."""
    from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
    nam = getattr(win, "_upd_nam", None)
    if nam is None:
        nam = win._upd_nam = QNetworkAccessManager(win)
    req = QNetworkRequest(QUrl(RAW))
    req.setHeader(QNetworkRequest.UserAgentHeader, "RavCommander")
    req.setTransferTimeout(10000)
    reply = nam.get(req)

    def finished():
        if reply.error() == QNetworkReply.NoError:
            done(bytes(reply.readAll()).decode("utf-8", "replace"), "")
        else:
            done(None, reply.errorString())
        reply.deleteLater()
    reply.finished.connect(finished)


def check(win, quiet=False):
    """quiet=True (przy starcie): tylko komunikat na pasku stanu, gdy jest nowsza wersja."""
    from . import VERSION_DATE, __version__
    cfg = getattr(win, "config", None)
    if cfg is not None:
        cfg["update_last_check"] = int(time.time())
        cfg.save()
    if not quiet:
        win.statusBar().showMessage("Sprawdzam wersję na GitHubie…", 3000)

    def done(text, err):
        remote, rdate = parse(text) if text else (None, "")
        if quiet:
            if remote and vtuple(remote) > vtuple(__version__):
                win.statusBar().showMessage(f"Na GitHubie jest nowa wersja Rav Commandera: {remote} ({rdate}). "
                                            "Pomoc → Sprawdź aktualizacje", 15000)
            return
        box = QMessageBox(win)
        box.setWindowTitle("Aktualizacje")
        if not remote:
            box.setIcon(QMessageBox.Warning)
            box.setText("Nie udało się sprawdzić wersji na GitHubie." + (f"\n\n{err}" if err else ""))
        elif vtuple(remote) > vtuple(__version__):
            box.setIcon(QMessageBox.Information)
            box.setText(f"<b>Jest nowa wersja: {remote}</b> ({rdate})<br>Masz: {__version__} ({VERSION_DATE})")
        elif vtuple(remote) == vtuple(__version__):
            box.setIcon(QMessageBox.Information)
            box.setText(f"Masz najnowszą wersję: {__version__} ({VERSION_DATE}).")
        else:
            box.setIcon(QMessageBox.Information)
            box.setText(f"Twoja wersja ({__version__}, {VERSION_DATE}) jest nowsza niż ta na GitHubie "
                        f"({remote}, {rdate}).")
        b_open = box.addButton("Otwórz stronę na GitHubie", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Close)
        auto = QCheckBox("Sprawdzaj przy starcie (raz dziennie)")
        auto.setChecked(bool(cfg and cfg.get("check_updates", False)))
        box.setCheckBox(auto)
        box.exec()
        if cfg is not None and auto.isChecked() != bool(cfg.get("check_updates", False)):
            cfg["check_updates"] = auto.isChecked()
            cfg.save()
        if box.clickedButton() is b_open:
            QDesktopServices.openUrl(QUrl(REPO))
    _fetch(win, done)


def startup(win):
    cfg = getattr(win, "config", None)
    if not cfg or not cfg.get("check_updates", False):
        return
    if time.time() - int(cfg.get("update_last_check", 0) or 0) < 20 * 3600:
        return
    check(win, quiet=True)
