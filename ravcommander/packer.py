"""Pakowanie i rozpakowywanie archiwów: ZIP, 7z, tar.gz/xz/zst, archiwa wieloczęściowe,
hasła, archiwa samorozpakowujące. Robotę wykonują programy systemowe (7z, zip, tar),
a ten moduł składa polecenia, pokazuje postęp i sprząta po anulowaniu.

Na Garudzie/Arch: sudo pacman -S 7zip zip zstd
"""
import datetime
import glob
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QSlider,
    QToolButton, QVBoxLayout, QWidget,
)

from PySide6.QtCore import QFile

MB = 1024 * 1024
FAT32_MAX = 4 * 1024 ** 3 - 1          # 4 GiB − 1 bajt: największy plik na FAT32
DISCORD = 9 * MB

FORMATS = {               # klucz: (opis, rozszerzenie)
    "zip": ("ZIP", ".zip"),
    "7z": ("7-Zip", ".7z"),
    "tar.gz": ("tar.gz (gzip)", ".tar.gz"),
    "tar.xz": ("tar.xz (xz – mocna kompresja)", ".tar.xz"),
    "tar.zst": ("tar.zst (zstd – bardzo szybkie)", ".tar.zst"),
}

SPLIT_PRESETS = [         # (opis, bajty); 0 = bez podziału, -1 = własny rozmiar
    ("Bez podziału", 0),
    ("9 MB – Discord", DISCORD),
    ("25 MB – e-mail", 25 * MB),
    ("100 MB", 100 * MB),
    ("700 MB – CD", 700 * MB),
    ("4 GB – FAT32 (maks. 4 GiB − 1 B)", FAT32_MAX),
    ("4,7 GB – DVD", 4700 * 1000 * 1000),
    ("Własny rozmiar…", -1),
]

LEVELS = ["Bez kompresji", "Najszybsza", "Szybka", "Normalna", "Mocna", "Maksymalna"]
LEVEL_7Z = [0, 1, 3, 5, 7, 9]
LEVEL_ZIP = [0, 1, 3, 6, 8, 9]
LEVEL_GZ = [1, 1, 3, 6, 8, 9]
LEVEL_XZ = [0, 0, 3, 6, 8, 9]
LEVEL_ZST = [1, 1, 3, 9, 15, 19]

ARCHIVE_RE = re.compile(r"\.(zip|7z|rar|tar|tgz|tbz2|txz|tar\.(gz|bz2|xz|zst)|gz|xz|zst|bz2|"
                        r"7z\.001|zip\.001|001|z01)$|\.tar\.(gz|xz|zst)\.000$", re.I)


def tool(*names):
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return None


def seven_zip():
    return tool("7z", "7zz", "7za")


def sfx_module(kind="linux"):
    names = ["7zCon.sfx"] if kind == "linux" else ["7z.sfx", "7zS2.sfx"]
    for d in ("/usr/lib/7zip", "/usr/lib/p7zip", "/usr/libexec/7zip", "/usr/share/7zip"):
        for n in names:
            if os.path.isfile(os.path.join(d, n)):
                return os.path.join(d, n)
    return None


def human(n):
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.2f} {u}".replace(".00", "")
        n /= 1024


def default_name(paths, here):
    if len(paths) == 1:
        p = Path(paths[0])
        return p.name if p.is_dir() else (p.stem if not p.name.startswith(".") else p.name)
    return Path(here).name or "archiwum"


def unique(base_path, ext):
    """archiwum.zip, a gdy istnieje: archiwum (2).zip …"""
    cand = Path(f"{base_path}{ext}")
    n = 1
    while cand.exists() or glob.glob(glob.escape(str(cand)) + ".*"):
        n += 1
        cand = Path(f"{base_path} ({n}){ext}")
    return cand


# ============================================================================ uruchamianie
class Job:
    def __init__(self, title, program, args, cwd, outputs, parse_percent=False, after=None, progress=None):
        self.title, self.program, self.args, self.cwd = title, program, args, cwd
        self.outputs = outputs            # wzorce glob plików do usunięcia przy anulowaniu/błędzie
        self.parse_percent = parse_percent or progress is not None
        self.after = after                # funkcja wywoływana po sukcesie (np. nagłówek .run)
        # progress(tekst) -> procent albo None; domyślnie szukamy „NN%” (7z -bsp1, pvcat)
        self.progress = progress or _percent


def _percent(text):
    m = re.findall(r"(\d{1,3})%", text)
    return int(m[-1]) if m else None


SETSID = shutil.which("setsid")      # 2.0: util-linux; uruchamia zadanie we własnej grupie procesów

PVCAT = str(Path(__file__).with_name("pvcat.py"))


