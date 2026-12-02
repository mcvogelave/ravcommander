"""Przeglądanie archiwów jak zwykłych folderów (od 1.2).

Jak to działa: po wejściu do archiwum czytamy jego spis (7z l albo tarfile) i budujemy w pamięci
podręcznej ~/.cache/rav-commander/archives/<klucz>/<nazwa archiwum>/ „szkielet”: prawdziwe foldery
i puste pliki rzadkie (sparse) o właściwym rozmiarze i dacie. Nie zajmują miejsca na dysku, a panel
pokazuje je zwykłym QFileSystemModel – z sortowaniem, filtrem, rozmiarami folderów itd.

Prawdziwa zawartość jest wypakowywana dopiero, gdy jest potrzebna:
  * kopiowanie/przeciąganie z archiwum: okno kopiowania z dodatkowym paskiem „Rozpakowywanie”
    (copyjob → extract), najpierw do folderu tymczasowego, potem zwykłe kopiowanie;
  * otwieranie pliku, „Otwórz za pomocą”, podgląd F3: materialize() wypakowuje do pamięci podręcznej.

Szkielet jest tylko do odczytu (prawa 555/444), a program dodatkowo pilnuje, żeby niczego do archiwum
nie kopiować, nie usuwać ani nie zmieniać nazw (read_only()).
"""
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox

from . import retro

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rav-commander" / "archives"
KEEP_DAYS = 3

TAR_RE = re.compile(r"\.(tar|tgz|tbz2?|txz|tzst|tar\.(gz|bz2|xz|zst|lzma))$", re.I)
SEVEN_RE = re.compile(r"\.(zip|7z|rar|iso|jar|war|apk|cbz|cbr|cb7|xpi|whl|epub|cab|wim|lha|lzh)$", re.I)

_meta = {}              # klucz -> {"archive":…, "root":…, "password":…, "encrypted":…}


class Canceled(Exception):
    pass


def seven_zip():
    for n in ("7z", "7zz", "7za"):
        p = shutil.which(n)
        if p:
            return p
    return None


def is_tar(path):
    return bool(TAR_RE.search(str(path)))


def can_browse(path):
    """Czy plik jest archiwum, do którego można wejść jak do folderu."""
    path = str(path)
    if path.startswith(str(CACHE) + "/"):
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            return False                   # archiwum w archiwum: najpierw trzeba je wypakować
    if is_tar(path) or retro.is_retro(path):
        return os.path.isfile(path)
    return bool(SEVEN_RE.search(path)) and os.path.isfile(path) and seven_zip() is not None


# ============================================================================ ścieżki
def _key(archive):
    st = os.stat(archive)
    extra = "|mb" if retro.HFS_MACBINARY else ""          # inny szkielet dla HFS jako MacBinary (1.4)
    return hashlib.md5(f"{os.path.realpath(archive)}|{st.st_size}|{st.st_mtime_ns}{extra}".encode()).hexdigest()[:20]


def _split(path):
    """Ścieżka w szkielecie -> (klucz, korzeń szkieletu, ścieżka względna) albo None."""
    path = str(path)
    base = str(CACHE) + "/"
    if not path.startswith(base):
        return None
    parts = path[len(base):].split("/")
    if len(parts) < 2 or parts[1] in ("", ".open", ".tmp"):
        return None
    key = parts[0]
    root = base + key + "/" + parts[1]
    return key, root, "/".join(parts[2:])


def _load_meta(key):
    if key not in _meta:
        try:
            _meta[key] = json.loads((CACHE / key / "meta.json").read_text())
        except (OSError, ValueError):
            return None
    return _meta[key]


def inside(path):
    """Czy ścieżka leży w szkielecie archiwum."""
    s = _split(path)
    return bool(s and _load_meta(s[0]))


