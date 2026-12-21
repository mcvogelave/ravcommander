"""Funkcje dostępne na przyciskach u dołu okna.

Żeby dodać nową funkcję, wystarczy napisać funkcję z dekoratorem @action:

    @action("Moja funkcja", key="Ctrl+M", row=1, icon="system-run")
    def moja_funkcja(win):
        paths = win.active.selected_paths()   # zaznaczone pliki w aktywnym panelu
        target = win.other.path               # folder w drugim panelu
        ...
        win.refresh_panels()

Przycisk pojawi się sam w wybranym rzędzie (0 = górny, 1 = dolny), a skrót
klawiszowy zacznie działać. Funkcja będzie też do wybrania w menu kontekstowym
(Ustawienia → Opcje → Menu kontekstowe). `win` to główne okno (MainWindow).
"""
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from . import fileops, packer


@dataclass
class Action:
    label: str
    handler: Callable
    key: str | None = None
    row: int | None = 0   # None = tylko skrót, bez przycisku
    icon: str | None = None
    extra_keys: tuple = ()
    id: str = ""
    submenu: Callable | None = None   # (win, QMenu) -> None: w menu kontekstowym pokazuje podmenu


ACTIONS: list[Action] = []

# Domyślna zawartość menu kontekstowego (None = separator). Zmienia się w Opcjach.
DEFAULT_CONTEXT_MENU = [
    "view_file", "edit_file", None, "copy_items", "move_items", "rename_item", "delete_items", None,
    "clip_copy", "clip_cut", "clip_paste", None, "pack_here", "pack_split", "unpack", None, "sort_by", None, "new_item", "make_dir", "terminal_here", "focus_filter", None, "dir_size", "properties",
]


def by_id(action_id):
    return next((a for a in ACTIONS if a.id == action_id), None)


def action(label, key=None, row=0, icon=None, extra_keys=(), submenu=None):
    def deco(fn):
        ACTIONS.append(Action(label, fn, key, row, icon, tuple(extra_keys), fn.__name__, submenu))
        return fn
    return deco


def _other_is_preview(win):
    """1.3: drugi panel w trybie „Podgląd” nie jest celem kopiowania (folder z ukrytej zakładki pod
    podglądem nie ma nic wspólnego z oglądanym plikiem)."""
    if win.other.is_preview:
        win.statusBar().showMessage("Drugi panel pokazuje podgląd – kopiowanie i przenoszenie są wyłączone. "
                                    "Wróć do listy plików (Ctrl+1/2/3).", 5000)
        return True
    return False


def _need_selection(win):
    paths = win.active.selected_paths()
    if not paths:
        win.statusBar().showMessage("Nic nie zaznaczono", 3000)
    return paths


# ---------------------------------------------------------------- rząd 1

@action("Podgląd", key="F3", icon="document-preview")
def view_file(win):
    """Szybki podgląd w osobnym okienku (F3 otwiera i zamyka, strzałki zmieniają plik)."""
    from .preview import PreviewWindow
    if win.left.is_preview or win.right.is_preview:     # 1.3: tylko jeden podgląd naraz
        p = win.left if win.left.is_preview else win.right
        p.set_view(p.last_list_view or "details")
        win.statusBar().showMessage("Zamknięto podgląd w panelu", 3000)
        return
    if getattr(win, "preview", None) is None:
        win.preview = PreviewWindow(win)
    win.preview.toggle()


def _editor():
    return next((e for e in ("kate", "kwrite", "gedit", "mousepad", "xed") if shutil.which(e)), None)


@action("Edytuj", key="F4", icon="document-edit")
def edit_file(win):
    if not (paths := _need_selection(win)):
        return
    editor = _editor()
    if editor:
        subprocess.Popen([editor, *paths], start_new_session=True)
    else:
        win.active.open_path(Path(paths[0]))


def _real_files(win, paths):
    from . import archive
    out = []
    for p in paths:
        if Path(p).is_dir():
            continue
        if archive.inside(p):
            real = archive.materialize(win, [p])
            if not real:
                continue
            p = real[0]
        out.append(p)
    return out


