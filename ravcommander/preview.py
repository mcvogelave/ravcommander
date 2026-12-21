"""Szybki podgląd: okno F3 (PreviewWindow) i widok „Podgląd” w panelu (PreviewPane, od 1.2).

- obrazy (wszystkie formaty Qt) dopasowane do okna,
- pliki tekstowe (pierwsze 512 KB, czcionka o stałej szerokości),
- foldery: liczba elementów i lista pierwszych nazw,
- PDF: wszystkie strony (QtPdf), a bez QtPdf pierwsza strona przez pdftoppm (1.2),
- DjVu: przez ddjvu z pakietu djvulibre (ten sam, z którego korzysta Okular; 1.21); od 1.6 tryb ciągły i „strona”,
- filmy i dźwięk: odtwarzacz z przyciskiem Odtwórz/Pauza, suwakiem i wyciszeniem (QtMultimedia, 1.2),
- obiekty 3D (1.3): opis, obrazek z F3D, przycisk przeglądarki 3D (model3d.py),
- Commodore 64 (1.3): PRG jako listing BASIC-a, SEQ jako tekst PETSCII, katalog .d64/.d71/.d81 (c64.py),
- pozostałe: miniatura z pamięci miniatur KDE, jeśli Dolphin ją już zrobił, i informacje.

Okno nie zabiera klawiatury: strzałkami w panelu zmieniasz plik, F3 albo Esc zamyka podgląd.
"""
import os
import struct
from pathlib import Path

from PySide6.QtCore import QByteArray, QDateTime, QEvent, QMimeDatabase, QObject, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon, QImageReader, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QScrollArea, QPlainTextEdit, QPushButton, QSizePolicy, QSlider, QStyle, QStyleOptionSlider, QStackedWidget, QToolButton,
    QVBoxLayout, QWidget,
)

from .fileops import human_size

TEXT_LIMIT = 512 * 1024
IMAGE_LIMIT = 200 * 1024 * 1024
ARCHIVE_PREVIEW_LIMIT = 200 * 1024 * 1024   # większych plików z archiwum nie wypakowujemy do podglądu
_MIMES = QMimeDatabase()


TEXT_EXT = {
    "ini", "cfg", "conf", "config", "log", "nfo", "diz", "inf", "reg", "toml", "yaml", "yml", "md", "markdown",
    "csv", "tsv", "srt", "ass", "ssa", "vtt", "sub", "properties", "desktop", "service", "lst", "txt", "asm", "s",
    "bas", "c", "h", "cpp", "hpp", "py", "sh", "fish", "lua", "gd", "tscn", "tres", "godot", "cue", "m3u", "pls",
    "json", "xml", "rc", "env", "editorconfig", "gitignore", "patch", "diff", "rst", "tex", "uae", "fs-uae", "vhd",
}
CP437_EXT = {"nfo", "diz"}                 # stare pliki ze scen BBS/demoscen – znaki ramek z DOS-a


def is_text(path, mt):
    """Czy pokazać plik jako tekst. Od 1.3 także .ini, .cfg, .nfo itd., których typ MIME nie jest „text/”
    (np. application/x-wine-extension-ini), oraz każdy plik, który po prostu wygląda na tekst."""
    ext = path.rsplit(".", 1)[-1].lower() if "." in os.path.basename(path) else ""
    name = mt.name()
    if mt.inherits("text/plain") or name.startswith("text/"):
        return True
    if name in ("application/json", "application/xml", "application/x-shellscript", "application/x-desktop",
                "application/javascript", "application/x-yaml", "application/toml"):
        return True
    if name.startswith(("image/", "video/", "audio/", "font/")) or name in (
            "application/pdf", "application/zip", "application/x-7z-compressed", "application/vnd.rar",
            "application/x-executable", "application/x-sharedlib", "application/x-iso9660-image"):
        return False
    try:
        with open(path, "rb") as f:
            chunk = f.read(4096)
    except OSError:
        return False
    if b"\0" in chunk:
        return False
    if ext in TEXT_EXT:
        return True
    try:
        chunk.decode("utf-8")
        return True
    except UnicodeDecodeError as e:
        if e.start > len(chunk) - 4:          # ucięty znak na końcu porcji
            return True
    bad = sum(1 for b in chunk if b < 9 or 13 < b < 32)
    return bool(chunk) and bad / len(chunk) < 0.01


def decode_text(data, path):
    ext = path.rsplit(".", 1)[-1].lower() if "." in os.path.basename(path) else ""
    if ext in CP437_EXT:
        return data.decode("cp437", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start > len(data) - 4:
            return data[:e.start].decode("utf-8")
    try:
        return data.decode("cp1250")             # stare polskie pliki z Windowsa
    except UnicodeDecodeError:
        return data.decode("latin-1")


class PanZoom(QObject):
    """Filtr zdarzeń dla obszaru przewijania (1.3): Ctrl+kółko = powiększenie (wywołuje on_zoom(krok, punkt)),
    wciśnięty środkowy przycisk myszy = przesuwanie widoku, podwójne kliknięcie = dopasuj do okna (on_reset).
    image=True (obrazy): samo kółko też powiększa, a przesuwać można też lewym przyciskiem."""

    def __init__(self, area, on_zoom, on_reset=None, on_wheel=None, image=False):
        super().__init__(area)
        self.area, self.on_zoom, self.on_reset, self.on_wheel = area, on_zoom, on_reset, on_wheel
        self.image = image
        self._drag = None
        self._acc = 0
        area.viewport().installEventFilter(self)

    def eventFilter(self, obj, e):
        t = e.type()
        if t == QEvent.Wheel:
            if e.modifiers() & Qt.ControlModifier or self.image:
                self._acc += e.angleDelta().y()
                while abs(self._acc) >= 120:
                    step = 1 if self._acc > 0 else -1
                    self._acc -= 120 * step
                    self.on_zoom(step, e.position().toPoint())
                return True
            if self.on_wheel is not None and self.on_wheel(e):
                return True
        elif t == QEvent.MouseButtonPress and (e.button() == Qt.MiddleButton
                                               or self.image and e.button() == Qt.LeftButton):
            h, v = self.area.horizontalScrollBar(), self.area.verticalScrollBar()
            self._drag = (e.position().toPoint(), h.value(), v.value())
            obj.setCursor(Qt.ClosedHandCursor)
            return True
        elif t == QEvent.MouseMove and self._drag is not None:
            p0, hx, vy = self._drag
            d = e.position().toPoint() - p0
            self.area.horizontalScrollBar().setValue(hx - d.x())
            self.area.verticalScrollBar().setValue(vy - d.y())
            return True
        elif t == QEvent.MouseButtonRelease and e.button() in (Qt.MiddleButton, Qt.LeftButton) \
                and self._drag is not None:
            self._drag = None
            obj.unsetCursor()
            return True
        elif t == QEvent.MouseButtonDblClick and e.button() == Qt.LeftButton and self.on_reset:
            self.on_reset()
            return True
        return False


class ImageLabel(QScrollArea):
    """Obraz dopasowany do okna (bez powiększania małych obrazków). Od 1.3: Ctrl+kółko powiększa,
    środkowy przycisk przesuwa, podwójne kliknięcie wraca do dopasowania."""

    def __init__(self):
        super().__init__()
        self.lbl = QLabel()
        self.lbl.setAlignment(Qt.AlignCenter)
        self.setWidget(self.lbl)
        self.setAlignment(Qt.AlignCenter)
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.setMinimumSize(1, 1)
        self._pix = QPixmap()
        self.zoom = None                       # None = dopasuj do okna, inaczej skala 1.0 = 100%
        self.pz = PanZoom(self, self._zoom, self._reset, image=True)

    def set_pixmap(self, pix):
        self._pix = pix
        self.zoom = None
        self._fit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.zoom is None:
            self._fit()

    def _fit_scale(self):
        vw, vh = max(1, self.viewport().width()), max(1, self.viewport().height())
        w, h = max(1, self._pix.width()), max(1, self._pix.height())
        return min(1.0, vw / w, vh / h)

    def _reset(self):
        self.zoom = None
        self._fit()

    def _zoom(self, step, at):
        if self._pix.isNull():
            return
        old = self.zoom or self._fit_scale()
        new = max(0.05, min(32.0, old * (1.25 if step > 0 else 0.8)))
        h, v = self.horizontalScrollBar(), self.verticalScrollBar()
        fx = (h.value() + at.x()) / max(1.0, self._pix.width() * old)
        fy = (v.value() + at.y()) / max(1.0, self._pix.height() * old)
        self.zoom = new
        self._fit()
        h.setValue(int(fx * self._pix.width() * new - at.x()))
        v.setValue(int(fy * self._pix.height() * new - at.y()))

    def _fit(self):
        if self._pix.isNull():
            self.lbl.clear()
            self.lbl.resize(1, 1)
            return
        scale = self.zoom or self._fit_scale()
        dpr = self.devicePixelRatioF()
        w, h = max(1, int(self._pix.width() * scale)), max(1, int(self._pix.height() * scale))
        mode = Qt.FastTransformation if scale > 2 else Qt.SmoothTransformation   # piksele widać przy dużym zoomie
        pix = self._pix.scaled(int(w * dpr), int(h * dpr), Qt.IgnoreAspectRatio, mode)
        pix.setDevicePixelRatio(dpr)
        self.lbl.setPixmap(pix)
        self.lbl.resize(w, h)
        self.setWidgetResizable(self.zoom is None)


def current_path(panel):
    """Plik albo folder pod kursorem w panelu (to, co pokazuje podgląd)."""
    if panel is None or panel.in_network:
        return None
    if getattr(panel, "flat", False):
        return panel.flat_view.current_path() or panel.path
    view = panel.details
    cur = view.currentIndex()
    if cur.isValid() and panel.model.fileName(cur.siblingAtColumn(0)) != "..":
        return panel.model.filePath(cur.siblingAtColumn(0))
    sel = panel.selected_paths()
    return sel[0] if sel else panel.path


def fmt_ms(ms):
    s = int(ms // 1000)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class JumpSlider(QSlider):
    """Pasek długości filmu/utworu: kliknięcie przeskakuje od razu w to miejsce
    (a potem można dalej ciągnąć), zamiast przesuwać o krok."""

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.maximum() > self.minimum():
            opt = QStyleOptionSlider()
            self.initStyleOption(opt)
            handle = self.style().subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderHandle, self)
            if not handle.contains(e.position().toPoint()):
                groove = self.style().subControlRect(QStyle.CC_Slider, opt, QStyle.SC_SliderGroove, self)
                x = int(e.position().x()) - groove.x() - handle.width() // 2
                span = max(1, groove.width() - handle.width())
                v = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), x, span, opt.upsideDown)
                self.setValue(v)
                self.sliderMoved.emit(v)
        super().mousePressEvent(e)


