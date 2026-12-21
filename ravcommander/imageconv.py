"""Masowa konwersja grafik (jak w Directory Opusie): format, jakość/kompresja, zmiana rozdzielczości."""
import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QImage, QImageReader, QImageWriter
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QRadioButton, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from .fileops import human_size

FORMATS = [("JPG", "jpg"), ("PNG", "png"), ("WEBP", "webp"), ("BMP", "bmp"), ("TIFF", "tiff"),
           ("ICO", "ico"), ("AVIF", "avif"), ("HEIF/HEIC", "heic")]


def readable_exts():
    return {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()} | {"jpg", "jpeg", "tif"}


def writable():
    w = {bytes(f).decode().lower() for f in QImageWriter.supportedImageFormats()}
    return [(n, e) for n, e in FORMATS if e in w or (e == "jpg" and "jpeg" in w) or (e == "tiff" and "tif" in w)]


RETRO_EXTS = {"iff", "ilbm", "lbm", "koa", "kla"}          # 1.7: grafiki Amigi i C64 (retroimg.py)


def is_retro(path):
    from . import retroimg
    try:
        return retroimg.sniff(path) == "ilbm" or retroimg.is_koala(path)
    except OSError:
        return False


def is_image(path):
    ext = Path(path).suffix[1:].lower()
    if ext in readable_exts():
        return True
    if ext in RETRO_EXTS or not ext or Path(path).name.lower()[1:4] == "pic":
        return is_retro(path)
    return False


def read_image(src, auto_transform=True):
    """QImage z pliku: zwykłe formaty przez Qt, IFF ILBM i Koala przez retroimg (1.7)."""
    if is_retro(src):
        from . import retroimg
        try:
            img = retroimg.load_retro_qimage(src)
        except (ValueError, IndexError) as e:
            raise OSError(str(e))
        if img is None or img.isNull():
            raise OSError("nie udało się odczytać obrazka")
        return img
    r = QImageReader(src)
    r.setAutoTransform(auto_transform)
    img = r.read()
    if img.isNull():
        raise OSError(r.errorString())
    return img


