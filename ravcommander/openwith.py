"""Otwieranie plików: domyślny program z systemu i „Otwórz za pomocą…”.

Do 1.1 pliki szły przez QDesktopServices. Na KDE Qt potrafi wtedy pytać portal XDG, który za każdym
razem pokazuje okno „Czym otworzyć?” i nie pamięta „Zawsze używaj”. Teraz:
1. domyślny program bierzemy z mimeapps.list (to samo, co ustawiasz w Ustawieniach systemowych KDE),
2. gdy go nie ma, otwieramy przez kde-open / xdg-open (jak Dolphin),
3. w PPM jest „Otwórz za pomocą” z listą programów dla danego typu i „Inny program…”.
"""
import configparser
import os
import shlex
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QMimeDatabase, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QVBoxLayout,
)

_MDB = QMimeDatabase()
_CACHE = {"apps": None, "stamp": None}


def _data_dirs():
    home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    dirs = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    out = [home] + [d for d in dirs.split(":") if d]
    for extra in ("/var/lib/flatpak/exports/share", str(Path.home() / ".local/share/flatpak/exports/share")):
        if extra not in out:
            out.append(extra)
    return out


def _config_dirs():
    home = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    dirs = os.environ.get("XDG_CONFIG_DIRS") or "/etc/xdg"
    return [home] + [d for d in dirs.split(":") if d]


def _mimeapps_files():
    """Pliki mimeapps.list w kolejności ważności (pierwszy wygrywa)."""
    out = []
    for d in _config_dirs():
        out += [Path(d) / "kde-mimeapps.list", Path(d) / "mimeapps.list"]
    for d in _data_dirs():
        out += [Path(d) / "applications" / "kde-mimeapps.list", Path(d) / "applications" / "mimeapps.list"]
    return [p for p in out if p.is_file()]


def _read_ini(path):
    cp = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return None
    return cp


def _split(v):
    return [x.strip() for x in (v or "").split(";") if x.strip()]


def all_apps():
    """{id_pliku_desktop: dict(name, exec, icon, mimes, terminal, path)} – programy z menu."""
    dirs = [Path(d) / "applications" for d in _data_dirs()]
    stamp = tuple((str(d), d.stat().st_mtime) for d in dirs if d.is_dir())
    if _CACHE["apps"] is not None and _CACHE["stamp"] == stamp:
        return _CACHE["apps"]
    apps = {}
    lang = "pl"
    for base in dirs:
        if not base.is_dir():
            continue
        for f in sorted(base.rglob("*.desktop")):
            app_id = str(f.relative_to(base)).replace("/", "-")
            if app_id in apps:           # wcześniejszy katalog (użytkownika) wygrywa
                continue
            cp = _read_ini(f)
            if cp is None or not cp.has_section("Desktop Entry"):
                continue
            e = cp["Desktop Entry"]
            if e.get("Type", "Application") != "Application" or e.get("Hidden", "false") == "true":
                apps[app_id] = None
                continue
            if not e.get("Exec"):
                continue
            apps[app_id] = dict(
                id=app_id, name=e.get(f"Name[{lang}]") or e.get("Name") or app_id,
                exec=e.get("Exec"), icon=e.get("Icon") or "application-x-executable",
                mimes=_split(e.get("MimeType")), terminal=e.get("Terminal", "false") == "true",
                nodisplay=e.get("NoDisplay", "false") == "true", path=str(f))
    apps = {k: v for k, v in apps.items() if v}
    _CACHE.update(apps=apps, stamp=stamp)
    return apps


def mime_of(path):
    return _MDB.mimeTypeForFile(str(path))


def _mime_chain(path):
    """Typ pliku + typy nadrzędne (np. text/x-python → text/plain)."""
    mt = mime_of(path)
    names = [mt.name()] + list(mt.aliases())
    for a in mt.allAncestors():
        if a not in names:
            names.append(a)
    return names


def _associations():
    """(domyślne, dodane, usunięte) z mimeapps.list."""
    default, added, removed = {}, {}, {}
    for f in _mimeapps_files():
        cp = _read_ini(f)
        if cp is None:
            continue
        for sec, target in (("Default Applications", default), ("Added Associations", added),
                            ("Removed Associations", removed)):
            if cp.has_section(sec):
                for k, v in cp[sec].items():
                    target.setdefault(k, [])
                    target[k] += [x for x in _split(v) if x not in target[k]]
    return default, added, removed


