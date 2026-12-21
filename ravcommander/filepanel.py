"""Panel z listą plików: pasek dysków, ścieżka, lista (szczegóły / ikony), status."""
import hashlib
import os
import stat
import re
import time
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool
from PySide6.QtGui import QColor, QImage, QImageReader, QPixmap
from PySide6.QtCore import QPoint, QPersistentModelIndex, QSortFilterProxyModel, QEvent, QMimeData, QMimeDatabase, QTimer, QDir, QModelIndex, QSize, QStorageInfo, Qt, QUrl, Signal
from PySide6.QtGui import QActionGroup, QDrag, QDesktopServices, QIcon, QKeyEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFileSystemModel, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListView, QMenu, QMessageBox, QProgressBar, QScrollArea, QSizePolicy, QStackedWidget, QStyledItemDelegate, QTabBar, QToolButton, QTreeView, QVBoxLayout, QWidget,
)

from .fileops import human_size
from .topbar import MIME as BTN_MIME, NAV_KEYS, DragButtonsFilter, parse_mime, start_button_drag
from .filterbar import FilterBar

HEADERS = ["Nazwa", "Rozmiar", "Typ", "Zmodyfikowany"]


THUMB_SIZE = 256
THUMB_DIRS = [Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "thumbnails" / d
              for d in ("x-large", "xx-large", "large", "normal")]
RC_THUMBS = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "rav-commander" / "thumbs"
_VIDEO_EXT = {"mp4", "mkv", "avi", "mov", "webm", "m4v", "wmv", "flv", "mpg", "mpeg", "ts", "m2ts", "3gp", "ogv"}
_IMAGE_EXT = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}


def load_thumbnail(path, max_bytes, size=THUMB_SIZE):
    """Miniatura pliku jako QImage (może być pusta). Najpierw pamięć miniatur KDE/freedesktop
    (~/.cache/thumbnails – tam Dolphin trzyma też miniatury filmów i PDF-ów), potem sam obraz."""
    try:
        st = os.stat(path)
    except OSError:
        return QImage()
    # Dolphin (KIO) liczy md5 z adresu w postaci „ładnej” (spacje i polskie litery bez %xx), a specyfikacja
    # freedesktop z w pełni zakodowanej – sprawdzamy obie. Wcześniej pliki ze spacją albo „ą” w nazwie nie
    # miały miniatur, choć Dolphin je pokazywał (hotfix 1.3).
    url = QUrl.fromLocalFile(path)
    names = []
    for uri in (url.toString(QUrl.FullyEncoded), url.toString(), "file://" + path):
        n = hashlib.md5(uri.encode()).hexdigest() + ".png"
        if n not in names:
            names.append(n)
    for d in THUMB_DIRS:
        for name in names:
            f = d / name
            if f.is_file():
                img = QImage(str(f))
                mt = img.text("Thumb::MTime")
                if not img.isNull() and (not mt or mt == str(int(st.st_mtime))):
                    return img
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    if ext == "info":                                  # 1.4: ikony Amigi
        from .retroimg import icon_thumbnail
        return icon_thumbnail(path, size)
    if ext in _VIDEO_EXT or ext == "pdf":
        return _external_thumb(path, st, ext, size)
    if ext not in _IMAGE_EXT or st.st_size > max_bytes:
        return QImage()
    r = QImageReader(path)
    r.setAutoTransform(True)
    sz = r.size()
    if sz.isValid() and (sz.width() > size or sz.height() > size):
        r.setScaledSize(sz.scaled(size, size, Qt.KeepAspectRatio))
    img = r.read()
    if not img.isNull() and (img.width() > size or img.height() > size):
        img = img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img


def _external_thumb(path, st, ext, size):
    """Filmy (ffmpegthumbnailer / ffmpeg) i PDF-y (pdftoppm), gdy Dolphin jeszcze nie zrobił miniatury.
    Wynik trafia do ~/.cache/rav-commander/thumbs (1.3)."""
    import shutil
    import subprocess
    key = hashlib.md5(f"{path}|{int(st.st_mtime)}|{size}".encode()).hexdigest()
    out = RC_THUMBS / (key + ".png")
    if out.is_file():
        return QImage(str(out))
    RC_THUMBS.mkdir(parents=True, exist_ok=True)
    tmp = str(out) + ".tmp.png"
    try:
        if ext == "pdf" and shutil.which("pdftoppm"):
            subprocess.run(["pdftoppm", "-png", "-singlefile", "-f", "1", "-l", "1", "-scale-to", str(size),
                            os.path.abspath(path), tmp[:-4]], timeout=20, capture_output=True)
        elif ext != "pdf" and shutil.which("ffmpegthumbnailer"):
            subprocess.run(["ffmpegthumbnailer", "-i", path, "-o", tmp, "-s", str(size), "-c", "png"],
                           timeout=30, capture_output=True)
        elif ext != "pdf" and shutil.which("ffmpeg"):
            subprocess.run(["ffmpeg", "-v", "quiet", "-y", "-ss", "5", "-i", path, "-frames:v", "1",
                            "-vf", f"scale={size}:-1", tmp], timeout=30, capture_output=True)
        if os.path.isfile(tmp):
            os.replace(tmp, out)
            return QImage(str(out))
    except (OSError, subprocess.SubprocessError):
        pass
    return QImage()


_MIME_DB = QMimeDatabase()
_MIME_ICONS = {}


def mime_icon(path):
    """Ikona pliku wg typu MIME z rozszerzenia (płaska lista, 1.3)."""
    mt = _MIME_DB.mimeTypeForFile(path, QMimeDatabase.MatchExtension)
    key = mt.iconName() + "|" + mt.genericIconName()
    if key not in _MIME_ICONS:
        _MIME_ICONS[key] = QIcon.fromTheme(mt.iconName(), QIcon.fromTheme(mt.genericIconName(),
                                                                          QIcon.fromTheme("text-x-generic")))
    return _MIME_ICONS[key]


class _ThumbSignals(QObject):
    done = Signal(str, int, QImage)


class _ThumbJob(QRunnable):
    def __init__(self, path, mtime, max_bytes, signals):
        super().__init__()
        self.path, self.mtime, self.max_bytes, self.signals = path, mtime, max_bytes, signals

    def run(self):
        try:
            img = load_thumbnail(self.path, self.max_bytes)
        except Exception:   # uszkodzony plik nie może wywrócić programu
            img = QImage()
        self.signals.done.emit(self.path, self.mtime, img)


class _SizeSignals(QObject):
    done = Signal(str, object, int, int)        # folder, bajty, pliki, foldery


class _SizeJob(QRunnable):
    """Rozmiar folderu liczony w tle (bez wchodzenia w dowiązania)."""

    def __init__(self, path, signals):
        super().__init__()
        self.path, self.signals = path, signals

    def run(self):
        size = files = dirs = 0
        stack = [self.path]
        while stack:
            d = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                dirs += 1
                                stack.append(e.path)
                            else:
                                files += 1
                                size += e.stat(follow_symlinks=False).st_size
                        except OSError:
                            pass
            except OSError:
                pass
        self.signals.done.emit(self.path, size, files, dirs)