class ImageConvertDialog(QDialog):
    def __init__(self, win, paths):
        super().__init__(win)
        self.win = win
        self.paths = [p for p in paths if os.path.isfile(p) and is_image(p)]
        self.setWindowTitle(f"Konwersja grafik – {len(self.paths)} plików")
        self.setMinimumWidth(560)

        self.fmt = QComboBox()
        for name, ext in writable():
            self.fmt.addItem(name, ext)
        self.fmt.currentIndexChanged.connect(self._fmt_changed)
        self.quality = QSlider(Qt.Horizontal)
        self.quality.setRange(1, 100)
        self.quality.setValue(85)
        self.q_lbl = QLabel()
        self.quality.valueChanged.connect(self._q_text)
        qr = QHBoxLayout()
        qr.addWidget(self.quality, 1)
        qr.addWidget(self.q_lbl)
        self.q_row = QWidget()
        self.q_row.setLayout(qr)
        qr.setContentsMargins(0, 0, 0, 0)
        self.bg = QCheckBox("Przezroczystość na białe tło (JPG/BMP nie mają przezroczystości)")
        self.bg.setChecked(True)

        # --- rozmiar
        self.r_none = QRadioButton("Bez zmiany")
        self.r_pct = QRadioButton("Procent:")
        self.r_box = QRadioButton("Zmieść w:")
        self.r_exact = QRadioButton("Dokładnie:")
        self.r_none.setChecked(True)
        self.pct = QSpinBox()
        self.pct.setRange(1, 1000)
        self.pct.setValue(50)
        self.pct.setSuffix(" %")
        self.w = QSpinBox()
        self.h = QSpinBox()
        for s, v in ((self.w, 1920), (self.h, 1080)):
            s.setRange(1, 50000)
            s.setValue(v)
            s.setSuffix(" px")
        self.preset = QComboBox()
        self.preset.addItem("— rozmiar —", None)
        for label, wh in (("4K 3840×2160", (3840, 2160)), ("Full HD 1920×1080", (1920, 1080)), ("HD 1280×720", (1280, 720)),
                          ("Web 1024×1024", (1024, 1024)), ("Discord/Avatar 512×512", (512, 512)), ("Miniatura 256×256", (256, 256))):
            self.preset.addItem(label, wh)
        self.preset.currentIndexChanged.connect(self._preset)
        self.no_upscale = QCheckBox("Nie powiększaj mniejszych zdjęć")
        self.no_upscale.setChecked(True)
        size_box = QVBoxLayout()
        size_box.addWidget(self.r_none)
        r1 = QHBoxLayout()
        r1.addWidget(self.r_pct)
        r1.addWidget(self.pct)
        r1.addStretch(1)
        size_box.addLayout(r1)
        r2 = QHBoxLayout()
        r2.addWidget(self.r_box)
        r2.addWidget(self.r_exact)
        r2.addWidget(self.w)
        r2.addWidget(QLabel("×"))
        r2.addWidget(self.h)
        r2.addWidget(self.preset)
        r2.addStretch(1)
        size_box.addLayout(r2)
        size_box.addWidget(self.no_upscale)

        # --- zapis
        self.dest = QComboBox()
        self.dest.addItem("Ten sam folder", "same")
        self.dest.addItem(f"Drugi panel ({win.other.path})", "other")
        self.dest.addItem("Podfolder „przekonwertowane”", "sub")
        self.dest.addItem("Wybrany folder…", "pick")
        self.dest.currentIndexChanged.connect(self._dest_changed)
        self.dest_path = ""
        self.suffix = QLineEdit("")
        self.suffix.setPlaceholderText("np. _mini (puste = ta sama nazwa)")
        self.overwrite = QCheckBox("Nadpisuj istniejące pliki")
        self.exif = QCheckBox("Obróć wg EXIF (zdjęcia z telefonu)")
        self.exif.setChecked(True)
        self.trash = QCheckBox("Po konwersji przenieś oryginały do kosza")

        form = QFormLayout()
        form.addRow("Format:", self.fmt)
        form.addRow("Jakość:", self.q_row)
        form.addRow("", self.bg)
        form.addRow("Rozdzielczość:", size_box)
        form.addRow("Zapisz do:", self.dest)
        form.addRow("Dopisek do nazwy:", self.suffix)
        for c in (self.exif, self.overwrite, self.trash):
            form.addRow("", c)
        self.bar = QProgressBar()
        self.bar.setRange(0, max(1, len(self.paths)))
        self.bar.setValue(0)
        self.info = QLabel(f"{len(self.paths)} plików, razem {human_size(sum(os.path.getsize(p) for p in self.paths))}")
        self.go = QPushButton("Konwertuj")
        self.go.setDefault(True)
        self.go.clicked.connect(self._start)
        close = QPushButton("Zamknij")
        close.clicked.connect(self.close)
        br = QHBoxLayout()
        br.addWidget(self.info, 1)
        br.addWidget(self.go)
        br.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.bar)
        lay.addLayout(br)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        last = win.config.get("imgconv_last") or {}
        i = self.fmt.findData(last.get("fmt", "jpg"))
        self.fmt.setCurrentIndex(max(0, i))
        self.quality.setValue(last.get("quality", 85))
        self._fmt_changed()
        self._q_text()

    def _q_text(self):
        ext = self.fmt.currentData()
        v = self.quality.value()
        if ext == "png":
            self.q_lbl.setText(f"kompresja {round((100 - v) / 11)} / 9 (bezstratna)")
        else:
            self.q_lbl.setText(f"{v} %")

    def _fmt_changed(self):
        ext = self.fmt.currentData()
        self.q_row.setEnabled(ext in ("jpg", "webp", "png", "avif", "heic", "tiff"))
        self.bg.setEnabled(ext in ("jpg", "bmp"))
        self._q_text()

    def _preset(self):
        wh = self.preset.currentData()
        if wh:
            self.w.setValue(wh[0])
            self.h.setValue(wh[1])
            if self.r_none.isChecked() or self.r_pct.isChecked():
                self.r_box.setChecked(True)

    def _dest_changed(self):
        if self.dest.currentData() == "pick":
            d = QFileDialog.getExistingDirectory(self, "Zapisz do", self.win.active.path)
            if d:
                self.dest_path = d
                self.dest.setItemText(3, f"Wybrany folder: {d}")
            else:
                self.dest.setCurrentIndex(0)

    def _target(self, src):
        p = Path(src)
        mode = self.dest.currentData()
        folder = {"same": p.parent, "other": Path(self.win.other.path), "sub": p.parent / "przekonwertowane",
                  "pick": Path(self.dest_path or p.parent)}[mode]
        folder.mkdir(parents=True, exist_ok=True)
        t = folder / f"{p.stem}{self.suffix.text()}.{self.fmt.currentData()}"
        if t.exists() and not self.overwrite.isChecked() and t != p:
            n = 2
            while (folder / f"{p.stem}{self.suffix.text()} ({n}).{self.fmt.currentData()}").exists():
                n += 1
            t = folder / f"{p.stem}{self.suffix.text()} ({n}).{self.fmt.currentData()}"
        return t

    def _new_size(self, s):
        w, h = s.width(), s.height()
        if self.r_pct.isChecked():
            nw, nh = round(w * self.pct.value() / 100), round(h * self.pct.value() / 100)
        elif self.r_box.isChecked():
            k = min(self.w.value() / w, self.h.value() / h)
            nw, nh = round(w * k), round(h * k)
        elif self.r_exact.isChecked():
            nw, nh = self.w.value(), self.h.value()
        else:
            return None
        if self.no_upscale.isChecked() and (nw > w or nh > h) and not self.r_exact.isChecked():
            return None
        return QSize(max(1, nw), max(1, nh))

    def _start(self):
        if self.timer.isActive():
            self.timer.stop()
            self.go.setText("Konwertuj")
            return
        if not self.paths:
            return
        self.win.config["imgconv_last"] = {"fmt": self.fmt.currentData(), "quality": self.quality.value()}
        self.win.config.save()
        self.i, self.ok, self.errors, self.saved = 0, 0, [], 0
        self.go.setText("Stop")
        self.timer.start(0)

    def _step(self):
        if self.i >= len(self.paths):
            self.timer.stop()
            self.go.setText("Konwertuj")
            self.win.refresh_panels()
            msg = f"Gotowe: {self.ok} z {len(self.paths)}"
            if self.saved:
                msg += f", {'oszczędność' if self.saved > 0 else 'przyrost'} {human_size(abs(self.saved))}"
            self.info.setText(msg)
            if self.errors:
                QMessageBox.warning(self, "Konwersja", "\n".join(self.errors[:15]))
            return
        src = self.paths[self.i]
        self.i += 1
        self.bar.setValue(self.i)
        try:
            img = read_image(src, self.exif.isChecked())
            ns = self._new_size(img.size())
            if ns:
                mode = Qt.IgnoreAspectRatio if self.r_exact.isChecked() else Qt.KeepAspectRatio
                smooth = Qt.FastTransformation if is_retro(src) else Qt.SmoothTransformation   # retro: ostre piksele
                img = img.scaled(ns, mode, smooth)
            ext = self.fmt.currentData()
            if ext in ("jpg", "bmp") and img.hasAlphaChannel() and self.bg.isChecked():
                bgimg = QImage(img.size(), QImage.Format_RGB32)
                bgimg.fill(Qt.white)
                from PySide6.QtGui import QPainter
                p = QPainter(bgimg)
                p.drawImage(0, 0, img)
                p.end()
                img = bgimg
            t = self._target(src)
            w = QImageWriter(str(t), b"jpeg" if ext == "jpg" else ext.encode())
            if ext == "png":
                w.setCompression(round((100 - self.quality.value()) / 11))
                w.setQuality(self.quality.value())
            else:
                w.setQuality(self.quality.value())
            w.setOptimizedWrite(True)
            if not w.write(img):
                raise OSError(w.errorString())
            self.ok += 1
            self.saved += os.path.getsize(src) - os.path.getsize(t)
            if self.trash.isChecked() and Path(t) != Path(src):
                from PySide6.QtCore import QFile
                QFile.moveToTrash(src)
        except OSError as e:
            self.errors.append(f"{Path(src).name}: {e}")
        self.info.setText(f"{self.i} / {len(self.paths)}: {Path(src).name}")

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)
