"""Menu widoku panelu (jak przycisk widoku w Dolphinie) i krótkie menu „Uszereguj według”."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMenu, QToolButton, QWidget, QWidgetAction

from .filepanel import VIEW_ICONS, VIEW_MODES

SORT_COLUMNS = [(0, "Nazwa", "view-sort-ascending-name"), (1, "Rozmiar", None),
                (3, "Ostatnio zmieniany", "view-calendar"), (2, "Rodzaj", None)]


def _radio(menu, group, text, checked, slot, icon=None):
    a = QAction(QIcon.fromTheme(icon) if icon else QIcon(), text, menu, checkable=True)
    a.setChecked(checked)
    a.triggered.connect(slot)
    group.addAction(a)
    menu.addAction(a)
    return a


def _check(menu, text, checked, slot):
    a = menu.addAction(text)
    a.setCheckable(True)
    a.setChecked(checked)
    a.toggled.connect(slot)
    return a


def fill_sort_menu(panel, menu, short=False):
    """Uszereguj według: kolumna, A-Z / Z-A, najpierw katalogi (i ukryte na końcu w pełnej wersji)."""
    menu.clear()
    st = panel.sort_state
    g = QActionGroup(menu)
    cols = SORT_COLUMNS[:3] if short else SORT_COLUMNS
    for col, text, _icon in cols:
        _radio(menu, g, text, st["col"] == col, lambda _=False, c=col: panel.set_sort(col=c))
    menu.addSeparator()
    g2 = QActionGroup(menu)
    _radio(menu, g2, "A-Z" if st["col"] in (0, 2) else "Rosnąco", not st["desc"],
           lambda: panel.set_sort(desc=False))
    _radio(menu, g2, "Z-A" if st["col"] in (0, 2) else "Malejąco", st["desc"],
           lambda: panel.set_sort(desc=True))
    menu.addSeparator()
    _check(menu, "Najpierw katalogi", st["dirs_first"], lambda on: panel.set_sort(dirs_first=on))
    if not short:
        _check(menu, "Pliki ukryte jako ostatnie", st["hidden_last"], lambda on: panel.set_sort(hidden_last=on))


class _ZoomRow(QWidget):
    """Wiersz „Powiększenie  [−] [◯] [+]” – menu nie zamyka się po kliknięciu."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        lay = QHBoxLayout(self)
        lay.setContentsMargins(28, 2, 8, 2)
        lay.addWidget(QLabel("Powiększenie"), 1)
        self.out = self._btn("zoom-out", "−", "Pomniejsz (Ctrl+-, Ctrl+kółko)", lambda: panel.zoom(-1))
        self.reset = self._btn("zoom-original", "◯", "Domyślny rozmiar (Ctrl+0)", panel.zoom_reset)
        self.inn = self._btn("zoom-in", "+", "Powiększ (Ctrl++, Ctrl+kółko)", lambda: panel.zoom(1))
        for b in (self.out, self.reset, self.inn):
            lay.addWidget(b)
        panel.view_changed.connect(self.update_state)
        self.update_state()

    def _btn(self, icon, text, tip, slot):
        b = QToolButton()
        b.setIcon(QIcon.fromTheme(icon))
        if b.icon().isNull():
            b.setText(text)
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.clicked.connect(slot)
        return b

    def update_state(self):
        try:
            can_out, can_in = self.panel.zoom_limits()
            self.out.setEnabled(can_out)
            self.inn.setEnabled(can_in)
        except RuntimeError:      # wiersz już usunięty razem z menu
            pass


def fill_view_menu(win, panel, menu):
    menu.clear()
    g = QActionGroup(menu)
    keys = {"icons": "Ctrl+2", "compact": "Ctrl+3", "details": "Ctrl+1", "preview": "Ctrl+4"}
    for mode, text in VIEW_MODES.items():
        a = _radio(menu, g, text, panel.view_mode == mode,
                   lambda _=False, m=mode: (win.set_active(panel), win.set_view(m))
                   if win.active is panel or not panel.is_preview else (panel.set_view(m), win.set_active(panel)),
                   VIEW_ICONS[mode])
        a.setShortcut(keys[mode])
        a.setShortcutContext(Qt.WidgetShortcut)      # tylko podpowiedź; działa skrót z menu Widok
    menu.addSeparator()
    wa = QWidgetAction(menu)
    wa.setDefaultWidget(_ZoomRow(panel))
    menu.addAction(wa)
    sub = menu.addMenu(QIcon.fromTheme("view-sort"), "Uszereguj według")
    fill_sort_menu(panel, sub)
    menu.addSeparator()
    menu.addAction(win.act_hidden)
    menu.addSeparator()
    menu.addAction(QIcon.fromTheme("edit-undo"), "Przywróć domyślne", panel.reset_view)


def make_view_button(win, panel, side):
    """Przycisk na górnym pasku: ikona i nazwa aktualnego widoku panelu + rozwijane menu."""
    b = QToolButton()
    b.setPopupMode(QToolButton.InstantPopup)
    b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    b.setAutoRaise(True)
    b.setFocusPolicy(Qt.NoFocus)
    m = QMenu(b)
    m.aboutToShow.connect(lambda: fill_view_menu(win, panel, m))
    b.setMenu(m)
    b.setToolTip(f"Widok {'lewego' if side == 'l' else 'prawego'} panelu: tryb, powiększenie, sortowanie"
                 "\nPrzeciągnij, żeby przestawić")
    update_view_button(b, panel, side)
    return b


def update_view_button(b, panel, side):
    b.setIcon(QIcon.fromTheme(VIEW_ICONS[panel.view_mode]))
    b.setText(f"{VIEW_MODES[panel.view_mode]} {'L' if side == 'l' else 'P'}")
