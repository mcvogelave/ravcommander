"""Okna do taśm i grafiki C64 (wersja 1.9).

  * `PrgToTapeDialog` – PRG (jeden albo kilka po kolei) albo gotowy .tap → WAV do nagrania na kasetę / .tap,
  * `ReadTapeDialog` – nagranie z magnetofonu (WAV) → .tap i pliki .prg,
  * `ImageToC64Dialog` – obrazek → Koala / Art Studio / samouruchamiający się .prg (+ od razu WAV).
Logika jest w tape.py i c64img.py.
"""
import os
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSlider, QSpinBox, QVBoxLayout,
)

from . import tape

PRG_EXT = {".prg", ".p00"}


def out_dir(win):
    """Wynik idzie do folderu drugiego panelu; gdy ten jest w archiwum/podglądzie – do bieżącego."""
    from . import archive
    for p in (win.other, win.active):
        if not p.is_preview and not archive.inside(p.path) and os.access(p.path, os.W_OK):
            return p.path
    return str(Path.home())


def real_paths(win, paths):
    from . import archive
    if any(archive.inside(p) for p in paths):
        return archive.materialize(win, paths) or []
    return list(paths)


def read_prg(path):
    data = Path(path).read_bytes()
    if Path(path).suffix.lower() == ".p00" and data[:8] == b"C64File\0":
        data = data[26:]
    return data


def _busy(fn):
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        return fn()
    finally:
        QApplication.restoreOverrideCursor()


def _free(path):
    p = Path(path)
    n = 2
    while p.exists():
        p = p.with_name(f"{Path(path).stem} ({n}){Path(path).suffix}")
        n += 1
    return p


