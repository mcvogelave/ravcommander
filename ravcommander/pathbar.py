"""Pasek ścieżki z „okruszkami” (od 1.3), jak w Dolphinie.

Każdy folder ścieżki to przycisk (kliknięcie = przejście, środkowy przycisk = nowa zakładka),
strzałka „›” między nimi rozwija listę podfolderów. Kliknięcie w puste miejsce paska, Ctrl+L
albo F6 w pasku przełącza na zwykłe pole tekstowe (Esc albo opuszczenie pola wraca do okruszków).
Gdy ścieżka się nie mieści, początkowe foldery chowają się pod przyciskiem „«”.

Przycisk ▾ na końcu i Alt+↓ w liście plików pokazują historię folderów panelu
(jak w Total Commanderze), a pod nią ostatnie miejsca z całego programu.
"""
import os
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QSizePolicy, QStackedWidget, QToolButton, QWidget

MAX_SUBDIRS = 300
HISTORY_ITEMS = 25


class _Crumbs(QFrame):
    """Pole z przyciskami folderów. Kliknięcie w puste miejsce = edycja ścieżki."""

    def __init__(self, bar):
        super().__init__()
        self.bar = bar
        self.setObjectName("PathEdit")                 # ten sam wygląd co pole ścieżki (style.py)
        self.setFrameShape(QFrame.StyledPanel)
        self.setAutoFillBackground(True)
        self.setBackgroundRole(self.palette().ColorRole.Base)
        self.setCursor(Qt.IBeamCursor)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(60)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(2, 0, 2, 0)
        self.lay.setSpacing(0)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.bar.edit_mode(select_all=True)
        super().mousePressEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.bar._fit)


