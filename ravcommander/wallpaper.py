"""Tapety KDE Plasma (wersja 1.8).

1. „Ustaw jako tapetę na” (PPM przy obrazku, przeglądarka F3, pokaz slajdów): podmenu z ekranami
   (Ekran 1, Ekran 2, …, zawsze na końcu „Wszystkie ekrany”), a pod każdym tryby (KDE FillMode).
   Bez dodatkowego okna (decyzja Rava 5.12.2026).
   Plik jest KOPIOWANY do ~/.local/share/wallpapers (1.8 go przenosiła – poprawka 1.9 na prośbę Rava),
   bo tapety z dysków montowanych po starcie systemu się nie wczytywały. Formaty, których KDE nie zna (IFF/ILBM z Amigi, Koala z C64), od razu zamieniamy na PNG
   (wtedy oryginał zostaje na miejscu, a do tapet trafia PNG).
3. Pokaz tapet z folderu (zmiana co X minut) – wtyczka KDE org.kde.slideshow (okno SlideshowWallpaperDialog).
4. Retro tapeta: mała grafika z Amigi/C64 powiększona „ostrymi pikselami” (całkowita krotność) do rozdzielczości
   ekranu, wyśrodkowana na tle w kolorze ramki (najczęstszy kolor brzegu obrazka).

Technicznie: skrypt Plasmy przez D-Bus (org.kde.plasmashell /PlasmaShell evaluateScript), wysyłany przez QtDBus,
a gdy go nie ma – przez qdbus6/qdbus. Dla wszystkich ekranów bez D-Bus: plasma-apply-wallpaperimage.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QMessageBox, QSpinBox, QVBoxLayout,
)

WALLPAPER_DIR = Path.home() / ".local/share/wallpapers"

# KDE: wartości FillMode wtyczki org.kde.image (QtQuick Image.FillMode)
MODES = [
    (2, "Przycięta (wypełnia ekran)"),
    (1, "Dopasowana (cała, z marginesem)"),
    (0, "Rozciągnięta"),
    (6, "Wyśrodkowana (bez skalowania)"),
    (3, "Kafelki"),
    (4, "Kafelki w pionie"),
    (5, "Kafelki w poziomie"),
]
RETRO = "retro"                              # specjalny „tryb”: ostre piksele (punkt 4)
KDE_EXTS = {"png", "jpg", "jpeg", "webp", "bmp", "gif", "svg", "svgz", "avif", "jxl", "heic", "heif", "tif",
            "tiff", "tga", "xpm", "ppm", "pgm", "pbm", "qoi", "jp2"}


# ---------------------------------------------------------------- rozmowa z Plasmą
def _dbus_eval(script):
    """Wykonuje skrypt Plasmy; zwraca (ok, wyjście print()). Najpierw QtDBus, potem qdbus6/qdbus."""
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage
        bus = QDBusConnection.sessionBus()
        if bus.isConnected():
            iface = QDBusInterface("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", bus)
            if iface.isValid():
                msg = iface.call("evaluateScript", script)
                if msg.type() == QDBusMessage.ReplyMessage:
                    args = msg.arguments()
                    return True, str(args[0]) if args else ""
                return False, msg.errorMessage()
    except ImportError:
        pass
    for tool in ("qdbus6", "qdbus", "qdbus-qt6"):
        if shutil.which(tool):
            try:
                r = subprocess.run([tool, "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell.evaluateScript",
                                    script], capture_output=True, text=True, timeout=15)
            except (OSError, subprocess.TimeoutExpired) as e:
                return False, str(e)
            return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr).strip()
    return False, "Brak połączenia z Plasmą (D-Bus)."


def screens():
    """Lista ekranów [(nr ekranu w Plasmie, opis)] w kolejności numerów. Opis: „Ekran 1 – DP-1, 2560×1440”."""
    ok, out = _dbus_eval(
        "var ds = desktops(); var seen = {};"
        "for (var i = 0; i < ds.length; i++) { var s = ds[i].screen; if (s < 0 || seen[s]) continue; seen[s] = 1;"
        " var g = screenGeometry(s); print(s + ';' + g.x + ';' + g.y + ';' + g.width + ';' + g.height + '\\n'); }")
    found = []
    if ok:
        for ln in out.splitlines():
            try:
                s, x, y, w, h = (int(float(v)) for v in ln.strip().split(";"))
            except ValueError:
                continue
            found.append((s, x, y, w, h))
    qs = QGuiApplication.screens()
    if not found:                               # bez Plasmy: kolejność ekranów z Qt
        found = [(i, sc.geometry().x(), sc.geometry().y(), sc.geometry().width(), sc.geometry().height())
                 for i, sc in enumerate(qs)]
    found.sort()
    res = []
    for k, (s, x, y, w, h) in enumerate(found, 1):
        name = ""
        for sc in qs:
            g = sc.geometry()
            if (g.x(), g.y(), g.width(), g.height()) == (x, y, w, h):
                name = sc.name()
                pw, ph = round(w * sc.devicePixelRatio()), round(h * sc.devicePixelRatio())
                break
        else:
            pw, ph = w, h
        res.append((s, f"Ekran {k}" + (f" – {name}, {pw}×{ph}" if name else f" – {pw}×{ph}"), (pw, ph)))
    return res


def _apply(file_url_or_paths, screen, mode, slideshow=None):
    """Ustawia tapetę: obraz (file://…) albo pokaz slajdów (slideshow={paths, interval, order}).
    screen=None = wszystkie ekrany. Zwraca (ok, komunikat)."""
    sel = "true" if screen is None else f"d.screen == {int(screen)}"
    if slideshow is None:
        body = ('d.wallpaperPlugin = "org.kde.image";'
                'd.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];'
                f'd.writeConfig("Image", {json.dumps(file_url_or_paths)});'
                f'd.writeConfig("FillMode", {int(mode)});')
    else:
        body = ('d.wallpaperPlugin = "org.kde.slideshow";'
                'd.currentConfigGroup = ["Wallpaper", "org.kde.slideshow", "General"];'
                f'd.writeConfig("SlidePaths", {json.dumps(slideshow["paths"])});'
                f'd.writeConfig("SlideInterval", {int(slideshow["interval"])});'
                f'd.writeConfig("SlideshowMode", {int(slideshow["order"])});'
                f'd.writeConfig("FillMode", {int(mode)});')
    script = ("var ds = desktops(); var n = 0;"
              f"for (var i = 0; i < ds.length; i++) {{ var d = ds[i]; if (!({sel})) continue; {body} n++; }}"
              "print(n);")
    ok, out = _dbus_eval(script)
    if ok:
        try:
            if int(out.strip().split()[-1]) == 0:
                return False, "Plasma nie znalazła tego ekranu."
        except (ValueError, IndexError):
            pass
        return True, ""
    if screen is None and slideshow is None and shutil.which("plasma-apply-wallpaperimage"):
        path = file_url_or_paths.removeprefix("file://")
        try:
            r = subprocess.run(["plasma-apply-wallpaperimage", path], capture_output=True, text=True, timeout=20)
            return r.returncode == 0, r.stderr.strip()
        except (OSError, subprocess.TimeoutExpired) as e:
            return False, str(e)
    return False, out


# ---------------------------------------------------------------- przygotowanie pliku
def _free_name(folder, name):
    p = folder / name
    k = 2
    while p.exists():
        p = folder / f"{Path(name).stem} ({k}){Path(name).suffix}"
        k += 1
    return p


def _needs_png(path):
    from .imageconv import is_retro
    ext = Path(path).suffix[1:].lower()
    return is_retro(path) or ext not in KDE_EXTS


def border_color(img):
    """Najczęstszy kolor na brzegu obrazka – tło (ramka) retro tapety."""
    w, h = img.width(), img.height()
    counts = {}
    step = max(1, (w + h) // 400)
    for x in range(0, w, step):
        for y in (0, h - 1):
            c = img.pixel(x, y)
            counts[c] = counts.get(c, 0) + 1
    for y in range(0, h, step):
        for x in (0, w - 1):
            c = img.pixel(x, y)
            counts[c] = counts.get(c, 0) + 1
    return QColor.fromRgb(max(counts, key=counts.get)) if counts else QColor("black")


def retro_image(img, size):
    """Ostre piksele: całkowita krotność, ile się zmieści; obrazy Amigi w trybie hires bez przeplotu (np. 640×256)
    dostają podwójne linie, żeby nie były spłaszczone. Wynik ma dokładnie rozdzielczość ekranu."""
    sw, sh = size
    w, h = img.width(), img.height()
    sy = 2 if w >= 2.2 * h else 1               # 640×256 / 640×200: piksele dwa razy wyższe niż szersze
    k = max(1, min(sw // max(1, w), sh // max(1, h * sy)))
    big = img.convertToFormat(QImage.Format_RGB32).scaled(w * k, h * sy * k, Qt.IgnoreAspectRatio,
                                                         Qt.FastTransformation)
    out = QImage(sw, sh, QImage.Format_RGB32)
    out.fill(border_color(img))
    qp = QPainter(out)
    qp.drawImage((sw - big.width()) // 2, (sh - big.height()) // 2, big)
    qp.end()
    return out


def prepare(win, path, retro_size=None):
    """Plik, który trafi na tapetę (w katalogu tapet). Zwraca (ścieżka, opis) albo (None, błąd).
    - retro_size: (szer, wys) → nowy PNG z ostrymi pikselami, oryginał zostaje,
    - format nieznany KDE → nowy PNG, oryginał zostaje,
    - inaczej plik jest kopiowany (1.9: oryginał zostaje na miejscu; ten sam plik w tapetach nie jest dublowany)."""
    from . import archive
    from .imageconv import read_image
    WALLPAPER_DIR.mkdir(parents=True, exist_ok=True)
    src = str(path)
    in_archive = archive.inside(src)
    if in_archive:
        real = archive.materialize(win, [src])
        if not real:
            return None, "Nie wypakowano pliku."
        src = real[0]
    stem = Path(path).stem if Path(path).suffix else Path(path).name
    if retro_size is not None or _needs_png(src):
        try:
            img = read_image(src)
        except OSError as e:
            return None, f"Nie udało się odczytać obrazka: {e}"
        if retro_size is not None:
            img = retro_image(img, retro_size)
            dest = _free_name(WALLPAPER_DIR, f"{stem}-retro-{retro_size[0]}x{retro_size[1]}.png")
            note = "retro tapeta (ostre piksele) zapisana jako"
        else:
            dest = _free_name(WALLPAPER_DIR, f"{stem}.png")
            note = "zamieniono na PNG:"
        if not img.save(str(dest), "PNG"):
            return None, f"Nie udało się zapisać {dest}"
        return str(dest), f"{note} {dest}"
    if Path(src).resolve().parent == WALLPAPER_DIR.resolve():
        return src, ""
    same = WALLPAPER_DIR / Path(src).name
    try:
        if same.is_file() and same.stat().st_size == os.path.getsize(src) and _same_bytes(src, same):
            return str(same), f"ten plik jest już w {WALLPAPER_DIR}"
    except OSError:
        pass
    dest = _free_name(WALLPAPER_DIR, Path(src).name)
    try:
        shutil.copy2(src, dest)
    except OSError as e:
        return None, f"Nie udało się skopiować pliku do {WALLPAPER_DIR}: {e}"
    return str(dest), f"skopiowano do {WALLPAPER_DIR}"


def _same_bytes(a, b):
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            x, y = fa.read(1 << 20), fb.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def set_wallpaper(win, path, screen, mode, retro_size=None):
    """screen = numer ekranu w Plasmie albo None (wszystkie). mode = FillMode albo RETRO."""
    parent = win if win is not None else None
    if mode == RETRO:
        if retro_size is None:
            retro_size = _biggest_screen()
        mode = 6                                 # wyśrodkowana: obraz ma dokładnie rozmiar ekranu
    dest, note = prepare(win, path, retro_size)
    if dest is None:
        QMessageBox.warning(parent, "Tapeta", note)
        return False
    ok, err = _apply("file://" + dest, screen, mode)
    if hasattr(win, "refresh_panels"):
        win.refresh_panels()
    if not ok:
        QMessageBox.warning(parent, "Tapeta", f"Plik jest w {dest}, ale nie udało się ustawić tapety.\n\n{err}")
        return False
    msg = "Ustawiono tapetę" + (f" ({note})" if note else "")
    sb = getattr(win, "statusBar", None)
    if callable(sb):
        sb().showMessage(msg, 6000)
    return True


def _biggest_screen():
    best = (1920, 1080)
    for _s, _label, size in screens() or []:
        if size[0] * size[1] > best[0] * best[1]:
            best = size
    return best


# ---------------------------------------------------------------- menu
def fill_menu(menu, win, path_fn):
    """Podmenu „Ustaw jako tapetę na”: ekrany + „Wszystkie ekrany”, pod każdym tryby i retro.
    path_fn() zwraca ścieżkę obrazka w chwili kliknięcia. Lista ekranów czytana przy otwarciu menu."""
    menu.setIcon(QIcon.fromTheme("preferences-desktop-wallpaper", QIcon.fromTheme("image-x-generic")))

    def build():
        menu.clear()
        scr = screens()
        entries = [(s, label, size) for s, label, size in scr]
        entries.append((None, "Wszystkie ekrany", None))
        for s, label, size in entries:
            sub = menu.addMenu(QIcon.fromTheme("video-display"), label)
            if s is None and entries[:-1]:
                menu.insertSeparator(sub.menuAction())
            for m, text in MODES:
                sub.addAction(text, lambda s=s, m=m: set_wallpaper(win, path_fn(), s, m))
            sub.addSeparator()
            sub.addAction(QIcon.fromTheme("games-config-board", QIcon.fromTheme("zoom-pixels")),
                          "Retro: ostre piksele (Amiga, C64)",
                          lambda s=s, size=size: set_wallpaper(win, path_fn(), s, RETRO,
                                                               size or _biggest_screen()))
    menu.addAction("…")
    menu.aboutToShow.connect(build)
    return menu


def is_wallpaper_candidate(path):
    from .imageconv import is_image
    try:
        return not os.path.isdir(path) and is_image(path)
    except OSError:
        return False


# ---------------------------------------------------------------- pokaz tapet z folderu (punkt 3)
ORDERS = [(0, "Losowo"), (1, "Alfabetycznie"), (2, "Alfabetycznie od końca"), (4, "Od najnowszych"),
          (3, "Od najstarszych")]


class SlideshowWallpaperDialog(QDialog):
    def __init__(self, win, folder):
        super().__init__(win)
        self.win = win
        self.folder = str(folder)
        cfg = getattr(win, "config", {}) or {}
        self.setWindowTitle("Pokaz tapet z folderu")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"Folder: <b>{self.folder}</b>"))
        home = str(Path.home())
        if not self.folder.startswith(home) or self.folder.startswith(("/run/media", "/mnt", "/media")):
            warn = QLabel("Uwaga: folder jest poza katalogiem domowym. Jeśli to dysk montowany później niż "
                          "pulpit, po ponownym uruchomieniu komputera tapety mogą się nie wczytać.")
            warn.setWordWrap(True)
            warn.setStyleSheet("color: #c77700;")
            lay.addWidget(warn)
        form = QFormLayout()
        self.screen = QComboBox()
        self.screen.addItem("Wszystkie ekrany", None)
        for s, label, _size in screens():
            self.screen.addItem(label, s)
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 24 * 60)
        self.minutes.setSuffix(" min")
        self.minutes.setValue(int(cfg.get("wallpaper_slideshow_minutes", 10) or 10))
        self.order = QComboBox()
        for v, t in ORDERS:
            self.order.addItem(t, v)
        self.order.setCurrentIndex(max(0, self.order.findData(cfg.get("wallpaper_slideshow_order", 0))))
        self.mode = QComboBox()
        for v, t in MODES:
            self.mode.addItem(t, v)
        self.mode.setCurrentIndex(max(0, self.mode.findData(cfg.get("wallpaper_slideshow_fill", 2))))
        form.addRow("Ekran:", self.screen)
        form.addRow("Zmieniaj co:", self.minutes)
        form.addRow("Kolejność:", self.order)
        form.addRow("Tryb:", self.mode)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Ustaw pokaz tapet")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        cfg = getattr(self.win, "config", None)
        if cfg is not None:
            cfg["wallpaper_slideshow_minutes"] = self.minutes.value()
            cfg["wallpaper_slideshow_order"] = self.order.currentData()
            cfg["wallpaper_slideshow_fill"] = self.mode.currentData()
            cfg.save()
        ok, err = _apply(None, self.screen.currentData(), self.mode.currentData(),
                         slideshow={"paths": [self.folder], "interval": self.minutes.value() * 60,
                                    "order": self.order.currentData()})
        if not ok:
            QMessageBox.warning(self, "Pokaz tapet", f"Nie udało się ustawić pokazu tapet.\n\n{err}")
            return
        sb = getattr(self.win, "statusBar", None)
        if callable(sb):
            sb().showMessage(f"Pokaz tapet: {self.folder}, co {self.minutes.value()} min", 6000)
        self.accept()
