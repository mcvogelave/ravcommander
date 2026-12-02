"""Połączenia z serwerami SFTP/FTP (1.4, etap 3).

Zapisane serwery (config `servers`: nazwa, protokół, host, port, użytkownik, folder) otwiera się w panelu
jak zwykły folder. Montowanie robi `network.mount_url` (kio-fuse z oknem logowania KDE i portfelem KWallet,
potem gio/gvfs). Gdy obu brakuje albo zawiodą, SFTP montujemy programem `sshfs` w
~/.cache/rav-commander/serwery/<nazwa> (klucz SSH albo hasło wpisane w okienku – hasło nie jest zapisywane).
"""
import os
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

PROTOS = [("sftp", "SFTP (SSH)", 22), ("ftp", "FTP", 21), ("ftps", "FTPS (FTP z TLS)", 21),
          ("webdav", "WebDAV", 80), ("webdavs", "WebDAV z TLS", 443), ("smb", "Windows / Samba (SMB)", 445)]
DEFAULT_PORT = {p: port for p, _l, port in PROTOS}
MOUNT_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "rav-commander" / "serwery"


def url(s):
    """Adres do montowania, np. sftp://ja@serwer:2222/home/ja."""
    proto = s.get("proto", "sftp")
    host = s.get("host", "").strip()
    user = s.get("user", "").strip()
    port = int(s.get("port") or 0)
    path = "/" + s.get("path", "").strip().lstrip("/")
    auth = quote(user, safe="") + "@" if user else ""
    port_s = f":{port}" if port and port != DEFAULT_PORT.get(proto) else ""
    return f"{proto}://{auth}{host}{port_s}{path if path != '/' else '/'}"


def _safe(name):
    return re.sub(r"[^\w.-]+", "_", name).strip("_") or "serwer"


def sshfs_mountpoint(s):
    return MOUNT_DIR / _safe(s.get("name") or s.get("host", ""))


def is_mounted(path):
    path = os.path.realpath(path)
    try:
        for line in Path("/proc/self/mounts").read_text().splitlines():
            parts = line.split()
            if len(parts) > 1 and parts[1].replace("\\040", " ") == path:
                return True
    except OSError:
        pass
    return False


def mount_sshfs(parent, s):
    """Montuje SFTP przez sshfs. Zwraca (ścieżka, błąd)."""
    exe = shutil.which("sshfs")
    if not exe:
        return None, "Brak programu sshfs (sudo pacman -S sshfs)."
    mp = sshfs_mountpoint(s)
    if is_mounted(mp):
        return str(mp), ""
    mp.mkdir(parents=True, exist_ok=True)
    user = s.get("user", "").strip()
    remote = f"{user + '@' if user else ''}{s['host']}:{s.get('path', '').strip() or ''}"
    base = [exe, remote, str(mp), "-p", str(int(s.get("port") or 22)),
            "-o", "reconnect,ServerAliveInterval=15,ConnectTimeout=10,StrictHostKeyChecking=accept-new"]
    r = subprocess.run(base + ["-o", "BatchMode=yes"], capture_output=True, text=True, timeout=60)
    if r.returncode == 0:
        return str(mp), ""
    pw, ok = QInputDialog.getText(parent, "Hasło SFTP", f"Hasło dla {user or 'użytkownika'}@{s['host']}:\n"
                                  "(nie jest nigdzie zapisywane)", QLineEdit.Password)
    if not ok:
        return None, "Anulowano."
    r = subprocess.run(base + ["-o", "password_stdin"], input=pw + "\n", capture_output=True, text=True, timeout=60)
    if r.returncode == 0:
        return str(mp), ""
    return None, (r.stderr or r.stdout).strip()[-400:] or "sshfs nie połączył się."


def unmount(path):
    for exe in ("fusermount3", "fusermount"):
        if shutil.which(exe):
            r = subprocess.run([exe, "-u", str(path)], capture_output=True, text=True)
            return r.returncode == 0, r.stderr.strip()
    return False, "Brak fusermount."