class PathBar(QWidget):
    def __init__(self, panel, edit):
        super().__init__()
        self.panel = panel
        self.edit = edit
        self.enabled = True
        self.stack = QStackedWidget()
        self.stack.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.crumbs = _Crumbs(self)
        self.stack.addWidget(self.crumbs)
        self.stack.addWidget(edit)
        self.btn_hist = QToolButton()
        self.btn_hist.setArrowType(Qt.DownArrow)
        self.btn_hist.setAutoRaise(True)
        self.btn_hist.setFocusPolicy(Qt.NoFocus)
        self.btn_hist.setToolTip("Historia folderów (Alt+↓)")
        self.btn_hist.clicked.connect(lambda: self.show_history())
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.stack, 1)
        lay.addWidget(self.btn_hist)
        self.setMinimumWidth(60)
        self._buttons = []          # [(przycisk folderu, strzałka albo None)]
        self._more = None
        edit.installEventFilter(self)
        edit.textChanged.connect(self._text_changed)
        self.stack.setCurrentWidget(self.crumbs)

    # ------------------------------------------------------------ tryby
    def set_crumbs_enabled(self, on):
        self.enabled = bool(on)
        if on and not self.edit.hasFocus():
            self.crumb_mode()
        elif not on:
            self.stack.setCurrentWidget(self.edit)

    def edit_mode(self, select_all=False):
        self.stack.setCurrentWidget(self.edit)
        self.edit.setFocus()
        if select_all:
            self.edit.selectAll()

    def crumb_mode(self):
        if not self.enabled:
            return
        self.rebuild()
        self.stack.setCurrentWidget(self.crumbs)

    def eventFilter(self, obj, e):
        if obj is self.edit:
            t = e.type()
            if t == QEvent.FocusIn:
                self.stack.setCurrentWidget(self.edit)
            elif t == QEvent.FocusOut and self.enabled:
                QTimer.singleShot(0, self._leave_edit)
            elif t == QEvent.KeyPress and e.key() == Qt.Key_Escape:
                self.edit.setText(self.panel._shown_text())
                self.panel.focus_view()
                return True
            elif t == QEvent.KeyPress and e.key() == Qt.Key_Down and e.modifiers() & Qt.AltModifier:
                self.show_history()
                return True
        elif e.type() == QEvent.MouseButtonRelease and e.button() == Qt.MiddleButton and obj.property("rc_path"):
            self.panel.new_tab(obj.property("rc_path"))     # środkowy przycisk = folder w nowej zakładce
            return True
        return super().eventFilter(obj, e)

    def _leave_edit(self):
        if self.edit.hasFocus() or not self.enabled:
            return
        self.edit.setText(self.panel._shown_text())
        self.crumb_mode()

    def _text_changed(self, _t):
        if self.stack.currentWidget() is self.crumbs:
            self.rebuild()

    # ------------------------------------------------------------ okruszki
    def _parts(self):
        """[(podpis, pełna ścieżka)] dla tekstu z pola ścieżki."""
        text = self.edit.text()
        if not text.startswith("/"):
            return [(text, text)] if text else []
        parts = [("/", "/")]
        home = str(Path.home())
        acc = ""
        for name in [p for p in text.split("/") if p]:
            acc += "/" + name
            parts.append((name, acc))
        if text == home or text.startswith(home + "/"):     # katalog domowy jako jeden przycisk „Dom”
            n = home.count("/") + 1
            parts = [("⌂ " + Path(home).name, home)] + parts[n:]
        return parts

    def rebuild(self):
        lay = self.crumbs.lay
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        self._buttons = []
        self._more = QToolButton()
        self._more.setText("«")
        self._more.setAutoRaise(True)
        self._more.setFocusPolicy(Qt.NoFocus)
        self._more.setToolTip("Foldery wyżej")
        self._more.setPopupMode(QToolButton.InstantPopup)
        self._more.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0; }")
        self._more.hide()
        lay.addWidget(self._more)
        parts = self._parts()
        for i, (label, full) in enumerate(parts):
            b = QToolButton()
            b.setText(label if label != "/" else "")
            if label == "/":
                b.setIcon(QIcon.fromTheme("drive-harddisk-root", QIcon.fromTheme("drive-harddisk")))
                if b.icon().isNull():
                    b.setText("/")
                b.setToolTip("/")
            else:
                b.setToolTip(full)
            b.setAutoRaise(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.ArrowCursor)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            if i == len(parts) - 1:
                f = b.font()
                f.setBold(True)
                b.setFont(f)
            b.clicked.connect(lambda _=False, p=full: self._go(p))
            b.installEventFilter(self)
            b.setProperty("rc_path", full)
            arrow = None
            if full.startswith("/"):
                arrow = QToolButton()
                arrow.setText("›")
                arrow.setAutoRaise(True)
                arrow.setFocusPolicy(Qt.NoFocus)
                arrow.setCursor(Qt.ArrowCursor)
                arrow.setToolTip("Podfoldery")
                arrow.clicked.connect(lambda _=False, p=full, a=arrow: self._subdirs_menu(p, a))
            lay.addWidget(b)
            if arrow is not None and i < len(parts) - 1:
                lay.addWidget(arrow)
            elif arrow is not None:
                lay.addWidget(arrow)          # strzałka za ostatnim folderem: jego podfoldery
            self._buttons.append((b, arrow))
        lay.addStretch(1)
        QTimer.singleShot(0, self._fit)

    def _fit(self):
        """Chowa początkowe foldery, gdy ścieżka się nie mieści."""
        if not self._buttons or self._more is None:
            return
        try:
            avail = self.crumbs.contentsRect().width() - 8
        except RuntimeError:
            return
        widths = [b.sizeHint().width() + (a.sizeHint().width() if a else 0) for b, a in self._buttons]
        more_w = self._more.sizeHint().width()
        hidden = 0
        while hidden < len(widths) - 1 and sum(widths[hidden:]) + (more_w if hidden else 0) > avail:
            hidden += 1
        menu = QMenu(self._more)
        for i, (b, a) in enumerate(self._buttons):
            vis = i >= hidden
            b.setVisible(vis)
            if a:
                a.setVisible(vis)
            if not vis:
                p = b.property("rc_path")
                menu.addAction(QIcon.fromTheme("folder"), p, lambda p=p: self._go(p))
        self._more.setMenu(menu if hidden else None)
        self._more.setVisible(bool(hidden))

    def _go(self, path):
        self.panel.set_path(path)
        self.panel.focus_view()

    def _real(self, shown):
        """Ścieżka na dysku dla ścieżki z paska (w archiwum pasek pokazuje „/…/paczka.zip/w/środku”)."""
        if os.path.isdir(shown):
            return shown
        cur_shown, cur = self.panel._shown_text(), self.panel.path
        if cur_shown == shown:
            return cur
        if cur_shown.startswith(shown + "/"):
            up = cur_shown[len(shown) + 1:].count("/") + 1
            return str(Path(cur).parents[up - 1])
        return shown

    def _subdirs_menu(self, path, anchor):
        m = QMenu(self)
        real = self._real(path)
        try:
            show_hidden = getattr(self.panel, "show_hidden", False)
            names = sorted((e.name for e in os.scandir(real)
                            if e.is_dir() and (show_hidden or not e.name.startswith("."))), key=str.casefold)
        except OSError as err:
            m.addAction(f"Brak dostępu: {err.strerror}").setEnabled(False)
            names = []
        cur = self.panel._shown_text()
        for n in names[:MAX_SUBDIRS]:
            full = os.path.join(path, n)
            a = m.addAction(QIcon.fromTheme("folder"), n, lambda p=full: self._go(p))
            if cur == full or cur.startswith(full + "/"):
                f = a.font()
                f.setBold(True)
                a.setFont(f)
        if len(names) > MAX_SUBDIRS:
            m.addAction(f"… i {len(names) - MAX_SUBDIRS} więcej").setEnabled(False)
        if not names and m.isEmpty():
            m.addAction("(brak podfolderów)").setEnabled(False)
        m.exec(anchor.mapToGlobal(QPoint(0, anchor.height())))

    # ------------------------------------------------------------ historia (Alt+↓)
    def history(self):
        p = self.panel
        seen, out = {p.path}, []
        for x in list(reversed(p.back_stack)) + list(p.fwd_stack):
            if x and x not in seen:
                seen.add(x)
                out.append(x)
        recent = []
        win = p.window()
        cfg = getattr(win, "config", None)
        for x in (cfg.get("recent_dirs") if cfg else None) or []:
            if x and x not in seen and os.path.isdir(x):
                seen.add(x)
                recent.append(x)
        return out[:HISTORY_ITEMS], recent[:15]

    def show_history(self):
        from . import archive
        hist, recent = self.history()
        m = QMenu(self)
        m.setToolTipsVisible(True)
        if hist:
            m.addSection("Historia panelu")
            for x in hist:
                a = m.addAction(QIcon.fromTheme("folder"), archive.display(x), lambda p=x: self._go(p))
                a.setToolTip(x)
        if recent:
            m.addSection("Ostatnie miejsca")
            for x in recent:
                m.addAction(QIcon.fromTheme("document-open-recent", QIcon.fromTheme("folder")), x,
                            lambda p=x: self._go(p))
        if m.isEmpty():
            m.addAction("(historia jest pusta)").setEnabled(False)
        m.exec(self.mapToGlobal(QPoint(0, self.height())))