# ============================================================================ PRG → WAV
class PrgToTapeDialog(QDialog):
    def __init__(self, win, files):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Na taśmę C64 (PRG → WAV)")
        self.setWindowIcon(QIcon.fromTheme("media-tape", QIcon.fromTheme("audio-x-wav")))
        self.files = files
        lay = QVBoxLayout(self)
        self.tap_only = len(files) == 1 and tape.is_c64_tap(files[0])
        info = QLabel("Gotowy plik .tap zamieniony na dźwięk (działa też z turbo)." if self.tap_only else
                      "Programy zostaną zapisane po kolei, każdy z nagłówkiem i kopią – tak jak robi to SAVE "
                      "w C64. Na prawdziwym C64: LOAD (Enter), PLAY na magnetofonie, potem RUN.")
        info.setWordWrap(True)
        lay.addWidget(info)
        self.list = QListWidget()
        for f in files:
            it = QListWidgetItem(QIcon.fromTheme("application-x-executable"), Path(f).name)
            it.setData(Qt.UserRole, f)
            self.list.addItem(it)
        self.list.setDragDropMode(QListWidget.InternalMove)
        self.list.setMaximumHeight(120)
        lay.addWidget(self.list)
        form = QFormLayout()
        self.names = {}
        if not self.tap_only:
            self.name = QLineEdit(Path(files[0]).stem.upper()[:16])
            self.name.setMaxLength(16)
            self.name.setToolTip("Nazwa w nagłówku taśmy (to, co pokaże FOUND …). Przy kilku plikach "
                                 "pierwszy dostaje tę nazwę, reszta swoje nazwy plików.")
            form.addRow("Nazwa na taśmie:", self.name)
        self.fmt = QComboBox()
        self.fmt.addItems(["WAV (do nagrania na kasetę)", "TAP (dla emulatora)", "WAV i TAP"])
        if self.tap_only:
            self.fmt.setCurrentIndex(0)
            self.fmt.setEnabled(False)
        form.addRow("Zapisz jako:", self.fmt)
        self.rate = QComboBox()
        self.rate.addItems(["44100 Hz", "48000 Hz", "96000 Hz"])
        form.addRow("Próbkowanie WAV:", self.rate)
        self.shape = QComboBox()
        self.shape.addItems(["prostokątna", "sinusoidalna"])
        self.shape.setToolTip("Prostokątna jest głośniejsza i zwykle działa najlepiej. Sinusoidalna bywa lepsza "
                              "przy nagrywaniu na zwykły magnetofon kasetowy.")
        form.addRow("Fala:", self.shape)
        self.invert = QCheckBox("Odwróć fazę")
        self.invert.setToolTip("Gdy C64 nie znajduje programu (brak FOUND), spróbuj z odwróconą fazą – "
                               "niektóre kable i magnetofony ją odwracają.")
        form.addRow("", self.invert)
        self.volume = QSpinBox()
        self.volume.setRange(10, 100)
        self.volume.setValue(90)
        self.volume.setSuffix(" %")
        form.addRow("Głośność:", self.volume)
        lay.addLayout(form)
        self.dest = QLabel(f"Zapis do: {out_dir(win)}")
        self.dest.setWordWrap(True)
        lay.addWidget(self.dest)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Zapisz")
        bb.button(QDialogButtonBox.Cancel).setText("Anuluj")
        bb.accepted.connect(self.run)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(480, 0)

    def run(self):
        files = [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]
        dest = Path(out_dir(self.win))
        kw = dict(rate=int(self.rate.currentText().split()[0]), invert=self.invert.isChecked(),
                  sine=self.shape.currentIndex() == 1, volume=self.volume.value() / 100)
        stem = Path(files[0]).stem
        made = []
        try:
            if self.tap_only:
                w = _free(dest / f"{stem}.wav")
                secs = _busy(lambda: tape.tap_to_wav(files[0], w, **kw))
                made.append(f"{w.name} ({int(secs // 60)}:{int(secs % 60):02d})")
            else:
                progs = []
                for k, f in enumerate(files):
                    name = self.name.text() if k == 0 else Path(f).stem
                    progs.append((name, read_prg(f)))
                pulses, pauses = _busy(lambda: tape.prg_to_pulses(progs))
                if self.fmt.currentIndex() in (1, 2):
                    t = _free(dest / f"{stem}.tap")
                    t.write_bytes(tape.pulses_to_tap(pulses, pauses))
                    made.append(t.name)
                if self.fmt.currentIndex() in (0, 2):
                    w = _free(dest / f"{stem}.wav")
                    secs = _busy(lambda: tape.pulses_to_wav(w, pulses, pauses, **kw))
                    made.append(f"{w.name} ({int(secs // 60)}:{int(secs % 60):02d})")
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Na taśmę C64", str(e))
            return
        self.win.refresh_panels()
        self.win.statusBar().showMessage("Zapisano: " + ", ".join(made) + f" w {dest}", 8000)
        self.accept()


