"""Wtyczki w Pythonie (wersja 1.4).

Wtyczka to zwykły plik `.py` w folderze `~/.config/rav-commander/wtyczki/`. Każda funkcja oznaczona
`@polecenie(...)` staje się nową funkcją Rav Commandera: można jej dać skrót klawiszowy, przypiąć ją
do przycisku na dole (PPM na przycisku), dodać do menu PPM (Opcje → Menu kontekstowe), a w menu
Narzędzia → Wtyczki jest zawsze.

Najprostsza wtyczka:

    @polecenie("Witaj", skrot="Ctrl+Alt+W", ikona="face-smile")
    def witaj(rc):
        rc.komunikat(f"Cześć! Zaznaczonych plików: {len(rc.zaznaczone)}")

Od 1.5 wtyczka może też mieć własny podgląd pod F3: `@podglad("*.koa")` nad funkcją `f(plik, p)`
(opis w klasie `Podglad`).

`polecenie`, `podglad` i `rc` nie trzeba importować – program podaje je sam. Opis wszystkich możliwości `rc`
jest w klasie `RC` poniżej i w pliku `CZYTAJ-MNIE.txt` w folderze wtyczek. Po zmianie pliku wystarczy
Narzędzia → Wtyczki → Przeładuj wtyczki (Ctrl+Alt+R) – bez restartu programu.
"""
import fnmatch
import importlib.util
import os
import shlex
import subprocess
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QInputDialog, QLabel, QMessageBox, QPlainTextEdit, QVBoxLayout,
)

from . import actions
from .config import CONFIG_DIR

PLUGIN_DIR = CONFIG_DIR / "wtyczki"
PREFIX = "wt:"                     # id funkcji z wtyczek: wt:plik:funkcja

_collect = None                    # lista, do której @polecenie dopisuje funkcje podczas wczytywania pliku
_collect_prev = None               # 1.5: lista, do której @podglad dopisuje funkcje podglądu
LOADED = {}                        # nazwa pliku -> {"path", "commands": [Action], "previews": [...], "error"}


def polecenie(nazwa, skrot=None, ikona=None, menu=True):
    """Dekorator: zamienia funkcję `f(rc)` w polecenie Rav Commandera.

    nazwa – napis na przycisku i w menu, skrot – np. "Ctrl+Alt+1" (sprawdź w F1, czy wolny),
    ikona – nazwa ikony z motywu KDE (np. "face-smile", "document-save"), menu – czy pokazać w menu Wtyczki.
    """
    def deco(fn):
        if _collect is not None:
            _collect.append((fn, nazwa, skrot, ikona, menu))
        return fn
    return deco


def podglad(*wzorce, nazwa=None):
    """Dekorator (1.5): funkcja `f(plik, p)` pokazuje własny podgląd pod F3 dla plików pasujących do wzorców.

    wzorce – np. "*.lev", "*.koa", "mapa_*.bin" (wielkość liter bez znaczenia),
    nazwa – napis nad podglądem (domyślnie nazwa funkcji).
    W funkcji `plik` to Path, a `p` – obiekt Podglad (patrz niżej). Zwróć False, gdy plik jednak
    nie jest Twój – wtedy Rav Commander pokaże swój zwykły podgląd.
    """
    def deco(fn):
        if _collect_prev is not None:
            _collect_prev.append(([str(w) for w in wzorce] or ["*"], fn, nazwa or fn.__name__))
        return fn
    return deco


