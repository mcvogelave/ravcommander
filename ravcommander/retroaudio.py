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
    QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QTabWidget, QToolButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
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
        # 1.8: moduły ProTrackera – karty z samplami i patternami
        self.mod = None
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setFocusPolicy(Qt.NoFocus)
        self.tabs.addTab(self.text, "Informacje")
        self.smp = QTreeWidget()
        self.smp.setHeaderLabels(["Nr", "Nazwa", "Długość", "Głośność", "Finetune", "Pętla"])
        self.smp.setRootIsDecorated(False)
        self.smp.setAlternatingRowColors(True)
        self.smp.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.smp.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.smp.itemDoubleClicked.connect(lambda *_: self.listen_sample())
        b_listen = QPushButton(QIcon.fromTheme("media-playback-start"), "Odsłuchaj")
        b_listen.setToolTip("Zagraj zaznaczony sampel (podwójne kliknięcie też)")
        b_listen.clicked.connect(self.listen_sample)
        b_wav = QPushButton(QIcon.fromTheme("document-save"), "Zapisz jako WAV…")
        b_wav.setToolTip("Zaznaczone sample do plików WAV (8 bit, 8287 Hz – tak Amiga PAL gra nutę C-2 z ProTrackera)")
        b_wav.clicked.connect(self.save_samples)
        b_all = QPushButton(QIcon.fromTheme("document-save-all"), "Wszystkie do WAV…")
        b_all.clicked.connect(lambda: self.save_samples(all_=True))
        sw = QWidget()
        sl = QVBoxLayout(sw)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.addWidget(self.smp, 1)
        sb = QHBoxLayout()
        for b in (b_listen, b_wav, b_all):
            b.setFocusPolicy(Qt.NoFocus)
            sb.addWidget(b)
        sb.addStretch(1)
        sl.addLayout(sb)
        self.tabs.addTab(sw, "Sample")
        self.pat_nr = QSpinBox()
        self.pat_nr.setPrefix("pattern ")
        self.pat_nr.valueChanged.connect(self._show_pattern)
        self.pat_pos = QSpinBox()
        self.pat_pos.setPrefix("pozycja ")
        self.pat_pos.valueChanged.connect(lambda v: self.mod and self.pat_nr.setValue(self.mod.order[v]))
        self.pat_text = QPlainTextEdit()
        self.pat_text.setReadOnly(True)
        self.pat_text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.pat_text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        pw = QWidget()
        pl = QVBoxLayout(pw)
        pl.setContentsMargins(0, 0, 0, 0)
        pr = QHBoxLayout()
        pr.addWidget(self.pat_pos)
        pr.addWidget(self.pat_nr)
        hint = QLabel("nuta · sampel · efekt")
        hint.setStyleSheet("color: gray;")
        pr.addWidget(hint)
        pr.addStretch(1)
        pl.addLayout(pr)
        pl.addWidget(self.pat_text, 1)
        self.tabs.addTab(pw, "Patterny")
        self.sample_proc = QProcess(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.tabs, 1)
        lay.addLayout(row)
        self._set_mod(None)
        self._state(False)

    # ---- 1.8: MOD – sample i patterny
    def _set_mod(self, mod):
        self.mod = mod
        self.tabs.tabBar().setVisible(mod is not None)
        self.tabs.setCurrentIndex(0)
        self.smp.clear()
        if mod is None:
            return
        for s in mod.samples:
            loop = f"{s.loop_start}+{s.loop_len}" if s.looped else ""
            it = QTreeWidgetItem([f"{s.nr:2}", s.name, str(s.length) if s.length else "", str(s.volume) if s.length else "",
                                  f"{s.finetune:+d}" if s.finetune else "", loop])
            it.setData(0, Qt.UserRole, s.nr - 1)
            for c in (0, 2, 3, 4):
                it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
            if not s.length:
                it.setForeground(2, self.palette().placeholderText())
            self.smp.addTopLevelItem(it)
        for c in range(6):
            self.smp.resizeColumnToContents(c)
        self.pat_nr.blockSignals(True)
        self.pat_nr.setRange(0, max(0, mod.patterns - 1))
        self.pat_nr.setValue(mod.order[0] if mod.song_length else 0)
        self.pat_nr.blockSignals(False)
        self.pat_pos.blockSignals(True)
        self.pat_pos.setRange(0, max(0, mod.song_length - 1))
        self.pat_pos.setValue(0)
        self.pat_pos.blockSignals(False)
        self._show_pattern()

    def _show_pattern(self, *_):
        if self.mod is not None:
            self.pat_text.setPlainText(self.mod.pattern_text(self.pat_nr.value()))

    def _chosen(self, all_=False):
        if self.mod is None:
            return []
        if all_:
            return [s for s in self.mod.samples if s.length]
        rows = [it.data(0, Qt.UserRole) for it in self.smp.selectedItems()]
        return [self.mod.samples[r] for r in rows if self.mod.samples[r].length]

    def listen_sample(self):
        import tempfile
        chosen = self._chosen()
        if not chosen:
            return
        player = next((p for p in (["pw-play"], ["paplay"], ["aplay", "-q"], ["ffplay", "-nodisp", "-autoexit",
                                                                                   "-loglevel", "quiet"])
                       if shutil.which(p[0])), None)
        if player is None:
            QMessageBox.information(self, "Sampel", "Brak programu do odtwarzania WAV (pw-play, paplay, aplay).")
            return
        out = os.path.join(tempfile.gettempdir(), "ravcommander-sampel.wav")
        self.mod.save_wav(chosen[0], out)
        from .player import kill_proc, start_proc
        kill_proc(self.sample_proc)
        start_proc(self.sample_proc, player + [out])

    def save_samples(self, all_=False):
        chosen = self._chosen(all_)
        if not chosen:
            QMessageBox.information(self, "Sample", "Zaznacz sampel na liście (tylko te, które mają długość).")
            return
        base = Path(self.path).stem if Path(self.path).suffix else Path(self.path).name
        start = str(Path(self.path).parent if os.access(Path(self.path).parent, os.W_OK) else Path.home())
        if len(chosen) == 1:
            s = chosen[0]
            fn, _ = QFileDialog.getSaveFileName(self, "Zapisz sampel jako WAV",
                                                os.path.join(start, _wav_name(base, s)), "WAV (*.wav)")
            if fn:
                self.mod.save_wav(s, fn)
            return
        folder = QFileDialog.getExistingDirectory(self, "Folder na sample WAV", start)
        if not folder:
            return
        for s in chosen:
            self.mod.save_wav(s, os.path.join(folder, _wav_name(base, s)))
        QMessageBox.information(self, "Sample", f"Zapisano {len(chosen)} sampli w {folder}")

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
            if info.get("Format", "").startswith("Moduł Amigi") or ext == ".mod":
                from . import modfile
                try:
                    mod = modfile.load(path)
                except (ValueError, OSError, struct.error, IndexError):
                    mod = None
                if mod is not None:
                    self.path = path
                    self._set_mod(mod)
                    self.text.setPlainText(mod.summary())
                    self.song.setVisible(False)
                    return self._finish_load(path, autoplay, f"Moduł muzyczny · {info.get('Format', 'MOD')} · "
                                                             f"patternów: {mod.patterns}")
            self.song.setVisible(False)
            desc = f"Moduł muzyczny · {info.get('Format', '')}"
            if samples:
                lines += ["", "Sample:"] + [f"  {i + 1:2}. {n}" for i, n in enumerate(samples)]
        else:
            return None
        self.path = path
        self._set_mod(None)
        width = max(len(k) for k in info) + 2
        self.text.setPlainText("\n".join([f"{k + ':':<{width}}{v}" for k, v in info.items() if v] + lines))
        return self._finish_load(path, autoplay, desc)

    def _finish_load(self, path, autoplay, desc):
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
        from .player import start_proc
        start_proc(self.proc, [prog] + self._args())
        self._state(True)

    def _restart(self):
        self.stop()
        self.toggle()

    def stop(self):
        from .player import kill_proc
        kill_proc(self.proc)
        if hasattr(self, "sample_proc"):
            kill_proc(self.sample_proc)
        self._state(False)

    def _state(self, playing):
        self.btn.setIcon(QIcon.fromTheme("media-playback-stop" if playing else "media-playback-start"))
        self.btn.setText("Stop" if playing else "Odtwórz")


def _wav_name(base, s):
    import re
    name = re.sub(r"[^\w\-. ]+", "_", s.name).strip(" ._") if s.name else ""
    return f"{base}-{s.nr:02d}" + (f"-{name}" if name else "") + ".wav"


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
