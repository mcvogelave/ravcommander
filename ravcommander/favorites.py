"""Lewy panel jak w Dolphinie: Miejsca, Zdalne, Ostatnie, Urządzenia, Urządzenia wymienne.

Miejsca pochodzą z ~/.local/share/user-places.xbel (wspólne z Dolphinem) i z config.json
(wpisy „tylko dla Rav Commandera”). Prawy przycisk myszy: dodaj, edytuj, usuń/ukryj wpis.
"""
import os
import shutil
import stat
import time
from pathlib import Path

from PySide6.QtCore import QDateTime, QUrl, QMimeDatabase, QProcess, QRect, QSize, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QActionGroup, QColor, QCursor, QFont, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QStyledItemDelegate, QToolButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import places as pl
from .filepanel import DRIVE_NAMES, SYSTEM_MOUNTS, drive_name, edit_drive_alias, is_system_mount, list_drives
from .fileops import human_size

PATH_ROLE = Qt.UserRole
USAGE_ROLE = Qt.UserRole + 1
ENTRY_ROLE = Qt.UserRole + 2      # słownik opisujący wpis
EJECT_ROLE = Qt.UserRole + 3      # urządzenie wymienne: pokazuj ⏏

DEFAULT_PLACES = [
    ("Katalog domowy", QStandardPaths.HomeLocation, "user-home"),
    ("Pulpit", QStandardPaths.DesktopLocation, "user-desktop"),
    ("Dokumenty", QStandardPaths.DocumentsLocation, "folder-documents"),
    ("Pobrane", QStandardPaths.DownloadLocation, "folder-download"),
    ("Obrazy", QStandardPaths.PicturesLocation, "folder-pictures"),
    ("Muzyka", QStandardPaths.MusicLocation, "folder-music"),
    ("Filmy", QStandardPaths.MoviesLocation, "folder-videos"),
]

ICON_CHOICES = [
    "folder", "user-home", "user-desktop", "folder-documents", "folder-download", "folder-pictures",
    "folder-music", "folder-videos", "folder-games", "applications-games", "folder-favorites", "folder-development",
    "folder-cloud", "folder-network", "folder-publicshare", "folder-templates", "folder-text", "folder-important",
    "folder-red", "folder-green", "folder-yellow", "folder-orange", "folder-violet", "folder-grey",
    "drive-harddisk", "drive-removable-media", "network-server", "user-trash", "applications-other",
    "package-x-generic", "folder-script", "folder-book", "media-optical", "camera-photo", "audio-headphones",
]


def migrate_places(places):
    """Stary format (lista ścieżek) → lista słowników {label, path, icon}."""
    out = []
    for p in places or []:
        if isinstance(p, str):
            out.append({"label": Path(p).name or p, "path": p, "icon": "folder-favorites"})
        elif isinstance(p, dict) and p.get("path"):
            out.append(p)
    return out