@action("Edytor hex", key="Ctrl+Shift+F4", row=None, icon="document-edit")
def hex_editor(win):
    """1.4: plik w edytorze szesnastkowym (nadpisywanie bajtów, szukanie, kopia .bak przy zapisie).
    Dwa zaznaczone pliki = porównanie obok siebie."""
    if not (paths := _need_selection(win)):
        return
    from .hexview import open_compare, open_editor
    files = _real_files(win, paths)
    if not files:
        win.statusBar().showMessage("Edytor hex otwiera pliki, nie foldery", 3000)
        return
    if len(files) == 2:
        open_compare(win, files[0], files[1])
        return True
    for p in files[:8]:
        open_editor(win, p)
    return True


@action("Szukacz wartości (zapisy gier)", key="Ctrl+Shift+W", row=None, icon="edit-find")
def cheat_finder(win):
    """1.5: „było 3 życia, jest 2” – szuka adresu liczby w kilku zapisach gry (zaznaczone pliki, od najstarszego)."""
    from .cheatfinder import open_finder
    files = [p for p in _real_files(win, win.active.selected_paths()) if not Path(p).is_dir()]
    open_finder(win, files[:12])
    return True


@action("Sektory dyskietki", key="Ctrl+Shift+B", row=None, icon="media-floppy")
def disk_sectors(win):
    """1.5: mapa sektorów .d64/.d71/.d81/.adf i bajty sektora w hex (z edycją)."""
    from . import sectors
    files = [p for p in _real_files(win, win.active.selected_paths()) if sectors.supported(p)]
    if not files:
        win.statusBar().showMessage("Zaznacz obraz dyskietki .d64, .d71, .d81 albo .adf", 4000)
        return
    for p in files[:4]:
        sectors.open_sectors(win, p)
    return True


def _two_files(win, title):
    """Dwa pliki do porównania: zaznaczone w aktywnym panelu albo jeden tutaj i plik pod kursorem w drugim."""
    from .preview import current_path
    files = _real_files(win, win.active.selected_paths())
    if len(files) == 1 and not win.other.is_preview:
        o = current_path(win.other)
        if o and not Path(o).is_dir():
            files += _real_files(win, [o])
            if win.active is win.right:
                files.reverse()                       # lewy panel zawsze po lewej
    if len(files) != 2:
        QMessageBox.information(win, title, "Zaznacz dwa pliki w panelu albo po jednym pliku w każdym "
                                "panelu (zaznaczony tutaj, kursor na pliku w drugim panelu).")
        return None
    return files


@action("Porównaj pliki (hex)", key="Ctrl+Shift+F3", row=None, icon="kompare")
def hex_compare(win):
    """1.4: dwa pliki obok siebie w edytorze hex, różnice na czerwono (F7 = następna różnica).
    Pliki: dwa zaznaczone w aktywnym panelu albo jeden tutaj i plik pod kursorem w drugim panelu."""
    from .hexview import open_compare
    if files := _two_files(win, "Porównaj pliki"):
        open_compare(win, files[0], files[1])
        return True


@action("Porównaj pliki tekstowe", key="Ctrl+Shift+K", row=None, icon="kompare")
def text_compare(win):
    """1.5: dwa pliki tekstowe obok siebie (kolory jak w Kompare), przenoszenie zmian, zapis z .bak."""
    from .textdiff import open_text_compare
    if files := _two_files(win, "Porównaj pliki tekstowe"):
        open_text_compare(win, files[0], files[1])
        return True


@action("Kopiuj", key="F5", icon="edit-copy")
def copy_items(win):
    if not (paths := _need_selection(win)):
        return
    if _other_is_preview(win):
        return
    transfer_files(win, paths, win.other.path, move=False)


@action("Przenieś", key="F6", icon="go-next")
def move_items(win):
    if not (paths := _need_selection(win)):
        return
    if _other_is_preview(win):
        return
    transfer_files(win, paths, win.other.path, move=True)


@action("Nowy folder", key="F7", icon="folder-new")
def make_dir(win):
    _create_new(win, "Nowy folder", folder=True)


@action("Serwery SFTP/FTP…", key="Ctrl+Shift+N", icon="network-server")
def servers(win):
    """1.4: zapisane połączenia SFTP/FTP/WebDAV/SMB – otwierane w panelu jak folder."""
    from . import servers as srv
    srv.open_dialog(win)


