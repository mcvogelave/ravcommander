"""Mini odtwarzacz muzyki w tle (wersja 1.7): moduły Amigi/PC (MOD, XM, S3M, IT, MED…), SID-y z C64
i zwykłe pliki dźwiękowe. Pasek z przyciskami pojawia się na dole okna, nad przyciskami funkcji.

Grają programy systemowe (jak w konwerterze MOD/SID → MP3):
  * moduły:  openmpt123 (pakiet libopenmpt), a gdy go nie ma – xmp,
  * SID-y:   sidplayfp (czas utworu z Opcji, bo SID-y grają w kółko),
  * reszta:  mpv albo ffplay (ffmpeg), które umieją też moduły, gdy brakuje tamtych.
Pauza zatrzymuje proces sygnałem SIGSTOP (SIGCONT wznawia) – działa z każdym z tych programów.

Na Garudzie: sudo pacman -S libopenmpt sidplayfp mpv
"""
import os
import random
import shutil
import signal
import time
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QMessageBox, QToolButton, QWidget, QFrame

MOD_EXT = {".mod", ".xm", ".s3m", ".it", ".mptm", ".669", ".med", ".mtm", ".okt", ".stm", ".far", ".ult", ".amf",
           ".dbm", ".digi", ".ams", ".dmf", ".psm", ".umx", ".j2b", ".mdl", ".ptm", ".mo3", ".symmod", ".ahx", ".hvl"}
SID_EXT = {".sid", ".psid", ".rsid"}
AUDIO_EXT = {".mp3", ".ogg", ".oga", ".opus", ".flac", ".wav", ".m4a", ".aac", ".wma", ".aiff", ".aif", ".ape",
             ".mka", ".8svx", ".iff"}
AMIGA_PREFIX = ("mod.", "med.", "okta.")       # Amiga: typ przed nazwą („mod.nazwa”)


def kind(path):
    """mod / sid / audio albo None."""
    name = Path(str(path)).name.lower()
    ext = Path(name).suffix
    if ext in SID_EXT:
        return "sid"
    if ext in MOD_EXT or name.startswith(AMIGA_PREFIX):
        return "mod"
    if ext in AUDIO_EXT:
        return "audio"
    return None


def is_music(path):
    return kind(path) is not None and not os.path.isdir(str(path))


def title_of(path):
    """Tytuł z nagłówka (MOD: pierwsze 20 bajtów, XM: 17–37, SID: nazwa i autor), inaczej nazwa pliku."""
    p = str(path)
    k = kind(p)
    try:
        with open(p, "rb") as f:
            head = f.read(0x60)
    except OSError:
        return Path(p).name
    t = ""
    if k == "sid" and head[:4] in (b"PSID", b"RSID"):
        name = head[0x16:0x36].split(b"\0")[0].decode("latin-1").strip()
        author = head[0x36:0x56].split(b"\0")[0].decode("latin-1").strip()
        t = f"{name} – {author}" if name and author else name
    elif k == "mod":
        if head.startswith(b"Extended Module: "):
            t = head[17:37].split(b"\0")[0].decode("latin-1").strip()
        elif Path(p).suffix.lower() in (".mod", "") or Path(p).name.lower().startswith("mod."):
            t = head[:20].split(b"\0")[0].decode("latin-1").strip()
    t = "".join(c for c in t if c.isprintable())
    return t if t and len(t) >= 2 else Path(p).name