def apps_for(path):
    """Programy dla pliku: [app, …], domyślny na początku. Druga wartość: czy domyślny był ustawiony."""
    apps = all_apps()
    default, added, removed = _associations()
    out, seen = [], set()
    has_default = False

    def add(app_id):
        if app_id in apps and app_id not in seen:
            seen.add(app_id)
            out.append(apps[app_id])
            return True
        return False

    chain = _mime_chain(path)
    for m in chain:
        for a in default.get(m, []):
            if add(a):
                has_default = True
                break
        if has_default:
            break
    for m in chain:
        for a in added.get(m, []):
            add(a)
    for m in chain:
        for app in apps.values():
            if m in app["mimes"] and app["id"] not in removed.get(m, []):
                add(app["id"])
    return out, has_default


def _expand_exec(app, files):
    """Pole Exec z pliku .desktop → lista argumentów (kody %f %F %u %U)."""
    try:
        args = shlex.split(app["exec"])
    except ValueError:
        args = app["exec"].split()
    out, used = [], False
    for a in args:
        if a in ("%F", "%U"):
            out += files
            used = True
        elif a in ("%f", "%u"):
            out += files[:1]
            used = True
        elif a == "%i":
            if app.get("icon"):
                out += ["--icon", app["icon"]]
        elif a == "%c":
            out.append(app["name"])
        elif a == "%k":
            out.append(app.get("path", ""))
        elif len(a) == 2 and a[0] == "%":
            continue
        else:
            out.append(a.replace("%%", "%"))
    if not used:
        out += files
    if app.get("terminal"):
        out = ["konsole", "-e"] + out
    return out


def launch_app(app, files, cwd=None):
    from . import archive
    if any(archive.inside(f) for f in files):        # plik z archiwum: najpierw wypakuj
        files = archive.materialize(None, files)
        if not files:
            return True
        cwd = None
    args = _expand_exec(app, [str(f) for f in files])
    try:
        subprocess.Popen(args, cwd=cwd or str(Path(files[0]).parent) if files else None, start_new_session=True)
        return True
    except OSError:
        return False


def _head(path, n=4):
    try:
        with open(path, "rb") as f:
            return f.read(n)
    except OSError:
        return b""


def _run(args, cwd, terminal=False):
    if terminal:
        args = ["konsole", "--hold", "--workdir", cwd, "-e"] + args
    try:
        subprocess.Popen(args, cwd=cwd, start_new_session=True)
        return True
    except OSError as e:
        QMessageBox.warning(None, "Uruchom", f"Nie udało się uruchomić:\n{args[0]}\n\n{e}")
        return True


def try_execute(path, parent=None):
    """Programy i skrypty uruchamiamy sami (kde-open / KIO ich nie uruchomi „ze względów bezpieczeństwa”).
    Zwraca True, gdy plik został obsłużony."""
    from PySide6.QtWidgets import QMessageBox as MB
    p = Path(path)
    if not p.is_file():
        return False
    cwd = str(p.parent)
    name = p.name
    head = _head(path)
    is_elf = head == b"\x7fELF"
    is_appimage = name.lower().endswith(".appimage")
    is_exec = os.access(path, os.X_OK)
    if name.endswith(".desktop"):
        cp = _read_ini(path)
        if cp is not None and cp.has_section("Desktop Entry") and cp["Desktop Entry"].get("Exec"):
            e = cp["Desktop Entry"]
            app = dict(id=name, name=e.get("Name") or name, exec=e.get("Exec"), icon=e.get("Icon") or "",
                       terminal=e.get("Terminal", "false") == "true", path=str(p))
            args = _expand_exec(app, [])
            return _run(args, e.get("Path") or cwd)
        return False
    if is_elf or is_appimage:
        if not is_exec:
            b = MB.question(parent, "Uruchom program",
                            f"„{name}” to program, ale nie ma prawa wykonywania.\n"
                            "Nadać prawo wykonywania i uruchomić?", MB.Yes | MB.No, MB.Yes)
            if b != MB.Yes:
                return True
            try:
                os.chmod(path, os.stat(path).st_mode | 0o111)
            except OSError as e:
                MB.warning(parent, "Uruchom program", str(e))
                return True
        return _run([str(p)], cwd)
    if is_exec and head[:2] == b"#!":
        box = MB(parent)
        box.setWindowTitle("Plik wykonywalny")
        box.setIcon(MB.Question)
        box.setText(f"„{name}” to skrypt z prawem wykonywania.\nCo zrobić?")
        b_run = box.addButton("Uruchom", MB.AcceptRole)
        b_term = box.addButton("Uruchom w terminalu", MB.AcceptRole)
        b_open = box.addButton("Otwórz", MB.ActionRole)
        box.addButton("Anuluj", MB.RejectRole)
        box.setDefaultButton(b_term)
        box.exec()
        c = box.clickedButton()
        if c is b_run:
            return _run([str(p)], cwd)
        if c is b_term:
            return _run([str(p)], cwd, terminal=True)
        return c is not b_open           # „Otwórz” idzie dalej do programu domyślnego
    return False


