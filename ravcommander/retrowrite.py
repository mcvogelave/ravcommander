"""Zapis do obrazów dysków (wersja 1.4): C64 .d64 i Amiga .adf / .hdf (OFS/FFS).

- dodawanie plików (i folderów na Amidze), usuwanie, nowy folder (Amiga), nowa pusta dyskietka,
- .d64: 35 ścieżek (BAM w 18/0), pliki PRG/SEQ/USR wg rozszerzenia, nazwy zamieniane na PETSCII (16 znaków),
- .adf/.hdf: DOS\\0–DOS\\3 (OFS/FFS, też „international”); DCFS (DOS\\4/5) i długie nazwy (DOS\\6/7) zostają
  tylko do odczytu, tak samo PFS3, SFS i HFS,
- przed pierwszą zmianą .d64/.adf robimy kopię w ~/.cache/rav-commander/kopie-obrazow (ostatnie 30);
  dysków .hdf (często GB) nie kopiujemy – dlatego zapis na nie wymaga wyraźnego potwierdzenia.

Struktury wg „The .ADF (Amiga Disk File) format FAQ” (L. Duclos) i opisu formatu D64 (P. Schepers).
"""
import os
import shutil
import struct
import time
from pathlib import Path

from .retro import (AMIGA_EPOCH, RETRO_RE, ST_FILE, ST_ROOT, ST_USERDIR, T_HEADER, T_LIST, ImageError,
                    _amiga_volumes, _AmigaFS)

BACKUP_DIR = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rav-commander" / "kopie-obrazow"
T_DATA = 8


def kind(path):
    e = Path(str(path)).suffix.lower()
    return {".d64": "d64", ".adf": "adf", ".hdf": "hdf"}.get(e)


def backup(path):
    """Kopia obrazu przed zmianą (tylko małe obrazy: .d64/.adf)."""
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        dst = BACKUP_DIR / f"{time.strftime('%Y%m%d-%H%M%S')} {Path(path).name}"
        shutil.copy2(path, dst)
        old = sorted(BACKUP_DIR.iterdir(), key=lambda p: p.stat().st_mtime)
        for p in old[:-30]:
            p.unlink()
        return str(dst)
    except OSError:
        return None


# ============================================================================ C64 .d64
D64_SIZES = (174848, 175531)          # 35 ścieżek, bez i z bajtami błędów
_SPT = [0] + [21] * 17 + [19] * 7 + [18] * 6 + [17] * 5
TYPES = {"prg": 0x82, "seq": 0x81, "usr": 0x83, "del": 0x80}


def _d64_off(t, s):
    return (sum(_SPT[1:t]) + s) * 256


def petscii_name(name):
    """Nazwa pliku z PC → 16 bajtów PETSCII (duże litery), dopełnione $A0."""
    stem = name
    for ext in (".prg", ".seq", ".usr", ".del"):
        if stem.lower().endswith(ext):
            stem = stem[:-4]
    out = bytearray()
    for ch in stem:
        c = ord(ch.upper()) if ch.isascii() else ord("_")
        if ch.lower() in "ąćęłńóśźż":
            c = ord("acelnoszz"["ąćęłńóśźż".index(ch.lower())].upper())
        if c < 0x20 or c > 0x5F or ch in ",:*?=\"":
            c = ord("_")
        out.append(c)
    return bytes(out[:16]).ljust(16, b"\xA0")


def file_type(name):
    e = Path(name).suffix.lower()[1:]
    return TYPES.get(e, 0x82)