# ============================================================================ WAV → TAP / PRG
class ReadTapeDialog(QDialog):
    def __init__(self, win, path):
        super().__init__(win)
        self.win = win
        self.path = path
        self.setWindowTitle("Odczyt taśmy C64 – " + Path(path).name)
        self.setWindowIcon(QIcon.fromTheme("media-tape", QIcon.fromTheme("audio-x-wav")))
        lay = QVBoxLayout(self)
        info = QLabel("Nagranie z magnetofonu (WAV) zamieniane na impulsy, jak czyta je C64. Odczytujemy pliki "
                      "zapisane zwykłym SAVE (bez turbo). Plik .tap powstaje zawsze – działa w emulatorze także "
                      "z turbo.")
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        self.phase = QComboBox()
        self.phase.addItems(["Faza: automatycznie", "Faza: normalna", "Faza: odwrócona"])
        row.addWidget(self.phase)
        go = QPushButton(QIcon.fromTheme("media-playback-start"), "Odczytaj")
        go.clicked.connect(self.decode)
        row.addWidget(go)
        row.addStretch(1)
        lay.addLayout(row)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.save_tap = QCheckBox("Zapisz .tap")
        self.save_tap.setChecked(True)
        self.save_prg = QCheckBox("Zapisz odczytane pliki (.prg/.seq)")
        self.save_prg.setChecked(True)
        lay.addWidget(self.save_tap)
        lay.addWidget(self.save_prg)
        lay.addWidget(QLabel(f"Zapis do: {out_dir(win)}"))
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Zamknij")
        self.btn_save = bb.button(QDialogButtonBox.Save)
        self.btn_save.setText("Zapisz")
        self.btn_save.setEnabled(False)
        self.btn_save.clicked.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.pulses, self.files = [], []
        self.resize(520, 420)
        QTimer.singleShot(50, self.decode)

    def decode(self):
        inv = {0: None, 1: False, 2: True}[self.phase.currentIndex()]
        self.status.setText("Odczytuję…")
        QApplication.processEvents()
        try:
            self.pulses, self.files, used = _busy(lambda: tape.decode_wav(self.path, inv))
        except Exception as e:                                  # uszkodzony/nieobsługiwany WAV
            self.status.setText(f"Nie udało się odczytać nagrania: {e}")
            return
        self.list.clear()
        for f in self.files:
            ok = f["ok"]
            icon = QIcon.fromTheme("dialog-ok-apply" if ok else "dialog-warning")
            txt = f"{f['name']}.{f['kind']}  –  {len(f['data'])} B"
            if f["kind"] == "prg" and f["start"]:
                txt += f", adres ${f['start']:04X}"
            if f["note"]:
                txt += f"  ({f['note']})"
            self.list.addItem(QListWidgetItem(icon, txt))
        good = sum(1 for f in self.files if f["ok"])
        self.status.setText(f"Impulsów: {len(self.pulses)}. Plików: {len(self.files)}, poprawnych: {good}. "
                            f"Faza: {'odwrócona' if used else 'normalna'}." +
                            ("" if self.files else " Nie znaleziono plików standardu ROM – zapisz .tap i spróbuj "
                                                    "w emulatorze, albo nagraj głośniej."))
        self.btn_save.setEnabled(bool(self.pulses))

    def save(self):
        dest = Path(out_dir(self.win))
        made = []
        stem = Path(self.path).stem
        try:
            if self.save_tap.isChecked():
                t = _free(dest / f"{stem}.tap")
                ps, pz = [], []
                for p in self.pulses:                 # 0 = przerwa w nagraniu (cisza)
                    if p:
                        ps.append(p)
                    else:
                        pz.append((len(ps), 0.1))
                t.write_bytes(tape.pulses_to_tap(ps, pz))
                made.append(t.name)
            if self.save_prg.isChecked():
                for f in self.files:
                    if f["data"]:
                        o = _free(dest / f"{f['name']}.{f['kind']}")
                        o.write_bytes(f["data"])
                        made.append(o.name)
        except OSError as e:
            QMessageBox.warning(self, "Odczyt taśmy", str(e))
            return
        self.win.refresh_panels()
        self.win.statusBar().showMessage(f"Zapisano w {dest}: " + ", ".join(made), 8000)
        self.accept()