def info(path):
    """(archiwum, ścieżka w archiwum, korzeń szkieletu) dla ścieżki w szkielecie albo None."""
    s = _split(path)
    if not s:
        return None
    m = _load_meta(s[0])
    if not m:
        return None
    return m["archive"], s[2], s[1]


def display(path):
    """Ścieżka do pokazania w pasku: /dom/x/paczka.zip/folder zamiast ścieżki w pamięci podręcznej."""
    i = info(path)
    if not i:
        return str(path)
    return i[0] + ("/" + i[1] if i[1] else "")


def is_root(path):
    i = info(path)
    return bool(i) and i[1] == ""


def split_virtual(path):
    """/x/paczka.zip/folder -> (/x/paczka.zip, "folder") gdy taki plik archiwum istnieje."""
    p = Path(os.path.expanduser(str(path)))
    rest = []
    while p != p.parent:
        if p.is_file():
            return (str(p), "/".join(reversed(rest))) if can_browse(p) else None
        if p.exists():
            return None
        rest.append(p.name)
        p = p.parent
    return None


MIME = "application/x-ravcommander-archive"   # przeciąganie/schowek plików z archiwum (bez file:// dla innych programów)


def make_mime(paths, cut=False):
    """Dane do przeciągania/schowka: pliki z archiwum widzi tylko Rav Commander – inne programy
    dostałyby puste pliki ze szkieletu."""
    from PySide6.QtCore import QMimeData
    m = QMimeData()
    m.setData(MIME, "\n".join(map(str, paths)).encode())
    m.setText("\n".join(display(p) for p in paths))
    return m


def mime_paths(mime):
    if mime is not None and mime.hasFormat(MIME):
        return [p for p in bytes(mime.data(MIME)).decode().split("\n") if p]
    return []


def read_only(win, paths, what="Tej operacji"):
    """Komunikat, gdy ktoś próbuje zmieniać zawartość archiwum. Zwraca True, gdy trzeba przerwać."""
    paths = [paths] if isinstance(paths, (str, Path)) else list(paths)
    if any(inside(p) for p in paths):
        QMessageBox.information(win, "Archiwum", f"{what} nie da się wykonać w archiwum – archiwa są tylko do "
                                "odczytu.\nSkopiuj pliki z archiwum do zwykłego folderu (F5 albo przeciągnij).")
        return True
    return False


# ============================================================================ spis archiwum
def _safe_rel(name):
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".", "..")]
    return "/".join(parts)


def _list_7z(archive, password, cancel):
    args = [seven_zip(), "l", "-slt", "-ba", "-sccUTF-8", f"-p{password or ''}", "--", archive]
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    entries, cur, encrypted = [], {}, False

    def flush():
        nonlocal encrypted
        if "Path" in cur:
            is_dir = cur.get("Folder") == "+" or cur.get("Attributes", "").startswith("D")
            try:
                mt = time.mktime(time.strptime(cur.get("Modified", "")[:19], "%Y-%m-%d %H:%M:%S"))
            except ValueError:
                mt = time.time()
            size = int(cur.get("Size") or 0) if cur.get("Size", "").isdigit() else 0
            entries.append((cur["Path"], is_dir, size, mt))
            if cur.get("Encrypted") == "+":
                encrypted = True
        cur.clear()

    for raw in p.stdout:
        if cancel():
            p.kill()
            raise Canceled
        line = raw.decode("utf-8", "replace").rstrip("\n")
        if not line.strip():
            flush()
            continue
        if " = " in line:
            k, v = line.split(" = ", 1)
            if k == "Path" and "Path" in cur:
                flush()
            cur[k] = v
    flush()
    err = p.stderr.read().decode("utf-8", "replace")
    code = p.wait()
    if code != 0 and not entries:
        if re.search(r"password|encrypted", err, re.I):
            raise PermissionError("password")
        raise OSError(err.strip()[-600:] or f"7z: kod {code}")
    return entries, encrypted