@action("Nowa dyskietka (.adf/.d64)…", key=None, icon="media-floppy")
def new_disk(win):
    """1.4: pusta dyskietka Amigi albo C64 w bieżącym folderze – potem Enter i F5 jak do folderu."""
    from . import imagejob
    imagejob.new_disk(win)


# Typy w „Utwórz nowy”: (nazwa w menu, ikona, domyślna nazwa pliku, zawartość, wykonywalny)
NEW_FILE_TYPES = [
    ("Plik tekstowy", "text-plain", "Nowy plik tekstowy.txt", "", False),
    ("Pusty plik", "text-x-generic", "Nowy plik", "", False),
    ("Dokument Markdown", "text-markdown", "Nowy dokument.md", "# Tytuł\n\n", False),
    ("Strona HTML", "text-html", "index.html",
     "<!doctype html>\n<html lang=\"pl\">\n<head>\n  <meta charset=\"utf-8\">\n  <title></title>\n</head>\n"
     "<body>\n\n</body>\n</html>\n", False),
    ("Skrypt fish", "application-x-shellscript", "skrypt.fish", "#!/usr/bin/env fish\n\n", True),
    ("Skrypt bash", "application-x-shellscript", "skrypt.sh", "#!/usr/bin/env bash\nset -euo pipefail\n\n", True),
    ("Skrypt Python", "text-x-python", "skrypt.py", "#!/usr/bin/env python3\n\n", True),
    ("Plik JSON", "application-json", "dane.json", "{\n}\n", False),
    ("Skrót do programu (.desktop)", "application-x-desktop", "Nowy skrót.desktop",
     "[Desktop Entry]\nType=Application\nName=Nowy skrót\nExec=\nIcon=application-x-executable\nTerminal=false\n", True),
]


def templates_dir():
    """Folder szablonów z ~/.config/user-dirs.dirs (zwykle ~/Szablony)."""
    try:
        for line in (Path.home() / ".config/user-dirs.dirs").read_text().splitlines():
            if line.startswith("XDG_TEMPLATES_DIR="):
                p = Path(line.split("=", 1)[1].strip().strip('"').replace("$HOME", str(Path.home())))
                if p.is_dir() and p != Path.home():
                    return p
    except OSError:
        pass
    for name in ("Szablony", "Templates"):
        if (Path.home() / name).is_dir():
            return Path.home() / name
    return None


def _create_new(win, default, content=None, executable=False, template=None, folder=False):
    from .copyjob import free_name
    panel = win.active
    if panel.in_network:
        return
    from . import archive, imagejob
    if folder and imagejob.mkdir(win, panel.path):     # 1.4: folder w obrazie .adf/.hdf
        return
    if archive.read_only(win, panel.path, "Tworzenia plików"):
        return
    here = Path(panel.path)
    title = "Nowy folder" if folder else "Utwórz nowy"
    name, ok = QInputDialog.getText(win, title, "Nazwa:", text=free_name(here / default).name)
    name = name.strip()
    if not ok or not name:
        return
    target = here / name
    if target.exists():
        QMessageBox.warning(win, title, f"„{name}” już istnieje.")
        return
    try:
        if folder:
            target.mkdir()
        elif template is not None:
            shutil.copy2(template, target)
        else:
            target.write_text(content or "", encoding="utf-8")
            if executable:
                target.chmod(0o755)
        if win.config.get("sort_new_items", True):
            # 2.0: nowy katalog/plik od razu na swoim miejscu wg sortowania, a nie na dole listy
            panel.model.force_python(panel.path)
        panel.refresh(select=name)
        if win.config.get("sort_new_items", True):
            from PySide6.QtCore import QTimer       # watcher potrafi dopisać wiersz z opóźnieniem
            QTimer.singleShot(400, lambda: panel.path == str(here) and panel.refresh(select=name))
    except OSError as e:
        QMessageBox.warning(win, title, str(e))