def connect(panel, s):
    """Otwiera serwer w panelu: kio-fuse / gio, a dla SFTP na końcu sshfs."""
    from .network import mount_url
    win = panel.window()
    u = url(s)
    win.statusBar().showMessage(f"Łączenie z {s.get('name') or u}…", 15000)

    def done(local, err):
        if local and os.path.isdir(local):
            win.statusBar().showMessage(f"Połączono: {u}", 4000)
            panel.set_path(local)
            return
        if s.get("proto") == "sftp":
            local, err2 = mount_sshfs(win, s)
            if local:
                win.statusBar().showMessage(f"Połączono przez sshfs: {u}", 4000)
                panel.set_path(local)
                return
            err = (err + "\n\n" if err else "") + "sshfs: " + err2
        win.statusBar().clearMessage()
        QMessageBox.warning(win, "Serwer", f"Nie udało się połączyć z {u}\n\n{err}\n\n"
                            "Potrzebne jest jedno z: kio-fuse (KDE), gvfs, a dla SFTP także sshfs.")
    mount_url(panel, u, done)


class ServersDialog(QDialog):
    """Lista zapisanych serwerów + formularz. Enter / dwuklik = połącz w aktywnym panelu."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Serwery SFTP / FTP")
        self.resize(720, 420)
        self.items = [dict(s) for s in win.config.get("servers", [])]
        lay = QHBoxLayout(self)
        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._load)
        self.list.itemActivated.connect(lambda _it: self._connect())
        left.addWidget(self.list)
        row = QHBoxLayout()
        b_new = QPushButton(QIcon.fromTheme("list-add"), "Nowy")
        b_new.clicked.connect(self._new)
        b_del = QPushButton(QIcon.fromTheme("list-remove"), "Usuń")
        b_del.clicked.connect(self._delete)
        row.addWidget(b_new)
        row.addWidget(b_del)
        left.addLayout(row)
        lay.addLayout(left, 2)

        right = QWidget()
        form = QFormLayout(right)
        self.f_name = QLineEdit()
        self.f_proto = QComboBox()
        for p, label, _port in PROTOS:
            self.f_proto.addItem(label, p)
        self.f_host = QLineEdit()
        self.f_host.setPlaceholderText("np. 192.168.1.10 albo serwer.pl")
        self.f_port = QSpinBox()
        self.f_port.setRange(0, 65535)
        self.f_port.setSpecialValueText("domyślny")
        self.f_user = QLineEdit()
        self.f_path = QLineEdit()
        self.f_path.setPlaceholderText("/ (pusty = folder domowy na serwerze)")
        self.f_url = QLabel()
        self.f_url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.f_url.setStyleSheet("color: gray;")
        form.addRow("Nazwa:", self.f_name)
        form.addRow("Rodzaj:", self.f_proto)
        form.addRow("Serwer:", self.f_host)
        form.addRow("Port:", self.f_port)
        form.addRow("Użytkownik:", self.f_user)
        form.addRow("Folder:", self.f_path)
        form.addRow("Adres:", self.f_url)
        note = QLabel("Hasła nie są zapisywane w Rav Commanderze. KDE pyta o nie przy łączeniu "
                      "i może je zapamiętać w portfelu KWallet; przy SFTP najwygodniej używać klucza SSH.")
        note.setWordWrap(True)
        note.setStyleSheet("color: gray;")
        form.addRow(note)
        for w in (self.f_name, self.f_host, self.f_user, self.f_path):
            w.textEdited.connect(self._store)
        self.f_port.valueChanged.connect(self._store)
        self.f_proto.currentIndexChanged.connect(self._store)
        btns = QHBoxLayout()
        self.b_left = QPushButton(QIcon.fromTheme("network-connect"), "Połącz w lewym")
        self.b_left.clicked.connect(lambda: self._connect(win.left))
        self.b_right = QPushButton(QIcon.fromTheme("network-connect"), "Połącz w prawym")
        self.b_right.clicked.connect(lambda: self._connect(win.right))
        self.b_off = QPushButton(QIcon.fromTheme("network-disconnect"), "Rozłącz sshfs")
        self.b_off.clicked.connect(self._disconnect)
        btns.addWidget(self.b_left)
        btns.addWidget(self.b_right)
        btns.addWidget(self.b_off)
        form.addRow(btns)
        b_close = QPushButton("Zamknij")
        b_close.clicked.connect(self.accept)
        form.addRow(b_close)
        lay.addWidget(right, 3)
        self.form = right
        self._fill()
        if not self.items:
            self._new()

    # ------------------------------------------------------------ lista
    def _fill(self, row=0):
        self.list.blockSignals(True)
        self.list.clear()
        for s in self.items:
            QListWidgetItem(QIcon.fromTheme("network-server"), s.get("name") or s.get("host") or "(bez nazwy)", self.list)
        self.list.blockSignals(False)
        if self.items:
            self.list.setCurrentRow(min(row, len(self.items) - 1))
        self.form.setEnabled(bool(self.items))

    def _load(self, row):
        if not (0 <= row < len(self.items)):
            return
        s = self.items[row]
        for w in (self.f_name, self.f_host, self.f_user, self.f_path, self.f_port, self.f_proto):
            w.blockSignals(True)
        self.f_name.setText(s.get("name", ""))
        self.f_proto.setCurrentIndex(max(0, self.f_proto.findData(s.get("proto", "sftp"))))
        self.f_host.setText(s.get("host", ""))
        self.f_port.setValue(int(s.get("port") or 0))
        self.f_user.setText(s.get("user", ""))
        self.f_path.setText(s.get("path", ""))
        for w in (self.f_name, self.f_host, self.f_user, self.f_path, self.f_port, self.f_proto):
            w.blockSignals(False)
        self._show_url()

    def _store(self, *_):
        row = self.list.currentRow()
        if not (0 <= row < len(self.items)):
            return
        s = self.items[row]
        s.update(name=self.f_name.text().strip(), proto=self.f_proto.currentData(), host=self.f_host.text().strip(),
                 port=self.f_port.value(), user=self.f_user.text().strip(), path=self.f_path.text().strip())
        self.list.item(row).setText(s["name"] or s["host"] or "(bez nazwy)")
        self._show_url()
        self._save()

    def _show_url(self):
        row = self.list.currentRow()
        s = self.items[row] if 0 <= row < len(self.items) else {}
        self.f_url.setText(url(s) if s.get("host") else "")
        self.b_off.setVisible(s.get("proto") == "sftp" and is_mounted(sshfs_mountpoint(s)))

    def _save(self):
        self.win.config["servers"] = [dict(s) for s in self.items]
        self.win.config.save()

    def _new(self):
        self.items.append(dict(name=f"Serwer {len(self.items) + 1}", proto="sftp", host="", port=0, user="", path=""))
        self._fill(len(self.items) - 1)
        self._save()
        self.f_host.setFocus()

    def _delete(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.items):
            del self.items[row]
            self._fill(row)
            self._save()

    def _connect(self, panel=None):
        row = self.list.currentRow()
        if not (0 <= row < len(self.items)) or not self.items[row].get("host"):
            QMessageBox.information(self, "Serwer", "Wpisz adres serwera.")
            return
        self._save()
        self.accept()
        connect(panel or self.win.active, self.items[row])

    def _disconnect(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.items):
            mp = sshfs_mountpoint(self.items[row])
            for p in (self.win.left, self.win.right):
                if p.path and os.path.realpath(p.path).startswith(str(mp)):
                    p.set_path(str(Path.home()))
            ok, err = unmount(mp)
            if not ok:
                QMessageBox.warning(self, "Rozłącz", err or "Nie udało się odmontować.")
            self._show_url()


def open_dialog(win):
    ServersDialog(win).exec()