def _tar_stream(archive):
    """Otwiera tar.* do czytania strumieniowego. Zwraca (tarfile, proces zstd albo None, plik)."""
    raw = _Counting(archive)
    if re.search(r"\.(tar\.zst|tzst)$", archive, re.I):
        zstd = shutil.which("zstd")
        if not zstd:
            raise OSError("Do archiwów tar.zst potrzebny jest program zstd (sudo pacman -S zstd).")
        proc = subprocess.Popen([zstd, "-dc"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)

        def feed():
            try:
                while buf := raw.read(1 << 20):
                    proc.stdin.write(buf)
            except (OSError, ValueError):
                pass
            finally:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
        threading.Thread(target=feed, daemon=True).start()
        return tarfile.open(fileobj=proc.stdout, mode="r|"), proc, raw
    return tarfile.open(fileobj=raw, mode="r|*"), None, raw


class _Counting:
    """Plik, który liczy przeczytane bajty (postęp rozpakowywania tar.*)."""

    def __init__(self, path):
        self.f = open(path, "rb")
        self.size = max(1, os.path.getsize(path))
        self.pos = 0

    def read(self, n=-1):
        b = self.f.read(n)
        self.pos += len(b)
        return b

    def close(self):
        self.f.close()


def _list_tar(archive, cancel):
    tf, proc, raw = _tar_stream(archive)
    entries = []
    try:
        for m in tf:
            if cancel():
                raise Canceled
            entries.append((m.name, m.isdir(), m.size if m.isfile() else 0, m.mtime))
    finally:
        tf.close()
        raw.close()
        if proc:
            proc.kill()
    return entries, False


def _build(root, entries):
    """Szkielet: foldery + puste pliki rzadkie o właściwym rozmiarze i dacie."""
    tmp = Path(str(root) + ".part")
    if tmp.exists():
        _rmtree(tmp)
    tmp.mkdir(parents=True)
    dirs = {}
    for name, is_dir, size, mtime in entries:
        rel = _safe_rel(name)
        if not rel:
            continue
        target = tmp / rel
        if is_dir:
            target.mkdir(parents=True, exist_ok=True)
            dirs[str(target)] = mtime
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_dir():
            continue
        try:
            with open(target, "wb") as f:
                f.truncate(size)
            os.utime(target, (mtime, mtime))
            os.chmod(target, 0o444)
        except OSError:
            pass
    for d in sorted(set(dirs) | {str(p) for p in tmp.rglob("*") if p.is_dir()}, key=len, reverse=True):
        try:
            if d in dirs:
                os.utime(d, (dirs[d], dirs[d]))
            os.chmod(d, 0o555)
        except OSError:
            pass
    os.rename(tmp, root)


def _rmtree(path):
    def fix(func, p, _exc):
        try:
            os.chmod(os.path.dirname(p), 0o755)
            os.chmod(p, 0o755)
            func(p)
        except OSError:
            pass
    for d, _ds, _fs in os.walk(path):
        try:
            os.chmod(d, 0o755)
        except OSError:
            pass
    shutil.rmtree(path, onerror=fix)


def cleanup():
    """Przy starcie: usuwa szkielety i wypakowane pliki starsze niż KEEP_DAYS dni."""
    if not CACHE.is_dir():
        return
    limit = time.time() - KEEP_DAYS * 86400
    for d in CACHE.iterdir():
        try:
            if d.stat().st_mtime < limit or d.name.endswith(".part") or d.name == ".tmp":
                _rmtree(d)
        except OSError:
            pass


# ============================================================================ wątki z oknem postępu
class _Bridge(QObject):
    progress = Signal(int, str)
    done = Signal(object, object)       # wynik, wyjątek


def run_with_progress(win, title, func, label="", delay=300):
    """Uruchamia func(progress, cancel) w wątku, czeka w pętli zdarzeń (okno działa dalej)
    i pokazuje okno postępu. Zwraca wynik albo rzuca wyjątek (Canceled przy Anuluj)."""
    from .progresswin import ProgressWin
    dlg = ProgressWin(win, title, delay=delay)
    dlg.setLabelText(label)
    dlg.setRange(0, 0)
    flag = {"cancel": False}
    dlg.canceled.connect(lambda: flag.__setitem__("cancel", True))
    br = _Bridge()
    out = {}
    loop = QEventLoop()

    def prog(pct, text):
        if pct >= 0 and dlg.bar.maximum() == 0:
            dlg.setRange(0, 100)
        if pct >= 0:
            dlg.setValue(pct)
        if text:
            dlg.setDetail(text)
    br.progress.connect(prog, Qt.QueuedConnection)
    br.done.connect(lambda r, e: (out.update(r=r, e=e), loop.quit()), Qt.QueuedConnection)

    def work():
        try:
            r = func(lambda pct, text="": br.progress.emit(int(pct), text), lambda: flag["cancel"])
            br.done.emit(r, None)
        except BaseException as e:  # noqa: BLE001
            br.done.emit(None, e)
    threading.Thread(target=work, daemon=True).start()
    QApplication.setOverrideCursor(Qt.BusyCursor)
    try:
        loop.exec()
    finally:
        QApplication.restoreOverrideCursor()
        dlg.close()
        dlg.deleteLater()
    if out.get("e") is not None:
        raise out["e"]
    return out.get("r")


def _ask_password(win, archive, again=False):
    pw, ok = QInputDialog.getText(win, "Hasło", ("Złe hasło. " if again else "")
                                  + f"Archiwum „{Path(archive).name}” jest zabezpieczone.\nHasło:",
                                  QLineEdit.Password)
    return pw if ok else None


def open_archive(win, archive):
    """Buduje (albo bierze z pamięci) szkielet archiwum. Zwraca ścieżkę korzenia albo None."""
    archive = os.path.realpath(archive)
    key = _key(archive)
    root = CACHE / key / Path(archive).name
    meta = _load_meta(key)
    if meta and root.is_dir():
        os.utime(CACHE / key)                       # świeże – sprzątanie zostawi je w spokoju
        return str(root)
    password, again = None, False
    while True:
        def work(progress, cancel, pw=password):
            if retro.is_retro(archive):
                return retro.list_entries(archive), False
            if is_tar(archive):
                return _list_tar(archive, cancel)
            return _list_7z(archive, pw, cancel)
        try:
            entries, encrypted = run_with_progress(win, "Otwieranie archiwum", work, Path(archive).name)
            break
        except Canceled:
            return None
        except PermissionError:
            password = _ask_password(win, archive, again)
            again = True
            if password is None:
                return None
        except (OSError, tarfile.TarError, EOFError) as e:
            QMessageBox.warning(win, "Archiwum", f"Nie udało się otworzyć „{Path(archive).name}”.\n\n{e}")
            return None
    (CACHE / key).mkdir(parents=True, exist_ok=True)
    try:
        _build(root, entries)
    except OSError as e:
        QMessageBox.warning(win, "Archiwum", f"Nie udało się przygotować podglądu archiwum.\n\n{e}")
        return None
    meta = {"archive": archive, "encrypted": encrypted}
    (CACHE / key / "meta.json").write_text(json.dumps(meta))
    meta["password"] = password                      # hasła tylko w pamięci, nigdy na dysku
    _meta[key] = meta
    return str(root)


def password_for(win, path):
    """Hasło do archiwum, w którym leży ścieżka (pyta raz, gdy pliki są zaszyfrowane)."""
    s = _split(path)
    m = _load_meta(s[0])
    if m.get("encrypted") and not m.get("password"):
        pw = _ask_password(win, m["archive"])
        if pw is None:
            raise Canceled
        m["password"] = pw
    return m.get("password")


# ============================================================================ wypakowywanie
def extract(archive, rels, dest, progress, cancel, password=None):
    """Wypakowuje wybrane ścieżki (pliki albo całe foldery) z zachowaniem struktury do dest.
    progress(procent, nazwa); cancel() -> True przerywa. Działa w wątku roboczym."""
    os.makedirs(dest, exist_ok=True)
    rels = [r for r in rels if r]
    if retro.is_retro(archive):
        retro.extract(archive, rels, dest, progress, cancel)
    elif is_tar(archive):
        _extract_tar(archive, rels, dest, progress, cancel)
    else:
        _extract_7z(archive, rels, dest, progress, cancel, password)


def _extract_7z(archive, rels, dest, progress, cancel, password):
    args = [seven_zip(), "x", "-y", "-bsp1", "-bso0", "-bb0", "-spd", f"-o{dest}", f"-p{password or ''}",
            "--", archive, *rels]
    p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
    buf = b""
    while True:
        chunk = p.stdout.read1(4096) if hasattr(p.stdout, "read1") else p.stdout.read(256)
        if not chunk:
            break
        if cancel():
            p.kill()
            p.wait()
            raise Canceled
        buf = (buf + chunk)[-400:]
        m = re.findall(rb"(\d{1,3})%(?: \d+ - ([^\x08\r\n]*))?", buf)
        if m:
            progress(min(100, int(m[-1][0])), m[-1][1].decode("utf-8", "replace").strip())
    err = p.stderr.read().decode("utf-8", "replace")
    if p.wait() != 0:
        if re.search(r"wrong password", err, re.I):
            raise PermissionError("password")
        raise OSError(err.strip()[-800:] or "7z: błąd rozpakowywania")


def _extract_tar(archive, rels, dest, progress, cancel):
    tf, proc, raw = _tar_stream(archive)
    want = [r.rstrip("/") for r in rels]
    last = -1
    try:
        for m in tf:
            if cancel():
                raise Canceled
            name = _safe_rel(m.name)
            pct = int(raw.pos * 100 / raw.size)
            if pct != last:
                last = pct
                progress(pct, Path(name).name)
            if not any(name == w or name.startswith(w + "/") for w in want):
                continue
            m.name = name
            try:
                tf.extract(m, dest, filter="data")
            except TypeError:                         # Python bez filtrów (< 3.11.4)
                if m.issym() or m.islnk() or m.isdev():
                    continue
                tf.extract(m, dest)
    finally:
        tf.close()
        raw.close()
        if proc:
            proc.kill()
    progress(100, "")


def materialize(win, paths):
    """Ścieżki z archiwum -> prawdziwe pliki (wypakowane do pamięci podręcznej). Pozostałe bez zmian.
    Zwraca listę albo None przy anulowaniu/błędzie."""
    paths = [str(p) for p in paths]
    if not any(inside(p) for p in paths):
        return paths
    out = []
    for p in paths:
        i = info(p)
        if not i:
            out.append(p)
            continue
        archive, rel, root = i
        key = _split(p)[0]
        target = CACHE / key / ".open" / rel
        if not (target.exists() and not os.path.isdir(p) and target.stat().st_size == os.path.getsize(p)):
            try:
                pw = password_for(win, p)
                run_with_progress(win, "Rozpakowywanie", lambda prog, cancel: extract(
                    archive, [rel], str(CACHE / key / ".open"), prog, cancel, pw), Path(rel).name)
            except Canceled:
                return None
            except PermissionError:
                _meta[key]["password"] = None
                QMessageBox.warning(win, "Archiwum", "Złe hasło.")
                return None
            except (OSError, tarfile.TarError, EOFError) as e:
                QMessageBox.warning(win, "Archiwum", f"Nie udało się wypakować „{Path(rel).name}”.\n\n{e}")
                return None
        out.append(str(target))
    return out


def temp_dir():
    d = CACHE / ".tmp"
    d.mkdir(parents=True, exist_ok=True)
    return tempfile.mkdtemp(dir=d)


def remove_temp(path):
    try:
        _rmtree(path)
    except OSError:
        pass
