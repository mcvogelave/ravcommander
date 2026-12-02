"""Okno postępu dla pakowania, rozpakowywania i otwierania archiwów (od 1.2).

Wygląda jak okno kopiowania: tytuł, bieżące zadanie, pasek, czas, Anuluj. Gdy program nie
podaje procentów, pasek „mruga”, ale widać czas i nazwę zadania. Krótkie operacje (poniżej
0,3 s) nie pokazują okna wcale, żeby nic nie migało.
"""
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from .copyjob import fmt_time


class ProgressWin(QWidget):
    """API zgodne z tym, czego używaliśmy z QProgressDialog: setLabelText, setRange, setValue,
    canceled, close. Dodatkowo setDetail (mniejszy tekst pod paskiem)."""

    canceled = Signal()

    def __init__(self, parent, title, delay=300):
        super().__init__(parent, Qt.Window)
        self.setWindowTitle(f"{title} – Rav Commander")
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.resize(480, 0)
        lay = QVBoxLayout(self)
        self.head = QLabel(f"<b>{title}</b>")
        lay.addWidget(self.head)
        self.label = QLabel("")
        self.label.setMinimumWidth(0)
        self.label.setWordWrap(True)
        lay.addWidget(self.label)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        lay.addWidget(self.bar)
        self.info = QLabel(" ")
        lay.addWidget(self.info)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn = QPushButton(QIcon.fromTheme("dialog-cancel"), "Anuluj")
        self.btn.clicked.connect(self._cancel)
        row.addWidget(self.btn)
        lay.addLayout(row)
        self._t0 = time.monotonic()
        self._pct_t = None            # (czas, procent) początek liczenia pozostałego czasu
        self._detail = ""
        self._closed = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(500)
        if delay <= 0:
            self.show()
        else:
            QTimer.singleShot(delay, self, lambda: None if self._closed else self.show())

    # ---------------------------------------------------- API jak QProgressDialog
    def setLabelText(self, text):
        self.label.setText(text)
        self._pct_t = None

    def setRange(self, a, b):
        self.bar.setRange(a, b)
        self.bar.setTextVisible(b > a)

    def setValue(self, v):
        self.bar.setValue(int(v))
        if self.bar.maximum() > 0 and self._pct_t is None and v > 0:
            self._pct_t = (time.monotonic(), v)
        self._tick()

    def value(self):
        return self.bar.value()

    def setDetail(self, text):
        self._detail = text
        self._tick()

    def _tick(self):
        el = time.monotonic() - self._t0
        parts = [f"upłynęło {fmt_time(el)}"]
        v, mx = self.bar.value(), self.bar.maximum()
        if mx > 0 and self._pct_t and v > self._pct_t[1]:
            t0, v0 = self._pct_t
            rate = (v - v0) / max(0.001, time.monotonic() - t0)
            if rate > 0 and v < mx:
                parts.append(f"zostało ~{fmt_time((mx - v) / rate)}")
        if self._detail:
            parts.insert(0, self._detail)
        self.info.setText("   •   ".join(parts))

    def _cancel(self):
        self.btn.setEnabled(False)
        self.label.setText("Przerywam…")
        self.canceled.emit()

    def closeEvent(self, e):
        if not self._closed:          # krzyżyk okna = Anuluj
            e.ignore()
            if self.btn.isEnabled():
                self._cancel()
            return
        super().closeEvent(e)

    def close(self):
        self._closed = True
        self._timer.stop()
        return super().close()