class MediaPage(QWidget):
    """Film albo dźwięk: obrazek (miniatura KDE) do czasu naciśnięcia Odtwórz, potem odtwarzacz."""

    def __init__(self):
        super().__init__()
        self.player = self.audio = self.video = None
        self.path = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.screen = QStackedWidget()
        self.poster = ImageLabel()
        self.screen.addWidget(self.poster)
        lay.addWidget(self.screen, 1)
        row = QHBoxLayout()
        self.btn_play = QToolButton()
        self.btn_play.setIcon(QIcon.fromTheme("media-playback-start"))
        self.btn_play.setText("▶")
        self.btn_play.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_play.setFocusPolicy(Qt.NoFocus)
        self.btn_play.clicked.connect(self.toggle)
        self.slider = JumpSlider(Qt.Horizontal)
        self.slider.setFocusPolicy(Qt.NoFocus)
        self.slider.sliderMoved.connect(lambda v: self.player and self.player.setPosition(v))
        self.time = QLabel("0:00 / 0:00")
        self.btn_mute = QToolButton()
        self.btn_mute.setIcon(QIcon.fromTheme("audio-volume-high"))
        self.btn_mute.setCheckable(True)
        self.btn_mute.setFocusPolicy(Qt.NoFocus)
        self.btn_mute.setToolTip("Wycisz")
        self.btn_mute.toggled.connect(lambda on: self.audio and self.audio.setMuted(on))
        self.btn_auto = QToolButton()
        self.btn_auto.setText("Auto")
        self.btn_auto.setIcon(QIcon.fromTheme("media-playlist-repeat"))
        self.btn_auto.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_auto.setCheckable(True)
        self.btn_auto.setFocusPolicy(Qt.NoFocus)
        self.btn_auto.toggled.connect(self._auto_toggled)
        for w in (self.btn_play, self.slider, self.time, self.btn_mute, self.btn_auto):
            row.addWidget(w, 1 if w is self.slider else 0)
        lay.addLayout(row)
        self.is_video = False

    # ---- autoodtwarzanie (1.3): osobno dla dźwięku i dla filmów, zapamiętane w configu
    @staticmethod
    def _config():
        from PySide6.QtWidgets import QApplication
        return next((w.config for w in QApplication.topLevelWidgets() if hasattr(w, "config")), None)

    def _auto_key(self):
        return "autoplay_video" if self.is_video else "autoplay_audio"

    def _auto_toggled(self, on):
        cfg = self._config()
        if cfg is not None and cfg.get(self._auto_key(), False) != on:
            cfg[self._auto_key()] = on
            cfg.save()
        kind = "filmy" if self.is_video else "pliki dźwiękowe"
        self.btn_auto.setToolTip(f"Autoodtwarzanie: {kind} startują same po wybraniu ({'włączone' if on else 'wyłączone'})")

    def _ensure_player(self):
        if self.player is not None:
            return True
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget
        except ImportError:
            return False
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setMuted(self.btn_mute.isChecked())
        self.player.setAudioOutput(self.audio)
        self.video = QVideoWidget()
        self.screen.addWidget(self.video)
        self.player.setVideoOutput(self.video)
        self.player.durationChanged.connect(lambda d: (self.slider.setRange(0, d), self._time()))
        self.player.positionChanged.connect(lambda p: (self.slider.blockSignals(True), self.slider.setValue(p),
                                                       self.slider.blockSignals(False), self._time()))
        self.player.playbackStateChanged.connect(self._state)
        return True

    def _time(self):
        if self.player:
            self.time.setText(f"{fmt_ms(self.player.position())} / {fmt_ms(self.player.duration())}")

    def _state(self, st):
        from PySide6.QtMultimedia import QMediaPlayer
        playing = st == QMediaPlayer.PlayingState
        self.btn_play.setIcon(QIcon.fromTheme("media-playback-pause" if playing else "media-playback-start"))
        self.btn_play.setText("Pauza" if playing else "Odtwórz")

    def load(self, path, is_video, poster):
        self.stop()
        self.path = path
        self.is_video = is_video
        self.poster.set_pixmap(poster)
        self.screen.setCurrentWidget(self.poster)
        self.slider.setValue(0)
        self.time.setText("0:00 / 0:00")
        self.btn_play.setText("Odtwórz")
        ok = self._ensure_player()
        self.btn_play.setEnabled(ok)
        if not ok:
            self.btn_play.setToolTip("Brak QtMultimedia (sudo pacman -S qt6-multimedia)")
        cfg = self._config()
        auto = bool(cfg.get(self._auto_key(), False)) if cfg is not None else False
        self.btn_auto.blockSignals(True)
        self.btn_auto.setChecked(auto)
        self.btn_auto.blockSignals(False)
        self._auto_toggled(auto)
        if ok and auto:
            QTimer.singleShot(150, lambda p=path: self.path == p and self.toggle())

    def toggle(self):
        if not self.path or not self._ensure_player():
            return
        from PySide6.QtMultimedia import QMediaPlayer
        if self.player.source() != QUrl.fromLocalFile(self.path):
            self.player.setSource(QUrl.fromLocalFile(self.path))
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            if self.is_video:
                self.screen.setCurrentWidget(self.video)
            self.player.play()

    def stop(self):
        if self.player is not None:
            self.player.stop()
            self.player.setSource(QUrl())


