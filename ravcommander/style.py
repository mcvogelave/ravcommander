"""Wygląd: wbudowany ciemny motyw (kolory do zmiany w Opcjach) i czcionki."""
from PySide6.QtGui import QColor, QFont, QPalette

# Domyślne kolory wbudowanego motywu (wzorowane na referencji commander.png)
DEFAULT_COLORS = {
    "bg": "#1e1f22",       # tło list plików
    "bg2": "#26282c",      # tło okna, pasków i menu
    "fg": "#d6d6d6",       # tekst
    "accent": "#2d6cdf",   # zaznaczenie, aktywny panel
    "button": "#2e3035",   # przyciski
    "bar": "#2d9cdb",      # paski zajętości dysków
}
# Gotowe zestawy kolorów (Opcje → Kolory i czcionki → Gotowy zestaw), od 1.2
PRESETS = {
    "Grafit (domyślny)": dict(DEFAULT_COLORS),
    "Klasyczny commander (granat)": {"bg": "#0c1d4a", "bg2": "#14285e", "fg": "#e4e8f0", "accent": "#1aa3a3",
                                     "button": "#1c3270", "bar": "#38c0c0"},
    "Nord": {"bg": "#2e3440", "bg2": "#3b4252", "fg": "#e5e9f0", "accent": "#5e81ac",
             "button": "#434c5e", "bar": "#88c0d0"},
    "Dracula": {"bg": "#282a36", "bg2": "#21222c", "fg": "#f8f8f2", "accent": "#bd93f9",
                "button": "#44475a", "bar": "#ff79c6"},
    "Gruvbox": {"bg": "#282828", "bg2": "#32302f", "fg": "#ebdbb2", "accent": "#d79921",
                "button": "#3c3836", "bar": "#b8bb26"},
    "Solarized ciemny": {"bg": "#002b36", "bg2": "#073642", "fg": "#d0d8d8", "accent": "#268bd2",
                         "button": "#0a4050", "bar": "#2aa198"},
    "Garuda (fiolet)": {"bg": "#1b1826", "bg2": "#241f33", "fg": "#e2dcf0", "accent": "#8f5bd8",
                        "button": "#2f2842", "bar": "#c061cb"},
    "Zielony terminal": {"bg": "#0b0f0b", "bg2": "#121a12", "fg": "#b8f0b8", "accent": "#2e8b3e",
                         "button": "#1a261a", "bar": "#4fd16a"},
}

COLOR_NAMES = {
    "bg": "Tło listy plików", "bg2": "Tło okna i pasków", "fg": "Tekst",
    "accent": "Zaznaczenie i aktywny panel", "button": "Przyciski", "bar": "Paski zajętości dysków",
}

# zgodność ze starszym kodem
BG, BG2, FG, ACCENT = (DEFAULT_COLORS[k] for k in ("bg", "bg2", "fg", "accent"))


def colors_from(custom):
    c = dict(DEFAULT_COLORS)
    for k, v in (custom or {}).items():
        if k in c and QColor(v).isValid():
            c[k] = v
    return c


def _mix(a, b, t):
    """Kolor pomiędzy a i b (t = 0 → a, 1 → b)."""
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t)).name()


def dark_palette(colors=None):
    c = colors_from(colors)
    dim = _mix(c["bg"], c["fg"], 0.4)
    hl_text = "#000000" if QColor(c["accent"]).lightness() > 160 else "#ffffff"
    p = QPalette()
    for role, col in {
        QPalette.Window: c["bg2"], QPalette.WindowText: c["fg"], QPalette.Base: c["bg"],
        QPalette.AlternateBase: c["bg2"], QPalette.Text: c["fg"], QPalette.Button: c["button"],
        QPalette.ButtonText: c["fg"], QPalette.ToolTipBase: c["bg2"], QPalette.ToolTipText: c["fg"],
        QPalette.Highlight: c["accent"], QPalette.HighlightedText: hl_text, QPalette.PlaceholderText: dim,
        QPalette.Link: c["accent"], QPalette.Mid: _mix(c["bg"], c["fg"], 0.2),
    }.items():
        p.setColor(role, QColor(col))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(dim))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(dim))
    return p