class Podglad:
    """Obiekt `p`, przez który wtyczka buduje podgląd (części pokazują się jedna pod drugą):

      p.tekst("napis")                       – tekst czcionką o stałej szerokości
      p.html("<b>pogrubiony</b> tekst")      – tekst z prostym HTML
      p.tabela(["Kolumna 1", "Kolumna 2"], [[1, 2], [3, 4]])   – tabela
      p.obraz("ścieżka.png" albo QImage, skala=None)            – obrazek (skala=2 – dwa razy większy)
      p.piksele(szerokosc, wysokosc, lista_kolorow, paleta=None, skala=None)
            – obrazek z pikseli: lista_kolorow to numery kolorów z palety (paleta = lista (r, g, b))
              albo, bez palety, krotki (r, g, b). Do grafiki z gier i starych komputerów.
      p.pasek("opis")                        – napis w pasku pod podglądem (np. rozmiar, wersja)
    """

    def __init__(self):
        self.parts = []
        self.status = ""

    def tekst(self, t):
        self.parts.append(("text", str(t)))

    def html(self, t):
        self.parts.append(("html", str(t)))

    def tabela(self, naglowki, wiersze):
        self.parts.append(("table", ([str(h) for h in naglowki], [[str(c) for c in w] for w in wiersze])))

    def obraz(self, obraz, skala=None):
        from PySide6.QtGui import QImage
        img = obraz if isinstance(obraz, QImage) else QImage(str(obraz))
        self.parts.append(("image", (img, skala)))

    def piksele(self, szerokosc, wysokosc, kolory, paleta=None, skala=None):
        from PySide6.QtGui import QImage
        w, h = int(szerokosc), int(wysokosc)
        img = QImage(w, h, QImage.Format_RGB32)
        img.fill(0)
        kolory = list(kolory)
        if paleta is not None:
            pal = [(int(r) << 16 | int(g) << 8 | int(b)) | 0xFF000000 for r, g, b in paleta]
            for i, c in enumerate(kolory[:w * h]):
                img.setPixel(i % w, i // w, pal[c % len(pal)])
        else:
            for i, (r, g, b) in enumerate(kolory[:w * h]):
                img.setPixel(i % w, i // w, 0xFF000000 | int(r) << 16 | int(g) << 8 | int(b))
        self.parts.append(("image", (img, skala)))

    def pasek(self, t):
        self.status = str(t)


def find_preview(path):
    """(funkcja, nazwa, plik_wtyczki) pierwszego podglądu z wtyczek pasującego do nazwy pliku albo None."""
    name = os.path.basename(str(path))
    for fname, e in LOADED.items():
        for pats, fn, label in e.get("previews", []):
            if any(matches(name, pt) for pt in pats):
                return fn, label, fname
    return None


def run_preview(path):
    """Uruchamia podgląd z wtyczki. Zwraca (Podglad, nazwa) albo None (brak / wtyczka zwróciła False).
    Błąd we wtyczce: Podglad z opisem błędu (bez okienka – podgląd zmienia się przy każdym ruchu kursora)."""
    hit = find_preview(path)
    if hit is None:
        return None
    fn, label, fname = hit
    p = Podglad()
    try:
        r = fn(Path(path), p)
    except Exception:                                      # noqa: BLE001
        tb = traceback.format_exc()
        p = Podglad()
        lines = tb.strip().splitlines()
        where = next((ln.strip() for ln in reversed(lines) if fname in ln or str(PLUGIN_DIR) in ln), "")
        p.html(f"<b>Błąd w podglądzie z wtyczki {fname}</b><br>{lines[-1] if lines else ''}"
               + (f"<br><code>{where}</code>" if where else ""))
        p.tekst(tb)
        p.pasek("Popraw wtyczkę i naciśnij Ctrl+Alt+R (Przeładuj wtyczki)")
        return p, label
    if r is False:
        return None
    return p, label


class RC:
    """Obiekt `rc`, który dostaje każda funkcja wtyczki. Wszystko po polsku, żeby łatwo było zacząć.

    Odczyt:
      rc.zaznaczone   – lista zaznaczonych plików (obiekty Path) w aktywnym panelu
      rc.plik         – plik pod kursorem (Path) albo None
      rc.folder       – folder aktywnego panelu (Path)
      rc.drugi_folder – folder drugiego panelu (Path)
      rc.pliki        – wszystkie pliki i foldery w aktywnym folderze (bez „..”)
      rc.okno         – główne okno programu (dla odważnych: pełny dostęp do PySide6)

    Rozmowa z użytkownikiem:
      rc.komunikat(tekst)                  – okienko z informacją
      rc.blad(tekst)                       – okienko z błędem
      rc.pytanie(tekst) -> True/False      – Tak / Nie
      rc.zapytaj(pytanie, domyslnie="")    – pole do wpisania tekstu, None = Anuluj
      rc.wybierz(pytanie, [opcje])         – lista do wyboru, None = Anuluj
      rc.pasek(tekst, sekundy=5)           – napis w pasku komunikatów na dole okna
      rc.pokaz_tekst(tytul, tekst)         – większe okno z tekstem (np. wynik, raport)

    Działania:
      rc.odswiez()                         – odświeża oba panele
      rc.przejdz(folder, drugi=False)      – otwiera folder w aktywnym (albo drugim) panelu
      rc.zaznacz("*.jpg")                  – zaznacza pliki pasujące do wzorca w aktywnym panelu
      rc.otworz(plik)                      – otwiera plik domyślnym programem
      rc.kopiuj(pliki, dokad) / rc.przenies(pliki, dokad) – w tle, z oknem postępu
      rc.uruchom("polecenie", terminal=False, czekaj=False) – polecenie powłoki fish
        (czekaj=True zwraca wynik jako tekst)
      rc.schowek(tekst)                    – kopiuje tekst do schowka
      rc.rozpakuj(pliki)                   – (1.6) pliki z archiwum/obrazu dysku → prawdziwe pliki do czytania
      rc.jest_program("lame")              – (1.6) True, gdy program jest zainstalowany
    """

    def __init__(self, win):
        self.okno = win

    # ---------------------------------------------------------- odczyt
    @property
    def zaznaczone(self):
        return [Path(p) for p in self.okno.active.selected_paths()]

    @property
    def plik(self):
        from .preview import current_path
        p = current_path(self.okno.active)
        return Path(p) if p else None

    @property
    def folder(self):
        return Path(self.okno.active.path)

    @property
    def drugi_folder(self):
        return Path(self.okno.other.path)

    @property
    def pliki(self):
        try:
            return sorted(self.folder.iterdir(), key=lambda p: p.name.casefold())
        except OSError:
            return []

    # ---------------------------------------------------------- rozmowa
    def komunikat(self, tekst, tytul="Wtyczka"):
        QMessageBox.information(self.okno, tytul, str(tekst))

    def blad(self, tekst, tytul="Wtyczka"):
        QMessageBox.warning(self.okno, tytul, str(tekst))

    def pytanie(self, tekst, tytul="Wtyczka"):
        return QMessageBox.question(self.okno, tytul, str(tekst)) == QMessageBox.Yes

    def zapytaj(self, pytanie, domyslnie="", tytul="Wtyczka"):
        t, ok = QInputDialog.getText(self.okno, tytul, str(pytanie), text=str(domyslnie))
        return t if ok else None

    def wybierz(self, pytanie, opcje, tytul="Wtyczka"):
        opcje = [str(o) for o in opcje]
        t, ok = QInputDialog.getItem(self.okno, tytul, str(pytanie), opcje, 0, False)
        return t if ok else None

    def pasek(self, tekst, sekundy=5):
        self.okno.statusBar().showMessage(str(tekst), int(sekundy * 1000))

    def pokaz_tekst(self, tytul, tekst):
        d = QDialog(self.okno)
        d.setWindowTitle(tytul)
        d.resize(640, 480)
        ed = QPlainTextEdit(str(tekst))
        ed.setReadOnly(True)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(d.reject)
        lay = QVBoxLayout(d)
        lay.addWidget(ed)
        lay.addWidget(bb)
        d.exec()

    # ---------------------------------------------------------- działania
    def odswiez(self):
        self.okno.refresh_panels()

    def przejdz(self, folder, drugi=False):
        (self.okno.other if drugi else self.okno.active).set_path(str(folder))

    def zaznacz(self, wzorzec):
        from .tools import select_pattern
        return select_pattern(self.okno.active, wzorzec, True)

    def otworz(self, plik):
        from .openwith import open_default
        open_default(str(plik), self.okno)

    def kopiuj(self, pliki, dokad):
        from . import copyjob
        copyjob.start(self.okno, [str(p) for p in pliki], str(dokad), move=False,
                      ask_overwrite=True, on_done=lambda *_: self.okno.refresh_panels())

    def przenies(self, pliki, dokad):
        from . import copyjob
        copyjob.start(self.okno, [str(p) for p in pliki], str(dokad), move=True,
                      ask_overwrite=True, on_done=lambda *_: self.okno.refresh_panels())

    def uruchom(self, polecenie, terminal=False, czekaj=False):
        cwd = str(self.folder)
        if czekaj:
            r = subprocess.run(["fish", "-c", polecenie] if _has("fish") else ["sh", "-c", polecenie],
                               cwd=cwd, capture_output=True, text=True)
            return r.stdout + r.stderr
        if terminal:
            term = self.okno.config.get("terminal", "konsole --workdir %P -e fish")
            args = [a.replace("%P", cwd) for a in shlex.split(term)]
            if args and args[-1] == "fish":
                args = args[:-1]
            args += ["fish", "-c", polecenie + "; read -P 'Enter zamyka okno…'"]
            subprocess.Popen(args, cwd=cwd, start_new_session=True)
        else:
            subprocess.Popen(["fish", "-c", polecenie] if _has("fish") else ["sh", "-c", polecenie],
                             cwd=cwd, start_new_session=True)

    def schowek(self, tekst):
        QApplication.clipboard().setText(str(tekst))

    # ---------------------------------------------------------- 1.6
    def rozpakuj(self, pliki):
        """Pliki z archiwum albo obrazu dysku (w panelu to puste „szkielety”) → prawdziwe pliki
        wypakowane do pamięci podręcznej. Zwykłe pliki zostają bez zmian. Foldery są pomijane."""
        from . import archive
        out = []
        for p in pliki:
            p = Path(p)
            if p.is_dir():
                continue
            if archive.inside(str(p)):
                real = archive.materialize(self.okno, [str(p)])
                if not real:
                    continue
                p = Path(real[0])
            out.append(p)
        return out

    def jest_program(self, nazwa):
        return _has(nazwa)


def _has(prog):
    import shutil
    return shutil.which(prog) is not None


# ============================================================== wczytywanie
def _wrap(fn, fname):
    def handler(win):
        try:
            r = fn(RC(win))
        except Exception:                                 # noqa: BLE001 – błąd we wtyczce pokazujemy
            show_error(win, fname, traceback.format_exc())
            return None
        return True if r is True else None
    handler.__name__ = fn.__name__
    return handler


def show_error(win, fname, tb):
    """Czytelny błąd: która linia którego pliku. Dla uczącego się Pythona to najważniejsze."""
    lines = [ln for ln in tb.splitlines()]
    where = ""
    for ln in lines:
        if str(PLUGIN_DIR) in ln or fname in ln:
            where = ln.strip()
    d = QDialog(win)
    d.setWindowTitle(f"Błąd we wtyczce {fname}")
    d.resize(720, 420)
    head = QLabel(f"<b>Wtyczka „{fname}” zgłosiła błąd.</b><br>"
                  + (f"Miejsce: <code>{where}</code><br>" if where else "")
                  + f"Ostatnia linia mówi, co poszło nie tak: <b>{lines[-1] if lines else ''}</b>")
    head.setWordWrap(True)
    ed = QPlainTextEdit(tb)
    ed.setReadOnly(True)
    bb = QDialogButtonBox(QDialogButtonBox.Close)
    b_edit = bb.addButton("Otwórz plik wtyczki", QDialogButtonBox.ActionRole)
    b_edit.clicked.connect(lambda: edit_plugin(win, PLUGIN_DIR / fname))
    bb.rejected.connect(d.reject)
    lay = QVBoxLayout(d)
    lay.addWidget(head)
    lay.addWidget(ed, 1)
    lay.addWidget(bb)
    d.exec()


_OLD_EXAMPLES = ["przyklad_1_witaj.py", "przyklad_2_policz_linie.py", "przyklad_3_male_litery.py",
                 "przyklad_4_kopia_z_data.py", "przyklad_5_polecenie_fish.py"]     # przykłady z wersji 1.4


def install_examples():
    """Kopiuje przykłady z komentarzami i CZYTAJ-MNIE.txt. Każdy przykład tylko raz (lista w `.przyklady`),
    więc skasowany przez użytkownika nie wraca, a nowe przykłady z kolejnych wersji dochodzą."""
    src = Path(__file__).with_name("wtyczki_przyklady")
    try:
        new = not PLUGIN_DIR.exists()
        PLUGIN_DIR.mkdir(parents=True, exist_ok=True)
        if not src.is_dir():
            return
        marker = PLUGIN_DIR / ".przyklady"
        if marker.exists():
            offered = set(marker.read_text(encoding="utf-8").split())
        else:
            offered = set() if new else set(_OLD_EXAMPLES)       # folder z 1.4: stare przykłady już były
        changed = False
        for f in sorted(src.iterdir()):
            if not f.is_file():                                   # np. __pycache__
                continue
            dst = PLUGIN_DIR / f.name
            if f.name == "CZYTAJ-MNIE.txt":
                dst.write_bytes(f.read_bytes())
            elif f.name not in offered:
                if not dst.exists():
                    dst.write_bytes(f.read_bytes())
                offered.add(f.name)
                changed = True
        if changed or not marker.exists():
            marker.write_text("\n".join(sorted(offered)) + "\n", encoding="utf-8")
    except OSError:
        pass


def load_all(win=None):
    """Wczytuje (albo przeładowuje) wszystkie wtyczki. Zwraca listę nowych Action."""
    global _collect, _collect_prev
    for name in list(LOADED):
        for a in LOADED[name]["commands"]:
            if a in actions.ACTIONS:
                actions.ACTIONS.remove(a)
    LOADED.clear()
    install_examples()
    if not PLUGIN_DIR.is_dir():
        return []
    added = []
    for path in sorted(PLUGIN_DIR.glob("*.py"), key=lambda p: p.name.casefold()):
        if path.name.startswith(("_", ".")):
            continue
        entry = {"path": path, "commands": [], "previews": [], "error": None}
        LOADED[path.name] = entry
        _collect = []
        _collect_prev = []
        try:
            mod_name = f"rc_wtyczka_{path.stem}"
            spec = importlib.util.spec_from_file_location(mod_name, path)
            mod = importlib.util.module_from_spec(spec)
            mod.polecenie = polecenie
            mod.podglad = podglad
            mod.RC = RC
            sys.modules[mod_name] = mod
            spec.loader.exec_module(mod)
        except Exception:                                  # noqa: BLE001
            entry["error"] = traceback.format_exc()
            _collect = _collect_prev = None
            continue
        entry["previews"] = _collect_prev
        _collect_prev = None
        for fn, nazwa, skrot, ikona, menu in _collect:
            aid = f"{PREFIX}{path.stem}:{fn.__name__}"
            a = actions.Action(str(nazwa), _wrap(fn, path.name), skrot or None, None, ikona or "plugins",
                               (), aid, None)
            a.plugin_file = path.name
            a.in_menu = menu
            a.doc = (fn.__doc__ or "").strip()
            entry["commands"].append(a)
            actions.ACTIONS.append(a)
            added.append(a)
        _collect = None
    return added


def errors():
    return {n: e["error"] for n, e in LOADED.items() if e["error"]}


def edit_plugin(win, path):
    from .actions import _editor
    path = str(path)
    ed = _editor()
    if ed:
        subprocess.Popen([ed, path], start_new_session=True)
    else:
        from .openwith import open_default
        open_default(path, win)


NEW_TEMPLATE = '''"""{title} – moja wtyczka do Rav Commandera.

Opis: co robi ta wtyczka (wpisz tutaj).
Po zapisaniu pliku: Narzędzia → Wtyczki → Przeładuj wtyczki (Ctrl+Alt+R).
"""


@polecenie("{title}", ikona="plugins")
def {func}(rc):
    # rc.zaznaczone – lista zaznaczonych plików, rc.folder – bieżący folder
    for plik in rc.zaznaczone:
        print(plik.name)          # print pisze do terminala, z którego uruchomiono program
    rc.komunikat(f"Zaznaczono {{len(rc.zaznaczone)}} plików w folderze {{rc.folder}}")
'''


def new_plugin(win):
    name, ok = QInputDialog.getText(win, "Nowa wtyczka", "Nazwa wtyczki (np. Moje porządki):")
    if not ok or not name.strip():
        return
    import re
    import unicodedata
    plain = unicodedata.normalize("NFKD", name.strip().replace("ł", "l").replace("Ł", "L"))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    func = re.sub(r"\W+", "_", plain.lower()).strip("_") or "moja_wtyczka"
    if func[0].isdigit():
        func = "w_" + func
    PLUGIN_DIR.mkdir(parents=True, exist_ok=True)
    path = PLUGIN_DIR / f"{func}.py"
    if path.exists():
        QMessageBox.information(win, "Nowa wtyczka", f"Plik {path.name} już istnieje – otwieram go.")
    else:
        path.write_text(NEW_TEMPLATE.format(title=name.strip().replace('"', "'"), func=func), encoding="utf-8")
    edit_plugin(win, path)
    reload(win, quiet=True)


def reload(win, quiet=False):
    """Narzędzia → Wtyczki → Przeładuj: nowe skróty, przyciski i menu bez restartu."""
    load_all(win)
    win.rebuild_plugin_actions()
    errs = errors()
    n = sum(len(e["commands"]) for e in LOADED.values())
    npv = sum(len(e.get("previews", [])) for e in LOADED.values())
    panes = [getattr(getattr(win, "preview", None), "pane", None)]
    panes += [getattr(pn, "preview_pane", None) for pn in (getattr(win, "left", None), getattr(win, "right", None))]
    for pane in panes:                                   # podgląd od razu z nową wersją wtyczki
        if pane is not None and pane.path and pane.isVisible():
            pane.show_path(pane.path, force=True)
    win.statusBar().showMessage(f"Wtyczki: {len(LOADED)} plików, poleceń: {n}, podglądów: {npv}"
                                + (f", z błędami: {len(errs)}" if errs else ""), 6000)
    if errs and not quiet:
        name, tb = next(iter(errs.items()))
        show_error(win, name, tb)


def open_folder(win):
    PLUGIN_DIR.mkdir(parents=True, exist_ok=True)
    win.active.set_path(str(PLUGIN_DIR))


def open_readme(win):
    p = PLUGIN_DIR / "CZYTAJ-MNIE.txt"
    install_examples()
    if p.exists():
        edit_plugin(win, p)
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(PLUGIN_DIR)))