# ============================================================================ obrazek → C64
class ImageToC64Dialog(QDialog):
    FORMATS = [("prg_mc", "Program .prg – multicolor (LOAD, RUN)"), ("prg_hi", "Program .prg – hires (LOAD, RUN)"),
               ("koala", "Koala Painter .koa (multicolor)"), ("art", "Art Studio .art (hires)")]

    def __init__(self, win, path):
        super().__init__(win)
        self.win = win
        self.path = path
        from .imageconv import read_image
        self.src = read_image(path)
        self.setWindowTitle("Obrazek na C64 – " + Path(path).name)
        self.setWindowIcon(QIcon.fromTheme("image-x-generic"))
        lay = QVBoxLayout(self)
        pics = QHBoxLayout()
        self.orig = QLabel()
        self.orig.setPixmap(QPixmap.fromImage(self.src).scaled(384, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.orig.setAlignment(Qt.AlignCenter)
        self.result = QLabel("…")
        self.result.setFixedSize(384 + 32, 240 + 32)
        self.result.setAlignment(Qt.AlignCenter)
        pics.addWidget(self.orig)
        pics.addWidget(self.result)
        lay.addLayout(pics)
        form = QFormLayout()
        self.fmt = QComboBox()
        for key, text in self.FORMATS:
            self.fmt.addItem(text, key)
        form.addRow("Format:", self.fmt)
        from .c64img import FITS, NAMES, PAL
        self.fit = QComboBox()
        for key, text in FITS.items():
            self.fit.addItem(text, key)
        form.addRow("Kadrowanie:", self.fit)
        self.dither = QSlider(Qt.Horizontal)
        self.dither.setRange(0, 10)
        self.dither.setValue(4)
        self.dither.setToolTip("0 = bez ditheringu (płaskie plamy), 10 = mocny wzór kropek")
        form.addRow("Dithering:", self.dither)

        def color_box(auto):
            cb = QComboBox()
            if auto:
                cb.addItem("automatycznie", None)
            for i, n in enumerate(NAMES):
                pm = QPixmap(14, 14)
                pm.fill(QColor(*PAL[i]))
                cb.addItem(QIcon(pm), f"{i} – {n}", i)
            return cb
        self.bg = color_box(True)
        self.bg.setToolTip("Wspólne tło (multicolor). Kolor najczęściej występujący w obrazku dobiera się sam.")
        form.addRow("Tło:", self.bg)
        self.border = color_box(False)
        form.addRow("Ramka:", self.border)
        self.wav = QCheckBox("Od razu WAV do nagrania na kasetę")
        form.addRow("", self.wav)
        lay.addLayout(form)
        self.info = QLabel("")
        lay.addWidget(self.info)
        lay.addWidget(QLabel(f"Zapis do: {out_dir(win)}"))
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Zamknij")
        bb.button(QDialogButtonBox.Save).setText("Zapisz")
        bb.button(QDialogButtonBox.Save).clicked.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.pic = None
        self.timer = QTimer(self, singleShot=True, interval=250, timeout=self.update_preview)
        for w in (self.fmt, self.fit, self.bg, self.border):
            w.currentIndexChanged.connect(self.timer.start)
        self.dither.valueChanged.connect(self.timer.start)
        self.fmt.currentIndexChanged.connect(lambda: self.wav.setEnabled(self.fmt.currentData().startswith("prg")))
        QTimer.singleShot(30, self.update_preview)

    def _mc(self):
        return self.fmt.currentData() in ("prg_mc", "koala")

    def update_preview(self):
        from . import c64img
        self.info.setText("Liczę…")
        QApplication.processEvents()
        self.pic = _busy(lambda: c64img.encode(self.src, self._mc(), self.fit.currentData(),
                                               self.dither.value() / 10, self.bg.currentData()))
        img = c64img.render(self.pic)
        pm = QPixmap(384 + 32, 240 + 32)
        pm.fill(QColor(*c64img.PAL[self.border.currentData()]))
        from PySide6.QtGui import QPainter
        p = QPainter(pm)
        p.drawImage(16, 16, img.scaled(384, 240, Qt.IgnoreAspectRatio, Qt.FastTransformation))
        p.end()
        self.result.setPixmap(pm)
        self.info.setText("Podgląd: dokładnie tak będzie wyglądać na C64" +
                          (f" (tło: {c64img.NAMES[self.pic['bg']]})" if self._mc() else ""))

    def save(self):
        from . import c64img
        if self.pic is None or self.timer.isActive():
            self.update_preview()
        key = self.fmt.currentData()
        border = self.border.currentData()
        dest = Path(out_dir(self.win))
        stem = Path(self.path).stem
        if key == "koala":
            data, ext = c64img.koala(self.pic), ".koa"
        elif key == "art":
            data, ext = c64img.art_studio(self.pic, border), ".art"
        else:
            data, ext = c64img.viewer_prg(self.pic, border), ".prg"
        out = _free(dest / f"{stem}{ext}")
        made = [out.name]
        try:
            out.write_bytes(data)
            if ext == ".prg" and self.wav.isChecked():
                pulses, pauses = tape.prg_to_pulses([(stem, data)])
                w = _free(dest / f"{stem}.wav")
                _busy(lambda: tape.pulses_to_wav(w, pulses, pauses))
                made.append(w.name)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Obrazek na C64", str(e))
            return
        self.win.refresh_panels()
        self.win.statusBar().showMessage(f"Zapisano w {dest}: " + ", ".join(made), 8000)
        self.accept()
