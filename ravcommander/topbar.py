"""Górny pasek: ulubione programy + przełączniki widoku, z przestawianiem myszą.

- przeciągnij przycisk (albo separator) w inne miejsce paska, żeby go przestawić,
- prawy przycisk myszy na pasku: dodaj separator w tym miejscu, usuń separator / program,
  przywróć domyślny układ.

Układ zapisuje się w config.json jako lista kluczy, np.
    ["prog:p1", "prog:p2", "add", "sep", "view:fav", "view:drives_l", ...]
"""
import itertools

from PySide6.QtCore import QMimeData, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QDrag, QIcon
from PySide6.QtWidgets import QApplication, QFrame, QMenu, QToolBar, QToolButton, QWidget

MIME = "application/x-ravcommander-button"     # wspólny dla górnego paska i pasków nawigacji paneli (1.2)
NAV_KEYS = ["back", "fwd", "up", "home", "path", "equal"]
# przyciski nawigacji przeniesione na górny pasek działają na aktywny panel
NAV_TOP = {
    "nav:back": ("go-previous", "Wstecz", lambda w: w.active.go_back()),
    "nav:fwd": ("go-next", "Dalej", lambda w: w.active.go_forward()),
    "nav:up": ("go-up", "W górę", lambda w: w.active.go_up()),
    "nav:home": ("go-home", "Dom", lambda w: w.active.set_path(str(__import__("pathlib").Path.home()))),
    "nav:equal": ("view-split-left-right", "50/50", lambda w: w.equalize_panels()),
}
VIEW_KEYS = ["view:fav", "view:drives_l", "view:drives_r", "view:tabs_l", "view:tabs_r", "sep", "view:mode_l", "view:mode_r"]


def parse_mime(e):
    """(pasek źródłowy, indeks, klucz) z przeciąganego przycisku albo None."""
    md = e.mimeData()
    if not md.hasFormat(MIME):
        return None
    try:
        bar, idx, key = bytes(md.data(MIME)).decode().split("|", 2)
        return bar, int(idx), key
    except ValueError:
        return None


