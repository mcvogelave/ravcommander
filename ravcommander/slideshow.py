"""Pokaz slajdów (wersja 1.8): obrazki z folderu jeden po drugim, na pełnym ekranie.

Uruchamianie: przycisk „Pokaz slajdów” w podglądzie obrazka (F3), PPM na obrazku/folderze, Narzędzia → Pokaz
slajdów (Ctrl+Alt+I). Zaczyna od podglądanego/zaznaczonego obrazka.

Klawisze: Spacja = pauza, ←/→ (PgUp/PgDn, kółko) = poprzedni/następny, Home/End, R = losowo, +/− = czas,
F albo F11 albo dwuklik = pełny ekran / okno, Esc = koniec. PPM: to samo + „Ustaw jako tapetę na”.
Małe obrazki (Amiga, C64) powiększamy ostrymi pikselami (całkowita krotność), duże – gładko, do rozmiaru ekranu.
Ustawienia w configu: slideshow_seconds, slideshow_random.
"""
import os
import random
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QMenu, QWidget

INTERVALS = [2, 3, 5, 8, 10, 15, 20, 30, 60]


def folder_images(folder):
    from .imageconv import is_image
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    out = []
    for n in sorted(names, key=_natural):
        p = os.path.join(folder, n)
        if os.path.isfile(p) and is_image(p):
            out.append(p)
    return out


def _natural(name):
    import re
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", name)]


