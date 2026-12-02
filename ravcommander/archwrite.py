"""Zapis do archiwów ZIP i 7z przeglądanych jak folder (1.4, etap 3).

To samo API co `retrowrite.Image` (check, free, add_tree, mkdir, delete, close, abort), więc `imagejob.py`
obsługuje archiwa i obrazy dysków jednym kodem. Pracę robi program 7z: `7z a` (dodaj/zastąp) i `7z d` (usuń).
7z zapisuje do pliku tymczasowego i dopiero na końcu podmienia archiwum, więc przerwanie nie psuje paczki.
Pliki do podfolderu archiwum układamy najpierw w folderze roboczym (`7z a` bierze ścieżki względne)."""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import archive
from .retro import ImageError

WRITE_RE = re.compile(r"\.(zip|7z|cbz|cb7|jar)$", re.I)


def kind(path):
    """'zip' / '7z' dla archiwów, do których umiemy pisać, inaczej None."""
    m = WRITE_RE.search(str(path))
    if not m:
        return None
    return "7z" if m.group(1).lower() in ("7z", "cb7") else "zip"


def _encrypted(path):
    real = os.path.realpath(path)
    for m in archive._meta.values():
        if m.get("archive") == real and m.get("encrypted"):
            return True
    return False


def writable_reason(path):
    if archive.seven_zip() is None:
        return "Do zapisu w archiwum potrzebny jest program 7z (sudo pacman -S 7zip)."
    if not os.access(path, os.W_OK) or not os.access(os.path.dirname(os.path.abspath(path)), os.W_OK):
        return "Brak prawa zapisu do tego archiwum albo jego folderu."
    if _encrypted(path):
        return ("To archiwum jest zaszyfrowane hasłem – do takiego Rav Commander nie dopisuje plików.\n"
                "Rozpakuj je, zmień pliki i spakuj od nowa.")
    return None


class ArchiveImage:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.kind = kind(path)
        self.work = tempfile.mkdtemp(prefix="rc-zapis-")
        self.exe = archive.seven_zip()

    # ------------------------------------------------------------ API jak retrowrite.Image
    def check(self, rel):
        return True

    def free(self, rel):
        return shutil.disk_usage(os.path.dirname(self.path)).free

    def _exec(self, args, names, progress=None, label="", cancel=None):
        opts = ["-mcu=on"] if self.kind == "zip" and args[0] == "a" else []
        cmd = [self.exe, args[0], "-y", "-bsp1", "-bso0", "-bse2"] + opts + args[1:] + ["--", self.path] + names
        p = subprocess.Popen(cmd, cwd=self.work, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=dict(os.environ, LC_ALL="C.UTF-8"))
        buf = b""
        while True:
            ch = p.stdout.read1(256) if hasattr(p.stdout, "read1") else p.stdout.read(256)
            if not ch:
                break
            buf = (buf + ch)[-200:]
            m = re.findall(rb"(\d+)%", buf)
            if m and progress:
                progress(label + f"  {int(m[-1])}%")
            if cancel and cancel():
                p.kill()
                p.wait()
                self._clean_tmp()
                raise InterruptedError()
        err = p.stderr.read().decode(errors="replace").strip()
        if p.wait() != 0:
            self._clean_tmp()
            raise ImageError("7z: " + (err.splitlines()[-1] if err else f"kod błędu {p.returncode}"))

    def _clean_tmp(self):
        for t in Path(self.path).parent.glob(Path(self.path).name + ".tmp*"):
            try:
                t.unlink()
            except OSError:
                pass

    def _stage_dir(self, rel):
        d = Path(self.work, *[p for p in rel.split("/") if p])
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _top(self, rel, name):
        parts = [p for p in rel.split("/") if p]
        return parts[0] if parts else name

    def add_tree(self, rel, src, progress=None, cancel=None):
        src = Path(src)
        d = self._stage_dir(rel)
        target = d / src.name
        if src.is_dir():
            shutil.copytree(src, target, symlinks=False, dirs_exist_ok=True)
        else:
            shutil.copy2(src, target)
        self._exec(["a"], [self._top(rel, src.name)], progress, src.name, cancel)
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work, exist_ok=True)

    def mkdir(self, rel, name):
        (self._stage_dir(rel) / name).mkdir(exist_ok=True)
        self._exec(["a"], [self._top(rel, name)])
        shutil.rmtree(self.work, ignore_errors=True)
        os.makedirs(self.work, exist_ok=True)

    def delete(self, rel):
        rel = rel.strip("/")
        self._exec(["d", "-r-"], [rel, rel + "/*"])

    def close(self):
        shutil.rmtree(self.work, ignore_errors=True)

    def abort(self):
        self.close()