def pvcat(*files):
    """Polecenie powłoki: czyta pliki (np. części archiwum) na stdout, procenty na stderr."""
    import sys
    if not os.path.isfile(PVCAT) or "python" not in os.path.basename(sys.executable).lower():
        return " ".join(shlex.quote(x) for x in ("cat", *files))   # wersja jednoplikowa: bez procentów
    return " ".join(shlex.quote(x) for x in (sys.executable, PVCAT, *files))


def _dir_bytes(paths):
    total = 0
    for p in paths:
        p = Path(p)
        if p.is_dir() and not p.is_symlink():
            for root, _d, files in os.walk(p):
                for f in files:
                    try:
                        total += os.lstat(os.path.join(root, f)).st_size
                    except OSError:
                        pass
        else:
            try:
                total += p.lstat().st_size
            except OSError:
                pass
    return total


def tar_checkpoint_progress(total):
    """GNU tar --checkpoint: co 200 rekordów (po 10 KiB) wypisuje „CP<n>” – z tego procent."""
    def f(text):
        m = re.findall(r"CP(\d+)", text)
        if not m or not total:
            return None
        return min(99, int(int(m[-1]) * 10240 * 100 / total))
    return f


TAR_CP = "--checkpoint=200 --checkpoint-action=echo=CP%u"


def zip_count_progress(text):
    """zip -dc: „  3/  5   adding: …” = zrobione / pozostałe."""
    m = re.findall(r"^\s*(\d+)/\s*(\d+)", text, re.M)
    if not m:
        return None
    done, left = int(m[-1][0]), int(m[-1][1])
    return int(100 * done / max(1, done + left))


