"""Pomoc → Sprawdź program (wersja 1.9): które programy systemowe są zainstalowane, a których brakuje.

Rav Commander działa bez nich, ale wtedy część funkcji jest wyłączona (np. podgląd DjVu, muzyka z Amigi).
Lista `PROGRAMS`: (programy – wystarczy jeden, pakiet, AUR?, do czego, grupa). Przy znalezionym programie
pytamy `pacman -Qqo`, z jakiego pakietu jest (gdy pacman jest), żeby pokazać prawdziwą nazwę.
Przycisk „Zainstaluj w Konsoli” otwiera terminal z gotowym `sudo pacman -S --needed …` (hasło wpisuje Rav).
"""
import glob
import os
import shutil
import subprocess

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QIcon
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout,
)

# (programy, pakiet, aur, do czego, grupa)
PROGRAMS = [
    (["7z"], "7zip", False, "archiwa 7z/rar/iso jak foldery, pakowanie, zapis do ZIP/7z", "Archiwa"),
    (["zip"], "zip", False, "pakowanie ZIP z podziałem na części", "Archiwa"),
    (["zstd"], "zstd", False, "archiwa .tar.zst", "Archiwa"),
    (["unlzx"], "unlzx", True, "archiwa Amigi .lzx jak foldery", "Archiwa"),
    (["undms", "xdms"], "undms", True, "dyskietki Amigi .dms", "Archiwa"),
    (["ddjvu", "djvused"], "djvulibre", False, "podgląd DjVu (F3)", "Podgląd"),
    (["pdftoppm"], "poppler", False, "podgląd PDF, gdy brak QtPdf", "Podgląd"),
    (["ffmpegthumbnailer"], "ffmpegthumbnailer", False, "miniatury filmów", "Podgląd"),
    (["f3d"], "f3d", False, "podgląd obiektów 3D", "Podgląd"),
    (["openmpt123", "xmp"], "libopenmpt", False, "muzyka z Amigi (MOD, XM, S3M, MED…)", "Muzyka"),
    (["sidplayfp"], "sidplayfp", False, "muzyka z C64 (SID)", "Muzyka"),
    (["mpv", "ffplay"], "mpv", False, "muzyka MP3/OGG/FLAC w tle", "Muzyka"),
    (["lame"], "lame", False, "wtyczka MOD/SID → MP3", "Muzyka"),
    (["x64sc", "x64"], "vice", False, "emulator C64 (Shift+F3)", "Emulatory i retro"),
    (["amiberry"], "amiberry", True, "emulator Amigi (Shift+F3)", "Emulatory i retro"),
    (["64tass"], "64tass", True, "sprawdzenie plików .asm z disassemblera", "Emulatory i retro"),
    (["qdbus6", "qdbus"], "qt6-tools", False, "tapety (D-Bus Plasmy), sesja KDE", "KDE"),
    (["plasma-apply-wallpaperimage"], "plasma-workspace", False, "tapeta na wszystkich ekranach", "KDE"),
    (["ktrash6", "gio"], "kio", False, "kosz (Opróżnij kosz)", "KDE"),
    (["kioclient", "kioclient5"], "kde-cli-tools", False, "otwieranie adresów sieciowych", "KDE"),
    (["konsole"], "konsole", False, "Terminal tutaj (Shift+F4)", "KDE"),
    (["dolphin"], "dolphin", False, "przycisk Dolphina na pasku", "KDE"),
    (["xdg-mime"], "xdg-utils", False, "domyślne programy do plików", "System"),
    (["fish"], "fish", False, "własne polecenia przycisków", "System"),
    (["udisksctl"], "udisks2", False, "montowanie i odłączanie dysków", "Dyski i sieć"),
    (["partitionmanager"], "partitionmanager", False, "Menedżer partycji z menu dysków", "Dyski i sieć"),
    (["gparted"], "gparted", False, "GParted z menu dysków", "Dyski i sieć"),
    (["avahi-browse"], "avahi", False, "komputery w sieci (Sieć)", "Dyski i sieć"),
    (["kio-fuse"], "kio-fuse", False, "montowanie udziałów sieciowych i serwerów", "Dyski i sieć"),
    (["sshfs"], "sshfs", False, "serwery SFTP, gdy brak kio-fuse", "Dyski i sieć"),
]

KIO_FUSE = ["/usr/lib/kio-fuse", "/usr/lib/kf6/kio-fuse", "/usr/lib/kf5/kio-fuse", "/usr/libexec/kio-fuse"]

# moduły Qt dołączane osobno (na Archu w pakietach qt6-…; z pip są w PySide6)
QT_MODULES = [("PySide6.QtMultimedia", "qt6-multimedia", "podgląd filmów i dźwięku"),
              ("PySide6.QtPdf", "qt6-webengine", "szybki podgląd PDF (inaczej pdftoppm)")]


def find(progs):
    for p in progs:
        if p == "kio-fuse":
            hit = shutil.which(p) or next((x for x in KIO_FUSE if os.path.exists(x)), None)
            hit = hit or next(iter(glob.glob("/usr/lib*/**/kio-fuse", recursive=False)), None)
        else:
            hit = shutil.which(p)
        if hit:
            return p, hit
    return None, None