def command(path, cfg=None):
    """Polecenie (lista) do zagrania pliku albo None, gdy brak programu."""
    k = kind(path)
    p = str(path)
    secs = int((cfg or {}).get("player_sid_seconds", 180) or 180)
    cands = []
    if k == "mod":
        cands += [["openmpt123", "--quiet", "--no-meters", p], ["xmp", "-q", p]]
    elif k == "sid":
        cands += [["sidplayfp", "-q", f"-t{secs // 60}:{secs % 60:02d}", p]]
    cands += [["mpv", "--no-video", "--really-quiet", "--no-terminal", p],
              ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", p]]
    for c in cands:
        if shutil.which(c[0]):
            return c
    return None


def missing_hint(path):
    k = kind(path)
    need = {"mod": "libopenmpt (openmpt123) albo mpv", "sid": "sidplayfp", "audio": "mpv albo ffmpeg"}.get(k, "mpv")
    return f"Brak programu do odtwarzania.\nZainstaluj: sudo pacman -S {need.split(' (')[0]}  ({need})"


def start_proc(proc, cmd):
    """1.8: odtwarzacz startuje we własnej grupie procesów (setsid), żeby Stop zabijał też procesy potomne
    (np. gdy mpv/openmpt123 to skrypt-nakładka albo odtwarzacz uruchamia dekoder). Wcześniej po Stop muzyka
    potrafiła grać dalej."""
    if shutil.which("setsid"):
        proc.start("setsid", list(cmd))
    else:
        proc.start(cmd[0], list(cmd[1:]))


def signal_group(proc, sig):
    """Wysyła sygnał do całej grupy procesu (z setsid pid == numer grupy), a gdy się nie da – do samego procesu."""
    pid = proc.processId() if proc is not None else 0
    if not pid:
        return False
    try:
        os.killpg(pid, sig)
        return True
    except OSError:
        try:
            os.kill(pid, sig)
            return True
        except OSError:
            return False


def kill_proc(proc, paused=False):
    if proc is None or proc.state() == QProcess.NotRunning:
        return
    if paused:
        signal_group(proc, signal.SIGCONT)        # zatrzymany proces nie odbierze SIGTERM
    signal_group(proc, signal.SIGKILL)
    proc.kill()
    proc.waitForFinished(500)


def stop_all(win):
    """1.8: zatrzymuje każdą muzykę programu: pasek w tle i odtwarzanie w podglądzie (F3 / panel Podgląd)."""
    b = bar(win, create=False)
    if b is not None:
        b.stop()
    from PySide6.QtWidgets import QApplication
    from .retroaudio import RetroAudioPage
    for w in QApplication.allWidgets():
        if isinstance(w, RetroAudioPage):
            w.stop()
    try:
        from .preview import MediaPage
        for w in QApplication.allWidgets():
            if isinstance(w, MediaPage):
                w.stop()
    except ImportError:
        pass


def collect(paths):
    """Pliki do zagrania: zaznaczone pliki muzyczne, a z folderów – ich muzyka (bez podfolderów), po nazwie."""
    out = []
    for p in map(str, paths):
        if os.path.isdir(p):
            try:
                names = sorted(os.listdir(p), key=str.casefold)
            except OSError:
                continue
            out += [os.path.join(p, n) for n in names if is_music(os.path.join(p, n))]
        elif is_music(p):
            out.append(p)
    return out


class PlayerBar(QFrame):
    """Pasek odtwarzacza: ⏮ ⏯ ⏹ ⏭, tytuł, czas, playlista, powtarzanie i losowanie."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setFrameShape(QFrame.StyledPanel)
        self.playlist = []                 # [(ścieżka do zagrania, ścieżka do pokazania)]
        self.pos = -1
        self.proc = None
        self.paused = False
        self.started = 0.0
        self.paused_at = 0.0
        self.paused_total = 0.0
        self.repeat = False
        self.shuffle = False
        self.fails = 0                     # ile utworów z rzędu skończyło się od razu (brak dźwięku, zły plik)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 1, 4, 1)
        lay.setSpacing(2)

        def btn(icon, tip, slot, text=None, checkable=False):
            b = QToolButton()
            b.setIcon(QIcon.fromTheme(icon))
            if text and QIcon.fromTheme(icon).isNull():
                b.setText(text)
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.setCheckable(checkable)
            b.clicked.connect(slot)
            lay.addWidget(b)
            return b
        self.b_prev = btn("media-skip-backward", "Poprzedni utwór", self.prev, "⏮")
        self.b_play = btn("media-playback-pause", "Pauza / graj (Ctrl+Alt+Spacja)", self.toggle_pause, "⏯")
        self.b_stop = btn("media-playback-stop", "Zatrzymaj (Ctrl+Alt+End)", self.stop, "⏹")
        self.b_next = btn("media-skip-forward", "Następny utwór", self.next, "⏭")
        self.icon = QLabel("♪")
        lay.addSpacing(6)
        lay.addWidget(self.icon)
        self.title = QLabel()
        self.title.setTextInteractionFlags(Qt.NoTextInteraction)
        self.title.setMinimumWidth(50)
        lay.addWidget(self.title, 1)
        self.time = QLabel("0:00")
        self.time.setStyleSheet("color: gray;")
        lay.addWidget(self.time)
        self.b_list = btn("view-media-playlist", "Playlista", self.show_list, "☰")
        self.b_shuffle = btn("media-playlist-shuffle", "Losowa kolejność", self._set_shuffle, "🔀", checkable=True)
        self.b_repeat = btn("media-playlist-repeat", "Powtarzaj playlistę", self._set_repeat, "🔁", checkable=True)
        self.b_close = btn("window-close", "Zatrzymaj i schowaj odtwarzacz", self.close_bar, "✕")
        cfg = getattr(win, "config", None)
        if cfg is not None:
            self.repeat = bool(cfg.get("player_repeat", False))
            self.shuffle = bool(cfg.get("player_shuffle", False))
            self.b_repeat.setChecked(self.repeat)
            self.b_shuffle.setChecked(self.shuffle)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(500)
        self.hide()

    # ------------------------------------------------------------ playlista
    def play_files(self, paths, append=False):
        files = collect(paths)
        if not files:
            self.win.statusBar().showMessage("Brak plików muzycznych (MOD, SID, MP3…) w zaznaczeniu.", 4000)
            return
        from . import archive
        real = archive.materialize(self.win, files)          # z archiwów i obrazów dysków najpierw wypakowujemy
        if not real:
            return
        items = [(r, archive.display(f)) for r, f in zip(real, files)]
        if append and self.playlist:
            self.playlist += items
            self.win.statusBar().showMessage(f"Dodano do playlisty: {len(items)}", 3000)
            self.show()
            if self.proc is None:
                self.play(len(self.playlist) - len(items))
            return
        self.playlist = items
        self.show()
        self.play(random.randrange(len(items)) if self.shuffle and len(items) > 1 else 0)

    def play(self, i):
        self._kill()
        if not (0 <= i < len(self.playlist)):
            self._idle()
            return
        self.pos = i
        path, shown = self.playlist[i]
        cmd = command(path, getattr(self.win, "config", None))
        if cmd is None:
            self._idle()
            QMessageBox.information(self.win, "Odtwarzacz", missing_hint(path))
            return
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyRead.connect(lambda p=self.proc: p.readAll())       # nie zapychamy bufora
        self.proc.finished.connect(lambda *_a, p=self.proc: self._finished(p))
        self.proc.errorOccurred.connect(lambda _e, p=self.proc: self._failed(p))
        start_proc(self.proc, cmd)
        self.show()
        self.paused = False
        self.started = time.monotonic()
        self.paused_total = 0.0
        t = title_of(path)
        k = kind(path)
        self.icon.setText({"sid": "C64", "mod": "MOD"}.get(k, "♪"))
        self.title.setText(f"{t}  ({i + 1}/{len(self.playlist)})")
        self.title.setToolTip(f"{shown}\nGra: {cmd[0]}")
        self._update_buttons()

    def _finished(self, p):
        if p is not self.proc:                    # stary proces (po przełączeniu utworu)
            return
        self.proc = None
        quick = time.monotonic() - self.started < 1.0
        self.fails = self.fails + 1 if quick else 0
        if quick and self.fails >= min(len(self.playlist), 5):       # nic nie gra – nie kręcimy się w kółko
            self.fails = 0
            self._idle()
            self.win.statusBar().showMessage("Odtwarzacz: utwory kończą się od razu – sprawdź dźwięk albo "
                                             "zainstaluj openmpt123 / sidplayfp.", 8000)
            return
        self.next(auto=True)

    def _failed(self, p):
        if p is self.proc and p.error() == QProcess.FailedToStart:
            self.proc = None
            self._idle()
            self.win.statusBar().showMessage("Nie udało się uruchomić odtwarzacza.", 5000)

    def next(self, auto=False):
        if not self.playlist:
            return
        if self.shuffle and len(self.playlist) > 1:
            choices = [k for k in range(len(self.playlist)) if k != self.pos]
            self.play(random.choice(choices))
            return
        n = self.pos + 1
        if n >= len(self.playlist):
            if not self.repeat and auto:
                self._kill()
                self._idle()
                return
            n = 0
        self.play(n)

    def prev(self):
        if not self.playlist:
            return
        if self.proc is not None and self._elapsed() > 4:          # jak w odtwarzaczach: najpierw od początku
            self.play(self.pos)
            return
        self.play((self.pos - 1) % len(self.playlist))

    def toggle_pause(self):
        if self.proc is None:
            if self.playlist:
                self.play(max(0, self.pos))
            return
        if not signal_group(self.proc, signal.SIGCONT if self.paused else signal.SIGSTOP):
            return
        if self.paused:
            self.paused_total += time.monotonic() - self.paused_at
        else:
            self.paused_at = time.monotonic()
        self.paused = not self.paused
        self._update_buttons()

    def stop(self):
        self._kill()
        self._idle()

    def close_bar(self):
        self.stop()
        self.hide()

    def _kill(self):
        p, self.proc = self.proc, None
        if p is not None:
            kill_proc(p, self.paused)
            p.deleteLater()
        self.paused = False

    def _idle(self):
        self.time.setText("0:00")
        if self.playlist and 0 <= self.pos < len(self.playlist):
            self.title.setText(f"{title_of(self.playlist[self.pos][0])}  (zatrzymano)")
        self._update_buttons()

    def _elapsed(self):
        if self.proc is None:
            return 0
        now = self.paused_at if self.paused else time.monotonic()
        return max(0.0, now - self.started - self.paused_total)

    def _tick(self):
        if self.proc is not None:
            s = int(self._elapsed())
            self.time.setText(f"{s // 60}:{s % 60:02d}" + ("  ⏸" if self.paused else ""))

    def _update_buttons(self):
        playing = self.proc is not None and not self.paused
        icon = "media-playback-pause" if playing else "media-playback-start"
        self.b_play.setIcon(QIcon.fromTheme(icon))
        if QIcon.fromTheme(icon).isNull():
            self.b_play.setText("⏸" if playing else "▶")

    def _set_repeat(self, on):
        self.repeat = on
        self._save("player_repeat", on)

    def _set_shuffle(self, on):
        self.shuffle = on
        self._save("player_shuffle", on)

    def _save(self, key, val):
        cfg = getattr(self.win, "config", None)
        if cfg is not None:
            cfg[key] = val
            cfg.save()

    def show_list(self):
        m = QMenu(self)
        for i, (path, shown) in enumerate(self.playlist[:300]):
            a = m.addAction(("▶ " if i == self.pos else "    ") + f"{i + 1}. {title_of(path)}")
            a.setToolTip(shown)
            a.triggered.connect(lambda _=False, k=i: self.play(k))
        if len(self.playlist) > 300:
            m.addAction(f"… i {len(self.playlist) - 300} kolejnych").setEnabled(False)
        m.addSeparator()
        m.addAction(QIcon.fromTheme("edit-clear-list"), "Wyczyść playlistę", self.close_bar)
        m.exec(self.b_list.mapToGlobal(self.b_list.rect().bottomLeft()))

    def shutdown(self):
        self._kill()


def bar(win, create=True):
    """Pasek odtwarzacza w oknie (tworzony przy pierwszym użyciu, wstawiany nad przyciski funkcji)."""
    b = getattr(win, "player_bar", None)
    if b is None and create:
        b = win.player_bar = PlayerBar(win)
        lay = win.centralWidget().layout()
        lay.insertWidget(max(0, lay.count() - 1), b)
    return b