class Runner(QObject):
    """Wykonuje listę zadań po kolei, z oknem postępu i przyciskiem Anuluj."""

    finished = Signal(bool, str)

    def __init__(self, parent, title, jobs, on_success=None, keep_going=False):
        super().__init__(parent)
        self.keep_going = keep_going      # przy błędzie jednego zadania rób dalej (rozpakowywanie)
        self.errors = []
        self.parent_w, self.jobs, self.on_success = parent, list(jobs), on_success
        self.done_outputs = []
        self.done_jobs = []               # 2.0: (zadanie, pliki sprzed startu) – do sprzątania po Anuluj
        self.clean_all_on_cancel = False
        self._existing = set()
        from .progresswin import ProgressWin
        self.dlg = ProgressWin(parent, title)
        self.dlg.canceled.connect(self.cancel)
        self.proc = None
        self.cancelled = False
        self.err = ""
        self.total = len(self.jobs)

    def start(self):
        self._next()

    def _close_dialog(self):
        try:
            self.dlg.canceled.disconnect(self.cancel)   # zamknięcie okna Qt traktuje jak „Anuluj”
        except (RuntimeError, TypeError):
            pass
        self.dlg.close()

    def _next(self):
        if not self.jobs:
            self._close_dialog()
            if self.errors:
                QMessageBox.warning(self.parent_w, "Błąd", "\n\n".join(self.errors)[-3000:])
                self.finished.emit(False, self.errors[0])
                return
            if self.on_success:
                self.on_success()
            self.finished.emit(True, "")
            return
        self.job = self.jobs.pop(0)
        n = self.total - len(self.jobs)
        self.dlg.setLabelText(f"{self.job.title}" + (f"  ({n}/{self.total})" if self.total > 1 else ""))
        if self.job.parse_percent:
            self.dlg.setRange(0, 100)
            self.dlg.setValue(0)
        else:
            self.dlg.setRange(0, 0)       # „mrugający” pasek, gdy program nie podaje procentów
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(self.job.cwd)
        self.proc.setProcessChannelMode(QProcess.SeparateChannels)
        self.proc.readyReadStandardOutput.connect(self._out)
        self.proc.readyReadStandardError.connect(self._errout)
        self._errbuf = ""
        self.proc.finished.connect(self._done)
        self.proc.errorOccurred.connect(self._error)
        self.err = ""
        # 2.0: zapamiętujemy, co już było (np. plik o tej samej nazwie) – sprzątanie usuwa tylko nowe pliki
        self._existing = {f for pat in self.job.outputs for f in glob.glob(pat)}
        if SETSID:      # 2.0: własna grupa procesów – Anuluj zabija też tar/gzip/split, a nie tylko bash
            self.proc.start(SETSID, [self.job.program, *self.job.args])
        else:
            self.proc.start(self.job.program, self.job.args)

    def _out(self):
        data = bytes(self.proc.readAllStandardOutput()).decode(errors="replace")
        self._parse(data)

    def _errout(self):
        data = bytes(self.proc.readAllStandardError()).decode(errors="replace")
        rest = self._parse(data)
        self._errbuf = (self._errbuf + rest)[-20000:]

    def _parse(self, data):
        """Procent z wyjścia programu; zwraca tekst bez linii postępu (do komunikatu o błędzie)."""
        if self.job.parse_percent:
            v = self.job.progress(data)
            if v is not None:
                self.dlg.setValue(max(self.dlg.value(), min(100, v)))
        return "\n".join(ln for ln in data.replace("\b", "\n").replace("\r", "\n").splitlines()
                         if ln.strip() and not re.fullmatch(r"\s*(\d{1,3}%.*|tar: CP\d+|PV\s.*)", ln))

    def _error(self, e):
        if e == QProcess.FailedToStart:
            self._fail(f"Nie udało się uruchomić {self.job.program}.")

    def _done(self, code, _status):
        if self.cancelled:
            return
        self._errout()
        self.err = self._errbuf.strip()
        if code != 0:
            self._fail(self.err[-1200:] or f"Kod błędu {code}")
            return
        self.done_jobs.append((self.job, self._existing))
        try:
            if self.job.after:
                self.job.after()
        except Exception as ex:  # noqa: BLE001
            self._fail(str(ex))
            return
        self._next()

    def _cleanup(self, job, existing=None):
        existing = self._existing if existing is None else existing
        for pat in job.outputs:
            for f in glob.glob(pat):
                if f in existing:
                    continue
                try:
                    if os.path.isdir(f):
                        shutil.rmtree(f)      # tylko świeżo utworzony folder rozpakowywania
                    else:
                        os.remove(f)
                except OSError:
                    pass

    def _fail(self, msg):
        if self.keep_going:
            self._cleanup(self.job)
            self.errors.append(f"{self.job.title}\n{msg[-600:]}")
            self._next()
            return
        self._close_dialog()
        self._cleanup(self.job)
        QMessageBox.warning(self.parent_w, "Błąd", f"{self.job.title}\n\n{msg}")
        self.finished.emit(False, msg)

    def cancel(self):
        if self.cancelled:
            return
        self.cancelled = True
        if self.proc and self.proc.state() != QProcess.NotRunning:
            pid = self.proc.processId()
            if SETSID and pid > 0:
                import signal
                for sig in (signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(pid, sig)
                    except OSError:
                        break
                    if self.proc.waitForFinished(1500):
                        break
            self.proc.kill()
            self.proc.waitForFinished(2000)
        self._cleanup(self.job)
        if self.clean_all_on_cancel:     # 2.0: pakowanie – znikają też archiwa skończone w tej samej operacji
            for job, existing in self.done_jobs:
                self._cleanup(job, existing)
        self._close_dialog()
        self.finished.emit(False, "Anulowano")


def run(win, title, jobs, on_success=None, keep_going=False):
    r = Runner(win, title, jobs, on_success, keep_going)
    win._runners = getattr(win, "_runners", [])
    win._runners.append(r)

    def fin(ok, msg):
        win._runners.remove(r)
        win.refresh_panels()
        if ok:
            win.statusBar().showMessage(f"{title}: gotowe", 5000)
        elif msg == "Anulowano":
            win.statusBar().showMessage(f"{title}: anulowano", 4000)

    r.finished.connect(fin)
    r.start()
    return r


# ============================================================================ pakowanie
class PackOptions(dict):
    """fmt, level(0–5), split(bajty, 0=bez), password, encrypt_names, sfx(None/'linux'/'windows'),
    test, delete_after, separate, exclude, date, dest, name"""


def missing_tools(opts):
    if opts["fmt"] == "7z" or opts.get("sfx") or (opts["fmt"] == "zip" and (opts.get("password"))):
        if not seven_zip():
            return "7z (sudo pacman -S 7zip)"
    if opts["fmt"] == "zip" and not opts.get("password") and not tool("zip") and not seven_zip():
        return "zip (sudo pacman -S zip)"
    if opts["fmt"] == "tar.zst" and not tool("zstd"):
        return "zstd (sudo pacman -S zstd)"
    return None


def build_jobs(paths, opts):
    """Zwraca listę zadań i listę plików wynikowych (pierwsza część / archiwum)."""
    groups = [[p] for p in paths] if opts.get("separate") else [list(paths)]
    jobs, results = [], []
    for group in groups:
        src_dir = str(Path(group[0]).parent)
        names = [Path(p).name for p in group]
        base = opts["name"] if not opts.get("separate") or len(groups) == 1 else default_name(group, src_dir)
        if opts.get("date"):
            base += datetime.date.today().strftime("_%Y-%m-%d")
        jobs_g, first = _jobs_for(names, src_dir, Path(opts["dest"]) / base, opts)
        jobs += jobs_g
        results.append(first)
    return jobs, results


def _excludes_7z(opts):
    return [f"-xr!{x}" for x in opts.get("exclude", [])]


def _jobs_for(names, src_dir, base, opts):
    fmt, lvl, split = opts["fmt"], opts.get("level", 3), opts.get("split", 0)
    pw = opts.get("password") or ""
    sz = seven_zip()
    title = f"Pakowanie: {base.name}"

    # --- archiwum samorozpakowujące (7z + moduł SFX)
    if opts.get("sfx"):
        out = unique(base, ".run" if opts["sfx"] == "linux" else ".exe")
        args = ["a", "-t7z", f"-mx={LEVEL_7Z[lvl]}", f"-sfx{sfx_module(opts['sfx'])}", "-bsp1", "-bb0", "-y"]
        if pw:
            args += [f"-p{pw}", "-mhe=on"]
        args += _excludes_7z(opts) + [str(out), "--", *names]

        def make_exec():
            os.chmod(out, 0o755)
        return [Job(title, sz, args, src_dir, [glob.escape(str(out))], True, make_exec)], out

    # --- 7z albo ZIP przez 7z (hasło AES-256)
    if fmt == "7z" or (fmt == "zip" and (pw or not tool("zip"))):
        ext = FORMATS[fmt][1]
        out = unique(base, ext)
        args = ["a", f"-t{'7z' if fmt == '7z' else 'zip'}",
                f"-mx={(LEVEL_7Z if fmt == '7z' else LEVEL_ZIP)[lvl]}", "-bsp1", "-bb0", "-y"]
        if split:
            args.append(f"-v{split}b")
        if pw:
            args.append(f"-p{pw}")
            args.append("-mhe=on" if fmt == "7z" and opts.get("encrypt_names", True) else
                        ("-mem=AES256" if fmt == "zip" else "-mhe=off"))
        args += _excludes_7z(opts) + [str(out), "--", *names]
        first = Path(f"{out}.001") if split else out
        return [Job(title, sz, args, src_dir, [glob.escape(str(out)), f"{glob.escape(str(out))}.*"], True)], first

    # --- ZIP programem zip (standardowe archiwum wieloczęściowe .z01 .z02 … .zip)
    if fmt == "zip":
        out = unique(base, ".zip")
        args = ["-r", f"-{LEVEL_ZIP[lvl]}", "-dc"]
        if split:
            args += ["-s", f"{max(64, split // 1024)}k"]
        args += [str(out), *names]
        for x in opts.get("exclude", []):
            args += ["-x", x, "-x", f"*/{x}"]
        # zip pisze najpierw do pliku tymczasowego „ziXXXXXX” obok archiwum (2.0: też sprzątamy)
        pats = [glob.escape(str(out)), f"{glob.escape(str(out.with_suffix('')))}.z[0-9][0-9]",
                f"{glob.escape(str(out.parent))}/zi??????"]
        return [Job(title, tool("zip"), args, src_dir, pats, progress=zip_count_progress)], out

    # --- tar.gz / tar.xz / tar.zst (z podziałem przez split)
    comp = {"tar.gz": f"gzip -{LEVEL_GZ[lvl]}", "tar.xz": f"xz -{LEVEL_XZ[lvl]} -T0",
            "tar.zst": f"zstd -{LEVEL_ZST[lvl]} -T0 -q"}[fmt]
    ext = FORMATS[fmt][1]
    out = unique(base, ext)
    excl = " ".join(f"--exclude={shlex.quote(x)}" for x in opts.get("exclude", [])) + " " + TAR_CP
    if split:
        script = (f"set -o pipefail; tar -c -I {shlex.quote(comp)} {excl} -f - -- \"$@\" | "
                  f"split -b {split} -d -a 3 - {shlex.quote(str(out))}.")
        first = Path(f"{out}.000")
        pats = [f"{glob.escape(str(out))}.[0-9][0-9][0-9]"]
    else:
        script = f"tar -c -I {shlex.quote(comp)} {excl} -f {shlex.quote(str(out))} -- \"$@\""
        first = out
        pats = [glob.escape(str(out))]
    prog = tar_checkpoint_progress(_dir_bytes([os.path.join(src_dir, n) for n in names]))
    return [Job(title, "bash", ["-c", script, "pack", *names], src_dir, pats, progress=prog)], first


def test_jobs(archives, opts):
    jobs = []
    sz = seven_zip()
    for a in archives:
        a = str(a)
        if opts["fmt"].startswith("tar") and not opts.get("sfx"):
            comp = {"tar.gz": "gzip -d", "tar.xz": "xz -d", "tar.zst": "zstd -d"}[opts["fmt"]]
            src = (f"{pvcat()} {shlex.quote(a[:-4])}.[0-9][0-9][0-9]" if a.endswith(".000")
                   else pvcat(a))
            jobs.append(Job(f"Sprawdzanie: {Path(a).name}", "bash",
                            ["-c", f"set -o pipefail; {src} | tar -t -I {shlex.quote(comp)} -f - > /dev/null"],
                            str(Path(a).parent), [], True))
        elif sz:
            args = ["t", a, "-bsp1", "-bb0"]
            if opts.get("password"):
                args.append(f"-p{opts['password']}")
            jobs.append(Job(f"Sprawdzanie: {Path(a).name}", sz, args, str(Path(a).parent), [], True))
        elif tool("zip") and not opts.get("split"):
            jobs.append(Job(f"Sprawdzanie: {Path(a).name}", tool("zip"), ["-T", a], str(Path(a).parent), []))
    return jobs


def _from_archive(win, paths, dest=None):
    """Pakowanie/rozpakowywanie plików, które leżą w przeglądanym archiwum: najpierw trzeba je skopiować."""
    from . import archive
    if any(archive.inside(p) for p in paths):
        QMessageBox.information(win, "Archiwum", "Te pliki są w archiwum. Najpierw skopiuj je do zwykłego "
                                "folderu (F5 albo przeciągnij do drugiego panelu).")
        return True
    return dest is not None and archive.read_only(win, dest, "Zapisu")


def pack(win, paths, opts):
    """Uruchamia pakowanie wg opcji (z testem i usuwaniem źródeł po sukcesie)."""
    if _from_archive(win, paths, opts.get("dest")):
        return
    miss = missing_tools(opts)
    if miss:
        QMessageBox.warning(win, "Brak programu", f"Do tego potrzebny jest program: {miss}")
        return
    jobs, results = build_jobs(paths, opts)
    if opts.get("test"):
        jobs += test_jobs(results, opts)

    def after_all():
        if opts.get("delete_after"):
            for p in paths:
                QFile.moveToTrash(p)
        names = ", ".join(Path(r).name for r in results[:3]) + (" …" if len(results) > 3 else "")
        win.statusBar().showMessage(f"Utworzono: {names}", 6000)

    r = run(win, "Pakowanie", jobs, after_all)
    r.clean_all_on_cancel = True          # 2.0: Anuluj = żadnych połówek ani archiwów z tej operacji


def quick_pack(win, fmt, split=0):
    """„Spakuj tutaj” – bez pytań, archiwum w folderze aktywnego panelu."""
    paths = win.active.selected_paths()
    if not paths:
        win.statusBar().showMessage("Nic nie zaznaczono", 3000)
        return
    here = win.active.path
    pack(win, paths, PackOptions(fmt=fmt, level=3, split=split, dest=here, name=default_name(paths, here)))


# ============================================================================ okno ustawień
class Section(QWidget):
    """Zwijana sekcja jak w Dolphinie (▸ Pakowanie, ▸ Hasło …)."""

    def __init__(self, title, content, opened=False):
        super().__init__()
        self.btn = QToolButton()
        self.btn.setText(title)
        self.btn.setCheckable(True)
        self.btn.setChecked(opened)
        self.btn.setAutoRaise(True)
        self.btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn.setArrowType(Qt.DownArrow if opened else Qt.RightArrow)
        self.btn.toggled.connect(self._toggle)
        self.content = content
        content.setVisible(opened)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.btn)
        lay.addWidget(content)

    def _toggle(self, on):
        self.btn.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.content.setVisible(on)
        self.window().adjustSize()


