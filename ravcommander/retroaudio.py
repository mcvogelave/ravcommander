"""Muzyka z C64 i Amigi w podglądzie (od 1.3).

- SID (.sid, PSID/RSID): tytuł, autor, rok, liczba utworów; odtwarzanie przez sidplayfp z wyborem utworu.
- Moduły (.mod .xm .s3m .it .med .mtm .669 .okt …): tytuł, rodzaj, nazwy sampli (tam muzycy pisali
  pozdrowienia); odtwarzanie przez openmpt123 (pakiet libopenmpt).
Odtwarzacze są zewnętrznymi programami w QProcess – Stop albo zmiana pliku je zatrzymuje.
"""
import os
import shutil
import struct
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPlainTextEdit, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

SID_EXT = {".sid", ".psid", ".rsid"}
MOD_EXT = {".mod", ".xm", ".s3m", ".it", ".mptm", ".med", ".mmd0", ".mmd1", ".mmd2", ".mmd3", ".mtm", ".669",
           ".okt", ".okta", ".stm", ".ult", ".far", ".amf", ".dbm", ".digi", ".ptm", ".psm", ".mt2", ".dsm"}
AUDIO_EXT = SID_EXT | MOD_EXT


def _s(raw):
    return raw.split(b"\0", 1)[0].decode("latin-1").rstrip()


def sid_info(data):
    if data[:4] not in (b"PSID", b"RSID") or len(data) < 0x76:
        return None
    ver, off, load, init, play, songs, start = struct.unpack_from(">HHHHHHH", data, 4)
    info = {"Format": f"{data[:4].decode()} v{ver}", "Tytuł": _s(data[0x16:0x36]), "Autor": _s(data[0x36:0x56]),
            "Wydano": _s(data[0x56:0x76]), "Utwory": f"{songs} (domyślny: {start})"}
    if ver >= 2 and len(data) >= 0x7C:
        flags = struct.unpack_from(">H", data, 0x76)[0]
        clock = {1: "PAL", 2: "NTSC", 3: "PAL i NTSC"}.get((flags >> 2) & 3)
        model = {1: "6581", 2: "8580", 3: "6581 i 8580"}.get((flags >> 4) & 3)
        if clock:
            info["Zegar"] = clock
        if model:
            info["Układ SID"] = model
    return info, songs or 1, start or 1


def mod_info(data, ext):
    info, samples = {}, []
    if data[:17] == b"Extended Module: ":
        info["Format"] = "FastTracker 2 (XM)"
        info["Tytuł"] = _s(data[17:37])
        info["Program"] = _s(data[38:58])
    elif len(data) > 48 and data[44:48] == b"SCRM":
        info["Format"] = "Scream Tracker 3 (S3M)"
        info["Tytuł"] = _s(data[:28])
    elif data[:4] == b"IMPM":
        info["Format"] = "Impulse Tracker (IT)"
        info["Tytuł"] = _s(data[4:30])
    elif data[:3] == b"MMD":
        info["Format"] = f"MED / OctaMED ({data[:4].decode('latin-1')})"
    elif data[:8] == b"OKTASONG":
        info["Format"] = "Oktalyzer"
    elif len(data) >= 1084:
        sig = data[1080:1084]
        kinds = {b"M.K.": "ProTracker (4 kanały)", b"M!K!": "ProTracker (>64 wzorców)", b"FLT4": "StarTrekker",
                 b"4CHN": "4 kanały", b"6CHN": "6 kanałów", b"8CHN": "8 kanałów (FastTracker)",
                 b"CD81": "Octalyser 8 kanałów", b"OKTA": "Oktalyzer 8 kanałów"}
        info["Format"] = "Moduł Amigi – " + kinds.get(sig, f"{ext[1:].upper()} ({sig.decode('latin-1', 'replace')})")
        info["Tytuł"] = _s(data[:20])
        for i in range(31):
            name = _s(data[20 + i * 30:42 + i * 30])
            if name:
                samples.append(name)
    else:
        info["Format"] = ext[1:].upper()
    return info, samples