class _DjvuCanvas(QWidget):
    """Płótno podglądu DjVu (1.6): rysuje strony jedna pod drugą (tryb ciągły) albo jedną stronę (tryb „strona”).
    Strony, których ddjvu jeszcze nie wyrenderował, są białymi prostokątami w prawidłowym rozmiarze, więc przy
    przewijaniu nic nie skacze – obraz po prostu pojawia się na swoim miejscu."""

    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.rects = {}                        # nr strony -> QRect na płótnie
        self._scaled = {}                      # nr strony -> (szerokość w px ekranu, źródło, przeskalowany QPixmap)

    def paintEvent(self, e):
        from PySide6.QtGui import QColor, QPainter
        cache = self.owner.cache
        clip = e.rect()
        dpr = self.devicePixelRatioF()
        p = QPainter(self)
        keep = set()
        for n, r in self.rects.items():
            if not r.intersects(clip):
                continue
            src = cache.get(n)
            if src is None:
                p.fillRect(r, QColor("white"))
                p.setPen(QColor("gray"))
                p.drawText(r, Qt.AlignCenter, f"strona {n}…")
                continue
            keep.add(n)
            tw = max(1, int(r.width() * dpr))
            sc = self._scaled.get(n)
            if sc is None or sc[0] != tw or sc[1] is not src:
                pm = src.scaled(tw, max(1, int(r.height() * dpr)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                pm.setDevicePixelRatio(dpr)
                sc = self._scaled[n] = (tw, src, pm)
            p.drawPixmap(r.topLeft(), sc[2])
        p.end()
        if len(self._scaled) > 12:             # nie trzymamy w pamięci przeskalowanych stron spoza ekranu
            for n in [n for n in self._scaled if n not in keep][:len(self._scaled) - 12]:
                del self._scaled[n]


class DjvuPage(QWidget):
    """DjVu: strony renderowane w tle przez ddjvu (djvulibre). Okno nie zamarza – ddjvu działa w QProcess.

    Dwa tryby (1.6, wybór zapamiętany w configu jako djvu_view):
    - „ciągły” (domyślny): strony jedna pod drugą jak w PDF-ie, dopasowane do szerokości; kółko przewija płynnie,
      następna strona wjeżdża od dołu. Renderowane są tylko strony widoczne i sąsiednie (pamięć: CACHE stron).
    - „strona”: jedna strona dopasowana w całości do okna, każdy ząbek kółka = następna/poprzednia strona.
      Po powiększeniu (Ctrl+kółko) kółko przewija stronę, a na jej końcu przechodzi na kolejną (jak w 1.3).
    Rozmiary stron bierzemy z „djvused -e size”, więc układ jest znany, zanim strona się wyrenderuje."""

    DPI = 150
    GAP = 10
    CACHE = 16
    CFG_KEY = "djvu_view"                      # 1.8: PDF ma własny klucz (pdf_view)

    def __init__(self):
        super().__init__()
        import tempfile
        from collections import OrderedDict
        from PySide6.QtCore import QProcess
        from PySide6.QtWidgets import QButtonGroup
        self._tmp = tempfile.mkdtemp(prefix="rc-djvu-")
        self.path = None
        self.page = 1
        self.pages = 0
        self.sizes = []                        # [(szer, wys)] stron z djvused; puste = nieznane
        self.cache = OrderedDict()             # nr strony -> QPixmap z ddjvu
        self.failed = set()
        self.mode = "ciagly"
        self.zoom = 1.0                        # 1.0 = dopasowanie (ciągły: do szerokości, strona: cała strona)
        self._job = None
        self._acc = 0
        self._after_load = None                # „top”/„bottom” po przejściu na stronę w powiększonym trybie strony
        self._flip_block = 0.0
        self.proc = QProcess(self)
        self.proc.finished.connect(self._done)
        self.canvas = _DjvuCanvas(self)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.canvas)
        self.scroll.setWidgetResizable(False)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet("QScrollArea { background: palette(dark); }")
        self.scroll.verticalScrollBar().setSingleStep(40)       # ząbek kółka ≈ 120 px
        self.scroll.verticalScrollBar().valueChanged.connect(self._scrolled)
        self.scroll.viewport().installEventFilter(self)
        self.pz = PanZoom(self.scroll, self._zoom, self._reset, self._wheel)
        self.b_prev = QToolButton()
        self.b_prev.setIcon(QIcon.fromTheme("go-previous"))
        self.b_prev.setToolTip("Poprzednia strona")
        self.b_next = QToolButton()
        self.b_next.setIcon(QIcon.fromTheme("go-next"))
        self.b_next.setToolTip("Następna strona")
        self.b_cont = QToolButton()
        self.b_cont.setIcon(QIcon.fromTheme("view-pages-continuous"))
        self.b_cont.setText("Ciągły")
        self.b_cont.setToolTip("Przewijanie ciągłe: strony jedna pod drugą, jak w PDF-ie")
        self.b_single = QToolButton()
        self.b_single.setIcon(QIcon.fromTheme("view-pages-single"))
        self.b_single.setText("Strona")
        self.b_single.setToolTip("Strona po stronie: cała strona w oknie, kółko myszy przełącza strony")
        self.modes = QButtonGroup(self)
        self.modes.setExclusive(True)
        for b in (self.b_prev, self.b_next, self.b_cont, self.b_single):
            b.setFocusPolicy(Qt.NoFocus)
            b.setAutoRaise(True)
        for b in (self.b_cont, self.b_single):
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            self.modes.addButton(b)
        self.b_cont.setChecked(True)
        self.b_cont.clicked.connect(lambda: self.set_mode("ciagly"))
        self.b_single.clicked.connect(lambda: self.set_mode("strona"))
        self.b_prev.clicked.connect(lambda: self.go(self.page - 1))
        self.b_next.clicked.connect(lambda: self.go(self.page + 1))
        self.info = QLabel()
        nav = QHBoxLayout()
        nav.addStretch(1)
        nav.addWidget(self.b_prev)
        nav.addWidget(self.info)
        nav.addWidget(self.b_next)
        nav.addStretch(1)
        nav.addWidget(self.b_cont)
        nav.addWidget(self.b_single)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.scroll, 1)
        lay.addLayout(nav)

    @staticmethod
    def available():
        import shutil
        return bool(shutil.which("ddjvu"))

    # ---- wczytanie
    def load(self, path):
        """Zwraca liczbę stron (0 = nie da się pokazać)."""
        if not self.available():
            return 0
        self.clear()
        path = os.path.abspath(path)          # djvulibre nie zna „--”: nazwa nie może zaczynać się od „-”
        self.pages, self.sizes = self._probe(path)
        if len(self.sizes) != self.pages:
            self.sizes = []
        self.path = path
        self.page = 1
        self.zoom = 1.0
        cfg = MediaPage._config()
        mode = (cfg or {}).get(self.CFG_KEY, "ciagly")
        self._apply_mode(mode if mode in ("ciagly", "strona") else "ciagly")
        self._layout()
        self.scroll.verticalScrollBar().setValue(0)
        self.scroll.horizontalScrollBar().setValue(0)
        self._update_nav()
        self._pump()
        return max(1, self.pages)

    def _probe(self, path):
        """Liczba stron i ich rozmiary w pikselach przy DPI (pusta lista = nieznane)."""
        import re
        import shutil
        import subprocess
        pages, sizes = 0, []
        if shutil.which("djvused"):
            try:
                r = subprocess.run(["djvused", "-e", "n; size", path], capture_output=True, text=True, timeout=8)
                lines = r.stdout.split("\n")
                pages = int(lines[0].strip() or 0)
                for ln in lines[1:]:
                    m = re.search(r"width=(\d+)\s+height=(\d+)", ln)
                    if m:
                        sizes.append((int(m.group(1)), int(m.group(2))))
            except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
                return 0, []
        return pages, sizes

    def _busy(self):
        return self.proc.state() != self.proc.ProcessState.NotRunning

    def _render(self, n):
        """Zaczyna renderowanie strony n w tle; po końcu woła _done."""
        self._out = os.path.join(self._tmp, f"p{n}.ppm")
        self._job = (self.path, n)
        self.proc.start("ddjvu", ["-format=ppm", f"-page={n}", f"-scale={self.DPI}", self.path, self._out])

    def _want_sharper(self, n):
        return False

    def clear(self):
        if self.proc.state() != self.proc.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(1000)
        self.path = None
        self._job = None
        self.cache.clear()
        self.failed.clear()
        self.canvas._scaled.clear()
        self.canvas.rects = {}

    # ---- tryby
    def _continuous(self):
        """Tryb ciągły działa tylko, gdy znamy liczbę i rozmiary stron (djvused)."""
        return self.mode == "ciagly" and bool(self.sizes)

    def _apply_mode(self, mode):
        self.mode = mode
        for b, m in ((self.b_cont, "ciagly"), (self.b_single, "strona")):
            b.blockSignals(True)
            b.setChecked(m == mode)
            b.blockSignals(False)
        self.b_cont.setEnabled(bool(self.sizes) or not self.path)

    def set_mode(self, mode):
        if mode == self.mode:
            return
        cfg = MediaPage._config()
        if cfg is not None and cfg.get(self.CFG_KEY) != mode:
            cfg[self.CFG_KEY] = mode
            cfg.save()
        page = self.page
        self._apply_mode(mode)
        self.zoom = 1.0
        self._acc = 0
        self._layout()
        self.go(page, force=True)

    # ---- układ stron
    def _size(self, n):
        if self.sizes and 0 < n <= len(self.sizes):
            return self.sizes[n - 1]
        pix = self.cache.get(n)
        if pix is not None:
            return pix.width(), pix.height()
        return 1240, 1754                       # A4 przy 150 dpi, zanim poznamy prawdziwy rozmiar

    def _fits_page(self):
        """Tryb strony bez powiększenia: cała strona w oknie, kółko przełącza strony."""
        return not self._continuous() and self.zoom <= 1.0

    def _layout(self, anchor=None):
        from PySide6.QtCore import QRect
        vp = self.scroll.viewport()
        vw, vh, g = max(50, vp.width()), max(50, vp.height()), self.GAP
        rects = {}
        if self._continuous():
            # skala z typowej szerokości strony (mediana), żeby jedna rozkładówka nie pomniejszała całej książki;
            # szersze strony dopasowujemy osobno do szerokości okna
            widths = sorted(w for w, h in self.sizes)
            fit = (vw - 2 * g) * self.zoom
            s = max(0.01, fit / max(1, widths[len(widths) // 2]))
            scales = [min(s, fit / max(1, w)) for w, h in self.sizes]
            cw = max(vw, max(int(w * k) for (w, h), k in zip(self.sizes, scales)) + 2 * g)
            y = g
            for n, ((w, h), k) in enumerate(zip(self.sizes, scales), 1):
                pw, ph = max(1, int(w * k)), max(1, int(h * k))
                rects[n] = QRect((cw - pw) // 2, y, pw, ph)
                y += ph + g
            ch = max(vh, y)
            self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        else:
            w, h = self._size(self.page)
            s = max(0.01, min((vw - 2 * g) / max(1, w), (vh - 2 * g) / max(1, h)) * self.zoom)
            pw, ph = max(1, int(w * s)), max(1, int(h * s))
            cw, ch = max(vw, pw + 2 * g), max(vh, ph + 2 * g)
            rects[self.page] = QRect((cw - pw) // 2, (ch - ph) // 2, pw, ph)
            pol = Qt.ScrollBarAlwaysOff if self.zoom <= 1.0 else Qt.ScrollBarAsNeeded
            self.scroll.setVerticalScrollBarPolicy(pol)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded if self.zoom > 1.0 else Qt.ScrollBarAlwaysOff)
        self.canvas.rects = rects
        self.canvas.resize(cw, ch)
        self.canvas.update()
        if anchor is not None:
            self._restore(anchor)

    def _anchor(self, at_y=None):
        """Zapamiętuje, który punkt której strony jest w danym miejscu okna (do odtworzenia po zmianie układu)."""
        bar = self.scroll.verticalScrollBar()
        hb = self.scroll.horizontalScrollBar()
        vh = self.scroll.viewport().height()
        y_view = vh // 3 if at_y is None else at_y
        y = bar.value() + y_view
        for n, r in self.canvas.rects.items():
            if y <= r.bottom() + self.GAP:
                cw = max(1, self.canvas.width())
                return n, (y - r.top()) / max(1, r.height()), y_view, (hb.value() + self.scroll.viewport().width() / 2) / cw
        return None

    def _restore(self, anchor):
        n, frac, y_view, xfrac = anchor
        r = self.canvas.rects.get(n)
        if r is None:
            return
        self.scroll.verticalScrollBar().setValue(int(r.top() + frac * r.height() - y_view))
        hb = self.scroll.horizontalScrollBar()
        hb.setValue(int(xfrac * self.canvas.width() - self.scroll.viewport().width() / 2))

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Resize and obj is self.scroll.viewport() and self.path:
            QTimer.singleShot(0, lambda a=self._anchor(): self._relayout(a))
        return False

    def _relayout(self, anchor):
        if self.path:
            self._layout(anchor if self._continuous() else None)
            self._pump()

    # ---- przewijanie i strony
    def _visible(self):
        bar = self.scroll.verticalScrollBar()
        top, bottom = bar.value(), bar.value() + self.scroll.viewport().height()
        return [n for n, r in self.canvas.rects.items() if r.bottom() >= top and r.top() <= bottom]

    def _scrolled(self, _v=None):
        if not self._continuous() or not self.canvas.rects:
            return
        a = self._anchor()
        if a and a[0] != self.page:
            self.page = a[0]
            self._update_nav()
        self._pump()

    def go(self, n, force=False):
        if not self.path or n < 1 or (self.pages and n > self.pages) or n in self.failed:
            return
        if n == self.page and not force:
            return
        self.page = n
        if self._continuous():
            r = self.canvas.rects.get(n)
            if r is not None:
                self.scroll.verticalScrollBar().setValue(r.top() - self.GAP)
        else:
            self._layout()
            bar = self.scroll.verticalScrollBar()
            where, self._after_load = self._after_load, None
            bar.setValue(bar.maximum() if where == "bottom" else bar.minimum())
        self._update_nav()
        self._pump()

    def _wheel(self, e):
        """Ciągły: zwykłe płynne przewijanie. Strona: każdy ząbek kółka = następna/poprzednia strona;
        po powiększeniu kółko przewija stronę, a na jej końcu przechodzi na kolejną."""
        import time
        if self._continuous():
            return False
        dy = e.angleDelta().y()
        if dy == 0:
            return False
        if self._fits_page():
            self._acc += dy
            while abs(self._acc) >= 120:
                step = -1 if self._acc > 0 else 1
                self._acc += 120 * step
                self.go(self.page + step)
            return True
        bar = self.scroll.verticalScrollBar()
        if time.monotonic() < self._flip_block:
            return True
        if dy < 0 and bar.value() >= bar.maximum() and (not self.pages or self.page < self.pages):
            self._after_load = "top"
            self._flip_block = time.monotonic() + 0.35
            self.go(self.page + 1)
            return True
        if dy > 0 and bar.value() <= bar.minimum() and self.page > 1:
            self._after_load = "bottom"
            self._flip_block = time.monotonic() + 0.35
            self.go(self.page - 1)
            return True
        return False

    def _zoom(self, step, at):
        a = self._anchor(at.y()) if self._continuous() else None
        self.zoom = max(0.2, min(8.0, self.zoom * (1.25 if step > 0 else 0.8)))
        if abs(self.zoom - 1.0) < 0.05:
            self.zoom = 1.0
        self._layout(a)
        self._pump()

    def _reset(self):
        a = self._anchor() if self._continuous() else None
        self.zoom = 1.0
        self._layout(a)
        self._pump()

    def _update_nav(self):
        total = self.pages or "?"
        self.info.setText(f"strona {self.page} z {total}")
        self.b_prev.setEnabled(self.page > 1)
        self.b_next.setEnabled(not self.pages or self.page < self.pages)

    # ---- renderowanie w tle (jedna strona naraz, najpierw widoczne)
    def _wanted(self):
        if self._continuous():
            vis = self._visible() or [self.page]
            want = list(vis) + [max(vis) + 1, min(vis) - 1, max(vis) + 2]
        else:
            want = [self.page, self.page + 1, self.page - 1]
        last = self.pages or self.page + 1
        out = []
        for n in want:
            if 1 <= n <= last and n not in out:
                out.append(n)
        return out

    def _pump(self):
        if not self.path or self._busy():
            return
        for n in self._wanted():
            if n in self.cache and not self._want_sharper(n):
                self.cache.move_to_end(n)
            elif n not in self.failed:
                self._render(n)
                return

    def _done(self, code=0, status=None):
        job, self._job = self._job, None
        if job is None or job[0] != self.path:
            self._pump()
            return
        n = job[1]
        pix = QPixmap(self._out)
        try:
            os.remove(self._out)
        except OSError:
            pass
        self._finish(n, pix)

    def _finish(self, n, pix):
        if pix.isNull():
            self.failed.add(n)
            if not self.pages and n > 1:          # nieznana liczba stron (brak djvused): to był koniec
                self.pages = n - 1
                if self.page > self.pages:
                    self.go(self.pages)
            self._update_nav()
            self._pump()
            return
        self.cache[n] = pix
        while len(self.cache) > self.CACHE:
            old = next(iter(self.cache))
            if old in self._wanted():
                self.cache.move_to_end(old)
                if len(self.cache) <= len(self._wanted()):
                    break
                continue
            del self.cache[old]
        w, h = self._size(n)
        if self.sizes and abs(pix.width() / max(1, pix.height()) - w / max(1, h)) > 0.02:
            # strona obrócona albo djvused podał inny kształt – poprawiamy układ, żeby nic się nie rozjechało
            a = self._anchor() if self._continuous() else None
            self.sizes[n - 1] = (round(h * pix.width() / max(1, pix.height())), h)
            self._layout(a)
        elif not self.sizes and n == self.page:
            self._layout()
        self.canvas.update()
        self._pump()


class PdfPage(DjvuPage):
    """PDF (od 1.8 jak DjVu): tryb ciągły (strony jedna pod drugą) i tryb strony (cała strona w oknie,
    ząbek kółka = następna strona), Ctrl+kółko powiększa, środkowy przycisk przesuwa. Wybór trybu zapamiętany
    w configu jako pdf_view. Strony renderuje QtPdf (pakiet pyside6 / qt6-webengine), a bez niego pdftoppm
    (poppler) w tle; rozmiary stron z QPdfDocument albo „pdfinfo”. Strony są renderowane w rozdzielczości
    ekranu, więc przy powiększeniu tekst zostaje ostry (do MAXW pikseli szerokości)."""

    CFG_KEY = "pdf_view"
    MAXW = 4000

    def __init__(self):
        super().__init__()
        self.doc = None
        self._qt_busy = False
        try:
            from PySide6.QtPdf import QPdfDocument
            self.doc = QPdfDocument(self)
        except ImportError:
            pass

    def available(self):
        import shutil
        return self.doc is not None or bool(shutil.which("pdftoppm"))

    def _probe(self, path):
        import re
        import shutil
        import subprocess
        if self.doc is not None:
            self.doc.close()
            self.doc.load(path)
            n = self.doc.pageCount()
            sizes = []
            for i in range(n):
                ps = self.doc.pagePointSize(i)
                sizes.append((max(1, round(ps.width() * self.DPI / 72)), max(1, round(ps.height() * self.DPI / 72))))
            return n, sizes
        if not shutil.which("pdfinfo"):
            return 0, []
        try:
            r = subprocess.run(["pdfinfo", "-f", "1", "-l", "100000", path], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return 0, []
        pages, sizes = 0, []
        for ln in r.stdout.splitlines():
            m = re.match(r"Pages:\s+(\d+)", ln)
            if m:
                pages = int(m.group(1))
            m = re.match(r"Page\s+\d+\s+size:\s+([\d.]+)\s+x\s+([\d.]+)", ln)
            if m:
                sizes.append((max(1, round(float(m.group(1)) * self.DPI / 72)),
                              max(1, round(float(m.group(2)) * self.DPI / 72))))
        return pages, sizes

    def _need_w(self, n):
        r = self.canvas.rects.get(n)
        w = self._size(n)[0]
        if r is not None:
            w = max(w, int(r.width() * self.canvas.devicePixelRatioF()))
        return min(self.MAXW, w)

    def _want_sharper(self, n):
        pix = self.cache.get(n)
        return pix is not None and pix.width() < self._need_w(n) * 0.85 and pix.width() < self.MAXW * 0.85

    def _busy(self):
        return self._qt_busy or super()._busy()

    def _render(self, n):
        w = self._need_w(n)
        self._job = (self.path, n)
        if self.doc is not None:
            self._qt_busy = True
            QTimer.singleShot(0, lambda n=n, w=w, p=self.path: self._render_qt(n, w, p))
            return
        self._out = os.path.join(self._tmp, f"p{n}")
        self.proc.start("pdftoppm", ["-png", "-f", str(n), "-l", str(n), "-scale-to-x", str(w), "-scale-to-y", "-1",
                                     "-singlefile", self.path, self._out])

    def _render_qt(self, n, w, path):
        from PySide6.QtCore import QSize
        self._qt_busy = False
        job, self._job = self._job, None
        if path != self.path or job != (path, n):
            self._pump()
            return
        sw, sh = self._size(n)
        img = self.doc.render(n - 1, QSize(w, max(1, round(w * sh / max(1, sw)))))
        if not img.isNull():                   # przezroczyste tło PDF-a -> białe, jak na papierze
            from PySide6.QtGui import QImage, QPainter
            bg = QImage(img.size(), QImage.Format_RGB32)
            bg.fill(Qt.white)
            qp = QPainter(bg)
            qp.drawImage(0, 0, img)
            qp.end()
            img = bg
        self._finish(n, QPixmap.fromImage(img))

    def _done(self, code=0, status=None):
        if self.doc is None and self._job is not None:
            self._out_png = self._out + ".png"
            job, self._job = self._job, None
            if job[0] != self.path:
                self._pump()
                return
            pix = QPixmap(self._out_png)
            try:
                os.remove(self._out_png)
            except OSError:
                pass
            self._finish(job[1], pix)
            return
        super()._done(code, status)

    def clear(self):
        self._qt_busy = False
        super().clear()
        if self.doc is not None:
            self.doc.close()


class C64Page(QWidget):
    """Podgląd plików C64 w kolorach C64 (1.3). Przycisk przełącza zestaw znaków jak Shift+C=."""
    FONTS = ("C64 Pro Mono", "C64 Pro", "C64 Elite Mono", "Commodore 64 Pixelized", "Commodore 64")

    def __init__(self):
        super().__init__()
        from PySide6.QtGui import QFont
        self.path = None
        self.head = QLabel()
        self.head.setStyleSheet("color: gray;")
        self.head.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.lower = QToolButton()
        self.lower.setText("abc/ABC")
        self.lower.setCheckable(True)
        self.lower.setToolTip("Zestaw znaków: duże litery i grafika albo małe i duże litery (jak Shift+C= na C64)")
        self.lower.setFocusPolicy(Qt.NoFocus)
        self.lower.toggled.connect(lambda _=None: self.load(self.path))
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setFocusPolicy(Qt.NoFocus)
        fams = set(QFontDatabase.families())
        fam = next((f for f in self.FONTS if f in fams), None)
        font = QFont(fam) if fam else QFontDatabase.systemFont(QFontDatabase.FixedFont)
        if fam:
            font.setPointSize(11)
        self.text.setFont(font)
        self.text.setStyleSheet("QPlainTextEdit { background: #40318d; color: #a59ff0; "
                                "border: 12px solid #7869c4; padding: 4px; }")
        top = QHBoxLayout()
        top.addWidget(self.head, 1)
        top.addWidget(self.lower)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.text, 1)

    def load(self, path):
        """Zwraca opis albo None, gdy pliku nie da się pokazać jako pliku C64."""
        from . import c64
        self.path = path
        if not path:
            return None
        try:
            res = c64.describe(path, self.lower.isChecked())
        except (OSError, ValueError, IndexError, struct.error) as e:
            res = (f"Nie udało się odczytać: {e}", "")
        if res is None:
            return None
        desc, text = res
        self.head.setText(desc)
        self.text.setPlainText(text)
        return desc


class AnimPage(QWidget):
    """Animacja IFF ANIM z Amigi (1.3): odtwarzanie w pętli, przycisk Pauza, zoom jak w obrazach."""

    def __init__(self):
        super().__init__()
        self.image = ImageLabel()
        self.btn = QToolButton()
        self.btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn.setFocusPolicy(Qt.NoFocus)
        self.btn.clicked.connect(self.toggle)
        self.info = QLabel()
        self.info.setStyleSheet("color: gray;")
        row = QHBoxLayout()
        row.addWidget(self.btn)
        row.addWidget(self.info, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.image, 1)
        lay.addLayout(row)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self._next)
        self.anim = None
        self._gen = None
        self._n = 0

    def load(self, data):
        from .retroimg import Anim
        self.stop()
        self.anim = Anim(data)
        self._gen = self.anim.frames()
        self._n = 0
        self.image.zoom = None
        self._next(first=True)
        self.play()
        return len(self.anim)

    def _next(self, first=False):
        from .retroimg import IffError
        try:
            img, jiffies = next(self._gen)
        except StopIteration:
            self._gen = self.anim.frames()          # w pętli
            self._n = 0
            img, jiffies = next(self._gen)
        except (IffError, IndexError, struct.error) as e:
            self.stop()
            self.info.setText(f"Zatrzymano: {e}")
            return
        self._n += 1
        zoom = self.image.zoom
        self.image._pix = QPixmap.fromImage(img)
        self.image._fit()
        self.image.zoom = zoom
        self.info.setText(f"klatka {self._n} z {len(self.anim)}")
        if self.playing:
            self.timer.start(int(jiffies * 1000 / 60))

    def play(self):
        self.playing = True
        self.btn.setIcon(QIcon.fromTheme("media-playback-pause"))
        self.btn.setText("Pauza")
        self.timer.start(100)

    def stop(self):
        self.playing = False
        self.timer.stop()
        self.btn.setIcon(QIcon.fromTheme("media-playback-start"))
        self.btn.setText("Odtwórz")

    def toggle(self):
        self.stop() if self.playing else self.play()


class Model3dPage(QWidget):
    """Obiekty 3D (1.3): opis z nagłówka, obrazek z F3D (jeśli jest) i przycisk przeglądarki 3D."""

    def __init__(self):
        super().__init__()
        from PySide6.QtCore import QProcess
        self.path = None
        self.png = None
        self.queue = []
        self.proc = QProcess(self)
        self.proc.finished.connect(self._rendered)
        self.proc.errorOccurred.connect(lambda e: e == QProcess.FailedToStart and self._rendered())
        self.image = ImageLabel()
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.btn = QPushButton(QIcon.fromTheme("view-3d", QIcon.fromTheme("applications-graphics")),
                               "Otwórz w przeglądarce 3D")
        self.btn.setFocusPolicy(Qt.NoFocus)
        self.btn.clicked.connect(self.open_viewer)
        row = QHBoxLayout()
        row.addWidget(self.text, 1)
        row.addWidget(self.btn, 0, Qt.AlignTop)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.image, 1)
        lay.addLayout(row)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.stop)

    @staticmethod
    def _config():
        return MediaPage._config() or {}

    def load(self, path):
        from . import model3d
        self.stop()
        self.path = path
        info = model3d.describe(path)
        name = model3d.viewer_name(self._config())
        self.btn.setEnabled(bool(name))
        self.btn.setToolTip(f"Otwiera plik w: {name}" if name else
                            "Nie znaleziono przeglądarki 3D – ustaw ją w Opcjach → Emulatory i 3D")
        lines = [f"<b>{k}:</b> {v}" for k, v in info.items() if v not in ("", None)]
        self.image.set_pixmap(QPixmap())
        cmd = model3d.render_commands(path)
        self.queue = []
        if cmd is None:
            lines.append("<span style='color:gray'>Obrazek podglądu robi F3D albo Exhibit (flatpak): "
                         "sudo pacman -S f3d albo flatpak install flathub io.github.nokse22.Exhibit</span>")
        else:
            self.queue, self.png = cmd
            if os.path.exists(self.png):
                self.image.set_pixmap(QPixmap(self.png))
                self.queue = []
            else:
                lines.append("<span style='color:gray'>Renderuję podgląd…</span>")
                self._next()
        self.text.setText("<br>".join(lines))
        return info.get("Format", "Obiekt 3D")

    def _next(self):
        args = self.queue.pop(0)
        self.proc.start(args[0], args[1:])
        self.timer.start(30000)

    def _rendered(self, *_):
        self.timer.stop()
        if self.queue and not (self.png and os.path.exists(self.png)):
            self._next()                       # ten sposób nie zadziałał – następny
            return
        if self.png and os.path.exists(self.png):
            pix = QPixmap(self.png)
            if not pix.isNull():
                self.image.set_pixmap(pix)
        else:
            err = bytes(self.proc.readAllStandardError()).decode("utf-8", "replace").strip().splitlines()
            self.image.set_pixmap(QPixmap())
            self.text.setText(self.text.text().replace("Renderuję podgląd…", "Nie udało się zrobić obrazka (F3D / Exhibit)"
                                                       + (f" ({err[-1][:120]})" if err else "")))
            return
        self.text.setText(self.text.text().replace("<br><span style='color:gray'>Renderuję podgląd…</span>", ""))

    def stop(self):
        from PySide6.QtCore import QProcess
        self.timer.stop()
        self.queue = []
        if self.proc.state() != QProcess.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(1000)

    def open_viewer(self):
        from PySide6.QtCore import QProcess
        from . import model3d
        if not self.path:
            return
        cmd = model3d.open_command(self._config(), self.path)
        if not cmd or not QProcess.startDetached(cmd[0], cmd[1:], str(Path(self.path).parent)):
            from .openwith import open_default
            open_default(self.path, self)


class PreviewPane(QWidget):
    """Zawartość podglądu: używa jej okno F3 i widok „Podgląd” w panelu."""

    def __init__(self, parent=None, close_button=False):
        super().__init__(parent)
        self.path = None
        self.stack = QStackedWidget()
        self.image = ImageLabel()
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.text.setFocusPolicy(Qt.NoFocus)
        self.info_icon = QLabel()
        self.info_icon.setAlignment(Qt.AlignCenter)
        self.info = QLabel()
        self.info.setAlignment(Qt.AlignCenter)
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        info_page = QWidget()
        il = QVBoxLayout(info_page)
        il.addStretch(1)
        il.addWidget(self.info_icon)
        il.addWidget(self.info)
        il.addStretch(1)
        self.media = MediaPage()
        self.pdf = None                       # tworzony przy pierwszym PDF-ie
        self.djvu = None                      # tworzony przy pierwszym DjVu
        self.c64 = None                       # tworzony przy pierwszym pliku C64 (1.3)
        self.anim = None                      # animacje IFF ANIM (1.3)
        self.retro_audio = None               # SID i moduły (1.3)
        self.model3d = None                   # obiekty 3D (1.3)
        self.hex = None                       # podgląd hex (1.4)
        self.hex_mode = False                 # przycisk „Hex”: każdy plik pokazuj szesnastkowo
        self.plugin_page = None               # 1.5: podgląd z wtyczki
        for w in (self.image, self.text, info_page, self.media):
            self.stack.addWidget(w)
        self.info_page = info_page

        self.status = QLabel()
        self.status.setStyleSheet("color: gray;")
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        b_open = QPushButton(QIcon.fromTheme("document-open"), "Otwórz")
        b_open.clicked.connect(self._open)
        b_prop = QPushButton(QIcon.fromTheme("document-properties"), "Właściwości")
        b_prop.clicked.connect(self._props)
        self.b_hex = QPushButton(QIcon.fromTheme("application-octet-stream", QIcon.fromTheme("text-x-hex")), "Hex")
        self.b_hex.setCheckable(True)
        self.b_hex.setToolTip("Pokaż plik szesnastkowo (bajty). Działa dla wszystkich plików, aż wyłączysz.")
        self.b_hex.toggled.connect(self._hex_toggled)
        self.b_hexedit = QPushButton(QIcon.fromTheme("document-edit"), "Edytuj hex")
        self.b_hexedit.setToolTip("Otwórz plik w edytorze hex (Ctrl+Shift+F4)")
        self.b_hexedit.clicked.connect(self._hex_edit)
        self.b_hexedit.hide()
        self.b_slides = QPushButton(QIcon.fromTheme("view-presentation"), "Pokaz slajdów")
        self.b_slides.setToolTip("Obrazki z tego folderu na pełnym ekranie (Ctrl+Alt+I). PPM na obrazku: tapeta.")
        self.b_slides.clicked.connect(self._slideshow)
        self.b_slides.hide()
        self.stack.currentChanged.connect(lambda _i: self.b_slides.setVisible(self.stack.currentWidget() is self.image))
        self.image.setContextMenuPolicy(Qt.CustomContextMenu)
        self.image.customContextMenuRequested.connect(self._image_menu)
        self.buttons = [self.b_slides, self.b_hex, self.b_hexedit, b_open, b_prop]
        if close_button:
            self.b_close = QPushButton(QIcon.fromTheme("window-close"), "Zamknij")
            self.buttons.append(self.b_close)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        for b in self.buttons:
            b.setFocusPolicy(Qt.NoFocus)
            bottom.addWidget(b)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.stack, 1)
        lay.addLayout(bottom)

    # ------------------------------------------------------------ zawartość
    def show_message(self, html, icon="document-preview"):
        self.media.stop()
        self._stop_extra()
        self.path = None
        self.status.setText("")
        self._show_info(QIcon.fromTheme(icon), html, 96)

    def _stop_extra(self):
        if self.hex is not None:
            self.hex.clear()
        self.b_hexedit.hide()
        if self.anim is not None:
            self.anim.stop()
        if self.retro_audio is not None:
            self.retro_audio.stop()
        if self.model3d is not None:
            self.model3d.stop()

    def show_path(self, path, force=False):
        self._show_path(path, force)
        self.b_slides.setVisible(self.stack.currentWidget() is self.image and bool(self.path))

    def _show_path(self, path, force=False):
        if not path or (path == self.path and not force):
            return
        self.media.stop()
        self._stop_extra()
        self.path = path
        p = Path(path)
        try:
            st = p.stat()
        except OSError as e:
            self._show_info(QIcon.fromTheme("dialog-error"), f"Nie można odczytać:\n{e}")
            self.status.setText(path)
            return
        when = QDateTime.fromSecsSinceEpoch(int(st.st_mtime)).toString("dd.MM.yyyy HH:mm")
        if p.is_dir():
            self._show_dir(p)
            self.status.setText(f"Folder · {when}")
            return
        from . import archive
        if archive.inside(path):                       # plik w archiwum: podgląd po wypakowaniu
            if st.st_size > ARCHIVE_PREVIEW_LIMIT:
                self._show_info(QIcon.fromTheme("package-x-generic"),
                                f"{p.name}\n{human_size(st.st_size)} w archiwum.\n"
                                "Skopiuj plik do zwykłego folderu, żeby go obejrzeć.")
                self.status.setText(f"W archiwum · {human_size(st.st_size)} · {when}")
                return
            real = archive.materialize(self.window(), [path])
            if not real:
                self._show_info(QIcon.fromTheme("package-x-generic"), f"{p.name}\nNie wypakowano pliku.")
                return
            path, p = real[0], Path(real[0])
        mt = _MIMES.mimeTypeForFile(path)
        self.status.setText(f"{mt.comment() or mt.name()} · {human_size(st.st_size)} · {when}")
        self.real_path = path
        if self.hex_mode:
            self._show_hex(path)
            return
        if self._show_plugin(path):                    # 1.5: wtyczka z własnym podglądem ma pierwszeństwo
            return
        if self.djvu is not None:
            self.djvu.clear()
        if "djvu" in mt.name() or p.suffix.lower() in (".djvu", ".djv"):
            if DjvuPage.available():
                if self.djvu is None:
                    self.djvu = DjvuPage()
                    self.stack.addWidget(self.djvu)
                n = self.djvu.load(path)
                if n:
                    self.stack.setCurrentWidget(self.djvu)
                    if self.djvu.pages:
                        self.status.setText(self.status.text() + f" · stron: {n}")
                    return
            else:
                self._show_info(QIcon.fromTheme("image-vnd.djvu", QIcon.fromTheme("x-office-document")),
                                f"<b>{p.name}</b><br>Do podglądu DjVu potrzebny jest program ddjvu."
                                "<br><span style='color:gray'>sudo pacman -S djvulibre</span>")
                return
        # --- 1.4: ikony Amigi .info i dźwięki IFF 8SVX
        if p.suffix.lower() == ".info" and self._show_amiga_icon(path, p):
            return
        from . import retroaudio
        if st.st_size <= IMAGE_LIMIT and retroaudio.is_8svx(path):
            try:
                wav, desc = retroaudio.to_wav(path)
            except (ValueError, OSError, struct.error) as e:
                self._show_info(QIcon.fromTheme("audio-x-generic"), f"<b>{p.name}</b><br>Nie udało się odczytać 8SVX: {e}")
                return
            self.media.load(wav, False, QIcon.fromTheme("audio-x-generic").pixmap(QSize(128, 128)))
            self.stack.setCurrentWidget(self.media)
            self.status.setText(desc + " · " + self.status.text())
            return
        # --- 1.3: muzyka C64/Amigi, grafika i animacje IFF, TGA
        from .retroaudio import AUDIO_EXT, RetroAudioPage
        if p.suffix.lower() in AUDIO_EXT or p.name.lower().startswith("mod."):
            if self.retro_audio is None:
                self.retro_audio = RetroAudioPage()
                self.stack.addWidget(self.retro_audio)
            auto = bool((MediaPage._config() or {}).get("autoplay_audio", False))
            desc = self.retro_audio.load(path, auto)
            if desc:
                self.stack.setCurrentWidget(self.retro_audio)
                self.status.setText(desc + " · " + self.status.text())
                return
        from . import retroimg
        kind = retroimg.sniff(path) if st.st_size <= IMAGE_LIMIT else None
        if kind:
            try:
                with open(path, "rb") as f:
                    data = f.read()
                if kind == "anim":
                    if self.anim is None:
                        self.anim = AnimPage()
                        self.stack.addWidget(self.anim)
                    n = self.anim.load(data)
                    self.stack.setCurrentWidget(self.anim)
                    self.status.setText(f"Animacja IFF ANIM · {retroimg.describe(self.anim.anim.first)} · "
                                        f"klatek: {n} · " + self.status.text())
                    return
                img = retroimg.load_ilbm(data)
                self.image.set_pixmap(QPixmap.fromImage(retroimg.to_qimage(img)))
                self.stack.setCurrentWidget(self.image)
                self.status.setText(f"Obraz IFF ILBM (Amiga) · {retroimg.describe(img)} · " + self.status.text())
                return
            except (retroimg.IffError, IndexError, struct.error, OSError) as e:
                self._show_info(QIcon.fromTheme("image-x-generic"), f"<b>{p.name}</b><br>Nie udało się odczytać: {e}")
                return
        if p.suffix.lower() in (".tga", ".icb", ".vda", ".vst") and not QImageReader(path).canRead():
            try:
                with open(path, "rb") as f:
                    q = retroimg.load_tga(f.read())
                self.image.set_pixmap(QPixmap.fromImage(q))
                self.stack.setCurrentWidget(self.image)
                self.status.setText(self.status.text() + f" · {q.width()}×{q.height()} px")
                return
            except (retroimg.IffError, IndexError, struct.error, OSError):
                pass
        from . import model3d
        if model3d.is_model(path):
            if self.model3d is None:
                self.model3d = Model3dPage()
                self.stack.addWidget(self.model3d)
            desc = self.model3d.load(path)
            self.stack.setCurrentWidget(self.model3d)
            self.status.setText(desc + " · " + self.status.text())
            return
        from .c64 import C64_EXT
        if p.suffix.lower() in C64_EXT:
            if self.c64 is None:
                self.c64 = C64Page()
                self.stack.addWidget(self.c64)
            if self.c64.load(path):
                self.stack.setCurrentWidget(self.c64)
                return
        r = QImageReader(path)
        r.setAutoTransform(True)
        if mt.name().startswith("image/") and r.canRead() and st.st_size <= IMAGE_LIMIT:
            img = r.read()
            if not img.isNull():
                self.image.set_pixmap(QPixmap.fromImage(img))
                self.stack.setCurrentWidget(self.image)
                self.status.setText(self.status.text() + f" · {img.width()}×{img.height()} px")
                return
        if mt.name() == "application/pdf" or mt.inherits("application/pdf"):
            if self.pdf is None:
                self.pdf = PdfPage()
                self.stack.addWidget(self.pdf)
            n = self.pdf.load(path)
            if n:
                self.stack.setCurrentWidget(self.pdf)
                self.status.setText(self.status.text() + f" · stron: {self.pdf.pages or '?'}")
                return
        from .filepanel import load_thumbnail
        thumb = load_thumbnail(path, 0)          # 0 = tylko gotowe miniatury z pamięci KDE
        icon = QIcon(QPixmap.fromImage(thumb)) if not thumb.isNull() else \
            QIcon.fromTheme(mt.iconName(), QIcon.fromTheme(mt.genericIconName(), QIcon.fromTheme("text-x-generic")))
        if mt.name().startswith(("video/", "audio/")):
            poster = QPixmap.fromImage(thumb) if not thumb.isNull() else icon.pixmap(QSize(128, 128))
            self.media.load(path, mt.name().startswith("video/"), poster)
            self.stack.setCurrentWidget(self.media)
            return
        if is_text(path, mt):
            try:
                with open(path, "rb") as f:
                    data = f.read(TEXT_LIMIT)
                text = decode_text(data, path)
                if st.st_size > TEXT_LIMIT:
                    text += f"\n\n… (pokazano pierwsze {human_size(TEXT_LIMIT)})"
                self.text.setPlainText(text)
                self.stack.setCurrentWidget(self.text)
                return
            except OSError:
                pass
        if thumb.isNull() and st.st_size > 0:            # 1.4: nieznany plik binarny – bajty szesnastkowo
            self._show_hex(path)
            return
        self._show_info(icon, f"<b>{p.name}</b><br>{mt.comment() or mt.name()}<br>{human_size(st.st_size)}"
                              "<br><br><span style='color:gray'>Brak podglądu dla tego rodzaju pliku – "
                              "„Otwórz” uruchomi domyślny program, „Hex” pokaże bajty.</span>",
                        256 if not thumb.isNull() else 128)

    def _show_amiga_icon(self, path, p):
        """1.4: ikona Workbencha – obrazek zwykły i zaznaczony (×2, piksele jak na Amidze) + opis."""
        from PySide6.QtGui import QImage, QPainter
        from . import retroimg
        try:
            with open(path, "rb") as f:
                ic = retroimg.load_icon(f.read(1024 * 1024))
        except (OSError, retroimg.IffError, struct.error, IndexError):
            return False
        if not ic.images:
            return False
        scale = 3 if max(i.width() for i in ic.images) <= 64 else 2 if max(i.width() for i in ic.images) <= 128 else 1
        gap = 24
        w = sum(i.width() * scale for i in ic.images) + gap * (len(ic.images) - 1)
        h = max(i.height() * scale for i in ic.images)
        canvas = QImage(w, h, QImage.Format_ARGB32)
        canvas.fill(0)
        qp = QPainter(canvas)
        x = 0
        for i in ic.images:
            qp.drawImage(x, 0, i.scaled(i.width() * scale, i.height() * scale, Qt.IgnoreAspectRatio,
                                        Qt.FastTransformation))
            x += i.width() * scale + gap
        qp.end()
        lines = [f"<b>{p.name}</b>", f"Ikona Amigi: {ic.kind or '—'} · {ic.style}"]
        if len(ic.images) > 1:
            lines.append("<span style='color:gray'>po lewej zwykła, po prawej zaznaczona</span>")
        if ic.default_tool:
            lines.append(f"Domyślne narzędzie: <code>{ic.default_tool}</code>")
        if ic.stack:
            lines.append(f"Stos: {ic.stack} B")
        if ic.tooltypes:
            import html
            lines.append("ToolTypes:<br><code>" + "<br>".join(html.escape(t) for t in ic.tooltypes[:30]) + "</code>")
        self.info_icon.setPixmap(QPixmap.fromImage(canvas))
        self.info.setText("<br>".join(lines))
        self.stack.setCurrentWidget(self.info_page)
        self.status.setText(f"Ikona Workbencha · {ic.images[0].width()}×{ic.images[0].height()} px · "
                            + self.status.text())
        return True

    def _show_plugin(self, path):
        from . import wtyczki
        if not any(e.get("previews") for e in wtyczki.LOADED.values()):
            return False
        res = wtyczki.run_preview(path)
        if res is None:
            return False
        pv, label = res
        if self.plugin_page is None:
            self.plugin_page = PluginPage()
            self.stack.addWidget(self.plugin_page)
        self.plugin_page.show_parts(pv, label)
        self.stack.setCurrentWidget(self.plugin_page)
        if pv.status:
            self.status.setText(pv.status + " · " + self.status.text())
        return True

    def _show_hex(self, path):
        from .hexview import HexPage
        if self.hex is None:
            self.hex = HexPage()
            self.stack.addWidget(self.hex)
        try:
            self.hex.load(path)
        except OSError as e:
            self._show_info(QIcon.fromTheme("dialog-error"), f"Nie można odczytać:\n{e}")
            return
        self.stack.setCurrentWidget(self.hex)
        self.b_hexedit.show()

    def _hex_toggled(self, on):
        self.hex_mode = on
        if self.path:
            self.show_path(self.path, force=True)

    def _hex_edit(self):
        if not self.path:
            return
        from . import archive
        from .hexview import open_editor
        off = self.hex.view.cursor if self.hex is not None and self.hex.view.data is not None else 0
        open_editor(self.window().parent() if isinstance(self.window(), QDialog) else self.window(),
                    self.path if not archive.inside(self.path) else getattr(self, "real_path", self.path),
                    offset=off)

    def _show_info(self, icon, html, size=128):
        self.info_icon.setPixmap(icon.pixmap(QSize(size, size)))
        self.info.setText(html)
        self.stack.setCurrentWidget(self.info_page)

    def _show_dir(self, p):
        try:
            names = sorted(os.listdir(p), key=str.casefold)
        except OSError as e:
            self._show_info(QIcon.fromTheme("folder"), f"<b>{p.name}</b><br>Brak dostępu: {e.strerror}")
            return
        dirs = sum(1 for n in names if (p / n).is_dir())
        listing = "\n".join(("📁 " if (p / n).is_dir() else "    ") + n for n in names[:500])
        if len(names) > 500:
            listing += f"\n… i jeszcze {len(names) - 500}"
        self.text.setPlainText(f"{p}\n{dirs} folderów, {len(names) - dirs} plików\n\n{listing}")
        self.stack.setCurrentWidget(self.text)

    def stop(self):
        self.media.stop()
        self._stop_extra()

    # ------------------------------------------------------------ przyciski
    def _open(self):
        if self.path:
            from .openwith import open_default
            open_default(self.path, self)

    def _main_win(self):
        w = self.window()
        return w.parent() if isinstance(w, QDialog) and w.parent() is not None else w

    def _slideshow(self):
        if self.path:
            from . import slideshow
            slideshow.start(self._main_win(), self.path)

    def _image_menu(self, pos):
        """1.8: PPM na obrazku w podglądzie – tapeta i pokaz slajdów."""
        if not self.path:
            return
        from PySide6.QtWidgets import QMenu
        from . import archive, wallpaper
        m = QMenu(self)
        wm = m.addMenu("Ustaw jako tapetę na")
        wallpaper.fill_menu(wm, self._main_win(), lambda p=self.path: p)
        if not archive.inside(self.path):
            m.addAction(QIcon.fromTheme("view-presentation"), "Pokaz slajdów (Ctrl+Alt+I)", self._slideshow)
        m.addSeparator()
        m.addAction(QIcon.fromTheme("zoom-fit-best"), "Dopasuj do okna", self.image._reset)
        m.exec(self.image.mapToGlobal(pos))

    def _props(self):
        if self.path:
            from .favorites import show_properties
            show_properties(self, self.path)