def open_default(path, parent=None):
    """Otwiera plik programem domyślnym z systemu – bez pytania, jak Dolphin.
    Programy (ELF, AppImage), skrypty z prawem wykonywania i pliki .desktop uruchamiamy sami."""
    path = str(path)
    from . import archive
    if archive.inside(path):
        real = archive.materialize(parent and parent.window(), [path])
        if not real:
            return True
        path = real[0]
    if try_execute(path, parent):
        return True
    apps, has_default = apps_for(path)
    if has_default and launch_app(apps[0], [path]):
        return True
    for tool in (["kde-open"], ["kde-open5"], ["xdg-open"]):
        if shutil.which(tool[0]):
            try:
                subprocess.Popen(tool + [path], start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except OSError:
                pass
    if apps and launch_app(apps[0], [path]):
        return True
    return QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def set_default(app_id, path):
    """Ustawia domyślny program dla typu pliku (ten sam zapis, co Ustawienia systemowe KDE)."""
    mime = mime_of(path).name()
    if shutil.which("xdg-mime"):
        r = subprocess.run(["xdg-mime", "default", app_id, mime], capture_output=True)
        if r.returncode == 0:
            return True
    f = Path(_config_dirs()[0]) / "mimeapps.list"
    cp = _read_ini(f) if f.exists() else None
    if cp is None:
        cp = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
        cp.optionxform = str
    if not cp.has_section("Default Applications"):
        cp.add_section("Default Applications")
    cp["Default Applications"][mime] = app_id + ";"
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "w", encoding="utf-8") as fh:
            cp.write(fh, space_around_delimiters=False)
        return True
    except OSError:
        return False


def fill_open_with_menu(menu, paths, parent):
    """Podmenu „Otwórz za pomocą”: programy dla typu pierwszego pliku + „Inny program…”."""
    paths = [str(p) for p in paths]
    apps, has_default = apps_for(paths[0])
    for i, app in enumerate(apps[:15]):
        label = app["name"] + ("  (domyślny)" if i == 0 and has_default else "")
        menu.addAction(QIcon.fromTheme(app["icon"], QIcon.fromTheme("application-x-executable")), label,
                       lambda a=app: launch_app(a, paths))
    if apps:
        menu.addSeparator()
    menu.addAction(QIcon.fromTheme("document-open"), "Inny program…",
                   lambda: OpenWithDialog(parent, paths).exec())