class RetroAudioPage(QWidget):
    def __init__(self):
        super().__init__()
        self.path = None
        self.kind = None
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.finished.connect(lambda *_: self._state(False))
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFocusPolicy(Qt.NoFocus)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.btn = QToolButton()
        self.btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn.setFocusPolicy(Qt.NoFocus)
        self.btn.clicked.connect(self.toggle)
        self.song = QSpinBox()
        self.song.setPrefix("utwór ")
        self.song.setFocusPolicy(Qt.NoFocus)
        self.song.valueChanged.connect(lambda _v: self.proc.state() != QProcess.NotRunning and self._restart())
        self.hint = QLabel()
        self.hint.setStyleSheet("color: gray;")
        row = QHBoxLayout()
        row.addWidget(self.btn)
        row.addWidget(self.song)
        row.addWidget(self.hint, 1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.text, 1)
        lay.addLayout(row)
        self._state(False)

    def player(self):
        return shutil.which("sidplayfp") if self.kind == "sid" else shutil.which("openmpt123")

    def load(self, path, autoplay=False):
        """Zwraca opis albo None, gdy plik nie wygląda na muzykę C64/Amigi."""
        self.stop()
        ext = Path(path).suffix.lower()
        # ProTracker bywa zapisywany jako „mod.nazwa” (z Amigi)
        if Path(path).name.lower().startswith("mod.") and ext not in AUDIO_EXT:
            ext = ".mod"
        try:
            with open(path, "rb") as f:
                data = f.read(4096)
        except OSError:
            return None
        lines = []
        if ext in SID_EXT or data[:4] in (b"PSID", b"RSID"):
            res = sid_info(data)
            if res is None:
                return None
            info, songs, start = res
            self.kind = "sid"
            self.song.setRange(1, max(1, songs))
            self.song.setValue(start)
            self.song.setVisible(songs > 1)
            desc = f"Muzyka SID (C64) · {info.get('Tytuł', '')}"
        elif ext in MOD_EXT:
            info, samples = mod_info(data, ext)
            self.kind = "mod"
            self.song.setVisible(False)
            desc = f"Moduł muzyczny · {info.get('Format', '')}"
            if samples:
                lines += ["", "Sample:"] + [f"  {i + 1:2}. {n}" for i, n in enumerate(samples)]
        else:
            return None
        self.path = path
        width = max(len(k) for k in info) + 2
        self.text.setPlainText("\n".join([f"{k + ':':<{width}}{v}" for k, v in info.items() if v] + lines))
        if not self.player():
            pkg = "sidplayfp" if self.kind == "sid" else "libopenmpt"
            self.hint.setText(f"Do odtwarzania potrzebny jest program z pakietu {pkg}: sudo pacman -S {pkg}")
            self.btn.setEnabled(False)
        else:
            self.hint.setText("")
            self.btn.setEnabled(True)
            if autoplay:
                QTimer.singleShot(150, lambda p=path: self.path == p and self.toggle())
        return desc

    def _args(self):
        if self.kind == "sid":
            return [f"-o{self.song.value()}", os.path.abspath(self.path)]
        return ["--quiet", "--", self.path]

    def toggle(self):
        if self.proc.state() != QProcess.NotRunning:
            self.stop()
            return
        prog = self.player()
        if not prog or not self.path:
            return
        self.proc.start(prog, self._args())
        self._state(True)

    def _restart(self):
        self.stop()
        self.toggle()

    def stop(self):
        if self.proc.state() != QProcess.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(1000)
        self._state(False)

    def _state(self, playing):
        self.btn.setIcon(QIcon.fromTheme("media-playback-stop" if playing else "media-playback-start"))
        self.btn.setText("Stop" if playing else "Odtwórz")


# ---------------------------------------------------------------- IFF 8SVX (1.4)
_FIB = [-34, -21, -13, -8, -5, -3, -2, -1, 0, 1, 2, 3, 5, 8, 13, 21]


def is_8svx(path):
    try:
        with open(path, "rb") as f:
            h = f.read(12)
    except OSError:
        return False
    return h[:4] == b"FORM" and h[8:12] == b"8SVX"


def load_8svx(data):
    """Zwraca (opis, częstotliwość, próbki 8 bit ze znakiem jako bytes, nazwa)."""
    import struct
    if data[:4] != b"FORM" or data[8:12] != b"8SVX":
        raise ValueError("to nie jest IFF 8SVX")
    end = min(len(data), 8 + struct.unpack_from(">I", data, 4)[0])
    o = 12
    rate, comp, octaves, vol = 8363, 0, 1, 0x10000
    one_shot = repeat = 0
    body = b""
    name = ""
    while o + 8 <= end:
        cid = data[o:o + 4]
        size = struct.unpack_from(">I", data, o + 4)[0]
        d = data[o + 8:o + 8 + size]
        if cid == b"VHDR" and len(d) >= 20:
            one_shot, repeat, _spc, rate, octaves, comp, vol = struct.unpack_from(">IIIHBBI", d, 0)
        elif cid == b"NAME":
            name = d.split(b"\0")[0].decode("latin-1")
        elif cid == b"BODY":
            body = d
        o += 8 + size + (size & 1)
    if comp == 1:                                    # Fibonacci-delta
        out = bytearray()
        x = body[1] if len(body) > 1 else 0
        x = x - 256 if x > 127 else x
        for b in body[2:]:
            for n in (b >> 4, b & 15):
                x += _FIB[n]
                x = max(-128, min(127, x))
                out.append(x & 0xFF)
        body = bytes(out)
    elif comp:
        raise ValueError(f"nieznana kompresja 8SVX ({comp})")
    if octaves > 1 and one_shot + repeat:            # instrument wielooktawowy: bierzemy najwyższą oktawę
        body = body[:one_shot + repeat]
    rate = rate or 8363
    secs = len(body) / rate
    desc = (f"Dźwięk IFF 8SVX (Amiga){' „' + name + '”' if name else ''} · {rate} Hz · 8 bit mono · "
            f"{secs:.1f} s" + (" · kompresja Fibonacci" if comp == 1 else "")
            + (f" · pętla od {one_shot} B" if repeat else ""))
    return desc, rate, body, name


def to_wav(path):
    """8SVX → WAV w ~/.cache/rav-commander/8svx (odtwarzacz Qt nie zna 8SVX). Zwraca (ścieżka wav, opis)."""
    import hashlib
    import os
    import wave
    st = os.stat(path)
    key = hashlib.md5(f"{path}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:16]
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rav-commander" / "8svx"
    cache.mkdir(parents=True, exist_ok=True)
    with open(path, "rb") as f:
        desc, rate, body, _name = load_8svx(f.read())
    out = cache / f"{key}.wav"
    if not out.exists():
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(1)
            w.setframerate(rate)
            w.writeframes(bytes((b + 128) & 0xFF for b in body))      # WAV 8 bit jest bez znaku
    return str(out), desc