class PackDialog(QDialog):
    def __init__(self, win, paths, split_open=True):
        super().__init__(win)
        self.win, self.paths = win, paths
        last = win.config.get("pack_last") or {}
        self.setWindowTitle("Spakuj do archiwum")
        self.setMinimumWidth(500)

        form = QFormLayout()
        dest_row = QHBoxLayout()
        self.dest = QLineEdit(win.active.path)
        pick = QPushButton("…")
        pick.setFixedWidth(32)
        pick.clicked.connect(self._pick)
        other = QPushButton("Drugi panel")
        other.setToolTip(win.other.path)
        other.clicked.connect(lambda: self.dest.setText(win.other.path))
        dest_row.addWidget(self.dest, 1)
        dest_row.addWidget(pick)
        dest_row.addWidget(other)
        form.addRow("Katalog:", dest_row)
        self.name = QLineEdit(default_name(paths, win.active.path))
        form.addRow("Nazwa pliku:", self.name)
        self.fmt = QComboBox()
        for k, (label, ext) in FORMATS.items():
            self.fmt.addItem(f"{label}   ({ext})", k)
        self.fmt.setCurrentIndex(max(0, self.fmt.findData(last.get("fmt", "7z"))))
        form.addRow("Rodzaj:", self.fmt)
        size = sum(_size(p) for p in paths)
        form.addRow("Do spakowania:", QLabel(f"{len(paths)} el., {human(size)}"))

        # --- Pakowanie
        w = QWidget()
        f = QFormLayout(w)
        self.level = QSlider(Qt.Horizontal)
        self.level.setRange(0, len(LEVELS) - 1)
        self.level.setValue(last.get("level", 3))
        self.level_lbl = QLabel()
        self.level.valueChanged.connect(lambda v: self.level_lbl.setText(LEVELS[v]))
        self.level_lbl.setText(LEVELS[self.level.value()])
        lr = QHBoxLayout()
        lr.addWidget(self.level, 1)
        lr.addWidget(self.level_lbl)
        f.addRow("Kompresja:", lr)
        sec_pack = Section("Pakowanie", w, True)

        # --- Archiwum wieloczęściowe
        w = QWidget()
        f = QFormLayout(w)
        self.split = QComboBox()
        for label, b in SPLIT_PRESETS:
            self.split.addItem(label, b)
        self.custom = QDoubleSpinBox()
        self.custom.setRange(0.1, 1_000_000)
        self.custom.setDecimals(1)
        self.custom.setValue(last.get("custom_mb", 50))
        self.custom.setSuffix(" MB")
        self.custom.setEnabled(False)
        self._size = size
        self.split.currentIndexChanged.connect(self._split_changed)
        f.addRow("Rozmiar części:", self.split)
        f.addRow("Własny rozmiar:", self.custom)
        self.parts_lbl = QLabel()
        self.parts_lbl.setStyleSheet("color: gray;")
        f.addRow("", self.parts_lbl)
        self.split.setCurrentIndex(1 if split_open else 0)
        self.custom.valueChanged.connect(self._update_parts)
        sec_split = Section("Archiwum wieloczęściowe", w, split_open)

        # --- Hasło
        w = QWidget()
        f = QFormLayout(w)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        self.show_pw = QCheckBox("Pokaż hasło")
        self.show_pw.toggled.connect(lambda on: [e.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
                                                 for e in (self.pw, self.pw2)])
        self.enc_names = QCheckBox("Szyfruj też nazwy plików (tylko 7z)")
        self.enc_names.setChecked(True)
        f.addRow("Hasło:", self.pw)
        f.addRow("Powtórz:", self.pw2)
        f.addRow("", self.show_pw)
        f.addRow("", self.enc_names)
        info = QLabel("ZIP z hasłem jest szyfrowany AES-256 (7z), a tar nie obsługuje haseł.")
        info.setStyleSheet("color: gray;")
        f.addRow(info)
        sec_pw = Section("Zabezpieczenie hasłem", w)

        # --- Dodatkowe
        w = QWidget()
        f = QVBoxLayout(w)
        sfx_row = QHBoxLayout()
        self.sfx = QComboBox()
        self.sfx.addItem("Nie", None)
        if sfx_module("linux"):
            self.sfx.addItem("Linux (.run – uruchamiany plik)", "linux")
        if sfx_module("windows"):
            self.sfx.addItem("Windows (.exe)", "windows")
        sfx_row.addWidget(QLabel("Samorozpakowujące:"))
        sfx_row.addWidget(self.sfx, 1)
        if self.sfx.count() == 1:
            self.sfx.setEnabled(False)
            self.sfx.setToolTip("Brak modułu SFX – zainstaluj pakiet 7zip")
        f.addLayout(sfx_row)
        self.test = QCheckBox("Sprawdź archiwum po spakowaniu")
        self.test.setChecked(last.get("test", True))
        self.separate = QCheckBox("Każdy zaznaczony element do osobnego archiwum")
        self.separate.setEnabled(len(paths) > 1)
        self.date = QCheckBox("Dodaj dzisiejszą datę do nazwy (np. projekt_2026-11-29)")
        self.date.setChecked(last.get("date", False))
        self.delete_after = QCheckBox("Po spakowaniu przenieś oryginały do kosza")
        self.exclude = QLineEdit(last.get("exclude", ""))
        self.exclude.setPlaceholderText("np. *.tmp  .git  node_modules  __pycache__")
        for wdg in (self.test, self.separate, self.date, self.delete_after):
            f.addWidget(wdg)
        ex = QHBoxLayout()
        ex.addWidget(QLabel("Pomiń pliki:"))
        ex.addWidget(self.exclude, 1)
        f.addLayout(ex)
        sec_more = Section("Dodatkowe", w)

        self.fmt.currentIndexChanged.connect(self._fmt_changed)
        self.sfx.currentIndexChanged.connect(self._fmt_changed)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Spakuj")
        bb.button(QDialogButtonBox.Cancel).setText("Anuluj")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        for sec in (sec_pack, sec_pw, sec_split, sec_more):
            lay.addWidget(sec)
        lay.addStretch(1)
        lay.addWidget(bb)
        self._fmt_changed()
        self._update_parts()

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Wybierz katalog", self.dest.text())
        if d:
            self.dest.setText(d)

    def _split_bytes(self):
        b = self.split.currentData()
        return int(self.custom.value() * MB) if b == -1 else b

    def _split_changed(self):
        self.custom.setEnabled(self.split.currentData() == -1)
        self._update_parts()

    def _update_parts(self):
        b = self._split_bytes()
        if not b:
            self.parts_lbl.setText("")
        else:
            n = max(1, -(-self._size // b))
            self.parts_lbl.setText(f"Przed kompresją to ok. {n} części (po kompresji zwykle mniej)")

    def _fmt_changed(self):
        fmt = self.fmt.currentData()
        tar = fmt.startswith("tar")
        sfx = self.sfx.currentData() is not None
        self.pw.setEnabled(not tar)
        self.pw2.setEnabled(not tar)
        self.enc_names.setEnabled(fmt == "7z" or sfx)
        self.split.setEnabled(not sfx)
        if sfx:
            self.split.setCurrentIndex(0)

    def _ok(self):
        if self.pw.text() != self.pw2.text():
            QMessageBox.warning(self, "Hasło", "Hasła się różnią.")
            return
        if not self.name.text().strip():
            self.name.setFocus()
            return
        if not os.path.isdir(self.dest.text()):
            QMessageBox.warning(self, "Katalog", "Taki katalog nie istnieje.")
            return
        self.accept()

    def options(self):
        fmt = self.fmt.currentData()
        sfx = self.sfx.currentData()
        o = PackOptions(
            fmt="7z" if sfx else fmt, level=self.level.value(), split=0 if sfx else self._split_bytes(),
            password=self.pw.text() if self.pw.isEnabled() else "", encrypt_names=self.enc_names.isChecked(),
            sfx=sfx, test=self.test.isChecked(), separate=self.separate.isChecked(),
            date=self.date.isChecked(), delete_after=self.delete_after.isChecked(),
            exclude=self.exclude.text().split(), dest=self.dest.text(), name=self.name.text().strip())
        self.win.config["pack_last"] = {"fmt": fmt, "level": o["level"], "test": o["test"], "date": o["date"],
                                        "exclude": self.exclude.text(), "custom_mb": self.custom.value()}
        self.win.config.save()
        return o


def _size(p):
    p = Path(p)
    if p.is_file():
        return p.stat().st_size
    total = 0
    for root, _d, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def pack_dialog(win, split_open=False):
    paths = win.active.selected_paths()
    if not paths:
        win.statusBar().showMessage("Nic nie zaznaczono", 3000)
        return
    if _from_archive(win, paths):
        return
    dlg = PackDialog(win, paths, split_open)
    if dlg.exec():
        pack(win, paths, dlg.options())


def fill_pack_here_menu(win, menu):
    paths = win.active.selected_paths()
    base = default_name(paths, win.active.path) if paths else "archiwum"
    for fmt in ("zip", "7z", "tar.gz"):
        a = menu.addAction(f"Spakuj do „{base}{FORMATS[fmt][1]}”")
        a.triggered.connect(lambda _=False, f=fmt: quick_pack(win, f))
        a.setEnabled(bool(paths))


def fill_pack_split_menu(win, menu):
    paths = win.active.selected_paths()
    a = menu.addAction("ZIP po 9 MB (Discord)")
    a.triggered.connect(lambda: quick_pack(win, "zip", DISCORD))
    a.setEnabled(bool(paths))
    a = menu.addAction("ZIP po 4 GB (FAT32)")
    a.triggered.connect(lambda: quick_pack(win, "zip", FAT32_MAX))
    a.setEnabled(bool(paths))
    menu.addSeparator()
    a = menu.addAction("Własne ustawienia…")
    a.triggered.connect(lambda: pack_dialog(win, split_open=True))
    a.setEnabled(bool(paths))


# ============================================================================ rozpakowywanie
def tar_decompressor(name):
    """Program rozpakowujący dla tar.* (tar czytający z potoku nie zgaduje kompresji sam)."""
    low = name.lower()
    for ends, prog in (((".tar.gz", ".tgz"), "gzip -d"), ((".tar.bz2", ".tbz2", ".tbz"), "bzip2 -d"),
                       ((".tar.xz", ".txz"), "xz -d"), ((".tar.zst", ".tzst"), "zstd -d"),
                       ((".tar.lzma",), "xz -d")):
        if low.endswith(ends):
            return prog
    return None


def is_archive(path):
    return bool(ARCHIVE_RE.search(str(path))) or str(path).lower().endswith(".run")


def _tar_split_comp(name):
    for ext, comp in ((".tar.gz.000", "gzip -d"), (".tar.xz.000", "xz -d"), (".tar.zst.000", "zstd -d")):
        if name.lower().endswith(ext):
            return comp
    return None


def _archive_stem(name):
    n = re.sub(r"\.(\d{3}|z\d\d)$", "", name, flags=re.I)
    n = re.sub(r"\.(tar\.(gz|bz2|xz|zst)|tgz|tbz2|txz|zip|7z|rar|tar|gz|xz|zst|bz2|run|exe)$", "", n, flags=re.I)
    return n or name


def _needs_password(sz, archive):
    try:
        r = subprocess.run([sz, "l", "-slt", "-p", archive], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return False
    out = r.stdout + r.stderr
    return "Encrypted = +" in out or "Wrong password" in out or "Can not open encrypted" in out


def _flatten(target, dest_dir):
    """Jak w Dolphinie: gdy w archiwum jest tylko jeden folder/plik, nie twórz podwójnego folderu."""
    def go():
        items = os.listdir(target)
        if len(items) != 1:
            return
        inner = Path(target) / items[0]
        final = Path(dest_dir) / items[0]
        if final.exists() and final != Path(target):
            return                      # zostaw w folderze archiwum, nic nie nadpisujemy
        tmp = Path(target).with_name(Path(target).name + ".rc-tmp")
        os.rename(inner, tmp)
        os.rmdir(target)
        os.rename(tmp, final)
    return go


def unpack(win, archives, dest_dir):
    if _from_archive(win, archives, dest_dir):
        return
    jobs = []
    sz = seven_zip()
    taken = set()
    for a in archives:
        name = Path(a).name
        stem = _archive_stem(name)
        target = Path(dest_dir) / stem
        n = 1
        while target.exists() or target in taken:
            n += 1
            target = Path(dest_dir) / f"{stem} ({n})"
        taken.add(target)
        comp = _tar_split_comp(name)
        title = f"Rozpakowywanie: {name}"
        after = _flatten(str(target), dest_dir)
        if comp:                                   # nasze tar.*.000, .001 …
            parts = shlex.quote(a[:-4]) + ".[0-9][0-9][0-9]"
            script = (f"set -o pipefail; mkdir -p {shlex.quote(str(target))} && {pvcat()} {parts} | "
                      f"tar -x -I {shlex.quote(comp)} -f - -C {shlex.quote(str(target))}")
            jobs.append(Job(title, "bash", ["-c", script], dest_dir, [glob.escape(str(target))], True, after))
        elif sz and not re.search(r"\.(tar(\.\w+)?|tgz|txz|tbz2)$", name, re.I):
            args = ["x", a, f"-o{target}", "-y", "-bsp1", "-bb0"]
            if _needs_password(sz, a):
                pw, ok = QInputDialog.getText(win, "Hasło", f"Archiwum „{name}” jest zabezpieczone.\nHasło:",
                                              QLineEdit.Password)
                if not ok:
                    continue
                args.append(f"-p{pw}")
            else:
                args.append("-p")              # nigdy nie czekaj na hasło w tle
            jobs.append(Job(title, sz, args, dest_dir, [glob.escape(str(target))], True, after))
        elif re.search(r"\.(tar(\.\w+)?|tgz|txz|tbz2)$", name, re.I):
            dec = tar_decompressor(name)
            script = (f"set -o pipefail; mkdir -p {shlex.quote(str(target))} && {pvcat(a)} | tar -x "
                      + (f"-I {shlex.quote(dec)} " if dec else "") + f"-f - -C {shlex.quote(str(target))}")
            jobs.append(Job(title, "bash", ["-c", script], dest_dir, [glob.escape(str(target))], True, after))
        else:
            script = (f"mkdir -p {shlex.quote(str(target))} && "
                      f"python3 -c 'import shutil,sys; shutil.unpack_archive(sys.argv[1], sys.argv[2])' "
                      f"{shlex.quote(a)} {shlex.quote(str(target))}")
            jobs.append(Job(title, "bash", ["-c", script], dest_dir, [glob.escape(str(target))], after=after))
    if jobs:
        run(win, "Rozpakowywanie", jobs, keep_going=True)