class FsModel(QFileSystemModel):
    _mimes = QMimeDatabase()
    _cache: dict = {}
    _thumbs: OrderedDict = OrderedDict()   # (ścieżka, mtime) -> QIcon albo None (brak miniatury)
    THUMB_CACHE = 3000

    def __init__(self, parent=None):
        super().__init__(parent)
        self.thumbs_on = False
        self.thumb_max = 50 * 1024 * 1024
        # ikony bierzemy sami z typu MIME (_icon), więc wątek wczytujący folder nie musi
        # dla każdego pliku pytać systemowego dostawcy ikon (to potrafi spowalniać listowanie)
        self.setIconProvider(None)
        self._pending = set()
        self._misses = {}           # klucz -> kiedy nie było miniatury (ponowna próba po 30 s)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(max(1, min(4, (os.cpu_count() or 2) // 2)))
        self._sig = _ThumbSignals(self)
        self._sig.done.connect(self._thumb_done)
        self.dir_sizes = {}              # folder -> (bajty, pliki, foldery) policzone spacją / „Oblicz rozmiar”
        self.marks = {}                  # 1.4: porównanie katalogów – ścieżka -> rodzaj (comparebar.py)
        self._size_pending = set()
        self._size_pool = QThreadPool(self)
        self._size_pool.setMaxThreadCount(2)
        self._size_sig = _SizeSignals(self)
        self._size_sig.done.connect(self._size_done)

    size_ready = Signal(str, object, int, int)

    def set_marks(self, marks):
        """1.4: kolory porównania katalogów (Shift+F2)."""
        if not marks and not self.marks:
            return
        self.marks = marks
        root = self.index(self.rootPath())
        n = self.rowCount(root)
        if n:
            self.dataChanged.emit(self.index(0, 0, root), self.index(n - 1, self.columnCount(root) - 1, root),
                                  [Qt.BackgroundRole, Qt.ForegroundRole])

    def calc_size(self, path):
        if path in self._size_pending:
            return
        self._size_pending.add(path)
        self._size_pool.start(_SizeJob(path, self._size_sig))

    def _size_done(self, path, size, files, dirs):
        self._size_pending.discard(path)
        self.dir_sizes[path] = (size, files, dirs)
        idx = self.index(path, 1)
        if idx.isValid():
            self.dataChanged.emit(idx, idx, [Qt.DisplayRole])
        self.size_ready.emit(path, size, files, dirs)

    def set_thumbnails(self, on, max_mb=None):
        if max_mb:
            self.thumb_max = int(max_mb) * 1024 * 1024
        if on != self.thumbs_on:
            self.thumbs_on = on
            if not on:
                self._pool.clear()
                self._pending.clear()
            if self.rowCount(self.index(self.rootPath())):
                root = self.index(self.rootPath())
                self.dataChanged.emit(self.index(0, 0, root), self.index(self.rowCount(root) - 1, 0, root),
                                      [Qt.DecorationRole])

    def setRootPath(self, path):
        self._pool.clear()          # miniatury poprzedniego folderu już niepotrzebne
        self._pending.clear()
        if path != self.rootPath():
            self.dir_sizes.clear()  # rozmiary folderów liczymy od nowa po wejściu do innego folderu
        return super().setRootPath(path)

    def _thumb(self, index):
        """Tylko gotowa miniatura z pamięci – samo pytanie o dane (np. przy układaniu listy)
        nie zleca wczytywania. Zleca je dopiero rysowanie widocznego pliku (request_thumb)."""
        key = (self.filePath(index), int(self.lastModified(index).toSecsSinceEpoch()))
        if key in self._thumbs:
            self._thumbs.move_to_end(key)
            return self._thumbs[key]
        return None

    def request_thumb(self, index):
        """Wywoływane z delegata przy rysowaniu: miniatury doczytują się w tle po kolei,
        najpierw te, które widać; nazwy plików są już wtedy na ekranie."""
        if not self.thumbs_on or self.isDir(index):
            return
        path = self.filePath(index)
        key = (path, int(self.lastModified(index).toSecsSinceEpoch()))
        if key in self._pending or path.startswith(("/proc", "/sys", "/dev")):
            return
        if key in self._thumbs:
            miss = self._misses.get(key)
            if self._thumbs[key] is not None or miss is None or time.monotonic() - miss < 30:
                return
            # brak miniatury sprzed >30 s: może Dolphin już ją zrobił – spróbuj jeszcze raz (1.3)
        self._pending.add(key)
        self._pool.start(_ThumbJob(path, key[1], self.thumb_max, self._sig))

    def _thumb_done(self, path, mtime, img):
        key = (path, mtime)
        self._pending.discard(key)
        self._thumbs[key] = QIcon(QPixmap.fromImage(img)) if not img.isNull() else None
        if img.isNull():
            self._misses[key] = time.monotonic()
            if len(self._misses) > 5000:
                self._misses.clear()
        else:
            self._misses.pop(key, None)
        while len(self._thumbs) > self.THUMB_CACHE:
            self._thumbs.popitem(last=False)
        if img.isNull():
            return
        idx = self.index(path)
        if idx.isValid():
            self.dataChanged.emit(idx, idx, [Qt.DecorationRole])

    def _icon(self, index):
        """Ikona z motywu systemowego wg typu MIME (działa też z Qt instalowanym z pip)."""
        if self.isDir(index):
            key = "folder"
        else:
            mt = self._mimes.mimeTypeForFile(self.fileInfo(index), QMimeDatabase.MatchExtension)
            key = mt.iconName() + "|" + mt.genericIconName()
        if key not in self._cache:
            if key == "folder":
                icon = QIcon.fromTheme("folder")
            else:
                name, generic = key.split("|")
                icon = QIcon.fromTheme(name, QIcon.fromTheme(generic, QIcon.fromTheme("text-x-generic")))
            self._cache[key] = icon
        return self._cache[key]

    def mimeData(self, indexes):
        from . import archive
        paths = list(dict.fromkeys(self.filePath(i) for i in indexes if i.column() == 0))
        if paths and archive.inside(paths[0]):
            return archive.make_mime(paths)
        return super().mimeData(indexes)

    def mimeTypes(self):
        from . import archive
        return super().mimeTypes() + [archive.MIME]

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole and section < len(HEADERS):
            return HEADERS[section]
        return super().headerData(section, orientation, role)

    def data(self, index, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and index.column() in (1, 3):
            if index.column() == 1:
                if self.isDir(index):
                    known = self.dir_sizes.get(self.filePath(index))
                    if known:
                        return human_size(known[0])
                    return "…" if self.filePath(index) in self._size_pending else ""
                return human_size(self.size(index))
            return self.lastModified(index).toString("dd.MM.yyyy  HH:mm")
        if role == Qt.DecorationRole and index.column() == 0:
            if self.thumbs_on and not self.isDir(index):
                t = self._thumb(index)
                if t is not None:
                    return t
            return self._icon(index)
        if role == Qt.TextAlignmentRole and index.column() in (1, 3):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if self.marks and role in (Qt.BackgroundRole, Qt.ForegroundRole):
            kind = self.marks.get(self.filePath(index))
            if kind:
                from .comparebar import COLORS
                c = QColor(COLORS[kind])
                if role == Qt.ForegroundRole:
                    return c if kind == "older" else None
                if kind != "older":
                    c.setAlpha(70)
                    return c
        return super().data(index, role)


_NUM_RE = re.compile(r"(\d+)")
SORT_DEFAULT = {"col": 0, "desc": False, "dirs_first": True, "hidden_last": False}
VIEW_MODES = {"icons": "Ikony", "compact": "Zwarty", "details": "Szczegóły", "preview": "Podgląd"}
VIEW_ICONS = {"icons": "view-list-icons", "compact": "view-list-text", "details": "view-list-details",
              "preview": "document-preview"}
ZOOM = {"details": [16, 22, 24, 32, 48], "icons": [32, 48, 64, 96, 128, 192], "compact": [16, 22, 32, 48],
        "preview": [0]}
ZOOM_DEFAULT = {"details": 0, "icons": 1, "compact": 0, "preview": 0}


def _native_natural_sort():
    """Czy Qt w tym systemie sortuje nazwy „po ludzku” (plik2 przed plik10)? Wymaga Qt z ICU
    (tak jest w Arch/Garudzie). Bez tego zostajemy przy sortowaniu w Pythonie."""
    from PySide6.QtCore import QCollator
    c = QCollator()
    c.setNumericMode(True)
    c.setCaseSensitivity(Qt.CaseInsensitive)
    return c.compare("plik2", "plik10") < 0 and c.compare("abc", "ABD") < 0


NATIVE_SORT = _native_natural_sort()
_COLL = []


def _collator():
    if not _COLL:
        from PySide6.QtCore import QCollator
        c = QCollator()
        c.setNumericMode(True)
        c.setCaseSensitivity(Qt.CaseInsensitive)
        _COLL.append(c)
    return _COLL[0]


class SortProxy(QSortFilterProxyModel):
    """Sortowanie jak w Dolphinie: „..” zawsze na górze, opcjonalnie najpierw katalogi
    i ukryte pliki na końcu, nazwy po ludzku (plik2 przed plik10, bez rozróżniania wielkości liter).
    Udaje QFileSystemModel (fileName, filePath, isDir …), więc reszta panelu działa bez zmian."""

    def __init__(self, fs, parent=None):
        super().__init__(parent)
        self.fs = fs
        self.setSourceModel(fs)
        self.dirs_first = True
        self.hidden_last = False
        self.setDynamicSortFilter(True)
        self._keys = {}
        self.native = False      # True = sortuje QFileSystemModel w C++ (szybko), proxy tylko przepuszcza
        self.python_here = False # bieżący folder wymaga sortowania w Pythonie (katalogi przed „..”)
        self._req = None
        for sig in (fs.rowsRemoved, fs.modelReset):       # identyfikatory wierszy są stałe, póki plik istnieje
            sig.connect(self._clear_keys)
        fs.dataChanged.connect(self._drop_keys)
        fs.fileRenamed.connect(self._renamed)   # 1.7: po zmianie nazwy

    def _renamed(self, *_):
        # dwa razy: od razu i po chwili – QFileSystemModel dopisuje zmieniony plik jeszcze raz, gdy obserwator
        # folderu zgłosi zmianę (wtedy wiersz potrafi wrócić na stare miejsce)
        QTimer.singleShot(0, self.resort)
        QTimer.singleShot(350, self.resort)

    def resort(self):
        """Sortuje od nowa (1.7: po zmianie nazwy plik stawał w starym miejscu, aż do ponownego wejścia).
        QFileSystemModel po setData nie przestawia wiersza, a proxy sortowało jeszcze ze starym kluczem."""
        if self._req is None:
            return
        self._keys = {}
        if self.native:                       # QFileSystemModel pomija sort() z tą samą kolumną i kierunkiem
            self.fs.sort(self._req[0], Qt.DescendingOrder)
            self.sort(*self._req)
        else:                                 # QSortFilterProxyModel też – invalidate() sortuje od nowa
            self.invalidate()

    # --- udawanie QFileSystemModel
    def _src(self, i):
        return self.mapToSource(i) if i.model() is self else i

    def fileName(self, i):
        return self.fs.fileName(self._src(i))

    def filePath(self, i):
        return self.fs.filePath(self._src(i))

    def isDir(self, i):
        return self.fs.isDir(self._src(i))

    def size(self, i):
        return self.fs.size(self._src(i))

    def fileInfo(self, i):
        return self.fs.fileInfo(self._src(i))

    def setFilter(self, f):
        self.fs.setFilter(f)

    def setRootPath(self, p):
        return self.mapFromSource(self.fs.setRootPath(p))

    def index(self, *args):
        if args and isinstance(args[0], str):
            return self.mapFromSource(self.fs.index(args[0]))
        return super().index(*args)

    # --- sortowanie (klucze liczone raz na plik – szybko także przy tysiącach plików)
    def _clear_keys(self, *_):
        self._keys = {}

    def _drop_keys(self, tl, br, *_):
        """Zmienił się jeden plik (np. nazwa) – zapominamy tylko jego klucz, nie wszystkie."""
        if not self._keys:
            return
        for r in range(tl.row(), br.row() + 1):
            self._keys.pop(tl.siblingAtRow(r).internalId(), None)

    def _key(self, i):
        k = self._keys.get(i.internalId())
        if k is None:
            fs = self.fs
            name = fs.fileName(i)
            is_dir = fs.isDir(i)
            if name == "..":
                prio = 0
            else:
                prio = 1 if (self.dirs_first and is_dir) else 2
                if self.hidden_last and name.startswith("."):
                    prio += 2
            col = self.sortColumn()
            if col == 1:
                ck = 0 if is_dir else fs.size(i)
            elif col == 2:
                ck = fs.type(i).casefold()
            elif col == 3:
                ck = fs.lastModified(i).toMSecsSinceEpoch()
            else:
                ck = 0
            nk = tuple((0, int(p), "") if p.isdigit() else (1, 0, p)
                       for p in _NUM_RE.split(name.casefold()) if p)   # plik2 < plik10
            if self.sortOrder() == Qt.DescendingOrder:
                prio = -prio            # przy malejącym Qt odwraca wynik – grupy (.., katalogi) mają zostać na górze
            k = self._keys[i.internalId()] = (prio, ck, nk, name)
        return k

    def sort(self, col, order=Qt.AscendingOrder):
        """Najczęstszy przypadek (rosnąco, najpierw katalogi, bez „ukryte na końcu”) sortuje sam
        QFileSystemModel w C++ – przy tysiącach plików to kilkadziesiąt razy szybciej niż lessThan w Pythonie
        (poprawka 1.2: „puste okno przez sekundę”). Pozostałe ustawienia: nasze sortowanie poniżej."""
        self._keys = {}
        self._req = (col, order)
        # „..” musi być na górze: QFileSystemModel tego nie pilnuje, więc natywnie sortujemy tylko po nazwie,
        # rozmiarze i typie, i tylko w folderach bez katalogów, które alfabet stawia przed „..” (np. „!stare”)
        self.native = (NATIVE_SORT and self.dirs_first and not self.hidden_last and not self.python_here
                       and order == Qt.AscendingOrder and col in (0, 1, 2))
        if self.native:
            self.fs.sort(col, Qt.AscendingOrder)
            super().sort(-1)
        else:
            super().sort(col, order)

    def invalidate(self):
        super().invalidate()

    def check_folder(self, path):
        """Przed wejściem do folderu: czy jest w nim katalog, który alfabet stawia przed „..”
        (np. „!archiwum”, „_tmp”, „-x”). Wtedy ten folder sortujemy sami, żeby „..” zostało na górze."""
        need = False
        if NATIVE_SORT:
            c = _collator()
            try:
                with os.scandir(path) as it:
                    for e in it:
                        n = e.name
                        if n[:1].isalnum() or n.startswith("."):
                            continue
                        if c.compare(n, "..") < 0 and e.is_dir():
                            need = True
                            break
            except OSError:
                pass
        # 2.0: po utworzeniu katalogu/pliku ten folder sortujemy w Pythonie (force_python), aż się z niego wyjdzie
        if getattr(self, "_python_for", None) == os.path.normpath(str(path)):
            need = True
        else:
            self._python_for = None
        if need != self.python_here:
            self.python_here = need
            if self._req is not None:
                self.sort(*self._req)

    def force_python(self, path):
        """2.0: QFileSystemModel dopisuje nowy katalog na KONIEC listy i natywne sortowanie go nie przestawia
        (Rav: „nowy katalog zawsze ląduje na dole”). Sortowanie w Pythonie (proxy, dynamiczne) układa go od razu
        i pilnuje też wierszy, które watcher dopisze później. Działa do wyjścia z folderu."""
        self._python_for = os.path.normpath(str(path))
        if not self.python_here:
            self.python_here = True
            if self._req is not None:
                self.sort(*self._req)

    def lessThan(self, l, r):
        keys = self._keys                  # jak najmniej pracy na porównanie (wołane setki tysięcy razy)
        a = keys.get(l.internalId()) or self._key(l)
        b = keys.get(r.internalId()) or self._key(r)
        return a < b


DRIVE_NAMES = {"mode": "name", "aliases": {}}   # tryb z menu Widok, własne nazwy (tylko w RC) z configu
DRIVE_NAME_MODES = [("name", "Nazwa (etykieta partycji)"), ("mount", "Ścieżka montowania"),
                    ("device", "Urządzenie (/dev/…)"), ("uuid", "Numer (UUID)")]
_BLK = {"t": 0, "by_mount": {}, "by_dev": {}, "by_uuid": {}}


def block_info():
    """Etykiety, nazwy partycji, UUID i rozmiary z lsblk (odświeżane co 3 s)."""
    import json
    import subprocess
    import time
    if time.monotonic() - _BLK["t"] < 3 and _BLK["by_dev"]:
        return _BLK
    by_mount, by_dev, by_uuid = {}, {}, {}
    try:
        r = subprocess.run(["lsblk", "-J", "-b", "-o", "PATH,LABEL,PARTLABEL,UUID,SIZE,FSTYPE,MOUNTPOINTS"],
                           capture_output=True, text=True, timeout=3)
        if r.returncode != 0:      # starsze lsblk nie znają MOUNTPOINTS
            r = subprocess.run(["lsblk", "-J", "-b", "-o", "PATH,LABEL,PARTLABEL,UUID,SIZE,FSTYPE,MOUNTPOINT"],
                               capture_output=True, text=True, timeout=3)

        def walk(items):
            for d in items:
                by_dev[d.get("path")] = d
                if d.get("uuid"):
                    by_uuid[d["uuid"]] = d
                mps = d.get("mountpoints") or [d.get("mountpoint")]
                for mp in mps:
                    if mp:
                        by_mount[mp] = d
                walk(d.get("children", []))
        walk(json.loads(r.stdout or "{}").get("blockdevices", []))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    _BLK.update(t=time.monotonic(), by_mount=by_mount, by_dev=by_dev, by_uuid=by_uuid)
    return _BLK


def _block_entry(root, dev):
    info = block_info()
    d = (info["by_dev"].get(dev) if dev else None) or (info["by_mount"].get(root) if root else None)
    if not d and dev and dev.startswith("/dev/"):
        try:                                   # np. /dev/disk/by-uuid/… albo /dev/mapper/… → prawdziwe urządzenie
            d = info["by_dev"].get(os.path.realpath(dev))
        except OSError:
            d = None
    return d or {}


def drive_key(root, dev=None):
    """Klucz własnej nazwy dysku: UUID (zostaje po przepięciu) albo ścieżka montowania."""
    d = _block_entry(root, dev)
    return f"uuid:{d['uuid']}" if d.get("uuid") else f"mount:{root or dev}"


def _looks_like_id(name, d):
    """Katalog montowania nazwany numerem (udisks montuje dyski bez etykiety jako /run/media/<user>/<UUID>)."""
    import re
    if not name:
        return True
    if d.get("uuid") and name.lower() == d["uuid"].lower():
        return True
    return bool(re.fullmatch(r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}|[0-9A-Fa-f-]{8,}|\d+", name))


def drive_name(root, vol=None, dev=None, mode=None):
    """Jedna nazwa dysku dla całego programu (lewy panel, pasek dysków, nośniki wymienne)."""
    mode = mode or DRIVE_NAMES["mode"]
    if dev is None and vol is not None:
        dev = bytes(vol.device()).decode()
    d = _block_entry(root, dev)
    dev = dev or d.get("path") or ""
    if mode == "mount":
        return root or dev
    short_dev = dev.replace("/dev/", "") if dev.startswith("/dev/") else (Path(root).name if root else dev)
    if mode == "device":
        return short_dev or root
    if mode == "uuid":
        return d.get("uuid") or short_dev or root
    aliases = DRIVE_NAMES.get("aliases") or {}
    for key in ([f"uuid:{d['uuid']}"] if d.get("uuid") else []) + [f"mount:{root or dev}"]:
        if aliases.get(key):
            return aliases[key]
    if root == "/":
        return "root"
    label = d.get("label") or d.get("partlabel")
    if not label and vol is not None and not _looks_like_id(vol.name(), d):
        label = vol.name()
    if label:
        return label
    folder = Path(root).name if root else ""
    if folder and not _looks_like_id(folder, d):
        return folder
    size = int(d.get("size") or 0) or (vol.bytesTotal() if vol is not None else 0)
    if size:                                   # jak w Dolphinie: „Dysk 931,5 GB”
        return f"Dysk {human_size(size).replace('.', ',')}"
    return folder or dev.replace("/dev/", "")


SYSTEM_MOUNTS = ("/home", "/root", "/srv", "/var", "/tmp", "/opt", "/usr", "/boot", "/efi", "/nix", "/snap")


def is_system_mount(path):
    return any(path == p or path.startswith(p + "/") for p in SYSTEM_MOUNTS)


def short_drives(drives):
    """Widok skrócony: root i pozostałe dyski, bez podwolumenów btrfs i katalogów systemowych."""
    root_dev = next((bytes(v.device()).decode() for _n, r, v in drives if r == "/"), None)
    return [(n, r, v) for n, r, v in drives
            if r == "/" or not (bytes(v.device()).decode() == root_dev or is_system_mount(r))]


def edit_drive_alias(parent, config, root, dev=None):
    """Własna nazwa dysku widoczna tylko w Rav Commanderze (system i inne programy jej nie widzą).
    Zwraca True, gdy coś się zmieniło."""
    from PySide6.QtWidgets import QInputDialog
    key = drive_key(root, dev)
    aliases = dict(config.get("drive_aliases") or {})
    old = aliases.get(key, "")
    DRIVE_NAMES["aliases"] = {}
    system = drive_name(root, dev=dev, mode="name")
    DRIVE_NAMES["aliases"] = aliases
    name, ok = QInputDialog.getText(
        parent, "Nazwa dysku",
        f"Nazwa widoczna tylko w Rav Commanderze\n(system i inne programy jej nie zobaczą).\n\n"
        f"Dysk: {root or dev}\nNazwa systemowa: {system}\n\nPuste pole = nazwa systemowa.",
        text=old or system)
    if not ok:
        return False
    name = name.strip()
    if name and name != system:
        aliases[key] = name
    else:
        aliases.pop(key, None)
    if aliases.get(key, "") == old:
        return False
    config["drive_aliases"] = aliases
    config.save()
    DRIVE_NAMES["aliases"] = aliases
    return True


def list_drives():
    """Zamontowane dyski warte pokazania (bez /proc, snapów, tmpfs itp.)."""
    out = []
    for v in QStorageInfo.mountedVolumes():
        root = v.rootPath()
        fs = bytes(v.fileSystemType()).decode()
        if not v.isValid() or not v.isReady():
            continue
        if fs in ("squashfs", "tmpfs", "devtmpfs", "overlay", "efivarfs", "proc", "sysfs") and root != "/":
            continue
        if root.startswith(("/boot", "/snap", "/var/lib", "/sys", "/proc", "/run/user", "/dev")):
            continue
        out.append((drive_name(root, v), root, v))
    return out


class DriveScroll(QScrollArea):
    """Pasek dysków przewijany kółkiem myszy albo przeciąganiem (chwyć i przesuń)."""

    def __init__(self):
        super().__init__()
        self._press = None      # (x globalne, wartość paska) w chwili naciśnięcia
        self._panning = False

    def watch(self, w):
        w.installEventFilter(self)

    def setWidget(self, w):
        super().setWidget(w)
        w.installEventFilter(self)
        for child in w.findChildren(QToolButton):
            child.installEventFilter(self)

    def _bar(self):
        return self.horizontalScrollBar()

    def wheelEvent(self, e):
        d = e.angleDelta()
        delta = d.y() if abs(d.y()) >= abs(d.x()) else d.x()
        self._bar().setValue(self._bar().value() - delta // 2)
        e.accept()

    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.Wheel:
            self.wheelEvent(e)
            return True
        if t == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            self._press = (e.globalPosition().x(), self._bar().value())
            self._panning = False
        elif t == QEvent.MouseMove and self._press and e.buttons() & Qt.LeftButton:
            x0, v0 = self._press
            dx = e.globalPosition().x() - x0
            if not self._panning and abs(dx) >= QApplication.startDragDistance() \
                    and self._bar().maximum() > 0:
                self._panning = True
                if isinstance(obj, QToolButton):
                    obj.setDown(False)
                self.viewport().setCursor(Qt.ClosedHandCursor)
            if self._panning:
                self._bar().setValue(int(v0 - dx))
                return True
        elif t == QEvent.MouseButtonRelease and self._press:
            was_panning = self._panning
            self._press, self._panning = None, False
            self.viewport().unsetCursor()
            if was_panning:            # przeciąganie nie jest kliknięciem w dysk
                if isinstance(obj, QToolButton):
                    obj.setDown(False)
                return True
        return super().eventFilter(obj, e)


class TabScroll(DriveScroll):
    """Pasek zakładek przewijany jak pasek dysków: kółkiem albo chwytając myszą.
    Kliknięcie (bez przesuwania) wybiera zakładkę."""

    def eventFilter(self, obj, e):
        if isinstance(obj, QTabBar):
            t = e.type()
            if t == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
                self._press = (e.globalPosition().x(), self._bar().value())
                self._panning = False
                self._press_pos = e.position().toPoint()
                return True                   # zakładkę wybieramy dopiero przy puszczeniu
            if t == QEvent.MouseButtonRelease and e.button() == Qt.LeftButton and self._press:
                was = self._panning
                self._press, self._panning = None, False
                self.viewport().unsetCursor()
                if not was:
                    i = obj.tabAt(e.position().toPoint())
                    if i >= 0:
                        obj.setCurrentIndex(i)
                return True
        return super().eventFilter(obj, e)


class NavBar(DragButtonsFilter, QWidget):
    """Pasek nawigacji panelu. Przyciski przestawia się myszą, także między nim a górnym paskiem (1.2):
    na górę można wynieść np. Wstecz albo 50/50, a tutaj wstawić ulubiony program czy przełącznik widoku.
    Pole ścieżki zostaje zawsze w pasku."""

    order_changed = Signal(list)

    def __init__(self, items, order, bar_id="nav"):
        super().__init__()
        self.native = items                     # {klucz: widget} – własne przyciski panelu
        self.bar_id = bar_id
        self.win = None
        self.factory = None                     # tworzy przyciski z górnego paska (ustawia główne okno)
        self.entries = []                       # [(klucz, widget)] w kolejności
        self._extras = []
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(2)
        self.setAcceptDrops(True)
        self._press = None
        self._indicator = QFrame(self)
        self._indicator.setStyleSheet("background: palette(highlight);")
        self._indicator.hide()
        for k, w in items.items():
            if isinstance(w, QToolButton):      # pole ścieżki się nie przeciąga (zaznaczanie tekstu)
                w.installEventFilter(self)
                w.setToolTip(w.toolTip() + "\nPrzeciągnij, żeby przestawić (także na górny pasek)")
        self._wanted = list(order or [])
        self.set_order(order)

    @property
    def order(self):
        return [k for k, _w in self.entries]

    def set_factory(self, factory, win):
        self.factory = factory
        self.win = win
        self.set_order(self._wanted)

    def set_order(self, order):
        order = list(order or list(self.native))
        self._wanted = list(order)
        moved_up = self.win.top_nav_keys() if self.win is not None else set()
        keys = [k for k in order if k in self.native or (self.factory is not None and k not in NAV_KEYS)]
        for k in self.native:                   # brakujące własne przyciski wracają (chyba że są na górze)
            if k not in keys and (k == "path" or k not in moved_up):
                keys.append(k)
        while self.lay.count():
            self.lay.takeAt(0)
        old_extras = self._extras
        reuse = {}
        for k, w in old_extras:
            if k != "sep":
                reuse.setdefault(k, w)
        self.entries, self._extras = [], []
        seen = set()
        for k in keys:
            if k in self.native:
                if k in seen:
                    continue
                w = self.native[k]
            else:
                if k != "sep" and k in seen:
                    continue
                w = reuse.pop(k, None) if k != "sep" else None
                if w is None:
                    w = self.factory(k)
                    if w is None:
                        continue
                    w.installEventFilter(self)
                self._extras.append((k, w))
            seen.add(k)
            self.entries.append((k, w))
            self.lay.addWidget(w, 1 if k == "path" else 0)
            w.show()
        for k, w in self.native.items():
            if k not in seen:
                w.hide()
        used = {id(w) for _k, w in self._extras}
        for k, w in old_extras:
            if id(w) not in used:
                w.hide()
                w.deleteLater()

    def eventFilter(self, obj, e):
        t = e.type()
        if t in (QEvent.DragEnter, QEvent.DragMove, QEvent.DragLeave, QEvent.Drop) and self.win is not None \
                and not (hasattr(e, "mimeData") and e.mimeData().hasFormat(BTN_MIME)) \
                and self.win.top_bar._drop_files(obj, e):
            return True                         # pliki upuszczone na program wstawiony do tego paska
        if self.drag_filter(obj, e, self._start_drag):
            return True
        return super().eventFilter(obj, e)

    def _start_drag(self, obj):
        idx = next((i for i, (_k, w) in enumerate(self.entries) if w is obj), None)
        if idx is None:
            return
        if self.win is None:
            return
        start_button_drag(self.win, obj, self.bar_id, idx, self.entries[idx][0])

    def _index(self, x):
        for i, (_k, w) in enumerate(self.entries):
            if x < w.geometry().center().x():
                return i
        return len(self.entries)

    def _ok(self, e):
        m = parse_mime(e)
        return m if m and self.win is not None and self.win.can_move_button(m[0], m[2], self.bar_id) else None

    def dragEnterEvent(self, e):
        e.acceptProposedAction() if self._ok(e) else e.ignore()

    def dragMoveEvent(self, e):
        if not self._ok(e):
            return e.ignore()
        i = self._index(e.position().toPoint().x())
        x = (self.entries[i][1].geometry().left() - 2 if i < len(self.entries)
             else self.entries[-1][1].geometry().right() + 1)
        self._indicator.setGeometry(x, 0, 3, self.height())
        self._indicator.show()
        self._indicator.raise_()
        e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._indicator.hide()

    def dropEvent(self, e):
        self._indicator.hide()
        m = self._ok(e)
        if not m:
            return e.ignore()
        i = self._index(e.position().toPoint().x())
        if self.win.queue_button_move(m[0], m[1], m[2], self.bar_id, i):
            e.acceptProposedAction()
        else:
            e.ignore()


def sel_rows(sm):
    """Zaznaczone wiersze (kolumna 0). selectedRows(0) zwraca tylko wiersze z zaznaczonymi WSZYSTKIMI
    kolumnami, a widok ikon i zwarty zaznacza tylko kolumnę 0 – wtedy F8/Del usuwało tylko plik pod kursorem
    (hotfix 1.3)."""
    return [i for i in sm.selectedIndexes() if i.column() == 0]


class _KeysMixin:
    """Wspólna obsługa klawiatury dla widoku szczegółów i ikon."""

    panel: "FilePanel"

    def keyPressEvent(self, e: QKeyEvent):
        k = e.key()
        if k in (Qt.Key_Tab, Qt.Key_Backtab) and e.modifiers() & Qt.ControlModifier:
            super().keyPressEvent(e)            # Ctrl+Tab = następna zakładka (skrót okna)
        elif k in (Qt.Key_Tab, Qt.Key_Backtab):
            self.panel.switch_requested.emit()
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            if self.state() == QAbstractItemView.EditingState:
                return                            # Enter kończy zmianę nazwy, nie otwiera pliku
            self.panel.activate(self.currentIndex())
        elif k == Qt.Key_Backspace:
            self.panel.go_up()
        elif k == Qt.Key_Down and e.modifiers() & Qt.AltModifier:
            self.panel.path_bar.show_history()      # 1.3: historia folderów jak w Total Commanderze
        elif k == Qt.Key_Space and not e.modifiers() and self.state() != QAbstractItemView.EditingState:
            idx = self.currentIndex()             # jak w commanderach: zaznacz + policz rozmiar folderu
            if idx.isValid() and self.model().fileName(idx.siblingAtColumn(0)) != "..":
                sm = self.selectionModel()
                many = len(sel_rows(sm)) > 1
                flag = sm.SelectionFlag.Toggle if many or not sm.isRowSelected(idx.row(), idx.parent()) \
                    else sm.SelectionFlag.Select
                sm.select(idx, flag | sm.SelectionFlag.Rows)
                if self.model().isDir(idx.siblingAtColumn(0)):
                    self.panel.calc_sizes([self.model().filePath(idx.siblingAtColumn(0))])
        elif k == Qt.Key_Insert:
            idx = self.currentIndex()
            if idx.isValid():
                self.selectionModel().select(idx, self.selectionModel().SelectionFlag.Toggle
                                             | self.selectionModel().SelectionFlag.Rows)
                nxt = self.moveCursor(QAbstractItemView.MoveDown, Qt.NoModifier)
                if nxt.isValid():
                    self.selectionModel().setCurrentIndex(nxt, self.selectionModel().SelectionFlag.NoUpdate)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.panel.focused.emit(self.panel)

    def mousePressEvent(self, e):
        # zmiana nazwy kliknięciem tylko w aktywnym panelu – pierwsze kliknięcie w drugi panel go aktywuje
        self._had_focus = self.hasFocus()
        mods = e.modifiers()
        if e.button() == Qt.LeftButton and (mods & Qt.MetaModifier or
                                            (mods & Qt.ControlModifier and mods & Qt.AltModifier)):
            # 1.3: Win (Meta) + klik albo Ctrl+Alt+klik = podgląd tego pliku w drugim panelu
            idx = self.indexAt(e.position().toPoint())
            if idx.isValid():
                self.setCurrentIndex(idx.siblingAtColumn(0))
                self.panel.preview_requested.emit()
                return
        if e.button() == Qt.LeftButton:
            idx = self.indexAt(e.position().toPoint())
            if idx.isValid():
                try:
                    is_dir = self.model().isDir(idx.siblingAtColumn(0))
                except (AttributeError, RuntimeError):
                    is_dir = False
                if is_dir:
                    self.panel.folder_clicked.emit()     # 1.3: zamyka podgląd z Win+klik w drugim panelu
        super().mousePressEvent(e)

    def edit(self, index, trigger=None, event=None):
        if trigger is None:
            return super().edit(index)
        if trigger == QAbstractItemView.SelectedClicked:
            if not getattr(self, "_had_focus", False) or len(sel_rows(self.selectionModel())) > 1:
                return False
        if trigger in (QAbstractItemView.SelectedClicked, QAbstractItemView.EditKeyPressed):
            if not index.isValid() or self.model().fileName(index.siblingAtColumn(0)) == "..":
                return False
            index = index.siblingAtColumn(0)
        return super().edit(index, trigger, event)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:      # Ctrl + kółko = powiększenie
            # Kółka o wysokiej rozdzielczości i touchpady wysyłają wiele małych zdarzeń na jeden
            # „ząbek”. Zbieramy ruch do 120 jednostek i po zmianie robimy krótką przerwę,
            # żeby jeden ruch kółkiem = jeden stopień powiększenia.
            import time
            d = e.angleDelta().y()
            now = time.monotonic()
            acc = getattr(self, "_zoom_acc", 0)
            if now - getattr(self, "_zoom_last", 0) > 0.4 or (acc and (acc > 0) != (d > 0)):
                acc = 0                               # nowy ruch albo zmiana kierunku
            acc += d
            self._zoom_last = now
            if abs(acc) >= 120 and now >= getattr(self, "_zoom_block", 0):
                self.panel.zoom(1 if acc > 0 else -1)
                self._zoom_block = now + 0.15
                acc = 0
            elif abs(acc) >= 120:
                acc = 0                               # w czasie przerwy: odrzucamy nadmiar
            self._zoom_acc = acc
            e.accept()
            return
        super().wheelEvent(e)

    def focusNextPrevChild(self, nxt):  # Tab ma przełączać panele, nie fokus
        return False

    # --- menu kontekstowe
    def contextMenuEvent(self, e):
        idx = self.indexAt(e.pos())
        if not idx.isValid():
            self.clearSelection()
        self.panel.focused.emit(self.panel)
        self.panel.context_menu_requested.emit(e.globalPos())

    # --- przeciąganie i upuszczanie
    def _drop_target(self, pos):
        """Folder, do którego trafią pliki: folder pod kursorem albo bieżący folder panelu."""
        idx = self.indexAt(pos)
        m = self.panel.model
        if idx.isValid():
            idx = idx.siblingAtColumn(0)
            if m.fileName(idx) == "..":
                return str(Path(self.panel.path).parent)
            if m.isDir(idx):
                return m.filePath(idx)
        return self.panel.path

    @staticmethod
    def _local_paths(mime):
        from . import archive
        return archive.mime_paths(mime) or (
            [u.toLocalFile() for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else [])

    def dragEnterEvent(self, e):
        if self._local_paths(e.mimeData()):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        paths = self._local_paths(e.mimeData())
        target = self._drop_target(e.position().toPoint())
        # nie pozwalamy upuścić pliku na niego samego / do folderu, w którym już jest
        if not paths or all(os.path.normpath(p) == os.path.normpath(target)
                            or os.path.dirname(os.path.normpath(p)) == os.path.normpath(target)
                            for p in paths):
            e.ignore()
            return
        move = bool(e.modifiers() & Qt.ShiftModifier)
        e.setDropAction(Qt.MoveAction if move else Qt.CopyAction)
        e.accept()

    def dropEvent(self, e):
        paths = self._local_paths(e.mimeData())
        target = self._drop_target(e.position().toPoint())
        move = bool(e.modifiers() & Qt.ShiftModifier)
        # zgłaszamy CopyAction, żeby źródło niczego nie usuwało - operację robimy sami
        e.setDropAction(Qt.CopyAction)
        e.accept()
        if paths:
            # 1.3: okno pytania dopiero po zakończeniu przeciągania – na Waylandzie okno modalne otwarte w trakcie
            # kończenia drag&drop potrafi zostawić „zawieszone” przeciąganie (kursor z blokadą przy każdym następnym)
            QTimer.singleShot(250, lambda: self.panel.files_dropped.emit(paths, target, move))


class RenameDelegate(QStyledItemDelegate):
    """Edycja nazwy w liście: zaznacza nazwę bez rozszerzenia, jak w Dolphinie.
    Przy rysowaniu zleca też wczytanie miniatury (tylko dla widocznych plików)."""

    def paint(self, painter, option, index):
        if index.column() == 0:
            m = index.model()
            src = m.mapToSource(index) if hasattr(m, "mapToSource") else index
            fs = src.model()
            if getattr(fs, "thumbs_on", False):
                fs.request_thumb(src)
        super().paint(painter, option, index)

    def sizeHint(self, option, index):
        # Widok ikon ma stałą siatkę (setUniformItemSizes). Qt bierze wtedy rozmiar pierwszego
        # elementu („..”), który bywał liczony bez ikony – komórki miały jedną linię wysokości
        # i ikona zasłaniała nazwę. Rozmiar komórki = siatka, zawsze z miejscem na ikonę i 2 linie.
        view = self.parent()
        if isinstance(view, QListView) and view.viewMode() == QListView.IconMode:
            g = view.gridSize()
            if g.isValid():
                return QSize(g.width() - 6, g.height() - 4)
        return super().sizeHint(option, index)

    def setEditorData(self, editor, index):
        super().setEditorData(editor, index)
        if isinstance(editor, QLineEdit):
            name = editor.text()
            model = index.model()
            if model is not None and hasattr(model, "isDir") and not model.isDir(index):
                dot = name.lower().rfind(".tar.") if ".tar." in name.lower() else name.rfind(".")
                if dot > 0:
                    QTimer.singleShot(0, lambda: editor.setSelection(0, dot))
                    return
            QTimer.singleShot(0, editor.selectAll)

    def setModelData(self, editor, model, index):
        from . import archive
        if archive.read_only(editor.window(), model.filePath(index), "Zmiany nazwy"):
            return
        new = editor.text().strip()
        old = model.data(index, Qt.EditRole)
        if not new or new == old:
            return
        if "/" in new:
            QMessageBox.warning(editor.window(), "Zmień nazwę", "Nazwa nie może zawierać znaku „/”.")
            return
        target = Path(model.filePath(index)).with_name(new)
        if target.exists():
            QMessageBox.warning(editor.window(), "Zmień nazwę", f"„{new}” już istnieje.")
            return
        # 1.7: zmiana nazwy przez system, nie model.setData – QFileSystemModel po setData sortował plik
        # ze starą nazwą (stał w złym miejscu, aż do ponownego wejścia). Obserwator folderu sam dopisze nową nazwę.
        try:
            os.rename(model.filePath(index), target)
        except OSError as e:
            QMessageBox.warning(editor.window(), "Zmień nazwę", f"Nie udało się zmienić nazwy na „{new}”:\n{e}")
            return
        panel = self.parent()
        while panel is not None and not hasattr(panel, "set_path"):
            panel = panel.parent()
        if panel is not None:
            for ms in (250, 900):
                QTimer.singleShot(ms, lambda p=panel: p.refresh(select=new))


class DetailsView(_KeysMixin, QTreeView):
    """Widok szczegółów z kolumnami, które dzielą szerokość jak w splitterze:
    przeciągnięta krawędź idzie za kursorem, zmienia się tylko sąsiednia kolumna,
    a całość zawsze mieści się w panelu (bez przewijania w bok)."""

    MIN_COL = 40
    DEFAULT = (0, 80, 130, 130)      # 0 = Nazwa bierze resztę miejsca

    def setup_columns(self):
        hdr = self.header()
        hdr.setStretchLastSection(False)
        hdr.setMinimumSectionSize(self.MIN_COL)
        hdr.setSectionsMovable(False)
        for c in range(hdr.count()):
            hdr.setSectionResizeMode(c, QHeaderView.Interactive)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._adjusting = False
        self._ratios = None
        hdr.sectionResized.connect(self._on_section_resized)

    def _widths(self):
        hdr = self.header()
        return [hdr.sectionSize(c) for c in range(hdr.count())]

    def _set_widths(self, widths):
        self._adjusting = True
        for c, w in enumerate(widths):
            self.header().resizeSection(c, max(self.MIN_COL, int(w)))
        self._adjusting = False

    def _fit(self):
        """Dopasowuje kolumny do szerokości widoku, zachowując ich proporcje."""
        total = self.viewport().width()
        n = self.header().count()
        if total <= 0 or n == 0:
            return
        if self._ratios is None:
            rest = sum(self.DEFAULT[1:n])
            widths = [max(self.MIN_COL, total - rest)] + list(self.DEFAULT[1:n])
            self._ratios = [w / sum(widths) for w in widths]
        widths = [max(self.MIN_COL, int(r * total)) for r in self._ratios]
        widths[-1] = max(self.MIN_COL, total - sum(widths[:-1]))   # bez pikseli luzu
        over = sum(widths) - total
        while over > 0:                          # za ciasno: odbieramy najszerszej kolumnie
            i = max(range(n), key=lambda k: widths[k])
            if widths[i] <= self.MIN_COL:
                break
            take = min(over, widths[i] - self.MIN_COL)
            widths[i] -= take
            over -= take
        self._set_widths(widths)

    def _on_section_resized(self, col, old, new):
        if self._adjusting:
            return
        hdr = self.header()
        last = hdr.count() - 1
        widths = self._widths()
        total = self.viewport().width()
        if col < last:
            # zmienia się tylko sąsiad po prawej - krawędź podąża za kursorem
            nb = col + 1
            delta = new - old
            nb_w = widths[nb] - delta
            if nb_w < self.MIN_COL:            # sąsiad już minimalny: zatrzymaj krawędź
                widths[col] -= self.MIN_COL - nb_w
                nb_w = self.MIN_COL
            widths[nb] = nb_w
        widths[last] = max(self.MIN_COL, total - sum(widths[:last]))
        self._set_widths(widths)
        self._ratios = [w / max(1, sum(widths)) for w in widths]

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def showEvent(self, e):
        super().showEvent(e)
        self._fit()


class IconsView(_KeysMixin, QListView):
    """Widok ikon i zwarty. QListView przy Movement=Static (stała siatka) sam wyłącza przeciąganie
    i upuszczanie (setDragEnabled(False), viewport().setAcceptDrops(False)) – także przy ponownym ułożeniu.
    Dlatego przed każdym pokazaniem i przeciąganiem włączamy je z powrotem (hotfix 1.3: nie dało się
    upuszczać plików na panel w widoku Ikony/Zwarty)."""

    def _dnd_on(self):
        if not self.dragEnabled():
            self.setDragEnabled(True)
        if not self.acceptDrops():
            self.setAcceptDrops(True)
        if not self.viewport().acceptDrops():
            self.viewport().setAcceptDrops(True)

    def showEvent(self, e):
        self._dnd_on()
        super().showEvent(e)

    def setMovement(self, m):
        super().setMovement(m)
        self._dnd_on()

    def setViewMode(self, m):
        super().setViewMode(m)
        self._dnd_on()

    def wheelEvent(self, e):
        """2.0: wolniejsze przewijanie kółkiem (prośba Rava – widoki ikon „skakały”).
        Qt przewija o 3 wiersze/kolumny na ząbek. Tu jeden ząbek = jeden rząd ikon (Ikony)
        albo jedna kolumna nazw (Zwarty); małe kroki touchpada/kółek precyzyjnych – płynnie."""
        if e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier):
            return super().wheelEvent(e)          # Ctrl+kółko = powiększenie (_KeysMixin)
        d = e.angleDelta()
        delta = d.y() if abs(d.y()) >= abs(d.x()) else d.x()
        if not delta:
            return super().wheelEvent(e)
        horizontal = self.flow() == QListView.TopToBottom and self.isWrapping()
        bar = self.horizontalScrollBar() if horizontal else self.verticalScrollBar()
        if bar.maximum() <= 0:
            bar = self.verticalScrollBar() if horizontal else self.horizontalScrollBar()
            horizontal = not horizontal
            if bar.maximum() <= 0:
                return e.accept()
        if self.horizontalScrollMode() != QAbstractItemView.ScrollPerPixel:
            self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        if self.verticalScrollMode() != QAbstractItemView.ScrollPerPixel:
            self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        g = self.gridSize()
        if not g.isValid() or g.isEmpty():          # Zwarty: szerokość kolumny przy lewej krawędzi
            idx = self.indexAt(QPoint(4, 4))
            r = self.visualRect(idx) if idx.isValid() else None
            h = (r.height() if r is not None and r.isValid() else 24) + self.spacing()
            if horizontal:                            # średnia szerokość kolumny = cała szerokość / liczba kolumn
                n = self.model().rowCount(self.rootIndex()) if self.model() else 0
                cols = max(1, -(-n // max(1, self.viewport().height() // max(1, h))))
                g = QSize(max(40, (bar.maximum() + self.viewport().width()) // cols), h)
            else:
                g = QSize(200, h)
        step = max(16, (g.width() if horizontal else g.height()) + self.spacing())
        self._wheel_acc = getattr(self, "_wheel_acc", 0.0) + delta * step / 120
        move = int(self._wheel_acc)
        self._wheel_acc -= move
        bar.setValue(bar.value() - move)
        e.accept()


class FilePanel(QFrame):
    focused = Signal(object)
    context_menu_requested = Signal(object)
    files_dropped = Signal(list, str, bool)
    equalize_requested = Signal()
    hide_tabs_requested = Signal()
    switch_requested = Signal()
    path_changed = Signal(str)
    preview_requested = Signal()
    folder_clicked = Signal()
    flat_changed = Signal(bool)      # 1.3: płaska lista włączona/wyłączona     # 1.3: Win+klik – pokaż plik w podglądzie drugiego panelu
    view_changed = Signal()          # tryb widoku, powiększenie albo sortowanie
    hovered = Signal(str)            # opis pliku pod kursorem ("" = kursor poza listą)

    def __init__(self, name, path, view="details", show_hidden=False, nav_order=None,
                 tabs=None, tab_index=0, new_tab_mode="current", sort=None, zoom=None, parent=None):
        super().__init__(parent)
        self.setObjectName("FilePanel")
        self.name = name
        self.path = ""
        self.back_stack, self.fwd_stack = [], []
        self._pending_select = None
        self.thumbnails = True       # miniatury w widoku ikon (ustawia główne okno z configu)
        self.browse_archives = True  # Enter/dwuklik na archiwum = wejście do niego (opcja w configu)

        self.fs = FsModel(self)
        self.fs.setReadOnly(False)
        self.fs.directoryLoaded.connect(self._on_loaded)
        self.model = SortProxy(self.fs, self)
        self.sort_state = dict(SORT_DEFAULT, **(sort or {}))
        self.zoom_state = dict(ZOOM_DEFAULT, **(zoom or {}))
        self.view_mode = view
        self.last_list_view = view if view != "preview" else "details"
        self.set_show_hidden(show_hidden)

        # --- pasek dysków
        self.drive_bar = QHBoxLayout()
        self.drive_bar.setSpacing(2)
        drives = QWidget()
        drives.setLayout(self.drive_bar)
        drives.setObjectName("DriveBar")
        self.build_drive_bar()

        # --- nawigacja
        self.btn_back = self._tool("go-previous", "Wstecz (Alt+←)", self.go_back)
        self.btn_fwd = self._tool("go-next", "Dalej (Alt+→)", self.go_forward)
        self.btn_up = self._tool("go-up", "W górę (Backspace)", self.go_up)
        self.btn_home = self._tool("go-home", "Folder domowy", lambda: self.set_path(str(Path.home())))
        self.path_edit = QLineEdit()
        self.path_edit.setMinimumWidth(60)
        self.path_edit.setObjectName("PathEdit")
        self.path_edit.returnPressed.connect(lambda: self.set_path(self.path_edit.text()))
        from .pathbar import PathBar
        self.path_bar = PathBar(self, self.path_edit)      # 1.3: okruszki + historia (Alt+↓)
        self.btn_equal = self._tool("view-split-left-right", "Wyrównaj szerokość paneli 50/50 (Ctrl+Shift+E)",
                                    lambda: self.equalize_requested.emit())
        if self.btn_equal.icon().isNull():
            self.btn_equal.setText("⇔")
        default = (["back", "fwd", "up", "home", "path", "equal"] if name == "left"
                   else ["equal", "back", "fwd", "up", "home", "path"])   # 50/50 przy krawędzi środkowej
        nav = self.nav = NavBar({"back": self.btn_back, "fwd": self.btn_fwd, "up": self.btn_up,
                                 "home": self.btn_home, "path": self.path_bar, "equal": self.btn_equal},
                                nav_order or default, bar_id=f"nav:{name}")

        # --- zakładki (między ścieżką a nagłówkami kolumn)
        self.new_tab_mode = new_tab_mode
        self.tabs = QTabBar()
        self.tabs.setObjectName("PanelTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(False)          # przeciąganie przewija pasek; kolejność zmienia menu PPM
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(False)
        self.tabs.setDrawBase(False)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(self._tab_menu)
        self.tabs.setElideMode(Qt.ElideNone)   # długie nazwy skracamy sami (_tab_title)
        self.tabs.setFocusPolicy(Qt.NoFocus)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.installEventFilter(self)
        self.btn_new_tab = self._tool("tab-new", "Nowa zakładka (Ctrl+T)", lambda: self.new_tab())
        if self.btn_new_tab.icon().isNull():
            self.btn_new_tab.setText("+")
        tab_box = QWidget()
        tr = QHBoxLayout(tab_box)
        tr.setContentsMargins(0, 0, 0, 0)
        tr.setSpacing(0)
        tr.addWidget(self.tabs, 0, Qt.AlignBottom)
        tr.addWidget(self.btn_new_tab, 0, Qt.AlignVCenter)   # „+” tuż za ostatnią zakładką
        tr.addStretch(1)
        self.tab_row = TabScroll()
        self.tab_row.setWidget(tab_box)
        self.tab_row.setWidgetResizable(True)
        self.tab_row.setFrameShape(QFrame.NoFrame)
        self.tab_row.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tab_row.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tab_row.setMinimumWidth(0)
        self.tab_row.watch(self.btn_new_tab)
        self.tab_row.watch(self.tabs)
        self.tabs.currentChanged.connect(lambda i: QTimer.singleShot(0, lambda: self._scroll_to_tab(i)))
        self._tab_state = {"back": [], "fwd": []}
        self._tab_states, self._tab_seq = {}, 0

        # --- widoki
        self.details = DetailsView()
        self.details.panel = self
        self.details.setModel(self.model)
        self.details.setRootIsDecorated(False)
        self.details.setItemsExpandable(False)
        self.details.setSortingEnabled(True)
        self.details.setUniformRowHeights(True)
        self.details.setAlternatingRowColors(False)
        self.details.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.details.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.details.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.details.setIconSize(QSize(16, 16))
        self.details.setup_columns()

        self.icons = IconsView()
        self.icons.panel = self
        self.icons.setModel(self.model)
        self.icons.setSelectionModel(self.details.selectionModel())
        self.icons.setViewMode(QListView.IconMode)
        self.icons.setResizeMode(QListView.Adjust)
        self.icons.setMovement(QListView.Static)
        self.icons.setIconSize(QSize(48, 48))
        self.icons.setGridSize(QSize(104, 48 + 2 * self.icons.fontMetrics().height() + 16))
        self.icons.setUniformItemSizes(True)    # stała siatka: nie mierzymy każdego pliku osobno
        self.icons.setWordWrap(True)
        self.icons.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.icons.setSelectionMode(QAbstractItemView.ExtendedSelection)

        self.compact = IconsView()            # „Zwarty”: małe ikony w kolumnach, jak w Dolphinie
        self.compact.panel = self
        self.compact.setModel(self.model)
        self.compact.setSelectionModel(self.details.selectionModel())
        self.compact.setViewMode(QListView.ListMode)
        self.compact.setFlow(QListView.TopToBottom)
        self.compact.setWrapping(True)
        self.compact.setResizeMode(QListView.Adjust)
        self.compact.setMovement(QListView.Static)
        self.compact.setUniformItemSizes(False)   # szerokość kolumny wg najdłuższej nazwy
        self.compact.setSpacing(1)
        self.compact.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.compact.setSelectionMode(QAbstractItemView.ExtendedSelection)

        for v in (self.details, self.icons, self.compact):
            v.setEditTriggers(QAbstractItemView.SelectedClicked | QAbstractItemView.EditKeyPressed)
            v.setItemDelegate(RenameDelegate(v))         # osobny dla każdego widoku (commitData)
            v.setMouseTracking(True)              # informacja o pliku pod kursorem
            v.entered.connect(self._hover)
            v.viewport().installEventFilter(self)
            v.doubleClicked.connect(self.activate)
            v.setDragEnabled(True)
            v.setAcceptDrops(True)
            v.setDropIndicatorShown(True)
            v.setDragDropMode(QAbstractItemView.DragDrop)
            v.setDefaultDropAction(Qt.CopyAction)
            v.viewport().setAcceptDrops(True)     # QListView z Movement=Static wyłącza upuszczanie na viewport
        self.details.selectionModel().selectionChanged.connect(self.update_status)
        self.fs.size_ready.connect(self._size_ready)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.details)
        self.stack.addWidget(self.icons)
        self.stack.addWidget(self.compact)
        from .network import NetworkView
        self.net = NetworkView(self)               # widok „Sieć” (remote:/)
        self.net.open_local.connect(lambda p: self.set_path(p))
        self.net.open_url.connect(self.open_remote)
        self.stack.addWidget(self.net)
        from .preview import PreviewPane                 # widok „Podgląd”: plik spod kursora w drugim panelu
        self.preview_pane = PreviewPane(self)
        self.preview_pane.show_message("Podgląd pliku z drugiego panelu")
        self.stack.addWidget(self.preview_pane)
        from .flatview import FlatView
        self.flat_view = FlatView(self)         # 1.3: płaska lista (Ctrl+B)
        self.stack.addWidget(self.flat_view)
        self.flat = False
        self.details.header().sortIndicatorChanged.connect(self._on_header_sort)

        # --- status
        st = QHBoxLayout()
        self.status = QLabel()
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status.setMinimumWidth(0)
        self.free_label = QLabel()
        self.free_bar = QProgressBar()
        self.free_bar.setTextVisible(False)
        self.free_bar.setFixedSize(70, 8)
        st.addWidget(self.status, 1)
        st.addWidget(self.free_label)
        st.addWidget(self.free_bar)

        # --- filtrowanie (nad paskiem informacji)
        self.filter = FilterBar()
        self.filter.changed.connect(self.apply_filter)
        self.filter.leave.connect(self._leave_filter)
        self._hidden_any = False
        self.model.layoutChanged.connect(self._refilter_if_needed)
        self.model.rowsInserted.connect(self._refilter_if_needed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        # pasek dysków przewija się zamiast poszerzać panel
        drive_scroll = self.drive_scroll = DriveScroll()
        drive_scroll.setWidget(drives)
        drive_scroll.setWidgetResizable(True)
        drive_scroll.setFrameShape(QFrame.NoFrame)
        drive_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        drive_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        drive_scroll.setFixedHeight(drives.sizeHint().height())
        drive_scroll.setMinimumWidth(0)
        lay.addWidget(drive_scroll)
        lay.addWidget(nav)
        lay.addWidget(self.tab_row)
        lay.addWidget(self.stack, 1)
        lay.addWidget(self.filter)
        lay.addLayout(st)

        self.set_view(view)
        self.set_sort()
        # zakładki: lista ścieżek z poprzedniej sesji albo jedna z bieżącą ścieżką
        tab_paths = [t for t in (tabs or []) if os.path.isdir(os.path.expanduser(t))] or [path]
        self._tab_switching = True
        for t in tab_paths:
            self._add_tab_item(t)
        self._tab_switching = False
        idx = min(max(0, tab_index or 0), len(tab_paths) - 1)
        self.tabs.setCurrentIndex(idx)
        self._load_tab_state(idx)
        self.set_path(tab_paths[idx], remember=False)
        self._fit_tab_row()

    # ------------------------------------------------------------ pomocnicze UI
    def _tool(self, icon, tip, slot):
        b = QToolButton()
        b.setIcon(QIcon.fromTheme(icon))
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.clicked.connect(slot)
        return b

    def build_drive_bar(self):
        while self.drive_bar.count():
            w = self.drive_bar.takeAt(0).widget()
            if w:
                w.deleteLater()
        drives = list_drives()
        if DRIVE_NAMES.get("bar_view") == "short":
            drives = short_drives(drives)
        for name, root, vol in drives:
            b = QToolButton()
            b.setText(name)
            b.setIcon(QIcon.fromTheme("drive-harddisk"))
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setAutoRaise(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setToolTip(f"{root}\nwolne {human_size(vol.bytesAvailable())} z {human_size(vol.bytesTotal())}")
            b.clicked.connect(lambda _=False, r=root: self.set_path(r))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(
                lambda pos, r=root, bb=b, d=bytes(vol.device()).decode(): self._drive_menu(bb, pos, r, d))
            self.drive_bar.addWidget(b)
            if hasattr(self, "drive_scroll"):
                self.drive_scroll.watch(b)
        self.drive_bar.addStretch(1)

    def _drive_menu(self, button, pos, root, dev=None):
        from .favorites import show_properties
        win = self.window()
        m = QMenu(self)
        m.addAction(QIcon.fromTheme("document-open-folder"), "Otwórz", lambda: self.set_path(root))
        m.addAction(QIcon.fromTheme("document-open"), "Otwórz w drugim panelu",
                    lambda: win.other_panel(self).set_path(root)
                    if hasattr(win, "other_panel") else None)
        m.addSeparator()
        if hasattr(win, "config"):
            m.addAction(QIcon.fromTheme("edit-rename"), "Zmień nazwę (tylko w Rav Commanderze)…",
                        lambda: edit_drive_alias(self, win.config, root, dev) and win.refresh_drives())
            m.addSeparator()
            g = QActionGroup(m)
            cur = DRIVE_NAMES.get("bar_view", "full")
            for key, text in (("full", "Pokaż wszystkie dyski"),
                              ("short", "Tylko root, home i pozostałe dyski")):
                a = m.addAction(text)
                a.setCheckable(True)
                a.setChecked(cur == key)
                a.triggered.connect(lambda _=False, k=key: win.set_drivebar_view(k))
                g.addAction(a)
            m.addSeparator()
        m.addAction(QIcon.fromTheme("document-properties"), "Właściwości", lambda: show_properties(self, root))
        m.exec(button.mapToGlobal(pos))

    @property
    def view(self):
        w = self.stack.currentWidget()
        return self.details if w is getattr(self, "preview_pane", None) or w is getattr(self, "flat_view", None) else w

    def set_flat(self, on):
        """Płaska lista wszystkich plików z drzewa bieżącego folderu (1.3)."""
        on = bool(on) and not self.in_network and not self.is_preview
        if on == self.flat and not on:
            return
        self.flat = on
        if on:
            self.flat_view.load(self.path, getattr(self, "_show_hidden", False))
            self.stack.setCurrentWidget(self.flat_view)
            self.flat_view.setFocus()
        else:
            self.flat_view.stop()
            self.stack.setCurrentWidget(self._mode_widget())
            self.update_status()
            self.view.setFocus()
        self.flat_changed.emit(on)

    def _mode_widget(self):
        if self.view_mode == "preview":
            return self.preview_pane
        return {"icons": self.icons, "compact": self.compact}.get(self.view_mode, self.details)

    @property
    def is_preview(self):
        return self.view_mode == "preview"

    @property
    def in_network(self):
        return self.path.startswith("remote:")

    def set_thumbnails(self, on, max_mb=None):
        self.thumbnails = on
        self.fs.set_thumbnails(on and self.view_mode == "icons", max_mb)

    def set_view(self, mode):
        self.temp_preview = False              # 1.3: każdy wybór widoku kończy „chwilowy” podgląd z Win+klik
        mode = mode if mode in VIEW_MODES else "details"
        if getattr(self, "path", "").startswith("remote:"):
            self.view_mode = mode
            self.view_changed.emit()
            return
        if getattr(self, "flat", False):
            self.set_flat(False)
        cur = self.view.currentIndex() if hasattr(self, "stack") else QModelIndex()
        if self.view_mode != "preview":
            self.last_list_view = self.view_mode
        self.view_mode = mode
        if hasattr(self, "tab_row"):
            self.tab_row.setVisible(getattr(self, "_tabs_wanted", True) and mode != "preview")
        self.fs.set_thumbnails(self.thumbnails and mode == "icons")
        w = self._mode_widget()
        if mode != "preview":
            self.preview_pane.stop()
        if w is not self.details and w is not self.preview_pane and w.rootIndex() != self.details.rootIndex():
            w.setRootIndex(self.details.rootIndex())
            if self.filter.active or self._hidden_any:
                QTimer.singleShot(0, lambda: self.apply_filter(select=False))
        self.stack.setCurrentWidget(w)
        self._apply_zoom()
        if cur.isValid():
            self.view.scrollTo(cur)
        self.view_changed.emit()

    # --- powiększenie
    def _apply_zoom(self):
        mode = self.view_mode
        lv = ZOOM[mode]
        i = min(max(0, self.zoom_state.get(mode, ZOOM_DEFAULT[mode])), len(lv) - 1)
        self.zoom_state[mode] = i
        s = lv[i]
        if mode == "preview":
            return
        if mode == "details":
            self.details.setIconSize(QSize(s, s))
        elif mode == "icons":
            self.icons.setIconSize(QSize(s, s))
            line = self.icons.fontMetrics().height()
            self.icons.setGridSize(QSize(max(104, s + 56), s + 2 * line + 16))   # ikona + 2 linie nazwy
        else:
            self.compact.setIconSize(QSize(s, s))
            self.compact.setGridSize(QSize())

    def zoom(self, d):
        self.zoom_state[self.view_mode] = self.zoom_state.get(self.view_mode, 0) + d
        self._apply_zoom()
        self.view_changed.emit()

    def zoom_reset(self):
        self.zoom_state[self.view_mode] = ZOOM_DEFAULT[self.view_mode]
        self._apply_zoom()
        self.view_changed.emit()

    def zoom_limits(self):
        i = self.zoom_state.get(self.view_mode, 0)
        return i > 0, i < len(ZOOM[self.view_mode]) - 1

    # --- sortowanie
    def set_sort(self, **kw):
        """col: 0 nazwa, 1 rozmiar, 2 rodzaj, 3 data; desc; dirs_first; hidden_last."""
        self.sort_state.update(kw)
        st = self.sort_state
        self.model.dirs_first = st["dirs_first"]
        self.model.hidden_last = st["hidden_last"]
        self._sorting = True
        self.details.sortByColumn(st["col"], Qt.DescendingOrder if st["desc"] else Qt.AscendingOrder)
        self._sorting = False
        self.model.invalidate()
        self.apply_filter(select=False)
        self.view_changed.emit()

    def _on_header_sort(self, col, order):
        if getattr(self, "_sorting", False):
            return
        self.sort_state.update(col=col, desc=order == Qt.DescendingOrder)
        self.view_changed.emit()

    def reset_view(self):
        self.zoom_state = dict(ZOOM_DEFAULT)
        self.sort_state = dict(SORT_DEFAULT)
        self.set_view("details")
        self.set_sort()

    def set_show_hidden(self, show):
        self._show_hidden = show
        f = QDir.AllEntries | QDir.NoDot | QDir.System
        if show:
            f |= QDir.Hidden
        self.model.setFilter(f)

    def set_active(self, active):
        """Niebieska ramka aktywnego panelu. Bez update() Qt rysował ją dopiero przy innym
        odświeżeniu okna, czyli nawet po kilkunastu sekundach (poprawka 1.2)."""
        if self.property("active") == active:
            return
        self.setProperty("active", active)
        for w in (self, self.path_edit, self.path_bar.crumbs):
            w.style().unpolish(w)
            w.style().polish(w)
            w.update()
        self.repaint()

    def focus_view(self):
        if self.is_preview:
            return
        if self.flat:
            self.flat_view.setFocus()
            return
        self.view.setFocus()

    # ------------------------------------------------------------ nawigacja
    def _show_network(self, remember=True):
        if remember and self.path and self.path != "remote:/":
            self.back_stack.append(self.path)
            self.fwd_stack.clear()
        self.path = "remote:/"
        self.filter.reset()
        self.stack.setCurrentWidget(self.net)
        self.net.reload()
        self.path_edit.setText("remote:/")
        self.status.setText("🌐 Sieć – kliknij komputer albo udział, żeby go otworzyć")
        self._update_current_tab()
        self.path_changed.emit(self.path)

    def open_remote(self, url):
        """smb://…, sftp://… – montuje (kio-fuse/gvfs) i otwiera jako zwykły folder."""
        from .network import mount_url
        win = self.window()
        win.statusBar().showMessage(f"Łączenie z {url}…", 10000)

        def done(local, err):
            if local and os.path.isdir(local):
                win.statusBar().showMessage(f"Połączono: {url}", 4000)
                self.set_path(local)
            else:
                win.statusBar().clearMessage()
                QMessageBox.warning(self, "Sieć", f"Nie udało się otworzyć {url}\n\n{err}")
                self.path_edit.setText(self.path)
        mount_url(self, url, done)

    def set_path(self, path, remember=True, select=None):
        path = str(path)
        if path.startswith("remote:"):
            self._show_network(remember)
            return
        if "://" in path and not path.startswith("file://"):
            self.open_remote(path)
            return
        if path.startswith("file://"):
            path = QUrl(path).toLocalFile()
        p = Path(os.path.expanduser(path))
        if not p.is_dir():
            from . import archive
            sv = archive.split_virtual(p) if not p.exists() or archive.can_browse(p) else None
            root = archive.open_archive(self.window(), sv[0]) if sv else None
            if root and (Path(root) / sv[1]).is_dir():
                self.set_path(str(Path(root) / sv[1]), remember, select)
                return
            self.path_edit.setText(self._shown_text())
            return
        if not os.access(p, os.R_OK | os.X_OK):
            self.window().statusBar().showMessage(f"Brak dostępu: {p}", 4000)
            self.path_edit.setText(self._shown_text())
            return
        p = str(p.resolve())
        if self.path and p != self.path:
            self._remember_scroll()
        if self.flat:
            if p != self.path:
                self.set_flat(False)
            else:
                self.flat_view.load(p, getattr(self, "_show_hidden", False))   # odśwież (np. po usunięciu)
        if remember and self.path and p != self.path:
            self.back_stack.append(self.path)
            self.fwd_stack.clear()
        self.path = p
        if self.stack.currentWidget() is self.net:
            self.stack.setCurrentWidget(self._mode_widget())
        self._pending_select = select
        self.filter.reset()
        # Poprzedni folder „puszczamy”: bez zaznaczenia i bieżącego wiersza w nim Qt nie sortuje go od nowa
        # przy każdej zmianie (przy dużych folderach to była sekunda pustego okna).
        if self.path != getattr(self, "_shown_path", None):
            self.details.selectionModel().clear()
            for v in (self.details, self.icons, self.compact):
                if v.rootIndex().isValid():
                    v.setRootIndex(QModelIndex())
            self.model.invalidate()
        self._shown_path = self.path
        self.model.check_folder(p)
        root = self.model.setRootPath(p)
        # ukryte widoki ikon dostają folder dopiero, gdy się je pokaże (setRootIndex w QListView
        # układa wszystkie elementy – przy 20 000 plików to ponad sekunda czekania)
        self.details.setRootIndex(root)
        if self.view in (self.icons, self.compact):
            self.view.setRootIndex(root)
        self.apply_filter(select=False)
        self.path_edit.setText(self._shown_text())
        self._select_first()
        self.update_status()
        self._update_current_tab()
        self.path_changed.emit(p)

    def _shown_text(self):
        """Tekst paska ścieżki: w archiwum ścieżka „/folder/paczka.zip/w/środku”."""
        from . import archive
        return archive.display(self.path) if self.path else ""

    # ------------------------------------------------------------ zakładki
    def _tab_title(self, path):
        if path.startswith("remote:"):
            return "Sieć"
        name = Path(path).name or path
        return name if len(name) <= 24 else name[:11] + "…" + name[-11:]

    def _state(self, i):
        # stan zakładki trzymamy po stronie Pythona (Qt kopiowałby słownik przy tabData)
        return self._tab_states[self.tabs.tabData(i)]

    def _add_tab_item(self, path, at=None):
        self._tab_seq += 1
        self._tab_states[self._tab_seq] = {"path": path, "back": [], "fwd": []}
        i = self.tabs.insertTab(self.tabs.count() if at is None else at, self._tab_title(path))
        self.tabs.setTabData(i, self._tab_seq)
        self._fit_tab_row()
        self.tabs.setTabToolTip(i, path)
        return i

    def _load_tab_state(self, i):
        state = self._state(i)
        self._tab_state = state
        self.back_stack, self.fwd_stack = state["back"], state["fwd"]   # te same listy (w miejscu)

    def _update_current_tab(self):
        i = self.tabs.currentIndex()
        if i < 0 or self._tab_switching:
            return
        self._state(i)["path"] = self.path
        self.tabs.setTabText(i, self._tab_title(self.path))
        self.tabs.setTabToolTip(i, self.path)
        self._fit_tab_row()

    def _on_tab_changed(self, i):
        if self._tab_switching or i < 0:
            return
        self._load_tab_state(i)
        self.set_path(self._state(i)["path"], remember=False)
        self.focus_view()

    def new_tab(self, path=None):
        if path is None:
            path = str(Path.home()) if self.new_tab_mode == "home" else self.path
        self._tab_switching = True
        i = self._add_tab_item(path, self.tabs.currentIndex() + 1)
        self._tab_switching = False
        self.tabs.setCurrentIndex(i)
        self.focus_view()

    def close_tab(self, i=None):
        i = self.tabs.currentIndex() if i is None else i
        if self.tabs.count() <= 1:
            # zamknięcie ostatniej zakładki chowa cały pasek (przełącznik na górze się odznacza)
            if self.tab_row.isVisible():
                self.hide_tabs_requested.emit()
            return
        tid = self.tabs.tabData(i)
        self.tabs.removeTab(i)
        self._tab_states.pop(tid, None)

    def cycle_tab(self, d):
        n = self.tabs.count()
        if n > 1:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + d) % n)

    def replace_tabs(self, paths, index=0):
        """1.7 (sesje): zamienia wszystkie zakładki na podane ścieżki i przechodzi do zakładki `index`."""
        paths = [str(t) for t in paths if t] or [self.path]
        self._tab_switching = True
        while self.tabs.count():
            self.tabs.removeTab(0)
        self._tab_states.clear()
        for t in paths:
            self._add_tab_item(t)
        self._tab_switching = False
        idx = min(max(0, int(index or 0)), len(paths) - 1)
        self.tabs.setCurrentIndex(idx)
        self._load_tab_state(idx)
        self.set_path(paths[idx], remember=False)
        self._update_current_tab()
        self._fit_tab_row()

    def tab_paths(self):
        """Ścieżki zakładek do zapisania (archiwa jako /folder/paczka.zip/…, nie ścieżka w pamięci podręcznej)."""
        from . import archive
        return [archive.display(self._state(i)["path"]) for i in range(self.tabs.count())]

    def set_tabs_visible(self, on):
        self._tabs_wanted = on
        self.tab_row.setVisible(on and not self.is_preview)      # 1.3: podgląd chowa zakładki

    def _fit_tab_row(self):
        # pasek zakładek ma pełną szerokość (bez ściskania), a za wąski panel przewija się
        self.tabs.setMinimumWidth(self.tabs.sizeHint().width())
        h = max(self.tabs.sizeHint().height(), self.btn_new_tab.sizeHint().height())
        self.tab_row.setFixedHeight(h)

    def _scroll_to_tab(self, i):
        if 0 <= i < self.tabs.count():
            r = self.tabs.tabRect(i)
            self.tab_row.ensureVisible(r.center().x(), r.center().y(), r.width() // 2 + 30, 0)

    def move_tab(self, i, d):
        j = i + d
        if 0 <= i < self.tabs.count() and 0 <= j < self.tabs.count():
            self._tab_switching = True
            self.tabs.moveTab(i, j)
            self._tab_switching = False

    def _tab_menu(self, pos):
        i = self.tabs.tabAt(pos)
        m = QMenu(self)
        m.addAction(QIcon.fromTheme("tab-new"), "Nowa zakładka", lambda: self.new_tab())
        if i >= 0:
            m.addAction(QIcon.fromTheme("tab-duplicate"), "Powiel zakładkę",
                        lambda: self.new_tab(self._state(i)["path"]))
            if self.tabs.count() > 1:
                m.addAction(QIcon.fromTheme("tab-close"), "Zamknij zakładkę", lambda: self.close_tab(i))
                m.addAction(QIcon.fromTheme("tab-close-other"), "Zamknij pozostałe",
                            lambda: self._close_others(i))
            m.addSeparator()
            a = m.addAction(QIcon.fromTheme("go-previous"), "Przesuń w lewo", lambda: self.move_tab(i, -1))
            a.setEnabled(i > 0)
            a = m.addAction(QIcon.fromTheme("go-next"), "Przesuń w prawo", lambda: self.move_tab(i, 1))
            a.setEnabled(i < self.tabs.count() - 1)
            m.addSeparator()
            from .favorites import show_properties
            m.addAction(QIcon.fromTheme("document-properties"), "Właściwości folderu",
                        lambda: show_properties(self, self._state(i)["path"]))
        m.exec(self.tabs.mapToGlobal(pos))

    def _close_others(self, keep):
        tid = self.tabs.tabData(keep)
        for j in reversed(range(self.tabs.count())):
            if self.tabs.tabData(j) != tid:
                self.close_tab(j)

    def eventFilter(self, obj, e):
        # kursor opuścił listę plików: czyścimy informację o pliku pod kursorem (wcześniej ten kod trafił
        # omyłkowo do TabScroll i sypał błędami AttributeError w konsoli)
        if e.type() == QEvent.Leave and obj in (self.details.viewport(), self.icons.viewport(),
                                                 self.compact.viewport()):
            self.hovered.emit("")
            return False
        # środkowy przycisk myszy zamyka zakładkę, podwójne kliknięcie w puste miejsce otwiera nową
        if obj is self.tabs:
            if e.type() == QEvent.MouseButtonRelease and e.button() == Qt.MiddleButton:
                i = self.tabs.tabAt(e.position().toPoint())
                if i >= 0:
                    self.close_tab(i)
                    return True
            if e.type() == QEvent.MouseButtonDblClick and self.tabs.tabAt(e.position().toPoint()) < 0:
                self.new_tab()
                return True
        return super().eventFilter(obj, e)

    def go_up(self):
        if self.in_network:
            return
        from . import archive
        if archive.is_root(self.path):                 # z archiwum wychodzimy do jego folderu
            a = Path(archive.info(self.path)[0])
            self.set_path(str(a.parent), select=a.name)
            return
        cur = Path(self.path)
        if cur.parent != cur:
            self.set_path(str(cur.parent), select=cur.name)

    def go_back(self):
        if self.back_stack:
            self.fwd_stack.append(self.path)
            self.set_path(self.back_stack.pop(), remember=False)

    def go_forward(self):
        if self.fwd_stack:
            self.back_stack.append(self.path)
            self.set_path(self.fwd_stack.pop(), remember=False)

    def refresh(self, select=None):
        cur = self.view.currentIndex()
        name = select or (self.model.fileName(cur) if cur.isValid() else None)
        self.build_drive_bar()
        # QFileSystemModel odświeża się sam przez QFileSystemWatcher
        self.set_path(self.path, remember=False, select=name)

    def activate(self, idx: QModelIndex):
        if not idx.isValid():
            return
        idx = idx.siblingAtColumn(0)
        if self.model.fileName(idx) == "..":
            self.go_up()
            return
        p = Path(self.model.filePath(idx))
        if p.is_dir():
            self.set_path(str(p))
        else:
            bar = getattr(self.window(), "compare_bar", None)          # 1.6: dwuklik przy porównaniu katalogów
            if bar is not None and bar.open_pair(self, str(p)):
                return
            self.open_path(p)

    def open_path(self, p: Path):
        from . import archive
        if p.is_dir():
            self.set_path(str(p))
        elif self.browse_archives and archive.can_browse(p):
            root = archive.open_archive(self.window(), str(p))   # do archiwum wchodzimy jak do folderu
            if root:
                self.set_path(root)
        else:
            from .openwith import open_default
            open_default(p, self)

    # ------------------------------------------------------------ rozmiar folderów i informacja pod kursorem
    def calc_sizes(self, paths):
        dirs = [p for p in paths if os.path.isdir(p) and not os.path.islink(p)]
        for p in dirs:
            self.fs.calc_size(p)
        if dirs:
            self._size_wait = set(dirs)
            self._size_sum = [0, 0, 0]
            w = self.window()
            if hasattr(w, "statusBar"):
                w.statusBar().showMessage(f"Liczę rozmiar: {Path(dirs[0]).name}"
                                          + (f" (+{len(dirs) - 1})" if len(dirs) > 1 else "") + "…", 30000)

    def _size_ready(self, path, size, files, dirs):
        self.update_status()
        wait = getattr(self, "_size_wait", set())
        if path not in wait:
            return
        wait.discard(path)
        s = self._size_sum
        s[0] += size
        s[1] += files
        s[2] += dirs
        if not wait:
            w = self.window()
            if hasattr(w, "statusBar"):
                w.statusBar().showMessage(f"Rozmiar: {human_size(s[0])}  ({s[0]:,} B)".replace(",", " ")
                                          + f"   •   {s[1]} plików, {s[2]} folderów", 10000)

    def _hover(self, idx):
        self.hovered.emit(self.hover_text(idx))

    def hover_text(self, idx):
        """Krótki opis elementu: nazwa, typ, rozmiar, data, prawa. Folder bez liczenia rozmiaru."""
        if not idx.isValid():
            return ""
        idx = idx.siblingAtColumn(0)
        name = self.model.fileName(idx)
        if name == "..":
            return "📁 ..   •   folder nadrzędny"
        path = self.model.filePath(idx)
        info = self.model.fileInfo(idx)
        when = info.lastModified().toString("dd.MM.yyyy HH:mm")
        perms = ""
        try:
            perms = stat.filemode(os.lstat(path).st_mode)
        except OSError:
            pass
        link = f"   •   → {info.symLinkTarget()}" if info.isSymLink() else ""
        if self.model.isDir(idx):
            known = self.fs.dir_sizes.get(path)
            size = f"   •   {human_size(known[0])} ({known[1]} plików)" if known else ""
            return f"📁 {name}   •   katalog{size}   •   {when}   •   {perms}{link}"
        mt = FsModel._mimes.mimeTypeForFile(info, QMimeDatabase.MatchExtension)
        return (f"📄 {name}   •   {mt.comment() or mt.name()}   •   {human_size(info.size())}"
                f"   •   {when}   •   {perms}{link}")

    # ------------------------------------------------------------ zaznaczenie
    def selected_paths(self):
        if self.in_network:
            return []
        if self.flat:
            return self.flat_view.selected_paths()
        rows = [i for i in sel_rows(self.details.selectionModel()) if not self._is_hidden(i)]
        if not rows:
            cur = self.view.currentIndex()
            rows = [cur.siblingAtColumn(0)] if cur.isValid() and not self._is_hidden(cur) else []
        return [self.model.filePath(i) for i in rows if self.model.fileName(i) != ".."]

    # ------------------------------------------------------------ filtrowanie
    def _is_hidden(self, idx):
        return self.details.isRowHidden(idx.row(), idx.parent())

    def _refilter_if_needed(self, *_):
        if self.filter.active or self._hidden_any:
            QTimer.singleShot(0, lambda: self.apply_filter(select=False))

    def apply_filter(self, select=True):
        """Ukrywa wiersze, które nie pasują do filtra ('..' zostaje zawsze)."""
        root = self.details.rootIndex()
        any_hidden = False
        rows = self.model.rowCount(root) if (self.filter.active or self._hidden_any) else 0
        for r in range(rows):                # bez filtra nic nie ukrywamy – nie przeglądamy tysięcy wierszy
            i = self.model.index(r, 0, root)
            name = self.model.fileName(i)
            hide = name != ".." and not self.filter.matches(name)
            any_hidden |= hide
            if hide != self.details.isRowHidden(r, root):
                self.details.setRowHidden(r, root, hide)
            for lv in (self.icons, self.compact):
                if hide != lv.isRowHidden(r):
                    lv.setRowHidden(r, hide)
        self._hidden_any = any_hidden
        cur = self.view.currentIndex()
        if select is not False and (not cur.isValid() or self._is_hidden(cur)):
            self._select_first(force=True)
        # zaznaczenie ukrytych plików nie może brać udziału w operacjach
        sm = self.details.selectionModel()
        if any_hidden:
            for i in sel_rows(sm):
                if self._is_hidden(i):
                    sm.select(i, sm.SelectionFlag.Deselect | sm.SelectionFlag.Rows)
        self.update_status()

    def _leave_filter(self):
        cur = self.view.currentIndex()
        if not cur.isValid() or self._is_hidden(cur) or self.model.fileName(cur) == "..":
            self._select_first(force=True, skip_dotdot=self.filter.active)
        self.focus_view()

    def _on_loaded(self, path):
        if os.path.normpath(path) == os.path.normpath(self.path):
            self.apply_filter(select=False)
            self._select_first()
            # 2.0: po wczytaniu całego folderu (wiersze dochodzą porcjami) jeszcze raz ustawiamy widok
            if self._restore_view is not None and self._restore_view[0] == self.path:
                QTimer.singleShot(0, self._apply_restore_view)

    # --- 2.0: powrót do folderu w tym samym miejscu listy (prośba Rava: po wyjściu z podfolderu
    # zaznaczenie lądowało na dole ekranu i trzeba było przewijać w górę)
    _restore_view = None

    def _bars(self):
        v = self.view
        return v.verticalScrollBar(), v.horizontalScrollBar()

    def _remember_scroll(self):
        mem = self.__dict__.setdefault("_scroll_mem", {})
        vb, hb = self._bars()
        mem.pop(self.path, None)
        mem[self.path] = (vb.value(), hb.value(), self.view_mode)
        while len(mem) > 200:
            mem.pop(next(iter(mem)))

    def _show_selected(self, target):
        """Przewija do zaznaczonego: tam, gdzie lista była ostatnio, a gdy nie znamy – zaznaczony na środku."""
        saved = getattr(self, "_scroll_mem", {}).get(self.path)
        if saved is not None and saved[2] == self.view_mode:
            vb, hb = self._bars()
            vb.setValue(saved[0])
            hb.setValue(saved[1])
            self.view.scrollTo(target, QAbstractItemView.EnsureVisible)
        else:
            self.view.scrollTo(target, QAbstractItemView.PositionAtCenter)
        self._restore_view = (self.path, QPersistentModelIndex(target))

    def _apply_restore_view(self):
        rv, self._restore_view = self._restore_view, None
        if rv is None or rv[0] != self.path or not rv[1].isValid():
            return
        cur = self.view.currentIndex()
        if cur.isValid() and cur.row() == rv[1].row() and cur.parent() == rv[1].parent():
            self._show_selected(self.model.index(cur.row(), 0, cur.parent()))
            self._restore_view = None

    def _first_visible(self, skip_dotdot=False):
        root = self.details.rootIndex()
        for r in range(self.model.rowCount(root)):
            i = self.model.index(r, 0, root)
            if self.details.isRowHidden(r, root):
                continue
            if skip_dotdot and self.model.fileName(i) == "..":
                continue
            return i
        return self.model.index(0, 0, root) if not skip_dotdot else QModelIndex()

    def _select_first(self, force=False, skip_dotdot=False):
        root = self.details.rootIndex()
        target = None
        from_pending = False
        if self._pending_select:
            i = self.model.index(os.path.join(self.path, self._pending_select))
            if i.isValid():
                target = i
                from_pending = True
                self._pending_select = None
        if target is None:
            cur = self.view.currentIndex()
            if not force and cur.isValid() and cur.parent() == root and not self._is_hidden(cur):
                return
            target = self._first_visible(skip_dotdot)
        if target.isValid():
            self.details.selectionModel().setCurrentIndex(
                target, self.details.selectionModel().SelectionFlag.ClearAndSelect
                | self.details.selectionModel().SelectionFlag.Rows)
            if from_pending:
                self._show_selected(target)
            else:
                self.view.scrollTo(target)

    def update_status(self, *_):
        if getattr(self, "flat", False):
            return
        """Pasek pod listą odświeżamy z małym opóźnieniem: przy wczytywaniu dużych folderów
        Qt dokłada pliki porcjami i liczenie po każdej porcji blokowało okno."""
        if not hasattr(self, "_status_timer"):
            self._status_timer = QTimer(self, singleShot=True, interval=40)
            self._status_timer.timeout.connect(self._update_status_now)
            for sig in (self.fs.rowsInserted, self.fs.rowsRemoved, self.fs.directoryLoaded):
                sig.connect(self._forget_totals)
        self._status_timer.start()

    def _forget_totals(self, *_):
        self._totals = None
        if hasattr(self, "_status_timer"):
            self._status_timer.start(150)

    def _folder_totals(self):
        """Liczba folderów i plików oraz suma rozmiarów – z os.scandir (szybko, bez modelu Qt)."""
        show_hidden = bool(self.fs.filter() & QDir.Hidden)
        key = (self.path, show_hidden, tuple(sorted(self.fs.dir_sizes)))
        cached = getattr(self, "_totals", None)
        if cached and cached[0] == key:
            return cached[1]
        n_dirs = n_files = total = 0
        try:
            with os.scandir(self.path) as it:
                for e in it:
                    if not show_hidden and e.name.startswith("."):
                        continue
                    try:
                        if e.is_dir():
                            n_dirs += 1
                            total += self.fs.dir_sizes.get(e.path, (0,))[0]
                        else:
                            n_files += 1
                            total += e.stat().st_size if e.is_file() else 0
                    except OSError:
                        n_files += 1
        except OSError:
            pass
        self._totals = (key, (n_dirs, n_files, total))
        return n_dirs, n_files, total

    def _update_status_now(self):
        if getattr(self, "flat", False):
            self.status.setText("📄 Płaska lista: " + self.flat_view.status_text)
            return
        if self.in_network:
            return
        root = self.details.rootIndex()
        if self.filter.active or self._hidden_any:      # filtr: liczymy tylko widoczne wiersze
            n_dirs = n_files = 0
            total = 0
            for r in range(self.model.rowCount(root)):
                if self.details.isRowHidden(r, root):
                    continue
                i = self.model.index(r, 0, root)
                if self.model.fileName(i) == "..":
                    continue
                if self.model.isDir(i):
                    n_dirs += 1
                    total += self.fs.dir_sizes.get(self.model.filePath(i), (0,))[0]
                else:
                    n_files += 1
                    total += self.model.size(i)
        else:
            n_dirs, n_files, total = self._folder_totals()
        sel = [i for i in sel_rows(self.details.selectionModel()) if not self._is_hidden(i)]
        s_dirs = sum(1 for i in sel if self.model.isDir(i) and self.model.fileName(i) != "..")
        s_files = [i for i in sel if not self.model.isDir(i)]
        s_size = sum(self.model.size(i) for i in s_files)
        s_size += sum(self.fs.dir_sizes.get(self.model.filePath(i), (0,))[0] for i in sel
                      if self.model.isDir(i) and self.model.fileName(i) != "..")
        self.status.setText(f"📁 {s_dirs} / {n_dirs}   📄 {len(s_files)} / {n_files}   "
                            f"{human_size(s_size)} / {human_size(total)}"
                            + ("   🔍 filtr" if self.filter.active else ""))
        st = QStorageInfo(self.path)
        if st.isValid() and st.bytesTotal():
            self.free_label.setText(human_size(st.bytesAvailable()))
            used = 1 - st.bytesAvailable() / st.bytesTotal()
            self.free_bar.setValue(int(used * 100))
            self.free_bar.setProperty("full", used > 0.9)
            self.free_bar.style().unpolish(self.free_bar)
            self.free_bar.style().polish(self.free_bar)