def _new_menu(win, m):
    m.addAction(QIcon.fromTheme("folder-new"), "Katalog…", lambda: _create_new(win, "Nowy folder", folder=True))
    m.addSeparator()
    for label, icon, default, content, exe in NEW_FILE_TYPES:
        m.addAction(QIcon.fromTheme(icon, QIcon.fromTheme("text-x-generic")), label + "…",
                    lambda d=default, c=content, x=exe: _create_new(win, d, c, x))
    m.addSeparator()
    m.addAction(QIcon.fromTheme("media-floppy"), "Dyskietka Amigi / C64…", lambda: new_disk(win))
    tdir = templates_dir()
    files = sorted(p for p in tdir.iterdir() if p.is_file() and not p.name.startswith(".")) if tdir else []
    if files:
        m.addSeparator()
        sub = m.addMenu(QIcon.fromTheme("folder-templates"), f"Z szablonu ({tdir.name})")
        for f in files[:40]:
            sub.addAction(QIcon.fromTheme("text-x-generic"), f.name,
                          lambda f=f: _create_new(win, f.name, template=f))


@action("Utwórz nowy", key=None, row=None, icon="document-new",
        submenu=lambda win, m: _new_menu(win, m))
def new_item(win):
    """Na przycisku albo skrótem: to samo podmenu przy kursorze."""
    from PySide6.QtGui import QCursor
    from PySide6.QtWidgets import QMenu
    m = QMenu(win)
    _new_menu(win, m)
    m.exec(QCursor.pos())


@action("Oblicz rozmiar", key="Alt+Shift+Return", row=None, icon="view-statistics")
def dir_size(win):
    """Rozmiar zaznaczonych folderów (albo bieżącego) – jak spacja w commanderach."""
    panel = win.active
    paths = [p for p in panel.selected_paths() if Path(p).is_dir()] or [panel.path]
    panel.calc_sizes(paths)


@action("Usuń", key="F8", extra_keys=("Del",), icon="edit-delete")
def delete_items(win):
    if paths := _need_selection(win):
        fileops.delete(win, paths)
        win.refresh_panels()


@action("Usuń na zawsze", key="Shift+Del", row=None, icon="edit-delete-shred")
def delete_permanent(win):
    if paths := _need_selection(win):
        fileops.delete(win, paths, permanent=True)
        win.refresh_panels()


@action("Zmień nazwę", key="Shift+F6", icon="edit-rename")
def rename_item(win):
    if not (paths := _need_selection(win)):
        return
    from . import archive
    if archive.read_only(win, paths, "Zmiany nazwy"):
        return
    src = Path(paths[0])
    name, ok = QInputDialog.getText(win, "Zmień nazwę", "Nowa nazwa:", text=src.name)
    if ok and name.strip() and name != src.name:
        try:
            src.rename(src.with_name(name.strip()))
            panel = win.active
            panel.refresh(select=name.strip())
            from PySide6.QtCore import QTimer                      # 1.7: QFileSystemWatcher zgłasza zmianę z opóźnieniem
            QTimer.singleShot(400, lambda: (panel.model.resort(), panel.refresh(select=name.strip())))
        except OSError as e:
            QMessageBox.warning(win, "Zmień nazwę", str(e))


# ---------------------------------------------------------------- rząd 2

@action("Kopiuj do schowka", key="Ctrl+C", row=1, icon="edit-copy")
def clip_copy(win):
    _to_clipboard(win, cut=False)


@action("Wytnij", key="Ctrl+X", row=1, icon="edit-cut")
def clip_cut(win):
    _to_clipboard(win, cut=True)