class OpenWithDialog(QDialog):
    """Wybór dowolnego programu z menu; opcjonalnie ustawia go jako domyślny dla tego typu pliku."""

    def __init__(self, parent, paths):
        super().__init__(parent)
        self.paths = paths
        mt = mime_of(paths[0])
        self.setWindowTitle("Otwórz za pomocą")
        self.resize(460, 520)
        lay = QVBoxLayout(self)
        what = Path(paths[0]).name if len(paths) == 1 else f"{len(paths)} plików"
        lay.addWidget(QLabel(f"Otwórz <b>{what}</b><br><small>typ: {mt.comment()} ({mt.name()})</small>"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Szukaj programu…")
        self.search.setClearButtonEnabled(True)
        lay.addWidget(self.search)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        suggested, _ = apps_for(paths[0])
        sug_ids = {a["id"] for a in suggested}
        rest = sorted((a for a in all_apps().values() if a["id"] not in sug_ids and not a["nodisplay"]),
                      key=lambda a: a["name"].lower())
        for a in suggested + rest:
            it = QListWidgetItem(QIcon.fromTheme(a["icon"], QIcon.fromTheme("application-x-executable")), a["name"])
            it.setData(Qt.UserRole, a)
            if a["id"] in sug_ids:
                f = it.font()
                f.setBold(True)
                it.setFont(f)
                it.setToolTip("Program obsługuje ten typ pliku")
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)
        self.always = QCheckBox(f"Zawsze otwieraj pliki „{mt.comment()}” tym programem")
        self.always.setToolTip("Zapisuje domyślny program w systemie (~/.config/mimeapps.list),\n"
                               "tak samo jak Ustawienia systemowe KDE → Powiązania plików.")
        lay.addWidget(self.always)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Otwórz")
        bb.button(QDialogButtonBox.Cancel).setText("Anuluj")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.search.textChanged.connect(self._filter)
        self.list.itemDoubleClicked.connect(lambda _i: self._ok())

    def _filter(self, text):
        t = text.lower().strip()
        first = None
        for i in range(self.list.count()):
            it = self.list.item(i)
            hide = bool(t) and t not in it.text().lower()
            it.setHidden(hide)
            if not hide and first is None:
                first = it
        if first is not None:
            self.list.setCurrentItem(first)

    def _ok(self):
        it = self.list.currentItem()
        if it is None or it.isHidden():
            return
        app = it.data(Qt.UserRole)
        if self.always.isChecked() and not set_default(app["id"], self.paths[0]):
            QMessageBox.warning(self, "Otwórz za pomocą", "Nie udało się zapisać programu domyślnego.")
        launch_app(app, self.paths)
        self.accept()


# ------------------------------------------------------------ 2.0: ulubiony program z menu KDE
def favorite_from_app(app):
    """Program z menu (plik .desktop) → wpis paska ulubionych {name, cmd, icon}.
    Z pola Exec zostają kody %f %F %u %U (obsługuje je MainWindow.launch), reszta kodów znika."""
    try:
        args = shlex.split(app["exec"])
    except ValueError:
        args = app["exec"].split()
    keep = {"%f", "%F", "%u", "%U"}
    args = [a for a in args if a in keep or not (len(a) == 2 and a[0] == "%")]
    if app.get("terminal"):
        args = ["konsole", "-e"] + args
    return {"name": app["name"], "cmd": shlex.join(args), "icon": app.get("icon") or "application-x-executable"}


def favorite_from_file(path):
    """Plik przeciągnięty na pasek (.desktop albo plik wykonywalny) → wpis paska, inaczej None."""
    p = Path(path)
    if p.suffix == ".desktop":
        cp = _read_ini(p)
        if cp is None or not cp.has_section("Desktop Entry") or not cp["Desktop Entry"].get("Exec"):
            return None
        e = cp["Desktop Entry"]
        return favorite_from_app(dict(name=e.get("Name[pl]") or e.get("Name") or p.stem, exec=e.get("Exec"),
                                      icon=e.get("Icon"), terminal=e.get("Terminal", "false") == "true"))
    if p.is_file() and os.access(p, os.X_OK):
        return {"name": p.stem, "cmd": shlex.quote(str(p)), "icon": p.stem}
    return None


class ProgramPickerDialog(QDialog):
    """Dodaj ulubiony program: lista programów z menu KDE (z wyszukiwaniem) zamiast drzewka katalogów."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Dodaj ulubiony program")
        self.resize(460, 560)
        self.result_prog = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Wybierz program z menu KDE. Inny plik możesz też przeciągnąć z panelu na pasek."))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Szukaj programu…")
        self.search.setClearButtonEnabled(True)
        lay.addWidget(self.search)
        self.list = QListWidget()
        lay.addWidget(self.list, 1)
        for a in sorted((a for a in all_apps().values() if not a["nodisplay"]), key=lambda a: a["name"].lower()):
            it = QListWidgetItem(QIcon.fromTheme(a["icon"], QIcon.fromTheme("application-x-executable")), a["name"])
            it.setData(Qt.UserRole, a)
            it.setToolTip(a["exec"])
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Dodaj")
        bb.button(QDialogButtonBox.Cancel).setText("Anuluj")
        self.file_btn = bb.addButton("Z pliku…", QDialogButtonBox.ActionRole)
        self.file_btn.setToolTip("Wybierz plik programu z dysku (jak dawniej)")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        self.file_btn.clicked.connect(self._from_file)
        lay.addWidget(bb)
        self.search.textChanged.connect(lambda t: OpenWithDialog._filter(self, t))
        self.list.itemDoubleClicked.connect(lambda _i: self._ok())
        self.search.setFocus()

    def _ok(self):
        it = self.list.currentItem()
        if it is None or it.isHidden():
            return
        self.result_prog = favorite_from_app(it.data(Qt.UserRole))
        self.accept()

    def _from_file(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, "Wybierz program", "/usr/bin")
        if path:
            self.result_prog = favorite_from_file(path) or {"name": Path(path).stem, "cmd": shlex.quote(path),
                                                            "icon": Path(path).stem}
            self.accept()