def make_stylesheet(colors=None):
    c = colors_from(colors)
    bg, bg2, fg, acc, btn, bar = c["bg"], c["bg2"], c["fg"], c["accent"], c["button"], c["bar"]
    line = _mix(bg, fg, 0.12)        # cienkie linie
    frame = _mix(bg, fg, 0.17)       # ramki pól
    muted = _mix(bg, fg, 0.65)       # przygaszony tekst
    hover = _mix(btn, fg, 0.08)
    return f"""
QMainWindow, QMenuBar {{ background: {bg2}; }}
QToolBar {{ background: {bg2}; border: none; spacing: 2px; }}
QToolBar QToolButton {{ color: {fg}; padding: 2px 6px; }}
QTreeView, QListView {{ background: {bg}; border: none; outline: 0; }}
QTreeView::item {{ height: 20px; }}
QHeaderView::section {{ background: {bg2}; color: {muted}; border: none;
                        border-right: 1px solid {line}; padding: 2px 6px; }}
#FilePanel {{ border: 1px solid {line}; }}
#FilePanel[active="true"] {{ border: 1px solid {acc}; }}
#FilePanel[active="true"] #PathEdit {{ border: 1px solid {acc}; }}
#PathEdit {{ background: {bg}; border: 1px solid {frame}; padding: 4px 6px; }}
#DriveBar QToolButton {{ padding: 0 3px; }}
#Favorites {{ background: {bg2}; border: none; }}
#Favorites::item {{ padding: 2px 0; }}
QProgressBar {{ background: {frame}; border: none; }}
QProgressBar::chunk {{ background: {bar}; }}
QProgressBar[full="true"]::chunk {{ background: #e5424d; }}
#FnButtons QPushButton {{ background: {btn}; border: 1px solid {frame}; padding: 4px 8px;
                         text-align: left; }}
#FnButtons QPushButton:hover {{ background: {hover}; }}
#FnButtons QPushButton:pressed {{ background: {acc}; }}
QStatusBar {{ background: {bg2}; color: {muted}; }}
"""


STYLESHEET = make_stylesheet()

# Drobne poprawki układu, niezależne od motywu
BASE_STYLESHEET = """
#FilePanel { border: 1px solid palette(mid); }
#FilePanel[active="true"] { border: 1px solid palette(highlight); }
#FnButtons QPushButton { padding: 4px 8px; text-align: left; }
QProgressBar[full="true"]::chunk { background: #e5424d; }
"""


def font_from(text):
    """Czcionka zapisana w configu (QFont.toString) albo None."""
    if not text:
        return None
    f = QFont()
    return f if f.fromString(text) else None


def _list_font_css(text):
    f = font_from(text)
    if f is None:
        return ""
    fam = f.family().replace('"', "")
    size = f.pointSizeF() if f.pointSizeF() > 0 else 10
    weight = max(100, min(900, round(int(f.weight()) / 100) * 100))
    style = "italic" if f.italic() else "normal"
    return (f'\n#FilePanel QTreeView, #FilePanel QListView {{ font-family: "{fam}"; font-size: {size:g}pt; '
            f"font-weight: {weight}; font-style: {style}; }}\n")


def apply_theme(theme, colors=None, font=None, list_font=None):
    """'system' = styl i kolory KDE (Breeze), 'dark' = wbudowany ciemny motyw (z własnymi kolorami).
    font = czcionka całego programu, list_font = czcionka list plików (tekst z QFont.toString, "" = systemowa)."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if not hasattr(app, "_rc_system"):
        app._rc_system = (app.style().name(), app.palette(), app.font())
    if theme == "dark":
        app.setStyle("Fusion")
        app.setPalette(dark_palette(colors))
        css = make_stylesheet(colors)
    else:
        app.setStyle(app._rc_system[0])
        app.setPalette(app._rc_system[1])
        css = BASE_STYLESHEET
    app.setFont(font_from(font) or app._rc_system[2])
    app.setStyleSheet(css + _list_font_css(list_font))


def apply_look(config):
    """Wygląd według ustawień programu."""
    apply_theme(config["theme"], config.get("theme_colors"), config.get("font"), config.get("list_font"))
