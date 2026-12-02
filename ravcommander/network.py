"""Widok „Sieć” w panelu plików (adres remote:/).

Pokazuje zamontowane udziały i komputery znalezione w sieci (Avahi: SMB, SFTP).
Kliknięcie komputera/udziału montuje go przez kio-fuse (to samo, czego używa Dolphin,
łącznie z oknem logowania KDE) albo przez gio/gvfs i otwiera jako zwykły folder w panelu.
"""
import os
import re
import shutil
from pathlib import Path

from PySide6.QtCore import QProcess, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon
from PySide6.QtWidgets import QAbstractItemView, QInputDialog, QListWidget, QListWidgetItem, QMessageBox

from . import places as pl

NET_URL = "remote:/"
ROLE = Qt.UserRole


def is_net(path):
    return isinstance(path, str) and (path.startswith("remote:") or "://" in path and not path.startswith("file://"))


def mount_url(parent, url, done):
    """Montuje adres sieciowy i woła done(lokalna_ścieżka | None, błąd)."""
    # 1) kio-fuse przez D-Bus (KDE)
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface, QDBusPendingCallWatcher, QDBusPendingReply
        bus = QDBusConnection.sessionBus()
        if bus.isConnected():
            iface = QDBusInterface("org.kde.KIOFuse", "/org/kde/KIOFuse", "org.kde.KIOFuse.VFS", bus)
            if iface.isValid():
                iface.setTimeout(120000)                 # czas na wpisanie hasła w oknie KDE
                call = iface.asyncCall("mountUrl", url)
                w = QDBusPendingCallWatcher(call, parent)

                def fin(watch):
                    r = QDBusPendingReply(watch)
                    watch.deleteLater()
                    if r.isError():
                        _gio(parent, url, done, r.error().message())
                    else:
                        done(str(r.argumentAt(0)), "")
                w.finished.connect(fin)
                parent._kiofuse_keep = (iface, w)        # nie pozwól GC zabrać obiektów
                return
    except ImportError:
        pass
    _gio(parent, url, done, "")


def _gio(parent, url, done, prev_err):
    """2) gio mount (gvfs) – ścieżka pojawia się w /run/user/UID/gvfs."""
    if not shutil.which("gio"):
        done(None, prev_err or "Brak kio-fuse i gio (sudo pacman -S kio-fuse).")
        return
    p = QProcess(parent)

    def fin(code, _st):
        err = bytes(p.readAllStandardError()).decode(errors="replace").strip()
        if code != 0 and "already mounted" not in err.lower():
            done(None, err or prev_err or "Nie udało się zamontować.")
            return
        done(_gvfs_path(url), "")
    p.finished.connect(fin)
    p.start("gio", ["mount", url])


def _gvfs_path(url):
    g = pl.gvfs_dir()
    if not g:
        return None
    m = re.match(r"(\w+)://([^/]+)/?([^/]*)(/.*)?", url)
    if not m:
        return None
    scheme, host, share, rest = m.groups()
    for d in os.listdir(g):
        if d.startswith(f"{scheme}-") and f"server={host.lower()}" in d.lower() and (not share or f"share={share.lower()}" in d.lower()):
            return os.path.join(g, d, (rest or "").lstrip("/"))
    return None


