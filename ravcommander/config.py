"""Ustawienia programu zapisywane w ~/.config/rav-commander/config.json."""
import json
import os
import shutil
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "rav-commander"
CONFIG_FILE = CONFIG_DIR / "config.json"

# Domyślne ulubione programy (pokazywane tylko jeśli są zainstalowane).
DEFAULT_PROGRAMS = [
    {"name": "Terminal", "cmd": "konsole -e fish", "icon": "utilities-terminal"},
    {"name": "Edytor", "cmd": "kate", "icon": "accessories-text-editor"},
    {"name": "Kalkulator", "cmd": "kcalc", "icon": "accessories-calculator"},
    {"name": "Dolphin", "cmd": "dolphin %P", "icon": "system-file-manager"},
    {"name": "Firefox", "cmd": "firefox", "icon": "firefox"},
    {"name": "GIMP", "cmd": "gimp", "icon": "gimp"},
    {"name": "VLC", "cmd": "vlc", "icon": "vlc"},
    {"name": "Steam", "cmd": "steam", "icon": "steam"},
]

DEFAULTS = {
    "programs": None,          # None = użyj DEFAULT_PROGRAMS
    "places": [],              # miejsca tylko dla Rav Commandera: [{"label", "path", "icon"}] (globalne są w user-places.xbel)
    "show_hidden_places": False,
    "places_order": [],        # kolejność wpisów w Miejscach ustawiona myszą (tylko w RC)
    "section_order": {},       # kolejność wpisów w pozostałych sekcjach lewego panelu (Zdalne, Ostatnie, Urządzenia…)
    "custom_sections": [],     # własne sekcje lewego panelu: [{"title", "items": [{"label", "path", "icon"}]}]
    "drives_view": "full",
    "drive_names": "name",     # podpisy dysków: name / mount / device / uuid     # Urządzenia: "full" = wszystko, "short" = root i pozostałe dyski
    "drive_aliases": {},       # własne nazwy dysków tylko w RC: {"uuid:…" albo "mount:/ścieżka": "nazwa"}
    "drivebar_view": "full",   # pasek dysków: "full" = wszystkie, "short" = root i pozostałe dyski
    "browse_archives": True,   # Enter/dwuklik na archiwum (zip, 7z, rar, tar.*, iso…) = wejście jak do folderu
    "hover_info": True,        # informacja o pliku pod kursorem w pasku komunikatów
    "hex_compare_limit_mb": 1, # 1.4: porównanie hex pyta, gdy rozmiary różnią się bardziej (0 = nie pytaj)
    "hex_side_tab": 0,         # 1.5: edytor hex – ostatnia karta z prawej (0 zakładki, 1 disassembler)
    "hfs_macbinary": False,    # 1.4: pliki Maca z zasobami jako MacBinary (.bin)
    "confirm_image_write": True,   # 1.4: pytanie przed zapisem do .adf/.d64 (.hdf pyta zawsze)
    "confirm_archive_write": True, # 1.4: pytanie przed zapisem do ZIP/7z
    "servers": [],                 # 1.4: serwery SFTP/FTP {name, proto, host, port, user, path} – bez haseł
    "new_disk_last": "adf_ffs",    # 1.4: ostatni rodzaj nowej dyskietki
    "copy_queue": True,        # 1.4: kolejne kopiowania czekają na poprzednie (kolejka)
    "copy_buffer_mb": 4,       # wielkość porcji przy kopiowaniu (okno postępu)
    "recent_dirs": [],         # ostatnio odwiedzane foldery (sekcja „Ostatnie miejsca”)
    "show_favorites": True,
    "theme": "system",         # "system" = wygląd systemu (KDE), "dark" = wbudowany ciemny
    "terminal": "konsole --workdir %P -e fish",   # %P = folder aktywnego panelu
    "drop_on_programs": False, # upuszczenie plików na ulubiony program otwiera je w nim
    "theme_colors": None,      # własne kolory wbudowanego motywu: {"bg", "bg2", "fg", "accent", "button", "bar"}
    "font": "",                # czcionka programu (QFont.toString), "" = systemowa
    "list_font": "",           # czcionka list plików, "" = taka jak programu
    "thumbnails": True,        # miniatury obrazów (i z pamięci miniatur KDE) w widoku ikon
    "thumb_max_mb": 50,        # większych plików nie czytamy do miniatur
    "show_hidden": False,
    "left_drives": True,       # pasek dysków w lewym panelu
    "right_drives": True,      # pasek dysków w prawym panelu
    "confirm_overwrite": True, # pytaj przed nadpisaniem istniejącego pliku
    "confirm_copy": True,      # pytaj przed kopiowaniem (F5, przeciąganie)
    "confirm_move": True,      # pytaj przed przenoszeniem (F6, przeciąganie z Shift)
    "sort_new_items": True,    # 2.0: nowy katalog/plik od razu na miejscu wg sortowania (False = na dole listy)
    "confirm_trash": True,     # 1.3: pytaj przed przeniesieniem do kosza (usuwanie na zawsze pyta zawsze)
    "show_messages": True,     # pasek "Komunikaty systemowe" pod przyciskami
    "left_show_tabs": True,    # pasek zakładek w lewym panelu
    "right_show_tabs": True,   # pasek zakładek w prawym panelu
    "new_tab": "current",      # nowa zakładka: "current" = bieżący folder, "home" = katalog domowy
    "left_tabs": None, "left_tab": 0,     # zakładki z poprzedniej sesji
    "right_tabs": None, "right_tab": 0,
    "left_nav": None,          # kolejność paska nawigacji: back, fwd, up, home, path, equal
    "right_nav": None,
    "top_bar": None,           # kolejność górnego paska: "prog:<id>", "add", "sep", "view:..."
    "button_layout": None,     # None = domyślny; 6 rzędów × 7: id funkcji, null lub {"label","cmd","terminal","icon"}
    "button_rows": 2,          # ile rzędów przycisków widać (2–6, zmienia się uchwytem nad przyciskami)
    "context_menu": None,      # None = domyślne pozycje (actions.DEFAULT_CONTEXT_MENU)
    "left_path": str(Path.home()),
    "right_path": str(Path.home()),
    "left_view": "details",
    "right_view": "details",   # details / icons / compact
    "left_sort": None,         # {"col": 0 nazwa/1 rozmiar/2 rodzaj/3 data, "desc", "dirs_first", "hidden_last"}
    "right_sort": None,
    "left_zoom": None,         # poziom powiększenia osobno dla każdego trybu widoku
    "right_zoom": None,
    "menu_rev": 0,             # wersja domyślnego menu kontekstowego (nowe pozycje dla zapisanych menu)
    "geometry": None,
    "preview_geometry": None,  # położenie i rozmiar okna szybkiego podglądu (F3)
    "window_state": None,
    "splitter": None,
    "autoplay_audio": False,   # 1.3: podgląd sam odtwarza dźwięk
    "autoplay_video": False,   # 1.3: podgląd sam odtwarza filmy
    "favorites_locked": False, # 1.3: kłódka – stała szerokość lewego panelu
    "breadcrumbs": True,       # 1.3: ścieżka jako klikalne „okruszki” (False = zwykłe pole tekstowe)
    "viewer_3d": "",           # 1.3: przeglądarka obiektów 3D (%f = plik); puste = wykryj (f3d, flatpak…)
    "emulators": {},           # 1.3: polecenia emulatorów {"c64", "amiga", "amiga_hd", "amiga_model", "amiga_hd_model"}
    "pdf_view": "ciagly",      # 1.8: podgląd PDF – „ciagly” albo „strona” (jak djvu_view)
    "slideshow_seconds": 5,    # 1.8: pokaz slajdów – czas jednego obrazka
    "slideshow_random": False, # 1.8: pokaz slajdów w losowej kolejności
    "check_updates": False,    # 1.8: raz dziennie przy starcie sprawdź wersję na GitHubie
    "crash_restore": True,     # 1.9: po awarii zapytaj o przywrócenie ostatnich zakładek (recovery.py)
    "pack_last": None,         # ostatnie ustawienia okna pakowania          # szerokości: [panel ulubionych, lewy, prawy]
}