def owner(path):
    """Pakiet, z którego jest plik (pacman -Qqo), albo None."""
    if not shutil.which("pacman"):
        return None
    try:
        r = subprocess.run(["pacman", "-Qqo", path], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def check():
    """[(grupa, programy, do czego, znaleziony, ścieżka, pakiet, aur)] + moduły Qt."""
    out = []
    for progs, pkg, aur, what, group in PROGRAMS:
        name, path = find(progs)
        out.append((group, progs, what, name, path, pkg, aur))
    for mod, pkg, what in QT_MODULES:
        try:
            __import__(mod)
            ok = True
        except ImportError:
            ok = False
        out.append(("Moduły Qt", [mod.split(".")[1]], what, mod if ok else None, "PySide6" if ok else None, pkg,
                    False))
    return out


def install_commands(rows):
    pac = sorted({r[5] for r in rows if r[3] is None and not r[6]})
    aur = sorted({r[5] for r in rows if r[3] is None and r[6]})
    cmds = []
    if pac:
        cmds.append("sudo pacman -S --needed " + " ".join(pac))
    if aur:
        helper = "paru" if shutil.which("paru") and not shutil.which("yay") else "yay"
        cmds.append(f"{helper} -S --needed " + " ".join(aur))
    return cmds


class DoctorDialog(QDialog):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Sprawdź program – programy systemowe")
        self.setWindowIcon(QIcon.fromTheme("system-run"))
        lay = QVBoxLayout(self)
        self.head = QLabel()
        self.head.setWordWrap(True)
        lay.addWidget(self.head)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Program", "Do czego", "Stan", "Pakiet"])
        self.tree.setRootIsDecorated(True)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        self.cmd = QLabel()
        self.cmd.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.cmd.setWordWrap(True)
        lay.addWidget(self.cmd)
        row = QHBoxLayout()
        self.b_copy = QPushButton(QIcon.fromTheme("edit-copy"), "Kopiuj polecenie")
        self.b_copy.clicked.connect(self.copy)
        self.b_inst = QPushButton(QIcon.fromTheme("utilities-terminal"), "Zainstaluj w Konsoli")
        self.b_inst.clicked.connect(self.install)
        b_again = QPushButton(QIcon.fromTheme("view-refresh"), "Sprawdź ponownie")
        b_again.clicked.connect(self.fill)
        for b in (self.b_copy, self.b_inst, b_again):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Zamknij")
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(860, 620)
        self.fill()

    def fill(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.rows = check()
            self.tree.clear()
            groups = {}
            ok_brush, bad_brush = QBrush(QColor("#5cb85c")), QBrush(QColor("#e0a030"))
            for group, progs, what, name, path, pkg, aur in self.rows:
                g = groups.get(group)
                if g is None:
                    g = groups[group] = QTreeWidgetItem(self.tree, [group])
                    g.setFirstColumnSpanned(True)
                    f = g.font(0)
                    f.setBold(True)
                    g.setFont(0, f)
                if name:
                    real = owner(path) if path and path.startswith("/") else None
                    it = QTreeWidgetItem(g, [name, what, "✓ jest", real or pkg])
                    it.setForeground(2, ok_brush)
                    it.setToolTip(2, path or "")
                else:
                    it = QTreeWidgetItem(g, [" / ".join(progs), what, "✗ brak", pkg + (" (AUR)" if aur else "")])
                    it.setForeground(2, bad_brush)
            self.tree.expandAll()
            for c in (0, 2, 3):
                self.tree.resizeColumnToContents(c)
        finally:
            QApplication.restoreOverrideCursor()
        missing = sum(1 for r in self.rows if r[3] is None)
        self.cmds = install_commands(self.rows)
        self.head.setText(f"Sprawdzono {len(self.rows)} programów i modułów: brakuje {missing}. "
                          "Wszystkie są opcjonalne – bez nich wyłączona jest tylko funkcja z kolumny „Do czego”."
                          if missing else f"Wszystkie {len(self.rows)} programy i moduły są zainstalowane.")
        self.cmd.setText("<br>".join(f"<code>{c}</code>" for c in self.cmds) if self.cmds else "")
        self.b_copy.setEnabled(bool(self.cmds))
        self.b_inst.setEnabled(bool(self.cmds))

    def copy(self):
        QApplication.clipboard().setText("\n".join(self.cmds))
        self.win.statusBar().showMessage("Skopiowano polecenie instalacji", 3000)

    def install(self):
        script = "; and ".join(self.cmds) + "; echo; echo 'Gotowe – można zamknąć okno.'"
        term = shutil.which("konsole")
        try:
            if term:
                subprocess.Popen([term, "--hold", "-e", "fish" if shutil.which("fish") else "bash", "-c",
                                  script if shutil.which("fish") else script.replace("; and ", " && ")],
                                 start_new_session=True)
            else:
                subprocess.Popen(["xterm", "-e", "bash", "-c", script.replace("; and ", " && ")],
                                 start_new_session=True)
        except OSError as e:
            self.cmd.setText(f"Nie udało się otworzyć terminala: {e}. Skopiuj polecenie i wklej je ręcznie.")


def show(win):
    DoctorDialog(win).exec()