class NetworkView(QListWidget):
    """Lista: zamontowane udziały, komputery w sieci, dodaj folder sieciowy."""

    open_local = Signal(str)          # przejdź do lokalnej ścieżki
    open_url = Signal(str)            # zamontuj i otwórz adres

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setIconSize(QSize(22, 22))
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.itemActivated.connect(self._activated)
        self.itemDoubleClicked.connect(self._activated)
        self.hosts = {}
        self._proc = None

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Tab, Qt.Key_Backtab) and not e.modifiers() & Qt.ControlModifier:
            self.panel.switch_requested.emit()
        elif e.key() == Qt.Key_Backspace:
            self.panel.go_back()
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.panel.focused.emit(self.panel)

    def focusNextPrevChild(self, nxt):
        return False

    def _header(self, text):
        it = QListWidgetItem(text)
        it.setFlags(Qt.ItemIsEnabled)
        f = QFont(self.font())
        f.setBold(True)
        it.setFont(f)
        it.setForeground(QColor("#8a8f98"))
        self.addItem(it)

    def _item(self, icon, text, data, tip=""):
        it = QListWidgetItem(QIcon.fromTheme(icon, QIcon.fromTheme("folder-network")), text)
        it.setData(ROLE, data)
        it.setToolTip(tip)
        self.addItem(it)
        return it

    def reload(self):
        self.clear()
        mounts = pl.network_mounts()
        self._header("Zamontowane udziały")
        for m in mounts:
            self._item("folder-remote", m["label"], ("local", m["path"]), f"{m['source']}\n{m['path']}")
        if not mounts:
            self._item("dialog-information", "(brak)", None).setFlags(Qt.ItemIsEnabled)
        self._header("Moje serwery (SFTP / FTP)")
        cfg = getattr(self.panel.window(), "config", {}) or {}
        from . import servers as srv
        for s in cfg.get("servers", []):
            if s.get("host"):
                self._item("network-server", f"{s.get('name') or s['host']}   ({s.get('proto', 'sftp').upper()})",
                           ("server", s), srv.url(s))
        self._item("configure", "Zarządzaj serwerami…  (Ctrl+Shift+N)", ("servers", None))
        self._header("Komputery w sieci")
        self._hosts_header = self.count()
        self._searching = self._item("view-refresh", "Szukanie…", None)
        self._searching.setFlags(Qt.ItemIsEnabled)
        self._header("")
        self._item("folder-new", "Dodaj folder sieciowy…  (smb://, sftp://, ftp://, webdav://)", ("add", None))
        if self.count():
            self.setCurrentRow(len(mounts) + 1 if mounts else self.count() - 1)
        self._discover()

    def _discover(self):
        if not shutil.which("avahi-browse"):
            self._searching.setText("(wyszukiwanie wymaga avahi; możesz dodać folder sieciowy ręcznie)")
            return
        self.hosts = {}
        self._proc = p = QProcess(self)
        p.finished.connect(lambda *_: self._parse(bytes(p.readAllStandardOutput()).decode(errors="replace")))
        p.start("avahi-browse", ["-tpr", "_smb._tcp", "_sftp-ssh._tcp", "_webdav._tcp"])
        QTimer.singleShot(6000, lambda: p.state() != QProcess.NotRunning and p.kill())

    def _parse(self, out):
        try:
            row = self.row(self._searching)
        except RuntimeError:
            return
        found = []
        for line in out.splitlines():
            f = line.split(";")
            if len(f) < 9 or f[0] != "=":
                continue
            name, kind, host = f[3].replace("\\032", " "), f[4], f[6]
            scheme = {"_smb._tcp": "smb", "_sftp-ssh._tcp": "sftp", "_webdav._tcp": "webdav"}.get(kind, "smb")
            key = (scheme, host)
            if key in self.hosts:
                continue
            self.hosts[key] = name
            found.append((scheme, host, name))
        self.takeItem(row)
        if not found:
            it = QListWidgetItem(QIcon.fromTheme("dialog-information"), "(nic nie znaleziono)")
            it.setFlags(Qt.ItemIsEnabled)
            self.insertItem(row, it)
            return
        for i, (scheme, host, name) in enumerate(sorted(found, key=lambda x: x[2].lower())):
            icon = {"smb": "network-workgroup", "sftp": "network-server", "webdav": "folder-cloud"}[scheme]
            it = QListWidgetItem(QIcon.fromTheme(icon, QIcon.fromTheme("network-server")),
                                 f"{name}   ({scheme.upper()})")
            it.setData(ROLE, ("url", f"{scheme}://{host.rstrip('.')}/"))
            it.setToolTip(f"{scheme}://{host}/")
            self.insertItem(row + i, it)

    def _activated(self, it):
        data = it.data(ROLE)
        if not data:
            return
        kind, val = data
        if kind == "local":
            self.open_local.emit(val)
        elif kind == "url":
            self.open_url.emit(val)
        elif kind == "server":
            from . import servers as srv
            srv.connect(self.panel, val)
        elif kind == "servers":
            from . import servers as srv
            srv.open_dialog(self.panel.window())
        elif kind == "add":
            url, ok = QInputDialog.getText(self, "Folder sieciowy",
                                           "Adres, np. smb://serwer/udział, sftp://user@host/home/user:")
            if ok and url.strip():
                self.open_url.emit(url.strip())