def fill_menu(win, menu):
    """Zawartość menu Narzędzia → Wtyczki (budowana przy każdym otwarciu)."""
    from PySide6.QtGui import QIcon
    menu.clear()
    any_cmd = False
    for name, e in LOADED.items():
        for a in e["commands"]:
            if getattr(a, "in_menu", True) and a.id in win.qactions:
                menu.addAction(win.qactions[a.id])
                any_cmd = True
        if e["error"]:
            act = menu.addAction(QIcon.fromTheme("dialog-error"), f"Błąd w {name} – pokaż")
            act.triggered.connect(lambda _=False, n=name, tb=e["error"]: show_error(win, n, tb))
    if not any_cmd:
        menu.addAction("(brak poleceń – zobacz przykłady w folderze wtyczek)").setEnabled(False)
    menu.addSeparator()
    if getattr(win, "act_plug_reload", None) is not None:
        menu.addAction(win.act_plug_reload)
    menu.addAction(QIcon.fromTheme("document-new"), "Nowa wtyczka…", lambda: new_plugin(win))
    menu.addAction(QIcon.fromTheme("folder-open"), "Otwórz folder wtyczek", lambda: open_folder(win))
    menu.addAction(QIcon.fromTheme("help-contents"), "Jak pisać wtyczki (CZYTAJ-MNIE)", lambda: open_readme(win))


def matches(name, pattern):
    return fnmatch.fnmatch(name.casefold(), pattern.casefold())
