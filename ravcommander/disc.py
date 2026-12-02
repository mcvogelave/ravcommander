"""Obrazy płyt CD/DVD jako foldery (wersja 1.41). Ten sam interfejs co retro.py:
  is_disc(obraz) -> bool
  list_entries(obraz) -> [(ścieżka, czy_folder, rozmiar, mtime)]
  extract(obraz, ścieżki, cel, progress, cancel)

Czytamy system plików ISO 9660 sami, w czystym Pythonie (bez 7-Zip i bez montowania):
  * .iso – zwykłe sektory 2048 B, ale też „surowe” 2352 B (zdarza się w starych obrazach),
  * .bin/.cue, .img/.ccd, .mdf/.mds – surowe sektory 2352 B (MODE1/2352, MODE2/2352) albo 2336 B,
  * .nrg – obrazy Nero (wyszukujemy początek ścieżki z danymi),
  * nazwy: Rock Ridge (długie nazwy z Linuksa/Uniksa) > Joliet (Windows) > zwykłe ISO 9660
    (bez dopisku „;1”); pliki wieloczęściowe (ISO 9660 poziom 3) są sklejane.
Płyty Amigi (CDTV, CD32, Aminet, CDPD, Amiga Tools, Scena PL…) to zwykłe ISO 9660 – działają.
Płyt z samym UDF (bez części ISO 9660, np. niektóre DVD) nie czytamy – dla .iso zajmie się nimi 7-Zip.
"""
import calendar
import os
import re
import struct
import time
from pathlib import Path

from .retro import ImageError, _unique

EXT = {".iso", ".bin", ".cue", ".img", ".mdf", ".nrg", ".toast", ".cdr"}
# (rozmiar sektora w pliku, przesunięcie danych w sektorze)
LAYOUTS = [(2048, 0), (2352, 16), (2352, 24), (2336, 8)]
CHUNK = 1 << 20


def _ext(path):
    return Path(str(path)).suffix.lower()


# ============================================================================ .cue / wykrywanie
def _cue_target(cue):
    """Plik z danymi wskazany w .cue (pierwsza ścieżka z danymi) i rozmiar sektora z TRACK."""
    try:
        text = Path(cue).read_text(errors="replace")
    except OSError:
        return None, None
    folder = os.path.dirname(os.path.abspath(cue))
    cur, ss = None, None
    for line in text.splitlines():
        m = re.match(r'\s*FILE\s+"?(.*?)"?\s+\w+\s*$', line, re.I)
        if m:
            name = m.group(1).replace("\\", "/")
            cand = [os.path.join(folder, name), os.path.join(folder, os.path.basename(name))]
            cur = next((c for c in cand if os.path.isfile(c)), None)
            if cur is None:              # nazwa w .cue z innego dysku (C:\…) albo inna wielkość liter
                base = os.path.basename(name).lower()
                for n in os.listdir(folder):
                    if n.lower() == base:
                        cur = os.path.join(folder, n)
                        break
            continue
        m = re.match(r"\s*TRACK\s+\d+\s+(MODE[12])/(\d+)", line, re.I)
        if m and cur:
            ss = int(m.group(2))
            return cur, ss
    if cur is None:                      # .cue bez pasującego wpisu: spróbuj pliku o tej samej nazwie
        for e in (".bin", ".BIN", ".img", ".IMG"):
            c = os.path.splitext(cue)[0] + e
            if os.path.isfile(c):
                return c, None
    return cur, ss


def _data_file(path):
    if _ext(path) == ".cue":
        f, _ss = _cue_target(path)
        if not f:
            raise ImageError("Plik .cue wskazuje obraz, którego nie ma obok niego.")
        return f
    return str(path)


def _detect(f, size):
    """(początek w pliku, rozmiar sektora, przesunięcie danych) albo None."""
    bases = [0]
    if size > 307200 + 17 * 2352:
        bases.append(307200)                                   # Nero: 150 sektorów przerwy
        bases.append(150 * 2352)
    for base in bases:
        for ss, off in LAYOUTS:
            pos = base + 16 * ss + off
            if pos + 6 > size:
                continue
            f.seek(pos)
            head = f.read(6)
            if head[1:6] == b"CD001" and head[0] in (1, 2, 255):
                return base, ss, off
    return None


def is_disc(path):
    e = _ext(path)
    if e not in EXT or not os.path.isfile(path):
        return False
    try:
        data = _data_file(path)
        with open(data, "rb") as f:
            return _detect(f, os.path.getsize(data)) is not None
    except OSError:
        return False


