"""Kolejne formaty retro jako foldery (wersja 1.4). Ten sam interfejs co retro.py:
  list_entries(obraz) -> [(ścieżka, czy_folder, rozmiar, mtime)]
  extract(obraz, ścieżki, cel, progress, cancel)

- Amiga .lzx – spis w Pythonie, wypakowanie programem `unlzx` (AUR: unlzx),
- Amiga .dms – zamiana na .adf programem `undms` (AUR: undms) albo `xdms`, dalej jak zwykła dyskietka,
- Atari ST .st i .msa – dyskietka FAT12 (MSA rozpakowujemy sami),
- ZX Spectrum .tap i .tzx – pliki z taśmy (program BASIC → .bas, kod → .code, tablice → .dat),
- C64 .tap (podpis „C64-TAPE-RAW”) i .t64 – pliki z taśmy Commodore (1.9, tape.py),
- Macintosh: obrazy dyskietek i dysków HFS (.dsk, .image, .dc42, .hfv, .img; też Disk Copy 4.2).
(.lha/.lzh obsługuje 7-Zip w archive.py.)
"""
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
import time
from pathlib import Path

from .retro import HFS_EPOCH, ImageError, _clean, _HfsFS, _unique

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rav-commander"
MAC_EXT = {".dsk", ".image", ".dc42", ".hfv", ".img", ".dmg_hfs", ".hda"}
EXT = {".lzx", ".dms", ".st", ".msa", ".tap", ".tzx", ".t64"} | MAC_EXT


def _ext(path):
    return Path(str(path)).suffix.lower()


def _mac_offset(path):
    """Offset woluminu HFS w obrazie Maca albo None (sprawdzamy podpis „BD”)."""
    try:
        with open(path, "rb") as f:
            head = f.read(2048)
    except OSError:
        return None
    if len(head) >= 86 and head[82:84] == b"\x01\x00":          # Disk Copy 4.2: 84 B nagłówka
        if head[84 + 1024:84 + 1026] == b"BD":
            return 84
    if head[1024:1026] == b"BD":
        return 0
    return None


def _is_disc(path):
    from . import disc                       # 1.41: obrazy płyt CD/DVD (ISO 9660)
    return disc.is_disc(path)


def _is_spis(path):
    from . import spis                       # 1.6: spis folderu (.rcspis) otwierany jak folder
    return spis.is_spis(path)


def _c64_tap(path):
    from . import tape
    return tape.is_c64_tap(path)


def is_retro2(path):
    e = _ext(path)
    if e == ".rcspis":
        return _is_spis(path)
    if e in MAC_EXT and _mac_offset(path) is not None:
        return True
    if e in EXT and e not in MAC_EXT:
        return True
    return _is_disc(path)


# ============================================================================ narzędzia
def tool_hint(prog, pkg):
    return f"Potrzebny program „{prog}” (Garuda: yay -S {pkg})."


def _cache_file(path, sub, suffix):
    st = os.stat(path)
    key = hashlib.md5(f"{os.path.realpath(path)}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:16]
    d = CACHE / sub
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{key}{suffix}"


# ============================================================================ DMS
def dms_to_adf(path):
    """Zwraca ścieżkę .adf w pamięci podręcznej. Działa z `undms` (AUR: undms) albo `xdms`
    (w AUR nie ma pakietu xdms – od 1.41 domyślnie undms; xdms zostaje, jeśli ktoś ma go z ręki)."""
    out = _cache_file(path, "dms", ".adf")
    if out.exists() and out.stat().st_size:
        return str(out)
    tmp = str(out) + ".tmp"
    src = os.path.abspath(path)
    tools = []
    if shutil.which("undms"):
        tools.append(("undms", [shutil.which("undms"), src, tmp]))
    if shutil.which("xdms"):
        tools.append(("xdms", [shutil.which("xdms"), "-q", "u", src, "+" + tmp]))
    if not tools:
        raise ImageError("DMS: " + tool_hint("undms", "undms"))
    msg = ""
    for name, args in tools:
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=120)
            msg = (r.stderr or r.stdout).strip()[:200]
            ok = r.returncode == 0
        except (OSError, subprocess.TimeoutExpired) as e:
            ok, msg = False, str(e)
        if ok and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
            os.replace(tmp, out)
            return str(out)
        try:
            os.unlink(tmp)
        except OSError:
            pass
        msg = f"{name}: {msg}"
    raise ImageError("DMS: nie udało się rozpakować obrazu (" + msg + ")")