def start_button_drag(win, w, bar, idx, key):
    """Przeciąganie przycisku między górnym paskiem a paskami nawigacji paneli.
    Paski przebudowujemy dopiero po zakończeniu QDrag.exec() (przycisk-źródło musi wtedy istnieć)."""
    drag = QDrag(w)
    md = QMimeData()
    md.setData(MIME, f"{bar}|{idx}|{key}".encode())
    drag.setMimeData(md)
    drag.setPixmap(w.grab())
    drag.setHotSpot(QPoint(w.width() // 2, w.height() // 2))
    drag.exec(Qt.MoveAction)
    QTimer.singleShot(0, win.apply_button_moves)


class DragButtonsFilter:
    """Wspólna obsługa myszy przycisków, które da się przeciągać (górny pasek i paski nawigacji)."""

    def drag_filter(self, obj, e, start):
        t = e.type()
        menu_btn = isinstance(obj, QToolButton) and obj.popupMode() == QToolButton.InstantPopup and obj.menu()
        if t == e.Type.MouseButtonPress and e.button() == Qt.LeftButton:
            self._press = (obj, e.position().toPoint())
            if menu_btn:
                return True          # menu otwieramy przy puszczeniu, żeby dało się też przeciągać
        elif t == e.Type.MouseButtonRelease and menu_btn and self._press and self._press[0] is obj:
            self._press = None
            obj.showMenu()
            return True
        elif t == e.Type.MouseMove and self._press and self._press[0] is obj and e.buttons() & Qt.LeftButton:
            if (e.position().toPoint() - self._press[1]).manhattanLength() >= QApplication.startDragDistance():
                self._press = None
                if isinstance(obj, QToolButton):
                    obj.setDown(False)
                start(obj)
                return True
        elif t == e.Type.MouseButtonRelease:
            self._press = None
        return False


class TopScroll(QWidget):
    """Górny pasek w ramce przewijanej w lewo i prawo (kółko myszy albo strzałki na brzegach),
    gdy ikon jest więcej, niż mieści się w oknie."""

    def __init__(self, bar):
        from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QSizePolicy
        super().__init__()
        self.bar = bar
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.area = QScrollArea()
        self.area.setWidget(bar)
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setMinimumWidth(0)
        self.area.wheelEvent = self._wheel
        self.btn_l = self._arrow("go-previous", "◀", -1)
        self.btn_r = self._arrow("go-next", "▶", 1)
        lay.addWidget(self.btn_l)
        lay.addWidget(self.area, 1)
        lay.addWidget(self.btn_r)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(0)
        self.area.horizontalScrollBar().rangeChanged.connect(lambda *_: self.update_arrows())
        self.area.horizontalScrollBar().valueChanged.connect(lambda *_: self.update_arrows())

    def _arrow(self, icon, text, d):
        b = QToolButton()
        b.setIcon(QIcon.fromTheme(icon))
        if b.icon().isNull():
            b.setText(text)
        b.setAutoRaise(True)
        b.setAutoRepeat(True)
        b.setAutoRepeatInterval(40)
        b.setFocusPolicy(Qt.NoFocus)
        b.setToolTip("Przewiń pasek (albo kółko myszy nad paskiem)")
        b.clicked.connect(lambda: self.scroll_by(d * 40))
        b.hide()
        return b

    def scroll_by(self, dx):
        sb = self.area.horizontalScrollBar()
        sb.setValue(sb.value() + dx)

    def _wheel(self, e):
        d = e.angleDelta()
        delta = d.y() if abs(d.y()) >= abs(d.x()) else d.x()
        self.scroll_by(-delta // 2)
        e.accept()

    def update_arrows(self):
        sb = self.area.horizontalScrollBar()
        over = sb.maximum() > 0
        self.btn_l.setVisible(over)
        self.btn_r.setVisible(over)
        self.btn_l.setEnabled(sb.value() > 0)
        self.btn_r.setEnabled(sb.value() < sb.maximum())
        h = self.bar.sizeHint().height()
        if self.area.height() != h:
            self.area.setFixedHeight(h)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.update_arrows)


class Separator(QFrame):
    """Pionowa kreska, którą można przeciągać jak przycisk."""

    def __init__(self):
        super().__init__()
        self.setFrameShape(QFrame.VLine)
        self.setFrameShadow(QFrame.Sunken)
        self.setFixedWidth(12)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Separator – przeciągnij, żeby przesunąć; prawy przycisk – usuń")


class TopBar(DragButtonsFilter, QToolBar):
    order_changed = Signal(list)

    def __init__(self, win):
        super().__init__("Pasek główny")
        self.win = win
        self.setObjectName("TopBar")
        self.setMovable(False)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.items = []           # [(klucz, widget)]
        self.order = []
        self._press = None
        self._pending = None      # nowa kolejność do zastosowania po zakończeniu przeciągania
        self._indicator = QFrame(self)
        self._indicator.setFrameShape(QFrame.VLine)
        self._indicator.setLineWidth(2)
        self._indicator.setStyleSheet("color: palette(highlight); background: palette(highlight);")
        self._indicator.hide()

    # ------------------------------------------------------------ układ
    def default_order(self):
        return [f"prog:{p['id']}" for p in self.win.config["programs"]] + ["add", "sep"] + VIEW_KEYS

    def normalize(self, order):
        progs = {f"prog:{p['id']}" for p in self.win.config["programs"]}
        elsewhere = self.win.keys_in_navs() if hasattr(self.win, "keys_in_navs") else set()
        progs -= elsewhere
        known = progs | {"add"} | {k for k in VIEW_KEYS if k != "sep"}
        known -= elsewhere
        out, seen = [], set()
        expanded = []
        for k in order or self.default_order():      # starszy klucz: jeden przełącznik zakładek
            k = {"view:details": "view:mode_l", "view:icons": "view:mode_r"}.get(k, k)   # dawne przyciski widoku
            expanded += ["view:tabs_l", "view:tabs_r"] if k == "view:tabs" else [k]
        for k in expanded:
            if k == "sep" or ((k in known or k in NAV_TOP) and k not in seen):
                out.append(k)
                seen.add(k)
        # nowe programy przed "Dodaj", brakujące przełączniki na końcu
        missing_progs = [k for k in sorted(progs) if k not in seen]
        if missing_progs:
            at = out.index("add") if "add" in out else len(out)
            out[at:at] = missing_progs
        out += [k for k in known - progs if k not in seen]
        # bez separatorów na brzegach i podwójnych
        clean = []
        for k in out:
            if k == "sep" and (not clean or clean[-1] == "sep"):
                continue
            clean.append(k)
        while clean and clean[-1] == "sep":
            clean.pop()
        return clean

    def rebuild(self, order=None):
        self.order = self.normalize(order if order is not None else self.order)
        self.clear()
        for _k, w in self.items:
            w.deleteLater()
        self.items = []
        progs = {f"prog:{p['id']}": p for p in self.win.config["programs"]}
        for key in self.order:
            w = self._make(key, progs)
            if w is None:
                continue
            w.installEventFilter(self)
            self.addWidget(w)
            self.items.append((key, w))
        self._indicator.raise_()
        # pełna szerokość, a nie „>>”: pasek przewija się w TopScroll (kółko myszy, strzałki)
        self.layout().activate()
        self.setMinimumWidth(self.sizeHint().width())
        if isinstance(self.parent(), QWidget):
            QTimer.singleShot(0, lambda: getattr(self.window(), "top_scroll", None)
                              and self.window().top_scroll.update_arrows())

    def _tool(self, icon, text, tip, under=False):
        b = QToolButton()
        b.setIcon(icon)
        b.setText(text)
        b.setToolTip(tip + "\nPrzeciągnij, żeby przestawić")
        b.setAutoRaise(True)
        b.setFocusPolicy(Qt.NoFocus)
        b.setIconSize(QSize(24, 24) if under else QSize(20, 20))
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon if under else Qt.ToolButtonTextBesideIcon)
        return b

    def update_view_buttons(self):
        from .viewmenu import update_view_button
        extra = [kw for p in (self.win.left, self.win.right) for kw in getattr(p.nav, "entries", [])]
        for k, w in list(self.items) + extra:
            if k in ("view:mode_l", "view:mode_r"):
                side = k[-1]
                update_view_button(w, self.win.left if side == "l" else self.win.right, side)

    def _make(self, key, progs):
        if key == "sep":
            return Separator()
        if key == "add":
            b = self._tool(QIcon.fromTheme("list-add"), "Dodaj", "Dodaj ulubiony program", under=True)
            b.clicked.connect(self.win.add_program)
            return b
        if key.startswith("prog:"):
            p = progs.get(key)
            if not p:
                return None
            icon = QIcon.fromTheme(p.get("icon") or "application-x-executable",
                                   QIcon.fromTheme("application-x-executable"))
            tip = p["cmd"]
            if self.win.config.get("drop_on_programs"):
                tip += "\nUpuść tu pliki, żeby je otworzyć w tym programie"
                b = self._tool(icon, p["name"], tip, under=True)
                b.setAcceptDrops(True)
                b.setProperty("rc_prog", p.get("id"))
            else:
                b = self._tool(icon, p["name"], tip, under=True)
            b.clicked.connect(lambda _=False, pp=p: self.win.launch(pp))
            return b
        if key in NAV_TOP:
            icon, text, fn = NAV_TOP[key]
            b = self._tool(QIcon.fromTheme(icon), text, f"{text} (aktywny panel)")
            b.clicked.connect(lambda _=False, f=fn: f(self.win))
            return b
        if key in ("view:mode_l", "view:mode_r"):
            from .viewmenu import make_view_button
            side = key[-1]
            return make_view_button(self.win, self.win.left if side == "l" else self.win.right, side)
        act = self.win.view_actions.get(key)
        if act is None:
            return None
        b = self._tool(act.icon(), act.text(), act.toolTip() or act.text())
        b.setDefaultAction(act)
        return b

    # ------------------------------------------------------------ przeciąganie
    def _drop_files(self, obj, e):
        """Pliki upuszczone na ulubiony program (opcja drop_on_programs). True = zdarzenie obsłużone."""
        pid = obj.property("rc_prog") if isinstance(obj, QToolButton) else None
        if not pid or not self.win.config.get("drop_on_programs"):
            return False
        t = e.type()
        if t == e.Type.DragLeave:                # 2.0: QDragLeaveEvent nie ma mimeData() (błąd z dziennika 1.9)
            obj.setDown(False)
            return True
        md = e.mimeData()
        files = [u.toLocalFile() for u in md.urls() if u.isLocalFile()] if md.hasUrls() else []
        if t in (e.Type.DragEnter, e.Type.DragMove):
            if files:
                e.setDropAction(Qt.CopyAction)
                e.accept()
                obj.setDown(True)
            else:
                e.ignore()
            return True
        if t == e.Type.Drop:
            obj.setDown(False)
            prog = next((p for p in self.win.config["programs"] if p.get("id") == pid), None)
            if prog and files:
                e.setDropAction(Qt.CopyAction)
                e.accept()
                QTimer.singleShot(0, lambda: self.win.launch(prog, files))
            return True
        return False

    def eventFilter(self, obj, e):
        t = e.type()
        if t in (e.Type.DragEnter, e.Type.DragMove, e.Type.DragLeave, e.Type.Drop) \
                and not (hasattr(e, "mimeData") and e.mimeData().hasFormat(MIME)) and self._drop_files(obj, e):
            return True
        if self.drag_filter(obj, e, self._start_drag):
            return True
        return super().eventFilter(obj, e)

    def _start_drag(self, w):
        idx = next(i for i, (_k, ww) in enumerate(self.items) if ww is w)
        start_button_drag(self.win, w, "top", idx, self.items[idx][0])

    def _insert_index(self, x):
        """Indeks wstawienia wg pozycji kursora (przed/za najbliższym elementem)."""
        for i, (_k, w) in enumerate(self.items):
            g = w.geometry()
            if x < g.center().x():
                return i
        return len(self.items)

    def _indicator_at(self, i):
        if not self.items:
            return
        if i < len(self.items):
            x = self.items[i][1].geometry().left() - 2
        else:
            x = self.items[-1][1].geometry().right() + 1
        h = self.items[0][1].geometry()
        self._indicator.setGeometry(x, h.top(), 3, max(h.height(), 24))
        self._indicator.show()
        self._indicator.raise_()

    @staticmethod
    def _program_files(e):
        """2.0: programy przeciągnięte na pasek (.desktop albo pliki wykonywalne) → [wpis paska, …]."""
        from .openwith import favorite_from_file
        md = e.mimeData()
        if md.hasFormat(MIME) or not md.hasUrls():
            return []
        out = []
        for u in md.urls():
            if u.isLocalFile() and (prog := favorite_from_file(u.toLocalFile())):
                out.append(prog)
        return out

    def _accepts(self, e):
        if (m := parse_mime(e)) and self.win.can_move_button(m[0], m[2], "top"):
            return True
        return bool(self._program_files(e))

    def dragEnterEvent(self, e):
        if self._accepts(e):
            e.setDropAction(Qt.CopyAction if self._program_files(e) else e.proposedAction())
            e.accept()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if not self._accepts(e):
            return e.ignore()
        self._indicator_at(self._insert_index(e.position().toPoint().x()))
        e.setDropAction(Qt.CopyAction if self._program_files(e) else e.proposedAction())
        e.accept()

    def dragLeaveEvent(self, e):
        self._indicator.hide()

    def dropEvent(self, e):
        self._indicator.hide()
        m = parse_mime(e)
        if not m:
            progs = self._program_files(e)
            if not progs:
                return e.ignore()
            at = self._insert_index(e.position().toPoint().x())
            e.setDropAction(Qt.CopyAction)
            e.accept()
            # po zakończeniu przeciągania (nie przebudowujemy paska w trakcie QDrag.exec())
            QTimer.singleShot(0, lambda: [self.win.add_program_entry(p, at + i, ask_name=len(progs) == 1)
                                          for i, p in enumerate(progs)])
            return
        dst = self._insert_index(e.position().toPoint().x())
        if self.win.queue_button_move(m[0], m[1], m[2], "top", dst):
            e.acceptProposedAction()
        else:
            e.ignore()

    def moved(self, src, dst):
        order = [k for k, _w in self.items]
        key = order.pop(src)
        if dst > src:
            dst -= 1
        order.insert(dst, key)
        return order

    # ------------------------------------------------------------ menu
    def _item_at(self, pos):
        for i, (k, w) in enumerate(self.items):
            if w.geometry().contains(pos):
                return i, k
        return None, None

    def _menu(self, pos):
        i, key = self._item_at(pos)
        at = self._insert_index(pos.x())
        m = QMenu(self)
        m.addAction(QIcon.fromTheme("list-add"), "Dodaj separator w tym miejscu",
                    lambda: self._apply(self._with_sep(at)))
        if key == "sep":
            m.addAction(QIcon.fromTheme("list-remove"), "Usuń ten separator",
                        lambda: self._apply([k for j, (k, _w) in enumerate(self.items) if j != i]))
        elif key and key.startswith("prog:"):
            prog = next(p for p in self.win.config["programs"] if f"prog:{p['id']}" == key)
            m.addAction(QIcon.fromTheme("list-remove"), f"Usuń „{prog['name']}” z paska",
                        lambda: self.win.remove_program(prog))
        m.addSeparator()
        m.addAction(QIcon.fromTheme("list-add"), "Dodaj ulubiony program…", self.win.add_program)
        m.addAction(QIcon.fromTheme("edit-undo"), "Przywróć domyślny układ paska",
                    lambda: self._apply(self.default_order()))
        m.exec(QCursor.pos())

    def _with_sep(self, at):
        order = [k for k, _w in self.items]
        order.insert(at, "sep")
        return order

    def _apply(self, order):
        QTimer.singleShot(0, lambda: (self.rebuild(order), self.order_changed.emit(self.order)))


def ensure_program_ids(programs):
    """Każdy program na pasku dostaje stały identyfikator (potrzebny do zapisu kolejności)."""
    used = {p["id"] for p in programs if p.get("id")}
    counter = itertools.count(1)
    for p in programs:
        if not p.get("id"):
            while (pid := f"p{next(counter)}") in used:
                pass
            p["id"] = pid
            used.add(pid)