class PluginPage(QWidget):
    """Podgląd zbudowany przez wtyczkę (1.5): części (tekst, HTML, tabela, obraz) jedna pod drugą."""

    def __init__(self):
        super().__init__()
        self.title = QLabel()
        self.title.setStyleSheet("color: gray;")
        self.split = None
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.addWidget(self.title)

    def show_parts(self, pv, label):
        from PySide6.QtWidgets import QSplitter, QTextBrowser, QTreeWidget, QTreeWidgetItem
        if self.split is not None:
            self.split.setParent(None)
            self.split.deleteLater()
        self.title.setText(f"Podgląd z wtyczki: {label}")
        self.split = QSplitter(Qt.Vertical)
        for kind, val in pv.parts or [("html", "<i>(wtyczka nic nie pokazała)</i>")]:
            if kind == "text":
                w = QPlainTextEdit(val)
                w.setReadOnly(True)
                w.setLineWrapMode(QPlainTextEdit.NoWrap)
                w.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
                w.setFocusPolicy(Qt.NoFocus)
            elif kind == "html":
                w = QTextBrowser()
                w.setHtml(val)
                w.setOpenExternalLinks(False)
                w.setFocusPolicy(Qt.NoFocus)
            elif kind == "table":
                heads, rows = val
                w = QTreeWidget()
                w.setRootIsDecorated(False)
                w.setHeaderLabels(heads)
                for r in rows:
                    w.addTopLevelItem(QTreeWidgetItem(r))
                for c in range(len(heads)):
                    w.resizeColumnToContents(c)
                w.setFocusPolicy(Qt.NoFocus)
            else:
                img, scale = val
                if scale is None and not img.isNull() and max(img.width(), img.height()) < 400:
                    scale = max(1, 640 // max(img.width(), img.height(), 1))
                if scale and scale != 1 and not img.isNull():
                    img = img.scaled(int(img.width() * scale), int(img.height() * scale),
                                     Qt.KeepAspectRatio, Qt.FastTransformation)
                w = ImageLabel()
                w.set_pixmap(QPixmap.fromImage(img))
            self.split.addWidget(w)
        self.lay.addWidget(self.split, 1)


class PreviewWindow(QDialog):
    def __init__(self, win):
        super().__init__(win, Qt.Window)
        self.win = win
        self.setWindowTitle("Podgląd")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.resize(640, 520)
        g = win.config.get("preview_geometry")
        if g:
            self.restoreGeometry(QByteArray.fromBase64(g.encode()))
        self.pane = PreviewPane(self, close_button=True)
        self.pane.b_close.clicked.connect(self.close)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(self.pane)
        QShortcut(QKeySequence("F3"), self, self.close)

        for panel in (win.left, win.right):
            panel.details.selectionModel().currentChanged.connect(self._schedule)
            panel.flat_view.selectionModel().currentChanged.connect(self._schedule)
            panel.path_changed.connect(self._schedule)
        self._timer = QTimer(self, singleShot=True, interval=80)   # przy szybkim przewijaniu nie czytamy każdego pliku
        self._timer.timeout.connect(self.update_preview)

    @property
    def path(self):
        return self.pane.path

    @path.setter
    def path(self, v):
        self.pane.path = v

    def _schedule(self, *_):
        if self.isVisible():
            self._timer.start()

    def current_path(self):
        return current_path(self.win.active)

    def update_preview(self):
        path = self.current_path()
        if not path or path == self.pane.path:
            return
        self.setWindowTitle(f"Podgląd – {Path(path).name or path}")
        self.pane.show_path(path)

    # ------------------------------------------------------------ okno
    def toggle(self):
        if self.isVisible():
            self.close()
            return
        self.pane.path = None
        self.show()
        self.update_preview()
        # klawiatura zostaje w panelu, żeby strzałkami zmieniać podglądany plik
        QTimer.singleShot(0, lambda: (self.win.activateWindow(), self.win.active.focus_view()))

    def closeEvent(self, e):
        self.pane.stop()
        self.win.config["preview_geometry"] = bytes(self.saveGeometry().toBase64()).decode()
        self.win.config.save()
        super().closeEvent(e)
        self.win.activateWindow()
        self.win.active.focus_view()