class UsageDelegate(QStyledItemDelegate):
    """Pasek zajętości pod nazwą dysku i przycisk ⏏ dla nośników wymiennych."""

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        if index.data(USAGE_ROLE) is not None:
            s.setHeight(s.height() + 6)
        return QSize(s.width(), max(s.height(), 24))

    @staticmethod
    def eject_rect(rect):
        return QRect(rect.right() - 22, rect.y() + (rect.height() - 18) // 2, 18, 18)

    def paint(self, painter, option, index):
        usage = index.data(USAGE_ROLE)
        eject = index.data(EJECT_ROLE)
        opt = option
        if eject:
            opt.rect = QRect(option.rect.x(), option.rect.y(), option.rect.width() - 24, option.rect.height())
        if usage is None:
            super().paint(painter, opt, index)
        else:
            full = QRect(option.rect)
            opt.rect = QRect(opt.rect.x(), opt.rect.y(), opt.rect.width(), opt.rect.height() - 6)
            super().paint(painter, opt, index)
            bar = QRect(full.x() + 26, full.bottom() - 4, full.width() - 34 - (24 if eject else 0), 3)
            painter.fillRect(bar, QColor("#3a3d41"))
            fill = QRect(bar.x(), bar.y(), int(bar.width() * usage), bar.height())
            painter.fillRect(fill, QColor("#e5424d" if usage > 0.9 else "#2d9cdb"))
            option.rect = full
        if eject:
            r = self.eject_rect(option.rect if usage is None else option.rect)
            QIcon.fromTheme("media-eject").paint(painter, r)


# ============================================================================ okno dodawania/edycji
class PlaceDialog(QDialog):
    """Jak „Dodawanie wpisu do miejsc” w Dolphinie."""

    def __init__(self, parent, title, label="", path="", icon="folder", only_app=False, edit=False, scope=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(460)
        self.icon_name = icon or "folder"
        self.label = QLineEdit(label)
        self.label.setPlaceholderText("Wpisz opisową etykietę")
        self.path = QLineEdit(path)
        self.path.setClearButtonEnabled(True)
        browse = QToolButton()
        browse.setIcon(QIcon.fromTheme("document-open-folder", QIcon.fromTheme("folder-open")))
        browse.setToolTip("Wybierz folder")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.path, 1)
        row.addWidget(browse)
        self.icon_btn = QToolButton()
        self.icon_btn.setIconSize(QSize(56, 56))
        self.icon_btn.setFixedSize(76, 76)
        self.icon_btn.setToolTip("Zmień ikonę")
        self.icon_btn.setPopupMode(QToolButton.InstantPopup)
        self.icon_btn.setMenu(self._icon_menu())
        self._show_icon()
        self.only = QCheckBox("Tylko dla tego programu (Rav Commander)")
        self.only.setChecked(only_app)
        self.only.setToolTip("Bez zaznaczenia wpis jest globalny: zobaczysz go też w Dolphinie\n"
                             "i w oknach otwierania/zapisu plików KDE.")
        form = QFormLayout()
        form.addRow("Etykieta:", self.label)
        form.addRow("Miejsce:", row)
        form.addRow("Ikona:", self.icon_btn)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Cancel).setText("Anuluj")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.only)
        self.only.setVisible(scope)          # własne sekcje są zawsze tylko w Rav Commanderze
        lay.addWidget(bb)
        if not label:
            self.path.selectAll()
        self.path.setFocus()

    def _show_icon(self):
        self.icon_btn.setIcon(QIcon.fromTheme(self.icon_name, QIcon(self.icon_name) if "/" in self.icon_name
                                              else QIcon.fromTheme("folder")))

    def _icon_menu(self):
        m = QMenu(self)
        grid = QWidget()
        g = QGridLayout(grid)
        g.setSpacing(2)
        for i, name in enumerate(ICON_CHOICES):
            b = QToolButton()
            b.setIcon(QIcon.fromTheme(name))
            b.setIconSize(QSize(32, 32))
            b.setAutoRaise(True)
            b.setToolTip(name)
            b.clicked.connect(lambda _=False, n=name: (self._set_icon(n), m.close()))
            g.addWidget(b, i // 7, i % 7)
        from PySide6.QtWidgets import QWidgetAction
        wa = QWidgetAction(m)
        wa.setDefaultWidget(grid)
        m.addAction(wa)
        m.addSeparator()
        m.addAction("Inna ikona z motywu (nazwa)…", self._icon_by_name)
        m.addAction("Ikona z pliku…", self._icon_from_file)
        return m

    def _set_icon(self, name):
        self.icon_name = name
        self._show_icon()

    def _icon_by_name(self):
        n, ok = QInputDialog.getText(self, "Ikona", "Nazwa ikony z motywu (np. folder-steam):", text=self.icon_name)
        if ok and n.strip():
            self._set_icon(n.strip())

    def _icon_from_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Wybierz ikonę", str(Path.home()), "Obrazy (*.png *.svg *.svgz *.ico *.xpm)")
        if f:
            self._set_icon(f)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Wybierz folder", self.path.text() or str(Path.home()))
        if d:
            self.path.setText(d)
            if not self.label.text():
                self.label.setText(Path(d).name)

    def _ok(self):
        p = self.path.text().strip()
        if not p:
            self.path.setFocus()
            return
        if p.startswith(("/", "~")) and not os.path.isdir(os.path.expanduser(p)):
            QMessageBox.warning(self, "Miejsce", "Taki folder nie istnieje.")
            return
        if not self.label.text().strip():
            self.label.setText(Path(os.path.expanduser(p)).name or p)
        self.accept()

    def values(self):
        p = self.path.text().strip()
        if p.startswith("~"):
            p = os.path.expanduser(p)
        return self.label.text().strip(), p, self.icon_name, self.only.isChecked()




def _loc(e):
    """Ścieżka do pokazania w oknie edycji: folder albo adres (trash:/, smb://…)."""
    url = e.get("url") or ""
    if url.startswith(("file:", "/")) or e.get("source") == "rc":
        return e.get("path") or url
    return url


def show_properties(parent, path):
    """Okno właściwości KDE (to samo co w Dolphinie); bez KDE – własne, proste okno."""
    if not path:
        return
    paths = path if isinstance(path, list) else [path]
    path = paths[0]
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage
        iface = QDBusInterface("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1",
                               "org.freedesktop.FileManager1", QDBusConnection.sessionBus())
        if iface.isValid():
            r = iface.call("ShowItemProperties", [QUrl.fromLocalFile(p).toString() for p in paths], "")
            if r.type() != QDBusMessage.ErrorMessage:
                return
    except ImportError:
        pass
    PropertiesDialog(parent, path).exec()


class PropertiesDialog(QDialog):
    def __init__(self, parent, path):
        super().__init__(parent)
        p = Path(path)
        self.setWindowTitle(f"Właściwości – {p.name or path}")
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        st = p.stat()
        form.addRow("Położenie:", QLabel(str(p)))
        form.addRow("Rodzaj:", QLabel("Folder" if p.is_dir() else "Plik"))
        self.size = QLabel("liczenie…")
        form.addRow("Rozmiar:", self.size)
        form.addRow("Zmodyfikowano:", QLabel(QDateTime.fromSecsSinceEpoch(int(st.st_mtime)).toString("dd.MM.yyyy HH:mm")))
        try:
            import grp
            import pwd
            owner = f"{pwd.getpwuid(st.st_uid).pw_name} : {grp.getgrgid(st.st_gid).gr_name}"
        except (KeyError, ImportError):
            owner = f"{st.st_uid} : {st.st_gid}"
        form.addRow("Właściciel:", QLabel(owner))
        form.addRow("Uprawnienia:", QLabel(stat.filemode(st.st_mode)))
        try:
            v = os.statvfs(p)
            free, total = v.f_bavail * v.f_frsize, v.f_blocks * v.f_frsize
            form.addRow("Na dysku:", QLabel(f"wolne {human_size(free)} z {human_size(total)}"))
        except OSError:
            pass
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Zamknij")
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        for lbl in self.findChildren(QLabel):
            lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._walk = os.walk(p) if p.is_dir() else iter([(str(p.parent), [], [p.name])])
        self._tot = self._files = self._dirs = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(0)

    def _step(self):
        """Liczy rozmiar po kawałku, żeby okno nie zamarzało przy dużych folderach."""
        t = time.monotonic()
        try:
            while time.monotonic() - t < 0.03:
                root, dirs, files = next(self._walk)
                self._dirs += len(dirs)
                for f in files:
                    try:
                        self._tot += os.lstat(os.path.join(root, f)).st_size
                        self._files += 1
                    except OSError:
                        pass
            done = False
        except StopIteration:
            done = True
            self._timer.stop()
        self.size.setText(f"{human_size(self._tot)}  ({self._files} plików, {self._dirs} folderów)"
                          + ("" if done else " …"))


def place_key(e):
    """Stały klucz wpisu w Miejscach do zapamiętania kolejności (tylko w RC, Dolphin jej nie widzi)."""
    if e.get("source") == "rc":
        return "rc:" + (e.get("url") or e.get("path") or "")
    return "kde:" + str(e.get("id") or e.get("url") or e.get("path"))


def entry_key(e):
    """Klucz dowolnego wpisu lewego panelu do zapamiętania kolejności w sekcji (od 1.2)."""
    k = e.get("kind")
    if k == "place":
        return place_key(e)
    if k == "removable":
        return f"removable:{e.get('dev')}"
    return f"{k}:{e.get('url') or e.get('path') or e.get('id')}"


# ============================================================================ panel
class FavoritesPanel(QTreeWidget):
    open_path = Signal(str)
    lock_changed = Signal(bool)

    def __init__(self, config, win=None, parent=None):
        super().__init__(parent)
        self.config = config
        self.win = win
        self.config["places"] = migrate_places(self.config.get("places"))
        self.setObjectName("Favorites")
        self.setHeaderHidden(True)
        self.setIndentation(8)
        self.setRootIsDecorated(False)
        self.setItemDelegate(UsageDelegate(self))
        self.setFocusPolicy(Qt.ClickFocus)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setIconSize(QSize(18, 18))
        self.setMinimumWidth(140)
        self.setMouseTracking(True)
        self.itemClicked.connect(self._clicked)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        # przestawianie wpisów myszą (Miejsca i własne sekcje) – od 1.2
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self._sig = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(3000)        # nowe pendrive'y, montowanie, udziały sieciowe
        # 1.3: kłódka w lewym dolnym rogu – blokuje szerokość panelu
        from PySide6.QtWidgets import QToolButton
        self.lock_btn = QToolButton(self)
        self.lock_btn.setCheckable(True)
        self.lock_btn.setAutoRaise(True)
        self.lock_btn.setFocusPolicy(Qt.NoFocus)
        self.lock_btn.toggled.connect(self._lock_toggled)
        self.lock_btn.setChecked(bool(self.config.get("favorites_locked", False)))
        self._lock_toggled(self.lock_btn.isChecked(), save=False)
        self.rebuild()

    # ------------------------------------------------------------ budowa listy
    def _section(self, title, key):
        it = QTreeWidgetItem(self, [title])
        it.setFlags(Qt.ItemIsEnabled)
        it.setData(0, ENTRY_ROLE, {"kind": "section", "key": key})
        f = QFont(self.font())
        f.setPointSizeF(f.pointSizeF() * 0.9)
        it.setFont(0, f)
        it.setForeground(0, QColor("#8a8f98"))
        it.setExpanded(True)
        return it

    def _entry(self, parent, name, path, icon, entry, usage=None, tip=None):
        it = QTreeWidgetItem(parent, [name])
        ic = QIcon.fromTheme(icon) if "/" not in (icon or "") else QIcon(icon)
        it.setIcon(0, ic if not ic.isNull() else QIcon.fromTheme("folder"))
        it.setData(0, PATH_ROLE, path)
        it.setData(0, ENTRY_ROLE, entry)
        it.setToolTip(0, tip or path or "")
        if usage is not None:
            it.setData(0, USAGE_ROLE, usage)
        if entry.get("hidden"):
            it.setForeground(0, QColor("#7a7f88"))
        if path and path.startswith("/") and not os.path.exists(path):
            it.setForeground(0, QColor("#7a7f88"))
            it.setToolTip(0, f"{path}\n(nie istnieje)")
        return it

    def _all_places(self):
        kde = pl.load_kde_places()
        if kde is None:                                   # brak KDE: domyślny zestaw
            kde = []
            for name, loc, icon in DEFAULT_PLACES:
                p = QStandardPaths.writableLocation(loc)
                if p and Path(p).is_dir() and p not in [k["path"] for k in kde]:
                    kde.append(dict(id=p, label=name, url="file://" + p, path=p, icon=icon, group="places",
                                    system=True, hidden=False, only_app=False, source="default"))
            kde.append(dict(id="trash", label="Kosz", url="trash:/", path=str(pl.TRASH), icon="user-trash",
                            group="places", system=True, hidden=False, only_app=False, source="default"))
        for i, p in enumerate(self.config["places"]):
            kde.append(dict(id=f"rc:{i}", label=p.get("label") or Path(p["path"]).name, url=p["path"],
                            path=p["path"] if p["path"].startswith("/") else pl.url_to_path(p["path"]),
                            icon=p.get("icon") or "folder", group=pl.group_of(pl.path_to_url(p["path"])) or "places",
                            system=False, hidden=p.get("hidden", False), only_app=True, source="rc", index=i))
        return kde

    def _lock_toggled(self, on, save=True):
        icon = QIcon.fromTheme("object-locked" if on else "object-unlocked")
        self.lock_btn.setIcon(icon)
        self.lock_btn.setText("" if not icon.isNull() else ("🔒" if on else "🔓"))
        self.lock_btn.setToolTip("Szerokość panelu zablokowana – kliknij, żeby odblokować" if on
                                 else "Zablokuj szerokość panelu")
        if save:
            self.config["favorites_locked"] = on
            self.config.save()
            self.lock_changed.emit(on)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "lock_btn"):
            sz = self.lock_btn.sizeHint()
            self.lock_btn.resize(sz)
            self.lock_btn.move(2, self.height() - sz.height() - 2)
            self.lock_btn.raise_()

    def rebuild(self):
        sb = self.verticalScrollBar().value()
        self.clear()
        show_hidden = self.config.get("show_hidden_places", False)
        entries = [e for e in self._all_places() if show_hidden or not e["hidden"]]
        self._any_hidden = any(e["hidden"] for e in self._all_places())

        sec = self._section("Miejsca", "places")
        natural = [e for e in entries if e["group"] == "places"]
        for e in natural:
            self._entry(sec, e["label"], e["path"], e["icon"], dict(e, kind="place"),
                        tip=(e["path"] or e["url"]) + ("\nTylko w Rav Commanderze" if e["only_app"] else ""))

        for si, cs in enumerate(self.config.get("custom_sections") or []):
            sec = self._section(cs.get("title") or "Sekcja", f"custom:{si}")
            sec.setData(0, ENTRY_ROLE, {"kind": "section", "key": f"custom:{si}", "custom": si})
            for ii, p in enumerate(cs.get("items", [])):
                path = os.path.expanduser(p["path"]) if p["path"].startswith(("/", "~")) else None
                self._entry(sec, p.get("label") or Path(p["path"]).name, path, p.get("icon") or "folder",
                            dict(kind="place" if path else "remote", label=p.get("label"), url=p["path"], path=path,
                                 icon=p.get("icon"), source="custom", section=si, index=ii, system=False,
                                 hidden=False, only_app=True), tip=p["path"])

        sec = self._section("Zdalne", "remote")
        remote = [e for e in entries if e["group"] == "remote"]
        if not any(e["url"].startswith("remote:") for e in remote):
            remote.insert(0, dict(id="remote:/", label="Sieć", url="remote:/", path=None, icon="folder-network",
                                  group="remote", system=True, hidden=False, only_app=False, source="default"))
        for e in remote:
            self._entry(sec, e["label"], e["path"], e["icon"], dict(e, kind="remote"), tip=e["url"])
        for m in pl.network_mounts():
            self._entry(sec, m["label"], m["path"], "folder-remote", {"kind": "netmount", **m},
                        tip=f"{m['source']}\n{m['path']}")

        sec = self._section("Ostatnie", "recent")
        rec = [e for e in entries if e["group"] == "recent"]
        if not rec:
            rec = [dict(label="Ostatnie pliki", url="recentlyused:/files", icon="document-open-recent"),
                   dict(label="Ostatnie miejsca", url="recentlyused:/locations", icon="folder-open-recent")]
        for e in rec:
            kind = "recent_files" if "files" in e["url"] else "recent_dirs"
            self._entry(sec, e["label"], None, e["icon"], dict(e, kind=kind), tip=e["label"])

        removable = pl.removable_devices()
        rem_mounts = {d["mount"] for d in removable if d["mount"]} | {m["path"] for m in pl.network_mounts()}
        sec = self._section("Urządzenia", "drives")
        short = self.config.get("drives_view", "full") == "short"
        drives = list_drives()
        root_dev = next((bytes(v.device()).decode() for _n, r, v in drives if r == "/"), None)
        for name, root, vol in drives:
            if root in rem_mounts:
                continue
            dev = bytes(vol.device()).decode()
            if short and root != "/" and (dev == root_dev or is_system_mount(root)):
                continue                       # skrócony: bez podwolumenów btrfs i katalogów systemowych
            total = vol.bytesTotal()
            usage = 1 - vol.bytesAvailable() / total if total else 0
            it = self._entry(sec, name, root, "drive-harddisk",
                             {"kind": "drive", "path": root, "dev": dev}, usage)
            it.setToolTip(0, f"{root}\nwolne {human_size(vol.bytesAvailable())} z {human_size(total)}")

        if removable:
            sec = self._section("Urządzenia wymienne", "removable")
            for d in removable:
                name = (drive_name(d["mount"], dev=d["dev"]) if d["mount"] or DRIVE_NAMES["mode"] != "name"
                        else d["label"]) or f"Nośnik wymienny {human_size(d['size'])}"
                usage = None
                tip = f"{d['dev']} ({d['fstype']}), {human_size(d['size'])}"
                if d["mount"]:
                    try:
                        st = os.statvfs(d["mount"])
                        total = st.f_blocks * st.f_frsize
                        usage = 1 - (st.f_bavail * st.f_frsize) / total if total else 0
                        tip += f"\n{d['mount']}\nwolne {human_size(st.f_bavail * st.f_frsize)}"
                    except OSError:
                        pass
                else:
                    tip += "\nniezamontowany – kliknij, żeby otworzyć"
                it = self._entry(sec, name, d["mount"] or None,
                                 "media-optical" if d["optical"] else "drive-removable-media-usb",
                                 {"kind": "removable", **d}, usage, tip)
                it.setData(0, EJECT_ROLE, True)
        for i in range(self.topLevelItemCount()):
            self._apply_order(self.topLevelItem(i))
        self.expandAll()
        self.verticalScrollBar().setValue(sb)

    def _signature(self):
        return (repr(pl.removable_devices()), repr([m["path"] for m in pl.network_mounts()]),
                repr([r for _n, r, _v in list_drives()]))

    def _poll(self):
        if not self.isVisible():
            return
        sig = self._signature()
        if self._sig is not None and sig != self._sig:
            self.rebuild()
        self._sig = sig

    # ------------------------------------------------------------ kliknięcia
    def mouseReleaseEvent(self, e):
        it = self.itemAt(e.position().toPoint())
        if it and it.data(0, EJECT_ROLE) and e.button() == Qt.LeftButton:
            r = UsageDelegate.eject_rect(self.visualItemRect(it))
            if r.contains(e.position().toPoint()):
                self.eject(it.data(0, ENTRY_ROLE))
                return
        super().mouseReleaseEvent(e)

    def _clicked(self, item, _col):
        e = item.data(0, ENTRY_ROLE) or {}
        r = UsageDelegate.eject_rect(self.visualItemRect(item))
        if e.get("kind") == "removable" and r.contains(self.viewport().mapFromGlobal(QCursor.pos())):
            return
        self.activate(e, item)

    def activate(self, e, item=None, how="here"):
        kind = e.get("kind")
        if kind in ("place", "drive", "netmount") and e.get("path"):
            self._open(e["path"], how)
        elif kind in ("place", "remote"):
            self._open(e.get("url") or "remote:/", how)      # Sieć i adresy smb:// itp. w panelu
        elif kind == "recent_files":
            self._recent_menu(item, files=True)
        elif kind == "recent_dirs":
            self._recent_menu(item, files=False)
        elif kind == "removable":
            if e.get("mount"):
                self._open(e["mount"], how)
            else:
                self.mount(e, how)

    def _open(self, path, how="here", select=None):
        if self.win is None:
            self.open_path.emit(path)
            return
        self.win.open_place(path, how, select)

    def _msg(self, text, ms=5000):
        if self.win is not None:
            self.win.statusBar().showMessage(text, ms)

    def _open_remote(self, e):
        url = e.get("url", "")
        if url.startswith("remote:"):
            g = pl.gvfs_dir()
            mounts = pl.network_mounts()
            if mounts:
                self._open(str(Path(mounts[0]["path"]).parent) if g and mounts[0]["path"].startswith(g)
                           else mounts[0]["path"])
                return
        # przeglądanie sieci (SMB, SFTP …) robi KIO – otwieramy je w Dolphinie
        if QProcess.startDetached("dolphin", ["--new-window", url]):
            self._msg(f"Otwarto {url} w Dolphinie. Zamontowane udziały pojawią się tutaj w sekcji Zdalne.")
        else:
            self._msg(f"Nie umiem otworzyć {url}")

    def _recent_menu(self, item, files):
        hist = self.config.get("recent_dirs") or []
        rec_files, rec_dirs = pl.recent_items(hist)
        m = QMenu(self)
        items = rec_files if files else rec_dirs
        if not items:
            a = m.addAction("(pusto)")
            a.setEnabled(False)
        mimes = QMimeDatabase()
        for p in items:
            pp = Path(p)
            if files:
                mt = mimes.mimeTypeForFile(p, QMimeDatabase.MatchExtension)
                icon = QIcon.fromTheme(mt.iconName(), QIcon.fromTheme(mt.genericIconName(), QIcon.fromTheme("text-x-generic")))
                a = m.addAction(icon, f"{pp.name}   —   {pp.parent}")
                a.triggered.connect(lambda _=False, q=pp: self._open(str(q.parent), "here", q.name))
            else:
                a = m.addAction(QIcon.fromTheme("folder"), f"{pp.name or p}   —   {pp.parent}" if pp.name else p)
                a.triggered.connect(lambda _=False, q=p: self._open(q))
            a.setToolTip(p)
        m.setToolTipsVisible(True)
        pos = self.viewport().mapToGlobal(self.visualItemRect(item).topRight()) if item else QCursor.pos()
        m.exec(pos)

    # ------------------------------------------------------------ montowanie i odłączanie
    def _udisks(self, args, done):
        if not QStandardPaths.findExecutable("udisksctl"):
            QMessageBox.warning(self, "Urządzenia", "Brak programu udisksctl (pakiet udisks2).")
            return
        p = QProcess(self)

        def fin(code, _st):
            out = bytes(p.readAllStandardOutput()).decode(errors="replace")
            err = bytes(p.readAllStandardError()).decode(errors="replace").strip()
            done(code == 0, out, err)
        p.finished.connect(fin)
        p.start("udisksctl", args)

    def mount(self, d, how="here"):
        self._msg(f"Montowanie {d['dev']}…", 3000)

        def done(ok, out, err):
            self.rebuild()
            if not ok:
                QMessageBox.warning(self, "Montowanie", err or "Nie udało się zamontować.")
                return
            mnt = out.strip().split(" at ")[-1].rstrip(".") if " at " in out else None
            mnt = mnt or next((x["mount"] for x in pl.removable_devices() if x["dev"] == d["dev"]), None)
            if mnt:
                self._open(mnt, how)
        self._udisks(["mount", "-b", d["dev"]], done)

    def eject(self, d):
        """Bezpieczne odłączenie: odmontuj wszystkie partycje nośnika i wyłącz go."""
        parts = [x for x in pl.removable_devices() if x["disk"] == d["disk"]]
        mounted = [x for x in parts if x["mount"]]
        if self.win is not None:                 # panele nie mogą stać na odłączanym nośniku
            for p in (self.win.left, self.win.right):
                if any(p.path == x["mount"] or p.path.startswith(x["mount"] + "/") for x in mounted):
                    p.set_path(str(Path.home()))
        name = d["label"] or d["dev"]

        def power_off():
            def done(ok, _o, err):
                self.rebuild()
                self._msg(f"Można bezpiecznie wyjąć: {name}" if ok else f"Odmontowano {name} (bez wyłączania zasilania)")
            if d.get("optical"):
                QProcess.startDetached("eject", [d["disk"]])
                self.rebuild()
                self._msg(f"Wysunięto {name}")
            else:
                self._udisks(["power-off", "-b", d["disk"]], done)

        def unmount_next():
            if not mounted:
                power_off()
                return
            x = mounted.pop(0)

            def done(ok, _o, err):
                if not ok:
                    self.rebuild()
                    QMessageBox.warning(self, "Odłączanie", f"Nie można odmontować {x['dev']}.\n\n{err}\n\n"
                                        "Zamknij programy, które używają plików z tego nośnika.")
                    return
                unmount_next()
            self._udisks(["unmount", "-b", x["dev"]], done)
        self._msg(f"Odłączanie {name}…", 3000)
        unmount_next()

    # ------------------------------------------------------------ kosz
    @staticmethod
    def _is_trash(e):
        return (e.get("url") or "").startswith("trash:") or e.get("path") == str(pl.TRASH)

    @staticmethod
    def _trash_count():
        try:
            return len(os.listdir(pl.TRASH))
        except OSError:
            return 0

    def empty_trash(self):
        """Opróżnia kosz jak Dolphin: ktrash6 (KDE odświeży ikonę kosza), potem gio, a na końcu ręcznie."""
        n = self._trash_count()
        if not n:
            self._msg("Kosz jest pusty.")
            return
        if QMessageBox.question(self, "Opróżnij kosz",
                                f"Usunąć na zawsze wszystkie elementy z kosza ({n})?\n\nTego nie można cofnąć.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        trash_dir = pl.TRASH.parent

        def by_hand():
            for sub in ("files", "info"):
                d = trash_dir / sub
                for entry in (os.scandir(d) if d.is_dir() else []):
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            shutil.rmtree(entry.path, ignore_errors=True)
                        else:
                            os.unlink(entry.path)
                    except OSError:
                        pass
            try:
                (trash_dir / "directorysizes").unlink()
            except OSError:
                pass

        done = []

        def finished():
            if done:                         # finished i errorOccurred mogą przyjść oba
                return
            done.append(1)
            left = self._trash_count()
            if left:
                by_hand()
                left = self._trash_count()
            self._msg("Kosz opróżniony." if not left else f"Nie udało się usunąć {left} elementów z kosza.")
            if self.win is not None:
                self.win.refresh_panels()
            else:
                self.rebuild()

        for prog, args in (("ktrash6", ["--empty"]), ("ktrash5", ["--empty"]), ("gio", ["trash", "--empty"])):
            if QStandardPaths.findExecutable(prog):
                proc = QProcess(self)
                proc.finished.connect(lambda *_: finished())
                proc.errorOccurred.connect(lambda *_: finished())
                self._msg("Opróżnianie kosza…", 3000)
                proc.start(prog, args)
                return
        by_hand()
        finished()

    # ------------------------------------------------------------ menu PPM
    def _menu(self, pos):
        item = self.itemAt(pos)
        e = (item.data(0, ENTRY_ROLE) if item else None) or {"kind": "empty"}
        kind = e.get("kind")
        m = QMenu(self)
        if kind == "remote":
            m.addAction(QIcon.fromTheme("tab-new"), "Otwórz w nowej karcie", lambda: self.activate(e, item, "tab"))
            m.addAction(QIcon.fromTheme("tab-new-background", QIcon.fromTheme("tab-new")),
                        "Otwórz w nowej karcie (nieaktywne okno)", lambda: self.activate(e, item, "tab_other"))
            if (e.get("url") or "").startswith("remote:"):
                m.addAction(QIcon.fromTheme("system-file-manager"), "Otwórz w Dolphinie", lambda: self._open_remote(e))
            m.addSeparator()
        if kind in ("place", "drive", "netmount", "removable") and (e.get("path") or e.get("mount")):
            m.addAction(QIcon.fromTheme("tab-new"), "Otwórz w nowej karcie", lambda: self.activate(e, item, "tab"))
            m.addAction(QIcon.fromTheme("tab-new-background", QIcon.fromTheme("tab-new")),
                        "Otwórz w nowej karcie (nieaktywne okno)", lambda: self.activate(e, item, "tab_other"))
            m.addAction(QIcon.fromTheme("document-properties"), "Właściwości",
                        lambda: show_properties(self, e.get("path") or e.get("mount")))
            m.addSeparator()
        if kind == "place" and self._is_trash(e):
            a = m.addAction(QIcon.fromTheme("trash-empty"), "Opróżnij kosz", self.empty_trash)
            a.setEnabled(self._trash_count() > 0)
            m.addSeparator()
        if kind in ("drive", "removable") and (e.get("path") or e.get("mount")):
            m.addAction(QIcon.fromTheme("edit-rename"), "Zmień nazwę (tylko w Rav Commanderze)…",
                        lambda: self._rename_drive(e))
            m.addSeparator()
        if kind == "removable":
            if e.get("mount"):
                m.addAction(QIcon.fromTheme("media-eject"), "Bezpiecznie odłącz", lambda: self.eject(e))
            else:
                m.addAction(QIcon.fromTheme("media-mount"), "Zamontuj i otwórz", lambda: self.mount(e))
                m.addAction(QIcon.fromTheme("media-eject"), "Wyłącz nośnik", lambda: self.eject(e))
            m.addSeparator()
        if kind in ("place", "remote") and e.get("source") in ("kde", "rc", "custom"):
            m.addAction(QIcon.fromTheme("document-edit"), "Edytuj…", lambda: self.edit_place(e))
            if e.get("system") and e.get("source") == "kde":
                m.addAction(QIcon.fromTheme("hint"), "Pokaż wpis" if e.get("hidden") else "Ukryj wpis",
                            lambda: self._set_hidden(e, not e.get("hidden")))
            else:
                m.addAction(QIcon.fromTheme("edit-delete"), "Usuń wpis", lambda: self.remove_entry(e))
            m.addSeparator()
        here = self.win.active.path if self.win is not None else str(Path.home())
        csec = e.get("custom") if kind == "section" else e.get("section") if e.get("source") == "custom" else None
        if csec is not None:                                  # własna sekcja
            m.addAction(QIcon.fromTheme("bookmark-new"), "Dodaj miejsce do tej sekcji…",
                        lambda: self.add_to_section(csec, here))
            if kind == "section":
                m.addAction(QIcon.fromTheme("edit-rename"), "Zmień nazwę sekcji…", lambda: self.rename_section(csec))
                m.addAction(QIcon.fromTheme("go-up"), "Przesuń sekcję wyżej", lambda: self.move_section(csec, -1))
                m.addAction(QIcon.fromTheme("go-down"), "Przesuń sekcję niżej", lambda: self.move_section(csec, 1))
                m.addAction(QIcon.fromTheme("edit-delete"), "Usuń sekcję", lambda: self.remove_section(csec))
            m.addSeparator()
        elif kind in ("place", "remote", "empty") or (kind == "section" and e.get("key") in ("places", "remote")):
            m.addAction(QIcon.fromTheme("bookmark-new"), "Dodaj miejsce…", lambda: self.add_place(here))
        if kind in ("empty", "section"):
            m.addAction(QIcon.fromTheme("list-add"), "Nowa sekcja…", self.new_section)
        if self._any_hidden:
            a = m.addAction("Pokaż ukryte wpisy")
            a.setCheckable(True)
            a.setChecked(self.config.get("show_hidden_places", False))
            a.toggled.connect(self._toggle_hidden)
        if kind == "drive" or (kind == "section" and e.get("key") == "drives"):
            m.addSeparator()
            g = QActionGroup(m)
            cur = self.config.get("drives_view", "full")
            for key, text, tip in (("full", "Widok pełny", "Wszystkie zamontowane systemy plików"),
                                   ("short", "Widok skrócony", "Tylko root i pozostałe dyski, bez katalogów systemowych")):
                a = m.addAction(text)
                a.setCheckable(True)
                a.setChecked(cur == key)
                a.setToolTip(tip)
                a.triggered.connect(lambda _=False, k=key: self._set_drives_view(k))
                g.addAction(a)
        m.addAction(QIcon.fromTheme("view-refresh"), "Odśwież", self.rebuild)
        dev = e.get("dev") if kind in ("drive", "removable") else None
        if dev and dev.startswith("/dev/"):
            m.addSeparator()
            disk = pl.parent_disk(dev)
            for prog, args, text, icon, pkg in (
                    ("partitionmanager", ["--device", disk], "Zmień w Menedżerze partycji", "partitionmanager", "partitionmanager"),
                    ("gparted", [disk], "Zmień w GParted", "gparted", "gparted")):
                a = m.addAction(QIcon.fromTheme(icon, QIcon.fromTheme("drive-harddisk")), text)
                if shutil.which(prog):
                    a.triggered.connect(lambda _=False, p=prog, ar=args: QProcess.startDetached(p, ar))
                    a.setToolTip(disk)
                else:
                    a.setEnabled(False)
                    a.setText(f"{text}  (sudo pacman -S {pkg})")
            mnt = e.get("path") if kind == "drive" else e.get("mount")
            a = m.addAction(QIcon.fromTheme("media-eject", QIcon.fromTheme("media-mount")), "Odepnij")
            a.setToolTip(f"Odmontuj {dev} ({mnt})")
            a.setEnabled(bool(mnt) and mnt != "/" and not is_system_mount(mnt))
            a.triggered.connect(lambda: self.unmount(dev, mnt))
        m.setToolTipsVisible(True)
        m.exec(self.viewport().mapToGlobal(pos))

    def _rename_drive(self, e):
        root = e.get("path") or e.get("mount")
        if edit_drive_alias(self, self.config, root, e.get("dev")):
            if self.win is not None and hasattr(self.win, "refresh_drives"):
                self.win.refresh_drives()
            else:
                self.rebuild()

    def _set_drives_view(self, key):
        self.config["drives_view"] = key
        self.config.save()
        self.rebuild()

    def unmount(self, dev, mnt):
        """Odepnij = odmontuj (bez wyłączania zasilania)."""
        if self.win is not None:
            for p in (self.win.left, self.win.right):
                if p.path == mnt or p.path.startswith(mnt.rstrip("/") + "/"):
                    p.set_path(str(Path.home()))

        def done(ok, _o, err):
            self.rebuild()
            if ok:
                self._msg(f"Odpięto {dev}")
            else:
                QMessageBox.warning(self, "Odepnij", f"Nie można odmontować {dev}.\n\n{err}")
        self._udisks(["unmount", "-b", dev], done)

    def _toggle_hidden(self, on):
        self.config["show_hidden_places"] = on
        self.config.save()
        self.rebuild()

    def add_place(self, path=None):
        path = path or str(Path.home())
        dlg = PlaceDialog(self, "Dodawanie wpisu do miejsc", "", path, "folder")
        if not dlg.exec():
            return
        label, p, icon, only = dlg.values()
        if only:
            self.config["places"].append({"label": label, "path": p, "icon": icon})
            self.config.save()
        else:
            try:
                pl.kde_add(label, p, icon)
            except OSError as ex:
                QMessageBox.warning(self, "Miejsca", str(ex))
        self.rebuild()
        self._msg(f"Dodano miejsce „{label}”" + (" (tylko Rav Commander)" if only else " (globalnie)"))

    def edit_place(self, e):
        if e["source"] == "custom":
            dlg = PlaceDialog(self, "Edycja wpisu", e["label"], e["url"], e.get("icon"), True, True, scope=False)
            if dlg.exec():
                label, p, icon, _only = dlg.values()
                self.config["custom_sections"][e["section"]]["items"][e["index"]].update(label=label, path=p, icon=icon)
                self.config.save()
                self.rebuild()
            return
        dlg = PlaceDialog(self, "Edycja wpisu miejsca", e["label"], _loc(e), e.get("icon"),
                          e["source"] == "rc", edit=True)
        if not dlg.exec():
            return
        label, p, icon, only = dlg.values()
        was_rc = e["source"] == "rc"
        if was_rc and only:
            self.config["places"][e["index"]].update(label=label, path=p, icon=icon)
            self.config.save()
        elif not was_rc and not only:
            pl.kde_update(e["id"], label=label if label != e["label"] else None,
                          path=p if p != _loc(e) else None, icon=icon)
        else:                                        # przeniesienie między „globalnie” a „tylko tutaj”
            self.remove_entry(e, rebuild=False)
            if only:
                self.config["places"].append({"label": label, "path": p, "icon": icon})
                self.config.save()
            else:
                pl.kde_add(label, p, icon)
        self.rebuild()

    # ------------------------------------------------------------ własne sekcje
    def new_section(self):
        name, ok = QInputDialog.getText(self, "Nowa sekcja", "Nazwa sekcji (np. Projekty, Praca, Gry):")
        if ok and name.strip():
            self.config.setdefault("custom_sections", []).append({"title": name.strip(), "items": []})
            self.config.save()
            self.rebuild()
            self._msg(f"Dodano sekcję „{name.strip()}”. Prawy przycisk na jej nazwie: dodaj miejsce.")

    def add_to_section(self, si, path=None):
        dlg = PlaceDialog(self, "Dodawanie wpisu", "", path or str(Path.home()), "folder", True, scope=False)
        if dlg.exec():
            label, p, icon, _only = dlg.values()
            self.config["custom_sections"][si]["items"].append({"label": label, "path": p, "icon": icon})
            self.config.save()
            self.rebuild()

    def rename_section(self, si):
        cs = self.config["custom_sections"][si]
        name, ok = QInputDialog.getText(self, "Zmień nazwę sekcji", "Nazwa:", text=cs["title"])
        if ok and name.strip():
            cs["title"] = name.strip()
            self.config.save()
            self.rebuild()

    def move_section(self, si, d):
        secs = self.config["custom_sections"]
        j = si + d
        if 0 <= j < len(secs):
            secs[si], secs[j] = secs[j], secs[si]
            self.config.save()
            self.rebuild()

    def remove_section(self, si):
        cs = self.config["custom_sections"][si]
        n = len(cs["items"])
        if QMessageBox.question(self, "Usuń sekcję", f"Usunąć sekcję „{cs['title']}”"
                                + (f" razem z {n} wpisami?" if n else "?")
                                + "\nFoldery na dysku zostają nietknięte.") != QMessageBox.Yes:
            return
        del self.config["custom_sections"][si]
        self.config.save()
        self.rebuild()

    # ------------------------------------------------------------ przestawianie myszą
    def _saved_order(self, key):
        if key == "places":
            return self.config.get("places_order") or []
        return (self.config.get("section_order") or {}).get(key) or []

    def _apply_order(self, sec):
        """Ustawia wpisy sekcji wg zapamiętanej kolejności; nowe wpisy zostają na swoim miejscu na końcu."""
        info = sec.data(0, ENTRY_ROLE) or {}
        if info.get("custom") is not None:
            return                                       # własne sekcje mają kolejność w samych danych
        order = {k: i for i, k in enumerate(self._saved_order(info.get("key")))}
        if not order or sec.childCount() < 2:
            return
        items = sec.takeChildren()
        items = [it for _i, it in sorted(enumerate(items), key=lambda ii: order.get(
            entry_key(ii[1].data(0, ENTRY_ROLE) or {}), len(order) + ii[0]))]
        sec.addChildren(items)

    def _movable(self, it):
        if it is None or it.parent() is None:
            return False
        e = it.data(0, ENTRY_ROLE) or {}
        sec = it.parent().data(0, ENTRY_ROLE) or {}
        if sec.get("custom") is not None:
            return e.get("source") == "custom"
        return bool(e.get("kind"))

    def startDrag(self, actions):
        it = self.currentItem()
        if self._movable(it):
            self._drag_item = it
            super().startDrag(Qt.MoveAction)
            self._drag_item = None

    def _drop_ok(self, e):
        src = getattr(self, "_drag_item", None)
        if src is None or e.source() is not self:
            return None
        tgt = self.itemAt(e.position().toPoint())
        if tgt is None:
            return None
        if tgt is src.parent():                          # nad nagłówkiem sekcji = na początek
            return tgt, 0
        if tgt.parent() is not src.parent():
            return None
        rect = self.visualItemRect(tgt)
        below = e.position().toPoint().y() > rect.center().y()
        return tgt.parent(), tgt.parent().indexOfChild(tgt) + (1 if below else 0)

    def dragMoveEvent(self, e):
        if getattr(self, "_drag_item", None) is not None:
            super().dragMoveEvent(e)
            if self._drop_ok(e) is None:
                e.ignore()
            return
        super().dragMoveEvent(e)

    def dropEvent(self, e):
        src = getattr(self, "_drag_item", None)
        res = self._drop_ok(e)
        if src is None or res is None:
            e.ignore()
            return
        sec, pos = res
        items = [sec.child(i) for i in range(sec.childCount())]
        old = items.index(src)
        items.pop(old)
        if pos > old:
            pos -= 1
        items.insert(pos, src)
        e.setDropAction(Qt.CopyAction)                   # nic nie kasujemy, listę budujemy od nowa
        e.accept()
        entries = [it.data(0, ENTRY_ROLE) for it in items]
        key = (sec.data(0, ENTRY_ROLE) or {})
        if key.get("key") == "places":
            self.config["places_order"] = [place_key(x) for x in entries]
        elif key.get("custom") is not None:
            cs = self.config["custom_sections"][key["custom"]]
            cs["items"] = [cs["items"][x["index"]] for x in entries]
        else:
            so = dict(self.config.get("section_order") or {})
            so[key["key"]] = [entry_key(x) for x in entries]
            self.config["section_order"] = so
        self.config.save()
        QTimer.singleShot(0, self.rebuild)               # nie przebudowujemy w trakcie QDrag.exec()

    def _set_hidden(self, e, hidden):
        pl.kde_update(e["id"], hidden=hidden)
        self.rebuild()

    def remove_entry(self, e, rebuild=True):
        if e["source"] == "custom":
            del self.config["custom_sections"][e["section"]]["items"][e["index"]]
            self.config.save()
        elif e["source"] == "rc":
            del self.config["places"][e["index"]]
            self.config.save()
        elif e["source"] == "kde":
            pl.kde_remove(e["id"])
        if rebuild:
            self.rebuild()