@action("Wklej", key="Ctrl+V", row=1, icon="edit-paste")
def clip_paste(win):
    mime = QApplication.clipboard().mimeData()
    from . import archive
    paths = archive.mime_paths(mime) or [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
    if not paths:
        win.statusBar().showMessage("Schowek nie zawiera plików", 3000)
        return
    cut = bytes(mime.data("application/x-kde-cutselection")).strip() == b"1"
    from . import copyjob

    def done(_n, canceled):
        if cut and not canceled:
            QApplication.clipboard().clear()
        win.refresh_panels()
    copyjob.start(win, paths, win.active.path, move=cut, ask_overwrite=win.config["confirm_overwrite"],
                  on_done=done)


@action("Spakuj…", key="Alt+F5", row=1, icon="package-x-generic")
def pack(win):
    """Okno pakowania: rodzaj, kompresja, podział na części, hasło, archiwum samorozpakowujące."""
    packer.pack_dialog(win)


@action("Spakuj tutaj", row=None, icon="package-x-generic",
        submenu=lambda win, m: packer.fill_pack_here_menu(win, m))
def pack_here(win):
    packer.quick_pack(win, "zip")


@action("Spakuj i podziel tutaj…", row=None, icon="edit-cut",
        submenu=lambda win, m: packer.fill_pack_split_menu(win, m))
def pack_split(win):
    packer.pack_dialog(win, split_open=True)


@action("Rozpakuj", key="Alt+F9", row=1, icon="archive-extract")
def unpack(win):
    """Rozpakowuje do drugiego panelu (każde archiwum do własnego folderu). Obsługuje hasła i części."""
    if not (paths := _need_selection(win)):
        return
    archives = [p for p in paths if packer.is_archive(p)]
    if not archives:
        QMessageBox.information(win, "Rozpakuj", "Zaznacz archiwum (.zip, .7z, .rar, .tar.gz, .001…).")
        return
    packer.unpack(win, archives, win.other.path)


@action("Uszereguj według", row=None, icon="view-sort",
        submenu=lambda win, m: _sort_menu(win, m))
def sort_by(win):
    """Na przycisku albo skrótem: to samo podmenu przy kursorze."""
    from PySide6.QtGui import QCursor
    from PySide6.QtWidgets import QMenu
    m = QMenu(win)
    _sort_menu(win, m)
    m.exec(QCursor.pos())


def _sort_menu(win, m):
    from .viewmenu import fill_sort_menu
    fill_sort_menu(win.active, m, short=True)


# ---------------------------------------------------------------- menu: plik, edycja, narzędzia

@action("Nowy plik…", key="Ctrl+N", row=None, icon="document-new")
def new_file(win):
    name, ok = QInputDialog.getText(win, "Nowy plik", "Nazwa pliku:", text="nowy.txt")
    if ok and name.strip():
        p = Path(win.active.path) / name.strip()
        if p.exists():
            QMessageBox.warning(win, "Nowy plik", f"„{p.name}” już istnieje.")
            return
        try:
            p.touch()
            win.active.refresh(select=p.name)
        except OSError as e:
            QMessageBox.warning(win, "Nowy plik", str(e))


@action("Właściwości", key="Alt+Return", extra_keys=("Alt+Enter",), row=None, icon="document-properties")
def properties(win):
    from .favorites import show_properties
    paths = win.active.selected_paths() or [win.active.path]
    show_properties(win, paths)


@action("Kopiuj ścieżkę", key="Ctrl+Shift+C", row=None, icon="edit-copy-path")
def copy_path(win):
    paths = win.active.selected_paths() or [win.active.path]
    QApplication.clipboard().setText("\n".join(paths))
    win.statusBar().showMessage(f"Skopiowano ścieżkę: {paths[0]}" + (f" (+{len(paths) - 1})" if len(paths) > 1 else ""), 3000)


@action("Kopiuj nazwy plików", row=None, icon="edit-copy")
def copy_names(win):
    if paths := _need_selection(win):
        QApplication.clipboard().setText("\n".join(Path(p).name for p in paths))
        win.statusBar().showMessage(f"Skopiowano {len(paths)} nazw", 3000)


@action("Zaznacz grupę…", key="Num++", row=None, icon="edit-select")
def select_group(win):
    from .tools import select_pattern
    pat, ok = QInputDialog.getText(win, "Zaznacz grupę", "Wzorzec (np. *.jpg *.png):", text="*")
    if ok:
        n = select_pattern(win.active, pat, True)
        win.statusBar().showMessage(f"Zaznaczono {n}", 3000)


@action("Odznacz grupę…", key="Num+-", row=None, icon="edit-select-none")
def unselect_group(win):
    from .tools import select_pattern
    pat, ok = QInputDialog.getText(win, "Odznacz grupę", "Wzorzec (np. *.tmp):", text="*")
    if ok:
        select_pattern(win.active, pat, False)


@action("Odwróć zaznaczenie", key="Num+*", row=None, icon="edit-select-invert")
def invert_selection(win):
    from .tools import invert_selection as inv
    inv(win.active)


@action("Zaznacz to samo rozszerzenie", key="Alt+Num++", row=None, icon="edit-select")
def select_same_ext(win):
    from .tools import select_pattern
    if paths := _need_selection(win):
        ext = "".join(Path(paths[0]).suffixes[-1:]) or ""
        n = select_pattern(win.active, f"*{ext}" if ext else "*", True)
        win.statusBar().showMessage(f"Zaznaczono {n} plików *{ext}", 3000)


@action("Szukaj plików…", key="Alt+F7", extra_keys=("Ctrl+F",), row=None, icon="edit-find")
def search_files(win):
    from .tools import SearchDialog
    d = SearchDialog(win)
    d.show()
    win._search = d
    return True


@action("Porównaj katalogi", key="Shift+F2", row=None, icon="kompare")
def compare_dirs(win):
    """1.4: kolory różnic w obu panelach i pasek z synchronizacją (comparebar.py)."""
    from . import comparebar
    comparebar.toggle(win)


@action("Zrób spis folderu…", key="Ctrl+Shift+L", row=None, icon="view-list-tree")
def make_listing(win):
    """1.6: spis wszystkich plików folderu (np. serwera w sieci) do pliku .rcspis + drzewko .txt.
    Bierze zaznaczony folder, a gdy nic nie zaznaczono – bieżący folder aktywnego panelu."""
    from . import spis
    sel = [p for p in win.active.selected_paths() if Path(p).is_dir() and Path(p).name != ".."]
    spis.run_dialog(win, sel[0] if len(sel) == 1 else win.active.path)
    return True


@action("Porównaj spisy…", key="Ctrl+Alt+L", row=None, icon="kompare")
def compare_listings(win):
    """1.7: co przybyło / zniknęło / zmieniło się między dwoma spisami (.rcspis) tego samego folderu."""
    from . import spis
    spis.compare_dialog(win, win.active.selected_paths() + win.other.selected_paths()
                        if hasattr(win, "other") else win.active.selected_paths())
    return True


@action("Szukaj w spisach…", key="Ctrl+Alt+F", row=None, icon="edit-find")
def search_listings(win):
    """1.7: szukanie nazwy we wszystkich spisach naraz (folder spisów z Opcji / okna spisu)."""
    from . import spis
    spis.search_dialog(win)
    return True


@action("Odtwarzaj w tle", key="Ctrl+Alt+P", row=None, icon="media-playback-start")
def play_music(win):
    """1.7: MOD / SID / MP3 w tle – zaznaczone pliki albo cała muzyka z zaznaczonego folderu."""
    from . import player
    paths = win.active.selected_paths() or [win.active.path]
    player.bar(win).play_files(paths)
    return True


@action("Dodaj do playlisty", key="Ctrl+Alt+A", row=None, icon="media-playlist-append")
def queue_music(win):
    from . import player
    if paths := _need_selection(win):
        player.bar(win).play_files(paths, append=True)
    return True


@action("Odtwarzacz: pauza / graj", key="Ctrl+Alt+Space", row=None, icon="media-playback-pause")
def pause_music(win):
    from . import player
    b = player.bar(win, create=False)
    if b is not None:
        b.toggle_pause()
    return True


@action("Pokaz slajdów", key="Ctrl+Alt+I", row=None, icon="view-presentation")
def slideshow(win):
    """1.8: obrazki z folderu na pełnym ekranie, od obrazka pod kursorem."""
    from . import slideshow as ss
    ss.start(win)
    return True


@action("Pokaz tapet z folderu…", row=None, icon="preferences-desktop-wallpaper")
def wallpaper_slideshow(win):
    """1.8: tapeta KDE zmieniana co X minut z zaznaczonego folderu (albo bieżącego)."""
    import os
    from .wallpaper import SlideshowWallpaperDialog
    sel = [p for p in win.active.selected_paths() if os.path.isdir(p)]
    SlideshowWallpaperDialog(win, sel[0] if sel else win.active.path).exec()
    return True


@action("Edytor znaków C64…", key="Ctrl+Alt+C", row=None, icon="preferences-desktop-font")
def charset_editor(win):
    """1.8: cały zestaw znaków C64 (2 KB). Otwiera plik pod kursorem, gdy ma rozmiar fontu."""
    from . import charset
    from .preview import current_path
    p = current_path(win.active)
    charset.open_editor(win, p if p and charset.looks_like_charset(p) else None)
    return True


@action("Zatrzymaj muzykę", key="Ctrl+Alt+End", row=None, icon="media-playback-stop")
def stop_music(win):
    """1.8: zatrzymuje muzykę w tle i w podglądzie (hotfix: wcześniej nie dało się jej wyłączyć)."""
    from . import player
    player.stop_all(win)
    win.statusBar().showMessage("Zatrzymano muzykę", 2000)
    return True


@action("Na taśmę C64 (PRG → WAV)…", key="Ctrl+Alt+W", row=None, icon="media-tape")
def prg_to_tape(win):
    """1.9: programy .prg (albo gotowy .tap) jako dźwięk do nagrania na kasetę dla prawdziwego C64."""
    from . import tape, tapedialog
    paths = [p for p in win.active.selected_paths()
             if Path(p).suffix.lower() in tapedialog.PRG_EXT or Path(p).suffix.lower() == ".tap"]
    if not paths:
        QMessageBox.information(win, "Na taśmę C64", "Zaznacz pliki .prg (kilka = po kolei na jednej taśmie) "
                                "albo jeden plik .tap.")
        return
    paths = tapedialog.real_paths(win, paths)
    taps = [p for p in paths if tape.is_c64_tap(p)]
    if taps and len(paths) > 1:
        QMessageBox.information(win, "Na taśmę C64", "Plik .tap zamieniam na WAV pojedynczo – zaznacz tylko jego.")
        return
    if paths:
        tapedialog.PrgToTapeDialog(win, paths).exec()
    return True


@action("Odczytaj taśmę C64 (WAV → TAP/PRG)…", row=None, icon="media-tape")
def read_tape(win):
    """1.9: nagranie z magnetofonu C64 (WAV) → .tap i pliki .prg."""
    from . import tapedialog
    paths = [p for p in win.active.selected_paths() if Path(p).suffix.lower() == ".wav"]
    if not paths:
        QMessageBox.information(win, "Odczyt taśmy C64", "Zaznacz nagranie kasety w formacie WAV.")
        return
    paths = tapedialog.real_paths(win, paths[:1])
    if paths:
        tapedialog.ReadTapeDialog(win, paths[0]).exec()
    return True


@action("Obrazek na C64…", key="Ctrl+Alt+K", row=None, icon="image-x-generic")
def image_to_c64(win):
    """1.9: PNG/JPG/… → Koala, Art Studio albo samouruchamiający się .prg (do obejrzenia na prawdziwym C64)."""
    from . import tapedialog
    from .imageconv import is_image
    paths = [p for p in win.active.selected_paths() if is_image(p)]
    if not paths:
        QMessageBox.information(win, "Obrazek na C64", "Zaznacz plik graficzny (PNG, JPG, BMP, IFF…).")
        return
    paths = tapedialog.real_paths(win, paths[:1])
    if paths:
        try:
            tapedialog.ImageToC64Dialog(win, paths[0]).exec()
        except OSError as e:
            QMessageBox.warning(win, "Obrazek na C64", f"Nie udało się wczytać obrazka: {e}")
    return True


@action("Szukaj duplikatów…", key="Ctrl+Shift+D", row=None, icon="edit-copy")
def find_duplicates(win):
    """1.4: jednakowe pliki (rozmiar → początek → cały plik), zaznaczanie kopii i kosz."""
    from .dupes import DuplicatesDialog
    d = DuplicatesDialog(win)
    d.show()
    win._dupes = d
    return True


@action("Suma kontrolna…", row=None, icon="document-encrypted")
def checksum(win):
    from .tools import ChecksumDialog
    if paths := _need_selection(win):
        files = [p for p in paths if Path(p).is_file()]
        if not files:
            QMessageBox.information(win, "Suma kontrolna", "Zaznacz plik (np. pobrany obraz ISO).")
            return
        ChecksumDialog(win, files).exec()


@action("Masowa zmiana nazw…", key="Ctrl+M", row=None, icon="edit-rename")
def multi_rename(win):
    from .rename import RenameDialog
    if paths := _need_selection(win):
        RenameDialog(win, paths).exec()
        win.refresh_panels()


@action("Synchronizuj katalogi…", key="Ctrl+Shift+Y", row=None, icon="folder-sync")
def sync_dirs(win):
    from .sync import SyncDialog
    SyncDialog(win).exec()


@action("Konwertuj grafiki…", key="Ctrl+Shift+G", row=None, icon="image-x-generic")
def convert_images(win):
    from .imageconv import ImageConvertDialog, is_image
    paths = [p for p in win.active.selected_paths() if is_image(p)]
    if not paths:
        QMessageBox.information(win, "Konwersja grafik", "Zaznacz pliki graficzne (PNG, JPG, BMP, WEBP, IFF z Amigi, Koala z C64 …).")
        return
    d = ImageConvertDialog(win, paths)
    d.show()
    win._imgconv = d
    return True


@action("Terminal tutaj", key="Shift+F4", row=1, icon="utilities-terminal")
def terminal_here(win):
    """Domyślnie: konsole --workdir %P -e fish (zmienisz w config.json: "terminal")."""
    cmd = win.config.get("terminal") or "konsole --workdir %P -e fish"
    args = [a.replace("%P", win.active.path) for a in shlex.split(cmd)]
    try:
        subprocess.Popen(args, cwd=win.active.path, start_new_session=True)
    except OSError as e:
        QMessageBox.warning(win, "Terminal", f"Nie udało się uruchomić: {cmd}\n{e}")


@action("Zamień panele", key="Ctrl+U", row=1, icon="view-refresh")
def swap_panels(win):
    a, b = win.left.path, win.right.path
    win.left.set_path(b)
    win.right.set_path(a)


@action("Ten sam folder", key="Alt+=", row=None, icon="go-jump")
def same_dir(win):
    win.other.set_path(win.active.path)


@action("Wyrównaj panele 50/50", key="Ctrl+Shift+E", row=None, icon="view-split-left-right")
def equalize_panels(win):
    win.equalize_panels()


@action("Nowa zakładka", key="Ctrl+T", row=None, icon="tab-new")
def new_tab(win):
    win.active.new_tab()


@action("Zamknij zakładkę", key="Ctrl+W", row=None, icon="tab-close")
def close_tab(win):
    win.active.close_tab()


@action("Następna zakładka", key="Ctrl+Tab", row=None, icon="go-next")
def next_tab(win):
    win.active.cycle_tab(1)


@action("Poprzednia zakładka", key="Ctrl+Shift+Tab", extra_keys=("Ctrl+Shift+Backtab",), row=None,
        icon="go-previous")
def prev_tab(win):
    win.active.cycle_tab(-1)


@action("Filtrowanie", key="Ctrl+I", row=None, icon="view-filter")
def focus_filter(win):
    win.active.filter.focus()
    return True   # True = nie przenoś fokusu z powrotem na listę


@action("Odśwież", key="Ctrl+R", row=None, icon="view-refresh")
def refresh(win):
    win.refresh_panels()


@action("Uruchom w emulatorze", key="Shift+F3", row=None, icon="input-gaming")
def run_in_emulator(win):
    """Plik C64 w VICE, dyskietka albo dysk Amigi w FS-UAE (1.3). Polecenia: Opcje → Emulatory."""
    from . import emulators
    if paths := _need_selection(win):
        emulators.run(win, paths)


# ---------------------------------------------------------------- pomocnicze

def transfer_files(win, paths, target, move=False):
    """Kopiowanie/przenoszenie z przycisków, skrótów i przeciągania (z potwierdzeniem wg opcji)."""
    title = "Przenieś" if move else "Kopiuj"
    if str(target).startswith("remote:"):
        QMessageBox.information(win, title, "Najpierw otwórz udział sieciowy w drugim panelu.")
        return
    from . import imagejob
    if win.config["confirm_move" if move else "confirm_copy"] and imagejob.target(target) is None:
        what = f"„{Path(paths[0]).name}”" if len(paths) == 1 else f"{len(paths)} elementów"
        if not fileops.ask(win, title, f"{title} {what} do:\n{target}?",
                           (win.config, "confirm_move" if move else "confirm_copy")):
            return 0
    from . import copyjob
    copyjob.start(win, paths, target, move=move, ask_overwrite=win.config["confirm_overwrite"],
                  on_done=lambda _n, _c: win.refresh_panels())
    return len(paths)


def _to_clipboard(win, cut):
    if not (paths := _need_selection(win)):
        return
    from . import archive
    if archive.inside(paths[0]):
        mime = archive.make_mime(paths)              # z archiwum: tylko dla Rav Commandera
    else:
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
    mime.setData("application/x-kde-cutselection", b"1" if cut else b"0")
    QApplication.clipboard().setMimeData(mime)
    win.statusBar().showMessage(f"{'Wycięto' if cut else 'Skopiowano'} do schowka: {len(paths)}", 3000)