class SlideshowWindow(QWidget):
    def __init__(self, win, files, start=0):
        super().__init__(None, Qt.Window)
        self.win = win
        self.files = list(files)
        self.order = list(range(len(self.files)))
        cfg = getattr(win, "config", None) or {}
        self.seconds = int(cfg.get("slideshow_seconds", 5) or 5)
        self.random = bool(cfg.get("slideshow_random", False))
        self.paused = False
        self.pos = 0
        self.img = QImage()
        self.err = ""
        self._next_img = None                   # (indeks, QImage) wczytany zawczasu
        self._osd_until = 0
        self.setWindowTitle("Pokaz slajdów")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet("background: black;")
        self.setMouseTracking(True)
        self.setCursor(Qt.BlankCursor)
        self.timer = QTimer(self, interval=self.seconds * 1000)
        self.timer.timeout.connect(lambda: self.step(1))
        self.osd_timer = QTimer(self, singleShot=True, interval=2500)
        self.osd_timer.timeout.connect(self.update)
        self.cursor_timer = QTimer(self, singleShot=True, interval=1500)
        self.cursor_timer.timeout.connect(lambda: self.setCursor(Qt.BlankCursor))
        for keys, fn in ((("Escape", "Q"), self.close), (("Space",), self.toggle_pause),
                         (("Right", "PgDown", "N"), lambda: self.step(1)), (("Left", "PgUp", "P", "Backspace"), lambda: self.step(-1)),
                         (("Home",), lambda: self.go(0)), (("End",), lambda: self.go(len(self.files) - 1)),
                         (("R",), self.toggle_random), (("+", "="), lambda: self.change_time(1)),
                         (("-",), lambda: self.change_time(-1)), (("F", "F11", "Return"), self.toggle_full)):
            for k in keys:
                QShortcut(QKeySequence(k), self, fn)
        if self.random:
            self._shuffle(keep=start)
        self.pos = self.order.index(start) if start in self.order else 0
        self._load_current()
        if not self.paused:
            self.timer.start()

    # ------------------------------------------------------------ pliki
    def current(self):
        return self.files[self.order[self.pos]] if self.files else None

    def _read(self, path):
        from .imageconv import read_image
        try:
            return read_image(path), ""
        except OSError as e:
            return QImage(), str(e)

    def _load_current(self):
        i = self.order[self.pos] if self.files else -1
        if self._next_img is not None and self._next_img[0] == i:
            self.img, self.err = self._next_img[1], ""
        else:
            self.img, self.err = self._read(self.files[i]) if i >= 0 else (QImage(), "Brak obrazków")
        self._next_img = None
        self._osd()
        self.update()
        QTimer.singleShot(50, self._preload)

    def _preload(self):
        if len(self.files) < 2:
            return
        i = self.order[(self.pos + 1) % len(self.order)]
        img, err = self._read(self.files[i])
        if not err:
            self._next_img = (i, img)

    def _shuffle(self, keep=None):
        random.shuffle(self.order)
        if keep is not None and keep in self.order:      # bieżący obrazek zostaje na swoim miejscu
            self.order.remove(keep)
            self.order.insert(0, keep)

    # ------------------------------------------------------------ sterowanie
    def step(self, d):
        if not self.files:
            return
        self.pos = (self.pos + d) % len(self.order)
        self._load_current()
        if not self.paused:
            self.timer.start()                   # po ręcznym przejściu liczymy czas od nowa

    def go(self, k):
        if self.files:
            self.pos = max(0, min(len(self.order) - 1, k))
            self._load_current()

    def toggle_pause(self):
        self.paused = not self.paused
        self.timer.stop() if self.paused else self.timer.start()
        self._osd()

    def toggle_random(self):
        cur = self.order[self.pos] if self.files else 0
        self.random = not self.random
        if self.random:
            self._shuffle(keep=cur)
            self.pos = 0
        else:
            self.order = list(range(len(self.files)))
            self.pos = cur
        self._next_img = None
        self._save()
        self._osd()

    def set_time(self, s):
        self.seconds = s
        self.timer.setInterval(s * 1000)
        self._save()
        self._osd()

    def change_time(self, d):
        bigger = [s for s in INTERVALS if s > self.seconds]
        smaller = [s for s in INTERVALS if s < self.seconds]
        if d > 0 and bigger:
            self.set_time(bigger[0])
        elif d < 0 and smaller:
            self.set_time(smaller[-1])

    def toggle_full(self):
        if self.isFullScreen():
            self.showNormal()
            self.resize(1024, 700)
        else:
            self.showFullScreen()

    def _save(self):
        cfg = getattr(self.win, "config", None)
        if cfg is not None:
            cfg["slideshow_seconds"] = self.seconds
            cfg["slideshow_random"] = self.random
            cfg.save()

    def _osd(self):
        self.osd_timer.start()
        self.update()

    # ------------------------------------------------------------ rysowanie
    def target_rect(self):
        from PySide6.QtCore import QRect
        W, H = self.width(), self.height()
        w, h = max(1, self.img.width()), max(1, self.img.height())
        s = min(W / w, H / h)
        if s >= 2:                               # mały obrazek (retro): całkowita krotność, ostre piksele
            s = int(s)
        dw, dh = int(w * s), int(h * s)
        return QRect((W - dw) // 2, (H - dh) // 2, dw, dh), s

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("black"))
        if not self.img.isNull():
            r, s = self.target_rect()
            p.setRenderHint(QPainter.SmoothPixmapTransform, s < 2)
            p.drawImage(r, self.img)
        if self.err or self.osd_timer.isActive():
            name = Path(self.current()).name if self.current() else ""
            txt = f"{self.pos + 1}/{len(self.files)}  {name}"
            if not self.img.isNull():
                txt += f"  ·  {self.img.width()}×{self.img.height()}"
            txt += f"  ·  co {self.seconds} s" + ("  ·  losowo" if self.random else "") + ("  ·  ⏸ pauza" if self.paused else "")
            if self.err:
                txt += f"\nNie udało się odczytać: {self.err}"
            f = QFont(self.font())
            f.setPointSize(max(10, f.pointSize() + 2))
            p.setFont(f)
            br = p.boundingRect(self.rect().adjusted(20, 0, -20, -20), Qt.AlignBottom | Qt.AlignHCenter, txt)
            p.fillRect(br.adjusted(-10, -6, 10, 6), QColor(0, 0, 0, 170))
            p.setPen(QColor("white"))
            p.drawText(br, Qt.AlignCenter, txt)
        p.end()

    # ------------------------------------------------------------ mysz
    def mouseMoveEvent(self, e):
        self.unsetCursor()
        self.cursor_timer.start()
        super().mouseMoveEvent(e)

    def mouseDoubleClickEvent(self, _e):
        self.toggle_full()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.step(1 if e.position().x() > self.width() / 3 else -1)

    def wheelEvent(self, e):
        self.step(-1 if e.angleDelta().y() > 0 else 1)

    def contextMenuEvent(self, e):
        self.unsetCursor()
        m = QMenu(self)
        m.addAction(QIcon.fromTheme("media-playback-start" if self.paused else "media-playback-pause"),
                    "Graj (Spacja)" if self.paused else "Pauza (Spacja)", self.toggle_pause)
        m.addAction(QIcon.fromTheme("go-next"), "Następny (→)", lambda: self.step(1))
        m.addAction(QIcon.fromTheme("go-previous"), "Poprzedni (←)", lambda: self.step(-1))
        a = m.addAction(QIcon.fromTheme("media-playlist-shuffle"), "Losowo (R)", self.toggle_random)
        a.setCheckable(True)
        a.setChecked(self.random)
        sub = m.addMenu(QIcon.fromTheme("chronometer"), "Zmieniaj co")
        for s in INTERVALS:
            act = sub.addAction(f"{s} s", lambda s=s: self.set_time(s))
            act.setCheckable(True)
            act.setChecked(s == self.seconds)
        m.addAction(QIcon.fromTheme("view-fullscreen"), "Pełny ekran / okno (F)", self.toggle_full)
        m.addSeparator()
        if self.current():
            from . import wallpaper
            wm = m.addMenu("Ustaw jako tapetę na")
            wallpaper.fill_menu(wm, self.win, self._wallpaper_path)
        m.addSeparator()
        m.addAction(QIcon.fromTheme("window-close"), "Zakończ pokaz (Esc)", self.close)
        m.exec(e.globalPos())

    def _wallpaper_path(self):
        """1.9: plik jest kopiowany do katalogu tapet (wcześniej przenoszony) – odświeżenie zostaje na wszelki wypadek."""
        path = self.current()
        QTimer.singleShot(500, self._refresh_after_move)
        return path

    def _refresh_after_move(self):
        from . import wallpaper
        i = self.order[self.pos]
        if not os.path.exists(self.files[i]):
            cand = wallpaper.WALLPAPER_DIR / Path(self.files[i]).name
            if cand.exists():
                self.files[i] = str(cand)

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


def start(win, path=None):
    """Pokaz slajdów od pliku path (obrazek) albo z folderu path; bez path – z zaznaczenia w aktywnym panelu."""
    from . import archive
    from .imageconv import is_image
    if path is None:
        from .preview import current_path
        path = current_path(win.active) or win.active.path
    path = str(path)
    if archive.inside(path):
        win.statusBar().showMessage("Pokaz slajdów działa w zwykłych folderach (nie w archiwach).", 4000)
        return None
    if os.path.isdir(path):
        folder, first = path, None
    else:
        folder, first = os.path.dirname(path), path if is_image(path) else None
    files = folder_images(folder)
    if not files:
        win.statusBar().showMessage("Brak obrazków w tym folderze.", 4000)
        return None
    start_i = files.index(first) if first in files else 0
    w = SlideshowWindow(win, files, start_i)
    w.showFullScreen()
    win._slideshow = w
    return w