# ============================================================================ czytanie sektorów
class _Image:
    def __init__(self, path):
        self.path = _data_file(path)
        self.f = open(self.path, "rb")
        self.size = os.path.getsize(self.path)
        d = _detect(self.f, self.size)
        if not d:
            self.f.close()
            raise ImageError("To nie jest obraz płyty z systemem plików ISO 9660.")
        self.base, self.ss, self.off = d

    def close(self):
        self.f.close()

    def read(self, lba, nbytes):
        """nbytes danych użytkownika od sektora lba (2048 B na sektor)."""
        if nbytes <= 0:
            return b""
        if self.ss == 2048:
            self.f.seek(self.base + lba * 2048)
            return self.f.read(nbytes)
        out = bytearray()
        sec = lba
        while len(out) < nbytes:
            self.f.seek(self.base + sec * self.ss + self.off)
            chunk = self.f.read(2048)
            if not chunk:
                break
            out += chunk
            sec += 1
        return bytes(out[:nbytes])

    def stream(self, extents, total, cancel=None):
        """Kawałki pliku złożonego z kilku obszarów [(lba, rozmiar)]."""
        left = total
        for lba, ln in extents:
            ln = min(ln, left)
            pos = 0
            while pos < ln:
                if cancel and cancel():
                    raise InterruptedError
                n = min(CHUNK, ln - pos)
                yield self.read(lba + pos // 2048, n)
                pos += n
            left -= ln


# ============================================================================ ISO 9660
def _date(b):
    try:
        y, mo, d, h, mi, s, tz = struct.unpack("BBBBBBb", b[:7])
        if not y or not mo or not d:
            return None
        return calendar.timegm((1900 + y, mo, d, h, mi, s, 0, 0, 0)) - tz * 15 * 60
    except (struct.error, ValueError, OverflowError):
        return None


def _iso_name(raw):
    name = raw.decode("latin-1")
    name = name.split(";")[0]
    if name.endswith(".") and len(name) > 1:
        name = name[:-1]
    return name


class _Fs:
    def __init__(self, img):
        self.img = img
        self.pvd = None
        self.joliet = None
        lba = 16
        while lba < 16 + 64:
            vd = img.read(lba, 2048)
            if len(vd) < 2048 or vd[1:6] != b"CD001":
                break
            t = vd[0]
            if t == 255:
                break
            if t == 1 and self.pvd is None:
                self.pvd = vd
            elif t == 2 and vd[88:91] in (b"%/@", b"%/C", b"%/E"):
                self.joliet = vd
            lba += 1
        if self.pvd is None:
            raise ImageError("Brak głównego opisu woluminu ISO 9660.")
        self.label = self.pvd[40:72].decode("latin-1").strip()
        self.rr_skip = None
        root = self.pvd[156:190]
        self.rr = self._detect_rr(root)
        if self.rr:
            self.root, self.mode = root, "rr"
        elif self.joliet is not None:
            self.root, self.mode = self.joliet[156:190], "joliet"
        else:
            self.root, self.mode = root, "iso"

    # -------------------------------------------------------------- Rock Ridge
    def _detect_rr(self, root_rec):
        lba = struct.unpack_from("<I", root_rec, 2)[0]
        data = self.img.read(lba, 2048)
        if not data or data[0] < 34:
            return False
        rec = data[:data[0]]
        su = rec[34:]                                    # rekord „.”: nazwa ma 1 bajt, bez wypełnienia
        if len(su) >= 7 and su[0:2] == b"SP" and su[4:6] == b"\xbe\xef":
            self.rr_skip = su[6]
            return True
        return False

    def _susp(self, su):
        """Wpisy SUSP: [(podpis, dane)] z obsługą kontynuacji CE."""
        out, areas, seen = [], [su], 0
        while areas and seen < 32:
            seen += 1
            area = areas.pop(0)
            i = 0
            while i + 4 <= len(area):
                sig, ln = area[i:i + 2], area[i + 2]
                if ln < 4 or sig == b"ST":
                    break
                body = area[i + 4:i + ln]
                if sig == b"CE" and len(body) >= 24:
                    blk, off, cl = (struct.unpack_from("<I", body, k)[0] for k in (0, 8, 16))
                    areas.append(self.img.read(blk, off + cl)[off:off + cl])
                else:
                    out.append((sig, body))
                i += ln
        return out

    # -------------------------------------------------------------- katalogi
    def _records(self, lba, size):
        data = self.img.read(lba, size)
        i = 0
        while i < len(data):
            ln = data[i]
            if ln == 0:
                i = (i // 2048 + 1) * 2048                 # reszta sektora jest pusta
                continue
            rec = data[i:i + ln]
            i += ln
            if len(rec) < 34:
                continue
            yield rec

    def _entry(self, rec):
        """(nazwa, czy_folder, lba, rozmiar, mtime, czy_wieloczęściowy, ukryty_rr) albo None dla „.”/„..”."""
        lba = struct.unpack_from("<I", rec, 2)[0]
        size = struct.unpack_from("<I", rec, 10)[0]
        mt = _date(rec[18:25])
        flags = rec[25]
        nlen = rec[32]
        raw = rec[33:33 + nlen]
        if raw in (b"\x00", b"\x01"):
            return None
        is_dir = bool(flags & 2)
        if self.mode == "joliet":
            name = raw.decode("utf-16-be", "replace").split(";")[0]
            if name.endswith(".") and len(name) > 1:
                name = name[:-1]
        else:
            name = _iso_name(raw)
        skip_rr = False
        if self.mode == "rr":
            su = rec[33 + nlen + (0 if nlen % 2 else 1):]
            if self.rr_skip:
                su = su[self.rr_skip:]
            nm, has_nm = b"", False
            for sig, body in self._susp(su):
                if sig == b"NM" and len(body) >= 1:
                    if body[0] & 0x06:                     # „.” albo „..”
                        continue
                    nm += body[1:]
                    has_nm = True
                elif sig == b"CL" and len(body) >= 8:      # katalog przeniesiony (głęboko zagnieżdżony)
                    lba = struct.unpack_from("<I", body, 0)[0]
                    is_dir = True
                    size = 0
                elif sig == b"RE":                         # oryginał przeniesionego katalogu – ukryty
                    skip_rr = True
            if has_nm:
                name = nm.decode("utf-8", "replace")
        name = name.replace("/", "_").replace("\0", "")
        return name, is_dir, lba, size, mt, bool(flags & 0x80), skip_rr

    def _dir_size(self, lba, size):
        if size:
            return size
        d = self.img.read(lba, 2048)                      # katalog z CL: rozmiar z jego „.”
        return struct.unpack_from("<I", d, 10)[0] if len(d) >= 34 else 2048

    def walk(self):
        """[(ścieżka, czy_folder, rozmiar, mtime, [(lba, długość)])]"""
        out = []
        r_lba = struct.unpack_from("<I", self.root, 2)[0]
        r_size = struct.unpack_from("<I", self.root, 10)[0]
        stack = [("", r_lba, r_size)]
        visited = set()
        while stack:
            prefix, lba, size = stack.pop()
            if lba in visited or len(visited) > 200000:
                continue
            visited.add(lba)
            used = set()
            pending = None                                # plik wieloczęściowy w trakcie składania
            for rec in self._records(lba, size):
                e = self._entry(rec)
                if e is None:
                    continue
                name, is_dir, elba, esize, mt, multi, hidden = e
                if pending is not None:
                    if pending[5] == name and not is_dir:
                        pending[4].append((elba, esize))
                        pending[2] += esize
                        if not multi:
                            out.append(tuple(pending[:5]))
                            pending = None
                        continue
                    out.append(tuple(pending[:5]))
                    pending = None
                if hidden or not name:
                    continue
                uname = _unique(name, used)
                path = f"{prefix}{uname}"
                if is_dir:
                    out.append((path, True, 0, mt, []))
                    stack.append((path + "/", elba, self._dir_size(elba, esize)))
                elif multi:
                    pending = [path, False, esize, mt, [(elba, esize)], name]
                else:
                    out.append((path, False, esize, mt, [(elba, esize)]))
            if pending is not None:
                out.append(tuple(pending[:5]))
        return out


def _open(path):
    img = _Image(path)
    try:
        return img, _Fs(img)
    except Exception:
        img.close()
        raise


def label(path):
    """Nazwa woluminu płyty (np. „ScenaPL”) albo ""."""
    try:
        img, fs = _open(path)
    except (OSError, struct.error):
        return ""
    img.close()
    return fs.label


# ============================================================================ wejście
def list_entries(path):
    img, fs = _open(path)
    try:
        fallback = os.path.getmtime(img.path)
        return [(p, d, s, m or fallback) for p, d, s, m, _x in fs.walk()]
    except struct.error as e:
        raise ImageError(f"Uszkodzony obraz płyty ({e}).")
    finally:
        img.close()


def extract(path, rels, dest, progress, cancel):
    img, fs = _open(path)
    try:
        entries = fs.walk()
        want = [r.rstrip("/") for r in rels if r]
        todo = [e for e in entries if any(e[0] == w or e[0].startswith(w + "/") for w in want)]
        total = sum(e[2] for e in todo) or 1
        done = 0
        for p, is_dir, size, mt, extents in todo:
            if cancel():
                raise InterruptedError
            target = os.path.join(dest, p)
            if is_dir:
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            name = Path(p).name
            with open(target, "wb") as o:
                for chunk in img.stream(extents, size, cancel):
                    o.write(chunk)
                    done += len(chunk)
                    progress(min(99, int(100 * done / total)), name)
            if mt:
                try:
                    os.utime(target, (mt, mt))
                except OSError:
                    pass
    finally:
        img.close()