class Config(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        try:
            self.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        if "show_tabs" in self:                      # starsza wersja: jeden przełącznik dla obu
            v = self.pop("show_tabs")
            self.setdefault("left_show_tabs", v)
            self["left_show_tabs"] = self["right_show_tabs"] = v
        cm = self.get("context_menu")
        if cm and "pack" in cm and "pack_here" not in cm:   # starsze menu: jedno „Spakuj”
            i = cm.index("pack")
            cm[i:i + 1] = ["pack_here", "pack_split"]
        if cm and self.get("menu_rev", 0) < 2 and "sort_by" not in cm:   # nowa pozycja „Uszereguj według”
            at = cm.index("make_dir") if "make_dir" in cm else len(cm)
            cm[at:at] = ["sort_by", None]
        if cm and self.get("menu_rev", 0) < 3 and "properties" not in cm:   # nowa pozycja „Właściwości”
            cm += [None, "properties"]
        if cm and self.get("menu_rev", 0) < 4:      # 1.2: „Utwórz nowy” i „Oblicz rozmiar”
            if "new_item" not in cm:
                at = cm.index("make_dir") if "make_dir" in cm else len(cm)
                cm[at:at] = ["new_item"]
            if "dir_size" not in cm:
                at = cm.index("properties") if "properties" in cm else len(cm)
                cm[at:at] = ["dir_size"]
        if self.get("menu_rev", 0) < 4:              # 1.2: Dolphin otwiera folder aktywnego panelu
            for p in self.get("programs") or []:
                if os.path.basename(p.get("cmd", "").strip()) == "dolphin":
                    p["cmd"] = p["cmd"].strip() + " %P"
        self["menu_rev"] = 4
        if self["programs"] is None:
            self["programs"] = [p for p in DEFAULT_PROGRAMS if shutil.which(p["cmd"].split()[0])]

    def save(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(json.dumps(self, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