# ============================================================================ LZX
def _lzx_entries(path):
    """[(nazwa, rozmiar, mtime)] z nagłówków LZX."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:3] != b"LZX":
        raise ImageError("to nie jest archiwum LZX")
    o, out = 10, []
    while o + 31 <= len(data):
        h = data[o:o + 31]
        unpacked = struct.unpack_from("<I", h, 2)[0]
        packed = struct.unpack_from("<I", h, 6)[0]
        t = struct.unpack_from(">I", h, 18)[0]
        nlen, clen = h[30], h[14]
        name = data[o + 31:o + 31 + nlen].decode("latin-1")
        o += 31 + nlen + clen + packed
        try:
            mtime = time.mktime((((t >> 17) & 63) + 1970, max(1, ((t >> 23) & 15) + 1), max(1, (t >> 27) & 31),
                                 (t >> 12) & 31, (t >> 6) & 63, t & 63, 0, 0, -1))
        except (OverflowError, ValueError):
            mtime = 0
        out.append((name, unpacked, mtime))
    return out


def _lzx_list(path):
    res, dirs = [], set()
    for name, size, mtime in _lzx_entries(path):
        parts = [_clean(p) for p in name.split("/") if p]
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d not in dirs:
                dirs.add(d)
                res.append((d, True, 0, mtime))
        if parts:
            res.append(("/".join(parts), False, size, mtime))
    return res


def _lzx_extract(path, rels, dest, progress, cancel):
    unlzx = shutil.which("unlzx")
    if not unlzx:
        raise ImageError("LZX: " + tool_hint("unlzx", "unlzx"))
    progress(5, Path(path).name)
    tmp = tempfile.mkdtemp(prefix=".rc-lzx-", dir=dest)
    try:
        r = subprocess.run([unlzx, "-x", os.path.abspath(path)], cwd=tmp, capture_output=True, text=True)
        if r.returncode != 0:
            raise ImageError("unlzx: " + (r.stderr or r.stdout).strip()[:200])
        _take(tmp, rels, dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _take(tmp, rels, dest):
    for rel in rels:
        rel = rel.rstrip("/")
        src = os.path.join(tmp, rel)
        if not os.path.lexists(src):
            # unlzx zostawia nazwy jak w archiwum – szukamy bez rozróżniania wielkości liter
            for dp, dn, fn in os.walk(tmp):
                for n in dn + fn:
                    full = os.path.join(dp, n)
                    if os.path.relpath(full, tmp).lower() == rel.lower():
                        src = full
        if not os.path.lexists(src):
            continue
        dst = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(src, dst)


# ============================================================================ Atari ST (FAT12)
def _msa_decode(data):
    if data[:2] != b"\x0e\x0f":
        raise ImageError("to nie jest obraz MSA")
    spt, sides, start, end = struct.unpack_from(">HHHH", data, 2)
    sides += 1
    track = spt * 512
    out = bytearray(b"\0" * (start * sides * track))
    o = 10
    for _t in range(start, end + 1):
        for _s in range(sides):
            n = struct.unpack_from(">H", data, o)[0]
            o += 2
            chunk = data[o:o + n]
            o += n
            if n == track:
                out += chunk
                continue
            buf, i = bytearray(), 0
            while i < len(chunk) and len(buf) < track:
                c = chunk[i]
                if c == 0xE5 and i + 3 < len(chunk):
                    v, cnt = chunk[i + 1], struct.unpack_from(">H", chunk, i + 2)[0]
                    buf += bytes([v]) * cnt
                    i += 4
                else:
                    buf.append(c)
                    i += 1
            out += buf[:track].ljust(track, b"\0")
    return bytes(out)


class _Fat12:
    def __init__(self, data):
        self.d = data
        bps = struct.unpack_from("<H", data, 11)[0] or 512
        if bps not in (512, 1024, 2048, 4096):
            raise ImageError("zły sektor rozruchowy FAT")
        self.bps = bps
        self.spc = data[13] or 1
        res = struct.unpack_from("<H", data, 14)[0] or 1
        nfat = data[16] or 2
        self.nroot = struct.unpack_from("<H", data, 17)[0] or 112
        total = struct.unpack_from("<H", data, 19)[0] or (len(data) // bps)
        spf = struct.unpack_from("<H", data, 22)[0] or 3
        self.fat = data[res * bps:(res + spf) * bps]
        self.root = (res + nfat * spf) * bps
        self.first = self.root + ((self.nroot * 32 + bps - 1) // bps) * bps
        self.nclus = max(0, (total * bps - self.first) // (bps * self.spc)) + 2

    def next(self, c):
        o = c * 3 // 2
        if o + 1 >= len(self.fat):
            return 0xFFF
        v = self.fat[o] | self.fat[o + 1] << 8
        return v >> 4 if c & 1 else v & 0xFFF

    def chain(self, c, size=None):
        out, seen = bytearray(), set()
        cs = self.bps * self.spc
        while 2 <= c < 0xFF0 and c not in seen and c < self.nclus:
            seen.add(c)
            o = self.first + (c - 2) * cs
            out += self.d[o:o + cs]
            c = self.next(c)
        return bytes(out if size is None else out[:size])

    def entries(self, raw):
        res = []
        for i in range(0, len(raw) - 31, 32):
            e = raw[i:i + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] & 0x08 or e[11] == 0x0F:
                continue                                  # skasowany, etykieta, długa nazwa
            name = e[0:8].decode("latin-1").rstrip()
            ext = e[8:11].decode("latin-1").rstrip()
            if name in (".", ".."):
                continue
            full = f"{name}.{ext}" if ext else name
            t, d = struct.unpack_from("<HH", e, 22)
            try:
                mt = time.mktime((1980 + (d >> 9), max(1, (d >> 5) & 15), max(1, d & 31),
                                  t >> 11, (t >> 5) & 63, (t & 31) * 2, 0, 0, -1))
            except (OverflowError, ValueError):
                mt = 0
            res.append((full, bool(e[11] & 0x10), struct.unpack_from("<H", e, 26)[0],
                        struct.unpack_from("<I", e, 28)[0], mt))
        return res

    def walk(self, raw=None, prefix="", depth=0):
        if raw is None:
            raw = self.d[self.root:self.root + self.nroot * 32]
        out, used = [], set()
        if depth > 32:
            return out
        for name, is_dir, clus, size, mt in self.entries(raw):
            nm = _unique(_clean(name), used)
            if is_dir:
                out.append((prefix + nm, True, 0, mt, None))
                out += self.walk(self.chain(clus), prefix + nm + "/", depth + 1)
            else:
                out.append((prefix + nm, False, size, mt, (clus, size)))
        return out


def _atari_open(path):
    data = Path(path).read_bytes()
    if _ext(path) == ".msa":
        data = _msa_decode(data)
    return _Fat12(data)


# ============================================================================ ZX Spectrum
_ZX_TYPES = {0: "bas", 1: "dat", 2: "dat", 3: "code"}


def _tap_blocks(data):
    o = 0
    while o + 2 <= len(data):
        n = struct.unpack_from("<H", data, o)[0]
        yield data[o + 2:o + 2 + n]
        o += 2 + n


def _tzx_blocks(data):
    if data[:8] != b"ZXTape!\x1a":
        raise ImageError("to nie jest plik TZX")
    o = 10

    def u24(x):
        return data[x] | data[x + 1] << 8 | data[x + 2] << 16
    skip = {0x12: 4, 0x20: 2, 0x22: 0, 0x23: 2, 0x24: 2, 0x25: 0, 0x27: 0, 0x2A: 4, 0x2B: 5, 0x5A: 9}
    while o < len(data):
        bid = data[o]
        o += 1
        if bid == 0x10:
            n = struct.unpack_from("<H", data, o + 2)[0]
            yield data[o + 4:o + 4 + n]
            o += 4 + n
        elif bid == 0x11:
            n = u24(o + 0x0F)
            yield data[o + 0x12:o + 0x12 + n]
            o += 0x12 + n
        elif bid == 0x14:
            n = u24(o + 7)
            yield data[o + 10:o + 10 + n]
            o += 10 + n
        elif bid == 0x13:
            o += 1 + 2 * data[o]
        elif bid == 0x15:
            o += 8 + u24(o + 5)
        elif bid in (0x18, 0x19):
            o += 4 + struct.unpack_from("<I", data, o)[0]
        elif bid == 0x21 or bid == 0x30:
            o += 1 + data[o]
        elif bid == 0x26:
            o += 2 + 2 * struct.unpack_from("<H", data, o)[0]
        elif bid == 0x28 or bid == 0x32:
            o += 2 + struct.unpack_from("<H", data, o)[0]
        elif bid == 0x31:
            o += 2 + data[o + 1]
        elif bid == 0x33:
            o += 1 + 3 * data[o]
        elif bid == 0x35:
            o += 0x14 + struct.unpack_from("<I", data, o + 0x10)[0]
        elif bid in skip:
            o += skip[bid]
        else:
            break                                # nieznany blok – dalej nie da się iść


def _zx_files(path):
    """[(nazwa, dane)] – nagłówek (flaga 0, 17 B) łączymy z następnym blokiem danych."""
    data = Path(path).read_bytes()
    blocks = list(_tzx_blocks(data) if _ext(path) == ".tzx" else _tap_blocks(data))
    out, used, i, n = [], set(), 0, 1
    while i < len(blocks):
        b = blocks[i]
        if len(b) == 19 and b[0] == 0 and i + 1 < len(blocks) and blocks[i + 1][:1] == b"\xff":
            kind = _ZX_TYPES.get(b[1], "bin")
            name = b[2:12].decode("latin-1").rstrip() or f"bez_nazwy_{n}"
            if kind == "code":
                start = struct.unpack_from("<H", b, 14)[0]
                name = f"{name} @{start}"
            out.append((_unique(f"{_clean(name)}.{kind}", used), blocks[i + 1][1:-1]))
            i += 2
        else:
            payload = b[1:-1] if len(b) >= 2 else b
            out.append((_unique(f"blok_{n:02d}.bin", used), payload))
            i += 1
        n += 1
    return out


# ============================================================================ Mac (HFS)
def _mac_open(f, path):
    off = _mac_offset(path)
    if off is None:
        raise ImageError("nie znaleziono woluminu HFS")
    return _HfsFS(f, off, os.path.getsize(path) - off)


# ============================================================================ wejście
def list_entries(path):
    e = _ext(path)
    if e == ".rcspis":
        from . import spis
        return spis.list_entries(path)
    if e not in EXT or (e in MAC_EXT and _mac_offset(path) is None):
        from . import disc
        return disc.list_entries(path)
    if e == ".t64" or (e == ".tap" and _c64_tap(path)):
        from . import tape                   # 1.9: taśmy C64
        return tape.list_entries(path)
    mt = os.path.getmtime(path)
    if e == ".lzx":
        return _lzx_list(path)
    if e == ".dms":
        from . import retro
        return retro._amiga_list(dms_to_adf(path))
    if e in (".st", ".msa"):
        return [(p, d, s, m or mt) for p, d, s, m, _h in _atari_open(path).walk()]
    if e in (".tap", ".tzx"):
        return [(n, False, len(d), mt) for n, d in _zx_files(path)]
    with open(path, "rb") as f:
        return [(p, d, s, m) for p, d, s, m, _h in _mac_open(f, path).walk()]


def _write_selected(entries, rels, dest, progress, cancel, read):
    """entries: [(ścieżka, czy_folder, rozmiar, mtime, uchwyt)], read(uchwyt) -> bytes."""
    want = [r.rstrip("/") for r in rels]
    todo = [e for e in entries if any(e[0] == w or e[0].startswith(w + "/") for w in want)]
    for k, (p, is_dir, _s, mt, h) in enumerate(todo):
        if cancel():
            raise InterruptedError
        target = os.path.join(dest, p)
        if is_dir:
            os.makedirs(target, exist_ok=True)
            continue
        progress(int(100 * k / max(1, len(todo))), Path(p).name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as o:
            o.write(read(h))
        if mt:
            os.utime(target, (mt, mt))


def extract(path, rels, dest, progress, cancel):
    e = _ext(path)
    if e == ".rcspis":
        from . import spis
        return spis.extract(path, rels, dest, progress, cancel)
    if e not in EXT or (e in MAC_EXT and _mac_offset(path) is None):
        from . import disc
        return disc.extract(path, rels, dest, progress, cancel)
    if e == ".t64" or (e == ".tap" and _c64_tap(path)):
        from . import tape
        return tape.extract(path, rels, dest, progress, cancel)
    if e == ".lzx":
        return _lzx_extract(path, rels, dest, progress, cancel)
    if e == ".dms":
        from . import retro
        return retro._amiga_extract(dms_to_adf(path), rels, dest, progress, cancel)
    if e in (".st", ".msa"):
        fs = _atari_open(path)
        return _write_selected(fs.walk(), rels, dest, progress, cancel, lambda h: fs.chain(*h))
    if e in (".tap", ".tzx"):
        files = dict(_zx_files(path))
        ents = [(n, False, len(d), 0, n) for n, d in files.items()]
        return _write_selected(ents, rels, dest, progress, cancel, lambda h: files[h])
    with open(path, "rb") as f:
        fs = _mac_open(f, path)
        return _write_selected(fs.walk(), rels, dest, progress, cancel, lambda h: fs.read_file(h, cancel))


# ============================================================================ MacBinary (1.4)
def _crc16(data):
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def macbinary(name, finfo, ctime, mtime, data, rsrc):
    """Plik Maca (dane + zasoby + typ/twórca) jako MacBinary II (.bin) – rozumie go każdy emulator Maca
    i narzędzia typu StuffIt/macutils. finfo = 16 B FInfo z katalogu HFS."""
    h = bytearray(128)
    nm = name.encode("mac_roman", "replace")[:63]
    h[1] = len(nm)
    h[2:2 + len(nm)] = nm
    h[65:73] = finfo[0:8]                         # typ i twórca
    h[73] = finfo[8]                              # flagi Findera (starszy bajt)
    h[75:81] = finfo[10:16]                       # położenie ikony i folder
    struct.pack_into(">II", h, 83, len(data), len(rsrc))
    struct.pack_into(">II", h, 91, ctime, mtime)
    h[101] = finfo[9]                             # flagi Findera (młodszy bajt)
    h[122] = h[123] = 129                         # MacBinary II
    struct.pack_into(">H", h, 124, _crc16(bytes(h[:124])))

    def pad(b):
        return b + b"\0" * (-len(b) % 128)
    return bytes(h) + pad(data) + pad(rsrc)


def macbinary_size(dlen, rlen):
    return 128 + dlen + (-dlen % 128) + rlen + (-rlen % 128)