class D64:
    def __init__(self, path):
        self.path = path
        self.d = bytearray(Path(path).read_bytes())
        if len(self.d) not in D64_SIZES:
            raise ImageError("Zapis działa na obrazach .d64 z 35 ścieżkami (174 848 B). Ten ma inny rozmiar.")
        self.bam = _d64_off(18, 0)

    def save(self):
        tmp = self.path + ".rc-tmp"
        Path(tmp).write_bytes(self.d)
        os.replace(tmp, self.path)

    # --- BAM
    def _bam_entry(self, t):
        return self.bam + 4 * t

    def is_free(self, t, s):
        o = self._bam_entry(t)
        return bool(self.d[o + 1 + s // 8] & (1 << (s % 8)))

    def _set(self, t, s, free):
        o = self._bam_entry(t)
        bit = 1 << (s % 8)
        was = bool(self.d[o + 1 + s // 8] & bit)
        if free and not was:
            self.d[o + 1 + s // 8] |= bit
            self.d[o] += 1
        elif not free and was:
            self.d[o + 1 + s // 8] &= ~bit & 0xFF
            self.d[o] -= 1

    def free_blocks(self):
        return sum(self.d[self._bam_entry(t)] for t in range(1, 36) if t != 18)

    def _alloc(self, last=None):
        """Wolny sektor: najpierw ścieżki blisko katalogu (17, 19, 16, 20…), w ścieżce co 10 sektorów."""
        order = []
        for k in range(1, 18):
            order += [t for t in (18 - k, 18 + k) if 1 <= t <= 35]
        if last:
            order.remove(last[0])
            order.insert(0, last[0])
        for t in order:
            if self.d[self._bam_entry(t)] == 0:
                continue
            n = _SPT[t]
            start = (last[1] + 10) % n if last and last[0] == t else 0
            for k in range(n):
                s = (start + k) % n
                if self.is_free(t, s):
                    self._set(t, s, False)
                    return t, s
        raise ImageError("Dyskietka jest pełna")

    # --- katalog
    def _dir_sectors(self):
        t, s, seen = 18, 1, set()
        while t == 18 and (t, s) not in seen:
            seen.add((t, s))
            yield t, s
            o = _d64_off(t, s)
            t, s = self.d[o], self.d[o + 1]

    def entries(self):
        for t, s in self._dir_sectors():
            o = _d64_off(t, s)
            for i in range(8):
                yield o + 32 * i

    def find(self, pet_name):
        for e in self.entries():
            if self.d[e + 2] & 0x07 and bytes(self.d[e + 5:e + 21]) == pet_name:
                return e
        return None

    def _new_entry(self):
        for e in self.entries():
            if self.d[e + 2] == 0:
                return e
        last = list(self._dir_sectors())[-1]
        for s in range(1, 19):                         # nowy sektor katalogu na ścieżce 18
            if self.is_free(18, s):
                self._set(18, s, False)
                o = _d64_off(*last)
                self.d[o], self.d[o + 1] = 18, s
                n = _d64_off(18, s)
                self.d[n:n + 256] = b"\0" * 256
                self.d[n + 1] = 0xFF
                return n
        raise ImageError("Katalog dyskietki jest pełny (144 pliki)")

    def delete(self, e):
        t, s, seen = self.d[e + 3], self.d[e + 4], set()
        while t and (t, s) not in seen and 1 <= t <= 35:
            seen.add((t, s))
            self._set(t, s, True)
            o = _d64_off(t, s)
            t, s = self.d[o], self.d[o + 1]
        self.d[e + 2] = 0

    def add(self, name, data, replace=True):
        pet = petscii_name(name)
        old = self.find(pet)
        if old is not None:
            if not replace:
                raise ImageError(f"„{name}” już jest na dyskietce")
            self.delete(old)
        need = max(1, (len(data) + 253) // 254)
        if need > self.free_blocks():
            raise ImageError(f"Za mało miejsca: „{name}” potrzebuje {need} bloków, wolnych {self.free_blocks()}")
        e = self._new_entry()
        chunks = [data[i:i + 254] for i in range(0, len(data), 254)] or [b""]
        sectors, last = [], None
        for _ in chunks:
            last = self._alloc(last)
            sectors.append(last)
        for i, (t, s) in enumerate(sectors):
            o = _d64_off(t, s)
            blk = bytearray(256)
            c = chunks[i]
            if i + 1 < len(sectors):
                blk[0], blk[1] = sectors[i + 1]
            else:
                blk[0], blk[1] = 0, len(c) + 1
            blk[2:2 + len(c)] = c
            self.d[o:o + 256] = blk
        self.d[e + 2] = file_type(name)
        self.d[e + 3], self.d[e + 4] = sectors[0]
        self.d[e + 5:e + 21] = pet
        self.d[e + 21:e + 30] = b"\0" * 9
        struct.pack_into("<H", self.d, e + 30, len(sectors))


def new_d64(path, name="RAV COMMANDER", disk_id="RC"):
    d = bytearray(174848)
    bam = _d64_off(18, 0)
    d[bam:bam + 4] = bytes([18, 1, 0x41, 0])
    for t in range(1, 36):
        n = _SPT[t]
        bits = (1 << n) - 1
        o = bam + 4 * t
        d[o] = n
        d[o + 1:o + 4] = bits.to_bytes(3, "little")
    d[bam + 0x90:bam + 0xAB] = b"\xA0" * 0x1B
    d[bam + 0x90:bam + 0xA0] = petscii_name(name)
    idb = disk_id.upper().encode("ascii", "replace")[:2].ljust(2, b" ")
    d[bam + 0xA2:bam + 0xA4] = idb
    d[bam + 0xA5:bam + 0xA7] = b"2A"
    dirs = _d64_off(18, 1)
    d[dirs + 1] = 0xFF
    img = D64.__new__(D64)
    img.d, img.bam, img.path = d, bam, path
    img._set(18, 0, False)
    img._set(18, 1, False)
    Path(path).write_bytes(img.d)


# ============================================================================ Amiga OFS/FFS
def _amiga_date(t=None):
    t = (time.time() if t is None else t) - AMIGA_EPOCH         # tak jak czyta retro._AmigaFS.mtime
    days = int(t // 86400)
    rest = t - days * 86400
    return days, int(rest // 60), int((rest % 60) * 50)


def _hash(name, intl):
    h = len(name)
    for ch in name.encode("latin-1", "replace"):
        c = ch
        if 97 <= c <= 122 or (intl and 224 <= c <= 254 and c != 247):
            c -= 32
        h = (h * 13 + c) & 0x7FF
    return h


class AmigaWriter:
    """Zapis na jeden wolumin OFS/FFS (dyskietka albo partycja hardfile'a)."""

    def __init__(self, f, fs: _AmigaFS):
        self.f, self.fs = f, fs
        self.bs = fs.bs
        self.ht = fs.ht
        boot = fs.block(0)
        self.dostype = boot[3]
        if self.dostype > 3:
            raise ImageError("Ten wolumin ma DOS\\%d (pamięć podręczna katalogów albo długie nazwy) – "
                             "zapis obsługuję tylko dla DOS\\0–DOS\\3 (OFS/FFS)." % self.dostype)
        self.ffs = bool(self.dostype & 1)
        self.intl = self.dostype >= 2
        self._bitmap_blocks()

    # --- bloki
    def rd(self, n):
        return bytearray(self.fs.block(n))

    def wr(self, n, b, checksum_at=20):
        b = bytearray(b)
        if checksum_at is not None:
            struct.pack_into(">I", b, checksum_at, 0)
            s = sum(struct.unpack(f">{self.bs // 4}I", bytes(b))) & 0xFFFFFFFF
            struct.pack_into(">I", b, checksum_at, (-s) & 0xFFFFFFFF)
        self.f.seek(self.fs.start + n * self.bs)
        self.f.write(b)

    @staticmethod
    def L(b, o):
        return struct.unpack_from(">I", b, o)[0]

    @staticmethod
    def setL(b, o, v):
        struct.pack_into(">I", b, o, v & 0xFFFFFFFF)

    # --- mapa bitowa
    def _bitmap_blocks(self):
        root = self.rd(self.fs.root)
        bs = self.bs
        pages = [self.L(root, bs - 196 + 4 * i) for i in range(25)]
        ext = self.L(root, bs - 96)
        guard = 0
        while ext and guard < 10000:
            e = self.rd(ext)
            pages += [self.L(e, 4 * i) for i in range(bs // 4 - 1)]
            ext = self.L(e, bs - 4)
            guard += 1
        self.bm = [p for p in pages if p]
        self.per = (bs - 4) * 8
        self._bmcache = {}
        self._free = None
        if not self.bm:
            raise ImageError("Brak mapy bitowej woluminu")

    def _bmblock(self, i):
        if i not in self._bmcache:
            self._bmcache[i] = self.rd(self.bm[i])
        return self._bmcache[i]

    def _bit(self, n):
        k = n - 2
        i, r = divmod(k, self.per)
        return i, 4 + (r // 32) * 4, r % 32

    def is_free(self, n):
        i, o, bit = self._bit(n)
        return bool(self.L(self._bmblock(i), o) & (1 << bit))

    def set_free(self, n, free):
        i, o, bit = self._bit(n)
        b = self._bmblock(i)
        v = self.L(b, o)
        was = bool(v & (1 << bit))
        self.setL(b, o, (v | (1 << bit)) if free else (v & ~(1 << bit)))
        if self._free is not None and was != free:
            self._free += 1 if free else -1

    def flush_bitmap(self):
        for i, b in self._bmcache.items():
            self.wr(self.bm[i], b, checksum_at=0)
        root = self.rd(self.fs.root)
        self.setL(root, self.bs - 200, 0xFFFFFFFF)          # mapa poprawna
        d = _amiga_date()
        struct.pack_into(">iii", root, self.bs - 40, *d)     # ostatnia zmiana dysku
        self.wr(self.fs.root, root)

    def free_count(self):
        if self._free is None:
            self._free = sum(1 for n in range(2, self.fs.n) if self.is_free(n))
        return self._free

    def alloc(self, near=None):
        start = (near or self.fs.root) + 1
        for n in list(range(start, self.fs.n)) + list(range(2, start)):
            if self.is_free(n):
                self.set_free(n, False)
                return n
        raise ImageError("Wolumin jest pełny")

    # --- katalogi
    def lookup(self, dir_block, name):
        d = self.rd(dir_block)
        idx = _hash(name, self.intl) % self.ht
        n = self.L(d, 24 + 4 * idx)
        seen = set()
        while n and n not in seen:
            seen.add(n)
            h = self.rd(n)
            if self.fs.name(h).lower() == name.lower():
                return n
            n = self.L(h, self.bs - 16)
        return None

    def resolve(self, rel):
        """Ścieżka w woluminie („Dir/Sub”) → numer bloku katalogu."""
        n = self.fs.root
        for part in [p for p in rel.split("/") if p]:
            m = self.lookup(n, part)
            if m is None or self.fs._sl(self.rd(m), self.bs - 4) != ST_USERDIR:
                raise ImageError(f"Nie ma folderu „{part}” w obrazie")
            n = m
        return n

    def _link(self, dir_block, blk, header, name):
        d = self.rd(dir_block)
        idx = _hash(name, self.intl) % self.ht
        self.setL(header, self.bs - 16, self.L(d, 24 + 4 * idx))       # łańcuch kolizji
        self.setL(d, 24 + 4 * idx, blk)
        struct.pack_into(">iii", d, self.bs - 92, *_amiga_date())
        self.wr(blk, header)
        self.wr(dir_block, d)

    def _unlink(self, dir_block, blk, name):
        d = self.rd(dir_block)
        idx = _hash(name, self.intl) % self.ht
        cur = self.L(d, 24 + 4 * idx)
        nxt = self.L(self.rd(blk), self.bs - 16)
        if cur == blk:
            self.setL(d, 24 + 4 * idx, nxt)
        else:
            seen = set()
            while cur and cur not in seen:
                seen.add(cur)
                h = self.rd(cur)
                if self.L(h, self.bs - 16) == blk:
                    self.setL(h, self.bs - 16, nxt)
                    self.wr(cur, h)
                    break
                cur = self.L(h, self.bs - 16)
        struct.pack_into(">iii", d, self.bs - 92, *_amiga_date())
        self.wr(dir_block, d)

    def _header(self, blk, name, parent, sec_type, mtime=None):
        h = bytearray(self.bs)
        self.setL(h, 0, T_HEADER)
        self.setL(h, 4, blk)
        nm = name.encode("latin-1", "replace")[:30]
        h[self.bs - 80] = len(nm)
        h[self.bs - 79:self.bs - 79 + len(nm)] = nm
        struct.pack_into(">iii", h, self.bs - 92, *_amiga_date(mtime))
        self.setL(h, self.bs - 12, parent)
        struct.pack_into(">i", h, self.bs - 4, sec_type)
        return h

    @staticmethod
    def check_name(name):
        if len(name.encode("latin-1", "replace")) > 30:
            raise ImageError(f"Nazwa „{name}” jest za długa – AmigaDOS pozwala na 30 znaków")
        if any(c in name for c in ":/"):
            raise ImageError(f"Nazwa „{name}” ma znak niedozwolony w AmigaDOS (: albo /)")

    def mkdir(self, dir_block, name, mtime=None):
        self.check_name(name)
        old = self.lookup(dir_block, name)
        if old is not None:
            if self.fs._sl(self.rd(old), self.bs - 4) == ST_USERDIR:
                return old
            raise ImageError(f"„{name}” już jest i to nie jest folder")
        blk = self.alloc(dir_block)
        h = self._header(blk, name, dir_block, ST_USERDIR, mtime)
        self._link(dir_block, blk, h, name)
        return blk

    def blocks_needed(self, size):
        per = self.bs if self.ffs else self.bs - 24
        data = max(0, (size + per - 1) // per)
        ext = max(0, (data - 1) // self.ht)
        return 1 + data + ext

    def add_file(self, dir_block, name, data, mtime=None, replace=True):
        self.check_name(name)
        old = self.lookup(dir_block, name)
        if old is not None:
            if not replace or self.fs._sl(self.rd(old), self.bs - 4) == ST_USERDIR:
                raise ImageError(f"„{name}” już jest w obrazie")
            self.delete(dir_block, old)
        hdr = self.alloc(dir_block)
        per = self.bs if self.ffs else self.bs - 24
        chunks = [data[i:i + per] for i in range(0, len(data), per)]
        blocks = []
        last = hdr
        for _ in chunks:
            last = self.alloc(last)
            blocks.append(last)
        # bloki danych
        for i, (blk, c) in enumerate(zip(blocks, chunks)):
            if self.ffs:
                self.f.seek(self.fs.start + blk * self.bs)
                self.f.write(c.ljust(self.bs, b"\0"))
            else:
                b = bytearray(self.bs)
                self.setL(b, 0, T_DATA)
                self.setL(b, 4, hdr)
                self.setL(b, 8, i + 1)
                self.setL(b, 12, len(c))
                self.setL(b, 16, blocks[i + 1] if i + 1 < len(blocks) else 0)
                b[24:24 + len(c)] = c
                self.wr(blk, b)
        # nagłówek i bloki rozszerzeń (po 72 numery bloków, od końca tablicy)
        groups = [blocks[i:i + self.ht] for i in range(0, len(blocks), self.ht)] or [[]]
        exts = [self.alloc(hdr) for _ in groups[1:]]
        h = self._header(hdr, name, dir_block, ST_FILE, mtime)
        self.setL(h, self.bs - 188, len(data))
        for gi, g in enumerate(groups):
            blk = h if gi == 0 else bytearray(self.bs)
            if gi:
                self.setL(blk, 0, T_LIST)
                self.setL(blk, 4, exts[gi - 1])
                self.setL(blk, self.bs - 12, hdr)
                struct.pack_into(">i", blk, self.bs - 4, ST_FILE)
            self.setL(blk, 8, len(g))
            if gi == 0 and g:
                self.setL(blk, 16, g[0])
            for k, n in enumerate(g):
                self.setL(blk, 24 + 4 * (self.ht - 1 - k), n)
            self.setL(blk, self.bs - 8, exts[gi] if gi < len(exts) else 0)
            if gi:
                self.wr(exts[gi - 1], blk)
        self._link(dir_block, hdr, h, name)
        return hdr

    def _file_blocks(self, hdr):
        out, blk, guard = [], self.rd(hdr), 0
        while blk is not None and guard < 100000:
            for i in range(min(self.L(blk, 8), self.ht)):
                out.append(self.L(blk, 24 + 4 * (self.ht - 1 - i)))
            ext = self.L(blk, self.bs - 8)
            if ext:
                out.append(ext)
                blk = self.rd(ext)
            else:
                blk = None
            guard += 1
        return out

    def delete(self, dir_block, blk):
        h = self.rd(blk)
        st = self.fs._sl(h, self.bs - 4)
        name = self.fs.name(h)
        if st == ST_USERDIR:
            for _n, child, _h in self.fs.entries(blk):
                self.delete(blk, child)
        elif st == ST_FILE:
            for n in self._file_blocks(blk):
                if 2 <= n < self.fs.n:
                    self.set_free(n, True)
        self._unlink(dir_block, blk, name)
        self.set_free(blk, True)


def new_adf(path, name="Pusta", ffs=True, hd=False, intl=False):
    blocks = 3520 if hd else 1760
    bs = 512
    data = bytearray(blocks * bs)
    data[0:4] = b"DOS" + bytes([(1 if ffs else 0) | (2 if intl else 0)])
    root = (blocks - 1 + 2) // 2
    bm = root + 1
    struct.pack_into(">I", data, 8, root)
    r = bytearray(bs)
    struct.pack_into(">I", r, 0, T_HEADER)
    struct.pack_into(">I", r, 12, 72)
    struct.pack_into(">I", r, bs - 200, 0xFFFFFFFF)
    struct.pack_into(">I", r, bs - 196, bm)
    d = _amiga_date()
    for off in (bs - 92, bs - 40, bs - 28):
        struct.pack_into(">iii", r, off, *d)
    nm = name.encode("latin-1", "replace")[:30]
    r[bs - 80] = len(nm)
    r[bs - 79:bs - 79 + len(nm)] = nm
    struct.pack_into(">i", r, bs - 4, ST_ROOT)
    s = sum(struct.unpack(">128I", bytes(r))) & 0xFFFFFFFF
    struct.pack_into(">I", r, 20, (-s) & 0xFFFFFFFF)
    data[root * bs:(root + 1) * bs] = r
    b = bytearray(bs)
    for n in range(2, blocks):
        if n in (root, bm):
            continue
        k = n - 2
        o = 4 + (k // 32) * 4
        struct.pack_into(">I", b, o, struct.unpack_from(">I", b, o)[0] | (1 << (k % 32)))
    s = sum(struct.unpack(">128I", bytes(b))) & 0xFFFFFFFF
    struct.pack_into(">I", b, 0, (-s) & 0xFFFFFFFF)
    data[bm * bs:(bm + 1) * bs] = b
    Path(path).write_bytes(data)


# ============================================================================ wspólne wejście
class Image:
    """Otwarty obraz do zapisu. `rel` – folder w obrazie (dla .hdf z RDB pierwszy człon to partycja)."""

    def __init__(self, path):
        self.path = path
        self.kind = kind(path)
        if self.kind is None or not RETRO_RE.search(path):
            raise ImageError("Do tego rodzaju obrazu nie umiem zapisywać (tylko .d64, .adf, .hdf z OFS/FFS).")
        self.f = None
        self.d64 = None
        self.vols = None
        if self.kind == "d64":
            self.d64 = D64(path)
        else:
            self.f = open(path, "r+b")
            self.vols = _amiga_volumes(self.f, path)

    def close(self):
        if self.d64 is not None:
            self.d64.save()
        if self.f is not None:
            for w in getattr(self, "_writers", {}).values():
                w.flush_bitmap()
            self.f.close()
            self.f = None

    def abort(self):
        if self.f is not None:
            self.f.close()
            self.f = None

    def _writer(self, rel):
        """(AmigaWriter, blok katalogu) dla folderu `rel` w obrazie."""
        parts = [p for p in rel.split("/") if p]
        vol = None
        for folder, fs, _err in self.vols:
            if folder == "":
                vol = (fs, parts)
                break
            if parts and parts[0] == folder:
                vol = (fs, parts[1:])
                break
        if vol is None:
            raise ImageError("Wybierz partycję (folder) w obrazie dysku.")
        fs, sub = vol
        if fs is None or type(fs) is not _AmigaFS:
            raise ImageError("Zapis działa tylko na partycjach OFS/FFS (nie PFS3, SFS ani HFS).")
        if not hasattr(self, "_writers"):
            self._writers = {}
        w = self._writers.get(id(fs))
        if w is None:
            w = self._writers[id(fs)] = AmigaWriter(self.f, fs)
        return w, w.resolve("/".join(sub))

    def check(self, rel):
        """Rzuca ImageError, gdy do tego miejsca obrazu nie da się pisać."""
        if self.kind == "d64":
            if [p for p in rel.split("/") if p]:
                raise ImageError("Dyskietka C64 nie ma folderów")
            return
        self._writer(rel)

    def free(self, rel):
        if self.kind == "d64":
            return self.d64.free_blocks() * 254
        w, _ = self._writer(rel)
        per = w.bs if w.ffs else w.bs - 24
        return w.free_count() * per

    def add_tree(self, rel, src, progress=None, cancel=None):
        """Plik albo cały folder z dysku do folderu `rel` w obrazie."""
        src = Path(src)
        if self.kind == "d64":
            files = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file())
            for p in files:
                if cancel and cancel():
                    raise InterruptedError
                if progress:
                    progress(p.name)
                self.d64.add(p.name, p.read_bytes())
            return
        w, dblk = self._writer(rel)
        self._add_amiga(w, dblk, src, progress, cancel)

    def _add_amiga(self, w, dblk, src, progress, cancel):
        if cancel and cancel():
            raise InterruptedError
        mt = src.stat().st_mtime
        if src.is_dir():
            blk = w.mkdir(dblk, src.name, mt)
            for child in sorted(src.iterdir(), key=lambda p: p.name.lower()):
                self._add_amiga(w, blk, child, progress, cancel)
        elif src.is_file():
            if progress:
                progress(src.name)
            data = src.read_bytes()
            if w.blocks_needed(len(data)) > w.free_count():
                raise ImageError(f"Za mało miejsca w obrazie na „{src.name}”")
            w.add_file(dblk, src.name, data, mt)

    def mkdir(self, rel, name):
        if self.kind == "d64":
            raise ImageError("Dyskietka C64 nie ma folderów")
        w, dblk = self._writer(rel)
        w.mkdir(dblk, name)

    def delete(self, rel_path):
        """Usuwa plik (albo folder z zawartością na Amidze) – ścieżka względna w obrazie."""
        parts = [p for p in rel_path.split("/") if p]
        if not parts:
            raise ImageError("Nie można usunąć całego obrazu")
        if self.kind == "d64":
            from . import retro
            img = retro._Cbm(bytes(self.d64.d), "d64")
            names = {n: (t, s) for n, _k, (t, s), _b in img.files()}
            if parts[-1] not in names:
                raise ImageError(f"Nie ma „{parts[-1]}” na dyskietce")
            # wpis katalogu o tym samym pierwszym sektorze
            ts = names[parts[-1]]
            for e in self.d64.entries():
                if self.d64.d[e + 2] & 0x07 and (self.d64.d[e + 3], self.d64.d[e + 4]) == ts:
                    self.d64.delete(e)
                    return
            raise ImageError(f"Nie znaleziono wpisu „{parts[-1]}”")
        w, dblk = self._writer("/".join(parts[:-1]))
        blk = w.lookup(dblk, parts[-1])
        if blk is None:
            raise ImageError(f"Nie ma „{parts[-1]}” w obrazie")
        w.delete(dblk, blk)


def writable_reason(path):
    """None, gdy do obrazu można pisać, w przeciwnym razie opis dlaczego nie."""
    k = kind(path)
    if k is None:
        return "Do tego rodzaju obrazu Rav Commander nie zapisuje (tylko .d64, .adf i .hdf z OFS/FFS)."
    if not os.access(path, os.W_OK):
        return "Brak prawa zapisu do pliku obrazu."
    if k == "d64" and os.path.getsize(path) not in D64_SIZES:
        return "Zapis działa na obrazach .d64 z 35 ścieżkami."
    return None
